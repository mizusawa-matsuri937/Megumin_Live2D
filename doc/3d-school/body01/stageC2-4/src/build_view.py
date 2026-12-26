"""Construct an offline, no-server viewer. The hands use the exact H02-S field and camera matrices."""
from pathlib import Path
import base64,json,shutil,subprocess,gzip,hashlib,sys
import numpy as np
D=Path(__file__).resolve().parents[1];B=D.parent
w=Path(sys.argv[1]).resolve()
def j(f):return json.loads(f.read_text())
def sha(buf):return hashlib.sha256(buf).hexdigest()
def raw(name,ref):
 z=name.read_bytes()
 assert sha(z)==j(ref)['sha256'];return z
cuff=np.load(D/'cuff/body.npz')
glove=np.load(D/'records/glove.npz')
field=B/'stageC2-3b/records/field.f64'
cfg=j(D/'records/assembly.json')
hs=j(B/'stageC2-3b/records/shape.json')
assert hs['field_sha256']==sha(field.read_bytes())
assert sha((D/'records/glove.npz').read_bytes())==cfg['glove_sha256'] and sha((D/'cuff/body.npz').read_bytes())==cfg['body']['cuff']
s=dict(matrix=cfg['transform'],shots=j(D/'records/cameras.json'),positions=hs['position_sha256'],normals=hs['normal_sha256'],layers={},scale=cfg['diffuse'],weight=cfg['weight'],skin=j(D/'skin/parameters.json'))
data=[]
def embed(id,buf,pack=True):
 if hasattr(buf,'tobytes'):buf=buf.tobytes()
 s['layers'][id]=dict(sha=sha(buf),size=len(buf),gz=pack)
 if pack:buf=gzip.compress(buf,compresslevel=3,mtime=0)
 data.append('<script type="text/plain" id="'+id+'">'+base64.b64encode(buf).decode()+'</script>')
embed('origBody',raw(B/'stageC/raw/Megumin_School_Body_C01.glb',B/'stageC/records/original_glb.json'),False)
embed('origHand',raw(B/'stageC2-3/raw/H02_Right_Hand.glb',B/'stageC2-3/records/original_glb.json'),False)
embed('taper',field.read_bytes())
flag=np.zeros(4984276,'u1');flag[cuff['keep']]=1;embed('kept',np.packbits(flag,bitorder='little'))
for label,m in [('liner',cuff),('cloth',glove)]:
 embed(label+'V',m['verts'].astype('<f4'))
 # Delta coding preserves the exact vertex order and triangle indices.
 a=m['faces'].ravel().astype('<i4')
 embed(label+'F',np.diff(a,prepend=np.int32(0)).astype('<i4'))
f=glove['faces'];tone=np.array([.45,.12,.62,.34])[glove['zone']]
deg=np.bincount(f.ravel())
c=np.bincount(f.ravel(),np.repeat(tone,3))/deg
for _ in range(3):c=np.bincount(f.ravel(),np.repeat(c[f].mean(1),3))/deg
embed('colors',np.round(c*255).astype('u1'))
shutil.copyfile(B/'stageC2-3b/src/field.mjs',w/'field.mjs')
(w/'v.js').write_text((D/'src/viewer.js').read_text().replace('__SETTINGS__',json.dumps(s)))
subprocess.run([w/'node_modules/.bin/esbuild',w/'v.js','--bundle','--minify','--target=chrome114','--outfile='+str(w/'v.min.js')],check=True)
code=(w/'v.min.js').read_text().replace('</script','<\\/script')
license=(w/'node_modules/three/LICENSE').read_text()
page=(D/'src/viewer.template.html').read_text().replace('__CODE__',code).replace('__DATA__',''.join(data))
page+='\n<!-- Three.js r172\n'+license+'\nMeshoptimizer decoder, Copyright (C) 2016-2022 Arseny Kapoulkine, MIT. Same terms as above.\n-->'
(D/'viewer.html').write_text(page)
(D/'records/web.json').write_text(json.dumps(s['layers'],indent=2)+'\n')
print('Viewer bytes',len(page.encode()))
