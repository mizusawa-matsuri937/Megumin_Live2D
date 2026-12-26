"""Render the as-built surface from the reopened character, plus matched source studies."""
import sys,os
sys.dont_write_bytecode=True
sys.path.insert(0,os.path.dirname(__file__))
from frames import *
import studio,finish,bmesh
from math import radians,cos,sin
from cloud import align
def define(s):
 for name in studio.angles:studio.camera(s,name)
 cam(s,'outer',(.047,0,.036),(.014,1,.056),.133,700,700)
 cam(s,'ankle',(.017,0,.053),(1,-.51,.17),.09,700,700)
 for a in range(0,360,15):
  t=radians(a)
  cam(s,'orbit_%03d'%a,(.045,0,.047),(cos(t),sin(t),.39),.151,640,640)
def prepare(s,tag):
 raw=tag=='raw';real=tag=='master'
 if raw:
  v,q=align();v=v*.001;attr=None;uv=None;origin=sha(P/'tripo/source.glb')
 else:
  d=np.load(W/'L.npz');ids=d['ids'];q=d['q']
  if real:
   m=find(s,'E02 | K').data
   origin=read(P/'records/model.json')['sha256']
   v=field(m.vertices,'co',3,'f')[ids]
   attr=field(m.attributes['F01 Nail'].data,'vector',3,'f')[ids]
   uv=field(m.attributes['F01 parameter'].data,'vector',3,'f')[ids]
   realQ=field(m.loops,'vertex_index')[:95488*4].reshape(-1,4)[d['faces'][::2]//2]
   assert np.array_equal(realQ,ids[q])
   final=np.load(W/'reopenL.npz')
   assert np.array_equal(final['v'],v) and np.array_equal(final['uvw'],uv)
  else:
   path=W/(tag+'L.npz');data=np.load(path)
   origin=sha(path);v=data['v'];attr=data['nail'];uv=data.get('uvw')
  v=v-[0,.0667,.018]
 scene=studio.scenestudy('F01 · '+tag)
 studio.metal(scene);define(scene);studio.floor(scene)
 ob=studio.mesh(scene,v,q,attr,False)
 mat=ob.data.materials[0]
 ramp=next(n for n in mat.node_tree.nodes if n.type=='VALTORGB').color_ramp
 ramp.interpolation='B_SPLINE'
 for e,pos,col in zip(list(ramp.elements),[0.,.61,.84,.988],[(.544,.458,.393,1),(.479,.379,.319,1),(.415,.316,.259,1),(.266,.193,.142,1)]):
  e.position=pos;e.color=col
 for n in mat.node_tree.nodes:
  if n.type=='MAP_RANGE':n.inputs['To Min'].default_value=.537
 if uv is not None:
  ob.data.attributes.new('F01 parameter','FLOAT_VECTOR','POINT').data.foreach_set('vector',np.ascontiguousarray(uv,dtype='f').ravel())
  finish.studio_material(ob.data.materials[0])
 return scene,ob,origin
def cropped(s,ob,c):
 # Orthographic section plane at the reference drawing's upper edge, perpendicular to image up.
 # Only affects the top crop of the shin in the three matched plates.
 m=ob.data.copy();clone=ob.copy();clone.data=m;s.collection.objects.link(clone)
 b=bmesh.new();b.from_mesh(m)
 rot=c.rotation_euler.to_matrix();up=rot@Vector((0,1,0))
 p=c.location+up*((443.5-34.5)*.00025)
 bmesh.ops.bisect_plane(b,geom=list(b.verts)+list(b.edges)+list(b.faces),dist=1e-8,
                        plane_co=p,plane_no=up,clear_outer=True)
 b.to_mesh(m);b.free();m.update()
 ob.hide_render=True
 return clone
def run(tag,draft,filterlist):
 prev=None
 if tag=='master':prev,_=load()
 s,ob,digest=prepare(prev,tag)
 cams={o['F01']:o for o in s.objects if o.type=='CAMERA'}
 core='front inner back sweep dorsal top stride'.split()
 formal=tag=='master'
 for kind in (['color','clay','wire'] if formal else [tag]+([tag+'-white'] if draft and tag!='raw' else [])):
  white=kind=='clay' or kind.endswith('-white')
  if white:
   mat=studio.shader('F01 · 白模',True)
   mat.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=(.47,.475,.48,1)
   ob.data.materials[0]=mat
  if kind=='wire':finish.wire(ob)
  if formal:views=list(cams) if kind!='wire' else ['sweep','top','ankle','dorsal','stride']
  elif white:views=['sweep','dorsal','stride']
  else:views=core
  for k in views:
   if filterlist and k not in filterlist and kind+'/'+k not in filterlist:continue
   c=cams[k];clip=None
   if tag!='raw' and k in studio.AX:clip=cropped(s,ob,c)
   is_ring=k.startswith('orbit_')
   mult=1 if draft else 2
   samples=16 if draft else (16 if is_ring else (32 if kind!='wire' else 24))
   s.cycles.adaptive_min_samples=8 if draft or is_ring else 12
   still(s,c,k,kind,digest,(c['w']*mult,c['h']*mult),samples,'cut' if clip else 'full',draft)
   if clip:
    m=clip.data;bpy.data.objects.remove(clip,do_unlink=True);bpy.data.meshes.remove(m);ob.hide_render=False
 s.render.use_persistent_data=False
if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:]
 run(args[0],args[1]=='draft',args[2:])
