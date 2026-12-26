"""Render all ten actual D02 views and additional same-camera, higher-density border renders."""
import sys
from pathlib import Path
import bpy as b
root=Path(sys.argv[sys.argv.index('--')+1]).resolve()
cameras=['front','m45','p45','m90','p90','up','down','back','face','check']
def image(sc,frame,target,crop=None,scale=1):
    assert not target.exists(),target
    target.parent.mkdir(exist_ok=True,parents=True)
    r=sc.render
    sc.frame_set(frame)
    assert sc.camera==next(t.camera for t in sc.timeline_markers if t.frame==frame)
    r.use_border=bool(crop);r.use_crop_to_border=bool(crop)
    r.resolution_x=1100*scale;r.resolution_y=1350*scale
    if crop:
        cx,cy,w,h=crop
        r.border_min_x=(cx-w)/1100;r.border_max_x=(cx+w)/1100
        r.border_min_y=1.-(cy+h)/1350;r.border_max_y=1.-(cy-h)/1350
    r.filepath=str(target)
    b.ops.render.render(write_still=True,scene=sc.name)
for key in ['D02','D01']:
    sc=next(q for q in b.data.scenes if q.name.startswith(key))
    b.context.window.scene=sc
    sc.render.use_persistent_data=True
    if key=='D02':
        for n in [6,1,2,3,4,5,7,8,9,10]:
            image(sc,n,root/'d02'/(cameras[n-1]+'.png'))
    else:
        image(sc,6,root/'detail'/'control_up.png')
    for n,crop in [(6,(550,894,121,61)),(1,(550,801,121,61)),(3,(356,801,121,61)),(5,(265,801,121,61))]:
        image(sc,n,root/'detail'/(key+'_'+cameras[n-1]+'.png'),crop,4)
    sc.render.use_persistent_data=False
