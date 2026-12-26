"""All comparisons use arrays read from the newly saved Blender file."""
import os,sys,gc,runpy,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,os.path.dirname(__file__))
from studio import *
from types import SimpleNamespace
import assemble
import reopen_body as integrate
from build import palette
from field import meta
def compare_mesh(o,old,build):
 m=o.data;V=field(m.vertices,'co',3,'f');F=field(m.loop_triangles,'vertices',3)
 assert o.matrix_world.is_identity and len(o.users_collection[0].objects)==1
 assert not m.has_custom_normals and field(m.polygons,'use_smooth',1,'?').all() and not field(m.polygons,'hide',1,'?').any()
 counts=dict(vertices=len(V),triangles=len(F),polygons=len(m.polygons),quads=int((field(m.polygons,'loop_total')==4).sum()),design_quads=len(next(q for q in bpy.data.meshes if q.name.startswith('K · 6544')).polygons))
 hashes={'xyz':sig(V),'triangles':sig(F)}
 assert hashes==build['hashes'] and sig(F)==old['hashes']['triangles'] and counts==old['counts']
 out=dict(hashes=hashes,counts=counts,keys={},corner_indices=sig(field(m.loops,'vertex_index')),
  uv={u.name:sig(field(u.uv,'vector',2,'f'))for u in m.uv_layers},
  fields={k:sig(field(m.attributes[k].data,'value'))for k in old['fields']},
  nail_channels={k:sig(field(m.attributes[k].data,'vector',3,'f'))for k in old['nail_channels']},
  finger=sig(field(m.attributes['Fingertip detail'].data,'value',1,'f')))
 assert all(out[k]==old[k]for k in ('uv','fields','nail_channels','corner_indices','finger'))
 assert m.uv_layers['UVMap'].active_render and m.uv_layers.active.name=='E02 Atlas'
 assert palette(m.materials[0])==palette(m.materials[1])==read(B/'E02/records/palette.json')
 group=m.materials[0].node_tree.nodes['F01 · 趾甲']
 colors=sorted([z for z in group.node_tree.nodes if z.type=='MIX_RGB'],key=lambda z:z.location.x)
 out['nail_colors']=[list(el.inputs[2].default_value) for el in colors]
 assert out['nail_colors']==old['nail_colors'] and len(group.outputs[0].links)==2
 p=np.load(P/'records/neck-delta.npz')
 ids,prev,v=p['ids'],p['old'],p['new']
 assert len(np.unique(ids))==len(ids)==build['moved_points']
 assert np.array_equal(v,V[ids])and np.array_equal(v[:,2],prev[:,2])
 assert v[:,2].max()<.95 and v[:,2].min()>.924
 restored=V.copy();restored[ids]=prev
 assert sig(restored)==old['hashes']['xyz']
 del restored
 assert set(m.shape_keys.key_blocks.keys())=={'Basis','half','rod'}
 for k in m.shape_keys.key_blocks:
  a=field(k.data,'co',3,'f');test=old['keys'][k.name];actual=sig(a)
  assert actual==build['key_hashes'][k.name] and k.relative_key.name=='Basis' and test['value']==k.value
  assert np.array_equal(a[ids],v)
  assert int((a!=V).any(1).sum())==test['changed_vs_basis']
  a[ids]=prev;assert sig(a)==test['full_hash']
  out['keys'][k.name]=dict(full_hash=actual,value=k.value,relative='Basis',outside_neck_unchanged=True,restored_integrated=sig(a),changed_vs_basis=test['changed_vs_basis'])
  del a
 normals=field(m.vertices,'normal',3,'f');l=np.linalg.norm(normals,axis=1)
 assert l.min()>.9999 and l.max()<1.0001
 out['normal_range']=[float(l.min()),float(l.max())]
 out['feet']={}
 for k in 'LR':
  with np.load(I/f'work/reopen{k}.npz')as q:
   vi=q['ids'];assert np.array_equal(q['v'],V[vi]) and np.array_equal(q['vn'],normals[vi])
   out['feet'][k]=dict(points=len(vi),xyz=sig(V[vi]),normals=sig(normals[vi]),unchanged=True)
 data=np.load(P/'work/neck.npz');final=V[data['ids']]
 assert np.array_equal(final,np.load(P/('work/'+build['selected']+'.npz'))['v'])
 assert np.array_equal(F[data['faces']],data['ids'][data['f']])
 np.savez_compressed(P/'work/readback.npz',v=final,f=data['f'],ids=data['ids'],faces=data['faces'],vn=normals[data['ids']])
 out['neck']=dict(xyz=sig(final),local_points=len(final),edited=len(ids),source=build['selected'],unchanged_elsewhere=True)
 np.savez(P/'work/body.npz',V=V,F=F)
 return out
def main():
 s,key,b=load(P)
 assert s['E02_input']==BASE and s['E02_joints']==sha(P/'records/joints.json')
 old=read(I/'qa/reopened.json');build=read(P/'records/build.json')
 assert BASE==old['sha256']==build['input']
 assert not bpy.data.libraries and all(i.packed_file for i in bpy.data.images if i.source=='FILE')
 proof=compare_mesh(b,old,build)
 proof.update(sha256=key,input=BASE,blender=bpy.app.version_string,pass_all=False,views=body.validate_layers(s),
     rig=body.check_rig(s,True),packed=[o.name for o in bpy.data.images if o.packed_file],linked_libraries=0)
 assert proof['views']==old['views'] and sorted(proof['packed'])==sorted(old['packed'])
 assert proof['rig']['ok'] and read(P/'records/joints.json')['joints']==read(I/'records/joints.json')['joints']
 assert read(P/'records/joints.json')['proxies']==read(I/'records/joints.json')['proxies']
 assert read(P/'records/joints.json')['calibration']['surface_sha256']==proof['hashes']['xyz']
 base=read(R/'records/build.json')['unchanged_parts']
 parts=assemble.parts(s);assert set(parts)==set(base)
 hidden={a['object'] for a in read(I/'records/build.json')['proxy_edits'].values()}
 for name,d in parts.items():
  assert {k for k in d if d[k]!=base[name][k]}==({'xyz'}if name in hidden else set()),name
 proof['unchanged_parts']=len(parts)-len(hidden)
 shots=read(B/'E02/records/shots.json');cams={o['E02']:o for o in s.objects if o.type=='CAMERA'}
 assert cams.keys()==shots.keys()
 proof['lights']=[o.name for o in s.objects if o.type=='LIGHT'];assert sorted(proof['lights'])==sorted(old['lights'])
 proof['max_camera_error']=float(max(np.abs(np.asarray(c.matrix_world)-shots[k]['m']).max()for k,c in cams.items()))
 assert proof['max_camera_error']<1e-6
 for i in (0,1):
  bpy.context.window.view_layer=s.view_layers[i]
  bpy.context.view_layer.update()
  ev=b.evaluated_get(bpy.context.evaluated_depsgraph_get())
  assert sig(field(ev.data.vertices,'co',3,'f'))==proof['hashes']['xyz']
 proof['both_views_identical_surface']=True
 print('SHARED BODY OK',proof['counts'],flush=True)
 save(P/'qa/reopened.json',proof)
 integrate.P=P;integrate.MODEL=P/'model'/read(P/'records/model.json')['file']
 shoes=integrate.foot_check(b);assert shoes['passed']
 save(P/'qa/footwear.json',shoes)
 proof.update(footwear=True,pass_all=True);save(P/'qa/reopened.json',proof)
 print('READBACK OK',key,flush=True)
if __name__=='__main__':main()
