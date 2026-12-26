"""Cross-check the saved project and release evidence. No Blender or network needed."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import json
import re

P = Path(__file__).resolve().parents[1]
def read(name):
    return json.loads((P/name).read_text())

def digest(path):
    h = sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):
            h.update(b)
    return h.hexdigest()

def main():
    model = read('records/model.json')
    project = P/'model'/model['file']
    ident = model['sha256']
    assert project.stat().st_size == model['bytes'] and digest(project) == ident
    assert read('qa/before.json') == read('qa/after.json')
    src = read('qa/after.json')
    for k, item in src.items():
        if k.endswith(('.blend','.glb','.png')):
            assert digest(P/k) == item['sha256']
    body = read('qa/reopened.json')
    assert body['pass_all'] and body['sha256']==ident and body['original_triangle_order']
    for kind in ('feet','body','nails','diagonals','proof'):
        assert read('team/09-geometry/reopen-'+kind+'.json')['ok']
    g = read('team/09-geometry/reopen-body.json')
    assert g['vertex_sha256']==body['hashes']['xyz'] and g['face_sha256']==body['hashes']['triangles']
    assert g['face_components']==1 and g['euler']==2 and g['all_intersections']==0
    assert g['patch_embedding']['ok'] and g['orientation']=='outward'
    gear = read('team/06-contact/reopened.json')
    assert gear['passed'] and gear['switches']['restored']
    assert all(gear['geometry'][k]['visibility']['seen_with_shoe']==0 for k in 'LR')
    assert all(t['all_other_points_equal_E02'] for t in body['keys'].values())
    assert read('team/08-art/final.json')['model_sha256_from_records']==ident
    d = read('team/01-reference/final.json')
    assert d['blend_sha256_from_model_record']==ident
    assert digest(P/d['mesh_file'])==d['mesh_sha256']
    frames = {r['path']:r for r in map(json.loads,(P/'records/frames.jsonl').read_text().splitlines())}
    found = {a.relative_to(P).as_posix() for a in (P/'review').glob('*/*.png')}
    assert found==frames.keys()==read('qa/pixels.json')['frames'].keys() and len(frames)==157
    views = read('team/10-viewer/verified.json')
    assert views['model_record_sha256']==ident and views['cycles_png']==157
    for name,row in frames.items():
        assert row['engine']=='CYCLES' and row['device']=='GPU'
        assert row['source_sha256']==views['source_digests'][name.split('/')[1]]
        assert digest(P/name)==row['sha256']
    browser = read('team/10-viewer/chrome.json')
    assert digest(P/'index.html')==views['html_sha256']==browser['html_sha256']
    assert not browser['sample'] and not browser['errors'] and browser['fullscreen']
    assert browser['images']==dict(png=160,thumb=53,entries=60,error=[])
    assert len(browser['events'])==23 and len(browser['layouts'])==6
    report = read('qa/report-chrome.json')
    assert digest(P/'report.html')==report['html_sha256']
    assert all(x['overflow']==0 and x['images']==17 for x in report['layouts'])
    assert len(report['events'])==21
    ledger = P/'records/SHA256SUMS'
    link_count=0
    linked=[]
    for path in [P/'report.html',P/'README.md',P/'src/README.md',P/'records/team.md',*sorted(P.glob('team/*/*.md'))]:
        text=path.read_text()
        links = re.findall(r'(?:href|src)="([^"]+)"',text) if path.suffix=='.html' else re.findall(r'\]\(([^ )]+)',text)
        for link in links:
            if link.startswith(('#','data:','https:', 'http:')): continue
            q=(path.parent/link.split('#')[0]).resolve()
            assert q.is_relative_to(P.parent) or q.is_relative_to(P.parent.parent/'assembly03'),q
            linked.append((q,path,link))
            link_count+=1
    result = dict(file=model,stage='E02-F01',status='静态工程复验通过，待本人验收',new_tripo_credits=0,
        model_source=src['../E02/model/Megumin_BaseBody_E02.blend'],geometry=body['counts'],
        new_master_frames=sum(a['source_sha256']==ident for a in frames.values()),
        cycles_frames=len(frames),categories=Counter(k.split('/')[1] for k in frames),
        camera_pairs=len(views['camera_pairs']),measurement_unit='F01 原图 px',
        mean_row_edge_error={k:a['row_abs_error_px']['mae']for k,a in d['views'].items()},
        inherited_geometry_warnings=g['warnings'],browser=browser['browser'],decoded=browser['images'],
        tested_controls=browser['events'],document_links=link_count,notes='局部场景按重开网格取样。正式交付未开展动态验证。')
    assert result['new_master_frames']==111
    (P/'records/delivery.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    paths={P/k for k in ['index.html','report.html','README.md','tripo/source.glb']}
    for name in ['src','records','input','model','review','team','qa']:
        for a in (P/name).rglob('*'):
            if a.is_file() and not a.name.startswith('.') and a!=ledger and '__pycache__' not in a.parts:
                paths.add(a)
    paths.update((P/'work').glob('*.npz'))
    paths.update((P/'work/tests').glob('*/*.png'))
    paths.update((P/'work').glob('*.png'))
    entries=[]
    for a in sorted(paths):
        assert not a.is_symlink() and a.resolve().is_relative_to(P)
        entries.append(digest(a)+'  '+a.relative_to(P).as_posix()+'\n')
    ledger.write_text(''.join(entries))
    for q,path,link in linked:
        assert q.is_file(),(path,link)
    print('Verified',len(paths),'files,',link_count,'links,',len(frames),'renders')
if __name__=='__main__':
    main()
