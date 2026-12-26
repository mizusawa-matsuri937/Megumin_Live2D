"""Static signed-distance sampling of E01 proxy meshes on evaluated surfaces.
Run Blender --background --factory-startup -P margin.py -- K [S].
Surface export includes contact plugs, so signed clearance to the union is
estimated by the largest signed distance of the participating parts (inside +).
This is only a lower bound inside the union. One-sided inspection on the
whole trunk excludes palm-only silhouettes. Hand checked in its native frame.
"""
from pathlib import Path
import numpy as np
import json,sys,hashlib
from mathutils.bvhtree import BVHTree
here=Path(__file__).resolve().parent
E=here.parents[1]
sys.path.insert(0,str(E/'src'))
import joints
from hair_check import _cross_edges
r=joints.validate(joints.record())
models=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else ['K']
def tree(v,f):
    return BVHTree.FromPolygons(v,f,all_triangles=True)
def signed(t,P,scale=1.):
    # Use face-normal sidedness only away from degenerate triangles.
    def score(p):
        nearest,norm,index,d=t.find_nearest(p)
        return d if np.dot(p-np.asarray(nearest),norm)<0 else -d
    return np.array([score(p) for p in P])*scale
def classify(x,v,f,y,w,g,signed_other):
    hits=x.overlap(y)
    if not hits:return {'pairs':0,'not_internal':0}
    i,j=np.array(hits).T
    s,t=v[f[i]],w[g[j]]
    ends=[{} for _ in hits]
    for tri,other in ((s,t),(t,s)):
        indices,pts=_cross_edges(tri,other)
        for ix,point in zip(indices,pts):
            ends[ix][tuple(np.round(point,10))]=point
    intervals=np.array([list(x.values()) for x in ends if len(x)==2])
    uncertain=sum(len(x)!=2 for x in ends)
    if not len(intervals):return {'pairs':len(hits),'not_internal':len(hits)}
    xyz=intervals.mean(1)
    gap=signed_other(xyz)
    edge=.5*np.linalg.norm(intervals[:,0]-intervals[:,1],axis=1)
    return {'pairs':len(hits),'not_internal':int((gap<=edge).sum())+uncertain,
      'nonsegment_pairs':uncertain,'min_buried_lower_bound_BU':float((gap-edge).min()),
      'largest_segment_BU':float(2*edge.max())}
def checksum(v):
    return hashlib.sha256(np.ascontiguousarray(v).view(np.uint8)).hexdigest()
N=np.load(E/'research/neck/socket_tangent.npz')
n=tree(N['V'],N['F'])
H=np.load(E/'work/hand.npz')
A=H['H'];F=H['HF']
# Native H02-S has UV splits. No baking of negative transforms here.
q=F[(A[F[:,0],2]>.22)]
h=tree(A,q)
for mode in models:
    path=E/f'work/support_{mode}.npz'
    NP=np.load(path)
    coords,faces=NP['body_v'],NP['body_f']
    shapes={p['key']:p for p in r['proxies']}
    b=tree(coords,faces)
    tests={}
    def margin(key,samples):
        d=signed(b,samples)
        if key=='neck':d=np.maximum(d,signed(n,samples))
        if key.startswith(('palm','forearm')):
            mat=H[key[-1]].astype(float)
            native=(samples-mat[:3,3])@np.linalg.inv(mat[:3,:3]).T
            ds=signed(h,native,np.linalg.norm(mat[:3,0]))
            d=np.maximum(d,np.where(native[:,2]>.25,ds,-10.))
        return d
    for key,p in shapes.items():
        v,f=joints.proxy_mesh(p)
        pairs=b.overlap(tree(v,f))
        pts=np.vstack((v,v[f].mean(1),
                     .5*(v[f[:,0]]+v[f[:,1]]),
                     .5*(v[f[:,1]]+v[f[:,2]]),
                     .5*(v[f[:,0]]+v[f[:,2]])))
        pts=np.unique(pts,axis=0)
        d=margin(key,pts)
        dv=margin(key,v)
        tests[key]=dict(points=len(pts),outside=int((d<0).sum()),min_BU=float(d.min()),
              median_BU=float(np.median(d)),max_BU=float(d.max()),nearest=pts[d.argmin()].tolist(),
              raw_trunk_intersections=len(pairs),rings_min_BU=[float(dv[0])]+dv[1:-1].reshape(-1,p['segments']).min(axis=1).tolist()+[float(dv[-1])])
        rows=tests[key]
        if key=='neck':
            rows['trunk_buried']=classify(b,coords,faces,tree(v,f),v,f,lambda P:signed(n,P))
            rows['plug_buried']=classify(n,N['V'],N['F'],tree(v,f),v,f,lambda P:signed(b,P))
        if key.startswith(('forearm','palm')):
            mat=H[key[-1]].astype(float)
            M=mat[:3,:3]; T=mat[:3,3]
            def native(P):return (P-T)@np.linalg.inv(M).T
            rows['trunk_buried']=classify(b,coords,faces,tree(v,f),v,f,
                          lambda P:signed(h,native(P),np.linalg.norm(M[:,0])))
            rows['plug_buried']=classify(h,A.astype(float),q,tree(native(v),f),native(v),f,
                          lambda P:signed(b,P@M.T+T)/np.linalg.norm(M[:,0]))
            for name in ['min_buried_lower_bound_BU','largest_segment_BU']:
                if name in rows['plug_buried']: rows['plug_buried'][name]*=np.linalg.norm(M[:,0])
        print(mode,key,'out',int((d<0).sum()),'d',round(d.min()*1000,2),'at',np.round(pts[d.argmin()]*1000,2),
            'pair',len(pairs),'rings', np.round(1000*np.array(tests[key]['rings_min_BU']),1))
    marks={}
    for k,data in r['joints'].items():
        if data['kind'] in ('root','socket','tip'):continue
        ref='neck' if k in ('neck','upper_neck','head') else 'palm'+k[-2:] if data['region'] in (19,29) else k
        if data['kind']=='digit':
            mat=H[k[-1]].astype(float)
            native=(data['xyz']-mat[:3,3])@np.linalg.inv(mat[:3,:3]).T
            if native[2]<.25:continue
        m=float(margin(ref,np.array([data['xyz']]))[0]);marks[k]=m
        if m<0:print('OUTSIDE',k,m)
    d=dict(mode=mode,coordinates_sha256=checksum(coords),topology_sha256=checksum(faces),
          source_sha256=r['sources']['src/joints.py'],proxy_checks=tests,marker_clearance_BU=marks,
          notes='检查代理全部顶点、三角面边中点与重心。包含独立颈部和手掌接头。raw_trunk_intersections 是与身体四边面细分层的独立交叉计数，未剔除内部插接区。手指远端与器械定位点不作体内检查。')
    (here/('margin_'+mode+'.json')).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
