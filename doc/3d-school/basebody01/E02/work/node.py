import sys,bpy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
sys.dont_write_bytecode=True
from build import add_mask
o=bpy.context.object
o.data.attributes.new('E02 Cover','INT','FACE').data.foreach_set('value',[0,0,1,2,4,6])
add_mask(o)
mod=o.modifiers[0];mod.show_viewport=True
for val in [0,1,3,4,6,255,0]:
 mod.properties.inputs[o['mask_socket']]['value']=val;o.update_tag();bpy.context.view_layer.update()
 ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
 print(val,len(ev.data.polygons),list(mod.node_warnings))
