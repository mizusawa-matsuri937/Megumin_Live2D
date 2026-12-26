"""Static image-space silhouette regression for the 24 E02 horizontal cameras."""
import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parents[1]
BASE = PACKAGE.parent
R2 = BASE / "E02-F01/continuation"
REF = ("E02", "E01")
STATES = ("shoe", "bare")
SIZE = (1440, 2560)
THRESHOLD = 16
UPPER_Z = .280
# E02 horizontal orthographic cameras at Z=.578, with 1.227 BU vertical span.
# Include rows by pixel center. The first excluded row lies below the plane.
UPPER_STOP = int(np.floor(SIZE[1] * (.5 + (.578 - UPPER_Z) / 1.227) - .5)) + 1
FOOT_START = int(np.ceil(SIZE[1] * (.5 + (.578 - .080) / 1.227) - .5))
ANGLES = ["front", *(f"r{i}" for i in range(15, 180, 15)), "back",
          *(f"l{i}" for i in range(165, 0, -15))]
SAMPLE = ["front", "r45", "r90", "back", "l90", "l45"]


def exterior_boundary(mask):
    """Fill enclosed holes via connected horizontal runs, then erode with a cross."""
    if mask[[0, -1], :].any() or mask[:, [0, -1]].any() or not mask.any():
        raise ValueError("Empty subject or foreground at image border")
    h, _ = mask.shape
    padded = np.pad(mask, ((0, 0), (1, 1)), constant_values=True)
    row, x0 = np.nonzero(padded[:, :-1] & ~padded[:, 1:])
    x1 = np.nonzero(~padded[:, :-1] & padded[:, 1:])[1]
    first = np.searchsorted(row, np.arange(h + 1)).tolist()
    runs = list(zip(row.tolist(), x0.tolist(), x1.tolist()))
    links = [[] for _ in runs]
    for y in range(1, h):
        i, j, end = first[y-1:y+2]
        stop = j
        while i < stop and j < end:
            _, a, b = runs[i]
            _, c, d = runs[j]
            if a < d and c < b:
                links[i].append(j)
                links[j].append(i)
            i += b <= d
            j += d <= b
    seen = {0}
    work = [0]
    for run in work:
        for neighbor in links[run]:
            if neighbor not in seen:
                seen.add(neighbor)
                work.append(neighbor)
    solid = mask.copy()
    for i, (y, start, stop) in enumerate(runs):
        if i not in seen:
            solid[y, start:stop] = True
    center = solid[1:-1, 1:-1]
    rim = center & ~(solid[:-2, 1:-1] & solid[2:, 1:-1] & solid[1:-1, :-2] & solid[1:-1, 2:])
    return (np.argwhere(rim) + 1).astype(np.int32)


def decode(path):
    payload = path.read_bytes()
    with Image.open(io.BytesIO(payload)) as image:
        if image.format != "PNG" or image.size != SIZE or image.mode not in ("RGB", "RGBA"):
            raise ValueError(f"Unexpected image format, size or mode in {path.name}")
        if image.mode == "RGBA" and image.getextrema()[3] != (255, 255):
            raise ValueError(f"Transparent pixels in {path.name}")
        rgb = np.asarray(image.convert("RGB"))
    bg = np.median(rgb[:40], axis=(0, 1)).astype(np.int16)
    deviation = np.zeros(rgb.shape[:2], dtype=np.int16)
    for channel, value in enumerate(bg):
        np.maximum(deviation, np.abs(rgb[:, :, channel].astype(np.int16) - value), out=deviation)
    mask = deviation > THRESHOLD
    full = exterior_boundary(mask)
    # Recompute exterior connectivity without the footwear. A narrow shoe gap
    # can otherwise open or close the entire gap between the legs in projection.
    cut = mask[:UPPER_STOP + 2].copy()
    cut[-1] = False
    upper = exterior_boundary(cut)
    upper = upper[upper[:, 0] < UPPER_STOP]
    info = dict(file=str(path.relative_to(BASE)), sha256=hashlib.sha256(payload).hexdigest(),
                background_rgb=bg.tolist(), edge_pixels=len(full), upper_edge_pixels=len(upper),
                top_bottom_rows=full[[0, -1], 0].tolist(), width_px={})
    for key, part in (("head", deviation[:480]), ("foot", deviation[FOOT_START:]), ("body", deviation)):
        peak = part.max(axis=0)
        info["width_px"][key] = {str(t): int(np.ptp(np.flatnonzero(peak > t))) + 1 for t in (12, 16, 20)}
    return {"upper": upper, "full": full}, info


def nearest(a, b):
    """Exact Euclidean pixel distances. Restrict the search to nearby rows only
    when a candidate within the search radius is found. Edges are in row order."""
    if not len(a) or not len(b):
        raise ValueError("No boundary to compare")
    idx = lambda p: p[:, 0] * SIZE[0] + p[:, 1]
    out = np.zeros(len(a))
    different = np.flatnonzero(~np.isin(idx(a), idx(b), assume_unique=True, kind="sort"))
    for start in range(0, len(different), 96):
        take = different[start:start + 96]
        y, x = a[take].T
        lo, hi = np.searchsorted(b[:, 0], [y[0] - 24, y[-1] + 25])
        def shortest(y, x, points):
            dy = y[:, None] - points[:, 0]
            dx = x[:, None] - points[:, 1]
            return np.min(dy*dy + dx*dx, axis=1)
        d2 = shortest(y, x, b[lo:hi]) if hi > lo else np.full(len(y), 25**2)
        far = d2 > 24**2
        if far.any():
            d2[far] = shortest(y[far], x[far], b)
        out[take] = np.sqrt(d2)
    return out


def compare(candidate, reference):
    dist = np.r_[nearest(candidate, reference), nearest(reference, candidate)]
    peak = int(np.argmax(dist))
    report = dict(n=len(dist), mean=float(dist.mean()), p95=float(np.percentile(dist, 95)),
                  max=float(dist[peak]), over4=int((dist > 4.).sum()))
    points = np.vstack([candidate, reference])
    rows = points[dist > 4., 0]
    report["over4_by_region"] = dict(upper=int(np.sum(rows < UPPER_STOP)),
        shin=int(np.sum((rows >= UPPER_STOP) & (rows < FOOT_START))),
        foot=int(np.sum(rows >= FOOT_START)))
    if report["max"] > 0.:
        row, col = points[peak]
        report.update(peak_xy=[int(col), int(row)], peak_source="target" if peak < len(candidate) else "reference")
    return report


def frame_records(root):
    rows = {}
    for name in ("render.jsonl", "frames.jsonl"):
        file = root / "records" / name
        if file.is_file():
            for line in file.read_text().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    if "path" in rec and "sha256" in rec:
                        key = Path(rec["path"])
                        if key.is_absolute() and key.is_relative_to(root):
                            key = key.relative_to(root)
                        rows[str(key), rec["sha256"]] = rec
    return rows


def verify_record(path, info, root, records, shot, required=True):
    row = records.get((str(path.relative_to(root)), info["sha256"]))
    if row is None:
        if required:
            raise ValueError(f"Missing or invalid source record for {path.name}")
        info["record"] = "missing_or_sha256_mismatch"
        return
    info["record"] = "sha256_matched"
    if root in (R2, PACKAGE):
        info["source_sha256"] = row.get("source_sha256")
        info["engine"] = row.get("engine")
        info["samples"] = row.get("samples")
        info["camera"] = row.get("camera")
    if row.get("w", SIZE[0]) != SIZE[0] or row.get("h", SIZE[1]) != SIZE[1]:
        raise ValueError(f"Record dimensions mismatch for {path.name}")
    matrix = row.get("matrix", row.get("m"))
    if matrix is not None and "scale" in row:
        err = float(np.max(abs(np.asarray(matrix) - shot["m"])))
        error_scale = abs(row["scale"] - shot["scale"])
        info["camera_max_matrix_delta"] = err
        info["camera_scale_delta"] = error_scale
        info["camera_match"] = err < 1.e-5 and error_scale < 1.e-6
    else:
        info["camera_match"] = None


def validate_cameras():
    shots = [json.loads((BASE / k / "records/shots.json").read_text()) for k in REF]
    expected = [0, *range(-15, -180, -15), 180, *range(165, 0, -15)]
    for key, angle in zip(ANGLES, expected, strict=True):
        for book in shots:
            view = book[key]
            if (view["angle"] != angle or view["state"] != "main" or
                    (view["w"], view["h"]) != SIZE or view["scale"] != 1.227 or
                    not np.allclose(view["m"], shots[0][key]["m"], rtol=0., atol=1.e-6) or
                    not np.isclose(view["m"][2][3], .578, atol=1.e-6) or
                    not np.isclose(view["m"][2][1], 1., atol=1.e-6)):
                raise ValueError(f"Reference camera mismatch for {key}")
            flat = book.get("flat_" + key)
            if flat and any(flat[k] != view[k] for k in ("w", "h", "scale", "m")):
                raise ValueError(f"Bare reference camera mismatch for {key}")
    return shots[0]


def aggregate(data):
    return dict(frames=len(data), max_p95=max(d["p95"] for d in data.values()),
                max=max(d["max"] for d in data.values()), over4=sum(d["over4"] for d in data.values()),
                over4_by_region={zone: sum(d["over4_by_region"][zone] for d in data.values())
                                 for zone in ("upper", "shin", "foot")},
                over4_frames=[k for k, d in data.items() if d["over4"] > 0],
                p95_over2_frames=[k for k, d in data.items() if d["p95"] > 2.])


def run(sample):
    shots = validate_cameras()
    angles = SAMPLE if sample else ANGLES
    root = R2 if sample else PACKAGE
    records = {p: frame_records(p) for p in [root, *(BASE / k for k in REF)]}
    previous = json.loads((BASE / "E02/qa/identity.json").read_text())["frames"]
    model_record = root / "records/model.json"
    model_sha = json.loads(model_record.read_text())["sha256"] if model_record.is_file() else None
    result = dict(source=root.name if not sample else "E02-F01/continuation", sample=sample,
                  recorded_model_sha256=model_sha, target_source_unverified=[],
                  angles=angles, states=list(STATES), expected=len(angles)*2,
                  method=dict(size_px=list(SIZE), threshold_srgb=THRESHOLD, upper_z_BU=UPPER_Z,
                              upper_rows=[0, UPPER_STOP-1], head_rows=[0, 479], foot_rows=[FOOT_START, SIZE[1]-1],
                              edge="Exterior-connected four-neighbour silhouette, symmetrized nearest distances in pixels",
                              width="Inclusive horizontal span at thresholds 12,16,20. Pixel centers and unscaled frames."),
                  missing=[], references={}, frames={}, summary={}, baseline_matched=[],
                  target_without_sha256_record=[], target_camera_unverified=[], target_camera_mismatch=[])
    for angle in angles:
        targets = {}
        for state in STATES:
            path = (R2 / "review/color" / f"{state}_{angle}.png" if sample else
                    PACKAGE / "review" / state / f"{angle}.png")
            if not path.is_file():
                result["missing"].append(str(path.relative_to(root)))
                continue
            targets[state] = path
        if not targets:
            continue
        refs = {}
        for label in REF:
            base = BASE / label
            names = [angle]
            if "bare" in targets and "flat_" + angle in shots:
                names.append("flat_" + angle)
            for name in names:
                path = base / "review/color" / f"{name}.png"
                ref, info = decode(path)
                verify_record(path, info, base, records[base], shots[angle])
                result["references"][label + "/" + name] = info
                refs[label, name] = ref
        # Reproduce existing E02-vs-E01 scores, independently of the new renders.
        check = compare(refs["E02", angle]["full"], refs["E01", angle]["full"])
        if not all(np.isclose(check[k], v, atol=1.e-10, rtol=0.) for k, v in previous[angle]["E01_full"].items()):
            raise ValueError(f"Historical E02-vs-E01 baseline mismatch at {angle}, got {check}")
        result["baseline_matched"].append(angle)
        for state, path in targets.items():
            candidate, info = decode(path)
            verify_record(path, info, root, records[root], shots[angle], required=sample)
            key = f"{state}/{angle}"
            if info["record"] != "sha256_matched":
                result["target_without_sha256_record"].append(key)
            if not model_sha or info.get("source_sha256") != model_sha or info.get("engine") != "CYCLES":
                result["target_source_unverified"].append(key)
            if info.get("camera_match") is None:
                result["target_camera_unverified"].append(key)
            elif not info["camera_match"]:
                result["target_camera_mismatch"].append(key)
            info["vs"] = {}
            for label in REF:
                main = refs[label, angle]
                scores = dict(upper=compare(candidate["upper"], main["upper"]))
                if state == "shoe":
                    scores["full"] = compare(candidate["full"], main["full"])
                elif (label, "flat_" + angle) in refs:
                    scores["same_state_bare_full"] = compare(candidate["full"], refs[label, "flat_" + angle]["full"])
                ref_key = label + "/" + (angle if state == "shoe" else "flat_" + angle)
                scores["width_delta_px"] = {}
                for part in ("body", "head", "foot"):
                    width_ref = label + "/" + angle if part != "foot" else ref_key
                    if width_ref in result["references"]:
                        ref_width = result["references"][width_ref]["width_px"][part]
                        scores["width_delta_px"][part] = {t: value - ref_width[t]
                              for t, value in info["width_px"][part].items()}
                info["vs"][label] = scores
            result["frames"][key] = info
    for state in STATES:
        subset = {k.split("/")[1]: v for k, v in result["frames"].items() if k.startswith(state + "/")}
        for label in REF:
            for zone in ("upper", "full", "same_state_bare_full"):
                data = {k: v["vs"][label][zone] for k, v in subset.items() if zone in v["vs"][label]}
                if data:
                    result["summary"][f"{state}_{label}_{zone}"] = aggregate(data)
            for part in ("body", "head", "foot"):
                data = {key: v["vs"][label]["width_delta_px"][part]["16"] for key, v in subset.items()
                        if part in v["vs"][label]["width_delta_px"]}
                if data:
                    result["summary"][f"{state}_{label}_{part}_width_delta"] = dict(
                            frames=len(data), min=min(data.values()), max=max(data.values()),
                            max_abs=max(map(abs, data.values())))
    result["measured"] = len(result["frames"])
    result["complete"] = not result["missing"]
    result["target_records_verified"] = result["complete"] and not any(result[k] for k in
        ("target_without_sha256_record", "target_camera_unverified", "target_camera_mismatch",
         "target_source_unverified"))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--r2-sample", action="store_true", help="Run the six earlier R2 full-body camera pairs.")
    args = parser.parse_args()
    report = run(args.r2_sample)
    dst = HERE / ("r2-sample.json" if args.r2_sample else "silhouette.json")
    tmp = dst.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=1, allow_nan=False) + "\n")
    tmp.replace(dst)
    print(dst.name, report["measured"], "/", report["expected"], "target records verified", report["target_records_verified"])
    for name, s in report["summary"].items():
        if "max_p95" in s:
            print(name, "max P95", s["max_p95"], "max", round(s["max"], 3), "over4", s["over4"])
    if not report["complete"]:
        raise SystemExit(2)
    if not report["target_records_verified"]:
        raise SystemExit(3)
