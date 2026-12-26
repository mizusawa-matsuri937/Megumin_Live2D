"""Contact sheets for checking completeness. Reads the renderer's PNGs without changing them."""
import json,sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
Q=Path(__file__).resolve().parent;A=Q.parent
shots=json.loads((A/'records/shots.json').read_text())
modes=sys.argv[1:] or ['color','clay']
for mode in modes:
 for group in ['full','half','head','detail','compare']:
  batch=[s for s in shots if s['group']==group];n=len(batch)
  cols={'full':7,'half':5,'head':5,'detail':5,'compare':4}[group]
  dy=445 if group=='full' else 318;dx=260 if group=='full' else 288
  ready=sum((A/('review/'+mode+'/'+s['id']+'.png')).is_file() for s in batch)
  if not ready:continue
  sheet=Image.new('RGB',(dx*cols,dy*((n+cols-1)//cols)),(244,246,249));draw=ImageDraw.Draw(sheet)
  for j,s in enumerate(batch):
   p=A/('review/'+mode+'/'+s['id']+'.png'); x,y=j%cols*dx,j//cols*dy
   if not p.is_file():continue
   with Image.open(p) as im:
    im.thumbnail((dx-4,dy-27),Image.Resampling.LANCZOS)
    sheet.paste(im, (x+(dx-im.width)//2,y))
   draw.text((x+8,y+dy-24),'%02d  %s'%(s['frame'],s['id']),font=ImageFont.truetype('/System/Library/Fonts/Monaco.ttf',14),fill='#10304c')
  sheet.save(Q/(mode+'-'+group+'.jpg'),quality=92,subsampling=0)
  print(mode,group,ready,n)
