"""Local-only checks of the candidate. Needs Python + NumPy + SciPy."""
import hashlib
import json
import runpy
import numpy as np
from curve import HERE, W, f, original, slices, origin


def analyze(points):
    p=points.astype(float)*1000
    levels=np.arange(925.,953.01,.125)
    theta=np.arange(-90,91,15)
    axes=np.c_[np.cos(np.deg2rad(theta)),np.sin(np.deg2rad(theta))]
    dist=[]
    areas=[]
    for xy in slices(p,levels):
        uv=xy-origin
        dist.append((uv@axes.T).min(0))
        ordered=uv[np.argsort(np.arctan2(uv[:,1],uv[:,0]))]
        x,y=ordered.T
        areas.append(float((x@np.roll(y,-1)-y@np.roll(x,-1))/2e6))
    dist=np.array(dist)
    scores={}
    for i,angle in enumerate(theta):
        outward=-dist[:,i]
        diff=np.diff(outward)
        window=(levels[:-1]>=929)&(levels[:-1]<943)
        tangent=np.rad2deg(np.arctan(outward[8:]-outward[:-8]))
        turn=abs(tangent[8:]-tangent[:-8])
        region=(levels[8:-8]>=929)&(levels[8:-8]<=943)
        scores[str(angle)]=dict(peak_outward_slope=float(diff[window].max()/.125),
                     reversal_BU=float(np.maximum(diff[window],0).sum()*.001),
                     peak_turn_deg=float(turn[region].max()))
    edited=np.any(points!=original,axis=1)
    def normals(v):
        a,b,c=v.astype(float)[f].transpose(1,0,2)
        n=np.cross(b-a,c-a)
        norm=np.linalg.norm(n,axis=1)
        return n/norm[:,None],norm
    n0,m0=normals(original)
    n,m=normals(points)
    out=dict(vertex_sha256=hashlib.sha256(points).hexdigest(), edited_vertices=int(edited.sum()),
             max_displacement_BU=float(np.linalg.norm(points.astype(float)-original,axis=1).max()),
             min_face_normal_dot=float((n*n0).sum(1).min()), min_triangle_area_ratio=float((m/m0).min()),
             horizontal_area_BU2={str(int(z)):a for z,a in zip(levels,areas) if z%2==0},
             posterior_views=scores)
    if edited.any():
        out['edited_z_BU']=[float(points[edited,2].min()),float(points[edited,2].max())]
    return out


def main():
    with np.load(HERE/'curve.npz') as pack:
        assert pack.files==['v']
        curve=pack['v']
    assert np.array_equal(curve[:,2],original[:,2])
    xy=1000*original[:,:2].astype(float)-origin
    angle=np.degrees(np.arctan2(xy[:,1],-xy[:,0]))
    lock=(original[:,2]<=.9255)|(original[:,2]>=.94925)|(np.abs(angle)>=115.)
    assert np.array_equal(curve[lock],original[lock])
    checks={'neck':analyze(original),'curve':analyze(curve)}
    for name in ('taper','rounded','gentle'):
        path=W/(name+'.npz')
        if path.is_file():
            with np.load(path) as source:
                checks[name]=analyze(source['v'])
    entry=checks['curve']
    assert entry['min_face_normal_dot']>.8 and entry['min_triangle_area_ratio']>.7
    assert all(entry['posterior_views'][str(d)]['reversal_BU']==0 for d in range(-75,76,15))
    entry['locked_vertices']=int(lock.sum())
    sat=runpy.run_path(str(W.parents[1]/'E02-integrated/team/03/proxies.py'))['intersections']
    with np.load(W/'shirt.npz') as s:
        shirt=s['v'].astype(float)[s['f']]
    skin=curve.astype(float)[f]
    margin=.001
    possible=skin[skin[:,:,2].min(1)<=shirt[:,:,2].max()+margin]
    assert sat(shirt,possible,margin)==0
    entry['shirt_minimum_clearance_lower_bound_BU']=margin
    qa=W.parent/'qa/spline.json'
    if qa.is_file():
        evidence=json.loads(qa.read_text())
        if evidence['local_sha256']==entry['vertex_sha256']:
            entry['same_hash_integrator_checks']={key:evidence['checks'][key] for key in
                ['gap_BU','edited_gap_BU','contacts','self_contacts','original_clearance_retained']}
    (HERE/'report.json').write_text(json.dumps(checks,ensure_ascii=False,allow_nan=False,indent=1)+'\n')
    for k,item in checks.items():
        print(k, item['posterior_views']['-30'],item['horizontal_area_BU2']['936'])


if __name__=='__main__':
    main()
