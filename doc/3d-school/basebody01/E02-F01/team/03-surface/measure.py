"""Local surface checks on submillimetric (0.001 BU) coordinates.

Only the self-contained working offsets are compared. The exported frame
from the assembled body is authoritative for delivery.
"""
import hashlib
from satin import *


def branch_depth(v, f, y0):
    """Projected depth slopes at the two lateral transitions, 1.25-degree camera."""
    co=v.copy()
    co[:,2]+=(95.-co[:,0])*np.tan(np.deg2rad(1.25))
    tri=co[f]
    ed=np.roll(tri,1,axis=1)
    cross=(tri[:,:,1]>y0)!=(ed[:,:,1]>y0)
    a,b=tri[cross],ed[cross]
    pts=a+(b-a)*((y0-a[:,1])/(b[:,1]-a[:,1]))[:,None]
    a,b=pts[::2],pts[1::2]
    z0=np.arange(18.,36.,.125)
    with np.errstate(invalid='ignore',divide='ignore'):
        t=(z0[:,None]-a[:,2])/(b[:,2]-a[:,2])
        depth=np.where((t>=0)&(t<=1), a[:,0]+(b[:,0]-a[:,0])*t, -np.inf).max(axis=1)
        slope=np.gradient(depth,.125)
    sel=(depth>36)&(depth<52)&np.isfinite(slope)
    peak=np.abs(slope[sel]).max() if sel.any() else None
    return round(float(peak),3) if peak is not None else None


def local_summary(v, before, g):
    x,y,z=v.T
    f=g['f']
    heel=section(v,f[np.all(x[f]<24.,axis=1)],np.array([.5,1.,2.]))
    arch_x=np.arange(18.,65.,.0625)
    arch_h=section(v,f[np.all(z[f]<75.,axis=1)],arch_x,0)[:,2]
    h=geometry_report(v,g,local(g['v']))
    sideline=[branch_depth(v,f,yy) for yy in (-14.,-12.,-10.,10.,12.,14.)]
    offset=np.linalg.norm(v-before,axis=1)
    moved=offset>1.e-8
    floor=before[:,2]<.001
    return dict(
        vertices=int(len(v)),
        moved=int(moved.sum()),
        offset_mBU_max=round(float(offset.max()),6),
        changed_range_mBU=[v[moved].min(axis=0).round(4).tolist(),
                           v[moved].max(axis=0).round(4).tolist()] if moved.any() else [],
        floor_locked_count=int(floor.sum()),floor_max_offset_mBU=float(offset[floor].max()),
        front_depth_peak_abs= sideline,
        arch_peak_mBU=[round(float(arch_x[arch_h.argmax()]),4),round(float(arch_h.max()),4)],
        heel_width_mBU=(heel[:,4]-heel[:,1]).round(4).tolist(),
        face_angle_peaks_deg=maxima(v,g),
        profile=profile_report(v,f), flipped=h['flipped'])


def main():
    g=base[0]
    before=np.load(W/'fitL.npz')['v']
    result={}
    for name in ('fit','soft','strong','polish','satin','sole'):
        if name=='fit':
            v=before
        else:
            v=before+np.load(HERE/(name+'.npz'))['L']
        r=local_summary(local(v),local(before),g)
        assert r['floor_max_offset_mBU']==0. and r['flipped']==0
        result[name]=r
        print(name, r['moved'],r['changed_range_mBU'], r['arch_peak_mBU'],r['front_depth_peak_abs'])
    (HERE/'measure.json').write_text(json.dumps(result,indent=2)+'\n')
    records=['README.md','readback.py','sole.py','sole.npz','sole.json','sole_checks.json','refine_surface.py','polish.py','satin.py','measure.py','check_offsets.py',
             'local.json','measure.json','soft.npz','strong.npz','polish.npz','satin.npz',
             'polish.json','satin.json','strong_checks.json','soft_checks.json','polish_checks.json','satin_checks.json']
    paths=[W/'L.npz',W/'R.npz',W/'projection.npz',W/'fitL.npz',W/'fitR.npz',W/'shoes.npz',
           ROOT/'records/reference.npz',ROOT/'records/sock.npz',ROOT/'src/geometry.py',
           ROOT/'src/sock.py',*[HERE/name for name in records]]
    (HERE/'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT)}\n' for p in paths))


if __name__=='__main__':
    main()
