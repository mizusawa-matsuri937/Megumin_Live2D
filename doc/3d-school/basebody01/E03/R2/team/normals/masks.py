from analyse import *
import runpy
canonical=runpy.run_path(str(HERE/"digest.py"))["canonical"]
from scipy.ndimage import gaussian_filter1d
def ss(x):
 t=np.clip(x,0.,1.)
 return t*t*(3.-2.*t)
def prepare():
 file=HERE.parents[1]/'records/join.npz';d=evaluate(file)
 p=d['p']
 tree=cKDTree(p);values={};result=d['result']
 # Orthographic lower envelope of the actual D02 chin. Long hair removed in analyse.load().
 chin=d['v'];xx,yy,zz=chin.T
 ok=(xx>.070)&(xx<.095)&(abs(yy)<.035)&(zz<.978)
 grid=np.linspace(-.035,.035,281);lift=np.full(len(grid),np.inf)
 np.minimum.at(lift,np.rint((yy[ok]+.035)/.00025).astype(int),zz[ok])
 valid=np.isfinite(lift)
 lift=gaussian_filter1d(np.interp(grid,grid[valid],lift[valid]),5.)
 # The tip sits just outside analyse.load's broad-phase crop; use the unclipped
 # front tip region instead of an extrapolated tangent there.
 with np.load(E/'work/head.npz') as raw:
  xx,yy,zz=raw['v'].T
  ok=(xx>.079)&(xx<.114)&(abs(yy)<.035)&(zz<.979)&(zz>.9499)
  observed=np.full(len(grid),np.inf)
  np.minimum.at(observed,np.rint((yy[ok]+.035)/.00025).astype(int),zz[ok])
  valid=np.isfinite(observed)
  observed=gaussian_filter1d(np.interp(grid,grid[valid],observed[valid]),5.)
  lift=np.minimum(lift,observed)
 result['chin_profile_z']=[float(t) for t in lift[::20]]
 h=canonical(file);values['input']=h
 for tag,vert,ids,span in [('head','v','ids',.0068),('body','b','idx',.0125)]:
  v=d[vert]
  dist,index=tree.query(v,k=9);w=np.exp(-((dist-dist[:,:1])/.0007)**2);w/=w.sum(1,keepdims=True)
  x,y,z=v.T
  theta=np.abs(np.degrees(np.arctan2(y,x-.043)))
  # Identical central shader only where both surfaces touch. Longer soft falloff on throat.
  strength=1.-ss(((w*dist).sum(1)-.00086)/(span-.00086))
  strength*=ss((105.-theta)/23.)*ss((.980-z)/.011)
  if tag=='head':strength*=ss((.084-x)/.008)
  if tag=='body':
   low=np.interp(y,grid,lift)
   shoulder=ss((x-.042)/.016)*ss((.030-abs(y))/.013)
   # Height is relative to each local y-column's chin, not a world-space stripe.
   shade=.95*ss((z-low+.0125)/.0135)*shoulder*ss((.974-z)/.011)
   strength=1.-(1.-strength)*(1.-shade)
   result['shadow']=dict(source='D02 lower chin envelope in frontal projection',range_BU=[-.0125,.001],peak=.95,coverage=int((shade>.00001).sum()))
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
