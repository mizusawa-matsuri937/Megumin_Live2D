"""Measure 25 actual garment openings, not limits inferred from silhouettes."""
from pathlib import Path
import numpy as np,json,hashlib
from collections import defaultdict
here=Path(__file__).resolve().parent
E=here.parents[1]
E1=E.parent/'E01'

def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a).view(np.uint8)).hexdigest()

def border(f):
    x=np.vstack([f[:,[i,(i+1)%3]] for i in range(3)])
    edge,count=np.unique(np.sort(x,1),axis=0,return_counts=True)
    assert count.max()<=2
    return edge[count==1]

def cycles(edges):
    adj=defaultdict(set)
    for a,b in edges:
        adj[a].add(b);adj[b].add(a)
    assert all(len(u)==2 for u in adj.values())
    todo=set(adj); rings=[]
    while todo:
        init=min(todo)
        seq=[init];todo.remove(init)
        while True:
            a=sorted(adj[seq[-1]]&todo)
            if not a: break
            seq.append(a[0]);todo.remove(a[0])
        assert len(seq)>3 and init in adj[seq[-1]]
        rings.append(np.array(seq,'i'))
    return rings

def summary(P):
    return dict(points=len(P),center_BU=P.mean(0).tolist(),
       bounds_BU=[P.min(0).tolist(),P.max(0).tolist()],
       perimeter_BU=float(np.linalg.norm(np.roll(P,-1,axis=0)-P,axis=1).sum()))

def welt_groups(f):
    # Zone 2 is the stitched edge between facing and lining. There are six
    # disconnected annuli. Trace the two cycles of every physical strip.
    adj=defaultdict(set)
    for a,b,c in f:
        adj[a].update((b,c));adj[b].update((a,c));adj[c].update((a,b))
    todo=set(adj)
    while todo:
        stack=[min(todo)];todo.remove(stack[0]);seen=[]
        while stack:
            x=stack.pop();seen.append(x)
            new=adj[x]&todo;todo.difference_update(new);stack.extend(new)
        yield np.array(seen,'i')

def glove():
    src=np.load(E1/'work/hand.npz')
    v,f=src['G'],src['GF']
    g=np.load(E1.parents[1]/'body01/stageC2-4/records/glove.npz')
    assert np.array_equal(g['verts'],v) and np.array_equal(g['faces'],f)
    bound=f[g['zone']==2];groups=[]
    for ids in welt_groups(bound):
        patch=bound[np.isin(bound[:,0],ids)]
        loops=cycles(border(patch))
        assert len(loops)==2 and np.all(np.isin(patch,ids))
        centers=v[ids].mean(0)
        groups.append((float(v[ids,2].min())>.45,centers[1],ids,loops))
    assert len(groups)==6
    return src,v,f,g['zone'],sorted(groups,key=lambda q:q[:2])

def run():
    mesh=np.load(E1/'work/support_K.npz')
    support=json.loads((E1/'research/rig/coverage.json').read_text())['K']
    limits={}; opened={};srcs={};paths={}
    for k in ['shirt','shorts']:
        v=mesh[k+'_v'];f=mesh[k+'_f'];n=len(v)//2
        saved=next(x for x in support['evaluated'] if x['object']==k)
        assert digest(v)==saved['vertices_sha256'] and digest(f)==saved['faces_sha256']
        assert len(v)%2==0 and np.allclose(np.linalg.norm(v[:n]-v[n:],axis=1),.0012,atol=1e-7)
        inside=border(f[(f<n).all(1)]); other=border(f[(f>=n).all(1)])-n
        assert np.array_equal(inside,other)
        perimeters=cycles(inside)
        assert len(perimeters)==(4 if k=='shirt' else 3)
        for ring in perimeters:
            points=(v[ring]+v[ring+n])/2;x,y,z=points.mean(0)
            s='L' if y>0 else 'R'
            if k=='shirt':name='sleeve.'+s if abs(y)>.075 else 'neck' if z>.82 else 'hem'
            else:name='leg.'+s if abs(y)>.03 else 'belt'
            key=k+'.'+name
            assert name in support['pieces'][k]['openings']
            opened[key]=dict(method='细分 2 衣缘两侧对应点中线',sides=[summary(v[ring]),summary(v[ring+n])],**summary(points))
            paths[key]=points
            paths[key+".first"]=v[ring];paths[key+".second"]=v[ring+n]
        srcs[k]=dict(v=digest(v),f=digest(f))
    shoes=np.load(E1/'research/shoes/testmesh.npz')
    edges=np.load(here/'shoe_rims.npz')
    for side,key in [('L','L_Ankle1'),('R','R_Ankle9')]:
        v=shoes[key+'_v'];f=shoes[key+'_f'];z=v[:,2]
        srcs['sock.'+side]=dict(v=digest(v),f=digest(f))
        for fn,ref in [('top',z.max()),('bottom',z.min())]:
            extreme=np.abs(z-ref)<1e-7
            ed=np.vstack([f[:,[i,(i+1)%3]] for i in range(3)])
            ed=np.unique(np.sort(ed[extreme[ed].all(1)],axis=1),axis=0)
            loops=cycles(ed)
            assert len(loops)==1 and len(loops[0])==192
            name='sock.'+side+'.'+fn
            pts=v[loops[0]]
            paths[name]=pts
            opened[name]=dict(method='细分 1 袜筒罗口折返极值环',**summary(pts))
        limits['sock.'+side]=dict(bottom=float(z.min()),top=float(z.max()),inside=[float(z.min()+.006),float(z.max()-.006)])
        name='shoe.'+side
        last='L_Last2' if side=='L' else 'R_Last10'
        v,f=shoes[last+'_v'],shoes[last+'_f']
        srcs[name]=dict(v=digest(v),f=digest(f))
        loops=cycles(edges[side]);assert len(loops)==1
        pts=v[loops[0]];paths[name+'.collar']=pts
        opened[name+'.collar']=dict(method='鞋帮转入内衬前的控制环，跟踪至细分 1',**summary(pts))
        limits[name]=dict(min_collar_Z=float(pts[:,2].min()),max_collar_Z=float(pts[:,2].max()),
                              below=float(pts[:,2].min()-.008))
    src,v,f,zone,groups=glove()
    for side in 'LR':
        M=src[side+'G'].astype(float); scale=np.linalg.norm(M[:3,2])
        xyz=(v.astype(float)@M[:3,:3].T+M[:3,3]).astype('f')
        name='glove.'+side
        srcs[name]=dict(v=digest(xyz),f=digest(f[:,[0,2,1]] if side=='L' else f),zone=digest(zone))
        lo,hi=-100.,100.
        for digit,(_,_,indices,loops) in zip(['little','ring','middle','index','thumb','wrist_back'],groups):
            key=name+'.'+digit
            pp=xyz[indices]
            for j,ring in enumerate(loops):paths[key+'.'+str(j)]=xyz[ring]
            zz=v[indices,2]
            opened[key]=dict(method='G02 包边分区，双边均闭环',points=len(indices),
                 center_BU=pp.mean(0).tolist(),bounds_BU=[pp.min(0).tolist(),pp.max(0).tolist()],
                 sides=[summary(xyz[r]) for r in loops],local_axial_range=[float(zz.min()),float(zz.max())])
            if digit=='wrist_back':hi=float(zz.min())
            else:lo=max(lo,float(zz.max()))
        assert lo<hi
        limits[name]=dict(matrix=M.tolist(),no_opening_local_z=[lo,hi],scale_BU=float(scale),
                inside=[lo+.004/scale,hi-.004/scale])
    assert len(opened)==25
    payload=dict(openings=opened,limits=limits,source_hashes=srcs,count=len(opened),
         note='衣物开口在封闭实体上沿翻边追踪。面积通过区域映射及深度法另测。')
    (here/'openings.json').write_text(json.dumps(payload,indent=2,ensure_ascii=False)+'\n')
    np.savez_compressed(here/'edges.npz',**paths)
    print('openings',len(opened))
    for k,o in opened.items():
        print(k,o['points'],[round(s['perimeter_BU'],6) for s in o.get('sides',[])] or round(o['perimeter_BU'],6))
    print(limits['glove.L']['inside'],limits['sock.L'],limits['shoe.L'])
if __name__=='__main__':run()
