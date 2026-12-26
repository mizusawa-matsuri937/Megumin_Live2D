"""Static shoulder clearance study. Run in Blender on a read-only copy in memory.
The separate --draw invocation uses system Python and Pillow for the diagram.
"""
from pathlib import Path
import json,sys,hashlib,math
D=Path(__file__).resolve().parents[1]
OUT=D/'proof/probe_arm'
OUT.mkdir(exist_ok=True)
report=OUT/'clearance.json'
layers=['coat','cape','cuff','hair']
def sample():
    import bpy
    from mathutils import Vector as V
    from mathutils.bvhtree import BVHTree
    source=D/'Megumin_School_Outfit_S1.blend'
    digest=lambda:hashlib.sha256(source.read_bytes()).hexdigest()
    start=digest()
    bpy.ops.wm.open_mainfile(filepath=str(source))
    geo={k:([],[]) for k in layers}
    arms={}
    for ob in bpy.context.scene.objects:
        if ob.type!='MESH':continue
        name=ob.name
        verts=[(ob.matrix_world@v.co)*1000 for v in ob.data.vertices]
        if name.startswith('06_Arm_Glove.'):
            # Original 36-sample rings from shoulder to wrist. The hand itself
            # is outside this armhole probe. Average opposite spans for a sphere.
            # _Surface.cap inserts one centre vertex immediately after ring 0.
            rings=[verts[i*36+1:i*36+37] for i in (2,3,4,5,6,7,8,9,10,11,12,13,14,15,18,21,24)]
            arms[name[-1]]=[(sum(row,V())/36,sum((row[i]-row[i+18]).length for i in range(18))/36) for row in rings]
        k=('coat' if name=='Coat_WoolAndLining' else 'cape' if name.startswith(('Shawl_Gold','Shawl_Twisted'))
           else 'cuff' if name.startswith(('Uniform / Short sleeve','Uniform / Armhole welt'))
           else 'hair' if name.startswith('H.Sidelock') else None)
        if k:
            vs,fs=geo[k];off=len(vs);vs.extend(verts)
            ob.data.calc_loop_triangles()
            fs.extend(tuple(i+off for i in t.vertices) for t in ob.data.loop_triangles)
    bvh={k:BVHTree.FromPolygons(v,f,all_triangles=True) for k,(v,f) in geo.items()}
    def section(axis,level):
        contour={}
        for k,(vs,fs) in geo.items():
            lines=[]
            for face in fs:
                pts=[]
                for i,j in zip(face,face[1:]+face[:1]):
                    a,b=vs[i],vs[j]
                    if (a[axis]<level)!=(b[axis]<level):
                        p=a.lerp(b,(level-a[axis])/(b[axis]-a[axis]))
                        pts.append([round(p.x,2),round(p.z if axis==1 else p.y,2)])
                if len(pts)==2 and min(x for x,y in pts)>0 and (axis==2 or min(y for x,y in pts)>708):lines.append(pts)
            contour[k]=lines
        return contour
    data=dict(sha256=start,source=source.name,front_y0=section(1,0.),slice_z1076=section(2,1076.),
              method='mm. Static mesh. Sample ball centre every ~1 mm along the shoulder-elbow-wrist path. Radius from opposing sides of original arm rings. Minimum clearance = unsigned nearest surface distance minus ball radius. Negative values flag proxy contact, not penetration depth. Short sleeve includes its covered internal return. No hands, cloth deformation, animation or rig.',
              poses={})
    for side,sgn in [('L',1),('R',-1)]:
        rings=arms[side]
        s,e,w=[rings[i][0] for i in (0,7,16)]
        for p,(x,z) in zip((s,e,w),((110.6,1150.7),(184.4,968.8),(290.1,777.0))):
            assert (p-V((sgn*x,0,z))).length<.001, (side,p,'arm ring mismatch')
        l1=(s-e).length;l2=(e-w).length
        for key,u,v in [('baseline',e-s,w-e),('down',V((.18*sgn,0,-1)),V((.115*sgn,-.07,-1))),
                        ('hip',V((.91*sgn,.06,-.42)),V((-.65*sgn,-.36,-.67))),
                        ('level',V((sgn,0,0)),V((sgn,0,0)))]:
            el=s+u.normalized()*l1;wr=el+v.normalized()*l2
            marks=[];gaps={k:[] for k in layers}
            for a,b,i,j in [(s,el,0,7),(el,wr,7,16)]:
                length=(a-b).length
                for t in range(int(round(length))+1):
                    if i and t==0:continue
                    f=t/round(length)
                    p=a.lerp(b,f)
                    d=[(q-rings[i][0]).length/length for q,r in rings[i:j+1]]
                    idx=next((n for n in range(1,len(d)) if d[n]>=f),len(d)-1)
                    frac=(f-d[idx-1])/(d[idx]-d[idx-1])
                    r=rings[i+idx-1][1]*(1-frac)+rings[i+idx][1]*frac
                    for k in layers:gaps[k].append(round(bvh[k].find_nearest(p)[3]-r,2))
                    marks.append([round(x,2) for x in (*p,r)])
            def metrics(xs):
                spans=[]
                for n,g in enumerate(xs):
                    if g>=0:continue
                    if not spans or n>spans[-1][1]+1:spans.append([n,n])
                    else:spans[-1][1]=n
                return dict(min_gap_mm=min(xs),first_last_samples=spans,closest_mm=marks[xs.index(min(xs))][:3])
            data['poses'][key+side]=dict(axes=[list(map(lambda x:round(x,2),p)) for p in (s,el,wr)],
                clearance={k:metrics(gaps[k]) for k in layers},sample_xyzr_mm=marks if side=='L' else [])
    assert digest()==start
    report.write_text(json.dumps(data,ensure_ascii=False,indent=1))
    for k,p in data['poses'].items():print(k,p['axes'],{m:(v['min_gap_mm'],v['first_last_samples']) for m,v in p['clearance'].items()})
def draw():
    from PIL import Image,ImageFont,ImageDraw
    data=json.loads(report.read_text())
    scale=2
    img=Image.new('RGB',(3600,2400),'#EFF2F6')
    d=ImageDraw.Draw(img)
    C={'coat':'#40364F','cape':'#DA8919','cuff':'#C76395','hair':'#77689A'}
    def pt(x,y):return (round(x*scale),round(y*scale))
    def label(x,y,t,size=20,color='#282B43'):
        font=ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc',size*scale)
        d.text(pt(x,y),t,font=font,fill=color,anchor='lm')
    def line(a,b,c,n=2):d.line([pt(*a),pt(*b)],fill=c,width=round(n*scale))
    def spot(x,y,r,c):d.ellipse([pt(x-r,y-r),pt(x+r,y+r)],fill=c)
    label(44,52,'肩袖空间试排   /   校服版 · 左侧',36)
    label(44,102,'上图为手臂正投影与 Y = 0 衣壳剖线。下图为 Z = 1076 mm 水平截面，上方朝向角色背后。',21)
    for i,(k,v) in enumerate(zip(layers,['大衣','披肩与编绳','短袖及内折','长鬓'])):
        x=900+i*163;line((x,48),(x+28,48),C[k],5);label(x+39,50,v,19)
    label(900,100,'蓝绿为手臂近似体，红线标出与大衣或披肩接触的采样段。',21)
    for col,(key,title) in enumerate(zip(['baseline','down','hip','level'],['A 姿基准','手放下','叉腰试排','侧平举'])):
        x0=32+col*438
        d.rounded_rectangle([pt(x0,143),pt(x0+420,1078)],radius=28,fill='white')
        label(x0+20,181,str(col+1).zfill(2)+'   '+title,25)
        pose=data['poses'][key+'L'];samples=pose['sample_xyzr_mm']
        def front(x,z):return (x0+10+.73*x,222+.73*(1195-z))
        def top(x,y):return (x0+28+1.08*x,744-1.08*y)
        for x,y,z,r in samples:spot(*front(x,z),r*.73,'#B7E3DF')
        for x,y,z,r in samples:
            if abs(z-1076)<r:
                h=math.sqrt(r*r-(z-1076)**2)
                xx,yy=top(x,y)
                d.ellipse([pt(xx-1.08*h,yy-1.08*h),pt(xx+1.08*h,yy+1.08*h)],fill='#78CAC7')
        for sec,fn in [('front_y0',front),('slice_z1076',top)]:
            for k,lines in data[sec].items():
                for a,b in lines:line(fn(*a),fn(*b),C[k],1.6)
        for j in range(12,370,13):line((x0+j,309),(x0+j+7,309),'#6B8BA9',1.2)
        label(x0+341,290,'1076',16,'#6B8BA9')
        for i,(x,y,z,r) in enumerate(samples[:-1]):
            active=any(a<=i<=b for k in ['coat','cape'] for a,b in pose['clearance'][k]['first_last_samples'])
            xx,yy,zz,_=samples[i+1]
            line(front(x,z),front(xx,zz),'#C72F35' if active else '#057C7C',4.8)
        for x,y,z in pose['axes']:spot(*front(x,z),5.6,'#173D52')
        label(x0+21,602,'水平截面',19,'#55708A')
        if key=='level':label(x0+131,602,'手臂已高于此截面',18,'#C72F35')
        label(x0+20,926,'最小余量   /   mm',18,'#55708A')
        for i,(k,t) in enumerate(zip(layers,['大衣','披肩','短袖','长鬓'])):
            val=pose['clearance'][k]['min_gap_mm'];p=x0+20+i*99
            label(p,968,t,20,C[k]);label(p,1013,f'{val:+.1f}',25,'#C72F35' if val<0 else '#077875')
    label(42,1121,'余量 = 采样球心至静态衣壳的最近距离 − 手臂近似半径。负值提示接触风险。短袖含肩部隐藏内折，A 姿也会接触。',22)
    label(42,1164,'两侧均测到腕部。平举时手臂可能直接越过静态衣壳，正余量不表示袖子能够跟随。此试件未做绑定、布料变形或动作验收。',20,'#54647D')
    img.resize((1800,1200),Image.Resampling.LANCZOS).save(OUT/'shoulder.png')
if __name__=='__main__':
    if '--draw' in sys.argv:draw()
    else:sample()
