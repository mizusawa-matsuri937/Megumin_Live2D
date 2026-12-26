"""A02 batch, double precision. See README.md for arguments and scope."""
from geom import Mesh,rot,ROOT
import numpy as np
from pathlib import Path
import json,time,argparse,sys
WORK=ROOT.parents[1]/'work'
IDS=[1,*range(6,19)]
LABELS={1:'host',6:'tie_loop',7:'collar',8:'knot',9:'tie',10:'clasp_support',11:'shawl',12:'facing',13:'braid_a',14:'braid_b',15:'ribbon_R',16:'ribbon_L',17:'clasp',18:'clasp_clip'}
def compact(v,f):
    used=np.zeros(len(v),bool)
    used[f]=True
    idx=np.cumsum(used,dtype=np.int32)-1
    return v[used],idx[f]

def substitute(v,ids,patch):
    with np.load(patch) as p:
        idx=np.searchsorted(ids,p['ids'])
        assert np.array_equal(ids[idx],p['ids'])
        v=v.copy()
        v[idx]=p['v']
    return v
def body(path=WORK,ids=IDS,include_neck=True,patch=None):
    result={}
    for i in ids:
        with np.load(Path(path)/('body%02d.npz'%i)) as d:
            v=d['v'];f=d['f'];m=d['mat']
            if patch and i==1:v=substitute(v,d['ids'],patch)
        if i==1:
            # C26B host is a single continuous surface. Treat only pure neck faces as skin.
            result['host']=Mesh(*compact(v,f[m!=22]))
            if include_neck:result['neck']=Mesh(*compact(v,f[m==22]))
        else: result[LABELS[i]]=Mesh(v,f)
    return result

def head(path=WORK,locks_only=False,uv=False,patch=None):
    with np.load(Path(path)/'head.npz') as d:
        v=d['v'];f=d['f'];ids=d['ids']
    v=np.array(v,dtype=np.float64)
    x,y,z=v[f[:,0]].T
    lock=(z<.355)|((abs(y)>.092)&(z<.411)&(x>0))
    if uv:
        hair=np.load(Path(path)/'head_hair.npy')>.5
        lock &= hair
    if patch:
        w=substitute(v,ids,patch)
        changed=np.any(w!=v,1)
        if uv:lock|=(changed[f].any(1)&hair)
        v=w
    result={s:Mesh(*compact(v,f[lock&side]))for s,side in [('R',y<0),('L',y>0)]}
    if not locks_only:
        if uv:
            result['hair']=Mesh(*compact(v,f[~lock&hair]))
            result['face']=Mesh(*compact(v,f[~hair]))
        else:result['rest']=Mesh(*compact(v,f[~lock]))
    return result

def fit(tx=.043,chin=.949,H=.20495,ty=-.00008,pitch=0):
    s=H/.6077567636966705
    m=np.diag([s,s,s,1])
    m[:3,3]=[tx,ty,chin-.37295612692832947*s]
    return rot('y',pitch,(tx,0,chin))@m

def check(h,b,m,depth=True,overlap=False,verbose=False):
    record={}
    for side,a in h.items():
        a.pose(m)
        rec={}
        for name,q in b.items():
            t=time.monotonic()
            r=a.check(q,overlap_only=overlap)
            if depth and side in ('R','L'):r.update(a.xgap(q))
            rec[name]=r
            if verbose and (r['contacts']>0 or 'x_gap_BU' in r or r.get('distance_BU',1)<.003):
                print(side,name,'overlaps',r['contacts'],'d=',round(r.get('distance_BU',-1),7),'xGap',round(r.get('x_gap_BU',-1),7),'at',np.round(r.get('front_surface',r.get('point_a',[])),5),'dt',round(time.monotonic()-t,2),flush=True)
        record[side]=rec
    return record

def cli():
    p=argparse.ArgumentParser()
    p.add_argument('--fit',nargs=5,type=float,metavar=('TX','CHIN','H','TY','PITCH'))
    p.add_argument('--matrix',help='JSON array or JSON file containing 4x4 matrix or mapping of label to matrix')
    p.add_argument('--body',type=Path,default=WORK)
    p.add_argument('--head',type=Path,default=WORK)
    p.add_argument('--neck',type=Path)
    p.add_argument('--locks',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--no-depth',action='store_true')
    p.add_argument('--locks-only',action='store_true')
    p.add_argument('--overlap-only',action='store_true')
    p.add_argument('--uv',action='store_true')
    p.add_argument('--ids',type=int,nargs='+',default=IDS)
    args=p.parse_args()
    mats={'default':fit(*(args.fit or [])).tolist()}
    if args.matrix:
        m=json.loads(args.matrix if args.matrix.lstrip()[0] in '[{' else Path(args.matrix).read_text())
        mats=m if isinstance(m,dict) else {'matrix':m}
    start=time.monotonic()
    h=head(args.head,args.locks_only,args.uv,args.locks)
    b=body(args.body,args.ids,patch=args.neck)
    print('Meshes', {s:a.n for s,a in (h|b).items()}, 'built',round(time.monotonic()-start,2),flush=True)
    records={}
    for k,m in mats.items():
        print(k,m,flush=True)
        records[k]=dict(matrix=m,checks=check(h,b,m,not args.no_depth,args.overlap_only,True))
        print('elapsed',round(time.monotonic()-start,2),flush=True)
    if args.out: args.out.write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':cli()
