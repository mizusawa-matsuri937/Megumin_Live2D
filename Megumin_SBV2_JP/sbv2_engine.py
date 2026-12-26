"""Japanese SBV2 inference, loaded only inside the dedicated worker process."""

import json
import os
from pathlib import Path
import tempfile

import numpy as np
import onnxruntime as ort

from sbv2_prepare import BERT, CACHE, JTALK, ROOT, assets, sha256, torch_model

from sbv2_prosody import READINGS, frontend, verify_dictionary

SR = 44100
EDGE_MARGIN = round(SR * 0.040)
FADE = np.sin(np.linspace(0, np.pi / 2, 220, dtype=np.float32))
# Total target in milliseconds, including retained silence on both sides.
# Columns: period / question or exclamation / hesitation / long-line fallback.
PAUSE_MS = {
    "fast": (125, 105, 150, 85),
    "normal": (185, 160, 220, 100),
    "slow": (260, 225, 300, 140),
}


def pause_ms(text, style):
    if style in ("Excited", "Angry", "Angry_Fierce", "Surprised"):
        group = "fast"
    elif style in ("Sad", "Shy", "Gentle", "Exhausted"):
        group = "slow"
    else:
        group = "normal"
    end = text.rstrip(" \t\r\n」』）”’\")")
    if end.endswith(("？", "！", "?", "!")):
        col = 1
    elif end.rstrip("。").endswith(("…", "...", "・・・")):
        col = 2
    elif end.endswith(("、", ",")):
        col = 3
    else:
        col = 0
    return PAUSE_MS[group][col]


def quiet_edge(audio):
    """Complete quiet 5 ms blocks from the edge. Pass a reversed view for tails."""
    block = FADE.size
    samples = audio[:audio.size // block * block].reshape(-1, block)
    # RMS below -72 dBFS and peak below -60 dBFS. A single transient vetoes trimming.
    active = (np.mean(samples * samples, axis=1) > 0.00025 ** 2) | (
        np.max(np.abs(samples), axis=1) > 0.001)
    return int(np.argmax(active) if active.any() else len(active)) * block


def pcm16(audio):
    return np.rint(audio * 29200).astype("<i2").tobytes()


def prepare_dictionary():
    if not (JTALK / "sys.dic").is_file():
        raise FileNotFoundError("Run sbv2_prepare.py before starting the worker")
    os.environ["OPEN_JTALK_DICT_DIR"] = str(JTALK)
    import pyopenjtalk

    source = ROOT / "dict_data" / "megumin.csv"
    dictionary = CACHE / f"megumin-{sha256(source)[:16]}.dic"
    if not dictionary.is_file():
        with tempfile.TemporaryDirectory(dir=CACHE) as scratch:
            temp = Path(scratch) / "megumin.dic"
            pyopenjtalk.mecab_dict_index(str(source), str(temp))
            temp.replace(dictionary)
    pyopenjtalk.update_global_jtalk_with_user_dict(str(dictionary))
    return verify_dictionary()


def session(path, threads, coreml=False):
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    providers = ["CPUExecutionProvider"]
    if coreml:
        providers.insert(0, ("CoreMLExecutionProvider", {"ModelFormat": "NeuralNetwork"}))
    result = ort.InferenceSession(str(path), sess_options=options, providers=providers)
    if coreml and "CoreMLExecutionProvider" not in result.get_providers():
        raise RuntimeError("CoreML execution provider unavailable")
    return result


def add_blanks(values):
    result = np.zeros((1, len(values) * 2 + 1), dtype=np.int64)
    result[0, 1::2] = values
    return result


class Engine:
    def __init__(self, variant, backend, styles, threads=6):
        os.environ["HF_HUB_OFFLINE"] = "1"
        self.readings = prepare_dictionary()
        _, config, style_path = assets(variant)
        spec = json.loads(config.read_text())["data"]
        self.styles = spec["style2id"]
        self.vectors = np.load(style_path, allow_pickle=False)
        if (self.styles != {name: i for i, name in enumerate(styles)}
                or self.vectors.shape != (13, 256) or self.vectors.dtype != np.float32
                or not spec["use_jp_extra"] or spec["sampling_rate"] != 44100):
            raise ValueError("Incompatible JP-Extra assets")
        from style_bert_vits2.constants import Languages
        from style_bert_vits2.nlp import bert_models
        import torch
        torch.set_num_threads(threads)
        self.tokenizer = bert_models.load_tokenizer(Languages.JP, str(BERT))
        self.bert = session(BERT / "model_fp16.onnx", threads)
        self.backend = backend
        if backend in ("torch-cpu", "torch-mps"):
            self.device = backend.split("-")[1]
            self.net = torch_model(variant).to(self.device)
        elif backend in ("onnx-cpu", "onnx-coreml", "onnx-mlx"):
            directory = CACHE / variant
            # The stochastic duration predictor legitimately produces empty
            # ScatterND tensors, which are not supported by CoreML.
            self.encoder = session(directory / "encoder.onnx", threads)
            if [out.name for out in self.encoder.get_outputs()] != [
                    "mean", "logs", "logw_sdp", "logw_dp"]:
                raise ValueError("Stale encoder: run sbv2_prepare.py --only encoder")
            if backend == "onnx-mlx":
                from sbv2_mlx import AcousticModel
                self.metal = AcousticModel(torch_model(variant))
            else:
                self.flow = session(directory / "flow.onnx", threads, backend == "onnx-coreml")
                self.decoder = session(directory / "decoder.onnx", threads, backend == "onnx-coreml")
        else:
            raise ValueError("Unknown SBV2 backend")

    def features(self, text, *, use_marine=None):
        from style_bert_vits2.constants import Languages
        from style_bert_vits2.nlp import cleaned_text_to_sequence
        from style_bert_vits2.nlp.japanese.g2p import text_to_sep_kata

        norm, phones, tones, counts = frontend(text, use_marine=use_marine)
        sequences = cleaned_text_to_sequence(phones, tones, Languages.JP)
        # Match SBV2's JP-Extra character alignment, including skipped unreadable symbols.
        japanese = "".join(text_to_sep_kata(norm, raise_yomi_error=False)[0])
        tokens = self.tokenizer(japanese, return_tensors="np")
        ids = tokens["input_ids"]
        if ids.shape[1] != len(counts) or sum(counts) != len(phones) or len(phones) != len(tones):
            raise ValueError("JP-Extra character alignment failed")
        features, = self.bert.run(None, {i.name: tokens[i.name] for i in self.bert.get_inputs()})
        repeats = np.asarray(counts) * 2
        repeats[0] += 1
        bert = np.repeat(features.reshape(-1, 1024), repeats, axis=0).T[None]
        return (*map(add_blanks, sequences), np.ascontiguousarray(bert, dtype=np.float32))

    def pcm(self, clauses, style, weight, seed, stream, cancelled=lambda: False, *,
            length_scale=1.0, sdp_ratio=0.2, noise_scale=0.6, noise_scale_w=0.8, use_marine=None):
        # Share the rhythm seed across clauses, irrespective of decoder windowing.
        gap = 0
        for number, text in enumerate(clauses):
            if cancelled():
                return
            inner_end = number + 1 < len(clauses)
            tail = np.empty(0, dtype=np.float32)
            windows = self.infer(text, style, weight, seed, stream, length_scale=length_scale,
                                 sdp_ratio=sdp_ratio, noise_scale=noise_scale,
                                 noise_scale_w=noise_scale_w, use_marine=use_marine)
            first = True
            while not cancelled():
                audio = next(windows, None)
                if audio is None:
                    break
                if not audio.size or not np.isfinite(audio).all() or np.abs(audio).max() > 1.001:
                    raise ValueError("Invalid SBV2 waveform")
                audio = np.concatenate([tail, audio])
                if first:
                    if number:
                        head = quiet_edge(audio)
                        if head + FADE.size > audio.size:
                            # The first decoder window may consist entirely of silence.
                            tail = audio
                            continue
                        kept = min(head, EDGE_MARGIN)
                        audio = audio[head - kept:]
                        if gap > kept:
                            yield bytes(2 * (gap - kept))
                    if audio.size < FADE.size:
                        raise ValueError("Short SBV2 waveform")
                    audio[:FADE.size] *= FADE
                    first = False
                # Only withhold a potential quiet tail and a fade, not a whole
                # window. A later window with speech releases this audio intact.
                quiet = quiet_edge(audio[::-1]) if inner_end else 0
                reserve = quiet + FADE.size
                tail = audio[-reserve:].copy()
                if audio.size > reserve:
                    yield pcm16(audio[:-reserve])
            if cancelled():
                return
            if first:
                raise ValueError("Empty SBV2 waveform")
            if inner_end:
                kept = min(quiet, EDGE_MARGIN)
                tail = tail[:tail.size - quiet + kept]
                gap = round(pause_ms(text, style) * SR / 1000) - kept
            tail[-FADE.size:] *= FADE[::-1]
            yield pcm16(tail)

    def infer(self, text, style, weight, seed, stream=True, *, uncut=False,
              length_scale=1.0, sdp_ratio=0.2, noise_scale=0.6, noise_scale_w=0.8, use_marine=None):
        import torch

        center = self.vectors[0]
        vector = center + (self.vectors[self.styles[style]] - center) * weight
        inputs = self.features(text, use_marine=use_marine) + (vector[None],)
        if self.backend.startswith("torch"):
            with torch.inference_mode():
                torch.manual_seed(seed)
                phones, tones, langs, bert, vector = (
                    torch.from_numpy(v).to(self.device) for v in inputs)
                audio = self.net.infer(
                    phones, torch.tensor([phones.shape[1]], device=self.device),
                    torch.tensor([0], device=self.device), tones, langs, bert, vector,
                    noise_scale=noise_scale, noise_scale_w=noise_scale_w,
                    sdp_ratio=sdp_ratio, length_scale=length_scale,
                )[0][0, 0].cpu().numpy()
            yield audio
            return

        rng = torch.Generator().manual_seed(seed)
        # Always draw both noises, including at ratio=0, matching net.infer's RNG.
        noise = torch.randn(1, 2, inputs[0].shape[1], generator=rng).mul_(noise_scale_w).numpy()
        feed = {i.name: v for i, v in zip(self.encoder.get_inputs(), (*inputs, noise), strict=True)}
        mean, logs, logw_sdp, logw_dp = self.encoder.run(None, feed)
        # No padding for a single utterance, so x_mask is identically one.
        logw = torch.from_numpy(logw_sdp) * sdp_ratio + torch.from_numpy(logw_dp) * (1 - sdp_ratio)
        lengths = torch.ceil(torch.exp(logw) * length_scale).numpy().ravel()
        if np.any(lengths < 0) or not 0 < lengths.sum() <= 8192:
            raise ValueError("Invalid JP-Extra duration")
        frames = lengths.astype(np.int64)
        # Same monotonic alignment as generate_path with no padding (single speaker, batch 1).
        latent_noise = torch.empty(1, int(frames.sum()), 192).transpose(1, 2).normal_(generator=rng).numpy()
        z = (np.repeat(mean, frames, axis=2)
             + latent_noise * np.repeat(torch.exp(torch.from_numpy(logs)).numpy(), frames, axis=2)
             * noise_scale)
        if self.backend == "onnx-mlx":
            yield from self.metal.infer(z, stream, uncut)
            return
        latent, = self.flow.run(None, {"z": z})
        # 512 samples/frame. Discard 16 frames of context on each side of a
        # decoder cut, beyond the receptive field of this JP-Extra vocoder.
        def decode(start, end):
            return self.decoder.run(None, {"z": latent[:, :, start:end]})[0][0, 0]

        if stream and latent.shape[2] > 56:
            yield decode(0, 48)[:-16 * 512]
            yield decode(16, None)[16 * 512:]
        else:
            yield decode(0, None)

