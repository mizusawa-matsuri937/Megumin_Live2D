"""Static QA for the exported attributes. Orthographic samples visualize the weights only."""
from solve import *
import hashlib
def probe(az,el=1,scale=1248/288):
    a,b=np.deg2rad([az,el])
    c,s=np.cos(a),np.sin(a)
    ca,sa=np.cos(b),np.sin(b)
    q=p-[35,-57,368.0]
    coord=q@np.array([[-s,c,0],[sa*c,sa*s,-ca],[ca*c,ca*s,sa]]).T
    nx=448;ny=1008
    uv=coord[:,:2]*scale+[nx/2,ny/2]
    depth=np.full(nx*ny,-1e6)
    match=np.zeros((nx*ny,2))
    for batch in range(0,len(ft),12000):
        ids_=ft[batch:batch+12000]
        g=uv[ids_]
        l,t=np.ceil(np.min(g,1)).astype(int).T
        r,d=np.floor(np.max(g,1)).astype(int).T
        nu=np.maximum(r-l+1,0);nv=np.maximum(d-t+1,0)
        repeat=nu*nv
        f=np.repeat(np.arange(len(repeat)),repeat)
        k=np.arange(len(f))-np.repeat(np.cumsum(repeat)-repeat,repeat)
        x=l[f]+k%nu[f];y=t[f]+k//nu[f]
        dx,dy=(g[:,1]-g[:,0]).T;ex,ey=(g[:,2]-g[:,0]).T
        den=dx*ey-dy*ex
        good=np.abs(den)>1.e-10
        x0=x-g[f,0,0];y0=y-g[f,0,1]
        dd=np.where(good,den,1)
        a1=(ey[f]*x0-ex[f]*y0)/dd[f];a2=(dx[f]*y0-dy[f]*x0)/dd[f]
        ok=(x>=0)&(y>=0)&(x<nx)&(y<ny)&good[f]&(a1>=-1.e-8)&(a2>=-1.e-8)&(a1+a2<=1.00000001)
        fi=f[ok]
        at=x[ok]+nx*y[ok]
        bary=np.column_stack([1-a1[ok]-a2[ok],a1[ok],a2[ok]])
        dz=(coord[ids_[fi],2]*bary).sum(1)
        np.maximum.at(depth,at,dz)
        hi=dz>=depth[at]
        match[at[hi]]=(weights[ids_[fi[hi]]]*bary[hi,:,None]).sum(1)
    mask=(depth.reshape(ny,nx)>-1e5)
    result=match.reshape(ny,nx,2)
    # QA colours are arbitrary. A wider purple band marks the shade attribute.
    canvas=np.array([244.,242.,246.])-result[:,:,[0]]*np.array([156,152,145])[None,None,:]-result[:,:,[1]]*np.array([37,42,18])[None,None,:]
    canvas[~mask]=[220,226,232]
    return canvas,result
suffix='_alt' if '--alt' in sys.argv else ''
z=np.load(root/('lines'+suffix+'.npz'),allow_pickle=False)
ix=z['ids']
assert ix.dtype==np.int32 and np.all(np.diff(ix)>0)
assert z['ink'].dtype==z['shade'].dtype==np.float32
assert np.isin(ix,faces[mat==wrap]).all()
assert not np.isin(ix,faces[mat==8]).any()
assert np.isfinite(z['ink']).all() and np.isfinite(z['shade']).all()
assert z['ink'].min()>=0 and z['ink'].max()<=1 and z['shade'].min()>=0 and z['shade'].max()<=1
weights=np.zeros((len(ids),2))
weights[np.searchsorted(ids,ix)]=np.column_stack([z['ink'],z['shade']])
active=np.zeros(len(co),bool)
active[ix]=True
sl,nf=np.unique(mat[active[faces].any(axis=1)],return_counts=True)
assert np.isin(sl,involving).all()
assert np.all(co[ix,1]+offset[1]<0)
def fingerprint(file):
    with file.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
check=dict(source={k:fingerprint(data/k) for k in ['co.npy','offset.npy','faces.npy','mat.npy','slots.json']},
           output_sha256=fingerprint(root/('lines'+suffix+'.npz')), wrap_vertex_count=int(len(ids)),
           affected_vertices=int(len(ix)), incident_triangles_by_slot=dict(zip(sl.tolist(),nf.tolist())),
           ink_over_005=int((z['ink']>.05).sum()),shade_over_005=int((z['shade']>.05).sum()),
           ink_range=[float(z['ink'].min()),float(z['ink'].max())],
           shade_range=[float(z['shade'].min()),float(z['shade'].max())],
           no_stocking_points=True,samples_azimuth_deg=[-10,-50,45,140,180,-140],
           image_type='Interpolated attributes only. No material, lighting or camera feedback.')
(root/('verified'+suffix+'.json')).write_text(json.dumps(check,indent=2)+'\n')
for angle in [-10,-50,45,140,180,-140]:
    pix,res=probe(angle)
    if angle==-10:tiles=[]
    tiles.append(pix)
    print(angle,'peak ranges',np.round(np.percentile(np.max(res[70:970,168:280,0],axis=0),[0,5,25,50,95,100]),2))
    if len(tiles)==3:
        png(('weights_front' if angle==45 else 'weights_back')+suffix, np.hstack(tiles))
        tiles=[]

