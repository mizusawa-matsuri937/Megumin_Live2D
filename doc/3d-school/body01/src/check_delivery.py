"""Check all delivered static views, references, read-back records and local links."""
from pathlib import Path
from PIL import Image
import hashlib,json,re,numpy as np
D=Path(__file__).resolve().parents[1]
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
orig=(D/'records/source.sha256').read_text().strip().splitlines()
assert len(orig)==17
for row in orig:
    value,path=row.split('  ',1)
    assert sha(D.parents[2]/path)==value
for src in D.rglob('*.md'):
    for path in re.findall(r'\]\(([^)]+)\)',src.read_text()):
        if '://' not in path:assert (src.parent/path.split('#')[0]).exists(),path
study=D/'study/D02_Scale_AB.blend'
head=json.loads((D/'research/head_fit/D02_Scale_AB_qa.json').read_text())
assert sha(study)==head['sha256']
for s in head['scenes']:
    assert all(i['intended_jaw_join'] or not i['overlap_pairs'] for i in s['pairs'])
    assert min(i['gap_sample_H'] for i in s['pairs'] if i['region'].startswith('lock') and i.get('gap_sample_H'))>.03
views=['front','m45','m90','back','p90','p45','throat','turn','side']
ref=json.loads((D/'records/verified.json').read_text())
assert len(ref['studies'])==2 and ref['identical']['ntri']==4823456
checks={'unchanged_sources':len(orig),'study':sha(study),'renders':{},'boards':{}}
for j,s in enumerate(ref['studies']):
    assert [c[1] for c in s['cameras']]==views
    for i,name in enumerate(views):
        f=D/'review/D02_Scale_AB'/('AB'[j]+'_'+name+'.png')
        with Image.open(f) as im:im.verify()
        with Image.open(f) as im:
            assert im.size==((924,1650) if i<6 else (1128,1200))
            a=np.asarray(im.convert('RGB'),dtype=np.int16)
        # Ignore isolated one-pixel deviations at image corners from Cycles denoising.
        bg=np.median(a[:25,:,:],axis=(0,1))
        mask=(np.abs(a-bg).max(axis=2)>12)
        y,x=np.where(mask[1:-1,1:-1]);x+=1;y+=1
        bb=[int(x.min()),int(y.min()),int(x.max()),int(y.max())]
        if i<6:
            assert abs(bb[1]-81)<=1 and abs(bb[3]-(1567.5 if j==0 else 1539))<=1.5
            assert bb[0]>6 and bb[2]<im.width-6
        else:assert abs(bb[1]-84)<=1
        checks['renders'][f.name]=dict(size=im.size,projected_px=bb,sha256=sha(f))
for p in (D/'review').glob('*.png'):
    with Image.open(p) as im:im.verify()
    checks['boards'][p.name]=dict(size=im.size,sha256=sha(p))
assert len(checks['boards'])==8 and len(checks['renders'])==18
(D/'records/delivery.json').write_text(json.dumps(checks,indent=2))
print('PASS | 17 unchanged sources, 2 scenes, 18 renders, 8 sheets, hair check, Markdown links')
