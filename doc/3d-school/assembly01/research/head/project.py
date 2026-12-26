"""Measure the unmodified D02 render at source resolution, without writing any image."""
from pathlib import Path
import json
import numpy as np
from PIL import Image

HOME = Path(__file__).resolve().parent
SCHOOL = HOME.parents[2]
SOURCE = SCHOOL / 'stage1g/blender_d02/review/d02'
REF = SCHOOL / 'body01/research/head_fit/d02.json'


def bounds(mask):
    i = np.flatnonzero(mask)
    return (int(i.min()), int(i.max())) if i.size else None


def span(mask):
    i, j = bounds(mask)
    return j + 1 - i


def main():
    source = json.loads(REF.read_text())
    w, h = source['front_projection']['width_px'], source['front_projection']['height_px']
    H = source['front_projection']['H_px']
    all_names = 'front m45 p45 m90 p90 up down back face check'.split()
    data = {'images_px': {}, 'head_unit_px_from_record': H}
    for name in all_names:
        with Image.open(SOURCE / (name + '.png')) as image:
            image.load()
            assert image.size == (w, h) and image.mode == 'RGB'
            data['images_px'][name] = image.size
    a = np.asarray(Image.open(SOURCE / 'front.png')).astype(np.int16)
    r, g, b = a.transpose(2, 0, 1)
    hair = (g < 180) & (r < 180)
    skin = (r - b > 14) & (r > 145) & (g > 96) & (g - b > 2)
    red = (r-g > 36) & (r > 95) & (g < 126) & (b-g > 10)
    hair_top, hair_tip = bounds(hair.any(axis=1))
    chin = bounds(skin.any(axis=1))[1]
    iris = []
    for lo, hi in [(380,468), (630,720)]:
        x0, x1 = bounds(red[528:603, lo:hi].any(axis=0))
        iris.append(lo + (x0 + x1 + 1) * .5)
    data['front'] = {
        'crown_row': hair_top,
        'chin_row': chin,
        'lowest_lock_row': hair_tip,
        'head_inclusive_px': chin - hair_top + 1,
        'locks_below_chin_px': hair_tip - chin,
        'outermost_hair_width_px': span(hair.any(axis=0)),
        'main_hair_width_row620_px': span(hair[620]),
        'visible_skin_span_row560_px': span(skin[560]),
        'visible_skin_span_row720_px': span(skin[720]),
        'red_iris_x_midranges_px': iris,
        'iris_separation_px': iris[1] - iris[0],
    }
    data['front_relative_to_H'] = {key[:-3]: round(value / H, 6)
        for key, value in data['front'].items() if key.endswith('_px') and not isinstance(value, list)}
    data['source'] = str(SOURCE.relative_to(SCHOOL))
    data['note'] = 'D02 original material render. Color thresholds are approximate. Rows are zero-based. The visible skin span includes eyes and fringe between both outer skin points.'
    (HOME / 'projection.json').write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n')
    print(data['front'], data['front_relative_to_H'])


if __name__ == '__main__':
    main()
