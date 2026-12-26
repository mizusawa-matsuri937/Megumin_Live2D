"""Read-only colour and projection checks for jaw and nape cameras. No render is edited."""
from pathlib import Path
import sys, json, ctypes, subprocess, tempfile, argparse, hashlib
import numpy as np
from PIL import Image
HERE=Path(__file__).resolve().parent
A=HERE.parents[1]
PREV=A.parent/'assembly01'
sys.path.insert(0,str(PREV/'research/material'))
from sample import lab,patch,delta,measure,BASE as baseline,PATHS
WORK=A/'work'
def load(where): return json.loads(where.read_text())
def sha(where): return hashlib.sha256(where.read_bytes()).hexdigest()
def compile_draw():
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        target=Path(tmp)/'projection.dylib'
        subprocess.run(['clang++','-std=c++17','-O3','-Wall','-Wextra','-dynamiclib',str(HERE/'visibility.cpp'),'-o',str(target)],check=True)
        lib=ctypes.CDLL(str(target));ptr=ctypes.c_void_p
        lib.draw.argtypes=[ptr,ptr,ptr]+[ctypes.c_int]*4+[ptr,ptr,ptr]
        lib.draw.restype=None
        return lib.draw
def geometric_selection(frame):
    origin,az,el,scale=frame
    a,b=np.radians([az,el]);c,s=np.cos(a),np.sin(a)
    m=np.eye(4);m[:3,0]=[-s,c,0];m[:3,1]=[-c*np.sin(b),-s*np.sin(b),np.cos(b)];m[:3,2]=[c*np.cos(b),s*np.cos(b),np.sin(b)]
    m[:3,3]=np.array(origin)+2.7*m[:3,2]
    return dict(m=m,scale=scale)
def load_geometry(name,substitution=None,a01=False):
    src=np.load(WORK/(name+'.npz'))
    x,f,ids=src['v'].astype('f8'),src['f'],src['ids']
    if substitution:
        pp=np.load(substitution)
        key=np.searchsorted(ids,pp['ids'])
        assert np.array_equal(ids[key],pp['ids'])
        x[key]=pp['v']
    if name=='head':
        mat=np.array(load((PREV if a01 else A)/'records/transforms.json')['fit'])
        x=x@mat[:3,:3].T+mat[:3,3]
        kind=1+2*(np.load(WORK/'head_hair.npy')>.5).astype('i1')
    elif name=='body01':kind=np.where(src['mat']==22,2,4).astype('i1')
    else:kind=np.full(len(f),4,dtype='i1')
    return x,f,kind
def trim(x,f,k):
    # Keep triangles crossing our measurement window, including the jaw, ear, neck and hair.
    keep=(x[:,2]>.902)&(x[:,2]<1.044)
    r=keep[f].any(1);fac=f[r]
    sel=np.zeros(len(x),bool);sel[fac]=True
    remap=sel.cumsum(dtype=np.int32)-1
    return x[sel],remap[fac],k[r]
def scene(patch,locks,a01):
    head=trim(*load_geometry('head',locks,a01))
    body=trim(*load_geometry('body01',patch))
    collar=[trim(*load_geometry('body%02d'%i))for i in (6,7,8,9)]
    return [head,body]+collar
def project(x,m,scale,w,h):
    m=np.array(m)
    p=(x-m[:3,3])@m[:3,:3]
    p[:,:2]=p[:,:2]*np.array([1,-1])*max(w,h)/scale+np.array([w/2,h/2])
    return p
def visible(obs,cam,im,func):
    h,w=im.shape[:2]
    depth=np.full((h,w),-1e3,'f8')
    kind=np.zeros((h,w),'i1')
    sec=np.full((2,h,w),-1.e3,'f8')
    for x,f,k in obs:
        p=np.ascontiguousarray(project(x,cam['m'],cam['scale'],w,h))
        assert p.dtype==np.float64 and f.dtype==np.int32 and k.dtype==np.int8 and f.flags.c_contiguous and k.flags.c_contiguous
        func(p.ctypes.data,f.ctypes.data,k.ctypes.data,len(f),w,h,w*h,depth.ctypes.data,kind.ctypes.data,sec.ctypes.data)
    return kind,depth,sec
def transitions(k,z,sec,arr,axis):
    a,b=(1,0) if axis==0 else (0,1)
    ng=k[:-1,:-1];other=k[a:a+k.shape[0]-1,b:b+k.shape[1]-1]
    ij=np.argwhere(ng*other==2)
    out=[]
    for y,x in ij[::max(1,len(ij)//240)]:
        if x<6 or x>=arr.shape[1]-6 or y<6 or y>=arr.shape[0]-6:continue
        blocks=[]
        for yy,xx in ((y-a*3,x-b*3),(y+a*4,x+b*4)):
            if not np.all(k[yy-1:yy+2,xx-1:xx+2]==k[yy,xx]):break
            blocks.append((int(k[yy,xx]),np.median(arr[yy-1:yy+2,xx-1:xx+2,:3],(0,1)).astype(int)))
        if len(blocks)<2 or set(j for j,_ in blocks)!={1,2}:continue
        sample=dict(blocks)
        dz=abs(z[y,x]-z[y+a,x+b])
        ds=[sec[0,y,x]-sec[1,y,x],sec[0,y+a,x+b]-sec[1,y+a,x+b]]
        direct=bool(max(abs(t)for t in ds)<.0008 and dz<.0005)
        out.append(dict(x=int(x),y=int(y),axis=axis,direct=direct,dz=round(float(dz),7),rgb_jaw=sample[1].tolist(),rgb_neck=sample[2].tolist(),dE76=round(float(np.linalg.norm(lab(sample[1])-lab(sample[2]))),3)))
    return out
def coverage(k,im,camera):
    n=k==2
    out={}
    if n.any():
        y,x=np.nonzero(n)
        for frac in (.1,.5,.9):
            j=np.quantile(y,frac)
            xx=x[np.abs(y-j)<3]
            if not len(xx):continue
            i=int(np.median(xx));j=int(j)
            if (k[j-1:j+2,i-1:i+2]==2).all():out[str(frac)]=patch(im,(i,j,1))
    return out
def measure_frame(path,camera,obs,draw):
    with Image.open(path) as image:im=np.array(image.convert('RGB'))
    k,z,sec=visible(obs,camera,im,draw)
    out=transitions(k,z,sec,im,0)+transitions(k,z,sec,im,1)
    direct=[v['dE76'] for v in out if v['direct']]
    occluded=[v['dE76'] for v in out if not v['direct']]
    def quantile(a):return np.round(np.percentile(a,[10,50,90]),2).tolist() if a else []
    native=dict(size=[im.shape[1],im.shape[0]],sha256=sha(path),visible_neck=int((k==2).sum()),points=coverage(k,im,camera),
                direct_count=len(direct),direct_p10_p50_p90=quantile(direct),other_count=len(occluded),other_p10_p50_p90=quantile(occluded),edges=out)
    print(path.stem,native['visible_neck'],len(direct),quantile(direct),len(occluded),quantile(occluded))
    if path.stem=='rearL' and im.shape[0]==1536:
        labels={0:'background',1:'head skin',2:'neck',3:'D02 hair region',4:'garment'}
        native['ear_fringe']=[dict(x=i,y=j,part=labels[int(k[j,i])],rgb=im[j,i,:3].astype(int).tolist()) for i,j in ((880,280),(895,290),(895,300),(910,320))]
    return native
def main():
    p=argparse.ArgumentParser()
    p.add_argument('label');p.add_argument('--patch',default='patch.npz');p.add_argument('--locks',default='patch.npz')
    p.add_argument('--no-locks',action='store_true')
    args=p.parse_args()
    prior=args.label=='A01';official=args.label=='A02'
    patch_path=(PREV if prior else A)/'research/neck'/args.patch
    lock_path=None if prior or args.no_locks else A/'research/locks'/args.locks
    draw=compile_draw()
    obs=scene(patch_path,lock_path,prior)
    camdir=A if official else PREV
    cameras={s['id']:s for s in load(camdir/'records/shots.json')}
    if prior and (A/'records/baseline_shots.json').exists():cameras.update({row['id']:row for row in load(A/'records/baseline_shots.json')})
    if not prior and not official:
        for ident,angle in [('neckL',90),('neckR',-90),('rearL',105),('rearR',-105)]:
            cameras[ident]=geometric_selection(((.039,0,.952),angle,0,.109))
        if args.label!='pilot':cameras.update({row['id']:row for row in load(A/'records/baseline_shots.json')})
    path=PREV/'review/color' if prior else A/'review/color' if official else A/'research'/args.label
    data=dict(patch=sha(patch_path),locks=sha(lock_path) if lock_path else None,shots={})
    if official:
        model=load(A/'records/reopened.json')['sha256']
        records={x['id']:x for x in (json.loads(line) for line in (A/'records/render.jsonl').read_text().splitlines()) if x['model_sha256']==model and x['mode']=='color'}
        used=load(A/'records/assembly.json')['treatment']['patches']
        for part,name in [('neck','patch'),('locks','locks')]:assert used[part]['sha256']==data[name]
        data['model_sha256']=model
        data['camera_file_sha256']=sha(A/'records/shots.json')
    for k in ('jawL','jawR','neckL','neckR','rearL','rearR','low','under','napeL','napeR','jaw','half_front','half_l90','half_r90','front','half_l45','half_r45'):
        file=path/(k+'.png')
        if prior and k in ('rearL','rearR'):file=A/'research/baseline'/(k+'.png')
        if not file.exists() or k not in cameras:continue
        if official and k not in records:continue
        data['shots'][k]=measure_frame(file,cameras[k],obs,draw)
        if official:assert data['shots'][k]['sha256']==records[k]['sha256']
    (HERE/(args.label+'_visibility.json')).write_text(json.dumps(data,ensure_ascii=False)+'\n')
if __name__=='__main__':main()
