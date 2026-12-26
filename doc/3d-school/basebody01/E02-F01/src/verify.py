"""Run in a factory process after assembly has exited. Read actual, never cached, body data."""
import sys,os
sys.dont_write_bytecode=True
sys.path.insert(0,os.path.dirname(__file__))
from assemble import *
from types import SimpleNamespace
def verify():
 s,origin=load()
 b=find(s,'E02 | K');m=b.data;d=read(P/'records/build.json')
 assert np.array_equal(np.array(b.matrix_world),np.eye(4))
 r=dict(pass_all=False,blender=bpy.app.version_string,sha256=origin,linked_libraries=len(bpy.data.libraries))
 def dump():save(P/'qa/reopened.json',r)
 dump()
 assert len(b.users_collection[0].objects)==1
 assert all(i.packed_file for i in bpy.data.images if i.source=='FILE')
 r['packed']=[i.name for i in bpy.data.images if i.packed_file]
 assert sorted(r['packed'])==sorted(ST['packed'])
 r['visible']=[o.name for o in s.objects if o.type=='MESH' and not o.hide_render and any(not c.hide_render for c in o.users_collection)]
 assert sorted(r['visible'])==sorted(ST['visible'])
 a=parts(s)
 assert a==d['unchanged_parts'],[(k,{n for n,v in j.items()if d['unchanged_parts'].get(k,{}).get(n)!=v})for k,j in a.items() if d['unchanged_parts'].get(k,{})!=j][:4]
 r['unchanged_parts']=len(a)
 r['lights']=[o.name for o in s.objects if o.type=='LIGHT'];assert sorted(r['lights'])==sorted(ST['lights'])
 cams={o['E02']:o for o in s.objects if o.type=='CAMERA'}
 shots=read(E/'records/shots.json');assert cams.keys()==shots.keys()
 r['max_camera_error']=max(float(np.abs(np.asarray(o.matrix_world)-shots[k]['m']).max())for k,o in cams.items())
 assert r['max_camera_error']<1e-6
 r['counts']=dict(vertices=len(m.vertices),polygons=len(m.polygons),triangles=len(m.loop_triangles),
  quads=int((field(m.polygons,'loop_total')==4).sum()),design_quads=len(next(k for k in bpy.data.meshes if k.name.startswith('K · 6544')).polygons))
 assert r['counts']==ST['counts']
 L=field(m.loops,'vertex_index');assert sig(L)==BASE['loophash']
 r['corner_indices']=sig(L)
 r['uv']={u.name:sig(field(u.uv,'vector',2,'f')) for u in m.uv_layers}
 assert BASE['uv']==r['uv'] and m.uv_layers['UVMap'].active_render and m.uv_layers.active.name=='E02 Atlas'
 r['fields']={k:sig(field(m.attributes[k].data,'value')) for k in BASE['fields']}
 assert r['fields']=={**BASE['fields'],**d['gear']['fields']}
 assert sig(field(m.attributes['Fingertip detail'].data,'value',1,'f'))==meta['sha256']['tint']
 assert palette(m.materials[0])==palette(m.materials[1])==read(E/'records/palette.json')
 assert len(m.materials[0].node_tree.nodes['F01 · 趾甲'].outputs[0].links)==2
 r['palette_unchanged']=True
 V=field(m.vertices,'co',3,'f');F=field(m.loop_triangles,'vertices',3)
 N=field(m.vertices,'normal',3,'f');mag=np.linalg.norm(N,axis=1)
 r['normals']=dict(custom=m.has_custom_normals,min=float(mag.min()),max=float(mag.max()),
  smooth_faces=int(field(m.polygons,'use_smooth',1,'?').sum()),hidden_faces=int(field(m.polygons,'hide',1,'?').sum()))
 assert mag.min()>.9999 and mag.max()<1.0001 and r['normals']['smooth_faces']==len(m.polygons) and not r['normals']['hidden_faces']
 r['hashes']={'xyz':sig(V),'triangles':sig(F)}
 assert sig(V)==d['pose_hashes']['surface']
 r['original_triangle_order']=sig(F)==BASE['triangulation']
 assert set(m.shape_keys.key_blocks.keys())=={'Basis','half','rod'}
 r['keys']={};trimmed={'L':{},'R':{}}
 for key in m.shape_keys.key_blocks:
  A=field(key.data,'co',3,'f')
  original=read(P/'qa/poses_before.json')[key.name]
  assert sig(A)==d['pose_hashes'][key.name] and key.value==original['value']
  assert key.relative_key.name==original['relative']=='Basis' and original['hash']==reference_pose(key.name)
  r['keys'][key.name]=dict(full_hash=sig(A),changed_vs_basis=int((A!=V).any(1).sum()),value=key.value)
  for side,old,new,ids in patches():
   assert np.array_equal(A[ids],new['v'])
   trimmed[side][key.name]=A[ids];A[ids]=old['v']
  assert sig(A)==reference_pose(key.name)
  r['keys'][key.name].update(all_other_points_equal_E02=True,restored_hash=sig(A))
  del A
 vectors={}
 for attr,c in [('F01 Nail','nail'),('F01 parameter','uvw')]:
  B=field(m.attributes[attr].data,'vector',3,'f');assert sig(B)==d['attrs'][attr]
  vectors[attr]=sig(B)
  for side,old,new,ids in patches():
   assert np.array_equal(B[ids],new[c]);trimmed[side][c]=B[ids];B[ids]=0
  assert not np.any(B);del B
 r['nail_channels']=vectors
 for side,old,new,ids in patches():
  g=old['faces'];lut=np.full(len(m.vertices),-1,'i');lut[ids]=np.arange(len(ids))
  q=lut[L[:95488*4].reshape(-1,4)[g[::2]//2]]
  f=lut[F[g]];assert f.min()>=0 and np.array_equal(q,old['q'])
  assert np.array_equal(V[ids],new['v'])
  np.savez_compressed(W/('reopen'+side+'.npz'),v=V[ids],vn=N[ids],q=q,f=f,ids=ids,faces=g,parent=old['parent'],**trimmed[side])
 np.savez(W/'reopen.npz',V=V,F=F)
 del V,F,L,N,mag
 ref=SimpleNamespace(name='E01.K | Design data only',type='MESH',get=lambda *args:None,data=next(k for k in bpy.data.meshes if k.name.startswith('K · 6544')))
 r['rig']=runpy.run_path(str(E.parent/'E01/research/rig/reopened.py'))['check'](SimpleNamespace(objects=[*s.objects,ref]))
 assert r['rig']['ok']
 dump();gc.collect()
 print('REOPEN BODY',r['counts'],r['normals'],flush=True)
 footwear=runpy.run_path(str(FW))['verify'](b)
 assert footwear['passed'] and footwear['switches']['restored']
 r.update(footwear=True,pass_all=True);dump()
 print('REOPEN COMPLETE',origin,flush=True)
if __name__=='__main__':verify()
