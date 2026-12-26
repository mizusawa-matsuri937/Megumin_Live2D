"""Cycles from the reopened Blender file. No saves, paint-over or model edits on disk."""
import sys,os,time,bpy,gc
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from reopen import *
def gpu(s):
 prefs=bpy.context.preferences.addons['cycles'].preferences;dev=prefs.get_devices_for_type('METAL')
 assert any(d.type=='METAL'for d in dev),'METAL unavailable'
 prefs.compute_device_type='METAL'
 for d in dev:d.use=d.type=='METAL'
 s.cycles.device='GPU';print('METAL',[x.name for x in dev if x.use],flush=True)
def diagnostic(ob,kind):
 # Diagnostic palette is applied directly to the original faces. No shell or geometry mask.
 def col(rgb):
  f=np.array(rgb)/255
  return (*np.where(f>.04045,((f+.055)/1.055)**2.4,f/12.92),1)
 m=ob.data
 fieldval=lambda name:field(m.attributes['E02 '+name].data,'value')
 kit=fieldval('Kit')
 choices=[((163,182,187),(121,150,158)),((46,122,124),(92,164,155)),((53,65,95),(81,100,128)),((205,140,56),None),((28,97,93),None),((45,55,103),None)]
 idx=kit.copy()
 if kind=='guard':
  mask=fieldval('Cover');guard=fieldval('Guard')
  idx[guard!=0]=3;idx[mask!=0]=4;idx[(mask&2)!=0]=5
 m.materials.clear()
 for i,(rgb,alt) in enumerate(choices):
  mat=bpy.data.materials.new('Inspect '+str(i)+' '+kind);mat.use_nodes=True
  t=mat.node_tree;N=t.nodes;L=t.links;p=N.get('Principled BSDF')
  p.inputs['Roughness'].default_value=.79;p.inputs['Specular IOR Level'].default_value=.08;p.inputs['Emission Strength'].default_value=.18
  for k in ('Base Color','Emission Color'):p.inputs[k].default_value=col(rgb)
  if kind=='atlas' and alt:
   tex=N.new('ShaderNodeUVMap');tex.uv_map='E02 Atlas'
   check=N.new('ShaderNodeTexChecker');check.inputs['Color1'].default_value=col(rgb);check.inputs['Color2'].default_value=col(alt)
   check.inputs['Scale'].default_value=72
   L.new(tex.outputs[0],check.inputs[0])
   for k in ('Base Color','Emission Color'):L.new(check.outputs[0],p.inputs[k])
  m.materials.append(mat)
 m.polygons.foreach_set('material_index',idx.astype('i'));m.update()
def state(s,kind):
 body=find(s,'E02 | K')
 spec=kind in ('atlas','guard')
 for ob in s.objects:
  if ob.get('E01_layer')in ('shoes','socks'):ob.hide_render=kind!='main'
  if ob.get('E01_design')=='K':ob.hide_render=spec
 find(s,'Glove.L').hide_render=kind not in ('glove','cuff','ghalf','grod')
 find(s,'Glove.R').hide_render=kind!='gloveR'
 find(s,'E01 | Grip').hide_render=kind!='grod'
 find(s,'E01 | Cuff').hide_render=kind!='cuff'
 for o in [body,find(s,'Glove.L')]:
  k=o.data.shape_keys.key_blocks;k['half'].value=float(kind=='ghalf');k['rod'].value=float(kind=='grod')
 if spec:
  diagnostic(body,kind)
  visible=[o for o in s.objects if o.type=='MESH' and not o.hide_render and any(not c.hide_render for c in o.users_collection)]
  assert sorted([o.name for o in visible])==sorted([body.name,find(s,'04   D02').name])
 assert not body.modifiers[0].show_render
 bpy.context.view_layer.update()
def main():
 args=sys.argv[sys.argv.index('--')+1:] if '--'in sys.argv else []
 s=openmodel();gpu(s)
 data=readj('records/shots.json');d=readj('records/model.json')['sha256']
 for m in list(s.timeline_markers):s.timeline_markers.remove(m)
 cams={o['E02']:o for o in s.objects if o.type=='CAMERA'}
 s.render.image_settings.color_depth='8';s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB'
 ledger=E/'records/render.jsonl';done={};layer=s.view_layers[0]
 if ledger.exists():
  for r in map(json.loads,ledger.read_text().splitlines()):
   if r['model_sha256']==d:done[r['path']]=r
 priority='front l45 l90 back r90 half_front neckL neckR wrist wristR handL handR palmL palmR ankle arch'.split()
 order=[*priority,*(k for k in data if k not in priority)]
 select=[k for k in args if k in data];modes=['color','clay'];last=''
 for mode in modes:
  if any(x in args for x in modes) and mode not in args:continue
  for st in ['main','flat','glove','gloveR','cuff','ghalf','grod','atlas','guard']:
   tech=st in ('atlas','guard')
   if tech and mode=='clay':continue
   if ('tech'in args and not tech) or ('regular'in args and tech):continue
   for k in order:
    a=data[k]
    if st!=a['state'] or (select and k not in select):continue
    path='review/'+mode+'/'+k+'.png';p=E/path
    if path in done and p.exists() and sha(p)==done[path]['sha256'] and 'redo'not in args:continue
    if last!=mode+st:
     if last.startswith('coloratlas') or last.startswith('colorguard'):assert tech,'Run the technical plates in their own process'
     s.render.use_persistent_data=not tech
     layer.material_override=bpy.data.materials['C26  |  中性白模'] if mode=='clay' else None
     state(s,st);last=mode+st
    cam=cams[k];t=time.monotonic();s.camera=cam
    deep=k in ('half','rod','cuffL','glove','gloveR') or 'deep'in args
    n=(24 if mode=='color' else 16)
    if a['w']==a['h']:n+=8
    if deep:n=64 if mode=='clay' else 48
    if 'deep' in args:n=192
    s.cycles.samples=n;s.cycles.max_bounces=6 if deep else 3;s.cycles.diffuse_bounces=4 if deep else 1
    s.cycles.adaptive_min_samples=20 if deep else 8;s.cycles.adaptive_threshold=.007 if deep else .014
    if 'deep' in args:
     s.cycles.max_bounces=14;s.cycles.diffuse_bounces=10;s.cycles.adaptive_min_samples=64;s.cycles.adaptive_threshold=.003
    s.render.resolution_x=a['w'];s.render.resolution_y=a['h'];s.render.resolution_percentage=100
    s.render.filepath=str(p);print('SHOT',mode,k,flush=True)
    bpy.ops.render.render(write_still=True,scene=s.name)
    assert s.camera==cam and np.max(abs(np.asarray(cam.matrix_world)-a['m']))<1.e-6 and p.stat().st_size>10000
    row=dict(model_sha256=d,sha256=sha(p),path=path,id=k,mode=mode,w=a['w'],h=a['h'],samples=n,adaptive_min=s.cycles.adaptive_min_samples,adaptive_threshold=s.cycles.adaptive_threshold,max_bounces=s.cycles.max_bounces,engine=s.render.engine,device=s.cycles.device,camera=cam.name,state=st,diffuse_bounces=s.cycles.diffuse_bounces,seconds=round(time.monotonic()-t,2))
    with ledger.open('a')as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    print('DONE',mode,k,row['seconds'],flush=True)
 s.render.use_persistent_data=False
if __name__=='__main__':main()
