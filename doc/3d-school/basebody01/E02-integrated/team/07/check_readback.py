"""Verify fields in the integrated readback and match them to accepted R2 and E02 metadata."""
import json
import numpy as np
from audit import HERE, I, R, E, R2, read, sources

def run():
    base=read(HERE/'baseline.json')
    pictures=read(HERE/'frames.json')
    source=read(R/'qa/reopened.json')
    check=read(I/'qa/reopened.json')
    model=read(I/'records/model.json')
    build=read(I/'records/build.json')
    assert model==pictures['model_record'] and check['sha256']==model['sha256']
    assert check['input']==source['sha256']==build['input']==R2
    assert check['pass_all'] and check['both_views_identical_surface'] and check['views']==build['views']
    assert check['linked_libraries']==0 and sorted(check['packed'])==sorted(source['packed'])
    assert check['unchanged_parts']+len(build['proxy_edits'])==source['unchanged_parts']==39
    for k in ('counts','keys','hashes','corner_indices','uv','fields','nail_channels'):
        assert check[k]==source[k],k
    assert check['finger']==base['channels']['fingertip_detail']==read(E/'records/merge.json')['sha256']['tint']
    assert np.allclose(check['nail_colors'],[[.967,.913,.908,1],[.595,.413,.34,1],[1.148,1.136,1.129,1]],rtol=0,atol=1e-6)
    for key,v in check['keys'].items():
        b=base['poses'][key]
        assert v['full_hash']==b['body_R2'] and v['restored_hash']==b['body_E02_and_restored_R2']
        assert v['value']==b['default'] and v['all_other_points_equal_E02']
    read(I/'src/reopen_body.py')
    return dict(source=R2,integrated=model['sha256'],matched_keys=list(check['keys']),
                unchanged_parts=check['unchanged_parts'],same_in_both_views=True,
                matching_uv=list(check['uv']),matching_fields=list(check['fields']),
                finger_sha256=check['finger'],matching_foot_channels=check['nail_channels'],
                colors=check['nail_colors'],files=sources,
                evidence='Existing whole-body verifier output and R2/E02 metadata only. No fresh hand-pose collision test.')
if __name__=='__main__':
    out=run()
    (HERE/'readback.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    print('Hand-related metadata checks passed for',out['integrated'])
