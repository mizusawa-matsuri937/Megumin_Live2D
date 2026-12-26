"""Test static candidates, separately for each garment. No other clothing may
stand in for the tested layer. Rendering here is a numerical nearest-hit array."""
from pathlib import Path
import ctypes as C
import subprocess,tempfile
import numpy as np,sys,json,math
from derive import E,E1,here,BITS,api,init,digest
def compiler():
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        dst=Path(tmp)/'visibility.dylib'
        subprocess.run(['clang++','-std=c++17','-O3','-dynamiclib',str(here/'depth.cpp'),'-o',str(dst)],check=True)
        lib=C.CDLL(str(dst))
        p=C.c_void_p; n=C.c_int
        lib.probe.argtypes=[n,C.c_double,p,p,n,p,n,p,n,p,n,p,p]
        lib.probe.restype=None
        return lib
def directions(first):
    if first in ('proof','integrated'):
        return [(a+5.25,b) for b in [0,25,-25,38,-38,54,-54,71,-71,80,-80,86,-86] for a in range(0,360,30)] +[(a,0)for a in range(0,360,15)]+[(0,90),(0,-90)]
    if first=='training':
        return [(a,b) for b in [0,15,-15,30,-30,45,-45,52,-52,59,-59,65,-65,70,-70,75,-75,80,-80,85,-85,88,-88] for a in range(0,360,30)]+[(0,90),(0,-90)]
    if first=='palm':
        return [(a,b) for b in [0,20,-20,40,-40,55,-55,65,-65,77,-77,85,-85] for a in range(0,360,30)]+[(0,90),(0,-90)]
    if first=='supplement':
        return [(a+15,b) for b in [5,-5,23,-23,39,-39,48,-48,56,-56,62,-62,68,-68,73,-73,78,-78,82,-82,86,-86,89,-89] for a in range(0,360,30)]
    if first=='validation':
        return [(a+7.5,b) for b in [0,22.5,-22.5,45,-45,67.5,-67.5,82.5,-82.5] for a in range(0,360,30)]+[(a,0) for a in range(0,360,15)]+[(0,90),(0,-90)]
    if first:
        return [(a,0) for a in range(0,360,15)] + [(a,b) for b in (45,-45) for a in range(0,360,45)]+[(0,90),(0,-90)]
    return [(a+7.5,b) for b in (0,22.5,-22.5,67.5,-67.5) for a in range(0,360,30)]
def camera(center,a,b):
    cs,sn=np.cos(np.radians(a)),np.sin(np.radians(a))
    ct,st=np.cos(np.radians(b)),np.sin(np.radians(b))
    return np.array([center,[-sn,cs,0.],[-st*cs,-st*sn,ct],[ct*cs,ct*sn,st]],dtype='f8')
def compact(v,f):
    used=np.zeros(len(v),bool);used[f]=True
    lookup=np.cumsum(used,dtype=np.int32)-1
    return np.ascontiguousarray(v[used],dtype='f8'),np.ascontiguousarray(lookup[f],dtype='i')
def unpack(key,flags,limits,step):
    bit=BITS[key]
    side=key[-1]
    if key.startswith('glove'):
        M=np.asarray(limits[key]['matrix'])
        gv=np.load(E1/'work/hand.npz')
        cloth=(gv['G'].astype(float)@M[:3,:3].T+M[:3,3]).astype('f')
        gf=gv['GF'][:,[0,2,1]] if side=='L' else gv['GF']
        h=np.load(E/f'work/Hand.{side}.npz')
        v=h['v'];f=h['f']
        z=v@np.linalg.inv(M)[2,:3]+np.linalg.inv(M)[2,3]
        # Limit blockers to the central palm. Removing the rest of the hand can
        # only increase a visibility rejection, never silently cover an opening.
        select=((z>.326)&(z<.555))[f].any(1)
        f=f[select];r=np.full(len(f),19 if side=='L' else 29,'i');p=np.full(len(f),-1,'i')
    else:
        a=np.load(E/'work/cage.npz')
        v,f,p,r=[a[k] for k in ('v','f','parent','region')]
        if key in ('shirt','shorts'):
            q=np.load(E1/'work/support_K.npz');cloth=q[key+'_v'];gf=q[key+'_f']
            select=np.isin(r,[1,2,3,4,11,12,15,16,21,22,25,26])
        else:
            q=np.load(E1/'research/shoes/testmesh.npz')
            name={'sock.L':'L_Ankle1','sock.R':'R_Ankle9','shoe.L':'L_Last2','shoe.R':'R_Last10'}[key]
            cloth=q[name+'_v'];gf=q[name+'_f']
            select=np.isin(r,[17,18] if side=='L' else [27,28])
        r,p,f=r[select],p[select],f[select]
    v,f=compact(v,f);cloth=np.ascontiguousarray(cloth,'f8');gf=np.ascontiguousarray(gf,'i')
    mask,guard=api['_project'](v,f,r,p,flags,limits)
    if key.startswith('glove') and step in ('pilot','palm'):
        # Historical first two passes. Both predate the stricter plane test.
        Q=v@np.linalg.inv(M)[:3,:3].T+np.linalg.inv(M)[:3,3]
        x,y,z=Q.T;a,b=limits[key]['inside']
        candidate=(z>a)&(z<b)
        if step=='palm':candidate&=(x>.060)&(y>-.060)&(y<.045)&(z>.398)&(z<.478)
        mask=candidate[f].all(1).astype('u1')*bit
        guard=mask^bit
    eligible=(mask&bit)>0
    G=v[np.unique(f[eligible if eligible.any() else (guard&bit)>0])];center=(G.max(0)+G.min(0))*.5
    span=2*np.linalg.norm(G-center,axis=1).max()*1.07
    return v,f,cloth,gf,p,eligible,(guard&bit)>0,center,span
def run(step='pilot',keys=None,res=704):
    lib=compiler()
    if step in ('pilot','training','supplement','palm'):
        flags,limits=init(write=False)
    elif step=='validation':
        from filter import train
        flags,limits=init(train(extra=True),False)
    else:
        flags=np.load(here/'rules.npz')['flags']
        limits=json.loads((here/'openings.json').read_text())['limits']
    summary={};angles=directions(True if step=='pilot' else step)
    final=None
    if step=='integrated':
        src=np.load(E/'work/master.npz')
        V,F,R,P=[src[k]for k in ('V','F','region','parent')]
        M,A=api['from_arrays'](V,F,R,P,True)
    for key in (keys or list(BITS)):
        v,f,w,g,parent,eligible,guard,center,span=unpack(key,flags,limits,step)
        if step=='integrated':
            bit=BITS[key]
            if key.startswith('glove'):
                s=key[-1];ix=np.flatnonzero(R==(19 if s=='L' else 29))
                # The uninterrupted palm band and surrounding guard. Exterior
                # surfaces excluded from this test can only offer more cover.
                I=np.linalg.inv(limits[key]['matrix'])
                z=V@I[2,:3]+I[2,3]
                ix=ix[((z>.326)&(z<.555))[F[ix]].any(1)]
            elif key in ('shirt','shorts'):ix=np.flatnonzero((R!=19)&(R!=29))
            else:ix=np.flatnonzero(np.isin(R,[17,18] if key.endswith('L') else [27,28]))
            v,f=compact(V,F[ix]);parent=P[ix]
            eligible=(M[ix]&bit)>0;guard=(A[ix]&bit)>0
            assert np.count_nonzero(M&bit)==eligible.sum()
        n=len(f)
        visible=np.zeros(n,'u1');seen=np.zeros(n,'u1')
        rows=[]
        def dot(p):return p.ctypes.data
        for a,b in angles:
            matrix=camera(center,a,b)
            lib.probe(res,span,dot(matrix),dot(v),len(v),dot(f),n,dot(w),len(w),dot(g),len(g),dot(seen),dot(visible))
            rows.append([a,b,int(np.logical_and(visible,eligible).sum())])
        leaked=np.logical_and(eligible,visible)
        seen_count=int(np.logical_and(seen,eligible).sum())
        rejected=np.unique(parent[leaked])
        payload=dict(item=key,resolution=res,span_BU=span,center_BU=center.tolist(),tested_views=len(rows),
            candidate_triangles=int(eligible.sum()),seen_before_layer=seen_count,
            exposed_candidate_triangles=int(leaked.sum()),visible_guard_triangles=int((visible&guard).sum()),
            visible_clothing_free_triangles=int(seen.sum()),leaks_by_view_cumulative=rows,
            affected_controls=rejected.tolist(),skin_v=digest(v),skin_f=digest(f),cloth_v=digest(w),cloth_f=digest(g))
        if leaked.any():
            Q=v[f[leaked]].mean(1)
            if key.startswith('glove'):
                A=np.linalg.inv(limits[key]['matrix'])
                Q=Q@A[:3,:3].T+A[:3,3]
            payload['leak_extent']=[Q.min(0).tolist(),Q.max(0).tolist()]
        summary[key]=payload
        (here/(step+'.json')).write_text(json.dumps(summary,indent=1)+'\n')
        print(step,key,res,len(rows),int(eligible.sum()),'seen',seen_count,'leaks',int(leaked.sum()),'parents',len(rejected),payload.get('leak_extent'),flush=True)
    return summary
if __name__=='__main__':
    run(sys.argv[1],sys.argv[3:],int(sys.argv[2]))
