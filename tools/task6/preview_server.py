#!/usr/bin/env python3
"""Independent read-only Live2D inspection server for Task 6 (default 127.0.0.1:8796).

Strictly stdlib-only (compatible with Python 3.12 and Python 3.14 without numpy/PIL),
loopback-only, read-only (GET/HEAD), hard-refuses production ports 8790 and 18761,
and enforces an exact route whitelist with path-traversal and symlink containment guards.
"""

import argparse
import importlib.util
import json
import os
import pathlib
import signal
import struct
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

THIS_FILE = pathlib.Path(__file__).resolve()
TOOLS_TASK6_DIR = THIS_FILE.parent
WORKSPACE_DIR = TOOLS_TASK6_DIR.parent.parent
STUDIO_DIR = WORKSPACE_DIR / "Megumin_Live2D_Studio"
CLASSIFIED_MEGUMIN_DIR = WORKSPACE_DIR / "classified" / "Megumin"
PREVIEW_DIR = TOOLS_TASK6_DIR / "preview"
VENDOR_DIR = STUDIO_DIR / "vendor"
BASELINE_DIR = STUDIO_DIR / "data" / "backups" / "task6_baseline"
REVIEW_DIR = STUDIO_DIR / "data" / "task6_review"

PREVIEW_DIR_REAL = os.path.realpath(str(PREVIEW_DIR))
VENDOR_DIR_REAL = os.path.realpath(str(VENDOR_DIR))
BASELINE_DIR_REAL = os.path.realpath(str(BASELINE_DIR))
REVIEW_DIR_REAL = os.path.realpath(str(REVIEW_DIR))
CLASSIFIED_MEGUMIN_REAL = os.path.realpath(str(CLASSIFIED_MEGUMIN_DIR))

FORBIDDEN_PORTS = frozenset({8790, 18761})
ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
ALLOWED_VENDOR_FILES = frozenset(
    {
        "live2dcubismcore.min.js",
        "pixi.min.js",
        "cubism4.min.js",
    }
)
ALLOWED_PREVIEW_EXTS = frozenset({".html", ".mjs", ".css"})
ALLOWED_MODEL_SUFFIXES = (
    ".moc3",
    ".model3.json",
    ".physics3.json",
    ".motion3.json",
    ".png",
)

FLOOR_TARGET_Y = -1798.0
FLOOR_BAND = [-1813.0, -1783.0]

PATCHED_MODEL_IDS = frozenset(
    {
        "Megumin_Standard",
        "Megumin_No_Hat_or_Cape",
        "Megumin_Standard_Eyepatch",
        "Megumin_Standard_BeastEars_Variant",
        "Megumin_Winter_Outfit",
        "Megumin_Swimsuit",
        "Megumin_Bath",
        "Megumin_New_Year_Kimono",
    }
)

NATIVE5_MODEL_IDS = frozenset(
    {
        "Megumin_Pajamas",
        "Megumin_Cafe_Worker",
        "Megumin_Evening_Dress_Star_Show",
        "Megumin_Legendary_Adventurer",
        "Megumin_Maid_Matching_Pose",
    }
)

MAID_MODEL_ID = "Megumin_Maid_Matching_Pose"
MAID_ARTMESH240_DO_OFFSET = 0x14E1C
MAID_ARTMESH240_ORIG_DO = 710.0
MAID_ARTMESH240_FIXED_DO = 810.0


def _load_motion_adapt():
    adapt_path = TOOLS_TASK6_DIR / "motion_adapt.py"
    spec = importlib.util.spec_from_file_location("task6_motion_adapt", str(adapt_path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load sibling motion adapter: {adapt_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_MOTION_ADAPT_MOD = _load_motion_adapt()
normalize_motion_dict = _MOTION_ADAPT_MOD.normalize_motion_dict


def patch_maid_moc3_in_memory(raw_bytes):
    """Apply verified 4-byte Maid ArtMesh240 kf1 drawOrder fix (710.0 -> 810.0) in memory only."""
    if len(raw_bytes) < MAID_ARTMESH240_DO_OFFSET + 4:
        raise ValueError("Maid .moc3 shorter than expected ArtMesh240 drawOrder offset")
    orig = struct.unpack_from("<f", raw_bytes, MAID_ARTMESH240_DO_OFFSET)[0]
    if abs(orig - MAID_ARTMESH240_ORIG_DO) > 1e-6:
        raise ValueError(
            f"Unexpected Maid ArtMesh240 drawOrder at 0x{MAID_ARTMESH240_DO_OFFSET:x}: "
            f"{orig} != {MAID_ARTMESH240_ORIG_DO}"
        )
    buf = bytearray(raw_bytes)
    struct.pack_into("<f", buf, MAID_ARTMESH240_DO_OFFSET, MAID_ARTMESH240_FIXED_DO)
    return bytes(buf)

PART_FOOT_MESHES = {
    "Megumin_Standard": ["ArtMesh27", "ArtMesh63"],
    "Megumin_No_Hat_or_Cape": ["ArtMesh27", "ArtMesh63"],
    "Megumin_Standard_Eyepatch": ["ArtMesh27", "ArtMesh63"],
    "Megumin_Standard_BeastEars_Variant": ["ArtMesh27", "ArtMesh63"],
    "Megumin_School_Outfit": ["ArtMesh27", "ArtMesh63"],
    "Megumin_Winter_Outfit": ["ArtMesh27", "ArtMesh57"],
    "Megumin_Swimsuit": ["ArtMesh27", "ArtMesh33"],
    "Megumin_Bath": ["ArtMesh27", "ArtMesh63"],
    "Megumin_New_Year_Kimono": ["ArtMesh208", "ArtMesh209", "ArtMesh210"],
}

CATEGORY_LABELS = {
    "01_Standard_Variants": "常服与变体",
    "02_Casual_Seasonal": "日常与季节",
    "03_Event_Limited": "活动与限定",
}

MODEL_LABELS = {
    "Megumin_Standard": "标准冒险者常服",
    "Megumin_No_Hat_or_Cape": "无帽无披风常服",
    "Megumin_Standard_Eyepatch": "眼罩常服",
    "Megumin_Standard_BeastEars_Variant": "兽耳常服",
    "Megumin_Winter_Outfit": "冬装（W2 雪地靴）",
    "Megumin_Swimsuit": "泳装（赤脚）",
    "Megumin_Bath": "浴巾（赤脚）",
    "Megumin_New_Year_Kimono": "新年和服（白足袋+草履）",
    "Megumin_School_Outfit": "红魔校服（验收基准）",
    "Megumin_Pajamas": "睡衣（原生全身）",
    "Megumin_Cafe_Worker": "咖啡店员（原生全身）",
    "Megumin_Evening_Dress_Star_Show": "晚礼服（原生全身）",
    "Megumin_Legendary_Adventurer": "传说冒险者（原生全身）",
    "Megumin_Maid_Matching_Pose": "哥特女仆（原生全身）",
}

MOTION_LABELS = {
    "00_Wait_01": "待机呼吸",
    "00_Happy_01": "开心 01",
    "00_Happy_02": "开心 02",
    "00_Excite_01": "兴奋 01",
    "00_Excite_02": "兴奋 02 (兽耳)",
    "00_Pride_01": "得意自豪",
    "00_Appeal_01": "展示自我",
    "00_Skill_01": "爆炎咏唱 01",
    "00_Skill_02": "爆裂虚脱 02",
    "00_Anger_01": "生气 01",
    "00_Anger_02": "气鼓鼓 02",
    "00_Anger_03": "爆发怒气 03",
    "00_Cry_01": "委屈哭泣",
    "00_Sad_01": "难过失落",
    "00_Shame_01": "害羞脸红",
    "00_Surprise_01": "惊讶吓一跳",
    "00_Doubt_01": "怀疑审视",
    "00_Puzzle_01": "困惑歪头",
    "00_Serious_01": "认真严肃",
    "00_Upset_01": "慌张动摇",
    "20_Expression_Smile_01": "表情·微笑",
    "20_Expression_Shame_01": "表情·害羞",
    "20_Expression_Serious_01": "表情·认真",
    "20_Expression_Anger_01": "表情·生气",
    "20_Expression_Sad_01": "表情·难过",
    "20_Expression_Puzzle_01": "表情·困惑 A",
    "20_Expression_Puzzle_02": "表情·困惑 B",
    "20_Expression_Upset_01": "表情·慌张冷汗",
    "20_Expression_Eye_01": "特效·红瞳发光",
    "102_めぐみん": "限定特殊姿势",
    "bound": "空占位 bound",
    "bound_double": "空占位 bound_double",
    "bound_down": "空占位 bound_down",
}

QUICK_MOTIONS = [
    "00_Wait_01",
    "00_Happy_02",
    "00_Skill_01",
    "00_Skill_02",
    "00_Shame_01",
]

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".moc3": "application/octet-stream",
}


def validate_bind_args(host, port):
    """Validate host and port; hard-refuse production ports 8790 and 18761 and non-loopback hosts."""
    if not isinstance(host, str) or host.strip() not in ALLOWED_HOSTS:
        raise ValueError(
            f"Refusing non-loopback host {host!r}; allowed hosts: {sorted(ALLOWED_HOSTS)}"
        )
    if not isinstance(port, int) or isinstance(port, bool) or not (0 <= port <= 65535):
        raise ValueError(f"Invalid TCP port: {port!r}")
    if port in FORBIDDEN_PORTS:
        raise ValueError(
            f"Refusing forbidden production port {port}; ports {sorted(FORBIDDEN_PORTS)} must never be touched"
        )
    return host.strip(), port


def _is_within_real_root(candidate_path, real_root):
    """Return realpath if candidate is strictly inside real_root and is a regular file, else None."""
    try:
        real_path = os.path.realpath(str(candidate_path))
    except OSError:
        return None
    root_prefix = real_root if real_root.endswith(os.sep) else real_root + os.sep
    if not real_path.startswith(root_prefix):
        return None
    if not os.path.isfile(real_path):
        return None
    return real_path


def _has_unsafe_path_syntax(raw_path):
    """Reject traversal, null bytes, backslashes, dotfiles, and direct .bak requests."""
    if not isinstance(raw_path, str) or not raw_path.startswith("/"):
        return True
    path_only = raw_path.split("?", 1)[0].split("#", 1)[0]
    lower_raw = path_only.lower()
    if "\x00" in path_only or "%00" in lower_raw or "\\" in path_only or "%5c" in lower_raw:
        return True
    if "%2e%2e" in lower_raw:
        return True

    decoded_once = urllib.parse.unquote(path_only)
    decoded_twice = urllib.parse.unquote(decoded_once)
    for variant in (path_only, decoded_once, decoded_twice):
        if "\x00" in variant or "\\" in variant:
            return True
        if variant.lower().endswith(".bak"):
            return True
        for seg in variant.split("/"):
            if seg in (".", ".."):
                return True
            if seg.startswith("."):
                return True
            if seg.lower().endswith(".bak"):
                return True
    return False


def _content_type_for_path(path_str):
    lower = path_str.lower()
    if lower.endswith((".model3.json", ".physics3.json", ".motion3.json", ".json")):
        return "application/json; charset=utf-8"
    ext = os.path.splitext(lower)[1]
    return MIME_TYPES.get(ext, "application/octet-stream")


def _extract_expression_snapshot(motion_data):
    """Extract parameter target values from a 20_Expression_*.motion3.json for overlay previews."""
    params = {}
    for curve in motion_data.get("Curves", []):
        if curve.get("Target") != "Parameter":
            continue
        segs = curve.get("Segments", [])
        if len(segs) < 2:
            continue
        pts = [(segs[0], segs[1])]
        i = 2
        while i < len(segs):
            st = segs[i]
            if st in (0, 2, 3) and i + 2 < len(segs):
                pts.append((segs[i + 1], segs[i + 2]))
                i += 3
            elif st == 1 and i + 6 < len(segs):
                pts.append((segs[i + 5], segs[i + 6]))
                i += 7
            else:
                break
        cid = curve.get("Id")
        if not cid:
            continue
        if cid == "PARAM_LIGHT":
            val = max((v for _, v in pts), key=lambda x: abs(x))
        else:
            val = pts[-1][1]
        params[cid] = round(float(val), 4)
    return params


def _load_baseline_index():
    """Read task6_baseline/manifest.sha256.json and index the 8 patched models' .moc3/.model3 backups."""
    manifest_path = BASELINE_DIR / "manifest.sha256.json"
    if not manifest_path.is_file():
        return {}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        return {}

    by_model = {}
    for rel, meta in manifest.items():
        if not isinstance(rel, str) or not isinstance(meta, dict):
            continue
        if not rel.startswith("classified/Megumin/") or "_c001/" in rel:
            continue
        parts = rel.split("/")
        if len(parts) < 5:
            continue
        model_id = parts[3]
        if model_id not in PATCHED_MODEL_IDS:
            continue
        backup_name = meta.get("backup_file")
        if not isinstance(backup_name, str) or "/" in backup_name or "\\" in backup_name:
            continue
        bak_path = _is_within_real_root(BASELINE_DIR / backup_name, BASELINE_DIR_REAL)
        if not bak_path:
            continue
        slot = by_model.setdefault(model_id, {})
        if rel.endswith(".moc3"):
            slot["moc"] = bak_path
        elif rel.endswith(".model3.json"):
            slot["model3"] = bak_path
    return by_model


def _load_review_report():
    """Read report.json from task6_review if it exists (strictly read-only)."""
    report_path = _is_within_real_root(REVIEW_DIR / "report.json", REVIEW_DIR_REAL)
    if not report_path:
        return {}
    try:
        data = json.loads(pathlib.Path(report_path).read_text(encoding="utf-8"))
    except Exception:
        return {}
    models = {}
    for entry in data.get("models", []) if isinstance(data, dict) else []:
        if isinstance(entry, dict) and entry.get("id"):
            models[entry["id"]] = entry
    return models


def _scan_active_model_dirs():
    """Return {model_id: (category, model_dir_path, model3_filename)} for active models in classified/Megumin/."""
    found = {}
    if not CLASSIFIED_MEGUMIN_DIR.is_dir():
        return found
    for m3_path in sorted(CLASSIFIED_MEGUMIN_DIR.glob("*/*/*.model3.json")):
        model_dir = m3_path.parent
        cat_dir = model_dir.parent
        model_id = model_dir.name
        if model_id.startswith(".") or cat_dir.name.startswith("."):
            continue
        real_dir = os.path.realpath(str(model_dir))
        if not real_dir.startswith(CLASSIFIED_MEGUMIN_REAL + os.sep):
            continue
        found[model_id] = (cat_dir.name, model_dir, m3_path.name)
    return found


def _quote_rel(rel_path):
    return urllib.parse.quote(rel_path, safe="/")


def scan_models():
    """Scan classified/Megumin/ and build the /api/models JSON response dict."""
    active_dirs = _scan_active_model_dirs()
    baselines = _load_baseline_index()
    report_by_id = _load_review_report()

    items = []
    for model_id, (cat_key, model_dir, m3_name) in active_dirs.items():
        m3_path = model_dir / m3_name
        try:
            m3_data = json.loads(m3_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        fr = m3_data.get("FileReferences", {}) if isinstance(m3_data, dict) else {}
        textures = list(fr.get("Textures", []) or [])
        patched = model_id in PATCHED_MODEL_IDS
        has_baseline = patched and "moc" in baselines.get(model_id, {})

        motions = []
        expressions = []
        for grp_name, mlist in (fr.get("Motions", {}) or {}).items():
            for idx, entry in enumerate(mlist or []):
                mf = entry.get("File", "")
                if not isinstance(mf, str) or not mf:
                    continue
                stem = os.path.basename(mf).replace(".motion3.json", "")
                full_mf = model_dir / mf
                dur = 0.0
                curve_count = 0
                overlay_params = None
                if full_mf.is_file():
                    try:
                        md = json.loads(full_mf.read_text(encoding="utf-8"))
                        meta = md.get("Meta", {})
                        dur = round(float(meta.get("Duration", 0.0)), 3)
                        curve_count = int(meta.get("CurveCount", len(md.get("Curves", []))))
                        if stem.startswith("20_Expression_"):
                            overlay_params = _extract_expression_snapshot(md)
                    except Exception:
                        pass

                m_item = {
                    "group": grp_name,
                    "index": idx,
                    "stem": stem,
                    "label": MOTION_LABELS.get(stem, stem),
                    "file": mf,
                    "duration": dur,
                    "curve_count": curve_count,
                }
                if stem.startswith("20_Expression_"):
                    m_item["overlay_params"] = overlay_params or {}
                    expressions.append(m_item)
                else:
                    motions.append(m_item)

        rep = report_by_id.get(model_id, {})
        min_y_default = rep.get("min_y_default")
        floor_align_dy = rep.get("floor_align_dy")
        if min_y_default is not None and floor_align_dy is None:
            floor_align_dy = round(FLOOR_TARGET_Y - float(min_y_default), 2)

        items.append(
            {
                "id": model_id,
                "label": MODEL_LABELS.get(model_id, model_id),
                "category": cat_key,
                "category_label": CATEGORY_LABELS.get(cat_key, cat_key),
                "rel_dir": f"{cat_key}/{model_id}",
                "patched": patched,
                "has_baseline": has_baseline,
                "model_url": f"/models/{_quote_rel(model_id)}/{_quote_rel(m3_name)}",
                "baseline_model_url": (
                    f"/baseline/{_quote_rel(model_id)}/model.model3.json"
                    if has_baseline
                    else None
                ),
                "textures": textures,
                "has_physics": bool(fr.get("Physics")),
                "assert_floor_band": bool(patched or model_id == "Megumin_School_Outfit"),
                "min_y_default": min_y_default,
                "floor_align_dy": floor_align_dy,
                "delta_rgb_mean": rep.get("delta_rgb_mean"),
                "part_foot_meshes": PART_FOOT_MESHES.get(model_id, []),
                "motions": motions,
                "expressions": expressions,
            }
        )

    # Order: 8 patched models first (by category & id), then School_Outfit benchmark, then 5 native full-body
    def sort_key(m):
        if m["patched"]:
            tier = 0
        elif m["id"] == "Megumin_School_Outfit":
            tier = 1
        else:
            tier = 2
        return (tier, m["category"], m["id"])

    items.sort(key=sort_key)

    review_sheets = []
    if REVIEW_DIR.is_dir():
        for name in (
            "before_after_8.png",
            "overview_14.png",
            "motion_8x5.png",
            "chrome_1440x900.png",
        ):
            if _is_within_real_root(REVIEW_DIR / name, REVIEW_DIR_REAL):
                review_sheets.append({"name": name, "url": f"/review/{name}"})

    return {
        "ok": True,
        "count": len(items),
        "floor_target_y": FLOOR_TARGET_Y,
        "floor_band": list(FLOOR_BAND),
        "quick_motions": list(QUICK_MOTIONS),
        "review_sheets": review_sheets,
        "has_report": bool(report_by_id),
        "models": items,
    }


def build_baseline_model3_json(model_id):
    """Dynamically synthesize /baseline/<model_dir>/model.model3.json in memory (zero disk writes)."""
    active_dirs = _scan_active_model_dirs()
    if model_id not in active_dirs:
        return None
    baselines = _load_baseline_index()
    b_entry = baselines.get(model_id)
    if not b_entry or "moc" not in b_entry:
        return None

    _, model_dir, m3_name = active_dirs[model_id]
    src_m3_path = pathlib.Path(b_entry["model3"]) if "model3" in b_entry else (model_dir / m3_name)
    try:
        data = json.loads(src_m3_path.read_text(encoding="utf-8"))
    except Exception:
        return None

    fr = dict(data.get("FileReferences", {}) or {})
    model_prefix = f"/models/{_quote_rel(model_id)}/"

    # Moc resolves relative to /baseline/<model_id>/model.model3.json -> /baseline/<model_id>/moc
    fr["Moc"] = "moc"
    # Baseline uses ONLY original texture_00.png
    fr["Textures"] = [f"{model_prefix}textures/texture_00.png"]

    if fr.get("Physics"):
        fr["Physics"] = f"{model_prefix}{_quote_rel(fr['Physics'])}"
    if fr.get("Pose"):
        fr["Pose"] = f"{model_prefix}{_quote_rel(fr['Pose'])}"

    rewritten_exps = []
    for exp in fr.get("Expressions", []) or []:
        if isinstance(exp, dict):
            e2 = dict(exp)
            if e2.get("File"):
                e2["File"] = f"{model_prefix}{_quote_rel(e2['File'])}"
            rewritten_exps.append(e2)
    fr["Expressions"] = rewritten_exps

    rewritten_motions = {}
    for grp, mlist in (fr.get("Motions", {}) or {}).items():
        out_list = []
        for entry in mlist or []:
            if isinstance(entry, dict):
                m2 = dict(entry)
                if m2.get("File"):
                    m2["File"] = f"{model_prefix}{_quote_rel(m2['File'])}"
                out_list.append(m2)
        rewritten_motions[grp] = out_list
    fr["Motions"] = rewritten_motions

    out_doc = dict(data)
    out_doc["FileReferences"] = fr
    return json.dumps(out_doc, ensure_ascii=False, indent=2).encode("utf-8")


def resolve_route(raw_path):
    """Resolve an HTTP GET/HEAD path strictly against the Task 6 whitelist.

    Returns (status_code, content_type, body_bytes).
    """
    if _has_unsafe_path_syntax(raw_path):
        return 404, "text/plain; charset=utf-8", b"Not Found"

    path_only = raw_path.split("?", 1)[0].split("#", 1)[0]
    decoded = urllib.parse.unquote(path_only)

    # 1. Root -> tools/task6/preview/index.html
    if decoded == "/":
        real_idx = _is_within_real_root(PREVIEW_DIR / "index.html", PREVIEW_DIR_REAL)
        if not real_idx:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        return 200, "text/html; charset=utf-8", pathlib.Path(real_idx).read_bytes()

    # 2. /preview/<file> (.html, .mjs, .css strictly inside tools/task6/preview/)
    if decoded.startswith("/preview/"):
        rel = decoded[len("/preview/") :]
        if not rel or "/" in rel:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        ext = os.path.splitext(rel)[1].lower()
        if ext not in ALLOWED_PREVIEW_EXTS:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        real_f = _is_within_real_root(PREVIEW_DIR / rel, PREVIEW_DIR_REAL)
        if not real_f:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        return 200, _content_type_for_path(real_f), pathlib.Path(real_f).read_bytes()

    # 3. /vendor/<file> (strictly 3 whitelisted Live2D/PIXI vendor files)
    if decoded.startswith("/vendor/"):
        fname = decoded[len("/vendor/") :]
        if fname not in ALLOWED_VENDOR_FILES:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        real_f = _is_within_real_root(VENDOR_DIR / fname, VENDOR_DIR_REAL)
        if not real_f:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        return 200, "application/javascript; charset=utf-8", pathlib.Path(real_f).read_bytes()

    # 4. /api/models
    if decoded == "/api/models":
        payload = json.dumps(scan_models(), ensure_ascii=False).encode("utf-8")
        return 200, "application/json; charset=utf-8", payload

    # 5. /models/<model_dir>/<rel>
    if decoded.startswith("/models/"):
        rest = decoded[len("/models/") :]
        if "/" not in rest:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        model_id, rel = rest.split("/", 1)
        if not model_id or not rel:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        if not rel.lower().endswith(ALLOWED_MODEL_SUFFIXES):
            return 404, "text/plain; charset=utf-8", b"Not Found"
        active_dirs = _scan_active_model_dirs()
        if model_id not in active_dirs:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        _, model_dir, _ = active_dirs[model_id]
        model_dir_real = os.path.realpath(str(model_dir))
        real_f = _is_within_real_root(model_dir / rel, model_dir_real)
        if not real_f:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        raw_bytes = pathlib.Path(real_f).read_bytes()
        if model_id in NATIVE5_MODEL_IDS:
            if rel.lower().endswith(".motion3.json"):
                motion_doc = json.loads(raw_bytes.decode("utf-8"))
                norm_doc, _ = normalize_motion_dict(motion_doc, motion_name=os.path.basename(rel))
                raw_bytes = (json.dumps(norm_doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            elif model_id == MAID_MODEL_ID and rel.lower().endswith(".moc3"):
                raw_bytes = patch_maid_moc3_in_memory(raw_bytes)
        return 200, _content_type_for_path(real_f), raw_bytes

    # 6. /baseline/<model_dir>/model.model3.json and /baseline/<model_dir>/moc
    if decoded.startswith("/baseline/"):
        rest = decoded[len("/baseline/") :]
        parts = rest.split("/")
        if len(parts) != 2:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        model_id, resource = parts
        if model_id not in PATCHED_MODEL_IDS:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        if resource == "model.model3.json":
            payload = build_baseline_model3_json(model_id)
            if payload is None:
                return 404, "text/plain; charset=utf-8", b"Not Found"
            return 200, "application/json; charset=utf-8", payload
        if resource == "moc":
            baselines = _load_baseline_index()
            b_entry = baselines.get(model_id)
            if not b_entry or "moc" not in b_entry:
                return 404, "text/plain; charset=utf-8", b"Not Found"
            return 200, "application/octet-stream", pathlib.Path(b_entry["moc"]).read_bytes()
        return 404, "text/plain; charset=utf-8", b"Not Found"

    # 7. /review/<file>.png and /review/report.json (top-level only; excludes drafts/)
    if decoded.startswith("/review/"):
        fname = decoded[len("/review/") :]
        if not fname or "/" in fname:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        if not (fname == "report.json" or fname.lower().endswith(".png")):
            return 404, "text/plain; charset=utf-8", b"Not Found"
        real_f = _is_within_real_root(REVIEW_DIR / fname, REVIEW_DIR_REAL)
        if not real_f:
            return 404, "text/plain; charset=utf-8", b"Not Found"
        return 200, _content_type_for_path(real_f), pathlib.Path(real_f).read_bytes()

    return 404, "text/plain; charset=utf-8", b"Not Found"


class PreviewRequestHandler(BaseHTTPRequestHandler):
    """Strictly read-only HTTP request handler for Task 6 preview workbench."""

    server_version = "Task6Preview/1.0"
    sys_version = ""

    def log_message(self, fmt, *args):
        if getattr(self.server, "quiet", False):
            return
        sys.stderr.write(f"[task6-preview] {self.address_string()} - {fmt % args}\n")
        sys.stderr.flush()

    def _send_response_bytes(self, code, content_type, body, head_only=False, extra_headers=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if not head_only and body:
            self.wfile.write(body)

    def _handle_read(self, head_only=False):
        code, ctype, body = resolve_route(self.path)
        self._send_response_bytes(code, ctype, body, head_only=head_only)

    def _reject_write(self):
        self._send_response_bytes(
            405,
            "text/plain; charset=utf-8",
            b"Method Not Allowed (read-only preview server)",
            head_only=False,
            extra_headers={"Allow": "GET, HEAD"},
        )

    def do_GET(self):
        self._handle_read(head_only=False)

    def do_HEAD(self):
        self._handle_read(head_only=True)

    def do_POST(self):
        self._reject_write()

    def do_PUT(self):
        self._reject_write()

    def do_DELETE(self):
        self._reject_write()

    def do_PATCH(self):
        self._reject_write()

    def do_OPTIONS(self):
        self._reject_write()


class PreviewHTTPServer(ThreadingHTTPServer):
    """Fail-fast loopback-only ThreadingHTTPServer refusing forbidden ports."""

    allow_reuse_address = False
    allow_reuse_port = False
    daemon_threads = True

    def __init__(self, server_address, RequestHandlerClass=PreviewRequestHandler, bind_and_activate=True, quiet=False):
        host, port = validate_bind_args(server_address[0], server_address[1])
        self.quiet = quiet
        super().__init__((host, port), RequestHandlerClass, bind_and_activate=bind_and_activate)


def create_server(host="127.0.0.1", port=8796, quiet=False):
    """Create and bind a PreviewHTTPServer after enforcing host and port guards."""
    host, port = validate_bind_args(host, port)
    return PreviewHTTPServer((host, port), PreviewRequestHandler, bind_and_activate=True, quiet=quiet)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Task 6 read-only Live2D preview workbench server (default 127.0.0.1:8796)."
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Loopback bind host (default: 127.0.0.1; non-loopback hosts refused)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8796,
        help="TCP listen port (default: 8796; production ports 8790 and 18761 refused)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress per-request access logs",
    )
    args = parser.parse_args(argv)

    try:
        host, port = validate_bind_args(args.host, args.port)
    except ValueError as exc:
        sys.stderr.write(f"[task6-preview] ERROR: {exc}\n")
        return 2

    try:
        httpd = create_server(host=host, port=port, quiet=args.quiet)
    except OSError as exc:
        sys.stderr.write(f"[task6-preview] ERROR: failed to bind {host}:{port}: {exc}\n")
        return 1

    def _on_signal(signum, _frame):
        raise KeyboardInterrupt(f"signal {signum}")

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    actual_host, actual_port = httpd.server_address[:2]
    print(
        f"TASK6_PREVIEW_SERVER_READY http://{actual_host}:{actual_port}/",
        flush=True,
    )
    try:
        httpd.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
