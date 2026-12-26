"""Narrow correction to the toon dye step, ahead of all lighting, ink and contact effects."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
COLLAR='C26B · 粉色翻领 | collar'
SHAWL='C26B · 金黄色披肩 | shawl'
def sstep(a,b,x):
 t=np.clip((x-a)/(b-a),0,1);return t*t*(3-2*t)
def attribute(obj,name,data):
 me=obj.data
 assert me.attributes.get(name) is None
 weight=me.attributes.new(name=name,type='FLOAT',domain='POINT')
 assert weight.name==name
 v=np.ascontiguousarray(data,np.float32).ravel()
 assert v.shape==(len(me.vertices),) and np.isfinite(v).all() and (v!=0).any()
 weight.data.foreach_set('value',v);me.update()
 loc=np.nonzero(v)[0]
 return dict(name=name,mesh=me.name,nonzero=len(loc),min=float(v.min()),max=float(v.max()),sha256=hashlib.sha256(v.tobytes()).hexdigest())
def area_mask(s,key):
 name={'collar':COLLAR,'shawl':SHAWL}[key]
 with np.load(W/(key+'.npz')) as d:
  v=d['v'].astype(float);f=d['f'];n=d['n'].astype(float);ids=d['ids'];mat=d['mat']
  assert d['names'][0]==name
 o=next(o for o in s.objects if o.type=='MESH' and o.material_slots and o.material_slots[0].name==name)
 assert len(ids)==len(o.data.vertices) and np.all(np.arange(len(v))==ids)
 coords=np.empty_like(v,dtype=np.float32);o.data.vertices.foreach_get('co',coords.ravel())
 assert np.allclose(o.matrix_world,np.eye(4),atol=1e-8) and np.array_equal(coords,v)
 x,y,z=v.T;_,ny,nz=n.T
 incident=np.zeros(len(ids),bool);incident[f[mat==0]]=True
 if key=='collar':
  w=sstep(.013,.020,y)*sstep(.927,.932,z)*sstep(.35,.60,ny)
  att='A03 · Collar return'
 else:
  w=sstep(.100,.119,y)*sstep(.8375,.843,z)*(1-sstep(.853,.858,z))*sstep(.64,.81,ny)*sstep(.15,.35,nz)*(1-sstep(.015,.042,np.abs(x-.033)))
  att='A03 · Shawl return'
 w*=incident
 r=attribute(o,att,w)
 r['bounds']=[wfn(v[w>0],axis=0).tolist() for wfn in [np.min,np.max]]
 return r
def new(t,kind,label,x,y):
 node=t.nodes.new('ShaderNode'+kind)
 node.label=label;node.name='A03 · '+label;node.location=(x,y);return node
def math_node(t,op,label,x,y):
 q=new(t,'Math',label,x,y);q.operation=op;return q
def dye(name,att,direction,power):
 t=bpy.data.materials[name].node_tree
 L=t.links.new;existing=t.nodes['Main plane']
 dye=next(n for n in t.nodes if n.name.startswith('Dye • '))
 assert dye.inputs[0].links[0].from_node==existing
 base=existing.outputs[0]
 x=existing.location.x;y=min(n.location.y for n in t.nodes)-380
 attr=new(t,'Attribute','Cloth boundary',x-420,y-380);attr.attribute_name=att
 side=new(t,'VectorMath','Side response',x-680,y);side.operation='DOT_PRODUCT'
 side.inputs[1].default_value=direction;L(t.nodes['Surface'].outputs['Normal'],side.inputs[0])
 band=new(t,'MapRange','Side dye',x-430,y);band.interpolation_type='SMOOTHSTEP';band.clamp=True
 for i in range(1,5):band.inputs[i].default_value=existing.inputs[i].default_value
 L(side.outputs['Value'],band.inputs[0])
 delta=math_node(t,'SUBTRACT','Missing side dye',x-180,y);delta.use_clamp=True
 L(band.outputs[0],delta.inputs[0]);L(base,delta.inputs[1])
 scale=math_node(t,'MULTIPLY','Correction amount',x-100,y-340)
 L(attr.outputs['Fac'],scale.inputs[0]);scale.inputs[1].default_value=power
 fixed=math_node(t,'MULTIPLY_ADD','Cloth dye return',x+130,y)
 L(delta.outputs[0],fixed.inputs[0]);L(scale.outputs[0],fixed.inputs[1]);L(base,fixed.inputs[2])
 L(fixed.outputs[0],dye.inputs[0])
 return scale
def repair(s,collar,shawl):
 reports=[area_mask(s,n)for n in ('collar','shawl')]
 controls=[dye(COLLAR,reports[0]['name'],(0,.22,.50),collar),dye(SHAWL,reports[1]['name'],(0,.170,.53),shawl)]
 bpy.context.view_layer.update()
 return reports,controls

MOTIF='C26B · coat / motif'
def motif(s):
 p=A/'research/lower/motif.npz'
 assert sha(p)==json.loads(p.with_suffix('.json').read_text())['sha256']
 obj=next(x for x in s.objects if x.type=='MESH' and '红魔校服与腿靴' in x.name)
 assert obj.material_slots[35].name==MOTIF
 z=np.load(p)
 ids=z['ids'];assert len(ids)==69 and len(z['fi'])==229
 delta=np.zeros(len(obj.data.vertices),np.float32);delta[ids]=z['delta']
 r=attribute(obj,'A03 · Motif boundary',delta)
 r['patch_sha256']=sha(p)
 t=bpy.data.materials[MOTIF].node_tree
 src=t.nodes['Attribute'];assert src.attribute_name=='Dye blend'
 ramp=t.nodes['Map Range'];assert ramp.inputs[0].links[0].from_node==src
 x,y=src.location
 bias=new(t,'Attribute','Motif correction',x-200,y-310);bias.attribute_name=r['name']
 add=math_node(t,'ADD','Fabric boundary',x+50,y-270)
 t.links.new(src.outputs['Fac'],add.inputs[0]);t.links.new(bias.outputs['Fac'],add.inputs[1])
 t.links.new(add.outputs[0],ramp.inputs[0])
 bpy.context.view_layer.update()
 return r
