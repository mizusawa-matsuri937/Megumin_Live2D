"""Apply a reversible shader handoff at the N01 skin intersection.
Preserve all original normals, UV, packed images and original shader branches.
Only touches material slot 0 on the trial copies. No Blender autoload required.
"""
import hashlib,json,runpy
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
ATTR='R2_JawFalloff'
def install(h,b,strength=1.,tint=(.825,.473,.385),fill=.655):
 from bake import curves
 geo=HERE.parents[1]/'records'
 rows=json.loads((geo/'control.json').read_text())
 data=np.load(HERE/'blend.npz')
 report={}
 digest=runpy.run_path(str(HERE/'digest.py'))['canonical'](geo/'join.npz')
 # The mask attaches to original vertex indices so it follows related jaw variants.
 print('R2 jaw mask',str(data['input'])==digest,flush=True)
 for tag,obj in [('head',h),('body',b)]:
  mesh=obj.data
  assert not mesh.attributes.get(ATTR)
  a=mesh.attributes.new(name=ATTR,type='FLOAT',domain='POINT')
  ids=data[tag+'_ids'];weights=np.zeros(len(mesh.vertices),'f');weights[ids]=data[tag+'_fac']
  a.data.foreach_set('value',weights);mesh.update();del weights
  old=mesh.materials[0];old.use_fake_user=True
  material=old.copy();material.name='R2 · 下颌柔光 / '+tag;mesh.materials[0]=material
  nt=material.node_tree
  out=next(n for n in nt.nodes if n.type=='OUTPUT_MATERIAL' and n.is_active_output)
  base=out.inputs[0].links[0].from_socket
  x,y=out.location;out.location=(x+750,y)
  def node(kind,name,u,v):
   n=nt.nodes.new('ShaderNode'+kind);n.location=x+u,y+v;n.name='R2 · '+name;n.label=n.name
   return n
  link=nt.links.new
  weight=node('Attribute','贴合度',-20,280);weight.attribute_name=ATTR
  amount=node('Math','接续强度',225,280);amount.operation='MULTIPLY'
  link(weight.outputs[2],amount.inputs[0]);amount.inputs[1].default_value=strength
  shader=node('BsdfPrincipled','下颌反射',100,-275)
  shader.inputs['Base Color'].default_value=tuple(c*(1.-fill) for c in tint)+(1.,)
  shader.inputs['Emission Color'].default_value=tuple(tint)+(1.,)
  shader.inputs['Emission Strength'].default_value=fill
  shader.inputs['Roughness'].default_value=.73;shader.inputs['Specular IOR Level'].default_value=.056
  mix=node('MixShader','光照交接',495,0)
  link(amount.outputs[0],mix.inputs[0]);link(base,mix.inputs[1]);link(shader.outputs[0],mix.inputs[2]);link(mix.outputs[0],out.inputs[0])
  path=amount.inputs[1].path_from_id('default_value')
  ins=curves(nt,'R2 · 下颌交界 / '+tag)
  ins(path,((i+1,float(strength) if row.get('key') else 0.)for i,row in enumerate(rows)))
  report[tag]=dict(source=old.name,material=material.name,points=len(ids))
  print('JAW SHADING',tag,report[tag],flush=True)
 return report
