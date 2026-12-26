"""Disposable space test. Run with Blender -b --factory-startup --disable-autoexec --python-exit-code 11 -P probe_face.py

Repeat with -- --arc for the second trial, with matched arc correspondence.
Use -- --seal for the tightened rim and the additional six elevated views.
Uses the stage1 preview binary built by rebuild.py. Does not write a scene,
insert shape keys or make animation. The lash strips are suppressed to expose
possible leakage; the globes, highlights, teeth and tongue stay in place.
"""
import bpy, numpy as np
import hashlib, sys, json, subprocess, tempfile, runpy
from math import exp, sqrt, atan2, cos, sin, radians
from pathlib import Path
sys.dont_write_bytecode=True
S=Path(__file__).resolve().parent
D=S.parent
W=D/'work/face'
seal='--seal' in sys.argv
conform='--arc' in sys.argv or seal
P=D/'proof/probe_face'/('seal' if seal else 'arc' if conform else '')
for folder in [W,P]:folder.mkdir(parents=True,exist_ok=True)
src=D/'versions/1A_Head.blend'
def digest():return hashlib.sha256(src.read_bytes()).hexdigest()
before=digest()
exe=D/'work/preview'
if not exe.exists():
    exe=W/'preview'
    subprocess.run(['c++','-O3','-std=c++17',str(S/'preview.cpp'),'-o',str(exe)],check=True)
sys.argv=['build.py','--','--source',str(src),'--angles','','--out','work/face/probe']
B=runpy.run_path(str(S/'build.py'))
import face, audit
head=bpy.data.objects['Face.Head']
head.data=head.data.copy()
mesh=head.data
vd=mesh.vertices
def ring(name):
    key=head.vertex_groups[name].index
    vs=[v.index for v in vd if any(g.group==key for g in v.groups)]
    assert vs==list(range(vs[0],vs[-1]+1)) and len(vs)>=64
    return vs
for item in bpy.context.scene.objects:
    if item.name.startswith(('Face.Lash','Face.Taper','Face.Fold')):item.hide_render=True
result={'source':src.name,'sha256':before,'scope':'Temporary copy. Simultaneous closure and 8 mm opening. No eyelash strips, lid creases, hair or hat. Fixed eye shells, glints, teeth and tongue. Pixels are projected samples, not physical distances.','views':{}}
for name in ['LidRim.R','LidRim.L']:
    ids=ring(name);n=len(ids)
    for i in ids:
        x,y,z=vd[i].co*1000
        # A narrow diagnostic eye seam. Evaluate eyelid clearance with the
        # actual cornea, without using a black strip to conceal the junction.
        t=atan2(z-1328.5,.8*(abs(x)-46.))
        target=(47.+22.*cos(t))*(1 if x>0 else -1) if conform else x
        arc=1321.+5.0*((abs(target)-45.)/23.)**2
        seam=arc+((.025 if seal else .065)*sin(t) if conform else .002*(z-1328.5))
        for k,w in enumerate([.25,.48,.67,.82,.935,.982,1.,.995,.88,.42,.12,0.]):
            v=vd[i+(k-6)*n]
            a,b,c=v.co*1000
            d=c+(seam-z)*w
            xx=a+(target-x)*w
            if conform and k==7:xx,d=target,seam-(.48 if seal else .18)
            prominence=(4.2 if conform else 3.15)*exp(-((abs(xx)-44.5)/18)**2-((d-1328)/17)**2)
            b+=face._skin(xx,d)-face._skin(a,c)-w*prominence
            v.co=(xx*.001,b*.001,d*.001)
ids=ring('LipRim')
for i in ids:
    x,y,z=vd[i].co*1000
    u=abs(x)/17.6
    bow=3.05*u**7*(2/(1+u**28))**.25
    direction=1 if z>1270+bow else -1
    delta=direction*sqrt(max(0,1-u*u))
    for k,amp in enumerate([.22,.46,.65,.80,.90,.97,.997,1.,1.05,1.05,1.,.28,.10,0.,0.]):
        v=vd[i+(k-7)*len(ids)]
        v.co.z+=.00354*delta*amp
mesh.update()
bpy.context.view_layer.update()
dg=bpy.context.evaluated_depsgraph_get()
part=audit.Part(head,dg,1000.)
result['topology']=part.record['counts']
result['folds']=part.record['topology_issues']['folded_face_candidates']
result['lid_method']='arc correspondence, small depth offset on inner seal' if conform else 'vertical compression toward lid arc'
if seal:result['lid_method']='paired arc, 0.025 mm half gap, 0.48 mm inner step. Extra yaw/pitch samples use a wider field.'
result['contacts']={}
for label in ['Head','UpperTeeth','Tongue','Iris.L','Iris.R','Catch.L','Bounce.L','Catch.R','Bounce.R','Spark.L','Spark.R','Tick.L','Tick.R']:
    other=part if label=='Head' else audit.Part(bpy.data.objects['Face.'+label],dg,1000.)
    hits=audit.crossings(part,other)
    result['contacts'][label]=hits[0] if hits else {'crossing_pairs':0}
colors={'eye':[0,207,255],'glint':[255,230,0],'teeth':[104,255,86],'tongue':[255,52,167]}
result['object_mask_rgb']=colors
with tempfile.TemporaryDirectory(dir=W) as td:
    folder=Path(td);tri=folder/'model.tri';raw=folder/'out.rgba';ids=folder/'id.tri'
    B['serialize'](tri)
    table=json.loads((W/'probe.json').read_text())
    arr=np.fromfile(tri,dtype='f').reshape((-1,23))
    offset=0
    for label,rec in table.items():
        item=label.split('.')[1]
        key={'Iris':'eye','UpperTeeth':'teeth','Tongue':'tongue'}.get(item)
        if item in ['Spark','Tick','Catch','Bounce']:key='glint'
        end=offset+rec['tri']
        arr[offset:end,18:21]=colors.get(key,[82,82,92])
        offset=end
    assert offset==len(arr)
    arr.tofile(ids)
    poses=[(a,0) for a in [-75,-45,0,45,75]]
    if seal:poses+=[(a,p) for p in [-15,15] for a in [-45,0,45]]
    for ang,pitch in poses:
        label=str(ang) if not pitch else str(ang)+'_pitch'+str(pitch)
        # Camera translated along screen X solely to centre the face crop.
        aim=-58.*sin(radians(ang))/cos(radians(ang))
        for mode,path,prefix in [(0,tri,'trial'),(2,ids,'mask')]:
            w,h=(960,640) if mode==0 else (1440,960)
            if pitch:w,h=(1260,840) if mode==0 else (1980,1320)
            subprocess.run(list(map(str,[exe,path,raw,w,h,2 if mode==0 else 1,aim,1306,215 if pitch else 155,ang,pitch,mode])),check=True)
            data=raw.read_bytes()
            B['png'](P/(prefix+'_'+label+'.png'),data,w,h)
            if mode==2:
                rgb=np.frombuffer(data,dtype='uint8').reshape((-1,4))[:,:3]
                result['views'][label]={k:int(np.all(rgb==v,axis=1).sum()) for k,v in colors.items()}
assert digest()==before
(P/'report.json').write_text(json.dumps(result,indent=2)+'\n')
print('Probe',result['views'],result['contacts']['Head']['crossing_pairs'])
