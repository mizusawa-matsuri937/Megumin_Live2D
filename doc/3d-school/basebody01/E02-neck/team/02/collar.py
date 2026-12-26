"""Local E02 neckline and practice-shirt proximity, in world BU."""
from functools import lru_cache
from pathlib import Path
import os, runpy, shutil, tempfile
import numpy as np

HERE=Path(__file__).resolve().parent
W=HERE.parents[1]/'work'
SRC=HERE.parents[3]/'assembly02/research/collision'


@lru_cache(maxsize=1)
def mesh_class():
    """Compile the original A02 BVH from a local, disposable copy."""
    with tempfile.TemporaryDirectory(prefix='collar-',dir=HERE) as path:
        tmp=Path(path)
        for name in ('tri.cpp','geom.py'):
            shutil.copyfile(SRC/name,tmp/name)
        keys=('TMPDIR','TMP','TEMP','CLANG_MODULE_CACHE_PATH')
        old={k:os.environ.get(k) for k in keys}
        try:
            for k in keys:
                os.environ[k]=str(tmp)
            os.environ[keys[-1]]=str(tmp/'clang-cache')
            return runpy.run_path(str(tmp/'geom.py'))['Mesh']
        finally:
            for key,val in old.items():
                if val is None:os.environ.pop(key,None)
                else:os.environ[key]=val


def read(name):
    with np.load(W/(name+'.npz'),allow_pickle=False) as d:
        return {k:d[k] for k in ('v','f','ids','faces')}


def _vectors(v,f):
    a,b,c=v[f].transpose(1,0,2)
    return np.cross(b-a,c-a)


def _near(mesh,shirt,neck_faces,shirt_faces):
    q=mesh.check(shirt)
    i,j=q['face_ids']
    q['source_face_ids']=[int(neck_faces[i]),int(shirt_faces[j])]
    return q


def _incident(v,f,zmin=.919,zmax=.950,xmax=.032,ymax=.020):
    x,y,z=v.T
    region=(x<xmax)&(abs(y)<=ymax)&(z>=zmin)&(z<zmax)
    return np.flatnonzero(region[f].any(1))


@lru_cache(maxsize=1)
def _reference():
    n=read('neck')
    s=read('shirt')
    Mesh=mesh_class()
    v=n['v'].astype('f8')
    f=n['f']
    shirt=Mesh(s['v'],s['f'])
    closest=_near(Mesh(v,f),shirt,n['faces'],s['faces'])
    assert closest['contacts']==0
    return v,f,n['faces'],s['faces'],shirt,closest['distance_BU'],_vectors(v,f)


def compare(v=None, *, check_self=True):
    """Check one 28060 x 3 world-BU candidate in neck.npz vertex order.

    The BVH and shirt are cached for the duration of this Python process.
    Omit v to check the reference. No file is written by compare().
    """
    base,f,nid,sid,shirt,floor,n0=_reference()
    if v is None:v=base
    v=np.asarray(v,dtype='f8')
    if v.shape!=base.shape or not np.isfinite(v).all():
        raise ValueError('Expected finite neck.npz world positions in local order')
    Mesh=mesh_class()
    whole=Mesh(v,f)
    near=_near(whole,shirt,nid,sid)
    def band(rows):
        if len(rows)==0:return None
        q=_near(Mesh(v,f[rows]),shirt,nid[rows],sid)
        q['face_ids'][0]=int(rows[q['face_ids'][0]])
        q['triangles']=len(rows)
        return q
    d=np.linalg.norm(v-base,axis=1)
    changed=np.flatnonzero((d>0)[f].any(1))
    rear=band(_incident(base,f))
    edited=band(changed)
    self_checks=whole.check(whole,ignore_shared=True,overlap_only=True) if check_self else None
    normals=_vectors(v,f)
    norm=np.linalg.norm(normals,axis=1)
    cosine=np.einsum('ij,ij->i',n0,normals)/np.maximum(1e-50,norm*np.linalg.norm(n0,axis=1))
    flips=int(np.count_nonzero(cosine<=0))
    return dict(gap_BU=near['distance_BU'],rear_gap_BU=rear['distance_BU'],
                edited_gap_BU=edited['distance_BU'] if edited else None,
                contacts=near['contacts'],self_contacts=self_checks['contacts'] if check_self else None,
                original_clearance_retained=bool(near['distance_BU']>=floor-1.e-10),
                moved_vertices=int(np.count_nonzero(d)),max_displacement_BU=float(d.max()),
                min_normal_cosine=float(cosine.min()),nonpositive_normal_dots=flips,
                min_area_BU2=float(norm.min()*.5),whole=near,rear=rear,edited=edited)
