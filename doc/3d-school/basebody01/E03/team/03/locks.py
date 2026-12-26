"""Dynamic lock pilot. Loads just the readback neck patch, sports shirt and long locks."""
from local import *
import neck
import sys
from time import perf_counter

@lru_cache(None)
def guides():
    data=json.loads((B/'E01/research/hair/sports_K.json').read_text())
    assert data and hashlib.sha256((B/'E01/research/hair/sports_K.json').read_bytes()).hexdigest()==json.loads((R/'qa/hair.json').read_text())['solution_sha256']
    return data

@lru_cache(None)
def lock(side):
    sign={'L':1,'R':-1}[side]
    with np.load(HERE.parents[1]/'work/head.npz') as d:
        glob,vi=d['faces'],d['ids']
        v,f=d['v'],d['f']
    with np.load(G.parent/'mask.npz') as d: fi=d['fi']
    select=np.searchsorted(glob,fi)
    assert np.array_equal(glob[select],fi)
    f=f[select]
    choose=v[f[:,0],1]*sign>0
    fi=fi[choose]
    idx,f=np.unique(f[choose],return_inverse=True)
    ids=vi[idx]
    v=v[idx].astype(float)
    f=f.reshape(-1,3).astype('i')
    g=guides()[side]
    with np.load(G) as a:
        keep=a['labels']==sign
        i=a['interval'][keep].astype(int)
        t=a['fraction'][keep,None].astype(float)
        offset=a['offset_BU'][keep].astype(float)
        C,D=np.asarray(g['guide_BU']),np.asarray(g['frames'])
        move=np.searchsorted(ids,a['ids'][keep])
        def pt(j):
            return C[j]+np.einsum('nij,nj->ni',D[j],offset)
        assert np.linalg.norm(v[move]-((1.-t)*pt(i)+t*pt(i+1)),axis=1).max()<1.e-7
    w=np.zeros((len(v),3))
    w[:,0]=1
    w[move]=neck._hair_weights((i+t[:,0]),offset)
    return v,f,ids,fi,w,C
@lru_cache(None)
def fixture(k):
    if k=='shirt':
        with np.load(HERE.parents[1]/'work/shirt_eval.npz') as q:
            v,f=q['v'],q['f']
        return v.astype(float),f
    with np.load(HERE.parents[1]/'work/shoulder.npz') as q:
        v,f=q['v'],q['f']
    return v.astype(float),f

def bent(side,m,H):
    v,f,ids,fi,w,C=lock(side)
    a=m@rotate(H['hair.'+side],C[0])
    b=a@rotate(H['hair_tip.'+side],C[28])
    mat=np.stack((m,a,b))
    return dual(v,w,mat),f,mat

def obstacle(k,m):
    x,f=fixture(k)
    w=np.stack(list(neck.weights(x).values()),axis=1)
    return mesh_class()(dual(x,w,m),f)

def test(angles,check_self=False):
    m=matrices(angles)
    a=obstacle('shirt',m);b=obstacle('body',m)
    h=neck.hair_angles(m[-1],np.eye(4),np.eye(4))
    rows=[]
    for side in ['L','R']:
        v,f,mat=bent(side,m[-1],h)
        tree=mesh_class()(v,f)
        r=tree.check(a)
        p=tree.check(b)
        s=tree.check(tree,ignore_shared=True,overlap_only=True) if check_self else {}
        row=dict(side=side,rot=angles,shirt=r['contacts'],body=p['contacts'],shirt_gap_BU=r['distance_BU'],body_gap_BU=p['distance_BU'],
                 self_contacts=s.get('contacts'),correction=[h['hair.'+side].tolist(),h['hair_tip.'+side].tolist()])
        if check_self:
            v0,_,_,_,w,_=lock(side)
            row['mesh']=check(v,f,v0,mat,w)
        rows.append(row)
    return rows

if __name__=='__main__':
    tic=perf_counter()
    rows=[]
    for angles in [(0,0,0),(0,0,15),(0,0,30),(0,0,45),(0,10,0),(0,20,0),(0,30,0),(0,-10,0),(0,-20,0),(10,0,0),(20,0,0),(0,10,30)]:
        r=test(angles,check_self='--self' in sys.argv)
        rows.extend(r)
        print(angles,[(d['side'],d['shirt'],d['body'],d['self_contacts'],round(1000*d['shirt_gap_BU'],2),round(1000*d['body_gap_BU'],2),round(d.get('mesh',{}).get('min_dot',0.),3)) for d in r],round(perf_counter()-tic,2),flush=True)
    (HERE/'locks-pilot.json').write_text(json.dumps(rows,indent=1,ensure_ascii=False)+'\n')
