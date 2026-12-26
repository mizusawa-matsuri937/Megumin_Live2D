"""One full model, serial evaluations. Disable clothing cover; compare with the original Tripo motion and N01."""
import sys,os,tempfile,time
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from common import *
sys.path[:0]=[str(T/'11'),str(B/'E01/src')]
import audit,surface,hair_check
from tripo_tests import MODEL
M=read(P/'records/tripo-model.json')
assert sha(MODEL)==M['sha256']
s,b,h=load(MODEL)
s.frame_set(1);r=find(s,'Tripo · Mixamo')
samples=read(P/'tripo/samples.json')
objs={o.get('Tripo_binding'):o for o in s.objects if o.get('Tripo_binding')}
nodes=next(md for md in b.modifiers if md.type=='NODES')
out=dict(model=M['sha256'],blender=bpy.app.version_string,raw=audit.identity_check(b.data),bones=len(r.data.bones),views=list(s.view_layers.keys()),packed=len([i for i in bpy.data.images if i.packed_file]),libs=len(bpy.data.libraries),cover=nodes.properties.inputs[b['mask_socket']]['value'],rig='Tripo Studio P2.0 / Mixamo',weights={},test={})
nodes.show_viewport=False;nodes.show_render=False
s.view_layers[1].layer_collection.children['72 · Tripo P2.0 网格与原权重'].collection.hide_viewport=False
bpy.context.window.view_layer=s.view_layers[1]
bpy.context.view_layer.update()
for n,o in objs.items():
 w=np.fromiter((sum(j.weight for j in v.groups)for v in o.data.vertices),dtype='d',count=len(o.data.vertices))
 out['weights'][n]=dict(vertices=len(w),empty=int((w<=0).sum()),max_error=float(abs(w-1).max()),groups=len(o.vertex_groups),armatures=sum(1 for md in o.modifiers if md.type=='ARMATURE'and md.object==r))
assert out['raw']['ok'] and len(objs)==23
base=field(b.data.vertices);hip=read(P/'tripo/all_motion.json')
qdir=P/'qa/cloud';qdir.mkdir(exist_ok=True)
def stats(q):
 return dict(max=float(np.max(q)),mean=float(np.mean(q)),p99=float(np.percentile(q,99)))
def main():
 tmp=P/'qa/tripo.json'
 def checkpoint():save(tmp,out)
 checkpoint()
 foot_i=np.load(W/'feet.npz')['ids']
 tri_all=tri(b.data)
 keep=(np.abs(base[:,1])<.127)|(base[:,2]>.635)
 # All body triangles apart from distal hands and wrists; original vertex indices preserved.
 region=np.all(keep[tri_all],axis=1)
 full={0,1,6,9,14,18}
 with surface.session() as scan:
  Mesh=hair_check._geom().Mesh
  for ix in [0,6,1,9,14,18,5,13,4,3,12,2,7,8,10,11,15,16,17,19]:
   row=samples[ix]
   tag=row['id'];start=time.monotonic()
   s.frame_set(ix+1);g=bpy.context.evaluated_depsgraph_get()
   def ob(k):return objs[k].evaluated_get(g)
   e=ob('body');v=coord(e);f=tri(e.data);assert len(v)==len(base) and len(f)==len(tri_all)
   a=dict(frame=ix+1,tag=tag,take=row['take'],sample=row['sample'],body_sha256=sig(v),tri_sha256=sig(f),matrix_error=max(float(abs(np.array(p.matrix)-row['matrix'][p.name]).max())for p in r.pose.bones),length_error=max(float(abs(p.length-p.bone.length))for p in r.pose.bones),min_bare=float(v[foot_i,2].min()),min_shoe=min(float(coord(ob(k))[:,2].min())for k in ('shoeL3','shoeR3')))
   if not ix or ix==19:
    a['rest']=stats(np.linalg.norm(v-base,axis=1));a['head']=sig(coord(ob('head')))
    a['all_coords']={k:sig(coord(ob(k)))for k in objs if not k.startswith(('cuff','glove'))}
    if ix==19:out['restored']=a['all_coords']==out['test']['T00']['all_coords']
   if ix in full:
    u=scan(v,f)
    save(qdir/(tag+'-full.json'),u)
    a['mesh']={k:u.get(k)for k in ('ok','zero_area_faces','nonmanifold_edges','vertex_components','euler','all_intersections','self_intersections','dihedral_over_150','signed_volume_BU3','issues')}
   # Use a complete BVH for the key poses. Other poses use a regional BVH with
   # geometric hand exclusion; no narrowing for the SI checks above.
   if ix in full:
    obj=Mesh(v,f);a['scope']='entire body'
   else:
    ff=f[region];idx,it=np.unique(ff,return_inverse=True);obj=Mesh(v[idx],it.reshape(-1,3).astype('i'));a['scope']='without distal arms and hands'
   a['contact']={}
   for k in ['shirt','shorts']+([k for k in objs if k.startswith('shoe')] if ix in (0,6,9,14,18) else []):
    part=ob(k);m=Mesh(coord(part),tri(part.data))
    q=obj.check(m)
    if k in ['shirt','shorts']:q['self']=m.check(m,ignore_shared=True,overlap_only=True)['contacts']
    a['contact'][k]=q
    del m
   del obj
   a['seconds']=time.monotonic()-start
   out['test'][tag]=a;checkpoint()
   print(tag,round(a['seconds'],2),a['matrix_error'],a.get('mesh',{}).get('all_intersections'),[(k,q['contacts']) for k,q in a['contact'].items() if q['contacts']],flush=True)
   del v,f;gc.collect()
 print('REST',out['restored'],flush=True)
with tempfile.TemporaryDirectory(dir=W,prefix='qa-')as t:
 tempfile.tempdir=t;os.environ.update(TMPDIR=t,TEMP=t,TMP=t,CLANG_MODULE_CACHE_PATH=t+'/clang')
 main()
