"""Validate R2 and both joint and separate R1 dependencies. Only write in R2."""
from pathlib import Path
import hashlib,sys,re,json
from collections import Counter
C=Path(__file__).resolve().parents[1];R=C.parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(R/'src'))
import protect
def data(p):return json.loads((C/p).read_text())
def save(path,report):
    (C/path).write_text(json.dumps(report,indent=1,ensure_ascii=False,allow_nan=False)+'\n')
def sha(p):
    with p.open('rb') as file:return hashlib.file_digest(file,'sha256').hexdigest()
def verify_sources():
    inputs=protect.check()
    assert inputs==data('../qa/after.json')==data('../qa/before.json')
    inputs['R1']=data('../records/model.json')
    assert sha(R/'model'/inputs['R1']['file'])==inputs['R1']['sha256']
    first=(R/'records/SHA256SUMS').read_text().splitlines()
    assert len(first)==530
    for s in first:
        h,p=s.split('  ',1)
        f=(R/p).resolve()
        assert f.is_relative_to(R) and not f.is_relative_to(C)
        assert sha(f)==h, p
    inputs['unchanged_R1_entries']=len(first)
    save('qa/after.json',inputs)
    return inputs
def links():
    count=0
    for doc in [C/'report.html',C/'README.md',C/'records/team.md',C/'src/README.md',*sorted(C.glob('team/*/*.md'))]:
        html=doc.suffix=='.html'
        pattern=r'(?:href|src)="([^"]+)"' if html else r'\]\(([^ )]+)'
        contents=doc.read_text()
        if not html:
            # Python code e.g. registry['apply'](body, socks=True) is not a Markdown link.
            contents=re.sub(r'^`{3}[^\n]*\n.*?^`{3}\s*$', '', contents, flags=re.M | re.S)
        for url in re.findall(pattern,contents):
            if url.startswith(('data:','#','https:','http:')):continue
            path=(doc.parent/url.split('#')[0]).resolve()
            assert path.is_relative_to(R.parent) or path.is_relative_to(R.parent.parent/'assembly03')
            assert path.is_file(),(doc,url)
            count+=1
    return count
def finish():
    stats=verify_sources()
    project=data('records/model.json');path=C/'model'/project['file']
    key=project['sha256']
    assert sha(path)==key and path.stat().st_size==project['bytes']
    r=data('qa/reopened.json')
    assert r['sha256']==key and r['pass_all'] and r['footwear'] and r['rig']['ok']
    comparison=data('qa/compare.json')
    assert comparison['R1']==stats['R1']['sha256'] and comparison['R2']==key
    for f in ['body','feet','diagonals','nails','proof']:
        assert data('team/06/reopen-'+f+'.json')['ok']
    assert data('team/06/crosscheck.json')['ok']
    b=data('team/06/reopen-body.json')
    assert b['vertex_sha256']==r['hashes']['xyz'] and b['face_sha256']==r['hashes']['triangles']
    assert b['all_intersections']==0 and b['euler']==2 and b['orientation']=='outward'
    contact=data('team/08/reopened.json')
    assert contact['passed'] and contact['switches']['restored']
    assert not any(contact['geometry'][k]['visibility']['seen_with_shoe']for k in 'LR')
    ref=data('qa/reference.json')
    assert ref==data('team/10/reference.json') and ref['blend_sha256_from_model_record']==key
    v=data('team/09/verified.json');u=data('team/09/chrome.json');rep=data('qa/report-chrome.json')
    assert u['sample'] is False and not u['errors'] and u['fullscreen'] and not u['images']['error']
    assert sha(C/'index.html')==u['html_sha256']==v['html_sha256']
    assert u['images']==dict(png=278,thumb=53,entries=60,error=[])
    assert len(u['layouts'])==6 and all(x['overflow']==0 for x in u['layouts'])
    assert sum(x['pairs'] for x in u['revisionChecks'])==129
    assert sum(x['matches'] for x in u['revisionChecks'])==7
    assert sha(C/'report.html')==rep['html_sha256'] and all(x['overflow']==0 for x in rep['layouts'])
    assert v['model_record_sha256']==key and v['cycles_png']==275
    rows={r['path']:r for r in map(json.loads,(C/'records/frames.jsonl').read_text().splitlines())}
    assert len(rows)==118 and {f.relative_to(C).as_posix() for f in C.glob('review/*/*.png')}==set(rows)
    for name,row in rows.items():
        assert row['engine']=='CYCLES' and row['device']=='GPU'
        assert row['source_sha256']==(comparison['R1'] if name.startswith('review/r1match/') else key)
        assert row['sha256']==sha(C/name)
    for f in (C/'review/r1match').glob('*.png'):
        a=rows['review/color/'+f.name];old=rows['review/r1match/'+f.name]
        for k in ['matrix','scale','samples','w','h','threshold','adaptive_min']:assert a[k]==old[k],(f,k)
    pix=data('qa/pixels.json')
    assert pix['total']==len(rows) and len(pix['identity'])==12
    report=dict(stage='E02-F01 R2',status='静态复验通过，待本人审阅',model=project,base=comparison['R1'],
       source_entries_verified=stats['unchanged_R1_entries'],tripo_credits_this_revision=0,
       points_moved={s:y['moved'] for s,y in comparison['sides'].items()},counts=r['counts'],
       controls_tested=len(u['events']),chrome_version=u['browser'],browser_images=u['images'],pages=u['revisionChecks'],
       render_groups=pix['counts'],new_cycles=len(rows),rendered_from_current=111,matched_r1=7,all_viewer_cycles=v['cycles_png'],
       same_camera_pairs=len(v['camera_pairs']),same_light_pairs=7,
       projection_mae_px={k:x['row_abs_error_px']['mae']for k,x in ref['views'].items()},
       geometry_warnings=b['warnings'],limitations='静态身体。未验证骨架、受力、动态步态。')
    save('records/delivery.json',report)
    items=set()
    for folder in ('records','qa','src','team','model','review','work'):
        for f in (C/folder).rglob('*'):
            if not f.is_file() or f.name.startswith('.') or '__pycache__' in f.parts:continue
            if f==C/'records/SHA256SUMS' or f.suffix=='.log' or f.name=='qa-screen.png':continue
            if any(k.startswith(('chrome-','interaction-0')) for k in f.parts):continue
            assert not f.is_symlink() and f.resolve().is_relative_to(C)
            items.add(f)
    items.update(C/n for n in ['index.html','report.html','README.md','BRIEF.md'])
    def sums():
        (C/'records/SHA256SUMS').write_text(''.join(sha(f)+'  '+f.relative_to(C).as_posix()+'\n' for f in sorted(items)))
    report['manifest_files']=len(items)
    if not (C/'records/SHA256SUMS').exists():sums()
    report['document_links']=links()
    save('records/delivery.json',report);sums()
    print('READY',len(items),'files',report['document_links'],'links,',report['controls_tested'],'interactions')
if __name__=='__main__':
    if '--inputs' in sys.argv:verify_sources()
    elif '--links' in sys.argv:print(links())
    else:finish()
