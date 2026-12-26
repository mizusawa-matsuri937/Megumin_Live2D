"""E02 loop order and two independent texture coordinate channels."""
import sys,json,hashlib
from pathlib import Path
import numpy as np
E=Path(__file__).resolve().parents[1];O=E.parent/'E01';W=E/'work';R=E/'research'
def readj(p):return json.loads((E/p).read_text())
def writej(p,d):(E/p).write_text(json.dumps(d,ensure_ascii=False,indent=1)+'\n')
def sig(a):return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()
def sha(p):
 d=hashlib.sha256()
 with p.open('rb')as file:
  for buf in iter(lambda:file.read(2**21),b''):d.update(buf)
 return d.hexdigest()
def field(a,k,n=1,d='i'):
 x=np.empty(len(a)*n,d);a.foreach_get(k,x);return x.reshape(-1,n) if n>1 else x
def masterdata():return dict(np.load(W/'master.npz'))
meta=readj('records/merge.json');sp=meta['spans'];nq=meta['quads'];nt=meta['triangles'];nf=nt-nq;nl=3*nt-2*nq
def reduce(a):
 assert np.array_equal(a[:2*nq:2],a[1:2*nq:2])
 return np.concatenate((a[:nq*2:2],a[nq*2:]))
def uv_corner(q,t,u):
 # Both old triangles share a UV across their diagonal.
 a=np.empty((len(q),4,2),'f');ix=np.arange(len(q))[:,None]
 dest=(q[:,:,None]==t.reshape(-1,6)[:,None,:]);assert (dest.sum(1)==1).all()
 k=np.argmax(dest,axis=1);a[ix,k]=u.reshape(-1,6,2)
 assert np.array_equal(a[ix,k],u.reshape(-1,6,2))
 return a.reshape(-1,2)
def uvstats(u):
 x,y,z=u.astype(float).transpose(1,0,2);v=y-x;w=z-x;d=.5*(v[:,0]*w[:,1]-v[:,1]*w[:,0])
 assert np.isfinite(d).all()
 return {'min':u.min((0,1)).tolist(),'max':u.max((0,1)).tolist(),'area':float(abs(d).sum()),'area_min':float(d.min()),'zero':int((d==0).sum()),'negative':int((d<0).sum()),'positive':int((d>0).sum())}
def pack(D,trial=False):
 n=np.load(R/'neck/join.npz');bb=np.load(R/'uv/body.npz')['uv'][D['body_keep']]
 # Wrist strips subtend ~.085 BU with a .006 BU rise. Preserve their material aspect.
 rects={'body':(.75,.75,.000,.250),'neck':(.13136,.13136,.775,.807),'collar':(.13136,.13136,.775,.807),'handL':(.25,.25,.25,0),'handR':(.25,.25,0,0),'wristL':(.113,.008,.775,.762),'wristR':(.113,.008,.775,.723)}
 ret={'layout':rects,'regions':{},'draft':trial};legacy=np.empty((nl,2),'f');atlas=np.empty_like(legacy)
 for name,span in sp.items():
  a,b=span['f'];dst=slice(max(a*3-2*nq,0),b*3-2*nq);inherited=None
  if name=='body':u=bb
  elif name=='neck':u=n['neck_uv']
  elif name=='collar':u=n['bridge_uv']
  else:
   side=name[-1];j=np.load(R/('wrist/join_'+side+'.npz'))
   if name.startswith('wrist'):u=j['bridge_uv']
   else:
    inherited=np.load(W/('Hand.'+side+'.npz'))['uv'][j['hand_keep']]
    if not trial:u=np.load(R/('hand/atlas_v2_'+side+'.npy'))
    else:
     u=inherited.copy()
     if side=='L':u[:,:,0]=1.-u[:,:,0]
  sx,sy,ox,oy=rects[name];placed=(u.astype('f')*np.array([sx,sy],'f')+np.array([ox,oy],'f')).astype('f')
  stats=uvstats(placed)
  if inherited is not None:stats.update(source=uvstats(inherited),originalUV=sig(inherited))
  if not trial:assert stats['zero']==0 and stats['negative']==0,(name,stats)
  ret['regions'][name]=stats
  if name=='body':result=uv_corner(D['body_q'],D['F'][:2*nq],placed)
  else:result=placed.reshape(-1,2)
  atlas[dst]=result;legacy[dst]=result if inherited is None else inherited.reshape(-1,2)
 assert atlas.min()>=0 and atlas.max()<=1
 ret['channels']={k:sig(a)for k,a in [('UVMap',legacy),('E02 Atlas',atlas)]}
 ret['coverage']=sum(x['area'] for x in ret['regions'].values())
 return {'UVMap':legacy,'E02 Atlas':atlas},ret
if __name__=='__main__':
 u,meta=pack(masterdata(),'trial'in sys.argv)
 print([(k,v['area'],v['negative'],v['zero'])for k,v in meta['regions'].items()])
