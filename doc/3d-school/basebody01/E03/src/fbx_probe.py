import sys,os
sys.path.insert(0,os.path.dirname(__file__));sys.dont_write_bytecode=True
from common import *
d=P/'tripo'
def imported(path):
 before=set(bpy.data.objects)
 bpy.ops.import_scene.fbx(filepath=str(path),use_anim=True,automatic_bone_orientation=False)
 group=list(set(bpy.data.objects)-before)
 return next(o for o in group if o.type=='ARMATURE'),next(o for o in group if o.type=='MESH')
if __name__=='__main__':
 bpy.ops.wm.read_factory_settings(use_empty=True)
 rig,o=imported(d/('E03_'+sys.argv[-1]+'.fbx'))
 print('MATS',rig.matrix_world,rig.parent,o.matrix_world,o.parent,o.modifiers[0].use_deform_preserve_volume)
 print('ACTIONS',[(a.name,list(a.frame_range))for a in bpy.data.actions])
 print('ACTIVE',rig.animation_data.action.name if rig.animation_data and rig.animation_data.action else '-')
 f=tri(o.data);v=coord(o)
 print('range',v.min(0),v.max(0))
 for a in o.vertex_groups:
  if 'Right' in a.name:continue
  vals=np.array([next((x.weight for x in p.groups if x.group==a.index),0.) for p in o.data.vertices])
  print(a.name,round(vals.sum(),1),int((vals>.5).sum()))
 print('NECK',rig.data.bones['mixamorig:Head'].head_local)
