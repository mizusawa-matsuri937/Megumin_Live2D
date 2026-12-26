"""Classify non-crossing skin pairs inside the near-contact tolerance.

The sample coordinates come from float32 and are preserved through JSON as
exact binary rational values. Fraction arithmetic avoids rounding the signs
when a surface vertex is only ~3e-11 BU from the other plane.
"""
from fractions import Fraction
from pathlib import Path
import json
import math


def minus(a, b):
    return tuple(x-y for x,y in zip(a,b))


def cross(a, b):
    x,y,z=a
    u,v,w=b
    return y*w-z*v,z*u-x*w,x*v-y*u


def dot(a, b):
    return sum(x*y for x,y in zip(a,b))


def plane_separation(base, other):
    a,b,c=[tuple(map(Fraction,pt)) for pt in base]
    n=cross(minus(b,a),minus(c,a))
    signs=[dot(n,minus(tuple(map(Fraction,pt)),a)) for pt in other]
    distances=[float(t)/math.sqrt(float(dot(n,n))) for t in signs]
    return dict(strictly_separated=bool(min(signs)>0 or max(signs)<0),
                signed_distances_BU=distances,exact_signed_volumes_times_six=[str(x) for x in signs])


def main():
    root=Path(__file__).resolve().parent
    source=json.loads((root/'motion.json').read_text())
    result={}
    for label,row in source['angles_deg'].items():
        r=row['arm_hand_seam']
        near=r['near_pairs_in_1e_10']
        assert len(near)+r['pairs']==r['bvh_pairs'] and r['single_loop']
        audit=[]
        for pair in near:
            info=plane_separation(pair['tri_body'],pair['tri_hand'])
            assert info['strictly_separated']
            audit.append(dict(face_ids=pair['ids'],**info))
        result[label]=dict(crossing_pairs=r['pairs'],other_near_pairs=audit)
    (root/'audit_turn.json').write_text(json.dumps(result,indent=2)+'\n')
    print({key:len(val['other_near_pairs']) for key,val in result.items()})


if __name__=='__main__':
    main()
