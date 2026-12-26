"""Pack the original C24 layers and the new C25 meshes. Requires a temporary
directory with three@0.172.0 and esbuild; no internet or server at display time.
python3 -B src/build_view.py <temporary-bundler-directory>
"""
from pathlib import Path
import ast
import base64
import gzip
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import numpy as np
from PIL import Image

D=Path(__file__).resolve().parents[1]
B=D.parent
OLD=B/'stageC2-4'
W=Path(sys.argv[1]).resolve()
assert (W/'node_modules/.bin/esbuild').is_file()
assert (W/'node_modules/three/package.json').is_file()
assert not W.is_relative_to(B)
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

def npz(path,expected=None):
    with np.load(io.BytesIO(read(path,expected)),allow_pickle=False) as f:
        return dict(f)

def glb(path,manifest):
    data=read(path,js(manifest)['sha256'])
    magic,version,total,n,typ=struct.unpack_from('<4sIII4s',data)
    assert (magic,version,total,typ)==(b'glTF',2,len(data),b'JSON')
    gl=json.loads(data[20:20+n])
    assert len(gl['meshes'])==len(gl['nodes'])==1
    prim,=gl['meshes'][0]['primitives']
    count=gl['accessors'][prim['indices']]['count']
    assert prim.get('mode',4)==4 and count%3==0
    for item in gl['images']:
        view=gl['bufferViews'][item['bufferView']]
        a=28+n+view.get('byteOffset',0)
        with Image.open(io.BytesIO(data[a:a+view['byteLength']])) as im:
            assert im.size==(4096,4096)
            im.verify()
    assert len(gl['images'])==3
    return data,count//3

def read_items():
    tree=ast.parse(read(D/'src/parts.py'))
    entries=[ast.literal_eval(x.value) for x in tree.body if isinstance(x,ast.Assign)
             and any(isinstance(v,ast.Name) and v.id=='items' for v in x.targets)]
    assert len(entries)==1
    return entries[0]

def pack(tags):
    # Both versions share these exact meshes, textures and vertex transforms.
    master=js(OLD/'records/assembly.json')
    baseline=js(OLD/'records/web.json')
    hand_meta=js(B/'stageC2-3b/records/shape.json')
    cuff=npz(OLD/'cuff/body.npz',master['body']['cuff'])
    glove=npz(OLD/'records/glove.npz',master['glove_sha256'])
    field=read(B/'stageC2-3b/records/field.f64',hand_meta['field_sha256'])
    (W/'field.mjs').write_bytes(read(B/'stageC2-3b/src/field.mjs'))
    palette=js(D/'material/realtime.json')
    palette['neck']=dict(color='#F5C5AF',roughness=.49,metalness=0,specularIntensity=.72)
    s=dict(matrix=master['transform'],skin=js(OLD/'skin/parameters.json'),
           weight=master['weight'],scale=master['diffuse'],positions=hand_meta['position_sha256'],
           normals=hand_meta['normal_sha256'],shots=js(D/'records/cameras.json'),
           palette=palette, layers={},meshes={},triangles={})
    def embed(name,data,compress=True):
        if isinstance(data,np.ndarray):data=data.tobytes(order='C')
        meta=dict(sha=sha(data),size=len(data),gz=compress)
        if name in baseline:
            assert meta==baseline[name],('C24 layer changed',name)
        assert name not in s['layers']
        s['layers'][name]=meta
        stored=gzip.compress(data,compresslevel=3,mtime=0) if compress else data
        tags.write(b'<script type="text/plain" id="'+name.encode()+b'">')
        tags.write(base64.b64encode(stored))
        tags.write(b'</script>\n')

    def geometry(name,points,tri,zone=None,labels=None,title=None):
        p=np.ascontiguousarray(points,dtype='<f4')
        f=np.ascontiguousarray(tri,dtype='<i4')
        assert p.shape==(len(p),3) and f.shape==(len(f),3)
        assert f.min()>=0 and f.max()<len(p) and np.isfinite(p).all()
        meta=dict(vertices=len(p),faces=len(f),groups=[],label=title or name,
                  min=p.min(0).tolist(),max=p.max(0).tolist())
        if zone is not None:
            assert zone.shape==(len(f),) and zone.min()>=0 and zone.max()<len(labels)
            # Stable group order. This changes draw order only. A shared index
            # keeps the surface smooth across the stripe and fabric boundaries.
            groups=[]
            for i,k in enumerate(labels):
                assert k in palette,k
                chosen=f[zone==i]
                if len(chosen):
                    meta['groups'].append([k,len(chosen)])
                    groups.append(chosen)
            f=np.concatenate(groups)
            assert sum(a[1] for a in meta['groups'])==meta['faces']
        meta['index_sha256']=sha(f)
        s['meshes'][name]=meta
        embed(name+'V',p)
        embed(name+'F',np.diff(f.ravel(),prepend=np.int32(0)).astype('<i4'))

    body,n01=glb(B/'stageC/raw/Megumin_School_Body_C01.glb',B/'stageC/records/original_glb.json')
    embed('origBody',body,False)
    del body
    hand,nh=glb(B/'stageC2-3/raw/H02_Right_Hand.glb',B/'stageC2-3/records/original_glb.json')
    embed('origHand',hand,False)
    del hand
    embed('taper',field)
    assert nh==hand_meta['triangles']
    keep=np.zeros(n01,np.uint8)
    keep[cuff['keep']]=1
    old_n=int(keep.sum())
    assert old_n==master['body']['retained']==len(cuff['keep'])
    embed('kept',np.packbits(keep,bitorder='little'))
    cut=npz(D/'fit/cut.npz')['removed']
    assert np.all(keep[cut]) and len(np.unique(cut))==len(cut)
    keep[cut]=0
    assert np.all(keep[3759463:3759473])
    keep[3759463:3759473]=0
    retained=int(keep.sum())
    assert old_n-retained==len(cut)+10
    embed('kept25',np.packbits(keep,bitorder='little'))
    for key,source in [('liner',cuff),('cloth',glove)]:
        geometry(key,source['verts'],source['faces'])
    f=glove['faces'];tone=np.array([.45,.12,.62,.34])[glove['zone']]
    deg=np.bincount(f.ravel())
    c=np.bincount(f.ravel(),np.repeat(tone,3))/deg
    for _ in range(3):
        c=np.bincount(f.ravel(),np.repeat(c[f].mean(1),3))/deg
    embed('colors',np.round(c*255).astype('u1'))
    assert baseline.keys()<=s['layers'].keys()

    # Match the geometric seam in src/body.py. Co-located core and bridge
    # vertices use one index. C01 and C25 share immutable C01 geometry and
    # textures. Explicit normal links keep the retained edge visually smooth.
    bridge=npz(D/'fit/bridge.npz')
    core=npz(D/'records/core.npz')
    cl,co=bridge['core_local'],bridge['core_original']
    assert np.max(np.abs(bridge['verts'][cl]-core['verts'][co]))<1e-7
    add=np.ones(len(bridge['verts']),bool)
    add[cl]=False
    ix=np.cumsum(add,dtype=np.int32)-1+len(core['verts'])
    ix[cl]=co
    geometry('upper',np.vstack([core['verts'],bridge['verts'][add]]),
             np.vstack([core['faces'],ix[bridge['faces']]]),
             np.r_[core['zone'],bridge['zone']],['coat','shirt','neck'],'肩颈与上衣')
    join=npz(D/'records/join.npz')
    assert np.array_equal(join['core'][co],join['bridge'][cl])
    data=np.vstack([join['core'],join['bridge'][add]]).astype('<f4')
    assert data.shape==(s['meshes']['upper']['vertices'],6)
    assert np.isfinite(data).all() and data.min()>=0 and data.max()<=1
    embed('join',data)
    embed('joint',np.column_stack([ix[bridge['old_local']],bridge['old_original']]).astype('<u4'))
    s['seams']={'core':len(co),'original':len(bridge['old_local'])}
    for key,(name,labels) in read_items().items():
        path=D/('braid' if key=='cord' else 'records')/(key+'.npz')
        src=npz(path)
        geometry(key,src['verts'],src['faces'],src['part' if key=='cord' else 'zone'],labels,name)
    shared=len(cuff['faces'])+2*(nh+len(glove['faces']))
    new=sum(m['faces'] for k,m in s['meshes'].items() if k not in ['liner','cloth'])
    s['triangles']=dict(C01=n01,C24=old_n+shared,C25=retained+shared+new,
        retained=retained,removed=len(cut)+10,arm_cut=len(cut),island=10,
        liner=len(cuff['faces']),hand=nh,glove=len(glove['faces']),
        attached=new,core=len(core['faces']),bridge=len(bridge['faces']))
    assert s['triangles']['C24']==sum(master['objects'].values())==16939696
    if (D/'records/assembly.json').exists():
        assembly=js(D/'records/assembly.json')
        assert assembly['triangles']==s['triangles']['C25']
        assert assembly['body']['retained']==retained
        assert assembly['body']['added']==s['triangles']['liner']+s['meshes']['upper']['faces']
        for k,expected in assembly['pieces'].items():
            filename=('braid' if k=='cord' else 'records')+'/'+k+'.npz'
            assert sources[filename]==expected,filename
    assert len(s['shots'])>=17
    return s

def build():
    # Build in scratch and publish only after validation.
    tags=W/'packed.dat'
    with tags.open('wb') as stream:
        settings=pack(stream)
    read(Path(__file__).resolve())
    code=read(D/'src/viewer.js').decode().replace('__SETTINGS__',json.dumps(settings,separators=(',',':')))
    template=read(D/'src/viewer.template.html').decode()
    assert template.count('__DATA__')==template.count('__CODE__')==1
    source=W/'viewer.mjs'
    source.write_text(code)
    bundle=W/'c25.min.js'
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
        assembly='C24 + C25 visible layer selection. Shared C24 geometry, two original GLBs, lossless positions and indices, station-independent material groups.',
        display='Lighting and fabric use Three.js approximations. Fabric UV charts stay in Blender and are not duplicated in the viewer.')
    del page
    # Validate both GLBs in Node with actual Meshopt decoding, no browser.
    checks=subprocess.run(['node','--input-type=module'],input=CHECKS,text=True,cwd=W,capture_output=True)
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

CHECKS=r"""
import fs from 'node:fs';
import assert from 'node:assert/strict';
import * as T from 'three';
import {prepare, visible, C, all, loadLayer, renderReview} from './viewer.mjs';
globalThis.self=globalThis;
globalThis.createImageBitmap=async blob=>({width:4096,height:4096,close(){}});
const source=fs.readFileSync('viewer.html','ascii');
let n=0;
async function layer(k){
 const token='id="'+k+'">';
 const i=source.indexOf(token);
 assert.ok(i>=0);
 n++;
 return loadLayer(k,source.substring(i+token.length,source.indexOf('</script>',i)));
}
await prepare(layer,()=>{});
assert.equal(n,Object.keys(C.layers).length);
const faceCount=(v,scope)=>all.filter(item=>visible(item,v,scope)).reduce((x,y)=>x+y.mesh.geometry.index.count/3,0);
assert.equal(faceCount('C24','all'),C.triangles.C24);
assert.equal(faceCount('C25','all'),C.triangles.C25);
for(const item of all){
 const geom=item.mesh.geometry;
 assert.ok(geom.boundingSphere && Number.isFinite(geom.boundingSphere.radius));
 assert.ok(geom.index.count>0 && geom.index.count%3===0 && geom.attributes.normal.count===geom.attributes.position.count);
 assert.ok(item.mesh.matrix.determinant()!==0);
 if(Array.isArray(item.mat))assert.equal(geom.groups.reduce((n,p)=>n+p.count,0),geom.index.count);
}
const modes=['inner','collar','tie','mantle','cord','gold','tails'];
const sizes=Object.fromEntries(modes.map(k=>[k,faceCount('C25',k)]));
assert.equal(sizes.cord,C.meshes.cord.faces);
assert.equal(sizes.tie,C.meshes.knot.faces+C.meshes.blade.faces+C.meshes.stand.faces);
assert.equal(sizes.mantle,['mantle','binding','seat','gold','cord','tailR','tailL'].reduce((n,k)=>n+C.meshes[k].faces,0));
for(const v of Object.values(sizes))assert.ok(v>0&&v<C.triangles.C25);
const carrier=all.find(i=>i.id==='upper');
for(const m of carrier.mat){
 const shader={...T.ShaderLib.physical};
 m.onBeforeCompile(shader);
 assert.ok(shader.vertexShader.includes('joinTone=previousRGB'));
 for(const s of ['diffuseColor.rgb=mix(','roughnessFactor=mix(','metalnessFactor=mix(','specularIntensityFactor = mix(']){
  assert.ok(shader.fragmentShader.includes(s),s);
 }
}
// Exercise the production controls with real Three cameras. No browser or GPU.
const controls={},dom={};
class Element {
 constructor(id){this.children=[];this.style={};this.dataset={id};this.clientWidth=1440;this.clientHeight=880}
 setAttribute(){}
 prepend(){}
 appendChild(e){this.children.push(e)}
 querySelectorAll(){return this.children}
 addEventListener(k,f){controls[k]=f}
 getRootNode(){return this}
}
for(const id of ['stage','mode','versions','home','plus','minus','views','closeups','parts','summary','tag','loading','scopeInfo']){
 assert.ok(source.includes('id="'+id+'"'));
 dom[id]=new Element(id)
}
dom.versions.children=['C24','C25'].map(x=>new Element(x));
dom.mode.children=['pbr','clay'].map(x=>new Element(x));
globalThis.document={getElementById:id=>dom[id],createElement:()=>new Element()};
globalThis.window=new Element();
globalThis.location={search:'',hash:''};
globalThis.requestAnimationFrame=f=>f();
globalThis.ResizeObserver=class{observe(){}};
let camera;
class Renderer {
 constructor(){this.domElement=new Element();this.shadowMap={};this.capabilities={maxTextureSize:2048}}
 setDrawingBufferSize(){}
 render(scene,cam){camera=cam;cam.updateMatrixWorld()}
}
await renderReview(Renderer,async()=>{});
const count=()=>all.filter(i=>i.mesh.visible).reduce((a,i)=>a+i.mesh.geometry.index.count/3,0);
const pose=()=>[...camera.matrixWorld.elements,...camera.projectionMatrix.elements];
assert.equal(count(),C.triangles.C25);
const views=[...dom.views.children,...dom.closeups.children];
assert.equal(views.length,Object.keys(C.shots).length);
const vector=([x,y,z])=>new T.Vector3(x,z,-y);
for(const b of views){
 b.onclick();
 const c=C.shots[b.dataset.id],t=vector(c.target).project(camera);
 assert.ok(Math.hypot(t.x,t.y)<1e-7 && Math.abs(t.z)<1);
 assert.ok(camera.position.distanceTo(vector(c.pos))<1e-7);
 assert.equal(camera.zoom,1);
 dom.plus.onclick();
 assert.ok(camera.zoom>1);
 const fixed=pose();
 for(const v of dom.versions.children){
  v.onclick();
  assert.deepEqual(pose(),fixed);
  assert.equal(count(),C.triangles[v.dataset.id]);
 }
}
for(const b of dom.parts.children){
 b.onclick();
 assert.equal(count(),b.dataset.id==='all'?C.triangles.C25:sizes[b.dataset.id]);
 assert.ok(pose().every(Number.isFinite));
}
dom.home.onclick();
assert.equal(count(),C.triangles.C25);
dom.mode.children[1].onclick();
assert.equal(new Set(all.filter(i=>i.mesh.visible).map(i=>i.mesh.material)).size,1);
controls.keydown({key:'w',preventDefault(){}});
assert.equal(carrier.mesh.material,carrier.mat);
console.log(JSON.stringify({runtime:'Node offline checks with Three cameras and mock DOM, without GPU rasterization',meshopt:true,hash_checks:n,objects:all.length,scope_faces:sizes,shapes_verified:true,shader_source_verified:true,camera_presets:views.length,version_switch_zoom_preserved:true,clay_and_material:true}));
"""
if __name__=='__main__':
    build()
