"""Measure the reopened blend directly. Height-line scans cover iris pieces, not the whole eye aperture."""
import bpy,json,math,hashlib
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
d=Path(__file__).resolve().parents[1]
s=bpy.context.scene
def scan(objects):
    verts=[];faces=[];flags=[]
    for obj in sorted(objects,key=lambda o:o.name):
        if obj.type!='MESH' or obj.hide_render:continue
        n=len(verts)
        o=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        m=o.to_mesh()
        m.calc_loop_triangles()
        verts.extend(o.matrix_world@v.co*1000 for v in m.vertices)
        faces.extend(tuple(n+i for i in t.vertices) for t in m.loop_triangles)
        bits=obj.name.split('.')
        ident=bits[-1] if bits[0]=='Face' and bits[1] in ['Iris','Catch','Spark','Bounce','Tick'] else '-'
        flags.extend([ident]*len(m.loop_triangles))
        o.to_mesh_clear()
    tree=BVHTree.FromPolygons(verts,faces,all_triangles=True)
    results={}
    for yaw in range(-90,91,15):
        a=math.radians(yaw);c=math.cos(a);sn=math.sin(a)
        R=Vector((c,sn,0))
        F=Vector((sn,-c,0))
        O=Vector((0.,0.,1329.6))+F*500.
        tally={'L':0,'R':0,'-':0}
        for i in range(-3000,3000):
            _,_,k,_=tree.ray_cast(O+R*((i+.5)*.05),-F)
            if k is not None:tally[flags[k]]+=1
        near,far=('L','R') if yaw>=0 else ('R','L')
        results[yaw]=dict(near_mm=tally[near]/20,far_mm=tally[far]/20,
                          ratio=round(tally[far]/tally[near],4) if tally[near] else None)
    return results
arms={}
for tag in ['R','L']:
    ob=s.objects['06_Arm_Glove.'+tag]
    # mesh() keeps the input order. One cap vertex is inserted after row 0.
    def center(j):
        vs=ob.data.vertices
        return [round(sum((ob.matrix_world@vs[k].co)[i] for k in range(36*j+1,36*j+37))*1000/36,3) for i in [0,2]]
    arms[tag]={k:center(i) for k,i in [('shoulder',2),('elbow',9),('wrist',24)]}
out={'sha256':hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
     'step_mm':.05,'z_mm':1329.6,'arms_xz_mm':arms,'face':scan([o for o in s.objects if o.get('piece')=='face']),'assembled':scan(s.objects)}
(d/'review'/'scan.json').write_text(json.dumps(out,indent=2))
print(arms,out['assembled'][45])
