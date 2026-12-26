"""Attach the calibrated cameras and give editable materials a common preview response."""
import bpy,math
from mathutils import Vector
from pathlib import Path
D=Path(__file__).resolve().parents[1]
def save(filepath):
    sc=bpy.context.scene
    for t in list(bpy.data.texts):
        if t.name.startswith('READ ME'):bpy.data.texts.remove(t)
    sc.frame_set(1)
    sc.name='School uniform | 1F'
    sc['Design']='Megumin_School_Outfit | head reconstruction | 1F'
    sc['Study']='Sheet 02 | neutral bare head | independent mandible / eyelids / ears'
    sc['Baseline']='1E | dd808f0a5ebc453e54678d63f29a6871f5c1f3ee5058a99ae3f13fe45a5df64c'
    g=bpy.data.node_groups['School • basic cel preview']
    fresh={m for ob in sc.objects if ob.get('piece') in ('face','hair','hat') for m in ob.data.materials}
    for m in list(bpy.data.materials):
        if m.users==0:bpy.data.materials.remove(m);continue
        if m not in fresh or 'base_sRGB' not in m:continue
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
    sc.render.filepath='//renders/school_1f_'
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
        '校服版 · 1F 头部与发型重构\n完整 1F 版有六组部件，hat、shawl、coat 可独立隐藏。请用集合视口与渲染开关同步切换。\n'
        '默认视口使用材质固有色。F12 为基础分色材质，独立检查图使用同一网格的轮廓预览。\n'
        '时间轴 1–7 为相机切换，不含人物动作。1 正，2 角色右，3 背，4 角色左，5 顶，6 全身，7 半身。\n'
        '原标定底图默认关闭。仅静态模型，未绑定，未制作最终表情和物理。\n')
    bpy.context.preferences.filepaths.file_preview_type='NONE'
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(filepath),relative_remap=False,compress=True)
