"""E01 neutral short-sleeved practice kit. All garment boundaries are removable."""
import sys, os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from meshlib import *
from form import ease
def shader(name,rgb,edge=.18,em=.53):
 m=bpy.data.materials.new(name);m.use_nodes=True;t=m.node_tree
 d=t.nodes.get('Principled BSDF');d.inputs['Roughness'].default_value=.73
 d.inputs['Specular IOR Level'].default_value=.08
 c=np.array(rgb)/255.;c=np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)
 m.diffuse_color=(*c,1.)
 def node(tp,x,y):
  n=t.nodes.new('ShaderNode'+tp);n.location=(x,y);return n
 geo=node('NewGeometry',-1190,260);dot=node('VectorMath',-980,260);dot.operation='DOT_PRODUCT';dot.inputs[1].default_value=(.50,-.26,.83);t.links.new(geo.outputs['Normal'],dot.inputs[0])
 ramp=node('ValToRGB',-720,260);r=ramp.color_ramp;r.interpolation='EASE'
 r.elements[0].position=.03;r.elements[0].color=(*(c*np.array([.81,.745,.80])),1.)
 r.elements[1].position=.245;r.elements[1].color=(*c,1.)
 ao=node('AmbientOcclusion',-670,-10);ao.samples=4;ao.inputs['Distance'].default_value=.013
 mix=node('MixRGB',-380,260);mix.blend_type='MULTIPLY';mix.inputs[0].default_value=.34;t.links.new(ramp.outputs[0],mix.inputs[1]);t.links.new(ao.outputs[0],mix.inputs[2])
 fw=node('LayerWeight',-500,-265);fw.inputs[0].default_value=.32
 line=node('ValToRGB',-290,-190);line.color_ramp.elements[0].position=.47;line.color_ramp.elements[1].position=.92;line.color_ramp.elements[0].color=(1,1,1,1);line.color_ramp.elements[1].color=(1-edge,1-edge,1-edge,1)
 t.links.new(fw.outputs['Facing'],line.inputs[0]);cm=node('MixRGB',-20,300);cm.blend_type='MULTIPLY';cm.inputs[0].default_value=1;t.links.new(mix.outputs[0],cm.inputs[1]);t.links.new(line.outputs[0],cm.inputs[2])
 if 'Warm white' in name:
  # Raglan band follows a diagonal from the neck to the underarm.
  split=node('SeparateXYZ',-1160,-320);t.links.new(geo.outputs['Position'],split.inputs[0])
  absY=node('Math',-920,-400);absY.operation='ABSOLUTE';t.links.new(split.outputs[1],absY.inputs[0])
  slope=node('Math',-700,-470);slope.operation='MULTIPLY_ADD';zfloor=node('Math',-941,-620);zfloor.operation='MAXIMUM';zfloor.inputs[1].default_value=.819;t.links.new(split.outputs[2],zfloor.inputs[0]);t.links.new(zfloor.outputs[0],slope.inputs[0]);slope.inputs[1].default_value=.51;t.links.new(absY.outputs[0],slope.inputs[2])
  fac=node('MapRange',-530,-465);fac.inputs[1].default_value=.504;fac.inputs[2].default_value=.50435;t.links.new(slope.outputs[0],fac.inputs[0])
  red=node('MixRGB',-30,32);red.blend_type='MULTIPLY';red.inputs[2].default_value=(.62,.087,.144,1.);t.links.new(fac.outputs[0],red.inputs[0]);t.links.new(cm.outputs[0],red.inputs[1]);cm=red
 d.location=(230,300);t.nodes.get('Material Output').location=(600,300)
 t.links.new(cm.outputs[0],d.inputs['Base Color']);t.links.new(cm.outputs[0],d.inputs['Emission Color']);d.inputs['Emission Strength'].default_value=em
 return m
def palette():
 return [shader('E01 | Porcelain · 基础肤色',(243,204,186),.19,.53),shader('E01 | Warm white · 练习衫',(195,188,183),.35,.17),shader('E01 | Mulberry · 插肩袖',(143,54,69),.34,.35),shader('E01 | Carmine · 滚边',(177,68,77),.31,.35),shader('E01 | Raisin · 训练裤',(66,53,71),.25,.38),shader('E01 | Vanilla · 织带',(222,177,117),.35,.22),shader("E01 | Warm lower · 练习衫",(195,188,183),.35,.17)]
def kit(body,points,faces,regs,tags,col,P,label):
 body.data.materials.append(P[0])
 def piece(is_top):
  nf=[];mids=[];index=[]
  for i,(face,tag,r) in enumerate(zip(faces,tags,regs)):
   typ=tag[:1]
   if typ not in ('A','L','T'):continue
   z=int(tag[1:])
   slot=None
   if is_top:
    if typ=="T" and 696<=z<=921:slot=2 if z==921 else (1 if z>=804 else 6)
    if typ=='A' and z>=789:slot=1 if z>=805 else (2 if z!=797 else 5)
   else:
    if typ=='T' and z<=727:slot=4
    if typ=='L' and z>=520:slot=4 if z not in (530,) else 2
   if slot:
    nf.append(list(body.data.polygons[i].vertices));mids.append(slot);index.append(i)
  keys,ix=np.unique(np.array(nf).ravel(),return_inverse=True);fs=ix.reshape(-1,4).tolist()
  n=np.empty(len(points)*3,'f');body.data.vertices.foreach_get('normal',n);n=n.reshape(-1,3)
  vv=[]
  for i in keys:
   x,y,z=points[i]*1000;u=abs(y);sg=1 if y>0 else -1;fn=n[i]
   if is_top:
    flare=ease((785-z)/70);w=3.05+6.45*flare
    if u>85 and z<841:w=3.4+1.25*ease((822-z)/22)
    if z>916:w=2.24
    pit=ease((u-54)/15)*ease((102-u)/20)*ease((850-z)/18)*ease((z-792)/31)
    w*=1-.66*pit
    dr=fn*w
    sleeve=ease((u-75)/31)*ease((z-764)/33)*ease((sg*fn[1]+.02)/.74)
    dr[1]+=sg*sleeve*(2.4+4.9*ease((z-817)/55))
    dr[0]+=sleeve*1.9*fn[0]
    if z<785 and u<90:
     dr[2]*=.15
     # relaxed hem
     dr[0]+=(.82*math.sin(y*.18+x*.013)+.56*math.cos(y*.3))*flare
     dr[2]+=(.87*math.sin(y*.11)+1.27*math.cos(x*.08))*flare
   else:
    w=3.35+1.85*ease((684-z)/76)
    if z<600:w*=.32+.68*ease((u-1)/22)
    dr=fn*w;dr[2]*=.65
    dr[0]+=3.1*math.exp(-((z-596)/15)**2)*max(0,fn[0])**2
    loose=ease((604-z)/84)*ease((u-13)/38)
    dr[1]+=sg*loose*(3.9+1.1*math.sin(x*.15));dr[0]+=loose*2.1*fn[0]
    if z<566:
     dr[2]+=1.35*math.sin(y*.064)+2.23*ease((u-70)/20)
     dr[0]+=.57*math.sin(y*.204)
   vv.append([x,y,z]+dr)
  o=create('E01.'+label+(' | Practice · 短袖' if is_top else ' | Track · 短裤'),np.array(vv)*.001,fs,col,2,False)
  for m in P:o.data.materials.append(m)
  o.data.polygons.foreach_set('material_index',np.array(mids,'i'))
  o.data.attributes.new('Cage Face','INT','FACE').data.foreach_set('value',np.array(index,'i'))
  q=o.modifiers.new('E01 · 内外衣层','SOLIDIFY');q.thickness=.0012;q.offset=.35;q.use_even_offset=False
  return o
 return piece(True),piece(False)
import math
def body_parts(col,mode,P):
 b,v,f,r,t=cage(col,mode)
 shirt,shorts=kit(b,v,f,r,t,col,P,mode)
 return b,shirt,shorts
if __name__=='__main__':
 bpy.ops.wm.read_factory_settings(use_empty=True)
 from geometry_qa import inspect_body
 P=palette()
 for mode in ('K','S'):
  b,shirt,pants=body_parts(bpy.context.scene.collection,mode,P)
  bpy.context.view_layer.update()
  print(hair_check.export_surfaces({'body':b,'shirt':shirt,'shorts':pants},out=E/('work/support_'+mode+'.npz')))
  for key,ob in zip(['body','shirt','shorts'],[b,shirt,pants]):
   if key=='body':
    print(inspect_body(ob,E/('qa/mesh/'+mode+'.json')),flush=True)
