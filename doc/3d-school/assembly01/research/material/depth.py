"""Optional one-time extraction of D02 reference points for tilted-head comparisons.
All projections operate directly on the exported source triangles, with no mesh edits.
"""
from pathlib import Path
import json
import numpy as np
from sample import HERE, BASE
from project import PROJECTS, CAMERAS, proj


def points_for_camera(vertices, triangles, camera, size, coords, batch=100_000):
    # Camera coordinates have negative Z into the scene. Keep the largest Z
    # among triangles whose projections contain the source pixel centre.
    m = proj(camera, size)
    px = vertices @ m[0,:3].astype('f4') + m[0,3]
    py = vertices @ m[1,:3].astype('f4') + m[1,3]
    best = {}
    for start in range(0,len(triangles),batch):
        f = triangles[start:start+batch]
        xs,ys = px[f],py[f]
        xlo = np.minimum(np.minimum(xs[:,0],xs[:,1]),xs[:,2])-.001
        xhi = np.maximum(np.maximum(xs[:,0],xs[:,1]),xs[:,2])+.001
        ylo = np.minimum(np.minimum(ys[:,0],ys[:,1]),ys[:,2])-.001
        yhi = np.maximum(np.maximum(ys[:,0],ys[:,1]),ys[:,2])+.001
        for key,(x,y) in coords.items():
            idx = np.flatnonzero((xlo<=x)&(xhi>=x)&(ylo<=y)&(yhi>=y))
            if not idx.size:
                continue
            verts = vertices[f[idx]].astype(float)
            uvz = verts @ m[:3,:3].T + m[:3,3]
            a,b,c = uvz.transpose(1,0,2)
            ab,ac = b-a,c-a
            det = ab[:,0]*ac[:,1]-ab[:,1]*ac[:,0]
            with np.errstate(invalid='ignore',divide='ignore'):
                u = ((x-a[:,0])*ac[:,1]-(y-a[:,1])*ac[:,0])/det
                v = ((y-a[:,1])*ab[:,0]-(x-a[:,0])*ab[:,1])/det
            inside = np.flatnonzero((u>=0)&(v>=0)&(u+v<=1)&(np.abs(det)>1e-12))
            for i in inside:
                weights = np.array([1-u[i]-v[i],u[i],v[i]])
                z = float(weights@uvz[i,:,2])
                if not -camera['clip_end']<z<-camera['clip_start']:
                    continue
                if key in best and best[key]['camera_z']>=z:
                    continue
                xyz = weights @ verts[i]
                np.testing.assert_allclose(m[:2,:3]@xyz + m[:2,3], [x,y], atol=1.e-7, rtol=0.)
                best[key] = dict(xy=[x,y], xyz=xyz.tolist(), camera_z=z,
                                 triangle=int(start+idx[i]), barycentric=weights.tolist())
    if set(best)!=set(coords):
        raise ValueError(f'No surface at {set(coords)-set(best)}')
    return best


def head_surface(vertices, triangles, indices):
    src = PROJECTS['D02']
    assert vertices.shape[1] == triangles.shape[1] == 3 and len(indices)==len(triangles)
    size = [src['render']['resolution_'+xy] for xy in ('x','y')]
    points = {}
    for view,(head,_) in CAMERAS.items():
        name,old,index = head
        label = name+'/'+old
        # The supplied measurement export ends at Z=0.663. Omit upper hair.
        front = {k:xy for k,xy in BASE[label].items() if k!='hair'}
        points[label] = points_for_camera(vertices,triangles,src['shots'][str(index)],size,front)
        for point in points[label].values():
            point['triangle']=int(indices[point['triangle']])
        print(view,len(points[label]),flush=True)
    return points


if __name__=='__main__':
    d=np.load(HERE.parents[1]/'work/head.npz')
    positions=head_surface(d['v'],d['f'],d['fi'])
    (HERE/'surface.json').write_text(json.dumps(positions,indent=2)+'\n')
