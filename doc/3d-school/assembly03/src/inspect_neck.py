"""Diagnostic only: a disposable material override on the two long locks, no changes saved in the model."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
def hide_locks(s,head):
 # An identical connected region from original D02 is excluded in diagnostic views only.
 me=head.data;ids=np.load(PRE/'research/locks/mask.npz')['fi']
 assert len(me.polygons)==4823456 and len(me.materials)==1
 material=bpy.data.materials.new('Inspection only | Long locks transparent')
 tree=material.node_tree
 if tree is None:material.use_nodes=True;tree=material.node_tree
 tree.nodes.clear();tr=tree.nodes.new('ShaderNodeBsdfTransparent');out=tree.nodes.new('ShaderNodeOutputMaterial')
 tree.links.new(tr.outputs[0],out.inputs[0]);me.materials.append(material)
 m=np.zeros(len(me.polygons),np.int32);m[ids]=1
 me.polygons.foreach_set('material_index',m);me.update();s.cycles.transparent_max_bounces=64
 bpy.context.view_layer.update()
 print('INSPECTION MASK',len(ids),flush=True)
def diagnostic():
 with MODEL.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
 assert h==file('reopened.json')['sha256']
 bpy.ops.wm.open_mainfile(filepath=str(MODEL),load_ui=False,use_scripts=False)
 s=bpy.data.scenes[file('assembly.json')['scenes'][0]];bpy.context.window.scene=s;gpu(s);s.render.use_persistent_data=True
 head=next(o for o in s.objects if o.type=='MESH' and len(o.data.vertices)==2477769)
 hide_locks(s,head)
 results={}
 for x in file('shots.json'):
  if x['id'] not in ['jawL','jawR']:continue
  s.frame_set(x['frame'])
  path=A/'art'/('clear'+x['id'][-1]+'.png')
  assert s.camera['A03_id']==x['id']
  shoot(s,s.camera,x['w'],x['h'],24,path)
  results[path.name]={'camera':s.camera.name,'frame':s.frame_current,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
 dump('clear.json',dict(model_sha256=h,mask='../assembly02/research/locks/mask.npz',description='Visibility diagnostic only. Both long locks transparent in memory, fixed camera, full neck and jaw unmodified.',images=results))
if __name__=='__main__':diagnostic()
