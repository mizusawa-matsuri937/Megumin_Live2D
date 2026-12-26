"""Data-only visualisation. Native C01 radial intersections and exact attachment loops."""
import sys
sys.dont_write_bytecode=True
from source import *
import tempfile,base64,subprocess

def draft():
    d=np.load(D/'upper.npz')
    z=d['z']
    img=np.roll(d['RGB'][(z>=.780)&(z<=.970)][::-1],360,axis=1)
    img=np.concatenate([img,np.full(img.shape[:2]+(1,),255,'u1')],axis=2)
    n=np.load(D/'curves.npz')
    curve=lambda k:np.roll(n[k],360,axis=0)[:,2].tolist()
    br=dict(np.load(D/'bridge.npz'))
    polygons=[]
    for i,(v0,v1,f0,f1) in enumerate(br['ranges']):
        old=br['old_local'];new=br['core_local']
        polygons.append([br['verts'][ind[(ind>=v0)&(ind<v1)],:2].tolist()for ind in (old,new)])
    data=dict(image=base64.b64encode(img.tobytes()).decode(),w=int(img.shape[1]),h=int(img.shape[0]),polygons=polygons,
              top=curve('top'),bottom=curve('bottom'),cord=curve('rope_center_est'),valid=np.roll(n['valid'],360).tolist())
    with tempfile.TemporaryDirectory(dir=D)as tmp:
        subprocess.run(['swift','-module-cache-path',tmp,'plot.swift'],cwd=D,input=json.dumps(data).encode(),check=True)
if __name__=='__main__':draft()
