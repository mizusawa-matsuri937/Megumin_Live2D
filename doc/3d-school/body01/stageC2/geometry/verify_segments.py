"""Confirm every crossing by exact rational overlap of two plane chords.
This path re-reads original face indices, without remapping or tolerance.
"""
from fractions import Fraction as Q
import sys
import numpy as np
import json
from sections import Geometry,ray,D
from connectivity import mapped_arrays

def sub(u,v):return tuple(a-b for a,b in zip(u,v))
def plane_chord(tri,other):
    a,b,c=other
    ab,ac=sub(b,a),sub(c,a)
    n=[ab[i-2]*ac[i-1]-ab[i-1]*ac[i-2] for i in range(3)]
    distances=[sum(x*y for x,y in zip(n,sub(t,a))) for t in tri]
    assert min(distances)<0<max(distances)
    pts=[]
    for i in range(3):
        p,q=tri[i],tri[i-1]; dp,dq=distances[i],distances[i-1]
        if dp==0:pts.append(tuple(map(Q,p)))
        if dp*dq<0:pts.append(tuple(Q(dp*y-dq*x,dp-dq) for x,y in zip(p,q)))
    assert len(pts)==2
    return sorted(pts)

def verify():
    g=Geometry()
    sys.argv.append("--color")
    p,f,t,(uv,img)=mapped_arrays()
    sys.argv.pop()
    report=json.loads((D/'intersections.json').read_text())
    all_pairs=report['cases']['noncoplanar_interior_crossing']
    pairs=all_pairs['examples_by_box_diagonal']
    assert len(pairs)==all_pairs['num_pairs']
    groups={}
    for pair in pairs:
        i,j=pair['face_ids']
        def triangle(idx):
            return [[Q(float(x)) for x in point] for point in p[f[idx]]]
        a,b=triangle(i),triangle(j)
        a0,a1=plane_chord(a,b)
        b0,b1=plane_chord(b,a)
        s,e=max(a0,b0),min(a1,b1)
        assert s<e
        pts=(np.array([s,e],dtype=float)+t)[:,[0,2,1]]*[1,-1,1]
        where='right_leg' if pts[0,1]<0 else 'left_cord'
        group=groups.setdefault(where,dict(segments=[],triangles={}))
        group['segments'].append(dict(face_ids=[i,j],xyz=pts.round(13).tolist(),
                                      length_BU=float(np.linalg.norm(pts[1]-pts[0]))))
        for k in (i,j):
            uv_center=uv[f[k]].astype(float).mean(0)
            col=img.getpixel(tuple(((uv_center%1.)*img.size).astype(int)))
            pts=(p[f[k]]+t)[:,[0,2,1]]*[1,-1,1]
            group['triangles'][k]=dict(xyz=pts.round(13).tolist(),base_rgb_at_centroid=list(col))
    for name,group in groups.items():
        points=np.array([seg['xyz'] for seg in group['segments']]).reshape(-1,3)
        center=points.mean(0)
        group['average_crossing_endpoint_xyz']=center.round(10).tolist()
        group["crossings_bbox_span"]=np.ptp(points,axis=0).round(11).tolist()
        group["max_segment_length_BU"]=max(seg['length_BU'] for seg in group['segments'])
        x,y,z=center
        group["x_hits_at_average_yz"]=ray(g.horizontal(z),y).round(10).tolist()
        print(name,len(group['segments']),len(group['triangles']),center,group["crossings_bbox_span"],group["max_segment_length_BU"],group["x_hits_at_average_yz"])
    (D/'verified_segments.json').write_text(json.dumps(groups,ensure_ascii=False,indent=1)+'\n')
if __name__=='__main__':verify()

