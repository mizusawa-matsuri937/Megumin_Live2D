"""Complete E02 readback. No writes to the source releases or open Blender file."""
import sys,os
sys.dont_write_bytecode=True
sys.path.insert(0,os.path.dirname(__file__))
from body import *
from landmarks import hits
from field import meta
from fit_proxies import api
def foot_check(b):
 # Use the exact same R2 tests, with new report and compiler scratch paths.
 assert Path(bpy.data.filepath).resolve()==MODEL.resolve()
 fw=runpy.run_path(str(R/'team/08/footwear.py'));proof=runpy.run_path(str(R/'team/08/proof.py'))
 for key in ('compile_probe','mesh_type'):
  proof[key].__wrapped__.__globals__['HERE']=P/'work'
 proof['check'].__globals__['HERE']=P/'work'
 gear,actual=fw['evaluate_items']()
 evaluated=b.evaluated_get(bpy.context.evaluated_depsgraph_get())
 legs=fw['leg_data'](evaluated)
 patches,coverage=fw['plan'](legs,gear)
 previous=read(R/'team/08/integration.json')
 assert coverage==previous['coverage']
 for key,record in previous['socks'].items():
  assert actual[record['name']]['control_position_sha256']==record['control_position_sha256']
 fields=fw['update_fields'](b,patches)
 assert fields==previous['fields']
 upstream=read(E/'records/build.json')['fields']
 for i,name in enumerate(('E02 Cover','E02 Guard')):
  masked=field(b.data.attributes[name].data,'value')
  for ids,original,_ in patches.values():masked[ids]=original[:,i]
  assert sig(masked)==upstream[name]
  del masked
 check=proof['check'](legs,gear,patches,True)
 assert check['ok']
 for key in 'LR':
  m=check[key];assert not m['shoe_join_contacts']
  assert m['minimum_skin_to_last_BU']>.000249 and m['minimum_skin_to_sock_BU']>.00039
  assert m['visibility']['seen_with_shoe']==0 and m['visibility']['views']==182
 transitions=fw['test_switches'](b)
 assert transitions['restored'] and transitions['counts_by_bit_value'][255]==29765
 assert transitions['counts_by_bit_value']==read(R/'team/08/reopened.json')['switches']['counts_by_bit_value']
 return dict(passed=True,source=MODEL.name,coverage=coverage,fields=fields,evaluated=actual,geometry=check,switches=transitions,
             all_other_cover_and_guard_bits_equal_E02=True,static_tests=72)
def proxies(s,V,F):
 sat=runpy.run_path(str(P/'team/03/proxies.py'))['intersections']
 sys.path.insert(0,str(P/'team/03'))
 surf=runpy.run_path(str(P/'team/03/audit.py'))['Surface']
 base=read(E/'records/joints.json')
 data={};notes={}
 for side,sign in [('L',1),('R',-1)]:
  with np.load(P/f'work/calf{side}.npz') as a:
   subset=a['ids'];tri=a['v'][a['f']].astype(float)
   assert np.array_equal(V[subset],a['v'])
   skin=surf(a['v'],a['f'])
   inside=(V[:,2]<.46)&(V[:,1]*sign>0)
   actual=F[inside[F].all(1)]
   assert np.array_equal(subset[a['f']],actual)
  for name in ['foot','shin']:
   key=name+'.'+side
   src=next(q for q in base['proxies'] if q['key']==key)
   dst=next(q for q in J['proxies'] if q['key']==key)
   ob=next(o for o in s.objects if o.get('E01_key')==key and o.get('E01_kind')=='proxy')
   old,faces=api['proxy_mesh'](src)
   p=np.array([world(ob)@v.co for v in ob.data.vertices],float)
   f=np.asarray([list(t.vertices)for t in ob.data.polygons])
   assert np.array_equal(f,faces)
   was=sat(tri,old[faces]);now=sat(tri,p[f])
   err=float(np.linalg.norm(p-api['proxy_mesh'](dst)[0],axis=1).max())
   print('ENVELOPE',key,was,now,err,flush=True)
   assert was>0 and now==0 and err<2e-6
   assert sat(tri,p[f],margin=.0001)==0
   assert all(skin.inside(v) for v in p)
   data[key+'_v']=p;data[key+'_f']=f
   notes[key]=dict(before_pairs=was,after_pairs=now,max_world_error=err,triangles=len(f),tested_skin_triangles=len(tri),all_points_inside=True,separation_lower_bound_BU=.0001)
  for tag in ('heel','ball'):
   key=tag+'.'+side
   o=next(o for o in s.objects if o.get('E01_key')==key and o.get('E01_kind')=='marker')
   p=np.array(world(o).translation);delta=float(min(hits(tri,*p[:2]))-p[2])
   assert abs(delta)<2e-6 and abs(p[2]-.018)<.00001
   notes[key]=dict(xyz=p.tolist(),surface_delta=delta)
  for i in range(1,6):
   key='toe%d.tip.%s'%(i,side)
   o=next(o for o in s.objects if o.get('E01_key')==key and o.get('E01_kind')=='marker')
   p=np.array(world(o).translation);levels=hits(tri,*p[:2])
   assert sum(t<p[2] for t in levels)%2==1
   notes[key]=dict(xyz=p.tolist(),inside=True)
 np.savez_compressed(P/'work/proxies.npz',**data)
 return notes
def main():
 s,key,b=open_body()
 assert Path(bpy.data.filepath).resolve()==MODEL.resolve() and s['E02_input']==FP and s['E02_joints']==sha(P/'records/joints.json')
 assert not bpy.data.libraries and '00 · E02 身体使用说明' in bpy.data.texts
 build=read(P/'records/build.json');layers=validate_layers(s)
 assert layers==build['views'] and list(s.view_layers.keys())==LAYERS
 source=read(R/'records/build.json')['unchanged_parts']
 new=assemble.parts(s)
 assert new.keys()==source.keys()
 edited={a['object'] for a in build['proxy_edits'].values()}
 for k,d in source.items():
  diff={a for a in d if d[a]!=new[k][a]}
  assert diff==({'xyz'} if k in edited else set()),(k,diff)
 assert len(edited)==4
 rig=check_rig(s,True);assert rig['ok']
 record=dict(sha256=key,input=FP,pass_all=False,blender=bpy.app.version_string,linked_libraries=0,
             views=layers,rig=rig,active_view=bpy.context.view_layer.name,unchanged_parts=len(new)-4)
 assert record['active_view']==LAYERS[0]
 for ix in (1,0,1):
  bpy.context.window.view_layer=s.view_layers[ix];bpy.context.view_layer.update()
  d=b.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
  assert sig(field(d.vertices,'co',3,'f'))==OLD['hashes']['xyz'] and len(d.polygons)==OLD['counts']['polygons']
  assert not b.modifiers[0].show_render and not b.modifiers[0].show_viewport
 record['both_views_identical_surface']=True
 record['packed']=[o.name for o in bpy.data.images if o.packed_file]
 assert sorted(record['packed'])==sorted(OLD['packed']) and all(o.packed_file for o in bpy.data.images if o.source=='FILE')
 record['lights']=[o.name for o in s.objects if o.type=='LIGHT']
 assert sorted(record['lights'])==sorted(OLD['lights'])
 cams={o['E02']:o for o in s.objects if o.type=='CAMERA'}
 shots=read(E/'records/shots.json');assert cams.keys()==shots.keys()
 record['max_camera_error']=float(max(abs(np.asarray(c.matrix_world)-shots[k]['m']).max() for k,c in cams.items()))
 assert record['max_camera_error']<1e-6
 assert max(abs(shots[k]['scale']-c.data.ortho_scale)for k,c in cams.items())<1.e-6
 m=b.data
 record['counts']=dict(vertices=len(m.vertices),polygons=len(m.polygons),triangles=len(m.loop_triangles),
   quads=int((field(m.polygons,'loop_total')==4).sum()),design_quads=len(next(k for k in bpy.data.meshes if k.name.startswith('K · 6544')).polygons))
 assert record['counts']==OLD['counts']
 assert len(b.users_collection[0].objects)==1 and np.array_equal(np.array(b.matrix_world),np.eye(4))
 assert [k.name for k in m.shape_keys.key_blocks]==['Basis','half','rod']
 record['uv']={u.name:sig(field(u.uv,'vector',2,'f')) for u in m.uv_layers}
 assert record['uv']==OLD['uv'] and m.uv_layers['UVMap'].active_render and m.uv_layers.active.name=='E02 Atlas'
 record['fields']={k:sig(field(m.attributes[k].data,'value'))for k in OLD['fields']}
 assert record['fields']==OLD['fields']
 record['nail_channels']={k:sig(field(m.attributes[k].data,'vector',3,'f'))for k in OLD['nail_channels']}
 assert record['nail_channels']==OLD['nail_channels']
 record['finger']=sig(field(m.attributes['Fingertip detail'].data,'value',1,'f'))
 assert record['finger']==meta['sha256']['tint']
 n=m.materials[0].node_tree.nodes['F01 · 趾甲']
 assert len(n.outputs[0].links)==2 and not m.materials[1].node_tree.nodes.get('F01 · 趾甲')
 colors=sorted([z for z in n.node_tree.nodes if z.type=='MIX_RGB'],key=lambda z:z.location.x)
 record['nail_colors']=[list(o.inputs[2].default_value)for o in colors]
 assert np.allclose(record['nail_colors'],[[.967,.913,.908,1],[.595,.413,.34,1],[1.148,1.136,1.129,1]])
 assert assemble.palette(m.materials[0])==assemble.palette(m.materials[1])==read(E/'records/palette.json')
 V=field(m.vertices,'co',3,'f');F=field(m.loop_triangles,'vertices',3)
 record['hashes']=dict(xyz=sig(V),triangles=sig(F));assert record['hashes']==OLD['hashes']
 corners=field(m.loops,'vertex_index');record['corner_indices']=sig(corners)
 assert record['corner_indices']==OLD['corner_indices']
 assert not field(m.polygons,'hide',1,'?').any() and field(m.polygons,'use_smooth',1,'?').all()
 N=field(m.vertices,'normal',3,'f');norm=np.linalg.norm(N,axis=1)
 assert norm.min()>.9999 and norm.max()<1.0001 and not m.has_custom_normals
 record['normal_range']=[float(norm.min()),float(norm.max())]
 record['keys']={}
 for k in m.shape_keys.key_blocks:
  raw=field(k.data,'co',3,'f');ref=OLD['keys'][k.name]
  assert k.relative_key.name=='Basis' and k.value==ref['value'] and sig(raw)==ref['full_hash']
  for side in 'LR':
   with np.load(F01_SOURCE/f'{side}.npz') as old:
    ids=old['ids'];assert np.array_equal(raw[ids],V[ids]);raw[ids]=old['v']
  assert sig(raw)==ref['restored_hash']
  record['keys'][k.name]=ref
  del raw
 assert all(k.relative_key.name=='Basis' for k in find(s,'Glove.L').data.shape_keys.key_blocks)
 for side in 'LR':
  with np.load(R/f'work/reopen{side}.npz') as r:
   ids=r['ids'];faces=r['faces']
   assert np.array_equal(V[ids],r['v'])
   assert np.array_equal(F[faces],ids[r['f']])
   assert np.array_equal(corners[:95488*4].reshape(-1,4)[faces[::2]//2],ids[r['q']])
   nerr=float(np.abs(N[ids]-r['vn']).max());assert nerr<1.e-6
   record['normal_error_'+side]=nerr
   np.savez_compressed(P/f'work/reopen{side}.npz',v=V[ids],f=r['f'],q=r['q'],ids=ids,vn=N[ids])
 print('BODY & KEYS OK',record['counts'],flush=True)
 record['interfaces']=proxies(s,V,F)
 np.savez(P/'work/reopen.npz',V=V,F=F)
 del V,F,N,norm,corners
 save(P/'qa/reopened.json',record)
 gc.collect()
 footwear=foot_check(b);save(P/'qa/footwear.json',footwear)
 bpy.context.window.view_layer=s.view_layers[0];bpy.context.view_layer.update()
 assert validate_layers(s)==layers
 record.update(footwear=True,pass_all=True)
 save(P/'qa/reopened.json',record)
 print('PASS',key,flush=True)
F01_SOURCE=F/'work'
if __name__=='__main__':main()
