"""Render the horizontal axis and matched-camera comparison from A01/A02 PNG files."""
from pathlib import Path
import json,hashlib,math
from PIL import Image
from subprocess import run
from tempfile import TemporaryDirectory
import sys
Q=Path(__file__).resolve().parent
A=Q.parents[1];O=A.parent/'assembly01'
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def readview(shots,k):
 d=next(s for s in shots if s['id']==k)
 m=d['m'];angle=d['angle']
 assert abs(d['elevation'])<1e-4
 return (d['scale'],m[0][3]-m[0][2]*2.7,m[2][3]-m[2][2]*2.7,angle)
def document():
 output='axis.png';table='views.json'
 shots1=read(O/'records/shots.json');extra=read(A/'records/baseline_shots.json')
 info={'A01':{},'A02':{}}
 shots2=read(A/'records/shots.json')
 ledger={(r['id'],r['mode']):r for r in [json.loads(st)for st in (A/'records/render.jsonl').read_text().splitlines()]}
 for k in ['jawL','rearL']:
  isjaw=k=='jawL'
  o1=readview(shots1 if isjaw else extra,k)
  o2=readview(shots2,k)
  assert all(abs(a-b)<1e-6 for a,b in zip(o1,o2)),(o1,o2)
  if isjaw:w,cx,cz=.194,.063,.957
  else:w,cx,cz=.11688,.0538,.94987
  h=w*712/821
  paths=[O/'review/color/jawL.png'if isjaw else A/'research/baseline/rearL.png',(A/'review/color')/(k+'.png')]
  for model,opt,p in zip(('A01','A02'),(o1,o2),paths):
   scale,x0,z0,angle=opt
   u=.5-(cx-x0)*math.sin(math.radians(angle))/scale
   v=.5-(cz-z0)/scale
   box=[u-w/(2*scale),v-h/(2*scale),u+w/(2*scale),v+h/(2*scale)]
   assert min(box)>=0 and max(box)<=1,box
   with Image.open(p) as img:r=img.size;assert r[0]==r[1]
   digest=sha(p)
   if model=='A02':assert ledger[k,'color']['sha256']==digest
   info[model][k]=dict(path=str(Path('../../../assembly01/review/color/jawL.png') if p==O/'review/color/jawL.png' else ('../baseline/rearL.png' if model=='A01' else f'../../review/color/{k}.png')),sha256=digest,pixels=r,framing=opt,width_BU=w,height_BU=h,crop_fraction=box)
 model=read(A/'records/reopened.json')['sha256']
 for k in ['jawL','rearL']:assert ledger[k,'color']['model_sha256']==model
 info['model_sha256']=model
 info['D02_transform']=read(A/'records/transforms.json')['fit']
 info['neck_patch_sha256']=sha(A/'research/neck/patch.npz')
 assert info['neck_patch_sha256']==read(Q/'measure_A02.json')['A02']['patch_sha256']
 (Q/table).write_text(json.dumps(info,indent=2,ensure_ascii=False)+'\n')
 with TemporaryDirectory() as tmp:
  exe=Path(tmp)/'diagram'
  run(['clang++','-fobjc-arc','-std=c++17','-framework','AppKit','diagram.mm','-o',str(exe)],cwd=Q,check=True)
  run([str(exe),table,output],cwd=Q,check=True)
 print('written',output,sha(Q/output))
if __name__=='__main__':document()
