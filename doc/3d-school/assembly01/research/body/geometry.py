"""Read only the assembly probe's world-space arrays. All measurements are in BU."""
from pathlib import Path
import json
import numpy as np
here = Path(__file__).resolve().parent
work = here.parents[1]/'work'
records = here.parents[1]/'records'

def sections(v,f,planes,axis=2):
    # Each row of t is a crossing triangle. Return the crossing of its
    # upward-oriented edge. A shared edge is traversed in both directions.
    out={}
    for plane in planes:
        x=float(plane)+1.31e-11
        mask=(v[:,axis]>x)[f]
        t=v[f[mask.any(axis=1)&~mask.all(axis=1)]].astype(float)
        a,b=t, np.roll(t,1,axis=1)
        edge=(a[:,:,axis]>x)&(b[:,:,axis]<x)
        a,b=a[edge],b[edge]
        pts=a+(x-a[:,axis])[:,None]*(b-a)/(b[:,axis]-a[:,axis])[:,None]
        out[plane]=dict(min=pts.min(axis=0).tolist(),max=pts.max(axis=0).tolist(),
                        span=np.ptp(pts,axis=0).tolist(),top=pts[pts[:,2].argmax()].tolist(),points=len(pts))
    return out

def measure():
    c=json.loads((records/'C26B.json').read_text())
    assert c['name'].startswith('01') and len(c['mesh'])==23
    frame=c['shots']['1']
    assert frame['type']=='ORTHO' and frame['shift_y']==0 and frame['shift_x']==0
    assert np.max(abs(np.array(frame['m'])[:3,1]-np.array([0,0,1])))<1e-6
    front=json.loads((here/'projected.json').read_text())['front']
    pix=frame['ortho_scale']/c['render']['resolution_y']
    zc=frame['m'][2][3]
    px_z=lambda y:zc+(c['render']['resolution_y']*.5-y)*pix
    h=np.load(work/'head_all.npy',mmap_mode='r')
    # Centre strip restricted to the front of the face. No lock tips or back hair.
    chin=h[(abs(h[:,1])<.04)&(h[:,0]>.15)&(h[:,2]>.3)]
    chin=chin[chin[:,2].argmin()].astype(float)
    H02=float(h[:,2].max())-chin[2]
    head_span=float(np.ptp(h[:,1]))
    a=np.load(work/'body01.npz')
    v,f,m=a['v'],a['f'],a['mat']
    close=f[np.all(v[f,2]>.853,axis=1)]
    yy=sections(v,close,[-.083,-.078,-.073,.073,.078,.083],axis=1)
    zz=sections(v,close,[.875,.880,.885,.890,.895,.900,.905,.910,.915,.920,.925,.930,.935,.940,.945,.947,.95,.955,.960,.965,.970,.975,.98])
    neck=sections(v,f[m==22],[.940,.945,.947,.95,.955,.96,.965,.97,.975,.98])
    limits={}
    for file in sorted(work.glob('body*.npz')):
        with np.load(file) as d:
            obj=str(d['name'])
            xyz=d['v'].astype(float)
            low,high=xyz.min(axis=0),xyz.max(axis=0)
            assert c['mesh'][obj]['file']==file.name
            if file.stem!='body01':
                assert abs(np.array(c['mesh'][obj]['bb'])-[low,high]).max()<1e-7
            limits[file.stem]=dict(name=obj,min=low.tolist(),max=high.tolist(),top=xyz[xyz[:,2].argmax()].tolist())
    # Use full-mesh source records for bounds of the lower body.
    bounds=np.array([obj['bb'] for obj in c['mesh'].values()])
    ground=float(bounds[:,0,2].min())
    assert abs(ground)<1.e-7
    lateral=np.mean([yy[-.078]['top'][2],yy[.078]['top'][2]])
    chest=np.mean([limits['body17'][k][2] for k in ['min','max']])
    z=np.array([px_z(y) for y in front['rows_px'].values()])-ground
    z[:2]=[lateral-ground,chest-ground]
    ref=5.631-np.array(front['from_crown_H'])
    H=np.dot(z,ref)/np.dot(ref,ref)
    loo=[(np.dot(z,ref)-z[i]*ref[i])/(np.dot(ref,ref)-ref[i]**2) for i in range(len(ref))]
    chin_z=ground+4.631*H
    kin=head_span*H/H02
    shawl=limits['body11']['max'][1]-limits['body11']['min'][1]
    return dict(camera=frame['name'],scale=frame['ortho_scale'],px_BU=pix,ground=ground,
                source_chin_xyz=chin.tolist(),source_H=H02,source_head_width=head_span,
                seven_point_z_BU=dict(zip(front['rows_px'],z)),fit_H=H,fit_H_leave_one_out=loo,
                residuals_BU=(z-H*ref).tolist(),uniform_scale=H/H02,fit_chin_z=chin_z,
                fit_top_z=chin_z+H,fit_lock_tip_z=chin_z-chin[2]*H/H02,
                fit_chin_to_tie_H=(chin_z-limits['body08']['max'][2])/H,
                fit_chin_to_shoulder_H=(chin_z-lateral)/H,fit_head_width=kin,
                pink_width_at_880=zz[.880]['span'][1],head_to_pink_at_880=kin/zz[.880]['span'][1],
                head_to_shawl=kin/shawl,shawl_width=shawl,
                shoulder_cuts=yy,torso_cuts=zz,neck_skin_cuts=neck,upper_bounds=limits)

if __name__=='__main__':
    result=measure()
    (here/'geometry.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if 'cuts' not in k and 'bounds' not in k},indent=2,ensure_ascii=False))
