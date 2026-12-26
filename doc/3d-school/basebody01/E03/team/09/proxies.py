"""Compare rigid N01 proxy follow to continuous foot weights at rest pivots."""
import numpy as np
from fixtures import *
from check import samples
from bind_proxy import proxy_weights
def main():
    all_specs=json.loads((N/'records/joints.json').read_text())['proxies']
    loft=runpy.run_path(str(B/'E02-integrated/team/03/proxies.py'))['loft']
    Mesh=bvh()
    report={}
    for side in 'LR':
        body=cut(side)
        w=_field_local(body.v)
        info=report[side]={}
        for kind in ['foot','shin']:
            spec=next(r for r in all_specs if r['key']==kind+'.'+side)
            p,f=loft(spec)
            follow=np.zeros((len(p),4))
            follow[:,1 if kind=='foot' else 0]=1
            smooth=_field_local(p)
            w_p=proxy_weights(p,spec['key'])
            # Pure ankle tests keep thigh and shin transforms identical.
            candidate=np.zeros((len(p),4))
            for name,weights in w_p.items():
                index={'foot':1,'ball':2,'toes':3}.get(name.split('.')[0],0)
                candidate[:,index]+=weights
            table=info[kind]={}
            for name,angles in samples():
                skin=Mesh(planar(body.v,w,angles),body.f)
                states=table[name]={}
                for role,weights in [('rigid',follow),('field',smooth),('proposed',candidate)]:
                    proxy=Mesh(planar(p,weights,angles),f)
                    a=skin.check(proxy)
                    states[role]=dict(contacts=a['contacts'],gap_BU=a['distance_BU'],body_face=int(body.faces[a['face_ids'][0]]),proxy_tri=int(a['face_ids'][1]))
                if states['proposed']['contacts']:
                    print(side,kind,name,states,flush=True)
    dump('proxies.json',report)
def _field_local(p):
    import feet
    return feet._field(p.astype(float))
if __name__=='__main__': main()
