"""C2-2 / Image evidence only. Geometry is not inferred by mirroring or altering pixels."""
from measure import *
def runs(m,y):
 return ranges(m[y],4)
def oriented(file,offset=0):
 s=scan(file,offset); m=maskof(imgload(file),offset)
 l,t,r,b=s['bounds']; L=s['length']
 # Determine if this is a dorsal or palmar image by file's directional label.
 # Use a coordinate flip for measuring homologous points only.
 if file.parent.name=='back':m=m[:,::-1]
 start=int(t+L*.55);end=int(t+L*.90)
 splits=[(q,row) for q in range(start,end) if len((row:=runs(m,q)))==5 and min(j-i for i,j in row)>8]
 if not splits:return {'file':s['file'],'warning':'occlusion or threshold problem'}
 q,row=splits[len(splits)//2]
 # Track each disconnected silhouette branch from a row where five digits are visible.
 tips=[]
 for pair in row:
  i,j=pair
  for y in range(q+1,b+2):
   if y>=len(m):break
   rr=ranges(m[y],2)
   cand=[(min(bb,j)-max(aa,i),aa,bb) for aa,bb in rr]
   if not cand or max(cand)[0]<0:break
   _,i,j=max(cand)
  tips.append([(i+j)/2,y-1])
 finger=[{'x':round((x-l if file.parent.name=='front' else x-(m.shape[1]-1-r))/L,5),'y':round((y-t)/L,5),'native_y':y} for x,y in tips]
 narrow=min([(rr[0][1]-rr[0][0]+1,q) for q in range(round(t+.22*L),round(t+.47*L)) if len((rr:=runs(m,q)))==1])
 wrist_y=int(np.median([q for q in range(round(t+.22*L),round(t+.47*L)) if len((rr:=runs(m,q)))==1 and rr[0][1]-rr[0][0]+1<=narrow[0]+2]))
 # First stable thumb separation and five separated lobes at a common transverse station.
 two=[(y,v) for y in range(start,q) if len((v:=runs(m,y)))==2 and v[0][1]-v[0][0]>.14*L and v[1][1]-v[1][0]>.02*L]
 palm=int(np.median([k[1][0][1]-k[1][0][0]+1 for k in two])) if two else None
 station=int(round(.75*splits[0][0]+.25*b))
 rg=runs(m,station)
 gap=[a[0]-b[1]-1 for a,b in zip(rg[1:],rg[:-1])]
 return dict(file=s['file'],pixels=s['pixels'],length=L,origin_y=t,narrowest_wrist=narrow[0],forearm_pct=round(100*(wrist_y-t)/L,2),wrist_pct=round(100*narrow[0]/L,2),palm_px=palm,ratio_palm_wrist=round(palm/narrow[0],3) if palm else None,thumb_web_y=two[0][0] if two else None,tip_little_ring_mid_index_thumb=finger,window_five=[splits[0][0],splits[-1][0]],gap_y=station,gap_px=gap)
if __name__=='__main__':
 for f in sorted(D.glob('H*/*/*.png')):
  if f.parent.name in ('front','back'):
   r=oriented(f)
   print(str(f.relative_to(D)),r.get('wrist_pct'),r.get('forearm_pct'),r.get('ratio_palm_wrist'),[q['native_y'] for q in r.get('tip_little_ring_mid_index_thumb',[])],r.get('gap_px'))

