"""Cycles surface library for the school uniform.
Palette values are display-referred sRGB swatches; the network mixes in linear space.
The diffuse lobes, coat, keratin gloss, local occlusion and sheen remain active in 3-D.
"""
import bpy
from complexion import linear
# label   lit / folding plane / high plane / line      family
P={
 'skirt':('粉色校服','F5C8CE','BA899F','FFDFDB','814963','rose'),
 'skirt_inner':('内褶','D6A1AE','9A657D','E6AFBE','724053','rose'),
 'collar':('粉色翻领','F6CAD0','BA899E','FFE2DF','79455B','collar'),
 'collar_inner':('翻领内侧','DDA8B9','9A637A','F3C3C4','79465A','collar'),
 'shawl':('金黄色披肩','EFC17A','B1814F','FFDC94','784327','goldcloth'),
 'shawl_fold':('披肩里折','DFA660','986944','FFCE7D','6E432B','goldcloth'),
 'tie':('暖红领带','B33B37','762437','DF6555','551D2D','tie'),
 'stripe':('鲑橙斜纹','F09C74','BE5746','FFD699','79342B','tie'),
 'braid':('莓红编绳','C43E62','811C48','F56B85','591532','cord'),
 'braid_alt':('编绳次股','B93560','721437','E75979','52112D','cord'),
 'ribbon':('莓红垂带','BF3F63','7F2144','EB6280','5C132D','satin'),
 'glove':('蓝紫手套','5A506E','393048','82799A','251C35','suede'),
 'hem':('裙摆包边','7A5650','503438','A16D5A','381D2D','trim'),
 'coat':('炭紫呢绒','504A4F','392F3D','685F70','221929','coat'),
 'lining':('酒红里衬','973E43','6F2D34','BA5251','421827','lining'),
 'motif':('外套菱饰','F28A44','B65032','FFB267','633224','trim'),
 'motif_dark':('菱饰折边','C96738','863728','E08043','492224','trim'),
 'stocking':('深紫长袜','594B58','392F42','736477','24182B','knit'),
 'wrap':('白绷带','FAF5F6','BFB9D0','FFFCFC','504357','wrap'),
 'wrap_edge':('绷带反折','E2DBEA','A19BB3','EDE9FD','56465B','wrap'),
 'shorts':('下摆暗边','403845','2D2137','544958','251A25','coat'),
 'boot':('长靴植鞣皮','765640','583927','B5875E','351C19','boot'),
 'boot_cuff':('靴口翻边','886546','5A3B2D','B68B61','351D1F','cuff'),
 'boot_inner':('靴内皮','533525','301923','77513D','241217','trim'),
 'lace':('靴带','422F26','2B1B19','74513C','231017','lace'),
 'sole':('鞋底','422F23','2D1A19','6D4533','21151A','sole'),
 'belt':('腰带皮革','775749','523335','AB8266','321722','belt'),
 'belt_edge':('腰带折边','604139','3D2228','845645','261419','trim'),
 'belt_hole':('带孔','40262C','2B171E','684A3E','190911','trim'),
 'gold':('黄铜圆扣','F3C771','BE7633','FFF0BD','774025','gold'),
 'gold_rim':('胸扣边框','C18B44','7C4329','FFDB77','592B1B','brass'),
 'buckle':('冷银扣','B6AABF','7F7186','F5F0F9','504555','silver'),
 'buckle_dark':('银扣折面','877D94','51465F','C2B5CB','3C2C41','silverdark')}
# lo,hi of main light transition / second light threshold / tint amount /
# roughness / IOR level / sheen / clear coat / short range occlusion
F={
 'rose':(.01,.21,.79,.21,.650,.094,.085,0,.012),
 'collar':(.02,.25,.71,.22,.585,.11,.09,0,.006),
 'coat':(.071,.291,.63,.205,.735,.042,.108,0,.017),
 'lining':(.16,.40,.755,.15,.545,.073,.048,0,.013),
 'goldcloth':(.145,.385,.72,.268,.555,.122,.115,0,.010),
 'cord':(.07,.28,.72,.28,.465,.104,.07,0,.004),
 'tie':(.03,.25,.64,.19,.425,.105,.09,.022,.006),
 'satin':(.02,.26,.64,.21,.416,.11,.09,.024,.006),
 'trim':(.01,.22,.70,.16,.588,.075,.05,0,.006),
 'knit':(-.045,.12,.616,.125,.699,.068,.11,0,.01),
 'wrap':(-.16,.105,.63,.21,.722,.06,.045,0,.005),
 'suede':(-.01,.25,.69,.21,.603,.094,.105,0,.003),
 'boot':(-.176,.255,.745,.22,.48,.101,.015,.014,.007),
 'cuff':(.066,.38,.72,.20,.50,.124,.024,.026,.007),
 'lace':(.045,.275,.632,.37,.493,.09,.015,.0,.002),
 'sole':(.04,.25,.7,.12,.56,.056,.0,.014,.004),
 'belt':(.00,.24,.685,.25,.40,.125,.03,.065,.005),
 'gold':(.32,.47,.84,.64,.213,.242,0,.085,.004),
 'brass':(.29,.45,.84,.35,.258,.246,0,.081,.003),
 'silver':(.157,.448,.78,.56,.253,.26,0,.085,.003),
 'silverdark':(.14,.42,.8,.4,.289,.24,0,.043,.003)}
def rgba(x):return (*linear(x),1.)
def create(k):
 label,base,shade,glow,ink,kind=P[k]
 lo,hi,peak,shine,rgh,spec,sheen,coat,reach=F[kind]
 m=bpy.data.materials.new('C26B · '+label+' | '+k)
 m.use_nodes=True;m['c26b_kind']=k;m['dye_srgb']=base;m['family']=kind;m.diffuse_color=rgba(base)
 m.roughness=rgh
 t=m.node_tree;t.nodes.clear();L=t.links.new
 def node(typ,x,y,name):
  n=t.nodes.new('ShaderNode'+typ);n.name=name;n.label=name;n.location=(x,y);n.width=185;return n
 def setp(sock,p):
  if hasattr(p,'is_output'):L(p,sock)
  elif isinstance(p,str):sock.default_value=rgba(p)
  else:sock.default_value=p
 def math(name,x,y,op,*args,vec=False):
  n=node('VectorMath' if vec else 'Math',x,y,name);n.operation=op
  for i,p in enumerate(args):setp(n.inputs[i],p)
  return n.outputs['Value'] if vec and op in ('DOT_PRODUCT','LENGTH') else n.outputs[0]
 def dot(name,x,y,v,w):return math(name,x,y,'DOT_PRODUCT',v,w,vec=True)
 def attr(name,x,y):
  n=node('Attribute',x,y,name);n.attribute_name=name;return n.outputs['Fac']
 def ramp(name,x,y,v,a,b,c=0.,d=1.):
  n=node('MapRange',x,y,name);n.interpolation_type='SMOOTHSTEP';n.clamp=True
  for i,p in enumerate((v,a,b,c,d)):setp(n.inputs[i],p)
  return n.outputs[0]
 def mix(name,x,y,w,a,b):
  n=node('MixRGB',x,y,name)
  for i,p in enumerate((w,a,b)):setp(n.inputs[i],p)
  return n.outputs[0]
 def mul(n,x,y,a,b):return math(n,x,y,'MULTIPLY',a,b)
 geom=node('NewGeometry',-3250,310,'Surface')
 N=geom.outputs['Normal'];V=geom.outputs['Incoming']
 NV=math('Incidence',-2690,-395,'ABSOLUTE',dot('Facing',-2930,-402,N,V))
 host=kind in ('rose','coat','lining','knit','wrap','boot','cuff','sole','lace') or k in ('hem','motif','boot_inner')
 metal=kind in ('gold','brass','silver','silverdark')
 if host:
  q=attr('C26B · Form',-2810,785)
  if k=='boot':q=attr('C26B · Boot roll',-2810,1030)
  relief=attr('C26B · Folds',-2810,556)
  if k in ('coat','hem','skirt','skirt_inner'):
   # The shawl facing and modesty panel are separate meshes, with natural smooth normals.
   valid=attr('C26B · Carrier',-2820,1330)
   qp=dot('Support plane',-2810,1540,N,(.54,-.255,.83))
   q=math('Inner support',-2510,1340,'ADD',q,mul('Inner panel',-2550,1560,qp,math('Separate lining',-2780,1800,'SUBTRACT',1.,valid)))
 else:
  key=dot('Key plane',-2980,849,N,(.54,-.255,.83))
  back=dot('Back plane',-2980,582,N,(-.54,-.255,.83))
  q=math('Studio volume',-2710,827,'MAXIMUM',key,back)
  relief=0.
 lit=ramp('Main plane',-2210,715,q,lo,hi)
 high=ramp('Half light',-2200,400,q,peak,peak+(.084 if metal else .147),0,shine)
 # A second plane at grazing angles keeps the colour of lit wool visible in the shadow.
 pigment=mix('Dye • '+label,-1920,782,lit,shade,base)
 pigment=mix('Fold light',-1650,793,high,pigment,glow)
 if host:
  val=mul('Fold strength',-1620,450,relief,.495 if kind in ('boot','cuff','wrap','lace') else .28)
  pigment=mix('Inner fold',-1375,789,val,pigment,ink)
 if k in ('boot_cuff','belt','boot','buckle'):
  # A small warm, low-intensity cylindrical light on turned leather, cooler in the nickel.
  grazing=ramp('Leather oblique',-1815,-135,NV,.28,.65,1.,0.)
  shimmer=mul('Narrow rim',-1610,-234,grazing,ramp('Inner edge',-1833,-424,NV,.12,.43,0.,.20 if k!='buckle' else .10))
  pigment=mix('Rim light',-1475,1596,shimmer,pigment,glow)
 if kind in ('tie','satin','collar','goldcloth'):
  border=attr('C26B · Binding',-1850,-1023)
  satin=attr('C26B · Selvedge',-1850,-1350)
  w={'goldcloth':.51,'tie':.71,'satin':.83,'collar':.68}[kind]
  silk={'goldcloth':.31,'tie':.174,'satin':.22,'collar':.33}[kind]
  fine=mul('Rolled edge',-1470,-1140,border,w)
  sheen_rim=mul('Thread return',-1470,-1450,satin,silk)
  glint=mix('Fold highlight',-1210,1384,sheen_rim,pigment,glow)
  pigment=mix('Ink on turned edge',-973,1423,fine,glint,ink)
 if k=='glove':
  band=attr('ClothTone',-1800,1167)
  flute=ramp('Piping',-1550,1206,band,.465,.595,0.,.32)
  shadow=ramp('Seam',-1550,1450,band,.255,.456,.44,0.)
  pigment=mix('Glove rim',-1335,1170,flute,pigment,glow)
  pigment=mix('Glove stitch',-1117,1203,shadow,pigment,ink)
 if k=='boot':
  gl=attr('C26B · Boot glint',-1450,1200)
  pigment=mix('Toe reflection',-1100,990,mul('Waxed finish',-1175,1240,gl,.72),pigment,'B78C6B')
 if k=='wrap':
  a=attr('C26B · Layers',-1510,1370);b=attr('C26B · Linen',-1510,1140)
  pigment=mix('Blue reflected shade',-1214,1100,mul('Fold softness',-1250,1420,b,.60),pigment,'AAA2BE')
  pigment=mix('Wound edge',-953,1150,a,pigment,'504257')
 if metal:
  refl=dot('Fitted reflector',-2640,1220,N,(.887,-.30,.352))
  if kind in ('silver','silverdark'):
   refl=dot('Window reflector',-2600,1500,N,(.951,-.175,.249))
  gl=ramp('Glint',-2160,1240,refl,.948,.981,0,.71 if kind=='gold' else .56)
  pigment=mix('Specular shape',-1150,830,gl,pigment,glow)
 if kind=='lining':
  pos=node('SeparateXYZ',-1785,1230,'Inside sleeve');L(geom.outputs['Position'],pos.inputs[0])
  factor=ramp('Hem light',-1510,1210,pos.outputs['Z'],.25,.612,.47,0)
  pigment=mix('Burgundy bounce',-1070,930,factor,pigment,'A84547')
 ao=node('AmbientOcclusion',-1290,-33,'Contact');ao.samples=6;ao.inputs['Distance'].default_value=reach
 soft=ramp('Contact tint',-998,102,ao.outputs['AO'],.34,.975,.51 if kind not in ('wrap','lining') else .27,0.)
 pigment=mix('Layer overlap',-740,740,soft,pigment,shade)
 # A slim material-coloured rim, with no change of vertex position or camera-specific map.
 width={'goldcloth':.218,'collar':.23,'satin':.215,'coat':.24,'cord':.29,'gold':.29,'brass':.24,'lace':.265,'silver':.244,'tie':.238,'knit':.201,'boot':.208,'suede':.216,'wrap':.188}.get(kind,.201)
 edge=ramp('Contour',-962,-338,NV,.048,width,.96,0.)
 pigment=mix('Coloured outline',-488,735,edge,pigment,ink)
 bs=node('BsdfPrincipled',124,748,'Surface • '+label);bs.width=262
 gain=.298 if not metal else .56
 fill=.608 if not metal else .438
 if kind=='lining':gain=.225;fill=.707
 if kind=='wrap':gain=.163;fill=.808
 if kind=='rose':gain=.224;fill=.71
 bounce=math('Indirect balance',-230,728,'MULTIPLY',pigment,(gain,)*3,vec=True)
 for key,v in [('Base Color',bounce),('Emission Color',pigment),('Emission Strength',fill),('Roughness',rgh),('IOR',1.46),('Specular IOR Level',spec),('Diffuse Roughness',.28),('Sheen Weight',sheen),('Sheen Roughness',.53),('Sheen Tint',pigment),('Coat Weight',coat),('Coat Roughness',max(.16,rgh*.74)),('Coat IOR',1.435),('Metallic',.475 if metal else 0.)]:setp(bs.inputs[key],v)
 m.metallic=.475 if metal else 0.
 if not metal:
  # Isotropic microfinish. No low-frequency wood-like noise in the colour channel.
  tx=node('TexCoord',-1400,-718,'Bind space')
  noise=node('TexNoise',-1120,-688,'Fine grain')
  noise.inputs['Scale'].default_value=780. if k=='glove' else (2390. if kind in ('boot','belt','cuff') else 3300.)
  noise.inputs['Detail'].default_value=1.2;noise.inputs['Roughness'].default_value=.44
  L(tx.outputs['Object'],noise.inputs['Vector'])
  soft=ramp('Fibre roughness',-810,-680,noise.outputs['Fac'],.16,.84,rgh-.037,rgh+.041);L(soft,bs.inputs['Roughness'])
  bump=node('Bump',-459,-583,'Grain relief')
  bump.inputs['Distance'].default_value=.000012;bump.inputs['Strength'].default_value=.111
  L(noise.outputs['Fac'],bump.inputs['Height']);L(bump.outputs[0],bs.inputs['Normal'])
 line=node('Emission',402,300,'Ink')
 line.inputs['Color'].default_value=rgba(ink)
 edge_final=node('MixShader',707,748,'Rim finish')
 # A silhouette tint over the physical lobes prevents grazing highlights from washing out the contour.
 L(mul('Outer pen',392,103,edge,.81 if kind!='wrap' else .69),edge_final.inputs[0])
 L(bs.outputs[0],edge_final.inputs[1]);L(line.outputs[0],edge_final.inputs[2])
 out=node('OutputMaterial',958,732,'Output');L(edge_final.outputs[0],out.inputs[0])
 assert all(e.is_valid for e in t.links),k
 return m

