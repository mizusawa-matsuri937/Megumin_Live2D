import os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from studio import *
import shoes
s,head,hands,gloves,P,bodies,fit,socket=init()
cc=coll(s,'90 · Camera');shoe=coll(s,'07 · 低帮试鞋')
shoes.build(shoe)
gpu(s);s.render.use_persistent_data=True
for key in ['front','l45','l90','back','half_front','boots']:
 x=SHOTS[key];cam=camera(cc,key,x)
 shot(s,cam,x['w']//2,x['h']//2,10,E/('work/balance/'+key+'.png'))
