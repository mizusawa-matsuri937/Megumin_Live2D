"""Check F01 silhouettes and Cycles evidence with the original locked camera model.

Only the three left-foot views are examined. All output stays next to this script.
Run with python3 -B. The default requires actual R2 readback and all three frames.
"""
from pathlib import Path
import argparse
import csv
import json
import re
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
R2 = HERE.parents[1]
R1 = R2.parent
OLD = R1 / 'team/01-reference'
sys.dont_write_bytecode = True
sys.path.insert(0, str(OLD))

import project
import delivery
from audit import REF, compare, digest, input_audit, stats
from matched import sample
from project import crossings, errors, projection

VIEWS = ('front', 'inner', 'back')
PITCH = delivery.camera_config()
R1_MESH = R1 / 'work/reopenL.npz'
# Column bands are fixed before studying candidates. Exclude the central shin
# at the cut (and a one-pixel margin). Use the full original sole span below.
UPPER = {
    'front': (650, [(203, 221), (334, 361)]),
    'inner': (520, [(73, 99), (219, 495)]),
    'back': (650, [(203, 226), (340, 361)]),
}


def write(name, obj):
    path = HERE / name
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, allow_nan=False) + '\n')
    tmp.replace(path)
    print(path.name, digest(path))


def profile(d, xs):
    """Signed model-minus-reference displacements in source-image coordinates."""
    i = int(np.argmax(np.abs(d)))
    return dict(**stats(d), signed_mean=round(float(d.mean()), 4),
                peak_at=int(xs[i]), signed_peak=round(float(d[i]), 4))


def vertical_rays(k, v, x):
    """Bound the foot on the requested rays at or below the cut through the shin."""
    u, h = projection(k, PITCH[k], v=v)
    start = UPPER[k][0]
    edges = project.E
    edges = edges[h[edges].max(axis=1) >= start]
    bounds = crossings(u, h, x, edges)
    left, right = crossings(h, u, np.array([float(start)]))[0]
    clipped = (x >= left) & (x <= right)
    bounds[clipped, 0] = start
    assert (bounds[:, 0] >= start).all() and np.isfinite(bounds).all()
    return bounds


def outlines(k, v):
    ys, rows, columns, underside = errors(k, PITCH[k], v=v)
    start, spans = UPPER[k]
    xs = np.concatenate([np.arange(a, b+1) for a, b in spans])
    mask = REF[k+'_mask'][start:, xs]
    assert mask.any(axis=0).all() and not mask[0].any()
    target = mask.argmax(axis=0) + start
    upper = vertical_rays(k, v, xs+.5)[:, 0]
    clipped = upper == start
    section = {}
    for lo, end in [(40, 400), (400, 570), (570, 650), (650, 720),
                    (720, 760), (760, 780), (780, 786), (786, 800)]:
        m = (ys >= lo) & (ys < end)
        section[f'{lo}-{ys[m][-1]}'] = {
            side: profile(rows[m, i], ys[m]) for i, side in enumerate(('left', 'right'))}
    return dict(cut_row=start, upper_columns_inclusive=spans,
                upper_columns_at_cut=xs[clipped].tolist(),
                upper_columns_px=profile(upper-target, xs),
                upper_per_span_px=[profile((upper-target)[m], xs[m]) for m in
                                   [(xs >= a) & (xs <= b) for a, b in spans]],
                lower_columns_inclusive=[int(columns.min()), int(columns.max())],
                lower_columns_px=profile(underside, columns), sides_by_row_px=section)


def lateral_forefoot(v):
    """Compare elevations at mirror-related columns, without moving either camera."""
    front = np.arange(343, 359)
    back = 561 - front  # (front + .5) + (back + .5) = 278.5 + 283.5
    model_front = vertical_rays('front', v, front+.5)[:, 0]
    model_back = vertical_rays('back', v, back[::-1]+.5)[::-1, 0]
    ref_front = REF['front_mask'][650:, front].argmax(axis=0) + 650
    ref_back = REF['back_mask'][650:, back].argmax(axis=0) + 650
    return dict(front_columns=front.tolist(), back_columns=back.tolist(),
                front_reference_px=ref_front.tolist(), back_reference_px=ref_back.tolist(),
                front_model_px=model_front.round(4).tolist(), back_model_px=model_back.round(4).tolist(),
                reference_back_minus_front_mean_px=round(float((ref_back-ref_front).mean()), 4),
                model_back_minus_front_mean_px=round(float((model_back-model_front).mean()), 4),
                model_minus_reference_front=profile(model_front-ref_front, front),
                model_minus_reference_back=profile(model_back-ref_back, back))


def geometry(root, name, baseline, reference):
    path = root / 'work' / (name+'L.npz')
    with np.load(path, allow_pickle=False) as data:
        v = data['v'].astype(float)
        assert v.shape == baseline['v'].shape and np.isfinite(v).all()
        for key in ('ids', 'q'):
            if name == 'reopen' or key in data:
                assert np.array_equal(data[key], baseline[key]), f'{path} changed {key}'
        if 'f' in data:
            tri = path
            faces = data['f']
        else:
            assert name != 'reopen'
            tri = R1_MESH
            faces = baseline['f']
        project.E = project.edge_table(faces)
        movement = np.linalg.norm(v - baseline['v'], axis=1)
        extra = dict(changed_vertices=int(np.count_nonzero(movement)),
                     maximum_displacement_BU=float(movement.max()),
                     mean_displacement_BU=float(movement.mean()),
                     ids_checked='ids' in data, quads_checked='q' in data,
                     triangles_match_r1=bool(np.array_equal(faces, baseline['f'])))
    local = v*1000 - [0., 66.7, 18.]
    measures = compare(local, PITCH['front'], PITCH['back'])
    views = {k: {**measures['elevated'].get(k, measures['horizontal'][k]),
                 'nearest_boundary_px': delivery.lower_contour(k, PITCH[k], local)} for k in VIEWS}
    result = dict(reference=reference, pixel_scale_BU=.00025, local_origin_BU=[0, .0667, .018],
                  mesh_file=str(path.relative_to(root)), mesh_sha256=digest(path), views=views,
                  horizontal=measures['horizontal'], dorsal=measures['dorsal'],
                  rear_heel=measures['rear_heel'], forefoot_projection=measures['forefoot_projection'],
                  triangles_from=str(tri.relative_to(root)) if tri.is_relative_to(root)
                  else '../work/reopenL.npz')
    extra['boundaries'] = {k: outlines(k, local) for k in VIEWS}
    extra['lateral_forefoot'] = lateral_forefoot(local)
    for k in VIEWS:
        m = extra['boundaries'][k]['lower_columns_px']
        assert all(m[a] == b for a, b in views[k]['sole_columns_abs_error_px'].items())
    return local, result, extra


def ledger(root, draft=False):
    path = root / 'records' / ('studies.jsonl' if draft else 'frames.jsonl')
    rows = {}
    for line in path.read_text().splitlines():
        if line.strip():
            entry = json.loads(line)
            rows[entry['path'], entry['sha256']] = entry
    return rows


def png_columns(path, k, local):
    """Use every native PNG column. Return records in original 566x887 coordinates."""
    with Image.open(path) as im:
        assert im.mode == 'RGB' and im.format == 'PNG'
        rgb = np.array(im, dtype=np.int16)
    scale = rgb.shape[1] // 566
    start, spans = UPPER[k]
    xs = np.arange(73, 496) if k == 'inner' else np.arange(203, 362)
    upper = np.isin(xs, np.concatenate([np.arange(a, b+1) for a, b in spans]))
    native = (xs[:, None]*scale + np.arange(scale)).ravel()
    mask = (rgb[start*scale:, native, 0]-rgb[start*scale:, native, 2]) > 14
    assert mask.any(axis=0).all()
    measured = np.c_[start + mask.argmax(0)/scale, 887 - mask[::-1].argmax(0)/scale]
    predicted = vertical_rays(k, local, (native+.5)/scale)
    original = REF[k+'_mask'][start:, xs]
    target = np.c_[start + original.argmax(0), 887 - original[::-1].argmax(0)]
    model = vertical_rays(k, local, xs+.5)
    avg = measured.reshape(len(xs), scale, 2).mean(axis=1)
    details = {}
    rows = {}
    for i, valid in enumerate([upper, np.ones_like(upper)]):
        edge = ('upper', 'lower')[i]
        details[edge] = dict(
            png_vs_mesh_px=stats((measured-predicted)[np.repeat(valid, scale), i]),
            png_vs_f01_px=stats((avg-target)[valid, i]))
        for j in np.where(valid)[0]:
            rows[k, edge, int(xs[j])] = (int(target[j, i]), round(float(model[j, i]), 6),
                                          float(avg[j, i]))
    return details, rows


def write_edges(r1, r2):
    assert r1.keys() == r2.keys()
    path = HERE/'edge-comparison.csv'
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', newline='') as file:
        out = csv.writer(file)
        out.writerow(['view', 'edge', 'column', 'F01_px', 'R1_mesh_px', 'R2_mesh_px',
                      'R1match_png_px', 'R2_png_px'])
        for key, (target, first, png1) in r1.items():
            reference, second, png2 = r2[key]
            assert target == reference
            out.writerow([*key, target, first, second, png1, png2])
    tmp.replace(path)
    print(path.name, len(r1), 'rows', digest(path))


def check_frames(root, directory, local, expected, originals, draft=False, trace=None):
    log = ledger(root, draft)
    verified, details = {}, {}
    for k in VIEWS:
        path = directory / (k+'.png')
        record = delivery.image_check(k, PITCH[k], local, path)
        record['png'] = str(path.relative_to(root))
        key = record['png'], record['sha256']
        if key not in log:
            raise ValueError(f'PNG missing from frame ledger or digest changed: {path}')
        row = log[key]
        assert row['source_sha256'] == expected, f'Unexpected render source: {path}'
        assert row['engine'] == 'CYCLES' and row['mode'] == 'cut'
        assert (row['w'], row['h']) == (record['width'], record['height'])
        original = originals[k]
        assert np.allclose(row['matrix'], original['matrix'], rtol=0, atol=1e-6)
        assert abs(row['scale']-original['scale']) < 1e-7 and abs(row['scale']-.22175) < 1e-7
        settings = ('w', 'h', 'samples', 'adaptive_min', 'threshold')
        same = all(row[x] == original[x] for x in settings)
        if not draft:
            assert row['w'] == 1132 and row['h'] == 1774
        record.update(source_sha256=expected, engine=row['engine'], samples=row['samples'],
                      camera_matrix_reprojection_px=delivery.matrix_check(k, PITCH[k], local, row))
        verified[k] = record
        details[k] = dict(same_matrix_within_1e_6=True, same_sampling_and_size_as_R1=same,
                          **{x: row[x] for x in settings})
        details[k]['vertical_at_threshold_14'], positions = png_columns(path, k, local)
        if trace is not None:
            trace.update(positions)
        if not draft:
            details[k]['color_vs_original_px_by_threshold'] = sample(path, k)
    return verified, details


def official(root, local, result, extra, originals, trace=None):
    source = json.loads((root/'records/model.json').read_text())['sha256']
    assert re.fullmatch(r'[0-9a-f]{64}', source)
    result['blend_sha256_from_model_record'] = source
    result['render_verification'], extra['png_checks'] = check_frames(
        root, root/'review/color', local, source, originals, trace=trace)


def metrics(data, extra):
    by_view = {}
    for key, v in data['views'].items():
        by_view[key] = dict(row=v['row_abs_error_px']['mae'],
                            lower_rows=v['lower_foot_rows_abs_error_px']['mae'],
                            nearest=v['nearest_boundary_px']['mae'],
                            upper=extra['boundaries'][key]['upper_columns_px']['mae'],
                            underside=v['sole_columns_abs_error_px']['mae'])
    by_view['landmarks'] = dict(dorsal=data['dorsal']['mid_dorsal_x42_to_68_abs_error_px']['mae'],
                                heel=data['rear_heel'][-1]['edge_errors_px']['mae'],
                                toes=data['forefoot_projection'][-1]['error_px']['mae'])
    return by_view


def main():
    if not __debug__:
        raise RuntimeError('Run without -O to keep the original validation checks enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--r1', action='store_true', help='reproduce R1 and stop')
    mode.add_argument('--study', nargs='+', help='R2 candidate prefixes, e.g. mix')
    mode.add_argument('--geometry', action='store_true', help='R2 readback before final renders')
    args = parser.parse_args()
    assert [PITCH[k] for k in VIEWS] == [1.25, 0., 2.25]
    audited = input_audit()
    frozen = json.loads((OLD/'final.json').read_text())
    rows = ledger(R1)
    originals = {k: rows[r['png'], r['sha256']] for k, r in frozen['render_verification'].items()}
    with np.load(R1_MESH, allow_pickle=False) as mesh:
        base = {key: mesh[key] for key in ('v', 'ids', 'q', 'f')}
    assert np.array_equal(base['ids'], project.A['ids'])
    local, r1, old_extra = geometry(R1, 'reopen', base, audited)
    official(R1, local, r1, old_extra, originals)
    assert r1 == frozen, 'R1 frozen projection does not reproduce'
    source = r1['blend_sha256_from_model_record']
    matched = R2/'review/r1match'
    match_trace = {}
    if all((matched/(k+'.png')).is_file() for k in VIEWS):
        matched_png, details = check_frames(R2, matched, local, source, originals, trace=match_trace)
        old_extra.update(r1match=matched_png, r1match_checks=details)
    previous = metrics(r1, old_extra)
    print('R1 reproduced', previous)
    if args.r1:
        write('r1.json', r1)
        write('r1-profile.json', old_extra)
        return
    for name in args.study or ['reopen']:
        if not re.fullmatch(r'[A-Za-z0-9_-]+', name):
            parser.error('Use the filename prefix only, e.g. --study mix')
        local, result, extra = geometry(R2, name, base, audited)
        if args.study:
            output = f'study-{name}.json'
            for draft, directory in [(False, R2/'review'/name), (True, R2/'work/tests'/name)]:
                if all((directory/(k+'.png')).is_file() for k in VIEWS):
                    result['render_verification'], extra['png_checks'] = check_frames(
                        R2, directory, local, result['mesh_sha256'], originals, draft)
                    break
        elif args.geometry:
            output = 'readback-geometry.json'
        else:
            output = 'reference.json'
            trace = {}
            official(R2, local, result, extra, originals, trace)
            if match_trace:
                write_edges(match_trace, trace)
                extra['r1match_checks'] = old_extra['r1match_checks']
        current = metrics(result, extra)
        difference = {k: {x: round(value-previous[k][x], 4) for x, value in values.items()}
                      for k, values in current.items()}
        result['vs_r1'] = dict(r1_mesh_sha256=r1['mesh_sha256'], r1_confirmed=True,
                               r1_lateral_forefoot=old_extra['lateral_forefoot'],
                               r1_mae_px=previous, current_mae_px=current,
                               current_minus_r1_mae_px=difference, **extra)
        if 'r1match' in old_extra:
            result['vs_r1']['r1match'] = old_extra['r1match']
        print(name, 'MAE change (px)', difference)
        write(output, result)


if __name__ == '__main__':
    main()
