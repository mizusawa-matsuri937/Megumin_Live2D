"""Visibility samples of actual edge and end surfaces, without moving or modifying any mesh."""
from waist_check import *
import tempfile,subprocess,struct

ANGLES=[(az,el) for el in (0,18,-18) for az in range(-75,76,15)]+[(-27,18),(52,-9),(-22,6)]
def directions(angles):
    a,b=np.radians(np.asarray(angles)).T
    return np.ascontiguousarray(np.column_stack([np.cos(a)*np.cos(b),np.sin(a)*np.cos(b),np.sin(b)]),dtype='<f8')

def trace(parts,probes,dirs):
    pts=np.vstack([a.p for a in parts])
    off=np.cumsum([0]+[len(a.p) for a in parts[:-1]])
    tri=np.vstack([x.f+k for x,k in zip(parts,off)]).astype('<u4')
    assert pts.dtype==np.float32 and tri.shape[1]==3 and np.isfinite(probes).all()
    header=struct.pack('<IIII',len(pts),len(tri),len(probes),len(dirs))
    with tempfile.TemporaryDirectory(dir=D) as temp:
        exe=temp+'/trace'
        subprocess.run(['clang++','-std=c++20','-O3',str(D/'occlusion.cpp'),'-o',exe],
                        env={**os.environ,'TMPDIR':temp},check=True)
        with subprocess.Popen([exe],cwd=temp,stdout=subprocess.PIPE,stdin=subprocess.PIPE) as proc:
            proc.stdin.write(header)
            for v,t in [(pts,'<f4'),(tri,'<u4'),(probes,'<f8'),(dirs,'<f8')]:
                proc.stdin.write(memoryview(np.ascontiguousarray(v,dtype=t)).cast('B'))
            proc.stdin.close()
            data=proc.stdout.read();assert proc.wait()==0
    return np.frombuffer(data,dtype='<i4').reshape(len(dirs),len(probes))

def ends(strap):
    a,b,c=strap.p[strap.f.T].astype('d');q=(a+b+c)/3
    n=np.cross(b-a,c-a)
    n/=np.linalg.norm(n,axis=1)[:,None]
    # Probe the end wall as well as the rounded edge. Exclude the inner belt face.
    points=[];segments=[];weights=np.vstack([[1/3]*3,np.eye(3)*.88+.04])
    for side,sgn,slope in [('R',-1,.286),('L',1,.25)]:
        d=q[:,1]*sgn+slope*(q[:,2]-.682)
        mask=(strap.zone==1)&(n[:,1]*sgn>=.22)&(d>=d.max()-.00080)
        wall=(np.abs(n[:,0])<.015)&(n[:,1]*sgn>.82)
        for end,select in [('wall',wall),('bevel',~wall)]:
            ix=np.flatnonzero(mask&select)
            assert len(ix)>0,(side,end)
            v=strap.p[strap.f[ix]].astype('d')
            points.append((weights@v).reshape(-1,3))
            segments.append((side+'_'+end,ix,n[ix]))
    return np.vstack(points),segments

def run(path,tag):
    files=sorted((STAGE/'belt').glob('*.npz'))
    parts,inputs=load_parts(files)
    strap=parts['strap']
    inputs[str(path.relative_to(STAGE))]=sha(path)
    full,info=assembled(path)
    # Restrict occluders to the local waist to avoid crediting a sleeve or arm for hiding a gap.
    around=cuts_near(full,strap.p,.039);del full
    probes,segments=ends(strap)
    dirs=directions(ANGLES)
    out=trace([around,*parts.values()],probes,dirs)
    records={};start=0
    for name,ids,norm in segments:
        m=4*len(ids);end=start+m
        test=out[:,start:end]
        front=np.repeat(dirs@norm.T>0,4,axis=1)
        samples=probes[start:end]
        visible=(test<0)&front
        seen=samples[visible.any(0)]
        rows=[]
        for a,(az,el) in enumerate(ANGLES):
            which=np.flatnonzero(visible[a])
            row=dict(azimuth=az,elevation=el,front_facing=int(front[a].sum()),visible=len(which),
                     blocked_by_host=int((front[a]&(test[a]>=0)&(test[a]<len(around.f))).sum()),
                     blocked_by_belt_group=int((front[a]&(test[a]>=len(around.f))).sum()))
            if len(which):
                row['witnesses']=[dict(face=int(ids[i//4]),xyz=samples[i].tolist()) for i in which[np.unique(np.linspace(0,len(which)-1,3,dtype=int))]]
            rows.append(row)
        records[name]=dict(triangles=len(ids),probes=m,visible_unique=len(seen),
                           visible_min=seen.min(0).tolist() if len(seen) else None,visible_max=seen.max(0).tolist() if len(seen) else None,
                           angles=rows)
        print(name,'triangles',len(ids),'unique visible',len(seen),'of',m,'views',[(r['azimuth'],r['elevation'],r['visible']) for r in rows if r['visible']],flush=True)
        start=end
    assert start==len(probes) and all(sha(STAGE/k)==h for k,h in inputs.items())
    data=dict(inputs=inputs,C25_blend=BASELINE['sha256'],results=records,method='Four interior barycentric probes per selected strap triangle. Positive azimuth toward character left, positive elevation above. Orthographic ray to nearest local garment, ignoring distances <=1e-10 BU. Front-facing probes only.')
    dst=D/(tag+'_'+hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()[:12]+'.json')
    dst.write_text(json.dumps(data,indent=2)+'\n')
    print('Saved',dst.name)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('patch',type=Path)
    ap.add_argument('--tag',default='cover')
    a=ap.parse_args()
    assert a.tag.replace('_','').isalnum()
    run(a.patch.resolve(),a.tag)

