"""Projected sampling from two approved, orthographic reference views.

Reprojection here is restricted to matched camera angles and unchanged forms.
Hair, shadows, slight changes in pose and occlusion must still be reviewed.
"""
import json
import numpy as np
from PIL import Image
from sample import HERE, ASSEMBLY, PATHS, BASE, measure, delta

RECORDS = ASSEMBLY/'records'
PROJECTS = {s:json.loads((RECORDS/(s+'.json')).read_text()) for s in PATHS}
CAMERAS = {
    'front':(('D02','front',1),('C26B','front',1)),
    'r45':(('D02','m45',2),('C26B','r45',2)),
    'l45':(('D02','p45',3),('C26B','l45',8)),
    'r90':(('D02','m90',4),('C26B','r90',3)),
    'l90':(('D02','p90',5),('C26B','l90',7)),
    'back':(('D02','back',8),('C26B','back',5)),
}

def proj(camera,size):
    w,h = size
    assert camera['type']=='ORTHO'
    assert camera['shift_x']==camera['shift_y']==0
    ratio = max(size)/camera['ortho_scale']
    px = np.array([[ratio,0,0,(w-1)/2],[0,-ratio,0,(h-1)/2],[0,0,1,0],[0,0,0,1]])
    return px @ np.linalg.inv(camera['m'])

def spot_projection(source,shot,final_size,final_cam,transform,spots,r_max=3):
    src = PROJECTS[source]
    cam = src['shots'][str(shot)]
    src_size = [src['render']['resolution_'+xy] for xy in ('x','y')]
    matrix = proj(final_cam,final_size) @ np.asarray(transform) @ np.linalg.inv(proj(cam,src_size))
    depths = None
    if np.linalg.norm(matrix[:2,2]) >= .01:
        if source!='D02':
            raise ValueError('Body depth required when angles differ')
        suffix = next(a[1] for a,_ in CAMERAS.values() if a[2]==shot)
        depths = json.loads((HERE/'surface.json').read_text())['D02/'+suffix]
    radius = max(1,min(r_max,round(np.linalg.norm(matrix[:2,0])*2)))
    coords = {}
    for name,(x,y,*_) in spots.items():
        if depths is not None and name not in depths:
            continue
        z = depths[name]['camera_z'] if depths else 0.
        u,v = (matrix @ [x,y,z,1.])[:2].round().astype(int)
        if radius<=u<final_size[0]-radius and radius<=v<final_size[1]-radius:
            coords[name] = (u,v,radius)
    return coords

def matched(path,view,camera,head_world,body_world=np.eye(4),exclude=()):
    """Matrices map the source world to the assembly world, not mesh-local space."""
    with Image.open(path) as im:
        size = im.size
    points = {}
    ref = json.loads((HERE/'baseline.json').read_text())['shots']
    baseline = {}
    for (source,old_view,index),transform in zip(CAMERAS[view],[head_world,body_world]):
        label = source+'/'+old_view
        coords = spot_projection(source,index,size,camera,transform,BASE[label])
        for name,xy in coords.items():
            if name in exclude:
                continue
            points[name] = xy
            baseline[name] = (label,ref[label]['spots'][name])
    result = measure(path,points)
    result['exclusions'] = list(exclude)
    result['change_vs_ref'] = {key:{'ref':baseline[key][0], **delta(value,baseline[key][1])} for key,value in result['spots'].items()}
    return result

if __name__=='__main__':
    count = 0
    for view,(head,body) in CAMERAS.items():
        a = np.asarray(PROJECTS['D02']['shots'][str(head[2])]['m'])[:3,:3]
        b = np.asarray(PROJECTS['C26B']['shots'][str(body[2])]['m'])[:3,:3]
        np.testing.assert_allclose(a,b,atol=1e-6)
        for source,key,index in (head,body):
            src = PROJECTS[source]
            cam = src['shots'][str(index)]
            with Image.open(PATHS[source]/(key+'.png')) as im:
                size = im.size
            assert [src['render']['resolution_'+xy] for xy in ('x','y')] == list(size)
            original = BASE[source+'/'+key]
            check = spot_projection(source,index,size,cam,np.eye(4),original)
            assert {key:tuple(xy[:2]) for key,xy in check.items()} == original
            count += len(check)
    print('Identity check and orthographic view match passed for',count,'source patches.')
