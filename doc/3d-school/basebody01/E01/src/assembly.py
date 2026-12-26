import os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from studio import *
import hand,hashlib,time
def hasharr(a):return hashlib.sha256(np.ascontiguousarray(a).view('u1')).hexdigest()
def read(col,attr,n=3,d='f'):
 v=np.empty(n*len(col),d);col.foreach_get(attr,v);return v.reshape(-1,n)
def world(v,m):return np.ascontiguousarray(np.array(v,dtype=float)@m[:3,:3].T+m[:3,3],dtype='f')
def tri(name,v,f):
 m=bpy.data.meshes.new(name);m.vertices.add(len(v));m.vertices.foreach_set('co',np.ascontiguousarray(v,dtype='f').ravel());m.loops.add(f.size)
 m.loops.foreach_set('vertex_index',np.ascontiguousarray(f,dtype='i').ravel())
 m.polygons.add(len(f));m.polygons.foreach_set('loop_start',np.arange(0,f.size,3,dtype='i'))
 m.polygons.foreach_set('use_smooth',np.ones(len(f),bool));m.update(calc_edges=True)
 return m
def obj_of(objs,start):return next(x for x in objs if x.name.startswith(start))
def blendband(mat):
 t=mat.node_tree;n=t.nodes
 def node(k,x,y):o=n.new('ShaderNode'+k);o.location=(x,y);return o
 attr=node('Attribute',-1330,-1000);attr.attribute_name='Fingertip detail'
 mix=node('MixRGB',-810,-900);t.links.new(attr.outputs['Fac'],mix.inputs[0]);t.links.new(n['Complexion · Edge warmth'].outputs[0],mix.inputs[1]);t.links.new(n['Complexion · Natural nail'].outputs[0],mix.inputs[2])
 t.links.new(mix.outputs[0],n['Complexion · Scattered light'].inputs[0]);t.links.new(mix.outputs[0],n['Complexion · Silk skin · 双手'].inputs['Emission Color'])
 strength=node('Math',-850,-1170);strength.operation='MULTIPLY';strength.inputs[1].default_value=.095;t.links.new(attr.outputs['Fac'],strength.inputs[0]);t.links.new(strength.outputs[0],n['Complexion · Soft source detail'].inputs['Strength'])
def bake(s,hands,gloves):
 p=np.load(E/'work/hand.npz');H,G=p['H'],p['G'];HF,GF=p['HF'],p['GF']
 # Rejoin only bit-identical position duplicates. UVs remain per loop, including UV seams.
 _,orig,inv=np.unique(H.view('V12').ravel(),return_index=True,return_inverse=True)
 order=np.sort(orig);temp=np.empty(len(H),'i');temp[order]=np.arange(len(order),dtype='i')
 rev=temp[orig][inv];assert np.array_equal(H[order][rev],H)
 hk=rev[HF]
 hm=hands.objects[0].data
 assert np.array_equal(read(hm.loops,'vertex_index',1,'i').reshape(-1,3),HF)
 uv=read(hm.uv_layers[0].uv,'vector',2).reshape(-1,3,2)
 mat=hm.materials[0];blendband(mat)
 stats={'weld_identical':len(H)-len(order),'inputs':{},'poses':{}}
 for side in ['L','R']:
  left=side=='L';h=obj_of(hands.objects,'Hand.'+side);g=obj_of(gloves.objects,'Glove.'+side)
  m=p[side].astype(float);gm=p[side+'G'].astype(float)
  assert (np.linalg.det(m)<0)==left and (np.linalg.det(gm)<0)==left
  idx=[0,2,1] if left else [0,1,2]
  if g.data.users>1:g.data=g.data.copy()
  wp=world(H[order],m);wg=world(G,gm)
  print('building',side,flush=True)
  mesh=tri('E01 H02-S · '+side,wp,hk[:,idx]);mesh.materials.append(mat)
  layer=mesh.uv_layers.new(name='UVMap',do_init=False);layer.uv.foreach_set('vector',np.ascontiguousarray(uv[:,idx,:]).ravel())
  a=mesh.attributes.new('Fingertip detail','FLOAT','POINT');w=np.clip((.719-H[order,2])/.14,0,1);a.data.foreach_set('value',w*w*(3-2*w))
  h.data=mesh;h.matrix_world=Matrix.Identity(4);h['E01_region']=19 if left else 29
  g.data.name='E01 G02 · '+side;g.data.vertices.foreach_set('co',wg.ravel());g.matrix_world=Matrix.Identity(4)
  if left:g.data.flip_normals()
  g.data.update();g.hide_render=True;g.hide_viewport=True
  mesh.update()
  assert np.array_equal(read(g.data.loops,'vertex_index',1,'i').reshape(-1,3),GF[:,idx])
  assert np.array_equal(read(layer.uv,'vector',2).reshape(-1,3,2),uv[:,idx,:])
  stats['inputs'][side]=dict(H=hasharr(wp),G=hasharr(wg),HF=hasharr(hk[:,idx]),GF=hasharr(GF[:,idx]),uv=hasharr(uv[:,idx,:]),new_vertex_count=len(wp),old_vertex_count=len(H),source_determinant=np.linalg.det(m),winding=idx,uv_max_error=0.,basis_source_equal=True)
  if left:
   for o in [h,g]:o.shape_key_add(name='Basis',from_mix=False)
   for pose in ['half','rod']:
    h2,g2,meta=hand.deform(H,G,pose);assert np.array_equal(h2[order][rev],h2)
    pts=[world(h2[order],m),world(g2,gm)]
    stats['poses'][pose]=dict(H=hasharr(pts[0]),G=hasharr(pts[1]),metadata=meta)
    for o,q in zip([h,g],pts):
     key=o.shape_key_add(name=pose,from_mix=False);key.data.foreach_set('co',q.ravel());key.value=0
     o.data.update()
    print('Shape',pose,flush=True)
  for o in [h,g]:
   o['E01_pose']='Basis 伸掌 / half 半握 / rod 握杆，手与手套取相同值，二键互斥' if left else 'Basis 伸掌'
   o['E01_source']=('H02-S' if o==h else 'G02')+' · A03 independent, reflection baked'
 dump('records/hand.json',stats)
 bpy.context.view_layer.update()
def props(s):
 ref=json.loads((E/'research/hand/final_rod.json').read_text())['cylinder']
 c=coll(s,'06 · 左腕试件')
 center=np.array(ref['center_BU']);axis=np.array(ref['axis']);r=ref['radius_BU'];d=ref['length_BU']
 u=np.cross(axis,[0,0,1]);u/=np.linalg.norm(u);v=np.cross(axis,u);N=256
 p=[center+axis*t*d/2+r*(x*u+y*v)for t in [-1,1]for x,y in form.polar(N)]
 f=[[i,(i+1)%N,(i+1)%N+N,i+N] for i in range(N)]+[list(range(N))[::-1],list(range(N,N*2))]
 rod=create('E01 | Grip · 验证杆',p,f,c)
 rod.data.polygons[-1].use_smooth=False;rod.data.polygons[-2].use_smooth=False
 rod.data.materials.append(shader('E01 | Brass · 握杆',(160,109,53),.52,.23))
 src=np.load(E/'research/wrist/cuff.npz');m=tri('E01 · A03 袖腔',src['V'],src['F'])
 cuff=bpy.data.objects.new('E01 | Cuff · 校服左袖口',m);c.objects.link(cuff)
 m.polygons.foreach_set('use_smooth',np.arange(len(m.polygons))<int(src['cap_start']))
 t=shader('E01 | Cuff · 外套',(54,46,57),.52,.26)
 inside=shader('E01 | Cuff · 内衬',(109,42,48),.51,.21)
 for mat in [t,inside,t.copy()]:m.materials.append(mat)
 mm=m.materials[-1];mm.name='E01 | Cuff · 染边'
 tree=mm.node_tree;att=tree.nodes.new('ShaderNodeAttribute');att.attribute_name='Dye blend';att.location=(-1180,720)
 mix=tree.nodes.new('ShaderNodeMixRGB');mix.location=(-700,670)
 tree.links.new(att.outputs['Fac'],mix.inputs[0]);mix.inputs[1].default_value=t.diffuse_color;mix.inputs[2].default_value=inside.diffuse_color
 srcmix=next(n for n in tree.nodes if n.type=='MIX_RGB' and n.inputs[0].default_value>0.33 and n.inputs[0].default_value<0.35)
 tree.links.new(mix.outputs[0],srcmix.inputs[1])
 m.polygons.foreach_set('material_index',np.select([src['I']==3,src['I']==4],[0,1],2).astype('i'))
 m.attributes.new('Dye blend','FLOAT','CORNER').data.foreach_set('value',np.ascontiguousarray(src['blend'],dtype='f').ravel())
 for o in [rod,cuff]:o.hide_render=True;o.hide_viewport=True
 return rod,cuff
def trialposes():
 s,head,hands,gloves,P,bodies,fit,socket=init()
 bake(s,hands,gloves);rod,cuff=props(s)
 gpu(s);s.render.use_persistent_data=True
 cc=coll(s,'90 · Camera')
 L=np.load(E/'work/hand.npz')['L'];M=L[:3,:3]
 for view,dir0 in [('front',None),('l45',None),('l90',None),('half_front',None),('wrist',None),('handL',None),('glove',None),('sleeve',None),('half',[-1,.34,-.47]),('rod',[-1,.34,-.47]),('other',[-1,-.60,-.39]),('openEnd',[.31,1,.24])]:
  if dir0 is not None:
   ax=M@dir0;target=L[:3,3]+M@[-.054,-.012,.326];x=camat(target,ax,.123)
  elif view=='wrist':x=camat((.047,.195,.61),(.65,1,.18),.114)
  else:x=SHOTS[{'glove':'handL','sleeve':'cuffL'}.get(view,view)]
  cam=camera(cc,view,x);g=obj_of(gloves.objects,'Glove.L');h=obj_of(hands.objects,'Hand.L')
  g.hide_render=view not in ('glove','sleeve','half','rod','other','openEnd');cuff.hide_render=view!='sleeve';rod.hide_render=view not in ('rod','other','openEnd')
  for ob in [g,h]:
   ob.data.shape_keys.key_blocks['half'].value=float(view=='half')
   ob.data.shape_keys.key_blocks['rod'].value=float(not rod.hide_render)
  shot(s,cam,int(x['w']*.5),int(x['h']*.5),10,E/('work/test/'+view+'.png'))
if __name__=='__main__':trialposes()
