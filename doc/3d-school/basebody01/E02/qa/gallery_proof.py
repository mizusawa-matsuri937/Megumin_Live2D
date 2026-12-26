"""Verify E02's existing Cycles PNGs. Run with Python 3, Pillow and NumPy.

    python3 qa/gallery_proof.py --partial
    python3 qa/gallery_proof.py

Reads only the three manifests and review/{color,clay} PNGs. Does not open the
blend, launch Blender, modify renders, or treat a partial run as a full proof.
"""
import argparse
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
MODES = ('color', 'clay')
HEX = re.compile(r'[0-9a-f]{64}')
BG = (222, 226, 234)  # A03 Neutral studio, Standard transform
BG_TOL = 28


def read_ledger(path, partial, errors):
    """Last completed row wins for a re-render. Preserve revision evidence."""
    if not path.exists():
        if not partial:
            errors.append('missing_render_manifest')
        return {}, [], False
    data = path.read_bytes()
    lines = data.splitlines()
    latest, superseded = {}, []
    incomplete = False
    for line_no, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except (ValueError, UnicodeError):
            if partial and line_no == len(lines) and not data.endswith(b'\n'):
                incomplete = True
                break
            errors.append(f'bad_ledger_line_{line_no}')
            continue
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ('id', 'mode', 'path')):
            errors.append(f'bad_ledger_keys_{line_no}')
            continue
        key = (row['id'], row['mode'])
        row['line'] = line_no
        if key in latest:
            old = latest[key]
            superseded.append(dict(id=key[0], mode=key[1], old_line=old['line'],
                                   new_line=line_no, old_sha256=old.get('sha256'),
                                   old_model_sha256=old.get('model_sha256')))
        latest[key] = row
    return latest, superseded, incomplete


def _bands(rgb):
    r, g, b = rgb.split()
    brightest = ImageChops.lighter(ImageChops.lighter(r, g), b)
    # Locate neutral studio departures directly at native resolution. This is
    # only a framing heuristic, never an object-ID or anatomical measurement.
    masks = [band.point([int(abs(t - bg) > BG_TOL) * 255 for t in range(256)])
             for band, bg in zip((r, g, b), BG)]
    mask = ImageChops.lighter(ImageChops.lighter(*masks[:2]), masks[2])
    return brightest, mask


def _dark_area(brightest, threshold):
    """Return exact pixel counts and bounds, plus the densest 16px tile."""
    h = brightest.histogram()
    n = sum(h[:threshold + 1])
    result = {'pixels': n}
    if not n:
        return result
    mask = brightest.point([int(t <= threshold) for t in range(256)])
    result['bbox'] = list(mask.getbbox())
    a = np.asarray(mask)
    y, x = np.unravel_index(np.argmax(a), a.shape)
    result['first_xy'] = [int(x), int(y)]
    tile = 16
    reduced = np.add.reduceat(a, np.arange(0, a.shape[0], tile), axis=0, dtype=np.uint32)
    reduced = np.add.reduceat(reduced, np.arange(0, a.shape[1], tile), axis=1)
    i, j = np.unravel_index(np.argmax(reduced), reduced.shape)
    result['densest_tile'] = dict(x=int(j*tile), y=int(i*tile), side=tile, pixels=int(reduced[i,j]))
    return result


def _frame(mask, full):
    a = np.asarray(mask)
    h, w = a.shape
    box = mask.getbbox()
    bounds = [box[0], box[1], w-box[2], h-box[3]] if box else None
    edges = {}
    for name, line in [('left', a[:, 0]), ('top', a[0]), ('right', a[:, -1]), ('bottom', a[-1])]:
        ix = np.flatnonzero(line)
        if len(ix):
            segments = np.split(ix, np.flatnonzero(np.diff(ix) > 1) + 1)
            run = max(segments, key=len)
            edges[name] = dict(pixels=len(ix), longest_run=[int(run[0]), int(run[-1])])
    return dict(full_figure=full, estimated_bbox=box, margins_LTRB=bounds,
                distinct_from_background=round(np.count_nonzero(a) / a.size, 6),
                touched_edges=edges)


def analyze(root, spec, mode, row, digest):
    key = spec['id']
    path = f'review/{mode}/{key}.png'
    tag = f'{mode}/{key}'
    expected = (spec['w'], spec['h'])
    bad, notes = [], []
    record = dict(id=key, mode=mode, path=path, group=spec.get('group', '图集'),
                  title=spec.get('title', key), expected_wh=expected, errors=bad, warnings=notes)
    if row is None:
        bad.append('missing_ledger_row')
    else:
        record.update(ledger_line=row['line'], samples=row.get('samples'), engine=row.get('engine'),
                      model_sha256=row.get('model_sha256'), device=row.get('device'))
        if row.get('model_sha256') != digest:
            bad.append('model_sha256_mismatch')
        if row['path'] not in (path, str(root / path)):
            bad.append('ledger_path_mismatch')
        if (row.get('w'), row.get('h')) != expected:
            bad.append('ledger_dimensions_mismatch')
        if type(row.get('samples')) is not int or row['samples'] < 1:
            bad.append('bad_samples')
        if 'engine' in row and row['engine'] != 'CYCLES':
            bad.append('unexpected_engine')
        if 'state' in row and row['state'] != spec.get('state'):
            bad.append('wrong_state')
        if 'camera' in row and row['camera'] != 'E02 / ' + key:
            bad.append('wrong_camera')
    try:
        raw = (root/path).read_bytes()
        record['bytes'] = len(raw)
        record['sha256'] = hashlib.sha256(raw).hexdigest()
        if not raw:
            bad.append('empty_file')
            return record, None, None
        if row and record['sha256'] != row.get('sha256'):
            bad.append('png_sha256_mismatch')
        # verify() checks chunks and CRCs, reopening/decoding checks IDAT contents.
        stream = io.BytesIO(raw)
        with Image.open(stream) as test:
            if test.format != 'PNG':
                bad.append('not_png')
                return record, None, None
            test.verify()
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            record['wh'] = im.size
            record['channels'] = im.mode
            if im.size != expected:
                bad.append('png_dimensions_mismatch')
            if im.mode not in ('RGB', 'RGBA') or raw[24] != 8:
                bad.append('unexpected_png_depth_or_channels')
            if getattr(im, 'is_animated', False):
                bad.append('animated_image')
            if 'A' in im.getbands() and im.getchannel('A').getextrema() != (255, 255):
                bad.append('nonopaque_pixels')
            rgb = im.convert('RGB')
    except (FileNotFoundError, PermissionError) as exc:
        bad.append('missing_or_inaccessible_png')
        record['error_type'] = type(exc).__name__
        return record, None, None
    except (OSError, ValueError, SyntaxError, IndexError, Image.DecompressionBombError) as exc:
        bad.append('corrupt_png')
        record['error_type'] = type(exc).__name__
        return record, None, None
    record['rgb_sha256'] = hashlib.sha256(rgb.tobytes()).hexdigest()
    full = (spec.get('group') == '全身' or 'angle' in spec or key in ('wire_full', 'above', 'below')
            or (key.startswith(('flat_', 'alt_')) and 'half' not in key))
    brightest, mask = _bands(rgb)
    black, dark = _dark_area(brightest, 0), _dark_area(brightest, 6)
    record['pure_black'], record['near_black'] = black, dark
    if black['pixels']:
        if black['pixels'] >= .01 * rgb.width * rgb.height or black['densest_tile']['pixels'] >= 230:
            bad.append('solid_black_patch')
        else:
            notes.append('pure_black_pixels')
    if dark['pixels'] and dark['densest_tile']['pixels'] >= 128:
        notes.append('near_black_patch')
    frame = _frame(mask, full)
    record['framing'] = frame
    if full:
        if frame['distinct_from_background'] < .015:
            bad.append('full_figure_missing')
        if frame['touched_edges'] or (frame['margins_LTRB'] and min(frame['margins_LTRB']) < 8):
            notes.append('full_figure_edge')
    # Pixel hash is full resolution. The small image is for inter-frame change
    # detection and sheets only. All thresholds are reported in the output.
    thumb = rgb.copy()
    thumb.thumbnail((310, 402), Image.Resampling.LANCZOS, reducing_gap=2.0)
    sample = np.asarray(thumb.resize((144, 192), Image.Resampling.BOX), dtype=np.int16)
    record['rgb_std'] = round(float(sample.std(axis=(0, 1)).max()), 4)
    if record['rgb_std'] < 1:
        bad.append('nearly_uniform')
    elif record['rgb_std'] < 4:
        notes.append('low_variance')
    return record, thumb, sample


def comparisons(specs, reports, samples):
    pairs = []
    pixel_hashes = {}
    for tag, record in reports.items():
        if 'rgb_sha256' not in record:
            continue
        sig = (*record['wh'], record['rgb_sha256'])
        if sig in pixel_hashes:
            other = pixel_hashes[sig]
            record['errors'].append('identical_pixels_to_' + other)
        else:
            pixel_hashes[sig] = tag

    def compare(first, second, kind):
        if first not in samples or second not in samples or first == second:
            return
        delta = np.abs(samples[first] - samples[second])
        changed = delta.max(2) > 5
        mae = float(delta.mean())
        fraction = float(changed.mean())
        same = mae < .45 and fraction < .003
        pair = dict(a=first, b=second, kind=kind, mae=round(mae, 5),
                    changed_fraction=round(fraction, 6), near_identical=same)
        if same:
            reports[second]['warnings'].append('nearly_identical_to_' + first)
        pairs.append(pair)

    for mode in MODES:
        groups = defaultdict(list)
        ring = []
        for key, spec in specs.items():
            tag = f'{mode}/{key}'
            if spec.get('angle') is not None:
                ring.append((spec['angle'] % 360, tag))
            else:
                groups[spec.get('group', '')].append(tag)
            if mode == 'color':
                compare(tag, f'clay/{key}', 'material_pair')
            ref = spec.get('ref')
            if key.startswith(('alt_', 'flat_')) and ref in specs:
                compare(f'{mode}/{ref}', tag, 'matching_camera')
        ring = [tag for _,tag in sorted(ring)]
        if len(ring) >= 2:
            for a,b in zip(ring, ring[1:] + (ring[:1] if len(ring) > 2 else [])):
                compare(a, b, 'ring')
        for group in groups.values():
            for a, b in zip(group, group[1:]):
                compare(a, b, 'group_neighbors')
    return pairs


def _font(size):
    for filename in ('/System/Library/Fonts/Hiragino Sans GB.ttc', '/System/Library/Fonts/PingFang.ttc',
                     '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'):
        if Path(filename).is_file():
            return ImageFont.truetype(filename, size)
    return ImageFont.load_default(size=size)


def sheets(root, out, specs, reports, thumbs):
    paths = []
    groups = list(dict.fromkeys(x.get('group', '图集') for x in specs.values()))
    title_font, font, small = (_font(n) for n in (23, 16, 13))
    out.mkdir(parents=True, exist_ok=True)
    for n, group in enumerate(groups, 1):
        for mode in MODES:
            tags = [f'{mode}/{key}' for key,spec in specs.items()
                    if spec.get('group', '图集') == group and f'{mode}/{key}' in reports]
            if not tags:
                continue
            portraits = group == '全身'
            cols = min(6 if portraits else 4, len(tags))
            rows = (len(tags) + cols - 1) // cols
            w,h = (242, 454) if portraits else (310, 380)
            board = Image.new('RGB', (max(620, cols*w + 20), 72 + h*rows), '#eff2f7')
            draw = ImageDraw.Draw(board)
            heading = '彩色' if mode == 'color' else '白模'
            draw.text((16, 14), f'E02    /    {group}    ·    {heading}    {len(tags)} 张',
                      font=title_font, fill='#213246')
            for index, tag in enumerate(tags):
                r = reports[tag]
                x, y = 10 + index % cols*w, 56 + index // cols*h
                draw.rectangle((x+3, y+3, x+w-4, y+h-4), fill='white')
                if tag in thumbs:
                    view = thumbs[tag].copy()
                    view.thumbnail((w-14, h-58), Image.Resampling.LANCZOS)
                    board.paste(view, (x+(w-view.width)//2, y+6+(h-58-view.height)//2))
                code, color = ('错误', '#b42b37') if r['errors'] else (
                    ('复核', '#9b5909') if r['warnings'] else ('', '#466074'))
                draw.text((x+10, y+h-49), r['title'], font=font, fill='#192f46')
                draw.text((x+10, y+h-26), f"{r['id']}   {code}", font=small, fill=color)
                if code:
                    draw.rectangle((x+3, y+3, x+w-4, y+h-4), outline=color, width=3)
            path = out / f'{n:02d}-{mode}.jpg'
            board.save(path, quality=90, subsampling=0, optimize=True)
            paths.append(dict(path=path.relative_to(root).as_posix(), group=group, mode=mode, count=len(tags)))
    return paths


def run(root=ROOT, partial=False):
    root = Path(root).resolve()
    specs = json.loads((root/'records/shots.json').read_text(encoding='utf-8'))
    model = json.loads((root/'records/model.json').read_text(encoding='utf-8'))
    digest = model['sha256']
    if not HEX.fullmatch(digest) or not isinstance(specs, dict) or not specs:
        raise ValueError('empty shots or invalid model digest')
    errors, warnings = [], []
    if 'cameras' in model and model['cameras'] != len(specs):
        errors.append('shot_count_mismatch')
    ledger, revisions, unfinished = read_ledger(root/'records/render.jsonl', partial, errors)
    expected = {}
    for key, spec in specs.items():
        if not re.fullmatch(r'[A-Za-z0-9_-]+', key) or key != spec.get('id'):
            raise ValueError('invalid shot identifier')
        if not all(type(spec.get(axis)) is int and spec[axis] > 0 for axis in ('w','h')):
            raise ValueError('invalid shot dimensions')
        for mode in MODES:
            if mode == 'clay' and spec.get('state') in ('atlas','guard'):
                continue
            expected[(key, mode)] = f'review/{mode}/{key}.png'
    unknown = sorted(f'{m}/{k}' for k,m in set(ledger) - set(expected))
    if unknown:
        errors.append('unexpected_ledger_entries')
    actual = {p.relative_to(root).as_posix() for m in MODES
              for p in (root/'review'/m).glob('*.png')}
    extra = sorted(actual - set(expected.values()))
    if extra:
        errors.append('unexpected_png_files')
    pending = [p for k,p in expected.items() if k not in ledger]
    reports, thumbs, samples = {}, {}, {}
    for (key,mode), path in expected.items():
        row = ledger.get((key,mode))
        if partial and row is None:
            continue
        tag = f'{mode}/{key}'
        report, thumb, sample = analyze(root, specs[key], mode, row, digest)
        reports[tag] = report
        if thumb is not None:
            thumbs[tag], samples[tag] = thumb, sample
    pairs = comparisons(specs, reports, samples)
    for tag,r in reports.items():
        if r['errors']:
            errors.append(dict(image=tag, reasons=r['errors']))
        if r['warnings']:
            warnings.append(dict(image=tag, reasons=r['warnings']))
    out = root/'qa'/('gallery_partial' if partial else 'gallery')
    pages = sheets(root,out,specs,reports,thumbs)
    complete = not pending and len(thumbs) == len(expected) and not unfinished
    report = dict(partial=partial, complete=complete, ok=not errors,
                  full_pass=not partial and complete and not errors,
                  model_sha256=digest, shots=len(specs), expected=len(expected),
                  expected_per_mode=dict(Counter(m for _,m in expected)),
                  decoded=len(thumbs), reviewed_rows=len(reports), pending=pending,
                  pending_on_disk=sorted(set(pending)&actual), truncated_tail_ignored=unfinished,
                  superseded_rows=revisions, unexpected_ledger=unknown, unexpected_png=extra,
                  errors=errors, warnings=warnings,
                  notes=['只校验已登记的模型摘要与 PNG。工程重开和几何检查单独记录。',
                         '坐标从左上角零基起算。边界框的右、下端点不包含在范围内。',
                         '用中性背景 RGB (222,226,234) 单通道差大于 28 估算画面边缘。局部特写允许裁切。',
                         '纯黑为三通道均为 0，近黑为三通道最大值不超过 6。原图逐像素检测。',
                         '逐像素摘要相同计错。144×192 缩图的绝对平均差小于 0.45 且通道变化超过 5 的像素比例低于 0.3% 时标记复查。'],
                  sheets=pages, comparisons=pairs, results=reports)
    file = root/'qa'/('gallery_partial.json' if partial else 'gallery_proof.json')
    file.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(json.dumps(dict(file=file.relative_to(root).as_posix(), partial=partial, ok=not errors,
                          expected=len(expected), decoded=len(thumbs), pending=len(pending),
                          errors=len(errors), warnings=len(warnings), sheets=len(pages),
                          comparisons=len(pairs)), ensure_ascii=False))
    for item in (errors+warnings)[:10]:
        print(json.dumps(item,ensure_ascii=False))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='E02 Cycles PNG 校验并生成分类索引')
    parser.add_argument('--partial', action='store_true', help='只检查已有完整渲染记录的图片。输出与正式报告分离。')
    opts = parser.parse_args()
    result = run(ROOT, opts.partial)
    raise SystemExit(0 if result['ok'] else 1)
