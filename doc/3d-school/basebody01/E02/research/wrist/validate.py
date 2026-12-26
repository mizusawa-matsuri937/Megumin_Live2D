"""Independent geometry and provenance checks for the two E02 wrist strips.

Tests the supplied E01 body shell before independent edits to the neck.
"""
from pathlib import Path
import json, sys
import ctypes as C
import subprocess
import tempfile
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'src'))
from wrist_join import OUT,ROOT,E1,W,TAU,frame,polar,local,world,edges,keys,unordered,mesh_quality,SHA,dump


def components(v,f):
    """Connected components on the graph induced by triangles."""
    alive=np.zeros(len(v),bool);alive[f]=True
    roots=np.arange(len(v),dtype='i4')
    active=f
    while True:
        old=roots.copy()
        x=roots[active]
        a,b,c=x.T
        mn=np.minimum(np.minimum(a,b),c)
        for p in x.T:
            cond=p>mn
            np.minimum.at(roots,p[cond],mn[cond])
        roots=roots[roots]
        if np.array_equal(roots,old):break
        x=roots[active]
        active=active[(x[:,0]!=x[:,1])|(x[:,0]!=x[:,2])]
    return np.unique(roots[alive]).size,int(alive.sum())


def topology(v,f):
    """Pair all half edges and check winding, singularities and Euler count."""
    n=len(v)
    assert f.min()>=0 and f.max()<n
    x=f.ravel();y=np.roll(f,-1,axis=1).ravel()
    assert not np.any(x==y)
    code=np.minimum(x,y).astype('i8')
    code*=n
    code+=np.maximum(x,y)
    code*=2
    code+=x>y
    code.sort()
    # Duplicated directed edge implies a fold or valence above 2.
    assert not np.any(code[1:]==code[:-1])
    match=(code[1:]==code[:-1]+1)&((code[1:]&1)==1)
    single=~(np.r_[False,match]|np.r_[match,False])
    border=code[single]
    nedge=len(code)-int(match.sum())
    del code,match,x,y,single
    a,b=(border//2)//n,(border//2)%n
    flip=(border&1)==1
    pairs=np.column_stack((np.where(flip,b,a),np.where(flip,a,b)))
    assert len(np.unique(pairs))==len(pairs)
    nc,nv=components(v,f)
    assert nc==1
    out=dict(vertices=nv,edges=nedge,triangles=len(f),components=nc,face_winding_conflicts=0,
             nonmanifold_edges=0,boundary_edges=len(border),chi=nv+len(f)-nedge)
    return pairs,out


def tri_engine():
    """A02 exact triangle pair distance routine, built in a transient E02 dir."""
    src=E1.parents[1]/'assembly02/research/collision/tri.cpp'
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        target=Path(d)/'wrist.dylib'
        subprocess.run(['clang++','-std=c++17','-O3','-dynamiclib',str(src),'-o',str(target)],check=True)
        lib=C.CDLL(str(target))
    p=C.c_void_p
    for name,args,ret in [('newbvh',[p,C.c_int,p,C.c_int],p),
                          ('checkbvh',[p,p,C.c_int,p,C.c_int,p],None),('freebvh',[p],None)]:
        fn=getattr(lib,name);fn.argtypes=args;fn.restype=ret
    def make(v,f):
        u,inv=np.unique(f,return_inverse=True)
        v=np.ascontiguousarray(v[u],'f8');f=np.ascontiguousarray(inv.reshape(-1,3),'i4')
        return lib.newbvh(v.ctypes.data,len(v),f.ctypes.data,len(f))
    def compare(left,right=None):
        a=make(*left)
        b=make(*right) if right is not None else a
        out=np.empty(18,'f8')
        try:lib.checkbvh(a,b,7 if right is None else 0,out.ctypes.data,0,None)
        finally:
            lib.freebvh(a)
            if right is not None:lib.freebvh(b)
        r=dict(contacts=int(out[0]),crossings=int(out[1]),tested_pairs=int(out[2]))
        if right is not None:r.update(min_distance_BU=out[3],first=out[6:9],second=out[9:12])
        return r
    return compare


def filter_box(v,f,lo,hi):
    masks=[]
    for i in range(0,len(f),160000):
        pts=v[f[i:i+160000]]
        masks.append(((pts.min(1)<=hi)&(pts.max(1)>=lo)).all(1))
    return f[np.concatenate(masks)]


def unit(v):
    return v / np.linalg.norm(v,axis=-1,keepdims=True)


def boundary_stats(v,f,marks):
    """Evaluate every interior edge where bridge meets either retained patch."""
    tri=v[f].astype('f8')
    n=unit(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]))
    e=edges(f)
    key=unordered(e,len(v))
    order=np.argsort(key)
    p=np.flatnonzero(np.diff(key[order])==0)
    i,j=order[p]//3,order[p+1]//3
    g=np.degrees(np.arccos(np.clip(np.einsum('ij,ij->i',n[i],n[j]),-1,1)))
    report={}
    for a,b,name in [(0,2,'forearm'),(1,2,'hand'),(2,2,'bridge'),(0,0,'forearm_context'),(1,1,'hand_context')]:
        t=np.sort(np.column_stack([marks[i],marks[j]]),axis=1)
        k=(t[:,0]==a)&(t[:,1]==b)
        if not k.any():continue
        report[name]=dict(edges=int(k.sum()),dihedral_deg_p50_p95_max=np.percentile(g[k],[50,95,100]))
    return report


def sections(v,f,d):
    """Exact radial support along rays in a wrist-normal section."""
    z=v[:,2]<=d
    m=z[f];hit=(m.any(1)&~m.all(1))
    inside=m[hit];f=f[hit]
    def p(cross):
        i,j=np.nonzero(cross)
        a=v[f[i,j]];b=v[f[i,(j+1)%3]]
        return a[:,:2]+(b[:,:2]-a[:,:2])*((d-a[:,2])/(b[:,2]-a[:,2]))[:,None]
    a=p(inside&~np.roll(inside,-1,axis=1))
    b=p(~inside&np.roll(inside,-1,axis=1))
    return a,b


def support(segments,phi):
    """Evaluate possibly non-star-shaped contours using each intersected segment."""
    from wrist_join import CENTER
    a,b=segments
    a=a-CENTER;b=b-CENTER
    dr=TAU/len(phi)
    u,v=np.arctan2(a[:,1],a[:,0]),np.arctan2(b[:,1],b[:,0])
    du=(v-u+np.pi)%TAU-np.pi
    start=np.floor((u+np.minimum(du,0))/dr).astype(int)
    end=np.ceil((u+np.maximum(du,0))/dr).astype(int)
    n=end-start+1
    i=np.repeat(np.arange(len(a)),n)
    j=(np.repeat(start-np.r_[0,np.cumsum(n)[:-1]],n)+np.arange(len(i)))%len(phi)
    q=np.column_stack((np.cos(phi[j]),np.sin(phi[j])))
    x=a[i];y=b[i]
    cross=lambda p,q:p[:,0]*q[:,1]-p[:,1]*q[:,0]
    det=cross(q,y-x)
    use=np.abs(det)>1e-18
    x,y,j,det,q=x[use],y[use],j[use],det[use],q[use]
    rho=cross(x,y)/det
    t=cross(x,q)/det
    ok=(rho>0)&(t>=-1e-10)&(t<=1.+1e-10)
    r=np.zeros(len(phi))
    np.maximum.at(r,j[ok],rho[ok])
    assert r.min()>5 and r.max()<22,(r.min(),r.max())
    return r


def profile(v,f,hv,hf,data,side):
    """Compare the union of the old nested parts to the connected silhouette."""
    lo,hi=31.9,38.3
    def near(v,f):
        o,A=frame(side)
        z=(v@A[:,2]-o@A[:,2])*1000
        k=(z>lo-.9)&(z<hi+.9)&(np.linalg.norm(v-o,axis=1)<.060)
        return k[f].any(1)
    bcond,hcond=near(v,f),near(hv,hf)
    old=np.vstack((f[bcond],hf[hcond]+len(v)))
    bidx=data['body_keep'];hidx=data['hand_keep']
    new=np.vstack((f[bidx[bcond[bidx]]],hf[hidx[hcond[hidx]]]+len(v),data['bridge_f']))
    combined=np.vstack([v,hv,data['bridge_v']])
    ids,remap=np.unique(np.vstack((old,new)),return_inverse=True)
    coords=local(combined[ids],side)
    orig,joined=np.split(remap.reshape(-1,3),[len(old)])
    phi=TAU*np.arange(1440)/1440
    stations=np.linspace(32.011,38.089,97)
    errors=[]
    for d in stations:
        orig_profile=support(sections(coords,orig,d),phi)
        new_profile=support(sections(coords,joined,d),phi)
        errors.append((new_profile-orig_profile)*.001)
    diff=np.array(errors);idx=np.unravel_index(np.argmax(abs(diff)),diff.shape)
    return dict(stations=len(stations),rays=len(phi),samples=diff.size,
                d_range_BU=stations[[0,-1]]*.001,
                abs_error_BU_p50_p95_max=np.percentile(abs(diff),[50,95,100]),
                worst_d_BU=stations[idx[0]]*.001, worst_azimuth_deg=np.degrees(phi[idx[1]]),
                signed_minmax_BU=[diff.min(),diff.max()],worst_projected_px_at_A03=abs(diff[idx])*2560/1.227)


def main():
    compare=tri_engine()
    c=np.load(W/'cage.npz')
    v,f=c['v'],c['f']
    da=np.load(OUT/'join_L.npz')
    fb=f[da['body_keep']]
    body_boundary,body_stats=topology(v,fb)
    assert body_stats['chi']==0
    print('body',body_stats,flush=True)
    report=dict(arm_shell=body_stats,hands={})
    for side in 'LR':
        p=np.load(OUT/f'join_{side}.npz')
        assert np.array_equal(p['body_keep'],da['body_keep'])
        h=np.load(W/f'Hand.{side}.npz')
        hv,hf=h['v'],h['f']
        fh=hf[p['hand_keep']]
        hand_boundary,hand_stats=topology(hv,fh)
        print(side,hand_stats,flush=True)
        assert hand_stats['chi']==1
        allv=np.vstack((v,hv,p['bridge_v']))
        band=p['bridge_f']
        border,bridge_stats=topology(allv,band)
        assert bridge_stats['chi']==0
        arm_ids=p['ring_indices'][:p['ring_offsets'][1]]
        hand_ids=p['ring_indices'][p['ring_offsets'][-2]:]-len(v)
        arm_edge=body_boundary[np.isin(body_boundary[:,0],arm_ids)]
        assert len(arm_edge)==len(arm_ids)
        assert np.array_equal(np.sort(hand_ids),np.sort(hand_boundary[:,0]))
        all_old=np.vstack((arm_edge,hand_boundary+len(v)))
        assert np.array_equal(np.sort(keys(all_old,len(allv))),np.sort(keys(border[:,::-1],len(allv))))
        assert np.max(h['tint'][hand_ids])==0
        lo=allv[band].min((0,1))-.0008
        hi=allv[band].max((0,1))+.0008
        a=filter_box(v,fb,lo,hi)
        b=filter_box(hv,fh,lo,hi)+len(v)
        fs=np.vstack((a,b,band))
        tag=np.repeat([0,1,2],[len(a),len(b),len(band)])
        collision=compare((allv,fs))
        assert collision['contacts']==0,collision
        hit=boundary_stats(allv,fs,tag)
        assert hit['forearm']['edges']==len(arm_ids) and hit['hand']['edges']==len(hand_ids)
        print(side,'contact',collision,'angles',hit,flush=True)
        delta=profile(v,f,hv,hf,p,side)
        print(side,'difference',delta,flush=True)
        hand_npz=np.load(E1/'work/hand.npz')
        G=hand_npz['G'].astype('f8')
        gm=hand_npz[side+'G'].astype('f8')
        G=(G@gm[:3,:3].T+gm[:3,3]).astype('f4')
        glove=compare((allv,band),(G,hand_npz['GF']))
        if side=='L':
            cuff=np.load(E1/'research/wrist/cuff.npz')
            sleeve=compare((allv,band),(cuff['V'],cuff['F']))
        else:sleeve=None
        report['hands'][side]=dict(arm_vertices_shared=len(arm_edge),hand_vertices_shared=len(hand_boundary),
                               hand=hand_stats,strip=bridge_stats,surface=mesh_quality(p,v,hv,side),
                               paired_edges=True,local_faces=len(fs),collision=collision,
                               dihedral=hit,silhouette_delta=delta,glove_clearance=glove,cuff_clearance=sleeve,
                               hand_tint_zero=True,source_vertex_hash=SHA(hv),source_face_hash=SHA(hf),
                               output_face_hash=SHA(band),output_vertex_hash=SHA(p['bridge_v']))
    solids=[body_stats]+[data[z] for data in report['hands'].values() for z in ('hand','strip')]
    twice_merged=sum(x['boundary_edges'] for x in solids)
    assert twice_merged%2==0
    total=dict(triangles=sum(x['triangles'] for x in solids),components=1,unpaired_boundary_edges=0,
               vertices=sum(x['vertices'] for x in solids)-twice_merged//2,
               edges=sum(x['edges'] for x in solids)-twice_merged//2)
    total['chi']=total['vertices']-total['edges']+total['triangles']
    assert total['chi']==2 and total['vertices']*2-4==total['triangles']
    report['with_original_upper_body']=total
    print(total,flush=True)
    dump('validation.json',report)


if __name__=='__main__':main()
