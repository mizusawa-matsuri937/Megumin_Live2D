"""Inspect the re-opened production file. Render changes are not saved."""
import sys
from pathlib import Path
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(D/'src'))
from cameras import *
s=bpy.context.scene
args=sys.argv[sys.argv.index('--')+1:]
spec=read(D/'records/assembly.json')
src=Path(bpy.data.filepath)
assert src.samefile(D/'model/Megumin_School_C24_H02S.blend')
assert s.name==spec['scene'] and len(bpy.data.scenes)==1
assert s.render.engine=='CYCLES'
objects={a.name:len(a.data.polygons) for a in s.objects if a.type=='MESH'}
assert objects==spec['objects']
packed={im.name:list(im.size) for im in bpy.data.images if im.packed_file}
assert packed==dict(spec['maps'])
def find(prefix):
 return next(a for a in s.objects if a.name.startswith(prefix))
actual={}
for sd in 'RL':
 for prefix,key in (('Glove','glove'),('Hand','hand')):
  a=find(prefix+'.'+sd)
  delta=np.max(abs(np.array(a.matrix_world)-spec['transform'][sd][key]))
  assert delta<1.e-6
  actual[a.name]=dict(max_matrix_difference=float(delta),determinant=a.matrix_world.determinant(),mesh=a.data.name,render_visible=not a.hide_render)
for name in ['Hand','Glove']:
 assert find(name+'.R').data==find(name+'.L').data
assert s['glove_sha256']==sha(D/'records/glove.npz')
body=find('C01').data
k=spec['body']['retained']
uv=np.empty((len(body.loops),2),'f');body.uv_layers.active.data.foreach_get('uv',uv.ravel())
cuff=np.load(D/'cuff/body.npz')
assert np.array_equal(uv[k*3:],np.load(D/'cuff/lining_uv.npy')[cuff['faces'].ravel()])
del uv
npz=np.load(D/'records/glove.npz')
for prefix in ('Hand','Glove'):
 mesh=find(prefix+'.R').data
 vert=np.empty((len(mesh.vertices),3),'f')
 mesh.vertices.foreach_get('co',vert.ravel())
 if prefix=='Hand':
  # Compare full base mesh with the approved export, independent of camera.
  sys.path.insert(0,str(B/'stageC2-3b/src'))
  import shape
  j,b,attr=shape.gl(B/'stageC2-3b/model/H02-S.glb')
  diff=float(abs(vert-attr(0)[:,[0,2,1]]*[1,-1,1]).max())
  assert diff<1e-7
  del j,b,attr
 else:assert np.array_equal(vert,npz['verts'])
 del vert
s.render.threads_mode='FIXED';s.render.threads=8;s.render.use_persistent_data=True
report=dict(project=src.name,sha256=sha(src),blender=bpy.app.version_string,bytes=src.stat().st_size,objects=objects,triangles_instanced=sum(objects.values()),actual=actual,packed=packed,charts=True,hand_local_max_delta=diff,
 normal_skin_weight=s['skin_D02_weight'],cameras=len([x for x in s.objects if x.type=='CAMERA']),light_count=len([x for x in s.objects if x.type=='LIGHT']))
print('REOPENED',report,flush=True)
(D/'records/reopened.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
matte_surface,_=matte('C24 matte inspection',(.47,.50,.56,1))
old={'front','right45','right90','back','left90','left45','above','below','handR','handL','palmR','palmL'}
shots=read(D/'records/cameras.json')
def render(name):
 key,_,mode=name.partition('_')
 file=D/'review/renders'/(name+'.png')
 if file.exists():return
 cam=use_view(s,key)
 assert abs(np.array(cam.location)-shots[key]['position']).max()<1e-6
 s.render.filepath=str(file);s.cycles.samples=12 if key in old and not mode else 20
 for side in 'RL': find('Glove.'+side).hide_render=(mode=='bare')
 s.view_layers[0].material_override=matte_surface if mode=='clay' else None
 print('Review',name,flush=True)
 bpy.ops.render.render(write_still=True)
for name in args or ['handR','handL','palmR','palmL','front','cuffR','cuffL','interiorR','interiorL','dorsalR','dorsalL','detailR','detailL','thumbR','thumbL','insideR','insideL','profileR','profileL','endsR','endsL','right45','left45','right90','left90','above','below','back','handR_clay','handL_clay','dorsalR_clay','insideR_clay','cuffR_clay','interiorL_clay','detailR_clay','detailL_clay','handR_bare','handL_bare','palmR_bare','palmL_bare','dorsalR_bare','insideR_bare']:render(name)
