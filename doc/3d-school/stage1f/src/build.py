"""Blender 5.3 assembly / deterministic orthographic inspection."""
import bpy,sys,os,math,argparse,time,json,importlib,subprocess,tempfile,struct,zlib
import numpy as np
from pathlib import Path
from mathutils import Vector
S=Path(__file__).resolve().parent
D=S.parent
sys.path.insert(0,str(S))
sys.dont_write_bytecode=True
import common as cm
def options():
    p=argparse.ArgumentParser()
    p.add_argument('--parts',default='face,hair,hat,outfit')
    p.add_argument('--out',default='work/full')
    p.add_argument('--angles',default='0')
    p.add_argument('--elevation',type=float,default=0)
    p.add_argument('--height',type=int,default=840)
    p.add_argument('--width',type=int,default=0)
    p.add_argument('--aa',type=int,default=2)
    p.add_argument('--focus',default='full')
    p.add_argument('--frame',default='')
    p.add_argument('--options',default='{}')
    p.add_argument('--mode',default='toon',choices=['toon','clay','flat'])
    p.add_argument('--exclude',default='')
    p.add_argument('--hide',default='')
    p.add_argument('--blend',default='')
    p.add_argument('--save-tri',action='store_true')
    p.add_argument('--source',default='')
    return p.parse_args(sys.argv[sys.argv.index('--')+1:])
a=options()
groups={'face':'01_Body_Base','body':'06_Hands_Legs_Footwear','boots':'06_Hands_Legs_Footwear','hair':'02_Hair',
        'hat':'03_Headgear_Detachable','uniform':'04_Inner_Uniform','coat':'05_Outer_Coat_Detachable','shawl':'05_Outer_Coat_Detachable'}
F={'head':(0,1305,712,.99),'face':(0,1367,365,1),'upper':(0,1170,1040,.93),'full':(0,820,1800,.75),
   'lower':(0,502,1070,.93),'hands':(-282,794,392,1),'feet':(0,198,469,1.2),'bust':(0,1250,830,1),'body':(0,740,1540,.8)}
out=D/a.out
out.parent.mkdir(exist_ok=True,parents=True)
def col(n,parent):
    if n in parent.children:return parent.children[n]
    g=bpy.data.collections.new(n);parent.children.link(g);return g
def assemble():
    assert '--factory-startup' in sys.argv and not bpy.data.filepath
    for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
    sc=bpy.context.scene
    for g in list(bpy.data.collections):bpy.data.collections.remove(g)
    sc.unit_settings.system='METRIC'
    sc.view_settings.view_transform='Standard'
    sc.render.film_transparent=True
    parts=a.parts.split(',')
    if 'outfit' in parts:
        # Read the approved pieces directly. No regeneration or adjustment of the body.
        base=D.parent/'stage1e/Megumin_School_Outfit_1E.blend'
        bpy.ops.wm.open_mainfile(filepath=str(base))
        sc=bpy.context.scene
        sc.frame_set(1)
        for ob in list(sc.objects):
            if ob.get('piece') in {'face','hair','hat'}:
                geo=ob.data
                bpy.data.objects.remove(ob,do_unlink=True)
                if not geo.users:bpy.data.meshes.remove(geo)
        for m in list(bpy.data.materials):
            if m.users==0:bpy.data.materials.remove(m)
    for part in parts:
        if not part or part=='outfit':continue
        group=col(part,col(groups[part],sc.collection))
        cm.set_group(group)
        before=set(bpy.data.objects)
        mod=importlib.import_module(part)
        mod.build(**json.loads(a.options).get(part,{}))
        added=set(bpy.data.objects)-before
        for o in added:
            o['piece']=part
            if group not in o.users_collection:
                for g in list(o.users_collection):g.objects.unlink(o)
                group.objects.link(o)
        print('Component',part,len(added))
    bpy.context.view_layer.update()
def serialize(f):
    import re
    dg=bpy.context.evaluated_depsgraph_get()
    stats={}
    with f.open('wb') as stream:
        for ob in sorted(bpy.context.scene.objects,key=lambda x:x.name):
            if ob.type not in ('MESH','CURVE','SURFACE','FONT') or ob.hide_render or ob.hide_get():continue
            if a.exclude and re.search(a.exclude,ob.name):continue
            if ob.get('piece','') in a.hide.split(','):continue
            o=ob.evaluated_get(dg)
            m=o.to_mesh();m.calc_loop_triangles()
            nv=len(m.vertices);nt=len(m.loop_triangles)
            if not nt:o.to_mesh_clear();continue
            xyz=np.empty(nv*3,dtype='f');m.vertices.foreach_get('co',xyz)
            matx=np.array(o.matrix_world,dtype='f')
            xyz=(xyz.reshape((-1,3))@matx[:3,:3].T+matx[:3,3])*1000
            normals=np.empty(len(m.loops)*3,dtype='f')
            m.corner_normals.foreach_get('vector',normals)
            normals=normals.reshape((-1,3))@np.linalg.inv(matx[:3,:3])
            slots=[]
            for mat in m.materials:
                if not mat:slots.append([255,0,255,1,1]);continue
                col=mat.get('base_sRGB',None)
                if col is None:col=[max(0,v)**(1/2.2) for v in mat.diffuse_color[:3]]
                slots.append([*(v*255 for v in col),mat.get('shade_strength',1),mat.get('line_strength',1)])
            if not slots:slots=[[200,200,200,1,1]]
            vi=np.empty(nt*3,'i');li=np.empty(nt*3,'i');mi=np.empty(nt,'i')
            m.loop_triangles.foreach_get('vertices',vi)
            m.loop_triangles.foreach_get('loops',li)
            m.loop_triangles.foreach_get('material_index',mi)
            arr=np.empty((nt,23),'f')
            arr[:,:9]=xyz[vi].reshape((-1,9))
            arr[:,9:18]=normals[li].reshape((-1,9))
            arr[:,18:]=np.array(slots,dtype='f')[mi.clip(0,len(slots)-1)]
            assert np.isfinite(arr).all(),ob.name
            arr.tofile(stream)
            stats[ob.name]=dict(part=ob.get('piece',''),tri=nt,vertices=nv,min=xyz.min(0).tolist(),max=xyz.max(0).tolist())
            o.to_mesh_clear()
    print('Triangles',sum(o['tri'] for o in stats.values()))
    out.with_suffix('.json').write_text(json.dumps(stats,ensure_ascii=False,indent=1))
def png(path,rgba,w,h):
    def ch(tag,d):
        return struct.pack('>I',len(d))+tag+d+struct.pack('>I',zlib.crc32(tag+d))
    assert len(rgba)==w*h*4
    raw=b''.join(b'\0'+rgba[i:i+w*4] for i in range(0,len(rgba),4*w))
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>2I5B',w,h,8,6,0,0,0))+ch(b'IDAT',zlib.compress(raw,4))+ch(b'IEND',b''))
def preview(data,tmp):
    if a.frame:
        vals=list(map(float,a.frame.split(',')))
        cx,cz,span,aspect=(vals+[1])[:4]
    else:cx,cz,span,aspect=F[a.focus]
    h=a.height;w=a.width or round(h*aspect)
    for ang in filter(None,a.angles.split(',')):
        dst=out.parent/(out.name+'_'+ang+'.png')
        raw=tmp/'view.rgba'
        subprocess.run(list(map(str,[D/'work/preview',data,raw,w,h,a.aa,cx,cz,span,float(ang),a.elevation,['toon','clay','flat'].index(a.mode)])),check=True)
        png(dst,raw.read_bytes(),w,h)
        print('Preview',dst)
if a.source:
    bpy.ops.wm.open_mainfile(filepath=str(D/a.source))
else:assemble()
with tempfile.TemporaryDirectory() as tmp:
    t=Path(tmp);f=out.with_suffix('.tri') if a.save_tri else t/'model.tri'
    serialize(f);preview(f,t)
if a.blend:
    import finish
    assert not a.source and 'outfit' in a.parts
    assert (D/a.blend).resolve().is_relative_to(D)
    finish.save(D/a.blend)
