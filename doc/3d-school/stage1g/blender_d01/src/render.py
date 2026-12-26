"""Render saved cameras without changing the .blend. First argument = output root."""
from pathlib import Path
import sys, bpy as b
args=sys.argv[sys.argv.index('--')+1:]
out=Path(args[0])
variants={'d01':'D01','base':'R3'}
files=['front','m45','p45','m90','p90','up','down','back','face','check']
for sub,version in variants.items():
    if len(args)>1 and args[1]!=sub:continue
    sc=next(q for q in b.data.scenes if q.name.startswith(version))
    b.context.window.scene=sc
    assert sc.render.engine=='CYCLES' and sc.render.resolution_x==1100 and sc.render.resolution_y==1350
    sc.render.use_persistent_data=True
    for frame,name in enumerate(files,1):
        filename=out/sub/(name+'.png')
        if filename.exists():raise FileExistsError(filename)
        filename.parent.mkdir(parents=True,exist_ok=True)
        sc.frame_set(frame)
        assert sc.camera==next(t.camera for t in sc.timeline_markers if t.frame==frame)
        sc.render.filepath=str(filename.absolute())
        print('render',sub,name,sc.camera.name,flush=True)
        b.ops.render.render(write_still=True,scene=sc.name)
    sc.render.use_persistent_data=False
