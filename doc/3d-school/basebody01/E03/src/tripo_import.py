"""Open the exact Tripo FBX in Blender. Restore source axes and expose the motion unchanged."""
import os,sys
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from common import *
from fbx_probe import imported
from mathutils import Matrix,Vector
D=P/'tripo'
def motion(s):
 path=D/'E03_P2_wave.fbx';t=read(D/'tasks.json')
 assert sha(path)==t['export_P2_wave']['digest']
 rig,mesh=imported(path)
 act=rig.animation_data.action;assert act
 print('rate',s.render.fps,'action',act.name,list(act.frame_range),flush=True)
 rig.name='Tripo · P2.0 | Mixamo 65';rig.show_in_front=True;rig.data.display_type='STICK'
 mesh.name='Tripo · P2.0 | 25000 target'
 rig['MCP']=t['biped']['task_id'];mesh['MCP']=t['P2_quad']['task_id']
 rig['preset']=t['motion_id']
 rig['E03']='01–159 Tripo Studio · wave_goodbye_01'
 s.frame_start=0;s.frame_end=int(act.frame_range[1])+1
 # The FBX from Tripo recenters X/Y about the retopo bounds and places the sole at Z=0.
 x=np.asarray(read(D/'P2_readback.json')['objects'][next(iter(read(D/'P2_readback.json')['objects']))]['bounds'])
 cx,cy,_=x.mean(0)
 mount=bpy.data.objects.new("Tripo / BU",None);s.collection.objects.link(mount);rig.parent=mount;mount.empty_display_size=.025
 mount.matrix_world=Matrix(((0,-1,0,-cy),(1,0,0,cx),(0,0,1,.018),(0,0,0,1)))
 bpy.context.view_layer.update()
 # Append a neutral sample on each side of the exact, untouched preset curves.
 for layer in act.layers:
  for st in layer.strips:
   for bag in st.channelbags:
    for fc in bag.fcurves:
     if not fc.data_path.startswith('pose.bones'):continue
     n=fc.array_index
     value=1. if fc.data_path.endswith('scale') or (fc.data_path.endswith('rotation_quaternion') and n==0) else 0.
     for f in (0,s.frame_end):
      key=fc.keyframe_points.insert(f,value,options={'FAST'})
      key.interpolation='CONSTANT'
     fc.update()
 frames=[]
 for f in range(0,s.frame_end+1):
  s.frame_set(f)
  M=rig.matrix_world
  row=dict(frame=f)
  for n in ['Hips','Head','LeftArm','RightArm','LeftForeArm','RightForeArm','LeftHand','RightHand','LeftFoot','RightFoot']:
   row[n]=list(M@rig.pose.bones['mixamorig:'+n].head)
  frames.append(row)
 print('origin',frames[0]['Hips'],'max',max(frames,key=lambda a:max(a['LeftHand'][2],a['RightHand'][2])))
 save(D/'motion.json',frames)
 s.frame_set(0)
 return rig,mesh
if __name__=='__main__':
 bpy.ops.wm.read_factory_settings(use_empty=True)
 s=bpy.context.scene
 rig,o=motion(s)
 for f in [0,1,20,40,60,80,100,120,140,159,160]:
  s.frame_set(f);v=coord(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
  print(f,v.min(0).round(3),v.max(0).round(3))
 s.frame_set(0);bpy.context.preferences.filepaths.save_version=0
 for screen in bpy.data.screens:
  for a in screen.areas:
   if a.type=='VIEW_3D':
    from mathutils import Vector
    x=a.spaces.active;x.region_3d.view_distance=1.35;x.region_3d.view_location=(.035,0,.58);x.region_3d.view_rotation=Vector((-1,0,0)).to_track_quat('-Z','Y');x.region_3d.view_perspective='ORTHO';x.overlay.show_overlays=False
 bpy.ops.wm.save_as_mainfile(filepath=str(D/'Tripo_P2_rig.blend'),compress=True)
