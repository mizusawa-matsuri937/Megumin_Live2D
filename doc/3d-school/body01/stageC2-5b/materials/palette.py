"""C2-5b school uniform material constructors for Blender 5.3.
No image files, mesh attributes, camera inputs or UV dependencies.
"""
import hashlib
try:
    import bpy
except ImportError:
    bpy=None

# Label, principal dye in sRGB, linear reflection gain, soft fill, roughness,
# specular IOR level, sheen, diffuse roughness, metalness, local occlusion reach in BU, group.
PALETTE={
 'skirt':      ('粉色宽折',   'F1C7CD', .728,.075,.79,.087,.045,.55,0.,.020,'rose'),
 'skirt_inner':('粉裙里层',   'D89FAC', .721,.115,.84,.065,.035,.58,0.,.014,'rose'),
 'hem':        ('棕色折边',   '73534E', .745,.105,.77,.079,.039,.50,0.,.010,'trim'),
 'coat':       ('炭灰外套',   '504A4E', .740,.121,.83,.050,.060,.57,0.,.018,'coat'),
 'lining':     ('酒红里衬',   '9E4046', .743,.259,.74,.088,.044,.41,0.,.021,'lining'),
 'motif':      ('橙色菱饰',   'E98A44', .754,.102,.77,.079,.054,.54,0.,.015,'trim'),
 'motif_dark': ('菱饰折边',   'BE6A3A', .764,.102,.78,.070,.050,.54,0.,.012,'trim'),
 'skin':       ('腿部肤色',   'FAD5C5', .604,.287,.76,.115,0.,.19,0.,.086,'skin'),
 'stocking':   ('深紫灰长袜', '5C4C5A', .743,.122,.82,.063,.072,.58,0.,.009,'sock'),
 'wrap':       ('白色缠带',   'F7F5F6', .758,.122,.84,.070,.040,.61,0.,.008,'linen'),
 'wrap_edge':  ('灰紫卷边',   'E5E0EC', .748,.124,.85,.068,.042,.61,0.,.006,'linen'),
 'shorts':     ('黑色短裤边', '38333D', .739,.169,.86,.042,.036,.58,0.,.009,'coat'),
 'boot':       ('棕靴靴面',   '775841', .784,.100,.62,.135,.018,.29,0.,.014,'leather'),
 'boot_cuff':  ('靴口翻边',   '866445', .788,.099,.64,.136,.017,.33,0.,.011,'leather'),
 'boot_inner': ('靴筒内侧',   '503929', .740,.155,.79,.070,.018,.45,0.,.007,'leather'),
 'lace':       ('深棕系带',   '412F24', .739,.115,.74,.056,.035,.45,0.,.004,'leather'),
 'sole':       ('鞋底',       '402E22', .804,.138,.77,.055,.010,.49,0.,.008,'sole'),
 'belt':       ('腰带皮面',   '715448', .754,.110,.60,.148,.012,.30,0.,.008,'belt'),
 'belt_edge':  ('腰带断面',   '5A403A', .756,.112,.71,.106,.008,.39,0.,.006,'belt'),
 'belt_hole':  ('带孔内壁',   '38252A', .730,.162,.82,.057,0.,.50,0.,.004,'belt'),
 'buckle':     ('银色带扣',   'C7BEC6', .936,.062,.315,.43,0.,.12,.74,0.,'silver'),
 'buckle_dark':('带扣内侧',   '82758B', .904,.054,.390,.40,0.,.14,.65,0.,'silver')
}
SHADOW={
 'rose':(.60,.45,.55), 'trim':(.79,.61,.67), 'coat':(.65,.47,.55),
 'lining':(.81,.51,.56), 'skin':(.955,.59,.54), 'linen':(.66,.65,.81),
 'sock':(.68,.59,.70), 'leather':(.71,.56,.45), 'sole':(.74,.62,.55),
 'belt':(.69,.55,.51)
}
def linear(hexcode):
    def d(b):
        x=b/255.
        return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    return tuple(d(b) for b in bytes.fromhex(hexcode.lstrip('#')))

def _create(key,settings,digest):
    label,tone,gain,fill,r,sp,sh,dr,metal,ao,group=settings
    dye=(*linear(tone),1.)
    m=bpy.data.materials.new('C25b · '+label+' | '+key)
    m.use_nodes=True
    m.diffuse_color=dye
    m.roughness=r;m.metallic=metal
    m['c25b_kind']=key;m['c25b_srgb']='#'+tone;m['c25b_palette']=digest
    m['c25b_reflectance']=gain;m['c25b_fill']=fill;m['c25b_ao_range']=ao
    t=m.node_tree
    link=t.links.new
    bs=next(n for n in t.nodes if n.type=='BSDF_PRINCIPLED')
    bs.location=(220,260);bs.label=label
    out=next(n for n in t.nodes if n.type=='OUTPUT_MATERIAL')
    out.location=(604,260)
    def node(kind,name,x,y):
        n=t.nodes.new('ShaderNode'+kind);n.name='C25b '+name;n.label=name
        n.location=(x,y);n.width=198
        return n
    ink=node('RGB','Dye',-1290 if ao else -504,332)
    ink.label=label+' · #'+tone;ink.outputs[0].default_value=dye
    color=ink.outputs[0]
    if ao:
        shade=node('MixRGB','Occluded tint',-1024,332)
        shade.blend_type='MULTIPLY';shade.inputs[0].default_value=1.
        shade.inputs[2].default_value=(*SHADOW[group],1.)
        link(color,shade.inputs[1])
        cov=node('AmbientOcclusion','Contact with other layers',-1290,-36)
        cov.samples=24 if group=='skin' else 6
        cov.inputs['Distance'].default_value=ao
        factor=cov.outputs['AO']
        if group=='skin':
            # Smoothly attenuate the warm cast under real fabric.
            f=node('MapRange','Skirt shadow to open skin',-1005,-58)
            f.interpolation_type='SMOOTHSTEP'
            f.inputs['From Min'].default_value=.727
            f.inputs['From Max'].default_value=1.
            link(factor,f.inputs['Value']);factor=f.outputs[0]
        mix=node('MixRGB','Local occlusion',-706,307)
        mix.blend_type='MIX'
        link(factor,mix.inputs[0]);link(shade.outputs[0],mix.inputs[1]);link(color,mix.inputs[2])
        color=mix.outputs[0]
    scale=node('VectorMath','Diffuse balance',-263,318)
    scale.operation='SCALE';scale.inputs['Scale'].default_value=gain
    link(color,scale.inputs[0]);link(scale.outputs[0],bs.inputs['Base Color'])
    link(color,bs.inputs['Emission Color'])
    if sh:link(color,bs.inputs['Sheen Tint'])
    for k,v in [('Emission Strength',fill),('Metallic',metal),('Roughness',r),
        ('Specular IOR Level',sp),('IOR',1.50),('Diffuse Roughness',dr),
        ('Sheen Weight',sh),('Sheen Roughness',.72),('Coat Weight',0.)]:
        bs.inputs[k].default_value=v
    return m

_CACHE={}
def make(key):
    """Return one shared material for this exact definition, even on reload."""
    settings=PALETTE[key]
    fp=hashlib.sha256(repr(('C25b-r2',key,settings,SHADOW.get(settings[-1]))).encode()).hexdigest()[:16]
    m=_CACHE.get((key,fp))
    try:
        if m and m.get('c25b_kind')==key and m.get('c25b_palette')==fp and m.library is None:return m
    except ReferenceError:pass
    m=next((n for n in bpy.data.materials if n.library is None and
            n.get('c25b_kind')==key and n.get('c25b_palette')==fp),None)
    if m is None:m=_create(key,settings,fp)
    _CACHE[(key,fp)]=m
    return m

