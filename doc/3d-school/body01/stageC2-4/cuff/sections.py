"""Show a cut through each wrist in its own U–N plane. No scene or image edits."""
import sys
sys.dont_write_bytecode=True
from prepare import *
import tempfile,subprocess
sys.path.insert(0,str(D.parent/'fit'))
import fit
def segments(p,f):
    v=p[:,1]-1.93e-10
    parts=[]
    for i in range(0,len(f),120000):
        ff=f[i:i+120000]
        g=v[ff]>0
        cut=np.flatnonzero((g[:,0]!=g[:,1])|(g[:,1]!=g[:,2]))
        if not len(cut):continue
        face=ff[cut]
        g=g[cut]
        ii,jj=np.nonzero(g!=g[:,[1,2,0]])
        a,b=face[ii,jj],face[ii,(jj+1)%3]
        x=p[a]+(p[b]-p[a])*(v[a]/(v[a]-v[b]))[:,None]
        seg=x[:,[2,0]].reshape(-1,2,2)
        mask=(seg[:,:,0].min(1)<.10)&(seg[:,:,0].max(1)>-.026)&(np.abs(seg[:,:,1]).max(1)<.075)
        parts.append(seg[mask])
    return np.vstack(parts).round(8).tolist()
def plot():
    p,f=load()
    data=np.load(D/'body.npz');keep=data['keep']
    check=json.loads((D/'validation.json').read_text())
    assert hashlib.sha256((D.parent/'fit'/'placement.json').read_bytes()).hexdigest()==check['placement_sha256']
    poses=json.loads((D.parent/'fit'/'placement.json').read_text())
    h,hf,_=fit.read_h()
    set_draw=[]
    for j,(side,key) in enumerate(((-1,'R'),(1,'L'))):
        a=localize(p,f,side)
        q,t=a['q'],a['t']
        keep_local=np.isin(a['ids'],keep)
        v0,v1,f0,f1=data['ranges'][j]
        patch=(data['verts'][v0:v1]-a['o'])@a['mat'].T
        M=np.array(poses[key]['matrix'])
        wh=(h@M[:3,:3].T+M[:3,3]-a['o'])@a['mat'].T
        rec={
          'preserved':segments(q,t[keep_local]),
          'old':segments(q,t[~keep_local]),
          'new':segments(patch,data['faces'][f0:f1]-v0),
          'fit':segments(wh,hf)}
        set_draw.append(rec)
    with tempfile.TemporaryDirectory(dir=D) as cache:
        subprocess.run(['swift','-module-cache-path',cache,'sections.swift'],cwd=D,input=json.dumps(set_draw).encode(),check=True)
if __name__=='__main__':plot()
