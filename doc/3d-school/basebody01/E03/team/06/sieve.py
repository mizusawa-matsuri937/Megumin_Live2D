"""Deterministic local parameter study, isolated candidates only."""
from refine import *
from trial import jacobian
from scipy.stats import qmc

def prepare():
    h=subset('hand')
    g=subset('glove')
    s=np.vstack((h[::7],g[::5]))
    x,y,z=local(s,'L').T
    return s[(y>.051)&(y<.144)&(z>.266)&(z<.435)&(x<.04)]
def screen(v):
    q,J=jacobian(v,'L','fist')
    s=np.linalg.svd(J,compute_uv=False)
    hi,lo=s[:,0],s[:,2]
    d=np.linalg.det(J)
    strain=float(.48*hi.max()+.28*np.percentile(hi,99)+.2*np.sqrt(np.mean(hi**2))+.12/np.maximum(lo.min(),.001)+1.8*max(.48-d.min(),0))
    return dict(score=strain,smax=float(hi.max()),smin=float(lo.min()),min_det=float(d.min()),p99=float(np.percentile(hi,99)))
if __name__=='__main__':
    v=prepare()
    out=[]
    pp=qmc.Sobol(8,scramble=True,seed=606).random_base2(8)
    p=qmc.scale(pp,[.289,.401,.20,.066,.025,.104,.002,-.034],[.329,.454,.55,.084,.057,.130,.025,.005])
    for params in p:
        hands._fields=Web(params)
        record=screen(v)
        record['params']=params.tolist()
        out.append(record)
    out.sort(key=lambda o:o['score'])
    print(len(v),out[:3])
    (HERE/'sweep.json').write_text(json.dumps(dict(sample_n=len(v),candidates=out),indent=2)+'\n')
