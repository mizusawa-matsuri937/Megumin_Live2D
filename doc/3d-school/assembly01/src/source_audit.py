import sys, bpy, json
from pathlib import Path
A=Path(__file__).resolve().parents[1];sys.path[:0]=[str(A/'src'),str(A/'qa')]
from probe import D,B,graph
from snapshot import snapshot
for tag,p,scene in [('head',D,'D02   |   Chin transition'),('body',B,'01  全身 · Live2D 材质')]:
 bpy.ops.wm.open_mainfile(filepath=str(p),load_ui=False,use_scripts=False)
 s=bpy.data.scenes[scene];bpy.context.window.scene=s;s.frame_set(1)
 def groups(t):
  return {n.name:n.node_tree.name for n in t.nodes if n.type=='GROUP' and n.node_tree} if t else {}
 data={'groups':{g.name:dict(nodes=graph(g),groups=groups(g)) for g in bpy.data.node_groups if g.type=='SHADER'},'materials':{m.name:groups(m.node_tree) for o in s.objects if o.type=='MESH' for m in o.data.materials if m}}
 (A/'records'/(tag+'_groups.json')).write_text(json.dumps(data,ensure_ascii=False))
 snapshot(s,A/'qa'/('source_'+tag+'.json'))
