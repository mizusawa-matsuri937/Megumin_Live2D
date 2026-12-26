"""Evaluate the cut-strip tangent, while holding both end loops and the socket contact fixed."""
from pathlib import Path
import sys,json,hashlib
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'src'))
import neck as n
from hair_check import _geom,_seam


def fair(v,f):
    """Hermite interpolation in world polar sections, anchored to the original A03 cut and its tangent."""
    out=v.astype('d').copy()
    def at(z):
        return np.flatnonzero(v[:,2]==np.float32(z))
    a=at(.93628)
    b=at(.93658)
    end=at(n.CUT)
    th=n.ang(v[b,:2]-n.CX)
    top=n.rays(v[end,:2]-n.CX,th)
    mid=np.linalg.norm(v[b,:2]-n.CX,axis=1)
    low=np.linalg.norm(v[a,:2]-n.CX,axis=1)
    za,zb,zc=[float(v[idx[0],2]) for idx in (a,b,end)]
    dz=zc-zb
    d0=(mid-low)/(zb-za)
    # Use the inherited surface immediately above the cut. The finite
    # differences do not depend on the lower extension being tested.
    dx=np.array([.00016,.00031,.00046])
    dr=np.stack([(n.rays(n.section(out,f,zc+h)-n.CX,th)-top)/h for h in dx],0)
    d1=dr.mean(0)
    levels=np.unique(v[(v[:,2]>np.float32(.93658))&(v[:,2]<np.float32(n.CUT)),2])
    for z in levels:
        i=at(z)
        assert len(i)==len(th)
        u=(float(z)-zb)/dz
        rho=(1.-u)**2*((1.+2.*u)*mid+u*dz*d0)+u*u*((3.-2.*u)*top-(1.-u)*dz*d1)
        out[i,:2]=n.CX+n.polar(th)*rho[:,None]
    return out.astype('f')


def dihedrals(v,f):
    v=v.astype('d')
    p,q,r=v[f].transpose(1,0,2)
    nrm=np.cross(q-p,r-p)
    nrm/=np.linalg.norm(nrm,axis=1)[:,None]
    e=np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
    take=np.flatnonzero((v[e[:,0],2]>.9365)&(v[e[:,0],2]<=n.CUT)&(v[e[:,1],2]==v[e[:,0],2]))
    e=e[take]
    g=np.argsort(e.min(1).astype(np.int64)*len(v)+e.max(1))
    j,k=g.reshape(-1,2).T
    assert (e[j]==e[k][:,::-1]).all()
    cos=np.clip((nrm[take[j]%len(f)]*nrm[take[k]%len(f)]).sum(1),-1.,1.)
    angles=np.rad2deg(np.arccos(cos))
    z=v[e[j,0],2]
    return {str(round(x,7)):np.percentile(angles[z==x],[50,95,100]).tolist() for x in np.unique(z)}


def main():
    lib=_geom()
    p=HERE/'socket.npz'
    src=np.load(p)
    v,f=src['V'],src['F']
    w=fair(v,f)
    movement=np.linalg.norm(v.astype('d')-w.astype('d'),axis=1)
    diff=movement>0
    report=dict(before=dihedrals(v,f),after=dihedrals(w,f),moved=int(diff.sum()),
                moved_z=np.percentile(v[diff,2],[0,100]).tolist(),
                delta_BU_median_p95_max=np.percentile(movement[diff],[50,95,100]).tolist())
    report['validation']=n.report_socket(w,f,lib)
    print('Before',report['before'])
    print('After',report['after'])
    print('Motion',report['moved'],report['moved_z'],report['delta_BU_median_p95_max'])
    for variant in 'KS':
        data=np.load(n.ROOT/f'work/support_{variant}.npz')
        b=data['body_v']
        t=data['body_f']
        check=n.interface(w,f,b,t[b[t,2].max(1)>.931],lib,_seam)
        obj=lib.Mesh(w,f);cloth=lib.Mesh(data['shirt_v'],data['shirt_f'])
        check['shirt']=obj.check(cloth)
        print(variant,check['loops'],check['shirt']['distance_BU'])
        assert check['loops']['single_loop'] and check['shirt']['contacts']==0
        report[variant]=check
    dst=HERE/'socket_tangent.npz'
    np.savez_compressed(dst,V=w,F=f,rings=src['rings'])
    report['sha256']=hashlib.sha256(dst.read_bytes()).hexdigest()
    (HERE/'tangent.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
