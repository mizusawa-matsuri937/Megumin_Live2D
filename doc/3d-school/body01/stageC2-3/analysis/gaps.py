"""Surface spacing on selected horizontal cuts. Distances lie in the cut plane."""
from check import Cuts,read,D,np,json
from sections import area

def distance(a,b):
    # Two separated contours: nearest polygon points occur at an endpoint of at least one edge.
    assert a[:,0].max()<b[:,0].min()
    upper=np.linalg.norm(a[a[:,0].argmax()]-b[b[:,0].argmin()])
    def directed(p,loop):
        x,y=loop[:-1],loop[1:]
        d=y-x
        dd=(d*d).sum(1)
        best=None
        for i in range(0,len(p),48):
            q=p[i:i+48]
            v=q[:,None,:]-x
            alpha=np.clip(np.einsum('ijk,jk->ij',v,d)/dd,0.,1.)
            r=v-d*alpha[:,:,None]
            dist=np.einsum('ijk,ijk->ij',r,r)
            a,b=np.unravel_index(dist.argmin(),dist.shape)
            if best is None or dist[a,b]<best[0]:best=(dist[a,b],q[a],q[a]-r[a,b])
        return best
    q1=directed(a[a[:,0]>=b[:,0].min()-upper-1e-9],b)
    q2=directed(b[b[:,0]<=a[:,0].max()+upper+1e-9],a)
    return float(min(q1[0],q2[0])**.5)

def main():
    report=json.loads((D/'sections.json').read_text())
    _,t,_,p,tr,_=read()
    c=Cuts(p+tr,t)
    L=report['length_BU']
    out={}
    for key in ('0.28','0.324','0.36','0.4','0.45','0.5','0.55'):
        z=report['rows'][key]['z_BU']
        loops=sorted([q for q in c.horizontal(z) if np.ptp(q[:,0])>.004*c.h],key=lambda q:np.mean(q[:,0]))
        result=[]
        for a,b in zip(loops,loops[1:]):
            gap=float(b[:,0].min()-a[:,0].max())
            if gap<=0:
                result.append(dict(delta_y=gap));continue
            r=distance(a,b)
            result.append(dict(delta_y=gap,planar_distance=r,over_hand_length=r/L,
                               equivalent_planar_distance_at_00925_BU=.0925*r/L))
        out[key]=dict(z_BU=z,loops=len(loops),adjacent_pairs=result)
        print(key,len(loops),[round(x.get('over_hand_length',0.),5) for x in result])
    (D/'gaps.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()

