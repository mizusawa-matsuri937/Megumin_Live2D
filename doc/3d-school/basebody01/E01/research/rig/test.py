"""Blender background selftest. Does not load or save .blend files."""
import bpy,sys,json,numpy as np
from pathlib import Path
from mathutils.bvhtree import BVHTree
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'src'))
import joints
c=bpy.data.collections.new('E01 joint selftest')
bpy.context.scene.collection.children.link(c)
before=[o.name for o in bpy.context.scene.objects]
r=joints.build(c)
bpy.context.view_layer.update()
assert len(c.objects)==r['checks']['markers']+r['checks']['links']+r['checks']['proxies']
assert set(o.name for o in bpy.context.scene.objects if o.name not in c.objects)==set(before)
res={'version':bpy.app.version_string,'objects':len(c.objects),'objects_renderable':0,'placements':{},'proxy_arrays':{}}
det=[];errors=[]
for o in c.objects:
    assert o.hide_render
    assert not o.modifiers and not o.animation_data
    key=o['E01_key'];k=o['E01_kind']
    m=np.array(o.matrix_world)
    det.append(float(np.linalg.det(m[:3,:3])))
    assert min(o.scale)>.999
    if k=='marker':
        w=np.array(r['joints'][key]['xyz'])
        dx=float(np.linalg.norm(w-m[:3,3]))
        da=float(np.max(np.abs(np.array(r['joints'][key]['axes_xyz']).T-m[:3,:3])))
        res['placements'][key]=dict(pos_error=dx,axis_max_error=da)
        errors.append(dx);assert da<2e-5
    if k=='link':
        world=np.array([m@np.asarray(pt.co) for pt in o.data.splines[0].points])
        expected=np.asarray([r['joints'][r['joints'][key]['parent']]['xyz'],r['joints'][key]['xyz']])
        dx=np.linalg.norm(world[:,:3]-expected,axis=1).max()
        errors.append(float(dx))
    if k=='proxy':
        obj=next(p for p in r['proxies'] if p['key']==key)
        v,f=joints.proxy_mesh(obj)
        vactual=np.array([list(a.co) for a in o.data.vertices])@m[:3,:3].T+m[:3,3]
        assert np.array_equal(f,np.asarray([list(a.vertices) for a in o.data.polygons]))
        dx=float(np.linalg.norm(vactual-v,axis=1).max());errors.append(dx)
        tree=BVHTree.FromPolygons(vactual.tolist(),f.tolist(),all_triangles=True)
        pairs=[(i,j) for i,j in tree.overlap(tree) if i<j and not set(f[i])&set(f[j])]
        assert len(pairs)==0
        res['proxy_arrays'][key]=dict(self_cross_pairs=len(pairs),world_max_error=dx)
assert max(errors)<2e-6 and min(det)>.99999
res.update(max_position_error_BU=max(errors),min_determinant=min(det),max_determinant=max(det),
       max_axis_error=max(d['axis_max_error'] for d in res['placements'].values()),
       marker_count=len(res['placements']),proxy_count=len(res['proxy_arrays']),checks=r['checks'])
(here/'selftest.json').write_text(json.dumps(res,indent=2,ensure_ascii=False)+'\n')
print('E01 marker test',len(c.objects),'objects, max error BU',max(errors),'min det',min(det))
