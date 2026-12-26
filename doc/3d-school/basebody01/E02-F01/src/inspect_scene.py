import sys,bpy
from pathlib import Path
path=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True;sys.path.insert(0,str(path.parent/'E02/src'))
from reopen import *
s=openmodel()
for ob in s.objects:
 if ob.get("E01_layer") in ("shoes","socks") and ("Ankle" in ob.name or "Last" in ob.name):
  print(ob.name,len(ob.data.vertices),ob.data.users,ob.data.shape_keys,[(m.name,m.type)for m in ob.modifiers],list(ob.scale),ob.hide_render,ob.hide_viewport,ob.hide_get())
skin=find(s,'E02 | K').data.materials[0]
print('skin',[(n.name,n.type) for n in skin.node_tree.nodes if n.name.startswith('Complexion')])
print('edge links',[(l.to_node.name,l.to_socket.name)for l in skin.node_tree.nodes['Complexion · Edge warmth'].outputs[0].links])
print('names',[i.name for i in s.objects if i.type=='MESH' and not i.hide_render and any(not c.hide_render for c in i.users_collection)][:24])
