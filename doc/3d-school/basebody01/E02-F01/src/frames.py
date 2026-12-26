"""Shared production shot ledger. Each image is a direct Cycles write_still output."""
from pathlib import Path
import sys,bpy,json,hashlib,time,os
import numpy as np
from mathutils import Vector
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parents[1]
E=P.parent/'E02'
W=P/'work'
sys.path[:0]=[str(P/'src'),str(E/'src'),str(P/'team/07-lighting')]
from field import field, sha, sig
from build import find
from render import gpu, state
def read(p):return json.loads(p.read_text())
def save(p,r):
 p.parent.mkdir(exist_ok=True,parents=True)
 p.write_text(json.dumps(r,indent=1,ensure_ascii=False,allow_nan=False)+'\n')
def load(old=False):
 d=E if old else P
 info=read(d/'records/model.json');path=d/'model'/info['file']
 assert sha(path)==info['sha256']
 bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
 s=bpy.context.scene
 s.frame_set(1);assert not bpy.data.libraries
 print('READ',path.name,info['sha256'],flush=True)
 return s,info['sha256']
def cam(s,name,pt,eye,size,w,h):
 c=bpy.data.cameras.new('F01 / '+name)
 o=bpy.data.objects.new(c.name,c);s.collection.objects.link(o)
 c.type='ORTHO';c.ortho_scale=size;c.clip_start=.002;c.clip_end=20;c.display_size=.02
 o.location=Vector(pt)+Vector(eye).normalized()*1.48
 o.rotation_euler=(-Vector(eye)).to_track_quat('-Z','Y').to_euler()
 o['w']=w;o['h']=h;o['F01']=name
 return o
def still(s,cam,name,folder,source,wh,samples,mode='main',draft=False):
 path=(W/'tests' if draft else P/'review')/folder/(name+'.png')
 path.parent.mkdir(exist_ok=True,parents=True)
 s.camera=cam
 s.render.resolution_x,s.render.resolution_y=wh
 s.render.resolution_percentage=100
 s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.image_settings.color_depth='8'
 s.render.filepath=str(path);s.cycles.samples=samples
 s.render.use_compositing=False;s.render.use_sequencer=False
 s.cycles.use_denoising=True
 assert s.render.engine=='CYCLES' and s.cycles.device=='GPU'
 t=time.monotonic();bpy.ops.render.render(write_still=True,scene=s.name)
 assert path.stat().st_size>5000 and s.camera==cam
 assert cam.parent is None and np.linalg.norm(np.array(cam.matrix_basis)[:3,3])>.40
 row=dict(path=str(path.relative_to(P)),source_sha256=source,sha256=sha(path),mode=mode,engine=s.render.engine,device=s.cycles.device,
  seconds=round(time.monotonic()-t,3),w=wh[0],h=wh[1],samples=samples,adaptive_min=s.cycles.adaptive_min_samples,threshold=s.cycles.adaptive_threshold,
  camera=cam.name,scale=cam.data.ortho_scale,matrix=np.array(cam.matrix_basis).tolist())
 with (P/'records'/('studies.jsonl' if draft else 'frames.jsonl')).open('a')as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
 print('SHOT',folder,name,row['seconds'],flush=True)
def whole(old,white,only=()):
 s,origin=load(old);gpu(s)
 for marker in list(s.timeline_markers):s.timeline_markers.remove(marker)
 cams={o['E02']:o for o in s.objects if o.type=='CAMERA'}
 folder='e02' if old else ('clay' if white else 'color')
 s.view_layers[0].material_override=bpy.data.materials['C26  |  中性白模'] if white else None
 s.render.use_persistent_data=True
 s.cycles.max_bounces=4;s.cycles.diffuse_bounces=2;s.cycles.adaptive_threshold=.011;s.cycles.adaptive_min_samples=8
 for k,eye in zip(['front','l45','l90'],[(1,0,.16),(1,1,.33),(.025,1,.07)]):
  cams['leg'+k]=cam(s,'lower '+k,(.042,0,.118),eye,.302,1600,1600)
 for clothing in [False,True]:
  state(s,'main' if clothing else 'flat')
  assert len([o for o in s.objects if o.get('E01_design')=='K' and not o.hide_render])==2
  for legs in [True,False]:
   for k in ('front l45 l90' if legs else 'front l45 l90 back r90 r45').split():
    name=(('boots_' if clothing else 'legs_') if legs else ('shoe_' if clothing else 'bare_'))+k
    if only and name not in only:continue
    c=cams[('leg' if legs else '')+k]
    still(s,c,name,folder,origin,(1600,1600)if legs else (1440,2560),(20 if white else 24)+(8 if legs else 0),'shoe' if clothing else 'bare')
 s.render.use_persistent_data=False
if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:]
 assert args[0] in ('e02','clay','color')
 whole(args[0]=='e02',args[0]=='clay',args[1:])
