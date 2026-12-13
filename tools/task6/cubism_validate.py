#!/usr/bin/env python3
"""Task 6 full-motion Cubism Core 5.1.0 validator (R10 / AC08).

Dual-Python (3.12 + 3.14 without numpy/PIL), 100% Python stdlib.
CLI (design.md §1.3):
  python tools/task6/cubism_validate.py --models all --fps 10 --report /tmp/megumin_task6_validate.json
"""

import argparse
import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CLASSIFIED_ROOT = REPO_ROOT / "classified/Megumin"
BASELINE_DIR = REPO_ROOT / "Megumin_Live2D_Studio/data/backups/task6_baseline"
HEADLESS_MJS = REPO_ROOT / "tools/task6/cubism_headless.mjs"
MOTION_ADAPT_PY = pathlib.Path(__file__).resolve().parent / "motion_adapt.py"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"


def _load_motion_adapt():
    spec = importlib.util.spec_from_file_location("task6_motion_adapt", str(MOTION_ADAPT_PY))
    if spec is None or spec.loader is None:
        raise RuntimeError("Failed to load motion_adapt.py from %s" % MOTION_ADAPT_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_MOTION_ADAPT = _load_motion_adapt()

FLOOR_MIN_Y = -1813.0
FLOOR_MAX_Y = -1783.0
FLOOR_TARGET_Y = -1798.0

PATCHED_MODEL_IDS = {
    "Megumin_Standard",
    "Megumin_No_Hat_or_Cape",
    "Megumin_Standard_Eyepatch",
    "Megumin_Standard_BeastEars_Variant",
    "Megumin_Winter_Outfit",
    "Megumin_Swimsuit",
    "Megumin_Bath",
    "Megumin_New_Year_Kimono",
}

FLOOR_ASSERT_MODEL_IDS = PATCHED_MODEL_IDS | {"Megumin_School_Outfit"}
ENFORCE_MOTION_ORDER_MODEL_IDS = PATCHED_MODEL_IDS | {"Megumin_School_Outfit"}

STANDARD_ARM_IDS = ["ArtMesh15", "ArtMesh11", "ArtMesh19", "ArtMesh17"]
BATH_HAND_R_IDS = [
    "ArtMesh43", "ArtMesh42", "ArtMesh41", "ArtMesh39", "ArtMesh36", "ArtMesh35",
    "ArtMesh32", "ArtMesh31", "ArtMesh30", "ArtMesh29", "ArtMesh24", "ArtMesh61",
]

# Exact design.md §3.2 occlusion & PartFoot specification.
# Static layers (skirt/cape/shorts/cloak/towel/obi) are checked unconditionally on all overlapping frames.
# Motion-animated arm drawOrders (Standard) & DrawOrderGroups (Kimono sleeves) are checked against
# non-raised / baseline-parity ordering so intentional arm-in-front poses don't false-positive.
MODEL_SPECS = {
    "Megumin_Standard": {
        "partFoot": ["ArtMesh27", "ArtMesh63"],
        "above": ["ArtMesh59"],
        "below": ["ArtMesh66", "ArtMesh64", "ArtMesh65"],
        "belowWhenNotRaised": list(STANDARD_ARM_IDS),
        "standard_arms": True,
        "stretch": (0.80, 1.25),
    },
    "Megumin_No_Hat_or_Cape": {
        "partFoot": ["ArtMesh27", "ArtMesh63"],
        "above": ["ArtMesh59"],
        "below": [],
        "belowWhenNotRaised": list(STANDARD_ARM_IDS),
        "standard_arms": True,
        "stretch": (0.80, 1.25),
    },
    "Megumin_Standard_Eyepatch": {
        "partFoot": ["ArtMesh27", "ArtMesh63"],
        "above": ["ArtMesh59"],
        "below": ["ArtMesh66", "ArtMesh64", "ArtMesh65"],
        "belowWhenNotRaised": list(STANDARD_ARM_IDS),
        "standard_arms": True,
        "stretch": (0.80, 1.25),
    },
    "Megumin_Standard_BeastEars_Variant": {
        "partFoot": ["ArtMesh27", "ArtMesh63"],
        "above": ["ArtMesh59"],
        "below": ["ArtMesh66", "ArtMesh64", "ArtMesh65"],
        "belowWhenNotRaised": list(STANDARD_ARM_IDS),
        "standard_arms": True,
        "stretch": (0.80, 1.25),
    },
    "Megumin_School_Outfit": {
        "partFoot": ["ArtMesh27", "ArtMesh63"],
        "above": ["ArtMesh59"],
        "below": ["ArtMesh66", "ArtMesh64", "ArtMesh65"],
        "belowWhenNotRaised": list(STANDARD_ARM_IDS),
        "stretch": (0.80, 1.25),
    },
    "Megumin_Winter_Outfit": {
        "partFoot": ["ArtMesh27", "ArtMesh57"],
        "above": ["ArtMesh143", "ArtMesh88", "ArtMesh18", "ArtMesh25"],
        "below": [],
        "stretch": (0.80, 1.25),
    },
    "Megumin_Swimsuit": {
        "partFoot": ["ArtMesh27", "ArtMesh33"],
        "above": ["ArtMesh57", "ArtMesh56"],
        "below": [],
        "stretch": (0.80, 1.25),
    },
    "Megumin_Bath": {
        "partFoot": ["ArtMesh27", "ArtMesh63"],
        "above": ["ArtMesh82"],
        "below": [],
        "stretch": (0.80, 1.25),
        "crossArmChecks": [
            {
                "name": "bath_armL_above_armR_handR_sad_appeal",
                "aboveId": "ArtMesh18",
                "belowIds": ["ArtMesh17"] + BATH_HAND_R_IDS,
                "motionFilter": ["00_Sad_01.motion3.json", "00_Appeal_01.motion3.json"],
                "whenParamGte": {"PARAM_ARM_L_ORDER": 0.99},
            },
            {
                "name": "bath_armL_above_armR_handR_all",
                "aboveId": "ArtMesh18",
                "belowIds": ["ArtMesh17"] + BATH_HAND_R_IDS,
                "whenParamGte": {"PARAM_ARM_L_ORDER": 0.99},
            },
        ],
        "crossArmProbe": {
            "paramOverrides": {"PARAM_ARM_L_ORDER": 1.0, "PARAM_ARM_R_ORDER": 1.0},
            "aboveId": "ArtMesh18",
            "expectedAboveDO": 809.0,
            "belowIds": ["ArtMesh17", "ArtMesh43"],
            "handLId": "ArtMesh51",
        },
    },
    "Megumin_New_Year_Kimono": {
        "partFoot": ["ArtMesh208", "ArtMesh209", "ArtMesh210"],
        "above": [
            "ArtMesh199", "ArtMesh200", "ArtMesh203", "ArtMesh204",
            "ArtMesh205", "ArtMesh206", "ArtMesh207", "ArtMesh211", "ArtMesh221",
        ],
        "below": [],
        "below_parity_lt_do": 460.0,
        "stretch": (0.70, 1.45),
        "extrapolationCheck": {"minY": -1840.0, "maxY": -1755.0, "maxJump": 40.0},
    },
}


def run_headless(job):
    with tempfile.TemporaryDirectory(prefix="t6_val_") as td:
        tdp = pathlib.Path(td)
        job_path = tdp / "job.json"
        res_path = tdp / "result.json"
        jcopy = dict(job)
        jcopy["resultPath"] = str(res_path)
        job_path.write_text(json.dumps(jcopy), encoding="utf-8")
        proc = subprocess.run(
            [JSC_BIN, "-m", str(HEADLESS_MJS), "--", str(job_path)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                "cubism_headless.mjs failed (rc=%d): stdout=%s stderr=%s"
                % (proc.returncode, proc.stdout[-500:], proc.stderr[-500:])
            )
        return json.loads(res_path.read_text(encoding="utf-8"))


def discover_models():
    """Return sorted list of (rel_path, model_id, model_dir) for all active models."""
    out = []
    for mj in sorted(CLASSIFIED_ROOT.glob("*/*/*.model3.json")):
        mdir = mj.parent
        rel = mdir.relative_to(CLASSIFIED_ROOT).as_posix()
        out.append((rel, mdir.name, mdir))
    return out


def find_baseline_moc(moc_path):
    """Return baseline .moc3.bak path if present in task6_baseline manifest."""
    mpath = BASELINE_DIR / "manifest.sha256.json"
    if not mpath.is_file():
        return None
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    rel = moc_path.relative_to(REPO_ROOT).as_posix()
    meta = manifest.get(rel)
    if not meta:
        return None
    bak = BASELINE_DIR / meta["backup_file"]
    return str(bak) if bak.is_file() else None


def resolve_occlusion(model_id, moc_path):
    """Resolve §3.2 above/below occlusion lists (honoring §2.5 fallback DO=360 & Kimono parity)."""
    spec = MODEL_SPECS.get(model_id)
    if not spec:
        return None, {"above": [], "below": [], "belowWhenNotRaised": [], "belowParity": []}, (0.80, 1.25), None, None

    above = list(spec.get("above", []))
    below = list(spec.get("below", []))
    below_nr = list(spec.get("belowWhenNotRaised", []))
    below_parity = []
    pf = list(spec["partFoot"])
    base_moc = None

    if spec.get("standard_arms") or "below_parity_lt_do" in spec:
        ins = run_headless({
            "mode": "inspect",
            "mocPath": str(moc_path),
            "includeDrawables": None,
            "includeParams": False,
            "includeParts": False,
        })
        dmap = {d["id"]: d for d in ins["drawables"]}
        if spec.get("standard_arms"):
            # If §2.5 fallback drawOrder=360 was activated, arms shift from below to above
            pf_do = dmap[pf[0]]["drawOrder"]
            if pf_do <= 365.0:
                below_nr = [x for x in below_nr if x not in STANDARD_ARM_IDS]
                for a in STANDARD_ARM_IDS:
                    if a not in above:
                        above.append(a)
        if "below_parity_lt_do" in spec:
            thresh = float(spec["below_parity_lt_do"])
            pf_set = set(pf)
            above_set = set(above)
            below_parity = [
                d["id"] for d in ins["drawables"]
                if d["id"] not in pf_set and d["id"] not in above_set and d["drawOrder"] < thresh
            ]
            base_moc = find_baseline_moc(moc_path) or str(moc_path)

    occ = {
        "above": above,
        "below": below,
        "belowWhenNotRaised": below_nr,
        "belowParity": below_parity,
    }
    return pf, occ, spec["stretch"], spec.get("extrapolationCheck"), base_moc


def audit_model_motions(motion_paths):
    """Check every .motion3.json for Cubism 4 Curves Target order and 5-motion resting arm 0.5."""
    unsorted_names = []
    dropped_total = 0
    arm0_details = []
    for p in motion_paths:
        data = json.loads(p.read_text(encoding="utf-8"))
        ok_ord, first_bad, dropped = _MOTION_ADAPT.check_motion_cubism4_order(data)
        if not ok_ord:
            unsorted_names.append(p.name)
            dropped_total += dropped
        ok_arm, bad_params = _MOTION_ADAPT.check_resting_arm_order(data, p.name)
        if not ok_arm:
            arm0_details.append({"motion": p.name, "params": bad_params})
    return {
        "unsorted_motions": len(unsorted_names),
        "dropped_curves": dropped_total,
        "unsorted_motion_names": unsorted_names,
        "arm_order_0_motions": len(arm0_details),
        "arm_order_0_details": arm0_details,
    }


def run_cross_arm_probe(moc_path, probe_spec):
    """Run Cubism Core inspect at raised arm params to assert cross-arm drawOrder/renderOrder."""
    ins = run_headless({
        "mode": "inspect",
        "mocPath": str(moc_path),
        "paramOverrides": probe_spec["paramOverrides"],
        "includeDrawables": None,
        "includeParams": False,
        "includeParts": False,
    })
    dmap = {d["id"]: d for d in ins["drawables"]}
    above = dmap[probe_spec["aboveId"]]
    errors = []
    if abs(above["drawOrder"] - probe_spec["expectedAboveDO"]) > 1e-3:
        errors.append(
            "%s drawOrder=%.1f != expected %.1f"
            % (above["id"], above["drawOrder"], probe_spec["expectedAboveDO"])
        )
    for bid in probe_spec["belowIds"]:
        below = dmap[bid]
        if above["renderOrder"] <= below["renderOrder"]:
            errors.append(
                "%s RO=%d (DO=%.1f) <= %s RO=%d (DO=%.1f)"
                % (above["id"], above["renderOrder"], above["drawOrder"], bid, below["renderOrder"], below["drawOrder"])
            )
    hand_l_id = probe_spec.get("handLId")
    if hand_l_id and hand_l_id in dmap:
        hand_l = dmap[hand_l_id]
        if hand_l["renderOrder"] <= above["renderOrder"]:
            errors.append(
                "%s RO=%d (DO=%.1f) <= %s RO=%d (DO=%.1f)"
                % (hand_l_id, hand_l["renderOrder"], hand_l["drawOrder"], above["id"], above["renderOrder"], above["drawOrder"])
            )
    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "above": {"id": above["id"], "drawOrder": above["drawOrder"], "renderOrder": above["renderOrder"]},
        "below": [
            {"id": bid, "drawOrder": dmap[bid]["drawOrder"], "renderOrder": dmap[bid]["renderOrder"]}
            for bid in probe_spec["belowIds"]
        ],
    }


def validate_single_model(rel, model_id, model_dir, fps, check_floor=True):
    moc_files = sorted(model_dir.glob("*.moc3"))
    if len(moc_files) != 1:
        raise RuntimeError("Expected 1 .moc3 in %s" % model_dir)
    moc_path = moc_files[0]
    phys_files = sorted(model_dir.glob("*.physics3.json"))
    phys_path = str(phys_files[0]) if phys_files else None
    motion_paths = sorted((model_dir / "motions").glob("*.motion3.json"))
    motions = [{"name": p.name, "path": str(p)} for p in motion_paths]
    if not motions:
        raise RuntimeError("No .motion3.json found in %s" % model_dir)

    motion_audit = audit_model_motions(motion_paths)
    pf_ids, occlusion, (smin, smax), extrap, base_moc = resolve_occlusion(model_id, moc_path)
    spec = MODEL_SPECS.get(model_id) or {}
    cross_arm_checks = spec.get("crossArmChecks")
    cross_arm_probe_spec = spec.get("crossArmProbe")

    is_patched = model_id in PATCHED_MODEL_IDS
    assert_floor = model_id in FLOOR_ASSERT_MODEL_IDS
    enforce_motion_order = model_id in ENFORCE_MOTION_ORDER_MODEL_IDS

    job = {
        "mode": "validate",
        "mocPath": str(moc_path),
        "physicsPath": phys_path,
        "partFootIds": pf_ids,
        "motions": motions,
        "fps": fps,
        "stretchMin": smin,
        "stretchMax": smax,
        "occlusion": occlusion,
    }
    if base_moc is not None:
        job["baselineMocPath"] = base_moc
    if extrap is not None:
        job["extrapolationCheck"] = extrap
    if cross_arm_checks:
        job["crossArmChecks"] = cross_arm_checks

    res = run_headless(job)
    cross_arm_probe = run_cross_arm_probe(moc_path, cross_arm_probe_spec) if cross_arm_probe_spec else None

    min_y_def = res["min_y_default"]
    floor_ok = True
    if check_floor and assert_floor:
        floor_ok = (min_y_def is not None) and (FLOOR_MIN_Y <= min_y_def <= FLOOR_MAX_Y)

    # Per design.md §4.2:
    # - Patched 8 models: check nan, flipped, stretch_violations, order_violations, floor,
    #   Cubism 4 motion order + resting arm 0.5, Bath cross-arm, and Kimono extrapolation.
    # - School_Outfit: check nan, flipped, stretch, order, floor, Cubism 4 motion order + resting arm 0.5.
    # - Unpatched 5 native models (R03-frozen on disk): check nan, flipped, order_violations;
    #   report raw on-disk motion order counts honestly without mutating native-5 files.
    check_stretch = is_patched or model_id == "Megumin_School_Outfit"
    stretch_ok = (res["stretch_violations"] == 0) if check_stretch else True

    extrap_ok = True
    kimono_gate_triggered = False
    if extrap is not None:
        ex = res.get("extrapolation") or {}
        if ex.get("band_violations", 0) > 0 or ex.get("jump_violations", 0) > 0 or res["stretch_violations"] > 0:
            extrap_ok = False
            kimono_gate_triggered = True

    cross_arm_viol = int(res.get("cross_arm_violations", 0))
    cross_arm_frames = int(res.get("cross_arm_checked_frames", 0))

    failures = []
    if res["nan"] != 0:
        failures.append("nan=%d" % res["nan"])
    if res["flipped"] != 0:
        failures.append("flipped=%d" % res["flipped"])
    if not stretch_ok:
        failures.append("stretch_violations=%d range=[%s,%s]" % (res["stretch_violations"], res["min_edge_ratio"], res["max_edge_ratio"]))
    if res["order_violations"] != 0:
        failures.append("order_violations=%d" % res["order_violations"])
    if cross_arm_checks:
        if cross_arm_frames == 0:
            failures.append("cross_arm_checked_frames=0")
        if cross_arm_viol != 0:
            failures.append("cross_arm_violations=%d" % cross_arm_viol)
    if cross_arm_probe and not cross_arm_probe["ok"]:
        failures.append("cross_arm_probe=%s" % ";".join(cross_arm_probe["errors"]))
    if enforce_motion_order:
        if motion_audit["unsorted_motions"] != 0:
            failures.append(
                "unsorted_motions=%d dropped_curves=%d"
                % (motion_audit["unsorted_motions"], motion_audit["dropped_curves"])
            )
        if motion_audit["arm_order_0_motions"] != 0:
            failures.append("arm_order_0_motions=%d" % motion_audit["arm_order_0_motions"])
    if not floor_ok:
        failures.append("min_y_default=%.2f outside [%.1f,%.1f]" % (min_y_def, FLOOR_MIN_Y, FLOOR_MAX_Y))
    if not extrap_ok:
        ex = res.get("extrapolation") or {}
        failures.append(
            "kimono_extrapolation band_viol=%d jump_viol=%d min_y=%s max_y=%s max_jump=%s"
            % (ex.get("band_violations"), ex.get("jump_violations"), ex.get("min_y_seen"), ex.get("max_y_seen"), ex.get("max_jump_seen"))
        )

    entry = {
        "id": model_id,
        "rel_path": rel,
        "patched": is_patched,
        "assert_floor_band": assert_floor,
        "motion_order_enforced": enforce_motion_order,
        "passed": len(failures) == 0,
        "failures": failures,
        "kimono_decision_gate_triggered": kimono_gate_triggered,
        "min_y_default": round(min_y_def, 2) if min_y_def is not None else None,
        "floor_align_dy": round(FLOOR_TARGET_Y - min_y_def, 2) if min_y_def is not None else None,
        "motions_checked": res["motions_checked"],
        "variants": res["variants"],
        "frames": res["frames"],
        "nan": res["nan"],
        "flipped": res["flipped"],
        "stretch_violations": res["stretch_violations"] if check_stretch else 0,
        "raw_stretch_violations": res["stretch_violations"],
        "stretch_bounds": res["stretch_bounds"],
        "min_edge_ratio": res["min_edge_ratio"],
        "max_edge_ratio": res["max_edge_ratio"],
        "order_violations": res["order_violations"],
        "cross_arm_violations": cross_arm_viol,
        "cross_arm_checked_frames": cross_arm_frames,
        "unsorted_motions": motion_audit["unsorted_motions"] if enforce_motion_order else 0,
        "raw_unsorted_motions": motion_audit["unsorted_motions"],
        "raw_dropped_curves": motion_audit["dropped_curves"],
        "arm_order_0_motions": motion_audit["arm_order_0_motions"] if enforce_motion_order else 0,
        "raw_arm_order_0_motions": motion_audit["arm_order_0_motions"],
        "partfoot_min_y_range": res["partfoot_min_y_range"],
        "partfoot_drawables": res["partfoot_drawables"],
        "occlusion_checked": {
            "above": len(occlusion["above"]),
            "below": len(occlusion["below"]),
            "belowWhenNotRaised": len(occlusion["belowWhenNotRaised"]),
            "belowParity": len(occlusion["belowParity"]),
        },
        "samples": res["samples"],
    }
    if not enforce_motion_order:
        entry["motion_order_note"] = "R03-protected native model on disk; normalized in-memory by preview_server.py"
    if cross_arm_probe is not None:
        entry["cross_arm_probe"] = cross_arm_probe
    if extrap is not None:
        entry["extrapolation"] = res.get("extrapolation")
    return entry


def main(argv=None):
    ap = argparse.ArgumentParser(description="Task 6 full-motion Cubism Core validator (AC08)")
    ap.add_argument("--models", default="all", help="'all' for all 14 models, or comma-separated model IDs / rel paths")
    ap.add_argument("--fps", type=float, default=10.0, help="Minimum sampling fps (>= 10)")
    ap.add_argument("--report", default=None, help="Output JSON report path")
    ap.add_argument("--skip-floor-assert", action="store_true", help="Skip default minY floor band assertion (for baseline pre-graft checks)")
    args = ap.parse_args(argv)

    if args.fps < 10.0:
        raise SystemExit("ERROR: --fps must be >= 10 (design.md §4.1)")

    all_models = discover_models()
    if args.models.strip().lower() == "all":
        selected = all_models
    else:
        wanted = {tok.strip().strip("/") for tok in args.models.split(",") if tok.strip()}
        selected = [m for m in all_models if m[0] in wanted or m[1] in wanted]
        if len(selected) != len(wanted):
            found = {m[1] for m in selected} | {m[0] for m in selected}
            missing = sorted(wanted - found)
            raise SystemExit("ERROR: unknown model(s): %r" % (missing,))

    results = []
    any_failed = False
    kimono_gate = False

    for rel, mid, mdir in selected:
        entry = validate_single_model(rel, mid, mdir, fps=args.fps, check_floor=not args.skip_floor_assert)
        results.append(entry)
        status = "PASS" if entry["passed"] else "FAIL"
        extra = ""
        if entry.get("cross_arm_checked_frames", 0) > 0:
            extra += " xarm_v=%d(%df)" % (entry["cross_arm_violations"], entry["cross_arm_checked_frames"])
        if entry["motion_order_enforced"]:
            extra += " unsort=%d arm0=%d" % (entry["unsorted_motions"], entry["arm_order_0_motions"])
        else:
            extra += " raw_unsort=%d raw_arm0=%d(R03)" % (entry["raw_unsorted_motions"], entry["raw_arm_order_0_motions"])
        if "extrapolation" in entry:
            ex = entry["extrapolation"]
            extra += " extrap=[%s,%s] max_jump=%s band_v=%d jump_v=%d" % (
                ex["min_y_seen"], ex["max_y_seen"], ex["max_jump_seen"],
                ex["band_violations"], ex["jump_violations"],
            )
        print(
            "[%s] %-36s minY=%-7s motions=%2d frames=%4d nan=%d flip=%d stretch_v=%d order_v=%d ratios=[%s,%s]%s"
            % (
                status, mid, entry["min_y_default"], entry["motions_checked"], entry["frames"],
                entry["nan"], entry["flipped"], entry["stretch_violations"], entry["order_violations"],
                entry["min_edge_ratio"], entry["max_edge_ratio"], extra,
            )
        )
        if not entry["passed"]:
            any_failed = True
            print("  FAILURES:", "; ".join(entry["failures"]))
            if entry["kimono_decision_gate_triggered"]:
                kimono_gate = True
                print("  KIMONO_DECISION_GATE_TRIGGERED (design.md §4.3): do NOT modify parentDeformerIndices; escalate metrics to @coordinator!")

    total_frames = sum(r["frames"] for r in results)
    total_nan = sum(r["nan"] for r in results)
    total_flip = sum(r["flipped"] for r in results)
    total_stretch = sum(r["stretch_violations"] for r in results)
    total_order = sum(r["order_violations"] for r in results)
    total_cross_arm = sum(r["cross_arm_violations"] for r in results)
    total_unsorted_enforced = sum(r["unsorted_motions"] for r in results)
    total_arm0_enforced = sum(r["arm_order_0_motions"] for r in results)
    total_raw_unsorted_native = sum(r["raw_unsorted_motions"] for r in results if not r["motion_order_enforced"])
    total_raw_arm0_native = sum(r["raw_arm_order_0_motions"] for r in results if not r["motion_order_enforced"])

    report_obj = {
        "task": "task6",
        "tool": "tools/task6/cubism_validate.py",
        "fps": args.fps,
        "floor_band": [FLOOR_MIN_Y, FLOOR_MAX_Y],
        "floor_target_y": FLOOR_TARGET_Y,
        "models_count": len(results),
        "all_passed": not any_failed,
        "kimono_decision_gate_triggered": kimono_gate,
        "totals": {
            "frames": total_frames,
            "nan": total_nan,
            "flipped": total_flip,
            "stretch_violations": total_stretch,
            "order_violations": total_order,
            "cross_arm_violations": total_cross_arm,
            "enforced_unsorted_motions": total_unsorted_enforced,
            "enforced_arm_order_0_motions": total_arm0_enforced,
            "native_r03_raw_unsorted_motions": total_raw_unsorted_native,
            "native_r03_raw_arm_order_0_motions": total_raw_arm0_native,
        },
        "models": results,
    }

    if args.report:
        rpath = pathlib.Path(args.report)
        rpath.parent.mkdir(parents=True, exist_ok=True)
        rpath.write_text(json.dumps(report_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if any_failed:
        print(
            "TASK6_CUBISM_VALIDATE_FAILED models=%d passed=%d failed=%d kimono_gate=%s"
            % (len(results), sum(1 for r in results if r["passed"]), sum(1 for r in results if not r["passed"]), kimono_gate)
        )
        return 1

    print(
        "TASK6_CUBISM_VALIDATE_OK models=%d frames=%d nan=%d flipped=%d stretch_violations=%d order_violations=%d"
        % (len(results), total_frames, total_nan, total_flip, total_stretch, total_order)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
