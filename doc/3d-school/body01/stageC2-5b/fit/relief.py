"""Diagnostic XY sections and the same oblique sightline before and after turning under both facings."""
from carrier import *
import tempfile,subprocess
def sections(v,f,z0=.682):
    z=v[:,2].astype('d')-z0
    sel=f[(z[f].min(1)<0)&(z[f].max(1)>0)]
    q=z[sel]>0
    i,j=np.nonzero(q!=q[:,[1,2,0]])
    a=sel[i,j];b=sel[i,(j+1)%3]
    h=z[a]/(z[a]-z[b])
    return (v[a,:2]+(v[b,:2].astype('d')-v[a,:2])*h[:,None]).reshape(-1,2,2)

def profile(patch,a,sign):
    keep=~np.isin(a['ids'],patch['removed'])
    v=patch['verts'];f=patch['faces'];z=patch['zone']
    s=np.load(D.parent/'belt/strap.npz')
    parts=[sections(a['p']*.001,a['t'][keep]),sections(v,f[z==0]),sections(v,f[z==1]),sections(s['verts'],s['faces'])]
    return [p[(p[:,:,1].mean(1)*sign>.025)&(p[:,:,0].mean(1)>.060)]for p in parts]
def ray(parts,ang,y):
    d=np.array([np.cos(ang),np.sin(ang)])
    v=np.array([-d[1],d[0]])
    depth=np.full(len(y),-1.);tag=np.full(len(y),-1)
    for k,seq in enumerate(parts):
        for (aa,bb),(xa,xb)in zip(seq@v,seq@d):
            span=np.nonzero((y>=min(aa,bb))&(y<max(aa,bb)))[0]
            if not len(span):continue
            pos=xa+(y[span]-aa)*(xb-xa)/(bb-aa)
            over=pos>depth[span]
            depth[span[over]]=pos[over];tag[span[over]]=k
    return tag,y[:,None]*v+depth[:,None]*d
def build():
    a=read_host()
    m=dict(np.load(D/'draft/patch_50a762cc4fd7.npz'))
    p=dict(np.load(D/'patch.npz'))
    rows=[]
    for side in (-1,1):
        A=profile(m,a,side);B=profile(p,a,side)
        ang=np.deg2rad(-side*52)
        y=np.arange(.07,.108,.000005)*side
        col,loc=ray(A,ang,y);dst,pt=ray(B,ang,y)
        selected=np.flatnonzero((col==2)&(dst==1)&(loc[:,1]*side>.038))
        assert len(selected)>1
        mid=selected[len(selected)//2]
        d=np.array([np.cos(ang),np.sin(ang)])
        print(side,'projected sample width',len(selected)*.000005,'old',loc[mid],'new',pt[mid])
        for data,hit in [(A,loc[mid]),(B,pt[mid])]:
            rows.append(dict(segments=[q.tolist()for q in data],line=np.stack((hit,hit+d*.030)).tolist()))
    with tempfile.TemporaryDirectory(dir=D)as temp:
        subprocess.run(['swift','-module-cache-path',temp,'relief.swift'],input=json.dumps(rows).encode(),cwd=D,check=True)
if __name__=='__main__':build()
