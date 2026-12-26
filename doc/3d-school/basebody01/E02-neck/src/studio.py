"""Reference-camera Cycles retakes. Draw each still from the actual full static body."""
import sys,os,json
from pathlib import Path
import numpy as np,bpy
from mathutils import Vector
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parents[1];B=P.parent;I=B/'E02-integrated';R=B/'E02-F01/continuation'
sys.path.insert(0,str(I/'src'))
import body,frames
from frames import field,read,save,sha,sig,find
BASE='27c57d74321fcfece7f550393c7dfb2293350cf309fa2debfc568d300dcfeff4'
def load(root):
 s,source,b=body.open_body(root)
 if root==I:assert source==BASE
 assert body.validate_layers(s)==read(I/'records/build.json')['views']
 return s,source,b
def use_candidate(ob,name):
 n=np.load(P/'work/neck.npz');old=n['v'];ids=n['ids']
 if name=='base':v=old
 else:v=np.load(P/f'work/{name}.npz')['v'].astype('f')
 d=ob.data
 assert v.shape==old.shape and np.array_equal(v[:,2],old[:,2])
 changed=np.any(old!=v,axis=1)
 if name!='base':assert old[changed,2].min()>.922 and old[changed,2].max()<.9575
 hashes={}
 for tag,seq in [('surface',d.vertices)]+[(k.name,k.data) for k in d.shape_keys.key_blocks]:
  a=field(seq,'co',3,'f')
  a[ids]=v
  seq.foreach_set('co',a.ravel());hashes[tag]=sig(a)
  del a
 assert hashes['surface']==hashes['Basis']
 d.update();ob.update_tag();bpy.context.view_layer.update()
 return hashes
def shot(s,cams,k):
 # Exact camera rotation. Preserve the same orthographic pitch, no pixel warping.
 ref=cams[k]
 base=read(P/'qa/crop.json')
 factor=ref.data.ortho_scale/2560
 centerX=base['x']+base['w']/2 if k=='r120' else 720
 centerY=base['y']+base['h']/2
 m=ref.matrix_world.copy()
 if k!='r120':
  local=m.inverted_safe()@Vector((.042,0,.937))
  centerX=720+local.x/factor
 m.translation+=m.to_3x3()@Vector(((centerX-720)*factor,(1280-centerY)*factor,0.))
 c=ref.copy();c.data=ref.data.copy();c.name='E02 N01 / '+k
 c.data.ortho_scale=base['h']*factor;c.matrix_world=m
 s.collection.objects.link(c)
 return c
def stage(s):
 frames.P=P;frames.W=P/'work'
 frames.gpu(s)
 for mr in list(s.timeline_markers):s.timeline_markers.remove(mr)
 s.render.use_single_layer=False;s.render.use_persistent_data=True
 s.cycles.max_bounces=4;s.cycles.diffuse_bounces=2;s.cycles.adaptive_threshold=.011;s.cycles.adaptive_min_samples=8
 cams={o['E02']:o for o in s.objects if o.type=='CAMERA'}
 return cams
def show(s,shoes=False,white=False):
 l=s.view_layers[int(shoes)];bpy.context.window.view_layer=l
 for q in s.view_layers:
  q.use=q==l;q.material_override=bpy.data.materials['C26  |  中性白模'] if white else None
 l.update()
 assert len([o for o in l.objects if o.get('E01_design')=='K' and not o.hide_render])==2
 assert len([o for o in l.objects if o.get('E01_layer')in('shoes','socks')])==int(shoes)*16
 return l.name
def trials(names):
 s,source,b=load(I);refs=stage(s)
 cams={k:shot(s,refs,k)for k in ('r120','r135','r90')}
 show(s)
 for name in names:
  hashes=use_candidate(b,name)
  print('CANDIDATE',name,hashes['surface'],flush=True)
  for k in cams:
   frames.still(s,cams[k],k,name,source,(664,748),18,'neck study '+hashes['surface'],True)
 s.render.use_persistent_data=False
if __name__=='__main__':trials(sys.argv[sys.argv.index('--')+1:])
