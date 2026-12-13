#!/usr/bin/env python3
"""Task 6 deterministic 2048x2048 RGBA texture synthesizer (R05..R09 / AC03..AC07).

Dual-Python compatible (Python 3.12 with optional numpy accelerator AND Python 3.14
pure stdlib without numpy), guaranteed byte-identical SHA-256 output across both.

CLI (design.md §1.3):
  python tools/task6/texture_synth.py \
      --model <rel_under_classified_Megumin> \
      --draft <frozen_draft_png> \
      --out <model_dir>/textures/texture_01.png
"""

import argparse
from collections import deque
import hashlib
import json
import math
import pathlib
import struct
import subprocess
import sys
import tempfile

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import png_io

try:
    import numpy as _np
except ImportError:
    _np = None

REPO_ROOT = SCRIPT_DIR.parents[1]
CLASSIFIED_ROOT = REPO_ROOT / "classified/Megumin"
BASELINE_DIR = REPO_ROOT / "Megumin_Live2D_Studio/data/backups/task6_baseline"
DRAFTS_DIR = REPO_ROOT / "Megumin_Live2D_Studio/data/task6_review/drafts"
HEADLESS_MJS = SCRIPT_DIR / "cubism_headless.mjs"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
SCHOOL_REL = "02_Casual_Seasonal/Megumin_School_Outfit"
TEX_SIZE = 2048

STANDARD_MODELS = {
    "01_Standard_Variants/Megumin_Standard",
    "01_Standard_Variants/Megumin_No_Hat_or_Cape",
    "01_Standard_Variants/Megumin_Standard_Eyepatch",
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant",
}

CANONICAL_STANDARD_REL = "01_Standard_Variants/Megumin_Standard"

TARGET_MESHES = {
    "01_Standard_Variants/Megumin_Standard": ["ArtMesh27", "ArtMesh63"],
    "01_Standard_Variants/Megumin_No_Hat_or_Cape": ["ArtMesh27", "ArtMesh63"],
    "01_Standard_Variants/Megumin_Standard_Eyepatch": ["ArtMesh27", "ArtMesh63"],
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant": ["ArtMesh27", "ArtMesh63"],
    "02_Casual_Seasonal/Megumin_Winter_Outfit": ["ArtMesh27", "ArtMesh57"],
    "02_Casual_Seasonal/Megumin_Swimsuit": ["ArtMesh27", "ArtMesh33"],
    "02_Casual_Seasonal/Megumin_Bath": ["ArtMesh27", "ArtMesh63"],
    "03_Event_Limited/Megumin_New_Year_Kimono": [
        "ArtMesh208",
        "ArtMesh209",
        "ArtMesh210",
        "ArtMesh53",
        "ArtMesh54",
        "ArtMesh34",
        "ArtMesh21",
        "ArtMesh18",
        "ArtMesh86",
    ],
}

DEFAULT_GRID_SLOTS = {
    "02_Casual_Seasonal/Megumin_Winter_Outfit": {
        "ArtMesh27": {
            "slot": [96, 80, 300, 1280],
            "world_bbox": [-430.0, -1810.0, 20.0, 130.0],
            "target_min_y": -1798.0,
        },
        "ArtMesh57": {
            "slot": [496, 80, 300, 1280],
            "world_bbox": [-20.0, -1810.0, 430.0, 130.0],
            "target_min_y": -1798.0,
        },
    },
    "02_Casual_Seasonal/Megumin_Swimsuit": {
        "ArtMesh27": {
            "slot": [96, 80, 290, 1240],
            "world_bbox": [-430.0, -1810.0, 10.0, 65.0],
            "target_min_y": -1798.0,
        },
        "ArtMesh33": {
            "slot": [496, 80, 290, 1240],
            "world_bbox": [-10.0, -1810.0, 430.0, 65.0],
            "target_min_y": -1798.0,
        },
    },
    "02_Casual_Seasonal/Megumin_Bath": {
        "ArtMesh27": {
            "slot": [96, 80, 290, 1240],
            "world_bbox": [-430.0, -1810.0, 10.0, 70.0],
            "target_min_y": -1798.0,
        },
        "ArtMesh63": {
            "slot": [496, 80, 290, 1240],
            "world_bbox": [-10.0, -1810.0, 430.0, 70.0],
            "target_min_y": -1798.0,
        },
    },
    "03_Event_Limited/Megumin_New_Year_Kimono": {
        "ArtMesh208": {
            "slot": [64, 64, 252, 1120],
            "world_bbox": [-470.0, -1810.0, 76.0, 720.0],
            "target_min_y": -1787.2,
        },
        "ArtMesh209": {
            "slot": [384, 64, 264, 1140],
            "world_bbox": [-85.0, -1805.0, 470.0, 750.0],
            "target_min_y": -1787.2,
        },
        "ArtMesh210": {
            "slot": [712, 64, 224, 990],
            "world_bbox": [-230.0, -1480.0, 260.0, 740.0],
            "target_min_y": -1422.0,
            "is_back_hem": True,
        },
        "ArtMesh53": {
            "slot": [1024, 64, 360, 860],
            "world_bbox": [-500.0, 130.0, -140.0, 990.0],
            "is_kimono_arm": True,
        },
        "ArtMesh54": {
            "slot": [1448, 64, 360, 860],
            "world_bbox": [140.0, 130.0, 500.0, 990.0],
            "is_kimono_arm": True,
        },
        "ArtMesh34": {
            "slot": [128, 1344, 384, 512],
            "is_kimono_forearm": True,
            "sign_x": 1.0,
        },
        "ArtMesh21": {
            "slot": [576, 1344, 384, 512],
            "is_kimono_forearm": True,
            "sign_x": -1.0,
        },
        "ArtMesh18": {
            "slot": [1024, 1344, 320, 288],
            "is_kimono_cuff": True,
            "sign_x": 1.0,
        },
        "ArtMesh86": {
            "slot": [1408, 1344, 320, 288],
            "is_kimono_cuff": True,
            "sign_x": -1.0,
        },
    },
}

# Verified School_Outfit linear world -> texel mapping (max residual < 0.0004 texels)
SCHOOL_UV_AFFINE = {
    "ArtMesh27": (0.6521739130434783, 362.000, -0.6521739130434783, 117.808),
    "ArtMesh63": (0.6521739130434783, 470.000, -0.6521739130434783, 118.017),
}
SCHOOL_SLOTS = {
    "ArtMesh27": [90, 72, 274, 1226],
    "ArtMesh63": [468, 72, 274, 1226],
}


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _smoothstep(edge0, edge1, x):
    """Smoothstep supporting both ascending (edge0 < edge1) and descending (edge0 > edge1) ranges."""
    if edge0 == edge1:
        return 0.0 if x < edge0 else 1.0
    t = _clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _u8(v):
    if v <= 0.0:
        return 0
    if v >= 255.0:
        return 255
    return int(v + 0.5)


def _load_slots_config(model_rel):
    base = dict(DEFAULT_GRID_SLOTS.get(model_rel, {}))
    manifest_p = DRAFTS_DIR / "slots_manifest.json"
    if manifest_p.is_file():
        data = json.loads(manifest_p.read_text(encoding="utf-8"))
        if model_rel in data:
            merged = dict(base)
            merged.update(data[model_rel])
            return merged
    if base:
        return base
    raise ValueError("No slot config for %s" % model_rel)


def _resolve_baseline_moc(model_rel):
    """Return pristine baseline .moc3 path (from task6_baseline if available) so synth is idempotent."""
    model_dir = CLASSIFIED_ROOT / model_rel
    live_moc = next(model_dir.glob("*.moc3"))
    mpath = BASELINE_DIR / "manifest.sha256.json"
    if mpath.is_file():
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        rel = live_moc.relative_to(REPO_ROOT).as_posix()
        if rel in manifest:
            bak = BASELINE_DIR / manifest[rel]["backup_file"]
            if bak.is_file():
                return bak
    return live_moc


def inspect_moc_drawables(moc_path, drawable_ids):
    """Run cubism_headless.mjs inspect mode and return {id: drawable_dict}."""
    with tempfile.TemporaryDirectory(prefix="t6_synth_ins_") as td:
        tdp = pathlib.Path(td)
        jp = tdp / "job.json"
        rp = tdp / "res.json"
        jp.write_text(
            json.dumps(
                {
                    "mode": "inspect",
                    "mocPath": str(moc_path),
                    "includeDrawables": list(drawable_ids),
                    "includeParams": False,
                    "includeParts": False,
                    "resultPath": str(rp),
                }
            ),
            encoding="utf-8",
        )
        proc = subprocess.run(
            [JSC_BIN, "-m", str(HEADLESS_MJS), "--", str(jp)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError("cubism_headless inspect failed: %s" % proc.stderr[-400:])
        res = json.loads(rp.read_text(encoding="utf-8"))
    return {d["id"]: d for d in res["drawables"] if d["id"] in drawable_ids}


# ------------------------- Draft White-BG Extraction -------------------------
def extract_draft_foreground(w, h, rgba_buf, bg_thresh=18):
    """Flood-fill white exterior background while preserving closed-outline white bandages/tabi.

    Also performs 2-pixel white-halo de-matting on anti-aliased outlines so edges stay
    crisp warm dark-brown without white fringe. Pure stdlib deterministic BFS (fast &
    bit-identical across Python 3.12 and 3.14).
    """
    n = w * h
    bg_dist = bytearray(n)
    for i in range(n):
        o = i * 4
        dr = 255 - rgba_buf[o]
        dg = 255 - rgba_buf[o + 1]
        db = 255 - rgba_buf[o + 2]
        m = dr if dr >= dg else dg
        bg_dist[i] = m if m >= db else db

    bg = bytearray(n)
    q = deque()
    for x in range(w):
        idx0 = x
        if bg_dist[idx0] <= bg_thresh:
            bg[idx0] = 1
            q.append(idx0)
        idx1 = (h - 1) * w + x
        if bg_dist[idx1] <= bg_thresh and not bg[idx1]:
            bg[idx1] = 1
            q.append(idx1)
    for y in range(1, h - 1):
        idx0 = y * w
        if bg_dist[idx0] <= bg_thresh and not bg[idx0]:
            bg[idx0] = 1
            q.append(idx0)
        idx1 = y * w + (w - 1)
        if bg_dist[idx1] <= bg_thresh and not bg[idx1]:
            bg[idx1] = 1
            q.append(idx1)

    while q:
        idx = q.popleft()
        y, x = divmod(idx, w)
        if x > 0:
            ni = idx - 1
            if not bg[ni] and bg_dist[ni] <= bg_thresh:
                bg[ni] = 1
                q.append(ni)
        if x + 1 < w:
            ni = idx + 1
            if not bg[ni] and bg_dist[ni] <= bg_thresh:
                bg[ni] = 1
                q.append(ni)
        if y > 0:
            ni = idx - w
            if not bg[ni] and bg_dist[ni] <= bg_thresh:
                bg[ni] = 1
                q.append(ni)
        if y + 1 < h:
            ni = idx + w
            if not bg[ni] and bg_dist[ni] <= bg_thresh:
                bg[ni] = 1
                q.append(ni)

    # Identify 2-ring AA boundary pixels inside bg adjacent to foreground, and inner 1-ring halo cleanup
    out = bytearray(n * 4)
    for y in range(h):
        row = y * w
        for x in range(w):
            i = row + x
            o = i * 4
            if not bg[i]:
                # Check if touching bg (outermost AA edge of dark outline)
                touches_bg = (
                    (x > 0 and bg[i - 1])
                    or (x + 1 < w and bg[i + 1])
                    or (y > 0 and bg[i - w])
                    or (y + 1 < h and bg[i + w])
                )
                r, g, b = rgba_buf[o], rgba_buf[o + 1], rgba_buf[o + 2]
                if touches_bg and bg_dist[i] < 65:
                    # Smooth de-matte of anti-aliased edge pixel against white background
                    a_f = _clamp((bg_dist[i] - 6.0) / 59.0, 0.0, 1.0)
                    if a_f <= 0.02:
                        continue
                    inv_a = 1.0 / a_f
                    dr = (r - 255.0 * (1.0 - a_f)) * inv_a
                    dg = (g - 255.0 * (1.0 - a_f)) * inv_a
                    db = (b - 255.0 * (1.0 - a_f)) * inv_a
                    out[o] = _u8(dr)
                    out[o + 1] = _u8(dg)
                    out[o + 2] = _u8(db)
                    out[o + 3] = _u8(a_f * 255.0)
                else:
                    out[o] = r
                    out[o + 1] = g
                    out[o + 2] = b
                    out[o + 3] = 255
            else:
                # Subtle soft AA fringe pixel just outside bg_thresh
                d = bg_dist[i]
                if d >= 5:
                    near_fg = (
                        (x > 0 and not bg[i - 1])
                        or (x + 1 < w and not bg[i + 1])
                        or (y > 0 and not bg[i - w])
                        or (y + 1 < h and not bg[i + w])
                    )
                    if near_fg:
                        a_f = _clamp((d - 4.0) / float(bg_thresh - 3), 0.0, 1.0) * 0.45
                        if a_f > 0.02:
                            r, g, b = rgba_buf[o], rgba_buf[o + 1], rgba_buf[o + 2]
                            inv_a = 1.0 / a_f
                            out[o] = _u8((r - 255.0 * (1.0 - a_f)) * inv_a)
                            out[o + 1] = _u8((g - 255.0 * (1.0 - a_f)) * inv_a)
                            out[o + 2] = _u8((b - 255.0 * (1.0 - a_f)) * inv_a)
                            out[o + 3] = _u8(a_f * 255.0)
    return out


def compute_row_spans(w, h, rgba_buf, x_min, x_max, alpha_thresh=80):
    """Return {y: (left_x, right_x)} for rows with opaque pixels in [x_min, x_max)."""
    spans = {}
    for y in range(h):
        row = y * w
        lx = -1
        rx = -1
        for x in range(x_min, x_max):
            if rgba_buf[(row + x) * 4 + 3] >= alpha_thresh:
                if lx < 0:
                    lx = x
                rx = x
        if lx >= 0:
            spans[y] = (float(lx), float(rx))
    return spans


def smooth_spans(spans, radius=3):
    """Smooth row spans gently with a small window so edge mapping has zero jitter."""
    ys = sorted(spans.keys())
    if not ys:
        return {}
    out = {}
    for y in ys:
        ls = []
        rs = []
        for dy in range(-radius, radius + 1):
            sp = spans.get(y + dy)
            if sp is not None:
                ls.append(sp[0])
                rs.append(sp[1])
        out[y] = (sum(ls) / len(ls), sum(rs) / len(rs))
    return out


def interp_span(spans, y_f):
    """Linearly interpolate (lx, rx) at float y_f from row_spans dict."""
    y0 = int(math.floor(y_f))
    y1 = y0 + 1
    sp0 = spans.get(y0)
    sp1 = spans.get(y1)
    if sp0 is not None and sp1 is not None:
        t = y_f - y0
        return (sp0[0] + (sp1[0] - sp0[0]) * t, sp0[1] + (sp1[1] - sp0[1]) * t)
    if sp0 is not None:
        return sp0
    if sp1 is not None:
        return sp1
    # Nearest existing row
    best_y = min(spans.keys(), key=lambda k: abs(k - y_f))
    return spans[best_y]


# ------------------------- Bilinear Sampling & Fidelity Raster -------------------------
def sample_premul_bilinear(buf, w, h, fx, fy):
    """Deterministic float64 premultiplied bilinear sample returning (r, g, b, a) in 0..255."""
    if fx < -0.5 or fy < -0.5 or fx > w - 0.5 or fy > h - 0.5:
        return 0.0, 0.0, 0.0, 0.0
    if fx < 0.0:
        fx = 0.0
    elif fx > w - 1.0:
        fx = w - 1.0
    if fy < 0.0:
        fy = 0.0
    elif fy > h - 1.0:
        fy = h - 1.0
    ix0 = int(fx)
    iy0 = int(fy)
    ix1 = ix0 + 1 if ix0 + 1 < w else ix0
    iy1 = iy0 + 1 if iy0 + 1 < h else iy0
    tx = fx - ix0
    ty = fy - iy0
    itx = 1.0 - tx
    ity = 1.0 - ty

    p00 = (iy0 * w + ix0) * 4
    p10 = (iy0 * w + ix1) * 4
    p01 = (iy1 * w + ix0) * 4
    p11 = (iy1 * w + ix1) * 4

    a00 = buf[p00 + 3]
    a10 = buf[p10 + 3]
    a01 = buf[p01 + 3]
    a11 = buf[p11 + 3]
    if (a00 | a10 | a01 | a11) == 0:
        return 0.0, 0.0, 0.0, 0.0

    w00 = itx * ity
    w10 = tx * ity
    w01 = itx * ty
    w11 = tx * ty

    a = a00 * w00 + a10 * w10 + a01 * w01 + a11 * w11
    if a <= 1e-6:
        return 0.0, 0.0, 0.0, 0.0

    wa00 = w00 * a00
    wa10 = w10 * a10
    wa01 = w01 * a01
    wa11 = w11 * a11
    inv_a = 1.0 / a
    r = (buf[p00] * wa00 + buf[p10] * wa10 + buf[p01] * wa01 + buf[p11] * wa11) * inv_a
    g = (buf[p00 + 1] * wa00 + buf[p10 + 1] * wa10 + buf[p01 + 1] * wa01 + buf[p11 + 1] * wa11) * inv_a
    b = (buf[p00 + 2] * wa00 + buf[p10 + 2] * wa10 + buf[p01 + 2] * wa01 + buf[p11 + 2] * wa11) * inv_a
    return r, g, b, a


def rasterize_fidelity_mesh(tex0_buf, tex0_w, tex0_h, draw_info, world_to_slot, slot_rect):
    """Barycentrically resample original texture_00 mesh into a local slot RGBA buffer.

    Returns (sw, sh, bytearray_rgba) for slot_rect = [sx, sy, sw, sh].
    """
    sx, sy, sw, sh = [int(v) for v in slot_rect]
    out = bytearray(sw * sh * 4)
    vp = draw_info["vertexPositions"]
    uv = draw_info["vertexUvsTopOrigin"]
    idx = draw_info["indices"]

    # Pre-project mesh vertices into local slot coordinates (relative to sx, sy)
    n_v = draw_info["vertexCount"]
    vx = [0.0] * n_v
    vy = [0.0] * n_v
    for i in range(n_v):
        tx, ty = world_to_slot(vp[2 * i], vp[2 * i + 1])
        vx[i] = tx - sx
        vy[i] = ty - sy

    for t in range(0, len(idx) - 2, 3):
        i0, i1, i2 = idx[t], idx[t + 1], idx[t + 2]
        if i0 == i1 or i1 == i2 or i0 == i2:
            continue
        ax, ay = vx[i0], vy[i0]
        bx, by = vx[i1], vy[i1]
        cx, cy = vx[i2], vy[i2]
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if -1e-6 < area < 1e-6:
            continue
        au, av = uv[2 * i0] * tex0_w - 0.5, uv[2 * i0 + 1] * tex0_h - 0.5
        bu, bv = uv[2 * i1] * tex0_w - 0.5, uv[2 * i1 + 1] * tex0_h - 0.5
        cu, cv = uv[2 * i2] * tex0_w - 0.5, uv[2 * i2 + 1] * tex0_h - 0.5
        if area < 0.0:
            area = -area
            bx, cx = cx, bx
            by, cy = cy, by
            bu, cu = cu, bu
            bv, cv = cv, bv
        inv_area = 1.0 / area

        min_x = max(0, int(math.floor(min(ax, bx, cx))))
        max_x = min(sw - 1, int(math.ceil(max(ax, bx, cx))))
        min_y = max(0, int(math.floor(min(ay, by, cy))))
        max_y = min(sh - 1, int(math.ceil(max(ay, by, cy))))
        if min_x > max_x or min_y > max_y:
            continue

        dx12, dy12 = by - cy, cx - bx
        dx20, dy20 = cy - ay, ax - cx
        dx01, dy01 = ay - by, bx - ax

        for py in range(min_y, max_y + 1):
            cyp = py + 0.5
            row_off = py * sw
            for px in range(min_x, max_x + 1):
                cxp = px + 0.5
                w0 = (cxp - cx) * dx12 + (cyp - cy) * dy12
                if w0 < -1e-5:
                    continue
                w1 = (cxp - ax) * dx20 + (cyp - ay) * dy20
                if w1 < -1e-5:
                    continue
                w2 = (cxp - bx) * dx01 + (cyp - by) * dy01
                if w2 < -1e-5:
                    continue
                l0 = w0 * inv_area
                l1 = w1 * inv_area
                l2 = w2 * inv_area
                su = l0 * au + l1 * bu + l2 * cu
                sv = l0 * av + l1 * bv + l2 * cv
                r, g, b, a = sample_premul_bilinear(tex0_buf, tex0_w, tex0_h, su, sv)
                if a > 0.0:
                    o = (row_off + px) * 4
                    # Keep higher-alpha coverage on shared edges
                    if _u8(a) >= out[o + 3]:
                        out[o] = _u8(r)
                        out[o + 1] = _u8(g)
                        out[o + 2] = _u8(b)
                        out[o + 3] = _u8(a)
    return sw, sh, out


def rasterize_uv_triangle_mask(draw_info, slot_rect, dilate_px=2):
    """Rasterize a drawable's top-origin UV triangles into a local slot byte mask (0/1) + dilation."""
    sx, sy, sw, sh = [int(v) for v in slot_rect]
    mask = bytearray(sw * sh)
    uv = draw_info["vertexUvsTopOrigin"]
    idx = draw_info["indices"]
    n_v = draw_info["vertexCount"]
    vx = [uv[2 * i] * TEX_SIZE - sx for i in range(n_v)]
    vy = [uv[2 * i + 1] * TEX_SIZE - sy for i in range(n_v)]

    for t in range(0, len(idx) - 2, 3):
        i0, i1, i2 = idx[t], idx[t + 1], idx[t + 2]
        if i0 == i1 or i1 == i2 or i0 == i2:
            continue
        ax, ay = vx[i0], vy[i0]
        bx, by = vx[i1], vy[i1]
        cx, cy = vx[i2], vy[i2]
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if -1e-6 < area < 1e-6:
            continue
        if area < 0.0:
            bx, cx = cx, bx
            by, cy = cy, by
        min_x = max(0, int(math.floor(min(ax, bx, cx))))
        max_x = min(sw - 1, int(math.ceil(max(ax, bx, cx))))
        min_y = max(0, int(math.floor(min(ay, by, cy))))
        max_y = min(sh - 1, int(math.ceil(max(ay, by, cy))))
        dx12, dy12 = by - cy, cx - bx
        dx20, dy20 = cy - ay, ax - cx
        dx01, dy01 = ay - by, bx - ax
        for py in range(min_y, max_y + 1):
            cyp = py + 0.5
            row_off = py * sw
            for px in range(min_x, max_x + 1):
                cxp = px + 0.5
                if (cxp - cx) * dx12 + (cyp - cy) * dy12 < -1e-5:
                    continue
                if (cxp - ax) * dx20 + (cyp - ay) * dy20 < -1e-5:
                    continue
                if (cxp - bx) * dx01 + (cyp - by) * dy01 < -1e-5:
                    continue
                mask[row_off + px] = 1

    if dilate_px > 0:
        # Separable horizontal + vertical dilation
        tmp = bytearray(sw * sh)
        for y in range(sh):
            row = y * sw
            for x in range(sw):
                if mask[row + x]:
                    x0 = max(0, x - dilate_px)
                    x1 = min(sw - 1, x + dilate_px)
                    for xx in range(x0, x1 + 1):
                        tmp[row + xx] = 1
        out = bytearray(sw * sh)
        for y in range(sh):
            row = y * sw
            for x in range(sw):
                if tmp[row + x]:
                    y0 = max(0, y - dilate_px)
                    y1 = min(sh - 1, y + dilate_px)
                    for yy in range(y0, y1 + 1):
                        out[yy * sw + x] = 1
        return out
    return mask


# ------------------------- Material Color Grading Helpers -------------------------
def clean_fidelity_fringe(slot_buf, sw, sh, mode="skin"):
    """Remove 1-2px saturated cyan/rainbow fringe pixels baked into raw KonoFan texture_00 edges.

    Only touches pixels within 2px of transparency that have unnaturally high cyan/green/yellow
    chroma relative to the material; interior pixels and warm dark-brown outlines are untouched.
    """
    # Build transparency proximity mask (within 2px of alpha < 160)
    near_edge = bytearray(sw * sh)
    for y in range(sh):
        row = y * sw
        for x in range(sw):
            a = slot_buf[(row + x) * 4 + 3]
            if a == 0:
                continue
            is_near = a < 220
            if not is_near:
                for dy in (-2, -1, 0, 1, 2):
                    ny = y + dy
                    if ny < 0 or ny >= sh:
                        is_near = True
                        break
                    nrow = ny * sw
                    for dx in (-2, -1, 0, 1, 2):
                        nx = x + dx
                        if nx < 0 or nx >= sw or slot_buf[(nrow + nx) * 4 + 3] < 160:
                            is_near = True
                            break
                    if is_near:
                        break
            if is_near:
                near_edge[row + x] = 1

    for y in range(sh):
        row = y * sw
        for x in range(sw):
            idx = row + x
            if not near_edge[idx]:
                continue
            o = idx * 4
            r = slot_buf[o]
            g = slot_buf[o + 1]
            b = slot_buf[o + 2]
            if mode == "skin":
                # Cyan/green/blue fringe on warm peach skin/brown outlines: B > R+4 or G > R+4
                if b > r + 4 or g > r + 4:
                    # Replace with nearest warm interior neighbor
                    sr = sg = sb = cnt = 0
                    for dy in range(-2, 3):
                        ny = y + dy
                        if 0 <= ny < sh:
                            for dx in range(-2, 3):
                                nx = x + dx
                                if 0 <= nx < sw:
                                    no = (ny * sw + nx) * 4
                                    na = slot_buf[no + 3]
                                    nr, ng, nb = slot_buf[no], slot_buf[no + 1], slot_buf[no + 2]
                                    if na >= 200 and nr >= ng and nr >= nb:
                                        sr += nr
                                        sg += ng
                                        sb += nb
                                        cnt += 1
                    if cnt > 0:
                        slot_buf[o] = sr // cnt
                        slot_buf[o + 1] = sg // cnt
                        slot_buf[o + 2] = sb // cnt
                    else:
                        slot_buf[o] = 118
                        slot_buf[o + 1] = 84
                        slot_buf[o + 2] = 74
            elif mode == "bandage":
                # Remove saturated rainbow/cyan/yellow fringe specks on white bandage edge
                sat = max(r, g, b) - min(r, g, b)
                if sat > 28 and not (r > 180 and g > 140 and b > 125 and r > b + 15):
                    sr = sg = sb = cnt = 0
                    for dy in range(-2, 3):
                        ny = y + dy
                        if 0 <= ny < sh:
                            for dx in range(-2, 3):
                                nx = x + dx
                                if 0 <= nx < sw:
                                    no = (ny * sw + nx) * 4
                                    na = slot_buf[no + 3]
                                    nr, ng, nb = slot_buf[no], slot_buf[no + 1], slot_buf[no + 2]
                                    if na >= 200 and (max(nr, ng, nb) - min(nr, ng, nb)) <= 24:
                                        sr += nr
                                        sg += ng
                                        sb += nb
                                        cnt += 1
                    if cnt > 0:
                        slot_buf[o] = sr // cnt
                        slot_buf[o + 1] = sg // cnt
                        slot_buf[o + 2] = sb // cnt


def _is_dark_outline(r, g, b):
    """Detect thin warm dark-brown anime outlines so grading preserves crisp lineart."""
    return r < 95.0 and g < 75.0 and b < 75.0 and (r + g + b) < 220.0


def grade_standard_pixel(r, g, b, wy, is_left_leg):
    """Smooth cel-shading color grade for Standard Option A (preserves gradients & lineart)."""
    if _is_dark_outline(r, g, b):
        return r, g, b

    # Boot cuff & shaft start around wy < -880 (yellow cuff ~ -880..-1045, orange-brown boot < -1045)
    if wy < -850.0:
        yellow_score = _clamp((g - b - 45.0) / 35.0, 0.0, 1.0) * _clamp((g - 135.0) / 35.0, 0.0, 1.0)
        if yellow_score > 0.0 and wy > -1120.0:
            r_y = r * 0.985
            g_y = g * 0.970
            b_y = b * 0.825
            r = r + (r_y - r) * yellow_score
            g = g + (g_y - g) * yellow_score
            b = b + (b_y - b) * yellow_score
            return r, g, b
        sat = max(r, g, b) - min(r, g, b)
        if r > g + 15.0 and g > b + 12.0 and sat > 35.0 and wy < -980.0:
            lum_w = _clamp((r - 85.0) / 60.0, 0.0, 1.0)
            r = r * (1.0 - 0.036 * lum_w)
            g = g * (1.0 - 0.028 * lum_w)
            b = b * (1.0 - 0.072 * lum_w)
            return r, g, b

    # Above boot cuff: right leg (+X, ArtMesh63) is dark grey-purple stocking -> match #5D4D5C (93,77,92)
    if not is_left_leg and wy > -1060.0:
        if not (r > 180.0 and g > 140.0 and b < 130.0) and r < 175.0:
            r = r * 0.810
            g = g * 0.830
            b = b * 0.862

    # Crisp anime under-knee shadow localized tightly to wy in [-732, -640] (peak -688)
    # Matches Standard texture_00 knee-bend shadow in [-762,-642] while leaving shin [-900,-732] 100% bright!
    if -732.0 <= wy <= -640.0:
        if wy >= -688.0:
            w_sh = 0.5 - 0.5 * math.cos(math.pi * _clamp((-640.0 - wy) / 48.0, 0.0, 1.0))
        else:
            w_sh = 0.5 + 0.5 * math.cos(math.pi * _clamp((-688.0 - wy) / 44.0, 0.0, 1.0))
        if is_left_leg:
            s = 1.0 * w_sh
            r = r * (1.0 - s * 0.345)
            g = g * (1.0 - s * 0.390)
            b = b * (1.0 - s * 0.315)
        else:
            s = 1.0 * w_sh
            r = r * (1.0 - s * 0.340)
            g = g * (1.0 - s * 0.385)
            b = b * (1.0 - s * 0.310)

    return r, g, b


def grade_winter_pixel(r, g, b, wy):
    """Smooth cel-shading color grade for Winter W2 (preserve fur cuff, gold buckle, skin)."""
    if _is_dark_outline(r, g, b):
        return r, g, b

    # Below fur cuff (wy < -1110): grade chocolate leather boot while brightening metallic gold buckle!
    if wy < -1095.0:
        # Gold buckle: warm yellow-gold (high R & G, lower B, distinct from dark chocolate leather)
        is_gold = (r > 120.0 and g > 90.0 and (r - b) > 45.0 and (g - b) > 22.0)
        # Cream fur cuff overhang: very bright neutral cream
        is_fur = (r > 185.0 and g > 175.0 and b > 160.0)
        if is_gold:
            # Bright metallic gold buckle toward #D9A93F (217, 169, 63)
            r = _clamp(r * 1.15, 0.0, 255.0)
            g = _clamp(g * 1.15, 0.0, 255.0)
            b = _clamp(b * 0.80, 0.0, 255.0)
            return r, g, b
        if not is_fur and r < 165.0:
            # Chocolate brown leather: draft ~(112, 65, 58) -> target #5A332B (90, 51, 43)
            r = r * 0.820
            g = g * 0.800
            b = b * 0.760
            return r, g, b

    # Bare leg skin above fur cuff: match Winter texture_00 #FCEEE2 (252, 238, 226)
    if wy >= -1040.0 and r > 180.0 and g > 140.0:
        r = r * 0.988
        g = g * 0.996
        b = _clamp(b * 1.008, 0.0, 255.0)
        # Soft anatomical warm peach knee-under shadow around wy in [-755, -640]
        if -755.0 <= wy <= -640.0:
            if wy >= -702.0:
                w_sh = 0.5 - 0.5 * math.cos(math.pi * _clamp((-640.0 - wy) / 62.0, 0.0, 1.0))
            else:
                w_sh = 0.5 + 0.5 * math.cos(math.pi * _clamp((-702.0 - wy) / 53.0, 0.0, 1.0))
            s = 0.82 * w_sh
            r = r * (1.0 - s * 0.048)
            g = g * (1.0 - s * 0.175)
            b = b * (1.0 - s * 0.210)
    return r, g, b


def grade_barefoot_pixel(r, g, b, wy, dist_from_edge=10.0):
    """Harmonize Swimsuit & Bath barefoot skin toward bright KonoFan #FDEEE2 (soft delicate knee)."""
    # Keep true outer/inner silhouette outlines (within 3.5 texels of leg boundary) crisp dark brown!
    if dist_from_edge <= 3.5 and _is_dark_outline(r, g, b):
        return r, g, b
    # Inside the knee interior (wy in [-805, -605], away from silhouette edge):
    # Soften both the heavy pink knee blush AND the harsh diagonal interior crease line from
    # draft_barefoot_legs.png so knees match KonoFan's delicate soft skin shading!
    if -805.0 <= wy <= -605.0:
        if wy > -640.0:
            env = _clamp((-605.0 - wy) / 35.0, 0.0, 1.0)
        elif wy < -765.0:
            env = _clamp((wy - (-805.0)) / 40.0, 0.0, 1.0)
        else:
            env = 1.0
        # Soften harsh interior dark knee slash (dist_from_edge > 3.5) into delicate peach knee crease
        if dist_from_edge > 3.5 and r < 185.0 and g < 155.0:
            in_w = _clamp((dist_from_edge - 3.5) / 3.0, 0.0, 1.0) * env
            r = r + (242.0 - r) * (0.85 * in_w)
            g = g + (212.0 - g) * (0.85 * in_w)
            b = b + (198.0 - b) * (0.85 * in_w)
            return r, g, b
        if r > 155.0 and g > 115.0 and g < 236.0:
            lift = 0.92 * env
            r = r + (251.5 - r) * lift
            g = g + (232.0 - g) * lift
            b = b + (219.0 - b) * lift
            return r, g, b
    if _is_dark_outline(r, g, b):
        return r, g, b
    if r > 190.0 and g > 155.0:
        r = r * 0.992
        g = g * 0.995
        b = b * 0.997
    return r, g, b


def grade_kimono_tabi_zori_pixel(r, g, b, wy):
    """Smooth cel-shading grade for Kimono white tabi, crimson hanao straps, and straw zori."""
    if _is_dark_outline(r, g, b):
        return r, g, b

    # 1. Crimson/vermilion hanao straps: strongly red-dominant (R - G > 45)
    red_excess = r - max(g, b)
    if red_excess > 45.0:
        w_red = _clamp((red_excess - 45.0) / 38.0, 0.0, 1.0)
        # Draft ~(210, 70, 88) -> target #C0283F (192, 40, 63)
        r_t = r * 0.950
        g_t = g * 0.620
        b_t = b * 0.760
        r = r + (r_t - r) * w_red
        g = g + (g_t - g) * w_red
        b = b + (b_t - b) * w_red
        return r, g, b

    # 2. Woven straw zori footbed: warm tan/ochre (R > G > B, G - B > 15, not white tabi)
    if (r - b) > 35.0 and (g - b) > 15.0 and r > 120.0 and b < 175.0:
        bw = _clamp((r - 135.0) / 50.0, 0.0, 1.0)
        r = _clamp(r * (1.0 + 0.068 * bw), 0.0, 255.0)
        g = _clamp(g * (1.0 + 0.108 * bw), 0.0, 255.0)
        b = _clamp(b * (1.0 + 0.165 * bw), 0.0, 255.0)
        return r, g, b

    # 3. White split-toe tabi: #F7F6F3 (247, 246, 243)
    if r > 185.0 and g > 180.0 and b > 175.0:
        r = _clamp(r * 1.004, 0.0, 255.0)
        g = _clamp(g * 1.004, 0.0, 255.0)
        b = _clamp(b * 1.008, 0.0, 255.0)

    return r, g, b


# ------------------------- Generic Leg Slot Synthesizer -------------------------
def synthesize_leg_slot(
    slot_rect,
    world_to_slot,
    slot_to_world,
    fid_buf,
    draft_rgba,
    draft_w,
    draft_h,
    draft_half_x0,
    draft_half_x1,
    draft_y_knee,
    draft_y_bot,
    world_y_knee,
    world_y_bot,
    world_y_seam_top,
    world_y_seam_bot,
    grade_fn,
    target_spans_override=None,
    uv_clip_mask=None,
    gain_bias=None,
):
    """Combine pixel-faithful texture_00 upper leg with silhouette-aligned draft lower leg.

    Guarantees:
    - Above world_y_seam_top: 100% pixel-faithful texture_00 resample.
    - Inside [world_y_seam_bot, world_y_seam_top] (~24 texels): draft left/right outlines are
      aligned sub-texel onto texture_00's outlines and cosine-feathered (zero step/double-edge).
    - Below world_y_seam_bot: smooth relaxation to natural draft aspect ratio (or School_Outfit
      silhouette if target_spans_override is supplied) landing cleanly at world_y_bot.
    """
    sx, sy, sw, sh = [int(v) for v in slot_rect]
    out = bytearray(sw * sh * 4)

    # Row spans of fidelity upper leg (local slot y) and draft leg (draft y)
    fid_spans_raw = compute_row_spans(sw, sh, fid_buf, 0, sw, alpha_thresh=100)
    fid_spans = smooth_spans(fid_spans_raw, radius=2)
    draft_spans_raw = compute_row_spans(draft_w, draft_h, draft_rgba, draft_half_x0, draft_half_x1, alpha_thresh=100)
    draft_spans = smooth_spans(draft_spans_raw, radius=2)
    if not draft_spans:
        raise RuntimeError("Empty draft half [%d, %d)" % (draft_half_x0, draft_half_x1))

    # Map world y -> local slot y
    _, ty_seam_top_g = world_to_slot(0.0, world_y_seam_top)
    _, ty_seam_bot_g = world_to_slot(0.0, world_y_seam_bot)
    _, ty_knee_g = world_to_slot(0.0, world_y_knee)
    _, ty_bot_g = world_to_slot(0.0, world_y_bot)

    ly_seam_top = ty_seam_top_g - sy
    ly_seam_bot = ty_seam_bot_g - sy
    ly_knee = ty_knee_g - sy
    ly_bot = ty_bot_g - sy

    # Uniform scale from draft vertical span [draft_y_knee, draft_y_bot] -> [ly_knee, ly_bot]
    scale_y = (ly_bot - ly_knee) / float(draft_y_bot - draft_y_knee)

    # C1-continuous seam anchor EXACTLY at ly_seam_bot (eliminates any horizontal step/kink!)
    dy_seam_bot = draft_y_knee + (ly_seam_bot - ly_knee) / scale_y
    f_lx_b, f_rx_b = interp_span(fid_spans, ly_seam_bot)
    d_lx_b, d_rx_b = interp_span(draft_spans, dy_seam_bot)
    f_cx_b = 0.5 * (f_lx_b + f_rx_b)
    f_w_b = max(4.0, f_rx_b - f_lx_b)
    d_cx_b = 0.5 * (d_lx_b + d_rx_b)
    d_w_b = max(4.0, d_rx_b - d_lx_b)
    seam_scale_x = f_w_b / d_w_b
    natural_scale_x = scale_y

    gain_r, gain_g, gain_b, bias_r, bias_g, bias_b = (
        gain_bias if gain_bias is not None else (1.0, 1.0, 1.0, 0.0, 0.0, 0.0)
    )

    seam_span = max(1.0, ly_seam_bot - ly_seam_top)

    for ly in range(sh):
        ty_g = sy + ly
        _, wy = slot_to_world(sx + sw * 0.5, ty_g + 0.5)
        row_off = ly * sw

        # Case 1: strictly above seam_top -> pure fidelity zone
        if ly < ly_seam_top:
            for lx in range(sw):
                o = (row_off + lx) * 4
                if uv_clip_mask is not None and not uv_clip_mask[row_off + lx]:
                    continue
                a = fid_buf[o + 3]
                if a > 0:
                    out[o] = fid_buf[o]
                    out[o + 1] = fid_buf[o + 1]
                    out[o + 2] = fid_buf[o + 2]
                    out[o + 3] = a
            continue

        # Compute draft row dy corresponding to local slot row ly
        dy = draft_y_knee + (ly - ly_knee) / scale_y
        if dy < 0.0 or dy > draft_h - 1.0:
            continue

        d_lx, d_rx = interp_span(draft_spans, dy)
        d_cx = 0.5 * (d_lx + d_rx)
        d_w = max(2.0, d_rx - d_lx)

        # Determine target (t_lx, t_rx) for THIS row — guaranteed C1 continuous at BOTH
        # ly_seam_top and ly_seam_bot! Inside the blend band, BOTH fidelity and draft are
        # horizontally mapped to the exact same (t_lx, t_rx) so outlines NEVER double/ghost!
        f_lx_cur = f_rx_cur = f_cx_cur = f_w_cur = 0.0
        if ly <= ly_seam_bot:
            f_lx_cur, f_rx_cur = interp_span(fid_spans, float(ly))
            f_cx_cur = 0.5 * (f_lx_cur + f_rx_cur)
            f_w_cur = max(4.0, f_rx_cur - f_lx_cur)

        if target_spans_override is not None:
            s_lx, s_rx = interp_span(target_spans_override, float(ly))
            if ly <= ly_seam_bot:
                tf = _clamp((ly - ly_seam_top) / seam_span, 0.0, 1.0)
                tf = 0.5 - 0.5 * math.cos(math.pi * tf)
                t_lx = f_lx_cur + (s_lx - f_lx_cur) * tf
                t_rx = f_rx_cur + (s_rx - f_rx_cur) * tf
            else:
                t_lx, t_rx = s_lx, s_rx
            t_cx = 0.5 * (t_lx + t_rx)
            t_w = max(4.0, t_rx - t_lx)
            row_scale_x = t_w / d_w
        else:
            if ly <= ly_seam_bot:
                t_lx, t_rx = f_lx_cur, f_rx_cur
                t_cx = f_cx_cur
                t_w = f_w_cur
                row_scale_x = t_w / d_w
            else:
                # Smooth cosine relaxation from seam_scale_x (at ly_seam_bot) -> natural_scale_x
                # Zero step at ly == ly_seam_bot because relax==0 => row_scale_x==seam_scale_x and d_cx==d_cx_b!
                relax = _clamp((ly - ly_seam_bot) / 110.0, 0.0, 1.0)
                relax = 0.5 - 0.5 * math.cos(math.pi * relax)
                row_scale_x = seam_scale_x + (natural_scale_x - seam_scale_x) * relax
                t_cx = f_cx_b + (d_cx - d_cx_b) * row_scale_x
                t_w = d_w * row_scale_x
                t_lx = t_cx - 0.5 * t_w
                t_rx = t_cx + 0.5 * t_w

        inv_sx = 1.0 / max(1e-6, row_scale_x)
        inv_fid_sx = (f_w_cur / max(1e-6, t_w)) if ly <= ly_seam_bot else 1.0

        # Feather weight (0 = pure fidelity, 1 = pure draft)
        if ly <= ly_seam_bot:
            t_blend = _clamp((ly - ly_seam_top) / seam_span, 0.0, 1.0)
            t_blend = 0.5 - 0.5 * math.cos(math.pi * t_blend)
        else:
            t_blend = 1.0

        for lx in range(sw):
            idx_px = row_off + lx
            if uv_clip_mask is not None and not uv_clip_mask[idx_px]:
                continue
            o = idx_px * 4

            dist_edge = min(lx - t_lx, t_rx - lx)

            # Sample aligned draft
            src_x = d_cx + (lx - t_cx) * inv_sx
            if src_x < draft_half_x0 - 1.0 or src_x > draft_half_x1:
                dr = dg = db = da = 0.0
            else:
                dr, dg, db, da = sample_premul_bilinear(draft_rgba, draft_w, draft_h, src_x, dy)
                if da > 0.0:
                    dr, dg, db = grade_fn(dr, dg, db, wy, dist_edge)

            if t_blend >= 1.0:
                if da > 0.0:
                    if -762.0 <= wy <= -642.0:
                        dr = dr * gain_r + bias_r
                        dg = dg * gain_g + bias_g
                        db = db * gain_b + bias_b
                    out[o] = _u8(dr)
                    out[o + 1] = _u8(dg)
                    out[o + 2] = _u8(db)
                    out[o + 3] = _u8(da)
            else:
                # Sample fidelity warped onto the exact same (t_lx, t_rx) -> ZERO double outline!
                if abs(t_cx - f_cx_cur) < 1e-4 and abs(inv_fid_sx - 1.0) < 1e-4:
                    fa = float(fid_buf[o + 3])
                    fr = float(fid_buf[o])
                    fg = float(fid_buf[o + 1])
                    fb = float(fid_buf[o + 2])
                else:
                    fid_sx = f_cx_cur + (lx - t_cx) * inv_fid_sx
                    fr, fg, fb, fa = sample_premul_bilinear(fid_buf, sw, sh, fid_sx, float(ly))

                if fa <= 0.0 and da <= 0.0:
                    continue
                w_f = 1.0 - t_blend
                w_d = t_blend
                out_a = fa * w_f + da * w_d
                if out_a <= 1e-5:
                    continue
                inv_oa = 1.0 / out_a
                rr = (fr * fa * w_f + dr * da * w_d) * inv_oa
                gg = (fg * fa * w_f + dg * da * w_d) * inv_oa
                bb = (fb * fa * w_f + db * da * w_d) * inv_oa
                if -762.0 <= wy <= -642.0:
                    rr = rr * gain_r + bias_r
                    gg = gg * gain_g + bias_g
                    bb = bb * gain_b + bias_b
                out[o] = _u8(rr)
                out[o + 1] = _u8(gg)
                out[o + 2] = _u8(bb)
                out[o + 3] = _u8(out_a)

    return out


# ------------------------- Kimono Composite Synthesizer -------------------------
# Sleek kimono upper-arm ArtMesh53/54 (|wx|, wy) — Version A Full Wide Furisode:
# - Outer sodeyama gently convex & tangent to bent/hanging elbow (ZERO V-pinch / shelf)
# - Inner under-arm sweeps cleanly from armpit into tamoto (ZERO boxy flap in 00_Skill_01 L)
KIMONO_ARM_FREE_ABS_WORLD = {
    1: (178.0, 748.0),
    2: (208.0, 622.0),
    3: (256.0, 505.0),
    20: (302.0, 462.0),
    19: (368.0, 444.0),
    18: (432.0, 466.0),
    4: (458.0, 526.0),
    5: (447.63, 605.35),
    6: (401.81, 768.34),
}


def _read_moc3_mesh_kfs_and_indices(moc_bytes, mesh_ids):
    """Minimal pure-stdlib .moc3 v2 reader returning {mid: (kfs_pts, indices)} for local UV synthesis."""
    sot = struct.unpack_from("<102I", moc_bytes, 0x40)
    ci = struct.unpack_from("<23I", moc_bytes, sot[0])
    n_am = ci[4]
    n_kf = ci[9]
    ids = [
        bytes(moc_bytes[sot[33] + i * 64 : sot[33] + (i + 1) * 64]).split(b"\x00", 1)[0].decode("ascii", errors="replace")
        for i in range(n_am)
    ]
    kf_beg = struct.unpack_from("<%di" % n_am, moc_bytes, sot[35])
    kf_cnt = struct.unpack_from("<%di" % n_am, moc_bytes, sot[36])
    v_cnt = struct.unpack_from("<%di" % n_am, moc_bytes, sot[43])
    idx_beg = struct.unpack_from("<%di" % n_am, moc_bytes, sot[45])
    idx_cnt = struct.unpack_from("<%di" % n_am, moc_bytes, sot[46])
    kf_xy_beg = struct.unpack_from("<%di" % n_kf, moc_bytes, sot[70])
    want = set(mesh_ids)
    out = {}
    for ai, mid in enumerate(ids):
        if mid not in want:
            continue
        v = v_cnt[ai]
        k0, kc = kf_beg[ai], kf_cnt[ai]
        kfs = []
        for k in range(kc):
            off = sot[71] + kf_xy_beg[k0 + k] * 4
            flat = struct.unpack_from("<%df" % (v * 2), moc_bytes, off)
            kfs.append([(flat[2 * i], flat[2 * i + 1]) for i in range(v)])
        off_i = sot[79] + idx_beg[ai] * 2
        indices = list(struct.unpack_from("<%dh" % idx_cnt[ai], moc_bytes, off_i))
        out[mid] = (kfs, indices)
    return out


def _kimono_forearm_canonical_st(orig_k1_pts, sign_x=1.0):
    """Canonical (s in [0,1], t in [0,1]) UV parametrization of ArtMesh34/21 matching moc3_graft.py."""
    pts = [(sign_x * x, y) for x, y in orig_k1_pts]
    y_top = 77.0
    st_list = []
    for x, y in pts:
        if y > -40.0:
            cap_t = _clamp((y - (-40.0)) / (y_top - (-40.0)), 0.0, 1.0)
            rad = math.sqrt(max(0.02, 1.0 - 0.78 * cap_t * cap_t))
            x_l = -126.0 * rad
            x_r = 104.0 * rad
        else:
            f2 = _clamp((-40.0 - y) / (-40.0 - (-485.0)), 0.0, 1.0)
            x_l = -126.0 + (-182.7 - (-126.0)) * f2
            x_r = 104.0 + (157.1 - 104.0) * f2
        s = _clamp((x - x_l) / max(10.0, x_r - x_l), 0.0, 1.0)
        y_bot = -485.0 + 53.3 * (s ** 1.15)
        t = _clamp((y_top - y) / max(10.0, y_top - y_bot), 0.0, 1.0)
        st_list.append((s, t))
    return st_list


def _kimono_cuff_canonical_pq(orig_k2_pts, sign_x=1.0):
    """Canonical (p in [-1,1], q in [-1,1]) UV parametrization of ArtMesh18/86 matching moc3_graft.py."""
    pts = [(sign_x * x, y) for x, y in orig_k2_pts]
    cx = 0.5 * (min(p[0] for p in pts) + max(p[0] for p in pts))
    cy = 0.5 * (min(p[1] for p in pts) + max(p[1] for p in pts))
    rx = 0.5 * (max(p[0] for p in pts) - min(p[0] for p in pts))
    ry = 0.5 * (max(p[1] for p in pts) - min(p[1] for p in pts))
    return [((x - cx) / rx, (y - cy) / ry) for x, y in pts]


def _synthesize_kimono_forearm_slot(orig_k1_pts, orig_indices, slot, sign_x=1.0):
    """Synthesize seamless KonoFan #B7342A wide furisode forearm front shell for ArtMesh34/21."""
    sx, sy, sw, sh = [int(v) for v in slot]
    pad_x, pad_y = 24.0, 24.0
    uw = sw - 2.0 * pad_x
    uh = sh - 2.0 * pad_y
    st_list = _kimono_forearm_canonical_st(orig_k1_pts, sign_x=sign_x)

    uv_top_flat = []
    for s, t in st_list:
        u_local = s if sign_x > 0 else (1.0 - s)
        tx = sx + pad_x + u_local * uw
        ty = sy + pad_y + t * uh
        uv_top_flat.extend((tx / float(TEX_SIZE), ty / float(TEX_SIZE)))

    stub = {"vertexCount": len(st_list), "vertexUvsTopOrigin": uv_top_flat, "indices": orig_indices}
    uv_mask = rasterize_uv_triangle_mask(stub, slot, dilate_px=2)

    buf = bytearray(sw * sh * 4)
    # Smooth quarter-ellipse inner elbow dome strictly inside coarse polygon (v52-v53-v54) so
    # ArtMesh21/34 forms an organic rounded arc over blue hakama when SHOULDER_L=+11 in 00_Wait_01.
    s_edge = 0.052
    s_c = 0.58
    t_top = 0.024
    t_c = 0.255
    rx = s_c - s_edge
    ry = t_c - t_top

    for ly in range(sh):
        t = (ly + 0.5 - pad_y) / uh
        row_off = ly * sw
        for lx in range(sw):
            idx_p = row_off + lx
            if not uv_mask[idx_p]:
                continue
            u_loc = (lx + 0.5 - pad_x) / uw
            s = u_loc if sign_x > 0 else (1.0 - u_loc)

            rr, gg, bb = 183.0, 52.0, 42.0  # Exact KonoFan #B7342A

            # Subtle folded fabric bevel right along curved sodeguchi front lip (ZERO vertical dark lines on -lx/+lx!)
            lip_env = _smoothstep(0.02, 0.18, s) * _smoothstep(0.98, 0.82, s)
            lip_sh = _smoothstep(0.92, 0.995, t) * 0.14 * (0.25 + 0.75 * lip_env)
            rr = rr * (1.0 - lip_sh) + 136.0 * lip_sh
            gg = gg * (1.0 - lip_sh) + 30.0 * lip_sh
            bb = bb * (1.0 - lip_sh) + 26.0 * lip_sh

            # Crisp #361412 ink outline STRICTLY along curved sodeguchi front lip (t -> 1),
            # smoothly tapering at BOTH s->0 and s->1 into the red silk (ZERO pasted rectangular apron edges!)
            d_bot_px = (1.0 - t) * uh
            if d_bot_px < 3.0:
                ol_lip = _clamp((2.7 - d_bot_px) / 1.3, 0.0, 1.0) * (0.15 + 0.85 * lip_env) * 0.88
                rr = rr * (1.0 - ol_lip) + 52.0 * ol_lip
                gg = gg * (1.0 - ol_lip) + 19.0 * ol_lip
                bb = bb * (1.0 - ol_lip) + 18.0 * ol_lip

            # Signed distance (texture px, >0 inside) to smooth elliptical top-inner dome & inner edge
            s_in_curve = s_edge * (1.0 - 0.80 * _smoothstep(t_c, 0.70, t))
            if s < s_c and t < t_c:
                nx = (s_c - s) / rx
                ny = (t_c - t) / ry
                q = math.hypot(nx, ny)
                if q > 1e-6:
                    gx = nx / (q * rx * uw)
                    gy = ny / (q * ry * uh)
                    d_dome_px = (1.0 - q) / math.hypot(gx, gy)
                else:
                    d_dome_px = 999.0
            elif t < t_c:
                d_dome_px = (t - t_top) * uh
            else:
                d_dome_px = (s - s_in_curve) * uw

            if s < s_c or t < t_c:
                cov = _clamp((d_dome_px + 1.2) / 2.4, 0.0, 1.0)
            else:
                cov = 1.0

            # Subtle dark-crimson silhouette rim ONLY along the rounded top-inner dome bordering blue hakama,
            # fading to 0 cleanly before red-on-red overlaps (ArtMesh54/53 above s>0.34, tamoto below t>0.44)
            if cov > 0.0 and d_dome_px < 3.0:
                s_fade = 1.0 - _smoothstep(0.18, 0.34, s)
                t_fade = 1.0 - _smoothstep(0.26, 0.44, t)
                rim_env = s_fade * t_fade
                if rim_env > 0.01:
                    ol_in = _clamp((2.1 - d_dome_px) / 1.1, 0.0, 1.0) * 0.65 * rim_env
                    rr = rr * (1.0 - ol_in) + 58.0 * ol_in
                    gg = gg * (1.0 - ol_in) + 21.0 * ol_in
                    bb = bb * (1.0 - ol_in) + 20.0 * ol_in

            o = idx_p * 4
            buf[o] = _u8(rr)
            buf[o + 1] = _u8(gg)
            buf[o + 2] = _u8(bb)
            buf[o + 3] = _u8(cov * 255.0)
    return slot, buf


def _synthesize_kimono_cuff_slot(orig_k2_pts, orig_indices, slot, sign_x=1.0):
    """Synthesize deep crimson-burgundy sodeguchi-ura inner cuff cavity for ArtMesh18/86."""
    sx, sy, sw, sh = [int(v) for v in slot]
    pad_x, pad_y = 22.0, 22.0
    uw = sw - 2.0 * pad_x
    uh = sh - 2.0 * pad_y
    pq_list = _kimono_cuff_canonical_pq(orig_k2_pts, sign_x=sign_x)

    uv_top_flat = []
    for p, q in pq_list:
        u_loc = 0.5 * (p + 1.0) if sign_x > 0 else 0.5 * (1.0 - p)
        v_loc = 0.5 * (1.0 - q)
        tx = sx + pad_x + u_loc * uw
        ty = sy + pad_y + v_loc * uh
        uv_top_flat.extend((tx / float(TEX_SIZE), ty / float(TEX_SIZE)))

    stub = {"vertexCount": len(pq_list), "vertexUvsTopOrigin": uv_top_flat, "indices": orig_indices}
    uv_mask = rasterize_uv_triangle_mask(stub, slot, dilate_px=2)

    buf = bytearray(sw * sh * 4)
    for ly in range(sh):
        v_loc = (ly + 0.5 - pad_y) / uh
        q = 1.0 - 2.0 * v_loc
        row_off = ly * sw
        for lx in range(sw):
            idx_p = row_off + lx
            if not uv_mask[idx_p]:
                continue
            u_loc = (lx + 0.5 - pad_x) / uw
            p = (2.0 * u_loc - 1.0) if sign_x > 0 else (1.0 - 2.0 * u_loc)
            r = math.hypot(p, q)
            if r > 1.06:
                continue

            depth = _clamp(0.48 + 0.52 * q - 0.30 * (r * r), 0.0, 1.0)
            if depth < 0.5:
                f = depth * 2.0
                rr = 146.0 * (1.0 - f) + 94.0 * f
                gg = 36.0 * (1.0 - f) + 20.0 * f
                bb = 31.0 * (1.0 - f) + 19.0 * f
            else:
                f = (depth - 0.5) * 2.0
                rr = 94.0 * (1.0 - f) + 52.0 * f
                gg = 20.0 * (1.0 - f) + 10.0 * f
                bb = 19.0 * (1.0 - f) + 11.0 * f

            edge_px = (1.0 - r) * min(uw, uh) * 0.5
            # Crisp warm dark-crimson anime rim (blends naturally over red tamoto while staying razor-sharp against collar/obi!)
            if edge_px < 2.6:
                ol = _clamp((2.3 - edge_px) / 1.3, 0.0, 1.0) * 0.72
                rr = rr * (1.0 - ol) + 74.0 * ol
                gg = gg * (1.0 - ol) + 21.0 * ol
                bb = bb * (1.0 - ol) + 20.0 * ol

            cov = _clamp(edge_px + 1.0, 0.0, 1.0)
            if cov <= 0.01:
                continue
            o = idx_p * 4
            buf[o] = _u8(rr)
            buf[o + 1] = _u8(gg)
            buf[o + 2] = _u8(bb)
            buf[o + 3] = _u8(cov * 255.0)
    return slot, buf


def _eval_poly_x_at_y(pts, wy):
    """Piecewise-linear interpolate x(wy) along monotonic-y control polyline pts=[(x,y), ...]."""
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        lo = y0 if y0 <= y1 else y1
        hi = y1 if y0 <= y1 else y0
        if lo - 1e-5 <= wy <= hi + 1e-5:
            if abs(y1 - y0) < 1e-6:
                return 0.5 * (x0 + x1)
            t = (wy - y0) / (y1 - y0)
            return x0 + (x1 - x0) * t
    return pts[0][0] if wy > max(pts[0][1], pts[-1][1]) else pts[-1][0]


def _paint_sakura_blossom(buf, sw, sh, cx, cy, radius, angle_rad, petal_rgb, center_rgb):
    """Paint a chubby cel-shaded 5-petal KonoFan sakura blossom matching texture_00's shoulder motif."""
    r_box = int(math.ceil(radius * 1.15)) + 2
    x0 = max(0, int(math.floor(cx)) - r_box)
    x1 = min(sw - 1, int(math.ceil(cx)) + r_box)
    y0 = max(0, int(math.floor(cy)) - r_box)
    y1 = min(sh - 1, int(math.ceil(cy)) + r_box)
    pr, pg, pb = petal_rgb
    cr, cg, cb = center_rgb

    # Precompute 5 overlapping round sakura petal centers + tip clefts
    petals = []
    for k in range(5):
        ang = angle_rad + k * (2.0 * math.pi / 5.0)
        ca, sa = math.cos(ang), math.sin(ang)
        petals.append((ca, sa))

    for ly in range(y0, y1 + 1):
        dy = (ly + 0.5) - cy
        for lx in range(x0, x1 + 1):
            o = (ly * sw + lx) * 4
            if buf[o + 3] < 200:
                continue
            dx = (lx + 0.5) - cx
            dist = math.hypot(dx, dy)
            if dist > radius * 1.12:
                continue
            # Union of 5 chubby heart-notched petals around center
            best_d = -10.0
            for ca, sa in petals:
                # Local petal coords: u along petal axis, v perpendicular
                u = dx * ca + dy * sa
                v = -dx * sa + dy * ca
                # Chubby oval petal centered at u = 0.50*R, rx = 0.48*R, ry = 0.36*R
                pu = (u - 0.48 * radius) / (0.50 * radius)
                pv = v / (0.37 * radius)
                d_oval = (1.0 - math.hypot(pu, pv)) * (0.42 * radius)
                # Tiny V-notch cleft at outer petal tip (u ~ 0.94*R, v ~ 0)
                n_u = (u - 0.98 * radius) / (0.14 * radius)
                n_v = v / (0.075 * radius)
                cleft = max(0.0, 1.0 - math.hypot(n_u, n_v)) * (0.13 * radius)
                d_p = d_oval - cleft
                if d_p > best_d:
                    best_d = d_p
            if best_d <= -0.8:
                continue
            cov = _clamp(best_d + 0.5, 0.0, 1.0)
            # KonoFan crimson-maroon central stamen ring/star
            if dist < radius * 0.27:
                theta = math.atan2(dy, dx) - angle_rad
                star_r = radius * (0.17 + 0.08 * max(0.0, math.cos(5.0 * theta)))
                c_w = _clamp((star_r - dist) / max(0.8, radius * 0.06) + 0.5, 0.0, 1.0)
                rr = pr * (1.0 - c_w) + cr * c_w
                gg = pg * (1.0 - c_w) + cg * c_w
                bb = pb * (1.0 - c_w) + cb * c_w
            else:
                rr, gg, bb = pr, pg, pb
            buf[o] = _u8(buf[o] * (1.0 - cov) + rr * cov)
            buf[o + 1] = _u8(buf[o + 1] * (1.0 - cov) + gg * cov)
            buf[o + 2] = _u8(buf[o + 2] * (1.0 - cov) + bb * cov)


def _eval_smooth_arm_x(ctrl_pts, wy):
    """Smooth cosine-interpolated x(wy) through monotonic-y control points (zero polygonal kinks)."""
    for i in range(len(ctrl_pts) - 1):
        x0, y0 = ctrl_pts[i]
        x1, y1 = ctrl_pts[i + 1]
        lo = y0 if y0 <= y1 else y1
        hi = y1 if y0 <= y1 else y0
        if lo - 1e-5 <= wy <= hi + 1e-5:
            if abs(y1 - y0) < 1e-6:
                return 0.5 * (x0 + x1)
            t = _clamp((wy - y0) / (y1 - y0), 0.0, 1.0)
            # Gentle C1 blend with linear to keep segment chord strictly inside mesh triangles
            ts = 0.65 * t + 0.35 * (0.5 - 0.5 * math.cos(math.pi * t))
            return x0 + (x1 - x0) * ts
    return ctrl_pts[0][0] if wy > max(ctrl_pts[0][1], ctrl_pts[-1][1]) else ctrl_pts[-1][0]


def _synthesize_kimono_upper_arm_slot(tex0_buf, tex0_w, tex0_h, draw_info, slot_cfg, mid):
    """Synthesize expanded furisode upper-arm under-sleeve drape for ArtMesh53 / ArtMesh54.

    - Preserves 100% of glued shoulder region & shoulder sakura flowers from texture_00.
    - Smoothly expands under-arm kimono sleeve pouch (tamoto/miyatsukuchi) in exact KonoFan
      #B7342A crimson with lower dark-charcoal gradient, sakura blossoms, and #381513 lineart.
    - Clips strictly inside the patched 21-vertex UV triangle mask (+2px AA << 8px bleed).
    """
    slot = slot_cfg["slot"]
    bbox = slot_cfg["world_bbox"]
    sx, sy, sw, sh = [int(v) for v in slot]
    x0, y0, x1, y1 = bbox
    sign = -1.0 if mid == "ArtMesh53" else 1.0

    def w2s(wx, wy):
        return (
            sx + (wx - x0) / (x1 - x0) * sw,
            sy + (y1 - wy) / (y1 - y0) * sh,
        )

    def s2w(tx, ty):
        return (
            x0 + (tx - sx) / float(sw) * (x1 - x0),
            y1 - (ty - sy) / float(sh) * (y1 - y0),
        )

    _, _, fid_buf = rasterize_fidelity_mesh(tex0_buf, tex0_w, tex0_h, draw_info, w2s, slot)

    # Build exact UV triangle mask of the NEW patched 21-vertex mesh so zero pixels leak outside UV+2px!
    vp_orig = draw_info["vertexPositions"]
    n_v = draw_info["vertexCount"]
    patched_uv_top = [0.0] * (n_v * 2)
    for vi in range(n_v):
        if vi in KIMONO_ARM_FREE_ABS_WORLD:
            ax, wy_v = KIMONO_ARM_FREE_ABS_WORLD[vi]
            wx_v = sign * ax
        else:
            wx_v = vp_orig[2 * vi]
            wy_v = vp_orig[2 * vi + 1]
        tx_v, ty_v = w2s(wx_v, wy_v)
        patched_uv_top[2 * vi] = tx_v / float(TEX_SIZE)
        patched_uv_top[2 * vi + 1] = ty_v / float(TEX_SIZE)

    patched_draw_stub = {
        "vertexCount": n_v,
        "vertexUvsTopOrigin": patched_uv_top,
        "indices": draw_info["indices"],
    }
    uv_mask_inner = rasterize_uv_triangle_mask(patched_draw_stub, slot, dilate_px=0)
    uv_mask_clip = rasterize_uv_triangle_mask(patched_draw_stub, slot, dilate_px=1)

    # Sleek wide-sleeved kimono upper drape (Version A Full Wide Furisode):
    # - Outer sodeyama gently convex & tangent to elbow (ZERO V-pinch / shark fin)
    # - Inner under-arm curves naturally behind obi/hakama (ZERO boxy low flap in 00_Skill_01 L)
    inner_ctrl = [
        (202.8, 804.0),
        (180.0, 748.0),
        (210.0, 622.0),
        (258.0, 508.0),
        (304.0, 465.0),
    ]
    outer_ctrl = [
        (356.0, 901.50),
        (395.5, 768.34),
        (427.4, 640.0),
        (434.3, 624.0),
        (444.5, 588.0),
        (453.5, 550.0),
        (456.5, 520.0),
        (448.0, 490.0),
        (429.0, 468.0),
    ]

    out = bytearray(sw * sh * 4)
    for ly in range(sh):
        row_off = ly * sw
        for lx in range(sw):
            idx_p = row_off + lx
            if not uv_mask_clip[idx_p]:
                continue
            wx, wy = s2w(sx + lx + 0.5, sy + ly + 0.5)
            ax = abs(wx)
            o = idx_p * 4

            # Above wy >= 624 on the outer shoulder-arm half (ax >= 305), preserve fid_buf 100% verbatim
            # so KonoFan's outer shoulder outline & half-pink sakura petal have ZERO double-outline or step!
            if wy >= 803.5 or (wy >= 624.0 and ax >= 305.0):
                fa = fid_buf[o + 3]
                if fa > 0:
                    out[o] = fid_buf[o]
                    out[o + 1] = fid_buf[o + 1]
                    out[o + 2] = fid_buf[o + 2]
                    out[o + 3] = fa
                continue

            if not uv_mask_inner[idx_p]:
                continue

            in_x = _eval_smooth_arm_x(inner_ctrl, max(465.0, wy))
            out_x = _eval_smooth_arm_x(outer_ctrl, max(468.0, wy))
            if ax < in_x - 1.5 or ax > out_x + 1.5:
                continue

            if ax <= 304.0:
                bot_y = 465.0
            elif ax <= 368.0:
                u1 = (ax - 304.0) / (368.0 - 304.0)
                bot_y = 465.0 - 19.0 * math.sin(math.pi * 0.5 * u1)
            else:
                u2 = _clamp((ax - 368.0) / max(1.0, 429.0 - 368.0), 0.0, 1.0)
                bot_y = 446.0 + (468.0 - 446.0) * (u2 ** 1.5)

            d_in = ax - in_x
            d_out = out_x - ax
            d_bot = wy - bot_y
            edge_dist = min(d_in, d_out, d_bot)
            if edge_dist < -1.0:
                continue

            cov = _clamp(edge_dist + 0.6, 0.0, 1.0)
            rr, gg, bb = 183.0, 52.0, 42.0

            diag_arm = 203.0 + (345.0 - 203.0) * _clamp((804.0 - wy) / 340.0, 0.0, 1.1)
            under_depth = _clamp((diag_arm - ax) / 85.0, 0.0, 1.0)
            if under_depth > 0.0:
                sh_amt = 0.08 * (under_depth ** 1.15)
                rr = rr * (1.0 - sh_amt) + 148.0 * sh_amt
                gg = gg * (1.0 - sh_amt) + 36.0 * sh_amt
                bb = bb * (1.0 - sh_amt) + 30.0 * sh_amt

            # Crisp 2.2px #361412 outer sodeyama outline extending smoothly down to elbow overlap (wy=472..505)
            if d_out < 2.25:
                vis_ol = _smoothstep(472.0, 505.0, wy)
                ol_w = _clamp(2.25 - d_out, 0.0, 1.0) * 0.90 * vis_ol
                rr = rr * (1.0 - ol_w) + 52.0 * ol_w
                gg = gg * (1.0 - ol_w) + 19.0 * ol_w
                bb = bb * (1.0 - ol_w) + 18.0 * ol_w

            # Clean inner under-arm outline visible on extended arm (00_Skill_01 L)
            if d_in < 2.15 and wy < 760.0:
                vis_in = _smoothstep(480.0, 535.0, wy)
                ol_in = _clamp(2.15 - d_in, 0.0, 1.0) * 0.85 * vis_in
                rr = rr * (1.0 - ol_in) + 52.0 * ol_in
                gg = gg * (1.0 - ol_in) + 19.0 * ol_in
                bb = bb * (1.0 - ol_in) + 18.0 * ol_in

            # Smoothly feather outer shoulder cel-shadow from fid_buf across wy=624->578 (zero crease step!)
            if 578.0 < wy < 624.0 and ax >= 305.0 and fid_buf[o + 3] >= 200 and d_out > 2.2:
                bt_out = _smoothstep(578.0, 624.0, wy)
                rr = rr * (1.0 - bt_out) + float(fid_buf[o]) * bt_out
                gg = gg * (1.0 - bt_out) + float(fid_buf[o + 1]) * bt_out
                bb = bb * (1.0 - bt_out) + float(fid_buf[o + 2]) * bt_out

            # Smoothly blend shoulder sakura flowers from fid_buf on the inner shoulder (wy > 685, ax < 305),
            # while erasing fid_buf's old tight inner diagonal outline!
            if wy > 685.0 and fid_buf[o + 3] >= 200:
                fr, fg, fb = float(fid_buf[o]), float(fid_buf[o + 1]), float(fid_buf[o + 2])
                old_in_edge = 202.7 + (251.7 - 202.7) * _clamp((804.0 - wy) / 151.8, 0.0, 1.25)
                is_old_inner_border = (ax < old_in_edge + 8.5 and not (fr > 195.0 and fb > 155.0))
                if not is_old_inner_border:
                    bt = _clamp((wy - 685.0) / 45.0, 0.0, 1.0)
                    rr = rr * (1.0 - bt) + fr * bt
                    gg = gg * (1.0 - bt) + fg * bt
                    bb = bb * (1.0 - bt) + fb * bt

            out[o] = _u8(rr)
            out[o + 1] = _u8(gg)
            out[o + 2] = _u8(bb)
            out[o + 3] = _u8(cov * 255.0)

    # Place all 3 upper-arm blossoms cleanly above wy >= 632 so ArtMesh34/21 never slices a blossom in 00_Shame_01!
    c1_x, c1_y = w2s(sign * 304.0, 668.0)
    c2_x, c2_y = w2s(sign * 258.0, 638.0)
    c3_x, c3_y = w2s(sign * 348.0, 634.0)
    ts_r1, ts_r2, ts_r3 = 23.0, 15.0, 12.0
    _paint_sakura_blossom(out, sw, sh, c1_x - sx, c1_y - sy, ts_r1, 0.20 * sign, (254.0, 252.0, 254.0), (145.0, 42.0, 42.0))
    _paint_sakura_blossom(out, sw, sh, c2_x - sx, c2_y - sy, ts_r2, -0.38 * sign, (246.0, 162.0, 202.0), (145.0, 42.0, 42.0))
    _paint_sakura_blossom(out, sw, sh, c3_x - sx, c3_y - sy, ts_r3, 0.62 * sign, (254.0, 252.0, 254.0), (145.0, 42.0, 42.0))

    return slot, out


def _sample_row_navy_pleat_rgb(fid_buf, sw, sh, ly, lx_start, step_dir):
    """Sample authentic KonoFan navy hakama pleat face RGB (ignoring dark crease lines & white sakura AA)."""
    cands = []
    for dist in range(6, 54, 2):
        lx = lx_start + step_dir * dist
        if 0 <= lx < sw:
            o = (ly * sw + lx) * 4
            if fid_buf[o + 3] >= 245:
                r, g, b = fid_buf[o], fid_buf[o + 1], fid_buf[o + 2]
                # Reject white/pink sakura & AA halo (r > 56 or g > 62) and reject dark pleat-crease lines (b < 38)
                if 24 <= r <= 56 and 26 <= g <= 62 and 38 <= b <= 116 and b >= g + 12:
                    cands.append((b, float(r), float(g), float(b)))
    if cands:
        cands.sort()
        # Pick upper-quartile pleat face color (avoids dark crease valleys)
        pick = cands[(len(cands) * 3) // 4]
        return pick[1], pick[2], pick[3]
    for dly in (-10, 10, -20, 20, -32, 32, -45, 45):
        nly = ly + dly
        if 0 <= nly < sh:
            for dist in (10, 18, 28, 40):
                lx = lx_start + step_dir * dist
                if 0 <= lx < sw:
                    o = (nly * sw + lx) * 4
                    if fid_buf[o + 3] >= 245:
                        r, g, b = fid_buf[o], fid_buf[o + 1], fid_buf[o + 2]
                        if 24 <= r <= 56 and 26 <= g <= 62 and 38 <= b <= 116 and b >= g + 12:
                            return float(r), float(g), float(b)
    return 36.0, 41.0, 72.0


def _build_smoothed_pleat_profile(fid_buf, sw, sh, ly_min, ly_max, row_spans_fid, is_left):
    """Build vertically smoothed per-row (r,g,b) navy pleat color so ZERO horizontal bands appear."""
    raw = {}
    for ly in range(ly_min, ly_max + 1):
        sp = row_spans_fid.get(ly)
        if sp is None:
            sp = row_spans_fid.get(min(row_spans_fid.keys(), key=lambda r: abs(r - ly)))
        edge_lx = sp[1] if is_left else sp[0]
        raw[ly] = _sample_row_navy_pleat_rgb(fid_buf, sw, sh, ly, edge_lx, -1 if is_left else 1)
    smoothed = {}
    win = 32
    for ly in range(ly_min, ly_max + 1):
        sr = sg = sb = 0.0
        cnt = 0
        for k in range(max(ly_min, ly - win), min(ly_max, ly + win) + 1):
            c = raw[k]
            sr += c[0]
            sg += c[1]
            sb += c[2]
            cnt += 1
        inv = 1.0 / max(1, cnt)
        smoothed[ly] = (sr * inv, sg * inv, sb * inv)
    return smoothed


def synthesize_kimono_slots(tex0_buf, tex0_w, tex0_h, draw_map, slot_cfgs, draft_rgba, draft_w, draft_h, base_moc_bytes=None):
    """Synthesize composite texture_01 for New Year Kimono (ArtMesh208/209/210 + ArtMesh53/54 + wide furisode ArtMesh34/21/18/86).

    - Eliminates the center vertical hakama gap across all swaying motions by extending ArtMesh209
      pleated navy fabric leftward to wx=-58 and ArtMesh208 center box-pleat overlap rightward to
      wx=+18..+23.5, reconstructing the half-sliced white sakura blossom on ArtMesh208 cleanly.
    - Eliminates the floating dark gap between skirt hem and feet by extending opaque (#F7F6F3,
      alpha=255) white tabi ankles all the way up behind the original navy hakama hem (wy=-1365),
      casting a crisp 11px cel-shaded cool-lavender contact shadow (#C4C7DA) directly below the
      actual per-column hakama hem contour, and compositing the faithful navy hakama ON TOP.
    - Synthesizes Version A full wide furisode upper-arm (ArtMesh53/54), forearm front shell
      (ArtMesh34/21), and deep crimson-burgundy sodeguchi-ura cuff cavity (ArtMesh18/86).
    """
    draft_mid = draft_w // 2
    slots_out = {}

    for arm_mid in ("ArtMesh53", "ArtMesh54"):
        if arm_mid in slot_cfgs and arm_mid in draw_map:
            slots_out[arm_mid] = _synthesize_kimono_upper_arm_slot(
                tex0_buf, tex0_w, tex0_h, draw_map[arm_mid], slot_cfgs[arm_mid], arm_mid
            )

    if base_moc_bytes is not None:
        sleeve_kfs = _read_moc3_mesh_kfs_and_indices(
            base_moc_bytes, ("ArtMesh34", "ArtMesh21", "ArtMesh18", "ArtMesh86")
        )
        for mid, sign_x in (("ArtMesh34", 1.0), ("ArtMesh21", -1.0)):
            if mid in slot_cfgs and mid in sleeve_kfs:
                kfs, indices = sleeve_kfs[mid]
                slots_out[mid] = _synthesize_kimono_forearm_slot(kfs[1], indices, slot_cfgs[mid]["slot"], sign_x=sign_x)
        for mid, sign_x in (("ArtMesh18", 1.0), ("ArtMesh86", -1.0)):
            if mid in slot_cfgs and mid in sleeve_kfs:
                kfs, indices = sleeve_kfs[mid]
                slots_out[mid] = _synthesize_kimono_cuff_slot(kfs[2], indices, slot_cfgs[mid]["slot"], sign_x=sign_x)

    for mid in ("ArtMesh208", "ArtMesh209", "ArtMesh210"):
        cfg = slot_cfgs[mid]
        slot = cfg["slot"]
        bbox = cfg["world_bbox"]
        sx, sy, sw, sh = [int(v) for v in slot]
        x0, y0, x1, y1 = bbox

        def make_mappers(x0_=x0, y0_=y0, x1_=x1, y1_=y1, sx_=sx, sy_=sy, sw_=sw, sh_=sh):
            def w2s(wx, wy):
                return (
                    sx_ + (wx - x0_) / (x1_ - x0_) * sw_,
                    sy_ + (y1_ - wy) / (y1_ - y0_) * sh_,
                )

            def s2w(tx, ty):
                return (
                    x0_ + (tx - sx_) / float(sw_) * (x1_ - x0_),
                    y1_ - (ty - sy_) / float(sh_) * (y1_ - y0_),
                )

            return w2s, s2w

        w2s, s2w = make_mappers()
        _, _, fid_buf = rasterize_fidelity_mesh(tex0_buf, tex0_w, tex0_h, draw_map[mid], w2s, slot)

        if mid == "ArtMesh210":
            # Back hakama panel: hug the front hakama hem cleanly down to wy=-1412 with rich navy inner pleat detail
            out = bytearray(sw * sh * 4)
            col_bot = {}
            for lx in range(sw):
                for ly in range(sh - 1, -1, -1):
                    o = (ly * sw + lx) * 4
                    if fid_buf[o + 3] >= 200:
                        col_bot[lx] = (ly, fid_buf[o], fid_buf[o + 1], fid_buf[o + 2])
                        break
            if col_bot:
                lx_min = min(col_bot.keys())
                lx_max = max(col_bot.keys())
                _, ty_ext_bot = w2s(0.0, -1412.0)
                ly_bot_f = ty_ext_bot - sy
                for lx in range(lx_min, lx_max + 1):
                    if lx not in col_bot:
                        continue
                    by, cr, cg, cb = col_bot[lx]
                    u = (lx - lx_min) / max(1.0, float(lx_max - lx_min))
                    arch = 1.0 - 0.14 * ((2.0 * u - 1.0) ** 2)
                    target_by = max(float(by), by + (ly_bot_f - by) * arch)
                    for ly in range(max(0, by - 2), min(sh, int(math.ceil(target_by)) + 1)):
                        t = _clamp((ly - by) / max(1.0, target_by - by), 0.0, 1.0)
                        db_edge = target_by - ly
                        ea = _clamp(db_edge + 0.5, 0.0, 1.0)
                        dl = lx - (lx_min + 1.5 * t)
                        dr = (lx_max - 1.5 * t) - lx
                        ea = min(ea, _clamp(dl + 0.8, 0.0, 1.0), _clamp(dr + 0.8, 0.0, 1.0))
                        if ea <= 0.0:
                            continue
                        # Visible deep navy-indigo inner back hem (#24294A) with crisp 1.5px #161930 rim
                        pleat_wave = 0.94 + 0.08 * math.cos(u * math.pi * 6.0)
                        rim = 0.68 if db_edge < 1.6 else 1.0
                        rr = (cr * (1.0 - 0.45 * t) + 36.0 * (0.45 * t)) * pleat_wave * rim
                        gg = (cg * (1.0 - 0.45 * t) + 41.0 * (0.45 * t)) * pleat_wave * rim
                        bb = (cb * (1.0 - 0.45 * t) + 74.0 * (0.45 * t)) * pleat_wave * rim
                        o = (ly * sw + lx) * 4
                        out[o] = _u8(rr)
                        out[o + 1] = _u8(gg)
                        out[o + 2] = _u8(bb)
                        out[o + 3] = _u8(ea * 255.0)

            _composite_over(out, fid_buf, sw, sh)
            slots_out[mid] = (slot, out)
            continue

        # Front hakama panels (ArtMesh208 viewer-left -X [ro=79], ArtMesh209 viewer-right +X [ro=78])
        is_left = (mid == "ArtMesh208")

        # Step A: Build fid_full = fid_buf + seamless center box-pleat overlap across wx=0!
        fid_full = bytearray(fid_buf)
        row_spans_fid = {}
        for ly in range(sh):
            ro_y = ly * sw
            l_x = -1
            r_x = -1
            for lx in range(sw):
                if fid_buf[(ro_y + lx) * 4 + 3] >= 185:
                    if l_x < 0:
                        l_x = lx
                    r_x = lx
            if l_x >= 0:
                row_spans_fid[ly] = (l_x, r_x)

        if row_spans_fid:
            ly_min_f = min(row_spans_fid.keys())
            ly_max_f = max(row_spans_fid.keys())
            # Determine inner hem bottom ly from a column ~8 texels inside the inner edge
            l_bot_in, r_bot_in = row_spans_fid[ly_max_f - 3] if (ly_max_f - 3) in row_spans_fid else row_spans_fid[ly_max_f]
            ref_in_lx = max(0, r_bot_in - 8) if is_left else min(sw - 1, l_bot_in + 8)
            ly_inner_hem = ly_max_f
            for ly_scan in range(sh - 1, -1, -1):
                if fid_buf[(ly_scan * sw + ref_in_lx) * 4 + 3] >= 200:
                    ly_inner_hem = ly_scan
                    break

            pleat_rgb_by_row = _build_smoothed_pleat_profile(
                fid_buf, sw, sh, ly_min_f, ly_inner_hem, row_spans_fid, is_left
            )

            for ly in range(ly_min_f, ly_inner_hem + 1):
                sp = row_spans_fid.get(ly)
                if sp is None:
                    sp = row_spans_fid.get(min(row_spans_fid.keys(), key=lambda r: abs(r - ly)))
                l_orig, r_orig = sp
                _, wy = s2w(sx + 0.5 * sw, sy + ly + 0.5)
                db_hem = float(ly_inner_hem - ly)
                sr, sg, sb = pleat_rgb_by_row[ly]

                if is_left:
                    # ArtMesh208 (ro=79, on top): extend crisp front center box-pleat rightward to wx=+18..+23.5
                    wx_target = 18.0 + 5.5 * _clamp((wy + 1400.0) / 2100.0, 0.0, 1.0)
                    tx_t, _ = w2s(wx_target, wy)
                    rx_target = min(sw - 3, max(r_orig, int(round(tx_t - sx))))
                    # Erase 3-texel old truncation outline at r_orig-3..r_orig and extend cleanly to rx_target
                    start_lx = max(l_orig, r_orig - 3)
                    ext_span = max(1.0, float(rx_target - start_lx))
                    for lx in range(start_lx, rx_target + 2):
                        de = float(rx_target) - lx + 0.4
                        ea = min(_clamp(de + 0.6, 0.0, 1.0), _clamp(db_hem + 0.8, 0.0, 1.0))
                        if ea <= 0.0:
                            continue
                        # Preserve bright white sakura petal pixels at the cut boundary!
                        oo = (ly * sw + lx) * 4
                        if fid_buf[oo + 3] >= 180 and fid_buf[oo] > 140 and fid_buf[oo + 2] > 145:
                            continue
                        u_p = _clamp((lx - start_lx) / ext_span, 0.0, 1.0)
                        # Subtle pleat valley at u_p~0.16, flat crisp box-pleat face across center, crisp dark-indigo edge
                        valley = 1.0 - 0.14 * math.exp(-(((u_p - 0.16) / 0.11) ** 2))
                        shade = (0.99 - 0.05 * u_p) * valley
                        if de < 1.7 or db_hem < 1.6:
                            # Crisp KonoFan dark-indigo outer box-pleat outline (#1B1F3A)
                            rr, gg, bb = 26.0, 30.0, 56.0
                        else:
                            rr, gg, bb = sr * shade, sg * shade, sb * shade
                        if ea >= 0.99 or fid_full[oo + 3] == 0 or lx >= r_orig - 3:
                            fid_full[oo] = _u8(rr)
                            fid_full[oo + 1] = _u8(gg)
                            fid_full[oo + 2] = _u8(bb)
                            fid_full[oo + 3] = _u8(max(float(fid_full[oo + 3]) if lx < r_orig - 2 else 0.0, ea * 255.0))
                else:
                    # ArtMesh209 (ro=78, underneath 208): extend pleated navy fabric leftward to wx=-58!
                    top_taper = _clamp((wy - 540.0) / 190.0, 0.0, 1.0)
                    wx_target = -58.0 + 16.0 * top_taper
                    tx_t, _ = w2s(wx_target, wy)
                    lx_target = max(3, min(l_orig, int(round(tx_t - sx))))
                    end_lx = min(r_orig, l_orig + 3)
                    ext_span = max(1.0, float(end_lx - lx_target))
                    for lx in range(lx_target - 1, end_lx + 1):
                        de = lx - float(lx_target) + 0.4
                        ea = min(_clamp(de + 0.6, 0.0, 1.0), _clamp(db_hem + 0.8, 0.0, 1.0))
                        if ea <= 0.0:
                            continue
                        oo = (ly * sw + lx) * 4
                        u_p = _clamp((end_lx - lx) / ext_span, 0.0, 1.0)
                        # Realistic inner pleat shading (#2E3468 -> #24294A) with crisp vertical pleat crease at u_p~0.48
                        crease = 1.0 - 0.22 * math.exp(-(((u_p - 0.48) / 0.06) ** 2))
                        shade = (0.97 - 0.08 * u_p) * crease
                        if de < 1.6 or db_hem < 1.6:
                            rr, gg, bb = 26.0, 30.0, 55.0
                        else:
                            rr, gg, bb = sr * shade, sg * shade, sb * shade
                        fid_full[oo] = _u8(rr)
                        fid_full[oo + 1] = _u8(gg)
                        fid_full[oo + 2] = _u8(bb)
                        fid_full[oo + 3] = _u8(max(float(fid_full[oo + 3]) if lx > l_orig + 2 else 0.0, ea * 255.0))

            # Step B: Reconstruct the half-sliced white sakura blossom on ArtMesh208 (wy in [-615, -545])
            # into an authentic uncut KonoFan 5-petal sakura flower matching the intact blossom below-left!
            if is_left:
                sakura_rows = []
                for ly in range(ly_min_f, ly_inner_hem):
                    _, wy = s2w(sx + 0.5 * sw, sy + ly + 0.5)
                    if not (-615.0 <= wy <= -545.0):
                        continue
                    _, r_orig = row_spans_fid.get(ly, (0, 0))
                    if r_orig <= 10:
                        continue
                    for lx_chk in range(max(0, r_orig - 3), r_orig + 1):
                        oc = (ly * sw + lx_chk) * 4
                        if fid_buf[oc + 3] >= 180 and fid_buf[oc] > 180 and fid_buf[oc + 2] > 185:
                            sakura_rows.append((ly, r_orig))
                            break
                if sakura_rows:
                    ly_s0 = sakura_rows[0][0]
                    ly_s1 = sakura_rows[-1][0]
                    cy_sak = 0.5 * (ly_s0 + ly_s1)
                    cx_sak = float(sakura_rows[len(sakura_rows) // 2][1]) - 3.5
                    r_sak = max(9.5, 0.52 * (ly_s1 - ly_s0))
                    sr_nav, sg_nav, sb_nav = pleat_rgb_by_row[int(round(cy_sak))]
                    # Repaint clean navy background over the old half-cut blob [cx_sak-16..cx_sak+16],
                    # then stamp a crisp whole KonoFan 5-petal white sakura flower with navy stamen center!
                    for ly_c in range(max(0, int(cy_sak - r_sak - 3)), min(sh, int(cy_sak + r_sak + 4))):
                        sr_r, sg_r, sb_r = pleat_rgb_by_row.get(ly_c, (sr_nav, sg_nav, sb_nav))
                        for lx_c in range(max(0, int(cx_sak - r_sak - 4)), min(sw, int(cx_sak + r_sak + 4))):
                            oc = (ly_c * sw + lx_c) * 4
                            if fid_full[oc + 3] >= 200 and fid_full[oc] > 75:
                                fid_full[oc] = _u8(sr_r * 0.96)
                                fid_full[oc + 1] = _u8(sg_r * 0.96)
                                fid_full[oc + 2] = _u8(sb_r * 0.96)
                    _paint_sakura_blossom(
                        fid_full,
                        sw,
                        sh,
                        cx_sak,
                        cy_sak,
                        r_sak,
                        0.18,
                        (254.0, 254.0, 255.0),
                        (42.0, 47.0, 78.0),
                    )

        # Measure actual column bottom contour of fid_full (around wy ≈ -1393 above the ankles!)
        col_bot_full = {}
        for lx in range(sw):
            for ly in range(sh - 1, -1, -1):
                if fid_full[(ly * sw + lx) * 4 + 3] >= 190:
                    col_bot_full[lx] = ly
                    break

        hx0, hx1 = (0, draft_mid) if is_left else (draft_mid, draft_w)
        d_spans = compute_row_spans(draft_w, draft_h, draft_rgba, hx0, hx1, alpha_thresh=80)
        d_ys = sorted(d_spans.keys())
        dy_top = float(d_ys[0])
        dy_bot = float(d_ys[-1])
        d_all_lx = min(v[0] for v in d_spans.values())
        d_all_rx = max(v[1] for v in d_spans.values())
        d_foot_w = d_all_rx - d_all_lx
        d_foot_h = dy_bot - dy_top
        d_cx = 0.5 * (d_all_lx + d_all_rx)

        # Opaque white tabi extends UP to wy = -1365.0 (tucking 30..40px behind fid_full's -1393 hem!),
        # while keeping natural foot/zori scale anchored from wy_ankle_ref = -1440 down to sole wy = -1784.0!
        wy_tabi_top = -1365.0
        wy_ankle_ref = -1439.2
        wy_tabi_bot = -1783.2
        wx_foot_center = -205.0 if is_left else 205.0
        ref_foot_h = wy_ankle_ref - wy_tabi_bot
        world_foot_w = ref_foot_h * (d_foot_w / max(1.0, d_foot_h)) * 1.05

        out = bytearray(sw * sh * 4)

        # Layer 1: Subtle 6-7 world px (~3 texels) crisp navy-indigo back-hem rim (#262B4E + #161930 outline)
        # peeking cleanly behind the ankles on both dark AND light backgrounds (ZERO background-black void!).
        if col_bot_full:
            flx_min = min(col_bot_full.keys())
            flx_max = max(col_bot_full.keys())
            if is_left:
                l_start = flx_min + int(0.14 * (flx_max - flx_min))
                l_end = flx_max - 3
            else:
                l_start = flx_min + 3
                l_end = flx_max - int(0.14 * (flx_max - flx_min))
            span_w = max(1.0, float(l_end - l_start))
            for lx in range(max(0, l_start), min(sw, l_end + 1)):
                by_orig = col_bot_full.get(lx)
                if by_orig is None:
                    continue
                u_out = ((l_end - lx) / span_w) if is_left else ((lx - l_start) / span_w)
                if u_out < 0.0 or u_out > 1.0:
                    continue
                # Gentle 3.0-texel (~6.8 world px) curved back-hem rim tapering to 0 at both ends
                arch_rim = math.sin(math.pi * _clamp(u_out, 0.0, 1.0)) ** 0.75
                col_target_bot = float(by_orig) + 3.0 * arch_rim
                ly0_c = max(0, by_orig - 3)
                ly1_c = min(sh - 1, int(math.ceil(col_target_bot)) + 1)
                for ly in range(ly0_c, ly1_c + 1):
                    db = col_target_bot - ly
                    if db < -0.8:
                        continue
                    ea = min(
                        _clamp((lx - l_start) + 0.8, 0.0, 1.0),
                        _clamp((l_end - lx) + 0.8, 0.0, 1.0),
                        _clamp(db + 0.7, 0.0, 1.0),
                    )
                    if ea <= 0.0:
                        continue
                    # Visible indigo inner rim (#262B4E) + crisp 1.2px dark-indigo outline (#161930)
                    if db < 1.2:
                        rr, gg, bb = 22.0, 25.0, 48.0
                    else:
                        rr, gg, bb = 38.0, 43.0, 78.0
                    o = (ly * sw + lx) * 4
                    out[o] = _u8(rr)
                    out[o + 1] = _u8(gg)
                    out[o + 2] = _u8(bb)
                    out[o + 3] = _u8(ea * 255.0)

        # Layer 2: Opaque (alpha=255, ZERO top_fade, ZERO black darkening!) warm-white split-toe tabi
        # (#F7F6F3) + crimson hanao + straw zori extending all the way UP to wy = -1365 behind fid_full!
        _, ty_t0 = w2s(wx_foot_center, wy_tabi_top)
        _, ty_t1 = w2s(wx_foot_center, wy_tabi_bot)
        ly_t0 = max(0, int(math.floor(ty_t0 - sy)))
        ly_t1 = min(sh - 1, int(math.ceil(ty_t1 - sy)))
        for ly in range(ly_t0, ly_t1 + 1):
            row_off = ly * sw
            for lx in range(sw):
                wx, wy = s2w(sx + lx + 0.5, sy + ly + 0.5)
                if wy > wy_tabi_top or wy < wy_tabi_bot - 2.0:
                    continue
                if wy <= wy_ankle_ref:
                    v_frac = (wy_ankle_ref - wy) / max(1.0, ref_foot_h)
                    if v_frac > 1.0:
                        continue
                    ank_t = _clamp(v_frac / 0.45, 0.0, 1.0)
                    ank_scale = 0.83 + 0.17 * (0.5 - 0.5 * math.cos(math.pi * ank_t))
                    dy = dy_top + (0.08 + 0.92 * v_frac) * d_foot_h
                else:
                    # Straight cylindrical white tabi ankle shaft extending up behind the hakama hem
                    up_t = _clamp((wy - wy_ankle_ref) / max(1.0, wy_tabi_top - wy_ankle_ref), 0.0, 1.0)
                    ank_scale = 0.83 - 0.02 * up_t
                    dy = dy_top + (0.08 - 0.02 * up_t) * d_foot_h

                cur_foot_w = world_foot_w * ank_scale
                dx = d_cx + (wx - wx_foot_center) / max(1.0, cur_foot_w) * d_foot_w
                if dx < hx0 - 1.0 or dx > hx1:
                    continue
                r, g, b, a = sample_premul_bilinear(draft_rgba, draft_w, draft_h, dx, dy)
                if a <= 1.0:
                    continue
                r, g, b = grade_kimono_tabi_zori_pixel(r, g, b, wy)

                # Crisp 11 world px (~5 texels) cel-shaded cool-lavender contact shadow (#C4C6D8 -> #F7F6F3)
                # cast directly underneath the ACTUAL per-column front hakama hem col_bot_full[lx]!
                by_hem = col_bot_full.get(lx)
                if by_hem is not None and not _is_dark_outline(r, g, b):
                    d_below_hem = float(ly - by_hem)
                    if -2.0 <= d_below_hem <= 5.2:
                        # Crisp 2-tone anime skirt contact shadow easing smoothly at 3.2..5.2 texels
                        sh_w = 1.0 - _clamp((d_below_hem - 2.8) / 2.4, 0.0, 1.0)
                        sh_w *= 0.88
                        r = r * (1.0 - sh_w) + 196.0 * sh_w
                        g = g * (1.0 - sh_w) + 198.0 * sh_w
                        b = b * (1.0 - sh_w) + 216.0 * sh_w

                o = (row_off + lx) * 4
                sa = a / 255.0
                da = out[o + 3] / 255.0
                oa = sa + da * (1.0 - sa)
                if oa > 1e-6:
                    inv_oa = 1.0 / oa
                    out[o] = _u8((r * sa + out[o] * da * (1.0 - sa)) * inv_oa)
                    out[o + 1] = _u8((g * sa + out[o + 1] * da * (1.0 - sa)) * inv_oa)
                    out[o + 2] = _u8((b * sa + out[o + 2] * da * (1.0 - sa)) * inv_oa)
                    out[o + 3] = _u8(oa * 255.0)

        # Layer 3: Composite faithful pleated hakama (fid_full) cleanly ON TOP!
        _composite_over(out, fid_full, sw, sh)
        slots_out[mid] = (slot, out)

    return slots_out


def _composite_over(dst, src, sw, sh):
    """Porter-Duff src OVER dst in-place for local slot RGBA bytearrays."""
    n = sw * sh
    for i in range(n):
        o = i * 4
        sa_i = src[o + 3]
        if sa_i == 0:
            continue
        if sa_i == 255 or dst[o + 3] == 0:
            dst[o] = src[o]
            dst[o + 1] = src[o + 1]
            dst[o + 2] = src[o + 2]
            dst[o + 3] = sa_i
        else:
            sa = sa_i / 255.0
            da = dst[o + 3] / 255.0
            inv_sa = 1.0 - sa
            oa = sa + da * inv_sa
            inv_oa = 1.0 / oa
            dst[o] = _u8((src[o] * sa + dst[o] * da * inv_sa) * inv_oa)
            dst[o + 1] = _u8((src[o + 1] * sa + dst[o + 1] * da * inv_sa) * inv_oa)
            dst[o + 2] = _u8((src[o + 2] * sa + dst[o + 2] * da * inv_sa) * inv_oa)
            dst[o + 3] = _u8(oa * 255.0)


def _clean_and_blit_slot(canvas, slot_rect, slot_buf):
    """Apply R09 alpha cleanup (alpha>=250->255, alpha<=5->0, zero RGB when alpha==0) & blit."""
    sx, sy, sw, sh = [int(v) for v in slot_rect]
    for ly in range(sh):
        ty = sy + ly
        if ty < 0 or ty >= TEX_SIZE:
            continue
        src_row = ly * sw
        dst_row = ty * TEX_SIZE
        for lx in range(sw):
            tx = sx + lx
            if tx < 0 or tx >= TEX_SIZE:
                continue
            so = (src_row + lx) * 4
            a = slot_buf[so + 3]
            if a <= 5:
                continue
            if a >= 250:
                a = 255
            do = (dst_row + tx) * 4
            canvas[do] = slot_buf[so]
            canvas[do + 1] = slot_buf[so + 1]
            canvas[do + 2] = slot_buf[so + 2]
            canvas[do + 3] = a


# ------------------------- Main Synthesis Entry Point -------------------------
def synthesize_texture(model_rel, draft_path, out_path, use_numpy=True, gain_bias=None):
    """Synthesize deterministic 2048x2048 RGBA texture_01.png for model_rel."""
    model_rel = model_rel.strip("/")
    if model_rel not in TARGET_MESHES:
        raise ValueError("Unknown Task 6 target model: %r" % (model_rel,))

    # Standard 4 variants ALL synthesize from canonical Megumin_Standard -> byte-identical!
    src_rel = CANONICAL_STANDARD_REL if model_rel in STANDARD_MODELS else model_rel
    src_dir = CLASSIFIED_ROOT / src_rel
    tex0_path = src_dir / "textures/texture_00.png"
    base_moc = _resolve_baseline_moc(src_rel)
    mesh_ids = TARGET_MESHES[src_rel]

    tex0_w, tex0_h, tex0_buf = png_io.read_png_rgba(tex0_path, use_numpy=use_numpy)
    dw, dh, draft_raw = png_io.read_png_rgba(draft_path, use_numpy=use_numpy)
    draft_rgba = extract_draft_foreground(dw, dh, draft_raw, bg_thresh=18)
    draw_map = inspect_moc_drawables(base_moc, mesh_ids)

    canvas = bytearray(TEX_SIZE * TEX_SIZE * 4)

    if src_rel == CANONICAL_STANDARD_REL:
        # Standard 4 Variants (Option A): use verified School_Outfit UV transform & hull!
        school_moc = next((CLASSIFIED_ROOT / SCHOOL_REL).glob("*.moc3"))
        school_tex1 = CLASSIFIED_ROOT / SCHOOL_REL / "textures/texture_01.png"
        sw_t, sh_t, school_buf = png_io.read_png_rgba(school_tex1, use_numpy=use_numpy)
        school_draws = inspect_moc_drawables(school_moc, ["ArtMesh27", "ArtMesh63"])

        d_mid = dw // 2
        for mid, is_left, hx0, hx1 in (
            ("ArtMesh27", True, 0, d_mid),
            ("ArtMesh63", False, d_mid, dw),
        ):
            au, bu, av, bv = SCHOOL_UV_AFFINE[mid]
            slot = SCHOOL_SLOTS[mid]
            sx, sy, sw_s, sh_s = slot

            def make_sm(au_=au, bu_=bu, av_=av, bv_=bv):
                return (
                    lambda wx, wy: (au_ * wx + bu_, av_ * wy + bv_),
                    lambda tx, ty: ((tx - bu_) / au_, (ty - bv_) / av_),
                )

            w2s, s2w = make_sm()
            _, _, fid_buf = rasterize_fidelity_mesh(tex0_buf, tex0_w, tex0_h, draw_map[mid], w2s, slot)
            if is_left:
                clean_fidelity_fringe(fid_buf, sw_s, sh_s, mode="bandage")

            # Extract School_Outfit's verified painted leg silhouette in local slot coordinates
            school_slot_buf = bytearray(sw_s * sh_s * 4)
            for ly in range(sh_s):
                src_o = ((sy + ly) * sw_t + sx) * 4
                dst_o = (ly * sw_s) * 4
                school_slot_buf[dst_o : dst_o + sw_s * 4] = school_buf[src_o : src_o + sw_s * 4]
            school_spans = smooth_spans(compute_row_spans(sw_s, sh_s, school_slot_buf, 0, sw_s, alpha_thresh=100), radius=3)
            # Clip cleanly to School_Outfit's exact 29-vertex UV triangle hull (+2px AA, well inside 8px bleed)
            uv_mask = rasterize_uv_triangle_mask(school_draws[mid], slot, dilate_px=2)

            # Determine draft vertical landmarks (knee ~f=0.35 -> y≈552, sole -> y=1166)
            d_spans = compute_row_spans(dw, dh, draft_rgba, hx0, hx1, alpha_thresh=80)
            d_ys = sorted(d_spans.keys())
            dy_top, dy_bot = float(d_ys[0]), float(d_ys[-1])
            dy_knee = dy_top + 0.355 * (dy_bot - dy_top)
            # School painted boot sole is at ty=1256 -> wy = (1256 - 117.808) / -0.652174 = -1745.2
            wy_bot_school = (1256.5 - bv) / av

            slot_buf = synthesize_leg_slot(
                slot_rect=slot,
                world_to_slot=w2s,
                slot_to_world=s2w,
                fid_buf=fid_buf,
                draft_rgba=draft_rgba,
                draft_w=dw,
                draft_h=dh,
                draft_half_x0=hx0,
                draft_half_x1=hx1,
                draft_y_knee=dy_knee,
                draft_y_bot=dy_bot,
                world_y_knee=-585.0,
                world_y_bot=wy_bot_school,
                world_y_seam_top=-560.0,
                world_y_seam_bot=-620.0,
                grade_fn=lambda r, g, b, wy, de, il=is_left: grade_standard_pixel(r, g, b, wy, il),
                target_spans_override=school_spans,
                uv_clip_mask=uv_mask,
                gain_bias=gain_bias,
            )
            _clean_and_blit_slot(canvas, slot, slot_buf)

    elif src_rel == "03_Event_Limited/Megumin_New_Year_Kimono":
        slot_cfgs = _load_slots_config(src_rel)
        base_moc_bytes = base_moc.read_bytes()
        slots_out = synthesize_kimono_slots(
            tex0_buf, tex0_w, tex0_h, draw_map, slot_cfgs, draft_rgba, dw, dh, base_moc_bytes=base_moc_bytes
        )
        for mid, (slot, sbuf) in slots_out.items():
            _clean_and_blit_slot(canvas, slot, sbuf)

    else:
        # Grid leg models: Winter W2, Swimsuit Barefoot, Bath Barefoot
        slot_cfgs = _load_slots_config(src_rel)
        d_mid = dw // 2
        is_winter = ("Winter" in src_rel)

        for idx_m, mid in enumerate(mesh_ids):
            hx0, hx1 = (0, d_mid) if idx_m == 0 else (d_mid, dw)
            cfg = slot_cfgs[mid]
            slot = cfg["slot"]
            bbox = cfg["world_bbox"]
            sx, sy, sw_s, sh_s = [int(v) for v in slot]
            x0, y0, x1, y1 = bbox

            def make_gm(x0_=x0, y0_=y0, x1_=x1, y1_=y1, sx_=sx, sy_=sy, sw_=sw_s, sh_=sh_s):
                return (
                    lambda wx, wy: (
                        sx_ + (wx - x0_) / (x1_ - x0_) * sw_,
                        sy_ + (y1_ - wy) / (y1_ - y0_) * sh_,
                    ),
                    lambda tx, ty: (
                        x0_ + (tx - sx_) / float(sw_) * (x1_ - x0_),
                        y1_ - (ty - sy_) / float(sh_) * (y1_ - y0_),
                    ),
                )

            w2s, s2w = make_gm()
            _, _, fid_buf = rasterize_fidelity_mesh(tex0_buf, tex0_w, tex0_h, draw_map[mid], w2s, slot)
            if not is_winter:
                clean_fidelity_fringe(fid_buf, sw_s, sh_s, mode="skin")

            d_spans = compute_row_spans(dw, dh, draft_rgba, hx0, hx1, alpha_thresh=80)
            d_ys = sorted(d_spans.keys())
            dy_top, dy_bot = float(d_ys[0]), float(d_ys[-1])

            if is_winter:
                # Winter draft: knee center at f ≈ 0.35 (y ≈ 463), sole at y = 1213
                dy_knee = dy_top + 0.350 * (dy_bot - dy_top)
                wy_knee = -618.0
                wy_seam_top = -575.0
                wy_seam_bot = -645.0
                g_fn = lambda r, g, b, wy, de: grade_winter_pixel(r, g, b, wy)
            else:
                # Barefoot draft: knee center at f ≈ 0.43 (y ≈ 605), toe tips at y = 1158
                dy_knee = dy_top + 0.435 * (dy_bot - dy_top)
                wy_knee = -605.0
                wy_seam_top = -580.0
                wy_seam_bot = -648.0
                g_fn = grade_barefoot_pixel

            # Painted sole lands at -1793.5 so moc3_graft's +3 texel (~4.5 world px) pad hits -1798.0!
            slot_buf = synthesize_leg_slot(
                slot_rect=slot,
                world_to_slot=w2s,
                slot_to_world=s2w,
                fid_buf=fid_buf,
                draft_rgba=draft_rgba,
                draft_w=dw,
                draft_h=dh,
                draft_half_x0=hx0,
                draft_half_x1=hx1,
                draft_y_knee=dy_knee,
                draft_y_bot=dy_bot,
                world_y_knee=wy_knee,
                world_y_bot=-1793.5,
                world_y_seam_top=wy_seam_top,
                world_y_seam_bot=wy_seam_bot,
                grade_fn=g_fn,
                target_spans_override=None,
                uv_clip_mask=None,
                gain_bias=gain_bias,
            )
            _clean_and_blit_slot(canvas, slot, slot_buf)

    png_bytes = png_io.write_png_rgba(out_path, TEX_SIZE, TEX_SIZE, canvas, use_numpy=use_numpy)
    return hashlib.sha256(png_bytes).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Task 6 deterministic 2048x2048 RGBA texture synthesizer")
    ap.add_argument("--model", required=True, help="Relative path under classified/Megumin/")
    ap.add_argument("--draft", required=True, help="Path to frozen concept draft PNG")
    ap.add_argument("--out", required=True, help="Output path for 2048x2048 RGBA texture_01.png")
    ap.add_argument("--no-numpy", action="store_true", help="Force pure-stdlib PNG path")
    ap.add_argument("--gain-bias-json", default=None, help="Optional JSON [gr,gg,gb,br,bg,bb] seam calibration")
    args = ap.parse_args(argv)

    gb = None
    if args.gain_bias_json:
        gb = tuple(float(x) for x in json.loads(pathlib.Path(args.gain_bias_json).read_text(encoding="utf-8")))
        if len(gb) != 6:
            raise SystemExit("ERROR: --gain-bias-json must contain 6 floats [gr,gg,gb,br,bg,bb]")

    sha = synthesize_texture(
        model_rel=args.model,
        draft_path=args.draft,
        out_path=args.out,
        use_numpy=not args.no_numpy,
        gain_bias=gb,
    )
    print("TASK6_TEXTURE_SYNTH_OK sha256=%s" % sha)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
