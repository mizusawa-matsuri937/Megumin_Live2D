"""Build a file:// viewer from the finished E02-F01 PNGs. Writes only in team/10-viewer."""
from __future__ import annotations

import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
F01 = ROOT.parent / "foot-review/F01.png"
ORIGINAL_SHA = "c8a07b15a123f1b693d807f67192aaa70a7a1ce29451df7af6d0aff0dba3cc27"
GROUPS = dict(ref="原图对照", ring="足部环视", detail="局部结构", cand="制作候选", body="完整装配")
REF = dict(
    front=("正面", "前掌宽度与五趾排列", "从小腿向下看踝部的收放。放大前掌，比较五趾的高低、趾缝与甲缘。", 799.5),
    inner=("内侧面", "脚背曲线与足弓", "沿脚背看踝前转折与趾根的连接。再沿地面核对脚跟、足弓和前掌的支撑。", 794.5),
    back=("背面", "跟腱与足跟轮廓", "检查小腿、踝侧和足跟是否自然连成一体。观察前掌两侧露出的宽度。", 797.5),
)
DETAIL = dict(
    sweep=("内斜侧", "踝前过渡", "沿小腿前缘向下检查脚背到前掌的曲面过渡。"),
    lateral=("外斜侧", "外缘轮廓", "观察外踝下方的收束、前掌外缘和第五趾轮廓。"),
    top=("俯视", "前掌与趾列", "比较前掌宽度、五趾轴向和趾间留隙。切换线框查看趾根布线。"),
    dorsal=("趾列近景", "趾根与趾甲", "检查趾间的转折和甲缘位置。切换到白模，用同一机位分辨材质与表面的影响。"),
    stride=("足弓与接地", "内侧低机位", "依次检查足跟、足弓、前掌和趾端。实际间隙以工程测量为准。"),
    rear=("后斜侧", "跟腱与踝侧", "检查踝部的侧向起伏和足跟向足底过渡的圆度。"),
    outer=("外侧面", "脚背与外侧弧线", "沿外缘核对跟部、第五趾根和趾端的高度变化。"),
    ankle=("踝部近景", "小腿与足部衔接", "沿踝部观察小腿轮廓和脚背衔接，使用白模检查局部明暗变化。"),
)
WIRE = {"sweep", "top", "ankle", "dorsal", "stride"}
CANDIDATES = dict(
    raw=("Tripo 原模", "使用获批三视图生成的 Tripo H3.5 局部高模。"),
    fit=("第二轮", "投影到 E02 连续网格后完成的第二轮修形。"),
    arc=("Arc", "柔化踝背，适度收拢趾列。"),
    curve=("Curve", "重塑踝前与脚背，加强趾根过渡和趾端收束。"),
)
SIGHTS = dict(front="正面", l45="左前 45°", l90="左侧面", back="背面", r90="右侧面", r45="右前 45°")
BODY = dict(
    bare=("赤足", "全身", "shoe", "全身保持 E01 K 的站姿。对照原 E02，检查足部修改与腿轴、站距和头身比例的关系。"),
    shoe=("穿鞋", "全身", "bare", "核对低帮鞋与袜口的位置。换成赤足对照时，注意鞋底与独立足底的高度差。"),
    legs=("赤足", "双腿", "boots", "查看双踝和双腿在静止姿态下的过渡，留意双足接地及脚尖方向。"),
    boots=("穿鞋", "双腿", "legs", "检查双侧袜筒、鞋口和鞋底的关系。网格内部的间隙见工程测量。"),
)


def shape(path):
    with path.open("rb") as fh:
        header = fh.read(24)
        fh.seek(-12, 2)
        tail = fh.read()
    if not (header.startswith(b"\x89PNG\r\n\x1a\n") and header[12:16] == b"IHDR"
            and tail[4:8] == b"IEND"):
        raise ValueError(f"PNG 不完整 {path}")
    return struct.unpack(">II", header[16:])


def contour_paths():
    """Collect exact pixel-edge runs at the boundary of the pre-measured source masks."""
    records = json.loads((ROOT / "records/input.json").read_text())
    if hashlib.sha256(F01.read_bytes()).hexdigest() != ORIGINAL_SHA:
        raise ValueError("F01 参考原图摘要不匹配")
    paths = {}
    with np.load(ROOT / "records/reference.npz") as masks:
        for name, (_, _, _, ground) in REF.items():
            if hashlib.sha256((ROOT / f"input/{name}.png").read_bytes()).hexdigest() != records[name]["sha256"]:
                raise ValueError(f"{name} 裁幅摘要不匹配")
            mask = masks[f"{name}_mask"]
            if mask.shape != (887, 566):
                raise ValueError(f"{name} 参考尺寸错误")
            segments = []
            for m, transpose in ((mask, False), (mask.T, True)):
                border = np.diff(np.pad(m, ((1, 1), (0, 0))), axis=0)
                edges = np.diff(np.pad(border, ((0, 0), (1, 1))), axis=1)
                for (y, a), (yy, b) in np.argwhere(edges).reshape(-1, 2, 2):
                    assert y == yy and a < b
                    segments.append(f"M{y} {a}V{b}" if transpose else f"M{a} {y}H{b}")
            paths[name] = dict(path="".join(segments), ground=ground)
    return paths


def label_angle(n):
    return {0: "正前", 90: "外侧", 180: "正后", 270: "内侧"}.get(n) or (
        "前外侧" if n < 90 else "后外侧" if n < 180 else "后内侧" if n < 270 else "前内侧")


def catalogue():
    shots = []

    def shot(key, group, title, detail, note, *, left, mode="single", source=None, alt=None, ring=None):
        camera = source or key
        is_body = group == "body"
        prefix = "E02-F01" if not is_body else f"E02-F01 · {BODY[key.split('_')[0]][0]}"
        layers = {}

        def layer(k, caption, path, description):
            layers[k] = dict(caption=caption, src=path, description=description)

        if group == "ref":
            layer("ref", "F01 · 获批参考图", f"input/{camera}.png", "ImageGen 获批原图的无损裁幅。")
        if group == "cand":
            for k, (name, text) in CANDIDATES.items():
                layer(k, name, f"review/{k}/{camera}.png", text)
        if is_body:
            layer("e02", f"E02 · {BODY[key.split('_')[0]][0]}", f"review/e02/{key}.png", "原 E02 身体，同机位材质渲染。")
            other, view = alt
            layer(other, f"E02-F01 · {BODY[other][0]}", f"review/color/{other}_{view}.png", "本轮身体在另一穿着状态下的同机位材质渲染。")
        layer("color", prefix + (" · 推荐" if group in ("ref", "cand") else " · 材质" if not is_body else ""),
              f"review/color/{camera}.png", "从重开的正式 E02-F01 工程渲染。")
        layer("clay", "E02-F01 · 白模" if not is_body else f"{BODY[key.split('_')[0]][0]} · 白模",
              f"review/clay/{camera}.png", "正式工程的同机位白模渲染。")
        if camera in WIRE:
            layer("wire", "E02-F01 · 线框", f"review/wire/{camera}.png", "正式工程的同机位布线渲染。")
        shots.append(dict(id=key, group=group, title=title, detail=detail, note=note, camera=camera,
                          left=left, mode=mode, ring=ring, layers=layers))

    for view, (title, detail, note, _) in REF.items():
        shot(view, "ref", title, detail, note, left="ref", mode="pair")
    for n in range(0, 360, 15):
        shot(f"orbit_{n:03d}", "ring", f"{label_angle(n)} · {n:03d}°", "左足环视",
             "按 15° 的间隔查看真实渲染。水平拖动绕足部逐帧检查，切换白模可观察体积和转折。",
             left="clay", ring="orbit")
    for view, (title, detail, note) in DETAIL.items():
        shot(view, "detail", title, detail, note, left="clay")
    for view in ("front", "inner", "back", "sweep", "dorsal", "top", "stride"):
        title, detail, note = (REF | DETAIL)[view][:3]
        shot(f"cand_{view}", "cand", title, detail, note, left="fit", mode="pair", source=view)
    for outfit, (state, section, opposite, note) in BODY.items():
        for view, angle in SIGHTS.items():
            if outfit in ("legs", "boots") and view not in ("front", "l45", "l90"):
                continue
            shot(f"{outfit}_{view}", "body", f"{section} · {angle}", state, note, left="e02",
                 mode="pair", alt=(opposite, view), ring=outfit if outfit in ("bare", "shoe") else None)
    ids = [s["id"] for s in shots]
    assert len(ids) == len(set(ids))
    return shots


def measure(shots):
    paths = sorted({v["src"] for s in shots for v in s["layers"].values()})
    missing = [path for path in paths if not (ROOT / path).is_file()]
    if missing:
        raise ValueError(f"缺少 {len(missing)} 张图，前 10 项 {missing[:10]}")
    dimensions = {path: shape(ROOT / path) for path in paths}
    for s in shots:
        w, h = dimensions[s["layers"]["color"]["src"]]
        for layer in s["layers"].values():
            x, y = dimensions[layer["src"]]
            if (not all((x, y, w, h))) or abs(x * h / (y * w) - 1) > .0008:
                raise ValueError(f"同机位画幅不符 {s['id']} {layer['src']} {x}×{y} / {w}×{h}")
    return dimensions


def thumbnails(shots):
    names = {s["layers"]["color"]["src"] for s in shots}
    cache = {}
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        small = Path(folder) / "thumb.jpg"
        for path in sorted(names):
            subprocess.run(["/usr/bin/sips", "-Z", "168", "-s", "format", "jpeg", "-s", "formatOptions",
                            "85", str(ROOT / path), "--out", str(small)], check=True, stdout=subprocess.DEVNULL)
            cache[path] = "data:image/jpeg;base64," + base64.b64encode(small.read_bytes()).decode()
            small.unlink()
    return cache


def checked_frames(shots, sizes):
    """Check the latest recorded frame for each gallery path, including every A/B pairing."""
    model = json.loads((ROOT / "records/model.json").read_text())["sha256"]
    origins = {
        "e02": "8ae6c065e8ac81a0be5eba8b9a99c7cc38d9032317ea87f4b381065bde7dfe69",
        "raw": "5baa318b0e8d681cf149b4bca036b16cfad1640b9556a6f5c1bed32c27432eb6",
        **{k: model for k in ("color", "clay", "wire")},
    }
    for tag in ("fit", "arc", "curve"):
        candidate = ROOT / f"work/{tag}L.npz"
        if candidate.is_file():
            origins[tag] = hashlib.sha256(candidate.read_bytes()).hexdigest()
    ledger = {r["path"]: r for r in map(json.loads, (ROOT / "records/frames.jsonl").read_text().splitlines())}
    counts = Counter()
    for path, (w, h) in sizes.items():
        if path.startswith("input/"):
            counts["input"] += 1
            continue
        tag = path.split("/")[1]
        row = ledger[path]
        if row["engine"] != "CYCLES" or (row["w"], row["h"]) != (w, h):
            raise ValueError(f"出图日志与画幅或引擎不符 {path}")
        if row["sha256"] != hashlib.sha256((ROOT / path).read_bytes()).hexdigest():
            raise ValueError(f"渲染图摘要与日志不符 {path}")
        if tag in origins and row["source_sha256"] != origins[tag]:
            raise ValueError(f"渲染引用的源文件摘要不匹配 {path}")
        if np.linalg.norm(np.asarray(row["matrix"])[:3,3]) < .4:
            raise ValueError(f"无有效机位变换 {path}")
        counts[tag] += 1
    matches = []
    seen = set()
    for s in shots:
        main = ledger[s["layers"]["color"]["src"]]
        for key, layer in s["layers"].items():
            if key in ("ref", "color"):
                continue
            other = ledger[layer["src"]]
            pair = tuple(sorted((main["path"], other["path"])))
            if pair in seen:
                continue
            seen.add(pair)
            delta = float(np.max(np.abs(np.subtract(main["matrix"], other["matrix"]))))
            scale = abs(main["scale"] - other["scale"])
            if delta > .000001 or scale > .000001:
                raise ValueError(f"相机变换不一致 {main['path']} 和 {other['path']}")
            matches.append(dict(main=main["path"], other=other["path"], matrix_max=delta, scale_abs=scale))
    return dict(model_record_sha256=model, shots=len(shots), png=len(sizes), counts=counts,
                cycles_png=len(sizes)-counts["input"], source_digests=origins, camera_pairs=matches)


def reference_stats():
    path = ROOT / "team/01-reference/final.json"
    if not path.is_file():
        return {}
    obj = json.loads(path.read_text())
    digest = json.loads((ROOT / "records/model.json").read_text())["sha256"]
    if obj["blend_sha256_from_model_record"] != digest:
        raise ValueError("参考测量与模型摘要不符")
    return {k: dict(pitch=v["pitch_degrees"], rows=v["rows_inclusive"], row=v["row_abs_error_px"]["mae"],
                    p95=v["nearest_boundary_px"]["p95"], maximum=v["row_abs_error_px"]["maximum"])
            for k,v in obj["views"].items()}


def pack(shots, dimensions, thumbs, *, stats=None):
    data = dict(groups=GROUPS, shots=shots, sizes=dimensions, thumbnails=thumbs, contours=contour_paths(), stats=stats or {})
    html = (HERE / "viewer.html").read_text()
    badge = (ROOT.parent / "E02/art/viewer-emblem.svg").read_text()
    badge = badge.replace("<svg ", '<svg id="badge" aria-hidden="true" ', 1)
    fragments = {
        "EMBLEM": badge,
        "CSS": (HERE / "viewer.css").read_text(),
        "DATA": json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c"),
        "SCRIPT": (HERE / "viewer.js").read_text(),
    }
    return re.sub(r"<!--\s*([A-Z]+)\s*-->", lambda m: fragments[m[1]], html)


if __name__ == "__main__":
    shots = catalogue()
    sizes = measure(shots)
    audit = checked_frames(shots, sizes)
    stats = reference_stats()
    result = pack(shots, sizes, thumbnails(shots), stats=stats)
    (HERE / "index.html").write_text(result)
    audit.update(embedded_measurements=stats, html_sha256=hashlib.sha256(result.encode()).hexdigest())
    (HERE / "verified.json").write_text(json.dumps(audit, ensure_ascii=False, indent=1)+"\n")
    print(f"{len(shots)} 个机位条目，{len(sizes)} 张 PNG，{len(result.encode()):,} 字节。复制到 E02-F01/index.html 后打开。")
    print(f"{audit['cycles_png']} 张渲染摘要和 {len(audit['camera_pairs'])} 组相机对照通过，{len(stats)} 项参考机位测量。")

