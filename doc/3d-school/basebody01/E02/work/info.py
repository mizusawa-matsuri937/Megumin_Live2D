import bpy,sys,json
from pathlib import Path
e=Path(__file__).resolve().parents[1]
bpy.ops.wm.open_mainfile(filepath=str(e.parent/'E01/model/Megumin_BaseBody_E01.blend'),load_ui=False,use_scripts=False)
print('NODES',[k for k in dir(bpy.types) if 'Bit' in k or 'Mask' in k])
for m in [bpy.data.materials['E01 | Skin · 无衣物色带'],bpy.data.materials['C26b · 肌色 · 双手 | hand']]:
 for n in m.node_tree.nodes:
  if 'Complexion' not in n.name:continue
  a=[(x.name,list(x.default_value) if x.type=='RGBA'else x.default_value) for x in n.inputs if not x.is_linked and x.type in ('RGBA','VALUE') and not x.hide]
  if n.type=='VALTORGB':a=[list(xx.color)for xx in n.color_ramp.elements]
  print(n.name,n.type,a[:5])
print([(c.name,len(c.objects))for c in bpy.data.collections])
