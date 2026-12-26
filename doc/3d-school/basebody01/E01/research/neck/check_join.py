"""Independent, headless Blender verification using E01 controls only."""
from pathlib import Path
import sys,json
import numpy as np
import bpy
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'src'))
import neck,meshlib,hair_check


def corners(obj,rows):
    m=obj.data
    m.calc_loop_triangles()
    loops=hair_check._arr(m.loop_triangles,'loops',3,np.int32)[rows]
    wires=hair_check._arr(m.corner_normals,'vector')[loops].astype('d')
    return wires@np.linalg.inv(np.array(obj.matrix_world)[:3,:3])


def shade(point,tris,normals):
    a,b,c=tris.transpose(1,0,2)
    e,f=b-a,c-a
    dot=lambda v,w:(v*w).sum(1)
    n=np.cross(e,f)
    den=dot(n,n)
    u=dot(np.cross(point-a,f),n)/den
    v=dot(np.cross(e,point-a),n)/den
    w=np.column_stack((1.-u-v,u,v))
    assert w.min()>-1.e-5
    r=np.einsum('ij,ijk->ik',w,normals)
    return r/np.linalg.norm(r,axis=1)[:,None]


def compare(body,upper):
    g=bpy.context.evaluated_depsgraph_get()
    b=body.evaluated_get(g)
    a=upper.evaluated_get(g)
    v,f,_=hair_check._mesh(b)
    u,t,_=hair_check._mesh(a)
    k=np.flatnonzero(v[f,2].max(1)>.931)
    lib=hair_check._geom()
    y=lib.Mesh(v,f[k])
    x=lib.Mesh(u,t)
    check,samples=x.check(y,overlap_only=True,contact_cap=20000)
    assert check['contacts']==len(samples)
    i,j=samples[:,:2].T.astype(int)
    j=k[j]
    T=u[t[i]]
    U=v[f[j]]
    P=hair_check._cross_edges(T,U)
    Q=hair_check._cross_edges(U,T)
    indices=np.r_[P[0],Q[0]]
    assert (np.sort(indices)==np.repeat(np.arange(len(i)),2)).all()
    edges=np.concatenate((P[1],Q[1]))[np.argsort(indices)].reshape(-1,2,3)
    cu,cv=corners(a,i),corners(b,j)
    angles=[]
    for p in (edges[:,0],edges[:,1],edges.mean(1)):
        x=shade(p,T,cu)
        y=shade(p,U,cv)
        angles.extend(np.rad2deg(np.arccos(np.clip((x*y).sum(1),-1.,1.))).tolist())
    return dict(segments=len(T),samples=len(angles),
                degrees_median_p95_max=np.percentile(angles,[50,95,100]).tolist())


def run():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    c=bpy.context.scene.collection
    variant='_tangent' if '--tangent' in sys.argv else ''
    s=np.load(here/f'socket{variant}.npz')
    n=meshlib.create('Neck',s['V'],s['F'],c,recalc=False)
    b,*_=meshlib.cage(c,'K')
    bpy.context.view_layer.update()
    g=bpy.context.evaluated_depsgraph_get()
    v,f,_=hair_check._mesh(b.evaluated_get(g))
    u,t,_=hair_check._mesh(n.evaluated_get(g))
    f=f[v[f,2].max(1)>.931]
    report=neck.interface(u,t,v,f,hair_check._geom(),hair_check._seam)
    assert report['loops']['single_loop']
    report['source_angles']=compare(b,n)
    report['transfer']=neck.match_normals(n,b)
    report['new_angles']=compare(b,n)
    if variant:
        audit=neck.verify_socket(n,b,here/'socket_check.json')
        assert audit['ok']
    print(report,flush=True)
    (here/f'independent{variant}.json').write_text(json.dumps(report,indent=2)+'\n')
    if '--render' in sys.argv:
        render(c,n,b,variant)


def render(c,n,b,variant):
    from mathutils import Vector
    scene=bpy.context.scene
    scene.render.engine='CYCLES'
    scene.cycles.device='CPU'
    scene.cycles.max_bounces=1
    scene.cycles.diffuse_bounces=0
    scene.cycles.samples=12
    scene.cycles.use_denoising=False
    scene.view_settings.view_transform='Standard'
    scene.render.resolution_x=1500
    scene.render.resolution_y=600
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB'
    cam=bpy.data.cameras.new('Tangency · Left orthographic')
    cam.type='ORTHO'
    cam.ortho_scale=.060
    camera=bpy.data.objects.new(cam.name,cam)
    camera.location=(.042,1.,.936)
    camera.rotation_euler=Vector((0.,-1.,0.)).to_track_quat('-Z','Y').to_euler()
    c.objects.link(camera)
    scene.camera=camera
    light=bpy.data.lights.new('Tangency · Neutral key','SUN')
    light.energy=3.2
    light.angle=.03
    sun=bpy.data.objects.new(light.name,light)
    sun.rotation_euler=Vector((-.31,-.67,-.58)).to_track_quat('-Z','Y').to_euler()
    c.objects.link(sun)
    scene.world=bpy.data.worlds.new('Tangency · Environment')
    scene.world.color=(.35,.40,.45)
    mat=bpy.data.materials.new('Tangency · Grey')
    mat.diffuse_color=(.54,.54,.54,1)
    for o in (n,b):
        o.data.materials.clear()
        o.data.materials.append(mat)
    scene.render.filepath=str(here/f'clay{variant}.png')
    bpy.ops.render.render(write_still=True)


if __name__=='__main__':
    run()
