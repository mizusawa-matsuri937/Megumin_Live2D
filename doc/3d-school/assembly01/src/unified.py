"""Reproduce raw first fit under the selected lights and test the final neck."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from finish import *
s,head,orig,clay=build();gpu(s);studio(s,'extra');place(head,orig,'initial')
cams={x['id']:(x,camera(s,x['id'],x['m'],x['scale'])) for x in catalog() if x['id'] in ['front','half_front','half_r90','low','jaw','under','match_face','tie']}
bpy.context.view_layer.update()
out=A/'research/unified';out.mkdir(exist_ok=True)
def pic(t,k,n=16):
 x,c=cams[k];z=.625 if k=='front' else 1200/x['h']
 shoot(s,c,round(x['w']*z),round(x['h']*z),n,out/(t+'_'+k+'.png'))
for k in ['front','half_front','half_r90']:pic('initial',k)
place(head,orig,'fit');refine(s);shade()
print(runpy.run_path(str(A/'research/material/jaw.py'))['apply_jaw'](bpy),flush=True)
for k in ['low','jaw','half_front','under','tie','match_face']:pic('adjusted',k)
