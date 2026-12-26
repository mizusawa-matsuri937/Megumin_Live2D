"""Apply sparse, explicitly chosen R2 edits in the original R1 vertex order."""
import numpy as np
from pathlib import Path
import sys,hashlib,json
R=Path(__file__).resolve().parents[1];P=R.parent;W=R/'work'
def digest(a):return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()
def mix(label,web=None,outline=None,nail=None,ww=1.,ow=1.,extra=None):
    settings=dict(web=web,outline=outline,nail=nail,web_strength=ww,outline_strength=ow,extra=extra)
    for k in 'LR':
        d=dict(np.load(P/'work'/('reopen'+k+'.npz')))
        v=d['v'].copy()
        ref=v.astype(float)
        patches={}
        if web:patches['web']=ww*np.load(R/'team/03'/(web+'.npz'))[k]
        if outline:patches['outline']=ow*np.load(R/'team/05'/(outline+'.npz'))[k]
        if nail:
            mat=np.load(R/'team/02'/(nail+k+'.npz'))
            patches['nail']=mat['delta'];d['uvw']=mat['uvw'];d['nail']=mat['nail']
        if extra:patches['extra']=np.load(W/(extra+'.npz'))[k]
        out=ref.copy()
        for a in patches.values():out+=a
        out=out.astype('f')
        zlow=ref[:,2]<.01801
        assert np.array_equal(out[zlow],v[zlow])
        assert np.all(out[:,2]>=np.float32(.018)) and np.isfinite(out).all()
        change=(out!=v).any(1)
        assert not change[ref[:,2]>=(.086 if extra=='ankle' else .06)].any()
        f=d['f']
        def fn(p):
            a,b,c=p.astype(float)[f].transpose(1,0,2)
            n=np.cross(b-a,c-a)
            return n/np.linalg.norm(n,axis=1)[:,None]
        dot=np.einsum('ij,ij->i',fn(v),fn(out))
        assert dot.min()>0
        d['v']=out
        for name in ['Basis','half','rod','vn']:d.pop(name,None)
        np.savez_compressed(W/(label+k+'.npz'),**d)
        r=dict(points=int(change.sum()),max_bu=float(np.linalg.norm(out-ref,axis=1).max()),
               min_face_dot=float(dot.min()),near_ground_equal=True,source=digest(v),xyz=digest(out),
               nail=digest(d['nail']),uvw=digest(d['uvw']),patches={a:digest(b) for a,b in patches.items()})
        settings[k]=r
        print(label,k,*[r[i] for i in ('points','max_bu','min_face_dot')])
    (R/'records'/(label+'.json')).write_text(json.dumps(settings,indent=2)+'\n')
if __name__=='__main__':
    mix(sys.argv[1],*[None if s=='-' else s for s in sys.argv[2:5]],*[float(s) for s in sys.argv[5:]])
