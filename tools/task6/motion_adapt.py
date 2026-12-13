#!/usr/bin/env python3
"""Task 6 Cubism 4 .motion3.json adapter (RC#1 Curves Target order + RC#2 resting arm order).

Dual-Python (3.12 + 3.14 without numpy/PIL), 100% Python stdlib.

Exports:
  - check_motion_cubism4_order(data) -> (ok, first_bad_index, dropped_count)
  - check_resting_arm_order(data, motion_name) -> (ok, failing_params)
  - normalize_motion_dict(data, motion_name) -> (normalized_dict, stats)

CLI:
  python tools/task6/motion_adapt.py --check-all
  python tools/task6/motion_adapt.py --apply-targets8
"""

import argparse
import copy
import hashlib
import json
import os
import pathlib
import stat
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CLASSIFIED_ROOT = REPO_ROOT / "classified/Megumin"
MOTION_BASELINE_DIR = REPO_ROOT / "Megumin_Live2D_Studio/data/backups/task6_motion_baseline"

TARGET8_MODELS = (
    "01_Standard_Variants/Megumin_Standard",
    "01_Standard_Variants/Megumin_No_Hat_or_Cape",
    "01_Standard_Variants/Megumin_Standard_Eyepatch",
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant",
    "02_Casual_Seasonal/Megumin_Winter_Outfit",
    "02_Casual_Seasonal/Megumin_Swimsuit",
    "02_Casual_Seasonal/Megumin_Bath",
    "03_Event_Limited/Megumin_New_Year_Kimono",
)

NATIVE5_MODELS = (
    "02_Casual_Seasonal/Megumin_Pajamas",
    "03_Event_Limited/Megumin_Cafe_Worker",
    "03_Event_Limited/Megumin_Evening_Dress_Star_Show",
    "03_Event_Limited/Megumin_Legendary_Adventurer",
    "03_Event_Limited/Megumin_Maid_Matching_Pose",
)

TARGET_ORDER_RANK = {
    "Model": 0,
    "Parameter": 1,
    "PartOpacity": 2,
}

KIMONO_MODEL_REL = "03_Event_Limited/Megumin_New_Year_Kimono"

# Exact 5 resting-hand motions adapted 0 -> 0.5 on Megumin_School_Outfit
# (verified against Megumin_Live2d.zip *.bak-before-cubism-adapt-20260727).
ARM_ORDER_05_FIXES = {
    "00_Doubt_01.motion3.json": ("PARAM_ARM_L_ORDER",),
    "00_Happy_01.motion3.json": ("PARAM_ARM_L_ORDER",),
    "00_Puzzle_01.motion3.json": ("PARAM_ARM_R_ORDER", "PARAM_ARM_L_ORDER"),
    "00_Upset_01.motion3.json": ("PARAM_ARM_R_ORDER",),
    "00_Wait_01.motion3.json": ("PARAM_ARM_L_ORDER",),
}


def _motion_basename(motion_name):
    if not motion_name:
        return ""
    name = pathlib.Path(str(motion_name)).name
    if not name.endswith(".motion3.json"):
        if name.endswith(".motion3"):
            name += ".json"
        else:
            name += ".motion3.json"
    return name


def check_motion_cubism4_order(data):
    """Simulate CubismMotion.prototype.doUpdateParameters 3-loop scan.

    Returns (ok: bool, first_bad_index: int | None, dropped_count: int).
    """
    curves = data.get("Curves") or []
    n = len(curves)
    p = 0
    while p < n and curves[p].get("Target") == "Model":
        p += 1
    while p < n and curves[p].get("Target") == "Parameter":
        p += 1
    while p < n and curves[p].get("Target") == "PartOpacity":
        p += 1
    if p == n:
        return True, None, 0
    return False, p, n - p


def _iter_segment_value_indices(seg):
    """Yield indices in Cubism Segments array that hold keyframe/control Y values."""
    if len(seg) < 2:
        return
    yield 1
    i = 2
    n = len(seg)
    while i < n:
        st = seg[i]
        if st in (0, 2, 3):
            if i + 2 < n:
                yield i + 2
            i += 3
        elif st == 1:
            for off in (2, 4, 6):
                if i + off < n:
                    yield i + off
            i += 7
        else:
            break


def check_resting_arm_order(data, motion_name):
    """Verify the 5 resting-hand motions have PARAM_ARM_*_ORDER >= 0.5 (matching School_Outfit).

    Returns (ok: bool, failing_params: list[str]).
    """
    bname = _motion_basename(motion_name)
    req_params = ARM_ORDER_05_FIXES.get(bname)
    if not req_params:
        return True, []
    curves = data.get("Curves") or []
    failing = []
    for pid in req_params:
        found = [c for c in curves if c.get("Target") == "Parameter" and c.get("Id") == pid]
        if not found:
            failing.append(pid)
            continue
        seg = found[0].get("Segments") or []
        vals = [seg[idx] for idx in _iter_segment_value_indices(seg)]
        if not vals or any(float(v) < 0.5 - 1e-6 for v in vals):
            failing.append(pid)
    return len(failing) == 0, failing


def _is_kimono_context(motion_name="", model_rel=""):
    if model_rel and "Megumin_New_Year_Kimono" in str(model_rel):
        return True
    if motion_name and "Megumin_New_Year_Kimono" in str(motion_name):
        return True
    return False


def _find_param_curve(curves, param_id):
    for c in curves:
        if c.get("Target") == "Parameter" and c.get("Id") == param_id:
            return c
    return None


def _curve_y_values(curve):
    seg = curve.get("Segments") if curve else None
    if not isinstance(seg, list) or len(seg) < 2:
        return []
    return [float(seg[i]) for i in _iter_segment_value_indices(seg)]


def _recompute_motion_meta(doc):
    """Keep Meta.CurveCount / TotalSegmentCount / TotalPointCount exact for Cubism 4."""
    meta = doc.get("Meta")
    curves = doc.get("Curves")
    if not isinstance(meta, dict) or not isinstance(curves, list):
        return
    segs = 0
    pts = 0
    for c in curves:
        s = c.get("Segments") or []
        if not isinstance(s, list) or len(s) < 2:
            continue
        pts += 1
        i = 2
        n = len(s)
        while i < n:
            st = s[i]
            segs += 1
            if st in (0, 2, 3):
                pts += 1
                i += 3
            elif st == 1:
                pts += 3
                i += 7
            else:
                break
    meta["CurveCount"] = len(curves)
    meta["TotalSegmentCount"] = segs
    meta["TotalPointCount"] = pts


def _remap_hand_variant(curves, side, src_num, dst_num, duration):
    """Idempotently remap PARAM_HAND_{side}_{src:02d} -> PARAM_HAND_{side}_{dst:02d}.

    Supports both clean swap (dst currently inactive) and complementary merge (src + dst
    cover complementary spans of the motion). Returns True iff curves were modified.
    """
    src_id = "PARAM_HAND_%s_%02d" % (side, src_num)
    dst_id = "PARAM_HAND_%s_%02d" % (side, dst_num)
    src = _find_param_curve(curves, src_id)
    dst = _find_param_curve(curves, dst_id)
    if not src or not dst:
        return False
    sv = _curve_y_values(src)
    if not sv or max(sv) < 0.5:
        return False
    dv = _curve_y_values(dst)
    if not dv or max(dv) < 0.5:
        src["Segments"], dst["Segments"] = dst["Segments"], src["Segments"]
        return True

    # Both src and dst are active on disjoint spans: check remaining active variants on this side.
    other_active = []
    for k in range(1, 13):
        if k in (src_num, dst_num):
            continue
        oc = _find_param_curve(curves, "PARAM_HAND_%s_%02d" % (side, k))
        ov = _curve_y_values(oc)
        if ov and max(ov) > 0.5:
            other_active.append(oc)

    dur = round(float(duration), 3) if duration is not None else float(src["Segments"][-2])
    if not other_active:
        dst["Segments"] = [0, 1, 0, dur, 1]
        src["Segments"] = [0, 0, 0, dur, 0]
        return True
    if len(other_active) == 1:
        oseg = copy.deepcopy(other_active[0]["Segments"])
        for idx in _iter_segment_value_indices(oseg):
            nv = round(1.0 - float(oseg[idx]), 3)
            if abs(nv) < 1e-6:
                nv = 0
            elif abs(nv - 1.0) < 1e-6:
                nv = 1
            oseg[idx] = nv
        dst["Segments"] = oseg
        src["Segments"] = [0, 0, 0, dur, 0]
        return True
    return False


def _transform_curve_values(curves, param_id, pred_fn, map_fn):
    """Apply map_fn to every Y value in Parameter curve `param_id` if pred_fn(vals) holds."""
    c = _find_param_curve(curves, param_id)
    if not c:
        return False
    seg = c.get("Segments")
    if not isinstance(seg, list) or len(seg) < 2:
        return False
    idxs = list(_iter_segment_value_indices(seg))
    vals = [float(seg[i]) for i in idxs]
    if not vals or not pred_fn(vals):
        return False
    changed = False
    for i, old_v in zip(idxs, vals):
        new_v = round(float(map_fn(old_v)), 3)
        if abs(new_v - old_v) > 1e-6:
            seg[i] = new_v
            changed = True
    return changed


def _unmap_v1_shoulder(v):
    """Exact inverse of legacy v1 shoulder compression (threshold -5.5, slope 0.28)."""
    return v if v >= -5.5 else (-5.5 + (v - (-5.5)) / 0.28)


def _unmap_v1_hand_pos(v):
    """Exact inverse of legacy v1 positive hand-rotate compression (threshold 12.0, slope 0.42)."""
    return v if v <= 12.0 else (12.0 + (v - 12.0) / 0.42)


def _compress_from_base_or_v1_shoulder(curves, param_id, target_guard_min, v1_band_hi, thresh, slope):
    """Compress extreme negative shoulder abduction identically from baseline OR legacy v1 input."""
    c = _find_param_curve(curves, param_id)
    vals = _curve_y_values(c)
    if not vals:
        return False
    mn = min(vals)
    if mn >= target_guard_min:
        return False
    is_v1 = (-14.5 <= mn < v1_band_hi)

    def _fn(v):
        bv = _unmap_v1_shoulder(v) if is_v1 else v
        return bv if bv >= thresh else (thresh + (bv - thresh) * slope)

    return _transform_curve_values(curves, param_id, lambda vs: min(vs) < target_guard_min, _fn)


def _compress_from_base_or_v1_hand_pos(curves, param_id, target_guard_max, v1_band_lo, thresh, slope):
    """Compress extreme positive wrist rotation identically from baseline OR legacy v1 input."""
    c = _find_param_curve(curves, param_id)
    vals = _curve_y_values(c)
    if not vals:
        return False
    mx = max(vals)
    if mx <= target_guard_max:
        return False
    is_v1 = (v1_band_lo < mx <= 20.5)

    def _fn(v):
        bv = _unmap_v1_hand_pos(v) if is_v1 else v
        return bv if bv <= thresh else (thresh + (bv - thresh) * slope)

    return _transform_curve_values(curves, param_id, lambda vs: max(vs) > target_guard_max, _fn)


def _adapt_kimono_furisode_pose(curves, bname, duration=None):
    """Gracefully adapt Western-coat poses & hands for New Year Kimono wide furisode sleeves.

    Visual hand catalog (verified via cubism_headless renders of PartHandR/L):
      - 01 (ArtMesh43/68): stiff edge-on flat fingers flaring ~40 deg outward past cuff (avoid on hanging arms)
      - 02 (ArtMesh42/67): slender delicate fingers (keep for Serious_01 L salute)
      - 05 (ArtMesh36/64): compact gentle fist (Happy_02 L chest, Pride_01 waist poise, Serious_01 R)
      - 06 (ArtMesh35/63): relaxed vertically-draped soft-curled hand (gold standard kimono resting hand)
      - 09 (ArtMesh29/57): stiff splayed 4-finger akimbo hip claw (broken whenever shoulder abduction is lowered)

    Strictly idempotent from BOTH task6_motion_baseline AND legacy v1-adapted live motions;
    preserves breathing oscillations, expressive timing, and PARAM_ARM_*_ORDER >= 0.5.
    """
    if not isinstance(curves, list) or not bname.startswith("00_"):
        return []
    patched = []

    if bname == "00_Wait_01.motion3.json":
        # Synchronize idle pose & breathing rhythm 1:1 with Megumin_School_Outfit and all 13 other outfits:
        # keep iconic right-hand-on-hip akimbo (SH_R -24..-23, ARM_R 15, HAND_R_09=1, HAND_R_ROT 20..19,
        # ARM_R_ORDER=1) and left arm hanging pose (SH_L 11..10.7, ARM_L_ORDER=0.5). Only replace stiff
        # outward-flared left hand L_01 with relaxed vertical kimono L_06 (+4 deg wrist poise) so the
        # hanging left hand drapes cleanly inside the wide furisode cuff while preserving exact sway.
        if _remap_hand_variant(curves, "L", 1, 6, duration):
            patched.append("PARAM_HAND_L_01->06")
        if _transform_curve_values(
            curves, "PARAM_HAND_L_ROTATE", lambda vs: max(vs) < 2.0, lambda v: v + 4.0
        ):
            patched.append("PARAM_HAND_L_ROTATE")
        return patched

    if bname == "00_Happy_01.motion3.json":
        # Replace floating splayed claw R_09 & outward flipper L_01 with soft relaxed 06 hands
        # and convert sustained right-arm akimbo bounce into a soft cheerful furisode sway.
        if _remap_hand_variant(curves, "R", 9, 6, duration):
            patched.append("PARAM_HAND_R_09->06")
        if _remap_hand_variant(curves, "L", 1, 6, duration):
            patched.append("PARAM_HAND_L_01->06")
        if _transform_curve_values(
            curves,
            "PARAM_SHOULDER_R_ROTATE",
            lambda vs: min(vs) < -7.0,
            lambda v: (-2.0 + 0.35 * (v - (-27.8))) if v < -18.0 else (v + 6.5),
        ):
            patched.append("PARAM_SHOULDER_R_ROTATE")
        if _transform_curve_values(
            curves,
            "PARAM_ARM_R_ROTATE",
            lambda vs: max(vs) > 8.0,
            lambda v: (v - 18.0) if v > 16.0 else (v - 9.5),
        ):
            patched.append("PARAM_ARM_R_ROTATE")
        if _transform_curve_values(
            curves, "PARAM_HAND_R_ROTATE", lambda vs: max(vs) > 7.5, lambda v: 5.0
        ):
            patched.append("PARAM_HAND_R_ROTATE")
        if _transform_curve_values(
            curves,
            "PARAM_HAND_L_ROTATE",
            lambda vs: min(vs) < -6.0,
            lambda v: v if v >= -2.0 else (-2.0 + (v - (-2.0)) * 0.35),
        ):
            patched.append("PARAM_HAND_L_ROTATE")
        return patched

    if bname == "00_Happy_02.motion3.json":
        # Keep adorable L_05 chest-touch pose intact; replace floating right belly claw (R_01+R_09 -> R_06)
        # & L_01 windup -> L_06, and relax right arm naturally at her side.
        if _remap_hand_variant(curves, "R", 1, 6, duration):
            patched.append("PARAM_HAND_R_01->06")
        if _remap_hand_variant(curves, "R", 9, 6, duration):
            patched.append("PARAM_HAND_R_09->06")
        if _remap_hand_variant(curves, "L", 1, 6, duration):
            patched.append("PARAM_HAND_L_01->06")
        if _compress_from_base_or_v1_shoulder(
            curves, "PARAM_SHOULDER_R_ROTATE", target_guard_min=-9.5, v1_band_hi=-11.5, thresh=-3.0, slope=0.12
        ):
            patched.append("PARAM_SHOULDER_R_ROTATE")
        if _transform_curve_values(
            curves,
            "PARAM_ARM_R_ROTATE",
            lambda vs: max(vs) > 10.0,
            lambda v: v if v <= 2.0 else (2.0 + (v - 2.0) * 0.22),
        ):
            patched.append("PARAM_ARM_R_ROTATE")
        if _compress_from_base_or_v1_hand_pos(
            curves, "PARAM_HAND_R_ROTATE", target_guard_max=11.0, v1_band_lo=13.0, thresh=6.0, slope=0.15
        ):
            patched.append("PARAM_HAND_R_ROTATE")
        return patched

    if bname == "00_Pride_01.motion3.json":
        # Replace colliding belly akimbo claws (R_09/L_09) with confident compact fists (R_05/L_05)
        # resting cleanly in front of obi/hakama with generous spacing; windup 01 -> 06.
        for side in ("R", "L"):
            if _remap_hand_variant(curves, side, 1, 6, duration):
                patched.append("PARAM_HAND_%s_01->06" % side)
            if _remap_hand_variant(curves, side, 9, 5, duration):
                patched.append("PARAM_HAND_%s_09->05" % side)
            if _compress_from_base_or_v1_shoulder(
                curves,
                "PARAM_SHOULDER_%s_ROTATE" % side,
                target_guard_min=-10.5,
                v1_band_hi=-11.5,
                thresh=-5.0,
                slope=0.14,
            ):
                patched.append("PARAM_SHOULDER_%s_ROTATE" % side)
            if _transform_curve_values(
                curves,
                "PARAM_ARM_%s_ROTATE" % side,
                lambda vs: max(vs) > 13.0,
                lambda v: v if v <= 4.0 else (4.0 + (v - 4.0) * 0.35),
            ):
                patched.append("PARAM_ARM_%s_ROTATE" % side)
            if _compress_from_base_or_v1_hand_pos(
                curves,
                "PARAM_HAND_%s_ROTATE" % side,
                target_guard_max=14.0,
                v1_band_lo=15.0,
                thresh=6.0,
                slope=0.22,
            ):
                patched.append("PARAM_HAND_%s_ROTATE" % side)
        return patched

    if bname == "00_Serious_01.motion3.json":
        # Preserve iconic raised L_02 serious salute; replace floating right belly claw (R_09 -> R_05)
        # and compose the right arm neatly at her side.
        if _remap_hand_variant(curves, "R", 9, 5, duration):
            patched.append("PARAM_HAND_R_09->05")
        if _compress_from_base_or_v1_shoulder(
            curves, "PARAM_SHOULDER_R_ROTATE", target_guard_min=-10.0, v1_band_hi=-11.5, thresh=-3.5, slope=0.15
        ):
            patched.append("PARAM_SHOULDER_R_ROTATE")
        if _transform_curve_values(
            curves,
            "PARAM_ARM_R_ROTATE",
            lambda vs: max(vs) > 11.0,
            lambda v: v if v <= 2.0 else (2.0 + (v - 2.0) * 0.33),
        ):
            patched.append("PARAM_ARM_R_ROTATE")
        if _compress_from_base_or_v1_hand_pos(
            curves, "PARAM_HAND_R_ROTATE", target_guard_max=14.0, v1_band_lo=15.0, thresh=6.0, slope=0.20
        ):
            patched.append("PARAM_HAND_R_ROTATE")
        # Keep L shoulder & wrist furisode compression (idempotent with v1)
        if _transform_curve_values(
            curves,
            "PARAM_SHOULDER_L_ROTATE",
            lambda vs: min(vs) < -14.5,
            lambda v: v if v >= -5.5 else (-5.5 + (v - (-5.5)) * 0.28),
        ):
            patched.append("PARAM_SHOULDER_L_ROTATE")
            if _transform_curve_values(
                curves,
                "PARAM_HAND_L_ROTATE",
                lambda vs: max(vs) > 20.0,
                lambda v: v if v <= 12.0 else (12.0 + (v - 12.0) * 0.42),
            ):
                patched.append("PARAM_HAND_L_ROTATE")
        return patched

    if bname == "00_Skill_02.motion3.json":
        # Replace intro R_09 claw + L_01 flipper with seamless R_06/L_06 matching second half;
        # calm intro right-arm akimbo overhang and left outward wrist tilt.
        if _remap_hand_variant(curves, "R", 9, 6, duration):
            patched.append("PARAM_HAND_R_09->06")
        if _remap_hand_variant(curves, "L", 1, 6, duration):
            patched.append("PARAM_HAND_L_01->06")
        if _compress_from_base_or_v1_shoulder(
            curves, "PARAM_SHOULDER_R_ROTATE", target_guard_min=-10.0, v1_band_hi=-11.5, thresh=-3.5, slope=0.16
        ):
            patched.append("PARAM_SHOULDER_R_ROTATE")
        if _transform_curve_values(
            curves,
            "PARAM_ARM_R_ROTATE",
            lambda vs: max(vs) > 12.0,
            lambda v: v if v <= 4.0 else (4.0 + (v - 4.0) * 0.35),
        ):
            patched.append("PARAM_ARM_R_ROTATE")
        if _compress_from_base_or_v1_hand_pos(
            curves, "PARAM_HAND_R_ROTATE", target_guard_max=14.0, v1_band_lo=15.0, thresh=7.0, slope=0.18
        ):
            patched.append("PARAM_HAND_R_ROTATE")
        if _transform_curve_values(
            curves,
            "PARAM_HAND_L_ROTATE",
            lambda vs: min(vs) < -5.0,
            lambda v: v if v >= -1.0 else (-1.0 + (v - (-1.0)) * 0.25),
        ):
            patched.append("PARAM_HAND_L_ROTATE")
        return patched

    # Replace stiff outward-flared hanging/windup 01 hands with relaxed kimono 06 (keeping peak hands intact)
    if bname in (
        "00_Anger_01.motion3.json",
        "00_Appeal_01.motion3.json",
        "00_Excite_01.motion3.json",
        "00_Shame_01.motion3.json",
    ):
        for side in ("R", "L"):
            if _remap_hand_variant(curves, side, 1, 6, duration):
                patched.append("PARAM_HAND_%s_01->06" % side)

    # Soften extreme outward wrist twist on pouting/crying fists & hanging upset hand for clean cuff clearance
    if bname in ("00_Anger_02.motion3.json", "00_Cry_01.motion3.json"):
        for side in ("R", "L"):
            hd_pid = "PARAM_HAND_%s_ROTATE" % side
            if _transform_curve_values(
                curves,
                hd_pid,
                lambda vs: min(vs) < -11.0,
                lambda v: v if v >= -5.0 else (-5.0 + (v - (-5.0)) * 0.25),
            ):
                patched.append(hd_pid)
    elif bname == "00_Upset_01.motion3.json":
        if _transform_curve_values(
            curves,
            "PARAM_HAND_R_ROTATE",
            lambda vs: min(vs) < -6.0,
            lambda v: v if v >= -1.5 else (-1.5 + (v - (-1.5)) * 0.25),
        ):
            patched.append("PARAM_HAND_R_ROTATE")

    # Expressive 00_* motions: smoothly compress extreme outward shoulder abduction (< -14.5 deg)
    # so the upper arm never juts out horizontally detached from the hanging furisode sleeve pouch.
    for side in ("R", "L"):
        sh_pid = "PARAM_SHOULDER_%s_ROTATE" % side
        hd_pid = "PARAM_HAND_%s_ROTATE" % side
        if _transform_curve_values(
            curves,
            sh_pid,
            lambda vs: min(vs) < -14.5,
            lambda v: v if v >= -5.5 else (-5.5 + (v - (-5.5)) * 0.28),
        ):
            patched.append(sh_pid)
            if _transform_curve_values(
                curves,
                hd_pid,
                lambda vs: max(vs) > 20.0,
                lambda v: v if v <= 12.0 else (12.0 + (v - 12.0) * 0.42),
            ):
                patched.append(hd_pid)

    return patched


def normalize_motion_dict(data, motion_name="", model_rel=""):
    """Return (normalized_dict, stats) without mutating input `data`.

    1. Stable-sorts `Curves` strictly into Cubism 4 order: Model -> Parameter -> PartOpacity.
    2. Applies Megumin_School_Outfit's 5 resting-hand 0 -> 0.5 PARAM_ARM_*_ORDER adaptation.
    3. For Megumin_New_Year_Kimono, applies idempotent furisode sleeve arm/shoulder pose adaptation.
    """
    out = copy.deepcopy(data)
    ok_before, first_bad, dropped_before = check_motion_cubism4_order(out)
    curves = out.get("Curves")
    sorted_changed = False
    if isinstance(curves, list):
        sorted_curves = sorted(
            curves,
            key=lambda c: TARGET_ORDER_RANK.get(c.get("Target"), 99),
        )
        if sorted_curves != curves:
            out["Curves"] = sorted_curves
            sorted_changed = True
            curves = sorted_curves

    arm_order_patched = []
    bname = _motion_basename(motion_name)
    req_params = ARM_ORDER_05_FIXES.get(bname)
    if req_params and isinstance(curves, list):
        for c in curves:
            if c.get("Target") == "Parameter" and c.get("Id") in req_params:
                seg = c.get("Segments")
                if not isinstance(seg, list) or len(seg) < 2:
                    continue
                changed_this = False
                for idx in _iter_segment_value_indices(seg):
                    if float(seg[idx]) == 0.0:
                        seg[idx] = 0.5
                        changed_this = True
                if changed_this:
                    arm_order_patched.append(c["Id"])

    kimono_pose_patched = []
    if _is_kimono_context(motion_name=motion_name, model_rel=model_rel):
        dur = (out.get("Meta") or {}).get("Duration")
        kimono_pose_patched = _adapt_kimono_furisode_pose(curves, bname, duration=dur)
        if kimono_pose_patched:
            _recompute_motion_meta(out)

    ok_after, _, dropped_after = check_motion_cubism4_order(out)
    if not ok_after:
        raise RuntimeError(
            "normalize_motion_dict failed to produce valid Cubism 4 order for %s (dropped=%d)"
            % (motion_name, dropped_after)
        )

    stats = {
        "was_unsorted": not ok_before,
        "first_bad_before": first_bad,
        "dropped_before": dropped_before,
        "sorted_changed": sorted_changed,
        "arm_order_patched": arm_order_patched,
        "kimono_pose_patched": kimono_pose_patched,
        "changed": bool(sorted_changed or arm_order_patched or kimono_pose_patched),
    }
    return out, stats


def verify_motion_baseline_backup(rel_paths):
    """Verify task6_motion_baseline/manifest.sha256.json covers every path to modify with intact 0o444 .bak."""
    mpath = MOTION_BASELINE_DIR / "manifest.sha256.json"
    if not mpath.is_file():
        raise RuntimeError(
            "Missing task6_motion_baseline manifest at %s; run ops-gate backup first!" % mpath
        )
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    for rel in rel_paths:
        if rel not in manifest:
            raise RuntimeError("task6_motion_baseline manifest missing required backup entry: %s" % rel)
        meta = manifest[rel]
        bak = MOTION_BASELINE_DIR / meta["backup_file"]
        if not bak.is_file():
            raise RuntimeError("Missing motion baseline backup file: %s" % bak)
        if stat.S_IMODE(bak.stat().st_mode) != 0o444:
            raise RuntimeError("Motion baseline backup not 0o444: %s" % bak)
        raw = bak.read_bytes()
        if len(raw) != meta["bytes"] or hashlib.sha256(raw).hexdigest() != meta["sha256"]:
            raise RuntimeError("Motion baseline backup SHA-256 mismatch: %s" % bak)
    return manifest


def write_json_atomic(path, obj, orig_bytes):
    """Atomically write JSON preserving original CRLF/LF EOL style and trailing newline."""
    use_crlf = b"\r\n" in orig_bytes
    had_trailing_nl = orig_bytes.endswith(b"\n")
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    if had_trailing_nl:
        text += "\n"
    if use_crlf:
        text = text.replace("\n", "\r\n")
    tmp = path.parent / (".adapt_tmp_%d_%s" % (os.getpid(), path.name))
    try:
        tmp.write_bytes(text.encode("utf-8"))
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def cmd_check_all():
    models = sorted(p.parent for p in CLASSIFIED_ROOT.glob("*/*/*.model3.json"))
    total_unsorted = 0
    total_arm0 = 0
    for mdir in models:
        unsorted = 0
        arm0 = 0
        dropped = 0
        for mp in sorted((mdir / "motions").glob("*.motion3.json")):
            data = json.loads(mp.read_text(encoding="utf-8"))
            ok, _, dr = check_motion_cubism4_order(data)
            if not ok:
                unsorted += 1
                dropped += dr
            aok, _ = check_resting_arm_order(data, mp.name)
            if not aok:
                arm0 += 1
        total_unsorted += unsorted
        total_arm0 += arm0
        print(
            "%-36s unsorted=%2d (dropped=%4d) arm_order_0=%d"
            % (mdir.name, unsorted, dropped, arm0)
        )
    print("MOTION_ADAPT_CHECK models=%d total_unsorted=%d total_arm_order_0=%d" % (len(models), total_unsorted, total_arm0))
    return 0


def cmd_apply_models(model_rels):
    # First collect every target .motion3.json that would change (never touching School or native-5!)
    plan = []
    for rel in model_rels:
        mdir = CLASSIFIED_ROOT / rel
        if not mdir.is_dir():
            raise RuntimeError("Missing target model dir: %s" % mdir)
        for mp in sorted((mdir / "motions").glob("*.motion3.json")):
            orig_bytes = mp.read_bytes()
            data = json.loads(orig_bytes.decode("utf-8"))
            norm, stats = normalize_motion_dict(data, mp.name, model_rel=rel)
            if stats["changed"]:
                rel_posix = mp.relative_to(REPO_ROOT).as_posix()
                plan.append((mp, rel_posix, orig_bytes, norm, stats))

    # Require intact 0o444 backup in task6_motion_baseline/ for EVERY file to be written
    verify_motion_baseline_backup([item[1] for item in plan])

    sorted_cnt = 0
    arm05_cnt = 0
    kimono_pose_cnt = 0
    for mp, rel_posix, orig_bytes, norm, stats in plan:
        write_json_atomic(mp, norm, orig_bytes)
        if stats["sorted_changed"]:
            sorted_cnt += 1
        if stats["arm_order_patched"]:
            arm05_cnt += 1
        if stats.get("kimono_pose_patched"):
            kimono_pose_cnt += 1

    # Re-verify all target motions have 0 unsorted and 0 failing resting arm order
    for rel in model_rels:
        mdir = CLASSIFIED_ROOT / rel
        for mp in sorted((mdir / "motions").glob("*.motion3.json")):
            d = json.loads(mp.read_text(encoding="utf-8"))
            ok, bad_idx, dr = check_motion_cubism4_order(d)
            if not ok:
                raise RuntimeError("Post-apply order check failed: %s bad@%s drop=%d" % (mp, bad_idx, dr))
            aok, fparams = check_resting_arm_order(d, mp.name)
            if not aok:
                raise RuntimeError("Post-apply arm_order check failed: %s %r" % (mp, fparams))

    print(
        "TASK6_MOTION_ADAPT_OK targets=%d updated_files=%d sorted=%d arm_order_05=%d kimono_furisode=%d"
        % (len(model_rels), len(plan), sorted_cnt, arm05_cnt, kimono_pose_cnt)
    )
    return 0


def cmd_apply_targets8():
    return cmd_apply_models(TARGET8_MODELS)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Task 6 Cubism 4 .motion3.json adapter")
    grp = ap.add_mutually_exclusive_group(required=True)
    grp.add_argument("--check-all", action="store_true", help="Read-only audit across all 14 models")
    grp.add_argument("--apply-targets8", action="store_true", help="Apply Cubism 4 motion adaptation to 8 target models after backup verification")
    grp.add_argument("--apply-kimono", action="store_true", help="Apply Cubism 4 & furisode hand/pose adaptation ONLY to Megumin_New_Year_Kimono")
    args = ap.parse_args(argv)
    if args.check_all:
        return cmd_check_all()
    if args.apply_kimono:
        return cmd_apply_models((KIMONO_MODEL_REL,))
    return cmd_apply_targets8()


if __name__ == "__main__":
    raise SystemExit(main())
