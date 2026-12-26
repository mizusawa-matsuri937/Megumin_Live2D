from pathlib import Path
import bpy,sys,numpy as np,hashlib,json,os,time,math
from mathutils import Vector,Matrix
A=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(A/'src'),str(A/'qa')]
W=A/'work'; R=A/'records'
PRE=A.parent/'assembly02'
BASE=PRE/'model/Megumin_School_A02.blend'
MODEL=A/'model/Megumin_School_A03.blend'
SHA02='4249b718d52036bb49fc7deaa69f0f5ab7eb474cf8301048f7f2b5dd1133992f'
def sha(p):
 with open(p,'rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def file(n):return json.loads((R/n).read_text())
def dump(n,d): (R/n).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def source():
 assert sha(BASE)==SHA02
 W.mkdir(exist_ok=True)
 bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False,use_scripts=False)
 assert not list(bpy.data.libraries)
 s=bpy.data.scenes['01  A02 · 红魔校服'];bpy.context.window.scene=s;s.frame_set(1)
 assert len([o for o in s.objects if o.type=='MESH'])==24
 return s
def gpu(s):
 p=bpy.context.preferences.addons['cycles'].preferences
 devices=p.get_devices_for_type('METAL')
 if any(d.type=='METAL' for d in devices):
  p.compute_device_type='METAL'
  for d in devices:d.use=d.type=='METAL'
  s.cycles.device='GPU'
 else: s.cycles.device='CPU'
 print('DEVICE',s.cycles.device,[d.name for d in devices if d.use],flush=True)
def shoot(s,c,w,h,n,path):
 t=time.monotonic();s.camera=c;s.render.resolution_x=w;s.render.resolution_y=h;s.cycles.samples=n;s.render.filepath=str(path)
 path.parent.mkdir(exist_ok=True,parents=True)
 print('START',path.stem,w,h,n,flush=True)
 bpy.ops.render.render(write_still=True,scene=s.name)
 print('DONE',path.name,round(time.monotonic()-t,2),flush=True)
