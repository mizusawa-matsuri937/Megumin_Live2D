"""Coarse fixed-weight search for fitting the sparse ankle envelope.
This only analyses N01 proxy data, never writes an object or scene.
"""
from fixtures import *
import feet
def trial(xyz,p0,p1,p2):
    w=feet._field(xyz)
    m=(xyz[:,2]>.053)&(xyz[:,2]<.057)
    w[m,1]=np.where(xyz[m,0]<.0185+.001,p0,p1)
    m=(xyz[:,2]>.076)&(xyz[:,2]<.080)
    w[m,1]=np.where(xyz[m,0]>.021,p2,.015)
    w[:,0]=1-w[:,1]
    return w
if __name__=='__main__':
    loft=runpy.run_path(str(B/'E02-integrated/team/03/proxies.py'))['loft']
    j=json.loads((N/'records/joints.json').read_text())['proxies']
    p,f=loft(next(r for r in j if r['key']=='shin.L'))
    M=bvh()
    s=cut('L')
    looks=[(a,M(planar(s.v,feet._field(s.v.astype(float)),[a,0,0]),s.f)) for a in [-34,28,-24,18]]
    def score(w):
        stats=[]
        for a,skin in looks:
            hit=skin.check(M(planar(p,w,[a,0,0]),f))
            stats.append(hit['distance_BU']*1.e6-hit['contacts'])
        return np.round(stats,2).tolist()
    trials=[(*combo,score(trial(p,*combo)))for combo in itertools.product([.1,.25,.4,.55,.7,.85,1.],[.1,.3,.5,.7,.9],[.01,.03,.05,.07])]
    trials.sort(key=lambda x:(min(x[3]),sum(x[3])),reverse=True)
    dump('fit_proxy.json',trials)
    print(trials[:8])
