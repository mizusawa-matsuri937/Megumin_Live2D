from pathlib import Path
import bpy,json,sys
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P.parent/'E02-F01/src'))
import frames
frames.P=P.parent/'E02-F01/continuation'
s,d=frames.load()
for c in bpy.data.collections:
 print('C',c.name,len(c.objects),c.hide_render,c.hide_viewport)
print('V',[(v.name,v.use) for v in s.view_layers],s.camera.name,[t.name for t in bpy.data.texts],s.frame_current,s.render.filepath)
print('S',s.name,list(s.keys()))
for a in s.view_layers[0].layer_collection.children: print('VLC',a.name,a.exclude,a.hide_viewport)
for obj in s.objects:
 if obj.get('E01_key') in ['toe1.L','toe1.tip.L','ball.L'] or obj.name.startswith('E02 | K'):
  print(obj.name, list(obj.keys()), obj.location[:],str(obj.matrix_parent_inverse)[:80])
print('SRENDER',s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage,[(m.frame,m.camera.get('E02')) for m in s.timeline_markers])
print('SUI',[(w.name,[a.type for a in w.areas]) for w in bpy.data.screens][:3])
