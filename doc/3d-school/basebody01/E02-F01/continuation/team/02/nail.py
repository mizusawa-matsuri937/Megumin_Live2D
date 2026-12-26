"""F01 对照精修。保留 R1 几何，沿内侧甲缘调整拇趾 F01 parameter 场。"""
import numpy as np
from measure import read, radius, ease, HERE

def refine(d,variant='nail'):
    old=d['uvw'].astype(np.float64)
    h,u,gate=old.T
    # Use the read-back per-triangle parent indices to select only digit one.
    big=np.zeros(len(h),bool)
    big[d['f'][(d['parent']-648)//92==0]]=True
    active=big & (gate>0)
    # Large u points towards the root of the nail. Give the proximal rim
    # a gradual medial tilt, keeping the distal edge and central height.
    cross=.156*(.84+.16*ease(-h,-.45,.70))*ease(u,-.90,.32)
    along=.225*ease(-h,.0,.90)*ease(u,-.24,1.22)
    if variant=='round':
        # Tilt the whole plate slightly rather than applying a sharp crook
        # on the side. Retain the rounded distal arch under this tilt.
        cross=.15+.045*u-.02*h
        root=(.24*ease(-h,.05,1.15)+.045)*ease(u,-.38,1.15)
        arch=(.61*((h+cross)**2-h**2)*(1.-.65*ease(h,-.15,.9))-.025)*(1.-ease(u,-.72,.34))
        along=root-arch
    uv=d['uvw'].copy()
    uv[active,0]=(h+cross)[active]
    uv[active,1]=(u-along)[active]
    changed=np.any(uv!=old,axis=1)
    # Preserve the original silk.npz conventions for the auxiliary field.
    h,u,gate=uv[changed].astype(float).T
    r=radius(h,u)
    plate=(1.-ease(r,.73,1.16))*gate
    rim=np.exp(-((r-1.046)/.234)**2)*gate
    lip=np.exp(-((u+.69)/.26)**2)*plate
    nail=d['nail'].copy()
    nail[changed]=np.stack([plate,.88*rim,.51*lip],axis=1)
    assert np.array_equal(uv[:,2],d['uvw'][:,2])
    assert np.isfinite(uv).all() and np.isfinite(nail).all()
    return dict(uvw=uv,nail=nail,delta=np.zeros_like(d['v']))

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('variant',nargs='?',choices=('nail','round'),default='nail')
    variant=ap.parse_args().variant
    for side in 'LR':
        d=read(side)
        patch=refine(d,variant)
        dest=HERE/f'{variant}{side}.npz'
        np.savez_compressed(dest,**patch)
        with np.load(dest,allow_pickle=False) as saved:
            for k,v in patch.items():
                assert np.array_equal(saved[k],v)
                assert saved[k].dtype==np.float32
                print(side,k,v.shape,np.count_nonzero((v!=d.get(k,0.)).any(1)))
