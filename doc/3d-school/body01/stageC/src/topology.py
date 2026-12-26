"""Read-only face diagnostics on the decoded C01, without modifiers or mesh repair."""
import json
from pathlib import Path
import numpy as np
from finger_check import mapped_arrays

def check():
    pos, faces, translation,_=mapped_arrays()
    # Collapse only bit-identical coordinates for measuring topology across UV seams.
    assert np.isfinite(pos).all() and faces.max()<len(pos)
    order = np.lexsort((pos[:,2],pos[:,1],pos[:,0]))
    changed = np.any(pos[order[1:]]!=pos[order[:-1]],axis=1)
    first = np.r_[True,changed]
    index = np.empty(len(pos),dtype=np.uint32)
    index[order]=first.cumsum()-1
    coords=pos[order[first]]
    imp=0;zero=0
    for i in range(0,len(faces),150000):
        ids=faces[i:i+150000]
        a,b,c=pos[ids.T].astype('float64')
        imp+=int(((ids[:,0]==ids[:,1])|(ids[:,1]==ids[:,2])|(ids[:,0]==ids[:,2])).sum())
        zero+=int(np.all(np.cross(b-a,c-a)==0,axis=1).sum())
    connected = np.sort(index[faces],axis=1)
    flat=(connected[:,0]==connected[:,1])|(connected[:,1]==connected[:,2])
    assert int(flat.sum())==zero
    tri=connected[~flat]
    sort_idx=np.lexsort((tri[:,2],tri[:,1],tri[:,0]))
    repeated=np.all(tri[sort_idx[1:]]==tri[sort_idx[:-1]],axis=1)
    # Count edges on nondegenerate triangles including any exact duplicates.
    edges=np.empty((3,len(tri)),dtype=np.uint64)
    for k,(i,j) in enumerate([(0,1),(0,2),(1,2)]):
        edges[k]=(tri[:,i].astype(np.uint64)<<32)|tri[:,j]
    edges=edges.ravel()
    edges.sort()
    start=np.r_[0,1+np.flatnonzero(edges[:-1]!=edges[1:])]
    count=np.diff(np.r_[start,len(edges)])
    border=edges[start[count==1]]
    # Include locations for open boundaries, if any. Position coordinates only.
    boundary=[]
    if len(border):
        ids=np.r_[border>>32,border&0xffffffff]
        xyz=(coords[ids]+translation)[:,[0,2,1]]*[1,-1,1]
        boundary=[xyz.min(0).tolist(),xyz.max(0).tolist()]
    hist=np.unique(count,return_counts=True)
    stats=dict(original_vertices=len(pos),unique_positions=len(coords),triangles=len(faces),
               repeated_index_faces=imp,zero_area_faces=zero,nonzero_faces=len(tri),
               nonzero_duplicate_faces_ignoring_winding=int(repeated.sum()),
               unique_nonzero_faces=len(tri)-int(repeated.sum()),
               edge_multiplicity_for_nonzero_faces_including_duplicates={str(k):int(v) for k,v in zip(*hist)},
               open_edges=int(len(border)),open_edge_bounds_blender=boundary,
               method="Exact positions across UV seams, float64 cross products, no epsilon. Diagnostic arrays only. No geometry saved.")
    print(json.dumps(stats,ensure_ascii=False,indent=2))

if __name__=="__main__":
    check()
