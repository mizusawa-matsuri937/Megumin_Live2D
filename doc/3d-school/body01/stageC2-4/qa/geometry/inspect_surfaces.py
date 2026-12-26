"""C2-4 independent checks; inputs are never rewritten. Output JSON stays in qa/geometry."""
from pair import *
import argparse
from collections import Counter
BASE_HASH='22eb46617dcd7c7d02cda3c0ccd936c624d0f082215892bedeec1b92ce5835e5'
C01_HASH='6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b'

def load_hand():
    m=Mesh(BODY/'stageC2-3b/model/H02-S.glb')
    assert m.sha==BASE_HASH
    return Object('H02-S',(m.p+m.t)[:,[0,2,1]]*[1,-1,1],m.f)

def load_glove(src):
    with np.load(src,allow_pickle=False) as a:
        zone=a['zone'] if 'zone' in a else None
        return Object('glove',a['verts'],a['faces'],zone=zone)

def load_body(src):
    orig=Mesh(BODY/'stageC/compatible/C01_blender.glb')
    assert orig.sha==C01_HASH
    pts=np.asarray((orig.p+orig.t)[:,[0,2,1]]*[1,-1,1],'<f4')
    with np.load(src,allow_pickle=False) as a:
        keep=a['keep'];q=np.asarray(a['verts'],dtype='<f4');f=a['faces']
        ori=a['seam_original'];local=a['seam_local'];ranges=a['ranges']
    assert np.all(np.diff(keep)>0) and np.array_equal(q[local],pts[ori])
    vertices=np.vstack((pts,q))
    faces=np.vstack([orig.f[keep],f.astype(np.int32)+len(pts)]).astype('<i4')
    zones=np.zeros(len(faces),np.uint8)
    for k,(v0,v1,f0,f1) in enumerate(ranges,1):
        assert f[f0:f1].min()>=v0 and f[f0:f1].max()<v1
        zones[len(keep)+f0:len(keep)+f1]=k
    ids=np.r_[keep,np.arange(len(f),dtype='i4')]
    return Object('body',vertices,faces,ids,zones),dict(original_kept=len(keep),patch_faces=len(f),seam_identical_all=len(ori),
             zone_legend={'0':'kept C01, raw face numbers','1':'right lining, patch face numbers','2':'left lining, patch face numbers'})

def fit():
    cfg=json.loads((ROOT/'fit/placement.json').read_text())
    return {key:np.asarray(cfg[key]['matrix']) for key in ('R','L')}

def cuts_near(obj,points,margin=0.035):
    lo=points.min(0).astype(float)-margin;hi=points.max(0).astype(float)+margin
    ok=np.ones(len(obj.f),bool)
    for k in range(3):
        a=obj.p[:,k]
        mask=(a<lo[k])
        ok &= ~(mask[obj.f[:,0]]&mask[obj.f[:,1]]&mask[obj.f[:,2]])
        mask=(a>hi[k])
        ok &= ~(mask[obj.f[:,0]]&mask[obj.f[:,1]]&mask[obj.f[:,2]])
    return obj.subset(ok,drop_flat=True)

def near_check(engine,body,part):
    margin=.035
    sample=cuts_near(body,part.p,margin)
    assert sample is not None
    check=engine.collide(part,sample)
    assert check['min_gap_BU']<margin
    check.update(excluded_triangles_min_box_distance_BU=margin,source_body_faces=len(body.f))
    return check

def shell_check(obj,include_topology=True):
    p=obj.p
    o=np.lexsort((p[:,2],p[:,1],p[:,0]))
    q=np.r_[True,(p[o[1:]]!=p[o[:-1]]).any(1)]
    w=np.empty(len(p),'u4');w[o]=q.cumsum()-1
    points=p[o[q]];t=w[obj.f]
    good=np.empty(len(t),bool)
    surface=0.;volume=0.;smallest=np.inf
    for k in range(0,len(t),120000):
        a,b,c=points[t[k:k+120000].T].astype(float)
        n=np.cross(b-a,c-a);area=np.linalg.norm(n,axis=1)*.5
        good[k:k+len(a)]=area>0
        volume+=float((a*n).sum())/6
        surface+=float(area.sum());smallest=min(smallest,float(area.min()))
    ids=np.flatnonzero(good);t=t[good]
    key=np.sort(t,axis=1)
    order=np.lexsort((key[:,2],key[:,1],key[:,0]))
    dup=order[1:][(key[order[1:]]==key[order[:-1]]).all(1)]
    if len(dup):
        keep=np.ones(len(t),bool);keep[dup]=False
        ids=ids[keep];t=t[keep]
    del key,order
    out=dict(vertices=len(obj.p),exact_positions=len(points),triangles=len(obj.f),
             area=float(surface),signed_volume=float(volume),min_face_area=float(smallest),
             zero_area=int((~good).sum()),duplicate_faces=len(dup))
    if obj.zone is not None:out['zone_counts']={str(k):int(v) for k,v in zip(*np.unique(obj.zone,return_counts=True))}
    if include_topology:
        s,labels=adjacency(t)
        out['topology']=s
        out['euler']=int(len(np.unique(t))-sum(s['edge_incidence'].values())+len(t))
    tests=exact.sat(points,t,np.zeros(3),face_ids=ids)
    # Previous SAT wrapper reports glTF input XYZ as Blender coordinates; the inputs here already use Blender XYZ.
    for block in tests['examples'].values():
        for pair in block['largest_bbox_pairs']:
            x,y,z=pair.pop('blender_overlap_box_center')
            pair['xyz']=[x,z,-y]
            pair['source_faces']=[obj.ident(j) for j in pair['face_ids']]
    out['self']=tests
    return out

def trace_outside(hand,point):
    # +X ray from a non-grid sample. Reject borderline barycentric hits.
    x,y,z=point
    f=hand.f
    candidates=np.ones(len(f),bool)
    for dim,target in ((1,y),(2,z)):
        sign=(hand.p[:,dim]>target)
        a,b,c=[sign[f[:,k]] for k in range(3)]
        candidates &= ((a!=b)|(b!=c))
    ids=np.flatnonzero(candidates)
    a,b,c=hand.p[f[ids].T].astype(float)
    def det(p,q):return p[:,1]*q[:,2]-p[:,2]*q[:,1]
    d=det(b-a,c-a)
    with np.errstate(invalid='ignore',divide='ignore'):
        u=det(point-a,c-a)/d
        v=det(b-a,point-a)/d
        weights=np.c_[1-u-v,u,v]
    sel=(weights>=-1e-11).all(1)&(d!=0)
    if (weights[sel]<1.e-11).any():return None
    points=a[sel,0]*weights[sel,0]+b[sel,0]*weights[sel,1]+c[sel,0]*weights[sel,2]
    if len(points)%2:return None
    return dict(point=point.tolist(),crossings_positive_x=int((points>x).sum()),outside=bool((points>x).sum()%2==0))

def witness(hand,glove):
    results=[]
    for r in np.linspace(.07,.93,4):
        j=int((len(glove.f)-1)*r)
        for shift in range(5):
            p=np.array([.213456789,.317654321,.46888889])@glove.p[glove.f[j+shift]]
            ans=trace_outside(hand,p)
            if ans is not None:
                results.append(ans);break
    return results

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--body',type=Path,default=ROOT/'cuff/body.npz')
    ap.add_argument('--glove',type=Path,default=ROOT/'records/glove.npz')
    ap.add_argument('--tasks',nargs='+',choices=['hand_body','patch','glove_self','hand_glove','glove_body','placed_contacts'],required=True)
    args=ap.parse_args()
    for p in (args.body,args.glove):assert p.resolve().is_relative_to(ROOT)
    fitfile=ROOT/'fit/placement.json'
    with Engine() as engine:
        for key in args.tasks:
            report={'stage':'C2-4','test':key,'precision':'World XYZ converted to float32. Exact dyadic predicates. Double distances.'}
            paths=[]
            hand=body=glove=None
            if key in ('hand_body','glove_body','patch'):
                paths.append(args.body)
                body,report['body']=load_body(args.body)
            if key in ('hand_body','hand_glove','placed_contacts'):
                hand=load_hand();report['H02_S']=BASE_HASH
            if key in ('hand_glove','glove_self','glove_body','placed_contacts'):
                glove=load_glove(args.glove);paths.append(args.glove)
            if key in ('hand_body','glove_body','placed_contacts'):paths.append(fitfile)
            report['inputs']={p.name:sha(p) for p in paths}
            print('Starting',key,report['inputs'],flush=True)
            if key=='glove_self':
                report['glove']=shell_check(glove)
                r=report['glove']
                print('glove',r['triangles'],r['zero_area'],r['topology'],r['self']['abnormal_pairs'],flush=True)
            if key=='hand_glove':
                report['result']=engine.collide(hand,glove)
                print(report['result'],flush=True)
                if report['result']['contact_pairs']==0:report['glove_outside_hand_samples']=witness(hand,glove)
            if key in ('hand_body','glove_body','placed_contacts'):
                for s,m in fit().items():
                    if key=='placed_contacts':
                        r=engine.collide(hand.placed(s,m),glove.placed(s,m))
                    else:
                        item=(hand if key=='hand_body' else glove).placed(s,m)
                        r=near_check(engine,body,item)
                        del item
                    report[s]=r;print(s,r,flush=True)
            if key=='patch':
                for k,s in enumerate(('R','L'),1):
                    ids=np.unique(body.f[body.zone==k])
                    test=cuts_near(body,body.p[ids],margin=.0002)
                    report[s]=shell_check(test,include_topology=False)
                    print(s,report[s]['self']['abnormal_pairs'],flush=True)
                    del test
            assert report['inputs']=={p.name:sha(p) for p in paths}
            fingerprint=hashlib.sha256(json.dumps(report['inputs'],sort_keys=True).encode()).hexdigest()[:10]
            path=D/(key+'_'+fingerprint+'.json')
            path.write_text(json.dumps(report,indent=2)+'\n')
            print(path.name,flush=True)

if __name__=='__main__':main()

