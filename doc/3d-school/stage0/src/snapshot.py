"""Read-only Cubism reference sampling. Run with the existing project tools, JSC and FFmpeg."""
from pathlib import Path
import json, hashlib, subprocess as sp, tempfile, numpy as np
from PIL import Image
BASE=Path(__file__).resolve().parents[1]
ROOT=BASE.parents[2]
S=ROOT/'classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit'
REF=ROOT/'Megumin_3D_Reference'
OUT=BASE/'reference'
JSC='/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,data):
    (OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def call(*cmd):
    sp.run([str(s) for s in cmd],cwd=ROOT,check=True,stdout=sp.DEVNULL)
def sha():
    d=json.loads((BASE.parent/'school-inventory.json').read_text())
    check=d['files_sha256'].copy()
    for x in d['motions']+d['expressions']:
        check[str((S/'motions'/(x['id']+'.motion3.json')).relative_to(ROOT))]=x['source_sha256']
    for f,h in check.items(): assert digest(ROOT/f)==h,f
    paths=[*sorted(x for x in S.rglob('*') if x.is_file() and not x.name.startswith('.')),
          *sorted(x for x in REF.rglob('*') if x.is_file() and x.suffix in ['.md','.json','.jpg','.png']),
          ROOT/'tools/task6/cubism_headless.mjs',ROOT/'Megumin_Live2D_Studio/vendor/live2dcubismcore.min.js']
    return dict(inventory_matches=len(check),files={str(f.relative_to(ROOT)):digest(f) for f in paths})
def sample(tmp):
    lock=sha()
    def run(j):
        (tmp/'i.json').write_text(json.dumps(j))
        call(JSC,'-m','tools/task6/cubism_headless.mjs','--',tmp/'i.json',tmp/'o.json')
        return json.loads((tmp/'o.json').read_text())
    moc=str(next(S.glob('*.moc3')).relative_to(ROOT))
    spec={'mocPath':moc}
    poses=[('neutral',{}),('wait',dict(motionPath=str((S/'motions/00_Wait_01.motion3.json').relative_to(ROOT)),time=0.0)),('pride',dict(motionPath=str((S/'motions/00_Pride_01.motion3.json').relative_to(ROOT)),time=1.7))]
    tex={}
    for i,f in enumerate(sorted((S/'textures').glob('*.png'))):
        path=tmp/f'{i}.rgba'
        call('ffmpeg','-loglevel','error','-i',f,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo',path)
        tex[str(i)]=dict(width=2048,height=2048,rgbaPath=str(path))
    jobs=[]
    dims=(1500,2250)
    for k,pose in poses:
        ins=run(dict(**spec,**pose,mode='inspect'))
        ids=[x['id'] for x in ins['drawables'] if x['parentPartId']=='PartsHat']
        assert ids and ins['counts']=={'parameters':103,'parts':18,'drawables':186}
        for part in ['visible','hat']:
            jobs.append(dict(**spec,**pose,mode='render',width=dims[0],height=dims[1],
                outputRgbaPath=str(tmp/(k+part+'.rgba')),textures=[{'cacheKey':i} for i in tex],
                **({'onlyDrawables':ids} if part=='hat' else {})))
    assert run(dict(mode='batch',textureCache=tex,jobs=jobs))['ok']
    rows={}
    for k,pose in poses:
        img=tmp/(k+'visible.rgba')
        call('ffmpeg','-loglevel','error','-y','-f','rawvideo','-s','1500x2250','-pix_fmt','rgba','-i',img,'-frames:v','1','-compression_level','9',OUT/(k+'.png'))
        a,b=[np.fromfile(tmp/(k+tag+'.rgba'),np.uint8).reshape(2250,1500,4) for tag in ['visible','hat']]
        assert np.array_equal(np.asarray(Image.open(OUT/(k+'.png'))),a)
        measure={}
        for cutoff in [64,128,192]:
            ya,xa=np.where(a[:,:,3]>=cutoff)
            yh,xh=np.where(b[:,:,3]>=cutoff)
            assert ya.min()>0 and ya.max()<2249 and xa.min()>0 and xa.max()<1499
            measure[cutoff]=dict(top=int(ya.min()),sole=int(ya.max()),hat_x=[int(xh.min()),int(xh.max())],width_mm=round((xh.max()-xh.min())*1640/(ya.max()-ya.min()),3))
        rows[k]=dict(pose=pose or {'parameters':'moc defaults'},sha256=digest(OUT/(k+'.png')),samples=measure)
    assert sha()==lock
    save('sources.json',lock)
    save('poses.json',dict(canvas=dims,tool='tools/task6/cubism_headless.mjs / Cubism Core 5.1.0',view=[-1500,1500,-2250,2250],alpha_cutoff=128,poses=rows))
    print(len(lock['files']),[(k,r['samples'][128]) for k,r in rows.items()])
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as t: sample(Path(t))
