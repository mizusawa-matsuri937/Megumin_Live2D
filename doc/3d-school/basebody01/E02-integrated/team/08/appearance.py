"""Read only PNGs and JSON. Run with -B and --write for the local audit file."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
NEW = HERE.parents[1]
OLD = NEW.parent / "E02"
F = NEW.parent / "E02-F01"
R2 = F / "continuation"
ANGLES = ("front", "l45", "l90", "back", "r90", "r45")
RGB = np.array([.2126, .7152, .0722])


def read(p):
    return json.loads(p.read_text())


def ledger(root):
    return {r["path"]: r for r in map(json.loads, (root / "records/frames.jsonl").read_text().splitlines())}


def png(root, r, source, shot):
    f = root / r["path"]
    assert f.suffix == ".png" and f.resolve().is_relative_to(root / "review")
    assert sha256(f.read_bytes()).hexdigest() == r["sha256"]
    assert r["source_sha256"] == source and r["engine"] == "CYCLES"
    assert abs(r["scale"] - shot["scale"]) < 1e-6
    np.testing.assert_allclose(r["matrix"], shot["m"], atol=1e-6, rtol=0)
    with Image.open(f) as im:
        assert im.mode == "RGB" and im.size == (r["w"], r["h"]) == (1440, 2560)
        return np.asarray(im).astype(np.int16)


def mask(a):
    bg = np.median(a[:30, :30], axis=(0, 1)).astype(np.int16)
    return np.max(np.abs(a - bg), axis=2) > 16


def support(a, angle, z, shot):
    # At exact horizontal views, the orthographic image vertical axis matches +Z.
    m = mask(a[2300:])
    y_max = int(np.flatnonzero(m.any(axis=1))[-1]) + 2300
    scale = shot["h"] / shot["scale"]
    y_ground = shot["h"] / 2 + (shot["m"][2][3] - z) * scale
    assert abs(y_ground - (y_max + .5)) < 1.1
    stat = {"last_row": y_max, "projected_ground": round(y_ground, 4)}
    if angle == "front":
        stat["image_left_right"] = [int(np.where(x)[0].max()) + 2300 for x in np.hsplit(m, 2)]
    if z > 0 and angle in ("l90", "r90"):
        sign = -1 if angle == "l90" else 1
        xs = [round(720 + sign * (p - .035) * scale) for p in (.0113, .038, .0683)]
        stat["x_heel_arch_ball"] = xs
        stat["last_rows_heel_arch_ball"] = [int(np.where(m[:, x])[0].max()) + 2300 for x in xs]
    return stat


def transition(a, angle):
    # Measure only the inner portion of each shin, away from antialiasing at the edge.
    area = a[1890:2340]
    body = mask(area)
    luma = area @ RGB
    windows = {"front": [(450, 720, 570, 590), (720, 1000, 850, 870)],
               "l90": [(490, 930, 742, 766)], "r90": [(490, 930, 674, 698)]}[angle]
    observations = []
    for x0, x1, c0, c1 in windows:
        q = body[:, x0:x1]
        assert q.any(axis=1).all()
        left = x0 + q.argmax(axis=1)
        right = x1 - 1 - q[:, ::-1].argmax(axis=1)
        # Use all interior pixels common to two adjacent rows, avoiding subpixel drift.
        margin = np.ceil((right - left) * .15).astype(int)
        cols = np.arange(x0, x1)[None, :]
        central = (cols >= (left + margin)[:, None]) & (cols <= (right - margin)[:, None])
        assert (q | ~central).all()
        common = central[:-1] & central[1:]
        delta = np.abs(np.diff(luma[:, x0:x1], axis=0))
        v = np.nanmedian(np.where(common, delta, np.nan), axis=1)
        ankle = a[2280:2410, c0:c1]
        assert ((ankle[..., 0] - ankle[..., 2]) > 8).all()
        ankle_luma = ankle @ RGB
        ankle_step = np.abs(np.diff(ankle_luma, axis=0))
        observations.append(dict(
            y1890_2339_interior_median_adjacent_diff_p95_max=np.percentile(v, [95,100]).round(4).tolist(),
            interior_Y_mean=round(float(luma[:, x0:x1][central].mean()), 4),
            width_y1900_2050_2150_2300=(right-left+1)[[10, 160, 260, 410]].tolist(),
            ankle_region_xyxy_half_open=[c0,2280,c1,2410],
            ankle_Y_mean=round(float(ankle_luma.mean()), 4),
            ankle_adjacent_median_max=round(float(np.median(ankle_step, axis=1).max()), 4),
        ))
    return observations


def diff(a, b):
    # Compare subject pixels only, excluding the uniform background from the average.
    am, bm = mask(a), mask(b)
    both = am & bm
    d = np.abs(a - b)
    y,x,_ = np.unravel_index(np.argmax(d), d.shape)
    return {
        "above_y1800_RGB_MAE": round(float(d[:1800][both[:1800]].mean()), 6),
        "below_y1800_RGB_MAE": round(float(d[1800:][both[1800:]].mean()), 6),
        "RGB_mean_signed_delta": (b-a)[both].mean(axis=0).round(6).tolist(),
        "RGB_abs_diff_p95_p99_p999": np.percentile(d[both], [95,99,99.9]).tolist(),
        "all_pixel_max_channel_diff": int(d.max()),
        "max_difference_xy": [int(x),int(y)],
        "silhouette_xor_pixels": int((am != bm).sum()),
        "foreground_pixel_count": int(both.sum()),
    }


def audit(complete=False):
    orig, r2 = (read(root / "qa/reopened.json") for root in (OLD, R2))
    base = read(OLD / "records/shots.json")
    assert len(base) == orig["cameras"] == 73
    assert orig["lights"] == r2["lights"] and len(r2["lights"]) == 6
    assert orig["visible"] == r2["visible"]
    assert orig["pass_all"] and r2["pass_all"] and r2["palette_unchanged"]
    assert orig["normals"] == r2["normals"]
    assert orig["fields"]["material_index"] == r2["fields"]["material_index"]
    assert read(R2 / "records/build.json")["base"] == orig["sha256"]
    new_build = read(NEW / "records/build.json")
    assert new_build["input"] == r2["sha256"] and new_build["surface"] == r2["hashes"]["xyz"]
    assert sorted(map(len, new_build["views"].values())) == [4,20]
    geom = read(R2 / "team/08/reopened.json")["geometry"]
    assert geom["ok"] and geom["static"]
    report = {"lights": r2["lights"], "camera_count": len(base),
              "E02_R2_max_camera_error": [x["max_camera_error"] for x in (orig, r2)],
              "palette": {k: v["sRGB"] for k, v in read(OLD / "records/palette.json").items()},
              "body_normals": r2["normals"], "support_BU": {}, "matched": {}, "pending": []}
    for side in ("L", "R"):
        g = geom[side]
        reg = g["support"]["regions"]
        assert g["outsole_min_z_BU"] == 0 and g["support"]["ground_BU"] == .018
        report["support_BU"][side] = {
            "outsole_min_z": g["outsole_min_z_BU"],
            "skin_min_z": reg["heel"]["minimum_z_BU"],
            "near_ground_1e-5": {k: reg[k]["within_1e-5_BU"] for k in ("heel", "medial_ball", "lateral_ball")},
            "arch_at_x_038": g["support"]["lowest_arch_clearance_by_x_BU"]["0.038"],
        }
    logs = [ledger(p) for p in (F, R2, NEW)]
    source = [read(p / "records/model.json")["sha256"] for p in (OLD, R2, NEW)]
    assert source[:2] == [orig["sha256"], r2["sha256"]]
    report["sources"] = dict(zip(("E02", "R2", "integrated"), source))
    for state in ("bare", "shoe"):
        for angle in ANGLES:
            stem = state + "_" + angle
            paths = [f"review/e02/{stem}.png", f"review/color/{stem}.png", f"review/{state}/{angle}.png"]
            if paths[2] not in logs[2]:
                report["pending"].append(paths.pop())
            rows = [log[p] for log, p in zip(logs, paths)]
            for r in rows[1:]:
                for k in ("scale", "matrix", "samples", "threshold", "adaptive_min", "camera", "device"):
                    assert rows[0][k] == r[k], (stem,k)
            images = [png(root, row, digest, base[angle]) for root, row, digest in zip((F, R2, NEW), rows, source)]
            results = {"png_sha256": [r["sha256"] for r in rows],
                       "E02_R2": diff(images[0], images[1])}
            if len(images) == 3:
                assert rows[2]["mode"].startswith("01" if state == "bare" else "02")
                results["R2_integrated"] = diff(images[1], images[2])
            if angle in ("front", "l90", "r90"):
                for part, a in zip(("E02", "R2", "integrated"), images):
                    results[part] = support(a, angle, .018 if state == "bare" else 0, base[angle])
                    if state == "bare":
                        results[part]["transition"] = transition(a, angle)
            report["matched"][stem] = results
    if complete and report["pending"]:
        raise RuntimeError("Missing " + ", ".join(report["pending"]))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--complete", action="store_true")
    args = parser.parse_args()
    result = audit(args.complete)
    if args.write:
        (HERE / "appearance.json").write_text(json.dumps(result, indent=1, ensure_ascii=False, allow_nan=False) + "\n")
    print("Compared", len(result["matched"]), "E02/R2 pairs. Integrated views pending", result["pending"])
    for name, row in result["matched"].items():
        print(name, row["E02_R2"]["above_y1800_RGB_MAE"], row.get("R2_integrated", "pending"))
