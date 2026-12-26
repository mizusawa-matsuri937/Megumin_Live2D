"""Rebase only terminal contact locators on the accepted, frozen world surface."""
from pathlib import Path
import hashlib,json,runpy
import numpy as np
P=Path(__file__).resolve().parents[1]
B=P.parent
R=B/'E02-F01/continuation'
def read(p):return json.loads(p.read_text())
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,allow_nan=False,indent=1)+'\n')
def hits(tri,x,y):
 a,b,c=tri.transpose(1,0,2);u=b-a;v=c-a
 det=u[:,0]*v[:,1]-u[:,1]*v[:,0]
 dx=x-a[:,0];dy=y-a[:,1]
 with np.errstate(divide='ignore',invalid='ignore'):
  s=(dx*v[:,1]-dy*v[:,0])/det;t=(dy*u[:,0]-dx*u[:,1])/det
  keep=(abs(det)>1e-16)&(s>=-1e-8)&(t>=-1e-8)&(s+t<=1.00000001)
 return sorted(a[keep,2]+s[keep]*u[keep,2]+t[keep]*v[keep,2])
def sample(v,mask):
 x=v[mask];q=x[x[:,2]<=x[:,2].min()+.000010001]
 return dict(samples=len(q),min_z=float(q[:,2].min()),center_BU=q.mean(0).tolist(),bounds_BU=[q.min(0).tolist(),q.max(0).tolist()])
def make():
 record=read(B/'E02/records/joints.json')
 record.update(version='E02-integrated',source='../E02/records/joints.json',pose='E01 K 静止 A-Pose，E02 统一世界坐标，双足采用 F01 R2。')
 record.pop('reopened')
 record['basis_sources_E01']=record.pop('sources')
 J=record['joints'];edits={};report={}
 support=record['support'];support['support_samples']={}
 support['basis']='R2 实际近地带，按区取最低点以上 0.00001 BU。前掌锚点取内侧接触斑，外侧单列。跟、掌均从中心向下实切。'
 def change(key,point,src):
  m=J[key];old=m['xyz'];assert all(d['parent']!=key for d in J.values())
  assert all(d['parent']!=key for d in record['proxies'])
  edits[key]={'from':old,'to':point,'distance_BU':float(np.linalg.norm(np.subtract(point,old)))}
  m.update(xyz=point,source=src,edge_BU=float(np.linalg.norm(np.subtract(point,J[m['parent']]['xyz']))))
 for side in 'LR':
  part=np.load(R/f'work/reopen{side}.npz')
  v=part['v'].astype(float);tri=v[part['f']]
  x=v[:,0];offset=v[:,1]-.0667 if side=='L' else -v[:,1]-.0674
  foot=(x>=.055)&(x<.075)
  masks=dict(heel=x<.026,arch=(x>=.026)&(x<.055),ball=foot&(offset<-.004),outer_ball=foot&(offset>.006),toes=x>=.081)
  r=support['support_samples'][side]={k:sample(v,m)for k,m in masks.items()}
  assert [r[k]['samples'] for k in ('heel','ball','outer_ball','toes')]==[74,19,4,27]
  q=report[side]={}
  for n in ('heel','ball','outer_ball'):
   px,py=r[n]['center_BU'][:2];point=[px,py,float(min(hits(tri,px,py)))]
   assert .0179999<point[2]<.01801
   r[n]['surface_BU']=point
   if n!='outer_ball':
    key=n+'.'+side;ox,oy,oz=J[key]['xyz']
    q[n]={'previous_error':float(min(hits(tri,ox,oy))-oz),'target':point}
    change(key,point,'R2 足跟近地斑中心下表面' if n=='heel' else 'R2 前掌内侧近地斑中心下表面')
  for i in range(1,6):
   root=J['toe%d.%s'%(i,side)];key='toe%d.tip.%s'%(i,side)
   a=np.array(root['xyz']);b=np.array(J[key]['xyz']);c=a+(b-a)*(.97 if i==1 else 1.)
   def check(p):
    levels=hits(tri,*p[:2]);xx=hits(tri[:,:,[1,2,0]],p[1],p[2])
    return {'inside_z':bool(sum(e<p[2] for e in levels)%2),'front_clearance_BU':float(max(xx)-p[0]),'z_levels':levels}
   q[key]=dict(old=check(b),new=check(c))
   if i==1:
    assert not q[key]['old']['inside_z'] and q[key]['new']['inside_z']
    change(key,c.tolist(),'R2 原趾根至端点同轴 97%，收回至表面以内的静态估计点')
   assert q[key]['new']['inside_z'],(key,q[key])
   assert np.linalg.norm(np.cross(c-a,np.array(root['axes_xyz'])[1]))<1e-8
  print(side,[(k,d['new']['inside_z'],round(d['new']['front_clearance_BU'],7))for k,d in q.items()if 'new' in d])
 record['calibration']=dict(surface_sha256=read(R/'qa/reopened.json')['hashes']['xyz'],changes=edits)
 record=runpy.run_path(str(B/'E01/src/joints.py'))['validate'](record)
 write(P/'records/joints.json',record);write(P/'qa/landmarks.json',report)
 print('updated terminal markers',list(edits))
if __name__=='__main__':make()
