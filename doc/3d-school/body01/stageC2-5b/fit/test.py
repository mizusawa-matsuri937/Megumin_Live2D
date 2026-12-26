"""Check remapped carrier and hardware using the previous triangle audit."""
from carrier import *
import subprocess,tempfile,struct
def test(pack,host=None):
    if host is None:host=read_host()
    a=host
    o=pack;V=o['verts'];T=o['faces']
    # Crop old surfaces to the candidate's slightly expanded bounding box.
    n=len(T)
    old=a['t'][~np.isin(a['ids'],o['removed'])]
    oldp=(a['p']*.001).astype('f4')
    lo=V.min(0)-.004;hi=V.max(0)+.006
    sel=((oldp[old].max(1)>=lo)&(oldp[old].min(1)<=hi)).all(1)
    old=old[sel]
    start=[0,len(T),len(T)+len(old)]
    data=['patch','host']
    allv=[V,oldp];allt=[T,old+len(V)]
    for file in ['strap','frame','pin','tab']:
        p=D.parent/'belt'/(file+'.npz')
        if not p.is_file():continue
        f=np.load(p)
        t=f['faces'];v=f['verts']
        sel=((v[t].max(1)>=lo)&(v[t].min(1)<=hi)).all(1)
        t=t[sel];allt.append(t+sum(map(len,allv)));allv.append(v)
        start.append(start[-1]+len(t));data.append(file)
    xyz,mapping=weld(np.vstack(allv))
    tri=mapping[np.vstack(allt)]
    de,co,pr=edges(tri[:start[2]])
    incidence=pr%start[2]
    assert np.count_nonzero(incidence<n)==3*n
    assert np.count_nonzero((incidence.min(1)<n)&(incidence.max(1)>=n))==len(o['seam_local'])
    scaled=(xyz.astype('d')-[.0625,0,.6875])*2**31
    pos=np.rint(scaled).astype('i4')
    assert np.max(np.abs(pos))<2**29 and len(weld(pos)[0])==len(xyz)
    print("grid error",np.max(abs(pos-scaled))/2**31)
    with tempfile.TemporaryDirectory(dir=D)as tmpd:
        exe=Path(tmpd)/'sat'
        subprocess.run(['clang++','-O3','-std=c++17',str(D.parents[1]/'stageC2/geometry/triangle_audit.cpp'),'-o',str(exe)],check=True)
        payload=struct.pack('<II',len(pos),len(tri))+pos.tobytes()+tri.astype('<u4').tobytes()
        res=subprocess.run([str(exe)],input=payload,capture_output=True,check=True)
        counts=np.frombuffer(res.stdout,'<u8',15).reshape(5,3)
        print('total',counts[2:])
        offset=8*15;results={}
        for k in ('touch','coplanar','cross'):
            size=struct.unpack_from('<I',res.stdout,offset)[0];offset+=4
            pairs=np.frombuffer(res.stdout,'<u4',size*3,offset=offset).reshape(-1,3)
            offset+=size*12
            if size==0:continue
            z=np.searchsorted(start[1:],np.sort(pairs[:,:2],1),side='right')
            for i,ti in enumerate(data):
                for j,tj in enumerate(data[i:],i):
                    s=(z[:,0]==i)&(z[:,1]==j)
                    sel=pairs[s]
                    if not len(sel):continue
                    if i>1:continue
                    fids=sel[:,:2].min(axis=1)
                    pts=xyz[tri[fids]].mean(1)*1000
                    results[(ti,tj,k)]=sel
                    print(ti,tj,k,len(sel),'idx',fids.min(),fids.max(),'min',pts.min(0).round(3),'max',pts.max(0).round(3))
                    for b in [-1,1]:
                        m=pts[:,1]*b>0
                        if m.any():print(' ',b,len(pts[m]),'min',pts[m].min(0).round(3),'max',pts[m].max(0).round(3))
    return results
if __name__=='__main__':test(dict(np.load(D/'patch.npz')))
