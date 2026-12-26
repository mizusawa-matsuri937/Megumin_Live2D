"""Read-only integrity and consistency checks for an already recorded stage-0 packet."""
from pathlib import Path
from hashlib import sha256
import json,struct,re,base64,csv
from urllib.parse import unquote
D=Path(__file__).resolve().parents[1]
ROOT=D.parents[2]
def load(p):return json.loads((D/p).read_text())
def digest(p):return sha256(p.read_bytes()).hexdigest()
refs=load('reference/sources.json')
for f,h in refs['files'].items(): assert digest(ROOT/f)==h,f
assert refs['inventory_matches']==47
poses=load('reference/poses.json')['poses']
for name,row in poses.items():
    assert row['sha256']==digest(D/'reference'/(name+'.png'))
    a=row['samples']['128']
    assert abs(1640*(a['hat_x'][1]-a['hat_x'][0])/(a['sole']-a['top'])-a['width_mm'])<.001
c=load('rig/calibration.json'); cameras=load('rig/cameras.json')
assert cameras['projection_verified'] and len(cameras['cameras'])==7 and cameras['character_meshes']==0
for i in cameras['cameras'][:5]:
    img=D/'rig'/i['packed']
    assert struct.unpack('>II',img.read_bytes()[16:24])==(1536,2048)
assert len(c['landmarks'])==21 and c['status']=='awaiting_review'
table=list(csv.DictReader((D/'rig/landmarks.csv').open(encoding='utf-8-sig')))
assert all(x['id']==y['id'] and float(x['candidate_mm'])==y['candidate_mm'] for x,y in zip(table,c['landmarks'],strict=True))
for k,v in c['views'].items():
    assert abs((v['edges'][1]-v['edges'][0])*1640/(v['box'][3]-v['box'][1])-v['span_mm'])<.01
for k in ('R','L'):
    assert len([v for v in c['arms_xz'][k].values() if isinstance(v,dict)])==3
file=D/'probe/Relay.vrm'
raw=file.read_bytes()
magic,version,length,size,tag=struct.unpack_from('<4sIII4s',raw)
assert (magic,version,length,tag)==(b'glTF',2,len(raw),b'JSON')
g=json.loads(raw[20:20+size])
b=load('probe/roundtrip.json');v=load('probe/validator.json');t=load('probe/independent.json')
assert digest(file)==v['sha256']==t['sha256']==b['sha256']
assert t['pass'] and len(t['checks'])==9 and all(t['checks'].values())
assert len(g['meshes'])==b['meshes']==t['stats']['meshCount']==47
assert abs(b['height']*1000-t['stats']['heightMm'])<.001
assert len(g['extensions']['VRMC_vrm']['humanoid']['humanBones'])==len(b['bones'])==19
assert len(g['extensions']['VRMC_springBone']['springs'][0]['joints'])==3
assert v['issues']['numErrors']==0 and v['issues']['numWarnings']==8
assert {m['code'] for m in v['issues']['messages'] if m['severity']==1}=={'MULTIPLE_EXTENSIONS'}
assert len(t['stats']['offsetMm'])==150 and t['stats']['replayMaxErrorMm']<.1
assert [x[-1] for x in t['stats']['mask']]==[0,255,255,0]
html=(D/'review.html').read_text()
embed=re.findall(r'data:image/png;base64,([a-zA-Z0-9+/=]+)',html)
assert len(embed)==4
for f,payload in zip(sorted((D/'proof').glob('*.png')),embed,strict=True):
    assert base64.b64decode(payload,validate=True)==f.read_bytes()
    assert struct.unpack('>II',f.read_bytes()[16:24])==(2100,1400)
links=0
for f in D.rglob('*.md'):
    for url in re.findall(r'\]\(([^)]+)\)',f.read_text()):
        if url.startswith('https://'):continue
        assert (f.parent/unquote(url)).exists(),url
        links+=1
print('PASS',len(refs['files']),'source hashes, 3 poses, 21 measures, 7 cameras, 4 embedded plates, 9 independent checks,',links,'local links')
print('Current VRM SHA-256:',digest(file))
