"""Produce A03 using A02 only, with the same cameras, lights, posture and image pack."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from polish import *
from snapshot import capture_rig,changed_materials
def build():
 assert not MODEL.exists(), 'Do not replace a saved delivery'
 s=source();capture_rig(s,A/'qa/source_rig.json')
 reports,_=repair(s,1.,.96)
 reports.append(motif(s))
 names=sorted([COLLAR,SHAWL,MOTIF]);delta=changed_materials(s)
 print('MATERIALS',delta,flush=True)
 assert names==delta
 edits=dict(source='../assembly02/model/'+BASE.name,source_sha256=SHA02,materials=names,
     attributes=[i['name'] for i in reports],attribute_records=reports,
     dye_amounts=dict(collar=1.0,shawl=.96),motif_correction='research/lower/motif.npz')
 dump('edits.json',edits)
 scenes=sorted(list(bpy.data.scenes),key=lambda b:b.name)
 assert len(scenes)==2 and scenes[0]==s
 for sc in scenes:
  sc.name=sc.name.replace('A02','A03')
  sc['A03 | 版次']='A02 定稿装配 · 领口侧面、左肩染色与衣摆菱纹边界'
  sc['A03 | 原则']='形状、法线、光照、原有 AO 和服装褶皱沿用 A02'
  sc.frame_set(1)
 for o in s.objects:
  if o.type=='CAMERA':o['A03_id']=o['A02_id']
 bpy.context.window.scene=s;s.frame_set(1);bpy.context.view_layer.update()
 assert s.camera['A03_id']=='front'
 assert not list(bpy.data.libraries)
 assert len([im for im in bpy.data.images if im.packed_file])==8
 a=json.loads((PRE/'records/assembly.json').read_text())
 dump('assembly.json',dict(base=edits['source'],source_sha256=SHA02,head_local_to_world=a['head_local_to_world'],
    transform=a['transform'],geometry=a['geometry'],scenes=[sc.name for sc in scenes],treatment='records/edits.json'))
 (R/'shots.json').write_bytes((PRE/'records/shots.json').read_bytes())
 bpy.context.preferences.filepaths.save_version=0
 bpy.ops.wm.save_as_mainfile(filepath=str(MODEL),compress=True,check_existing=True)
 dump('model.json',dict(file=MODEL.name,sha256=sha(MODEL),bytes=MODEL.stat().st_size,source=A.parent.name+'/assembly02',version=bpy.app.version_string))
 print('SAVED',MODEL.name,sha(MODEL),flush=True)
if __name__=='__main__':build()
