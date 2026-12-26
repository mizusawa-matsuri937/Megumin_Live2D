"""Read-only Cycles tests and local extracts, with all changes discarded on exit."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
def shots():return {n['id']:n for n in json.loads((PRE/'records/shots.json').read_text())}
def zoom(s,key,x,y,scale,w,h,n,file,copy=False):
 shot=shots()[key]
 s.frame_set(shot['frame']);b=s.camera
 assert b['A02_id']==key
 c=b.copy();c.data=b.data.copy();c.name='Diagnostic '+key;s.collection.objects.link(c)
 bpy.context.view_layer.update()
 m=Matrix(shot['m'])
 m.translation+=m.to_3x3()@Vector((x-shot['w']/2,shot['h']/2-y,0))*(shot['scale']/max(shot['w'],shot['h']))
 c.matrix_world=m;c.data.ortho_scale=scale
 bpy.context.view_layer.update()
 # Temporarily remove the marker switch for this view before rendering.
 mark=next(p for p in s.timeline_markers if p.frame==shot['frame'])
 mark.camera=c
 shoot(s,c,w,h,n,file)
 assert s.camera==c
 camera={'base':key,'matrix':[list(row) for row in c.matrix_world],'width':w,'height':h,'scale':c.data.ortho_scale,'samples':n,'camera':c.name,'sha256':sha(file)}
 mark.camera=b;s.camera=b;bpy.data.objects.remove(c,do_unlink=True)
 return camera
def plate(s,path,samples=32,width=1960):
 return zoom(s,'l120',674,523,.085,width,round(width*5/7),samples,path)
def local(s):
 o=next(x for x in s.objects if x.type=='MESH' and '红魔校服与腿靴' in x.name)
 m=o.data
 def read(c,k,w,d='f4'):
  a=np.empty((len(c),w),d);c.foreach_get(k,a.ravel());return a if w>1 else a[:,0]
 v=(read(m.vertices,'co',3)@np.array(o.matrix_world)[:3,:3].T+np.array(o.matrix_world)[:3,3]).astype('f4')
 f=read(m.loops,'vertex_index',1,'i4').reshape(-1,3)
 targets={'belt':(840,354,440,210),'waist':(610,641,210,190),'coat':(377,1120,90,78),'knees':(750,189,38,48),'boots':(176,189,30,40)}
 ss=shots();out={}
 for key,(x,y,w,h) in targets.items():
  shot=ss[key];mat=np.array(shot['m']);k=max(shot['w'],shot['h'])/shot['scale']
  uv=(v-mat[:3,3])@mat[:3,:2]*[k,-k]+[shot['w']/2,shot['h']/2]
  keep=(abs(uv[:,0]-x)<w)&(abs(uv[:,1]-y)<h)
  fi=np.where(keep[f].any(1))[0]
  ids,rev=np.unique(f[fi].ravel(),return_inverse=True)
  out[key]=dict(v=v[ids],ids=ids,f=rev.reshape(-1,3).astype('i4'),fi=fi,mat=read(m.polygons,'material_index',1,'i4')[fi],names=np.array([sl.name for sl in o.material_slots]))
 normals=read(m.corner_normals,'vector',3).reshape(-1,3,3)
 for d in out.values():d['cn']=normals[d['fi']]
 del normals
 for at in m.attributes:
  if at.data_type!='FLOAT':continue
  data=read(at.data,'value',1)
  for d in out.values():
   if at.domain=='POINT':d[at.name]=data[d['ids']]
   elif at.domain=='CORNER':d[at.name]=data.reshape(-1,3)[d['fi']]
 for k,d in out.items():
  print(k,len(d['v']),len(d['f']),flush=True);np.savez(W/(k+'.npz'),**d)
def unlit(s,folder):
 # Colour supplied by the toon shader prior to any scene lighting, AO, grazing ink or material response.
 active=[]
 trees=list(bpy.data.node_groups)+[m.node_tree for m in bpy.data.materials if m.node_tree]
 for t in trees:
  if 'Layer overlap' not in t.nodes: continue
  src=t.nodes['Layer overlap'].inputs[1].links[0].from_socket
  node=t.nodes.new('ShaderNodeEmission')
  t.links.new(src,node.inputs[0]);t.links.new(node.outputs[0],t.nodes['Output'].inputs[0])
  active.append(t.name)
 print('EMISSION TARGETS',len(active),flush=True)
 s.cycles.use_denoising=False;s.cycles.max_bounces=0;s.cycles.use_adaptive_sampling=False
 results={}
 for k in ('rearL','locksL','half_l90','belt','waist','coat','knees','boots'):
  shot=shots()[k];s.frame_set(shot['frame'])
  path=folder/(k+'.png')
  shoot(s,s.camera,shot['w'],shot['h'],5,path)
  results[k]=sha(path)
 (folder/'record.json').write_text(json.dumps({'sha256':results,'surfaces':active,'type':'inspection only, dye layer before contact and light'},ensure_ascii=False,indent=2))
if __name__=='__main__':
 s=source()
 local(s);gpu(s);s.render.use_persistent_data=True
 folder=A/'research/baseline'
 dump('original120.json',plate(s,folder/'collar120.png'))
 unlit(s,A/'research/basecolor')

