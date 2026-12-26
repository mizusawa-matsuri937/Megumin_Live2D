"""Inspect only the temporary study. Report skirt/coat intersections and clearances in nominal drawing units."""
import bpy,numpy as np,json,sys
from pathlib import Path
from mathutils.bvhtree import BVHTree
from mathutils import Vector
D=Path(__file__).resolve().parents[1];S=.6077567636966705/88;Z=.980712890625;MID=.000244140625
def f(p):return [round((p.y-MID)/S,2),round(p.x/S,2),round(47+(Z-p.z)/S,2)]
check={}
for s in list(bpy.data.scenes):
    if not s.name.startswith('Study'):continue
    bpy.context.window.scene=s
    s.frame_set(1)
    deps=bpy.context.evaluated_depsgraph_get()
    objs={}
    for item in s.objects:
        if item.type not in ('MESH','CURVE') or 'D02' in item.name:continue
        ob=item.evaluated_get(deps);me=ob.to_mesh()
        pts=[ob.matrix_world@v.co for v in me.vertices]
        me.calc_loop_triangles()
        faces=[tuple(p.vertices) for p in me.loop_triangles]
        objs[item.name.split('  /  ')[-1]]=pts,faces,BVHTree.FromPolygons(pts,faces,all_triangles=True)
        ob.to_mesh_clear()
    pairs=[('Pink panels','Knee axis'),('Chocolate facing','Knee axis'),('Open coat','Knee axis'),('Open coat','Pink panels'),('Open coat','Chocolate facing'),('Tapered insert','Open coat'),('Open coat','Wide sleeve'),('Open coat','Pink shoulders'),('Pink panels','Centre overlap'),('Wide sleeve','Gold shoulder'),('Cuff piping','Open coat'),('Glove | palm','Wide sleeve'),('Finger spacing','Wide sleeve'),('Notched cuff','Open coat'),('Gold shoulder','Pink shoulders'),('Gold shoulder','Rose shirt'),('Open coat','Long stocking'),('Twisted braid','Wide sleeve'),('Round brooch','Forked'),('Regimental stripe','Rose shirt')]
    report=[]
    for a,b in pairs:
        for k,(p,t,tree) in objs.items():
            if not k.startswith(a):continue
            for z,(p2,t2,tree2) in objs.items():
                if not z.startswith(b):continue
                result=tree.overlap(tree2)
                if not result:continue
                centers=np.array([f(sum((p[j] for j in t[i]),Vector())/3) for i,_ in result])
                report.append([k,z,len(result),centers.min(axis=0).tolist(),centers.max(axis=0).tolist()])
    print('Intersection review',s.name)
    for row in report:print(' / '.join(map(str,row)))
    check[s.name]=report
assert len(check)==2
(D/'records'/(Path(bpy.data.filepath).stem+'-cloth.json')).write_text(json.dumps(check,ensure_ascii=False,indent=2))

