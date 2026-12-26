"""Independent JP-Extra offline audition. Run from this repository using Studio/.venv_sbv2/bin/python."""
from collections import defaultdict
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from statistics import median
from time import perf_counter, sleep
import argparse
import gc
import json
import math
import os
import sys
import threading
import wave

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

BASE = Path(__file__).resolve().parents[1]
S = BASE / "Megumin_Live2D_Studio"
O = S / "data/sbv2_prosody_audition"
QA = O / "qa"
A = O / "audio"
B = O / "baseline"
SR = 44100
sys.path[:0] = [str(S), str(S / "tests")]
os.environ.update(SBV2_MODEL_VARIANT="e100", SBV2_BACKEND="onnx-mlx",
                  SBV2_THREADS="8", SBV2_USE_MARINE="0", HF_HUB_OFFLINE="1")
import worker_sbv2_jp as w
from bench_sbv2_jp import request
from sbv2_engine import Engine
from sbv2_prosody import frontend

manifest = json.loads((O / "audition_manifest.json").read_text())
items = manifest["items"] + [dict(p, group=2, source="probe") for p in manifest["probes"]]
params = {"sdp_ratio": .2, "length_scale": 1., "noise_scale": .6, "noise_scale_w": .8}


def save(name, obj):
    name.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n")


def read(name):
    return json.loads(name.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_snr():
    """Compare float output before clipping, fades and PCM encoding, using the original model directly."""
    import torch
    rows = []
    for variant in ("e100", "e40"):
        baseline = Engine(variant, "torch-cpu", w.STYLES, 8)
        refs = {}
        for key, text in manifest["benchmark"].items():
            x, t, lang, bert = map(torch.from_numpy, baseline.features(text))
            with torch.inference_mode():
                torch.manual_seed(42)
                raw = baseline.net.infer(x, torch.tensor([x.size(1)]), torch.tensor([0]), t, lang,
                                         bert, torch.from_numpy(baseline.vectors[:1]), **params)
            refs[key] = raw[0][0, 0].cpu().numpy().astype(np.float64)
        del baseline, raw
        gc.collect()
        for backend in ("onnx-mlx", "onnx-cpu"):
            engine = Engine(variant, backend, w.STYLES, 8)
            outputs = [port.name for port in engine.encoder.get_outputs()]
            assert outputs == ["mean", "logs", "logw_sdp", "logw_dp"]
            for key, text in manifest["benchmark"].items():
                for stream in [True, False]:
                    signal = np.concatenate(list(engine.infer(text, "Neutral", 1., 42, stream)))
                    ref = refs[key]
                    assert ref.shape == signal.shape
                    error = ref - signal
                    db = 10 * np.log10(np.sum(ref ** 2) / np.sum(error ** 2))
                    rows.append(dict(variant=variant, backend=backend, text=key, stream=stream,
                                     samples=len(ref), snr_db=float(db), max_error=float(np.max(np.abs(error)))))
                    print(variant, backend, key, stream, round(db, 3), flush=True)
            del engine
            gc.collect()
    save(QA / "snr.json", dict(seed=42, parameters=params, style="Neutral", results=rows))
    assert min(r["snr_db"] for r in rows) > 80


def timed_worker():
    """Direct, unproxied loopback HTTP, matching the original capture script."""
    jobs = []

    class Traced(w.Inference):
        def submit(self, path, data):
            if path in ("/synth", "/synth_stream"):
                jobs.append(dict(data))
            return super().submit(path, data)

    with w.ThreadingHTTPServer(("127.0.0.1", 0), w.Handler) as http:
        port = http.server_port
        assert port not in (8790, 18761, 18762)
        print("Isolated HTTP", port)
        http.worker = Traced(True)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        try:
            for _ in range(900):
                if not http.worker.state["loading"]:
                    break
                sleep(.1)
            assert http.worker.state["loaded"]
            trials, utterances = [], []
            for i in range(manifest["repeats"]):
                for key, text in manifest["benchmark"].items():
                    for stream in (True, False):
                        row = request(port, False, SR, text, stream)
                        trials.append(dict(id=key, trial=i, job=jobs.pop(), **row))
            save(QA / "bench.json", trials)
            for k in manifest["benchmark"]:
                print(k, median(r["ttfa"] for r in trials if r["id"] == k and r["job"]["stream"]))
            for item in items:
                if item["group"] != 2:
                    continue
                for stream in (True, False):
                    file = A / (item["id"] + ("_stream.wav" if stream else "_full.wav"))
                    row = request(port, False, SR, item["text"], stream, save=file,
                                  **{k: item[k] for k in ("emotion", "flavor", "intensity")})
                    assert row["clipped"] == 0
                    utterances.append(dict(id=item["id"], file=str(file.relative_to(O)), job=jobs.pop(), **row))
                a, b = utterances[-2:]
                assert dict(a["job"], stream=False) == b["job"]
                assert a["audio"] == b["audio"]
                print(item["id"], a["ttfa"], b["rtf"])
            save(QA / "http.json", utterances)
        finally:
            http.shutdown()


def track_specs(item):
    group = item["group"]
    if group == 3:
        return [("conservative", "保守", dict(sdp_ratio=.2, length_scale=1., style_weight=1.)),
                ("balanced", "均衡", {}),
                ("expressive", "自然顿挫", dict(sdp_ratio=.45)),
                ("slow", "偏慢细腻", dict(sdp_ratio=.35, length_scale=1.12, style_weight=.90))]
    if group == 4:
        return [("off", "规则重音", dict(use_marine=False)), ("on", "Marine", dict(use_marine=True))]
    return [("e100", "e100", {}), ("e40", "e40", {})]


def master(item):
    source = BASE / item["source"]
    assert digest(source) == item["sha256"]
    rate, signal = wavfile.read(source)
    assert signal.ndim == 1 and signal.dtype == np.int16 and rate == item["source_sr"]
    ratio = math.gcd(rate, SR)
    pcm = np.rint(resample_poly(signal.astype(np.float64), SR // ratio, rate // ratio))
    assert np.max(np.abs(pcm)) < 32767, (item["uid"], np.max(np.abs(pcm)))
    wavfile.write(A / (item["id"] + "_master.wav"), SR, pcm.astype("<i2"))
    assert abs(signal.size / rate - pcm.size / SR) <= 1 / SR


def features(job, cycles=1):
    parts = []
    for clause in job["clauses"]:
        durations, cpu = [], []
        for _ in range(cycles):
            info = {}
            norm, phones, tones, counts = frontend(clause, diagnostics=info, use_marine=job["use_marine"])
            assert info["marine_used"] == bool(job["use_marine"]), info
            assert sum(counts) == len(phones) == len(tones)
            durations.append(info["marine_ms"])
            cpu.append(info["marine_cpu_ms"])
        info.update(norm=norm, phones=phones, word2ph=counts, marine_cpu_ms=median(cpu), marine_ms=median(durations))
        parts.append(info)
    return parts


def generate():
    for item in items:
        if item["group"] == 1:
            master(item)
    result = {}
    for variant in ("e100", "e40"):
        engine = Engine(variant, "onnx-mlx", w.STYLES, 8)
        if variant == "e100":
            # Warm the optional predictor before collecting per-sentence CPU timings.
            warm = {}
            frontend("明日は晴れるみたいですね。", use_marine=True, diagnostics=warm)
            assert warm["marine_used"], warm
            save(QA / "marine_warmup.json", warm)
        for item in items:
            key = item["id"]
            payload = {k: item[k] for k in ("text", "seed", "emotion", "flavor", "intensity")}
            if item["group"] == 2:
                if variant == "e100":
                    result[key] = features(w.synthesis_job(payload, stream=True))
                continue
            for mode, title, opts in track_specs(item):
                if ("e40" if mode == "e40" else "e100") != variant:
                    continue
                job = w.synthesis_job(dict(payload, **opts), stream=False)
                info = features(job, 7 if mode == "on" else 1)
                pcm = np.frombuffer(b"".join(engine.pcm(**job)), dtype="<i2")
                file = A / f"{key}_{mode}.wav"
                wavfile.write(file, SR, pcm)
                result[f"{key}_{mode}"] = dict(file=str(file.relative_to(O)), job=job,
                                                variant=variant, g2p=info, title=title)
                print(key, mode, len(pcm) / SR, flush=True)
        del engine
        gc.collect()
    save(QA / "generated.json", result)


def inspect_audio():
    import pyworld as pw
    results = {}
    for path in sorted(O.rglob("*.wav")):
        with wave.open(str(path), "rb") as f:
            assert f.getparams()[:3] == (1, 2, SR) and f.getcomptype() == "NONE", path
            samples = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
            assert len(samples) == f.getnframes()
        x = samples.astype(np.float64) / 32768.
        peak = int(np.max(np.abs(samples.astype(np.int32))))
        assert 64 < peak < 32767
        frames = x[:x.size // 441 * 441].reshape(-1, 441)
        rms = np.sqrt(np.mean(frames ** 2, axis=1))
        voiced = np.flatnonzero(rms > 10 ** (-50 / 20))
        assert voiced.size
        max_gap_ms = int(np.diff(voiced).max() - 1) * 10
        spec = np.abs(np.fft.rfft(x)) ** 2
        hf = float(np.sum(spec[round(16000 * x.size / SR):]) / np.sum(spec))
        row = dict(seconds=x.size / SR, peak=peak, sha256=digest(path),
                   rms_dbfs=float(10 * np.log10(np.mean(x ** 2))),
                   max_gap_ms=max_gap_ms, lead_ms=int(voiced[0]) * 10,
                   tail_ms=int(len(frames) - voiced[-1] - 1) * 10,
                   dc=float(x.mean()), peak_step=float(np.max(np.abs(np.diff(x)))),
                   hf16_ratio=hf, voiced_ratio=float(voiced.size / len(rms)))
        if path.name.startswith("E") and path.parent == A:
            raw, t = pw.dio(x, SR, f0_floor=100, f0_ceil=900, frame_period=5.)
            f0 = pw.stonemask(x, raw, t, SR)
            f0 = f0[f0 > 0]
            row.update(f0_mean=float(f0.mean()), f0_std=float(f0.std()), f0_frames=len(f0))
        results[str(path.relative_to(O))] = row
    assert len(results) == 145, len(results)
    for r in map(json.loads, (B / "samples.jsonl").read_text().splitlines()):
        assert results["baseline/" + r["file"]]["sha256"] == r["sha256"]
    for key in ("peak", "max_gap_ms", "lead_ms", "tail_ms", "dc", "peak_step", "hf16_ratio"):
        print(key, sorted([(abs(v[key]), k) for k, v in results.items()], reverse=True)[:4])
    print("voiced", min((v["voiced_ratio"], k) for k, v in results.items()))
    save(QA / "audio.json", results)


def summarize(rows):
    output = {}
    for key in manifest["benchmark"]:
        stream = [r for r in rows if r["id"] == key and r["job"]["stream"]]
        full = [r for r in rows if r["id"] == key and not r["job"]["stream"]]
        assert len(stream) == len(full) == 5
        output[key] = dict(ttfa_ms=median(r["ttfa"] * 1000 for r in stream),
                           stream_rtf=median(r["rtf"] for r in stream), full_rtf=median(r["rtf"] for r in full))
    return output


def report():
    stats = read(QA / "audio.json")
    assert all(v["max_gap_ms"] < 1200 and v["lead_ms"] < 500 and v["tail_ms"] < 500
               and abs(v["dc"]) < .01 and v["hf16_ratio"] < .05 and v["peak_step"] < 1
               and v["voiced_ratio"] > .3 and v["peak"] < 32767 for v in stats.values())
    old = {(r["id"], r["job"]["stream"]): r for r in map(json.loads, (B / "samples.jsonl").read_text().splitlines())}
    new = {(r["id"], r["job"]["stream"]): r for r in read(QA / "http.json")}
    old_g2p = read(B / "g2p.json")
    gen = read(QA / "generated.json")
    rows = []
    for item in items:
        key, group = item["id"], item["group"]
        row = dict(id=key, group=group, text=item["text"], style=old[key, False]["style"],
                   intensity=item["intensity"], tracks=[])
        tracks = row["tracks"]

        def append(mode, title, file, **extra):
            assert digest(O / file) == stats[file]["sha256"]
            data = dict(mode=mode, title=title, file=file, **extra, **stats[file])
            if group == 1:
                data["ratio"] = data["seconds"] / stats[f"audio/{key}_master.wav"]["seconds"]
            tracks.append(data)

        if group == 1:
            row.update(uid=item["uid"], source_sr=item["source_sr"])
            append("ref", "真声母带", f"audio/{key}_master.wav")
            reference = old[key, False]
            append("before", "改前整句", "baseline/" + reference["file"], job=reference["job"])
        if group == 2:
            for mode, title, source, stream in (("before", "改前流式", old, True),
                                                ("stream", "改后流式", new, True),
                                                ("full", "改后整句", new, False)):
                sample = source[key, stream]
                path = ("baseline/" if source is old else "") + sample["file"]
                append(mode, title, path, job=sample["job"], rtf=sample["rtf"],
                       ttfa_ms=sample["ttfa"] * 1000 if stream else None,
                       g2p=old_g2p[key]["stream"] if source is old else gen[key])
            assert tracks[-1]["seconds"] == tracks[-2]["seconds"]
            assert tracks[-1]["job"] == dict(tracks[-2]["job"], stream=False)
        else:
            for mode, title, _ in track_specs(item):
                data = gen[f"{key}_{mode}"].copy()
                data.pop("title")
                append(mode, title, **data)
        if group in (1, 5):
            assert tracks[-1]["job"] == tracks[-2]["job"]
        if group == 4:
            a, b = (v["g2p"][0] for v in tracks)
            assert a["phones"] == b["phones"] and b["marine_used"]
            row["changes"] = [i for i, (t, u) in enumerate(zip(a["hl"], b["hl"], strict=True)) if t != u]
            assert row["changes"] == b["changed_phones"]
        rows.append(row)
    logs = ["worker.log", "generate.log", "snr.log"]
    warnings = {name: (QA / name).read_text().count("First mora should not be short pause") for name in logs}
    assert not any(warnings.values())
    checks = {}
    for entry in (B / "sha256-before.txt").read_text().splitlines():
        expected, rel = entry.split("  ", 1)
        if rel.endswith(("sbv2_engine.py", "sbv2_prepare.py", "worker_sbv2_jp.py", "megumin.csv")):
            continue
        path = BASE / rel.replace("/encoder.onnx", "/encoder.pre-prosody.onnx")
        checks[rel] = digest(path) == expected
    assert all(checks.values())
    snr = read(QA / "snr.json")["results"]
    meta = dict(sample_rate=SR, channels=1, format="PCM16", seed=42, files=len(stats),
                tracks=sum(len(r["tracks"]) for r in rows), peak=max(v["peak"] for v in stats.values()),
                longest_gap_ms=max(v["max_gap_ms"] for v in stats.values()), warnings=warnings, hashes=checks,
                snr_min=min(r["snr_db"] for r in snr), snr_max=max(r["snr_db"] for r in snr),
                snr_count=len(snr), methods=dict(
                    benchmark="5 rounds, direct loopback HTTP, median, nonzero first PCM",
                    marine="Median of 7 warmed calls per sentence, process CPU time and wall time",
                    f0="WORLD DIO and StoneMask, 100–900 Hz, 5 ms step, voiced frames",
                    gap="Consecutive 10 ms blocks below -50 dBFS RMS",
                    new_audio="Original seed and style routing; no time stretching; masters resampled by polyphase FIR"))
    results = dict(meta=meta, before=summarize(list(map(json.loads, (B / "bench.jsonl").read_text().splitlines()))),
                   after=summarize(read(QA / "bench.json")), rows=rows)
    save(O / "report.json", results)
    print(meta["files"], meta["tracks"], meta["snr_min"], meta["snr_max"])


def render():
    data = json.dumps(read(O / "report.json"), ensure_ascii=False, separators=(",", ":"))
    html = (QA / "player.template").read_text().replace("__AUDITION_DATA__", data.replace("<", r"\u003c"))
    (O / "index.html").write_text(html)


if __name__ == "__main__":
    actions = dict(snr=check_snr, bench=timed_worker, generate=generate, inspect=inspect_audio,
                   report=report, render=render)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=actions)
    args = parser.parse_args()
    actions[args.step]()
