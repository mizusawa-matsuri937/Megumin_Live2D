"""Measure only common sections. No image modification and no per-view fitting."""
from measure import *
from PIL import Image
from collections import deque
import hashlib
A=E.parents[1]/'assembly03'
def contour(path):
 with Image.open(path) as f:
  assert f.size==(1440,2560)
  a=np.asarray(f.crop((420,42,1020,491)).convert('RGB'),np.int16)
 mask=np.max(abs(a-a[:,:1]),axis=2)>16
 # Only the background connected to the exterior counts. Exclude enclosed
 # near-white pixels (sclera / catchlights) from the silhouette.
 from PIL import ImageDraw
 mask0=Image.fromarray(np.where(mask,255,0).astype('uint8')).copy()
 ImageDraw.floodfill(mask0,(0,0),128)
 mask=np.asarray(mask0)!=128
 m=mask[1:-1,1:-1];r=m & ~(mask[:-2,1:-1]&mask[2:,1:-1]&mask[1:-1,:-2]&mask[1:-1,2:])
 y,x=np.where(r)
 return np.c_[x+421,y+43].astype(float)
def dist(a,b):
 x=[]
 for pp,qq in ((a,b),(b,a)):
  p=pp[pp[:,1]<480]
  # exact local search in a strip. Expand on the rare distant match.
  for i in range(0,480,16):
   pt=p[(p[:,1]>=i)&(p[:,1]<i+16)]
   if not len(pt):continue
   q=qq[(qq[:,1]>=i-18)&(qq[:,1]<i+34)]
   if not len(q):q=qq
   def nn(q):return np.sqrt(np.square(pt[:,None,:]-q[None,:,:]).sum(axis=2).min(axis=1))
   d=nn(q)
   if d.max()>17:d=nn(qq)
   x.extend(d.tolist())
 return dict(n=len(x),max_px=max(x),p95_px=float(np.percentile(x,95)),over4=int((np.array(x)>4).sum()))
def slices():
 out={}
 for k in 'KS':
  t=np.load(E/f'work/support_{k}.npz')
  results={}
  for name in ('body','shirt','shorts'):
   v,f=t[name+'_v'],t[name+'_f']
   if name=='body':
    assert hashlib.sha256(v.tobytes()).hexdigest()==json.load(open(E/f'qa/hair_{k}.json'))['layers'][name][0]['xyz_world_sha256']
   for z in [.9095,.90,.89,.88,.865,.85,.83,.805,.78,.75,.735,.70,.68,.65,.619,.61,.58,.55,.54,.53,.52,.51,.5,.49,.4,.38,.369,.36,.32,.30,.28,.25,.20,.15,.12,.09,.06]:
    p=sec(v,f,z)
    if not len(p):continue
    def b(q):return dict(min=q.min(0).tolist(),max=q.max(0).tolist(),center=((q.min(0)+q.max(0))*.5).tolist(),span=np.ptp(q,axis=0).tolist())
    vals=dict(all=b(p))
    if z>=.59 and z<=.78:
     q=p[abs(p[:,1])<.11]
     if len(q):vals['central']=b(q)
     q=p[p[:,1]>.11]
     if len(q):vals['arm.L']=b(q)
    if z<.57:
     for side,sign in [('L',1),('R',-1)]:
      q=p[(p[:,1]*sign>0)&(abs(p[:,1])<.115)]
      if len(q):vals[side]=b(q)
    results.setdefault(str(z),{})[name]=vals
  out[k]=results
 s=json.loads((E/'records/slices.json').read_text());k=out['K'];r={}
 for z in [.49,.50,.51,.52,.53,.54,.55]:
  a=s['skin'+str(z)]
  for i,side in enumerate(('L','R')):
   v=k[str(z)]['body'][side]
   delta=(np.array([v['min'],v['max']])-a[i][:2])*2560/1.227
   r[side+str(z)]=delta.round(4).tolist()
 out['same_skin_at_A03_pixel_scale']=dict(explanation='Rows .490 to .550 BU where material 7 is present. Signed XY deviations of minimum/maximum coordinates, px, 2560/1.227. These geometric bounds can be hidden by clothes.',differences=r,p95_abs=float(np.percentile(abs(np.array(list(r.values()))),95)),max_abs=float(np.max(abs(np.array(list(r.values()))))))
 (E/'records/proportions.json').write_text(json.dumps(out,indent=1,ensure_ascii=False)+'\n')
 print('skin',out['same_skin_at_A03_pixel_scale']['p95_abs'],out['same_skin_at_A03_pixel_scale']['max_abs'])
 for z in [.9095,.90,.89,.85,.75,.735,.70,.64,.50,.38,.30]:
  if str(z) not in k:continue
  print(z,[(m, [round(x,6)for x in info['L' if z<.57 else 'central' if z<.8 else 'all']['span']]) for m,info in k[str(z)].items()])
def main():
 shots=json.loads((E/'records/shots.json').read_text())
 out=dict(upper_crop=[420,42,1020,491],rows_used='43 to 479 at 1440x2560',threshold_srgb=16,method='Two-sided nearest exterior-connected boundary in the real A03 and E01 image coordinates, no registration. Exclude dynamic side locks below the ear, use same horizontal camera.',samples={})
 for k,d in shots.items():
  if 'angle' not in d:continue
  e=E/('review/color/'+k+'.png')
  if not e.exists():continue
  out['samples'][k]=dist(contour(e),contour(A/('review/color/'+k+'.png')))
 vals=list(out['samples'].values())
 out.update(views=len(vals),worst_P95=max(x['p95_px']for x in vals),worst_max=max(x['max_px']for x in vals),samples_gt4=sum(x['over4'] for x in vals))
 (E/'qa/identity_full.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
 print('head',out['views'],out['worst_P95'],out['worst_max'],out['samples_gt4'])
if __name__=='__main__':slices();main()
