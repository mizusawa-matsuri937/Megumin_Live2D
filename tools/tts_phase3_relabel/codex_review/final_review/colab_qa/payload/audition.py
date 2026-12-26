"""Blind, seed-matched comparisons. The answer key lives outside the WAV filenames."""
from pathlib import Path
import argparse
import csv
import gc
import hashlib
import json
import random
import zipfile

import numpy as np
import soundfile as sf
import torch

from recipe import PROMPTS

SAME = "今日はとても大切な話があります。ちゃんと聞いていてくださいね。"
LINES = {
    "excited": "我が究極の爆裂魔法を見るがいい！いきますよ、エクスプロージョン！",
    "shy": "ちょ、ちょっと待ってください……！急にそんなことを言われても困ります……！",
    "exhausted": "はぁ……もう一歩も動けません……帰りのおんぶ、お願いしますね……",
    "proud": "ふふん、この私にかかれば、これくらい朝飯前ですよ！",
}


def plan(epochs, seed):
    # Keep the same anonymous model code across all 18 prompts.
    rng = random.Random(seed)
    order = list(range(epochs))
    rng.shuffle(order)
    keys = [*PROMPTS, "empty"]
    rng.shuffle(keys)
    cases = [(k, SAME) for k in keys] + list(LINES.items())
    rows = []
    for j, (key, text) in enumerate(cases, 1):
        for i, epoch in enumerate(order, 1):
            rows.append(dict(file=f"wav/test{j:02}_voice{i:02}.wav", epoch=epoch,
                             test=j, voice=i, style=key, instruct=PROMPTS.get(key, ""), text=text))
    assert len(cases) == 18 and len(rows) == 18*epochs
    return rows


def render(out, epochs, seed, temperature, top_p, load):
    rows = plan(epochs, seed)
    cfg = dict(seed=seed, temperature=temperature, top_p=top_p, epochs=epochs)
    tag = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]
    work = out/("audition_"+tag)
    (work/"wav").mkdir(exist_ok=True, parents=True)
    for epoch in range(epochs):
        model = None
        for row in rows:
            if row["epoch"] != epoch:
                continue
            file = work/row["file"]
            if not file.exists():
                if model is None:
                    model = load(out/f"checkpoint-epoch-{epoch}")
                random.seed(seed)
                np.random.seed(seed)
                torch.manual_seed(seed)
                with torch.inference_mode():
                    wavs, rate = model.generate_custom_voice(
                        text=row["text"], instruct=row["instruct"], language="Japanese",
                        speaker="megumin", do_sample=True, temperature=temperature, top_p=top_p,
                        subtalker_dosample=True, subtalker_temperature=temperature,
                        subtalker_top_p=top_p, max_new_tokens=384)
                wav = np.asarray(wavs[0]).squeeze()
                assert rate == 24000 and wav.ndim == 1 and wav.size and np.isfinite(wav).all() and np.max(abs(wav)) > 1e-4
                tmp = file.with_suffix(".part")
                sf.write(tmp, wav, rate, format="WAV", subtype="PCM_16")
                tmp.replace(file)
            info = sf.info(file)
            assert (info.samplerate, info.channels, info.subtype) == (24000, 1, "PCM_16") and info.frames > 0
            row["seconds"] = round(info.duration, 4)
        del model
        gc.collect()
        torch.cuda.empty_cache()
        print("Audition ready", epoch, flush=True)
    with (work/"answer_key.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (work/"settings.json").write_text(json.dumps(cfg, indent=2))
    target = out/"eval_audition_all_epochs.zip"
    tmp = target.with_suffix(".partial")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ["answer_key.csv", "settings.json"]+[r["file"] for r in rows]:
            z.write(work/name, name)
        z.write(out/"metrics.json", "metrics.json")
    with zipfile.ZipFile(tmp) as z:
        assert len(z.namelist()) == len(rows)+3 and z.testzip() is None
    tmp.replace(target)
    print(target, len(rows), "WAV")


def load_model(path):
    from qwen_tts import Qwen3TTSModel
    return Qwen3TTSModel.from_pretrained(str(path), device_map="cuda:0", dtype=torch.bfloat16,
                                         attn_implementation="sdpa", local_files_only=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("epochs", type=int)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--temperature", type=float, default=0.70)
    p.add_argument("--top_p", type=float, default=0.85)
    a = p.parse_args()
    render(a.out, a.epochs, a.seed, a.temperature, a.top_p, load_model)
