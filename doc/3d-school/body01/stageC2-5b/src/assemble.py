"""C25B. Read C25, build the selected belt and cloth in memory. Never save to the input."""
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build import *
import compare
import edges
def install(s):
 assert len([o for o in s.objects if o.type=='MESH'])==17
 assert sha(Path(bpy.data.filepath))==read(D.parent/'stageC2-5/records/reopened.json')['sha256']
 host=next(o for o in s.objects if o.name.startswith('C25  |  校服'))
 orig=host.data
 src=np.load(W/'assembled.npz')
 assert np.array_equal(np.asarray(host.location,'f'),src['offset'])
 for m in orig.materials:m.use_fake_user=True
 for img in bpy.data.images:
  if img.packed_file:img.use_fake_user=True
 a=src['keys'].tolist()
 me=mesh('C25B  |  衣身与新腰面',src['co'],src['faces'],src['uv'],[selected.make(k) for k in a],src['zone'])
 edges.apply(me,a,src["zone"])
 host.data=me
 if not orig.users:bpy.data.meshes.remove(orig)
 for k in list(host.keys()):
  if k not in ('original_source',):del host[k]
 host.name='C25B  |  红魔校服与腿靴'
 host['tiles']='1001 original | 1002 C25 shirt | 1003 C25 interfaces | 1004 new waist'
 host['material_regions']='records/zones.npz'
 print('Carrier rebuilt',len(me.polygons),flush=True)
 hardware()
 fold=D/'legs/pleat.npz'
 if not fold.is_file() and 'save' not in sys.argv:fold=D/'legs/pleat_test.npz'
 if fold.is_file():
  a=np.load(fold);ob=attach(mesh('C25B  |  内层搭接折片',a['verts'],a['faces'],a['uv'],[selected.make(k) for k in ['skirt','hem','skirt_inner']],a['zone']),'12   裙内搭接片')
  ob['source_sha256']=sha(fold)
  print('Second fold',len(ob.data.polygons),flush=True)
 return host
def main():
 args=sys.argv[sys.argv.index('--')+1:]
 s=bpy.context.scene
 host=install(s)
 shots=compare.cameras(s)
 assert shots==read(D/'records/cameras.json')
 if args[0]!='save':
  return compare.shoot(s,W/args[0],args[1:],samples=8,small=True)
 publish(s,host)
def publish(s,host):
 path=D/'model/Megumin_School_C25B.blend'
 assert not path.exists()
 s.name='C25B   |   红魔校服 · 腰带与全身材质'
 cam=compare.view(s,'belt')
 s.render.filepath='//../review/custom/'
 s.render.threads_mode='AUTO';s.render.use_persistent_data=False
 s.cycles.samples=32;s.render.resolution_percentage=100
 s['CameraGuide']='Press F12 for the buckle. 11 · full body, belt, skin, boots. 10 · separate leather and hardware.'
 s['approval']='H02-S / G02 locked. C25B under review.'
 for ob in s.objects:
  ob.select_set(False)
  if ob.type in ('CAMERA','LIGHT'):ob.hide_set(True)
 frame=next(o for o in s.objects if o.get('belt_part')=='frame')
 bpy.context.view_layer.objects.active=frame
 for screen in bpy.data.screens:
  for area in screen.areas:
   if area.type!='VIEW_3D':continue
   sp=area.spaces.active
   sp.overlay.show_overlays=False;sp.clip_start=.0001;sp.clip_end=50
   sp.shading.type='SOLID';sp.shading.light='STUDIO';sp.shading.color_type='MATERIAL'
   sp.shading.show_cavity=True;sp.shading.cavity_type='SCREEN'
   sp.shading.curvature_ridge_factor=.30;sp.shading.curvature_valley_factor=.50
   view=sp.region_3d;view.view_perspective='ORTHO';view.view_location=Vector((.059,0,.669));view.view_rotation=cam.rotation_euler.to_quaternion();view.view_distance=.33
 for n in list(bpy.data.texts):
  if '红魔校服 C25' in n.name:bpy.data.texts.remove(n)
 note=bpy.data.texts.new('读我  |  C25B 红魔校服')
 note.write('C25B  ·  腰带与全身材质验收\n\n首屏是轻量实体分色预览。按 F12 查看腰扣。11 集合包含本轮 20 个机位，详细的构图数据在 records/cameras.json。\n10 集合有弯曲皮带、内折衬、银框及扣针。12 集合是裙内小折片。\n01 的 Uniform region 是逐面材质分区，Dye blend 保存边界过渡权重。实体预览不会反映节点的真实过渡。双击着色器中的材质组可查看和编辑染料参数。\n袖内、衣身、腿饰和靴子仍是同一着衣表面。局部遮挡依靠光照和实际网格。原 C25 另行完整保留。\n右腿（正视画面左）缠带，左腿深袜。手和手套沿用已确认的 H02-S 与 G02。无头部，无绑定。\n')
 bpy.context.view_layer.update()
 obj={o.name:len(o.data.polygons) for o in s.objects if o.type=='MESH'}
 packed={im.name:list(im.size) for im in bpy.data.images if im.packed_file}
 assert len(packed)==6 and len(obj)==22
 assert sum(obj.values())==read(D/'records/viewer.json')['triangles']['C25B']
 data=dict(objects=obj,triangles=sum(obj.values()),maps=packed,settings=selected.settings,scene=s.name,render='CYCLES',carrier=read(D/'records/carrier.json'),hardware={o.get('belt_part'):o['source_sha256'] for o in s.objects if o.get('belt_part')},pleat=sha(D/'legs/pleat.npz'),transition=sha(W/'mix.npz'),surface_normals=sha(W/'normals.npy'),slots=[m.name for m in host.data.materials])
 (D/'records/assembly.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
 print('Saving independent project',flush=True)
 bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True,relative_remap=False)
 print('Saved',path.stat().st_size,sha(path),flush=True)
if __name__=='__main__':main()
