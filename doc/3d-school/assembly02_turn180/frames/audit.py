import subprocess,sys,numpy as np
from pathlib import Path
from PIL import Image
for mode in sys.argv[1:]:
 base='Megumin_A02_'+mode.title()+'_180'
 with Image.open(base+'.gif') as im:
  t=0; errs=[]
  for j in range(240):
   im.seek(j);t+=im.info['duration'];errs.append(abs(t-1000*(j+1)/30))
   if j==43: im.convert('RGB').save('frames/'+mode+'_gif.png')
 print('gif',t,'max time error ms',max(errs))
 for ext in ['mp4','gif']:
  p=subprocess.run(['ffmpeg','-loglevel','error','-i',base+'.'+ext,'-vf','scale=180:320','-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-'],stdout=subprocess.PIPE,check=True)
  x=np.frombuffer(p.stdout,dtype=np.uint8).reshape(240,320,180,3).astype(np.int16)
  d=abs(x-np.roll(x,1,axis=0)).mean(axis=(1,2,3))
  print(ext,'first,second,last,peak,turns',d[[0,1,239,np.argmax(d),60,180]].round(3))
  assert np.max(abs(x[0]-x[120]).mean())<2 and d[0]<1.1*d.max() and abs(d[0]-d[-1])<.6
