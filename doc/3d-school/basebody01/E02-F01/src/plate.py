"""Orthographic comparison stage, all distances in BU. A read-only cutaway of the actual vertices."""
import bpy,sys,json
import numpy as np
from pathlib import Path
from mathutils import Vector
P=Path(__file__).resolve().parents[1];W=P/'work'
sys.dont_write_bytecode=True
sys.path.insert(0,str(P/'src'));sys.path.insert(1,str(P.parent/'E02/src'))
from cloud import align
AX={'front':(278.5,799.5),'inner':(96.5,794.5),'back':(283.5,797.5)}
CROP=.190
def scenestudy(name):
 s=bpy.data.scenes.new(name)
 s.render.engine='CYCLES';s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB'
 s.cycles.max_bounces=3;s.cycles.diffuse_bounces=1;s.cycles.use_denoising=True;s.cycles.adaptive_threshold=.009;s.cycles.adaptive_min_samples=8
 s.render.resolution_percentage=100;s.render.use_persistent_data=True;s.view_settings.view_transform='Standard'
 s.world=bpy.data.worlds.new(name+' · light');s.world.use_nodes=True
 nt=s.world.node_tree;bg=nt.nodes.get('Background')
 bg.inputs[0].default_value=(.891,.884,.9,1);bg.inputs[1].default_value=1
 for key,co,power,size in [('Key',(.29,-.44,.52),2.3,.38),('Fill',(.29,.34,.24),1.25,.4),('Rim',(-.46,.2,.37),1.84,.36)]:
  l=bpy.data.lights.new(key,'AREA');l.shape='DISK';l.size=size;l.energy=power
  ob=bpy.data.objects.new(key,l);s.collection.objects.link(ob);ob.location=co;ob.rotation_euler=(Vector((.034,0,.08))-ob.location).to_track_quat('-Z','Y').to_euler()
 return s
def shader(name,white=False):
 mat=bpy.data.materials.new(name);mat.use_nodes=True;t=mat.node_tree;n=t.nodes;link=t.links.new;bs=n.get('Principled BSDF')
 bs.inputs['Roughness'].default_value=.69;bs.inputs['Specular IOR Level'].default_value=.145
 def node(ty,x,y):
  a=n.new('ShaderNode'+ty);a.location=(x,y);return a
 a=node('Attribute',-1150,330);a.attribute_name='F01 Nail'
 split=node('SeparateXYZ',-950,340);link(a.outputs['Vector'],split.inputs[0])
 edge=node('LayerWeight',-1080,-80)
 ramp=node('ValToRGB',-842,-60)
 ramp.color_ramp.elements[0].position=.08;ramp.color_ramp.elements[1].position=.88
 ramp.color_ramp.elements[0].color=(.64,.51,.43,1) if not white else (.59,.575,.56,1)
 ramp.color_ramp.elements[1].color=(.459,.323,.256,1) if not white else (.49,.49,.5,1)
 link(edge.outputs['Facing'],ramp.inputs[0])
 a=ramp.outputs[0]
 for i,c in enumerate([(.682,.509,.414,1),(.424,.273,.201,1),(.706,.57,.46,1)]):
  m=node('MixRGB',-590+i*174,220-i*55)
  link(split.outputs[i],m.inputs[0]);link(a,m.inputs[1]);m.inputs[2].default_value=c if not white else ((.52,.52,.52,1)if i==1 else (.62,.62,.62,1));a=m.outputs[0]
 link(a,bs.inputs['Base Color'])
 return mat
def mesh(s,v,q,plate,cut):
 m=bpy.data.meshes.new('F01 • Study')
 m.vertices.add(len(v));m.vertices.foreach_set('co',np.ascontiguousarray(v,dtype='f').ravel());m.loops.add(q.size);m.loops.foreach_set('vertex_index',np.ascontiguousarray(q,dtype='i').ravel());m.polygons.add(len(q));m.polygons.foreach_set('loop_start',np.arange(len(q),dtype='i')*q.shape[1])
 m.polygons.foreach_set('use_smooth',np.ones(len(q),bool));m.update(calc_edges=True)
 if plate is not None:m.attributes.new('F01 Nail','FLOAT_VECTOR','POINT').data.foreach_set('vector',plate.astype('f').ravel())
 if cut:
  import bmesh
  bm=bmesh.new();bm.from_mesh(m);bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),dist=1e-8,plane_co=(0,0,CROP),plane_no=(0,0,1),clear_outer=True)
  bm.to_mesh(m);bm.free()
 ob=bpy.data.objects.new('F01 · L / 对照样件',m);s.collection.objects.link(ob);m.materials.append(shader('F01 · 柔光'));ob['sampling']='Registered from the main master; study-only crop, above ankle.'
 return ob
def floor(s):
 m=bpy.data.meshes.new('F01 · Stage')
 m.from_pydata([(-5,-5,-.00010),(5,-5,-.00010),(5,5,-.00010),(-5,5,-.00010)],[],[(0,1,2,3)])
 o=bpy.data.objects.new(m.name,m);s.collection.objects.link(o)
 mat=bpy.data.materials.new('F01 · Ground');mat.use_nodes=True;bs=mat.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=(.465,.465,.474,1);bs.inputs['Roughness'].default_value=.94
 m.materials.append(mat);return o
def camera(s,k):
 d=bpy.data.cameras.new('F01 / '+k);cam=bpy.data.objects.new(d.name,d);s.collection.objects.link(cam);d.type='ORTHO';d.clip_start=.002;d.clip_end=10
 if k in AX:
  cx,cy=AX[k];w,h=566,887
  co={'front':(1,0,0),'inner':(0,-1,0),'back':(-1,0,0)}[k]
  pt=Vector(((283-cx)*.00025 if k=='inner' else .035,(283-cx)*.00025*co[0],(cy-443.5)*.00025));d.ortho_scale=h*.00025
 else:
  co,pt,scale={'sweep':((1,-.94,.66),(.044,0,.034),.148),'lateral':((.54,1,.32),(.044,0,.034),.143),'top':((1,.08,1.85),(.064,0,.023),.132),'dorsal':((1,.28,.22),(.071,0,.017),.086),'stride':((.01,-1,.02),(.047,0,.032),.13),'rear':((-.9,.76,.48),(.031,0,.04),.161)}[k]
  w=h=700;pt=Vector(pt);d.ortho_scale=scale
 cam.location=pt+Vector(co).normalized()*.65
 cam.rotation_euler=(pt-cam.location).to_track_quat('-Z','Y').to_euler();cam['w']=w;cam['h']=h;cam['F01']=k
 return cam
angles=[*AX,'sweep','lateral','top','dorsal','stride','rear']
def setup(s,v,q,plate=None,cut=True):
 ob=mesh(s,v,q,plate,cut)
 floor(s)
 cams={k:camera(s,k)for k in angles};s.camera=cams['sweep'];s.render.resolution_x=s.render.resolution_y=2100
 return ob
def run(s,k,path,mul=1,samples=12):
 cam=next(c for c in s.objects if c.get('F01')==k);s.camera=cam;s.cycles.samples=samples
 s.render.resolution_x=cam['w']*mul;s.render.resolution_y=cam['h']*mul;s.render.filepath=str(path)
 print('OUTPUT',k,path,flush=True);bpy.ops.render.render(write_still=True,scene=s.name)
def pre():
 from render import gpu
 args=sys.argv[sys.argv.index('--')+1:];kind=args.pop(0);s=scenestudy('F01 · Test');gpu(s)
 if kind=='raw':
  v,f=align();ob=setup(s,v*.001,f,None,False)
 else:
  x=np.load(W/'L.npz');g=np.load(W/'fitL.npz')if kind=='fit'else None
  v=(x if g is None else g)['v']-[0,.0667,.018]
  ob=setup(s,v,x['q'],g['nail']if g is not None else None)
 for k in args:run(s,k,W/(kind+'_'+k+'.png'))
 s.render.use_persistent_data=False
if __name__=='__main__':pre()
