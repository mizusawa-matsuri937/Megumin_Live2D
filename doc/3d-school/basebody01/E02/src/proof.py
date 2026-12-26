"""Additional proof passes from the exact cameras of the saved E02 file."""
from pathlib import Path
import sys,os
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from render import *
def lin(rgb):
 c=np.array(rgb)/255;return (*np.where(c>.04045,((c+.055)/1.055)**2.4,c/12.92),1.)
def pigment(name,rgb,edges):
 ma=bpy.data.materials.new('Proof · '+name);ma.use_nodes=True
 t=ma.node_tree;N=t.nodes;link=t.links.new;out=N.get('Material Output')
 paint=N.get('Principled BSDF');paint.inputs['Specular IOR Level'].default_value=.07;paint.inputs['Roughness'].default_value=.8
 paint.inputs['Base Color'].default_value=lin(rgb);paint.inputs['Emission Color'].default_value=lin(rgb);paint.inputs['Emission Strength'].default_value=.16
 if not edges:return ma
 uv=N.new('ShaderNodeUVMap');uv.uv_map='Proof cells'
 sep=N.new('ShaderNodeSeparateXYZ');link(uv.outputs[0],sep.inputs[0])
 def op(a,b,kind):
  q=N.new('ShaderNodeMath');q.operation=kind
  for i,x in enumerate([a,b]):
   if isinstance(x,float):q.inputs[i].default_value=x
   else:link(x,q.inputs[i])
  return q.outputs[0]
 x,y=sep.outputs[0],sep.outputs[1]
 if edges=='quad':
  d=op(op(x,y,'MINIMUM'),op(1.,op(x,y,'MAXIMUM'),'SUBTRACT'),'MINIMUM')
  w=.048
 else:
  d=op(op(x,y,'MINIMUM'),op(1.,op(x,y,'ADD'),'SUBTRACT'),'MINIMUM')
  w=.038
 alpha=N.new('ShaderNodeMapRange');alpha.inputs[1].default_value=w*.55;alpha.inputs[2].default_value=w*1.45
 link(d,alpha.inputs[0]);edge=N.new('ShaderNodeEmission');edge.inputs[0].default_value=lin((26,58,75)if edges=='quad'else(117,40,62))
 mix=N.new('ShaderNodeMixShader');link(alpha.outputs[0],mix.inputs[0]);link(edge.outputs[0],mix.inputs[1]);link(paint.outputs[0],mix.inputs[2])
 link(mix.outputs[0],out.inputs[0]);return ma
def wires(s):
 state(s,'flat')
 for o in s.objects:
  if o.get('E01_design')=='K':o.hide_render=True
 body=find(s,'E02 | K');m=body.data
 m.materials.clear()
 for name,rgb,edge in [('body',(191,209,212),'quad'),('shirt',(112,173,177),'quad'),('shorts',(100,121,155),'quad'),('hand',(189,202,202),''),('junction',(234,175,122),'tri'),('neck',(187,202,201),'')]:
  m.materials.append(pigment(name,rgb,edge))
 src=field(m.attributes['E02 Source'].data,'value');idx=field(m.attributes['E02 Kit'].data,'value')
 idx[np.isin(src,[3,5])]=3;idx[src==1]=5;idx[np.isin(src,[2,4,6])]=4
 m.polygons.foreach_set('material_index',idx)
 coords=np.zeros((nl,2),'f')
 coords[:4*nq].reshape(nq,4,2)[:]=[[0,0],[1,0],[1,1],[0,1]]
 for name in ['collar','wristL','wristR']:
  a,b=sp[name]['f'];coords[3*a-2*nq:3*b-2*nq].reshape(-1,3,2)[:]=[[0,0],[1,0],[0,1]]
 m.uv_layers.new(name='Proof cells',do_init=False).uv.foreach_set('vector',coords.ravel());m.update()
 assert sig(field(m.loop_triangles,'vertices',3))==meta['sha256']['F']
 bpy.context.view_layer.update()
def objects(s):
 state(s,'main')
 colors={'head':(112,76,99),'body':(56,166,171),'shirt':(235,236,242),'shorts':(91,96,151),'shoes':(197,77,92),'socks':(111,133,188)}
 ma=bpy.data.materials.new('E02 · objects');ma.use_nodes=True;t=ma.node_tree
 o=t.nodes.new('ShaderNodeObjectInfo');e=t.nodes.new('ShaderNodeEmission');t.links.new(o.outputs['Color'],e.inputs['Color']);t.links.new(e.outputs[0],t.nodes.get('Material Output').inputs['Surface'])
 s.view_layers[0].material_override=ma
 s.render.film_transparent=True;s.render.image_settings.color_mode='RGBA';s.cycles.use_adaptive_sampling=False;s.cycles.use_denoising=False;s.render.dither_intensity=0.;s.render.filter_size=.01
 maps={}
 for ob in s.objects:
  if ob.type!='MESH' or ob.hide_render or all(c.hide_render for c in ob.users_collection):continue
  key=ob.get('E01_part')or ob.get('E01_layer')or ('head' if 'Editable head' in ob.name else 'body'if ob.name.startswith('E02 | K')else None)
  ob.color=lin(colors[key]);maps[ob.name]=key
 assert len(maps)==20 and set(maps.values())==set(colors)
 return dict(colors=colors,objects=maps)
def main():
 s=openmodel();gpu(s);s.render.use_persistent_data=False
 for mk in list(s.timeline_markers):s.timeline_markers.remove(mk)
 cams={o['E02']:o for o in s.objects if o.type=='CAMERA'}
 specs=readj('records/shots.json');s.render.image_settings.color_depth='8'
 tag='objects'if 'objects' in sys.argv else 'wire'
 log=dict(model=readj('records/model.json')['sha256'],engine=s.render.engine,device=s.cycles.device,passes={})
 if tag=='wire':wires(s);keys=['flat_front','upper','neckL','wrist','elbow','knees','ankle']
 else:log.update(objects(s));keys=['front','l90','back']
 for k in keys:
  a=specs[k];cam=cams[k];path='qa/'+tag+'_'+k+'.png';s.camera=cam
  s.render.resolution_x=a['w'];s.render.resolution_y=a['h'];s.render.resolution_percentage=100
  s.cycles.samples=1 if tag=='objects' else 32
  s.render.filepath=str(E/path);print('SHOT',tag,k,flush=True)
  bpy.ops.render.render(write_still=True,scene=s.name)
  assert s.camera==cam and np.max(abs(np.asarray(cam.matrix_world)-a['m']))<1e-6
  log['passes'][k]=dict(path=path,sha256=sha(E/path),samples=s.cycles.samples,w=a['w'],h=a['h'])
  writej('qa/'+tag+'.json',log)
if __name__=='__main__':main()
