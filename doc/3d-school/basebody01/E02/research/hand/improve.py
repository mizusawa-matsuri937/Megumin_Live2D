from solve import *
from verify import metric
def refine(lib,v,t,q,aspect,minarea,limit,steps):
    lib.improve.argtypes=[i,p,p,p,d,d,d,i]
    lib.improve(len(t),*map(pointer,[v,t,q]),aspect,minarea,limit,steps)
if __name__=='__main__':
    lib=cc();V,f,u,cut=raw()
    v,t,q,c,e,counts=charts(lib,V,f,u)
    orig=q.copy()
    relax(lib,v,t,q,border(t,e),steps=5,screen=.08,margin=.26)
    shape(lib,t,q,area=.2,quality=.17,steps=150)
    base=q.copy()
    for aspect,minarea,limit,steps in [(1.9,.13,.44,40)]:
        q=base.copy()
        refine(lib,v,t,q,aspect,minarea,limit,steps)
        shape(lib,t,q,area=.125,quality=.09,steps=100)
        qi=quant(q)
        a=area(qi,t)
        print(aspect,'min',a.min()/1024**2,'bad',(a<=0).sum(),flush=True)
        if a.min()>0:
            n,x=overlap(lib,t,qi,c)
            for k in range(5):
                if not len(x):break
                hot=q[t[x[:,:2]].ravel()]
                mask=np.ones(len(q),float)
                cells=np.unique(np.floor(hot/3.).astype(int),axis=0)
                gx=np.floor(q/3.).astype(int)
                use=np.zeros((1370,1370),bool)
                for a0,b0 in cells:use[max(a0-5,0):a0+6,max(b0-5,0):b0+6]=True
                sel=np.flatnonzero(use[gx[:,0],gx[:,1]])
                for pt in cells*3+1.5:
                    d2=((q[sel]-pt)**2).sum(1)
                    mask[sel]=np.minimum(mask[sel],np.clip((np.sqrt(d2)-4-k*.5)/9,0,1))
                q=base+(q-base)*mask[:,None]
                shape(lib,t,q,area=.125,quality=.09,steps=80)
                qi=quant(q)
                n,x=overlap(lib,t,qi,c)
                print('repair',k,len(x),flush=True)
            print('pairs',n,'diag',x[:4],metric(v,t,qi/(4.*UNIT)),flush=True)
            assert len(x)==0
            path=here/('candidate'+str(aspect)+'.npy')
            if path.exists():
                assert np.array_equal(np.load(path,mmap_mode='r'),qi), 'Candidate differs from published coordinates'
            else:
                np.save(path,qi)
