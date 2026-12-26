"""Offline A02 review index. No full-resolution PNG in the gallery is modified."""
import json
import math
from pathlib import Path
import sys

from PIL import Image

A = Path(__file__).resolve().parents[1]
R = A / 'records'
T = A / 'review/thumb'
staging = '--progress' in sys.argv

# The left rear view shows the nape from the same side as the reported problem.
PRIOR = [
    ('rearL', '左后 105° · 侧颈'),
    ('rearR', '右后 105° · 侧颈'),
    ('jawL', '左侧 90° · 下颌与颈部'),
    ('jawR', '右侧 90° · 下颌与颈部'),
    ('half_l90', '左侧 · 半身'),
    ('half_r90', '右侧 · 半身'),
    ('napeL', '左后斜下 · 后颈'),
    ('napeR', '右后斜下 · 后颈'),
    ('nape', '正后 · 发尾与后领'),
    ('low', '斜仰 · 下颌与颈根'),
    ('under', '仰视 · 下颌底部'),
    ('jaw', '正面 · 下巴与领口'),
    ('locksL', '左鬓发与左肩'),
    ('locksR', '右鬓发与右肩'),
    ('locks', '双鬓发与披肩'),
    ('face', '正脸与神态'),
    ('half_front', '半身正面'),
    ('front', '全身正面'),
]
ANALYSIS = [
    ('clearL', '侧颈无遮挡 · 左', 'art/clearL.png',
     '专门检查颈部轮廓的渲染。临时隐藏两束长鬓发。发根处的横截线是检查遮罩边界，点“并排”可核对同角度完整发型。'),
    ('clearR', '侧颈无遮挡 · 右', 'art/clearR.png',
     '专门检查颈部轮廓的渲染。临时隐藏两束长鬓发。发根处的横截线是检查遮罩边界，点“并排”可核对同角度完整发型。'),
    ('axis', '颈轴与侧面轮廓', 'research/profile/axis.png',
     '对照实际网格截面，检查颈部中线、前后厚度和头部相对肩膀的位置。'),
    ('proportion', '原画与鬓尖落点', 'art/proportion.png',
     '对照官方 Live2D 和 A02，右侧按相同头高对齐下颏，检查发尖、金扣与肩线。帽下的原画头高由双眼间距估算。'),
    ('section_neck', '上颈与下颌截面', 'research/neck/sections.png',
     '检查后发、颈根和下颌附近的曲面衔接。'),
    ('section_hair', '鬓发与衣料', 'research/collision/sections.png',
     '沿三角网格取发束与衣物截线，检查鬓发同披肩、编绳之间的间隙。'),
    ('drape', '鬓发垂落与受力', 'research/physics/drape.png',
     '对照发束从固定处沿肩前下垂的形态与物理分析。静态垂落检查不代表动作中的实时解算。'),
    ('skin', '肤色与明暗', 'research/material/skin.png',
     '对照 A02 正面与颈部接口的渲染取样，检查面颊、下颌、颈部、手部与腿部的明暗关系。'),
    ('motion', '头部姿态余量', 'research/collision/motion.png',
     '102 个刚性单轴姿态的独立抽检。尚未加入骨骼、颈部和发束联动，实际可动范围需在绑定后复测。'),
]
NOTES = {
    'front':'水平拖动可按 15° 切换全身实渲。点击“侧颈对照”直接比较新旧版左后 105° 视图。',
    'half_front':'看下巴到领结的距离、鬓发尖端与胸扣的关系。水平拖动可转到正侧面。',
    'rearL':'左后 105°。检查耳后至衣领的轮廓。点“侧颈对照”可与 A01 并排查看。',
    'rearR':'右后 105°。检查颈根过渡、后发和领口。',
    'neckL':'左侧 90°。从侧面核对颈线、颈部厚度和下颌位置。',
    'neckR':'右侧 90°。从侧面核对颈线、颈部厚度和下颌位置。',
    'jaw':'核对下颌、颈部和领口之间的过渡。',
    'under':'仰视 47°，看下巴下方和领带结之间的空间。',
    'nape':'检查短发下缘、颈根和后领的前后关系。',
    'locks':'观察左右长鬓发的弧度和发尖相对金扣、披肩、编绳的位置。',
    'boots':'切换并排或滑动，核对 C26B 的靴筒、翻口和靴面。',
    'sole':'切换白模查看鞋跟与前掌的接地轮廓。',
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def size(path):
    with Image.open(A / path) as image:
        return image.size


def same_view(old, new):
    # Orthographic cameras may move along their viewing axis without changing
    # screen coordinates. Verify the two image-plane basis vectors and offsets.
    if old['w'] * new['h'] != old['h'] * new['w']:
        return False

    def projection(shot):
        m = shot['m']
        yield shot['scale']
        for axis in [0, 1]:
            for j in range(3):
                yield m[j][axis]
            yield sum(m[j][axis] * m[j][3] for j in range(3))

    return all(math.isclose(a, b, abs_tol=2e-6, rel_tol=0)
               for a, b in zip(projection(old), projection(new)))


def source_fields(shot):
    item = {k: shot[k] for k in ('id', 'frame', 'title', 'group', 'angle', 'elevation',
                                  'spin', 'w', 'h', 'before', 'beforeTitle', 'desc', 'aligned')
            if k in shot}
    key = item['id']
    item['src'] = 'review/color/' + key + '.png'
    item['clay'] = 'review/clay/' + key + '.png'
    if key in NOTES:
        item['desc'] = NOTES[key]
    if item.get('before', '').startswith('../body01/stageC2-6b/review/color/'):
        old = item['before'].replace('/color/', '/clay/')
        if (A / old).is_file():
            item.update(beforeClay=old, beforeClayTitle='C26B · 白模')
    return item


def collect():
    shots = read(R / 'shots.json')
    view = {s['id']: s for s in shots}
    prior = {s['id']: s for s in read(A.parent / 'assembly01/records/shots.json')}
    prior.update({s['id']: s for s in read(R / 'baseline_shots.json')})
    lookup = {k: source_fields(s) for k, s in view.items()}
    items = [s for s in lookup.values() if s['group'] != 'compare']
    if not items or items[0]['id'] != 'front':
        raise ValueError('First camera must be the A02 front render')
    # Show the new side closeups together in the neck section.
    side_ids = ['rearL', 'rearR', 'neckL', 'neckR']
    items = [s for s in items if s['id'] not in side_ids]
    j = next(i for i, s in enumerate(items) if s['id'] == 'jaw')
    items[j:j] = [lookup[k] for k in side_ids]

    for key, title in PRIOR:
        if key in ('rearL', 'rearR'):
            before = 'research/baseline/' + key + '.png'
            clay = 'research/baseline/' + key + '_clay.png'
        else:
            before = '../assembly01/review/color/' + key + '.png'
            clay = '../assembly01/review/clay/' + key + '.png'
        aligned = same_view(prior[key], view[key])
        desc = '同机位比较两版的颈部轮廓、头部位置和鬓发走向。'
        if key in ('rearL', 'rearR', 'jawL', 'jawR'):
            desc = '从领口向上看耳后颈线。点“无遮挡”看正侧 90° 检查渲染，排除两束长鬓发的遮挡。'
        elif key == 'face':
            desc = '对照眉眼、下颌、神态和头部姿态。'
        elif key.startswith('locks'):
            desc = '检查发根到发尾的弯曲，观察发束与肩膀和披肩的距离。'
        if not aligned:
            desc = '两图取景略有差别，各自适应窗口。请通过并排观察变化。'
        row = dict(lookup[key], id='a01_' + key, title=title, spin=False, group='compare',
                   before=before, beforeTitle='A01 · 材质', desc=desc, aligned=aligned)
        if (A / clay).is_file():
            row.update(beforeClay=clay, beforeClayTitle='A01 · 白模')
        items.append(row)
    items.extend(s for s in lookup.values() if s['group'] == 'compare')
    for key, src, label, image in [
        ('official', 'front', '全身正面', 'fullbody_front'),
        ('official_half', 'half_front', '半身正面', 'halfbody_front'),
        ('official_face', 'head_front', '神态与发型', 'face_hat_closeup'),
        ('official_legs', 'legs', '双腿与长靴', 'legs_boots_highres'),
    ]:
        p = '../../../Megumin_3D_Reference/00_live2d_originals/live2d_' + image + '.png'
        desc = ('比较双腿服饰的左右关系、长靴与靴口。原画和实渲分别按整幅适配。'
                if key == 'official_legs' else
                '官方原画戴帽、单手叉腰。A02 脱帽，保留中性 A-Pose。两图分别适应窗口。')
        primary = {k: v for k, v in lookup[src].items() if not k.startswith('before')}
        items.append(dict(primary, id=key, title='原画 · ' + label, spin=False, group='compare',
                          before=p, beforeTitle='官方 Live2D', desc=desc, aligned=False))
    for key, title in [('upper', '上衣'), ('handR', '右手与手套'), ('waist', '裙褶'),
                       ('legs', '腿饰'), ('boots', '长靴')]:
        items.append(dict(lookup[key], id='old_' + key, title='C26B · ' + title,
                          spin=False, group='compare',
                          desc='沿用 C26B 原相机，核对服装细节、色彩和高光。'))

    for key, title, path, desc in ANALYSIS:
        if not (A / path).is_file():
            continue
        w, h = size(path)
        row = dict(id=key, title=title, group='analysis', src=path, w=w, h=h, spin=False, desc=desc)
        if key in ('clearL', 'clearR'):
            regular = lookup['jaw' + key[-1]]
            row.update(diagnostic=True, angle=regular['angle'],
                       before=regular['src'], beforeTitle='A02 · 完整发型',
                       aligned=w * regular['h'] == h * regular['w'])
            hidden_clay = path[:-4] + '_clay.png'
            if (A / hidden_clay).is_file():
                row.update(clay=hidden_clay, beforeClay=regular['clay'],
                           beforeClayTitle='A02 · 完整发型白模')
        items.append(row)
    if len({item['id'] for item in items}) != len(items):
        raise ValueError('Duplicate gallery id')
    for item in items:
        before = item.get('before')
        if before and (A / before).is_file():
            w, h = size(before)
            item.update(beforeW=w, beforeH=h)
            if item.get('aligned', True) and w * item['h'] != h * item['w']:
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
          sum((A / i['thumb']).exists() for i in items), 'thumbnails')


if __name__ == '__main__':
    main()
