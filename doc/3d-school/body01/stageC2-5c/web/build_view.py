"""Build C25B/C25C without re-exporting assets. Reuse verified C25B payloads.
Usage: python3 -B web/build_view.py <scratch directory with three@0.172.0 and esbuild>
"""
from pathlib import Path
import base64
import gzip
import hashlib
import io
import json
import mmap
import os
import subprocess
import sys
import numpy as np

D=Path(__file__).resolve().parents[1]
PREV=D.parent/'stageC2-5b'
W=Path(sys.argv[1]).resolve()
assert not W.is_relative_to(D.parent)
assert (W/'node_modules/.bin/esbuild').is_file()
sources={}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read(path,expected=None):
    data=path.read_bytes()
    h=sha(data)
    if expected:assert h==expected,path
    sources[os.path.relpath(path,D)]=h
    return data

def settings():
    old=json.loads(read(PREV/'records/viewer.json'))
    def frozen(rel):
        return read(PREV/rel,old['source_sha256'][rel])
    def obj(rel):
        return json.loads(frozen(rel))
    a=obj('../stageC2-4/records/assembly.json')
    hand=obj('../stageC2-3b/records/shape.json')
    (W/'field.mjs').write_bytes(frozen('../stageC2-3b/src/field.mjs'))
    carrier=obj('records/carrier.json')
    t=dict(old['triangles'])
    t['C25C']=t['C25B']
    s=dict(matrix=a['transform'],skin=obj('../stageC2-4/skin/parameters.json'),
           weight=a['weight'],scale=a['diffuse'],positions=hand['position_sha256'],normals=hand['normal_sha256'],
           shots=obj('records/cameras.json'),palette=obj('../stageC2-5/material/realtime.json'),
           paletteB=old['materials'],upperB={'coat':'coat','shirt':'skirt','neck':'neck'},
           meshes=old['items'],layers={k:v for k,v in old['layers'].items() if k!='join'},
           triangles=t,host=old['host'],belt=old['belt'],seams=old['seams'])
    assert obj('materials/selected.json')==s['paletteB']
    assert t['C25B']==20124870 and len(s['shots'])==20
    # Convert Blender's final face ids into offsets within the stable material
    # groups of the two C25B draw buffers. Liner, coat and neck remain untouched.
    with np.load(io.BytesIO(frozen('records/zones.npz')),allow_pickle=False) as f:
        keys=f['keys'].astype(str).tolist()
        base=f['zone'].copy()
    with np.load(io.BytesIO(frozen('fit/patch.npz')),allow_pickle=False) as f:
        base[f['removed']]=255
    assert sha(base)==s['layers']['zonesB']['sha']
    retained=base[base!=255]
    extra=np.load(io.BytesIO(frozen('records/patch_zones.npy')),allow_pickle=False)
    assert len(retained)==s['host']['kept']==3571734
    assert carrier['kept']==5131621 and len(extra)==carrier['patch_faces']==67813
    assert carrier['triangles']==carrier['kept']+len(extra)
    inner=keys.index('skirt_inner')
    regions={
        'hostTint':np.flatnonzero(retained==inner),
        'patchTint':np.flatnonzero(extra==inner)+carrier['kept']
    }
    assert len(regions['hostTint'])==dict(s['host']['groups'])['skirt_inner']
    assert len(regions['patchTint'])==dict(s['meshes']['waistPatch']['groups'])['skirt_inner']
    assert sum(map(len,regions.values()))==carrier['zones']['skirt_inner']
    with np.load(io.BytesIO(read(D/'records/change.npz')),allow_pickle=False) as f:
        ids=f['ids']
        weight=f['weight']
        assert np.isin(f['prior'],[1,23]).all() and np.isin(f['mat'],[0,23]).all()
        old_signal=np.where(f['prior'][:,None]==1,1.,f['old_w'])
        new_signal=np.where(f['mat'][:,None]==0,0.,f['mix'])
        def dye(x):
            q=np.clip((x-.31)/.38,0.,1.)
            return q*q*(3.-2.*q)
        assert np.max(abs(dye(new_signal)-weight))<1.1e-5
        assert np.all(weight<=dye(old_signal)+1.e-6)
    assert ids.ndim==1 and ids.dtype.kind in 'iu' and len(ids)>0
    assert ids.min()>=0 and ids.max()<carrier['triangles']
    assert weight.shape==(len(ids),3) and np.isfinite(weight).all()
    assert weight.min()>=0 and weight.max()<=1
    ordered=np.argsort(ids,kind='stable')
    ids=ids[ordered].astype('<i4')
    weight=weight[ordered].astype('<f4')
    old_signal=old_signal[ordered].astype('<f4')
    new_signal=new_signal[ordered].astype('<f4')
    assert np.all(np.diff(ids)>0)
    change=dict(faces=len(ids),corners=weight.size,old='skirt_inner',
        weight_zero='skirt',weight_one='skirt_inner',sorted_ids_sha256=sha(ids),
        sorted_weights_sha256=sha(weight),minimum=float(weight.min()),maximum=float(weight.max()),
        between=int(((weight>0)&(weight<1)).sum()),uniform_outer=int((weight==0).all(1).sum()),
        unequal_corners=int(np.any(weight[:,:1]!=weight[:,1:],axis=1).sum()),counts={})
    layers={}
    for name,ref in regions.items():
        selected=(ids<carrier['kept']) if name=='hostTint' else (ids>=carrier['kept'])
        where=np.searchsorted(ref,ids[selected])
        assert np.all(where<len(ref)) and np.array_equal(ref[where],ids[selected]),name
        change['counts'][name]=len(where)
        if not len(where):continue
        # One 40-byte record per changed triangle. Original loop order is
        # preserved even if ids in change.npz were not in ascending order.
        records=np.empty(len(where),dtype=[('offset','<u4'),('weights','<f4',(3,)),('old','<f4',(3,)),('new','<f4',(3,))])
        records['offset']=where
        records['weights']=weight[selected]
        records['old']=old_signal[selected]
        records['new']=new_signal[selected]
        data=records.tobytes()
        s['layers'][name]=dict(sha=sha(data),size=len(data),gz=True)
        layers[name]=base64.b64encode(gzip.compress(data,compresslevel=4,mtime=0))
    assert sum(change['counts'].values())==len(ids)
    change['control_curve']='smoothstep(0.31, 0.69, interpolated Blender corner attribute)'
    change['old_control_sha256']=sha(old_signal)
    change['new_control_sha256']=sha(new_signal)
    change['max_target_error']=float(abs(dye(new_signal)-weight).max())
    s['change']=change
    return s,old,layers

def build():
    s,old,layers=settings()
    read(Path(__file__).resolve())
    code=read(D/'web/viewer.js').decode().replace('__SETTINGS__',json.dumps(s,separators=(',',':')))
    template=read(D/'web/viewer.template.html').decode()
    assert template.count('__DATA__')==template.count('__CODE__')==1
    checks=read(D/'web/check.mjs').decode()
    source=W/'viewer.mjs'
    source.write_text(code)
    bundle=W/'c25c.min.js'
    subprocess.run([str(W/'node_modules/.bin/esbuild'),str(source),'--bundle','--minify','--target=chrome114',
                   '--outfile='+str(bundle)],check=True)
    body=bundle.read_text().replace('</script','<\\/script')
    license=(W/'node_modules/three/LICENSE').read_text()
    v=json.loads((W/'node_modules/three/package.json').read_text())['version']
    assert v==old['three']=='0.172.0'
    tail='\n<!-- Three.js '+v+'\n'+license+'\nMeshoptimizer decoder © 2016-2022 Arseny Kapoulkine, MIT. Same permission and license terms as above. -->\n'
    before,after=(template.replace('__CODE__',body)+tail).split('__DATA__')
    out=W/'viewer.html'
    # Transfer only the existing base64 data elements, never the previous
    # JavaScript. No extra GLB or .blend files are opened or written.
    prior=PREV/'viewer.html'
    with prior.open('rb') as file,mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as src,out.open('wb') as dst:
        assert sha(src)==old['sha256'] and len(src)==old['size']
        sources[os.path.relpath(prior,D)]=old['sha256']
        dst.write(before.encode())
        offset=0
        for k in s['layers']:
            start=b'<script type="text/plain" id="'+k.encode()+b'">'
            if k in layers:
                dst.write(start+layers[k]+b'</script>\n')
                continue
            a=src.find(start,offset)
            assert a>=0,k
            b=src.find(b'</script>',a+len(start))
            assert b>a
            offset=b+9
            dst.write(memoryview(src)[a:offset])
            dst.write(b'\n')
        dst.write(after.encode())
    res=subprocess.run(['node','--input-type=module'],input=checks,text=True,cwd=W,capture_output=True)
    if res.returncode:
        print(res.stderr[-3000:],file=sys.stderr)
        raise RuntimeError('Node mesh and material verification failed')
    report=dict(three=v,source_sha256=sources,layers=s['layers'],triangles=s['triangles'],
        shots=list(s['shots']),items=s['meshes'],seams=s['seams'],host=s['host'],
        materials=s['paletteB'],belt=s['belt'],change=s['change'],validation=json.loads(res.stdout),
        assembly='C25B meshes shared by both views. Changed faces use independent per-corner float32 weights with the original positions and normals, and no overlapping triangles.',
        display='Three.js linear-space material interpolation. Blender-specific edge smoothing and ambient occlusion are not reproduced.')
    with out.open('rb') as file,mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as page:
        report.update(size=len(page),sha256=sha(page))
    for rel,h in sources.items():
        if D/rel==prior:continue
        if rel.endswith('/viewer.html'):continue
        assert sha((D/rel).read_bytes())==h,('changed source',rel)
    spec=W/'viewer.json'
    spec.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    os.replace(out,D/'viewer.html')
    os.replace(spec,D/'records/viewer.json')
    print(json.dumps({k:report[k] for k in ('sha256','size','change','validation')},ensure_ascii=False))

if __name__=='__main__':build()

