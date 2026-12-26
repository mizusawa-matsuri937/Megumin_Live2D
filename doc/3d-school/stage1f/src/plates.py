"""Lay out the two matched sets of orthographic stills from photos.py.

python3 -B src/plates.py                 # all boards
python3 -B src/plates.py --baseline      # 1E-only layout test under work/

All crops are functions of the camera and the column, never the revision.
No retouching, shape or colour corrections. Rulers sit behind the RGBA stills.
"""
import argparse
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'proof/native'
PAPER = '#FAF9F7'
FIELD = '#EDECEF'
CLAY = '#ECF0F3'
INK = '#352F35'
MUTED = '#6D656A'
PREV = '#596877'
RED = '#903047'
GOLD = '#B3884E'
LINE = '#D8D1CF'
GUIDE = '#C5C8CF'
FONTS = {
    'cn': ('Hiragino Sans GB', 0), 'cnm': ('Hiragino Sans GB', 2),
    'bold': ('Avenir Next', 0), 'latin': ('Avenir Next', 2),
    'mono': ('Menlo', 0),
}


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def inspect(label):
    folder = SOURCE / label
    report = json.loads((folder / 'cameras.json').read_text())
    src = (ROOT if label == '1F' else ROOT.parent / 'stage1e') / report['blend']
    assert report['sha256'] == digest(src), f'Stale source: {label}'
    assert report['script_sha256'] == digest(ROOT / 'src/photos.py')
    assert len(report['views']) == 30
    assert not report['unpacked'] and not report['linked']
    assert {p.stem for p in folder.glob('*.png')} == set(report['views'])
    margins = []
    for name, values in report['views'].items():
        path = folder / (name + '.png')
        assert values['sha256'] == digest(path)
        assert values['type'] == 'ORTHO' and values['sensor_fit'] == 'VERTICAL'
        with Image.open(path) as frame:
            assert frame.mode == 'RGBA' and list(frame.size) == values['resolution']
            w, h = frame.size
            # The shoulders and torso may leave the study area. Check the crown,
            # both sides of the face and the full hat brim independently.
            band = {'head': .58, 'hat': .60, 'bare': .72, 'clay': .72, 'close': .8}
            top = frame.getchannel('A').crop((0, 0, w, int(h * band[values['style']])))
            left, y, right, _ = top.getbbox()
            margin = min(left, y, w - right)
            assert margin > 1, (label, name, 'clipped head or brim', margin)
            margins.append((margin, name))
    print(f'{label}: {len(margins)} source images checked, tightest top/side margin {min(margins)} px')
    return {name: {k: v for k, v in data.items() if k != 'sha256'}
            for name, data in report['views'].items()}


@lru_cache(maxsize=32)
def font(name, size):
    path, index = FONTS[name]
    return ImageFont.truetype('/System/Library/Fonts/' + path + '.ttc', size, index=index)


def header_mark(size):
    # Same small enamel diamond as the local comparison page.
    logo = Image.new('RGBA', (128, 160))
    draw = ImageDraw.Draw(logo)

    def polygon(points, color):
        draw.polygon([(round(x * 4), round(y * 4)) for x, y in points], fill=color)

    polygon([(16, 1), (31, 20), (16, 39), (1, 20)], GOLD)
    polygon([(16, 3.3), (29, 20), (16, 36.7), (3, 20)], PAPER)
    polygon([(16, 6), (27, 20), (16, 34), (5, 20)], RED)
    polygon([(16, 10), (17.7, 17.8), (23, 20), (17.7, 22.2),
             (16, 30), (14.3, 22.2), (9, 20), (14.3, 17.8)], '#FFF3D7')
    return logo.resize((round(size * .8), size), Image.Resampling.LANCZOS)


class Sheet:
    def __init__(self, key, title, note, cells, size, cameras, dest,
                 pair=False, guides=(), columns=None, preview=False):
        self.key, self.cameras, self.dest = key, cameras, dest
        self.pair = pair
        self.labels = ('1E',) if preview else (('1E', '1F') if pair else ('1F',))
        cw, ch = size
        columns = columns or len(cells)
        scale = max(.89, columns * cw / 2500)
        self.scale = scale
        px = self.px
        margin, sidebar = px(48), (px(125) if pair or guides else 0)
        gap, row_gap = px(13), px(19)
        chart_x = margin + sidebar
        band_h, heading_h = px(142), px(70)
        rows = len(cells) // columns
        assert rows * columns == len(cells)
        width = chart_x + columns * cw + (columns - 1) * gap + margin
        height = band_h + rows * heading_h + len(self.labels) * rows * (ch + row_gap) + px(24)
        self.canvas = Image.new('RGB', (width, height), PAPER)
        self.g = ImageDraw.Draw(self.canvas)
        logo = header_mark(px(37))
        self.canvas.paste(logo, (margin, px(22)), logo)
        self.text(margin + px(42), px(49), '惠惠   /   红魔校服', 23, RED, 'cnm')
        self.text(margin + px(276), px(48), 'HEAD STUDY', 21, MUTED, 'latin')
        self.text(width - margin, px(48), self.labels[-1] + '     /     ' + key[:2] + '   —   09',
                  21, RED, 'mono', 'rs')
        self.text(margin, px(115), title, 48, INK, 'cnm')
        self.text(width - margin, px(112), note, 25, MUTED, 'cn', 'rs')
        self.g.line((margin, band_h, width - margin, band_h), fill=LINE, width=px(2))
        y = band_h
        for page_row in range(rows):
            stripe = cells[page_row * columns:(page_row + 1) * columns]
            if guides:
                self.text(chart_x - px(23), y + px(45), 'Z / mm', 20, MUTED, 'mono', 'rs')
            for i, (_, text, *_) in enumerate(stripe):
                x = chart_x + i * (cw + gap)
                self.text(x + cw / 2, y + px(46), text, 29, INK, 'cnm', 'ms')
            y += heading_h
            for label in self.labels:
                bg = CLAY if key == '01_clay' else FIELD
                self.g.rectangle((chart_x, y, width - margin - 1, y + ch - 1), fill=bg)
                if self.pair:
                    color = PREV if label == '1E' else RED
                    point = .31 if guides else .46
                    tag_y = y + round(ch * point)
                    self.g.rectangle((margin, tag_y - px(56), margin + px(45), tag_y - px(51)), fill=color)
                    self.text(margin - px(2), tag_y, label, 47, color, 'bold')
                    self.text(margin, tag_y + px(39), '上轮' if label == '1E' else '本轮', 25, color, 'cnm')
                if guides:
                    self.ruler(stripe[0][0], chart_x, width - margin, y, ch, guides)
                for i, (name, _, *crop) in enumerate(stripe):
                    x = chart_x + i * (cw + gap)
                    if i:
                        self.g.rectangle((x - gap, y, x - 1, y + ch - 1), fill=PAPER)
                    self.picture(label, name, x, y, cw, ch, *crop)
                y += ch + row_gap
        self.canvas.save(self.dest / (key + '.png'), compress_level=5)
        print(key, self.canvas.size, flush=True)

    def px(self, value):
        return round(value * self.scale)

    def text(self, x, y, text, size, color, family, anchor='ls'):
        f = font(family, self.px(size))
        self.g.text((round(x), round(y)), text, font=f, fill=color, anchor=anchor)

    def ruler(self, name, x1, x2, y, h, grades):
        data = self.cameras[name]
        assert data['pitch'] == 0
        z = data['target'][2] * 1000
        span = data['scale'] * 1000
        for grade in grades:
            py = y + round(h * (.5 + (z - grade) / span))
            self.g.line((x1 - self.px(14), py, x2 - 1, py), fill=GUIDE, width=self.px(1.5))
            self.text(x1 - self.px(23), py + self.px(7), str(grade), 20, MUTED, 'mono', 'rs')

    def picture(self, label, name, x, y, w, h, field=None, up=0, right=0):
        """Crop in projected millimetres relative to the centre of the camera."""
        with Image.open(SOURCE / label / (name + '.png')) as source:
            sw, sh = source.size
            box = None
            if field:
                density = sh / (self.cameras[name]['scale'] * 1000)
                hh = density * field * .5
                hw = hh * w / h
                cy = sh / 2 - up * density
                cx = sw / 2 + right * density
                box = (cx - hw, cy - hh, cx + hw, cy + hh)
                assert box[0] >= 0 and box[1] >= 0 and box[2] <= sw and box[3] <= sh, (name, box)
            else:
                assert sw * h == sh * w, (name, 'aspect ratio')
            image = source if box is None and (w, h) == (sw, sh) else source.resize(
                (w, h), resample=Image.Resampling.LANCZOS, box=box)
            self.canvas.paste(image, (x, y), image)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--only', type=int, nargs='+')
    args = parser.parse_args()
    cameras = inspect('1E')
    dest = ROOT / ('work/plates-layout' if args.baseline else 'review')
    dest.mkdir(exist_ok=True, parents=True)
    if not args.baseline:
        assert cameras == inspect('1F'), 'Camera or lighting settings diverged'

    def board(key, title, note, cells, *size, **kw):
        if args.only and int(key[:2]) not in args.only:
            return
        Sheet(key, title, note, cells, size, cameras, dest,
              preview=args.baseline, **kw)

    orthos = [(0, '0°   正面'), (45, '45°   斜侧'), (90, '90°   正侧'), (135, '135°   后斜')]
    for key, style, title, note in [
        ('01_clay', 'clay', '裸头灰模', '保留眼核与耳廓，隐藏眉睫、头发与帽子。横线标示模型高度。'),
        ('02_bare', 'bare', '裸头平涂', '保留五官与材质固有色，使用与灰模相同的正交机位。'),
    ]:
        board(key, title, note, [(f'{style}_{d}_0', text) for d, text in orthos],
              648, 756, pair=True, guides=(1480, 1330, 1237))
    board('03_turn', '脱帽五向', '沿水平线对照头顶、双眼、下巴和胸扣的位置。',
          [(f'head_{d}_0', text) for d, text in [
              (0, '0°   正面'), (45, '45°   斜侧'), (70, '70°   近侧'),
              (90, '90°   正侧'), (180, '180°   背面')]],
          640, 880, guides=(1510, 1330, 1237, 1090))
    board('04_detail', '侧脸特写', '脱帽正交近景，两张原片均为 2304 × 2304 像素。',
          [('close_90_0', '90°   正侧'), ('close_45_0', '45°   斜侧')], 2304, 2304)
    board('05_pitch', '俯仰与后斜', '正值为俯视，负值为仰视。六个机位共用一套静态网格。', [
        ('head_0_15', '正面   /   +15°'), ('head_0_30', '正面   /   +30°'),
        ('head_45_20', '斜侧 45°   /   +20°'), ('head_0_-15', '正面   /   -15°'),
        ('head_45_-15', '斜侧 45°   /   -15°'), ('head_135_0', '后斜 135°   /   平视'),
    ], 800, 1100, columns=3)
    board('06_hat', '戴帽半身', '从正面转向后斜，检查前檐、帽尖方向与帽背。',
          [(f'hat_{d}_0', text) for d, text in orthos], 864, 864)
    board('07_clearance', '帽檐与视野', '每个角度先看半身，再看同一原片的眼部放大图。', [
        ('hat_0_15', '俯视 +15°   /   半身'), ('hat_0_15', '俯视 +15°   /   局部', 268, 13),
        ('hat_0_20', '俯视 +20°   /   半身'), ('hat_0_20', '俯视 +20°   /   局部', 268, 13),
    ], 660, 660, pair=True)
    board('08_compare', '头部重构对照', '上下两排的机位、投影和裁切一致。', [
        ('clay_90_0', '裸头灰模   /   90°', 340, 10),
        ('close_90_0', '脱帽   /   90°', 340, 4, 10),
        ('close_45_0', '脱帽   /   45°', 340, 4, 21),
        ('head_0_30', '脱帽   /   俯视 +30°', 365, 67),
        ('hat_0_20', '戴帽   /   俯视 +20°', 292, 15),
    ], 576, 640, pair=True)
    board('09_steep', '斜侧与大俯角对照', '前三列观察眼睑和下颌，后两列检查前檐对双眼的遮挡。', [
        ('head_45_-15', '脱帽 45°   /   -15°', 348, 79, 19),
        ('head_45_20', '脱帽 45°   /   +20°', 348, 77, 19),
        ('head_0_35', '脱帽正面   /   +35°', 348, 66),
        ('hat_45_20', '戴帽 45°   /   +20°', 282, 13),
        ('hat_0_25', '戴帽正面   /   +25°', 282, 13),
    ], 660, 696, pair=True)


if __name__ == '__main__':
    main()
