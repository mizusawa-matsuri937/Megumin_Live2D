"""Secondary projection check. Classify material differences without editing a render."""
import sys, json, itertools
from pathlib import Path
import numpy as np
from PIL import Image
Q=Path(__file__).resolve().parent; A=Q.parent; BASE=A.parent/'assembly02'
def load(p):return json.loads(p.read_text())
def read(p):
 with Image.open(p) as im:return np.asarray(im.convert('RGB'))
def corners():
 d=load(Q/'reopened.json')
 pts={}
 for obj in d['objects'].values():
  for att,rec in d['new_attributes'].get(obj['mesh'],{}).items():
   p=np.asarray(list(itertools.product(*np.asarray(rec['triangle_local_bounds']).T)))
   m=np.asarray(obj['matrix'])
   pts[att]=(p@m[:3,:3].T)+m[:3,3]
 assert len(pts)==3
 return pts
def projected(shot,bounds):
 M=np.asarray(shot['m']);w,h=shot['w'],shot['h'];k=max(w,h)/shot['scale']
 assert w>0 and h>0
 mask=np.zeros((h,w),bool);boxes={}
 for name,xyz in bounds.items():
  screen=(xyz-M[:3,3])@M[:3,:2]*[k,-k]+[w*.5,h*.5]
  l,t=np.maximum([0,0],np.floor(screen.min(0)).astype(int)-3)
  r,b=np.minimum([w,h],np.ceil(screen.max(0)).astype(int)+4)
  if l<r and t<b:
   mask[t:b,l:r]=True; boxes[name]=[int(i)for i in (l,t,r,b)]
 return mask,boxes
def blocks(delta,inside,n=12):
 # Signed luminance offsets in equal-area squares distinguish sustained
 # dye changes from sampling differences on one-pixel outlines.
 hh,ww=inside.shape;hh=hh//n*n;ww=ww//n*n
 def parts(a):return a[:hh,:ww].reshape(hh//n,n,ww//n,n)
 outside=~parts(inside).any(axis=(1,3))
 d=delta.astype('f4') @ np.array([.2126,.7152,.0722],np.float32)
 signed=np.abs(parts(d).mean(axis=(1,3)))
 vals=signed[outside]
 if not len(vals):return None
 signed[~outside]=-1
 y,x=np.unravel_index(signed.argmax(),signed.shape)
 return dict(squares=int(vals.size),p99=float(np.percentile(vals,99)),max=float(vals.max()),
   peak_xy=[int(x*n),int(y*n)],above3=int((vals>3).sum()))
def compare(shot,mode,bounds):
 key=shot['id'];f=Path('review')/mode/(key+'.png')
 before=read(BASE/f);after=read(A/f)
 assert before.shape==after.shape==(shot['h'],shot['w'],3)
 delta=after.astype(np.int16)-before.astype(np.int16)
 d=np.max(np.abs(delta),axis=2)
 inside,boxes=projected(shot,bounds)
 if mode=='clay':inside[:]=False
 ex=d[~inside];p=np.where(inside,-1,d)
 j,i=map(int,np.unravel_index(p.argmax(),d.shape))
 return dict(inclusive_regions=boxes,exterior_luma_12px=blocks(delta,inside),
    all_pixels=int(d.size),all_changed=int(np.count_nonzero(d)),
    inside=int(inside.sum()),gt12=int((d>12).sum()),peak=int(d.max()),
    exterior_pixels=int(ex.size), exterior_gt4=int((ex>4).sum()),exterior_gt12=int((ex>12).sum()),
    exterior_p99=float(np.percentile(ex,99)) if len(ex) else None,exterior_max=int(p[j,i]),
    exterior_peak_xy=[i,j])
def main():
 b=corners()
 summary={'method':'Maximum absolute RGB channel change A02 versus A03, sRGB levels. Each material support includes all incident triangles, projected with its own object matrix and the real orthographic camera. Its bounding box is padded by three pixels. This conservative box is not a visibility mask. Indirect light and sampling may change a few exterior pixels. White passes are compared over the entire frame.',
   'baseline':'A02','version':'A03'}
 table={}
 rows={(r['id'],r['mode'])for line in (A/'records/render.jsonl').read_text().splitlines() if (r:=json.loads(line))}
 for mode in ('color','clay'):
  result={s['id']:compare(s,mode,b) for s in load(A/'records/shots.json') if (s['id'],mode) in rows}
  if not result:continue
  table[mode]=result
  summary[mode]={k:sum(r[k] for r in result.values()) for k in ['all_pixels','all_changed','gt12','exterior_pixels','exterior_gt4','exterior_gt12']}
  summary[mode].update(views=len(result),peak=max(r['peak'] for r in result.values()),
   exact=sum(not v['all_changed'] for v in result.values()),exterior_max=max(v['exterior_max']for v in result.values()))
  bins=[v['exterior_luma_12px']for v in result.values() if v['exterior_luma_12px']]
  summary[mode].update(exterior_blocks_12px=sum(b['squares']for b in bins),
   max_block_mean_difference=max(b['max']for b in bins),external_blocks_over_3=sum(b['above3']for b in bins))
  print(mode,summary[mode],flush=True)
  print(sorted([(v['exterior_max'],v['exterior_gt12'],k,v['exterior_peak_xy'])for k,v in result.items()],reverse=True)[:6],flush=True)
 out=Q/'delta.json'
 if '--partial' in sys.argv:out=A/'work/partial_delta.json'
 else:assert len(rows)==190
 out.write_text(json.dumps({'summary':summary,'views':table},ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
