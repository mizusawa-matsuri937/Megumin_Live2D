"""Complete cross-object pair matrix from the C25C world-space export."""
from audit import *
import math, csv
LIMIT=.001
errors=get(D/'host.json')
assert errors['source']==meta['sha256']
def separated(a,b):
    v=np.maximum(np.array(a['minimum'])-b['maximum'],np.array(b['minimum'])-a['maximum'])
    return float(np.linalg.norm(np.maximum(0,v)))
def restrict(a,b,margin):
    raw=load(a)
    flat=errors['zero_area'][str(a['id'])]
    trim=bool(margin) and len(raw.f)>850000 and len(raw.f)>b['triangles']
    if not trim and not flat:return raw,False
    ok=np.ones(len(raw.f),bool)
    if trim:
        for k in range(3):
            d=raw.p[:,k].astype(float)
            lo=d<(b['minimum'][k]-margin)
            hi=d>(b['maximum'][k]+margin)
            # A triangle wholly past any one extended face cannot be a nearer pair.
            u,v,w=raw.f.T
            ok&=~((lo[u]&lo[v]&lo[w])|(hi[u]&hi[v]&hi[w]))
    if flat:ok[flat]=False
    if not ok.any():return None,trim
    return Object(raw.name,raw.p,raw.f[ok],ids=np.flatnonzero(ok).astype('i4')),trim

def measure(e,a,b):
    margin=.035 if a['id']==0 and b['id'] in (1,2,3,4) else .020
    need=margin+1.
    while need>margin:
        first=need>1.
        if not first:margin=0.
        v,cv=restrict(a,b,margin);w,cw=restrict(b,a,margin)
        if v is None or w is None:
            need=margin+.1
            assert margin
            continue
        answer=e.collide(v,w)
        del v,w
        need=answer['min_gap_BU']
        if not (cv or cw):break
        if need<margin:
            answer['excluded_faces_lower_bound_BU']=margin;break
        need=margin+.1
    return answer
def compact(entry):
    return {k:v for k,v in entry.items() if not k.endswith('_file')}
def main():
    objects=[compact(z) for z in spec]
    for a in spec:
        v=load(a)
        assert digest(v.p)==a['world_sha256'] and digest(v.f)==a['faces_sha256']
    save(D/'objects.json',dict(**{k:v for k,v in meta.items() if k!='objects'},objects=objects))
    rows=[]
    for a,b in combinations(spec,2):
        d=separated(a,b)
        row=dict(a=a['id'],b=b['id'],AABB_distance_BU=d,method='AABB' if d>LIMIT else 'triangles',
            rounding_bound_BU=a['rounding_bound_BU']+b['rounding_bound_BU'])
        rows.append(row)
    assert len(rows)==len({(r['a'],r['b']) for r in rows})==231
    print('AABB overlap',sum(r['AABB_distance_BU']==0 for r in rows),'narrow',sum(r['method']=='triangles' for r in rows),flush=True)
    order=sorted([row for row in rows if row['method']=='triangles'],key=lambda r:(r['a']>4,r['b']>4,r['a'],r['b']))
    with Engine() as e:
        for j,row in enumerate(order):
            a,b=spec[row['a']],spec[row['b']]
            q=measure(e,a,b)
            if q['contact_pairs']:
                print('CONTACT!',q,flush=True)
            else:
                assert abs(math.dist(*q['points'])-q['min_gap_BU'])<1.e-11
                assert q['min_gap_BU']+1e-12>=row['AABB_distance_BU']
            row['result']=q
            print(j+1,'of',len(order),a['id'],b['id'],'min',q['min_gap_BU'],'contact',q['contact_pairs'],flush=True)
            save(S/'progress.json',rows)
    for row in rows:
        row['safe_lower_bound_BU']=row.get('result',{}).get('min_gap_BU',row['AABB_distance_BU'])-row['rounding_bound_BU']
    report=dict(sha256=meta['sha256'],threshold_BU=LIMIT,pairs=len(rows),AABB_overlap=sum(r['AABB_distance_BU']==0 for r in rows),
        exact_surface_pairs=len(order),contact_pairs=sum(r['result']['contact_pairs'] for r in order),
        crossing_pairs=sum(r['result']['crossings'] for r in order),touch_pairs=sum(r['result']['touch'] for r in order),
        coplanar_overlap=sum(r['result']['coplanar_overlap'] for r in order),
        potential_triangle_box_pairs=sum(r['result']['bbox_pairs'] for r in order),
        minimum_bound_after_rounding_BU=min(r['safe_lower_bound_BU'] for r in rows),rows=rows)
    save(D/'pairs.json',report)
    with (D/'pairs.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        output=csv.writer(stream)
        output.writerow(['A','B','对象 A','对象 B','包围盒距离下界 BU','检查方法','表面最小间距 BU','严格穿透三角面组','共面重叠三角面组','贴触三角面组','最近面 A','最近面 B','变换舍入总量上界 BU'])
        for r in rows:
            a,b=r['a'],r['b'];q=r.get('result',{})
            faces=q.get('closest_pair',[{},{}])
            output.writerow([a,b,spec[a]['name'],spec[b]['name'],f"{r['AABB_distance_BU']:.12f}",
                '三角面精检' if q else '包围盒分离',f"{q['min_gap_BU']:.12f}" if q else '',
                q.get('crossings',0),q.get('coplanar_overlap',0),q.get('touch',0),
                faces[0].get('face',''),faces[1].get('face',''),f"{r['rounding_bound_BU']:.16g}"])
    print({k:v for k,v in report.items()if k!='rows'})
if __name__=='__main__':main()
