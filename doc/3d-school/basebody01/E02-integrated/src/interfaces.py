"""Verify the integrated body's actual head seam, garments and inherited hand shapes at rest."""
import os,sys,gc,tempfile
sys.dont_write_bytecode=True
sys.path.insert(0,os.path.dirname(__file__))
from body import *
sys.path.insert(0,str(B/'E01/src'))
import hair_check as hc
def main():
 s,key,b=open_body()
 assert key==read(P/'qa/reopened.json')['sha256'] and validate_layers(s)==read(P/'records/build.json')['views']
 bpy.context.window.view_layer=s.view_layers[1];bpy.context.view_layer.update()
 graph=bpy.context.evaluated_depsgraph_get()
 head=find(s,'04   D02');m=b.data
 parts={o['E01_part']:o for o in s.objects if o.get('E01_design')=='K'}
 assert set(parts)=={'shirt','shorts'}
 V=field(m.vertices,'co',3,'f');F=field(m.loop_triangles,'vertices',3)
 assert sig(V)==OLD['hashes']['xyz'] and sig(F)==OLD['hashes']['triangles']
 z=float(hc._mesh(head.evaluated_get(graph))[0][:,2].min())
 a,t=hc._compact(V,F[(V[:,2]>z-.04)[F].any(axis=1)])
 tmp=bpy.data.meshes.new('QA · 头颈区域')
 tmp.from_pydata(a.tolist(),[],t.tolist());tmp.update()
 top=bpy.data.objects.new('QA · 头颈接缝实测',tmp);s.collection.objects.link(top)
 bpy.context.view_layer.update()
 try:
  hr=hc.check(head,dict(body=top,**parts),out=P/'qa/hair.json',fitted=B/'E01/research/hair/sports_K.json')
 finally:
  bpy.data.objects.remove(top,do_unlink=True);bpy.data.meshes.remove(tmp)
 assert hr['static_geometry_ok'] and all(hr['fit_surfaces_unchanged'][k]for k in parts)
 print('HEAD',hr['ear']['failed_slices'],hr['skin_seam']['single_loop'],flush=True)
 gc.collect();bpy.context.view_layer.update()
 graph=bpy.context.evaluated_depsgraph_get()
 Mesh=hc._geom().Mesh
 shell=Mesh(V,F)
 pieces=list(parts.values())+[o for o in s.objects if o.get('E01_layer')in ('shoes','socks')]+[find(s,n)for n in ['Glove.L','Glove.R','E01 | Cuff']]
 assert len(pieces)==21
 results={}
 for p in pieces:
  pv,pf,_=hc._mesh(p.evaluated_get(graph))
  results[p.name]=shell.check(Mesh(pv,pf))
  assert not results[p.name]['contacts'],(p.name,results[p.name])
  print('ITEM',p.name,results[p.name]['distance_BU'],flush=True)
 del shell,pv,pf;gc.collect()
 save(P/'qa/contacts.json',dict(model=key,pieces=results,passed=True))
 rod=Mesh(*hc._mesh(find(s,'E01 | Grip'))[:2])
 hand=find(s,'Glove.L');gf=field(hand.data.loop_triangles,'vertices',3)
 gestures=read(E/'qa/gestures.json')['checks'];poses={}
 for tag in ['Basis','half','rod']:
  v=field(b.data.shape_keys.key_blocks[tag].data,'co',3,'f')
  g=field(hand.data.shape_keys.key_blocks[tag].data,'co',3,'f')
  assert sig(v)==OLD['keys'][tag]['full_hash'] and sig(g)==gestures[tag]['G02']
  body=Mesh(v,F);item=Mesh(g,gf)
  out=poses[tag]=dict(glove=body.check(item))
  if tag=='rod':out.update(body_rod=body.check(rod),glove_rod=item.check(rod))
  for check,test in out.items():
   assert test['contacts']==0 and abs(test['distance_BU']-gestures[tag][check]['distance_BU'])<1e-7
  print('GESTURE',tag,[d['distance_BU']for d in out.values()],flush=True)
  del body,item,v,g;gc.collect()
 save(P/'qa/gestures.json',dict(model=key,checks=poses,passed=True,scope='三种既有静态姿态的手套与验证杆净距。'))
if __name__=='__main__':
 with tempfile.TemporaryDirectory(dir=P/'work',prefix='contact-')as tmp:
  tempfile.tempdir=tmp;os.environ.update(TMPDIR=tmp,TEMP=tmp,TMP=tmp,CLANG_MODULE_CACHE_PATH=tmp+'/clang')
  main()
