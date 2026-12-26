"""Distance to retained C01 sleeve and new lining separately. Stage C2-4 only."""
from inspect_surfaces import *
def run():
    cuff=ROOT/'cuff/body.npz'
    gf=ROOT/'records/glove.npz'
    entries=dict(body=sha(cuff),glove=sha(gf),fit=sha(ROOT/'fit/placement.json'),hand=BASE_HASH)
    body,spec=load_body(cuff)
    cfg=fit()
    out=dict(inputs=entries,body=spec)
    with Engine() as e:
        for key in ('glove','hand'):
            obj=load_glove(gf) if key=='glove' else load_hand()
            for zone,s in enumerate(('R','L'),1):
                part=obj.placed(s,cfg[s])
                overall=cuts_near(body,part.p,.05)
                rows={}
                for label,k in [('retained',0),('lining',zone)]:
                    subset=overall.subset(overall.zone==k)
                    assert subset is not None
                    q=e.collide(part,subset)
                    assert q['min_gap_BU']<.05
                    q.update(excluded_triangles_min_box_distance_BU=.05)
                    print(key,s,label,q['min_gap_BU'],q['contact_pairs'],q.get('closest_pair'),flush=True)
                    rows[label]=q
                del part,overall
                out[key+'_'+s]=rows
            del obj
    assert entries==dict(body=sha(cuff),glove=sha(gf),fit=sha(ROOT/'fit/placement.json'),hand=BASE_HASH)
    label=hashlib.sha256(json.dumps(entries,sort_keys=True).encode()).hexdigest()[:10]
    (D/('sleeve_parts_'+label+'.json')).write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run()

