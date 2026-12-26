"""Read back the final .blend and verify topology, UVs, display gates and contacts."""
import bpy,os,sys,gc,runpy
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from field import *
from build import find,palette
def openmodel():
 info=readj('records/model.json');p=E/'model'/info['file']
 assert sha(p)==info['sha256']
 bpy.ops.wm.open_mainfile(filepath=str(p),load_ui=False,use_scripts=False)
 s=bpy.context.scene;s.frame_set(1)
 assert not list(bpy.data.libraries)
 return s
def sourcecheck():
 a=E.parent.parent/'assembly03/model/Megumin_School_A03.blend';b=O/'model/Megumin_BaseBody_E01.blend';c=E.parent/'A03-baseline.json'
 report={}
 for file,ref in [(a,'847f9dca1d778e996bd9830e0846cf29b3a6fc3172f58bc143e1e6dca854c439'),(b,'439d6586ed64239334195e0c232a51d75ea0ac28bb72154ccde76fc60e227a82'),(c,'0198a7a053a3f1f1ee66e9f15d56a27f5d3474ed17cd2634ee139a1130ea15e6')]:
  report[file.name]=dict(sha256=sha(file),size=file.stat().st_size)
  assert report[file.name]['sha256']==ref,report
 return report
def gates(ob):
 mod=ob.modifiers[0];v=mod.properties.inputs[ob['mask_socket']]
 assert v['value']==0 and not mod.show_viewport and not mod.show_render
 mask=field(ob.data.attributes['E02 Cover'].data,'value');guard=field(ob.data.attributes['E02 Guard'].data,'value')
 assert not (mask&guard).any()
 out={}
 mod.show_viewport=True
 for bits in [0,1,3,63,255,0]:
  v['value']=bits;ob.update_tag();bpy.context.view_layer.update()
  ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
  hidden=int(((mask&bits)!=0).sum());assert nf-hidden==len(ev.polygons) and not list(mod.node_warnings)
  assert not (field(ev.attributes['E02 Cover'].data,'value')&bits).any()
  if not bits:assert sig(field(ev.loop_triangles,'vertices',3))==meta['sha256']['F']
  out[str(bits)]={'polygons':len(ev.polygons),'hidden':hidden};print('COVER',bits,hidden,flush=True)
 mod.show_viewport=False;bpy.context.view_layer.update()
 return out
def verify():
 s=openmodel();ob=find(s,'E02 | K');head=find(s,'04   D02');m=ob.data
 print('OPEN',s.name,len(m.polygons),flush=True)
 data=readj('records/build.json');shots=readj('records/shots.json');rep=dict(sha256=readj('records/model.json')['sha256'],blender=bpy.app.version_string,pass_all=False,linked_libraries=len(bpy.data.libraries))
 def dump():writej('qa/reopened.json',rep)
 cams={o['E02']:o for o in s.objects if o.type=='CAMERA'}
 assert set(cams)==set(shots)
 rep.update(cameras=len(cams),max_camera_error=max(float(np.max(abs(np.array(cams[k].matrix_world)-x['m'])))for k,x in shots.items()),lights=[o.name for o in s.objects if o.type=='LIGHT'],packed=[i.name for i in bpy.data.images if i.packed_file],visible=[o.name for o in s.objects if o.type=='MESH' and not o.hide_render and any(not c.hide_render for c in o.users_collection)])
 assert len(rep['lights'])==6 and rep['max_camera_error']<1e-6 and all(i.packed_file for i in bpy.data.images if i.source=='FILE')
 assert not any(o.name.startswith(('Hand.','A03 | 颈','E01.K | Body','E01.S','E01 | Cage'))for o in s.objects)
 assert len(ob.users_collection[0].objects)==1 and not any(x.hide_render for x in [head,ob])
 assert np.array_equal(ob.matrix_world,np.eye(4))
 rep['counts']={'vertices':len(m.vertices),'polygons':len(m.polygons),'triangles':len(m.loop_triangles),'quads':int((field(m.polygons,'loop_total')==4).sum()),'design_quads':len(next(k for k in bpy.data.meshes if k.name.startswith('K · 6544')).polygons)}
 assert rep['counts']['quads']==nq and len(m.polygons)==nf
 V=field(m.vertices,'co',3,'f');F=field(m.loop_triangles,'vertices',3);audit=readj('qa/surface/report.json')
 rep['hashes']={'xyz':sig(V),'triangles':sig(F),'corner_indices':sig(field(m.loops,'vertex_index'))}
 assert audit['ok'] and sig(V)==audit['vertex_sha256']==meta['sha256']['V'] and sig(F)==audit['face_sha256']==meta['sha256']['F']
 assert rep['hashes']['corner_indices']==data['loophash']
 norms=field(m.vertices,'normal',3,'f');mag=np.linalg.norm(norms,axis=1)
 rep['normals']=dict(custom=m.has_custom_normals,min=float(mag.min()),max=float(mag.max()),smooth_faces=int(field(m.polygons,'use_smooth',1,'?').sum()),hidden_faces=int(field(m.polygons,'hide',1,'?').sum()))
 assert mag.min()>.9999 and mag.max()<1.0001 and rep['normals']['hidden_faces']==0 and rep['normals']['smooth_faces']==nf
 rep['fields']={k:sig(field(m.attributes[k].data,'value')) for k in data['fields']}
 assert rep['fields']==data['fields']
 assert sig(field(m.attributes['Fingertip detail'].data,'value',1,'f'))==meta['sha256']['tint']
 rep['UV']={u.name:sig(field(u.uv,'vector',2,'f')) for u in m.uv_layers}
 assert rep['UV']==data['uv'] and m.uv_layers['UVMap'].active_render and m.uv_layers.active.name=='E02 Atlas'
 assert palette(m.materials[0])==palette(m.materials[1])==readj('records/palette.json')
 rep['poses']={k:sig(field(m.shape_keys.key_blocks[k].data,'co',3,'f'))for k in data['poses']}
 assert all(v==data['poses'][k]['hash']for k,v in rep['poses'].items())
 from types import SimpleNamespace
 # The editable K source is a datablock only. Include it by reference in the legacy cage audit.
 ref=SimpleNamespace(name='E01.K | Design data only',type='MESH',get=lambda *args:None,data=next(k for k in bpy.data.meshes if k.name.startswith('K · 6544')))
 rep['rig']=runpy.run_path(str(O/'research/rig/reopened.py'))['check'](SimpleNamespace(objects=[*s.objects,ref]))
 assert rep['rig']['ok'];dump();print('GEOMETRY OK',rep['counts'],flush=True)
 rep['round_trip']=gates(ob);dump()
 sys.path.insert(0,str(O/'src'))
 import hair_check as hc
 parts={o['E01_part']:o for o in s.objects if o.get('E01_design')=='K'}
 assert set(parts)=={'shirt','shorts'}
 # Compact only faces whose bounding boxes may contact the head and locks.
 graph=bpy.context.evaluated_depsgraph_get()
 zmin=float(hc._mesh(head.evaluated_get(graph))[0][:,2].min())
 hi=V[:,2]>zmin-.04;sel=hi[F].any(axis=1)
 vv,ff=hc._compact(V,F[sel]);rep['head_window']=dict(plane_z=zmin-.04,head_min_z=zmin,triangles=len(ff))
 tmp=bpy.data.meshes.new('QA · above plane');tmp.from_pydata(vv.tolist(),[],ff.tolist());tmp.update()
 top=bpy.data.objects.new('QA · E02 upper bound',tmp);s.collection.objects.link(top);bpy.context.view_layer.update()
 hair=hc.check(head,dict(body=top,**parts),out=E/'qa/hair.json',fitted=O/'research/hair/sports_K.json')
 bpy.data.objects.remove(top,do_unlink=True);bpy.data.meshes.remove(tmp);gc.collect()
 rep['hair']=dict(ok=hair['static_geometry_ok'],seam=hair['skin_seam'],ear_failed_slices=hair['ear']['failed_slices'],original_kit_equal={k:hair['fit_surfaces_unchanged'][k]for k in parts})
 dump();assert rep['hair']['ok'] and all(rep['hair']['original_kit_equal'].values())
 Mesh=hc._geom().Mesh
 graph=bpy.context.evaluated_depsgraph_get()
 def collide(verts,faces,clothing):
  a=Mesh(verts,faces);result={}
  for item in clothing:
   v,f,x=hc._mesh(item.evaluated_get(graph))
   result[item.name]=a.check(Mesh(v,f))
  return result
 # Every garment against the entire combined body's true triangles.
 garment=list(parts.values())+[o for o in s.objects if o.get('E01_layer') in ['shoes','socks']]+[find(s,k) for k in ['Glove.L','Glove.R','E01 | Cuff']]
 rep['contacts']=collide(V,F,garment)
 print('CLOTH',[(k,r['contacts'])for k,r in rep['contacts'].items()],flush=True);dump()
 assert len(garment)==21 and not any(x['contacts']for x in rep['contacts'].values())
 rep['sources']=sourcecheck();rep['pass_all']=True;dump();print('REOPENED OK',flush=True)
if __name__=='__main__':verify()
