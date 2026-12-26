"""Actual head-neck intersections and length-weighted tangent break in seam faces.
Use host Python, never opens .blend. Input posed arrays may be supplied by caller.
"""
import sys,json,os,tempfile,hashlib,importlib.util
from pathlib import Path
import numpy as np
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parent
E=P.parents[2]
B=E.parent
def importmod(p):
 spec=importlib.util.spec_from_file_location('seam_'+p.stem,p)
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 return m
hc=importmod(B/'E01/src/hair_check.py')
def unit(v):return v/np.maximum(np.linalg.norm(v,axis=1)[:,None],1.e-26)
def normals(tris):return unit(np.cross(tris[:,1]-tris[:,0],tris[:,2]-tris[:,0]))
def endpoints(a,b):
 v={}
 for one,two in [(a,b),(b,a)]:
  fi,pt=hc._cross_edges(one,two)
  for i,p in zip(fi,pt):v.setdefault(i,{})[tuple(np.round(p,10))]=p
 q=[(i,list(v[i].values())) for i in range(len(a)) if len(v.get(i,{}))==2]
 return np.array([j for j,k in q]),np.array([k for j,k in q])
def quant(angle,w):
 if not len(angle):return {}
 idx=np.argsort(angle)
 weight=w[idx];s=np.cumsum(weight)
 return dict(n=len(angle),length_BU=float(s[-1]),mean=float(angle@w/s[-1]),max=float(angle.max()),over_45_fraction=float(w[angle>45].sum()/s[-1]),**{'p'+str(k):float(np.interp(k/100,s/s[-1],angle[idx])) for k in (10,50,90,95,99)})
def metrics(a,b,face_id_head=None,face_id_body=None,out=None):
 a=np.asarray(a,dtype='d');b=np.asarray(b,dtype='d')
 rec=hc._seam(a,b)
 indices,pt=endpoints(a,b)
 length=np.linalg.norm(pt[:,0]-pt[:,1],axis=1)
 mid=pt.mean(1)
 na=normals(a[indices]);nb=normals(b[indices])
 dot=np.sum(na*nb,axis=1)
 ang=np.rad2deg(np.arccos(np.clip(dot,-1.,1.)))
 rec['normal_step_deg']=quant(ang,length)
 alpha=np.degrees(np.arctan2(mid[:,1],mid[:,0]-.043))
 rec['sectors']={}
 for name,sel in [('visible_front',abs(alpha)<60),('midline',abs(alpha)<10),('side_L',(alpha>=60)&(alpha<105)),('side_R',(alpha<=-60)&(alpha>-105)),('back',abs(alpha)>=105)]:
  rec['sectors'][name]=quant(ang[sel],length[sel])
 if out:
  np.savez_compressed(out,points=pt,mid=mid,heading=alpha,head_normal=na,neck_normal=nb,angle=ang,segment_length=length,global_head_face=face_id_head[indices],global_body_face=face_id_body[indices])
 return rec
def load(name):
 with np.load(E/'work'/(name+'.npz')) as d:
  return d['v'].astype(float),d['f'],d['faces'],d['ids']
def find(hv,hf,hfi,v,f,fi,out=None):
 # Entire lower head cropped by E03, vs. full upper torso cropped by E03.
 Mesh=hc._geom().Mesh
 hw=Mesh(hv,hf);bw=Mesh(v,f)
 record,pairs=hw.check(bw,contact_cap=25000)
 assert record['contacts']==len(pairs)
 i,j=pairs[:,:2].astype(int).T
 if not len(i):return dict(single_loop=False,contacts=0)
 return metrics(hv[hf[i]],v[f[j]],hfi[i],fi[j],out)
def axis(v,f):
 q=[]
 for z in np.arange(.922,.958,.001):
  fa=f[((v[f,2]>=z).any(1))&((v[f,2]<z).any(1))]
  a,b=np.stack((fa,np.roll(fa,-1,axis=1)),axis=2).reshape(-1,2).T
  ix=(v[a,2]<z)&(v[b,2]>=z)
  a=a[ix];b=b[ix]
  p=v[a]+(v[b]-v[a])*((z-v[a,2])/(v[b,2]-v[a,2]))[:,None]
  q.append([round(float(z),5),*map(float,[p[:,0].min(),p[:,0].max(),p[:,1].min(),p[:,1].max(),np.ptp(p[:,0]),np.ptp(p[:,1])])])
 return q
def main():
 hv,hf,hfi,hi=load('head')
 v,f,fi,ids=load('shoulder')
 suffix='baseline'
 if len(sys.argv)>1:
  suffix=sys.argv[1]
  assert suffix.isalnum()
  for path in sys.argv[2:]:
   with np.load(path) as d:
    i=np.searchsorted(ids,d['ids']);assert np.array_equal(ids[i],d['ids'])
    v[i]+=d['new'].astype(float)-d['old']
 rec=find(hv,hf,hfi,v,f,fi,P/(suffix+'.npz'))
 rec['axis_cols']=['z','back','front','right','left','depth','width']
 rec['axis_BU']=axis(v,f)
 rec['scope']='N01 cropped head and shoulder in rest coordinates. Face normal angle over each segment weighted by arc length. No material/split normals, no real-world physical scale.'
 (P/(suffix+'.json')).write_text(json.dumps(rec,indent=1)+'\n')
 print(rec['single_loop'],rec['pairs'],rec['normal_step_deg'],rec['sectors'])
 for row in rec['axis_BU'][::4]:print(np.round(row,6))
if __name__=='__main__':
 with tempfile.TemporaryDirectory(dir=P)as t:
  os.environ.update(TMPDIR=t,TEMP=t,TMP=t,CLANG_MODULE_CACHE_PATH=t+'/cache')
  tempfile.tempdir=t;main()
