"""Read source PNGs and print display-referred color distributions for fixed regions."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image

art = Path(__file__).resolve().parent
root = art.parents[4]
official = root / 'Megumin_3D_Reference/00_live2d_originals'
old = art.parents[1] / 'stageC2-6/review/C25C/color'


def image(path):
    with Image.open(path) as img:
        return np.asarray(img.convert('RGBA'), dtype=np.int16)


def hx(rgb):
    return '#%02X%02X%02X' % tuple(rgb[:3].astype(int))


def region(name, im, rect, material=''):
    x1, y1, x2, y2 = rect
    pix = im[y1:y2, x1:x2]
    r, g, b, a = pix.transpose(2, 0, 1)
    keep = a == 255
    if material == '披肩':
        keep &= (r > 132) & (g > 80) & (b < 155) & (r-b > 55) & (g-b > 24)
    elif material == '外套':
        keep &= (r > 35) & (r < 110) & (abs(r-b) < 18) & (g < 94)
    elif material == '内衬':
        keep &= (r > 80) & (r < 166) & (r-b > 42)
    elif material == '肤色':
        keep &= (r > 190) & (r-b > 17) & (g > 117)
    elif material == '靴筒':
        keep &= (r > 45) & (r < 155) & (r-b > 28) & (g > 33)
    elif material == '粉裙':
        keep &= (r > 169) & (r-g > 24) & (b >= g) & (b > 122)
    elif material == '金扣':
        yy, xx = np.mgrid[y1:y2, x1:x2]
        keep &= ((xx-(x1+x2)/2)**2 + ((yy-(y1+y2)/2)*(x2-x1)/(y2-y1))**2) < ((x2-x1)/2)**2
    sample = pix[keep, :3]
    if not len(sample):
        print(name, '未覆盖测点')
        return
    y = sample @ np.array([.2126, .7152, .0722])
    low, high = np.percentile(y, [5, 95]).round().astype(int)
    print(name, hx(np.median(sample, axis=0).round()), f'{low}–{high}', len(sample))


def line(im, x, ys):
    for y in ys:
        print(f'({x},{y})', hx(np.median(im[y-1:y+2, x-1:x+2], axis=(0, 1))))


def render(folder):
    f = image(folder / 'front.png')
    b = image(folder / 'back.png')
    assert f.shape == b.shape == (2000, 1120, 4)
    region('正面披肩', f, (282, 305, 528, 414), '披肩')
    region('背面披肩', b, (300, 290, 810, 429), '披肩')
    region('胸扣', f, (530, 319, 590, 379), '金扣')
    region('前袖', f, (158, 609, 308, 806), '外套')
    region('背摆中央', b, (385, 738, 739, 1430), '外套')
    region('正中里衬', f, (537, 960, 581, 1450), '内衬')
    region('正面粉裙', f, (482, 702, 643, 854), '粉裙')
    region('右腿肤色', f, (417, 912, 526, 1049), '肤色')
    region('右靴筒', f, (408, 1510, 467, 1694), '靴筒')
    line(f, 450, [990, 1026, 1042])
    line(f, 454, [1820, 1836, 1878])


def references():
    h = image(official / 'live2d_halfbody_front.png')
    f = image(official / 'live2d_fullbody_front.png')
    l = image(official / 'live2d_legs_boots_highres.png')
    t = image(root / 'classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/textures/texture_00.png')
    region('图集披肩', t, (950, 114, 1212, 235), '披肩')
    region('半身披肩', h, (66, 248, 172, 289), '披肩')
    region('图集胸扣', t, (585, 14, 649, 71), '金扣')
    region('图集外套', t, (1062, 309, 1262, 640), '外套')
    region('半身衣袖', h, (216, 318, 265, 455), '外套')
    region('里衬', f, (112, 360, 135, 435), '内衬')
    region('半身粉裙', h, (142, 394, 211, 449), '粉裙')
    region('右腿肤色', l, (85, 43, 221, 245), '肤色')
    region('右靴筒', l, (95, 760, 157, 969), '靴筒')
    line(l, 153, [210, 218, 242])
    line(l, 156, [1138, 1146, 1154])


print('区域、显示色中位数、Y′ 第 5–95 百分位、样本数')
references()
print('C25C')
render(old)
if '--new' in sys.argv:
    print('C26B')
    render(art.parent / 'review/color')
