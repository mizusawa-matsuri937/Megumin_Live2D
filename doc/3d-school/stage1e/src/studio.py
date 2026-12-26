"""Orthographic studio for static shape development. No changes to Blender files."""
import math,argparse,json,subprocess,sys,tempfile,struct,zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
D=Path(__file__).resolve().parents[1]
R=D/'work/root'
def png(path,rgba,w,h):
    def chunk(k,v):return struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v))
    data=b''.join(b'\0'+rgba[i:i+w*4] for i in range(0,len(rgba),4*w))
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',w,h,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(data,4))+chunk(b'IEND',b''))
def read(n):
    x=np.fromfile(R/(n+'.tri'),'<f4').reshape(-1,23)
    tab=json.loads((R/(n+'.json')).read_text())
    out={};i=0
    for name,m in tab.items():
        count=m['tri'];out[name]=(m['part'],x[i:i+count]);i+=count
    assert i==len(x)
    return out
def select(n,kind='hair',wardrobe='base'):
    base=read(wardrobe)
    local=read(n) if n!=wardrobe else base
    have=set(item[0] for item in local.values())
    local.update({name:v for name,v in base.items() if v[0] not in have})
    def keep(key,part):
        if kind in ('clay','black'):return key.startswith(('Face.Head','Face.Ear','Face.Antihelix'))
        if kind=='orbit':return key.startswith(('Face.Head','Face.Iris','Face.Catch','Face.Tick','Face.Spark','Face.Bounce'))
        if kind in ('face','flat'):return part=='face'
        if kind=='hair':return part in ('face','hair') or key=='01_Neck' or part=='uniform'
        return True
    return np.vstack([v for k,(part,v) in sorted(local.items()) if keep(k,part)])
def draw(tri,N,a,b,z,span,mode,aa,raw,screen_x=0):
    offset=screen_x/math.cos(math.radians(a)) if screen_x else 0
    cmd=[D/'work/preview',tri,raw,N,N,aa,offset,z+offset*math.tan(math.radians(b))*math.sin(math.radians(a)),span,a,b,mode]
    subprocess.run(list(map(str,cmd)),check=True)
    return np.fromfile(raw,np.uint8).reshape(N,N,4)
def plate(names,views,out,kind='hair',N=512,aa=2,z=1335,span=311,screen_x=0):
    dest=D/out;dest.parent.mkdir(parents=True,exist_ok=True)
    mode={'clay':1,'flat':2,'black':2,'orbit':2}.get(kind,0)
    with tempfile.TemporaryDirectory() as temp:
        for i,k in enumerate(names):
            f=Path(temp)/str(i)
            t=select(k,kind)
            if kind=='black':t[:,18:21]=0
            t.tofile(f)
        raster=np.empty((len(names)*N,len(views)*N,4),'u1')
        def cell(i):
            y,x=divmod(i,len(views))
            a,b=views[x]
            raw=Path(temp)/(str(i)+'.rgba')
            pic=draw(Path(temp)/str(y),N,a,b,z,span,mode,aa,raw,screen_x)
            raster[y*N:(y+1)*N,x*N:(x+1)*N]=pic
        with ThreadPoolExecutor(4) as pool:list(pool.map(cell,range(len(names)*len(views))))
        png(dest,raster.tobytes(),raster.shape[1],raster.shape[0])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('names')
    p.add_argument('views')
    p.add_argument('out')
    p.add_argument('kind',nargs='?',default='hair')
    p.add_argument('n',type=int,nargs='?',default=516)
    p.add_argument('z',type=float,nargs='?',default=1335)
    p.add_argument('span',type=float,nargs='?',default=311)
    p.add_argument('--screen-x',type=float,default=0)
    a=p.parse_args()
    plate(a.names.split(','),[tuple(map(float,q.split('/'))) for q in a.views.split(',')],a.out,a.kind,a.n,2,a.z,a.span,a.screen_x)
