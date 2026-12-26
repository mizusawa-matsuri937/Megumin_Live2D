"""Apply D02 lamp parameters only to a transient, body-only scene."""
import runpy,sys,json
from pathlib import Path
P=Path(__file__).resolve().parent
sys.argv=['blender','--','lighting-only']
ctx=runpy.run_path(str(P/'inspect_render.py'))
globals().update({k:v for k,v in ctx.items() if not k.startswith('_')})
head=json.loads((D/'material/d02_graph.json').read_text())
assert head['scene'].strip().startswith('D02')
assert len([o for o in s.objects if o.type=='MESH'])==1
for ob in list(s.objects):
 if ob.type=='LIGHT':
  bpy.data.objects.remove(ob,do_unlink=True)
for a in head['lights']:
 d=bpy.data.lights.new(a['name'],a['type']);d.shape=a['shape'];d.size=a['size']
 if d.shape=='RECTANGLE':d.size_y=a['size_y']
 d.color=a['color'];d.energy=a['energy'];d.normalize=a['normalize']
 ob=bpy.data.objects.new(a['name'],d);s.collection.objects.link(ob)
 ob.location=a['location'];ob.rotation_euler=a['rotation']
for sky in head['world']:
 if sky['type']=='BACKGROUND':
  bg=n['Background'] if sky['label']=='Soft fill' else panel
  bg.inputs[0].default_value=sky['inputs']['0 Color'];bg.inputs[1].default_value=sky['inputs']['1 Strength']
for k,v in head['color'].items():setattr(s.view_settings,k,v)
selected=['front','neck','handR','handL','chest','boots']
for k in selected:photo(k,views[k],'d02light')
(D/'records/d02_lighting.json').write_text(json.dumps({
 'methods':'C01 native units with fixed D02 world and lamp transforms. C01 cameras retained. Original C01 material. No D02 geometry loaded.',
 'scene':head['scene'],'views':selected,'samples':s.cycles.samples,'engine':s.render.engine,'color':head['color'],
 'active_meshes':[o.name for o in s.objects if o.type=='MESH'],
 'lamps':[dict(location=list(o.location),rotation=list(o.rotation_euler),color=list(o.data.color),energy=o.data.energy,shape=o.data.shape,size=o.data.size,size_y=o.data.size_y) for o in s.objects if o.type=='LIGHT']
},indent=2))
