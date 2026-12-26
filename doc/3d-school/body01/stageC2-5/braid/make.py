"""Generate two separated, rounded, closed, bound-ended berry cords.
Right-handed Blender metric. Input p,out describe the shared path and its outward axis.
"""
import numpy as np
import sys,argparse,json,hashlib
from pathlib import Path
from scipy.interpolate import CubicSpline
D=Path(__file__).resolve().parent
ROOT=D.parent
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def norm(a):return np.linalg.norm(a,axis=-1)
def unit(a):
 r=norm(a)
 if (r<1e-12).any():raise ValueError('degenerate path axis')
 return a/r[...,None]
def clean(t):
 return np.clip(t,0,1)**3*(10-15*np.clip(t,0,1)+6*np.clip(t,0,1)**2)
def mock():
 # smooth test path with two frontal spans and the return over the shoulders
 t=np.linspace(.096,2*np.pi-.096,795)
 x=.033+.062*np.sign(np.cos(t))*abs(np.cos(t))**1.07
 y=.14*np.sin(t)
 z=.798+.023*np.cos(t)**2
 n=np.array([np.cos(t)*.14,np.sin(t)*.062,np.zeros_like(t)]).T
 return np.transpose([x,y,z]),unit(n)
def path(p,out):
 # Fit doubly reparameterized C2 splines in equal arc, never assume equal source spacing.
 ok=np.r_[True,norm(np.diff(p,axis=0))>1e-9]
 p=p[ok];out=unit(out[ok])
 si=np.r_[0,norm(np.diff(p,axis=0)).cumsum()]
 p0=CubicSpline(si,p,bc_type='natural')
 n0=CubicSpline(si,out,bc_type='natural')
 u=np.linspace(0,si[-1],max(len(p)*3,4500))
 pp=p0(u)
 su=np.r_[0,norm(np.diff(pp,axis=0)).cumsum()]
 return CubicSpline(su,pp,bc_type='natural'),CubicSpline(su,n0(u),bc_type='natural'),su[-1]
def closed(s,start,end,index,part,n):
 # longitudinal samples sorted by arclength, circumferential seam inside facing partner
 M=len(s);u=(s-start)/(end-start)
 a=np.arange((M-1)*n,dtype='i')
 b=np.where(a%n==n-1,a+1-n,a+1)
 faces=np.concatenate((np.stack([a,a+n,b+n],1),np.stack([a,b+n,b],1)))
 az=(a%n)/n
 u0=u[a//n];u1=u[a//n+1]
 lower=np.stack([u0,az],1);upper=np.stack([u1,az],1)
 offset=np.array([0.,1/n])
 uv=np.concatenate((np.stack([lower,upper,upper+offset],1),np.stack([lower,upper+offset,lower+offset],1)))
 for i in [0,1]:
  a=np.arange(n,dtype='i');b=(a+1)%n
  cap_faces=np.stack([np.full(n,M*n+i,dtype='i'),a+(M-1)*n*i,b+(M-1)*n*i],1)
  cap_uv=np.stack([np.stack([np.full(n,float(i)),(a+.5)/n],1),
   np.stack([np.full(n,u[(M-1)*i]),a/n],1),
   np.stack([np.full(n,u[(M-1)*i]),(a+1)/n],1)],1)
  if i==1:cap_faces=cap_faces[:,::-1];cap_uv=cap_uv[:,::-1]
  faces=np.concatenate([faces,cap_faces]);uv=np.concatenate([uv,cap_uv])
 uv[:,:,1]=.015+.47*uv[:,:,1]+.5*part
 uv[:,:,0]=.006+.988*uv[:,:,0]
 return faces+index,uv
def make(p,normals,diam=.01125,depth=.00785,pitch=.0164,steps=36,n=34,phase=.34,mirror=False):
 pos,guide,L=path(p,normals)
 count=round(L/pitch)
 # Soft caps remain inside the requested endpoints, no tension spike at either end.
 cap=.00142
 base=np.linspace(cap,L-cap,count*steps+1)
 tail=cap*(1-np.cos(np.arange(1,8)/8*np.pi/2))
 s=np.r_[tail,base,L-tail[::-1]]
 d=np.minimum(s,L-s)
 tip=np.sin(np.arccos(np.clip(1-d/cap,0,1)))
 scale=.56+.44*clean(d/.009)
 middle=L*.5
 if mirror:
  # Reversal is spread over a single partial lobe, pointed down at mid-back.
  a=s-middle
  travel=np.sqrt(a*a+(.00365)**2)-.00365
  theta=travel*np.pi*(count/L)+phase
 else:
  theta=-s*np.pi*(count/L)+phase
 theta+=.049*np.sin(2*np.pi*3*s/L)+.025*np.sin(2*np.pi*7*s/L+.23)
 center=pos(s)
 T=unit(pos(s,1))
 U=unit(np.cross(guide(s),T))
 N=unit(np.cross(T,U))
 # Coordinates Y in the local hanging direction, X outward.
 wid=.5*diam*scale
 dep=.5*depth*scale
 # Natural loft of flattened thread. Interior radial clearance is strictly positive
 # at every section. Opposite strands each occupy one half of the rotating disk.
 a=np.arange(n)*2*np.pi/n+np.pi
 ca=np.cos(a);sa=np.sin(a)
 r=.509+tip[:,None]*(.494*ca[None,:]*(1.+.244*sa[None,:]**2)-.021*sa[None,:]**2)
 tang=(.627+.016*np.cos(2*theta+.2))[:,None]*tip[:,None]*sa[None,:]*(1+.195*ca[None,:]**2)
 ct=np.cos(theta)[:,None];st=np.sin(theta)[:,None]
 x=dep[:,None]*(r*ct-tang*st)
 y=wid[:,None]*(r*st+tang*ct)
 # Slight compression at each crossing on the inner cheek.
 delta=x[:,:,None]*N[:,None]+y[:,:,None]*U[:,None]
 v=[];f=[];uv=[];part=[];total=0
 for i,sign in enumerate([1,-1]):
  pts=(center[:,None,:]+sign*delta).reshape(-1,3)
  caps=[]
  for j,end in enumerate([0,L]):
   plane=unit(pos(end,1));up=unit(np.cross(guide(end),plane));normal=np.cross(plane,up)
   angle=theta[0 if j==0 else -1]
   caps.append(pos(end)+.509*.56*.5*sign*(depth*np.cos(angle)*normal+diam*np.sin(angle)*up))
  pts=np.concatenate((pts,caps))
  tri,tc=closed(s,0,L,total,i,n)
  v.append(pts);f.append(tri);uv.append(tc);part.append(np.full(len(tri),i,'i'))
  total+=len(pts)
 v=(np.rint(np.vstack(v)*2**33)/2**33).astype('<f4');f=np.vstack(f).astype('<i4');uv=np.vstack(uv).astype('<f4');part=np.concatenate(part)
 assert np.isfinite(v).all() and len(uv)==len(f)
 tri=v[f].astype(float)
 signed=np.einsum('ij,ij->i',tri[:,0],np.cross(tri[:,1],tri[:,2]))/6
 area=norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]))/2
 du=uv[:,1]-uv[:,0];dv=uv[:,2]-uv[:,0]
 jac=du[:,0]*dv[:,1]-du[:,1]*dv[:,0]
 stats={'length_BU':float(L),'target_diameter_BU':diam,'target_depth_BU':depth,'lobe_count':count,'lobe_pitch_BU':float(L/count),'pitch_to_width':float(L/count/diam),'handedness':'reverse-at-back' if mirror else 'continuous','phase':phase,'samples_per_lobe':steps,'sides':n,'radial_max_radius_BU':float(np.abs(x).max()),'lateral_max_radius_BU':float(np.abs(y).max()),'vertex_count':len(v),'triangles':len(f),'volume_BU3':[float(signed[part==i].sum()) for i in [0,1]],'min_triangle_area_BU2':float(area.min()),'min_uv_double_area':float(jac.min()),'min_centerline_R_BU':float(1/norm(pos(s,2)).max()),'independent_strands':2}
 assert min(stats['volume_BU3'])>0 and area.min()>0 and jac.min()>0
 return dict(verts=v,faces=f,uv=uv,part=part),stats
def main():
 a=argparse.ArgumentParser()
 a.add_argument('--source',type=Path,default=ROOT/'records'/'cord_path.npz')
 a.add_argument('--trial',action='store_true')
 a.add_argument('--front',action='store_true')
 a.add_argument('--mirror',action='store_true')
 a.add_argument('--pitch',type=float,default=.0164)
 a.add_argument('--width',type=float,default=.01125)
 a.add_argument('--depth',type=float,default=.00785)
 a.add_argument('--phase',type=float,default=.34)
 a.add_argument('--steps',type=int,default=36)
 a.add_argument('--sides',type=int,default=34)
 args=a.parse_args()
 if args.front:
  y=np.linspace(-.14,.14,929);p=np.stack([np.full_like(y,.095),y,.821-.023*(y/.14)**2],1)
  n=np.tile([1.,0.,0.],(len(y),1));stem='front'
 elif args.trial:p,n=mock();stem='trial'
 else:
  assert args.source.resolve().is_relative_to(ROOT)
  data=np.load(args.source)
  p=data['p'].astype(float);n=data['out'].astype(float);stem='cord'
 result,stats=make(p,n,args.width,args.depth,args.pitch,args.steps,args.sides,args.phase,args.mirror)
 tgt=D/(stem+'.npz')
 np.savez_compressed(tgt,**result)
 stats['file']=tgt.name;stats['sha256']=sha(tgt)
 stats['input']='synthetic' if args.trial or args.front else str(args.source.resolve().relative_to(ROOT));stats['input_hash']=None if args.trial or args.front else sha(args.source)
 (D/(stem+'.json')).write_text(json.dumps(stats,indent=2)+'\n')
 print(json.dumps(stats,indent=2))
if __name__=='__main__':main()
