"""Measure registered PNGs without opening a model, changing a PNG or running Blender.

python3 -B continuation/team/04/lighting.py --write
python3 -B continuation/team/04/lighting.py --final --write
python3 -B continuation/team/04/lighting.py --test mix --test web
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
R2 = HERE.parents[1]
R1 = R2.parent
F01 = R1.parent / "foot-review/F01.png"
OFFSETS = {"front": 1, "inner": 612, "back": 1208}
VIEWS = (*OFFSETS, "dorsal", "sweep")
TESTS = ("rim", "soft", "soft2", "soft3", "soft4")
F01_SHA = "c8a07b15a123f1b693d807f67192aaa70a7a1ce29451df7af6d0aff0dba3cc27"
Y_COEFS = np.array([0.2126, 0.7152, 0.0722])

# Fixed, half-open [x0,y0,x1,y1] in the original panel or a 700-square draft.
# The arch floor sample stays above the reference arch outline even at the apex.
REGIONS = {
    "front": {
        "calf": (268, 220, 292, 301),
        "ankle": (240, 544, 310, 644),
        "instep": (257, 684, 296, 721),
        "forefoot": (226, 714, 337, 745),
        "nail1": (219, 765, 237, 771),
        "nail2": (266, 779, 276, 785),
        "toe_row": (215, 755, 345, 785),
    },
    "inner": {
        "ankle_inner": (108, 561, 201, 642),
        "arch": (210, 748, 305, 778),
        "arch_low": (210, 773, 305, 779),
        "arch_center_upper": (250, 749, 260, 757),
        "arch_center_lower": (250, 771, 260, 779),
        "heel_inner": (83, 722, 165, 770),
    },
    "back": {
        "heel": (235, 705, 324, 765),
        "tendon": (273, 548, 299, 681),
    },
    "dorsal": {
        "dorsal_forefoot": (280, 301, 479, 380),
        "dorsal_nail": (177, 450, 208, 469),
    },
    "sweep": {"sweep_instep": (263, 332, 365, 410)},
}
CORE = ("ankle", "instep", "forefoot", "ankle_inner", "arch", "heel_inner", "heel", "tendon")


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_image(path):
    with Image.open(path) as im:
        if im.format != "PNG" or im.mode != "RGB":
            raise ValueError(f"Expected a nontransparent RGB PNG at {path.name}")
        pixels = np.asarray(im)
        if pixels.dtype != np.uint8:
            raise ValueError("An 8-bit RGB decoder is required")
    return pixels


def read_ledger(base, name):
    path = base / "records" / name
    entries = {}
    for line in path.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            entries[(row["path"], row["sha256"])] = row
    return entries


def rendered_view(folder, view, ledger, cameras, draft):
    path = folder / (view + ".png")
    relative = path.relative_to(R2 if path.is_relative_to(R2) else R1).as_posix()
    sha = digest(path)
    if (relative, sha) not in ledger:
        raise ValueError(f"Missing matching render record for {relative}")
    row = ledger[relative, sha]
    image = load_image(path)
    h, w = (887, 566) if view in OFFSETS else (700, 700)
    k = 1 if draft else 2
    if (image.shape != (k*h, k*w, 3) or (row["w"], row["h"]) != (k*w, k*h)
            or row["engine"] != "CYCLES" or row["mode"] != ("cut" if view in OFFSETS else "full")):
        raise ValueError(f"Unexpected render format at {relative}")
    cam = cameras.setdefault(view, {s: row[s] for s in ("scale", "matrix", "camera")})
    if (row["camera"] != cam["camera"] or abs(row["scale"] - cam["scale"]) > 1e-7
            or not np.allclose(row["matrix"], cam["matrix"], rtol=0, atol=1e-6)
            or np.linalg.norm(np.array(row["matrix"])[:3, 3]) < .4):
        raise ValueError(f"Camera mismatch at {relative}")
    # Statistical bins only. Keep the native 8-bit pixels for channel limits.
    binned = image.reshape(h, k, w, k, 3).mean(axis=(1, 3)) if k > 1 else image
    record = {s: row[s] for s in ("source_sha256", "sha256", "w", "h", "samples",
                                  "adaptive_min", "threshold", "mode")}
    record["path"] = path.relative_to(R1).as_posix()
    return binned, image, k, record


def lab(rgb):
    """sRGB to CIELAB, D65 2-degree observer."""
    c = rgb.astype(float) / 255
    linear = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    xyz = linear @ np.array([[.4124564, .3575761, .1804375],
                             [.2126729, .7151522, .0721750],
                             [.0193339, .1191920, .9503041]]).T
    t = xyz / np.array([.95047, 1., 1.08883])
    d = 6 / 29
    fx, fy, fz = np.moveaxis(np.where(t > d**3, np.cbrt(t), t / (3*d**2) + 4/29), -1, 0)
    return np.stack((116*fy-16, 500*(fx-fy), 200*(fy-fz)), axis=-1)


def signed_mean(a):
    return round(float(np.mean(a)), 4)


def region_stats(rgb, native, k, box, target):
    x0, y0, x1, y1 = box
    roi = rgb[y0:y1, x0:x1]
    raw = native[k*y0:k*y1, k*x0:k*x1]
    luminance = roi @ Y_COEFS
    result = {
        "rgb_mean": roi.mean(axis=(0, 1)).round(3).tolist(),
        "Y_mean": signed_mean(luminance),
        "Y_p10_p90": np.percentile(luminance, [10, 90]).round(3).tolist(),
        "native_R255_pct": round(float(np.mean(raw[..., 0] == 255) * 100), 4),
        "native_RGB255_count": int((raw.min(axis=2) == 255).sum()),
    }
    if target is not None:
        ref = target[y0:y1, x0:x1]
        diff = lab(roi) - lab(ref)
        de = np.linalg.norm(diff, axis=-1)
        result.update({
            "Y_minus_F01": signed_mean(luminance - ref @ Y_COEFS),
            "Lab_minus_F01_mean": diff.mean(axis=(0, 1)).round(4).tolist(),
            "dE76_mean": signed_mean(de),
            "dE76_p90": round(float(np.percentile(de, 90)), 4),
        })
    return result


def front_stats(rgb):
    y = rgb @ Y_COEFS

    def valley(x0, x1, y0, y1, radius=10):
        avg = (y[y0-radius:y1-radius, x0:x1] + y[y0+radius:y1+radius, x0:x1]) / 2
        deficits = (avg - y[y0:y1, x0:x1]).max(axis=0)
        return np.percentile(deficits, [50, 90]).round(3).tolist()

    def deficit(x, start, stop):
        row = y[start:stop, x-10:x+11]
        q = np.percentile(row, 90, axis=1)
        r = row / q[:, None]
        return round(float(np.median(np.maximum(1 - r, 0).sum(axis=1))), 3)

    # Reproduce R1 team/08-art/inspect_tone.py. Keep absolute trough depth separate.
    gaps = []
    for x, center in zip((252, 284, 313, 340), (251, 284, 313, 340)):
        gap = y[755:787, center-7:center+7]
        gaps.append({
            "x": x, "width_eq_px": deficit(x, 770, 785),
            "width_eq_root_px": deficit(x, 751, 763),
            "trough_center_x": center, "Y_trough_mean": signed_mean(gap.min(axis=1)),
        })
    return {
        "clefts": gaps,
        "ankle_valley_p50_p90": valley(237, 316, 638, 698),
        "forefoot_valley_p50_p90": valley(222, 334, 723, 745, 8),
        "hallux_root_valley_p50_p90": valley(221, 241, 729, 755),
        "toe_pad_p10_p50": np.percentile(y[786:794, 214:344], [10, 50]).round(3).tolist(),
    }


def measure(extra=(), require_final=False):
    if digest(F01) != F01_SHA:
        raise ValueError("F01 file differs from the registered reference")
    source = load_image(F01)
    if source.shape != (887, 1774, 3):
        raise ValueError("Invalid reference dimensions")
    refs = {v: source[:, x:x+566] for v, x in OFFSETS.items()}
    cameras = {}
    results = {}
    report = dict(reference_sha256=F01_SHA, x_offsets=OFFSETS, xyxy_half_open=REGIONS,
                  core_patches=CORE, cameras=cameras, measurements=results)
    drafts = read_ledger(R2, "studies.jsonl")
    r1 = read_ledger(R1, "frames.jsonl")
    current = read_ledger(R2, "frames.jsonl")
    groups = {"F01": (None, None), "R1": (R1 / "review/color", r1)}
    for name in dict.fromkeys((*TESTS, *extra)):
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", name) or name == "r1match":
            raise ValueError(f"Invalid test name {name!r}")
        groups[name] = (R2 / "work/tests" / name, drafts)
    groups["r1match"] = (R2 / "review/r1match", current)
    final = R2 / "review/color"
    missing = [v for v in VIEWS if not (final / (v + ".png")).is_file()]
    if require_final and missing:
        raise FileNotFoundError(f"R2 still needs {', '.join(missing)}")
    report["missing_final_views"] = missing
    if not missing:
        groups["R2"] = (final, current)

    for name, (folder, ledger) in groups.items():
        patches, records = {}, {}
        entry = {"patches": patches, "records": records}
        for v in OFFSETS if folder is None else VIEWS:
            if folder is None:
                image = native = refs[v]
                k = 1
            else:
                image, native, k, records[v] = rendered_view(folder, v, ledger, cameras, ledger is drafts)
            if v == "front":
                entry["front"] = front_stats(image)
            for area, box in REGIONS[v].items():
                patches[area] = region_stats(image, native, k, box, refs.get(v))
        entry["core_patch_mean_dE76"] = signed_mean([patches[p]["dE76_mean"] for p in CORE])
        if records:
            sources = {r["source_sha256"] for r in records.values()}
            if len(sources) != 1:
                raise ValueError(f"Mixed source meshes in {name}")
            entry["source_sha256"] = sources.pop()
        results[name] = entry
    if len({results[name]["source_sha256"] for name in TESTS}) != 1:
        raise ValueError("Test lights used different mesh sources")
    # Only the left local samples are needed. Never load a complete body.
    with np.load(R1 / "work/reopenL.npz", allow_pickle=False) as previous:
        for name in TESTS:
            mesh = R2 / "work" / (name + "L.npz")
            if digest(mesh) != results[name]["source_sha256"]:
                raise ValueError(f"Test source differs from the render record for {name}")
            with np.load(mesh, allow_pickle=False) as a:
                for key in ("v", "nail", "uvw"):
                    if not np.array_equal(a[key], previous[key]):
                        raise ValueError(f"Changed {key} in lighting test {name}")
        report["lighting_control"] = {"groups": TESTS, "R1_local_vertex_count": len(previous["v"]),
                                      "identical_local_arrays": ["v", "nail", "uvw"]}
    if results["R1"]["source_sha256"] != json.loads((R1 / "records/model.json").read_text())["sha256"]:
        raise ValueError("R1 render source does not match its model record")
    if results["R1"]["source_sha256"] != results["r1match"]["source_sha256"]:
        raise ValueError("The matched-light control is not from R1")
    if "R2" in results:
        model = json.loads((R2 / "records/model.json").read_text())
        if model["sha256"] != results["R2"]["source_sha256"]:
            raise ValueError("R2 render source does not match its model record")
    for controls in (TESTS, ("R1", "r1match", "R2")):
        base = controls[0]
        for label in controls[1:]:
            if label in results:
                for v in VIEWS:
                    for key in ("w", "h", "samples", "adaptive_min", "threshold"):
                        if results[label]["records"][v][key] != results[base]["records"][v][key]:
                            raise ValueError(f"{key} mismatch between {base} and {label}/{v}")
    return report


def markdown(report):
    data = report["measurements"]
    status = ("正式图已纳入统计。" if not report["missing_final_views"]
              else "本表暂未包含 R2 正式图，仍缺 " + "、".join(report["missing_final_views"]) + "。")
    out = ["# 灯光与局部明暗实测", "", status, "",
           "F01 三视图用原图坐标。R1、r1match 和 R2 对每 2 × 2 个像素取通道均值，仅用于统计。其余试样的三视图分辨率与 F01 单幅一致，采样数低于正式图。"
           "四缝依次从拇趾侧到外侧。亮度取 sRGB 编码值的加权和，范围 0–255。"
           "坐标、图像摘要、机位、采样量和每区分位数见 [metrics.json](metrics.json)，口径见 [README.md](README.md)。", "",
           "## 三视图内部取样", "",
           "|版本|踝前|脚背中央|前掌|足弓|足弓下缘|后跟|八区平均 ΔE76|",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]

    def line(name, numbers):
        out.append("|" + name + "|" + "|".join(f"{n:.2f}" for n in numbers) + "|")

    for n, row in data.items():
        fields = ("ankle", "instep", "forefoot", "arch", "arch_low", "heel")
        line(n, [row["patches"][p]["Y_mean"] for p in fields] + [row["core_patch_mean_dE76"]])
    out += ["", "## 趾缝与折线", "",
            "|版本|一二缝 px|二三缝 px|三四缝 px|四五缝 px|踝前暗线 P50|拇趾根暗线 P50|趾底亮度 P50|",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for n, row in data.items():
        f = row["front"]
        line(n, [g["width_eq_px"] for g in f["clefts"]] +
             [f["ankle_valley_p50_p90"][0], f["hallux_root_valley_p50_p90"][0], f["toe_pad_p10_p50"][1]])
    out += ["", "## 前掌横纹与足弓明暗过渡", "",
            "|版本|前掌暗线 P50|前掌暗线 P90|弓心上区|弓心下区|上下亮度差|",
            "|---|---:|---:|---:|---:|---:|"]
    for n, row in data.items():
        upper, lower = (row["patches"]["arch_center_" + p]["Y_mean"] for p in ("upper", "lower"))
        line(n, row["front"]["forefoot_valley_p50_p90"] + [upper, lower, upper-lower])
    out += ["", "## 缝影深度与甲面", "",
            "|版本|一二缝暗心|二三缝暗心|三四缝暗心|四五缝暗心|拇甲 ΔE76|二甲 ΔE76|趾列 R=255 占比 %|",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for n, row in data.items():
        p = row["patches"]
        line(n, [g["Y_trough_mean"] for g in row["front"]["clefts"]] +
             [p["nail1"]["dE76_mean"], p["nail2"]["dE76_mean"], p["toe_row"]["native_R255_pct"]])
    out += ["", "## 斜前和内斜局部", "",
            "F01 未提供这两个角度。以下数值只比较同机位渲染的明暗。", "",
            "|版本|斜前掌面|斜前拇甲|内斜脚背|", "|---|---:|---:|---:|"]
    for n, row in data.items():
        if n != "F01":
            line(n, [row["patches"][p]["Y_mean"] for p in ("dorsal_forefoot", "dorsal_nail", "sweep_instep")])
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="append", default=[], help="Additional draft group under work/tests")
    parser.add_argument("--final", action="store_true", help="Require all five R2 views")
    parser.add_argument("--write", action="store_true", help="Save the report and JSON in this folder")
    args = parser.parse_args()
    result = measure(args.test, args.final)
    summary = markdown(result)
    if args.write:
        (HERE / "metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, allow_nan=False) + "\n")
        (HERE / "measurements.md").write_text(summary)
    print(summary, end="")
