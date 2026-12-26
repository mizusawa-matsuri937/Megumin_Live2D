"""Projected coverage between ear and nape. Sample horizontal plane intervals in X."""
from corridor import *
import hashlib

def create(v,f,x0,x1,z0,z1):
    m=((v[:,0]>=x0)[f].any(1)&(v[:,0]<=x1)[f].any(1)&(v[:,2]>=z0)[f].any(1)&(v[:,2]<=z1)[f].any(1))
    w,g=compact(v,f[m])
    low,high=w[g,2].min(1),w[g,2].max(1)
    def at(z):
        t=g[(low<=z)&(high>z)]
        return cut(w,t,2,z)[0]
    return at
def coverage(patch,H=.00005,locks=ROOT.parent/'locks'/'patch.npz'):
    v,f,hair=gather(locks)
    x0,x1,z0,z1=.024,.037,.966,.991
    hh=create(v,f,x0,x1,z0,z1)
    d=np.load(WORK/'body01.npz')
    w=substitute(d['v'],d['ids'],patch)
    bb=create(w,d['f'][d['mat']==22],x0,x1,z0,z1)
    rows=[];area=0
    for z in np.arange(z0+H*.5,z1,H):
        b,h=bb(z),hh(z)
        g=gaps(np.vstack((b,h)),x0,x1)
        if not g:continue
        area+=sum(b-a for a,b in g)*H
        for a,b in g:rows.append((a,b,z,b-a))
    stats={'patch_sha256':hashlib.file_digest(open(patch,'rb'),'sha256').hexdigest(),
           'axes':'x0 x1 z0 z1','study_window_BU':[x0,x1,z0,z1],'step_BU':H,
           'n_slices':int(round((z1-z0)/H)),'gap_count':len(rows),
           'projected_uncovered_area_BU2':float(area),'equivalent_neckL_pixels':area*(1536/.109)**2,
           'gap_max_width_BU':max((r[-1] for r in rows),default=0.)}
    if rows:
        stats['gap_xmin_xmax_zmin_zmax']=[min(r[0] for r in rows),max(r[1] for r in rows),min(r[2] for r in rows),max(r[2] for r in rows)]
        stats['max_gap_x0_x1_z_width']=max(rows,key=lambda q:q[-1])
    return stats
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--patch',type=Path,default=ROOT.parent/'neck'/'patch.npz')
    p.add_argument('--locks',type=Path,default=ROOT.parent/'locks'/'patch.npz')
    p.add_argument('--dst',type=Path,default=ROOT/'aperture.json')
    p.add_argument('--step',type=float,default=.00005)
    a=p.parse_args()
    stats=coverage(a.patch,a.step,a.locks)
    print(stats);a.dst.write_text(json.dumps(stats,indent=2)+'\n')

