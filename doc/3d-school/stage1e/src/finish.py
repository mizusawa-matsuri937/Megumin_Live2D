"""Attach the calibrated cameras and give editable materials a common preview response."""
import bpy,math
from mathutils import Vector
from pathlib import Path
D=Path(__file__).resolve().parents[1]
def shade_tree():
    g=bpy.data.node_groups.new("School • basic cel preview","ShaderNodeTree")
    def param(n,t,d):
        s=g.interface.new_socket(name=n,in_out='INPUT',socket_type=t)
        s.default_value=d
    param('Base','NodeSocketColor',(1.,.8,.7,1))
    param('Form','NodeSocketFloat',1)
    param('Edge','NodeSocketFloat',1)
    g.interface.new_socket(name='Surface',in_out='OUTPUT',socket_type='NodeSocketShader')
    def node(t,x,y):
        n=g.nodes.new(t);n.location=x,y;return n
    def put(v,port):
        if hasattr(v,'node'):g.links.new(v,port)
        else:port.default_value=v
    def mathnode(op,l,r,x,y):
        n=node('ShaderNodeMath',x,y);n.operation=op
        put(l,n.inputs[0]);put(r,n.inputs[1]);return n.outputs[0]
    def dot(l,r,x,y):
        n=node('ShaderNodeVectorMath',x,y);n.operation='DOT_PRODUCT'
        put(l,n.inputs[0]);put(r,n.inputs[1]);return n.outputs['Value']
    def curve(v,knots,x,y):
        n=node('ShaderNodeValToRGB',x,y)
        put(v,n.inputs[0]);r=n.color_ramp
        r.elements.remove(r.elements[1])
        for i,(pos,c) in enumerate(knots):
            el=r.elements.new(pos) if i else r.elements[0]
            el.position=pos;el.color=(c,c,c,1)
        return n.outputs['Color']
    inp=node('NodeGroupInput',-740,480).outputs;out=node('NodeGroupOutput',1130,250)
    geom=node('ShaderNodeNewGeometry',-1080,80)
    normal=geom.outputs['Normal']
    lit=dot(normal,(-.39,-.74,.56),-840,140)
    grazing=dot(normal,geom.outputs['Incoming'],-840,-160)
    q=curve(lit,[(0,.352),(.105,.324),(.175,.148),(.42,.087),(.89,0)],-610,156)
    ed=curve(grazing,[(0,.48),(.09,.34),(.18,.02),(.34,.0)],-610,-202)
    q=mathnode('MULTIPLY',q,inp['Form'],-270,168)
    ed=mathnode('MULTIPLY',ed,inp['Edge'],-270,-58)
    ao=node('ShaderNodeAmbientOcclusion',-575,-510);ao.samples=4
    ao.inputs['Distance'].default_value=.025
    pocket=mathnode('SUBTRACT',1.,ao.outputs['AO'],-295,-325)
    pocket=mathnode('MULTIPLY',pocket,.34,-90,-325)
    pocket=mathnode('MULTIPLY',pocket,inp['Form'],100,-325)
    combined=mathnode('ADD',q,ed,-40,170)
    combined=mathnode('ADD',combined,pocket,149,-51)
    fac=mathnode('SUBTRACT',1.,combined,166,170)
    scale=node('ShaderNodeVectorMath',400,310);scale.operation='SCALE'
    put(inp['Base'],scale.inputs[0]);put(fac,scale.inputs['Scale'])
    emit=node('ShaderNodeEmission',700,310);put(scale.outputs[0],emit.inputs[0])
    put(emit.outputs[0],out.inputs[0])
    return g
def save(filepath):
    sc=bpy.context.scene
    baseline=D.parent/'stage0/rig/School_S0.blend'
    with bpy.data.libraries.load(str(baseline),link=False) as (src,dst):
        dst.scenes=list(src.scenes)
    base=dst.scenes[0]
    for g in list(sc.collection.children):
        sc.collection.children.unlink(g);base.collection.children.link(g)
    bpy.context.window.scene=base
    bpy.data.scenes.remove(sc)
    sc=base;sc.name='Megumin   •   School   /   STATIC'
    for t in list(bpy.data.texts):
        if t.name.startswith('READ ME'):bpy.data.texts.remove(t)
    sc.frame_set(1)
    sc.camera=bpy.data.objects['01_FRONT']
    for m in sc.timeline_markers:
        m.camera.data.show_background_images=False
    for n in bpy.data.collections:
        if 'Candidate landmarks' in n.name:n.hide_viewport=True
    sc.name='School uniform | 1E'
    sc['Design']='Megumin_School_Outfit | Head refinement | stage 1E'
    sc['Study']=bpy.data.objects['Face.Head'].get('1E geometry','head')
    sc['Baseline']='1D | 58d304a5b9256853d6dfa219df6ccad97731f9f184cb4ae8cef2bbff6caeed88'
    sc['Camera views']='1 front | 2 right | 3 rear | 4 left | 5 top | 6 full | 7 upper. Camera reference overlays are disabled.'
    sc['Scope']='Editable static model. No motion, rigging, physics or VRM export.'
    g=shade_tree()
    for m in list(bpy.data.materials):
        if m.users==0:bpy.data.materials.remove(m);continue
        if 'base_sRGB' not in m:continue
        if m.node_tree is None:m.use_nodes=True
        tree=m.node_tree
        tree.nodes.clear()
        s=tree.nodes.new('ShaderNodeGroup');s.node_tree=g
        s.width=245;s.location=(-320,60)
        s.inputs['Base'].default_value=m.diffuse_color
        s.inputs['Form'].default_value=m['shade_strength']
        s.inputs['Edge'].default_value=m['line_strength']
        o=tree.nodes.new('ShaderNodeOutputMaterial');o.location=(40,60)
        tree.links.new(s.outputs[0],o.inputs['Surface'])
    sc.render.engine='CYCLES';sc.cycles.device='CPU'
    sc.cycles.samples=8;sc.cycles.use_denoising=False
    sc.render.use_freestyle=True
    z=sc.view_layers[0].freestyle_settings.linesets[0]
    # Keep the small specular inserts free of dark borders. Freestyle
    # would otherwise surround the nose highlight with a black teardrop.
    z.select_by_face_marks=True
    z.face_mark_negation='EXCLUSIVE'
    z.face_mark_condition='ONE'
    for ob in sc.objects:
        if ob.name.startswith(('Face.NoseGleam','Face.Catch.','Face.Spark.','Face.Bounce.','Face.CheekSpark.')):
            attr=ob.data.attributes.new('freestyle_face','BOOLEAN','FACE')
            attr.data.foreach_set('value',[True]*len(attr.data))
    z.select_crease=False;z.select_border=True;z.select_silhouette=True;z.select_external_contour=True
    z.select_material_boundary=False;z.linestyle.color=(.032,.014,.02);z.linestyle.thickness=1.35;z.linestyle.alpha=.79
    sc.cycles.max_bounces=1;sc.render.film_transparent=True
    sc.render.filepath='//renders/school_'
    pieces={o.get('piece') for o in sc.objects if o.type=='MESH'}
    distance,center=(.61,1.355) if pieces=={'face'} else (1.11,1.335) if 'body' not in pieces else (2.62,.82)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                v=area.spaces.active
                v.overlay.show_overlays=False;v.show_gizmo=False
                v.shading.type='SOLID';v.shading.color_type='MATERIAL';v.shading.light='FLAT'
                v.shading.show_cavity=True;v.shading.cavity_type='SCREEN'
                v.shading.curvature_ridge_factor=.36;v.shading.curvature_valley_factor=.72
                v.shading.show_object_outline=False
                v.camera=sc.camera
                r=v.region_3d
                r.view_distance=distance;r.view_perspective='ORTHO'
                r.view_location=(0,0,center);r.view_rotation=(.70710678,.70710678,0,0)
    for o in sc.objects:o.select_set(False)
    for col in bpy.data.collections:
        if col.name in ['hat','shawl','coat']:col['removable']=True
    bpy.data.texts.new('READ ME | 校服静态模型').write(
        '校服版 · 1E 多角度头部修订\n完整 1E 版有六组部件，hat、shawl、coat 可独立隐藏。请用集合视口与渲染开关同步切换。\n'
        '默认视口使用材质固有色。F12 为基础分色材质，独立检查图使用同一网格的轮廓预览。\n'
        '时间轴 1–7 为相机切换，不含人物动作。1 正，2 角色右，3 背，4 角色左，5 顶，6 全身，7 半身。\n'
        '原标定底图默认关闭。仅静态模型，未绑定，未制作最终表情和物理。\n')
    bpy.context.preferences.filepaths.file_preview_type='NONE'
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(filepath),relative_remap=False,compress=True)
