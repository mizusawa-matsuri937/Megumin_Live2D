"""Generate an offline, lazy-loading A03 gallery from the approved shot registry.

No full-resolution images are changed. Run after the A03 renders have completed.
A02 and master images stay in their original locations. Optional extra.json records
add diagnostics to the last section. Use --progress to stage only ready thumbnails.
"""
import json
import math
import re
import sys
from pathlib import Path

from PIL import Image

A = Path(__file__).resolve().parents[1]
R = A / 'records'
T = A / 'review/thumb'
PREVIOUS = A.parent / 'assembly02'
OFFICIAL = '../../../Megumin_3D_Reference/00_live2d_originals/'
staging = '--progress' in sys.argv

NOTES = {
    'front': '拖动可按 15° 环视。点“领口对照”核对粉领，或选“并排”比较当前角度的 A02 与 A03。',
    'half_front': '看领口的颜色、领带结和鬓发下缘。向左右拖动可切换角度。',
    'rearL': '观察长鬓发旁、领口上沿下方的粉色布面。按 C 可切换到反馈截图的 120° 角度。',
    'rearR': '与另一侧同样角度的领口对照。注意领沿折角和短发投影。',
    'l120': '反馈截图对应的全身机位。按 C 放大并排查看领口，按 0 查看全身。',
    'neckL': '从正侧面比较粉领上沿、折线与鬓发内侧。',
    'neckR': '从另一侧检查领座和肩部的色彩过渡。',
    'jaw': '核对下颌到领口的肤色和领带结两侧的翻领。',
    'under': '仰视 47°，检查下颌、领结与领边之间的明暗层次。',
    'nape': '检查后领颜色，以及短发发梢在颈根附近的投影。',
    'locks': '核对鬓发、披肩和编绳交叠处的颜色与阴影。',
    'boots': '对照靴筒、翻口和靴面的皮革高光。',
    'sole': '切换白模查看鞋跟与前掌的接地轮廓。',
}

# Relative coordinates in the unmodified A03 orthographic renders. The browser
# zooms both images to the same window without creating new image files.
SPOTS = {
    'rearL': dict(u=.592, v=.585, width=.61, height=.54),
    'l120': dict(u=674/1440, v=523/2560, width=174/1440, height=124/2560),
}
REFS = (
    ('official', 'front', '全身正面', 'fullbody_front'),
    ('official_half', 'half_front', '半身正面', 'halfbody_front'),
    ('official_face', 'head_front', '神态与发型', 'face_hat_closeup'),
    ('official_legs', 'legs', '双腿与长靴', 'legs_boots_highres'),
)


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def size(path):
    with Image.open(A / path) as image:
        return image.size


def same_view(old, new):
    """Check the orthographic projection, not just the camera name."""
    if old['w'] * new['h'] != old['h'] * new['w']:
        return False

    def projection(shot):
        m = shot['m']
        yield shot['scale']
        for axis in [0, 1]:
            yield shot.get(('shift_x', 'shift_y')[axis], 0)
            for j in range(3):
                yield m[j][axis]
            yield sum(m[j][axis] * m[j][3] for j in range(3))

    return all(math.isclose(a, b, abs_tol=2e-6, rel_tol=0)
               for a, b in zip(projection(old), projection(new)))


def source_fields(shot):
    item = {k: shot[k] for k in ('id', 'frame', 'title', 'group', 'angle', 'elevation',
                                  'spin', 'w', 'h') if k in shot}
    key = item['id']
    item['src'] = 'review/color/' + key + '.png'
    item['clay'] = 'review/clay/' + key + '.png'
    return item


def direct(shot, baseline):
    """A single rail entry for every camera. P and S add the previous version."""
    item = source_fields(shot)
    key = item['id']
    if not same_view(baseline, shot):
        raise ValueError('Cannot align the A02 reference for ' + key)
    if item['group'] == 'compare':
        # Keep the established #match_front, ... bookmarks for D02 comparisons.
        item.update(id='a02_' + key, title=shot['title'].replace('D02', '原机位'),
                    group='head', spin=False)
    if key in NOTES:
        item['desc'] = NOTES[key]
    if key in SPOTS:
        item['spot'] = SPOTS[key]
    item.update(versionPair=True, aligned=True,
                before='../assembly02/review/color/' + key + '.png',
                beforeClay='../assembly02/review/clay/' + key + '.png',
                beforeTitle='A02 · 材质', beforeClayTitle='A02 · 白模')
    return item


def masters(shots, baseline):
    for key, source, label, image in REFS:
        desc = ('比较两腿的服饰、长靴与靴口。原画和实渲分别适应窗口。'
                if key == 'official_legs' else
                '官方原画戴帽，A03 脱帽。两图姿势与构图不同，各自适应窗口。')
        yield dict(source_fields(shots[source]), id=key, title='原画 · ' + label, spin=False,
                   group='compare', before=OFFICIAL + 'live2d_' + image + '.png',
                   beforeTitle='官方 Live2D', aligned=False, desc=desc)
    for group in ['compare', 'detail']:
        for key, shot in shots.items():
            if baseline[key]['group'] != group:
                continue
            old = baseline[key].get('before')
            if not old:
                continue
            item = dict(source_fields(shot), before=old, beforeTitle=baseline[key]['beforeTitle'],
                        group='compare', spin=False, aligned=True)
            if group == 'compare':
                item.update(title=baseline[key]['title'],
                            desc='沿用 D02 的观察方向，核对眉眼、发型与下颌轮廓。')
            else:
                item.update(id='old_' + key, title='C26B · ' + shot['title'],
                            desc='对照 C26B 定稿机位的服装、肤色与高光。')
                old_clay = old.replace('/color/', '/clay/')
                if (A / old_clay).is_file():
                    item.update(beforeClay=old_clay, beforeClayTitle='C26B · 白模')
            yield item


def extras():
    path = R / 'extra.json'
    if not path.is_file():
        return
    for info in read(path):
        item = {k: info[k] for k in ('id', 'title', 'src', 'desc')}
        for k in ('before', 'beforeTitle', 'aligned', 'clay', 'beforeClay',
                  'beforeClayTitle', 'angle', 'elevation', 'mainTitle'):
            if k in info:
                item[k] = info[k]
        for k in ('src', 'before', 'clay', 'beforeClay'):
            if k not in item:
                continue
            p = (A / item[k]).resolve()
            # Diagnostic renders must come from the current project or an
            # explicitly labelled, read-only reference to the previous assembly.
            if Path(item[k]).is_absolute() or not (p.is_relative_to(A) or
                    k.startswith('before') and p.is_relative_to(PREVIOUS)):
                raise ValueError('External diagnostic path: ' + item[k])
        if staging and not (A / item['src']).exists():
            continue
        w, h = size(item['src'])
        item.update(group='analysis', w=w, h=h, spin=False)
        if item['id'] in ('clearL', 'clearR'):
            item.update(diagnostic=True)
            item.setdefault('angle', 90 if item['id'] == 'clearL' else -90)
            item.setdefault('mainTitle', 'A03 · 隐藏双鬓发')
        if item['id'] == 'collar120':
            item.update(diagnostic=True)
            item.setdefault('angle', 120)
            item.setdefault('mainTitle', 'A03 · 粉领特写')
        if item.get('before'):
            item.setdefault('beforeTitle', '参照图')
            item.setdefault('aligned', False)
        yield item


def collect():
    rows = read(R / 'shots.json')
    shots = {s['id']: s for s in rows}
    baseline = {s['id']: s for s in read(PREVIOUS / 'records/shots.json')}
    if len(rows) != len(shots) or set(shots) != set(baseline):
        raise ValueError('A02 and A03 must have unique, corresponding camera ids')
    if rows[0]['id'] != 'front':
        raise ValueError('First camera must be the A03 front render')
    items = [direct(s, baseline[s['id']]) for s in rows]
    # Adjacent left/right collar shots, immediately after the normal head angles.
    side_ids = ('rearL', 'rearR', 'neckL', 'neckR')
    by_id = {s['id']: s for s in items}
    items = [s for s in items if s['id'] not in side_ids]
    j = items.index(by_id['jaw'])
    items[j:j] = [by_id[k] for k in side_ids]
    items.extend(masters(shots, baseline))
    items.extend(extras())
    if len({i['id'] for i in items}) != len(items):
        raise ValueError('Duplicate gallery id')
    for item in items:
        if not re.fullmatch(r'[a-zA-Z0-9_-]+', item['id']):
            raise ValueError('Invalid gallery id ' + item['id'])
        before = item.get('before')
        if before and (A / before).is_file():
            w, h = size(before)
            item.update(beforeW=w, beforeH=h)
            if item['aligned'] and w * item['h'] != h * item['w']:
                raise ValueError('Misaligned reference ' + item['id'])
    return items


def main():
    items = collect()
    T.mkdir(exist_ok=True, parents=True)
    for item in items:
        src = A / item['src']
        thumb = T / (item['id'] + '.webp')
        item['thumb'] = thumb.relative_to(A).as_posix()
        if src.is_file() and (not thumb.exists() or thumb.stat().st_mtime < src.stat().st_mtime):
            with Image.open(src) as image:
                if image.size != (item['w'], item['h']):
                    raise ValueError('Unexpected PNG dimensions ' + item['id'])
                image.thumbnail((176, 200), Image.Resampling.LANCZOS)
                image.save(thumb, 'WEBP', quality=89)
        if not staging:
            for key in ('src', 'before', 'clay', 'beforeClay', 'thumb'):
                if key in item and not (A / item[key]).is_file():
                    raise FileNotFoundError(item[key])
            if 'clay' in item and size(item['clay']) != (item['w'], item['h']):
                raise ValueError('White model does not match ' + item['id'])
            if 'beforeClay' in item and size(item['beforeClay']) != (item['beforeW'], item['beforeH']):
                raise ValueError('Reference white model does not match ' + item['id'])
    if not staging:
        data = 'window.GALLERY=' + json.dumps(items, ensure_ascii=False, indent=1) + ';\n'
        (R / 'gallery.js').write_text(data, encoding='utf-8')
    print(len(items), 'entries', sum('clay' in i for i in items), 'clay views',
          sum('beforeClay' in i for i in items), 'old clay views',
          sum(i.get('versionPair', False) for i in items), 'A02 comparisons',
          sum((A / i['thumb']).exists() for i in items), 'thumbnails')


if __name__ == '__main__':
    main()
