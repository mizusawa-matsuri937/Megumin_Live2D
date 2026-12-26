import sys,os
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from rebuild import *
from views import *
import join,photo
s,b,h=load(MOD)
r=next(o for o in s.objects if o.type=='ARMATURE')
bpy.context.window.view_layer=s.view_layers[1]
r.animation_data_clear()
rows=read(D/'records/control.json');join.install(b,h,rows)
dev=bpy.context.preferences.addons['cycles'].preferences;dev.compute_device_type='METAL'
for d in dev.get_devices_for_type('METAL'):d.use=d.type=='METAL'
s.cycles.device='GPU';s.render.engine='CYCLES';s.render.use_single_layer=False;s.render.use_persistent_data=True
s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.image_settings.color_depth='8'
s.render.use_compositing=False;s.render.use_sequencer=False;s.render.resolution_percentage=100
s.cycles.use_denoising=True;s.cycles.max_bounces=4;s.cycles.diffuse_bounces=2
env=(read(D/'records/model.json'),s,r,{o['E02']:o for o in s.objects if o.type=='CAMERA'and o.get('E02')})
photo.P=D
s.frame_set(5)
for bn in r.data.bones:
 Q=bn.matrix_local.to_quaternion().normalized()
 r.pose.bones[bn.name].rotation_quaternion=Q.inverted()@Quaternion(rows[4]['q'].get(bn.name,[1.,0,0,0]))@Q
r.pose.bones['root'].location=(0,0,-.01318257)
r.pose.bones['head'].scale=(.918,)*3
bpy.context.view_layer.update()
tag=sys.argv[-1]
for row in [detail(5,'r45',tag,[.052,0,.932],.144),detail(5,'front',tag,[.045,0,.94],.155),detail(5,'r90',tag,[.04,0,.962],.196)]:
 row.update(samples=12,study=read(D/'records/sculpt.json'))
 photo.draw(env,row,True)
