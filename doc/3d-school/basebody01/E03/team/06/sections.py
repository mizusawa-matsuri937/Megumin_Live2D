"""Extract a common planar slice from full evaluated N01-local hand triangles."""
from full import *
def cut(v,f,x0):
    out=[]
    for start in range(0,len(f),64000):
        chunk=f[start:start+64000]
        sel=v[chunk,0]<x0
        edges=chunk[sel.any(axis=1)&~sel.all(axis=1)]
        if not edges.size:continue
        pairs=np.stack((edges,edges[:,(1,2,0)]),axis=2)
        points=v[pairs]
        u=points[:,:,0,:];w=points[:,:,1,:]
        hit=(u[:,:,0]<x0)!=(w[:,:,0]<x0)
        a=u[hit]
        b=w[hit]
        t=(x0-a[:,0])/(b[:,0]-a[:,0])
        out.append((a[:,1:]+(b[:,1:]-a[:,1:])*t[:,None]).reshape(-1,2,2))
    return np.concatenate(out)
def prepare():
    published=hands._fields
    curves={}
    for tag,field in [('A',original_fields),('B',published)]:
        hands._fields=field
        for part in ['hand','glove']:
            p=local(points(part,'L','fist'),'L')
            f=get(part+'L','f')
            curves[tag+part]=cut(p,f,-.010)
            del p,f
    hands._fields=published
    np.savez_compressed(HERE/'section.npz',**curves)
if __name__=='__main__':prepare()
