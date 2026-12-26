"""Package two Blender build.py --save-tri exports in an offline A/B viewer.

From stage1e: python3 src/embed.py work/root/base work/root/final [work/view/test.html]
"""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import zlib

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LAYERS = ('shell', 'face', 'eyes', 'brows', 'hair', 'hat', 'body')
EYE = {'Iris', 'Catch', 'Spark', 'Bounce', 'Tick', 'Sclera', 'Pupil', 'Lens'}
BROW = {'Brow', 'Lash', 'LashTip', 'Taper', 'Fold'}
# xyz float32 mm, normal signed normalized shorts, sRGB and two material bytes.
# Keep Blender's original positions for thin lashes and the junction at the lip.
STRIDE = 24


def layer(name, part):
    if part == 'face':
        component = name.split('.', 2)[1] if name.startswith('Face.') else name
        if component in {'Head', 'Ear', 'Antihelix'}:
            return 'shell'
        if component in EYE:
            return 'eyes'
        if component in BROW:
            return 'brows'
        return 'face'
    if part in ('hair', 'hat'):
        return part
    return 'body'


def packed(data):
    xyz = data[:, :9].reshape(-1, 3)
    n = data[:, 9:18].reshape(-1, 3)
    vertices = np.empty((len(xyz), STRIDE), 'u1')
    vertices[:, :12] = np.ascontiguousarray(xyz).view('u1')
    vertices[:, 12:18] = np.rint(n.clip(-1, 1) * 32767).astype('<i2').view('u1')
    vertices[:, 18:21] = np.rint(data[:, 18:21]).clip(0, 255).repeat(3, axis=0)
    vertices[:, 21:23] = np.rint(data[:, 21:] * 127).clip(0, 255).repeat(3, axis=0)
    vertices[:, 23] = 0
    return vertices.tobytes()


def scene(base, blob, cache):
    items = json.loads(base.with_suffix('.json').read_text(encoding='utf-8'))
    tri_file = base.with_suffix('.tri')
    size = sum(obj['tri'] for obj in items.values())
    if not size or tri_file.stat().st_size != size * 23 * 4:
        raise ValueError(f'{base.name} 的三角面数量与清单不符')
    data = np.fromfile(tri_file, dtype='<f4').reshape(-1, 23)
    if not np.isfinite(data).all():
        raise ValueError(f'{base.name} 含非有限数值')
    groups = {k: [] for k in LAYERS}
    start = 0
    for name, obj in items.items():
        end = start + obj['tri']
        rows = data[start:end]
        xyz = rows[:, :9].reshape(-1, 3)
        if (not np.allclose(xyz.min(0), obj['min'], atol=.001)
                or not np.allclose(xyz.max(0), obj['max'], atol=.001)):
            raise ValueError(f'{base.name} 的网格顺序或范围与清单不符，分件 {name}')
        groups[layer(name, obj['part'])].append(rows)
        start = end

    ranges = {}
    for key, blocks in groups.items():
        if not blocks:
            continue
        vertices = packed(np.concatenate(blocks))
        # Both canvases index the same package. Unchanged meshes are stored once.
        digest = sha256(vertices).digest()
        if digest not in cache:
            cache[digest] = [len(blob) // STRIDE, len(vertices) // STRIDE]
            blob.extend(vertices)
        ranges[key] = cache[digest]
    return ranges


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base')
    parser.add_argument('revision')
    parser.add_argument('output', nargs='?', default='School_1E.html')
    args = parser.parse_args()
    dst = (ROOT / args.output).resolve()
    if ROOT not in dst.parents or dst.suffix.lower() != '.html':
        parser.error('输出文件须为 stage1e 目录中的 HTML')
    blob, cache = bytearray(), {}
    scenes = [scene(ROOT / name, blob, cache) for name in (args.base, args.revision)]
    counts = [sum(n for _, n in entry.values()) // 3 for entry in scenes]
    fields = {
        '%%SCENES%%': json.dumps(scenes, separators=(',', ':')),
        '%%STRIDE%%': str(STRIDE),
        '%%LENGTH%%': str(len(blob)),
        '%%TRISA%%': f'{counts[0]:,}',
        '%%TRISB%%': f'{counts[1]:,}',
        '%%BYTES%%': base64.b64encode(zlib.compress(blob, 7)).decode('ascii'),
    }
    html = (HERE / 'viewer.template.html').read_text(encoding='utf-8')
    for k, v in fields.items():
        if html.count(k) != 1:
            raise ValueError(f'审阅器模板缺少或重复标记 {k}')
        html = html.replace(k, v)
    dst.parent.mkdir(exist_ok=True, parents=True)
    dst.write_text(html, encoding='utf-8')
    print(f'{dst.name}  {dst.stat().st_size:,} bytes  A {counts[0]:,}  B {counts[1]:,} tris')


if __name__ == '__main__':
    main()
