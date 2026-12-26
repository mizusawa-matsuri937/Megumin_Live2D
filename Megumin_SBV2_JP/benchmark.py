"""Engine selection only. Use Studio/tests/bench_sbv2_jp.py for end-to-end HTTP."""

import argparse
import json
from pathlib import Path
import sys
import time
import wave

import numpy as np

from sbv2_engine import Engine
from sbv2_prepare import ROOT

sys.path.insert(0, str(ROOT))
from worker_sbv2_jp import STYLES, split_clauses

TEXTS = {
    "short": "我が名はめぐみん！",
    "medium": "我は紅魔族随一の魔法使い、めぐみんだ！",
    "long": "カズマ、見ていてください！今日こそ、あの山の向こうまで届く最高の爆裂魔法をお見せしましょう！",
}


def comparison(audio, reference):
    if audio.shape != reference.shape:
        return {"length_difference": audio.size - reference.size}
    error = audio - reference
    return dict(snr_db=round(float(20 * np.log10(np.linalg.norm(reference)
                                                / max(1e-12, np.linalg.norm(error)))), 3),
                max_error=float(np.max(np.abs(error))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=["torch-cpu", "torch-mps", "onnx-cpu", "onnx-coreml", "onnx-mlx"])
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--variant", choices=["e100", "e40"], default="e100")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    label = f"{args.variant}-{args.backend}-{args.threads}"
    path = args.out / f"{label}.jsonl"
    engine = Engine(args.variant, args.backend, STYLES, args.threads)
    for text in ("おはようございます。", "今日はいい天気ですね。一緒にお散歩に行きましょう。"):
        list(engine.pcm([text], "Neutral", 1.0, 42, True))

    with path.open("x") as file:
        for trial in range(args.repeat):
            for name, text in TEXTS.items():
                for stream in (True, False):
                    started = time.perf_counter()
                    chunks, ttfa = [], None
                    clauses = split_clauses(text) if stream else [text]
                    for i, clause in enumerate(clauses):
                        for audio in engine.infer(clause, "Neutral", 1.0, 42 + i, stream):
                            if ttfa is None:
                                ttfa = time.perf_counter() - started
                            chunks.append(audio)
                    wall = time.perf_counter() - started
                    audio = np.concatenate(chunks)
                    duration = len(audio) / 44100
                    row = dict(backend=args.backend, threads=args.threads, variant=args.variant,
                               name=name, trial=trial, stream=stream, ttfa=ttfa, rtf=wall / duration,
                               wall=wall, duration=duration, peak=float(np.max(np.abs(audio))))
                    if trial == 0:
                        filename = f"{args.variant}-{name}-{'stream' if stream else 'wav'}.npy"
                        reference = args.out / filename
                        if args.backend == "torch-cpu" and not reference.exists():
                            np.save(reference, audio)
                        elif args.backend != "torch-cpu" and reference.exists():
                            row.update(comparison(audio, np.load(reference)))
                        if not stream:
                            with wave.open(str(args.out / f"{label}-{name}.wav"), "wb") as wav:
                                wav.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
                                wav.writeframes(np.rint(audio * 29200).astype("<i2").tobytes())
                        if stream and args.backend == "onnx-mlx":
                            # Compare window-by-window with uncut decoding, using
                            # the very same acoustic latent and seed.
                            uncut = np.concatenate([
                                next(engine.infer(c, "Neutral", 1.0, 42 + i, False, uncut=True))
                                for i, c in enumerate(clauses)
                            ])
                            row["uncut"] = comparison(audio, uncut)
                            cuts = np.cumsum([len(x) for x in chunks])[:-1]
                            row["cut_errors"] = [float(np.max(abs(audio[j-8:j+8] - uncut[j-8:j+8])))
                                                 for j in cuts]
                    print(json.dumps(row), file=file, flush=True)
                    print(label, trial, name, stream, f"{ttfa:.4f} {wall / duration:.4f}", flush=True)


if __name__ == "__main__":
    main()

