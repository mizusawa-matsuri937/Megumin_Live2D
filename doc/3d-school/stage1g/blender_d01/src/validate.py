"""Reopen the Blender asset in a clean session and compare against independently decoded GLB streams."""
import bpy as b, sys, hashlib, json
from pathlib import Path
import numpy as np
from mathutils import Vector
def sha(data):return hashlib.sha256(data).hexdigest()
args=sys.argv[sys.argv.index('--')+1:]
raw=Path(args[0]).read_bytes()
assert sha(raw)=='809451bfae907603e5b0a94449b23d09a911324ce5e9e79878bad999555bef07'
size,nv,nf=map(int,np.frombuffer(raw,dtype='<u4',count=3)); idx=size+12
v0=np.frombuffer(raw,'<f4',nv*3,idx).reshape(nv,3)[:,[0,2,1]].copy()
v0[:,1]*=-1
f0=np.frombuffer(raw,'<u4',nf*3,idx+nv*24)
tc0=np.frombuffer(raw,'<f4',nv*2,idx+nv*16).reshape(nv,2).copy()
tc0[:,1]=1.-tc0[:,1]
norm0=np.frombuffer(raw,np.int8,4*nv,idx+nv*12).reshape(nv,4)[:,[0,2,1]].astype('f')
norm0[:,1]*=-1
nlen=np.linalg.norm(norm0,axis=1)
norm0/=np.maximum(nlen[:,None],1.e-12)
def get(data,attr,N,dtype=np.float32):
    buf=np.empty(len(data)*N,dtype)
    data.foreach_get(attr,buf);return buf.reshape(-1,N) if N>1 else buf
def what(sc):return next(x for x in sc.objects if x.type=='MESH')
assert len(b.data.scenes)==2
active,control=sorted(b.data.scenes,key=lambda q:q.name)
assert b.context.scene==active and active.name.startswith('D01') and control.name.startswith('R3')
assert what(active).data!=what(control).data
assert active.world==control.world and not b.utils.blend_paths(absolute=False,packed=False)
assert all(active.timeline_markers[i].camera==control.timeline_markers[i].camera for i in range(10))
assert not b.data.actions and not b.data.armatures
audit={'blender':b.app.version_string,'meshes':[],'texture_sha256':{},'active':active.name}
for sc in [active,control]:
    b.context.window.scene=sc; b.context.view_layer.update()
    o=what(sc);m=o.data
    print(sc.name,tuple(o.location),tuple(o.matrix_world.translation),flush=True)
    assert len(m.vertices)==nv and len(m.polygons)==nf and len(m.loops)==nf*3
    assert len(m.uv_layers)==1 and m.has_custom_normals and not o.modifiers
    v=get(m.vertices,'co',3);f=get(m.loops,'vertex_index',1,np.int32);tc=get(m.uv_layers[0].uv,'vector',2)
    assert np.array_equal(v0,v) and np.array_equal(f0,f) and np.array_equal(tc,tc0[f])
    assert abs(o.matrix_world.translation.y-.000244140625)<1.e-9
    normal=get(m.corner_normals,'vector',3)
    assert np.isfinite(normal).all()
    # Full loop normal comparison. Blender stores custom loop normals in a local basis.
    cos=np.empty(len(f),'f')
    for off in range(0,len(f),400000):
        sl=slice(off,off+400000)
        cos[sl]=np.sum(normal[sl]*norm0[f[sl]],axis=1)
    angle=np.arccos(np.clip(cos,-1,1))*(180/np.pi)
    bad=np.flatnonzero(angle>1)
    zero_indices=[]
    for off in range(0,nf,150000):
        vi=v[f[off*3:(off+150000)*3].reshape(-1,3)]
        ta=np.cross(vi[:,1]-vi[:,0],vi[:,2]-vi[:,0])
        zero_indices.extend((np.flatnonzero((ta==0).all(axis=1))+off).tolist())
    degen_vertices=np.unique(f.reshape(-1,3)[zero_indices])
    in_flat=int(np.isin(f[bad],degen_vertices).sum())
    print('degenerate',len(zero_indices),'normal outliers on degenerate vertices',in_flat,'others',f[bad][~np.isin(f[bad],degen_vertices)][:20],flush=True)
    print('other coordinates',v[f[bad][~np.isin(f[bad],degen_vertices)]][:5],flush=True)
    info={'zero_area':len(zero_indices),'normal_outliers_on_zero_area_vertices':in_flat,'name':sc.name,'vertices':nv,'triangles':nf,'uv_corners':int(len(f)),
          'max_location_error':float(np.max(np.abs(v0-v))),'max_uv_error':float(np.max(np.abs(tc-tc0[f]))),
          'indices_identical':True,'normal_angle_99_percent_degrees':float(np.percentile(angle,99)),
          'normal_angle_max_degrees':float(angle.max()),'normal_angle_above_one_degree':int(np.sum(angle>1.)),
          'normals_digest':sha(normal),'material':o.active_material.name,'cameras':len(sc.timeline_markers)}
    print(info,flush=True)
    audit['meshes'].append(info)
    assert info['normal_angle_99_percent_degrees']<.1 and in_flat==len(bad) and len(zero_indices)==40
    del v,f,tc,normal,angle,cos
assert audit['meshes'][0]['normals_digest']==audit['meshes'][1]['normals_digest']
for sc in [active,control]:
    im=[q.image for q in what(sc).active_material.node_tree.nodes if q.type=='TEX_IMAGE']
    assert len(im)==(2 if sc==active else 1)
    for t in im:
        assert t.packed_file and tuple(t.size)==(4096,4096)
        h=sha(t.packed_file.data)
        assert h==(active['04 region_mask_sha256'] if t.colorspace_settings.name=='Non-Color' else sha(raw[12:idx]))
        audit['texture_sha256'][t.name]=h
assert len(audit['texture_sha256'])==3
assert active['04 region_mask_sha256']=='a1aa14c56791beffff82223d75ec956829d0e26561435c177da22f6596c5c122'
b.context.window.scene=active
print(audit['texture_sha256'],flush=True)
print('shading',[(a.spaces.active.shading.type,a.spaces.active.region_3d.view_perspective) for a in b.context.screen.areas if a.type=='VIEW_3D'])
if len(args)>1:
    Path(args[1]).write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
