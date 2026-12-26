import sys,os
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from rebuild import *
s,b,h=load(MOD)
d={}
for ob in [b,h]:
 d[ob.name]={'custom':ob.data.has_custom_normals,'slots':{}}
 for mat in ob.data.materials:
  if not mat or not mat.node_tree:continue
  d[ob.name]['slots'][mat.name]={'links':[[l.from_node.name,l.from_node.type,l.from_socket.name,l.to_node.name,l.to_socket.name]for l in mat.node_tree.links]}
save(D/'work/shaders.json',d)
print([(k,t['custom'],list(t['slots'])[:14])for k,t in d.items()],flush=True)
