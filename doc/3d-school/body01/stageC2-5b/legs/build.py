"""Reproduce C25 host face labels and underfold. Existing NPZs are verified in place."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np
import cut as C
import surface,partition,pleat,panel,section,overlap,proof,inspect_pair
D=Path(__file__).resolve().parent
CLOTH=D.parent/'cloth'/'regions.npz'

def sha(path):
    with open(path,'rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
        return h.hexdigest()

def compare_or_create(path,arrays):
    if path.exists():
        with np.load(path,allow_pickle=False) as saved:
            assert set(arrays)==set(saved),path
            for key,a in arrays.items():
                b=saved[key]
                assert a.dtype==b.dtype and np.array_equal(a,b),(path,key)
        print('Verified',path.name)
    else:
        np.savez_compressed(path,**arrays)
        print('Created',path.name)
    return sha(path)

def check_labels(host,leg,zone):
    assert np.all(leg==(zone>=0))
    assert np.all(C.y[zone==C.STOCK]>0)
    assert np.all(C.y[zone==C.WRAP]<0)
    src=np.load(host)
    assert np.all(src['zone'][C.ids[leg]]==0)
    assert np.all(np.diff(C.ids[leg])>0)
    dead=leg&(C.area==0)
    ok=leg&~dead
    i,j,_,_=surface.graph(C.t[ok])
    labels=zone[ok]
    counts=[]
    for k,key in enumerate(C.KEYS):
        m=labels==k
        ext=zone==k
        c=surface.comp(len(m),i,j,m)
        num=np.bincount(c[m])
        counts.append(dict(key=str(key),faces=int(ext.sum()),components_after_excluding_zero_area=sorted(num[num>0].tolist(),reverse=True),
            area_BU2=float(C.area[ext].sum(dtype=float)/2),
            median_albedo_8bit=np.median(C.c[ext],axis=0).astype(float).tolist() if ext.any() else None))
    assert [len(x['components_after_excluding_zero_area']) for x in counts]==[2,1,1,0,2,2,2,2,4]
    assert len(np.unique(surface.comp(len(labels),i,j,np.ones(len(labels),bool))))==2
    print('Checked labels',leg.sum(),'faces')
    return dict(host_mesh_sha256=sha(host),albedo_source_sha256=sha(surface.BASE),assigned=int(leg.sum()),inherited_zero_area_ids=C.ids[dead].tolist(),
        y_negative_white_wrap=bool(np.all(C.y[zone==C.WRAP]<0)),y_positive_dark_stocking=bool(np.all(C.y[zone==C.STOCK]>0)),regions=counts)

def primary(host):
    data=surface.load(host)
    C.bind(data)
    leg=C.leg_mask()
    zones=partition.segment(leg)
    arrays=dict(ids=C.ids[leg].astype('<i4'),zone=zones[leg].astype('u1'),keys=C.KEYS)
    report=check_labels(host,leg,zones)
    report['regions_sha256']=compare_or_create(D/'regions.npz',arrays)
    fold=pleat.build()
    report['pleat_sha256']=compare_or_create(D/'pleat.npz',fold)
    report['pleat_materials']=['skirt','hem','skirt_inner']
    report['pleat_counts']=np.bincount(fold['zone']).tolist()
    report['pleat_bounds_BU']=np.stack([fold['verts'].min(0),fold['verts'].max(0)]).tolist()
    (D/'audit.json').write_text(json.dumps(report,indent=2)+'\n')
    return data,fold,zones,leg

def joined(data,fold,leg,cloth):
    original=cloth['ids'][cloth['zone']==cloth['keys'].tolist().index('leg')]
    assert np.array_equal(np.sort(original),C.ids[leg])
    section.bind(data,cloth)
    profiles=[]
    for z in [.543,.550,.557,.562,.568,.574,.580]:
        probes=[]
        for y,hit in section.probe(z,[0.,.002,.004,.006,.009,.014,.019]):
            probes.append(dict(y_BU=y,front_to_back=[dict(x_BU=float(x),key=k,face=int(f)) for x,k,f in hit]))
        profiles.append(dict(z_BU=z,probes=probes))
    (D/'profiles.json').write_text(json.dumps(profiles,indent=2)+'\n')
    shots=dict(cloth_sha256=sha(CLOTH),host_leg_equals_cloth_leg=True,angles_deg=overlap.AZ,z_BU=overlap.HEIGHTS.tolist(),
        step_BU=.0001,samples_per_row=421,minimum_run_pixels=2)
    for label,part in [('before',None),('after',fold)]:
        rows=overlap.ray_test(data,cloth,part)
        shots[label]=dict(count=len(rows),runs_at_or_above_0544=sum(int(hit['z_BU']>=.544) for hit in rows),hits=rows)
    print('Central panel samples before/after',shots['before']['count'],shots['after']['count'])
    assert shots['after']['runs_at_or_above_0544']==0
    (D/'sightlines.json').write_text(json.dumps(shots,indent=2)+'\n')

def main():
    a=argparse.ArgumentParser()
    a.add_argument('host',type=Path,help='C25 mesh extraction, prepared with ../src/export.py')
    a.add_argument('--join',action='store_true',help='cross-check an existing cloth/regions.npz and sample the front opening')
    a.add_argument('--views',action='store_true',help='also draw geometry diagnostics')
    args=a.parse_args()
    data,fold,zone,leg=primary(args.host)
    if args.join:
        cloth=np.load(CLOTH)
        joined(data,fold,leg,cloth)
    if args.views:
        with proof.renderer():
            partition.samples(zone,leg)
            m=leg&(C.z<.54)
            proof.render('raw',C.v,C.t[m],C.c[m],views=(0,180,50,-67),height=1020,center=(.03,0,.272),scale=1800,width=424,diff=.46)
            if args.join:
                panel.panel(data,fold,cloth)
                inspect_pair.render_join(args.host)
if __name__=='__main__':main()

