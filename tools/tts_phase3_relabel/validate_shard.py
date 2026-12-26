#!/usr/bin/env python3
"""Validate one or more shard JSONL files against their input shard JSON files."""

import json
import sys
from pathlib import Path

EMOTIONS = {
    "neutral",
    "happy",
    "proud",
    "angry",
    "sad",
    "shy",
    "surprised",
    "excited",
    "drop",
}
INTENSITIES = {"low", "mid", "high"}
FLAVORS = {
    "default",
    "gentle",
    "smug",
    "serious",
    "doubt",
    "puzzle",
    "wry",
    "bluff",
    "sulk",
    "fierce",
    "flustered",
    "chant",
    "exhausted",
}
FLAGS = {
    "ok",
    "imitation",
    "singing",
    "clipping",
    "bgm",
    "multi_speaker",
    "laughter",
    "sigh",
    "breathy",
    "stutter",
    "whisper",
    "shouting",
    "crying",
    "exasperated",
    "transcript_mismatch",
}
REQUIRED_KEYS = {
    "uid",
    "emotion",
    "intensity",
    "flavor_hint",
    "instruct",
    "flags",
    "confidence",
    "neutral_anchor_candidate",
    "acoustic_note",
}


def allowed_instructs(emotion: str, flavor: str) -> set[str]:
    if emotion == "drop":
        return {""}
    if flavor == "exhausted":
        return {"Exhausted, weak, breathy, and slow voice."}
    if flavor == "gentle" and emotion in {"neutral", "happy", "sad"}:
        return {"Warm, gentle, and reassuring soft voice."}
    if emotion == "neutral":
        if flavor in {"serious", "doubt"}:
            return {
                "Calm, serious, and focused tone.",
                "Calm, steady, natural conversational tone.",
            }
        return {"Calm, steady, natural conversational tone."}
    if emotion == "happy":
        return {"Cheerful, bright, and lively tone."}
    if emotion == "proud":
        return {"Confident, smug, and boastful tone."}
    if emotion == "angry":
        if flavor == "sulk":
            return {"Pouty, annoyed, and complaining tone."}
        if flavor == "fierce":
            return {"Low, sharp, stern, and intimidating tone."}
        return {"Sharp, indignant, and angry tone."}
    if emotion == "sad":
        return {"Soft, downcast, and sad tone."}
    if emotion == "shy":
        return {"Shy, hesitant, and slightly flustered soft voice."}
    if emotion == "surprised":
        return {"Startled, surprised, and quick-paced tone."}
    if emotion == "excited":
        return {"Very excited, dramatic, and energetic shouting tone."}
    return set()


def validate_pair(input_json: Path, output_jsonl: Path) -> list[str]:
    errors: list[str] = []
    if not input_json.is_file():
        return [f"Missing input file: {input_json}"]
    if not output_jsonl.is_file():
        return [f"Missing output file: {output_jsonl}"]

    expected_items = json.loads(input_json.read_text(encoding="utf-8"))
    expected_by_uid = {x["uid"]: x for x in expected_items}
    seen_uids = set()

    lines = [ln for ln in output_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()]
    for idx, line in enumerate(lines, 1):
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as e:
            errors.append(f"{output_jsonl.name}:L{idx} invalid JSON: {e}")
            continue
        if not isinstance(rec, dict):
            errors.append(f"{output_jsonl.name}:L{idx} not a JSON object")
            continue

        missing_k = REQUIRED_KEYS - set(rec.keys())
        extra_k = set(rec.keys()) - REQUIRED_KEYS
        if missing_k or extra_k:
            errors.append(f"{output_jsonl.name}:L{idx} key mismatch missing={missing_k} extra={extra_k}")
            continue

        uid = rec["uid"]
        if uid not in expected_by_uid:
            errors.append(f"{output_jsonl.name}:L{idx} unexpected uid={uid}")
            continue
        if uid in seen_uids:
            errors.append(f"{output_jsonl.name}:L{idx} duplicate uid={uid}")
            continue
        seen_uids.add(uid)

        emo = rec["emotion"]
        if emo not in EMOTIONS:
            errors.append(f"{uid}: invalid emotion={emo!r}")
        inten = rec["intensity"]
        if inten not in INTENSITIES:
            errors.append(f"{uid}: invalid intensity={inten!r}")
        flav = rec["flavor_hint"]
        if flav not in FLAVORS:
            errors.append(f"{uid}: invalid flavor_hint={flav!r}")

        if emo in EMOTIONS and flav in FLAVORS:
            valid_inst = allowed_instructs(emo, flav)
            if rec["instruct"] not in valid_inst:
                errors.append(
                    f"{uid}: instruct={rec['instruct']!r} not in expected {sorted(valid_inst)} for ({emo}, {flav})"
                )

        flags = rec["flags"]
        if not isinstance(flags, list) or not flags:
            errors.append(f"{uid}: flags must be non-empty list, got {flags!r}")
        else:
            bad_flags = [fl for fl in flags if fl not in FLAGS]
            if bad_flags:
                errors.append(f"{uid}: invalid flags={bad_flags!r}")
            if "ok" in flags and len(flags) > 1:
                errors.append(f"{uid}: 'ok' combined with other flags={flags!r}")
            if len(flags) != len(set(flags)):
                errors.append(f"{uid}: duplicate flags={flags!r}")

        conf = rec["confidence"]
        if not isinstance(conf, (int, float)) or isinstance(conf, bool) or not (0.0 <= float(conf) <= 1.0):
            errors.append(f"{uid}: invalid confidence={conf!r}")

        nac = rec["neutral_anchor_candidate"]
        if not isinstance(nac, bool):
            errors.append(f"{uid}: neutral_anchor_candidate not bool: {nac!r}")
        elif nac:
            dur = float(expected_by_uid[uid]["duration_s"])
            if not (emo == "neutral" and flav == "default" and 3.0 <= dur <= 6.0):
                errors.append(
                    f"{uid}: neutral_anchor_candidate=true violates rule (emo={emo}, flav={flav}, dur={dur})"
                )

        note = rec["acoustic_note"]
        if not isinstance(note, str) or not note.strip():
            errors.append(f"{uid}: empty acoustic_note")
        elif len(note.strip()) > 40:
            errors.append(f"{uid}: acoustic_note too long ({len(note.strip())} chars): {note!r}")

    missing_uids = [x["uid"] for x in expected_items if x["uid"] not in seen_uids]
    if missing_uids:
        errors.append(f"{output_jsonl.name}: missing {len(missing_uids)} uids: {missing_uids[:10]}")

    return errors


def main() -> None:
    if len(sys.argv) < 3 or len(sys.argv) % 2 != 1:
        print("Usage: validate_shard.py <input.json> <output.jsonl> [<input2.json> <output2.jsonl> ...]")
        sys.exit(2)

    all_errors = []
    for i in range(1, len(sys.argv), 2):
        inp = Path(sys.argv[i])
        out = Path(sys.argv[i + 1])
        errs = validate_pair(inp, out)
        if errs:
            all_errors.extend(errs)
            print(f"[FAIL] {out.name}: {len(errs)} error(s)")
            for e in errs[:20]:
                print("  -", e)
        else:
            n = len(json.loads(inp.read_text(encoding="utf-8")))
            print(f"[OK]   {out.name}: {n}/{n} valid")

    if all_errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
