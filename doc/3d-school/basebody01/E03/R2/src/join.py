from common import *
from bake import curves
D=P/'R2'
def install(b,h,rows):
 raw=field(b.data.vertices)
 xyz=raw.copy()
 cfg=read(D/'records/sculpt.json');proof={}
 for path in cfg['parts']:
  d=np.load(D/path);i=d['ids']
  assert np.array_equal(raw[i],d['old'])
  xyz[i]+=d['new']-d['old']
  proof[path]=dict(points=len(i),sha=sha(D/path))
 key=b.shape_key_add(name='R2 · 下颌弧面与肩颈',from_mix=False)
 key.data.foreach_set('co',xyz.ravel());key.value=0
 b.data.update()
 ins=curves(b.data.shape_keys,'R2 · 颈部过渡')
 ins('key_blocks["'+key.name+'"].value',((i+1,int(a['key'] is not None))for i,a in enumerate(rows)))
 idx=np.flatnonzero((xyz!=raw).any(1))
 ref=np.load(D/'records/join.npz')
 assert np.array_equal(ref['ids'],idx) and np.array_equal(ref['old'],raw[idx]) and np.array_equal(ref['new'],xyz[idx])
 save(D/'records/sculpt_proof.json',proof)
 if cfg.get('shader'):
  sys.path.insert(0,str(D/'team/normals'))
  import neck_shading
  neck_shading.install(h,b)
