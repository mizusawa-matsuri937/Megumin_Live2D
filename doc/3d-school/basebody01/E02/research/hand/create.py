"""Recover the original 62 UV disks, dequantize continuously and test every pair."""
from solve import *

def write(side,values):
    dst=here/('atlas_'+side+'.npy')
    if dst.exists():
        assert np.array_equal(np.load(dst,mmap_mode='r'),values), 'Refusing to replace a different candidate'
    else:
        scratch=here/('staging_'+side+'.npy')
        np.save(scratch,values)
        scratch.rename(dst)

def quality(q,t):
    out=np.empty(len(t),float)
    for j in range(0,len(t),120000):
        a,b,c=q[t[j:j+120000].T].astype(float)
        out[j:j+len(a)]=2*np.sqrt(3)*cross(b-a,c-a)/(((b-a)**2+(c-a)**2+(c-b)**2).sum(1))
    return out

def generate():
    begin=time.monotonic()
    lib=cc()
    V,f,u,cut=raw()
    v,t,q,c,e,counts=charts(lib,V,f,u)
    refs={'coordinates_sha256':digest(V),'faces_sha256':digest(f),'uv_sha256':digest(u),'hand_keep_sha256':digest(cut)}
    B=border(t,e)
    o=q.copy();a0=area(o,t)
    assert (a0==0.).sum()==34151 and (a0<0.).sum()==875
    chart_vertices=np.empty(len(v),'i');chart_vertices[t]=c[:,None]
    cs=[]
    for ring in loops(t,e):
        label=int(chart_vertices[ring[0]])
        assert (chart_vertices[ring]==label).all()
        k=len(ring);m=int((chart_vertices==label).sum());n=int((c==label).sum())
        chi=m-(3*n+k)//2+n
        assert chi==1
        cs.append(dict(id=label,triangles=n,vertices=m,boundary_edges=k,euler=chi))
    assert len(cs)==counts[1] and len(set(x['id'] for x in cs))==len(cs)
    relax(lib,v,t,q,B,steps=5,screen=.08,margin=.26)
    ar=area(q,t)
    shape(lib,t,q,area=.20,quality=.17,steps=150)
    qint=quant(q)
    a=area(qint,t)
    assert a.min()>0
    n,x=overlap(lib,t,qint,c)
    assert not x.size,n
    norm=qint.astype('f4')/np.float32(UNIT)
    print('unit',UNIT,'quality',stats(quality(qint,t)),'pairs',n,'min',norm.min(0),'max',norm.max(0),flush=True)
    R=norm[t]
    L=R[:,[0,2,1]].copy()
    L[:,:,0]=np.float32(1)-L[:,:,0]
    vl,fl,ul,cl=raw('L')
    assert np.array_equal(cl,cut)
    assert np.array_equal(fl,f[:,[0,2,1]])
    assert np.array_equal(ul,u[:,[0,2,1]])
    write('R',R);write('L',L)
    metadata=dict(input_r=refs,input_l=dict(coordinates_sha256=digest(vl),faces_sha256=digest(fl),uv_sha256=digest(ul),hand_keep_sha256=digest(cl)),
        original_counts=dict(zero=int((a0==0).sum()),reversed=int((a0<0).sum()),disks=int(counts[1]),cut_uv_vertices=len(v),
            monolithic_edges=int(counts[3]),boundary_edges=int(counts[2]),open_edges_3d=int(counts[4])),
        steps=dict(mean_value=5,interior_screen=.08,boundary_screen=.26,inverted_after_relax=int((ar<=0).sum()),
              orientation_sweeps=150,signed_area2_floor_in_texels=.20,quality_floor=.17),
        quantization_grid=UNIT,border_texels_4K=4,quantiles=[0,.001,.01,.1,.5,.9,.99,.999,1],
        displacement_texels_before_inset=stats(np.linalg.norm(q-o,axis=1)),
        uv_quality_4sqrt3_area_over_sum_edge_sq=stats(quality(qint,t),7),
        area_unit=stats(a/(2.*UNIT**2),14),sum_area_unit=float(a.sum()/(2.*UNIT**2)),
        bounding_boxes_tested=n.tolist(),charts=sorted(cs,key=lambda d:d['id']),
        peak_rss_MiB=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1048576,2),
        elapsed_seconds=round(time.monotonic()-begin,3))
    (here/'generation.json').write_text(json.dumps(metadata,indent=2)+'\n')
    memory()
if __name__=='__main__':generate()
