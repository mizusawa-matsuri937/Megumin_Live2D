"""Recompute C2-6 QA using one background read of the C25C blend, then single-thread jobs."""
import os,sys,subprocess,tempfile
from pathlib import Path
D=Path(__file__).resolve().parent
SRC=D.parents[1]/'stageC2-5c/model/Megumin_School_C25C.blend'
BLENDER='/Applications/Blender.app/Contents/MacOS/Blender'
def main():
    with tempfile.TemporaryDirectory(prefix='c26qa.',dir='/private/tmp') as scratch:
        env=dict(os.environ,C26_QA_TMP=scratch,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
        subprocess.run([BLENDER,'--background','--factory-startup','--threads','1','--disable-autoexec',str(SRC),
          '--python-exit-code','1','--python',str(D/'export_mesh.py')],env=env,cwd=D,check=True)
        for name in ('audit','pairs','segments','contained','sight','clasp','verify'):
            subprocess.run([sys.executable,'-B',str(D/(name+'.py'))],env=env,cwd=D,check=True)
if __name__=='__main__':main()

