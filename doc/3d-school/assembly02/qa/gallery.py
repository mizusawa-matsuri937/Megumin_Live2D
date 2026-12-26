"""Offline audit of A02's actual renders, hashes and gallery assets.
No scripts or HTML are executed. Use the separate Chrome test for interaction.
"""
import hashlib
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import numpy as np
from PIL import Image

Q = Path(__file__).resolve().parent
A = Q.parent
ROOT = A.parents[2]
ALLOWED_TREES = (A, A.parent / 'assembly01/review', A.parent / 'stage1g/blender_d02/review/d02',
                 A.parent / 'body01/stageC2-6b/review', A.parent / 'body01/stageC2-6b/art')
ALLOWED_FILES = (A.parent / 'stage1g/refined/04/front.png',
                 *(ROOT / 'Megumin_3D_Reference/00_live2d_originals' / f'live2d_{name}.png'
                   for name in ('fullbody_front','halfbody_front','face_hat_closeup','legs_boots_highres')))


class Resources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = set()
        self.ids = []
        self.internal = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        for key in ('href','src','poster'):
            val = attrs.get(key)
            if val:
                if val.startswith('#'):
                    self.internal.add(val[1:])
                else:
                    self.refs.add(val)


def local(ref, base=A):
    s = urlsplit(ref)
    if s.scheme or s.netloc or s.path.startswith('/'):
        raise ValueError(f'External or absolute resource {ref}')
    path = (base / unquote(s.path)).resolve()
    if path not in ALLOWED_FILES and not any(path.is_relative_to(root) for root in ALLOWED_TREES):
        raise ValueError(f'Outside review resource boundary {ref}')
    if not path.is_file() or not path.stat().st_size:
        raise FileNotFoundError(ref)
    return path


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def decode(p):
    with Image.open(p) as im:
        w, h = im.size
        fmt = im.format
        im.load()  # decode every image, not just the PNG header
        rgb = im.convert('RGB')
        a = np.asarray(rgb)
        magenta = int(((a[:,:,0]>249)&(a[:,:,1]<6)&(a[:,:,2]>249)).sum())
        span = [int(y-x) for x,y in rgb.getextrema()]
        def text(x):
            try:
                return str(x).encode('latin1').decode('utf8')
            except UnicodeError:
                return str(x)
        # Do not save absolute file paths or workstation metadata.
        tags = {k:text(v) for k,v in im.info.items() if k in ('Frame','Camera','Scene','RenderTime')}
        if 'File' in im.info:
            tags['File'] = Path(text(im.info['File'])).name
        tags['cycles_samples'] = [int(v) for k,v in im.info.items()
                                   if k.startswith('cycles.') and k.endswith('.samples') and str(v).isdigit()]
        record = dict(width=w, height=h, format=fmt, span=span, magenta=magenta, tags=tags)
        # This is just a screen for clipped full-body views, not a semantic mask.
        bg = np.median(np.stack([a[0,0],a[0,-1],a[-1,0],a[-1,-1]]), axis=0).astype(np.int16)
        fg = np.zeros((h,w), bool)
        for channel in range(3):
            fg |= np.abs(a[:,:,channel].astype(np.int16) - bg[channel]) > 15
        ys = np.flatnonzero(fg.sum(1) > 2)
        xs = np.flatnonzero(fg.sum(0) > 2)
        if len(xs) and len(ys):
            record['contrast_bounds'] = [int(xs[0]), int(ys[0]), int(xs[-1]), int(ys[-1])]
    record.update(bytes=p.stat().st_size, sha256=digest(p))
    return record


def read_gallery(path):
    raw = path.read_text()
    match = re.search(r'window\.GALLERY\s*=\s*', raw)
    if not match:
        raise ValueError('Expected window.GALLERY assignment.')
    values, _ = json.JSONDecoder().raw_decode(raw[match.end():])
    if not isinstance(values, list):
        raise TypeError('Gallery must be an array.')
    return values


def verify():
    errors, notes, checks = [], [], 0
    def check(ok, msg, optional=False):
        nonlocal checks
        checks += 1
        if not ok:
            (notes if optional else errors).append(msg)
    index = Resources()
    index.feed((A/'index.html').read_text())
    check(len(index.ids) == len(set(index.ids)), 'Duplicate HTML id')
    check(not index.internal.difference(index.ids), 'Unresolved internal HTML anchor or icon')
    static = set(index.refs)
    check({'web/emblem.svg','web/gallery.css','web/gallery.js','records/gallery.js',
           'README.md','model/Megumin_School_A02.blend'}.issubset(static), 'Missing static review resource')
    for ref in sorted(static):
        try:
            p = local(ref)
            if p.suffix == '.css':
                for url in re.findall(r'url\(([^)]+)\)', p.read_text()):
                    url = url.strip(' \'"')
                    if not url.startswith(('data:','#')):
                        local(url,p.parent)
        except (FileNotFoundError, ValueError) as e:
            errors.append(str(e))
    gallery = read_gallery(A/'records/gallery.js')
    groups = Counter(item['group'] for item in gallery)
    shots = json.loads((A/'records/shots.json').read_text())
    d02 = json.loads((A/'records/D02.json').read_text())['shots']
    c26b = json.loads((A/'records/C26B_02.json').read_text())['shots']
    assembly = json.loads((A/'records/assembly.json').read_text())
    head_transform = np.array(assembly['transform'])
    scale = float(np.linalg.norm(head_transform[:3,0]))
    model = local('model/Megumin_School_A02.blend')
    model_sha = digest(model)
    reopened = json.loads((Q/'reopened.json').read_text())
    logs = [json.loads(line) for line in (A/'records/render.jsonl').read_text().splitlines() if line.strip()]
    logkeys = Counter((x['id'],x['mode']) for x in logs)
    expected = {(s['id'],mode) for s in shots for mode in ('color','clay')}
    check(set(logkeys) == expected, f'Shot / log difference {sorted(set(logkeys) ^ expected)}')
    check(len(shots) == len(set(s['id'] for s in shots)), 'Duplicate shot id')
    for label, count in logkeys.items():
        if count > 1:
            notes.append(f'Re-render log rows for {label} × {count}. Latest row checked.')
    latest = {(x['id'],x['mode']):x for x in logs}
    check(len(gallery) == len(set(s['id'] for s in gallery)), 'Duplicate gallery id')
    check(set(('full','half','head','detail','compare')).issubset(groups), 'Missing gallery categories')
    check(bool(gallery) and gallery[0]['group']=='full' and gallery[0].get('angle')==0, 'Default first item is not full front')
    for group, angles in [('full',[0,30,45,60,90,135,180]),('half',[0,45,90,135,180]),
                           ('head',[0,30,45,60,75,90])]:
        actual = {n['angle'] % 360 for n in gallery if n['group']==group and n.get('spin')}
        target = {angle*sign % 360 for angle in angles for sign in (-1,1)}
        check(target.issubset(actual), f'Missing {group} angles / {sorted(target - actual)}')
    for group in ('full','half'):
        elevations = [s['elevation'] for s in shots if s['group']==group]
        check(bool(elevations) and min(elevations)<0 and max(elevations)>0, f'Missing elevated or low view / {group}')
    images = {}
    def test_image(src, label):
        try:
            p = local(src)
            if p not in images:
                images[p] = decode(p)
            return p, images[p]
        except (OSError,ValueError,TypeError) as exc:
            errors.append(f'{label} / {src} / {exc}')
            return None,None
    official = set()
    sample_stats = Counter()
    thumbnails = set()
    gallery_paths = set()
    gallery_primary = set()
    for idx,item in enumerate(gallery):
        name = item['id']
        check(bool(name and item.get('title') and item.get('src')), f'Missing labels / {idx}')
        for field in ('src','clay','thumb','before','beforeClay'):
            ref = item.get(field)
            if not ref:
                continue
            path, rec = test_image(ref, f'{name}/{field}')
            if rec is None:
                continue
            if field == 'thumb':
                thumbnails.add(path)
                check(max(rec['width'],rec['height']) <= 640, f'Large thumbnail / {ref}', optional=True)
            else:
                gallery_paths.add(path)
            if field == 'src':
                gallery_primary.add(path)
            if field in ('src','clay'):
                if item.get('w') and item.get('h'):
                    check((rec['width'],rec['height']) == (item['w'],item['h']), f'Gallery dimensions / {name}/{field}')
            if field in ('before','beforeClay') and item.get('aligned',True) and item.get('w') and item.get('h'):
                # Archived renders have a different pixel density under matched framing.
                aspect_delta=abs(rec['width']/rec['height'] - item['w']/item['h'])
                check(aspect_delta < 0.001, f'Differently framed swipe pair / {name}')
        if item.get('group') in ('full','half','head','detail'):
            check(bool(item.get('thumb')), f'Missing thumbnail / {name}')
            check(bool(item.get('clay')), f'Missing clay toggle / {name}')
    shot_names, camera_count, match_count = {}, 0, 0
    for s in shots:
        id = s['id']
        group = s.get('group')
        pair = {}
        markers = reopened.get('markers', {})
        cameras = reopened.get('cameras', {})
        matched = markers.get(str(s['frame']))
        if not matched:
            matches = [k for k,cam in cameras.items() if np.allclose(cam['m'],s['m'],atol=2e-6,rtol=0)
                       and abs(cam['scale']-s['scale'])<2e-6]
            if len(matches)==1:
                matched = matches[0]
        if matched and matched in cameras:
            cam = cameras[matched]
            camera_count += 1
            check(cam['type']=='ORTHO',f'Non-ortho camera / {id}')
            check(np.allclose(cam['m'],s['m'],atol=2e-6,rtol=0),f'Reopened camera matrix / {id}')
            check(abs(cam['scale']-s['scale'])<2e-6, f'Reopened camera scale / {id}')
            check(matched == s.get('camera',matched), f'Wrong camera marker / {id}')
            matrix = np.asarray(cam['m'])
            direction = matrix[:3,2]
            if np.linalg.norm(direction[:2]) > 0.0001:
                angle = np.rad2deg(np.arctan2(direction[1],direction[0]))
                check(abs((angle-s['angle']+180)%360 - 180)<0.02, f'Camera side / {id}')
            elevation = np.rad2deg(np.arctan2(direction[2],np.linalg.norm(direction[:2])))
            check(abs(elevation-s['elevation'])<0.03, f'Camera elevation / {id}')
            if id.startswith('match_'):
                k={'match_front':'1','match_m45':'2','match_p45':'3','match_face':'9'}.get(id)
                if k:
                    source = np.array(d02[k]['m'])
                    target_m = head_transform @ source
                    target_m[:3,:3] /= scale
                    check(np.allclose(matrix,target_m,rtol=0,atol=2e-6),f'D02 matching view / {id}')
                    check(abs(cam['scale']-scale*d02[k]['ortho_scale'])<2e-6, f'D02 matching scale / {id}')
                    match_count += 1
            if s.get('before','').startswith('../body01/stageC2-6b/review/color/'):
                matches = [c for c in c26b.values() if np.allclose(matrix,c['m'],rtol=0,atol=2e-6)
                           and abs(cam['scale']-c['ortho_scale'])<2e-6
                           and np.allclose(cam['shift'],[c['shift_x'],c['shift_y']],atol=2e-6,rtol=0)]
                check(len(matches)==1, f'C26B matched detail view / {id}')
                match_count += int(len(matches)==1)
        else:
            errors.append(f'Camera absent from reopened project / {id}')
        for mode in ('color','clay'):
            label = f'{id}/{mode}'
            row = latest.get((id,mode))
            if row is None:
                continue
            check(row['model_sha256'] == model_sha, f'Wrong source model / {label}')
            check((row['frame'],row['w'],row['h'])==(s['frame'],s['w'],s['h']),f'Camera frame / size / {label}')
            path, info = test_image(row['path'],label)
            if not info:
                continue
            pair[mode] = info
            check(path == A / 'review' / mode / f'{id}.png',f'Unexpected PNG path / {label}')
            check(path not in official, f'Path reused by multiple renders / {label}')
            official.add(path)
            check(path in gallery_paths, f'Render absent in gallery / {label}')
            if mode=='color':
                check(path in gallery_primary, f'Render absent from material views / {label}')
            check(info['sha256']==row['sha256'], f'PNG digest mismatch / {label}')
            tags = info['tags']
            check(tags.get('File') == model.name, f'PNG source / {label}')
            check(tags.get('Camera') == matched, f'PNG camera / {label}')
            check(int(tags.get('Frame',-1))==s['frame'], f'PNG frame / {label}')
            check(tags.get('Scene') == assembly['scenes'][int(mode=='clay')], f'PNG scene / {label}')
            expected_samples = s.get('samples' if mode=='color' else 'white_samples')
            check(bool(tags['cycles_samples']), f'No Cycles metadata / {label}')
            if expected_samples is not None:
                check(tags['cycles_samples']==[expected_samples],f'PNG Cycles samples / {label}')
            for count in tags['cycles_samples']:
                sample_stats[f'{mode} {count}'] += 1
            if info['sha256'] in shot_names:
                errors.append(f'Identical renders / {label}, {shot_names[info["sha256"]]}')
            shot_names[info['sha256']] = label
            check((info['width'],info['height'])==(s['w'],s['h']), f'PNG size mismatch / {label}')
            check(info['format']=='PNG',f'Not PNG / {label}')
            check(max(info['span'])>30, f'Blank image / {label}')
            check(info['magenta']==0, f'Potential missing texture / {label}')
            if group=='full':
                check(info['width']>=1440 and info['height']>=2560,f'Below suggested full-body dimensions / {label}',True)
                bounds=info.get('contrast_bounds')
                check(bounds and bounds[0]>0 and bounds[1]>0 and bounds[2]+1<info['width'] and
                      bounds[3]+1<info['height'], f'Possible clipped silhouette / {label}', True)
        if len(pair)==2 and group=='full' and all('contrast_bounds' in rec for rec in pair.values()):
            offset = np.max(np.abs(np.array(pair['color']['contrast_bounds'])-pair['clay']['contrast_bounds']))
            check(offset<6,f'Check full view alignment / {id} / {offset} px',True)
    for path in gallery_paths:
        if path.is_relative_to(A/'review'):
            check(path in official, f'Unlogged gallery render / {path.name}')
    # Confirm A01 reference provenance and all four additional 105° replays.
    old = A.parent / 'assembly01'
    seen = [json.loads(s) for s in (old/'records/render.jsonl').read_text().splitlines() if s.strip()]
    archived = {(s['id'],s['mode']):s for s in seen}
    base = json.loads((A/'records/base_assembly.json').read_text())
    a01_matches = [s for s in gallery if s['id'].startswith('a01_')]
    check(len(a01_matches)==18,'Expected all A01 comparison positions')
    for item in a01_matches:
        key = item['id'][4:]
        check(item.get('aligned') is True, f'A01 orthographic framing / {key}')
        for src,mode in [('before','color'),('beforeClay','clay')]:
            rec = images[local(item[src])]
            meta = rec['tags']
            check(meta['File']=='Megumin_School_A01.blend', f'A01 PNG source / {key} {mode}')
            if key in ('rearL','rearR'):
                # before.py applies the A01 clay override in memory on scene 01.
                check(meta['Camera']=='Compare '+key and meta['Scene']==base['scenes'][0],
                      f'A01 replay camera / {key} {mode}')
                check(meta['cycles_samples']==[24 if mode=='color' else 16], f'A01 replay samples / {key} {mode}')
                check((rec['width'],rec['height'])==(1536,1536), f'A01 replay size / {key} {mode}')
            else:
                r=archived[key,mode]
                check(base['sha256']==r['model_sha256'] and r['sha256']==rec['sha256'],
                      f'Archived image digest / {key} {mode}')
                check(r['camera']==meta['Camera'] and r['scene']==meta['Scene'],f'Archived view / {key} {mode}')
    diagnostics = json.loads((A/'records/clear.json').read_text())
    check(diagnostics['model_sha256']==model_sha, 'Unobstructed profile source')
    for k in ['clearL','clearR']:
        actual = images[local('art/'+k+'.png')]
        standard = images[local('review/color/jaw'+k[-1]+'.png')]
        check(actual['sha256']==diagnostics['images'][k+'.png']['sha256'], f'Profile digest / {k}')
        check(actual['sha256']!=standard['sha256'], f'Unchanged lock visibility / {k}')
        for tag in ['File','Camera','Scene','Frame','cycles_samples']:
            check(actual['tags'][tag]==standard['tags'][tag], f'Unobstructed profile / {k} / {tag}')
    image_records = {p.relative_to(ROOT).as_posix():x for p,x in images.items()}
    summary = dict(model_sha256=model_sha, gallery_count=len(gallery), categories=dict(groups),
                   rendered_positions=len(shots), cameras_checked=camera_count,
                   archival_camera_matches=match_count,
                   a01_comparisons=len(a01_matches), diagnostic_views=len(diagnostics['images']),
                   cycles_samples=dict(sample_stats),
                   render_count=len(official), render_bytes=sum(images[p]['bytes'] for p in official),
                   decoded_assets=len(images), thumbs=len(thumbnails), links=sorted(static),
                   checks=checks, errors=errors, notes=notes, passed=not errors)
    (Q/'gallery_report.json').write_text(json.dumps(dict(summary=summary,images=image_records),
                                                    ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return not errors


if __name__ == '__main__':
    raise SystemExit(0 if verify() else 1)
