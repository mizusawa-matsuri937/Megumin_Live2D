"""Recover the actual skin-skin intersection chain to check closure in 3D."""
from run import *
from collections import defaultdict,Counter
from verify import PATCH

def cross_edges(edges,polys):
    u,v,w=polys.transpose(1,0,2)
    n=np.cross(v-u,w-u)
    a=edges
    b=edges[:,[1,2,0]]
    a0=((a-u[:,None])*n[:,None]).sum(-1)
    b0=a0[:,[1,2,0]]
    i,j=np.nonzero(a0*b0<0)
    k=(a0[i,j]/(a0[i,j]-b0[i,j]))[:,None]
    q=a[i,j]+k*(b[i,j]-a[i,j])
    p=polys[i]
    r=p[:,[1,2,0]]
    t=np.cross(r-p,q[:,None]-p)
    test=((t*n[i,None]).sum(-1)>=-1.e-12*(n[i]**2).sum(-1)[:,None]).all(1)
    return i[test],q[test]

def seam(data):
    m=np.asarray(data['matrix'])
    h=np.load(WORK/'head.npz')
    b=np.load(WORK/'body01.npz')
    vi,fi=compact(h['v'].astype('f8'),h['f'][np.load(WORK/'head_hair.npy')<=.5])
    vj,fj=compact(substitute(b['v'],b['ids'],PATCH).astype('f8'),b['f'][b['mat']==22])
    a=Mesh(vi,fi);a.pose(m)
    r,pairs=a.check(Mesh(vj,fj),contact_cap=20000)
    assert len(pairs)==r['contacts']==data['static']['face']['neck']['contacts']
    t0=vi[fi[pairs[:,0].astype(int)]]@m[:3,:3].T+m[:3,3]
    t1=vj[fj[pairs[:,1].astype(int)]]
    pts=defaultdict(dict)
    for a,b in [(t0,t1),(t1,t0)]:
        idx,p=cross_edges(a,b)
        for i,x in zip(idx,p):pts[i][tuple(np.rint(x*1.e10).astype(int))]=x
    assert len(pts)==len(pairs)
    assert all(len(t)==2 for t in pts.values())
    seen={}
    adj=defaultdict(set)
    for t in pts.values():
        a,b=t
        adj[a].add(b);adj[b].add(a)
        seen.update(t)
    deg=Counter(map(len,adj.values()))
    info={'pairs':len(pairs),'points':len(seen),'degree_histogram':dict(deg),'loops':[]}
    assert set(deg)=={2}
    todo=set(adj)
    while todo:
        point=first=min(todo)
        path=[]
        while point in todo:
            todo.remove(point)
            path.append(seen[point])
            nexts=sorted(adj[point]&todo)
            if not nexts:break
            point=nexts[0]
        assert first in adj[point]
        path=np.array(path)
        per=np.linalg.norm(np.roll(path,1,axis=0)-path,axis=1)
        info['loops'].append(dict(vertices=len(path),length_BU=float(per.sum()),min_xyz=path.min(0).tolist(),max_xyz=path.max(0).tolist()))
    return info
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('json',type=Path,nargs='?',default=ROOT/'final.json')
    p.add_argument('--neck',type=Path,default=PATCH)
    p.add_argument('--out',type=Path,default=ROOT/'seam.json')
    args=p.parse_args()
    PATCH=args.neck
    r=seam(json.loads(args.json.read_text()))
    args.out.write_text(json.dumps(r,indent=2)+'\n')
    print(r)
