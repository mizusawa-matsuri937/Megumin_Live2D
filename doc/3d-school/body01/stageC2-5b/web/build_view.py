"""Make a self-contained C25/C25B review. Reuse only C25's frozen packing logic.
Run: python3 -B web/build_view.py <scratch with three@0.172.0 and esbuild>
No server, original model, or network is needed when viewing the finished file.
"""
from pathlib import Path
import base64
import gzip
import hashlib
import io
import json
import os
import runpy
import struct
import subprocess
import sys
import numpy as np

sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1]
B=D.parent
PREV=B/'stageC2-5'
W=Path(sys.argv[1]).resolve()
assert not W.is_relative_to(B)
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

def js(path):
    return json.loads(read(path))

def npz(path):
    with np.load(io.BytesIO(read(path)),allow_pickle=False) as f:
        return dict(f)

def baseline(tags):
    # The frozen pack() reads C24/C25 assets and writes only into the supplied
    # stream and scratch/field.mjs. It never calls the old publish step.
    manifest=js(PREV/'records/viewer.json')
    script=PREV/'src/build_view.py'
    read(script,manifest['source_sha256']['src/build_view.py'])
    prev=runpy.run_path(str(script))
    s=prev['pack'](tags)
    for f,h in prev['sources'].items():
        assert manifest['source_sha256'][f]==h,f
        sources[os.path.relpath(PREV/f,D)]=h
    assert s['layers']==manifest['layers']
    assert s['meshes']==manifest['items']
    assert s['triangles']==manifest['triangles']
    return s

def retained_indices(s):
    """Compact Blender-host vertex -> original C01 vertex, as in C25 src/body.py."""
    record=js(PREV/'records/assembly.json')['body']
    data=read(B/'stageC/compatible/C01_blender.glb',record['C01'])
    n=struct.unpack_from('<I',data,12)[0]
    gl=json.loads(data[20:20+n])
    def attr(k):
        a=gl['accessors'][k]
        view=gl['bufferViews'][a['bufferView']]
        channels={'VEC3':3,'SCALAR':1}[a['type']]
        return np.ndarray((a['count'],channels),buffer=data,dtype='<u4' if k==3 else '<f4',
            offset=28+n+view.get('byteOffset',0)+a.get('byteOffset',0))
    raw=attr(3).reshape(-1,3)
    keep=np.zeros(len(raw),bool)
    keep[npz(B/'stageC2-4/cuff/body.npz')['keep']]=True
    keep[npz(PREV/'fit/cut.npz')['removed']]=False
    keep[3759463:3759473]=False
    assert sha(np.packbits(keep,bitorder='little'))==s['layers']['kept25']['sha']
    tri=raw[keep]
    assert len(tri)==record['retained']==3613897
    used=np.zeros(len(attr(0)),bool)
    used[tri.ravel()]=True
    compact_to_raw=np.flatnonzero(used).astype('<u4')
    return tri,compact_to_raw,attr(0),np.array(gl['nodes'][0]['translation'])

def pack(tags):
    belt=js(D/'belt/parts.json')
    palette=js(D/'materials/realtime.json')
    for key,value in js(D/'materials/selected.json').items():
        if isinstance(value,str):value={'color':value,'emissive':value}
        assert isinstance(value,dict),key
        palette[key]={**palette.get(key,{}),**value}
    assert all('color' in m and 'roughness' in m for m in palette.values())
    shots=js(D/'records/cameras.json')
    zones=npz(D/'records/zones.npz')
    patch=npz(D/'fit/patch.npz')
    assert len(belt)>0 and {'overall','belt','buckle','legs'}<=shots.keys()
    s=baseline(tags)
    s['paletteB']=palette
    s['shots']=shots
    s['belt']=[]
    s['upperB']={'coat':'coat','shirt':'skirt','neck':'neck'}
    assert set(s['upperB'].values())|{'lining'} <= palette.keys()
    def embed(name,data):
        assert name not in s['layers']
        data=np.ascontiguousarray(data).tobytes()
        s['layers'][name]=dict(sha=sha(data),size=len(data),gz=True)
        tags.write(b'<script type="text/plain" id="'+name.encode()+b'">')
        tags.write(base64.b64encode(gzip.compress(data,compresslevel=3,mtime=0)))
        tags.write(b'</script>\n')

    def geometry(name,src,labels,title):
        assert name not in s['meshes']
        p=np.ascontiguousarray(src['verts'],dtype='<f4')
        f=np.ascontiguousarray(src['faces'],dtype='<i4')
        z=np.asarray(src['zone'])
        assert p.shape==(len(p),3) and f.shape==(len(f),3)
        assert f.min()>=0 and f.max()<len(p) and np.isfinite(p).all()
        assert z.shape==(len(f),) and z.min()>=0 and z.max()<len(labels)
        assert set(labels)<=palette.keys(),(title,labels)
        groups=[[k,int(np.count_nonzero(z==i))] for i,k in enumerate(labels)]
        f=f[np.argsort(z,kind='stable')]
        s['meshes'][name]=dict(vertices=len(p),faces=len(f),groups=[a for a in groups if a[1]],
             label=title,min=p.min(0).tolist(),max=p.max(0).tolist(),index_sha256=sha(f))
        embed(name+'V',p)
        embed(name+'F',np.diff(f.ravel(),prepend=np.int32(0)).astype('<i4'))

    raw,compact,pos,tr=retained_indices(s)
    keys=zones['keys'].astype(str).tolist()
    z=zones['zone']
    assert z.shape==(len(raw),)
    assert len(keys)<255 and len(keys)==len(set(keys))
    assert set(keys)<=palette.keys(),set(keys)-palette.keys()
    cut=patch['removed']
    assert cut.ndim==1 and cut.min()>=0 and cut.max()<len(raw) and len(np.unique(cut))==len(cut)
    z=z.astype('i')
    z[cut]=255
    assert np.all(((z>=0)&(z<len(keys)))|(z==255)) and (z==255).sum()==len(cut)
    z=z.astype('u1')
    embed('zonesB',z)
    counts=np.bincount(z,minlength=256)
    groups=[[k,int(counts[i])] for i,k in enumerate(keys)]
    # Verify the actual index stream generated by JS, not just the counts.
    grouped=raw[np.argsort(z,kind='stable')[:len(raw)-len(cut)]]
    s['host']=dict(groups=groups,base_index_sha256=sha(raw),index_sha256=sha(grouped),
                   base=len(raw),kept=len(grouped),removed=len(cut),compact=len(compact))
    still_used=np.zeros(len(pos),bool)
    still_used[grouped.ravel()]=True
    del grouped
    patch['zone']=np.load(io.BytesIO(read(D/'records/patch_zones.npy')),allow_pickle=False)
    geometry('waistPatch',patch,keys,'腰部补面')
    geometry('pleat',npz(D/'legs/pleat.npz'),['skirt','hem','skirt_inner'],'裙摆内折片')
    local=patch['seam_local']
    orig=compact[patch['seam_original']]
    # The top edge touches the C25 bridge. Some ids are no longer on the
    # retained C01 shell but are still present on that transition surface.
    bridge=npz(PREV/'fit/bridge.npz')['old_original']
    s['seams']['waist_also_on_bridge']=int(np.count_nonzero(np.isin(orig,bridge)))
    still_used[bridge]=True
    still_used[npz(B/'stageC2-4/cuff/body.npz')['seam_original']]=True
    missing=~still_used[orig]
    if missing.any():
        # A UV boundary can have two coincident vertex ids. Prefer the one on
        # the retained side of the cut, in the same order as src/prepare.py.
        near=np.flatnonzero(still_used&(pos[:,1]>.65)&(pos[:,1]<.71))
        lookup={tuple(pos[i]):i for i in near}
        orig[missing]=[lookup[tuple(pos[i])] for i in orig[missing]]
    assert still_used[orig].all()
    p=(pos[orig].astype('d')+tr)[:,[0,2,1]]*[1,-1,1]
    error=np.linalg.norm(p-patch['verts'][local],axis=1)
    assert error.max()<2.e-7,error.max()
    embed('jointB',np.column_stack([local,orig]).astype('<u4'))
    s['seams']['waist']=len(local)
    s['seams']['waist_max_position_error']=float(error.max())
    s['seams']['waist_reassigned']=int(missing.sum())
    del raw,compact,pos
    for name,(label,labels) in belt.items():
        key='waist_'+name
        assert name.isidentifier()
        geometry(key,npz(D/'belt'/(name+'.npz')),labels,label)
        s['belt'].append(key)
    belt_count=sum(s['meshes'][k]['faces'] for k in s['belt'])
    pleat_count=s['meshes']['pleat']['faces']
    t=s['triangles']
    t.update(belt=belt_count,waist_patch=len(patch['faces']),waist_removed=len(cut),
        host_kept=s['host']['kept'],pleat=pleat_count,
        C25B=t['C25']-len(cut)+len(patch['faces'])+belt_count+pleat_count)
    # Match the complete reassembled Blender carrier by material, not just
    # its triangle count. The C25B carrier has no legacy metal or belt faces.
    regions=dict(groups)
    for k,n in s['meshes']['upper']['groups']:regions[s['upperB'][k]]+=n
    regions['lining']+=t['liner']
    for k,n in s['meshes']['waistPatch']['groups']:regions[k]+=n
    assert not any(v for k,v in regions.items() if k.startswith(('belt','buckle')))
    s['host']['assembled_zones']=regions
    if (D/'records/carrier.json').is_file():
        carrier=js(D/'records/carrier.json')
        assert carrier['zones']==regions and sum(regions.values())==carrier['triangles']
        assert carrier['reassigned_seam_representatives']==int(missing.sum())
        assert carrier['inputs']['fit/patch.npz']==sources['fit/patch.npz']
    if (D/'records/assembly.json').is_file():
        final=js(D/'records/assembly.json')
        if isinstance(final.get('triangles'),int):
            assert final['triangles']==t['C25B'],(final['triangles'],t['C25B'])
    return s

def build():
    # Build in scratch and publish only after validation.
    tags=W/'packed.dat'
    with tags.open('wb') as stream:
        settings=pack(stream)
    read(Path(__file__).resolve())
    code=read(D/'web/viewer.js').decode().replace('__SETTINGS__',json.dumps(settings,separators=(',',':')))
    template=read(D/'web/viewer.template.html').decode()
    assert template.count('__DATA__')==template.count('__CODE__')==1
    source=W/'viewer.mjs'
    source.write_text(code)
    bundle=W/'c25b.min.js'
    subprocess.run([str(W/'node_modules/.bin/esbuild'),str(source),'--bundle','--minify','--target=chrome114',
                   '--outfile='+str(bundle)],check=True)
    body=bundle.read_text().replace('</script','<\\/script')
    license=(W/'node_modules/three/LICENSE').read_text()
    version=json.loads((W/'node_modules/three/package.json').read_text())['version']
    assert version=='0.172.0'
    tail='\n<!-- Three.js '+version+'\n'+license+'\nMeshoptimizer decoder © 2016-2022 Arseny Kapoulkine, MIT. Same permission and license terms as above. -->\n'
    before,after=(template.replace('__CODE__',body)+tail).split('__DATA__')
    out=W/'viewer.html'
    with out.open('wb') as stream,tags.open('rb') as chunks:
        stream.write(before.encode())
        import shutil
        shutil.copyfileobj(chunks,stream,length=1024*1024)
        stream.write(after.encode())
    tags.unlink()
    # Check every emitted payload before replacing the review page.
    page=out.read_bytes()
    for key,meta in settings['layers'].items():
        target=('id="'+key+'">').encode()
        start=page.index(target)+len(target)
        end=page.index(b'</script>',start)
        buf=base64.b64decode(page[start:end],validate=True)
        if meta['gz']:buf=gzip.decompress(buf)
        assert len(buf)==meta['size'] and sha(buf)==meta['sha'],key
    assert b'index.html' in page and b'__SETTINGS__' not in page
    out_meta=dict(sha256=sha(page),size=len(page),three=version,
        source_sha256=sources,layers=settings['layers'],triangles=settings['triangles'],
        shots=list(settings['shots']),items=settings['meshes'],seams=settings['seams'],
        host=settings['host'],belt=settings['belt'],materials=settings['paletteB'],
        assembly='C25 + C25B. C25 host and all additions are separately indexed. C25B replaces waist faces and host materials. Upper, hands and gloves share geometry. No visual offsets.',
        display='Lighting and fabric use Three.js approximations. Fabric UV charts stay in Blender and are not duplicated in the viewer.')
    del page
    # Validate both GLBs in Node with actual Meshopt decoding, no browser.
    checks=subprocess.run(['node','--input-type=module'],input=read(D/'web/check.mjs').decode(),text=True,cwd=W,capture_output=True)
    if checks.returncode:
        print(checks.stderr[-3000:],file=sys.stderr)
        raise RuntimeError('Node geometry validation failed')
    out_meta['validation']=json.loads(checks.stdout)
    for source,h in sources.items():
        assert sha((D/source).read_bytes())==h,('source changed during build',source)
    spec=W/'viewer.json'
    spec.write_text(json.dumps(out_meta,indent=2,ensure_ascii=False)+'\n')
    os.replace(out,D/'viewer.html')
    os.replace(spec,D/'records/viewer.json')
    print(json.dumps({'bytes':out_meta['size'],'triangles':settings['triangles'],'checks':out_meta['validation']},ensure_ascii=False))

if __name__=='__main__':
    build()

