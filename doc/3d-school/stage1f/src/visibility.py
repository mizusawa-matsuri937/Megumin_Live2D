"""Compare visible materials on actual static model triangles in orthographic projection.

Use python3 -B src/visibility.py in stage1f after exporting base and final with build.py.
--base-only and --trial <stem> keep their results under work/. No rendered pixels are edited.
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PX = 6
MATERIALS = {
    "iris": "4A121C 501119 732729 772135 8F3949 9F3F43 BA4051 DB8983 E04D59 FA565E FF797B",
    "sclera": "FFFEFC E5DFE1 D7CBCD",
}
CODES = ("iris_L", "sclera_L", "iris_R", "sclera_R", "seam", "vestibule", "teeth", "tongue")
FIELDS = ("area_px", "width_px", "height_px", "min_x", "min_y")
COLUMNS = [n + "_" + f for n in CODES for f in FIELDS] + [
    "dark_regions", "largest_dark_px", "second_dark_px"]
MODES = ("bare", "head", "hat")
PITCHES = (0, -15, 15, 20, 25, 30, 35)
YAW = {p: list(range(-90, 91)) if p == 0 else [0, 15, -15, 30, -30, 45, -45, 70, -70, 90, -90]
       for p in PITCHES}


def label(stem):
    raw = stem.with_suffix(".tri").read_bytes()
    sidecar = stem.with_suffix(".json").read_bytes()
    data = np.frombuffer(raw, "<f4").reshape(-1, 23)
    index = json.loads(sidecar)
    groups = [[], [], []]
    i = 0
    for name, obj in index.items():
        block = data[i:i + obj["tri"]].copy()
        i += len(block)
        points = block[:, :9].reshape(-1, 3)
        assert np.allclose([points.min(0), points.max(0)], [obj["min"], obj["max"]], rtol=0, atol=1e-5), name
        color = np.rint(block[:, 18:21]).astype(int) @ [65536, 256, 1]
        codes = np.zeros(len(block), dtype=int)
        if name == "Face.Head":
            codes[color == 0x602A28] = 5
            codes[color == 0x7B3336] = 6
            skull = block[:, :9].reshape(-1, 3, 3).astype(float)
            lip_colors = codes.copy()
        if name in ("Face.Iris.L", "Face.Iris.R"):
            for k, colors in enumerate(MATERIALS.values()):
                codes[np.isin(color, [int(v, 16) for v in colors.split()])] = 1 + k + 2 * name.endswith(".R")
            if not codes.all():
                raise ValueError("Unlabelled eye pigment on " + name)
        if name in ("Face.UpperTeeth", "Face.Tongue"):
            codes[:] = 7 if name.endswith("UpperTeeth") else 8
        block[:, 18] = codes
        groups[{"hair": 1, "hat": 2}.get(obj["part"], 0)].append(block)
    assert i == len(data)
    ends = np.cumsum([sum(len(a) for a in group) for group in groups]).tolist()
    labelled = np.vstack(sum(groups, []))
    ids = set(int(v) for v in np.unique(labelled[:, 18]))
    assert {1, 2, 3, 4, 5} <= ids, ids
    source = dict(tri_sha256=hashlib.sha256(raw).hexdigest(), index_sha256=hashlib.sha256(sidecar).hexdigest(),
                  objects=len(index), cumulative_triangles=dict(zip(MODES, ends)),
                  absent_materials=[k for j, k in enumerate(CODES, 1) if j not in ids])
    return labelled.tobytes(), ends, skull, lip_colors, source


def sample(exe, raw, ends, pitch, yaw):
    args = [300*PX, *ends, pitch, ",".join(map(str, yaw))]
    proc = subprocess.run([exe, *map(str, args)], input=raw, stdout=subprocess.PIPE, check=True)
    data = np.fromstring(proc.stdout, sep=" ", dtype=int).reshape(-1, 4 + len(MODES)*len(COLUMNS))
    assert data[:, 0].tolist() == yaw and (data[:, 1] == pitch).all()
    views = {}
    for a,row in zip(yaw,data):
        views[a] = {k: dict(zip(COLUMNS, values.tolist())) for k, values in zip(MODES,row[2:-2].reshape(3,-1))}
        views[a]["gap"] = {k:(None if n==2147483647 else int(n)) for k,n in zip("LR",row[-2:])}
    return views


def metric(row, key):
    return {"width_mm": round(row[key+"_width_px"]/PX, 3),
            "height_mm": round(row[key+"_height_px"]/PX, 3),
            "area_mm2": round(row[key+"_area_px"]/PX**2, 3)}


def retention(before, after, key):
    a, b = before[key+"_area_px"], after[key+"_area_px"]
    assert b <= a
    return round(b/a*100, 3) if a else None


def profile(data, skull, lip_colors):
    """Distance and projection checks independent of the reference artwork."""
    eyes = data[0][0]["bare"]
    side = data[0][90]["bare"]
    z = 1335 + (150*PX - eyes["iris_L_min_y"] - eyes["iris_L_height_px"]*.5)/PX

    def contour(level):
        # Exact front Y where the horizontal plane cuts the head silhouette.
        a, b = skull.reshape(-1, 3), np.roll(skull, -1, axis=1).reshape(-1, 3)
        select = (a[:, 2] <= level) != (b[:, 2] <= level)
        a, b = a[select], b[select]
        return float((a[:, 1] + (level - a[:, 2]) * (b[:, 1] - a[:, 1])/(b[:, 2] - a[:, 2])).min())

    left = [side[m + "_min_x"] for m in ("iris_L", "sclera_L") if side[m+"_area_px"]]
    front = (min(left) + .5)/PX - 150 if left else None
    y1, y2 = contour(z), contour(z + 40)
    depths = dict(iris_mid_z_mm=round(z, 3), visible_eye_front_y_mm=round(front, 3) if left else None,
                  bridge_y_mm=round(y1, 3), upper_face_y_mm=round(y2, 3),
                  behind_bridge_mm=round(front-y1, 3) if left else None,
                  behind_upper_face_mm=round(front-y2, 3) if left else None)
    # Find the centre of the outer lip opening on the skin, excluding
    # the continuation of the oral cavity behind the visible seam.
    seam = set(map(tuple, skull[lip_colors == 5].reshape(-1, 3)))
    edge = sorted({tuple(p) for p in skull[lip_colors == 0].reshape(-1, 3)
                   if abs(p[0]) < .01 and tuple(p) in seam})
    jaw = {}
    if len(edge) == 2:
        anchor = np.mean(edge, axis=0)
        jaw["seam_center_xyz_mm"] = anchor.round(4).tolist()
        for p in PITCHES:
            a = np.deg2rad(p)
            heights = (skull.reshape(-1, 3)-anchor) @ [0., np.sin(a), np.cos(a)]
            jaw[str(p)] = round(-float(heights.min()), 3)
    return dict(profile=depths, chin_below_lip_mm=jaw)


def summary(data, skull, lip_colors):
    result = profile(data, skull, lip_colors)
    for mode in MODES:
        row = lambda y: data[0][y][mode]
        far = [row(y)["iris_R_area_px"] for y in range(91)]
        last = max((y for y,n in enumerate(far) if n), default=None)
        turns = {str(y): {k: metric(row(y), k) for k in CODES[:4]}
                 for y in sorted(set([0, 30, 45, 50, 55, 57, 58, 60, 65, 70, 75, 80, 90] +
                                     (list(range(max(0,last-2), last+1)) if last is not None else [])))}
        rows = [(p, y, trial[mode]) for p in data for y, trial in data[p].items()]
        peak = max(rows, key=lambda v: v[2]["second_dark_px"])
        result[mode] = dict(
            level_views=turns, last_positive_yaw_with_far_iris_deg=last,
            near_iris_invisible_level_deg=[y for y in range(91) if row(y)["iris_L_area_px"] == 0],
            peak_second_lip_region=dict(pitch=peak[0], yaw=peak[1], pixels=peak[2]["second_dark_px"]),
            oral_interior_visible=[dict(pitch=p,yaw=y,teeth_px=r["teeth_area_px"],tongue_px=r["tongue_area_px"])
                                   for p, y, r in rows if r["teeth_area_px"] or r["tongue_area_px"]],
            frontal_pitch={str(p): {k: metric(data[p][0][mode],k) for k in ("iris_L", "iris_R")} for p in data})
    result["vertical_eye_to_hat_gap_mm"] = {
        str(p): {str(y): {k:(None if n is None else round(n/PX,3)) for k,n in data[p][y]["gap"].items()}
                 for y in (0,15,30,45)} for p in data}
    result["iris_retained_percent"] = {
        str(p): {str(y): {k: retention(data[p][y]["head"],data[p][y]["hat"],k) for k in CODES[:4]}
                 for y in (0, 15, 30, 45)} for p in data}
    return result


def scan(exe, stem):
    raw, ends, skull, lip_colors, source = label(stem)
    with ThreadPoolExecutor(3) as pool:
        tasks = {p: pool.submit(sample, exe, raw, ends, p, YAW[p]) for p in PITCHES}
        data = {p: task.result() for p, task in tasks.items()}
    rows = [[p, yaw, *[val for k in MODES for val in stats[k].values()], *stats["gap"].values()]
            for p, views in data.items() for yaw, stats in views.items()]
    return dict(source=source, summary=summary(data, skull, lip_colors)), rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--base-only", action="store_true")
    options.add_argument("--trial", help="Work-in-progress .tri/.json stem relative to stage1f")
    args = parser.parse_args()
    models = {"1E": ROOT/"work/root/base"}
    dest = ROOT/"work/qa_visibility.json"
    if args.trial:
        models = {"trial": ROOT/args.trial}
        dest = ROOT/"work"/("qa_"+Path(args.trial).stem+".json")
    elif not args.base_only:
        models["1F"] = ROOT/"work/root/final"
        dest = ROOT/"review/visibility.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "sampling": dict(orthographic=True, pixels_per_mm=PX, resolution=[300*PX]*2,
                         center_mm=[0,0,1335], poses_per_model=sum(map(len,YAW.values())), layers=MODES),
        "method": {
            "layers": "One depth buffer per view. Bare excludes hair and hat only. Head adds hair, hat adds all headgear. All surfaces opaque and double-sided, sampled at pixel centres before line rendering. No camera-dependent edits.",
            "axes": "Angles in degrees. Positive pitch looks down. Yaw zero faces -Y side. At positive yaw L (+X) is near and R is far.",
            "materials": MATERIALS,
            "eyes": "Measured Face.Iris.L/R pigment includes pupil and rim. Sclera includes its two shadow tones. Glints and lashes are occluders. Retention = pixels still exposed with hat divided by those exposed with hair alone. Null means no visible pixels before hat.",
            "profile": "90 degree bare eye front is the first occupied iris or sclera column centre, excluding glints. Bridge and upper face use the most forward Face.Head contour at frontal iris box middle Z and Z+40 mm. Positive gap means behind. Different heights need not attain these extrema at the same X.",
            "gap": "Smallest signed vertical gap over columns of visible iris and sclera before adding the hat. In each column compare the highest such pixel with the lowest projected hat pixel closer to the camera than that eye pixel. Positive means clear rows, negative means vertical overlap, null means no measurable eye or foreground hat in the sampled field. This is a projected distance, not a physical contact distance or eyelash clearance.",
            "jaw": "Frontal vertical separation of the midpoint between skin / seam edges at X=0 and the lowest projected Face.Head vertex. Empty if that seam is absent. No 2D reference fit.",
            "mouth": "Eight-connected dark regions count Face.Head seam #602A28 plus vestibule #7B3336. Teeth and tongue are separate objects if present. Absent material names are listed per model.",
            "units": "Count / pixels_per_mm^2 gives projected mm^2. Width and height include gaps within the visible bounding box. min_x and min_y use top-left origin, zero-based. Empty box gives all zeros. Tiny traces depend on raster sampling."
        },
        "columns": ["pitch","yaw"] + [m+"_"+k for m in MODES for k in COLUMNS] + ["gap_L_px","gap_R_px"],
    }
    rows = {}
    with tempfile.TemporaryDirectory(prefix="qa_view_",dir=ROOT/"work") as tmp:
        exe = Path(tmp)/"visibility"
        subprocess.run(["c++","-std=c++17","-O3",ROOT/"src/visibility.cpp","-o",exe],check=True)
        for name, stem in models.items():
            report[name], rows[name] = scan(exe, stem)
            s = report[name]["summary"]
            print(name, "visible profile", s["head"]["level_views"]["90"]["iris_L"],
                  "far ends at",s["head"]["last_positive_yaw_with_far_iris_deg"])
            print(name, "profile", s["profile"],"projected chin",s["chin_below_lip_mm"])
            print(name, "L/R retained %",[(p,*[v["0"][k] for k in ("iris_L","iris_R")])
                                          for p,v in s["iris_retained_percent"].items()])
            print(name, "frontal gap (mm)", [(p,v["0"]) for p,v in s["vertical_eye_to_hat_gap_mm"].items()])
            print(name, "oral interior exposures", {k:len(s[k]["oral_interior_visible"]) for k in MODES})
    text = json.dumps(report, indent=1,allow_nan=False).removesuffix("\n}")
    text += ',\n "samples": ' + json.dumps(rows,separators=(",",":")) + "\n}\n"
    dest.write_text(text)
    print("Saved", dest)

if __name__ == "__main__":
    main()
