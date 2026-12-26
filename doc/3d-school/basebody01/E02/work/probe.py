import bpy
m=bpy.context.object.modifiers.new('foo','NODES')
g=bpy.data.node_groups.new('group','GeometryNodeTree')
g.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
i=g.interface.new_socket(name='B',in_out='INPUT',socket_type='NodeSocketInt')
m.node_group=g
print(i.identifier,[x for x in dir(m) if x[:1]!='_'])
for k in ['properties','input_values','inputs','settings']:
 if hasattr(m,k):print(k,getattr(m,k),dir(getattr(m,k)))
print(m.properties.inputs.keys(),dir(m.properties.inputs[i.identifier]),m.properties.inputs[i.identifier])
print(m.properties.inputs[i.identifier].to_dict())
