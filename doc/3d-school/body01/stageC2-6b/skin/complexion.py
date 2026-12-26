"""Uniform skin response for C26B. Build only on the new body copy.
Call add_band(host.data) once before substituting the school outfit material slots.
Build make('hand') while the original H02-S packed image datablocks are available.
"""
import bpy
import numpy as np

BAND='C26b · Leg light'
REV='peach-02'
# sRGB swatches before studio light. The same illuminated and warm tones serve
# every part. Only the skirt's cast and the measured hem-to-cuff gap differ.
LIT='FDE8DE'
SHADE='F2B39F'
PENUMBRA='E6998D'
RIM='FFBAAA'
INK='AA635E'
NAIL='FBCFC8'
_CACHE={}

def _smooth(t):
    t=np.clip(t,0.,1.)
    return t*t*(3.-2.*t)

def _weights(vertices,seams):
    """Estimate contact height from the actual 50% Dye blend contour at each ankle-facing rim."""
    weight=np.zeros(len(vertices),dtype='f')
    reports={}
    for kind,(tri,mix) in seams.items():
        points=vertices[tri]
        q=np.roll(points,-1,axis=1)
        b=np.roll(mix,-1,axis=1)
        sel=(mix<=.5)&(b>.5)
        h=((.5-mix[sel])/(b[sel]-mix[sel]))[:,None]
        path=points[sel]+h*(q[sel]-points[sel])
        if len(path)<200:raise ValueError('Missing clothing transition '+kind)
        cx,cy=(path[:,:2].min(0)+path[:,:2].max(0))/2
        if (cy<0)!=(kind=='wrap'):raise ValueError('Leg orientation mismatch')
        def angle(p):return np.arctan2(p[:,1]-cy,p[:,0]-cx)
        # Cyclic, low-pass fit preserves the sloped edge and smooths triangle stair steps.
        phase=angle(path)
        count=180
        ix=np.floor((phase+np.pi)*count/(2*np.pi)).astype(int)%count
        raw=np.array([np.median(path[ix==k,2]) if np.any(ix==k) else np.nan for k in range(count)])
        where=np.flatnonzero(np.isfinite(raw))
        ring=np.interp(np.arange(count),where,raw[where],period=count)
        for _ in range(14):ring=.25*(np.roll(ring,1)+np.roll(ring,-1))+.5*ring
        z=vertices[:,2]
        subset=np.flatnonzero((vertices[:,1]*cy>0.)&(z>=ring.min()-.005)&(z<=ring.max()+.016))
        a=angle(vertices[subset])
        feet=np.interp((a+np.pi)*count/(2*np.pi)-.5,np.arange(count),ring,period=count)
        height=z[subset]-feet
        forward=np.cos(a)
        lateral=np.sin(a)
        if kind=='wrap':
            front=_smooth((forward+.28)/.99)
            width=(.00955-.00110*lateral)*(.55+.45*front)
            response=front*_smooth((width+.0014-height)/.0028)
        else:
            # One narrow crescent on the character's left, fading out before the centre.
            side=_smooth((lateral-.10)/.70)*_smooth((forward+.05)/.65)
            width=.0038*side
            response=.95*side*_smooth((width+.00086-height)/.00172)
        weight[subset]=np.maximum(weight[subset],response*_smooth((height+.004)/.002))
        reports[kind]=dict(seam_samples=len(path),zmin=float(path[:,2].min()),zmax=float(path[:,2].max()),
                           maximum=float(response.max()),nonzero=int(np.count_nonzero(weight[subset])))
    return weight,reports

def add_band(mesh):
    """Create only one scalar vertex attribute on the unmodified C25C carrier."""
    existing=mesh.attributes.get(BAND)
    if existing:
        assert existing.domain=='POINT' and existing.data_type=='FLOAT'
        return BAND
    def array(seq,prop,dtype,n=1):
        x=np.empty(len(seq)*n,dtype=dtype)
        seq.foreach_get(prop,x)
        return x.reshape(-1,n) if n>1 else x
    mat=array(mesh.polygons,'material_index','i')
    co=array(mesh.vertices,'co','f',3)
    ids={key:np.flatnonzero(mat==next(i for i,m in enumerate(mesh.materials)
              if m and 'skin / '+key in m.name))for key in ('wrap','stocking')}
    assert len(mesh.loops)==3*len(mesh.polygons)
    blend=mesh.attributes['Dye blend']
    assert blend.domain=='CORNER' and blend.data_type=='FLOAT'
    data=array(mesh.loops,'vertex_index','i').reshape(-1,3)
    faces={k:data[ix] for k,ix in ids.items()}
    del data
    data=array(blend.data,'value','f').reshape(-1,3)
    seams={k:(faces[k],data[ix])for k,ix in ids.items()}
    del data
    values,reports=_weights(co,seams)
    attr=mesh.attributes.new(BAND,'FLOAT','POINT')
    attr.data.foreach_set('value',values)
    print('C26b complexion',reports,flush=True)
    return attr.name

def linear(value):
    def channel(x):
        u=x/255.
        return u/12.92 if u<=.04045 else ((u+.055)/1.055)**2.4
    return tuple(channel(q) for q in bytes.fromhex(value))

def _maps():
    # Reuse packed datablocks without opening, editing or duplicating any image.
    out={}
    for suffix in ('basecolor','normal','rm'):
        stem='H02_Right_Hand_'+suffix
        img=bpy.data.images.get(stem)
        if img is None:
            matches=[v for v in bpy.data.images if v.name.startswith(stem+'.')]
            if len(matches)!=1:raise KeyError('H02-S map not found: '+stem)
            img=matches[0]
        out[suffix]=img
    return out

def make(key):
    if key not in ('skin','neck','hand'):raise KeyError(key)
    token=(key,REV)
    try:
        m=_CACHE.get(token)
        if m and m.get('c26b_skin')==REV and m.get('c26b_kind')==key:return m
    except ReferenceError:pass
    m=next((v for v in bpy.data.materials if v.get('c26b_kind')==key and v.get('c26b_skin')==REV and v.library is None),None)
    if m is not None:
        _CACHE[token]=m
        return m
    images=_maps() if key=='hand' else None
    label={'neck':'颈部','skin':'双腿','hand':'双手'}[key]
    m=bpy.data.materials.new('C26b · 肌色 · '+label+' | '+key)
    m.use_nodes=True
    m['c26b_skin']=REV
    m['c26b_kind']=m['c25b_kind']=key
    m.diffuse_color=(*linear(SHADE if key=='skin' else LIT),1.)
    m.roughness=.57
    t=m.node_tree
    t.nodes.clear()
    def node(kind,name,x,y):
        n=t.nodes.new('ShaderNode'+kind)
        n.name='Complexion · '+name
        n.label=name
        n.location=(x,y)
        n.width=174
        return n
    def wire(s,v):
        if hasattr(v,'is_output'):t.links.new(v,s)
        else:s.default_value=v
    def expr(name,x,y,op,*args,vec=False):
        n=node('VectorMath' if vec else 'Math',name,x,y)
        n.operation=op
        for i,a in enumerate(args):wire(n.inputs[i],a)
        if vec and op=='DOT_PRODUCT':return n.outputs['Value']
        return n.outputs[0]
    def smooth(name,x,y,a,lo,hi,c=0.,d=1.):
        n=node('MapRange',name,x,y)
        n.interpolation_type='SMOOTHSTEP'
        n.clamp=True
        for i,v in enumerate((a,lo,hi,c,d)):wire(n.inputs[i],v)
        return n.outputs[0]
    def mix(name,x,y,f,a,b):
        n=node('MixRGB',name,x,y)
        for i,v in enumerate((f,a,b)):
            wire(n.inputs[i],(*linear(v),1.)if isinstance(v,str)else v)
        return n.outputs[0]
    def dot(name,x,y,a,b):return expr(name,x,y,'DOT_PRODUCT',a,b,vec=True)
    g=node('NewGeometry','Surface',-2680,620)
    N=g.outputs['Normal']
    ca=dot('Key direction',-2440,770,N,(.845,-.411,.343))
    cb=dot('Back softbox',-2440,540,N,(-.723,.329,.396))
    lit=expr('Dual light',-2200,765,'MAXIMUM',ca,cb)
    ao=node('AmbientOcclusion','Contact',-2200,502)
    ao.samples=12
    ao.inputs['Distance'].default_value=.004 if key=='hand' else .009
    contact=expr('Soft contact',-1980,413,'MULTIPLY_ADD',ao.outputs['AO'],.63,.37)
    energy=expr('Local visibility',-1970,703,'MULTIPLY',lit,contact)
    mid=smooth('Soft shadow',-1730,425,energy,-.16,.16,.42,1.)
    under=mix('Peach half-tone',-1460,440,mid,PENUMBRA,SHADE)
    if key=='skin':
        band=node('Attribute','Uniform edge light',-1730,980)
        band.attribute_name=BAND
        high=expr('Skirt transmission',-1450,895,'MULTIPLY_ADD',band.outputs['Fac'],.895,.105)
        high=expr('Skirt occlusion',-1220,738,'MULTIPLY',high,
                  smooth('Indirect transition',-1450,125,energy,-.13,.54,.31,1.))
    else:
        # Reduce the steep change on the exposed sides of the hand and neck.
        # Wide and narrow shoulders preserve a recognisable anime terminator.
        low=.27 if key=='neck' else .20
        broad=smooth('Wrap light',-1710,1086,energy,-.03,.93,low,.99)
        step=smooth('Soft key band',-1710,779,energy,.15,.59,low,1.)
        amount=expr('Broad contribution',-1450,884,'MULTIPLY',broad,.69)
        high=expr('Illuminated surface',-1220,757,'MULTIPLY_ADD',step,.31,amount)
    shade=mix('Common skin',-990,690,high,under,LIT)
    nv=dot('Facing',-2210,15,N,g.outputs['Incoming'])
    nv=expr('Incidence',-1980,10,'ABSOLUTE',nv)
    rim=smooth('Warm rim',-970,325,nv,.13,.37,.26,0.)
    edge=smooth('Soft contour',-970,40,nv,.035,.188,.84,0.)
    dye=mix('Edge warmth',-735,657,rim,shade,RIM)
    if key=='neck':
        # The open fit end should read as a soft continuation, not a heavy ring.
        xyz=node('SeparateXYZ','Neck end',-740,123)
        wire(xyz.inputs[0],g.outputs['Position'])
        cap=smooth('Fade at fit end',-475,210,xyz.outputs['Z'],.963,.978,0.,.81)
        end=expr('End attenuation',-214,151,'SUBTRACT',1.,cap)
        edge=expr('Fade end contour',44,98,'MULTIPLY',edge,end)
        dye=mix('Soft fit end',-215,545,cap,dye,LIT)
    rough=.57
    spec=.112
    coat=0.
    normal=None
    if key=='hand':
        def image(name,x,y,k):
            n=node('TexImage',name,x,y)
            n.image=images[k]
            return n.outputs['Color']
        src=image('H02-S · Colour',-1880,-446,'basecolor')
        orm=image('H02-S · RM',-1880,-805,'rm')
        norm=image('H02-S · Normal',-1880,-1165,'normal')
        raw=node('SeparateXYZ','Original roughness',-1600,-815)
        wire(raw.inputs[0],orm)
        # H02-S nails have smaller green minus blue than the adjacent fingers.
        # An independent roughness check suppresses pink skin and contact shadows.
        chroma=dot('Plate chroma',-1595,-475,src,(0.,-.70,1.))
        tone=smooth('Nail tone',-1350,-475,chroma,.006,.016)
        gloss=smooth('Nail response',-1350,-815,raw.outputs['Y'],.620,.664,1.,0.)
        original=expr('Original nail area',-1110,-521,'MULTIPLY',tone,gloss)
        red=dot('Exclude UV fringe',-1595,-1090,src,(1.,0.,0.))
        pigment=smooth('Skin validity',-1350,-1130,red,.775,.845)
        nail=expr('Nail area',-877,-719,'MULTIPLY',original,pigment)
        delta=expr('Preserve fingertip tint',-885,-323,'SUBTRACT',src,linear('F6A282'),vec=True)
        dye=expr('Subtle original colour',-205,483,'MULTIPLY_ADD',delta,(.18,.24,.24),dye,vec=True)
        visible=expr('Preserve silhouette',-465,-230,'SUBTRACT',1.,edge)
        plate=expr('Nail margin',-224,-172,'MULTIPLY',visible,nail)
        dye=mix('Natural nail',20,531,plate,dye,NAIL)
        rough=expr('Satin to gloss',-205,-460,'MULTIPLY_ADD',nail,-.296,.574)
        spec=expr('Keratin glint',-205,-680,'MULTIPLY_ADD',nail,.225,.108)
        coat=expr('Thin overcoat',-205,-893,'MULTIPLY',nail,.24)
        detail=node('NormalMap','Soft source detail',-205,-1120)
        detail.inputs['Strength'].default_value=.095
        wire(detail.inputs['Color'],norm)
        normal=detail.outputs['Normal']
    bs=node('BsdfPrincipled','Silk skin · '+label,742,628)
    bs.width=248
    # A small real diffuse/specular component supports the painted tonal separation.
    reflect=expr('Scattered light',468,647,'MULTIPLY',dye,(.217,)*3,vec=True)
    for k,v in [('Base Color',reflect),('Emission Color',dye),('Emission Strength',.719),
                ('Roughness',rough),('Specular IOR Level',spec),('IOR',1.44),
                ('Coat Weight',coat),('Coat Roughness',.217),('Coat IOR',1.46),
                ('Diffuse Roughness',.21)]:
        wire(bs.inputs[k],v)
    if normal is not None:wire(bs.inputs['Normal'],normal)
    # Put the narrow line after the physical lobes so grazing speculars cannot
    # wash out the warm edge on the fingertips.
    ink=node('Emission','Warm contour',1074,339)
    wire(ink.inputs['Color'],(*linear(INK),1.))
    finish=node('MixShader','Soft silhouette',1337,643)
    wire(finish.inputs[0],edge)
    wire(finish.inputs[1],bs.outputs['BSDF'])
    wire(finish.inputs[2],ink.outputs['Emission'])
    output=node('OutputMaterial','Skin output',1560,641)
    wire(output.inputs['Surface'],finish.outputs[0])
    assert all(e.is_valid for e in t.links)
    _CACHE[token]=m
    return m
