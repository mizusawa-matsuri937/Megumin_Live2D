"""Locally refit only the inner border of the right orange coat insert.
Work entirely in A02 world coordinates with tangent estimation on the
old 0.5 level set. Cameras are only used to report checks, not for fitting.
"""
from motif import *
def curve(d,w=None):
 g=[p['points'] for p in paths(d,w)]
 p=np.concatenate(g)
 p=p[(p[:,0]>.08)&(p[:,1]<-.14)&(p[:,2]>.296)&(p[:,2]<.354)]
 return p[np.argsort(p[:,2])]
def grade(x):
 t=np.clip(x,0.,1.)
 return t*t*(3.-2*t)
def solve(d,minz=.3075,maxz=.331,window=.00175,cap=.155,gain=.94):
 v=d['v'];w=d['w']
 use=(v[:,0]>.08)&(v[:,1]<-.14)&(v[:,2]>minz-.01)&(v[:,2]<maxz+.01)&np.isfinite(w)
 cloud=v[use];dye=w[use]
 p=curve(d)
 seg=np.r_[0.,np.linalg.norm(np.diff(p,axis=0),axis=1),0.]
 arc=(seg[:-1]+seg[1:])*.5
 now=w.copy()
 for ix in np.nonzero(use&(v[:,2]>=minz)&(v[:,2]<=maxz))[0]:
  if d['adj3'][ix] or d['adj5'][ix]:continue
  z=v[ix,2]
  near=(p[:,2]-z)/window
  wt=arc*np.exp(-.5*near**2)
  T=np.column_stack((np.ones(len(p)),near))
  fit=np.linalg.solve(T.T@(T*wt[:,None]),T.T@(p[:,:2]*wt[:,None]))
  u=(cloud[:,2]-z)/window
  axis=cloud[:,:2]-fit[:1]-u[:,None]*fit[1:]
  al=np.exp(-.5*u**2)
  m=axis.T@(al[:,None]*axis)
  # Estimate the cross-seam derivative in world BU. Penalise the unstable
  # direction perpendicular to the local cloth surface.
  ab=np.linalg.solve(m+np.eye(2)*np.trace(m)*.035,axis.T@(al*(dye-.5)))
  target=.5+(v[ix,:2]-fit[0])@ab
  rim=grade(min(z-minz,maxz-z)/.0023)
  delta=rim*np.clip(gain*(target-w[ix]),-cap,cap)
  value=np.clip(w[ix]+delta,.04,.96)
  value=np.clip(value,.28,.72)
  if abs(value-w[ix])>.001:now[ix]=value
 return now
def check(d,w,span=(.3098,.3285)):
 a=curve(d);b=curve(d,w);corners=d['t']
 limit=np.flatnonzero(np.isfinite(w)&(d['w']!=w))
 dd=w[limit]-d['w'][limit]
 orig=d['w']
 c={}
 def size(v):
  ok=(v[:,2]>span[0])&(v[:,2]<span[1]);v=v[ok]
  lens=np.linalg.norm(np.diff(v,axis=0),axis=1)
  z=np.arange(v[0,2],v[-1,2],.00005)
  q=np.column_stack([np.interp(z,v[:,2],v[:,k]) for k in [0,1]])
  diff=np.diff(q,axis=0)
  sig=np.diff(q,n=2,axis=0)
  return {'length_BU':float(lens.sum()),'highfreq_rms_BU':float(np.sqrt(np.mean(np.sum(sig**2,axis=1)))),'xy_per_z_max':float(np.max(np.linalg.norm(diff,axis=1))/.00005)}
 c['old']=size(a);c['new']=size(b)
 c['modified']=len(dd); c['range']=[float(dd.min()),float(dd.max())]
 c['xyz_bounds']=[d['v'][limit].min(0).tolist(),d['v'][limit].max(0).tolist()]
 s=np.arange(.305,.334,.000015)
 a1=np.array([np.interp(s,a[:,2],a[:,k]) for k in [0,1]])
 b1=np.array([np.interp(s,b[:,2],b[:,k]) for k in [0,1]])
 c['peak_displacement_BU']=float(np.linalg.norm(a1-b1,axis=0).max())
 c['mean_xyz_delta_BU']=np.mean(b1-a1,axis=1).tolist()+[0.]
 c['n_paths']=[len(paths(d)),len(paths(d,w))]
 uv,uw=proj('boots',a),proj('boots',b)
 q=np.arange(150,224,.25)
 r=np.interp(q,uv[::-1,1],uv[::-1,0]);t=np.interp(q,uw[::-1,1],uw[::-1,0])
 c['x_displacement_boots_max_px']=float(np.max(abs(t-r)))
 c['x_backward_steps_boots_px']=[-float(np.minimum(np.diff(k),0).sum()) for k in [r,t]]
 c['mean_corner_weight_delta']=float(np.mean(w[corners]-orig[corners]))
 ix=(d['mat']==35)&np.isin(d['f'],limit).any(axis=1)
 c['faces']=int(ix.sum())
 c['weight_range']=[float(w[limit].min()),float(w[limit].max())]
 for m in [3,5]:
  assert not np.any(np.isin(d['f'][d['mat']==m],limit))
 c['old_iso0p5_in_window']=int(len(a));c['new_iso0p5_in_window']=int(len(b))
 return c
if __name__=='__main__':
 d=load35();w=solve(d);v=d['w']
 ix=np.nonzero(np.isfinite(w)&(v!=w))[0]
 ids=d['ids'][ix]
 ix=ix[np.argsort(ids)]; ids=d['ids'][ix]
 delta=(w[ix]-v[ix]).astype('f4')
 f=d['fi'][np.isin(d['f'],ix).any(axis=1)]
 w[ix]=v[ix].astype('f4')+delta
 c=check(d,w);print(c)
 assert c['n_paths'][0]==c['n_paths'][1] and len(np.unique(ids))==len(ids)
 assert len(np.unique(d['v'][ix],axis=0))==len(ids)
 assert c['x_displacement_boots_max_px']<1.1 and c['x_backward_steps_boots_px'][1]<1.25
 assert c['faces']==len(f)
 np.savez_compressed(D/'motif.npz',ids=ids,delta=delta,old=v[ix].astype('f4'),new=w[ix].astype('f4'),fi=f)
 c['sha256']=hashlib.sha256((D/'motif.npz').read_bytes()).hexdigest()
 c['role']='candidate only, add values to the old Dye blend on material 35 only, without changing any originals'
 (D/'motif.json').write_text(json.dumps(c,indent=2)+'\n')
