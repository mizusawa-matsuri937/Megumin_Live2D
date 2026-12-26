"""Read the exported joins and recompute physical sections without Blender."""
import sys,hashlib,json
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).resolve().parent
E=HERE.parents[1]
sys.path.insert(0,str(E/'src'))
sys.dont_write_bytecode=True
import neck_join as N


def data():
    with np.load(N.SOURCE) as b,np.load(N.SOCKET) as a,np.load(HERE/'join.npz') as j:
        v=b['body_v'];f=b['body_f'];u=a['V'].astype('d');t=a['F']
        p=np.vstack([v,u,j['bridge_v']])
        body=f[j['body_keep']];upper=t[j['neck_keep']]+len(v);bridge=j['bridge_f']
        uv=np.concatenate([j['neck_uv'],j['bridge_uv']])
        cap=np.r_[j['neck_cap_uv'],np.zeros(len(bridge),bool)]
        return v,f,u,t,p,body,upper,bridge,uv,cap


def slice_points(v,f,axis,c):
    h=v[f,axis]>c
    keep=f[(h.any(1))&(~h.all(1))]
    q=v[keep]
    b=np.roll(q,-1,axis=1)
    k=(q[:,:,axis]>c)!=(b[:,:,axis]>c)
    p,s=q[k],b[k]
    pts=p+(s-p)*((c-p[:,axis])/(s[:,axis]-p[:,axis]))[:,None]
    return pts.reshape(-1,2,3)


def radial(segments,angles):
    """Evaluate all ordered sections by polar rays; check positive turn first."""
    edges=segments[:,:,:2]-N.CENTER
    theta=N.theta(edges)
    angle=(theta[:,1]-theta[:,0]+np.pi)%N.TAU-np.pi
    coverage=abs(angle).sum()/N.TAU
    assert abs(coverage-1.)<1.e-8,coverage
    edges[angle<0]=edges[angle<0,::-1]
    t=N.theta(edges[:,0])%N.TAU
    k=np.argsort(t)
    p,q=edges[k[np.searchsorted(t[k],angles,side='right')-1]].transpose(1,0,2)
    return N.cross2(p,q)/N.cross2(N.polar(angles),q-p)


def cut_stats(verts,faces,z):
    points=slice_points(verts,faces,2,z).reshape(-1,3)
    lo,hi=points.min(0),points.max(0)
    return dict(center=((lo+hi)*.5).tolist(),depth_width=(hi-lo)[:2].tolist())


def light_sample(path):
    # Rows 275:320 cover the former join band at Z .93557–.93632.
    im=np.asarray(Image.open(path).convert('RGB'),float)
    assert im.shape==(600,1500,3)
    lum=im@np.array([.2126,.7152,.0722])
    strip=lum[275:320,230:1180]
    lap=abs(strip[1:-1]*2.-strip[:-2]-strip[2:])*.5
    return dict(sha256=N.sha(path),max=float(lap.max()),p999=float(np.percentile(lap,99.9)),
                speckles_above_8_levels=int((lap>8).sum()))


def main():
    v,f,u,t,p,body,upper,bridge,uv,cap=data()
    g=np.vstack([body,upper,bridge])
    qa={}
    qa['join_sha256']=N.sha(HERE/'join.npz')
    qa['lowest_native_upper_z_BU']=float(p[upper,2].min())
    qa['highest_retained_body_z_BU']=float(p[body,2].max())
    qa['unchanged_a03_positions']=int((u[:,2]>N.HIGH).sum())
    assert np.array_equal(p[np.unique(upper)],u[u[:,2]>N.HIGH])
    ring=body[p[body,2].max(1)>N.LOW-.0008]
    k=upper[p[upper,2].min(1)<N.HIGH+.001]
    c=np.vstack([ring,k,bridge])
    f=f[v[f,2].max(1)>N.LOW-.0008]
    t0=t[u[t,2].min(1)<N.HIGH+.0012]
    heights=np.linspace(.934501,.939044,77)
    angles=np.arange(1440)*N.TAU/1440
    errors=[]
    profiles=[]
    for z in heights:
        body_r=radial(slice_points(v,f,2,z),angles)
        neck_r=radial(slice_points(u,t0,2,z),angles)
        new_r=radial(slice_points(p,c,2,z),angles)
        errors.append(new_r-np.maximum(neck_r,body_r))
        profiles.append(np.percentile(abs(errors[-1]),[50,95,100]).tolist())
    errors=np.array(errors)
    i,j=np.unravel_index(abs(errors).argmax(),errors.shape)
    qa['radial_test']=dict(method='For each ray, max(E01 body,E01 socket) versus E02 skin. All sections angular coverage 2 pi.',
        rays=int(errors.size),angles_per_height=len(angles),heights=len(heights),z_minmax_BU=[float(heights.min()),float(heights.max())],
        abs_BU_median_p95_max=np.percentile(abs(errors),[50,95,100]).tolist(),
        max_at_azimuth_deg=float(np.degrees(angles[j])),max_at_z_BU=float(heights[i]),
        max_error_fullbody_px_A03=float(np.max(abs(errors))*2560/1.227))
    qa['sample_table']=[dict(z_BU=float(z),abs_BU_median_p95_max=e) for z,e in zip(heights,profiles)]
    test={}
    for z in [.940,.950,.960]:
        old=cut_stats(u,t,z)
        new=cut_stats(p,upper,z)
        assert old==new
        test[str(z)]=new
    qa['retained_upper']=test
    qa['tilt_deg']=float(np.degrees(np.arctan2(test['0.96']['center'][0]-test['0.94']['center'][0],.02)))
    qa['lighting_test']=dict(method='Same left orthographic view and 12-sample CPU Cycles light. Vertical second difference / 2, weighted sRGB, rows 275:320 and columns 230:1180.',
        E01=light_sample(N.OLD/'research/neck/clay_tangent.png'),E02=light_sample(HERE/'light.png'))
    (HERE/'profile.json').write_text(json.dumps(qa,indent=2)+'\n')
    print(qa['radial_test'],qa['lighting_test'],flush=True)


if __name__=='__main__':
    main()
