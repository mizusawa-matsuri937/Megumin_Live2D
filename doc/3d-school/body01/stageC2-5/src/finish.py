"""Live lighting and fabric finish, with measured colour and roughness at all four interfaces."""
import bpy,numpy as np
def put_join(me,inds,c,d,D,core,bridge):
 data=np.load(D/'records/join.npz')
 # Point data preserves each original UV seam. C01 PBR is completely unchanged.
 values=np.zeros((len(me.vertices),6),'f')
 for label,obj,f in [('core',core,inds[c:d]),('bridge',bridge,inds[d:])]:
  lut=np.zeros(len(obj['verts']),'i')
  lut[obj['faces'].ravel()]=f.ravel()
  assert np.array_equal(lut[obj['faces']],f)
  values[lut]=data[label]
 attr=me.attributes.new('C24_Boundary','FLOAT_COLOR','POINT')
 attr.data.foreach_set('color',np.ascontiguousarray(values[:,[0,1,2,5]]).ravel())
 attr=me.attributes.new('C24_RoughMetal','FLOAT2','POINT')
 attr.data.foreach_set('vector',np.ascontiguousarray(values[:,3:5]).ravel())
 for m in list(me.materials)[2:]:
  t=m.node_tree
  def node(kind,x,y):
   n=t.nodes.new('ShaderNode'+kind);n.location=(x,y);return n
  L=t.links.new
  out=next(x for x in t.nodes if x.type=='OUTPUT_MATERIAL')
  bs=next(x for x in t.nodes if x.type=='BSDF_PRINCIPLED')
  out.location=(890,315)
  al=node('Attribute',-330,-590);al.attribute_name='C24_Boundary'
  spec=node('Attribute',-560,-870);spec.attribute_name='C24_RoughMetal'
  split=node('SeparateXYZ',-325,-870);L(spec.outputs['Vector'],split.inputs[0])
  old=node('BsdfPrincipled',125,-550);old.label='原布料 · 接缝取样'
  L(al.outputs['Color'],old.inputs['Base Color'])
  L(split.outputs[0],old.inputs['Roughness']);L(split.outputs[1],old.inputs['Metallic'])
  mix=node('MixShader',565,235);mix.label='四道接口色彩过渡'
  L(al.outputs['Alpha'],mix.inputs[0]);L(bs.outputs[0],mix.inputs[1]);L(old.outputs[0],mix.inputs[2]);L(mix.outputs[0],out.inputs[0])
def textile(m,k):
 if k.startswith('gold') or m.get('fabric_finish'):return m
 m['fabric_finish']='C25.1'
 t=m.node_tree;L=t.links.new
 def node(kind,x,y):
  q=t.nodes.new('ShaderNode'+kind);q.location=(x,y);return q
 bs=next(n for n in t.nodes if n.type=='BSDF_PRINCIPLED')
 ink=t.nodes['C25 Original Colour'];ink.location=(-1330,530)
 # Short-range occlusion follows the actual geometry. No painted light or view-dependent effect.
 ao=node('AmbientOcclusion',-1350,185);ao.samples=6
 ao.inputs['Distance'].default_value={'shawl':.023,'shirt':.020,'coat':.018,'collar':.012,'ribbon':.010,'braid':.006,'braid_alt':.006}.get(k,.012)
 ao.label='布层实时间隙'
 shade=node('MixRGB',-978,530);shade.blend_type='MULTIPLY';shade.inputs[0].default_value=1.
 shade.inputs[2].default_value=({'shirt':(.60,.45,.55),'collar':(.58,.39,.49),'shawl':(.52,.41,.33),'ribbon':(.49,.31,.47),'tie':(.57,.38,.46),'stripe':(.59,.43,.40)}.get(k,(.65,.47,.55)))+(1.,)
 shade.label='纤维暗部'
 L(ink.outputs[0],shade.inputs[1])
 hue=node('MixRGB',-617,385);hue.label='实体遮挡与布色'
 L(ao.outputs['AO'],hue.inputs[0]);L(shade.outputs[0],hue.inputs[1]);L(ink.outputs[0],hue.inputs[2])
 for inp in [t.nodes['C25 Diffuse Balance'].inputs[0],bs.inputs['Sheen Tint'],bs.inputs['Emission Color']]:L(hue.outputs[0],inp)
 tex=node('TexCoord',-1350,-182)
 fibres=node('TexNoise',-1000,-83);fibres.label='细纱'
 fibres.inputs['Scale'].default_value=1520. if k!='coat' else 1050.
 fibres.inputs['Detail'].default_value=1.6;fibres.inputs['Roughness'].default_value=.45
 L(tex.outputs['Object'],fibres.inputs['Vector'])
 bump=node('Bump',-356,-115);bump.inputs['Strength'].default_value=.095;bump.inputs['Distance'].default_value=.000028
 L(fibres.outputs['Fac'],bump.inputs['Height']);L(bump.outputs[0],bs.inputs['Normal'])
 return m
