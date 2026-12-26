"""Reproduce the original clearance, conservative bounds and local sensitivity tests."""
import hashlib
import json
from time import perf_counter
import numpy as np
from collar import HERE, W, _reference, _incident, _near, mesh_class, compare, read


def bands():
    v,f,nid,sid,shirt,minimum,_=_reference()
    result=[]
    for ymax in (.012,.020,.030):
        for start in (.900,.919,.923,.924,.925,.926,.927,.928,.930,.935):
            rows=_incident(v,f,zmin=start,ymax=ymax)
            q=_near(mesh_class()(v,f[rows]),shirt,nid[rows],sid)
            assert q['contacts']==0
            q['face_ids'][0]=int(rows[q['face_ids'][0]])
            result.append(dict(zmin_inclusive=start,zmax_exclusive=.95,xmax_exclusive=.032,
                               ymax_inclusive=ymax,incident_triangles=len(rows),
                               bound_BU=q['distance_BU']-minimum,**q))
    return result


def ease(x,lo,hi):
    a=np.clip((x-lo)/(hi-lo),0.,1.)
    return a*a*(3-2*a)


def tests():
    v=read('neck')['v'].astype(float)
    x,y,z=v.T
    back=(1-ease(x,.023,.032))*(1-ease(abs(y),.005,.020))
    cases=[]
    # Only a sensitivity check. None of these changes are written into the scene.
    for label,rise,deltas in [
        ('above-collar',(.924,.929),[(.0005,0),(.0008,0),(.0012,0),(-.0008,0)]),
        ('near-edge',(.918,.923),[(.0008,0),(-.0008,0),(0,.0008),(-.0018,.0018)])]:
        factor=back*ease(z,*rise)*(1-ease(z,.932,.940))
        for dx,dz in deltas:
            test=(v+factor[:,None]*np.asarray([dx,0,dz])).astype('f4')
            t=perf_counter()
            data=compare(test)
            print(label,dx,dz,'gap',data['gap_BU'],'rear',data['rear_gap_BU'],
                  'edit',data['edited_gap_BU'],'hits',data['contacts'],'self',data['self_contacts'],
                  'flips',data['nonpositive_normal_dots'],'cos',data['min_normal_cosine'],
                  'seconds',round(perf_counter()-t,4))
            cases.append(dict(profile=label,rise_z=list(rise),fall_z=[.932,.940],
                              dx_BU=dx,dz_BU=dz,**data))
    assert all(q['original_clearance_retained'] and not q['contacts'] and
               not q['self_contacts'] and not q['nonpositive_normal_dots'] for q in cases[:4])
    assert cases[-1]['contacts']>0
    return cases


if __name__=='__main__':
    base=compare()
    assert not base['contacts'] and not base['self_contacts'] and not base['nonpositive_normal_dots']
    data=dict(unit='BU',source={name:hashlib.sha256((W/f'{name}.npz').read_bytes()).hexdigest()
                                for name in ('neck','shirt')},
              neck_triangles=len(read('neck')['f']),shirt_triangles=len(read('shirt')['f']),
              shirt_z_max=float(read('shirt')['v'][:,2].max()),baseline=base,
              envelopes=bands(),trials=tests())
    (HERE/'clearance.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
