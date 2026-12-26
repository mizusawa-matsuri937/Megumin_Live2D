"""Sample the inner coat lip and far strap edge together in orthographic views."""
from side_gap import *
def bend(s,extent):
    p=s.p.astype('d')*1000
    y=p[:,1].copy()
    # Trial lateral extension with unchanged frontal curvature.
    r=np.clip((abs(y)-31.)/5.,0.,1.);h=r*r*(3.-2.*r)
    dx=np.sign(y)*extent*h
    p[:,1]+=dx
    p[:,0]+=-.00235*((y+dx)**2-y*y)
    p[:,2]+=-.012*dx
    return Object(s.name,p*.001,s.f,zone=s.zone)
angles=[(52,-9),(-52,-9),(45,0),(-45,0),(60,0),(-60,0),(52,10),(-52,10),(30,0),(-30,0),(65,0),(-65,0)]
def gen_points(az,el):
    sig=-np.sign(az)
    center,w,h,unit,d,u,v=camera(exact=(az,el)==(52,-9),angle=(az,el))
    if az<0:center[1]=-center[1]
    r=np.arange(245,385,2)
    c=np.arange(72,254) if az>0 else np.arange(w-73,w-255,-1)
    i,j=np.meshgrid(c,r)
    origin=(center+.5*d+(i[...,None]+.5-w/2)*unit*u-(j[...,None]+.5-h/2)*unit*v).reshape(-1,3)
    return origin,-d,r,c
def inspect(body,other,strap,angles=angles):
    m=cuts_near(body,strap.p,.050)
    models=[m,strap,*other.values()]
    mat=np.full(len(m.f),1)
    q=np.load(STAGE/'cloth/regions.npz')
    flags=np.zeros(3613897,bool);flags[q['ids']]=np.isin(q['keys'][q['zone']],['skirt','skirt_inner'])
    mp=m.zone==0;mat[mp]=np.where(flags[m.ids[mp]],2,1)
    mat[m.zone==11]=2
    names=np.concatenate([mat,np.full(len(strap.f),3),*[np.full(len(a.f),4) for a in other.values()],np.array([0])])
    pts,dirs,ys,xs=zip(*(gen_points(a,b) for a,b in angles))
    pts=np.vstack(pts);dirs=np.array(dirs)
    # Trace each camera only on its corresponding probe block.
    def matched_trace():
        source=(D/'occlusion.cpp').read_text()
        source=source.replace('std::vector<int32_t> results(probes.size());','int block=0;int span=probes.size()/dirs.size(); std::vector<int32_t> results(span);')
        source=source.replace('for(const auto& s:probes){','for(int i=0;i<span;i++){const auto& s=probes[block*span+i];')
        source=source.replace('assert(fwrite(results.data()', 'block++;assert(fwrite(results.data()')
        verts=np.vstack([a.p for a in models])
        off=np.cumsum([0]+[len(a.p) for a in models[:-1]])
        tri=np.vstack([x.f+k for x,k in zip(models,off)]).astype('<u4')
        header=struct.pack('<IIII',len(verts),len(tri),len(pts),len(dirs))
        with tempfile.TemporaryDirectory(dir=D) as temp:
            exe=temp+'/trace'
            subprocess.run(['clang++','-std=c++20','-O3','-x','c++','-','-o',exe],input=source.encode(),
                            env={**os.environ,'TMPDIR':temp},check=True)
            with subprocess.Popen([exe],cwd=temp,stdout=subprocess.PIPE,stdin=subprocess.PIPE) as proc:
                proc.stdin.write(header)
                for v,t in [(verts,'<f4'),(tri,'<u4'),(pts,'<f8'),(dirs,'<f8')]:
                    proc.stdin.write(memoryview(np.ascontiguousarray(v,dtype=t)).cast('B'))
                proc.stdin.close()
                data=proc.stdout.read();assert proc.wait()==0
        return np.frombuffer(data,dtype='<i4').reshape(len(dirs),len(ys[0]),len(xs[0]))
    out=matched_trace()
    desc=names[out]
    rows=[]
    for (a,e),frame in zip(angles,desc):
        gaps=[]
        for j,row in enumerate(frame):
            if 3 not in row:continue
            i=np.flatnonzero(row==3)[0];k=i
            while k>0 and row[k-1]==2:k-=1
            if i>0:gaps.append(i-k)
        rec={'az':a,'elevation':e,'rows':len(gaps),'pink_gap_px':[int(np.min(gaps)),float(np.median(gaps)),int(np.max(gaps))] if gaps else None,'gap_rows':int(np.count_nonzero(gaps))}
        print(a,e,'lines',len(gaps),'gap',rec['pink_gap_px'],'nz',rec['gap_rows'],flush=True)
        rows.append(rec)
    return rows
if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    obj,_=assembled(path)
    p,inputs=load_parts(sorted((STAGE/'belt').glob('*.npz')))
    s=p.pop('strap')
    span=list(map(float,sys.argv[2:])) or [0.]
    near=cuts_near(obj,s.p,.012)
    with Engine() as e:
        for extent in span:
            print('Trial depth',extent,flush=True)
            g=bend(s,extent)
            for side in (-1.,1.):
                hit=e.collide(near,g.subset((g.p[g.f,1].mean(1)*side>.031)))
                print(side,'penetrations',hit['crossings'],'min',hit['min_gap_BU'],flush=True)
            result=inspect(obj,p,g)
            if extent==0.:
                dst=D/('coverage_'+sha(path)[:12]+'_'+inputs['belt/strap.npz'][:10]+'.json')
                dst.write_text(json.dumps(dict(inputs=inputs,patch=sha(path),sampling='unit .129/759 BU. Screen rows 245..383 step 2. Base camera +52 -9, mirror target for negative azimuth.',rows=result),indent=2)+'\n')

