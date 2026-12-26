from analyse import *
from hashlib import sha256
def ss(x):
 t=np.clip(x,0.,1.)
 return t*t*(3.-2.*t)
def prepare():
 file=HERE.parents[1]/'records/join.npz';d=evaluate(file)
 p=d['p']
 tree=cKDTree(p);values={};result=d['result']
 h=sha256(file.read_bytes()).hexdigest();values['input']=h
 for tag,vert,ids,span in [('head','v','ids',.0068),('body','b','idx',.0125)]:
  v=d[vert]
  dist,index=tree.query(v,k=9);w=np.exp(-((dist-dist[:,:1])/.0007)**2);w/=w.sum(1,keepdims=True)
  x,y,z=v.T
  theta=np.abs(np.degrees(np.arctan2(y,x-.043)))
  # Identical central shader only where both surfaces touch. Longer soft falloff on throat.
  strength=1.-ss(((w*dist).sum(1)-.00086)/(span-.00086))
  strength*=ss((105.-theta)/23.)*ss((.980-z)/.011)
  if tag=='head':strength*=ss((.084-x)/.008)
  use=strength>.00001
  values[tag+'_ids']=d[ids][use];values[tag+'_fac']=strength[use].astype('f')
  result[tag]=dict(n=int(np.sum(use)),lo=v[use].min(0).tolist(),hi=v[use].max(0).tolist(),span=span)
 result['source']=h
 np.savez(HERE/'blend.npz',**values)
 (HERE/'blend.json').write_text(json.dumps(result,indent=1))
 print(result['head'],result['body'])
if __name__=='__main__':
 with tempfile.TemporaryDirectory(dir=HERE)as tmp:
  tempfile.tempdir=tmp;os.environ.update(TMPDIR=tmp,TEMP=tmp,TMP=tmp,CLANG_MODULE_CACHE_PATH=tmp+'/clang')
  prepare()
