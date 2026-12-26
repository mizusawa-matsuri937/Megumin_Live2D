"""Measure x-plane cuts of the local Tripo source and its transfer. No image edits."""
from pathlib import Path
import hashlib, json, sys, csv
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
sys.dont_write_bytecode=True
here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path.insert(0,str(root/'src'))
from cloud import align
from geometry import local, source

def digest(p):
    with p.open('rb') as h: return hashlib.file_digest(h,'sha256').hexdigest()

def rings(v,f,x):
    """Crossing-edge IDs remain distinct when projecting one toe over another."""
    # Tiny offset avoids exactly hitting a vertex; <.000001 mBU.
    x=float(x)+1.3e-7
    keep=(v[f,0].astype('d')<x)
    i,j=np.nonzero(keep != np.roll(keep,-1,axis=1))
    a=f[i,j]
    b=f[i,(j+1)%3]
    key=np.minimum(a,b).astype('i8')*len(v)+np.maximum(a,b)
    keys,inv=np.unique(key,return_inverse=True)
    graph=coo_matrix((np.ones(len(inv)//2,dtype='i1'),(inv[0::2],inv[1::2])),shape=(len(keys),len(keys)))
    n,lab=connected_components(graph,directed=False)
    pt=v[keys//len(v)].astype('d'); r=v[keys%len(v)].astype('d')
    cut=pt+((x-pt[:,0])/(r[:,0]-pt[:,0]))[:,None]*(r-pt)
    contours=[]
    for k in range(n):
        c=cut[lab==k,1:]
        if len(c)<4: continue
        ya,za=c.min(0); yb,zb=c.max(0)
        if yb-ya<.2 or zb-za<.2: continue
        contours.append({'y_min':ya,'y_max':yb,'z_min':za,'z_max':zb,
                        'width':yb-ya,'height':zb-za,
                        'y_mid':(ya+yb)*.5,'z_mid':(za+zb)*.5})
    contours.sort(key=lambda c:c['y_mid'])
    for i,d in enumerate(contours):
        if i: d['gap_y_to_previous']=d['y_min']-contours[i-1]['y_max']
    return contours

def slice_mesh(v,f):
    xs=np.arange(68.,104.125,.125)
    lo=np.empty(len(f),'d'); hi=np.empty(len(f),'d')
    for i in range(0,len(f),180000):
        p=v[f[i:i+180000],0]
        lo[i:i+len(p)]=p.min(1); hi[i:i+len(p)]=p.max(1)
    sel=(hi>xs[0]-1e-5)&(lo<xs[-1]+1e-5)
    lo,hi,f=lo[sel],hi[sel],f[sel]
    entries={}
    for x in xs:
        pick=(lo<x+1.3e-7)&(hi>=x+1.3e-7)
        entries[float(x)]=rings(v,f[pick],x) if pick.any() else []
    return entries

def profile(v,f,xs):
    """Exact upper and lower z in the sub-0.065 BU height band sampled on x-planes."""
    low=np.full(len(xs),np.inf); high=-low
    for i in range(0,len(f),120000):
        rows=f[i:i+120000]
        keep=(v[rows,2]<65).all(1)&(v[rows,0].max(1)>xs[0])
        rows=rows[keep]
        if not len(rows):continue
        a,b=rows.ravel(),np.roll(rows,-1,axis=1).ravel()
        mask=(v[a,0]<v[b,0])
        a,b=a[mask],b[mask]
        start=np.searchsorted(xs,v[a,0]); end=np.searchsorted(xs,v[b,0])
        n=end-start
        indices=np.repeat(np.arange(len(a)),n)
        ix=np.arange(len(indices))+np.repeat(start-n.cumsum()+n,n)
        va,vb=v[a[indices]].astype('d'),v[b[indices]].astype('d')
        t=(xs[ix]-va[:,0])/(vb[:,0]-va[:,0])
        z=va[:,2]+t*(vb[:,2]-va[:,2])
        np.minimum.at(low,ix,z);np.maximum.at(high,ix,z)
    return low,high

def main():
    assert digest(root/'tripo/source.glb')=='5baa318b0e8d681cf149b4bca036b16cfad1640b9556a6f5c1bed32c27432eb6'
    g=np.load(root/'work/L.npz')
    names=['source','projection','fit2']
    points=[align(),(np.load(root/'work/projection.npz')['k'],g['f']),
                  (local(np.load(root/'work/fitL.npz')['v']),g['f'])]
    results={}
    xs=np.arange(36,100.125,.25)
    reference=source['inner_mask'][534:,np.rint(96+4*xs).astype('i')]
    assert reference.any(0).all()
    rows=534+np.arange(reference.shape[0])[:,None]
    # Pixel centers in the original 566x887 inner view. Half a pixel beyond centers for the silhouette.
    rl=(794-np.max(np.where(reference,rows,0),0)-.5)*.25
    rh=(794-np.min(np.where(reference,rows,10000),0)+.5)*.25
    profile_columns={'x_mBU':xs,'ref_sole':rl,'ref_top':rh}
    for name,(v,f) in zip(names,points):
        d=slice_mesh(v,f)
        results[name]=d
        for x in [74.,76.,77.,78.,79.,80.,81.,82.,83.,84.,85.,86.,87.,88.,90.,92.,94.,96.,98.,100.,102.]:
            print(name,x,' '.join(f'{c["y_mid"]:+.1f}: {c["width"]:.1f}/{c["height"]:.1f}' for c in d[x]))
        low,high=profile(v,f,xs)
        profile_columns[name+'_sole']=low;profile_columns[name+'_top']=high
    def clean(x):
        if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
        if isinstance(x,list):return [clean(k) for k in x]
        return round(float(x),5)
    (here/'rings.json').write_text(json.dumps(clean(results),separators=(',',':'),allow_nan=False)+'\n')
    with (here/'profile.csv').open('w',newline='') as stream:
        out=csv.writer(stream)
        out.writerow(list(profile_columns.keys()))
        for row in np.column_stack(list(profile_columns.values())):out.writerow(np.round(row,6))
if __name__=='__main__':main()
