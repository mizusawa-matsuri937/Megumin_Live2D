#!/usr/bin/env python3
"""Deterministic pure-stdlib RGBA PNG reader/writer for Task 6.

Features:
- Pure Python stdlib (`zlib` + `struct`), zero required external dependencies.
- Optional `numpy` acceleration when available, guaranteed byte-identical output
  between Python 3.12 (with numpy) and Python 3.14 (without numpy).
- Reads 8-bit PNGs of color types 0 (Gray), 2 (RGB), 3 (Palette+tRNS),
  4 (Gray+Alpha), 6 (RGBA), filter types 0..4 (non-interlaced), returning
  `(width, height, bytearray_rgba)`.
- Writes deterministic 8-bit RGBA PNGs (IHDR bit_depth=8, color_type=6,
  compression=0, filter=0, interlace=0; scanline filter byte=0; zlib level=9;
  no timestamps or ancillary chunks).
"""

import pathlib
import struct
import zlib

try:
    import numpy as _np
except ImportError:
    _np = None

PNG_SIG = b"\x89PNG\r\n\x1a\n"


def has_numpy():
    return _np is not None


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


def _unfilter_scanlines_py(decomp, w, h, bpp):
    stride = w * bpp
    out = bytearray(h * stride)
    prev = bytearray(stride)
    for y in range(h):
        row_start = y * (stride + 1)
        ftype = decomp[row_start]
        row = bytearray(decomp[row_start + 1 : row_start + 1 + stride])
        if ftype == 0:
            pass
        elif ftype == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa = p - a if p >= a else a - p
                pb = p - b if p >= b else b - p
                pc = p - c if p >= c else c - p
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 0xFF
        else:
            raise ValueError("Unsupported PNG filter type %d at row %d" % (ftype, y))
        out[y * stride : (y + 1) * stride] = row
        prev = row
    return out


def _unfilter_scanlines_np(decomp, w, h, bpp):
    stride = w * bpp
    raw_2d = _np.frombuffer(decomp, dtype=_np.uint8).reshape(h, stride + 1)
    ftypes = raw_2d[:, 0]
    # Fast path if all rows use filter 0 (our deterministic PNGs!)
    if _np.all(ftypes == 0):
        return bytearray(raw_2d[:, 1:].tobytes())
    # Row-by-row vectorized where possible, exact uint8 wraparound
    out = _np.empty((h, stride), dtype=_np.uint8)
    prev = _np.zeros(stride, dtype=_np.int32)
    for y in range(h):
        ft = int(ftypes[y])
        row_u8 = raw_2d[y, 1:]
        if ft == 0:
            cur = row_u8.astype(_np.int32)
        elif ft == 2:
            cur = (row_u8.astype(_np.int32) + prev) & 0xFF
        elif ft == 1:
            # Horizontal dependency along bpp channels; reshape (w, bpp) cumsum mod 256!
            cur = (_np.cumsum(row_u8.reshape(w, bpp).astype(_np.int32), axis=0) & 0xFF).reshape(stride)
        elif ft == 3:
            # Average depends on previous pixel in same row
            r_list = row_u8.tolist()
            p_list = prev.tolist()
            for i in range(stride):
                a = r_list[i - bpp] if i >= bpp else 0
                r_list[i] = (r_list[i] + ((a + p_list[i]) >> 1)) & 0xFF
            cur = _np.array(r_list, dtype=_np.int32)
        elif ft == 4:
            r_list = row_u8.tolist()
            p_list = prev.tolist()
            for i in range(stride):
                a = r_list[i - bpp] if i >= bpp else 0
                b = p_list[i]
                c = p_list[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa = p - a if p >= a else a - p
                pb = p - b if p >= b else b - p
                pc = p - c if p >= c else c - p
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                r_list[i] = (r_list[i] + pr) & 0xFF
            cur = _np.array(r_list, dtype=_np.int32)
        else:
            raise ValueError("Unsupported PNG filter type %d at row %d" % (ft, y))
        out[y] = cur.astype(_np.uint8)
        prev = cur
    return bytearray(out.tobytes())


def read_png_ihdr(path):
    """Read PNG IHDR metadata without decompressing image data."""
    raw = pathlib.Path(path).read_bytes()
    if len(raw) < 33 or raw[:8] != PNG_SIG:
        raise ValueError("Invalid PNG signature: %s" % path)
    ln, tag = struct.unpack_from(">I4s", raw, 8)
    if tag != b"IHDR" or ln != 13:
        raise ValueError("Missing or malformed IHDR in %s" % path)
    w, h, depth, ctype, comp, filt, inter = struct.unpack_from(">IIBBBBB", raw, 16)
    return {
        "width": w,
        "height": h,
        "bit_depth": depth,
        "color_type": ctype,
        "compression": comp,
        "filter": filt,
        "interlace": inter,
    }


def read_png_rgba(path, use_numpy=True):
    """Decode PNG into (width, height, bytearray_rgba) of length width*height*4."""
    raw = pathlib.Path(path).read_bytes()
    if len(raw) < 33 or raw[:8] != PNG_SIG:
        raise ValueError("Invalid PNG signature: %s" % path)
    pos = 8
    w = h = depth = ctype = comp = filt = inter = 0
    idat = bytearray()
    plte = None
    trns = None
    while pos + 8 <= len(raw):
        ln, tag = struct.unpack_from(">I4s", raw, pos)
        chunk = raw[pos + 8 : pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", chunk)
        elif tag == b"PLTE":
            plte = chunk
        elif tag == b"tRNS":
            trns = chunk
        elif tag == b"IDAT":
            idat.extend(chunk)
        elif tag == b"IEND":
            break
    if depth != 8 or inter != 0 or comp != 0 or filt != 0:
        raise ValueError(
            "Unsupported PNG format in %s: depth=%d interlace=%d comp=%d filt=%d"
            % (path, depth, inter, comp, filt)
        )
    bpp_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    if ctype not in bpp_map:
        raise ValueError("Unsupported PNG color_type=%d in %s" % (ctype, path))
    bpp = bpp_map[ctype]
    decomp = zlib.decompress(bytes(idat))
    expected_len = h * (w * bpp + 1)
    if len(decomp) != expected_len:
        raise ValueError("Decompressed PNG length mismatch: %d vs %d" % (len(decomp), expected_len))

    if use_numpy and _np is not None:
        pixels = _unfilter_scanlines_np(decomp, w, h, bpp)
    else:
        pixels = _unfilter_scanlines_py(decomp, w, h, bpp)

    if ctype == 6:
        return w, h, pixels

    npix = w * h
    if use_numpy and _np is not None:
        if ctype == 2:
            rgb = _np.frombuffer(pixels, dtype=_np.uint8).reshape(h, w, 3)
            rgba = _np.empty((h, w, 4), dtype=_np.uint8)
            rgba[:, :, :3] = rgb
            rgba[:, :, 3] = 255
            if trns is not None and len(trns) == 6:
                tr, tg, tb = struct.unpack(">HHH", trns)
                mask = (rgb[:, :, 0] == (tr & 0xFF)) & (rgb[:, :, 1] == (tg & 0xFF)) & (rgb[:, :, 2] == (tb & 0xFF))
                rgba[mask, 3] = 0
            return w, h, bytearray(rgba.tobytes())
        if ctype == 0:
            gray = _np.frombuffer(pixels, dtype=_np.uint8).reshape(h, w)
            rgba = _np.empty((h, w, 4), dtype=_np.uint8)
            rgba[:, :, 0] = gray
            rgba[:, :, 1] = gray
            rgba[:, :, 2] = gray
            rgba[:, :, 3] = 255
            if trns is not None and len(trns) == 2:
                tg = struct.unpack(">H", trns)[0] & 0xFF
                rgba[gray == tg, 3] = 0
            return w, h, bytearray(rgba.tobytes())
        if ctype == 4:
            ga = _np.frombuffer(pixels, dtype=_np.uint8).reshape(h, w, 2)
            rgba = _np.empty((h, w, 4), dtype=_np.uint8)
            rgba[:, :, 0] = ga[:, :, 0]
            rgba[:, :, 1] = ga[:, :, 0]
            rgba[:, :, 2] = ga[:, :, 0]
            rgba[:, :, 3] = ga[:, :, 1]
            return w, h, bytearray(rgba.tobytes())
        if ctype == 3:
            if plte is None:
                raise ValueError("Indexed PNG missing PLTE chunk")
            n_pal = len(plte) // 3
            lut = _np.zeros((256, 4), dtype=_np.uint8)
            lut[:n_pal, :3] = _np.frombuffer(plte[: n_pal * 3], dtype=_np.uint8).reshape(n_pal, 3)
            lut[:, 3] = 255
            if trns is not None:
                lut[: len(trns), 3] = _np.frombuffer(trns, dtype=_np.uint8)
            idx = _np.frombuffer(pixels, dtype=_np.uint8)
            return w, h, bytearray(lut[idx].tobytes())

    # Pure-Python conversion to RGBA
    rgba_out = bytearray(npix * 4)
    if ctype == 2:
        t_key = struct.unpack(">HHH", trns) if (trns is not None and len(trns) == 6) else None
        for i in range(npix):
            r = pixels[3 * i]
            g = pixels[3 * i + 1]
            b = pixels[3 * i + 2]
            a = 0 if (t_key is not None and (r, g, b) == t_key) else 255
            o = 4 * i
            rgba_out[o] = r
            rgba_out[o + 1] = g
            rgba_out[o + 2] = b
            rgba_out[o + 3] = a
    elif ctype == 0:
        t_val = (struct.unpack(">H", trns)[0] & 0xFF) if (trns is not None and len(trns) == 2) else None
        for i in range(npix):
            v = pixels[i]
            o = 4 * i
            rgba_out[o] = v
            rgba_out[o + 1] = v
            rgba_out[o + 2] = v
            rgba_out[o + 3] = 0 if (t_val is not None and v == t_val) else 255
    elif ctype == 4:
        for i in range(npix):
            v = pixels[2 * i]
            a = pixels[2 * i + 1]
            o = 4 * i
            rgba_out[o] = v
            rgba_out[o + 1] = v
            rgba_out[o + 2] = v
            rgba_out[o + 3] = a
    elif ctype == 3:
        if plte is None:
            raise ValueError("Indexed PNG missing PLTE chunk")
        n_pal = len(plte) // 3
        for i in range(npix):
            idx = pixels[i]
            o = 4 * i
            if idx < n_pal:
                rgba_out[o] = plte[3 * idx]
                rgba_out[o + 1] = plte[3 * idx + 1]
                rgba_out[o + 2] = plte[3 * idx + 2]
            rgba_out[o + 3] = trns[idx] if (trns is not None and idx < len(trns)) else 255
    return w, h, rgba_out


def _png_chunk(tag, payload):
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def encode_png_rgba(w, h, rgba_bytes, use_numpy=True):
    """Deterministically encode 8-bit RGBA PNG (filter 0, zlib level 9, no metadata)."""
    stride = w * 4
    expected = h * stride
    if len(rgba_bytes) != expected:
        raise ValueError("RGBA buffer size mismatch: got %d, expected %d" % (len(rgba_bytes), expected))

    if use_numpy and _np is not None:
        arr = _np.frombuffer(rgba_bytes, dtype=_np.uint8).reshape(h, stride)
        framed = _np.empty((h, stride + 1), dtype=_np.uint8)
        framed[:, 0] = 0
        framed[:, 1:] = arr
        raw_scanlines = framed.tobytes()
    else:
        mv = memoryview(rgba_bytes)
        out = bytearray(h * (stride + 1))
        for y in range(h):
            dst = y * (stride + 1)
            out[dst] = 0
            out[dst + 1 : dst + 1 + stride] = mv[y * stride : (y + 1) * stride]
        raw_scanlines = bytes(out)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    idat = zlib.compress(raw_scanlines, level=9)
    return PNG_SIG + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def write_png_rgba(path, w, h, rgba_bytes, use_numpy=True):
    """Write deterministic 8-bit RGBA PNG atomically to path."""
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = encode_png_rgba(w, h, rgba_bytes, use_numpy=use_numpy)
    tmp = p.parent / (".tmp_png_%d_%s" % (hash(str(p)) & 0xFFFF, p.name))
    tmp.write_bytes(data)
    tmp.replace(p)
    return data
