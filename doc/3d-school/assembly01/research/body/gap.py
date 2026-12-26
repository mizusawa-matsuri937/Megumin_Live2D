from pathlib import Path
import struct,subprocess,json,tempfile
import numpy as np
here=Path(__file__).resolve().parent
work=here.parents[1]/'work'

def geometry(n,updated=None):
    with np.load(work/f'body{n:02d}.npz') as d:
        v=d['v'].astype('d')
        if updated is not None:
            updated(v,d)
        return dict(v=v,f=d['f'],fi=d['fi'],names=d['names'],mat=d['mat'])

def triangles(m, mask):
    return m['v'][m['f'][mask]],m['fi'][mask],m['mat'][mask]

def intersect(tool, a,b,mask_a=None,mask_b=None):
    if mask_a is None:mask_a=np.ones(len(a['f']),bool)
    if mask_b is None:mask_b=np.ones(len(b['f']),bool)
    va,ia,ma=triangles(a,mask_a)
    vb,ib,mb=triangles(b,mask_b)
    def raw(v):
        return struct.pack('I',len(v))+v.astype('d',copy=False).tobytes()
    d=subprocess.check_output([tool],input=raw(va)+raw(vb)).decode().split()
    i,j=int(d[3]),int(d[4])
    return dict(distance_BU=float(d[0]),strict_crossings=int(d[1]),evaluated_pairs=int(d[2]),count=[len(ia),len(ib)],
                polygon=[int(ia[i]),int(ib[j])],material=[str(a['names'][ma[i]]),str(b['names'][mb[j]])],
                neck=list(map(float,d[5:8])),garment=list(map(float,d[8:11])))

def selftest(tool):
    def create(v):
        return dict(v=np.array(v,dtype='d'),f=np.array([[0,1,2]]),mat=np.array([0]),
                    fi=np.array([0]),names=np.array(['sample']))
    reference=create([[0,0,0],[1,0,0],[0,1,0]])
    cases={
        'face':([[.1,.1,.75],[.9,2,2],[.8,.5,1.5]],.75,0),
        'edge':([[.5,-1,.4],[.5,1,.4],[.5,-1,1]],.4,0),
        'cross':([[.1,.1,-1],[.1,.1,1],[2,2,-1]],0,1),
        'parallel':([[.1,.1,1],[.1,.3,1],[.2,.4,1]],1,0),
        'contact':([[0,0,0],[0,-1,0],[-1,-1,0]],0,0),
        'skew':([[2,0,1],[2,1,3],[2,2,1]],2**.5,0)
    }
    for name,(v,expected,cross) in cases.items():
        tri=create(v)
        for a,b in [(reference,tri),(tri,reference)]:
            info=intersect(tool,a,b)
            assert abs(info['distance_BU']-expected)<1e-10 and info['strict_crossings']==cross, name

def run(tool,updated=None):
    selftest(tool)
    a=geometry(1,updated)
    b=geometry(7)
    neck=a['mat']==22
    transition=a['mat']==28
    active=neck|transition
    z=np.full(len(active), -1.,float)
    z[active]=a['v'][a['f'][active],2].max(axis=1)
    results={'analytical_checks':12}
    for name,mask in [('neck_skin',neck),('skirt_neck',transition),('above_938_touch',active&(z>.938)),
                      ('above_945_touch',active&(z>.945)),('above_950_touch',active&(z>.95))]:
        results[name]=intersect(tool,a,b,mask)
        info=results[name]
        print(name,info['distance_BU'],info['strict_crossings'],info['polygon'],flush=True)
    for n,name in [(6,'collar_tie'),(8,'knot'),(9,'tie')]:
        info=results[name]=intersect(tool,a,geometry(n),active)
        print(name,info['distance_BU'],info['strict_crossings'],info['polygon'],flush=True)
    return results
if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        tool=Path(tmp)/'gap'
        subprocess.check_call(['clang++','-O3','-std=c++17',here/'gap.cpp','-o',tool])
        output=run(tool)
    (here/'gap.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
