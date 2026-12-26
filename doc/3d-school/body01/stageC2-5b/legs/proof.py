"""Orthographic views of the supplied C25 triangles with direct per-face colors."""
from pathlib import Path
import numpy as np,struct,subprocess,tempfile,os
from contextlib import contextmanager
D=Path(__file__).resolve().parent
@contextmanager
def renderer():
    global app
    with tempfile.TemporaryDirectory(dir=D) as folder:
        app=Path(folder)/'renderer'
        subprocess.run(['clang++','-std=c++17','-O3',str(D/'render.cpp'),'-lz','-o',str(app)],check=True,env={**os.environ,'TMPDIR':folder})
        yield

def render(stem,v,t,cols,views=(0,180,90),scale=1630,width=440,height=1000,center=(.03,0,.293),diff=.58):
    data=[]
    for i,a in enumerate(views):
        if isinstance(a,tuple):az,el=a
        else:az,el=a,0
        data+=[(i+.5)*width,height*.5,*center,scale,np.deg2rad(az),np.deg2rad(el),diff,width]
    with open(D/(stem+'.png'),'wb') as output:
        subprocess.run([app],input=struct.pack('<5I',len(v),len(t),width*len(views),height,len(views))+v.astype('<f4').tobytes()+t.astype('<i4').tobytes()+cols.astype('uint8').tobytes()+np.array(data,'<f4').tobytes(),stdout=output,check=True)

