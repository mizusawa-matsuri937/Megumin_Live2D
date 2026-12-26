"""Formal A01 collision, closest-pair, local neck and static pose audit."""
from run import *
import hashlib
from itertools import product
BASE=ROOT.parents[1]
PATCH=ROOT.parent/'neck'/'patch.npz'
FIT=BASE/'records'/'transforms.json'
PIVOT=[.064,0,.960]
STEPS=[.25,.5,.75,1.,1.5,2.,2.5,3.,3.5,4.,4.5,5.,6.,7.,8.,9.,10.]

def audit_neck(b):
    d=np.load(WORK/'body01.npz')
    v,ids,f,m=d['v'],d['ids'],d['f'],d['mat']
    w=substitute(v,ids,PATCH)
    changed=np.any(v!=w,axis=1)
    moved=changed[f].any(axis=1)
    assert (m[moved]==22).all()
    A,B,C=v[f[moved]].astype('f8').transpose(1,0,2)
    D,E,F=w[f[moved]].astype('f8').transpose(1,0,2)
    n0=np.cross(B-A,C-A);n1=np.cross(E-D,F-D)
    norm0=np.linalg.norm(n0,axis=1);norm1=np.linalg.norm(n1,axis=1)
    corr=np.sum(n0*n1,axis=1)/(norm0*norm1)
    out={'moved_vertices':int(changed.sum()),'affected_triangles':int(moved.sum()),
         'affected_materials':np.unique(m[moved]).tolist(),
         'zero_area_before_after':[int((norm0==0).sum()),int((norm1==0).sum())],
         'normals_rotated_90_or_more':int((corr<=0).sum()),'min_cos':float(np.nanmin(corr)),
         'min_area_ratio':float(np.nanmin(norm1/norm0))}
    for label,p in [('before',v),('after',w)]:
        n=Mesh(*compact(p,f[m==22]))
        out[label]={
            'self_nonadjacent':n.check(n,ignore_shared=True,overlap_only=True),
            'host_nonadjacent':n.check(b['host'],ignore_shared=True,overlap_only=True),
            'collar':n.check(b['collar']),
            'other_components':{k:n.check(other,overlap_only=True)['contacts'] for k,other in b.items() if k not in ('neck','host','collar')},
        }
    return out

def bounding(m):
    # Conservative containment from entire D02 vertex cloud and C26B Z extrema.
    h=np.load(WORK/'head_all.npy',mmap_mode='r')
    lo=h.min(axis=0);hi=h.max(axis=0)
    l=lo.copy();l[2]=.66
    def zmin(l):return min((m@[*p,1])[2] for p in product(*zip(l,hi)))
    return dict(omitted_head_min_z_minus_body_max=float(zmin(l)-.9808961),head_min_z_minus_omitted_body_max=float(zmin(lo)-.705))

def scan(h,b,m):
    for axis in ['z','y','x']:
        for sign in (-1,1):
            for step in STEPS:
                q=rot(axis,step*sign,PIVOT)@m
                br={}
                for side,a in h.items():
                    a.pose(q)
                    for name,other in b.items():
                        if name=='neck' and side=='face':continue
                        r=a.check(other,overlap_only=True)
                        if r['contacts']:br[side+' / '+name]=r['contacts']
                jd=h['face'].check(b['neck'],overlap_only=True)['contacts']
                bound=bounding(q)
                assert min(bound.values())>0
                yield dict(axis=axis,angle=step*sign,unwanted_contacts=br,face_neck_contacts=jd,**bound)

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=ROOT/'final.json')
    p.add_argument('--fast',action='store_true')
    p.add_argument('--matrix',type=Path,default=FIT)
    args=p.parse_args()
    fitted=json.loads(args.matrix.read_text())
    m=np.array(fitted['fit'] if isinstance(fitted,dict) else fitted)
    b=body(patch=PATCH);h=head(uv=True)
    record=dict(matrix=m.tolist(),pivot=PIVOT,clip_bound=bounding(m),
                sha256_patch=digest(PATCH),sha256_transforms=digest(args.matrix),
                head_triangle_counts={k:v.n for k,v in h.items()},body_triangle_counts={k:v.n for k,v in b.items()})
    record['static']=check(h,b,m,True,False,False)
    record['neck']=audit_neck(b)
    for s,r in record['static'].items():
        print(s,'neck',r['neck'],'closest clothing',sorted([(e['distance_BU'],k)for k,e in r.items() if k!='neck'])[:2],flush=True)
    print('neck check',record['neck'],flush=True)
    if not args.fast:
        record['rotations']=list(scan(h,b,m))
        first={}
        for r in record['rotations']:
            sign='+' if r['angle']>0 else '-'
            for pair in r['unwanted_contacts']:
                key=('neck' if pair.endswith('neck') else 'clothing')+'_'+sign+r['axis']
                first.setdefault(key,[r['angle'],pair])
        record['first_sample_with_contact']=first
        print('first',first,flush=True)
    args.out.write_text(json.dumps(record,indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':main()
