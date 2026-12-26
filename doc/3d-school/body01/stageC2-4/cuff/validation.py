"""Cuff geometry validation on C01 and installed H02-S wrist transforms."""
import sys
sys.dont_write_bytecode=True
from prepare import *
import struct,subprocess,tempfile
sys.path.insert(0,str(D.parent/'fit'))
import fit

def ptmin(projected):
    # radial lower bound on the entire projected triangle including edges
    q=projected
    d=q[:,[1,2,0]]-q
    aa=(q*d).sum(2);bb=(d*d).sum(2)
    t=np.clip(-aa/np.maximum(bb,1e-30),0,1)
    r=np.linalg.norm(q+t[:,:,None]*d,axis=2).min(1)
    orient=q[:,:,0]*d[:,:,1]-q[:,:,1]*d[:,:,0]
    r[(orient>0).all(1)|(orient<0).all(1)]=0
    return r

def candidates(points,faces,lo,hi):
    ids=[]
    for i in range(0,len(faces),180000):
        f=faces[i:i+180000]
        sel=np.arange(len(f))
        for a in (1,2,0):
            xyz=points[:,a][f[sel]]
            sel=sel[(xyz.min(1)<=hi[a])&(xyz.max(1)>=lo[a])]
        ids.extend((i+sel).tolist())
    return faces[np.asarray(ids,int)]
def oriented(a,b):
    return (a.astype(np.int64)<<32)|b

def main():
    pack=np.load(D/'candidate.npz' if (D/'candidate.npz').exists() else D/'body.npz')
    p,f=load();keep=pack['keep']
    assert keep.ndim==1 and keep.dtype==np.int32 and np.all(np.diff(keep)>0)
    assert np.all((keep>=0)&(keep<len(f)))
    v=pack['verts'];t=pack['faces']
    assert v.dtype==np.float32 and t.dtype==np.int32
    assert np.isfinite(v).all()
    assert np.array_equal(v[pack['seam_local']],p[pack['seam_original']].astype('f4'))
    stats=dict(kept=len(keep),removed=len(f)-len(keep),patch_verts=len(v),patch_faces=len(t),C01_sha256=A['source_sha256'])
    hand,hf,_=fit.read_h()
    fit_file=D.parent/'fit'/'placement.json'
    fitj=json.loads(fit_file.read_text())
    stats.update(placement_sha256=hashlib.sha256(fit_file.read_bytes()).hexdigest())
    with tempfile.TemporaryDirectory(dir=D) as tmp:
        exe=Path(tmp)/'sat'
        subprocess.run(['clang++','-std=c++17','-O3',str(OLD/'geometry/triangle_audit.cpp'),'-o',str(exe)],check=True)
        for j,(v0,v1,f0,f1)in enumerate(pack['ranges']):
            side=2*j-1;key='R'if side<0 else 'L'
            a=A['right' if side<0 else 'left']
            o=np.asarray(a['origin'])
            n=unit([-.122,-side*.375,.915]);u=unit([1.,0.,0.]-n*n[0])
            mat=np.array([u,np.cross(n,u),n])
            w=v[v0:v1].astype(float)
            tri=t[f0:f1]-v0
            assert np.all((tri>=0)&(tri<len(w)))
            q=(w-o)@mat.T
            seam=pack['seam_local']
            si=np.nonzero((seam>=v0)&(seam<v1))[0]
            loop=seam[si]-v0
            order=pack['seam_original'][si]
            other=pack['seam_next_original'][si]
            assert np.array_equal(p[np.roll(order,-1)],p[other])
            # All original candidate triangles overlapping the patch's padded box.
            orig=candidates(p,f[keep],w.min(0)-.003,w.max(0)+.003)
            old=np.unique(orig)
            xyz,index=weld(np.vstack((w,p[old].astype('f4'))))
            whole=index[np.vstack((tri,len(w)+np.searchsorted(old,orig)))]
            keep_exact=(whole[:,0]!=whole[:,1])&(whole[:,1]!=whole[:,2])&(whole[:,0]!=whole[:,2])
            assert keep_exact[:len(tri)].all()
            whole=whole[keep_exact]
            directed,code,pairs=edges(whole)
            adjacency=pairs%len(whole)
            joints=adjacency[(adjacency.min(1)<len(tri))&(adjacency.max(1)>=len(tri))]
            assert len(joints)==len(loop)
            assert np.count_nonzero(adjacency<len(tri))==len(tri)*3
            # Check for nontrivial contacts, coplanar overlap and crossings at a 2^-30 BU grid.
            scaled=(xyz-np.array([.03125,.1875*side,.625]))*2**30
            grid=np.rint(scaled).astype('<i4')
            error=np.max(abs(grid-scaled))/2**30
            assert abs(grid.astype(float)).max()<(1<<29)
            assert len(weld(grid)[0])==len(xyz)
            args=struct.pack('<II',len(grid),len(whole))+grid.tobytes()+whole.astype('<u4').tobytes()
            res=subprocess.run([str(exe)],input=args,capture_output=True,check=True)
            counts=np.frombuffer(res.stdout,'<u8',15).reshape(5,3)
            assert counts[2:].sum()==0,(key,counts)
            # Fit actual H02-S transforms. The radial maximum on each hand triangle occurs at a vertex.
            M=np.asarray(fitj[key]['matrix'])
            hp=hand@M[:3,:3].T+M[:3,3]
            h=(hp-o)@mat.T
            near=candidates(p,f[keep],hp.min(0)-.016,hp.max(0)+.016)
            qNear=(p-o)@mat.T
            slab=np.vstack([qNear[near],q[tri]])
            early=-.018;late=.064
            # All forearm triangles with any point at s >= early.
            m=h[:,2]>=early
            hs=np.unique(hf[m[hf].any(axis=1)])
            rmax=np.linalg.norm(h[hs,:2],axis=1).max()
            # All sleeve triangles with any point at s <= late.
            ss=slab[slab[:,:,2].min(axis=1)<=late]
            rmin=ptmin(ss[:,:,:2]).min()
            bounds=[.016,slab[:,:,2].min()-early,late-h[:,2].max(),rmin-rmax]
            print(key,'s',slab[:,:,2].min(),h[:,2].max(),'rmax',rmax,'rmin',rmin,'lower bound',min(bounds),'UVsplit',np.count_nonzero(np.roll(order,-1)!=other),'SAT err',error)
            assert min(bounds)>.003
            stats[key]=dict(
                frame_UVN=mat.tolist(),origin=o.tolist(),
                seam_edges=len(loop),seam_s=[float(q[loop,2].min()),float(q[loop,2].max())],
                removed_faces=int(np.count_nonzero(side*p[f[np.setdiff1d(np.arange(len(f)),keep),0],1]>0)),
                vertices=len(w),faces=len(tri),closed_s=float(q[:,2].max()),
                uv_boundary_vertex_splits=int(np.count_nonzero(np.roll(order,-1)!=other)),
                sat_grid_error_BU=float(error),tested_faces=len(whole),self_and_retained_intersections=int(counts[2:].sum()),
                fit_max_s=float(h[:,2].max()),collar_first_s=float(slab[:,:,2].min()),
                early_s=early,late_s=late,hand_max_radius=float(rmax),wall_min_radius=float(rmin),
                conservative_minimum_separation=float(min(bounds)))
    (D/'validation.json').write_text(json.dumps(stats,indent=2)+'\n')
if __name__=='__main__':main()
