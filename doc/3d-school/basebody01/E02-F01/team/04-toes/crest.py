"""Optional upper crease adjustment after the independent web correction."""
from toe_refine import *
def fair_delta(v,amp=1.):
    x,y,z=v.T
    d=np.zeros_like(v)
    ramp=ease(x,74,79)*(1-ease(x,90,93))
    d[:,1]=.83*np.exp(-((x-84.47)/2.76)**2-((y+9.33)/2.68)**2)*ease(z,6.8,11.6)
    d[:,2]=.28*np.exp(-((x-85.23)/2.88)**2-((y+9.93)/2.16)**2)*ease(z,8.8,11.65)
    return amp*(ramp*ease(-y,3,6))[:,None]*d


def run():
    sys.path.insert(0,str(ROOT.parent/'E01/src'))
    from hair_check import _geom
    Mesh=_geom().Mesh
    w=np.load(HERE.parent/'05-topology/web.npz')
    out={}
    for j,s in enumerate('LR'):
        d=np.load(W/f'fine{s}.npz')
        v=d['v']+w[s]
        g=base[j]
        sg=1-2*j
        q=local(v,sg)
        # The only changes allowed in this pass are high on the medial/dorsal web.
        k=fair_delta(q,.96)
        delta=(k*[.001,.001*sg,.001]).astype('f')
        assert np.all(delta[d['uvw'][:,2]>0]==0.)
        out[s]=delta
        updated=(v+delta).astype('f')
        mesh=Mesh(updated,g['f'])
        hit=mesh.check(mesh,ignore_shared=True,overlap_only=True)
        print(s,np.max(np.linalg.norm(delta,axis=1)),hit)
        assert hit['contacts']==0
        def fn(p):
            a,b,c=p[g['f']].astype(float).transpose(1,0,2)
            return unit(np.cross(b-a,c-a))
        facing=np.einsum('ij,ij->i',fn(updated),fn(g['v']))
        assert facing.min()>0
    np.savez_compressed(HERE/'crest.npz',**out)
if __name__=='__main__':run()
