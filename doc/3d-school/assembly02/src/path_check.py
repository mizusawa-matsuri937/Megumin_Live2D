"""Read-only review of the changed C26B path, separate from the actual build."""
from pathlib import Path
import bpy,sys,json,hashlib
A=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(A/'qa'))
from snapshot import snapshot
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
b=A.parent/'body01/stageC2-6b/model/Megumin_School_C26B.blend'
h=sha(b)
bpy.ops.wm.open_mainfile(filepath=str(b),load_ui=False,use_scripts=False)
s=bpy.data.scenes['01  全身 · Live2D 材质'];bpy.context.window.scene=s
start=s.frame_current;s.frame_set(1)
now=snapshot(s,A/'qa/path_readonly.json')
old=json.loads((A.parent/'assembly01/qa/source_body.json').read_text())
compare={}
for k in ['meshes','objects','images','materials']:
 compare[k]={}
 for n in set(now[k])|set(old[k]):
  u=now[k].get(n,{});v=old[k].get(n,{})
  changed=[x for x in set(u)|set(v) if u.get(x)!=v.get(x)]
  if changed:compare[k][n]=changed
r=dict(path_sha=h,unchanged_during_read=sha(b)==h,approved_sha=sha(A/'recovery/Megumin_School_C26B.blend'),source_frame=start,source_snapshot='assembly01/qa/source_body.json',field_changes=compare,original=old['summary'],observed=now['summary'])
(A/'records/path_audit.json').write_text(json.dumps(r,indent=2,ensure_ascii=False))
print(r)
