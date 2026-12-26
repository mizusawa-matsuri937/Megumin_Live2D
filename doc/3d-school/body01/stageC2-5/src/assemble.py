"""Read C24 with Blender, exchange only the carrier data in RAM. Save to a new path."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1];sys.path.insert(0,str(D/'src'))
from parts import *
from mathutils import Vector
import compare
def carrier(scene):
 src=B/'stageC2-4'
 rec=read(W/'body.json')
 assert sha(Path(bpy.data.filepath))==rec['original_c24']==read(src/'records/reopened.json')['sha256']
 assert sha(W/'body25.glb')==rec['intermediate']
 host,=[o for o in scene.objects if o.type=='MESH' and o.name.startswith('C01')]
 pre=set(scene.objects)
 bpy.ops.import_scene.gltf(filepath=str(W/'body25.glb'),import_pack_images=True,merge_vertices=False)
 new,=[o for o in scene.objects if o not in pre and o.type=='MESH']
 bpy.context.view_layer.update()
 assert np.max(abs(np.asarray(host.matrix_world)-np.asarray(new.matrix_world)))<1e-7
 old=host.data
 me=new.data
 n=rec['retained'];c=n+rec['lining'];d=c+rec['core_faces']
 assert len(me.polygons)==rec['triangles'] and len(me.vertices)==rec['vertices']
 assert len(old.materials)==2
 me.materials.clear()
 for m in old.materials:me.materials.append(m)
 for k in ('coat','shirt','neck'):me.materials.append(mat(k))
 bridge=np.load(D/'fit/bridge.npz');core=np.load(D/'records/core.npz')
 ids=np.zeros(len(me.polygons),'i')
 ids[n:c]=1;ids[c:d]=2+core['zone'];ids[d:]=2+bridge['zone']
 me.polygons.foreach_set('material_index',ids)
 inds=np.empty((len(me.polygons),3),'i')
 me.loops.foreach_get('vertex_index',inds.ravel())
 assert inds[-4:].tolist()==rec['last_indices'] and inds[n:n+4].tolist()==rec['first_patch']
 # Legacy 1001, body 1002, transition rings 1003. Use the original independent layout of each.
 uv=me.uv_layers.active
 alluv=np.empty((len(me.polygons),3,2),'f')
 uv.data.foreach_get('uv',alluv.ravel())
 alluv[n:c]=np.load(src/'cuff/lining_uv.npy')[np.load(src/'cuff/body.npz')['faces']]
 alluv[c:d]=np.load(D/'fit/core_uv.npy')
 alluv[c:d,:,0]+=1
 alluv[d:]=bridge['uv'];alluv[d:,:,0]+=2
 uv.data.foreach_set('uv',alluv.ravel())
 uv.name='UVMap'
 finish.put_join(me,inds,c,d,D,core,bridge)
 me.update()
 host.data=me;me.name='C25  |  原身体与四圈过渡'
 host.name='C25  |  校服、颈根与袖里'
 bpy.data.objects.remove(new,do_unlink=True)
 if not old.users:bpy.data.meshes.remove(old)
 host['original_faces_retained']=n
 host['new_sleeve_faces']=c-n
 host['upper_core_faces']=d-c
 host['bridge_faces']=len(me.polygons)-d
 host['join_texture_source']='C01 PBR · '+sha(D/'records/join.npz')
 host['face_starts']=[0,n,c,d]
 host['tiles']='1001 C24 / 1002 upper / 1003 rings'
 host['cut_sha256']=sha(D/'fit/cut.npz')
 host['core_sha256']=rec['core']
 print('Joined body',n,c,d,len(me.polygons),'custom normals',me.has_custom_normals,flush=True)
 return host,rec
def prepare(s):
 s.name='C2-5  |  红魔校服 · 上半身'
 assert compare.cameras(s)==read(D/'records/cameras.json')
 cam=compare.view(s,'front')
 for ob in list(s.objects):
  ob.select_set(False)
  if ob.type in ('CAMERA','LIGHT'):ob.hide_set(True)
 bpy.context.view_layer.objects.active=next(ob for ob in s.objects if ob.get('source_part')=='collar')
 for screen in bpy.data.screens:
  for area in screen.areas:
   if area.type!='VIEW_3D':continue
   sp=area.spaces.active
   sp.overlay.show_overlays=False;sp.clip_start=.0001;sp.clip_end=50
   sp.shading.type='SOLID';sp.shading.light='STUDIO'
   sp.shading.color_type='MATERIAL'
   sp.shading.show_cavity=True;sp.shading.cavity_type='SCREEN'
   sp.shading.curvature_ridge_factor=.40;sp.shading.curvature_valley_factor=.60
   view=sp.region_3d;view.view_perspective='ORTHO';view.view_location=Vector((.036,0,.823));view.view_rotation=cam.rotation_euler.to_quaternion();view.view_distance=.47
 s.render.filepath='//../review/custom/'
 s.render.threads_mode='AUTO';s.render.use_persistent_data=False
 s.cycles.samples=32;s.render.resolution_percentage=100
 s['CameraGuide']='C25 front · F12. 06 = upper cameras. 07 = collar and tie. 08 = shawl, cord, bow and gold.'
 s['approval']='C24 H02-S and G02 locked  |  C25 upper under review'
 for n in list(bpy.data.texts):
  if 'H02-S' in n.name:bpy.data.texts.remove(n)
 note=bpy.data.texts.new('读我  |  红魔校服 C25')
 note.write('C2-5   ·   上半身验收    /    角色右侧在正面画左。\n\nF12 默认渲染上半身，首屏为材质分色的轻量实体预览。\n06 集合保留本次机位，04 集合保留 C24 机位。\n07 可分别检查翻领、系带、领结与斜纹带身。08 包含黄披肩、两股莓红编绳、圆扣、扣背与双尾。\n01 仍是一件有连续表面的着衣躯体。腰、袖、颈部按四条边界接回 C24。旧纹理在 1001，新衣身 UV 在 1002，过渡带在 1003。\n02 与 03 保留已确认的双手与手套。手部两侧共享各自网格。\n本阶段不含头部、素体、绑定和动态布料。材质以 Cycles 实渲为准。\n')
 bpy.context.view_layer.update()
def main():
 args=sys.argv[sys.argv.index('--')+1:]
 s=bpy.context.scene
 assert len([o for o in s.objects if o.type=='MESH'])==5
 host,rec=carrier(s)
 pieces()
 # A facing is a separate piece of cloth. No inherited C01 seam samples.
 binding,=[o for o in s.objects if o.get('source_part')=='binding']
 old=binding.data.materials[0]
 fabric_local=old.copy()
 fabric_local.name='C25  ·  绳边内贴边  |  facing'
 tree=fabric_local.node_tree
 main=next(n for n in tree.nodes if n.type=='BSDF_PRINCIPLED' and '接缝' not in n.label)
 output=next(n for n in tree.nodes if n.type=='OUTPUT_MATERIAL')
 tree.links.new(main.outputs[0],output.inputs[0])
 for n in list(tree.nodes):
  if n.type in ('ATTRIBUTE','MIX_SHADER','SEPXYZ') or (n.type=='BSDF_PRINCIPLED' and n!=main):tree.nodes.remove(n)
 output.location=(530,300)
 binding.data.materials[0]=fabric_local
 assert len([n for n in tree.nodes if n.type=='BSDF_PRINCIPLED'])==1
 assert output.inputs[0].links[0].from_node==main
 prepare(s)
 if args[0]!='save':
  return compare.shoot(s,W/args[0],args[1:],samples=8,small=True)
 path=D/'model/Megumin_School_C25_Upper.blend'
 assert not path.exists()
 obj={o.name:len(o.data.polygons) for o in s.objects if o.type=='MESH'}
 images=[[im.name,list(im.size)] for im in bpy.data.images if im.packed_file]
 assert len(images)==6
 r=dict(blender=bpy.app.version_string,scene=s.name,body=rec,objects=obj,triangles=sum(obj.values()),materials=fabric.PALETTE,images=images,pieces={k:sha(path_for(k)) for k in items})
 (D/'records/assembly.json').write_text(json.dumps(r,indent=2,ensure_ascii=False))
 print('Saving',path,flush=True)
 bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True,relative_remap=False)
 print('Saved',path.stat().st_size,sha(path),flush=True)
if __name__=='__main__':main()
