"""Prepare offline JP-Extra assets in Studio/.venv_sbv2, never beside the weights."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1] / "Megumin_Live2D_Studio"
CACHE = ROOT / ".venv_sbv2"
SOURCE = ROOT.parent / "tools/tts_phase3_relabel/codex_review/final_review/colab_outputs/sbv2"
WEIGHTS = {
    "e100": ("megumin_jp_e100_s5500.safetensors",
             "736d12c3fa8fb59cf53bcba1283fd6b3ceeb4653dd2273415989a595f0df705a"),
    "e40": ("megumin_jp_e41_s2200.safetensors",
            "47c4cb25b683748d7b7459bf8b8cea8fb3b8f1a5866178ed1081c5a3b0a7e2ea"),
}
BERT = CACHE / "bert"
BERT_REPO = "tsukumijima/deberta-v2-large-japanese-char-wwm-onnx"
BERT_REV = "5e5cc2b628d083d0a815c4d4a4c3fe84a414f8ed"
BERT_SHA = "23f633ae7c5900ff82b35a428b67a54e7e7911d5d6a6dcfc77967be8f1c94dc6"
JTALK = CACHE / "open_jtalk_dic_utf_8-1.11"
DICT_SHA = "fe6ba0e43542cef98339abdffd903e062008ea170b04e7e2a35da805902f382a"


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def assets(variant):
    name, digest = WEIGHTS[variant]
    source = SOURCE / f"megumin_jp_{variant}"
    model = source / name
    config = source / "config.json"
    vectors = source / "style_vectors.npy"
    for path, expected in (
        (model, digest),
        (config, "adc954ad73000bcb1ddf2468b41420236d4cccc2e75c41d2d3541745b074ceec"),
        (vectors, "507286f71ee4f6e34db1e599154d5b63d834626ac8b90426043191b504518c56"),
    ):
        if sha256(path) != expected:
            raise ValueError(f"SHA-256 mismatch: {path.name}")
    return model, config, vectors


def download(url, path, digest=None):
    if path.is_file() and (not digest or sha256(path) == digest):
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", str(tmp)], check=True)
        if digest and sha256(tmp) != digest:
            raise ValueError(f"SHA-256 mismatch: {path.name}")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def install_assets():
    BERT.mkdir(parents=True, exist_ok=True)
    base = f"https://huggingface.co/{BERT_REPO}/resolve/{BERT_REV}"
    for name in ("model_fp16.onnx", "config.json", "tokenizer.json",
                 "vocab.txt", "tokenizer_config.json", "special_tokens_map.json"):
        download(f"{base}/{name}", BERT / name, BERT_SHA if name == "model_fp16.onnx" else None)
    if not (JTALK / "sys.dic").exists():
        archive = CACHE / f"{JTALK.name}.tar.gz"
        download(f"https://github.com/r9y9/open_jtalk/releases/download/v1.11.1/{archive.name}",
                 archive, DICT_SHA)
        with tarfile.open(archive) as f:
            f.extractall(CACHE, filter="data")


def torch_model(variant):
    from style_bert_vits2.models.hyper_parameters import HyperParameters
    from style_bert_vits2.models.infer import get_net_g
    model, config, _ = assets(variant)
    hps = HyperParameters.load_from_json(config)
    net = get_net_g(str(model), hps.version, "cpu", hps)
    net.dec.remove_weight_norm()
    return net.eval()


def export(variant, *, encoder_only=False):
    """Separate the non-causal text/flow pass from the finite-context vocoder."""
    import torch
    import onnx

    net = torch_model(variant)
    directory = CACHE / variant
    directory.mkdir(exist_ok=True)

    class Encoder(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.net = net

        def forward(self, phones, tones, languages, bert, style):
            lengths = torch.full((1,), phones.shape[1], dtype=torch.long)
            g = self.net.emb_g(torch.zeros(1, dtype=torch.long)).unsqueeze(-1)
            x, mean, logs, mask = self.net.enc_p(
                phones, lengths, tones, languages, bert, style, g=g)
            # The engine supplies scaled Gaussian samples *before* the SDP flows.
            # Keep both predictors separate so callers can blend them per request.
            sdp = self.net.sdp(x, mask, g=g, reverse=True, noise_scale=1.0)
            return mean, logs, sdp, self.net.dp(x, mask, g=g)

    class Flow(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.net = net

        def forward(self, z):
            g = self.net.emb_g(torch.zeros(1, dtype=torch.long)).unsqueeze(-1)
            return self.net.flow(z, torch.ones_like(z[:, :1]), g=g, reverse=True)

    class Decoder(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.net = net

        def forward(self, z):
            g = self.net.emb_g(torch.zeros(1, dtype=torch.long)).unsqueeze(-1)
            return self.net.dec(z, g=g)

    token = torch.ones(1, 41, dtype=torch.long)
    z = torch.randn(1, 192, 60)
    parts = [
        ("encoder", Encoder(), (token, token, token, torch.randn(1, 1024, 41), torch.randn(1, 256)),
         {"phones": {1: "N"}, "tones": {1: "N"}, "languages": {1: "N"},
          "bert": {2: "N"}, "style": {}}, ["mean", "logs", "logw_sdp", "logw_dp"]),
        ("flow", Flow(), (z,), {"z": {2: "T"}}, ["latent"]),
        ("decoder", Decoder(), (z,), {"z": {2: "T"}}, ["audio"]),
    ]
    for name, module, inputs, axes, outputs in parts:
        if encoder_only and name != "encoder":
            continue
        target = directory / (name + ".onnx")
        tmp = directory / (name + ".tmp.onnx")
        with torch.no_grad():
            torch.onnx.export(module.eval(), inputs, str(tmp), input_names=list(axes),
                              output_names=outputs, dynamic_axes=axes, opset_version=17,
                              dynamo=False)
        model = onnx.load(tmp)
        if name == "encoder":
            # Make the SDP noise explicit so both backends use the requested seed.
            noise, = [n for n in model.graph.node if n.op_type in ("RandomNormal", "RandomNormalLike")]
            for node in model.graph.node:
                for index, value in enumerate(node.input):
                    if value == noise.output[0]:
                        node.input[index] = "sdp_noise"
            model.graph.input.append(onnx.helper.make_tensor_value_info(
                "sdp_noise", onnx.TensorProto.FLOAT, [1, 2, "N"]))
            model.graph.node.remove(noise)
            onnx.save(model, tmp)
        onnx.checker.check_model(model)
        tmp.replace(target)
        print(variant, target.name, target.stat().st_size, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["download", "export", "encoder", "dictionary"])
    args = parser.parse_args()
    if args.only in (None, "download"):
        install_assets()
    if args.only in (None, "dictionary"):
        from sbv2_engine import prepare_dictionary
        print(prepare_dictionary())
    if args.only in (None, "export", "encoder"):
        import torch
        torch.set_num_threads(4)
        for variant in WEIGHTS:
            export(variant, encoder_only=args.only == "encoder")

