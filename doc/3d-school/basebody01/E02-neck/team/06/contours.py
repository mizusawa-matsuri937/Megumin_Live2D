"""Evaluate neck geometry only. Input is the extracted local mesh and same-order vertices."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import numpy as np

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parents[1]
WORK = PACKAGE / "work"
ANGLES = [0, *range(-15, -180, -15), 180, *range(165, 0, -15)]
VIEWS = ["front" if a == 0 else "back" if a == 180 else ("r" if a < 0 else "l") + str(abs(a))
         for a in ANGLES]
AXIS = np.stack((-np.sin(np.radians(ANGLES)), np.cos(np.radians(ANGLES))), axis=1)
AXIS[np.abs(AXIS) < 1.e-13] = 0.
CENTER = np.array([.042, 0.])
Z = np.arange(9220, 9551) / 10000.
STEP = .0001


def sections(v, edges):
    """Intersect each undirected edge once per plane. Linear projection on a
    triangle segment reaches its extremum at one or both ends."""
    a, b = v[edges].transpose(1, 0, 2)
    swap = a[:, 2] > b[:, 2]
    a[swap], b[swap] = b[swap].copy(), a[swap].copy()
    first = np.searchsorted(Z, a[:, 2], side="right")
    end = np.searchsorted(Z, b[:, 2], side="right")
    count = end - first
    ids = np.repeat(np.arange(len(edges)), count)
    rows = np.arange(len(ids)) + np.repeat(first + count - count.cumsum(), count)
    s, t = a[ids], b[ids]
    pts = s[:, :2] + ((Z[rows] - s[:, 2]) / (t[:, 2] - s[:, 2]))[:, None] * (t[:, :2] - s[:, :2])
    sort = rows.argsort()
    pts = pts[sort]
    index = np.searchsorted(rows[sort], np.arange(len(Z) + 1))
    assert (np.diff(index) > 0).all()
    profiles = np.empty((len(Z), len(VIEWS), 2))
    for k, (i, j) in enumerate(zip(index[:-1], index[1:])):
        u = (pts[i:j] - CENTER) @ AXIS.T
        profiles[k, :, 0], profiles[k, :, 1] = -u.min(axis=0), u.max(axis=0)
    return profiles


def tangent(y):
    """Orientation relative to the vertical, measured outward over .001 BU."""
    return np.degrees(np.arctan((np.roll(y, -5, axis=0) - np.roll(y, 5, axis=0)) / .001))


def data():
    d = dict(np.load(WORK / "neck.npz", allow_pickle=False))
    assert d["v"].shape == (28060, 3) and d["f"].shape == (55936, 3)
    f = d["f"]
    edges = np.unique(np.sort(np.c_[f.ravel(), np.roll(f, 1, axis=1).ravel()], axis=1), axis=0)
    return d, edges


def sagittal(v, f):
    """Compute the center plane profile at Y=0, independently of the side silhouette."""
    triangles = v[f]
    following = np.roll(triangles, -1, axis=1)
    cut = (triangles[:, :, 1] > 0.) != (following[:, :, 1] > 0.)
    a, b = triangles[cut], following[cut]
    hits = a + (b - a) * (a[:, 1] / (a[:, 1] - b[:, 1]))[:, None]
    p, q = hits.reshape(-1, 2, 3).transpose(1, 0, 2)
    results = []
    for z in Z:
        mask = (p[:, 2] < z) != (q[:, 2] < z)
        a, b = p[mask], q[mask]
        x = a[:, 0] + (b[:, 0] - a[:, 0]) * (z - a[:, 2]) / (b[:, 2] - a[:, 2])
        results.append([x.min(), x.max()])
    return np.asarray(results)


def peak(values, indices, positive=False):
    i = indices[np.argmax(values[indices])]
    if positive and values[i] <= 0.:
        return [0., None]
    return [round(float(values[i]), 10), float(Z[i])]


CORE = np.flatnonzero((Z >= .929) & (Z <= .943))
SPAN = np.flatnonzero((Z >= .925) & (Z <= .952))
LOW = np.flatnonzero((Z >= .926) & (Z < .929))
HIGH = np.flatnonzero((Z > .943) & (Z <= .950))


def measurements(y, baseline):
    angle = tangent(y)
    # One-sided secants and a centered chord, only evaluated well inside Z.
    turn = np.degrees(np.arctan((np.roll(y, -10) - y)/.001) -
                      np.arctan((y - np.roll(y, 10))/.001))
    bulge = y - .5 * (np.roll(y, -30) + np.roll(y, 30))
    offset = y - baseline
    return dict(angle_at_940_deg=float(angle[Z == .940][0]),
                outward_travel_BU=float(np.maximum(np.diff(y[CORE]), 0.).sum()),
                reverse_turn_sum_deg=float(np.maximum(-np.diff(angle[CORE]), 0.).sum()),
                outward_angle_peak_deg=peak(angle, CORE, True),
                turn_peak_deg=peak(abs(turn), CORE),
                reverse_turn_peak_deg=peak(-turn, CORE, True),
                low_turn_peak_deg=peak(abs(turn), LOW),
                high_turn_peak_deg=peak(abs(turn), HIGH),
                local_bulge_BU=peak(bulge, CORE, True),
                local_hollow_BU=peak(-bulge, CORE, True),
                shift_out_BU=peak(offset, SPAN, True),
                shift_in_BU=peak(-offset, SPAN, True),
                angle_change_peak_deg=peak(abs(angle-tangent(baseline)), SPAN))


def filename(label):
    # Accept a stem, a filename, or an explicit path to a local candidate.
    path = Path(label)
    if path.suffix not in (".npz", ""):
        raise ValueError("Use a candidate NPZ")
    if path.parent == Path("."):
        path = WORK / path
    elif path.parent == Path("work"):
        path = PACKAGE / path
    path = path.with_suffix(".npz").resolve()
    if path.parent != WORK or not re.fullmatch("[A-Za-z0-9_-]+", path.stem):
        raise ValueError("Only local neck candidates under E02-neck/work are supported")
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(label, d, edges, base, center):
    path = filename(label)
    with np.load(path, allow_pickle=False) as sample:
        v = sample["v"].astype(float)
        if v.shape != d["v"].shape or not np.isfinite(v).all():
            raise ValueError("Need a finite 28060 by 3 local vertex array")
        matched = [key for key in ("ids", "faces", "f") if key in sample]
        if not all(np.array_equal(sample[key], d[key]) for key in matched):
            raise ValueError("Changed vertex ids or face order")
    p = sections(v, edges)
    sag = sagittal(v, d["f"])
    if not np.allclose(p[:, :12, :], p[:, 12:, ::-1], atol=1.e-12, rtol=0.):
        raise ValueError("Opposite views disagree")
    if (CENTER[0]-p[:, 6, 0] > sag[:, 0]+1.e-10).any() or (CENTER[0]+p[:, 6, 1] < sag[:, 1]-1.e-10).any():
        raise ValueError("Sagittal contour outside side silhouette")
    change = (v != d["v"]).any(axis=1)
    angles = tangent(p)
    title = path.stem
    info = dict(path=str(path.relative_to(PACKAGE)), sha256=digest(path), verified_order_fields=matched,
                moved=int(change.sum()), fixed_z=bool(np.array_equal(v[:, 2], d["v"][:, 2])),
                max_move_BU=float(np.linalg.norm(v-d["v"], axis=1).max()),
                sagittal_rear=measurements(-sag[:, 0], -center[:, 0]),
                sagittal_front=measurements(sag[:, 1], center[:, 1]), views={})
    for i, name in enumerate(VIEWS):
        info["views"][name] = {side: measurements(p[:, i, j], base[:, i, j])
                               for j, side in enumerate(("left", "right"))}
    neck_rear = [info["views"][name]["left" if name.startswith("r") else "right"]
                 for name in VIEWS if name not in ("front", "back")]
    info["rear_summary"] = {k: max(s[k][0] for s in neck_rear)
                          for k in ("turn_peak_deg", "local_bulge_BU", "local_hollow_BU", "shift_in_BU", "shift_out_BU")}
    info["rear_summary"]["max_outward_travel_BU"] = max(s["outward_travel_BU"] for s in neck_rear)
    info["rear_summary"]["max_reverse_turn_sum_deg"] = max(s["reverse_turn_sum_deg"] for s in neck_rear)
    info["front_max_width_change_BU"] = peak(abs(p[:, 0].sum(1)-base[:, 0].sum(1)), SPAN)
    info["max_anterior_X_movement_BU"] = peak(abs(p[:, 6, 1]-base[:, 6, 1]), SPAN)
    info["angle_mirror_max_difference_deg"] = max(
        float(np.abs(angles[CORE, i, 0] - angles[CORE, 24-i, 1]).max()) for i in range(1, 12))
    names = ["z_BU", "side_Xmin_BU", "side_Xmax_BU", "front_Ymin_BU", "front_Ymax_BU",
             "midplane_Xmin_BU", "midplane_Xmax_BU", "midplane_rear_tangent_deg",
             "r90_rear_tangent_deg", "r120_rear_tangent_deg", "r135_rear_tangent_deg", "l120_rear_tangent_deg"]
    values = np.column_stack([Z, CENTER[0]-p[:, 6, 0], CENTER[0]+p[:, 6, 1], -p[:, 0, 0], p[:, 0, 1],
                              sag, tangent(-sag[:, 0]), angles[:, 6, 0], angles[:, 8, 0],
                              angles[:, 9, 0], angles[:, 16, 1]])
    with (HERE/f"{title}-positions.csv").open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(names)
        writer.writerows(np.round(values[SPAN], 10))
    np.savez_compressed(HERE/f"{title}-curves.npz", views=VIEWS, z=Z[SPAN],
                        support=p[SPAN], delta=(p-base)[SPAN], tangent_deg=angles[SPAN])
    (HERE/f"{title}-angles.json").write_text(json.dumps(info, indent=1, allow_nan=False)+"\n")
    primary = info["views"]["r120"]["left"]
    print(title, "r120 turn, reverse sum, inward, outward, front X max change",
          *[round(x, 9) for x in (primary["turn_peak_deg"][0], primary["reverse_turn_sum_deg"],
              primary["shift_in_BU"][0], primary["shift_out_BU"][0], info["max_anterior_X_movement_BU"][0])])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", nargs="*", default=["candidate.npz"])
    args = parser.parse_args()
    d, edges = data()
    base = sections(d["v"].astype(float), edges)
    center = sagittal(d["v"].astype(float), d["f"])
    for label in dict.fromkeys(["neck", *args.candidate]):
        evaluate(label, d, edges, base, center)
