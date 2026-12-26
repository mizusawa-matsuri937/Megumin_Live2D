"""Change the central skirt's dye assignments and corner weights in a new Blender project."""
from pathlib import Path
import bpy,numpy as np,os,sys,hashlib,json
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1]
B=D.parent/'stageC2-5b'
W=Path(os.environ['C25C_TMP'])
sys.path.insert(0,str(B/'src'))
sys.path.insert(0,str(D/"src"))
import compare
def sha(p):
 with p.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def get(seq,field,dtype):
 a=np.empty(len(seq),dtype)
 seq.foreach_get(field,a)
 return a
def main():
 args=sys.argv[sys.argv.index('--')+1:]
 s=bpy.context.scene
 assert sha(Path(bpy.data.filepath))==json.loads((B/'records/reopened.json').read_text())['sha256']
 o=next(x for x in s.objects if x.name.startswith('C25B  |  红魔校服'));m=o.data
 assert len(m.polygons)==5199434
 assert m.materials[0]['c25b_kind']=='skirt' and m.materials[1]['c25b_kind']=='skirt_inner'
 assert m.materials[23].name.endswith('skirt / skirt_inner')
 shader=m.materials[23].node_tree
 curve=next(n for n in shader.nodes if n.type=='MAP_RANGE')
 assert abs(curve.inputs['From Min'].default_value-.31)<1.e-6 and abs(curve.inputs['From Max'].default_value-.69)<1.e-6
 base=get(m.polygons,'material_index','i')
 old=get(m.attributes['Dye blend'].data,'value','f').reshape(-1,3)
 zone=get(m.attributes['Uniform region'].data,'value','i')
 for k in args:
  target=D/'records/change.npz' if k=='save' else W/(k+'.npz')
  a=np.load(target);ids=a['ids']
  assert np.array_equal(a['prior'],base[ids]) and np.array_equal(a['old_w'],old[ids]) and (zone[ids]==1).all()
  for seq,field,arr,q in [(m.polygons,'material_index',base,'mat'),(m.attributes['Dye blend'].data,'value',old,'mix'),(m.attributes['Uniform region'].data,'value',zone,'zone')]:
   v=arr.copy();v[ids]=a[q];seq.foreach_set(field,v.ravel());del v
  m.update();bpy.context.view_layer.update()
  if k!='save':
   s.view_layers[0].material_override=None
   compare.shoot(s,W/k,['waist','trim'],samples=9,small=True)
  else:
   publish(s,o,a)
def publish(s,o,a):
 from publish import save
 save(s)
if __name__=='__main__':main()
