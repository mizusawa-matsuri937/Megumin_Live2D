import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from finish import *
def study():
 args=sys.argv[sys.argv.index('--')+1:]
 s,head,orig,clay=build();gpu(s)
 print('CULL',s.render.use_simplify,[(x.name,getattr(x.cycles,'use_camera_cull',None))for x in s.objects if x.type=='MESH'])
 place(head,orig,'fit');refine(s,False,'patch2.npz')
 shade()
 out=A/'research/fine';out.mkdir(exist_ok=True)
 keys='front half_front half_r45 match_face jaw low under neckline napeR jawL'.split()
 cams={x['id']:(x,camera(s,x['id'],x['m'],x['scale'])) for x in catalog() if x['id'] in keys}
 bpy.context.view_layer.update()
 def pic(t,k,n=15):
  x,c=cams[k];z=1134/x['h'] if k!='front' else .625
  shoot(s,c,round(x['w']*z),round(x['h']*z),n,out/(t+'_'+k+'.png'))
 if 'extra' in args:
  studio(s,'d02');lights=runpy.run_path(str(A/'research/light/trial_rig.py'))['add_lower_panels'](s)
  lights[1].location.z-=.060;bpy.context.view_layer.update()
  for k in ['front','match_face','half_front','jaw','neckline']:pic('extra',k)
 if 'jaw' in args:
  studio(s,'trial')
  print(runpy.run_path(str(A/'research/material/jaw.py'))['apply_jaw'](bpy),flush=True)
  for k in ['half_front','low','under','jaw','neckline','napeR','half_r45']:pic('tint',k)
  s.view_layers[0].material_override=clay
  for k in ['jaw','napeR']:pic('clay',k,12)
study()
