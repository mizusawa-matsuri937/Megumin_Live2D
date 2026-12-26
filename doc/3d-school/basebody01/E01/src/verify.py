from pathlib import Path
import sys,runpy,gc
sys.path.insert(0,str(Path(__file__).resolve().parent))
from make import *
from geometry_qa import inspect_body
def jsonfile(path):return json.loads((E/path).read_text())
def openmodel():
 meta=jsonfile('records/model.json')
 assert sha(MODEL)==meta['sha256']
 bpy.ops.wm.open_mainfile(filepath=str(MODEL),load_ui=False,use_scripts=False)
 s=bpy.context.scene;s.frame_set(1)
 assert not list(bpy.data.libraries)
 return s
def get(s,key):return next(o for o in s.objects if o.name.startswith(key))
def subset(s,k):
 return {o['E01_part']:o for o in s.objects if o.get('E01_design')==k}
def choose(s,mode):
 head=get(s,'04   D02')
 for k in 'KS':
  a=subset(s,k)['body'].users_collection[0];a.hide_viewport=k!=mode;a.hide_render=k!=mode
  head.data.shape_keys.key_blocks['E01 · '+k+' 双鬓'].value=float(k==mode)
 bpy.context.view_layer.update()
def verify():
 s=openmodel();head=get(s,'04   D02');n=get(s,'A03 | 颈')
 shots=jsonfile('records/shots.json')
 cameras={o['E01']:o for o in s.objects if o.type=='CAMERA'}
 d=dict(sha256=sha(MODEL),version=bpy.app.version_string,links=len(bpy.data.libraries),shots=len(cameras),images=[i.name for i in bpy.data.images if i.packed_file],meshes={o.name:[len(o.data.vertices),len(o.data.polygons)] for o in s.objects if o.type=='MESH'},lights=[o.name for o in s.objects if o.type=='LIGHT'])
 d['visible_geometry']=[o.name for o in s.objects if o.type=='MESH' and not o.hide_render and not all(c.hide_render for c in o.users_collection)]
 assert not any('红魔校服与腿靴' in n for n in d['meshes'])
 assert len(d['lights'])==6 and set(cameras)==set(shots)
 assert all(im.packed_file for im in bpy.data.images if im.source=='FILE')
 d['camera_delta']=max(float(np.max(abs(np.array(cameras[k].matrix_world)-v['m'])))for k,v in shots.items())
 assert d['camera_delta']<1.e-6
 print('cameras',d['shots'],d['camera_delta'],flush=True)
 d['rig']=runpy.run_path(str(E/'research/rig/reopened.py'))['check'](s)
 print('rig',d['rig']['ok'],flush=True)
 ref=jsonfile('records/hand.json')
 for side in 'LR':
  h=get(s,'Hand.'+side);g=get(s,'Glove.'+side)
  assert not g.data.uv_layers and 'ClothTone' in g.data.attributes and any(a.name.startswith('Glove zone')for a in g.data.attributes)
  sig={'uv':hasharr(read(h.data.uv_layers[0].uv,'vector',2))}
  for ob,label in [(h,'H'),(g,'G')]:
   assert np.allclose(ob.matrix_world,Matrix.Identity(4))
   sig[label]=hasharr(read(ob.data.vertices,'co'));sig[label+'F']=hasharr(read(ob.data.loops,'vertex_index',1,'i'))
   if side=='L':
    for pose in ['half','rod']:
     key=ob.data.shape_keys.key_blocks[pose];assert hasharr(read(key.data,'co'))==ref['poses'][pose][label]
  assert all(ref['inputs'][side][k]==v for k,v in sig.items())
  d['hand_'+side]=sig
  d['wrist_'+side]=wrist_check.verify_normals(h,subset(s,'K')['body'],side)
  print(d['wrist_'+side],flush=True);assert d['wrist_'+side]['single_loop']
  dump('qa/reopened.json',d)
 d['pose_coordinates_identical']=True
 d['neck']=neck.verify_socket(n,subset(s,'K')['body'],E/'qa/neck.json')['ok'];print('neck',d['neck'],flush=True)
 for k in 'KS':
  choose(s,k);parts=subset(s,k)
  d[k]=inspect_body(parts['body'],E/('qa/mesh/final_'+k+'.json'))
  d[k]['hair']=hair_check.check(head,{**parts,'neck':n},out=E/('qa/hair_'+k+'.json'),fitted=hair_check.STUDY/('sports_'+k+'.json'))['static_geometry_ok']
  d[k]['same_support']=jsonfile('qa/hair_'+k+'.json')['fit_surfaces_unchanged']
  print('STATIC',k,d[k]['ok'],d[k]['hair'],d[k]['same_support'],flush=True)
  dump('qa/reopened.json',d);gc.collect()
 choose(s,'K')
 d['pass']=d['neck'] and all(d[k]['ok']and d[k]['hair']and all(d[k]['same_support'].values())for k in 'KS')
 dump('qa/reopened.json',d);print('VALIDATION',d['pass'],flush=True)
if __name__=='__main__':verify()
