"""Audit the existing local H3.5 GLB without altering it or opening any body scene."""
import sys, hashlib, json, time
from pathlib import Path
import numpy as np
sys.dont_write_bytecode=True
here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path[:0]=[str(root/'src'),str(root.parent/'E02/src')]
import cloud
import audit
audit.QA=here   # build the temporary binary in this team's scratch directory
def sha(p):
    with p.open('rb') as h: return hashlib.file_digest(h,'sha256').hexdigest()

def main():
    meta,base=cloud.header(cloud.dest)
    expected=json.loads((root/'records/tripo.json').read_text())
    digest=sha(cloud.dest)
    assert digest==expected['sha256']=='5baa318b0e8d681cf149b4bca036b16cfad1640b9556a6f5c1bed32c27432eb6'
    prim=meta['meshes'][0]['primitives'][0]
    assert prim['mode']==4 and len(meta['meshes'])==len(meta['meshes'][0]['primitives'])==1
    a=meta['accessors'][prim['attributes']['NORMAL']]
    off=base+meta['bufferViews'][a['bufferView']].get('byteOffset',0)+a.get('byteOffset',0)
    normals=np.memmap(cloud.dest,mode='r',dtype='<f4',offset=off,shape=(a['count'],3))
    v,f=cloud.raw()
    assert len(v)==len(normals)==2499951 and len(f)==4999930
    start=time.monotonic()
    with audit.kernel() as lib: result=audit.scan(v,f,lib,progress=True)
    print({k:result[k] for k in ['issues','warnings','vertex_components','face_components','euler','self_intersections','signed_volume_BU3']})
    # Preserve float32 input. The kernel's fixed BU field names are glTF-native in this report.
    result.update(source_sha256=digest,source_bytes=cloud.dest.stat().st_size,
             original_attributes=prim['attributes'],
             scope='原始 glTF 顶点及面索引，保留原始浮点位。审计器字段 BU 在本文件中均为原生 glTF 单位。坐标转为角色局部 BU 时按 (z, x, y) × 0.19 + (0.047, 0, 0)。自交排除有共点编号的面。ok 使用 E02 单壳球拓扑门槛。',
             peak_rss_MiB=audit.peak_mib(), seconds=round(time.monotonic()-start,3),
             audit_sources={p.name:sha(p) for p in [Path(audit.__file__),audit.SOURCE,audit.SOURCE.parent/'predicates.hpp']})
    invalid=skew=opposed=all_opposed=0
    worst=1.
    for i in range(0,len(v),100000):
        ns=normals[i:i+100000]
        mag=np.linalg.norm(ns.astype(np.float64),axis=1)
        invalid+=int((~np.isfinite(mag)).sum()); skew+=int((abs(mag-1)>1e-4).sum())
    for i in range(0,len(f),100000):
        idx=f[i:i+100000]
        a,b,c=v[idx].astype(np.float64).transpose(1,0,2)
        n=np.cross(b-a,c-a); n/=np.linalg.norm(n,axis=1)[:,None].clip(min=1e-30)
        dot=np.einsum('ijk,ik->ij',normals[idx],n)
        worst=min(worst,float(dot.min()))
        opposed+=int((dot<0).any(axis=1).sum()); all_opposed+=int((dot<0).all(axis=1).sum())
    result['export_normals']={'non_finite':invalid,'non_unit_over_1e-4':skew,'faces_opposed_to_any_corner':opposed,'faces_opposed_to_all_corners':all_opposed,'min_dot':worst}
    (here/'source.json').write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    print('source done',result['peak_rss_MiB'],result['export_normals'])
if __name__=='__main__': main()
