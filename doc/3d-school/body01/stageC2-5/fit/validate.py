"""Read-only numerical QA of the four transition strips in native C01 coordinates."""
from bridge import *
import subprocess,tempfile,struct

def select(p,f,lo,hi):
    f=f[(p[:,2][f].min(1)<=hi[2])&(p[:,2][f].max(1)>=lo[2])]
    f=f[(p[:,1][f].min(1)<=hi[1])&(p[:,1][f].max(1)>=lo[1])]
    used,mapping=np.unique(f,return_inverse=True)
    return p[used].astype('f4'),mapping.reshape(-1,3)
def audit(exe,v,t,p,f,cp,ct):
    v=v.astype(float)
    lo=v.min(0)-.002;hi=v.max(0)+.002
    a,b=select(p,f,lo,hi)
    c,d=select(cp,ct,lo,hi)
    xyz,idx=weld(np.vstack([v,a,c]))
    allf=idx[np.vstack([t,len(v)+b,len(v)+len(a)+d])]
    active=(allf[:,0]!=allf[:,1])&(allf[:,0]!=allf[:,2])&(allf[:,1]!=allf[:,2])
    assert active[:len(t)].all()
    tri=allf[active]
    directed,code,pairs=edges(tri)
    incidence=pairs%len(tri)
    assert np.count_nonzero(incidence<len(t))==len(t)*3
    n=np.count_nonzero((incidence.min(1)<len(t))&(incidence.max(1)>=len(t)))
    assert n==len(v)*2-len(t)
    va,vb,vc=xyz[tri].transpose(1,0,2)
    nn=norm(np.cross(vb-va,vc-va))
    values=(nn[incidence[:,0]]*nn[incidence[:,1]]).sum(axis=1)
    selected=incidence.min(1)<len(t)
    angles=np.rad2deg(np.arccos(np.clip(values[selected],-1,1)))
    arg=incidence[selected][angles.argmax()]
    w=xyz[tri[arg]].reshape(-1,3).mean(0)
    print('counts',len(v),len(t),n,'angle incl seam',angles.max(),w)
    # Grid test at 2^-30 BU. Near-zero coordinates may change by < 5e-10 BU.
    vals=(xyz-np.array([0.,0.,.75]))*2**30
    grid=np.rint(vals).astype('i4')
    assert np.max(abs(grid))<2**29 and len(weld(grid)[0])==len(xyz)
    stream=struct.pack('<II',len(xyz),len(tri))+grid.astype('<i4').tobytes()+tri.astype('<u4').tobytes()
    ans=subprocess.run([str(exe)],input=stream,capture_output=True,check=True)
    counters=np.frombuffer(ans.stdout,'<u8',15).reshape(5,3)
    hits=[];offset=8*15
    for key in ('touch','coplanar','cross'):
        count=struct.unpack_from('<I',ans.stdout,offset)[0];offset+=4
        sample=np.frombuffer(ans.stdout,'<u4',count*3,offset=offset).reshape(-1,3)
        offset+=count*12
        for i,j,s in sample:
            if min(i,j)<len(t):hits.append([key,int(i),int(j),int(s)])
    print('all SAT',counters[2:].sum(),'new',len(hits),hits[:4])
    return dict(vertices=len(v),triangles=len(t),joints=int(n),checks_against=len(tri)-len(t),angle_all_quantiles_deg=np.quantile(angles,[0,.5,.95,.99,1]).tolist(),sat_grid_error=float(np.max(abs(grid-vals))/2**30),contacts=hits)
def verify(trial=False):
    cf=D/('cut_trial.npz'if trial else'cut.npz')
    bf=D/('trial.npz'if trial else'bridge.npz')
    coref=D.parent/'records/core.npz'
    cut=dict(np.load(cf));b=dict(np.load(bf));core=dict(np.load(coref))
    p,f,_,_=read();cp=core['verts'];ct=core['faces']
    keep=np.ones(len(f),bool);keep[cut['removed']]=False
    upper=(p[:,2]>.697)&(p[:,2]<.964)
    oldf=f[keep&upper[f].any(axis=1)]
    assert np.array_equal(b['verts'][b['old_local']],p[b['old_original']].astype('f4'))
    assert np.array_equal(b['verts'][b['core_local']],cp[b['core_original']])
    assert np.all(np.isin(b['old_original'],oldf))
    assert np.all(np.isin(b['core_original'],ct))
    assert np.all(np.isin(cut['removed'],np.load(D.parents[1]/'stageC2-4/cuff/body.npz')['keep']))
    tex=b['uv']
    area=(tex[:,1,0]-tex[:,0,0])*(tex[:,2,1]-tex[:,0,1])-(tex[:,2,0]-tex[:,0,0])*(tex[:,1,1]-tex[:,0,1])
    assert np.min(area)>0
    out=dict(sha256={k:hashlib.sha256(u.read_bytes()).hexdigest()for k,u in [('cut',cf),('bridge',bf),('core',coref)]},minimum_uv_area=float(area.min()*.5),removed=len(cut['removed']),added=len(b['faces']),old_endpoints=len(b['old_local']),new_endpoints=len(b['core_local']))
    with tempfile.TemporaryDirectory(dir=D)as tmp:
        exe=Path(tmp)/'check'
        subprocess.run(['clang++','-std=c++17','-O3',str(D.parents[1]/'stageC2/geometry/triangle_audit.cpp'),'-o',str(exe)],check=True)
        for key,(v0,v1,f0,f1) in zip(LOOPS,b['ranges']):
            print(key)
            out[key]=audit(exe,b['verts'][v0:v1],b['faces'][f0:f1]-v0,p,oldf,cp,ct)
            assert not out[key]['contacts']
    (D/'checks.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':verify('--trial'in sys.argv)
