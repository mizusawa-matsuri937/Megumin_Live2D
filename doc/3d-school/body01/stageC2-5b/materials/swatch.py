"""Material-only checks in the C25 rig. Standalone swatches and a small occlusion study.
No clothing, body or head asset is opened. Unit and vertical positions follow C25.
"""
import sys,bpy,math,json
from pathlib import Path
from mathutils import Vector
import numpy as np
D=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(D));sys.path.insert(0,str(D.parents[1]/'stageC2-4/src'))
from cameras import rig
from palette import PALETTE,make,SHADOW
args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
tag=args[0] if args else 'recheck'
scenes=args[1:] or ['sheet','stack']
assert tag.isalnum() and set(scenes)<={'sheet','stack'}
for name in [tag+'.json']+[tag+'_'+k+'.png' for k in scenes]:
    assert not (D/name).exists(), 'Choose an unused test tag'
order=[['belt','belt_edge','belt_hole','buckle','buckle_dark','shorts'],
       ['skirt','skirt_inner','hem','coat','lining','motif'],
       ['skin','stocking','wrap','wrap_edge','motif_dark','coat'],
       ['boot','boot_cuff','boot_inner','lace','sole','belt']]
def scene(center,width,w,h):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene;rig(s)
    s.render.threads=4;s.cycles.samples=16
    cam=bpy.data.cameras.new('Orthographic material test')
    cam.type='ORTHO';cam.ortho_scale=width;cam.clip_start=.001
    ob=bpy.data.objects.new('Calibration camera',cam)
    s.collection.objects.link(ob);ob.location=Vector((2.75,0,center))
    ob.rotation_euler=Vector((-1,0,0)).to_track_quat('-Z','Y').to_euler()
    s.camera=ob;s.render.resolution_x=w;s.render.resolution_y=h
    s.render.resolution_percentage=100
    return s
def render(s,label):
    s.render.filepath=str(D/(tag+'_'+label+'.png'))
    assert all(l.is_valid for m in bpy.data.materials if m.get('c25b_kind') for l in m.node_tree.links)
    bpy.ops.render.render(write_still=True)
def panel(kind,y,z,x=.082,half=.026,height=.039,amp=.004):
    # Front-facing, folded cloth at actual model scale. No direct edits to colours.
    N=112;M=44
    vv=[];ff=[]
    for j in range(M+1):
        v=2*j/M-1
        for i in range(N+1):
            u=2*i/N-1.
            a=u+.054*math.sin(2*v)+.065*v*u
            h=amp*(math.cos(5.9*a)-.25*math.cos(10*a)+.7*(1.-v*v)+1.5)
            vv.append((x+h,y+half*u,z+height*v))
    for j in range(M):
        for i in range(N):
            k=j*(N+1)+i
            ff.append((k,k+1,k+N+2,k+N+1))
    me=bpy.data.meshes.new(kind);me.from_pydata(vv,[],ff)
    me.polygons.foreach_set('use_smooth',np.ones(len(ff),bool));me.materials.append(make(kind))
    o=bpy.data.objects.new(kind,me);bpy.context.scene.collection.objects.link(o)
def rounded(kind,center,diam,radius=.001,segments=6):
    bpy.ops.mesh.primitive_cube_add(size=1,location=center)
    ob=bpy.context.object;ob.scale=diam;ob.name=kind
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    ob.data.materials.append(make(kind))
    mod=ob.modifiers.new('Soft edges','BEVEL');mod.width=radius;mod.segments=segments
    mod.harden_normals=True
    ob.modifiers.new('Weighted','WEIGHTED_NORMAL')
    return ob
def turning(kind,y,rings,N=128,x0=.021):
    vv=[];ff=[]
    for z,r in rings:
        for i in range(N):
            a=math.tau*i/N;vv.append((x0+r*math.cos(a),y+r*math.sin(a),z))
    for j in range(1,len(rings)):
        for i in range(N):
            a=(j-1)*N+i;b=(j-1)*N+(i+1)%N
            ff.append((a,b,b+N,a+N))
    mesh=bpy.data.meshes.new(kind);mesh.from_pydata(vv,[],ff)
    mesh.polygons.foreach_set('use_smooth',np.ones(len(ff),bool))
    mesh.materials.append(make(kind))
    ob=bpy.data.objects.new(kind,mesh);bpy.context.scene.collection.objects.link(ob)
if 'sheet' in scenes:
    s=scene(.46,.42,1260,1200)
    for j,row in enumerate(order):
        for i,kind in enumerate(row):
            y=(i-2.5)*.07;z=.46+(1.5-j)*.10
            if kind in ('buckle','buckle_dark'):
                rounded(kind,(.09,y,z),(.011,.048,.074),.0045)
            else:panel(kind,y,z)
    render(s,'sheet')
if 'stack' in scenes:
    # Tests inter-surface shadow and material response only, never used as garment geometry.
    s=scene(.375,.73,800,1460)
    panel('lining',0,.371,-.128,.161,.277,.016)
    for side in (-1,1):
        y=side*.063
        panel('coat',side*.156,.433,-.009,.033,.244,.009)
        panel('motif',side*.154,.300,.036,.012,.047,.002)
        turning('skin',y,[(.445,.033),(.486,.038),(.534,.0415),(.56,.0435),(.578,.0405)])
        turning('shorts',y,[(.547,.044),(.568,.043)])
        if side==1:
            turning('stocking',y,[(.240,.0305),(.29,.033),(.335,.030),(.377,.029),(.406,.0325),(.472,.038),(.48,.0386),(.481,.0384),(.482,.0378)])
        else:
            turning('wrap',y,[(.240,.030),(.295,.034),(.345,.030),(.378,.029),(.466,.039),(.468,.0385),(.469,.038)])
            for z,r in [(.294,.03393),(.377,.0291),(.443,.0365)]:
                turning('wrap_edge',y,[(z-.001,r+.0003),(z,r+.00075),(z+.0014,r+.00076),(z+.0022,r+.0004)])
        turning('boot',y,[(.037,.035),(.098,.023),(.146,.027),(.23,.033),(.256,.035)])
        turning('boot_cuff',y,[(.226,.036),(.228,.039),(.266,.038),(.270,.0365),(.2705,.0345)])
        turning('boot_inner',y,[(.2705,.0345),(.268,.033),(.264,.032)])
        rounded('lace',(.062,y,.237),(.006,.005,.044),.0018)
        rounded('sole',(.032,y,.035),(.119,.075,.015),.0053)
    # A modest cone over the samples simulates a loose pleated hem casting a real shadow.
    turning('skirt',0,[(.548,.128),(.588,.123),(.645,.089),(.654,.085)],x0=-.010)
    turning('hem',0,[(.529,.133),(.532,.134),(.547,.130),(.549,.128)],x0=-.010)
    turning('belt',0,[(.651,.092),(.654,.093),(.678,.093),(.68,.091)],x0=-.010)
    turning('belt_edge',0,[(.648,.091),(.649,.092),(.651,.092)],x0=-.010)
    for side in (-1,1):
        rounded('buckle',(.09,.020*side,.666),(.006,.005,.031),.0018)
        rounded('buckle',(.09,0,.666+.0135*side),(.006,.039,.004),.0018)
    rounded('buckle_dark',(.086,0,.677),(.002,.039,.003),.0005)
    rounded('buckle',(.092,-.012,.666),(.003,.020,.003),.0013)
    rounded('belt_hole',(.083,.011,.666),(.001,.003,.003),.0004)
    render(s,'stack')
slab={'rig':'../../stageC2-4/src/cameras.py:rig','samples':16,'skin_ao_samples':24,'engine':'Cycles','transform':'Standard','app':bpy.app.version_string,'palette':PALETTE,'shadow':SHADOW,'order':order}
(D/(tag+'.json')).write_text(json.dumps(slab,ensure_ascii=False,indent=2)+'\n')
print('Calibration complete',tag,len(PALETTE),flush=True)

