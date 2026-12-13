#!/usr/bin/env python3
"""Task 6 seam color delta measurement & bounded gain/bias calibration (R09 / AC03).

Dual-Python compatible (Python 3.12 with optional numpy + Python 3.14 pure stdlib).

CLI (design.md §1.3 & checklist.md AC01/AC03):
  python tools/task6/seam_calibrate.py --help
  python tools/task6/seam_calibrate.py --models all
  python tools/task6/seam_calibrate.py --models all --calibrate
"""

import argparse
import json
import pathlib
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

SEAM_THRESHOLD = 6.0
GAIN_MIN = 0.92
GAIN_MAX = 1.08
BIAS_MIN = -8.0
BIAS_MAX = 8.0

TARGET_SPECS = [
    {
        "rel": "01_Standard_Variants/Megumin_Standard",
        "id": "Megumin_Standard",
        "partfoot": ["ArtMesh27", "ArtMesh63"],
        "band": (-762.0, -642.0),
        "draft": "draft_standard_optionA.png",
    },
    {
        "rel": "01_Standard_Variants/Megumin_No_Hat_or_Cape",
        "id": "Megumin_No_Hat_or_Cape",
        "partfoot": ["ArtMesh27", "ArtMesh63"],
        "band": (-762.0, -642.0),
        "draft": "draft_standard_optionA.png",
    },
    {
        "rel": "01_Standard_Variants/Megumin_Standard_Eyepatch",
        "id": "Megumin_Standard_Eyepatch",
        "partfoot": ["ArtMesh27", "ArtMesh63"],
        "band": (-762.0, -642.0),
        "draft": "draft_standard_optionA.png",
    },
    {
        "rel": "01_Standard_Variants/Megumin_Standard_BeastEars_Variant",
        "id": "Megumin_Standard_BeastEars_Variant",
        "partfoot": ["ArtMesh27", "ArtMesh63"],
        "band": (-762.0, -642.0),
        "draft": "draft_standard_optionA.png",
    },
    {
        "rel": "02_Casual_Seasonal/Megumin_Winter_Outfit",
        "id": "Megumin_Winter_Outfit",
        "partfoot": ["ArtMesh27", "ArtMesh57"],
        "band": (-762.0, -642.0),
        "draft": "draft_winter_w2.png",
    },
    {
        "rel": "02_Casual_Seasonal/Megumin_Swimsuit",
        "id": "Megumin_Swimsuit",
        "partfoot": ["ArtMesh27", "ArtMesh33"],
        "band": (-762.0, -642.0),
        "draft": "draft_barefoot_legs.png",
    },
    {
        "rel": "02_Casual_Seasonal/Megumin_Bath",
        "id": "Megumin_Bath",
        "partfoot": ["ArtMesh27", "ArtMesh63"],
        "band": (-762.0, -642.0),
        "draft": "draft_barefoot_legs.png",
    },
    {
        "rel": "03_Event_Limited/Megumin_New_Year_Kimono",
        "id": "Megumin_New_Year_Kimono",
        "partfoot": ["ArtMesh208", "ArtMesh209", "ArtMesh210"],
        "band": (-1451.0, -1331.0),
        "draft": "draft_kimono_tabi_zori.png",
    },
]


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _compute_common_rgb_stats(before_bytes, after_bytes, alpha_thresh=200):
    """Compute ΔRGB_mean and pixel MAE over pixels where both before & after have alpha > alpha_thresh."""
    if len(before_bytes) != len(after_bytes):
        raise ValueError("Render buffer length mismatch")
    if _np is not None:
        b = _np.frombuffer(before_bytes, dtype=_np.uint8).reshape(-1, 4)
        a = _np.frombuffer(after_bytes, dtype=_np.uint8).reshape(-1, 4)
        mask = (b[:, 3] > alpha_thresh) & (a[:, 3] > alpha_thresh)
        cnt = int(mask.sum())
        if cnt == 0:
            return {
                "common_px": 0,
                "before_mean": [0.0, 0.0, 0.0],
                "after_mean": [0.0, 0.0, 0.0],
                "delta_rgb_mean": 999.0,
                "pixel_mae": 999.0,
            }
        b_rgb = b[mask, :3].astype(_np.float64)
        a_rgb = a[mask, :3].astype(_np.float64)
        b_mean = b_rgb.mean(axis=0)
        a_mean = a_rgb.mean(axis=0)
        delta_mean = float(_np.abs(b_mean - a_mean).mean())
        pixel_mae = float(_np.abs(b_rgb - a_rgb).mean())
        return {
            "common_px": cnt,
            "before_mean": [round(float(x), 3) for x in b_mean],
            "after_mean": [round(float(x), 3) for x in a_mean],
            "delta_rgb_mean": round(delta_mean, 4),
            "pixel_mae": round(pixel_mae, 4),
        }

    # Pure stdlib fallback (Python 3.14 without numpy)
    n = len(before_bytes) // 4
    cnt = 0
    br = bg = bb = 0
    ar = ag = ab = 0
    mae_sum = 0
    for i in range(n):
        o = i * 4
        if before_bytes[o + 3] > alpha_thresh and after_bytes[o + 3] > alpha_thresh:
            r0, g0, b0 = before_bytes[o], before_bytes[o + 1], before_bytes[o + 2]
            r1, g1, b1 = after_bytes[o], after_bytes[o + 1], after_bytes[o + 2]
            br += r0
            bg += g0
            bb += b0
            ar += r1
            ag += g1
            ab += b1
            mae_sum += abs(r0 - r1) + abs(g0 - g1) + abs(b0 - b1)
            cnt += 1
    if cnt == 0:
        return {
            "common_px": 0,
            "before_mean": [0.0, 0.0, 0.0],
            "after_mean": [0.0, 0.0, 0.0],
            "delta_rgb_mean": 999.0,
            "pixel_mae": 999.0,
        }
    inv = 1.0 / cnt
    bm = [br * inv, bg * inv, bb * inv]
    am = [ar * inv, ag * inv, ab * inv]
    delta_mean = (abs(bm[0] - am[0]) + abs(bm[1] - am[1]) + abs(bm[2] - am[2])) / 3.0
    pixel_mae = mae_sum / (3.0 * cnt)
    return {
        "common_px": cnt,
        "before_mean": [round(x, 3) for x in bm],
        "after_mean": [round(x, 3) for x in am],
        "delta_rgb_mean": round(delta_mean, 4),
        "pixel_mae": round(pixel_mae, 4),
    }


def measure_model_seam(spec, baseline_manifest):
    """Render default-pose overlap band for baseline vs patched model and compute ΔRGB_mean."""
    model_dir = CLASSIFIED_ROOT / spec["rel"]
    live_moc = next(model_dir.glob("*.moc3"))
    moc_rel = live_moc.relative_to(REPO_ROOT).as_posix()
    if moc_rel not in baseline_manifest:
        raise RuntimeError("Missing baseline entry for %s" % moc_rel)
    base_moc = BASELINE_DIR / baseline_manifest[moc_rel]["backup_file"]
    if not base_moc.is_file():
        raise RuntimeError("Missing baseline .moc3 backup: %s" % base_moc)

    tex0 = model_dir / "textures/texture_00.png"
    tex1 = model_dir / "textures/texture_01.png"
    if not tex0.is_file() or not tex1.is_file():
        raise RuntimeError("Missing texture_00.png or texture_01.png in %s" % model_dir)

    y_lo, y_hi = spec["band"]
    w_band = 600
    h_band = int(round(y_hi - y_lo))
    viewport = {"xMin": -600.0, "xMax": 600.0, "yMin": float(y_lo), "yMax": float(y_hi), "dy": 0.0}

    with tempfile.TemporaryDirectory(prefix="t6_seam_") as td:
        tdp = pathlib.Path(td)
        w0, h0, b0 = png_io.read_png_rgba(tex0)
        w1, h1, b1 = png_io.read_png_rgba(tex1)
        r0 = tdp / "t0.rgba"
        r1 = tdp / "t1.rgba"
        r0.write_bytes(b0)
        r1.write_bytes(b1)

        out_bf = tdp / "before_full.rgba"
        out_af = tdp / "after_full.rgba"
        out_bpf = tdp / "before_pf.rgba"
        out_apf = tdp / "after_pf.rgba"
        jp = tdp / "job.json"
        rp = tdp / "res.json"

        job = {
            "mode": "batch",
            "resultPath": str(rp),
            "textureCache": {
                "t0": {"width": w0, "height": h0, "rgbaPath": str(r0)},
                "t1": {"width": w1, "height": h1, "rgbaPath": str(r1)},
            },
            "jobs": [
                {
                    "mode": "render",
                    "mocPath": str(base_moc),
                    "textures": [{"cacheKey": "t0"}],
                    "width": w_band,
                    "height": h_band,
                    "viewport": viewport,
                    "background": [0, 0, 0, 0],
                    "outputRgbaPath": str(out_bf),
                },
                {
                    "mode": "render",
                    "mocPath": str(live_moc),
                    "textures": [{"cacheKey": "t0"}, {"cacheKey": "t1"}],
                    "width": w_band,
                    "height": h_band,
                    "viewport": viewport,
                    "background": [0, 0, 0, 0],
                    "outputRgbaPath": str(out_af),
                },
                {
                    "mode": "render",
                    "mocPath": str(base_moc),
                    "textures": [{"cacheKey": "t0"}],
                    "width": w_band,
                    "height": h_band,
                    "viewport": viewport,
                    "background": [0, 0, 0, 0],
                    "onlyDrawables": spec["partfoot"],
                    "outputRgbaPath": str(out_bpf),
                },
                {
                    "mode": "render",
                    "mocPath": str(live_moc),
                    "textures": [{"cacheKey": "t0"}, {"cacheKey": "t1"}],
                    "width": w_band,
                    "height": h_band,
                    "viewport": viewport,
                    "background": [0, 0, 0, 0],
                    "onlyDrawables": spec["partfoot"],
                    "outputRgbaPath": str(out_apf),
                },
            ],
        }
        jp.write_text(json.dumps(job), encoding="utf-8")
        proc = subprocess.run(
            [JSC_BIN, "-m", str(HEADLESS_MJS), "--", str(jp)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError("cubism_headless render failed for %s: %s" % (spec["id"], proc.stderr[-400:]))

        full_stats = _compute_common_rgb_stats(out_bf.read_bytes(), out_af.read_bytes())
        pf_stats = _compute_common_rgb_stats(out_bpf.read_bytes(), out_apf.read_bytes())

    passed = (full_stats["delta_rgb_mean"] <= SEAM_THRESHOLD) and (pf_stats["delta_rgb_mean"] <= SEAM_THRESHOLD)
    return {
        "id": spec["id"],
        "model": spec["rel"],
        "band": [y_lo, y_hi],
        "delta_rgb_mean": full_stats["delta_rgb_mean"],
        "pf_delta_rgb_mean": pf_stats["delta_rgb_mean"],
        "pixel_mae": full_stats["pixel_mae"],
        "pf_pixel_mae": pf_stats["pixel_mae"],
        "common_px": full_stats["common_px"],
        "pf_common_px": pf_stats["common_px"],
        "before_mean": full_stats["before_mean"],
        "after_mean": full_stats["after_mean"],
        "pf_before_mean": pf_stats["before_mean"],
        "pf_after_mean": pf_stats["after_mean"],
        "passed": passed,
    }


def compute_bounded_gain_bias(before_mean, after_mean):
    """Compute bounded per-channel gain (|gain-1|<=0.08) and bias (|bias|<=8) to match before_mean."""
    gains = []
    biases = []
    for bm, am in zip(before_mean, after_mean):
        if am > 10.0:
            raw_g = bm / am
            g = _clamp(raw_g, GAIN_MIN, GAIN_MAX)
        else:
            g = 1.0
        rem = bm - am * g
        b = _clamp(rem, BIAS_MIN, BIAS_MAX)
        gains.append(round(g, 5))
        biases.append(round(b, 3))
    return gains + biases


def resolve_selected_specs(models_arg):
    if models_arg.strip().lower() == "all":
        return list(TARGET_SPECS)
    wanted = [x.strip().strip("/") for x in models_arg.split(",") if x.strip()]
    out = []
    for w in wanted:
        matched = [s for s in TARGET_SPECS if s["id"] == w or s["rel"] == w]
        if not matched:
            raise ValueError("Unknown target model %r" % (w,))
        out.extend(matched)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Task 6 overlap-band seam ΔRGB_mean verifier & bounded calibrator")
    ap.add_argument("--models", default="all", help="'all' or comma-separated model IDs / relative paths")
    ap.add_argument("--calibrate", action="store_true", help="If ΔRGB_mean > 6.0, re-synthesize texture with bounded gain/bias (|gain-1|<=0.08, |bias|<=8)")
    ap.add_argument("--json-out", default=None, help="Optional JSON file path to save per-model seam metrics")
    args = ap.parse_args(argv)

    mpath = BASELINE_DIR / "manifest.sha256.json"
    if not mpath.is_file():
        raise SystemExit("ERROR: missing task6_baseline manifest at %s" % mpath)
    baseline_manifest = json.loads(mpath.read_text(encoding="utf-8"))

    specs = resolve_selected_specs(args.models)
    results = []
    all_ok = True

    for spec in specs:
        res = measure_model_seam(spec, baseline_manifest)
        if not res["passed"] and args.calibrate:
            import texture_synth

            gb = compute_bounded_gain_bias(res["pf_before_mean"], res["pf_after_mean"])
            out_tex = CLASSIFIED_ROOT / spec["rel"] / "textures/texture_01.png"
            draft_p = DRAFTS_DIR / spec["draft"]
            texture_synth.synthesize_texture(spec["rel"], draft_p, out_tex, gain_bias=tuple(gb))
            res = measure_model_seam(spec, baseline_manifest)
            res["calibrated_gain_bias"] = gb
        results.append(res)
        status = "PASS" if res["passed"] else "FAIL"
        if not res["passed"]:
            all_ok = False
        print(
            "%s: delta_rgb_mean=%.2f pf_delta_rgb_mean=%.2f mae=%.2f common_px=%d [%s]"
            % (
                res["id"],
                res["delta_rgb_mean"],
                res["pf_delta_rgb_mean"],
                res["pixel_mae"],
                res["common_px"],
                status,
            )
        )

    if args.json_out:
        out_p = pathlib.Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(
            json.dumps(
                {
                    "threshold": SEAM_THRESHOLD,
                    "all_passed": all_ok,
                    "models": results,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    max_delta = max(max(r["delta_rgb_mean"], r["pf_delta_rgb_mean"]) for r in results) if results else 0.0
    if all_ok:
        print("TASK6_SEAM_CALIBRATE_OK models=%d max_delta=%.2f" % (len(results), max_delta))
        return 0
    print("TASK6_SEAM_CALIBRATE_FAIL models=%d max_delta=%.2f" % (len(results), max_delta), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
