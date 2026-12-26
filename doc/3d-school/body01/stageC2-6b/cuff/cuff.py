"""Smooth the measured C26 cuff boundaries in surface coordinates. Geometry is read only."""
from pathlib import Path
import json,os,hashlib,numpy as np
D=Path(__file__).resolve().parent
W=Path(os.environ['C26B_TMP'])
def read(k):return np.load(W/(k+'.npy'),mmap_mode='r')
v=(read('co').astype('d')+read('offset'))*1000
f=read('faces');m=read('mat');z=read('zone');mix=read('mix')
slots=json.loads((W/'slots.json').read_text())
assert slots[3].endswith('| coat') and slots[4].endswith('| lining') and slots[34].endswith('coat / lining')
old=np.flatnonzero(m==34)
mid=v[f[old]].mean(1)
def norm(p):return np.linalg.norm(p,axis=-1)
def unit(p):return p/np.maximum(norm(p)[...,None],1.e-17)
def dots(a,b):return (a*b).sum(-1)
def edges(verts,F,weights):
 # Generate a topologically ordered list of the 0.5 isocontour points.
 j,k=np.where((weights>.5)!=(np.roll(weights,-1,axis=1)>.5))
 assert np.all(j[::2]==j[1::2])
 a,b=F[j,k],F[j,(k+1)%3]
 vv,w0,w1=verts[a],weights[j,k].astype('d'),weights[j,(k+1)%3].astype('d')
 q=vv+(verts[b]-vv)*((.5-w0)/(w1-w0))[:,None]
 keys=np.minimum(a,b).astype('i8')*len(verts)+np.maximum(a,b)
 ix=keys.argsort();partner=np.empty(len(ix),'i')
 if not np.all(keys[ix[::2]]==keys[ix[1::2]]):
  print('edge multiplicity',np.unique(np.unique(keys,return_counts=True)[1],return_counts=True));raise AssertionError('not closed')
 partner[ix[::2]]=ix[1::2];partner[ix[1::2]]=ix[::2]
 assert np.max(norm(q-q[partner]))<.0002
 marked=np.zeros(len(j),bool)
 chains=[]
 for start in range(len(j)):
  if marked[start]:continue
  u=start;loop=[]
  while not marked[u]:
   loop.append(u)
   marked[u]=marked[u^1]=True
   u=partner[u^1]
  assert u==start
  loop=np.asarray(loop)
  chains.append((q[loop],j[loop]))
 return sorted(chains,key=lambda p:-len(p[0]))
def weld(ids):
 # C25B has split atlas edges. Weld coincident positions privately for the field only.
 vids,ix=np.unique(f[ids].ravel(),return_inverse=True)
 verts,ii=np.unique(v[vids],axis=0,return_inverse=True)
 return verts,ii[ix.reshape(-1,3)].astype('i')
def picks(sign):return old[(mid[:,1]*sign>120)&(mid[:,2]>530)&(mid[:,2]<701)]
def debug():
 for sign in (-1,1):
  ids=picks(sign);V,F=weld(ids);a=mix[ids]
  print('side',sign,len(ids),'range',V.min(0),V.max(0),'max/min weight',a.max(),a.min())
  cls=edges(V,F,a)
  print('curves',len(cls))
  for q,j in cls[:10]:
   l=norm(q-np.roll(q,1,axis=0));t=V[F[j]];L=norm(t-np.roll(t,1,axis=1))
   print(len(q),'bbox',q.min(0).round(3),q.max(0).round(3),'length',l.sum().round(2),'edge pct',np.percentile(L,[1,10,50,90,99,100]).round(2))

def periodic(x,arc,array):
 return np.stack([np.interp(x,arc,y,period=arc[-1]) for y in array.T],axis=1)
def smooth(values,sigma):
 freq=np.fft.rfftfreq(len(values))
 return np.fft.irfft(np.fft.rfft(values,axis=0)*np.exp(-.5*(2*np.pi*freq*sigma)**2)[:,None],n=len(values),axis=0)
def fit(q,F,V,weights,n=4096,radius=3.6):
 """Periodic, uniformly sampled centreline with smoothed face normals.
 Positive direction points across the lip from shell to lining."""
 a,b,c=V[F].transpose(1,0,2)
 normals=unit(np.cross(b-a,c-a))
 t=unit(np.roll(q,-1,axis=0)-q)
 to_lining=V[F[np.arange(len(F)),weights.argmax(axis=1)]]-q
 orient=np.sign(dots(np.cross(normals,t),to_lining))
 assert np.all(orient==orient[0])
 arc=np.r_[0,norm(np.diff(np.vstack([q,q[:1]]),axis=0)).cumsum()]
 s=np.arange(n)*(arc[-1]/n)
 points=periodic(s,arc,np.vstack([q,q[:1]]))
 sig=radius*n/arc[-1]
 # Modest second-order correction keeps the broad drape and corner radii.
 line=1.28*smooth(points,sig)-.28*smooth(points,sig*1.75)
 tangent=unit(np.roll(line,-1,axis=0)-np.roll(line,1,axis=0))
 normal=unit(smooth(normals[np.searchsorted(arc,s,side='right')-1],sig*1.25))
 across=unit(np.cross(normal,tangent))*orient[0]
 return line,across

def field(points,line,across):
 """Shortest projection on the smooth closed polyline, using the local signed conormal."""
 n=len(line)
 coarse=line[::16]
 nearest=[]
 for j in range(0,len(points),400):
  delta=points[j:j+400,None,:]-coarse[None,:,:]
  nearest.append(np.argmin(np.einsum('ijk,ijk->ij',delta,delta),axis=1))
 index=np.concatenate(nearest)*16
 cand=(index[:,None]+np.arange(-13,13))%n
 x=line[cand]; y=line[(cand+1)%n]; delta=points[:,None]-x
 h=np.clip(dots(delta,y-x)/dots(y-x,y-x),0.,1.)
 vec=delta-h[:,:,None]*(y-x)
 best=np.arange(len(points)),np.argmin(dots(vec,vec),axis=1)
 d=vec[best];k=cand[best];u=h[best]
 across=unit(across[k]*(1.-u[:,None])+across[(k+1)%n]*u[:,None])
 return dots(d,across),norm(d)

def sleeve(sign,radius=4.3,slope=1.068):
 support=(v[:,1]*sign>128)&(v[:,2]>552)&(v[:,2]<630)
 ids=np.flatnonzero(support[f[:,0]]).astype('i')
 ids=ids[np.isin(m[ids],[3,4,34])]
 V,F=weld(ids)
 current=m[ids];region=z[ids]
 hit=current==34
 assert np.array_equal(ids[hit],picks(sign))
 W0=mix[ids[hit]]
 (q,j),=edges(V,F[hit],W0)
 line,across=fit(q,F[hit][j],V,W0[j],radius=radius)
 ring=hit
 flag=np.zeros(len(V),bool)
 for _ in range(4):
  flag[F[ring]]=True
  ring=flag[F].any(1)
 sel=np.flatnonzero(flag)
 # Old material signs outside small support are fixed.
 val=np.zeros(len(V),'d')
 val[F[current==4]]=1.
 val[F[hit]]=W0
 distance,width=field(V[sel],line,across)
 # The back of a folded lip may be close in Euclidean distance. Protect it
 # with the old sign away from the line and topological ring restriction.
 side=2*(val[sel]>.5).astype('d')-1
 fixed=((width>2.2)&(side*distance<.35)) | ((width>1.3)&(np.abs(distance)<.15))
 print('side',sign,'band',len(sel),'fold_guard',fixed.sum(),'changed_vertex_side',np.sum(distance*side<0))
 distance[fixed]=side[fixed]*np.maximum(.5,np.abs(distance[fixed]))
 # Do not clamp weights to 0..1. The existing .31 .. .69 SMOOTHSTEP shader
 # saturates outside that range after barycentric interpolation, not before.
 val[sel]=.5+slope*distance
 target=val[F]
 transition=(target.min(1)<.69)&(target.max(1)>.31)
 zone=np.where(target.mean(1)>.5,4,3).astype('i')
 mat=np.where(transition,34,zone).astype('i')
 weight=np.where(transition[:,None],target,0.).astype('f')
 changed=(mat!=current)|(zone!=region)|(weight!=mix[ids]).any(1)
 assert np.all(ring[changed]) and np.all(flag[F[transition]])
 print('new',transition.sum(),'old',hit.sum(),'changed',changed.sum(),'zone',np.sum(zone!=region),'weights',weight.min(),weight.max())
 q2=edges(V,F[transition],weight[transition])
 print('new loops:',[len(a) for a,b in q2])
 assert len(q2)==1
 changed_ids=ids[changed]
 return dict(ids=changed_ids,mat=mat[changed],zone=zone[changed],mix=weight[changed]),(V,F,current,mix[ids],mat,weight,q,q2[0][0],line,across)
def contour_stats(points):
 arc=np.r_[0,norm(np.diff(np.vstack([points,points[:1]]),axis=0)).cumsum()]
 sample=periodic(np.arange(0,arc[-1],.1),arc,np.vstack([points,points[:1]]))
 chord=np.linalg.norm(sample-.5*(np.roll(sample,10,axis=0)+np.roll(sample,-10,axis=0)),axis=1)
 return {'length':round(float(arc[-1]),5),'chord_1_rms':round(float(np.sqrt(np.mean(chord**2))),6),'chord_1_p95':round(float(np.percentile(chord,95)),6),'chord_1_max':round(float(chord.max()),6)}
def thickness(V,F,w):
 # Length-weighted surface width on faces intersecting the 50% isoline.
 (q,j),=edges(V,F,w)
 a,b,c=V[F[j]].transpose(1,0,2)
 r,s=b-a,c-a
 u,vv,t=w[j].astype('d').T
 n=np.cross(r,s)
 grad=((vv-u)[:,None]*np.cross(s,n)+(t-u)[:,None]*np.cross(n,r))/dots(n,n)[:,None]
 lengths=norm(q-np.roll(q,-1,axis=0))
 width=.38*(.80419989434-.19580010566)/norm(grad)
 rank=np.argsort(width)
 pct=np.interp([.05,.5,.95],np.cumsum(lengths[rank])/lengths.sum(),width[rank])
 return {'width_10_90_surface_p05_p50_p95':pct.round(5).tolist(),'width_10_90_cuff_px_unforeshortened':(pct*1248/165.9).round(3).tolist(),'width_10_90_hand_px_unforeshortened':(pct*1248/131).round(3).tolist()}
def measure(data):
 V,F,mo,wo,mn,wn,q,q2,line,across=data
 d,r=field(q,line,across);d2,r2=field(q2,line,across)
 out={'old':contour_stats(q),'new':contour_stats(q2)}
 # Relative area of matching lining on the same retained faces. Estimate with
 # a positive, degree-23 tensor quadrature rule split over the unit triangle.
 swept=(mo==34)|(mn==34)|(mo!=mn)
 a,b,c=V[F[swept]].transpose(1,0,2)
 area=norm(np.cross(b-a,c-a))*.5
 raw=[]
 for label,mat,wei,d0 in [('old',mo,wo,d),('new',mn,wn,d2)]:
  mixed=mat==34
  out[label].update(thickness(V,F[mixed],wei[mixed]))
  out[label]['distance_to_fit_abs_p50_p95_max']=np.percentile(np.abs(d0),[50,95,100]).round(5).tolist()
  out[label]['transition_faces']=int(mixed.sum())
  raw.append(np.where((mat[swept]==34)[:,None],wei[swept],(mat[swept]==4)[:,None].astype('d')))
 fine=np.stack(raw)
 x,w=np.polynomial.legendre.leggauss(12)
 change=absolute=0.
 for u,wu in zip((x+1)*.5,w*.5):
  for r,wr in zip((x+1)*.5,w*.5):
   t=np.clip((fine@np.array([u,(1.-u)*r,(1.-u)*(1.-r)])-.31)/.38,0.,1.)
   old,new=t*t*(3.-2.*t)
   delta=(new-old)*area*wu*wr*(1.-u)*2.
   change+=float(delta.sum());absolute+=float(np.abs(delta).sum())
 out['mean_boundary_shift_bu_area_estimate']={'signed':change/out['new']['length']*.001,
                                             'absolute':absolute/out['new']['length']*.001}
 return out
def combine(patches):
 joint={k:np.concatenate([p[k] for p in patches]) for k in patches[0]}
 order=joint['ids'].argsort()
 out={k:j[order] for k,j in joint.items()}
 assert np.all(np.diff(out['ids'])>0)
 return out
def continuity(V,F,mat,weights):
 # Compare post-smoothstep results at coincident vertices, then verify that
 # any mixed edge shared by two transition faces uses identical raw weights.
 raw=np.where((mat==34)[:,None],weights,(mat==4)[:,None].astype('d'))
 t=np.clip((raw-.31)/.38,0,1)
 colour=t*t*(3-2*t)
 def spread(indices,x):
  a=np.full(len(V),np.inf);b=np.full(len(V),-np.inf)
  np.minimum.at(a,indices.ravel(),x.ravel())
  np.maximum.at(b,indices.ravel(),x.ravel())
  return float(np.max(b-a))
 c=spread(F,colour)
 r=spread(F[mat==34],raw[mat==34])
 assert c<1e-6 and r<1e-6
 return {'max_shader_discontinuity':c,'max_raw_mix_discontinuity_on_mixed_faces':r}
def build(check=False):
 patches=[];stats={}
 for key,side in [('right',-1),('left',1)]:
  patch,data=sleeve(side)
  V,F,mo,wo,mn,wn,q,q2,line,across=data
  stats[key]=measure(data)
  stats[key].update(continuity(V,F,mn,wn))
  ids=patch['ids']
  stats[key]['changed_faces']=len(ids)
  stats[key]['changed_zone']=int(np.sum(z[ids]!=patch['zone']))
  stats[key]['bbox_world_bu']=(np.stack((V[F[np.isin(mo,[34])|(mn==34)]].min((0,1)),V[F[(mo==34)|(mn==34)]].max((0,1))))*.001).round(7).tolist()
  patches.append(patch)
 out=combine(patches)
 dst=D/'patch.npz'
 if check:
  with np.load(dst) as file:
   for k in out:
    assert np.array_equal(out[k],file[k])
 else:
  tmp=D/'patch.tmp.npz'
  np.savez_compressed(tmp,**out);tmp.replace(dst)
 stats['count']=len(out['ids'])
 stats['patch_sha256']=hashlib.sha256(dst.read_bytes()).hexdigest()
 stats['mix_range']=[float(np.min(out['mix'])),float(np.max(out['mix']))]
 (D/'checks.json').write_text(json.dumps(stats,indent=2)+'\n')
 print(stats['count'],stats['patch_sha256'])
if __name__=='__main__':
 import sys
 build('--check' in sys.argv)
