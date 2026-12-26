"""Read C01 positions + UV data, with no writes to previously approved directories."""
import sys,hashlib,json
from pathlib import Path
import numpy as np
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parents[1]/'stageC'/'src'))
from finger_check import mapped_arrays,INPUT
def read():
    if '--color' not in sys.argv:sys.argv.append('--color')
    with INPUT.open("rb")as stream: assert hashlib.file_digest(stream,"sha256").hexdigest()=='6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b'
    p,f,tr,(uv,image)=mapped_arrays()
    pts=(p[:,[0,2,1]].astype(float)+tr[[0,2,1]])*[1,-1,1]
    rgb=np.array(image)
    return pts,f,uv,rgb
if __name__=='__main__':
 p,f,uv,tex=read()
 for low,hi in [(.950,.971),(.90,.92),(.86,.88),(.833,.852),(.815,.831),(.794,.813),(.75,.793),(.70,.75),(.68,.70)]:
  sel=(p[:,2]>low)&(p[:,2]<hi)
  t=np.floor((uv[sel]%1)*4096).astype('i4')
  c=tex[t[:,1],t[:,0]].astype(int)
  b=np.round(c/16)*16
  d=(b[:,0]*1000+b[:,1])*1000+b[:,2]
  v,count=np.unique(d,return_counts=True)
  print(low,hi,len(c),[(tuple(b[np.nonzero(d==v[i])[0][0]].astype(int).tolist()),int(count[i]))for i in count.argsort()[::-1][:10]])
