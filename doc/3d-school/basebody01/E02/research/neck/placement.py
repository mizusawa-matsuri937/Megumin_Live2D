"""Use E02's atlas rectangles to validate the placed float32 neck patch."""
from pathlib import Path
import ast,sys,json
sys.dont_write_bytecode=True
from profile import np,data,N,HERE,E


def edges(tri,chart,ring):
    keep=np.isin(tri,ring)
    k=keep.sum(1)==2
    t=tri[k]
    q=chart[k].astype('d')
    x=t[keep[k]].reshape(-1,2)
    y=q[keep[k]].reshape(-1,2,2)
    return {tuple(pair):uv for pair,uv in zip(np.sort(x,axis=1),y)}


def placed(q,rect):
    return q.astype('f')*np.array(rect[:2],'f')+np.array(rect[2:],'f')


def ratio(g,b,p,s,q,gap):
    rb=s['lower_ring']
    bq=edges(b,q,rb)
    nq=edges(g,gap,rb)
    assert set(bq)==set(nq) and len(bq)==128
    def density(d):
        return np.array([np.linalg.norm(d[k][1]-d[k][0])/np.linalg.norm(p[k[1]]-p[k[0]]) for k in sorted(d)])
    main,band=density(bq),density(nq)
    def measure(x):return np.percentile(x,[5,50,95]).tolist()
    return dict(body_P5_median_P95=measure(main),bridge_P5_median_P95=measure(band),
                bridge_to_body_P5_median_P95=measure(band/main))


def main():
    # Read only the constant used by pack(). No build or .blend is run.
    src=E/'src/field.py'
    fn=ast.parse(src.read_text())
    rects=next(ast.literal_eval(k.value) for k in ast.walk(fn) if isinstance(k,ast.Assign) and
               isinstance(k.targets[0],ast.Name) and k.targets[0].id=='rects')
    assert rects['neck']==rects['collar']
    _,_,_,_,p,b,h,g,uv,cap=data()
    neck=placed(uv,rects['neck'])
    s=np.load(HERE/'join.npz')
    body_uv=placed(np.load(E/'research/uv/body.npz')['uv'][s['body_keep']],rects['body'])
    area=N.signed(neck.astype('d'))
    assert area.min()>0.
    # Subtract and scale by a power of two for the broad-phase cell size.
    # This exact transform of float32 source values preserves intersections.
    a=neck.astype('d')
    lo=a.min((0,1));hi=a.max((0,1))
    q=(a-lo)*2.**np.floor(-np.log2((hi-lo).max()))
    test=N.uv_overlaps(q)
    assert test['overlaps']==0
    gaps={}
    for key,(sx,sy,ox,oy) in rects.items():
        if key in ('neck','collar'):
            continue
        rlo=np.array([ox,oy]);rhi=rlo+[sx,sy]
        gap=N.length(np.maximum(np.maximum(0.,lo-rhi),rlo-hi))
        assert gap>0.
        gaps[key]=float(gap)
    # Inspect all dihedrals touching one of the new triangles and both shared rims.
    all_tri=np.vstack([g,h,b[p[b,2].max(1)>.9335]])
    edges0=N.collect(all_tri)
    code=edges0.min(1).astype('int64')*len(p)+edges0.max(1)
    order=np.argsort(code);idx=np.flatnonzero(np.diff(code[order])==0)
    x=order[idx]%len(all_tri)
    y=order[idx+1]%len(all_tri)
    normal=N.unit(N.qmetric(p[all_tri])[0])
    angles=np.degrees(np.arccos(np.clip((normal[x]*normal[y]).sum(1),-1.,1.)))
    chosen=(x<len(g))|(y<len(g))
    info=dict(join_sha256=N.sha(HERE/'join.npz'),
              rectangles={k:list(r) for k,r in rects.items()},
              source='src/field.py · pack() rectangle constants, float32 multiplication and addition',
              neck_bounds=[lo.tolist(),hi.tolist()],min_signed_area=float(area.min()),occupancy=float(area.sum()),
              overlaps=test,flat_or_flipped=int((area<=0).sum()),
              min_distance_to_other_rectangles=gaps,
              common_edges=128,initial=ratio(g,b,p,s,body_uv,placed(s['bridge_uv'],(.238,.238,.755,.807))),
              adopted=ratio(g,b,p,s,body_uv,placed(s['bridge_uv'],rects['collar'])),
              bridge_edges=int(chosen.sum()),dihedrals_deg_median_p95_max=np.percentile(angles[chosen],[50,95,100]).tolist())
    atlas=E/'records/atlas.json'
    if atlas.exists():
        placement=json.loads(atlas.read_text())
        assert {k:list(r) for k,r in rects.items()}==placement['layout']
        assert not placement['draft']
        for name,mapped in [('neck',neck[:len(h)]),('collar',neck[len(h):])]:
            observed=placement['regions'][name]
            assert observed['positive']==len(mapped)
            assert np.array_equal(observed['min'],mapped.min((0,1)))
            assert np.array_equal(observed['max'],mapped.max((0,1)))
            assert abs(observed['area']-N.signed(mapped.astype('d')).sum())<1.e-10
        info['record_layout_match']=True
        QA=E/'qa/reopened.json'
        if QA.exists():
            q=json.loads(QA.read_text())
            if 'UV' in q:
                assert q['UV']==placement['channels']
                info['reopened_atlas_matches']=True
                info['reopened_atlas_sha256']=q['UV']['E02 Atlas']
                info['reopened_model_sha256']=q['sha256']
    (HERE/'placement.json').write_text(json.dumps(info,indent=2)+'\n')
    print(info['adopted'],info['dihedrals_deg_median_p95_max'],test)


if __name__=='__main__':
    main()
