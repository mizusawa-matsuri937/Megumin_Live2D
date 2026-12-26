"""Cross-check the selected neck profile against existing r120 renders. No image writes."""
from PIL import Image
from contours import HERE, PACKAGE, WORK, VIEWS, Z, CENTER, data, sections, digest, json, np


def read(name):
    return json.loads((PACKAGE / "records" / name).read_text())


def check(frames, stage, source_sha, profiles):
    rel = f"review/{stage}/r120.png"
    path = PACKAGE / rel
    file_sha = digest(path)
    row = next(r for r in reversed(frames) if r["path"] == rel and r["sha256"] == file_sha)
    if row["source_sha256"] != source_sha or row["engine"] != "CYCLES":
        raise ValueError("Render is not associated with its expected source")
    with Image.open(path) as image:
        assert image.size == (row["w"], row["h"]) == (996, 1122)
        rgb = np.asarray(image.convert("RGB"), dtype=float)
    matrix = np.asarray(row["matrix"])
    scale = row["h"] / row["scale"]
    assert abs(matrix[2, 0]) < 1.e-6 and abs(matrix[2, 1]-1.) < 1.e-6
    assert np.allclose(matrix[:2, 0], [np.sqrt(3.)/2., -.5], atol=1.e-6, rtol=0.)
    # The edge is detected only from the fixed image rectangle. No predicted
    # silhouette enters the search or changes the detection window.
    ys = np.arange(395, 651)
    red_slope = np.diff(rgb[ys, 220:390, 0], axis=1)
    boundary = 221. + red_slope.argmax(axis=1)
    points = profiles[:, VIEWS.index("r120"), 0]
    u = row["w"]/2 + scale*((CENTER - matrix[:2, 3]) @ matrix[:2, 0] - points)
    h = row["h"]/2 - scale*(Z - matrix[2, 3])
    expected = np.interp(ys+.5, h[::-1], u[::-1])
    err = abs(expected - boundary)
    stats = dict(path=rel, sha256=file_sha, source_sha256=source_sha,
                 samples=len(ys), min_gradient=float(red_slope.max(axis=1).min()),
                 mean_abs_px=float(err.mean()), p95_abs_px=float(np.percentile(err, 95)),
                 max_abs_px=float(err.max()), max_error_y=int(ys[err.argmax()]))
    return stats, boundary, expected


if __name__ == "__main__":
    d, edges = data()
    build = read("build.json")
    chosen = WORK / (build["selected"] + ".npz")
    assert digest(WORK / "neck.npz") == build["old_local"]
    assert digest(chosen) == build["editor_input_sha256"]
    original = sections(d["v"].astype(float), edges)
    changed = sections(np.load(chosen)["v"].astype(float), edges)
    records = (PACKAGE / "records/frames.jsonl").read_text().splitlines()
    frames = [json.loads(s) for s in records if s.strip()]
    result = dict(selected=build["selected"], rectangle_xy_inclusive=[220,395,389,650],
                  method="Maximum rightward increase of red in each row vs projected triangle sections",
                  frames={}, inward_displacement={})
    for prefix in ("", "clay_"):
        pre, post = prefix+"before", prefix+"after"
        result["frames"][pre], a, pa = check(frames, pre, build["input"], original)
        result["frames"][post], b, pb = check(frames, post, read("model.json")["sha256"], changed)
        result["inward_displacement"][prefix.rstrip("_") or "color"] = dict(
            observed_peak_px=float((b-a).max()), projected_peak_px=float((pb-pa).max()),
            projected_peak_y=int((pb-pa).argmax()+395),
            max_abs_change_error_px=float(np.abs((b-a)-(pb-pa)).max()))
    target = HERE / "r120-render-check.json"
    target.write_text(json.dumps(result, indent=1, allow_nan=False)+"\n")
    print(target.name, result["selected"], result["inward_displacement"])
