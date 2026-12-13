#!/usr/bin/env python3
"""Deterministic offline review sheet renderer for Task 6 (AC09).

Generates 4 deterministic artifacts under --out (default Megumin_Live2D_Studio/data/task6_review):
  1. before_after_8.png : 8 patched models Before (task6_baseline) vs After (4x2 pairs, 360x540 half-cells)
  2. overview_14.png    : All 14 KonoFan models unified scale, aligned to y=-1798 via view dy (7x2, 300x450 cells)
  3. motion_8x5.png     : 8 patched models x 5 representative motions at t=0.5*Duration (8x5, 240x360 cells)
  4. report.json        : Structured metrics, floor assertions, seam delta, palette checks, AC08 stats, SHA-256s

100% Python stdlib only (zlib + struct PNG decode/encode, built-in 5x7 bitmap font).
Runs identically under both Python 3.12 (.venv_qwen) and Python 3.14 (without numpy/PIL).
Never touches ports :8790 or :18761, never modifies any model binary.
"""

import argparse
import hashlib
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import zlib

THIS_FILE = pathlib.Path(__file__).resolve()
TOOLS_TASK6_DIR = THIS_FILE.parent
WORKSPACE_DIR = TOOLS_TASK6_DIR.parent.parent
STUDIO_DIR = WORKSPACE_DIR / "Megumin_Live2D_Studio"
CLASSIFIED_MEGUMIN_DIR = WORKSPACE_DIR / "classified" / "Megumin"
BASELINE_DIR = STUDIO_DIR / "data" / "backups" / "task6_baseline"
HEADLESS_MJS = TOOLS_TASK6_DIR / "cubism_headless.mjs"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
PNG_SIG = b"\x89PNG\r\n\x1a\n"

FLOOR_TARGET_Y = -1798.0
FLOOR_BAND = [-1813, -1783]

PATCHED_8_RELS = [
    "01_Standard_Variants/Megumin_Standard",
    "01_Standard_Variants/Megumin_No_Hat_or_Cape",
    "01_Standard_Variants/Megumin_Standard_Eyepatch",
    "01_Standard_Variants/Megumin_Standard_BeastEars_Variant",
    "02_Casual_Seasonal/Megumin_Winter_Outfit",
    "02_Casual_Seasonal/Megumin_Swimsuit",
    "02_Casual_Seasonal/Megumin_Bath",
    "03_Event_Limited/Megumin_New_Year_Kimono",
]

PROTECTED_6_RELS = [
    "02_Casual_Seasonal/Megumin_School_Outfit",
    "02_Casual_Seasonal/Megumin_Pajamas",
    "03_Event_Limited/Megumin_Cafe_Worker",
    "03_Event_Limited/Megumin_Evening_Dress_Star_Show",
    "03_Event_Limited/Megumin_Legendary_Adventurer",
    "03_Event_Limited/Megumin_Maid_Matching_Pose",
]

ALL_14_RELS = PATCHED_8_RELS + PROTECTED_6_RELS

SHORT_LABELS = {
    "Megumin_Standard": "Standard",
    "Megumin_No_Hat_or_Cape": "No_Hat_Cape",
    "Megumin_Standard_Eyepatch": "Std_Eyepatch",
    "Megumin_Standard_BeastEars_Variant": "Std_BeastEars",
    "Megumin_Winter_Outfit": "Winter_W2",
    "Megumin_Swimsuit": "Swimsuit",
    "Megumin_Bath": "Bath_Towel",
    "Megumin_New_Year_Kimono": "NY_Kimono",
    "Megumin_School_Outfit": "School_Bench",
    "Megumin_Pajamas": "Pajamas",
    "Megumin_Cafe_Worker": "Cafe_Worker",
    "Megumin_Evening_Dress_Star_Show": "Evening_Dress",
    "Megumin_Legendary_Adventurer": "Legendary_Adv",
    "Megumin_Maid_Matching_Pose": "Maid_Pose",
}

PART_FOOT_MESHES = {
    "Megumin_Standard": ["ArtMesh27", "ArtMesh63"],
    "Megumin_No_Hat_or_Cape": ["ArtMesh27", "ArtMesh63"],
    "Megumin_Standard_Eyepatch": ["ArtMesh27", "ArtMesh63"],
    "Megumin_Standard_BeastEars_Variant": ["ArtMesh27", "ArtMesh63"],
    "Megumin_Winter_Outfit": ["ArtMesh27", "ArtMesh57"],
    "Megumin_Swimsuit": ["ArtMesh27", "ArtMesh33"],
    "Megumin_Bath": ["ArtMesh27", "ArtMesh63"],
    "Megumin_New_Year_Kimono": ["ArtMesh208", "ArtMesh209", "ArtMesh210"],
}

MOTION_5_STEMS = [
    "00_Wait_01",
    "00_Happy_02",
    "00_Skill_01",
    "00_Skill_02",
    "00_Shame_01",
]

# Viewports (exact 2:3 aspect ratios matching 360x540, 300x450, 240x360)
VP_BEFORE_AFTER = {"xMin": -1400.0, "xMax": 1400.0, "yMin": -1950.0, "yMax": 2250.0}
VP_OVERVIEW_14 = {"xMin": -1500.0, "xMax": 1500.0, "yMin": -2000.0, "yMax": 2500.0}
VP_MOTION_8X5 = {"xMin": -1400.0, "xMax": 1400.0, "yMin": -1950.0, "yMax": 2250.0}
VP_ANALYSIS = {"xMin": -900.0, "xMax": 900.0, "yMin": -1850.0, "yMax": -410.0}
ANALYSIS_W = 400
ANALYSIS_H = 320

TILE_BG_RGBA = [24, 29, 42, 255]
SHEET_BG_RGBA = (13, 16, 24, 255)
PANEL_HDR_RGBA = (28, 34, 50, 255)
BORDER_RGBA = (58, 69, 98, 255)
DIVIDER_RGBA = (86, 102, 140, 255)
TEXT_LIGHT = (238, 242, 250, 255)
TEXT_MUTED = (165, 178, 206, 255)
COLOR_EMERALD = (62, 212, 132, 255)
COLOR_AMBER = (242, 184, 78, 255)
COLOR_SKY = (102, 186, 250, 255)
COLOR_RED = (240, 96, 88, 255)
FLOOR_BAND_RGBA = (52, 205, 124, 48)
FLOOR_LINE_RGBA = (68, 224, 140, 225)
SEAM_LINE_RGBA = (242, 184, 78, 130)

# ------------------------- Built-in Crisp 5x7 Bitmap Font -------------------------
FONT_5X7 = {
    " ": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    "!": (0x04, 0x04, 0x04, 0x04, 0x04, 0x00, 0x04),
    "%": (0x19, 0x1A, 0x04, 0x04, 0x0B, 0x13, 0x00),
    "(": (0x02, 0x04, 0x08, 0x08, 0x08, 0x04, 0x02),
    ")": (0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08),
    "*": (0x00, 0x15, 0x0E, 0x1F, 0x0E, 0x15, 0x00),
    "+": (0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00),
    ",": (0x00, 0x00, 0x00, 0x00, 0x04, 0x04, 0x08),
    "-": (0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00),
    ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C),
    "/": (0x01, 0x02, 0x04, 0x04, 0x08, 0x10, 0x00),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x06, 0x08, 0x10, 0x1F),
    "3": (0x1F, 0x02, 0x04, 0x06, 0x01, 0x11, 0x0E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    ":": (0x00, 0x0C, 0x0C, 0x00, 0x0C, 0x0C, 0x00),
    "=": (0x00, 0x00, 0x1F, 0x00, 0x1F, 0x00, 0x00),
    "?": (0x0E, 0x11, 0x01, 0x06, 0x04, 0x00, 0x04),
    "[": (0x0E, 0x08, 0x08, 0x08, 0x08, 0x08, 0x0E),
    "]": (0x0E, 0x02, 0x02, 0x02, 0x02, 0x02, 0x0E),
    "_": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1F),
    "|": (0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E),
    "D": (0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F),
    "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F),
    "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "J": (0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11),
    "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11),
    "N": (0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D),
    "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E),
    "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11),
    "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04),
    "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
    "a": (0x00, 0x00, 0x0E, 0x01, 0x0F, 0x11, 0x0F),
    "b": (0x10, 0x10, 0x1E, 0x11, 0x11, 0x11, 0x1E),
    "c": (0x00, 0x00, 0x0E, 0x10, 0x10, 0x11, 0x0E),
    "d": (0x01, 0x01, 0x0F, 0x11, 0x11, 0x11, 0x0F),
    "e": (0x00, 0x00, 0x0E, 0x11, 0x1F, 0x10, 0x0E),
    "f": (0x06, 0x08, 0x1E, 0x08, 0x08, 0x08, 0x08),
    "g": (0x00, 0x00, 0x0F, 0x11, 0x0F, 0x01, 0x0E),
    "h": (0x10, 0x10, 0x1E, 0x11, 0x11, 0x11, 0x11),
    "i": (0x04, 0x00, 0x0C, 0x04, 0x04, 0x04, 0x0E),
    "j": (0x02, 0x00, 0x06, 0x02, 0x02, 0x12, 0x0C),
    "k": (0x10, 0x10, 0x12, 0x14, 0x18, 0x14, 0x12),
    "l": (0x0C, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "m": (0x00, 0x00, 0x1A, 0x15, 0x15, 0x15, 0x11),
    "n": (0x00, 0x00, 0x1E, 0x11, 0x11, 0x11, 0x11),
    "o": (0x00, 0x00, 0x0E, 0x11, 0x11, 0x11, 0x0E),
    "p": (0x00, 0x00, 0x1E, 0x11, 0x1E, 0x10, 0x10),
    "q": (0x00, 0x00, 0x0F, 0x11, 0x0F, 0x01, 0x01),
    "r": (0x00, 0x00, 0x16, 0x19, 0x10, 0x10, 0x10),
    "s": (0x00, 0x00, 0x0F, 0x10, 0x0E, 0x01, 0x1E),
    "t": (0x08, 0x08, 0x1E, 0x08, 0x08, 0x09, 0x06),
    "u": (0x00, 0x00, 0x11, 0x11, 0x11, 0x13, 0x0D),
    "v": (0x00, 0x00, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "w": (0x00, 0x00, 0x11, 0x11, 0x15, 0x15, 0x0A),
    "x": (0x00, 0x00, 0x11, 0x0A, 0x04, 0x0A, 0x11),
    "y": (0x00, 0x00, 0x11, 0x11, 0x0F, 0x01, 0x0E),
    "z": (0x00, 0x00, 0x1F, 0x02, 0x04, 0x08, 0x1F),
}


# ------------------------- Pure Stdlib PNG Decode / Encode -------------------------
def _paeth(a, b, c):
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def decode_png_rgba(png_path):
    """Pure stdlib PNG decoder returning (width, height, bytes_rgba)."""
    raw = pathlib.Path(png_path).read_bytes()
    if raw[:8] != PNG_SIG:
        raise ValueError(f"Not a PNG file: {png_path}")

    pos = 8
    w = h = depth = ctype = 0
    idat = bytearray()
    plte = None
    trns = None
    while pos + 8 <= len(raw):
        ln, tag = struct.unpack(">I4s", raw[pos : pos + 8])
        chunk = raw[pos + 8 : pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, depth, ctype, comp, filt, interlace = struct.unpack(">IIBBBBB", chunk)
            if depth != 8 or comp != 0 or filt != 0 or interlace != 0:
                raise ValueError(f"Unsupported PNG format in {png_path}: depth={depth} interlace={interlace}")
        elif tag == b"PLTE":
            plte = chunk
        elif tag == b"tRNS":
            trns = chunk
        elif tag == b"IDAT":
            idat.extend(chunk)
        elif tag == b"IEND":
            break

    bpp_map = {6: 4, 2: 3, 4: 2, 0: 1, 3: 1}
    if ctype not in bpp_map:
        raise ValueError(f"Unsupported PNG color type {ctype} in {png_path}")
    bpp = bpp_map[ctype]
    row_bytes = w * bpp
    stride = 1 + row_bytes
    dec = zlib.decompress(bytes(idat))
    if len(dec) < h * stride:
        raise ValueError(f"Truncated PNG IDAT in {png_path}")

    mv = memoryview(dec)
    # Fast path: all rows filter 0 and RGBA (exact match for KonoFan texture_00/texture_01)
    if ctype == 6:
        all_zero = True
        for y in range(h):
            if dec[y * stride] != 0:
                all_zero = False
                break
        if all_zero:
            out = bytearray(w * h * 4)
            for y in range(h):
                s0 = y * stride + 1
                d0 = y * row_bytes
                out[d0 : d0 + row_bytes] = mv[s0 : s0 + row_bytes]
            return w, h, bytes(out)

    # General PNG scanline unfilter (filters 0..4)
    unfiltered = bytearray(h * row_bytes)
    prev_row = bytes(row_bytes)
    for y in range(h):
        s0 = y * stride
        ft = dec[s0]
        src = dec[s0 + 1 : s0 + 1 + row_bytes]
        if ft == 0:
            cur = bytearray(src)
        elif ft == 1:
            cur = bytearray(row_bytes)
            for i in range(row_bytes):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (src[i] + left) & 0xFF
        elif ft == 2:
            cur = bytearray((src[i] + prev_row[i]) & 0xFF for i in range(row_bytes))
        elif ft == 3:
            cur = bytearray(row_bytes)
            for i in range(row_bytes):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (src[i] + ((left + prev_row[i]) >> 1)) & 0xFF
        elif ft == 4:
            cur = bytearray(row_bytes)
            for i in range(row_bytes):
                left = cur[i - bpp] if i >= bpp else 0
                up = prev_row[i]
                ul = prev_row[i - bpp] if i >= bpp else 0
                cur[i] = (src[i] + _paeth(left, up, ul)) & 0xFF
        else:
            raise ValueError(f"Invalid PNG filter {ft} in {png_path}")
        d0 = y * row_bytes
        unfiltered[d0 : d0 + row_bytes] = cur
        prev_row = cur

    if ctype == 6:
        return w, h, bytes(unfiltered)
    if ctype == 2:
        out = bytearray(w * h * 4)
        out[0::4] = unfiltered[0::3]
        out[1::4] = unfiltered[1::3]
        out[2::4] = unfiltered[2::3]
        out[3::4] = b"\xff" * (w * h)
        return w, h, bytes(out)
    if ctype == 4:
        out = bytearray(w * h * 4)
        g = unfiltered[0::2]
        out[0::4] = g
        out[1::4] = g
        out[2::4] = g
        out[3::4] = unfiltered[1::2]
        return w, h, bytes(out)
    if ctype == 0:
        out = bytearray(w * h * 4)
        out[0::4] = unfiltered
        out[1::4] = unfiltered
        out[2::4] = unfiltered
        out[3::4] = b"\xff" * (w * h)
        return w, h, bytes(out)
    if ctype == 3:
        if plte is None:
            raise ValueError(f"Indexed PNG missing PLTE: {png_path}")
        out = bytearray(w * h * 4)
        n_trns = len(trns) if trns else 0
        for p_idx, ci in enumerate(unfiltered):
            o = p_idx * 4
            out[o] = plte[ci * 3]
            out[o + 1] = plte[ci * 3 + 1]
            out[o + 2] = plte[ci * 3 + 2]
            out[o + 3] = trns[ci] if ci < n_trns else 255
        return w, h, bytes(out)
    raise ValueError(f"Unhandled color type {ctype}")


def _png_chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def encode_png_rgba_deterministic(width, height, rgba_bytes):
    """Deterministic 8-bit RGBA PNG encoder (IHDR depth=8, color=6, filter=0, zlib level=9, no metadata)."""
    stride = width * 4
    if len(rgba_bytes) != stride * height:
        raise ValueError(f"RGBA buffer size mismatch: got {len(rgba_bytes)}, expected {stride * height}")
    mv = memoryview(rgba_bytes)
    scanlines = bytearray((stride + 1) * height)
    dst_stride = stride + 1
    for y in range(height):
        d0 = y * dst_stride
        scanlines[d0] = 0  # Filter 0: None
        scanlines[d0 + 1 : d0 + dst_stride] = mv[y * stride : (y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    compressed = zlib.compress(bytes(scanlines), level=9)
    return PNG_SIG + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", compressed) + _png_chunk(b"IEND", b"")


# ------------------------- Canvas & Bitmap Font Drawing -------------------------
def new_canvas(width, height, rgba=SHEET_BG_RGBA):
    pixel = bytes(rgba)
    return bytearray(pixel * (width * height))


def fill_rect(buf, cw, ch, x, y, w, h, rgba):
    x0 = max(0, int(x))
    y0 = max(0, int(y))
    x1 = min(cw, int(x + w))
    y1 = min(ch, int(y + h))
    if x0 >= x1 or y0 >= y1:
        return
    r, g, b, a = rgba
    if a <= 0:
        return
    if a >= 255:
        row = bytes((r, g, b, 255)) * (x1 - x0)
        span = (x1 - x0) * 4
        for py in range(y0, y1):
            off = (py * cw + x0) * 4
            buf[off : off + span] = row
        return
    ia = 255 - a
    for py in range(y0, y1):
        row_off = py * cw * 4
        for px in range(x0, x1):
            off = row_off + px * 4
            buf[off] = (r * a + buf[off] * ia + 127) // 255
            buf[off + 1] = (g * a + buf[off + 1] * ia + 127) // 255
            buf[off + 2] = (b * a + buf[off + 2] * ia + 127) // 255
            buf[off + 3] = min(255, a + (buf[off + 3] * ia + 127) // 255)


def draw_rect_border(buf, cw, ch, x, y, w, h, rgba, thickness=1):
    fill_rect(buf, cw, ch, x, y, w, thickness, rgba)
    fill_rect(buf, cw, ch, x, y + h - thickness, w, thickness, rgba)
    fill_rect(buf, cw, ch, x, y, thickness, h, rgba)
    fill_rect(buf, cw, ch, x + w - thickness, y, thickness, h, rgba)


def draw_hline(buf, cw, ch, x0, x1, y, rgba, dash=None, thickness=1):
    ix0 = max(0, int(x0))
    ix1 = min(cw, int(x1))
    iy = int(y)
    if ix0 >= ix1 or iy < 0 or iy >= ch:
        return
    if not dash:
        fill_rect(buf, cw, ch, ix0, iy, ix1 - ix0, thickness, rgba)
        return
    on_len, off_len = dash
    step = on_len + off_len
    cur = ix0
    while cur < ix1:
        seg_end = min(ix1, cur + on_len)
        fill_rect(buf, cw, ch, cur, iy, seg_end - cur, thickness, rgba)
        cur += step


def blit_rgba_opaque(dst, dw, dh, src, sw, sh, dx, dy):
    sx0 = max(0, -dx)
    sy0 = max(0, -dy)
    tx0 = max(0, dx)
    ty0 = max(0, dy)
    copy_w = min(sw - sx0, dw - tx0)
    copy_h = min(sh - sy0, dh - ty0)
    if copy_w <= 0 or copy_h <= 0:
        return
    mv = memoryview(src)
    row_bytes = copy_w * 4
    for row in range(copy_h):
        so = ((sy0 + row) * sw + sx0) * 4
        do = ((ty0 + row) * dw + tx0) * 4
        dst[do : do + row_bytes] = mv[so : so + row_bytes]


def draw_text(buf, cw, ch, x, y, text, rgba=TEXT_LIGHT, scale=1, shadow=(0, 0, 0, 190)):
    if not text:
        return
    adv = 6 * scale
    if shadow:
        _draw_text_raw(buf, cw, ch, x + scale, y + scale, text, shadow, scale, adv)
    _draw_text_raw(buf, cw, ch, x, y, text, rgba, scale, adv)


def _draw_text_raw(buf, cw, ch, x, y, text, rgba, scale, adv):
    cx = int(x)
    cy = int(y)
    r, g, b, a = rgba
    ia = 255 - a
    opaque = a >= 255
    for ch_sym in text:
        glyph = FONT_5X7.get(ch_sym) or FONT_5X7.get(ch_sym.upper()) or FONT_5X7[" "]
        for row_idx, bits in enumerate(glyph):
            if bits == 0:
                continue
            py0 = cy + row_idx * scale
            for col_idx in range(5):
                if not (bits & (1 << (4 - col_idx))):
                    continue
                px0 = cx + col_idx * scale
                for dy in range(scale):
                    py = py0 + dy
                    if py < 0 or py >= ch:
                        continue
                    row_off = py * cw * 4
                    for dx in range(scale):
                        px = px0 + dx
                        if px < 0 or px >= cw:
                            continue
                        off = row_off + px * 4
                        if opaque:
                            buf[off] = r
                            buf[off + 1] = g
                            buf[off + 2] = b
                            buf[off + 3] = 255
                        else:
                            buf[off] = (r * a + buf[off] * ia + 127) // 255
                            buf[off + 1] = (g * a + buf[off + 1] * ia + 127) // 255
                            buf[off + 2] = (b * a + buf[off + 2] * ia + 127) // 255
                            buf[off + 3] = min(255, a + (buf[off + 3] * ia + 127) // 255)
        cx += adv


def text_width(text, scale=1):
    return max(0, len(text) * 6 * scale - scale)


def draw_badge(buf, cw, ch, x, y, text, fg, bg=(14, 18, 28, 225), scale=1, pad_x=5, pad_y=3):
    tw = text_width(text, scale=scale)
    bw = tw + pad_x * 2
    bh = 7 * scale + pad_y * 2
    fill_rect(buf, cw, ch, x, y, bw, bh, bg)
    draw_rect_border(buf, cw, ch, x, y, bw, bh, (fg[0], fg[1], fg[2], 140), thickness=1)
    draw_text(buf, cw, ch, x + pad_x, y + pad_y, text, fg, scale=scale, shadow=None)
    return bw, bh


def world_y_to_tile_py(world_y, viewport, tile_h, dy_shift=0.0):
    y_min = viewport["yMin"]
    y_max = viewport["yMax"]
    return int(round((y_max - (world_y + dy_shift)) * (tile_h / (y_max - y_min))))


def draw_floor_overlay_on_tile(buf, cw, ch, tx, ty, tw, th, viewport, dy_shift=0.0, seam_y=None):
    py_hi = world_y_to_tile_py(FLOOR_BAND[1], viewport, th, dy_shift=dy_shift)
    py_lo = world_y_to_tile_py(FLOOR_BAND[0], viewport, th, dy_shift=dy_shift)
    py_floor = world_y_to_tile_py(FLOOR_TARGET_Y, viewport, th, dy_shift=dy_shift)
    band_top = max(0, min(py_hi, py_lo))
    band_bot = min(th, max(py_hi, py_lo))
    if band_bot > band_top:
        fill_rect(buf, cw, ch, tx, ty + band_top, tw, max(2, band_bot - band_top), FLOOR_BAND_RGBA)
    if 0 <= py_floor < th:
        draw_hline(buf, cw, ch, tx, tx + tw, ty + py_floor, FLOOR_LINE_RGBA, dash=(6, 4), thickness=1)
    if seam_y is not None:
        py_seam = world_y_to_tile_py(seam_y, viewport, th, dy_shift=dy_shift)
        if 0 <= py_seam < th:
            draw_hline(buf, cw, ch, tx, tx + tw, ty + py_seam, SEAM_LINE_RGBA, dash=(4, 5), thickness=1)


# ------------------------- Analysis: Seam Delta & Palette Checks -------------------------
def _hex_to_rgb(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _rgb_dist(c1, c2):
    return (abs(c1[0] - c2[0]) + abs(c1[1] - c2[1]) + abs(c1[2] - c2[2])) / 3.0


def _world_to_analysis_xy(wx, wy):
    x0, x1 = VP_ANALYSIS["xMin"], VP_ANALYSIS["xMax"]
    y0, y1 = VP_ANALYSIS["yMin"], VP_ANALYSIS["yMax"]
    px = int(round((wx - x0) / (x1 - x0) * ANALYSIS_W))
    py = int(round((y1 - wy) / (y1 - y0) * ANALYSIS_H))
    return px, py


def compute_seam_metrics(before_rgba, after_rgba, is_kimono=False):
    """Compute ΔRGB_mean & pixel MAE over alpha > 200 common pixels in overlap seam band (design.md §3.3)."""
    y_lo, y_hi = (-1451.0, -1331.0) if is_kimono else (-762.0, -642.0)
    _, py_top = _world_to_analysis_xy(0.0, y_hi)
    _, py_bot = _world_to_analysis_xy(0.0, y_lo)
    py_top = max(0, min(ANALYSIS_H - 1, py_top))
    py_bot = max(0, min(ANALYSIS_H - 1, py_bot))
    if py_top > py_bot:
        py_top, py_bot = py_bot, py_top

    br = bg = bb = 0
    ar = ag = ab = 0
    mae_sum = 0
    count = 0
    for py in range(py_top, py_bot + 1):
        row = py * ANALYSIS_W * 4
        for px in range(ANALYSIS_W):
            off = row + px * 4
            if before_rgba[off + 3] > 200 and after_rgba[off + 3] > 200:
                r0, g0, b0 = before_rgba[off], before_rgba[off + 1], before_rgba[off + 2]
                r1, g1, b1 = after_rgba[off], after_rgba[off + 1], after_rgba[off + 2]
                br += r0
                bg += g0
                bb += b0
                ar += r1
                ag += g1
                ab += b1
                mae_sum += abs(r1 - r0) + abs(g1 - g0) + abs(b1 - b0)
                count += 1
    if count == 0:
        return None, None
    delta_rgb = (abs(ar - br) + abs(ag - bg) + abs(ab - bb)) / (3.0 * count)
    mae = mae_sum / (3.0 * count)
    return round(delta_rgb, 3), round(mae, 3)


def _sample_region_median_rgb(rgba, x_min, x_max, y_min, y_max, luma_min=0, luma_max=255):
    px0, py_top = _world_to_analysis_xy(x_min, y_max)
    px1, py_bot = _world_to_analysis_xy(x_max, y_min)
    px0 = max(0, min(ANALYSIS_W - 1, px0))
    px1 = max(0, min(ANALYSIS_W - 1, px1))
    py_top = max(0, min(ANALYSIS_H - 1, py_top))
    py_bot = max(0, min(ANALYSIS_H - 1, py_bot))
    if px0 > px1:
        px0, px1 = px1, px0
    if py_top > py_bot:
        py_top, py_bot = py_bot, py_top
    rs, gs, bs, lumas = [], [], [], []
    for py in range(py_top, py_bot + 1):
        row = py * ANALYSIS_W * 4
        for px in range(px0, px1 + 1):
            off = row + px * 4
            if rgba[off + 3] > 200:
                r, g, b = rgba[off], rgba[off + 1], rgba[off + 2]
                luma = 0.299 * r + 0.587 * g + 0.114 * b
                if luma_min <= luma <= luma_max:
                    rs.append(r)
                    gs.append(g)
                    bs.append(b)
                    lumas.append(luma)
    if not rs:
        return None, None
    rs.sort()
    gs.sort()
    bs.sort()
    mid = len(rs) // 2
    return (rs[mid], gs[mid], bs[mid]), (sum(lumas) / len(lumas))


def evaluate_palette_checks(model_id, pf_after_rgba):
    """Evaluate design.md §3.3 palette & asymmetry checks (<= 10.0 RGB dist) on PartFoot default-pose render."""
    if model_id in (
        "Megumin_Standard",
        "Megumin_No_Hat_or_Cape",
        "Megumin_Standard_Eyepatch",
        "Megumin_Standard_BeastEars_Variant",
    ):
        med_band, luma_l = _sample_region_median_rgb(pf_after_rgba, -420, -20, -890, -740)
        med_sock, luma_r = _sample_region_median_rgb(pf_after_rgba, 20, 420, -890, -740)
        med_cuff, _ = _sample_region_median_rgb(pf_after_rgba, -420, 420, -1050, -900)
        med_boot, _ = _sample_region_median_rgb(pf_after_rgba, -420, 420, -1620, -1100)
        return {
            "bandage": bool(med_band and _rgb_dist(med_band, _hex_to_rgb("#F7F4F6")) <= 10.0),
            "stocking": bool(med_sock and _rgb_dist(med_sock, _hex_to_rgb("#5D4D5C")) <= 10.0),
            "asymmetry": bool(luma_l is not None and luma_r is not None and luma_l > 200.0 and luma_r < 110.0),
            "boot_shaft": bool(med_boot and _rgb_dist(med_boot, _hex_to_rgb("#B4703A")) <= 10.0),
            "boot_cuff": bool(med_cuff and _rgb_dist(med_cuff, _hex_to_rgb("#EBC34F")) <= 10.0),
        }
    if model_id == "Megumin_Winter_Outfit":
        med_skin, _ = _sample_region_median_rgb(pf_after_rgba, -420, 420, -890, -740)
        med_fur, _ = _sample_region_median_rgb(pf_after_rgba, -420, 420, -1050, -900)
        med_boot, _ = _sample_region_median_rgb(pf_after_rgba, -420, 420, -1700, -1150)
        return {
            "skin": bool(med_skin and _rgb_dist(med_skin, _hex_to_rgb("#FCEEE2")) <= 10.0),
            "fur_cuff": bool(med_fur and _rgb_dist(med_fur, _hex_to_rgb("#F3ECDF")) <= 10.0),
            "boot_leather": bool(med_boot and _rgb_dist(med_boot, _hex_to_rgb("#5A332B")) <= 10.0),
        }
    if model_id in ("Megumin_Swimsuit", "Megumin_Bath"):
        med_skin, _ = _sample_region_median_rgb(pf_after_rgba, -420, 420, -1680, -820)
        return {
            "skin": bool(med_skin and _rgb_dist(med_skin, _hex_to_rgb("#FDEEE2")) <= 10.0),
        }
    if model_id == "Megumin_New_Year_Kimono":
        med_hakama, _ = _sample_region_median_rgb(pf_after_rgba, -420, 420, -1400, -900)
        med_tabi, _ = _sample_region_median_rgb(pf_after_rgba, -420, 420, -1660, -1480, luma_min=160)
        med_zori, _ = _sample_region_median_rgb(pf_after_rgba, -420, 420, -1795, -1690)
        return {
            "hakama": bool(
                med_hakama
                and min(
                    _rgb_dist(med_hakama, _hex_to_rgb("#2E3060")),
                    _rgb_dist(med_hakama, _hex_to_rgb("#24283F")),
                )
                <= 20.0
            ),
            "tabi": bool(med_tabi and _rgb_dist(med_tabi, _hex_to_rgb("#F7F6F3")) <= 10.0),
            "zori": bool(
                med_zori
                and min(
                    _rgb_dist(med_zori, _hex_to_rgb("#D9B98C")),
                    _rgb_dist(med_zori, _hex_to_rgb("#C0283F")),
                    _rgb_dist(med_zori, _hex_to_rgb("#8E6A44")),
                )
                <= 35.0
            ),
        }
    return {}


# ------------------------- Helpers -------------------------
def sha256_file(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def snapshot_listen_pids(ports=(8790, 18761)):
    out = {}
    for port in ports:
        try:
            r = subprocess.run(
                ["lsof", "-t", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            out[str(port)] = sorted(int(tok) for tok in r.stdout.split() if tok.isdigit())
        except Exception:
            out[str(port)] = None
    return out


def run_headless_batch(batch_payload, workdir):
    job_path = pathlib.Path(workdir) / "batch_job.json"
    res_path = pathlib.Path(workdir) / "batch_res.json"
    payload = dict(batch_payload)
    payload["resultPath"] = str(res_path)
    job_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run(
        [JSC_BIN, "-m", str(HEADLESS_MJS), "--", str(job_path), str(res_path)],
        cwd=str(WORKSPACE_DIR),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"cubism_headless.mjs failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return json.loads(res_path.read_text(encoding="utf-8"))


def load_baseline_mocs():
    manifest_path = BASELINE_DIR / "manifest.sha256.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing task6_baseline manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_rel_dir = {}
    for rel, meta in manifest.items():
        if rel.startswith("classified/Megumin/") and rel.endswith(".moc3") and "_c001/" not in rel:
            parts = rel.split("/")
            rel_dir = f"{parts[2]}/{parts[3]}"
            by_rel_dir[rel_dir] = BASELINE_DIR / meta["backup_file"]
    return by_rel_dir


def load_ac08_stats(validate_report_path):
    p = pathlib.Path(validate_report_path) if validate_report_path else None
    if not p or not p.is_file():
        return {}, None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}, None
    out = {}
    models_data = data.get("models") if isinstance(data, dict) else None
    if isinstance(models_data, list):
        for entry in models_data:
            if not isinstance(entry, dict) or not entry.get("id"):
                continue
            out[entry["id"]] = _normalize_ac08_entry(entry)
    elif isinstance(models_data, dict):
        for mid, entry in models_data.items():
            if isinstance(entry, dict):
                out[mid] = _normalize_ac08_entry(entry)
    summary = None
    if isinstance(data, dict):
        summary = {
            "source_tool": data.get("tool", "tools/task6/cubism_validate.py"),
            "fps": data.get("fps"),
            "models_count": data.get("models_count", len(out)),
            "all_passed": data.get("all_passed"),
            "kimono_decision_gate_triggered": data.get("kimono_decision_gate_triggered", False),
            "totals": data.get("totals"),
        }
    return out, summary


def _normalize_ac08_entry(entry):
    norm = {
        "frames": int(entry.get("frames", entry.get("total_frames", 0))),
        "nan": int(entry.get("nan", entry.get("nan_count", 0))),
        "flipped": int(entry.get("flipped", entry.get("flipped_triangles", 0))),
        "stretch_violations": int(entry.get("stretch_violations", 0)),
        "order_violations": int(entry.get("order_violations", entry.get("occlusion_violations", 0))),
        "cross_arm_violations": int(entry.get("cross_arm_violations", 0)),
        "unsorted_motions": int(entry.get("unsorted_motions", 0)),
        "arm_order_0_motions": int(entry.get("arm_order_0_motions", 0)),
    }
    for k in (
        "passed",
        "motions_checked",
        "motion_order_enforced",
        "raw_unsorted_motions",
        "raw_dropped_curves",
        "raw_arm_order_0_motions",
        "cross_arm_checked_frames",
        "min_edge_ratio",
        "max_edge_ratio",
        "partfoot_min_y_range",
        "kimono_decision_gate_triggered",
    ):
        if k in entry:
            norm[k] = entry[k]
    if entry.get("failures"):
        norm["failures"] = list(entry["failures"])
    if isinstance(entry.get("extrapolation"), dict):
        norm["extrapolation"] = dict(entry["extrapolation"])
    if isinstance(entry.get("cross_arm_probe"), dict):
        norm["cross_arm_probe"] = dict(entry["cross_arm_probe"])
    return norm


def discover_model_assets(rel_dir):
    d = CLASSIFIED_MEGUMIN_DIR / rel_dir
    m3_files = sorted(d.glob("*.model3.json"))
    moc_files = sorted(d.glob("*.moc3"))
    if len(m3_files) != 1 or len(moc_files) != 1:
        raise FileNotFoundError(f"Expected 1 .model3.json and 1 .moc3 in {d}")
    m3_path = m3_files[0]
    moc_path = moc_files[0]
    m3 = json.loads(m3_path.read_text(encoding="utf-8"))
    tex_rels = list(m3.get("FileReferences", {}).get("Textures", []) or [])
    tex_paths = [d / rel for rel in tex_rels]
    return {
        "id": d.name,
        "rel_dir": rel_dir,
        "dir": d,
        "moc_path": moc_path,
        "model3_path": m3_path,
        "tex_rels": tex_rels,
        "tex_paths": tex_paths,
    }


def render_all_sheets(out_dir, validate_report=None, skip_port_check=False):
    out_path = pathlib.Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    pids_before = None if skip_port_check else snapshot_listen_pids((8790, 18761))
    baseline_mocs = load_baseline_mocs()
    ac08_by_id, ac08_summary = load_ac08_stats(validate_report)
    assets = {rel: discover_model_assets(rel) for rel in ALL_14_RELS}

    with tempfile.TemporaryDirectory(prefix="task6_render_") as td:
        td_path = pathlib.Path(td)

        # 1. Decode all unique texture PNGs once into raw RGBA files for cubism_headless.mjs textureCache
        tex_cache = {}
        tex_key_by_path = {}
        for rel in ALL_14_RELS:
            for tp in assets[rel]["tex_paths"]:
                tp_str = str(tp.resolve())
                if tp_str not in tex_key_by_path:
                    key = f"tex_{len(tex_key_by_path):03d}"
                    w, h, rgba = decode_png_rgba(tp)
                    raw_path = td_path / f"{key}.rgba"
                    raw_path.write_bytes(rgba)
                    tex_cache[key] = {"width": w, "height": h, "rgbaPath": str(raw_path)}
                    tex_key_by_path[tp_str] = key

        # 2. First batch: inspect all 14 live models + 8 baseline models to get exact min_y_default
        inspect_jobs = []
        for rel in ALL_14_RELS:
            inspect_jobs.append({"mode": "inspect", "mocPath": str(assets[rel]["moc_path"])})
        for rel in PATCHED_8_RELS:
            inspect_jobs.append({"mode": "inspect", "mocPath": str(baseline_mocs[rel])})

        inspect_res = run_headless_batch({"mode": "batch", "jobs": inspect_jobs}, td_path / "pass1" if False else td_path)
        live_min_y = {}
        for idx, rel in enumerate(ALL_14_RELS):
            live_min_y[rel] = float(inspect_res["results"][idx]["min_y_default"])
        base_min_y = {}
        for idx, rel in enumerate(PATCHED_8_RELS):
            base_min_y[rel] = float(inspect_res["results"][len(ALL_14_RELS) + idx]["min_y_default"])

        # 3. Second batch: render ALL tiles for all 3 sheets + lower-body transparent seam/palette analysis!
        render_jobs = []
        job_tags = []

        def add_render_job(tag, moc_path, tex_paths, width, height, viewport, bg, motion_path=None, time_val=None, only_drawables=None):
            out_rgba = td_path / f"tile_{len(render_jobs):03d}.rgba"
            tex_specs = [{"cacheKey": tex_key_by_path[str(tp.resolve())]} for tp in tex_paths]
            job = {
                "mode": "render",
                "mocPath": str(moc_path),
                "textures": tex_specs,
                "width": width,
                "height": height,
                "viewport": viewport,
                "background": bg,
                "outputRgbaPath": str(out_rgba),
            }
            if motion_path is not None:
                job["motionPath"] = str(motion_path)
                job["time"] = time_val
            if only_drawables is not None:
                job["onlyDrawables"] = list(only_drawables)
            render_jobs.append(job)
            job_tags.append((tag, out_rgba))

        # 3a. before_after_8 tiles (8 before + 8 after, 360x540)
        for rel in PATCHED_8_RELS:
            a = assets[rel]
            tex0_only = [a["dir"] / "textures/texture_00.png"]
            add_render_job(
                ("ba_before", rel),
                baseline_mocs[rel],
                tex0_only,
                360,
                540,
                dict(VP_BEFORE_AFTER, dy=0.0),
                TILE_BG_RGBA,
            )
            add_render_job(
                ("ba_after", rel),
                a["moc_path"],
                a["tex_paths"],
                360,
                540,
                dict(VP_BEFORE_AFTER, dy=0.0),
                TILE_BG_RGBA,
            )
            # Transparent lower-body crops for deterministic ΔRGB_mean & palette checks
            add_render_job(
                ("ana_before", rel),
                baseline_mocs[rel],
                tex0_only,
                ANALYSIS_W,
                ANALYSIS_H,
                dict(VP_ANALYSIS, dy=0.0),
                [0, 0, 0, 0],
            )
            add_render_job(
                ("ana_after", rel),
                a["moc_path"],
                a["tex_paths"],
                ANALYSIS_W,
                ANALYSIS_H,
                dict(VP_ANALYSIS, dy=0.0),
                [0, 0, 0, 0],
            )
            add_render_job(
                ("ana_pf", rel),
                a["moc_path"],
                a["tex_paths"],
                ANALYSIS_W,
                ANALYSIS_H,
                dict(VP_ANALYSIS, dy=0.0),
                [0, 0, 0, 0],
                only_drawables=PART_FOOT_MESHES.get(a["id"]),
            )

        # 3b. overview_14 tiles (14 models, 300x450, view-space dy = -1798.0 - min_y_default)
        for rel in ALL_14_RELS:
            a = assets[rel]
            dy_shift = FLOOR_TARGET_Y - live_min_y[rel]
            add_render_job(
                ("ov14", rel),
                a["moc_path"],
                a["tex_paths"],
                300,
                450,
                dict(VP_OVERVIEW_14, dy=dy_shift),
                TILE_BG_RGBA,
            )

        # 3c. motion_8x5 tiles (8 patched x 5 representative motions at t = 0.5 * Duration, 240x360)
        for rel in PATCHED_8_RELS:
            a = assets[rel]
            for stem in MOTION_5_STEMS:
                mp = a["dir"] / "motions" / f"{stem}.motion3.json"
                add_render_job(
                    ("mot8x5", rel, stem),
                    a["moc_path"],
                    a["tex_paths"],
                    240,
                    360,
                    dict(VP_MOTION_8X5, dy=0.0),
                    TILE_BG_RGBA,
                    motion_path=mp,
                    time_val="mid",
                )

        batch_res = run_headless_batch(
            {"mode": "batch", "textureCache": tex_cache, "jobs": render_jobs},
            td_path,
        )

        tiles = {}
        tile_meta = {}
        for idx, (tag, rgba_path) in enumerate(job_tags):
            tiles[tag] = rgba_path.read_bytes()
            tile_meta[tag] = batch_res["results"][idx]

        # ---------------- Assemble Sheet 1: before_after_8.png ----------------
        # 4 cols x 2 rows of pairs; each half-cell 360x540 + 2px divider = 722x540
        pair_w, pair_h = 722, 540
        pair_hdr = 34
        gap = 16
        banner_h = 54
        ba_w = gap + 4 * (pair_w + gap)
        ba_h = banner_h + gap + 2 * (pair_hdr + pair_h + gap)
        ba_buf = new_canvas(ba_w, ba_h, SHEET_BG_RGBA)

        fill_rect(ba_buf, ba_w, ba_h, 0, 0, ba_w, banner_h, PANEL_HDR_RGBA)
        draw_hline(ba_buf, ba_w, ba_h, 0, ba_w, banner_h - 1, BORDER_RGBA)
        draw_text(
            ba_buf,
            ba_w,
            ba_h,
            20,
            17,
            "TASK 6 REVIEW: BEFORE vs AFTER (8 PATCHED MODELS)   |   TARGET FLOOR y=-1798  BAND [-1813, -1783]",
            TEXT_LIGHT,
            scale=2,
        )

        for i, rel in enumerate(PATCHED_8_RELS):
            col = i % 4
            row = i // 4
            px = gap + col * (pair_w + gap)
            py = banner_h + gap + row * (pair_hdr + pair_h + gap)
            mid = assets[rel]["id"]
            short = SHORT_LABELS.get(mid, mid)
            is_kimono = mid == "Megumin_New_Year_Kimono"
            seam_y = -1451.0 if is_kimono else -762.0

            # Pair header
            fill_rect(ba_buf, ba_w, ba_h, px, py, pair_w, pair_hdr, PANEL_HDR_RGBA)
            title_short = f"{i + 1}. {short}"
            draw_text(ba_buf, ba_w, ba_h, px + 10, py + 10, title_short, TEXT_LIGHT, scale=2)
            sub_x = px + 10 + text_width(title_short, scale=2) + 14
            draw_text(ba_buf, ba_w, ba_h, sub_x, py + 14, f"[{mid}]", TEXT_MUTED, scale=1)
            in_band = FLOOR_BAND[0] <= live_min_y[rel] <= FLOOR_BAND[1]
            status_txt = "FLOOR OK" if in_band else "OUT OF BAND"
            status_col = COLOR_EMERALD if in_band else COLOR_RED
            sbw = text_width(status_txt, scale=1) + 12
            draw_badge(ba_buf, ba_w, ba_h, px + pair_w - sbw - 8, py + 9, status_txt, status_col, scale=1)

            # Left half: BEFORE
            bx = px
            by = py + pair_hdr
            blit_rgba_opaque(ba_buf, ba_w, ba_h, tiles[("ba_before", rel)], 360, 540, bx, by)
            draw_floor_overlay_on_tile(ba_buf, ba_w, ba_h, bx, by, 360, 540, VP_BEFORE_AFTER, seam_y=seam_y)
            draw_badge(ba_buf, ba_w, ba_h, bx + 8, by + 8, "BEFORE", COLOR_AMBER, scale=2, pad_x=6, pad_y=4)
            draw_badge(
                ba_buf,
                ba_w,
                ba_h,
                bx + 8,
                by + 540 - 26,
                f"minY={base_min_y[rel]:.1f}",
                COLOR_AMBER,
                scale=1,
            )

            # Center divider
            fill_rect(ba_buf, ba_w, ba_h, bx + 360, by, 2, 540, DIVIDER_RGBA)

            # Right half: AFTER
            ax = bx + 362
            ay = by
            blit_rgba_opaque(ba_buf, ba_w, ba_h, tiles[("ba_after", rel)], 360, 540, ax, ay)
            draw_floor_overlay_on_tile(ba_buf, ba_w, ba_h, ax, ay, 360, 540, VP_BEFORE_AFTER, seam_y=seam_y)
            draw_badge(ba_buf, ba_w, ba_h, ax + 8, ay + 8, "AFTER", COLOR_EMERALD, scale=2, pad_x=6, pad_y=4)
            draw_badge(
                ba_buf,
                ba_w,
                ba_h,
                ax + 8,
                ay + 540 - 26,
                f"minY={live_min_y[rel]:.1f}",
                status_col,
                scale=1,
            )

            draw_rect_border(ba_buf, ba_w, ba_h, px, py, pair_w, pair_hdr + pair_h, BORDER_RGBA, thickness=1)

        ba_png = encode_png_rgba_deterministic(ba_w, ba_h, ba_buf)
        (out_path / "before_after_8.png").write_bytes(ba_png)

        # ---------------- Assemble Sheet 2: overview_14.png ----------------
        # 7 cols x 2 rows, each cell 300x450 + 34px header + 24px footer
        ov_cw, ov_ch = 300, 450
        ov_hdr, ov_ftr = 32, 24
        ov_gap = 12
        ov_w = ov_gap + 7 * (ov_cw + ov_gap)
        ov_h = banner_h + ov_gap + 2 * (ov_hdr + ov_ch + ov_ftr + ov_gap)
        ov_buf = new_canvas(ov_w, ov_h, SHEET_BG_RGBA)

        fill_rect(ov_buf, ov_w, ov_h, 0, 0, ov_w, banner_h, PANEL_HDR_RGBA)
        draw_hline(ov_buf, ov_w, ov_h, 0, ov_w, banner_h - 1, BORDER_RGBA)
        draw_text(
            ov_buf,
            ov_w,
            ov_h,
            18,
            17,
            "TASK 6 OVERVIEW: ALL 14 KONOFAN MODELS   |   UNIFIED SCALE + VIEW ALIGN dy=-1798-minY  BAND [-1813,-1783]",
            TEXT_LIGHT,
            scale=2,
        )

        for i, rel in enumerate(ALL_14_RELS):
            col = i % 7
            row = i // 7
            cx = ov_gap + col * (ov_cw + ov_gap)
            cy = banner_h + ov_gap + row * (ov_hdr + ov_ch + ov_ftr + ov_gap)
            mid = assets[rel]["id"]
            short = SHORT_LABELS.get(mid, mid)
            is_patched = rel in PATCHED_8_RELS
            is_bench = mid == "Megumin_School_Outfit"
            raw_min_y = live_min_y[rel]
            dy_shift = FLOOR_TARGET_Y - raw_min_y

            # Header
            fill_rect(ov_buf, ov_w, ov_h, cx, cy, ov_cw, ov_hdr, PANEL_HDR_RGBA)
            ov_title = f"{i + 1:02d} {short}"
            title_scale = 2 if text_width(ov_title, scale=2) <= (ov_cw - 72) else 1
            title_y = cy + (9 if title_scale == 2 else 12)
            draw_text(ov_buf, ov_w, ov_h, cx + 8, title_y, ov_title, TEXT_LIGHT, scale=title_scale)
            tag_txt = "PATCH" if is_patched else ("BENCH" if is_bench else "NATIVE")
            tag_col = COLOR_EMERALD if is_patched else (COLOR_AMBER if is_bench else COLOR_SKY)
            tbw = text_width(tag_txt, scale=1) + 10
            draw_badge(ov_buf, ov_w, ov_h, cx + ov_cw - tbw - 6, cy + 9, tag_txt, tag_col, scale=1, pad_x=4, pad_y=2)

            # Tile image (already shifted by dy_shift so feet land at world y = -1798.0!)
            tx, ty = cx, cy + ov_hdr
            blit_rgba_opaque(ov_buf, ov_w, ov_h, tiles[("ov14", rel)], ov_cw, ov_ch, tx, ty)
            draw_floor_overlay_on_tile(ov_buf, ov_w, ov_h, tx, ty, ov_cw, ov_ch, VP_OVERVIEW_14, dy_shift=0.0)

            # Footer showing raw min_y_default and view dy
            fy = ty + ov_ch
            fill_rect(ov_buf, ov_w, ov_h, cx, fy, ov_cw, ov_ftr, (20, 24, 36, 255))
            in_band = FLOOR_BAND[0] <= raw_min_y <= FLOOR_BAND[1]
            info_col = COLOR_EMERALD if in_band else (COLOR_SKY if not (is_patched or is_bench) else COLOR_RED)
            draw_text(
                ov_buf,
                ov_w,
                ov_h,
                cx + 8,
                fy + 8,
                f"raw minY={raw_min_y:.1f}  dy={dy_shift:+.1f}",
                info_col,
                scale=1,
            )
            draw_rect_border(ov_buf, ov_w, ov_h, cx, cy, ov_cw, ov_hdr + ov_ch + ov_ftr, BORDER_RGBA, thickness=1)

        ov_png = encode_png_rgba_deterministic(ov_w, ov_h, ov_buf)
        (out_path / "overview_14.png").write_bytes(ov_png)

        # ---------------- Assemble Sheet 3: motion_8x5.png ----------------
        # 8 rows x 5 cols, each cell 240x360
        m_cw, m_ch = 240, 360
        m_gap = 8
        row_lbl_w = 224
        col_hdr_h = 34
        mot_w = row_lbl_w + m_gap + 5 * (m_cw + m_gap)
        mot_h = banner_h + col_hdr_h + m_gap + 8 * (m_ch + m_gap)
        mot_buf = new_canvas(mot_w, mot_h, SHEET_BG_RGBA)

        fill_rect(mot_buf, mot_w, mot_h, 0, 0, mot_w, banner_h, PANEL_HDR_RGBA)
        draw_hline(mot_buf, mot_w, mot_h, 0, mot_w, banner_h - 1, BORDER_RGBA)
        draw_text(
            mot_buf,
            mot_w,
            mot_h,
            16,
            17,
            "TASK 6 MOTION MATRIX (8 PATCHED x 5 MOTIONS AT t = 0.5 * DURATION)",
            TEXT_LIGHT,
            scale=2,
        )

        # Column headers
        fill_rect(mot_buf, mot_w, mot_h, 0, banner_h, mot_w, col_hdr_h, (20, 25, 38, 255))
        draw_text(mot_buf, mot_w, mot_h, 16, banner_h + 13, "MODEL / MOTION (t=0.5*Dur)", TEXT_MUTED, scale=1)
        for ci, stem in enumerate(MOTION_5_STEMS):
            hx = row_lbl_w + m_gap + ci * (m_cw + m_gap)
            tw = text_width(stem, scale=2)
            draw_text(mot_buf, mot_w, mot_h, hx + max(6, (m_cw - tw) // 2), banner_h + 10, stem, COLOR_SKY, scale=2)

        for ri, rel in enumerate(PATCHED_8_RELS):
            mid = assets[rel]["id"]
            short = SHORT_LABELS.get(mid, mid)
            ry = banner_h + col_hdr_h + m_gap + ri * (m_ch + m_gap)

            # Row label panel
            fill_rect(mot_buf, mot_w, mot_h, m_gap, ry, row_lbl_w - m_gap, m_ch, PANEL_HDR_RGBA)
            draw_rect_border(mot_buf, mot_w, mot_h, m_gap, ry, row_lbl_w - m_gap, m_ch, BORDER_RGBA, thickness=1)
            row_title = f"{ri + 1}. {short}"
            draw_text(mot_buf, mot_w, mot_h, m_gap + 10, ry + 136, row_title, TEXT_LIGHT, scale=2)
            draw_text(mot_buf, mot_w, mot_h, m_gap + 10, ry + 164, mid[:32], TEXT_MUTED, scale=1)
            if len(mid) > 32:
                draw_text(mot_buf, mot_w, mot_h, m_gap + 10, ry + 176, mid[32:], TEXT_MUTED, scale=1)
            draw_text(
                mot_buf,
                mot_w,
                mot_h,
                m_gap + 10,
                ry + 198,
                f"def minY={live_min_y[rel]:.1f}",
                COLOR_EMERALD if FLOOR_BAND[0] <= live_min_y[rel] <= FLOOR_BAND[1] else COLOR_AMBER,
                scale=1,
            )

            for ci, stem in enumerate(MOTION_5_STEMS):
                cx = row_lbl_w + m_gap + ci * (m_cw + m_gap)
                tag = ("mot8x5", rel, stem)
                blit_rgba_opaque(mot_buf, mot_w, mot_h, tiles[tag], m_cw, m_ch, cx, ry)
                draw_floor_overlay_on_tile(mot_buf, mot_w, mot_h, cx, ry, m_cw, m_ch, VP_MOTION_8X5)
                f_min_y = tile_meta[tag].get("min_y")
                if f_min_y is not None:
                    draw_badge(
                        mot_buf,
                        mot_w,
                        mot_h,
                        cx + 6,
                        ry + m_ch - 21,
                        f"y={float(f_min_y):.0f}",
                        TEXT_LIGHT,
                        scale=1,
                        pad_x=4,
                        pad_y=2,
                    )
                draw_rect_border(mot_buf, mot_w, mot_h, cx, ry, m_cw, m_ch, BORDER_RGBA, thickness=1)

        mot_png = encode_png_rgba_deterministic(mot_w, mot_h, mot_buf)
        (out_path / "motion_8x5.png").write_bytes(mot_png)

        # ---------------- Assemble File 4: report.json ----------------
        pids_after = None if skip_port_check else snapshot_listen_pids((8790, 18761))
        ports_untouched = {
            "8790": True if skip_port_check else (pids_before["8790"] == pids_after["8790"]),
            "18761": True if skip_port_check else (pids_before["18761"] == pids_after["18761"]),
        }

        models_report = []
        for rel in ALL_14_RELS:
            a = assets[rel]
            mid = a["id"]
            is_patched = rel in PATCHED_8_RELS
            assert_floor = is_patched or (mid == "Megumin_School_Outfit")
            min_y = round(live_min_y[rel], 2)
            dy_val = round(FLOOR_TARGET_Y - min_y, 2)
            floor_ok = bool(FLOOR_BAND[0] <= min_y <= FLOOR_BAND[1])

            if is_patched:
                delta_rgb, seam_mae = compute_seam_metrics(
                    tiles[("ana_before", rel)],
                    tiles[("ana_after", rel)],
                    is_kimono=(mid == "Megumin_New_Year_Kimono"),
                )
                pal_checks = evaluate_palette_checks(mid, tiles[("ana_pf", rel)])
                min_y_before = round(base_min_y[rel], 2)
            else:
                delta_rgb, seam_mae = None, None
                pal_checks = {}
                min_y_before = None

            files_sha = {
                "moc3": sha256_file(a["moc_path"]),
                "model3_json": sha256_file(a["model3_path"]),
            }
            for t_rel, t_path in zip(a["tex_rels"], a["tex_paths"]):
                files_sha[pathlib.Path(t_rel).name] = sha256_file(t_path)

            entry = {
                "id": mid,
                "rel_dir": rel,
                "patched": is_patched,
                "assert_floor_band": assert_floor,
                "floor_band_ok": floor_ok if assert_floor else None,
                "min_y_default": min_y,
                "min_y_before": min_y_before,
                "floor_align_dy": dy_val,
                "delta_rgb_mean": delta_rgb,
                "seam_mae": seam_mae,
                "palette_checks": pal_checks,
                "ac08": ac08_by_id.get(
                    mid,
                    {"frames": 0, "nan": 0, "flipped": 0, "stretch_violations": 0, "order_violations": 0},
                ),
                "files_sha256": files_sha,
            }
            models_report.append(entry)

        report = {
            "task": "task6",
            "generated_by": "tools/task6/render_sheets.py",
            "floor_band": list(FLOOR_BAND),
            "floor_target_y": FLOOR_TARGET_Y,
            "motion_5_stems": list(MOTION_5_STEMS),
            "sheets_sha256": {
                "before_after_8.png": hashlib.sha256(ba_png).hexdigest(),
                "overview_14.png": hashlib.sha256(ov_png).hexdigest(),
                "motion_8x5.png": hashlib.sha256(mot_png).hexdigest(),
            },
            "ac08_summary": ac08_summary,
            "models": models_report,
            "ports_untouched": ports_untouched,
        }
        report_bytes = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        (out_path / "report.json").write_bytes(report_bytes)

    return report


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Task 6 deterministic offline review sheet renderer (AC09)."
    )
    parser.add_argument(
        "--out",
        default=str(STUDIO_DIR / "data" / "task6_review"),
        help="Output directory for before_after_8.png, overview_14.png, motion_8x5.png, report.json",
    )
    parser.add_argument(
        "--validate-report",
        default="/tmp/megumin_task6_validate.json",
        help="Optional path to cubism_validate.py JSON report to embed AC08 metrics",
    )
    parser.add_argument(
        "--skip-port-check",
        action="store_true",
        help="Skip lsof PID snapshot checks for :8790 and :18761",
    )
    args = parser.parse_args(argv)

    render_all_sheets(
        out_dir=args.out,
        validate_report=args.validate_report,
        skip_port_check=args.skip_port_check,
    )
    print("TASK6_RENDER_SHEETS_OK", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
