"""Same fixed neutral head, shoulders, lens, exposure and material for two static equilibria."""
import sys,os,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from finish import *
def compare():
 s,head,orig,clay=build();gpu(s);studio(s,'extra');place(head,orig,'fit')
 sys.argv+=['neck=neck/patch3.npz','locks=drape/patch.npz']
 treatment=update_character(s,head)
 keys=['rearL','neckL','jawL','half_front','half_l90','half_l45','locks','locksR','locksL','napeL','low','half_r90','front','rearR','jawR']
 cams={x['id']:(x,camera(s,x['id'],x['m'],x['scale'])) for x in catalog() if x['id'] in keys}
 bpy.context.view_layer.update()
 def pic(folder,k):
  x,c=cams[k];z=(960 if k!='front' else 1440)/x['h'];out=A/'research'/folder
  shoot(s,c,round(x['w']*z),round(x['h']*z),14,out/(k+'.png'))
 for k in keys[:11]:pic('elastic',k)
 for k in keys[11:]:pic('elastic',k)
 # Reset to source coordinates only on the long locks before applying the alternative.
 me=head.data
 old=np.load(W/'head.npz')
 ids=old['ids']
 xyz=np.empty((len(me.vertices),3),'f');me.vertices.foreach_get('co',xyz.ravel())
 orig_patch=np.load(A/'research/drape/patch.npz')['ids']
 xyz[orig_patch]=old['v'][np.searchsorted(ids,orig_patch)]-old['matrix'][:3,3]
 new=np.load(A/'research/locks/patch2.npz')
 xyz[new['ids']]=new['co'];me.vertices.foreach_set('co',xyz.ravel());me.update();bpy.context.view_layer.update()
 for k in ['half_front','half_l90','half_l45','locks','locksL','locksR','rearL','low','front','half_r90']:pic('elastic3d',k)
 from inspect_neck import hide_locks
 hide_locks(s,head)
 for k in ['jawL','rearL']:pic('clear_test',k)
compare()
