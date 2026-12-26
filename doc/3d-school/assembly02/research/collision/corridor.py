"""A02 C26B upper neck design envelope measured on the original D02 scalp, underface and rear hair."""
from run import *
import sys
sys.path.insert(0,str(ROOT.parent/'neck'))
from sections import cut,scan

def gather(locks=ROOT.parent/'locks'/'patch.npz'):
    d=np.load(WORK/'head.npz')
    m=np.array(json.load(open(ROOT.parents[1]/'records/transforms.json'))['fit'])
    v=substitute(d['v'],d['ids'],locks).astype('f8')@m[:3,:3].T+m[:3,3]
    f=d['f'];hair=np.load(WORK/'head_hair.npy')>.5
    j=(v[:,0]<.075)&(v[:,0]>-.02)&(v[:,2]<1.025)&(v[:,2]>.938)
    keep=j[f].any(1)
    return v,f[keep],hair[keep]

def projected(v,f,hair):
    zvals=np.arange(.9485,1.004,.001)
    profile={}
    for z in zvals:
        cut3,m=cut(v,f,2,z)
        x,y,z0=cut3.mean(1).T
        locks=(x>.036)&(abs(y)>.04)&hair[m]
        short=(x<.043)&hair[m]
        jaw=~hair[m]
        row=lambda p: np.round(1000*(cut3[p,:,0].min() if p.any() else np.nan),3)
        top=lambda p: np.round(1000*(cut3[p,:,0].max() if p.any() else np.nan),3)
        limits=[top(short),row(locks),row(jaw)]
        profile[round(z,5)]=limits
    return profile

def sweep(v,f,hair):
    yf=[0,.005,.010,.015,.018,.020,.025]
    curves=[]
    for y in yf:
        c,m=cut(v,f,1,y);H=hair[m]
        row=[]
        for z in np.arange(.951,1.010,.002):
            x,j=scan(c,2,z)
            h=(x<.046)&H[j];s=~H[j]
            row.append([x[h].max() if h.any() else np.nan,x[s].min() if s.any() else np.nan])
        curves.append(row)
    print('Z',yf)
    for z,edata in zip(np.arange(.951,1.010,.002),np.array(curves).transpose(1,0,2)):
        print('%6.0f'%(1000*z),*['%4.1f–%4.1f'%(1000*a,1000*b)for a,b in edata])
if __name__=='__main__':
    v,f,hair=gather()
    sweep(v,f,hair)
    print('projection')
    for z,row in projected(v,f,hair).items():
        print(round(z*1000,1),*row)


def gaps(c,lo=.015,hi=.046):
    a,b=c[:,:,0].min(1),c[:,:,0].max(1)
    q=(a<hi)&(b>lo)
    a,b=a[q],b[q]
    ix=np.argsort(a)
    bottom=lo
    result=[]
    for i in ix:
        if a[i]>bottom+1.e-8:result.append([bottom,a[i]])
        bottom=max(bottom,b[i])
    if bottom<hi-1.e-8:result.append([bottom,hi])
    return result

def profile_gap(patch=None,step=.001):
    v,f,hair=gather()
    with np.load(WORK/'body01.npz') as d:
        w=d['v']
        ids=d['ids']
        if patch:
            w=substitute(w,ids,patch)
        w,g=compact(w,d['f'][d['mat']==22])
    for z in np.arange(.94825,.996,step):
        h=cut(v,f,2,z)[0]
        b=cut(w,g,2,z)[0]
        only=gaps(h);combined=gaps(np.vstack([h,b]))
        print(round(1000*z,3),'head',np.round(np.array(only)*1000,3).tolist(),'neck',np.round(b[:,:,0].min()*1000,3) if len(b)else'-','gap',np.round(np.array(combined)*1000,3).tolist())
