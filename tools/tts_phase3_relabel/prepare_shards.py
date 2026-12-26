#!/usr/bin/env python3
"""Prepare blind audio listening shards for Megumin 691-clip emotion relabeling."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSV_PATH = ROOT / "Megumin_Dataset_Verified" / "train_clean_dedup.csv"
WAV_DIR = ROOT / "Megumin_Dataset_Verified" / "colab_bundle" / "wavs_24k"
OUT_DIR = ROOT / "tools" / "tts_phase3_relabel"
INPUTS_DIR = OUT_DIR / "inputs"
SHARDS_DIR = OUT_DIR / "shards"

NUM_SHARDS = 23
SMOKE_UIDS = ["OLD_001", "NEW_246", "NEW_504"]


def main() -> None:
    INPUTS_DIR.mkdir(parents=True, exist_ok=True)
    SHARDS_DIR.mkdir(parents=True, exist_ok=True)

    rows = []
    seen = set()
    missing_wavs = []

    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            uid = row["uid"].strip()
            assert uid, "Empty uid found"
            assert uid not in seen, f"Duplicate uid: {uid}"
            seen.add(uid)

            wav_path = WAV_DIR / f"{uid}.wav"
            if not wav_path.is_file() or wav_path.stat().st_size == 0:
                missing_wavs.append(str(wav_path))

            duration_s = round(float(row["duration_s"]), 3)
            transcript_ja = row["transcript_ja"].strip()
            assert transcript_ja, f"Empty transcript_ja for {uid}"

            # Strictly strip old label columns (emotion, note, user_mood_hint, verified_by_model, etc.)
            rows.append(
                {
                    "uid": uid,
                    "wav_path": str(wav_path),
                    "duration_s": duration_s,
                    "transcript_ja": transcript_ja,
                }
            )

    assert len(rows) == 691, f"Expected 691 rows, got {len(rows)}"
    assert not missing_wavs, f"Missing wav files ({len(missing_wavs)}): {missing_wavs[:5]}"

    # Split into 23 shards (~30 items each: first 1 shard gets 31, remaining 22 get 30)
    base, rem = divmod(len(rows), NUM_SHARDS)
    idx = 0
    shard_counts = []
    for s in range(NUM_SHARDS):
        size = base + (1 if s < rem else 0)
        chunk = rows[idx : idx + size]
        idx += size
        shard_path = INPUTS_DIR / f"shard_{s:02d}.json"
        with shard_path.open("w", encoding="utf-8") as f:
            json.dump(chunk, f, ensure_ascii=False, indent=2)
        shard_counts.append((f"shard_{s:02d}", len(chunk), chunk[0]["uid"], chunk[-1]["uid"]))

    assert idx == len(rows)

    # Prepare smoke_3.json
    by_uid = {r["uid"]: r for r in rows}
    smoke_items = []
    for uid in SMOKE_UIDS:
        assert uid in by_uid, f"Smoke uid {uid} not found in CSV"
        smoke_items.append(by_uid[uid])

    smoke_path = INPUTS_DIR / "smoke_3.json"
    with smoke_path.open("w", encoding="utf-8") as f:
        json.dump(smoke_items, f, ensure_ascii=False, indent=2)

    total_dur = sum(r["duration_s"] for r in rows)
    print(f"Prepared {len(rows)} rows (total {total_dur:.1f}s / {total_dur/60:.2f}min) into {NUM_SHARDS} shards.")
    print(f"All 691 wavs verified in {WAV_DIR}.")
    print(f"Smoke sample ({len(smoke_items)}): {[x['uid'] for x in smoke_items]} -> {smoke_path}")
    print(f"First shard: {shard_counts[0]}, Last shard: {shard_counts[-1]}")


if __name__ == "__main__":
    main()
