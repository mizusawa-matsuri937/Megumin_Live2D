"""Independent checks on original C26 arrays and the optional trim patch."""
from trim import *
from pathlib import Path
patch=np.load(D/'trim.npz')
idx=patch['ids']
def result(lo,hi,slot,count,original_bounds):
 changes=np.flatnonzero(np.isin(patch['mat'],[lo,hi,slot]))
 move=idx[changes]
 assert np.all(np.isin(m[move],[lo,hi,slot]))
 assert np.all(np.isin(patch['zone'][changes],[lo,hi]) | (z[move]==patch['zone'][changes]))
 valid=np.isin(m,[lo,hi,slot])
 ids=np.flatnonzero(valid&original_bounds)
 assert np.all(np.isin(move,ids))
 k=np.searchsorted(ids,move)
 V,F=weld(ids)
 old=m[ids].copy();new=old.copy()
 oldw=mix[ids].copy();neww=oldw.copy()
 new[k]=patch['mat'][changes];neww[k]=patch['mix'][changes]
 stats={}
 fields=[]
 for key,M,A in [('before',old,oldw),('after',new,neww)]:
  mask=M==slot;VF=F[mask];t=V[VF];ok=norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]))>1.e-8
  segments=chains(V,VF[ok],A[mask][ok])
  measures=[];lengths=[]
  for q,j in segments[:count]:
   s=np.r_[0,norm(np.diff(q,axis=0)).cumsum()]
   p=np.stack([np.interp(np.arange(0,s[-1],.1),s,c) for c in q.T],axis=1)
   chord=norm(p[10:-10]-.5*(p[:-20]+p[20:]))
   measures.extend(chord.tolist());lengths.append(float(s[-1]))
  raw=np.where((M==slot)[:,None],A,(M==hi)[:,None].astype('d'))
  fields.append(raw[k])
  t=np.clip((raw-.31)/.38,0.,1.); shaded=t*t*(3.-2.*t)
  mn=np.full(len(V),np.inf);mx=np.full(len(V),-np.inf)
  np.minimum.at(mn,F,shaded);np.maximum.at(mx,F,shaded)
  stats[key]={'lengths_top_curves':lengths,'open_chord_p95':float(np.percentile(measures,95)),
             'crossings':len(segments),'changed_support_vertex_discontinuities':int(np.sum((mx-mn)[np.unique(F[k])]>.0001))}
 # Area integral in the edited faces, 12x12 positive Gaussian quadrature.
 fit=np.stack(fields)
 a,b,c=V[F[k]].transpose(1,0,2)
 area=norm(np.cross(b-a,c-a))*.5
 x,w=np.polynomial.legendre.leggauss(12);positive=absolute=0.
 for u,wu in zip((x+1)*.5,w*.5):
  for r,wr in zip((x+1)*.5,w*.5):
   h=np.clip((fit@np.array([u,(1.-u)*r,(1.-u)*(1.-r)])-.31)/.38,0.,1.)
   old,new=h*h*(3.-2.*h)
   d=(new-old)*area*wu*wr*(1-u)*2
   positive+=float(d.sum());absolute+=float(np.abs(d).sum())
 L=sum(stats['after']['lengths_top_curves'])
 stats['estimated_mean_growth_bu']=positive/L*.001
 stats['estimated_mean_absolute_movement_bu']=absolute/L*.001
 stats['edited_faces']=len(k)
 stats['retained_slots']=[lo,hi,slot]
 stats['before_after_open_chord_reduction_pct']=100*(1-stats['after']['open_chord_p95']/stats['before']['open_chord_p95'])
 return stats
p=v[f[:,0]]
r={'hem':result(0,2,24,3,(p[:,0]>51)&(p[:,2]>544)&(p[:,2]<589)&(abs(p[:,1])<112)),
   'sock':result(7,8,37,1,(p[:,1]>8)&(p[:,1]<100)&(p[:,2]>468)&(p[:,2]<495)&(p[:,0]>-12))}
r['sha256']=hashlib.sha256((D/'trim.npz').read_bytes()).hexdigest()
r['overlap_with_cuffs']=int(np.intersect1d(idx,np.load(D/'patch.npz')['ids']).size)
assert r['overlap_with_cuffs']==0
(D/'trim_checks.json').write_text(json.dumps(r,indent=2)+'\n')
print(r)
