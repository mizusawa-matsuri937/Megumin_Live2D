"""Reconstruct the retained C01 shell, C2-4 linings, new core and four interfaces in memory."""
from geometry_check import *
from inspect_surfaces import load_body
from boundary import establish
def assemble(keep_fragment=False):
    cuff=BODY/'stageC2-4/cuff/body.npz'
    cut=STAGE/'fit/cut.npz';path=STAGE/'fit/bridge.npz';core=STAGE/'records/core.npz'
    files={str(p.relative_to(BODY)):sha(p) for p in (cuff,cut,path,core)}
    c,meta=load_body(cuff)
    with np.load(cut,allow_pickle=False) as a:remove=a['removed']
    mark=np.zeros(4984276,bool);mark[remove]=True
    fragment=np.arange(3759463,3759473)
    if not keep_fragment:
        assert not mark[fragment].any()
        mark[fragment]=True
    good=(c.zone!=0)|~mark[c.ids]
    assert int((~good).sum())==int(mark.sum())
    with np.load(path,allow_pickle=False) as a:bridge={k:a[k] for k in a.files}
    with np.load(core,allow_pickle=False) as a:cp,cf,cz=a['verts'],a['faces'],a['zone']
    assert np.array_equal(c.p[bridge['old_original']],bridge['verts'][bridge['old_local']])
    assert np.array_equal(cp[bridge['core_original']],bridge['verts'][bridge['core_local']])
    raw=np.vstack([c.p,cp,bridge['verts']])
    tri=np.vstack([c.f[good],cf+len(c.p),bridge['faces']+len(c.p)+len(cp)])
    zone=np.r_[c.zone[good],3+cz,10+bridge['zone']]
    ids=np.r_[c.ids[good],np.arange(len(cf),dtype='i4'),np.arange(len(bridge['faces']),dtype='i4')]
    used=np.zeros(len(raw),bool);used[tri.ravel()]=True
    idx=used.cumsum(dtype='i4')-1
    obj=Object('carrier',raw[used],idx[tri],ids,zone)
    notes=dict(inputs=files,body=meta,removed_original_faces=int(mark.sum()),extra_fragment_excluded=[] if keep_fragment else fragment.tolist(),added_core_faces=len(cf),
        added_bridge_faces=len(bridge['faces']),identical_core_seam_points=len(bridge['core_local']),identical_original_seam_points=len(bridge['old_local']),
        zones='0 original C01; 1,2 retained right/left sleeves; 3+core zone; 10+bridge zone. Each face ID uses its original mesh.')
    return obj,notes

def add_parts(paths):
    parts={};files={}
    for p in paths:
        p=p.resolve()
        name=p.stem
        assert p.is_relative_to(STAGE)
        parts.update(load_npz(p,name,'part'))
        files[str(p.relative_to(BODY))]=sha(p)
    return parts,files

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('candidates',nargs='*',type=Path)
    cli.add_argument('--full',action='store_true')
    cli.add_argument('--keep-fragment',action='store_true',help='Reproduce the pre-review carrier before excluding the old 10-face cavity')
    args=cli.parse_args()
    c,report=assemble(keep_fragment=args.keep_fragment)
    group,part_files=add_parts(args.candidates)
    report['inputs'].update(part_files)
    print('Body',len(c.p),len(c.f),flush=True)
    with Engine() as e:
        if group:
            # Cull once against the union of the accessories. Strictly lower-bound
            # the distance to any omitted triangle, falling back to all faces if needed.
            union=np.vstack([m.p for m in group.values()])
            margin=.04
            near=cuts_near(c,union,margin)
            assert near is not None
            report['parts']={}
            for name,g in group.items():
                v=flat_filter(g)
                row=e.collide(near,v)
                if row['min_gap_BU']>=margin:row=e.collide(flat_filter(c),v)
                else:row['omitted_faces_lower_bound_BU']=margin
                report['parts'][name]=row
                print('carrier',name,'min',row['min_gap_BU'],'contact',row['touch'],row['coplanar_overlap'],row['crossings'],row.get('examples',[])[:1],flush=True)
        if args.full:
            print('Exact full self scan',flush=True)
            report['self_check']=adaptive.checked_shell(e,exact,c,shell_check)
            print('Body topology',report['self_check']['topology'],'abnormal',report['self_check']['self']['abnormal_pairs'],flush=True)
    assert all(sha(BODY/f)==h for f,h in report['inputs'].items())
    key=hashlib.sha256(json.dumps([report['inputs'],args.full,args.keep_fragment],sort_keys=True).encode()).hexdigest()[:12]
    target=D/('carrier_'+key+'.json')
    target.write_text(json.dumps(report,indent=2)+'\n')
    print('Recorded',target.name)
if __name__=='__main__':main()

