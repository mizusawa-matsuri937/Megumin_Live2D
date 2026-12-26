"""Nearest-texel validation of the C26B H02-S nail selector, no Blender scene or image writes.
The normal checks are conservative diagnostics, not an anatomical segmentation.
"""
from pathlib import Path
import struct,json,hashlib,io
import numpy as np
from PIL import Image
D=Path(__file__).resolve().parent
src=D.parents[1]/'stageC2-3b/model/H02-S.glb'
record=json.loads((D.parents[1]/'stageC2-6/records/C25C_source.json').read_text())['packed']
with src.open('rb')as f:
    f.seek(12)
    n,typ=struct.unpack('<I4s',f.read(8))
    idx=json.loads(f.read(n));offset=f.tell()+8
    assert typ==b'JSON' and idx['meshes'][0]['primitives'][0]['attributes']=={'POSITION':0,'NORMAL':1,'TEXCOORD_0':2}
def access(i):
    k=idx['accessors'][i]
    o=offset+idx['bufferViews'][k['bufferView']].get('byteOffset',0)+k.get('byteOffset',0)
    return np.memmap(src,dtype='<f4',mode='r',offset=o,shape=(k['count'],int(k['type'][-1])))
def image(i):
    source=idx['images'][i]
    buf=idx['bufferViews'][source['bufferView']]
    with src.open('rb') as stream:
        stream.seek(offset+buf.get('byteOffset',0));raw=stream.read(buf['byteLength'])
    assert hashlib.sha256(raw).hexdigest()==record[source['name']][2]
    with Image.open(io.BytesIO(raw)) as pic:return np.asarray(pic.convert('RGB'))
def smooth(x,lo,hi):
    y=((x-lo)/(hi-lo)).clip(0,1)
    return y*y*(3-2*y)
p=access(0);normal=access(1);uv=access(2)
u,v=np.floor((uv%1)*4096).astype(np.int32).T
assert image(0).shape==(4096,4096,3)
c=image(1)[v,u];rough=image(2)[v,u,1].astype('f')/255.
lin=c.astype('f')/255.;lin=np.where(lin<.04045,lin/12.92,((lin+.055)/1.055)**2.4)
d=lin[:,2]-.7*lin[:,1]
mask=smooth(d,.006,.016)*(1.-smooth(rough,.620,.664))*smooth(lin[:,0],.775,.845)
x,z,neg_y=p.T;y=-neg_y

prior=smooth(d,-.008,.019)*(1-smooth(rough,.612,.668))
for key,m in [('01',prior),('02',mask)]:
    selected=m>.5
    print(key,'H02-S source UV samples',len(p),'selected',int(np.count_nonzero(selected)))
    for name,band in [('fingers',z<.265),('thumb',(z>.265)&(z<.37)&(y>.11))]:
        outward=normal[:,0] if name=='fingers' else -normal[:,2]
        active=band & selected
        print(' ',name,'selected',int(active.sum()),'outward below -0.3',int((active&(outward<-.3)).sum()))
    print('  hand beyond fingertips, z >= 0.37',int(((z>=.37)&selected).sum()))
assert len(p)==2486880
for name,(a,b) in zip(('little','ring','middle','index','thumb'),
                       [(-.175,-.12),(-.12,-.052),(-.052,.02),(.02,.094),(.094,.177)]):
    ids=(mask>.5)&(y>=a)&(y<b)
    assert ids.any()
    print(name,'count',int(ids.sum()),'median original RGB',np.median(c[ids],axis=0).astype(int).tolist())
assert not np.any((z>=.37)&(mask>.5))

