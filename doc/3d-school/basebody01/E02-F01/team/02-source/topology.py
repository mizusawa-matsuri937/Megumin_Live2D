"""Locate topology anomalies in the native source by cutting across the forefoot."""
import sys,json,hashlib
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path.insert(0,str(root/'src'))
from cloud import raw,dest

def topo(f,s):
    counts=np.zeros(4,dtype=np.int64)
    boundaries=[]
    links=[]
    # An induced subcomplex of the positive vertices retracts the clipped positive surface.
    # Each interior edge is enumerated exactly once through directed face winding.
    for k in range(0,len(f),80000):
        rows=f[k:k+80000]
        mask=s[rows]
        n=mask.sum(1); counts+=np.bincount(n,minlength=4)
        if not n.any():continue
        sub=rows[n>=2]
        for i in range(3):
            a,b=sub[:,i],sub[:,(i+1)%3]
            valid=(a<b)&s[a]&s[b]
            links.append(np.stack((a[valid],b[valid]),axis=1))
        shell=(n>0)&(n<3)
        cross_rows=rows[shell];cross_mask=mask[shell]
        i,j=np.nonzero(cross_mask!=np.roll(cross_mask,-1,axis=1))
        a,b=cross_rows[i,j],cross_rows[i,(j+1)%3]
        boundaries.append(np.minimum(a,b).astype('i8')*len(s)+np.maximum(a,b))
    count_v=int(s.sum()); count_e=int((counts[2]+3*counts[3])//2); count_f=int(counts[3])
    chi=count_v-count_e+count_f
    group=np.cumsum(s,dtype=np.int32)-1
    a,b=group[np.concatenate(links)].T
    assert len(a)==count_e
    graph=coo_matrix((np.ones(len(a),'i1'),(a,b)),shape=(count_v,count_v))
    components=int(connected_components(graph,directed=False,return_labels=False))
    edge_ids,inv,freq=np.unique(np.concatenate(boundaries),return_inverse=True,return_counts=True)
    assert np.all(freq==2)
    shape=(len(edge_ids),len(edge_ids))
    seam=coo_matrix((np.ones(len(inv)//2,'i1'),(inv[0::2],inv[1::2])),shape=shape)
    bnd=int(connected_components(seam,directed=False,return_labels=False))
    genus=int((2*components-bnd-chi)//2)
    assert 2*components-bnd-2*genus==chi
    return dict(vertices=count_v,edges=count_e,triangles=count_f,euler=chi,cut_edges=len(edge_ids),
                boundary_rings=bnd,components=components,combinatorial_genus=genus)

def main():
    spec=json.loads((here/'source.json').read_text())
    with dest.open('rb') as file:assert hashlib.file_digest(file,'sha256').hexdigest()==spec['source_sha256']
    assert spec['euler']==-14 and spec['vertex_components']==1 and all(spec[k]==0 for k in
        ['invalid_vertices','duplicate_faces','vertices_multiple_fans','boundary_edges',
         'more_than_two_faces','inconsistent_winding_edges'])
    v,f=raw()
    x=v[:,2].astype('d')*190+47
    cuts={}
    for t in [68,78,82,83.5,84.25,85,88,92.5,93.25,95.875,96,97.5,98]:
        assert not np.any(x==t)
        stats=topo(f,x>t)
        print(t,stats['euler'],stats['boundary_rings'],stats['components'],stats['combinatorial_genus'])
        cuts[t]=stats
    assert cuts[68]['combinatorial_genus']==8
    (here/'topology.json').write_text(json.dumps(dict(source=spec['source_sha256'],
      method='原始封闭单壳定向面索引。仅在本文件里使用 0.001 BU 为单位。保留 X > t 顶点张成的子复形，计算 V−E+F 与连通分量 c。这个子复形与切面正侧同伦等价。对原网格切边按面配对获得切面边圈 b。按 g = (2c − b − χ)/2 求组合亏格。退化几何单独统计。',
      x_positive=cuts),ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__': main()
