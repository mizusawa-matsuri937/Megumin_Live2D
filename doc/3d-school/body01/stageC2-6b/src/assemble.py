"""C26B. Assemble only into memory on the accepted C26. Never save over any existing model."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.dont_write_bytecode=True
from common import *
import complexion,lacquer
def cloak(m,filename='patch.npz'):
 # Transitions keep full signed distance. The range node controls saturation.
 src=np.load(D/'cuff'/filename)
 for tag,data,name,field,width in [('mat',m.polygons,'material_index','i',1),('zone',m.attributes['Uniform region'].data,'value','i',1),('mix',m.attributes['Dye blend'].data,'value','f',3)]:
  buf=array(data,name,1,field).reshape(-1,width)
  buf[src['ids']]=src[tag].reshape(-1,width)
  data.foreach_set(name,buf.ravel());del buf
 m.update()
def boots(m):
 p=np.load(D/'soles/patch.npz');q=np.load(D/'soles/normals.npz');ids=q['ids']
 x=array(m.vertices,'co',3);x[p['ids']]=p['co']
 assert raw(x)=='8610b5327d7c6fd05b5d237cf7fb5140039615d4b9bcbaa68765ba43551cc376'
 indices=np.load(W/'faces.npy',mmap_mode='r').ravel()
 touched=np.zeros(len(m.vertices),bool);touched[ids]=True;which=touched[indices]
 def readraw():return array(m.attributes['custom_normal'].data,'value',2,'i')
 cache=W/'sole_normals.npy'
 if not cache.is_file():
  old=array(m.corner_normals,'vector',3);n=np.empty((len(x),3),'f');n[indices]=old;del old
  w=q['weight'][:,None];a=n[ids]*(1-w)+q['normals']*w
  n[ids]=a/np.linalg.norm(a,axis=1)[:,None]
  original=readraw()
  m.vertices.foreach_set('co',x.ravel());m.update()
  m.normals_split_custom_set_from_vertices(n.tolist());del n;m.update()
  dat=readraw()[which];np.save(cache,dat);del dat
 else:
  original=readraw();m.vertices.foreach_set('co',x.ravel());m.update()
 before=raw(original[~which])
 original[which]=np.load(cache)
 m.attributes['custom_normal'].data.foreach_set('value',original.ravel());m.update()
 assert np.array_equal(original,readraw())
 print('Recomputed split normals',int(which.sum()),flush=True)
 return {'corners':int(which.sum()),'frozen_other_corners':before,'all_custom':raw(original),'xyz':raw(x)}
def clasp(mat):
 a=np.load(D/'clasp/bridge.npz');v,f,uv=a['verts'],a['faces'],a['uv'];assert len(f)==109472 and (a['zone']==0).all()
 m=bpy.data.meshes.new(CLIP)
 m.vertices.add(len(v));m.vertices.foreach_set('co',np.ascontiguousarray(v,dtype='f').ravel())
 m.loops.add(f.size);m.loops.foreach_set('vertex_index',np.ascontiguousarray(f,dtype='i').ravel())
 m.polygons.add(len(f));m.polygons.foreach_set('loop_start',np.arange(len(f),dtype='i')*3)
 m.polygons.foreach_set('use_smooth',np.ones(len(f),bool));m.update(calc_edges=True)
 layer=m.uv_layers.new(name='Fabric UV',do_init=False)
 layer.data.foreach_set('uv',np.ascontiguousarray(uv,dtype='f').ravel())
 m.materials.append(mat);m.update()
 ob=bpy.data.objects.new(CLIP,m);bpy.data.collections['08   披肩与胸扣'].objects.link(ob)
 ob['source_sha256']=sha(D/'clasp/bridge.npz');ob['source_part']='clip'
def build(final):
 assert Path(bpy.data.filepath).samefile(SOURCE) and sha(SOURCE)==read(C/'records/reopened.json')['sha256']
 s=bpy.context.scene;host=bpy.data.objects[HOST];m=host.data
 assert len(bpy.data.scenes)==4
 assert len(m.polygons)==5199434 and len(m.materials)==50
 for im in bpy.data.images:
  if im.packed_file:im.use_fake_user=True
 complexion.add_band(m)
 cloak(m)
 cloak(m,'trim.npz')
 for name in ('collar','stand','knot','blade','tailR','tailL','mantle'):
  ob,=[x for x in s.objects if x.get('source_part')==name]
  a,b=np.load(W/('border_'+name+'.npy'))
  assert len(a)==len(ob.data.vertices)
  att(ob.data,'C26B · Binding',a);att(ob.data,'C26B · Selvedge',b)
 for dst,src in [('Form','form'),('Folds','fold'),('Boot roll','boot'),('Boot glint','polish')]:att(m,'C26B · '+dst,np.load(W/(src+'.npy')))
 att(m,'C26B · Carrier',np.ones(len(m.vertices),'f'))
 bands=D/'wrap'/os.environ.get('WRAP_SAMPLE','lines_alt.npz')
 band=np.load(bands)
 for dst,src in [('Layers','ink'),('Linen','shade')]:
  v=np.zeros(len(m.vertices),'f');v[band['ids']]=band[src]
  att(m,'C26B · '+dst,v)
 print('Origin, garment and cuff OK',flush=True)
 orig={x.name:[y.name for y in x.materials] for x in bpy.data.meshes}
 mats={k:complexion.make(k) for k in ('skin','hand','neck')}
 for k in lacquer.P:mats[k]=lacquer.create(k)
 old=list(m.materials)
 first=[q.get('c25b_kind')for q in old[:23]]
 print('Zones',first,flush=True)
 groups={k:group(mats[k],k)for k in first}
 remap={}
 for x in list(bpy.data.meshes):
  for i,v in enumerate(list(x.materials)):
   if v.name in remap:x.materials[i]=remap[v.name];continue
   key=v.get('c25b_kind',v.get('c25_kind'))
   if v.name.startswith('H02-S'):key='hand'
   if v.name.startswith('G02'):key='glove'
   if v.name.startswith('C25B  ·  ') and ' / 'in v.name:
    a,b=v.name.split('·')[-1].strip().split(' / ')
    new=mix(a,b,groups[a],groups[b],mats[a],mats[b])
   else:
    assert key in mats,(v.name,key)
    new=mats[key]
   remap[v.name]=new;x.materials[i]=new
 assert len(remap)==64
 for used in set(remap.values()):
  if hasattr(used.cycles,'emission_sampling'):used.cycles.emission_sampling='NONE'
 clasp(mats['gold_rim'])
 info=boots(m)
 for i,n in enumerate(SC):
  sc=bpy.data.scenes[['01  全身 · 原材质','02  局部 · 原材质','03  全身 · 白模','04  局部 · 白模'][i]]
  sc.cycles.preview_samples=12;sc.cycles.use_preview_denoising=True
  if hasattr(sc.cycles,'preview_pixel_size'):sc.cycles.preview_pixel_size='2'
  sc.name=n;sc['approval']='C26B | material and contact review';sc['Source SHA256']=sha(SOURCE) if i==0 else read(C/'records/reopened.json')['sha256']
  sc['CameraGuide']='C26B · 01/03 全身 1–10，02/04 局部 11–30，F12 看材质与白模'
  assert CLIP in sc.objects
 bpy.context.window.scene=s
 for screen in bpy.data.screens:
  for a in screen.areas:
   if a.type=='VIEW_3D':
    sh=a.spaces.active.shading;sh.type='SOLID';sh.color_type='MATERIAL';sh.light='STUDIO';sh.show_cavity=False;sh.show_specular_highlight=False
 bpy.context.view_layer.update()
 print('Material slots',len(remap),len(mats),flush=True)
 if final:
  assert not OUT.exists()
  for n in bpy.data.texts:
   if n.name.startswith('读我'):
    n.name='读我  |  C26B 校服身体验收';n.clear()
    n.write('红魔校服  /  C26B  身体独立验收\n\n场景 01、02 为 Live2D 风格材质，03、04 为白模。四个场景共享同一套网格。\n01、03 选帧 1–10，02、04 选帧 11–30。左右键切换相机，F12 查看实渲。\n默认显示轻量实体分色，不能显示节点明暗与肤色过渡。请按 F12 或切换到渲染预览。\n服装主体保留 C25B 物体名，08 集合新增胸扣背夹。右腿白绷带、左腿深袜。\n没有头部。左右手、左右手套分别共享网格。\n\n'+'\n'.join(f'{i:02}   {b}    {a}'for i,(a,b) in enumerate(read(C/'records/shots.json'),1)))
  host['C26B']='Live2D · cuffs, shoes, uniform panels'
  data=dict(trim=sha(D/'cuff/trim.npz'),cuff=sha(D/'cuff/patch.npz'),sole=sha(D/'soles/patch.npz'),clasp=sha(D/'clasp/bridge.npz'),wrap_file=bands.name,wrap=sha(bands),skin=complexion.REV,normal_patch=sha(D/'soles/normals.npz'),body=info,materials={k:v.name for k,v in remap.items()},src=sha(SOURCE),surface={k:raw(array(m.attributes[k].data,'value')) for k in m.attributes.keys() if k.startswith(('C26B','C26b'))})
  data['borders']={o.name:{k:raw(array(o.data.attributes[k].data,'value')) for k in ['C26B · Binding','C26B · Selvedge']}for o in s.objects if o.type=='MESH' and 'C26B · Binding' in o.data.attributes}
  data['schedules']={sc.name:[sc.frame_start,sc.frame_end,sc.frame_current,sc.camera.name]for sc in bpy.data.scenes}
  assert len(data['borders'])==7 and len(s.timeline_markers)==10 and s.frame_current==1
  bpy.ops.wm.save_as_mainfile(filepath=str(OUT),compress=True,relative_remap=False)
  data['sha256']=sha(OUT);write(D/'records/assembly.json',data)
  print('SAVED',OUT,data['sha256'],flush=True)
if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:];final=args[0]=='save'
 build(final)
 if not final:
  probes(W/args[0],args[1:],quality=int(os.environ.get('C26B_SPP','5')),percent=int(os.environ.get('C26B_PERCENT','58')))

