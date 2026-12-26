"""Locate each of the four surviving non-coplanar cross-segments on C25C."""
from audit import *
from fractions import Fraction
from verify_segments import plane_chord

def main():
    info=get(D/'host.json')
    obj=load(spec[0])
    before=base['source_comparison']['world_float32']
    m={tuple(sorted(a)):sorted(b)for a,b in zip(before['witness_face_ids'],before['witness_C25_face_ids'])}
    out=[]
    def tri(i):
        return [[Fraction(float(x)) for x in row] for row in obj.p[obj.f[i]]]
    for rec in info['host']['self']['examples']['strict_crossing']['largest_bbox_pairs']:
        a,b=sorted(rec['face_ids'])
        t,q=tri(a),tri(b)
        r0,r1=plane_chord(t,q)
        s0,s1=plane_chord(q,t)
        low,high=max(r0,s0),min(r1,s1)
        assert low<high
        pts=np.array([low,high],dtype=float)
        out.append(dict(faces=[a,b],C25_faces=m[(a,b)],xyz=pts.tolist(),length_BU=float(np.linalg.norm(pts[1]-pts[0]))))
    pts=np.array([r['xyz']for r in out]).reshape(-1,3)
    ids=sorted(set(k for r in out for k in r['faces']))
    assert len(ids)==5 and len(out)==4
    center=pts.mean(0)
    assert center[1]<0
    record=dict(sha256=meta['sha256'],segments=out,affected_faces=ids,
       endpoint_mean_BU=center.tolist(),minimum=pts.min(0).tolist(),maximum=pts.max(0).tolist(),
       extent_BU=np.ptp(pts,axis=0).tolist(),longest_segment_BU=max(r['length_BU'] for r in out))
    save(D/'segments.json',record)
    print('Crossing center',center,'extent',np.ptp(pts,axis=0),'longest',record['longest_segment_BU'])
if __name__=='__main__':main()
