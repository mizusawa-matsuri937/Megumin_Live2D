"""Build the final bundle directly. --finish reuses WAVs from the validated ZIP."""
import argparse
from array import array
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
import tempfile
import wave
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
WAVS = HERE.parents[4] / "Megumin_Dataset_Verified/colab_bundle/wavs_24k"
REVIEW = HERE.parent / "human_review/round3_human_reviewed_691.jsonl"
ASSETS = HERE / "assets.zip"
INDEX = HERE / "wav_index.jsonl"
PAYLOAD = HERE / "payload"
FINAL = HERE.parent / "Megumin_Qwen3_Colab.zip"
PREFIX = "/content/megumin_data/"
RATE = 24000
SPLITS = {"NEW_016": 2, "NEW_608": 3}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(path, count):
    records = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        uid = row["uid"]
        require(re.fullmatch(r"(NEW|OLD)_[0-9]{3}(_[abc])?", uid)
                and uid not in records, f"{path}: invalid or duplicate UID {uid}")
        records[uid] = row
    require(len(records) == count, f"{path}: found {len(records)}, expected {count}")
    return records


def selection():
    reviewed = rows(REVIEW, 691)
    require(all(r["verified"] is True for r in reviewed.values()), "Unverified rows")
    kept = {k: v for k, v in reviewed.items() if v["emotion"] != "drop"}
    require(len(kept) == 661 and SPLITS.keys() <= kept.keys(), "Unexpected drop list")
    clips = rows(HERE / "segments.jsonl", 5)
    for src, count in SPLITS.items():
        start = 0
        for letter in "abc"[:count]:
            uid = f"{src}_{letter}"
            part = clips[uid]
            require(part["source"] == src and part["start_sample"] == start
                    and part["end_sample"] > start, f"{uid}: invalid sample interval")
            start = part["end_sample"]
    targets = (kept.keys() - SPLITS.keys()) | clips.keys()
    require(len(targets) == 664, "Expected 664 WAVs")
    return kept, clips, sorted(targets)


def read_wav(path):
    data = path.read_bytes()
    with wave.open(io.BytesIO(data), "rb") as wav:
        require(wav.getparams()[:3] == (1, 2, RATE) and wav.getcomptype() == "NONE",
                f"{path}: expected 24 kHz mono PCM16")
        frames = wav.getnframes()
        pcm = wav.readframes(frames + 1)
    require(frames > 0 and len(pcm) == 2 * frames, f"{path}: empty or truncated")
    return data, pcm


def check_duration(uid, pcm, record):
    # The review table rounds seconds to three decimal places.
    require(abs(len(pcm) // 2 - round(record["duration_s"] * 1000) * 24) <= 12,
            f"{uid}: duration mismatch")


def metadata(uid, data, pcm):
    samples = array("h", pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    low, high = min(samples), max(samples)
    require(low != high, f"{uid}: silent or DC-only audio")
    peak = max(abs(low), abs(high))
    rms = math.sqrt(sum(x * x for x in samples) / len(samples))
    return dict(uid=uid, frames=len(samples), sha256=hashlib.sha256(data).hexdigest(),
                peak_dbfs=round(20 * math.log10(peak / 32768), 6),
                rms_dbfs=round(20 * math.log10(rms / 32768), 6))


def put(archive, name, data):
    # Fixed timestamps and permissions keep the ZIP independent of source mtimes.
    info = ZipInfo(name)
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data, compress_type=ZIP_DEFLATED)


def references(obj):
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in ("audio", "ref_audio"):
                yield key, value
            else:
                yield from references(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from references(value)


def verify(path, index, extra):
    expected = {f"wavs_24k/{uid}.wav": row["sha256"] for uid, row in index.items()}
    require(len(expected) == 664 and len(set(expected.values())) == 664,
            "Wrong WAV count or duplicate WAV hash")
    refs = 0
    with ZipFile(path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and set(names) == expected.keys() | extra,
                "Missing, duplicate or unexpected ZIP paths")
        for name, digest in expected.items():
            require(archive.getinfo(name).compress_type == ZIP_DEFLATED
                    and hashlib.sha256(archive.read(name)).hexdigest() == digest,
                    f"{name}: wrong compression or SHA-256 mismatch")
        for name in sorted(extra):
            if name.lower().endswith(".jsonl"):
                for n, line in enumerate(archive.read(name).splitlines(), 1):
                    for key, value in references(json.loads(line)):
                        require(isinstance(value, str) and value.startswith(PREFIX)
                                and value[len(PREFIX):] in expected,
                                f"{name}:{n}: invalid {key} path {value!r}")
                        refs += 1
        bad = archive.testzip()
        require(bad is None, f"CRC failure: {bad}")
    return refs


def build(tmp):
    kept, clips, targets = selection()
    originals = {}
    for src in SPLITS:
        _, pcm = read_wav(WAVS / f"{src}.wav")
        check_duration(src, pcm, kept[src])
        require(max(c["end_sample"] for c in clips.values() if c["source"] == src)
                == len(pcm) // 2, f"{src}: incomplete split")
        originals[src] = pcm
    index = {}
    seen = {}
    with ZipFile(tmp, "w") as archive:
        for uid in targets:
            if uid in clips:
                data, pcm = read_wav(HERE / "clips" / f"{uid}.wav")
                c = clips[uid]
                source = originals[c["source"]]
                require(pcm == source[2*c["start_sample"]:2*c["end_sample"]],
                        f"{uid}: split PCM mismatch")
            else:
                data, pcm = read_wav(WAVS / f"{uid}.wav")
                check_duration(uid, pcm, kept[uid])
            digest = hashlib.sha256(pcm).hexdigest()
            require(digest not in seen, f"{uid}: duplicate PCM of {seen.get(digest)}")
            seen[digest] = uid
            index[uid] = metadata(uid, data, pcm)
            put(archive, f"wavs_24k/{uid}.wav", data)
    verify(tmp, index, set())
    INDEX.write_text("".join(json.dumps(r) + "\n" for r in index.values()), encoding="utf-8")
    frames = [r["frames"] for r in index.values()]
    print(f"{len(index)} WAVs, {sum(frames)} frames, {sum(frames)/RATE:.6f} s, "
          f"range {min(frames)/RATE:.6f}–{max(frames)/RATE:.6f} s, SHA-256 and CRC OK")
    for field in ("peak_dbfs", "rms_dbfs"):
        levels = [r[field] for r in index.values()]
        print(f"{field}: {min(levels)} to {max(levels)}")


def finish(tmp, reuse=True):
    index = rows(INDEX, 664)
    require(sorted(index) == selection()[2], "Index does not match selection")
    files = {}
    for path in sorted(PAYLOAD.rglob("*")):
        require(not path.is_symlink(), f"Payload symlink: {path}")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix!=".pyc":
            name = path.relative_to(PAYLOAD).as_posix()
            require(not name.startswith("wavs_24k/"), f"Reserved path: {name}")
            files[name] = path
    require(files, "Missing or empty payload")
    if reuse:
        source = FINAL if FINAL.is_file() else ASSETS
        with ZipFile(source) as src, ZipFile(tmp, "w") as dst:
            for uid, record in sorted(index.items()):
                name = f"wavs_24k/{uid}.wav"
                data = src.read(name)
                require(hashlib.sha256(data).hexdigest() == record["sha256"], name)
                put(dst, name, data)
    with ZipFile(tmp, "a") as archive:
        for name, path in files.items():
            put(archive, name, path.read_bytes())
    refs = verify(tmp, index, set(files))
    tmp.replace(FINAL)
    print(f"{FINAL}: 664 WAVs, {len(files)} payload files, {refs} references, SHA-256 and CRC OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--finish", action="store_true", help="append payload and verify final ZIP")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=HERE) as scratch:
        staging = Path(scratch) / "pending.zip"
        if not args.finish:
            build(staging)
        finish(staging, reuse=args.finish)
