"""Regenerate a working copy. Keep historical stills and SHA256SUMS outside the build."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import subprocess, sys, os, json, shlex, tempfile
d=Path(__file__).resolve().parents[1]
s=d/'src'
jobs=json.loads((s/'shots.json').read_text())
model=d/'Megumin_School_Outfit_S1.blend'
tmp=d/'work/root'
def digest(p):
    return sha256(p.read_bytes()).hexdigest()
def run(*args):
    subprocess.run(list(map(str,args)),cwd=d,check=True,env=env)
def assemble(name):
    for arg in jobs[name]:run(*bl,'-P',s/'build.py','--',*shlex.split(arg))
def native():
    run(*bl,model,'-P',s/'render.py')
def audit():
    run(*bl,model,'-P',s/'audit.py','--',d/'review/mesh.json')
    run(*bl,model,'-P',s/'scan.py')
if __name__=='__main__':
    if '--rebuild-copy' not in sys.argv:sys.exit('Use --rebuild-copy in a separate copy of stage1. This overwrites its models, renders and review reports.')
    tmp.mkdir(exist_ok=True,parents=True)
    (d/'review').mkdir(exist_ok=True)
    (d/'versions').mkdir(exist_ok=True)
    bl=[os.environ.get('BLENDER','/Applications/Blender.app/Contents/MacOS/Blender'),'-b','--factory-startup','--disable-autoexec','--python-exit-code','11']
    with tempfile.TemporaryDirectory() as folder:
        env=dict(os.environ,BLENDER_USER_RESOURCES=folder)
        run('c++','-O3','-std=c++17',s/'preview.cpp','-o',d/'work/preview')
        assemble('versions')
        assemble('reopened')
        assert all(digest(tmp/('master'+ext))==digest(tmp/('final'+ext)) for ext in ['.tri','.json','_0.png'])
        audit()
        for name in ('1A_Head','1B_Hair','1C_Silhouette'):
            run(*bl,'-P',s/'build.py','--','--source','versions/'+name+'.blend','--save-tri','--out','work/root/'+name,'--angles','')
        run(sys.executable,s/'compare.py')
        with ThreadPoolExecutor(max_workers=3) as pool:
            tasks=[pool.submit(native)]+[pool.submit(assemble,k) for k in ('hairseq','views','masks','headtest','abtest')]
            for t in tasks:t.result()
        run(sys.executable,s/'embed.py','work/root/final')
        run(sys.executable,s/'metrics.py')
        run('node',s/'plates.cjs')
        for args in ((),('--','--arc'),('--','--seal')):
            run(*bl,'-P',s/'probe_face.py',*args)
        run(*bl,'-P',s/'probe_arm.py')
        run(sys.executable,s/'probe_arm.py','--draw')
