"""Read-only checks of source colors, buckle projection and reference plate."""
from pathlib import Path
from collections import Counter
import numpy as np
from PIL import Image

out = Path(__file__).resolve().parent
root = out.parents[4]
original = root / 'Megumin_3D_Reference/00_live2d_originals'


def read(path):
    with Image.open(path) as image:
        return np.asarray(image.convert('RGBA'))


def point(image, x, y):
    rgb = np.median(image[y-1:y+2, x-1:x+2, :3], axis=(0, 1))
    return '%02X%02X%02X' % tuple(rgb.astype(int))


def freq(image, x, y, w, h):
    roi = image[y:y+h, x:x+w]
    pixels = roi[roi[:, :, 3] == 255, :3] @ [65536, 256, 1]
    return Counter(f'{v:06X}' for v in pixels.tolist()).most_common(4)


full = read(original / 'live2d_fullbody_front.png')
half = read(original / 'live2d_halfbody_front.png')
legs = read(original / 'live2d_legs_boots_highres.png')
atlas = read(root / 'classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/textures/texture_00.png')
plate = read(out / 'official.png')
assert plate.shape == (2180, 2560, 4)

for x, y, scale, data in [(40, 220, 2, full), (598, 220, 8, half[335:410, 111:256]),
                           (1860, 220, 1, legs)]:
    src = data.repeat(scale, axis=0).repeat(scale, axis=1)
    assert np.array_equal(plate[y:y+len(src), x:x+src.shape[1]], src)
print('原图三个显示区逐像素一致。')

metal = freq(atlas, 1135, 790, 110, 154)
assert metal[1] == ('C7BDC6', 426) and metal[3] == ('7A6B83', 233)
skirt = freq(atlas, 747, 285, 273, 205)
boots = freq(legs, 89, 766, 79, 130)
colors = [
    point(atlas, 1178, 782), metal[1][0], skirt[0][0],
    freq(atlas, 790, 990, 225, 66)[0][0], freq(atlas, 1060, 236, 165, 304)[0][0],
    freq(atlas, 110, 362, 440, 572)[1][0],
    point(legs, 125, 224), point(legs, 125, 65), point(legs, 135, 282),
    point(legs, 496, 340), freq(legs, 65, 661, 40, 52)[0][0], boots[2][0],
    point(legs, 113, 739), point(legs, 135, 1181), point(atlas, 1227, 1014),
    metal[3][0], skirt[1][0], freq(atlas, 130, 1130, 346, 84)[0][0]]
assert colors == [point(plate, 90 + (i % 6)*415, 1730 + (i // 6)*117) for i in range(18)]
print('图板色块与原图逐项一致。', *colors)
assert [v for v, _ in freq(half, 142, 392, 57, 66)[:2]] == ['F5C8CD', 'AE8796']
assert freq(half, 144, 456, 58, 15)[0][0] == '70534E'
assert freq(atlas, 1060, 236, 165, 304)[1][0] == '383139'
assert freq(atlas, 110, 362, 440, 572)[0][0] == '6C2830'
assert boots[0][0] == '71553F'
assert point(legs, 127, 686) == '2A1D17'
assert [point(legs, 129, y) for y in [1120, 1160]] == ['7C5E46', '5F4531']

# Compute ranges in original texture coordinates. Never transform the source files.
r, g, b, a = atlas[790:944, 1135:1245].astype(int).transpose(2, 0, 1)
y, x = np.nonzero((g >= 77) & (b > g+2) & (r < b+15) & (a > 127))
c = np.array([1189.5, 868.5])
axis = np.array([0.315, 1.0]) / np.hypot(0.315, 1.0)
normal = np.array([-axis[1], axis[0]])
pts = np.column_stack([x+1135, y+790]) - c
width, height = [np.ptp(pts @ v) + 1 for v in [axis, normal]]
print(f'银色区域沿框长、短轴投影约 {width:.1f} × {height:.1f} px。')
assert abs(width - 124.3) < 0.1 and abs(height - 72.2) < 0.1
for dist in (-90, 73):
    pts = (c + dist * axis + np.arange(-45, 46)[:, None] * normal).round().astype(int)
    width = np.sum(atlas[pts[:, 1], pts[:, 0], 3] > 127)
    print(f'沿长轴偏移 {dist:+} px 处带身宽 {width} px。')
    assert width == 52


def check_plates(request):
    import json
    review = out.parent / 'review'
    camera = json.loads((out.parent / 'records/cameras.json').read_text())
    assert camera['buckle']['angles'] == [-27, 18]
    assert camera['back']['angles'] == [180, 0]
    assert all(camera[k]['angles'] == [0, 0] for k in ('overall', 'legs', 'belt'))

    def frame(board, source, x, y):
        h, w = source.shape[:2]
        assert np.array_equal(board[y:y+h, x:x+w], source), (x, y, w, h)

    layouts = {
        'belt': ('01_belt.png', (2894, 3336), [
            ('belt', (56, 266), (1688, 266)), ('buckle', (127, 1208), (1759, 1208))]),
        'legs': ('02_legs.png', (2014, 2860), [('legs', (936, 266), (1886, 266))]),
        'body': ('03_body.png', (2084, 2846), [('overall', (56, 266), (978, 266)),
                                             ('back', None, (1900, 266))])}
    for name in request or layouts:
        filename, shape, checks = layouts[name]
        board = read(out / filename)
        assert board.shape[:2] == shape
        for key, left, right in checks:
            before = read(review / 'before' / (key + '.png'))
            after = read(review / 'after' / (key + '.png'))
            assert before.shape == after.shape and not np.array_equal(before, after), key
            assert list(after.shape[1::-1]) == camera[key]['px']
            if left is not None:
                frame(board, before, *left)
            frame(board, after, *right)
        if name == 'belt':
            frame(board, half[343:405, 111:256].repeat(8, 0).repeat(8, 1), 56, 2339)
            frame(board, plate[945:1445, 598:1758], 1256, 2337)
        if name == 'legs':
            # The nearest-neighbour resizing contains all source texels.
            xs = ((np.arange(654)+0.5) * 848 / 654).astype(int)
            ys = ((np.arange(1226)+0.5) * 848 / 654).astype(int)
            assert np.array_equal(board[266+ys[:, None], 56+xs[None, :]], legs)
        print(filename, '版本、相机尺寸和逐像素比对通过。')


if __name__ == '__main__':
    import sys
    if sys.argv[1:2] == ['--renders']:
        check_plates(sys.argv[2:])
