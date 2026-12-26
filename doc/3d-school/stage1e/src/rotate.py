"""Sweep a static bare school head at fixed orthographic settings.

python3 src/rotate.py work/root/base review/turn_base.json
Paths are relative to stage1e. Requires Python with NumPy and a C++17 compiler.
"""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import tempfile
import numpy as np


SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
PITCHES = (0, 15, 25, 35)
YAW = np.arange(-90, 91)
SPAN, HEIGHT, SCALE = 300, 1335, 6
IRIS = "4A121C 501119 732729 772135 8F3949 9F3F43 BA4051 DB8983 E04D59 FA565E FF797B"
WHITE = "FFFEFC E5DFE1 D7CBCD"
IDS = ("iris_L", "white_L", "iris_R", "white_R", "seam", "inner", "teeth", "tongue")
COLUMNS = (["yaw"] + [k + s for k in IDS for s in ("_px", "_width_px")]
           + [k + s for k in ("seam", "dark") for s in ("_components", "_largest_px", "_second_px")])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def label(stem):
    binary, sidecar = (Path(str(stem) + ext).read_bytes() for ext in (".tri", ".json"))
    index = json.loads(sidecar)
    source = np.frombuffer(binary, "<f4").reshape(-1, 23)
    blocks = []
    pos = 0
    head = None
    for name, meta in index.items():
        end = pos + meta["tri"]
        tri = source[pos:end]
        pos = end
        if meta["part"] != "face":
            continue
        v = tri[:, :9].reshape(-1, 3)
        if not np.allclose([v.min(0), v.max(0)], [meta["min"], meta["max"]], rtol=0, atol=1e-5):
            raise ValueError("Mismatched triangle file and object index for " + name)
        color = np.rint(tri[:, 18:21]).astype(int) @ [65536, 256, 1]
        ids = np.zeros(len(tri), dtype=int)
        if name == "Face.Head":
            head = np.unique(v, axis=0).astype(float)
            ids[color == 0x602A28] = 5
            ids[color == 0x7B3336] = 6
        elif name in ("Face.Iris.L", "Face.Iris.R"):
            for i, palette in enumerate((IRIS, WHITE)):
                ids[np.isin(color, [int(s, 16) for s in palette.split()])] = (
                    1 + i + (2 if name.endswith(".R") else 0))
            if not ids.all():
                raise ValueError("Unknown iris/sclera material on " + name)
        elif name in ("Face.UpperTeeth", "Face.Tongue"):
            ids[:] = 7 if name.endswith("Teeth") else 8
        # All face objects take part in the depth test, including lashes and glints.
        copy = tri.copy()
        copy[:, 18] = ids
        blocks.append(copy)
    if pos != len(source) or head is None:
        raise ValueError("Missing head or inconsistent triangle count")
    labelled = np.vstack(blocks)
    if set(labelled[:, 18]) != set(range(9)):
        raise ValueError("Expected both irises, sclerae, lip, inner mouth, teeth and tongue")
    body = labelled.tobytes()
    return body, head, dict(stem=stem.name, tri_sha256=sha(binary), json_sha256=sha(sidecar),
                            face_objects=len(blocks), face_triangles=len(labelled),
                            labelled_face_sha256=sha(body))


def run(exe, body, elevation):
    args = [len(body)//92, SCALE*SPAN, elevation, HEIGHT, SPAN]
    proc = subprocess.run([exe, *map(str, args)], input=body, stdout=subprocess.PIPE, check=True)
    values = np.fromstring(proc.stdout, sep=" ", dtype=int).reshape(-1, len(COLUMNS))
    if not np.array_equal(values[:, 0], YAW):
        raise ValueError("Incomplete yaw scan")
    return dict(zip(COLUMNS, values.T))


def support(head, elevation):
    # Support on every triangle of the full head. A linear maximum always occurs
    # at a vertex. Discard non-jaw maxima instead of clipping the mesh at the lip.
    yaw = np.deg2rad(YAW)
    a = np.deg2rad(elevation)
    r = np.column_stack((np.cos(yaw), np.sin(yaw), yaw*0))
    u = np.column_stack((-np.sin(yaw)*np.sin(a), np.cos(yaw)*np.sin(a), np.cos(a)+yaw*0))
    angles = np.arange(-45, 46, 5)
    alpha = np.deg2rad(angles)[None, :, None]
    directions = r[:, None]*np.sin(alpha)-u[:, None]*np.cos(alpha)
    coords = head - [0, 0, HEIGHT]
    ids = np.vstack([np.argmax(np.einsum("nk,dk->nd", d, coords), axis=1) for d in directions])
    s = np.sum(coords[ids] * directions, axis=2)
    ok = head[ids, 2] <= 1270.001
    def maximum(order):
        windows = np.logical_and.reduce([ok[i:i+len(YAW)-order] for i in range(order+1)])
        values = np.where(windows, np.abs(np.diff(s, n=order, axis=0)), -1.)
        i, j = np.unravel_index(values.argmax(), values.shape)
        if values[i, j] < 0:
            return None
        section = slice(i, i+order+1)
        return dict(yaw=YAW[section], direction_deg=angles[j], abs_mm=values[i, j],
                    support_mm=s[section, j], xyz=head[ids[section, j]],
                    windows=windows.sum(), total=windows.size)
    return dict(max_step=maximum(1), max_second_difference=maximum(2))


def runs(mask, yaw):
    """Inclusive runs, listed from front to profile on each signed branch."""
    starts = np.flatnonzero(mask & ~np.r_[False, mask[:-1]])
    ends = np.flatnonzero(mask & ~np.r_[mask[1:], False])
    return [[yaw[i], yaw[j]] for i, j in zip(starts, ends)]


def branch(table, sign):
    sl = slice(90, None, sign)
    data = {k: v[sl] for k, v in table.items()}
    yaw = data["yaw"]
    near, far = ("L", "R") if sign > 0 else ("R", "L")
    def jump(arr, scale):
        i = np.argmax(np.abs(np.diff(arr)))
        return dict(yaw=yaw[i:i+2], values=arr[i:i+2]/scale, delta=(arr[i+1]-arr[i])/scale)
    def eye(k):
        area = data[k+"_px"]
        width = data[k+"_width_px"]
        return dict(side=k[-1], zero=runs(area == 0, yaw),
                    trace_only=runs((area > 0) & (area < SCALE**2), yaw),
                    max_step_mm2=jump(area, SCALE**2), max_step_width_mm=jump(width, SCALE))
    def lip(k):
        size = data["seam_px"] + (data["inner_px"] if k == "dark" else 0)
        n, largest, second = (data[k+s] for s in ("_components", "_largest_px", "_second_px"))
        i = np.argmax(second)
        return dict(zero=runs(size == 0, yaw), multiple=runs(n > 1, yaw),
                    split_ge_1mm2=runs(second >= SCALE**2, yaw),
                    biggest_split=(dict(yaw=yaw[i], total_px=size[i], largest_px=largest[i],
                                        second_px=second[i]) if second[i] else None),
                    max_step_mm2=jump(size, SCALE**2))
    def peak(k):
        area = data[k + "_px"]
        n = area.max()
        if not n:
            return None
        return dict(yaw=yaw[area == n], max_px=n, mm2=n / SCALE**2)
    return dict(near_iris=eye("iris_"+near), far_iris=eye("iris_"+far),
                near_sclera=eye("white_"+near), far_sclera=eye("white_"+far),
                seam=lip("seam"), dark=lip("dark"),
                teeth=runs(data["teeth_px"] > 0, yaw), tongue=runs(data["tongue_px"] > 0, yaw),
                teeth_peak=peak("teeth"), tongue_peak=peak("tongue"))


def canonical(v):
    if isinstance(v, dict):
        return {k: canonical(x) for k, x in v.items()}
    if isinstance(v, np.ndarray):
        return canonical(v.tolist())
    if isinstance(v, list):
        return [canonical(x) for x in v]
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return round(float(v), 6)
    return v


def scan(stem):
    body, head, info = label(stem)
    work = ROOT / "work/rotate"
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        exe = Path(tmp) / "rotate"
        subprocess.run(["c++", "-std=c++17", "-O3", SRC/"rotate.cpp", "-o", exe], check=True)
        with ThreadPoolExecutor(max_workers=4) as workers:
            jobs = {p: workers.submit(run, exe, body, p) for p in PITCHES}
            shapes = {p: support(head, p) for p in PITCHES}
            tables = {p: f.result() for p, f in jobs.items()}
    summary = {str(p): dict(negative=branch(t, -1), positive=branch(t, 1),
                            lower_outline=shapes[p]) for p, t in tables.items()}
    data = {str(p): np.column_stack(list(t.values())).tolist() for p, t in tables.items()}
    result = dict(source=info, camera=dict(span_mm=SPAN, center_xyz=[0, 0, HEIGHT],
                  pixels_per_mm=SCALE, resolution=[SCALE*SPAN]*2, yaw=[-90, 90], step=1,
                  elevation=list(PITCHES), samples=len(PITCHES)*len(YAW)),
                  method={
        "scope": "Static face objects alone. Hair, hat, neck and clothes excluded. L is character left (+X), near positive yaw. Positive elevation looks down. Orthographic, pixel-center ID depth test with preview.cpp axes.",
        "iris": "Only Face.Iris.L/R triangles with pigments including pupil and limbus: "+IRIS,
        "white": "Sclera including penumbra and shadow: "+WHITE+". Glints and lashes occlude the eye IDs.",
        "areas": "Pixel count / pixels_per_mm^2. Width spans all occupied columns from min to max inclusive and may include holes. A subpixel trace or disappearance is resolution-dependent.",
        "lip": "Seam #602A28. Dark = seam plus vestibule #7B3336. Eight-connected components before antialiasing. Teeth and tongue measured separately.",
        "events": "Inclusive signed yaw ranges from front toward profile. trace_only is positive and under 1 mm^2. split_ge_1mm2 has a second component >=1 mm^2. These are review cues, not acceptance limits.",
        "outline": "Exact projected support of Face.Head vertices toward -45..45 degrees in 5 degree steps from screen down toward screen right. Retain only windows where all maximizers have Z<=1270.001 mm. Report largest absolute 1-degree step and absolute three-sample second difference. Support changes may reflect natural tangency switches. Concavities and unsampled directions are not covered."
    }, summary=summary, columns=COLUMNS)
    return canonical(result), data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    stem, dest = ((ROOT / v).resolve() for v in (args.input, args.output))
    if stem.suffix in (".tri", ".json"):
        stem = stem.with_suffix("")
    if dest.suffix != ".json" or dest == Path(str(stem)+".json").resolve():
        parser.error("Specify a separate JSON report")
    report, rows = scan(stem)
    # Keep 724 count records compact, without writing any images or image buffers.
    text = json.dumps(report, indent=1, allow_nan=False).removesuffix("\n}")
    text += ',\n "samples": ' + json.dumps(rows, separators=(",", ":")) + "\n}\n"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)
    for p, group in report["summary"].items():
        s = group["positive"]
        worst = group["lower_outline"]["max_second_difference"]
        print(p, "far iris zero", s["far_iris"]["zero"], "far white zero", s["far_sclera"]["zero"],
              "dark split >=1 mm2", s["dark"]["split_ge_1mm2"],
              "teeth", s["teeth_peak"], "tongue", s["tongue_peak"],
              "outline d2", (worst["abs_mm"], worst["yaw"]) if worst else None)


if __name__ == "__main__":
    main()
