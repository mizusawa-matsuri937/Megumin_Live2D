"""Independent F01 projection QA. Run after work/reopenL.npz exists, and again after the color PNGs.
By default writes only team/01-reference/final.json. --study writes trials.json instead.
"""
from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path

import numpy as np
from PIL import Image

from audit import F,A,REF,VIEW,compare,digest,input_audit,stats
import project
from project import projection,errors,crossings

HERE=Path(__file__).resolve().parent

def camera_config():
    studio=F/'team/07-lighting/studio.py'
    values={}
    for node in ast.parse(studio.read_text()).body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name):
            if node.targets[0].id in ('PITCH','PIVOT'):
                values[node.targets[0].id]=ast.literal_eval(node.value)
    assert values['PITCH']['inner']==0.
    assert all(np.isclose(values['PIVOT'][key],VIEW[key][3]*.001) for key in VIEW)
    return values['PITCH']

def lower_contour(k,pitch,v):
    """Bidirectional nearest-sample distances in original pixels below the ankle.

    Branches are sampled on both sides at row centers and along the underside at
    column centers. We do not draw artificial connections across toe gaps.
    """
    ys,row_error,xs,low=errors(k,pitch,v=v,ymin=650)
    row=REF[k+'_row'][ys]+[0,1]
    col=REF[k+'_col'][xs,1]+1
    def pts(r,c):
        return np.vstack([np.c_[r[:,0],ys+.5],np.c_[r[:,1],ys+.5],np.c_[xs+.5,c]])
    source=pts(row,col)
    model=pts(row+row_error,col+low)
    distance=np.linalg.norm(source[:,None,:]-model[None,:,:],axis=2)
    return stats(np.r_[distance.min(axis=0),distance.min(axis=1)])

def matrix_check(k,pitch,v,row):
    # Replay Blender's camera local right/up basis. Sources have no transformed parent.
    basis=np.array(row['matrix'])
    coords=(v*.001-basis[:3,3])@basis[:3,:2]
    xy=coords*[887/row['scale'],-887/row['scale']]+[283,443.5]
    expected=np.column_stack(projection(k,pitch,v=v))
    delta=stats(np.linalg.norm(xy-expected,axis=1))
    if delta['maximum']>.01:
        raise ValueError(f"Recorded camera is inconsistent with the F01 projection: {k}, {delta}")
    return delta

def image_check(k,pitch,v,path,expected_sha=None):
    image=np.asarray(Image.open(path)).astype(np.int16)
    h,w=image.shape[:2]
    assert h%887==w%566==0 and h//887==w//566
    scale=w//566
    stop=int(VIEW[k][1])-2
    rows=np.arange(40*scale,stop*scale)
    rgb=image[rows]
    # The weak warm-edge threshold is used solely to confirm framing of the PNG,
    # not to build the approved mask or to compute model-to-reference distances.
    mask=(rgb[:,:,0]-rgb[:,:,2])>14
    assert np.all(mask.any(axis=1))
    measured=np.c_[mask.argmax(axis=1),w-mask[:,::-1].argmax(axis=1)]/scale
    u,y=projection(k,pitch,v=v)
    predicted=crossings(y,u,(rows+.5)/scale)
    delta=stats(measured-predicted)
    file_sha=digest(path)
    record=dict(png=str(path.relative_to(F)),sha256=file_sha,width=w,height=h,
                projected_mesh_vs_color_edges_px=delta)
    if expected_sha:
        records=[json.loads(s) for s in (F/'records/frames.jsonl').read_text().splitlines() if s.strip()]
        used=next(row for row in records[::-1] if row['path']==record['png'] and row['sha256']==file_sha)
        assert used['source_sha256']==expected_sha and used['engine']=='CYCLES'
        assert used['w']==w and used['h']==h and np.isclose(used['scale'],887*.00025)
        record.update(source_sha256=expected_sha,engine=used['engine'],samples=used['samples'],
                      camera_matrix_reprojection_px=matrix_check(k,pitch,v,used))
    return record

def evaluate(name,study):
    angles=camera_config()
    file=F/'work'/f'{name}L.npz'
    data=np.load(file)
    v=data['v'].astype(float)*1000-[0.,66.7,18.]
    assert v.shape==A['v'].shape
    if 'ids' in data: assert np.array_equal(data['ids'],A['ids'])
    project.E=project.edge_table(data['f'] if 'f' in data else A['f'])
    results=compare(v,angles['front'],angles['back'])
    views={k:{**results['elevated'].get(k,results['horizontal'][k]),
              'nearest_boundary_px':lower_contour(k,angles[k],v)}
           for k in ['front','inner','back']}
    out=dict(mesh_file=str(file.relative_to(F)),mesh_sha256=digest(file),views=views,
             horizontal=results['horizontal'],dorsal=results['dorsal'],
             rear_heel=results['rear_heel'],forefoot_projection=results['forefoot_projection'])
    out['triangles_from']=str(file.relative_to(F)) if 'f' in data else 'work/L.npz'
    directory=F/'review'/name if study else F/'review/color'
    pngs={k:directory/f'{k}.png' for k in views}
    if study:
        expected_sha=out['mesh_sha256']
        if not all(path.is_file() for path in pngs.values()):
            pngs={k:F/f'work/tests/{name}/{k}.png' for k in views}
            expected_sha=None
    else:
        expected_sha=json.loads((F/'records/model.json').read_text())['sha256']
        out['blend_sha256_from_model_record']=expected_sha
    if all(path.is_file() for path in pngs.values()):
        out['render_verification']={k:image_check(k,angles[k],v,path,expected_sha) for k,path in pngs.items()}
    return out

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study',nargs='+',help='candidate labels, e.g. --study fit arc curve')
    args=parser.parse_args()
    cfg=dict(reference=input_audit(),pixel_scale_BU=.00025,local_origin_BU=[0,.0667,.018])
    if args.study:
        assert all(name.isalnum() for name in args.study)
        cfg['candidates']={name:evaluate(name,True) for name in args.study}
        path=HERE/'trials.json'
    else:
        cfg.update(evaluate('reopen',False))
        path=HERE/'final.json'
    contents=json.dumps(cfg,indent=1,allow_nan=False,ensure_ascii=False)+'\n'
    tmp=path.with_suffix('.json.tmp')
    tmp.write_text(contents)
    tmp.replace(path)
    print(path.name,digest(path))
    for sample,item in cfg.get('candidates',{'reopened':cfg}).items():
        print(sample,'row MAE / lower envelope MAE / lower envelope P95')
        for k,m in item['views'].items():
            print(k,m['row_abs_error_px']['mae'],m['nearest_boundary_px']['mae'],m['nearest_boundary_px']['p95'])
        if 'render_verification' in item:
            print('render-vs-projection edge MAE', [p['projected_mesh_vs_color_edges_px']['mae'] for p in item['render_verification'].values()])

if __name__=='__main__':
    main()
