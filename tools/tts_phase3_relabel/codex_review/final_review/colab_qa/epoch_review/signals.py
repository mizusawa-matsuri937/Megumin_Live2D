"""Measure blind WAVs without playing them or consulting the answer key.

Use non-overlapping 20 ms frames and count a partial last frame at its
actual length. Active RMS pools samples in frames above -45 dBFS. The
trailing inactive frames give tail_s. clips counts samples at either PCM
rail, which alone does not prove distortion. Hash only the PCM payload.
"""

from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import wave

import numpy as np


HERE = Path(__file__).resolve().parent
WAV = HERE.parents[1] / "colab_outputs" / "eval_audition_all_epochs" / "wav"
RATE = 24000
FRAME = RATE // 50
THRESHOLD_POWER = 10 ** (-45 / 10)


def db(power):
    return round(10 * math.log10(power), 6) if power > 0 else None


def measure(path):
    with wave.open(str(path), "rb") as stream:
        fmt = (stream.getcomptype(), stream.getsampwidth(),
               stream.getnchannels(), stream.getframerate())
        if fmt != ("NONE", 2, 1, RATE):
            raise ValueError(f"{path.name}: unexpected format {fmt}")
        n = stream.getnframes()
        raw = stream.readframes(n + 1)
        if n == 0 or len(raw) != n * 2:
            raise ValueError(f"{path.name}: invalid PCM length")

    pcm = np.frombuffer(raw, dtype="<i2")
    power = np.square(pcm.astype(np.float64) / 32768.0)
    starts = np.arange(0, n, FRAME)
    sizes = np.minimum(FRAME, n - starts)
    energies = np.add.reduceat(power, starts)
    active = energies / sizes > THRESHOLD_POWER
    count = sizes[active].sum()
    end = int(starts[active][-1] + sizes[active][-1]) if count else 0
    return {
        "duration": round(n / RATE, 6),
        "rms_db": db(power.mean()),
        "active_db": db(energies[active].sum() / count) if count else None,
        "clips": int(np.count_nonzero((pcm == -32768) | (pcm == 32767))),
        "tail_s": round((n - end) / RATE, 6),
        "pcm_sha256": sha256(raw).hexdigest(),
    }


def main():
    cases = {f"test{t:02}_voice{v:02}.wav": (t, v)
             for t in range(1, 19) for v in range(1, 7)}
    actual = {p.name for p in WAV.iterdir() if p.suffix.lower() == ".wav"}
    if actual != cases.keys():
        raise ValueError(f"Unexpected file set: {sorted(actual ^ cases.keys())}")
    rows = [{"test": t, "voice": v, **measure(WAV / name)}
            for name, (t, v) in cases.items()]
    counts = Counter(row["pcm_sha256"] for row in rows)
    for row in rows:
        row["duplicate_count"] = counts[row["pcm_sha256"]] - 1
    output = json.dumps(rows, indent=2, allow_nan=False) + "\n"
    (HERE / "signals.json").write_text(output, encoding="utf-8")
    print(f"{len(rows)} WAV files, {len(counts)} unique PCM hashes")


if __name__ == "__main__":
    main()
