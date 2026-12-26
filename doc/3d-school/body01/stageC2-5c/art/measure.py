"""Read-only checks of the two official views, wardrobe atlas and uncropped renders."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image


art = Path(__file__).resolve().parent
root = art.parents[4]
body = art.parents[1]
original = root / 'Megumin_3D_Reference/00_live2d_originals'


def read(path):
    with Image.open(path) as img:
        return np.asarray(img.convert('RGBA'))


def sample(img, x, y, radius=1):
    area = img[y-radius:y+radius+1, x-radius:x+radius+1, :3]
    return np.median(area, axis=(0, 1)).astype(int)


def hexcolor(rgb):
    return '#%02X%02X%02X' % tuple(rgb)


def intervals(mask, first):
    delta = np.diff(np.r_[0, mask, 0])
    return list(zip(first+np.where(delta==1)[0], first+np.where(delta==-1)[0]))


def central_width(img, x0, x1, y, threshold):
    """Column limits are half-open pixel intervals. The fold includes both seam lines."""
    groups = intervals(img[y, x0:x1, 0] > threshold, x0)
    assert len(groups) in (2, 3) and groups[0][0]==x0 and groups[-1][1]==x1
    total = groups[-1][0] - groups[0][1]
    bright = groups[1][1] - groups[1][0] if len(groups) == 3 else 0
    return bright, total


def color_report(name, img):
    print(name)
    for y in [570, 598, 615, 642, 677, 706, 735, 759, 798, 830, 879]:
        l, c, r = [sample(img, x, y, 3) for x in (539, 642, 748)]
        contrast = (l[1] + r[1])/2 - c[1]
        print(f'y={y}  {hexcolor(l)}  {hexcolor(c)}  {hexcolor(r)}  ΔG={contrast:.1f}')


t = read(root / 'classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/textures/texture_00.png')
h = read(original / 'live2d_halfbody_front.png')
f = read(original / 'live2d_fullbody_front.png')
b = read(body / 'stageC2-5b/review/after/waist.png')

for (img, x0, x1, y, threshold) in [(t, 827, 950, 899, 215), (h, 158, 200, 421, 210),
                                   (f, 110, 140, 278, 210)]:
    assert central_width(img, x0, x1, y, threshold)[0] > 0
    assert central_width(img, x0, x1, y+1, threshold)[0] == 0
for img, x, y, x2, main, x3, y3, shadow in [
        (t, 888, 825, 821, '#FDC6CC', 887, 910, '#B58596'),
        (h, 180, 397, 160, '#F5C8CD', 179, 430, '#AE8796')]:
    assert hexcolor(sample(img, x, y)) == hexcolor(sample(img, x2, y)) == main
    assert hexcolor(sample(img, x3, y3)) == shadow
print('图集行坐标   纵向位置    中央亮面 / 当行褶宽')
for y in [805, 825, 845, 860, 880, 890, 895, 899, 900, 920, 940, 960, 980]:
    lit, width = central_width(t, 827, 950, y, 215)
    print(f'{y}     {(y-805)/187:6.1%}     {lit:2d} / {width:2d} = {lit/width:.1%}')
color_report('C25B', b)

if '--compare' in sys.argv:
    c = read(art.parent / 'review/waist.png')
    assert b.shape == c.shape == (1140, 1280, 4) and not np.array_equal(b, c)
    color_report('C25C', c)
    board = read(art / '01_pleat.png')
    assert board.shape == (2856, 4032, 4)
    for img, x in [(b, 1376), (c, 2696)]:
        assert np.array_equal(board[266:1406, x:x+1280], img)
        zoom = img[530:1100, 320:960].repeat(2, 0).repeat(2, 1)
        assert np.array_equal(board[1554:2694, x:x+1280], zoom)
    assert np.array_equal(board[266:1406, 60:1332], h[298:488, 74:286].repeat(6, 0).repeat(6, 1))
    target = board[1554:2694, 56:1336]
    raw = t[791:1076, 727:1047].repeat(4, 0).repeat(4, 1)
    opaque = raw[:, :, 3] == 255
    assert np.array_equal(target[opaque], raw[opaque])
    print('两版完整画面、放大细节、半身局部与图集不透明像素逐项核对通过。')

    # This threshold indicates how the light tapers in the 3D projection.
    # It is independent of the raw color cut used to read the flat art.
    print('C25C 横向明暗分布')
    for y in [570, 615, 642, 677, 690, 706, 720, 725, 730, 732, 735, 745, 760]:
        row = c[y, 540:748, 1].astype(float)
        i, j = np.argmin(row[:102]), np.argmin(row[102:])+102
        threshold = (row[0]+row[-1])/2 - 20
        n = np.count_nonzero(row[i:j+1] >= threshold)
        print(f'y={y}  {(y-530)/402:.1%}   {n}/{j-i+1} = {n/(j-i+1):.1%}')
