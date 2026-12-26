#!/usr/bin/env python3
"""Merge all 23 shards, strictly validate 691/691 records, detect near-duplicates,
and output merged_691.jsonl, merged_691.csv (UTF-8 BOM), review_data.js, and summary_report.md."""

import csv
import difflib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from validate_shard import allowed_instructs, validate_pair

ROOT = Path(__file__).resolve().parents[2]
CSV_PATH = ROOT / "Megumin_Dataset_Verified" / "train_clean_dedup.csv"
OUT_DIR = ROOT / "tools" / "tts_phase3_relabel"
INPUTS_DIR = OUT_DIR / "inputs"
SHARDS_DIR = OUT_DIR / "shards"

NUM_SHARDS = 23
EMOTION_ORDER = [
    "neutral",
    "happy",
    "proud",
    "angry",
    "sad",
    "shy",
    "surprised",
    "excited",
    "drop",
]
SMALL_CLASSES = {"sad", "shy", "surprised"}

OLD_EMOTION_COMPAT = {
    "Neutral": {"neutral"},
    "happy": {"happy"},
    "gentle": {"happy", "neutral"},
    "shy": {"shy"},
    "Tired": {"sad"},
    "Excited_Explosion": {"excited"},
    "Focused": {"neutral", "proud"},
    "Tsundere": {"angry"},
    "Other": set(),
}

PUNCT_RE = re.compile(r"[\s　、。！？!?…・「」『』（）()—―ー～~,.，．\"'’‘:：;；]+")


def norm_ja(text: str) -> str:
    return PUNCT_RE.sub("", text.strip())


def find_near_duplicates(records: list[dict], threshold: float = 0.80) -> list[dict]:
    normed = [(r["uid"], norm_ja(r["transcript_ja"]), r["transcript_ja"], r["duration_s"], r["emotion"]) for r in records]
    pairs = []
    n = len(normed)
    for i in range(n):
        u1, s1, t1, d1, e1 = normed[i]
        if len(s1) < 5:
            continue
        for j in range(i + 1, n):
            u2, s2, t2, d2, e2 = normed[j]
            if len(s2) < 5:
                continue
            # Quick length-ratio filter
            min_len, max_len = (len(s1), len(s2)) if len(s1) <= len(s2) else (len(s2), len(s1))
            if min_len / max_len < 0.65 and not (min_len >= 10 and (s1 in s2 or s2 in s1)):
                continue
            ratio = difflib.SequenceMatcher(None, s1, s2).ratio()
            is_sub = min_len >= 12 and (s1 in s2 or s2 in s1)
            if ratio >= threshold or is_sub:
                pairs.append(
                    {
                        "uid_a": u1,
                        "uid_b": u2,
                        "ratio": round(ratio, 3),
                        "contained": is_sub,
                        "dur_a": d1,
                        "dur_b": d2,
                        "emo_a": e1,
                        "emo_b": e2,
                        "text_a": t1,
                        "text_b": t2,
                    }
                )
    pairs.sort(key=lambda x: (-x["ratio"], x["uid_a"], x["uid_b"]))
    return pairs


def main() -> None:
    # 1. Validate every single shard strictly
    all_errors = []
    shard_records: dict[str, dict] = {}
    for s in range(NUM_SHARDS):
        inp = INPUTS_DIR / f"shard_{s:02d}.json"
        out = SHARDS_DIR / f"shard_{s:02d}.jsonl"
        errs = validate_pair(inp, out)
        if errs:
            all_errors.extend(errs)
            print(f"[FAIL] shard_{s:02d}: {len(errs)} error(s)")
            for e in errs[:10]:
                print("  -", e)
        else:
            for line in out.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                uid = rec["uid"]
                assert uid not in shard_records, f"Cross-shard duplicate uid: {uid}"
                shard_records[uid] = rec

    if all_errors:
        raise SystemExit(f"Validation failed with {len(all_errors)} total error(s).")

    # 2. Load original CSV metadata and join back in exact CSV order
    orig_rows = []
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            orig_rows.append(row)

    assert len(orig_rows) == 691, f"Expected 691 CSV rows, got {len(orig_rows)}"
    assert len(shard_records) == 691, f"Expected 691 labeled records, got {len(shard_records)}"
    assert set(r["uid"] for r in orig_rows) == set(shard_records.keys()), "UID set mismatch!"

    merged = []
    for row in orig_rows:
        uid = row["uid"].strip()
        lbl = shard_records[uid]
        dur = round(float(row["duration_s"]), 3)
        old_emo = row["emotion"].strip()
        old_note = row["note"].strip()
        transcript_ja = row["transcript_ja"].strip()
        rel_path = row["rel_path"].strip()

        # Re-assert strict schema invariants after join
        assert lbl["instruct"] in allowed_instructs(lbl["emotion"], lbl["flavor_hint"]), (
            f"{uid}: instruct mismatch {lbl['instruct']!r}"
        )
        if lbl["neutral_anchor_candidate"]:
            assert lbl["emotion"] == "neutral" and lbl["flavor_hint"] == "default" and 3.0 <= dur <= 6.0, (
                f"{uid}: invalid neutral_anchor_candidate"
            )
        assert lbl["acoustic_note"].strip(), f"{uid}: empty acoustic_note"

        old_mismatch = lbl["emotion"] not in OLD_EMOTION_COMPAT.get(old_emo, set())
        merged.append(
            {
                "uid": uid,
                "emotion": lbl["emotion"],
                "intensity": lbl["intensity"],
                "flavor_hint": lbl["flavor_hint"],
                "instruct": lbl["instruct"],
                "flags": lbl["flags"],
                "confidence": round(float(lbl["confidence"]), 2),
                "neutral_anchor_candidate": bool(lbl["neutral_anchor_candidate"]),
                "acoustic_note": lbl["acoustic_note"].strip(),
                "old_emotion": old_emo,
                "old_note": old_note,
                "transcript_ja": transcript_ja,
                "duration_s": dur,
                "rel_path": rel_path,
                "old_mismatch": old_mismatch,
            }
        )

    # 3. Near-duplicate detection
    dup_pairs = find_near_duplicates(merged, threshold=0.80)
    dup_map: dict[str, list[dict]] = defaultdict(list)
    for p in dup_pairs:
        dup_map[p["uid_a"]].append({"uid": p["uid_b"], "ratio": p["ratio"], "contained": p["contained"]})
        dup_map[p["uid_b"]].append({"uid": p["uid_a"], "ratio": p["ratio"], "contained": p["contained"]})

    for rec in merged:
        dups = dup_map.get(rec["uid"], [])
        rec["near_dups"] = dups
        reasons = []
        if rec["confidence"] < 0.75:
            reasons.append("low_conf")
        if rec["flags"] != ["ok"]:
            reasons.append("non_ok_flag")
        if rec["emotion"] == "drop":
            reasons.append("drop")
        if rec["old_mismatch"]:
            reasons.append("old_mismatch")
        if rec["emotion"] in SMALL_CLASSES:
            reasons.append("small_class")
        if dups:
            reasons.append("near_dup")
        rec["priority_reasons"] = reasons

    # 4. Write merged_691.jsonl
    jsonl_path = OUT_DIR / "merged_691.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as f:
        for rec in merged:
            export_rec = {
                "uid": rec["uid"],
                "emotion": rec["emotion"],
                "intensity": rec["intensity"],
                "flavor_hint": rec["flavor_hint"],
                "instruct": rec["instruct"],
                "flags": rec["flags"],
                "confidence": rec["confidence"],
                "neutral_anchor_candidate": rec["neutral_anchor_candidate"],
                "acoustic_note": rec["acoustic_note"],
                "old_emotion": rec["old_emotion"],
                "old_note": rec["old_note"],
                "transcript_ja": rec["transcript_ja"],
                "duration_s": rec["duration_s"],
                "rel_path": rec["rel_path"],
                "near_dup_with": ",".join(f"{d['uid']}({d['ratio']:.2f})" for d in rec["near_dups"]),
            }
            f.write(json.dumps(export_rec, ensure_ascii=False) + "\n")

    # 5. Write merged_691.csv (UTF-8 BOM)
    csv_out_path = OUT_DIR / "merged_691.csv"
    csv_cols = [
        "uid",
        "emotion",
        "intensity",
        "flavor_hint",
        "instruct",
        "flags",
        "confidence",
        "neutral_anchor_candidate",
        "acoustic_note",
        "old_emotion",
        "old_note",
        "transcript_ja",
        "duration_s",
        "rel_path",
        "near_dup_with",
        "priority_reasons",
    ]
    with csv_out_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=csv_cols)
        w.writeheader()
        for rec in merged:
            w.writerow(
                {
                    "uid": rec["uid"],
                    "emotion": rec["emotion"],
                    "intensity": rec["intensity"],
                    "flavor_hint": rec["flavor_hint"],
                    "instruct": rec["instruct"],
                    "flags": "|".join(rec["flags"]),
                    "confidence": f"{rec['confidence']:.2f}",
                    "neutral_anchor_candidate": str(rec["neutral_anchor_candidate"]).lower(),
                    "acoustic_note": rec["acoustic_note"],
                    "old_emotion": rec["old_emotion"],
                    "old_note": rec["old_note"],
                    "transcript_ja": rec["transcript_ja"],
                    "duration_s": f"{rec['duration_s']:.3f}",
                    "rel_path": rec["rel_path"],
                    "near_dup_with": ",".join(f"{d['uid']}({d['ratio']:.2f})" for d in rec["near_dups"]),
                    "priority_reasons": "|".join(rec["priority_reasons"]),
                }
            )

    # 6. Write review_data.js for zero-dependency review.html
    review_js_path = OUT_DIR / "review_data.js"
    review_payload = {
        "generated_count": len(merged),
        "near_dup_pairs": dup_pairs,
        "records": merged,
    }
    review_js_path.write_text(
        "window.MEGUMIN_REVIEW_DATA = " + json.dumps(review_payload, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )

    # 7. Generate summary_report.md
    total_n = len(merged)
    total_dur = sum(r["duration_s"] for r in merged)

    emo_counts = Counter(r["emotion"] for r in merged)
    emo_durs = defaultdict(float)
    for r in merged:
        emo_durs[r["emotion"]] += r["duration_s"]

    old_emos = sorted(Counter(r["old_emotion"] for r in merged).keys(), key=lambda x: (-Counter(r["old_emotion"] for r in merged)[x], x))
    conf_mat = defaultdict(Counter)
    for r in merged:
        conf_mat[r["old_emotion"]][r["emotion"]] += 1

    # Neutral anchor candidates ranked
    anchors = [r for r in merged if r["neutral_anchor_candidate"]]
    anchors.sort(
        key=lambda r: (
            0 if r["flags"] == ["ok"] else 1,
            -r["confidence"],
            abs(r["duration_s"] - 4.5),
            r["uid"],
        )
    )

    low_conf = sorted([r for r in merged if r["confidence"] < 0.75], key=lambda r: (r["confidence"], r["uid"]))
    non_ok = [r for r in merged if r["flags"] != ["ok"]]
    drops = [r for r in merged if r["emotion"] == "drop"]
    priority_all = [r for r in merged if r["priority_reasons"]]
    priority_core = [
        r
        for r in merged
        if r["confidence"] < 0.75 or r["emotion"] == "drop" or bool(r["near_dups"]) or r["flags"] != ["ok"]
    ]

    flavor_counts = Counter(r["flavor_hint"] for r in merged)
    intensity_counts = Counter(r["intensity"] for r in merged)
    flag_counts = Counter(fl for r in merged for fl in r["flags"])

    md = []
    md.append("# 惠惠（めぐみん）691 条日语 TTS 音频情绪盲听重标汇总报告\n")
    md.append(f"- **总条数**：`{total_n} / 691`（100% 校验通过，无缺失、无重复）")
    md.append(f"- **总时长**：`{total_dur:.1f}s`（`{total_dur/60:.2f}` 分钟）")
    md.append(f"- **有效训练样本（非 `drop`）**：`{total_n - len(drops)}` 条（`{(total_dur - emo_durs['drop'])/60:.2f}` 分钟）")
    md.append(f"- **待优先复核（含低置信/非 ok/drop/新旧变化/小类/疑似重复）**：`{len(priority_all)}` 条")
    md.append(f"- **核心高优复核（低置信 `<0.75` / `drop` / 非 `ok` / 疑似重复）**：`{len(priority_core)}` 条")
    md.append(f"- **`neutral_anchor_candidate` 总数**：`{len(anchors)}` 条\n")

    md.append("## 一、8 种情绪 + `drop` 分布统计\n")
    md.append("| emotion | 条数 | 条数占比 | 总时长 (s) | 总时长 (min) | 时长占比 | 平均时长 (s) |")
    md.append("|---|---:|---:|---:|---:|---:|---:|")
    for e in EMOTION_ORDER:
        c = emo_counts[e]
        d = emo_durs[e]
        avg = (d / c) if c else 0.0
        md.append(f"| `{e}` | {c} | {c/total_n*100:.1f}% | {d:.1f} | {d/60:.2f} | {d/total_dur*100:.1f}% | {avg:.2f} |")
    md.append(f"| **合计** | **{total_n}** | **100.0%** | **{total_dur:.1f}** | **{total_dur/60:.2f}** | **100.0%** | **{total_dur/total_n:.2f}** |\n")

    md.append("### 辅助维度概览")
    md.append("- **intensity**：" + "、".join(f"`{k}`: {intensity_counts[k]}" for k in ["low", "mid", "high"]))
    md.append(
        "- **flavor_hint**："
        + "、".join(f"`{k}`: {v}" for k, v in flavor_counts.most_common())
    )
    md.append(
        "- **flags**："
        + "、".join(f"`{k}`: {v}" for k, v in flag_counts.most_common())
        + "\n"
    )

    md.append("## 二、`old_emotion -> new_emotion` 混淆矩阵\n")
    header = "| old \\\\ new | " + " | ".join(f"`{e}`" for e in EMOTION_ORDER) + " | 合计 |"
    sep = "|---|" + "---:|" * (len(EMOTION_ORDER) + 1)
    md.append(header)
    md.append(sep)
    for oe in old_emos:
        row_total = sum(conf_mat[oe].values())
        vals = " | ".join(str(conf_mat[oe][ne]) if conf_mat[oe][ne] else "·" for ne in EMOTION_ORDER)
        md.append(f"| `{oe}` | {vals} | **{row_total}** |")
    col_vals = " | ".join(f"**{emo_counts[ne]}**" for ne in EMOTION_ORDER)
    md.append(f"| **合计** | {col_vals} | **{total_n}** |\n")

    md.append(f"## 三、Top 10 `neutral_anchor_candidate`（共 {len(anchors)} 条候选）\n")
    md.append("| 排名 | uid | 时长 (s) | conf | old_emotion | flags | acoustic_note | transcript_ja |")
    md.append("|---:|---|---:|---:|---|---|---|---|")
    for idx, r in enumerate(anchors[:10], 1):
        md.append(
            f"| {idx} | `{r['uid']}` | {r['duration_s']:.2f} | {r['confidence']:.2f} | `{r['old_emotion']}` | `{','.join(r['flags'])}` | {r['acoustic_note']} | {r['transcript_ja']} |"
        )
    md.append("")

    md.append(f"## 四、`drop` 异常样本清单（共 {len(drops)} 条）\n")
    if drops:
        md.append("| uid | 时长 (s) | conf | old_emotion | flags | acoustic_note | transcript_ja |")
        md.append("|---|---:|---:|---|---|---|---|")
        for r in drops:
            md.append(
                f"| `{r['uid']}` | {r['duration_s']:.2f} | {r['confidence']:.2f} | `{r['old_emotion']}` | `{','.join(r['flags'])}` | {r['acoustic_note']} | {r['transcript_ja']} |"
            )
    else:
        md.append("（无 `drop` 样本）")
    md.append("")

    md.append(f"## 五、低置信度样本清单（`confidence < 0.75`，共 {len(low_conf)} 条）\n")
    if low_conf:
        md.append("| uid | emotion | flavor | conf | old_emotion | flags | acoustic_note | transcript_ja |")
        md.append("|---|---|---|---:|---|---|---|---|")
        for r in low_conf:
            md.append(
                f"| `{r['uid']}` | `{r['emotion']}` | `{r['flavor_hint']}` | {r['confidence']:.2f} | `{r['old_emotion']}` | `{','.join(r['flags'])}` | {r['acoustic_note']} | {r['transcript_ja']} |"
            )
    else:
        md.append("（无 `confidence < 0.75` 样本）")
    md.append("")

    md.append(f"## 六、近似重复台词对（相似度 ≥ 0.80 或长句包含，共 {len(dup_pairs)} 对）\n")
    if dup_pairs:
        md.append("| uid_a | uid_b | 相似度 | emo_a / emo_b | dur_a / dur_b | transcript_a / transcript_b |")
        md.append("|---|---|---:|---|---|---|")
        for p in dup_pairs:
            tag = " (包含)" if p["contained"] and p["ratio"] < 0.80 else ""
            md.append(
                f"| `{p['uid_a']}` | `{p['uid_b']}` | {p['ratio']:.3f}{tag} | `{p['emo_a']}` / `{p['emo_b']}` | {p['dur_a']:.2f}s / {p['dur_b']:.2f}s | {p['text_a']} `<br>` {p['text_b']} |"
            )
    else:
        md.append("（未检出近似重复台词对）")
    md.append("")

    md.append(f"## 七、全部非 `ok` flags 样本清单（共 {len(non_ok)} 条）\n")
    if non_ok:
        md.append("| uid | emotion | flavor | conf | flags | acoustic_note |")
        md.append("|---|---|---|---:|---|---|")
        for r in non_ok:
            md.append(
                f"| `{r['uid']}` | `{r['emotion']}` | `{r['flavor_hint']}` | {r['confidence']:.2f} | `{','.join(r['flags'])}` | {r['acoustic_note']} |"
            )
    else:
        md.append("（无非 `ok` 标记样本）")
    md.append("")

    report_path = OUT_DIR / "summary_report.md"
    report_path.write_text("\n".join(md), encoding="utf-8")

    print(f"SUCCESS: Merged and validated {total_n}/691 records.")
    print(f"  - {jsonl_path}")
    print(f"  - {csv_out_path}")
    print(f"  - {review_js_path}")
    print(f"  - {report_path}")
    print("Emotion counts:", dict(emo_counts))
    print(
        f"Highlights: drops={len(drops)}, low_conf={len(low_conf)}, non_ok={len(non_ok)}, "
        f"anchors={len(anchors)}, near_dup_pairs={len(dup_pairs)}, priority_core={len(priority_core)}, priority_all={len(priority_all)}"
    )


if __name__ == "__main__":
    main()
