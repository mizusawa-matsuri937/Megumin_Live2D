"""Select and cut four closed cycles of existing C01 mesh edges. No original geometry is edited."""
from source import *
import heapq
TAU=np.pi*2
LOOPS={
    'torso':(.7035,.0363,-.0003,.083),
    'R':(.772,.0276,-.1211,.0375),
    'L':(.772,.0275,.1206,.0375),
    'neck':(.9565,.0452,.0001,.026)}
def weld(p):
    order=np.lexsort(p.T)
    first=np.r_[True,(p[order[1:]]!=p[order[:-1]]).any(1)]
    w=np.empty(len(p),np.int32)
    w[order]=first.cumsum()-1
    return p[order[first]],w
def edges(t):
    directed=np.concatenate((t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]))
    lo=directed.min(axis=1).astype('int64');hi=directed.max(axis=1)
    code=(lo<<32)|hi
    order=code.argsort()
    eq=(code[order[1:]]==code[order[:-1]])
    assert not (eq[:-1]&eq[1:]).any()
    start=np.flatnonzero(eq)
    pair=np.stack((order[start],order[start+1]),axis=1)
    assert np.all(directed[pair[:,0]]==directed[pair[:,1],::-1])
    return directed,code,pair

def path(p,edge,cycle):
    z,x,y,rmax=LOOPS[cycle]
    d=np.abs(p[:,2]-z)
    sel=(d<.00235)&(p[:,0]>=x-rmax)&(p[:,0]<=x+rmax)&(p[:,1]>=y-rmax)&(p[:,1]<=y+rmax)
    if cycle=='neck':sel&=p[:,2]>.95555
    a,b=edge[sel[edge[:,0]]&sel[edge[:,1]]].T
    ids=np.unique(np.r_[a,b])
    phase=np.full(len(p),np.nan)
    phase[ids]=np.arctan2(p[ids,1]-y,p[ids,0]-x)
    radius=np.hypot(p[ids,0]-x,p[ids,1]-y)
    ok=ids[(radius<rmax)&(radius>rmax*.4)]
    candidates=ok[np.abs(np.abs(phase[ok])-np.pi)<.06]
    costs=d[candidates]+np.abs(np.abs(phase[candidates])-np.pi)*.002
    candidates=candidates[costs.argsort()]
    lens=np.linalg.norm(p[a]-p[b],axis=1)
    dz=np.abs(p[a,2]-p[b,2])
    xy=np.linalg.norm(p[a,:2]-p[b,:2],axis=1)
    cost=lens*(1+(.5*((d[a]/.00066)**2+(d[b]/.00066)**2))+.3*(dz/np.maximum(xy,.00008))**2+.10*(dz/.00038)**2)
    graph={}
    for i,j,c in zip(a.tolist(),b.tolist(),cost.tolist()):
        angular=phase[j]-phase[i]
        offset=1 if angular< -np.pi else (-1 if angular>np.pi else 0)
        mid=(p[i]+p[j])*.5
        step=np.linalg.norm(p[i,:2]-p[j,:2])
        slope=abs(p[i,2]-p[j,2])/max(step,.00004)
        advance=(angular+offset*TAU)*np.hypot(mid[0]-x,mid[1]-y)
        allow_fold=cycle=='torso' and mid[0]>.071 and .032<abs(mid[1])<.0435
        # Avoid short backwards-facing steps in the rear left sleeve fold.
        if cycle=='L' and mid[0]<-.003 and abs(mid[1]-.1215)<.002 and (slope>1.25 or step<.0002):continue
        if cycle=='torso' and (slope>1.5 or step<.00012):continue
        if allow_fold or advance>0.000083:graph.setdefault(i,[]).append((j,c*(1+.3*slope*slope),offset))
        if allow_fold or advance<-.000083:graph.setdefault(j,[]).append((i,c*(1+.3*slope*slope),-offset))
    best=None
    for k in candidates[:7]:
        start=(int(k),0);goal=(int(k),1)
        queue=[(0,start)];dist={start:0};prev={}
        while queue:
            g,i=heapq.heappop(queue)
            if best is not None and g>=best[0]:break
            if i==goal:
                points=[]
                while i!=start:
                    i=prev[i];points.append(i[0])
                best=(g,np.asarray(points[::-1],'i4'))
                break
            if g!=dist[i]:continue
            for j,c,offset in graph.get(i[0],[]):
                m=i[1]+offset
                if m< -1 or m>2:continue
                t=(j,m)
                if g+c<dist.get(t,np.inf):
                    dist[t]=g+c;prev[t]=i;heapq.heappush(queue,(g+c,t))
    assert best is not None,cycle
    loop=best[1]
    assert len(np.unique(loop))==len(loop)
    points=p[loop]
    normal=np.cross(points,np.roll(points,-1,axis=0)).sum(axis=0)/2
    assert normal[-1]>0
    print(cycle,len(loop),points.min(0),points.max(0),normal,flush=True)
    return loop

def run():
    p,f,uv,image=read()
    valid=(p[:,2]>.679)&(p[:,2]<.973)
    chosen=np.flatnonzero(valid[f[:,0]]|valid[f[:,1]]|valid[f[:,2]])
    selected=f[chosen]
    all_vertices=np.unique(selected)
    pos,local=weld(p[all_vertices])
    remap=np.empty(len(p),dtype='i4')
    remap[all_vertices]=local
    t=remap[selected]
    ok=(t[:,0]!=t[:,1])&(t[:,0]!=t[:,2])&(t[:,2]!=t[:,1])
    flat_ids=chosen[~ok]
    flat_t=t[~ok]
    orig=chosen[ok]
    t=t[ok]
    directed,code,pairs=edges(t)
    cut_mask=np.zeros(len(pairs),bool)
    starts=[];ends=[];ls=[];out={};meta={}
    representative=directed[pairs[:,0]]
    for name in LOOPS:
        loop=path(pos,representative,name)
        lv=np.roll(loop,-1)
        bars=(np.minimum(loop,lv).astype(np.int64)<<32)|np.maximum(loop,lv)
        pairidx=np.searchsorted(code[pairs[:,0]],bars)
        assert np.array_equal(code[pairs[pairidx,0]],bars)
        assert not cut_mask[pairidx].any()
        cut_mask[pairidx]=True
        hits=pairs[pairidx]
        # CCW viewed from above. Follows upper outward surface's bottom boundary.
        desired=(lv if name=='neck' else loop)
        to_remove=(directed[hits[:,0],0]!=desired).astype(int)
        old=hits[np.arange(len(loop)),1-to_remove]
        new=hits[np.arange(len(loop)),to_remove]
        assert np.array_equal(directed[new,0],desired)
        old_face=orig[old%len(t)]
        old_column=(old//len(t)+(name!='neck'))%3
        old_index=f[old_face,old_column]
        assert np.array_equal(p[old_index],pos[loop])
        starts.append(new%len(t));ends.append(old%len(t));ls.append(loop)
        out[name]=p[old_index].astype('f4')
        out[name+'_indices']=old_index.astype('i4')
        out[name+'_kept_faces']=old_face.astype('i4')
        out[name+'_removed_faces']=orig[new%len(t)].astype('i4')
        sample=(uv[old_index]%1*4096).astype('i4')
        out[name+'_rgb']=image[sample[:,1],sample[:,0]]
        v=p[old_index]
        meta[name]={'count':len(v),'min':v.min(0).tolist(),'max':v.max(0).tolist(),'avg':v.mean(0).tolist(),'length':float(np.linalg.norm(v-np.roll(v,1,axis=0),axis=1).sum()),'z_std':float(np.std(v[:,2]))}
    adj=np.full(len(directed),-1,dtype='i4')
    rest=pairs[~cut_mask]
    adj[rest[:,0]]=rest[:,1]%len(t);adj[rest[:,1]]=rest[:,0]%len(t)
    adj=adj.reshape((3,-1)).T
    removed=np.zeros(len(t),bool);front=np.unique(starts[0])
    while len(front):
        removed[front]=True
        adjrow=adj[front].ravel()
        front=np.unique(adjrow[(adjrow>=0)&(~removed[adjrow])])
    assert removed[np.concatenate(starts)].all()
    assert not removed[np.concatenate(ends)].any()
    inside=np.flatnonzero(removed)
    uniqrm=np.unique(t[inside])
    uniqkept=np.unique(t[~removed])
    assert np.array_equal(np.intersect1d(uniqrm,uniqkept),np.sort(np.concatenate(ls)))
    selected_flat=flat_ids[np.isin(flat_t,uniqrm).all(1)]
    rm=np.sort(np.r_[orig[inside],selected_flat]).astype('i4')
    assert np.unique(rm).size==len(rm)
    assert pos[uniqrm,2].min()>.701 and pos[uniqrm,2].max()<.959
    assert not np.isin(np.concatenate([out[k+'_kept_faces'] for k in LOOPS]),rm).any()
    meta.update(removed=len(rm),nonflat=int(removed.sum()),flat=len(selected_flat),idx_base=0,winding='all CCW in XY looking down +Z. Retained boundary directions are CW torso,R,L and CCW neck.')
    print('removed',len(rm),'flat',len(selected_flat),'bbox',pos[uniqrm].min(0),pos[uniqrm].max(0))
    out['removed']=rm
    with (D/'cut.tmp').open('wb')as file:np.savez_compressed(file,**out)
    (D/'cut.tmp').replace(D/'cut_trial.npz')
    (D/'cut_trial.json').write_text(json.dumps(meta,indent=2)+'\n')
if __name__=='__main__':run()
