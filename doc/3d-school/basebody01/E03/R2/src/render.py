import sys,os;sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from rebuild import *
import photo
def run():
 global MOD
 if '--old' in sys.argv:MOD=P/'model/Megumin_BaseBody_E03_Tripo.blend'
 photo.P=D;photo.OUT=MOD
 meta=read(P/'records/tripo-model.json') if '--old' in sys.argv else read(D/'records/model.json');assert sha(MOD)==meta['sha256']
 s,b,h=load(MOD)
 if '--old' in sys.argv:
  sys.path.insert(0,str(D/'src'))
  from readback import wrist
  md=next(m for m in b.modifiers if m.type=='NODES');md.show_viewport=False
  s.frame_set(10);bpy.context.view_layer.update()
  v=coord(b.evaluated_get(bpy.context.evaluated_depsgraph_get()));V=field(b.data.vertices)
  save(D/'qa/old_wrist.json',{a:wrist(V,v,a) for a in 'LR'})
  md.show_viewport=True
 prefs=bpy.context.preferences.addons['cycles'].preferences;dev=prefs.get_devices_for_type('METAL');assert any(d.type=='METAL'for d in dev)
 prefs.compute_device_type='METAL'
 for d in dev:d.use=d.type=='METAL'
 s.cycles.device='GPU';s.render.engine='CYCLES';s.render.use_single_layer=False;s.render.use_persistent_data=True
 s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.image_settings.color_depth='8'
 s.render.use_compositing=False;s.render.use_sequencer=False;s.render.resolution_percentage=100
 s.cycles.use_denoising=True;s.cycles.max_bounces=4;s.cycles.diffuse_bounces=2;s.cycles.adaptive_threshold=.011;s.cycles.adaptive_min_samples=8
 env=(meta,s,None,{o['E02']:o for o in s.objects if o.type=='CAMERA'and o.get('E02')})
 for row in read(D/'records'/Path(sys.argv[-1])):photo.draw(env,row,row.get('draft',False))
 s.render.use_persistent_data=False
if __name__=='__main__':run()
