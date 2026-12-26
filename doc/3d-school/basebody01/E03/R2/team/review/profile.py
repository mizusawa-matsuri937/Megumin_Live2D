from seam import *
def extrema(v,f,axis,limit,mode='max'):
 fin=v[f,axis];lo=fin.min(1);hi=fin.max(1)
 values=[]
 for h in limit:
  tag=f[(lo<=h)&(hi>h)]
  a,b=np.stack((tag,np.roll(tag,-1,1)),axis=2).reshape(-1,2).T
  keep=(v[a,axis]<=h)&(v[b,axis]>h)
  a,b=a[keep],b[keep]
  t=(h-v[a,axis])/(v[b,axis]-v[a,axis])
  p=v[a,1-axis]+t*(v[b,1-axis]-v[a,1-axis])
  values.append((p.max() if mode=='max' else p.min())if len(p)else np.nan)
 return np.array(values)
def proj(v,angle):
 a=np.deg2rad(angle)
 return np.c_[(v[:,0]-.043)*np.sin(a)+v[:,1]*np.cos(a),v[:,2]]
def profile(hv,hf,v,f,angle):
 # Neck right silhouette and projected jaw underside in neutral orthographic projection.
 xx=np.linspace(.009,.050,1026);zz=np.linspace(.937,.962,626)
 vv=proj(v,angle);hh=proj(hv,angle)
 u=extrema(vv,f,1,zz)
 q=extrema(hh,hf,0,xx,'min')
 delta=np.interp(u,xx,q)-zz
 idx=np.flatnonzero(np.isfinite(delta)&(delta<=0))
 if len(idx)==0:return None
 i=idx[0]
 z=zz[i-1]+(zz[i]-zz[i-1])*delta[i-1]/(delta[i-1]-delta[i]);x=np.interp(z,zz,u)
 z1=z-.0007;x1=np.interp(z1,zz,u);x2=x+.0007;z2=np.interp(x2,xx,q)
 n=np.array([x-x1,z-z1]);h=np.array([x2-x,z2-z])
 return dict(angle=angle,profile_break_deg=float(np.degrees(np.arccos(np.clip(n@h/(np.linalg.norm(n)*np.linalg.norm(h)),-1,1)))),junction=[x,z],neck=np.c_[u,zz].tolist(),jaw=np.c_[xx,q].tolist())
def main():
 hv,hf,hfi,hi=load('head')
 v0,f,fi,ids=load('shoulder')
 ok=(hv[:,0]>.036)&(abs(hv[:,1])<.039)&(hv[:,2]>.946)&(hv[:,2]<.977)
 hf=hf[np.all(ok[hf],axis=1)]
 f=f[(v0[f,2].max(1)>.934)]
 data={}
 for tag in sys.argv[1:]:
  v=v0.copy()
  if tag!='baseline':
   paths=[P.parent/'neck'/('arc.npz' if tag in ['A','B'] else 'fair.npz'),P.parent/'jaw'/('jaw_'+tag+'.npz')]
   for path in paths:
    with np.load(path) as d:
     i=np.searchsorted(ids,d['ids']);assert np.array_equal(ids[i],d['ids'])
     v[i]+=d['new'].astype(float)-d['old']
  print(tag,flush=True)
  data[tag]={}
  for angle in [45,60,75,90]:
   p=profile(hv,hf,v,f,angle);data[tag][str(angle)]=p
   if p:print(angle,round(p['profile_break_deg'],2),np.array(p['junction']).round(6))
   else:print('NA')
 (P/'projection.json').write_text(json.dumps(data,indent=1))
if __name__=='__main__':main()
