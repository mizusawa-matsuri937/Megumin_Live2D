"""Generate 12 calibrated inspection sheets from a build.py TRI / JSON pair.

Run in stage1e with Python 3, Pillow and a C++17 compiler:
    python3 src/matrix.py work/root/base base
Each file contains six elevations in rows and thirteen azimuths in columns.
The frame values describe a plane through the optical target, in millimetres.
"""
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin


SRC = Path(__file__).resolve().parent
STAGE = SRC.parent
WORK = STAGE / "work" / "matrix"
OUTPUT = STAGE / "proof" / "grid"
WIDTH, HEIGHT = 512, 536
GAP, TITLE, LABEL = 6, 76, 36
YAW = tuple(range(-90, 91, 15))
ELEVATION = (0, 10, 15, 25, 35, -15)
ANGLES = [(y, e) for e in ELEVATION for y in YAW]
MODES = {
    1: ("01_clay", "眼眶灰模", "shell"),
    2: ("02_silhouette", "裸头剪影", "shell"),
    3: ("03_face_flat", "无发五官平涂", "face"),
    4: ("04_hair_flat", "脱帽发型分色", "hair"),
    5: ("05_costume", "戴帽校服", "all"),
    6: ("06_face_toon", "无发五官赛璐璐", "face"),
}
CAMERAS = {0: ("ortho", "正交"), 85: ("85mm", "85 mm 透视")}


def compile_renderer(tmp):
    # Hash both source files. Simultaneous candidates can compile into separate
    # temporary directories and publish the executable atomically.
    files = [SRC / "matrix.cpp", SRC / "preview.cpp"]
    digest = hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()
    binary = WORK / ("matrix-" + digest[:12])
    if not binary.is_file():
        local = tmp / "matrix"
        subprocess.run([os.environ.get("CXX", "c++"), "-O3", "-std=c++17",
                        str(files[0]), "-o", str(local)], check=True)
        local.replace(binary)
    return binary


def mesh_groups(prefix, tmp):
    # build.py writes records and corresponding JSON entries in identical
    # sorted object order. Each record is 3 positions, 3 normals and 5 floats.
    if prefix.suffix in {".tri", ".json"}:
        prefix = prefix.with_suffix("")
    tri = Path(f"{prefix}.tri")
    objects = json.loads(Path(f"{prefix}.json").read_text(encoding="utf-8"))
    if list(objects) != sorted(objects):
        raise ValueError("JSON order does not match build.py object order")
    raw = tri.read_bytes()
    if 23 * 4 * sum(o["tri"] for o in objects.values()) != len(raw):
        raise ValueError("The .json and .tri files do not match")
    if "Face.Head" not in objects:
        raise ValueError("Face.Head is required for the shell and silhouette")
    parts = {o["part"] for o in objects.values()}
    if not {"face", "hair", "hat", "body", "uniform", "coat", "shawl"} <= parts:
        raise ValueError(f"A complete school model is required, found {sorted(parts)}")
    paths = {key: tmp / (key + ".tri") for key in ("shell", "face", "hair")}
    buf = memoryview(raw)
    for group, path in paths.items():
        offset = 0
        with path.open("wb") as stream:
            for name, obj in objects.items():
                end = offset + obj["tri"] * 23 * 4
                shell = name == "Face.Head" or name.startswith(("Face.Ear.", "Face.Antihelix."))
                keep = {"shell": shell, "face": obj["part"] == "face",
                        "hair": obj["part"] in ("face", "hair")}
                if keep[group]:
                    stream.write(buf[offset:end])
                offset = end
    # Pin the complete mesh too, so rebuilding at the same source path later
    # in the batch cannot change the hat sheet or invalidate the recorded hash.
    paths["all"] = tmp / "all.tri"
    paths["all"].write_bytes(raw)
    return paths, hashlib.sha256(raw).hexdigest()


def fonts(version):
    sysfonts = Path("/System/Library/Fonts")
    latin = sysfonts / "Supplemental/Arial Bold.ttf"
    zh = sysfonts / "Supplemental/Arial Unicode.ttf"
    if not zh.is_file():
        zh = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    if not latin.is_file():
        latin = Path("DejaVuSans-Bold.ttf")
    caption = ImageFont.truetype(str(zh), 18)
    room = WIDTH - 30 - caption.getlength("方位 −90°    仰角 −15°    85 mm 透视")
    for size in range(18, 7, -1):
        name = ImageFont.truetype(str(latin if version.isascii() else zh), size)
        if name.getlength(f"00  /  {version}") <= room:
            break
    short = version
    while len(short) > 1 and name.getlength(f"00  /  {short}") > room:
        short = short[:-2] + "…"
    return name, caption, ImageFont.truetype(str(zh), 28), short


def degree(value):
    return (f"{value:+d}" if value else "0").replace("-", "−") + "°"


def sheet(program, paths, digest, version, output, aa, mode, mm):
    filename, label, group = MODES[mode]
    lens, lens_label = CAMERAS[mm]
    cy = -32
    cz, span = (1270, 800) if mode == 5 else (1350, 370)
    frame = (WIDTH, HEIGHT, aa, mode, cy, cz, span, mm)
    cmd = [program, paths[group], *map(str, frame), *(str(v) for a in ANGLES for v in a)]
    width = len(YAW) * (WIDTH + GAP) + GAP
    height = TITLE + len(ELEVATION) * (HEIGHT + LABEL + GAP) + GAP
    canvas = Image.new("RGB", (width, height), "#CFD9DF")
    draw = ImageDraw.Draw(canvas)
    small, text, title, short = fonts(version)
    draw.rectangle((0, 0, width, TITLE - 1), fill="#172C3D")
    draw.text((22, TITLE // 2), f"{mode:02d}    {label}    /    {version}    /    {lens_label}",
              fill="#FAFCFC", font=title, anchor="lm")
    draw.text((width // 2, TITLE // 2),
              "横向为相机方位角，纵向为相机仰角。正仰角从上方俯视，负仰角从下方仰视。",
              fill="#D1E3E8", font=text, anchor="mm")
    spec = f"目标 (0, {cy}, {cz}) mm     竖幅 {span} mm"
    if mm:
        spec += f"     感光面高 24 mm     物距 {mm * span / 24:.2f} mm"
    draw.text((width-22, TITLE // 2), spec, fill="#D1E3E8", font=text, anchor="rm")
    size = WIDTH * HEIGHT * 3
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=size) as proc:
        for i, (yaw, el) in enumerate(ANGLES):
            row, col = divmod(i, len(YAW))
            x = GAP + col * (WIDTH + GAP)
            y = TITLE + GAP + row * (HEIGHT + LABEL + GAP)
            tile = proc.stdout.read(size)
            if len(tile) != size:
                raise RuntimeError(f"Incomplete {filename}/{lens} at {yaw}, {el}")
            canvas.paste(Image.frombytes("RGB", (WIDTH, HEIGHT), tile), (x, y+LABEL))
            draw.rectangle((x, y, x+WIDTH-1, y+LABEL-1), fill="#FBFCFD")
            draw.text((x+10, y+LABEL//2), f"{mode:02d}  /  {short}",
                      fill="#344E61", font=small, anchor="lm")
            draw.text((x+WIDTH-10, y+LABEL//2),
                      f"方位 {degree(yaw)}    仰角 {degree(el)}    {lens_label}",
                      fill="#086765" if yaw == 0 else "#30485C", font=text, anchor="rm")
        if proc.stdout.read(1) or proc.wait() != 0:
            raise RuntimeError(f"Unexpected renderer result for {filename}/{lens}")
    data = dict(version=version, mode=mode, group=group, camera=lens, span_mm=span,
                target_mm=[0, cy, cz], sensor_height_mm=24 if mm else None,
                camera_distance_mm=mm * span / 24 if mm else None, aa=aa,
                tile=[WIDTH, HEIGHT], first_xy=[GAP, TITLE + GAP + LABEL],
                stride=[WIDTH + GAP, HEIGHT + LABEL + GAP],
                yaw_deg=YAW, elevation_deg=ELEVATION, tri_sha256=digest)
    info = PngImagePlugin.PngInfo()
    info.add_text("inspection", json.dumps(data, ensure_ascii=True))
    dest = output / f"{filename}_{lens}.png"
    temp = paths["shell"].parent / dest.name
    canvas.save(temp, pnginfo=info, compress_level=3)
    canvas.close()
    temp.replace(dest)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path, help="build.py output stem, e.g. work/root/base")
    parser.add_argument("version", help="label and directory within proof/grid")
    parser.add_argument("--jobs", type=int, choices=(1, 2, 3), default=2)
    parser.add_argument("--aa", type=int, choices=(1, 2, 3, 4), default=2)
    args = parser.parse_args()
    if (not args.version or Path(args.version).name != args.version
            or args.version in {".", ".."} or not args.version.isprintable()):
        parser.error("The version must be a single printable directory name")
    started = time.monotonic()
    WORK.mkdir(parents=True, exist_ok=True)
    output = OUTPUT / args.version
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=args.version+"-", dir=WORK) as tmp:
        tmp = Path(tmp)
        program = compile_renderer(tmp)
        paths, digest = mesh_groups(args.prefix.resolve(), tmp)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            pending = [pool.submit(sheet, program, paths, digest, args.version, output,
                                   args.aa, mode, mm) for mode in MODES for mm in CAMERAS]
            for task in pending:
                task.result()
    print(f"{args.version}  {len(pending)} sheets × {len(ANGLES)} views  "
          f"{time.monotonic()-started:.1f}s  {output}")


if __name__ == "__main__":
    main()
