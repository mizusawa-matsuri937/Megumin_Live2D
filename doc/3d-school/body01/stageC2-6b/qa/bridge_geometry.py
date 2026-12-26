"""C26B bridge vs each of the existing 22 world-space instances."""
from baseline import *
def run(path):
    h=sha(path)
    g=cg.load_npz(path,'bridge')['bridge']
    print('Bridge',h,len(g.f),g.p.min(0),g.p.max(0),flush=True)
    verdict=dict(source=BASEHASH,bridge=h,pairs={})
    with Engine() as engine:
        selftest=cg.run({'bridge':g},engine,True,False)['self_checks']['bridge']
        verdict['self']=selftest
        bounds=xyz_bounds(g.p)
        for k in [20,14,15,19,0]+[i for i in range(22)if i not in (20,14,15,19,0)]:
            d=aabb_gap(bounds,k)
            result=dict(name=spec[k]['name'],aabb_lower_bound_BU=d)
            if d<=.015:
                b=existing(k)
                near=cuts_near(b,g.p,.025) if k==0 else b
                q=engine.collide(g,near)
                if k==0:
                    result['excluded_lower_bound_BU']=.025
                    assert q['min_gap_BU']<.025
                print('Checking',k,spec[k]['name'],q['min_gap_BU'],q['contact_pairs'],q.get('examples',[])[:1],flush=True)
                if not q['contact_pairs'] and np.all(b.p.min(0)<=g.p.min(0)) and np.all(b.p.max(0)>=g.p.max(0)):
                    result['containment']=cg.sample_containment(g,b)
                result['surface']=q
                del b,near
            verdict['pairs'][k]=result
    assert h==sha(path)
    write('bridge_'+h[:12]+'.json',verdict)
if __name__=='__main__':
    run(STAGE/'clasp/bridge.npz')

