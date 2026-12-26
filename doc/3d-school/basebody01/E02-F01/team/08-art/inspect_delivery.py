"""Cross-check the delivered local plates with the recorded camera and mesh data."""
import hashlib
import json
import numpy as np
from PIL import Image
import inspect_ankle
import inspect_tone
import inspect_nail

ROOT = inspect_tone.ROOT
PLATES = "front inner back sweep lateral outer rear dorsal top ankle stride".split()
ORBIT = [f"orbit_{angle:03d}" for angle in range(0, 360, 15)]
WIRE = "sweep top ankle dorsal stride".split()


def records(name):
    text = (ROOT / "records" / name).read_text()
    return {f["path"]: f for f in map(json.loads, text.splitlines())}


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def equal_camera(a, b):
    return (a["scale"] == b["scale"] and a["matrix"] == b["matrix"]
            and a["h"] * b["w"] == b["h"] * a["w"])


def run():
    frames = records("frames.jsonl")
    studies = records("studies.jsonl")
    model = json.loads((ROOT / "records/model.json").read_text())
    reopened = json.loads((ROOT / "qa/reopened.json").read_text())
    assert model["sha256"] == reopened["sha256"] and reopened["pass_all"]
    checked = {}
    for group, angles in [("color", PLATES + ORBIT), ("clay", PLATES + ORBIT), ("wire", WIRE)]:
        keys = [f"review/{group}/{angle}.png" for angle in angles]
        for angle, key in zip(angles, keys):
            frame = frames[key]
            assert frame["source_sha256"] == model["sha256"]
            assert frame["engine"] == "CYCLES" and frame["sha256"] == sha(key)
            assert equal_camera(frame, frames[f"review/color/{angle}.png"])
            with Image.open(ROOT / key) as image:
                assert image.size == (frame["w"], frame["h"])
                image.verify()
        checked[group] = len(keys)
    views = "front inner back sweep dorsal top stride".split()
    same_camera = {}
    for group in ["satin", "fit"]:
        store, prefix = ((studies, "work/tests") if group == "satin" else (frames, "review"))
        for a in views:
            key = f"{prefix}/{group}/{a}.png"
            row = store[key]
            assert row["sha256"] == sha(key)
            assert equal_camera(row, frames[f"review/color/{a}.png"])
        same_camera[group] = views
    equality = {}
    for side in "LR":
        a = np.load(ROOT/f"work/reopen{side}.npz")
        b = np.load(ROOT/f"work/selected{side}.npz")
        equality[side] = {key: bool(np.array_equal(a[key],b[key])) for key in ("v","nail","uvw")}
        assert all(equality[side].values())
    measurements = {}
    for label, path, mesh in (
        ("F01", "input/front.png", None),
        ("fit", "review/fit/front.png", "work/fitL.npz"),
        ("satin", "work/tests/satin/front.png", "work/satinL.npz"),
        ("reopened", "review/color/front.png", "work/reopenL.npz"),
    ):
        item = dict(tone=inspect_tone.evaluate(ROOT/path))
        if label != "fit":
            item["nail"] = inspect_nail.sample(ROOT/path, ROOT/mesh if mesh else None)
        if mesh:
            item["ankle"] = inspect_ankle.evaluate(ROOT/mesh)
        measurements[label] = item
    return dict(model_sha256_from_records=model["sha256"], pngs_verified=checked,
                same_camera=same_camera, reopened_equals_selected=equality,
                measurements=measurements)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
