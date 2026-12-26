"""Optional C26 material refinement. Cuffs, boots, wrap and original mesh are not written."""
from cuff import *
def chains(V,F,weights):
 j,k=np.where((weights>.5)!=(np.roll(weights,-1,axis=1)>.5))
 a,b=F[j,k],F[j,(k+1)%3]
 vv,w0,w1=V[a],weights[j,k].astype('d'),weights[j,(k+1)%3].astype('d')
 q=vv+(V[b]-vv)*((.5-w0)/(w1-w0))[:,None]
 keys=np.minimum(a,b).astype('i8')*len(V)+np.maximum(a,b)
 lookup={}
 for i,key in enumerate(keys):
  lookup.setdefault(key,[]).append(i)
 partner=np.full(len(j),-1,'i')
 for group in lookup.values():
  if len(group)==2:partner[group]=group[::-1]
 marked=np.zeros(len(j),bool)
 curves=[]
 for start in np.r_[np.flatnonzero(partner==-1),np.arange(len(j))]:
  if marked[start]:continue
  u=start;loop=[]
  while u>=0 and not marked[u]:
   loop.append(u)
   marked[u]=marked[u^1]=True
   u=partner[u^1]
  loop=np.asarray(loop)
  curves.append((q[loop],j[loop]))
 return sorted(curves,key=lambda p:-len(p[0]))
def inspect():
 for mat in [24,29,37]:
  ids=np.flatnonzero(m==mat); V,F=weld(ids)
  print(mat)
  for q,j in chains(V,F,mix[ids])[:24]:
   print(len(q),round(norm(np.diff(q,axis=0)).sum(),2),q[0].round(1),q[-1].round(1),q.min(0).round(1),q.max(0).round(1))

def material(ids,V,F,val,mask,lo,hi,slot):
 keep=np.isin(m[ids],[lo,hi,slot]) & mask[F].any(1)
 target=val[F[keep]]
 zone=np.where(target.mean(1)>.5,hi,lo).astype('i')
 mat=np.where((target.min(1)<.69)&(target.max(1)>.31),slot,zone).astype('i')
 weight=np.where((mat==slot)[:,None],target,0.).astype('f')
 T=ids[keep]
 preserve=~np.isin(z[T],[lo,hi]);zone[preserve]=z[T][preserve]
 change=(mat!=m[T])|(zone!=z[T])|(weight!=mix[T]).any(1)
 new=m[ids];weights=mix[ids]; new[keep]=mat; weights[keep]=weight
 return dict(ids=T[change],zone=zone[change],mat=mat[change],mix=weight[change]),new,weights
def setup(ids,lo,hi,slot):
 V,F=weld(ids)
 old=m[ids];hit=old==slot
 W0=mix[ids[hit]]
 val=np.zeros(len(V),'d')
 val[F[old==hi]]=1.
 val[F[hit]]=W0
 flag=np.zeros(len(V),bool);r=hit
 for _ in range(4):
  flag[F[r]]=True
  r=flag[F].any(1)
 flag[F[~np.isin(old,[lo,hi,slot])]]=False
 return V,F,old,hit,W0,val,flag
def ribbon(verts,F,hit,flag,values,q,faces,radius=2.6):
 arc=np.r_[0,norm(np.diff(q,axis=0)).cumsum()]
 steps=np.linspace(0,arc[-1],max(64,int(arc[-1]*8)))
 raw=np.column_stack([np.interp(steps,arc,c)for c in q.T])
 # Reflect both ends for the convolution. Keep the end regions unchanged.
 h=np.r_[raw,raw[::-1]]
 sig=radius/(steps[1]-steps[0])
 line=(1.25*smooth(h,sig)-.25*smooth(h,1.8*sig))[:len(raw)]
 band=np.zeros(len(verts),bool);band[faces]=True
 for _ in range(2):band[F[band[F].any(1)]]=True
 sel=np.flatnonzero(band&flag)
 xx=verts[sel]
 coarse=line[::8]
 ix=np.concatenate([np.argmin(norm(xx[j:j+250,None]-coarse),axis=1) for j in range(0,len(xx),250)])
 ii=np.clip(ix[:,None]*8+np.arange(-10,11),0,len(line)-1)
 k=ii[np.arange(len(ii)),np.argmin(norm(xx[:,None]-line[ii]),axis=1)]
 dist=norm(xx-line[k]);d=line[k,2]-xx[:,2]
 g=np.minimum(steps[k],arc[-1]-steps[k])
 alpha=np.clip((g-2.5)/3,0,1)*np.clip((2.3-dist)/.75,0,1)
 alpha*=np.clip((.65-np.abs(np.gradient(line,steps,axis=0)[k,2]))/.3,0,1)
 # Avoid reaching across small folds into an adjacent sheet.
 alpha[(dist>1.1)&(np.abs(d)<.3)]=0.
 alpha[(dist>1.3)&((values[sel]>.5)!=(d>0))]=0.
 alpha=alpha**2*(3.-2.*alpha)
 return sel,alpha,.5+.73*d
def hem():
 inside=(v[:,0]>51)&(v[:,2]>544)&(v[:,2]<589)&(abs(v[:,1])<112)
 ids=np.flatnonzero(inside[f[:,0]]).astype('i')
 V,F,old,hit,W0,val,flag=setup(ids,0,2,24)
 VF=F[hit];t=V[VF];ok=norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]))>1.e-8
 loops=chains(V,VF[ok],W0[ok])
 delta=np.zeros(len(V));gain=np.zeros(len(V))
 for q,j in loops[:3]:
  sel,a,d=ribbon(V,F,hit,flag,val,q,VF[ok][j])
  ids2=sel[a>gain[sel]]
  delta[ids2]=d[a>gain[sel]]
  gain[ids2]=a[a>gain[sel]]
 val=val*(1-gain)+delta*gain
 patch,mo,wo=material(ids,V,F,val,gain>0,0,2,24)
 VF=F[mo==24];t=V[VF];ok=norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]))>1.e-8
 loops2=chains(V,VF[ok],wo[mo==24][ok])
 for curves in (loops,loops2):print('hem loops',[(len(q),round(norm(np.diff(q,axis=0)).sum(),1))for q,j in curves[:12]])
 print('hem',len(patch['ids']),np.bincount(patch['mat']))
 return patch
def collar(iterations=20):
 inside=(v[:,1]>8)&(v[:,1]<100)&(v[:,2]>468)&(v[:,2]<495)&(v[:,0]>-12)
 ids=np.flatnonzero(inside[f[:,0]]).astype('i')
 V,F,old,hit,W0,val,flag=setup(ids,7,8,37)
 loops=edges(V,F[hit],W0)
 origin=val.copy()
 a,b=F.ravel(),np.roll(F,-1,axis=1).ravel()
 w=1./np.maximum(norm(V[a]-V[b]),.15)
 total=np.bincount(a,weights=w,minlength=len(V)).clip(.001)
 for _ in range(iterations):
  update=np.bincount(a,weights=w*val[b],minlength=len(V))/total
  val[flag]=val[flag]*.20+update[flag]*.80
 val[flag]=.5+3.45*(val[flag]-.5)
 pack,mo,wo=material(ids,V,F,val,flag,7,8,37)
 loops2=edges(V,F[mo==37],wo[mo==37])
 print(iterations,len(pack['ids']),len(loops2),[len(q)for q,j in loops2[:6]],contour_stats(loops2[0][0]))
 return pack
def buildtrim(check=False):
 p,q=hem(),collar(32); out=combine([p,q])
 assert np.all(np.isin(m[p['ids']],[0,2,24])) and np.all(np.isin(m[q['ids']],[7,8,37]))
 assert not np.intersect1d(out['ids'],np.load(D/'patch.npz')['ids']).size
 if check:
  with np.load(D/'trim.npz') as final:
   for k in out:assert np.array_equal(out[k],final[k])
 else:np.savez_compressed(D/'trim.npz',**out)
 print('count',len(p['ids']),len(q['ids']),len(out['ids']),hashlib.sha256((D/'trim.npz').read_bytes()).hexdigest())
if __name__=='__main__':
 import sys
 buildtrim('--check' in sys.argv)
