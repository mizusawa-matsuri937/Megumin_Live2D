"""Read only registered F01 renders and the three original crops. Report image statistics only."""
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
R2 = HERE.parents[1]
R1 = R2.parent
VIEWS = {"front": 1, "inner": 612, "back": 1208}
PAIRS = (*VIEWS, "dorsal", "sweep", "top", "stride")
GAPS = ((241, 261), (275, 293), (304, 322), (331, 349))
BANDS = {"root": (748, 760), "middle": (760, 775), "end": (775, 785)}
BACK_ROWS = (615, 650, 700, 720, 730, 740, 750, 760, 770, 775, 780, 784)


def read_png(path):
    with Image.open(path) as img:
        assert img.mode == "RGB", path
        return np.array(img)


def measure(images):
    # Direct 1×1 or 2×2 sample averages on F01 pixel footprints. No image writes.
    front, side, back = (images[v] for v in VIEWS)
    measurements = {}
    for label, (y0, y1) in BANDS.items():
        groups = []
        for x0, x1 in GAPS:
            green = front[y0:y1, x0:x1, 1]
            shadow = np.quantile(green, .90, axis=1, keepdims=True) - green
            groups.append({
                "width_px": round(float((shadow > 25).sum(axis=1).mean()), 2),
                "width_px_at_15_35": [round(float((shadow > t).sum(axis=1).mean()), 2)
                                      for t in (15, 35)],
                "peak_G_drop": round(float(shadow.max(axis=1).mean()), 2),
            })
        measurements[label] = groups
    ankle = side[586:623, :, 1]
    tip = front[764:791:2]
    lateral = [int(np.flatnonzero(row[:, 0] - row[:, 2] > 14)[-1]) for row in tip]
    back_edges = {}
    for y in BACK_ROWS:
        xs = np.flatnonzero(back[y, :, 0] - back[y, :, 2] > 14)
        back_edges[str(y)] = [int(xs[0]), int(xs[-1])]
    return {
        "gaps": measurements,
        "front_lateral_x_every_second_row_764_790": lateral,
        "inner_ankle_G_step": round(float(ankle[:, 162:177].mean() - ankle[:, 133:144].mean()), 2),
        "front_nail_G_step": round(float(front[764:770, 219:238, 1].mean() - front[753:759, 219:238, 1].mean()), 2),
        "back_edges_px": back_edges,
    }


def render_log(root, name):
    with (root / "records" / name).open() as stream:
        rows = (json.loads(line) for line in stream if line.strip())
        return {item["path"]: item for item in rows if Path(item["path"]).stem in PAIRS}


def matched_views(log):
    settings = ("scale", "matrix", "mode", "engine", "device", "w", "h",
                "samples", "adaptive_min", "threshold")
    matched = {}
    models = [json.loads((root / "records/model.json").read_text())["sha256"]
              for root in (R1, R2)]
    for view in PAIRS:
        paths = [f"review/{kind}/{view}.png" for kind in ("r1match", "color")]
        prev, now = (log[path] for path in paths)
        assert [prev["source_sha256"], now["source_sha256"]] == models, view
        assert all(prev[key] == now[key] for key in settings), view
        for path in paths:
            assert hashlib.sha256((R2 / path).read_bytes()).hexdigest() == log[path]["sha256"], path
        details = {"sha256": [prev["sha256"], now["sha256"]]}
        if view in VIEWS:
            x = 142 if view == "inner" else 250
            p, q = (read_png(R2 / path)[230:930, x*2:x*2+100].astype(float) for path in paths)
            details["upper_shin_rgb_mae"] = round(float(np.abs(p - q).mean()), 5)
        matched[view] = details
    return {"same_settings": settings, "model_record_sha256": models, "views": matched}


def main():
    original = read_png(R1.parent / "foot-review/F01.png")
    shading = ["rim", "soft", "soft2", "soft3", "soft4"]
    variants = ["web", "mix", "refine", "profile", "bound", "blend", "lite", "chosen"]
    stages = {"F01": R1 / "input", "R1": R1 / "review/color", "r1match": R2 / "review/r1match"}
    stages.update({name: R2 / "work/tests" / name for name in shading + variants})
    stages["R2"] = R2 / "review/color"
    records = {R1: render_log(R1, "frames.jsonl"),
               R2: render_log(R2, "frames.jsonl") | render_log(R2, "studies.jsonl")}
    data = {}
    for name, path in stages.items():
        images = {}
        hashes = {}
        for view, x in VIEWS.items():
            file = path / (view + ".png")
            rgb = read_png(file)
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
            hashes[view] = digest
            k = rgb.shape[1] // 566
            assert k in (1, 2) and rgb.shape == (887 * k, 566 * k, 3), file
            if name == "F01":
                assert np.array_equal(original[:, x:x + 566], rgb), file
            else:
                root = R1 if name == "R1" else R2
                log = records[root][str(file.relative_to(root))]
                same_view = records[R2]["review/r1match/" + view + ".png"]
                assert log["sha256"] == digest and log["engine"] == "CYCLES", file
                assert all(log[key] == same_view[key] for key in ("scale", "matrix", "mode")), file
            images[view] = rgb.reshape(887, k, 566, k, 3).mean(axis=(1, 3))
        data[name] = {"sha256": hashes, "pixel_scale": k, **measure(images)}
    output = {"F01_crop_left_px": VIEWS, "gap_windows": GAPS, "row_bands": BANDS,
              "versions": data, "paired_renders": matched_views(records[R2])}
    (HERE / "measurements.json").write_text(json.dumps(output, indent=2) + "\n")
    for name, sample in data.items():
        widths = [[gap["width_px"] for gap in line] for line in sample["gaps"].values()]
        print(name, *widths, sample["inner_ankle_G_step"], sample["front_nail_G_step"])


if __name__ == "__main__":
    main()
