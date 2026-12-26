"""Measure contours directly on the unmodified approved RGB sources."""
from pathlib import Path
from PIL import Image
import numpy as np
F=Path(__file__).resolve().parents[1];d={}
for k in ['front','inner','back']:
 a=np.asarray(Image.open(F/('input/'+k+'.png'))).astype(float)
 r,g,b=a.transpose(2,0,1);mask=((r-b)>19)&(r>100)
 cols=np.arange(mask.shape[1]);rows=np.arange(mask.shape[0])
 hh=np.column_stack((np.where(mask,cols,9999).min(1),np.where(mask,cols,-1).max(1)))
 vv=np.column_stack((np.where(mask,rows[:,None],9999).min(0),np.where(mask,rows[:,None],-1).max(0)))
 d[k+'_row']=hh;d[k+'_col']=vv;d[k+'_mask']=mask
 print(k,'rows 40,100,200,300,400,500,530,560,600,620,650,690,720,750,770,780,790,794')
 print(hh[[40,100,200,300,400,500,530,560,600,620,650,690,720,750,770,780,790,794]].tolist())
 if k=='inner':print('profile',[(x,vv[x].tolist()) for x in range(70,504,25)])
np.savez_compressed(F/'records/reference.npz',**d)
