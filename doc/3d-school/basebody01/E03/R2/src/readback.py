import sys,os,tempfile
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from rebuild import *
sys.path[:0]=[str(T/'11'),str(B/'E01/src')]
import surface,audit,hair_check as hc
def metric(v):
 return dict(max=float(v.max()),mean=float(v.mean()),p99=float(np.percentile(v,99)))
def wrist(V,v,side):
 center=np.array(J['joints']['wrist.'+side]['xyz'])
 axis=np.array(J['joints']['wrist.'+side]['axes_xyz'][1])
 strip=np.flatnonzero((abs(V[:,1])>.16)&(V[:,2]<.607)&(V[:,2]>.567)&(V[:,1]*(1 if side=='L' else -1)>0))
 p=V[strip]-center;z=p@axis;res=[]
 for k in [-.006,-.003,0,.003,.006]:
  sel=strip[abs(z-k)<.00065];a=V[sel].astype('d');b=v[sel].astype('d');a-=a.mean(0);b-=b.mean(0)
  eig=lambda x:np.linalg.eigvalsh(x.T@x)[-2:]
  res.append(dict(z=k,n=len(sel),radius=np.sqrt(eig(b)/eig(a)),area=float(np.sqrt(np.prod(eig(b)/eig(a))))))
 return res
def main():
 info=read(D/'records/model.json');assert sha(MOD)==info['sha256']
 s,b,h=load(MOD);r=next(o for o in s.objects if o.type=='ARMATURE')
 bpy.context.window.view_layer=s.view_layers[1];s.frame_set(1)
 objs={o.get('E03_binder'):o for o in s.objects if o.get('E03_binder')}
 q=dict(model=info['sha256'],source=audit.identity_check(b.data),frames={})
 V=field(b.data.vertices)
 neck=np.load(W/'shoulder.npz')
 F=neck['f'];ids=neck['ids']
 q['raw_hash']=sig(V)
 def saveq():save(D/'qa/results.json',q)
 foot=np.load(W/'feet.npz')['ids']
 cache={}
 for a in 'LR':
  cache[a]=wrist(V,V,a)
 saveq()
 with surface.session() as scan:
  Mesh=hc._geom().Mesh
  for i in [5,2,9,1,12,3,4,6,7,8,10,11]:
   s.frame_set(i);g=bpy.context.evaluated_depsgraph_get();m=b.evaluated_get(g).data
   v=field(m.vertices);assert len(v)==len(V)
   d=dict(sig=sig(v),wrist={k:wrist(V,v,k)for k in 'LR'})
   if i in (1,12):d['err']=metric(np.linalg.norm(v-V,axis=1))
   bones=r.pose.bones
   xyz=lambda k:np.array(bones[k].head)
   d['head_offset']=float(xyz('head')[0]-.5*(xyz('upper_arm.L')[0]+xyz('upper_arm.R')[0]))
   d['bone_length_diff']=max(abs(bn.length-bn.bone.length)for bn in bones if bn.name.startswith(('upper_arm','hand','forearm','thigh','shin')))
   d['scale']=list(bones['head'].scale)
   d['wrist_centers']={a:xyz('hand.'+a) for a in 'LR'}
   d['origin']=xyz('root')
   d['bare_min']=float(v[foot,2].min())
   d['sole']={k:float(coord(objs[k].evaluated_get(g))[:,2].min()) for k in ['shoeL3','shoeR3']}
   shirt=objs['shirt'].evaluated_get(g);cl=Mesh(coord(shirt),tri(shirt.data))
   if i in (5,2,9,3,4,6,7,8):
    f=tri(m)
    u=scan(v,f)
    save(D/f'qa/full-{i}.json',u);d['SI']=u['all_intersections']
    shell=Mesh(v,f)
    d['shirt']=shell.check(cl)
    short=objs['shorts'].evaluated_get(g)
    d['shorts']=shell.check(Mesh(coord(short),tri(short.data)))
    if i in (5,9):
     for name in objs:
      if name.startswith('shoe'):
       shoe=objs[name].evaluated_get(g)
       d[name]=shell.check(Mesh(coord(shoe),tri(shoe.data)))
    del shell,f
   else:d['shirt_upper']=Mesh(v[ids],F).check(cl)
   eh=h.evaluated_get(g);hv=coord(eh);d['hair_top']=float(hv[:,2].max())
   if i in (1,2,3,4,5,6,7,8,9,10,11,12):
    hf=tri(eh.data);hm=Mesh(hv,hf)
    d['head_shirt']=hm.check(cl)
    d['head_hash']=sig(hv)
    hit,pairs=hm.check(Mesh(v[ids],F),contact_cap=30000)
    l,j=pairs[:,:2].astype(int).T
    d['head_neck']=hc._seam(hv[hf[l]].astype(float),v[ids][F[j]].astype(float))
    del hm,hf
   del cl,hv
   print(i,d.get('SI'),d.get('head_neck',{}).get('single_loop'),d.get('shirt',d.get('shirt_upper'))['contacts'],d.get('shorts',{}).get('contacts'),d.get('head_shirt',{}).get('contacts'),d['sole'],flush=True)
   q['frames'][str(i)]=d;saveq();gc.collect()
 q['restored']=all(q['frames']['1'][k]==q['frames']['12'][k] for k in ['sig','head_hash'])
 saveq()
if __name__=='__main__':
 with tempfile.TemporaryDirectory(dir=D/'work')as t:
  tempfile.tempdir=t;os.environ.update(TMPDIR=t,TEMP=t,TMP=t,CLANG_MODULE_CACHE_PATH=t+'/cache')
  main()
