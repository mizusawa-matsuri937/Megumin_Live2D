"""独立 UV 面对检查。只需 NumPy，直接读取压缩包中 float32 逐角坐标。"""
from pathlib import Path
import json
import numpy as np

OUT=Path(__file__).resolve().parent


def det(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


def signed(uv):
    a,b,c=uv.transpose(1,0,2)
    return det(b-a,c-a)*.5


def intersect(a,b):
    """凸三角形分离轴测试。三角均逆时针，只有正面积交集算叠面。"""
    def out(x,y):
        edge=np.roll(x,-1,axis=1)-x
        s=det(edge[:,:,None],y[:,None]-x[:,:,None])
        return (s.max(axis=2)<=0).any(axis=1)
    return ~(out(a,b)|out(b,a))


def scan(uv,size=512):
    uv=uv.astype(np.float64)
    assert uv.ndim==3 and uv.shape[1:]==(3,2)
    assert np.isfinite(uv).all() and uv.min()>=0 and uv.max()<=1
    areas=signed(uv)
    assert (areas>0).all()
    minimum,maximum=uv.min(1),uv.max(1)
    lo,hi=[np.minimum((p*size).astype(np.int32),size-1) for p in (minimum,maximum)]
    # 覆盖整个三角形包围盒，故不会漏掉跨格的细长三角形。
    span=hi-lo+1
    repeats=span[:,0]*span[:,1]
    face=np.repeat(np.arange(len(uv),dtype=np.int32),repeats)
    rank=np.arange(len(face),dtype=np.int32)-np.repeat(repeats.cumsum()-repeats,repeats)
    iy,ix=np.divmod(rank,span[face,0])
    cell=(lo[face,1]+iy)*size+lo[face,0]+ix
    order=cell.argsort()
    cell,face=cell[order],face[order]
    keys,start,counts=np.unique(cell,return_index=True,return_counts=True)
    tested=collisions=0
    pairs=[]
    for count in np.unique(counts[counts>=2]):
        cells=np.flatnonzero(counts==count)
        count=int(count)
        i,j=np.triu_indices(count,1)
        batch=max(1,60000//len(i))
        for r in range(0,len(cells),batch):
            s=start[cells[r:r+batch]]
            p=(s[:,None]+i).ravel()
            q=(s[:,None]+j).ravel()
            a,b=face[p],face[q]
            # 面对在其共同覆盖的第一格只测一次。
            first=np.maximum(lo[a],lo[b])
            choose=(cell[p]==first[:,1]*size+first[:,0])
            choose&=(maximum[a]>minimum[b]).all(1)&(maximum[b]>minimum[a]).all(1)
            a,b=a[choose],b[choose]
            if not len(a):continue
            tested+=len(a)
            hit=intersect(uv[a],uv[b])
            collisions+=int(hit.sum())
            if hit.any() and len(pairs)<10:
                pairs.extend(np.stack([a[hit],b[hit]],axis=1).tolist()[:10-len(pairs)])
    return dict(triangles=len(uv),grid_size=size,occupied_cells=len(keys),
        strict_bbox_candidates=tested,positive_area_overlap_pairs=collisions,
        overlap_samples=pairs,min_signed_area=float(areas.min()),
        sum_signed_area=float(areas.sum()),negative_or_flat=int((areas<=0).sum()))


def test():
    x=np.array([[0.,0.],[1.,0.],[0.,1.]])
    candidates=np.array([x,x*.1+.1,x*.5+.47,1-x,1-x*.2])
    assert intersect(np.repeat(x[None],len(candidates),axis=0),candidates).tolist()==[
        True, True, True, False, False]
    for size in (2,9,50):
        assert scan(np.array([x,x,1-x]),size)['positive_area_overlap_pairs']==1


if __name__=='__main__':
    test()
    result=scan(np.load(OUT/'body.npz')['uv'])
    print(json.dumps(result,indent=2))
    assert result["positive_area_overlap_pairs"]==0
    (OUT/'overlap.json').write_text(json.dumps(result,indent=2)+'\n')
