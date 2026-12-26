from pathlib import Path
import numpy as np
import sys,ctypes as C,subprocess,tempfile,json,hashlib,time,resource
here=Path(__file__).resolve().parent
E=here.parents[1]
p,i,d=C.c_void_p,C.c_int,C.c_double
def cc(source='mesh.cpp'):
    with tempfile.TemporaryDirectory(dir=here) as t:
        lib=Path(t)/'algorithm.dylib'
        subprocess.run(['clang++','-O3','-std=c++20','-dynamiclib',str(here/source),'-o',str(lib)],check=True)
        return C.CDLL(str(lib))
def pointer(a):
    assert a.flags.c_contiguous
    return a.ctypes.data
def digest(a):return hashlib.sha256(a).hexdigest()
def raw(side='R'):
    source=np.load(E/('work/Hand.'+side+'.npz'))
    cut=np.load(E/('research/wrist/join_'+side+'.npz'))['hand_keep']
    return source['v'],source['f'][cut],source['uv'][cut],cut
def cross(a,b):return a[...,0]*b[...,1]-a[...,1]*b[...,0]
def stats(x,n=5):return np.round(np.quantile(x,[0,.001,.01,.1,.5,.9,.99,.999,1]),n).tolist()
def area(q,t):
    r=np.empty(len(t),float)
    for j in range(0,len(t),160000):
        a,b,c=q[t[j:j+160000].T].astype(float)
        r[j:j+len(a)]=cross(b-a,c-a)
    return r
def memory():print('RSS MiB',int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1048576),flush=True)
def charts(lib,V,f,u):
    lib.build.argtypes=[i,p,p,p,p,p,p];lib.build.restype=i
    t=np.empty_like(f);chart=np.empty(len(f),'i4');edge=np.empty(f.size,'i4');counts=np.empty(5,'i4')
    n=lib.build(len(f),*map(pointer,[f,u,t,chart,edge,counts]))
    lifted=np.empty(n,'i4');lifted[t]=f
    assert np.array_equal(lifted[t],f)
    q=np.empty((n,2),'f');q[t]=u
    assert np.array_equal(q[t],u)
    q=q.astype(float)*4096
    edge=edge[:counts[2]].copy()
    return np.ascontiguousarray(V[lifted]),t,q,chart,edge,counts
def border(t,e):
    a=t.ravel()[e];b=t.ravel()[e+1-3*(e%3==2)]
    assert np.array_equal(np.sort(a),np.sort(b))
    return np.ascontiguousarray(np.column_stack([a,b]),dtype='i4')
def loops(t,e):
    graph={int(a):int(b)for a,b in border(t,e)}
    seq=[]
    while graph:
        a=next(iter(graph));path=[]
        while a in graph:
            path.append(a);a=graph.pop(a)
        assert a==path[0]
        seq.append(np.array(path,'i'))
    return seq
if __name__=='__main__':
    V,f,u,cut=raw()
    v,t,q,c,e,counts=charts(cc(),V,f,u)
    B=border(t,e)
    A=area(q,t)
    label=np.empty(len(v),'i');label[t]=c[:,None]
    parts=[]
    for path in loops(t,e):
        r=q[path];S=cross(r,np.roll(r,-1,axis=0)).sum()*.5
        parts.append([int(label[path[0]]),len(path),int(S),*r.min(0).astype(int).tolist(),*r.max(0).astype(int).tolist()])
    print('counts',counts,'islands',len(parts),'topo',len(v)-len(t)*.5-len(e)*.5)
    print('loops',sorted(parts,key=lambda r:-abs(r[2]))[:60])
    print('faces by chart',np.bincount(c)[:60])
    print('zero',int((A==0).sum()),'negative',int((A<0).sum()),'border',len(e),np.count_nonzero(A[e//3]<=0))
    print('collapsed border edges',np.count_nonzero((q[B[:,0]]==q[B[:,1]]).all(1)))
    memory()
