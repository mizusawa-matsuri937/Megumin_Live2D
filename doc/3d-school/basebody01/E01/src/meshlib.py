from pathlib import Path
import bpy,bmesh,numpy as np,sys,json
from mathutils import Matrix,Vector
E=Path(__file__).resolve().parents[1];A=E.parents[1]/'assembly03'
sys.path.insert(0,str(E/'src'))
import form,hair_check
def dump(p,d): (E/p).write_text(json.dumps(d,ensure_ascii=False,indent=2,default=lambda x:x.tolist())+'\n')
def create(name,v,f,col,sub=0,recalc=True):
 mesh=bpy.data.meshes.new(name)
 mesh.from_pydata(v,[],f);mesh.update()
 if recalc:
  bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:])
  if bm.calc_volume(signed=True)<0:bmesh.ops.reverse_faces(bm,faces=bm.faces[:])
  bm.to_mesh(mesh);bm.free();mesh.update()
 mesh.polygons.foreach_set('use_smooth',np.ones(len(mesh.polygons),bool))
 ob=bpy.data.objects.new(name,mesh);col.objects.link(ob)
 if sub:
  m=ob.modifiers.new('E01 · Catmull-Clark','SUBSURF');m.levels=sub;m.render_levels=sub
 return ob
def cage(col,mode):
 v,f,r,t,seams=form.make(mode);b=create('E01.'+mode+' | Body · 四边面控制体',v,f,col,2)
 a=b.data.attributes.new('E01 Region','INT','FACE');a.data.foreach_set('value',r.astype('i'))
 return b,v,f,r,t
def savebody(b,out):
 bpy.context.view_layer.update();return hair_check.export_surfaces({'body':b},out=out)
if __name__=='__main__':
 bpy.ops.wm.read_factory_settings(use_empty=True)
 b,*_=cage(bpy.context.scene.collection,'K')
 print(savebody(b,E/'work/control.npz'),flush=True)
 from geometry_qa import inspect_body
 print(inspect_body(b,E/'qa/mesh/prototype.json'),flush=True)
