from fixtures import *
from ground import roll
def solve():
    p=items('L');bind(p)
    samples=[]
    for angle in sorted(set(q*f for f in [.25,.5,.75,1.] for q in [9,16,19,20,23])):
        a=roll(angle)
        x=[];z=[]
        for part,mode in [('Skin','bare'),('Last','shod')]:
            d=p[part];d.q=planar(d.v,d.w,a);u=support(d,mode)
            dx,_,dz=u['offset_BU']
            x.append(dx);z.append(dz)
        d=p['Last'];import feet
        d.q=planar(d.v,feet._field(d.v.astype(float)),a)
        x0,_,z0=support(d,'shod')['offset_BU']
        delta=[.5*(x[0]+x0),0,max(z[0],z0)+4.0e-6]
        samples.append(dict(beta=angle,angles=a,root=delta,
            root_dx_bare_shod=x,root_dz_bare_shod=z,
            gaps=np.array(delta[2])-z,drift=np.array(delta[0])-x))
    dump('roll.json',samples)
    print('min/max z',np.asarray([q['gaps'] for q in samples]).min(),np.asarray([q['gaps'] for q in samples]).max(),
          'max x',abs(np.asarray([q['drift'] for q in samples])).max())
if __name__=='__main__':solve()
