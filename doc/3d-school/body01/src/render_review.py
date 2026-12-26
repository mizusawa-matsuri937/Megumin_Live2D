"""Re-open a saved two-scene proxy, render only missing requested stills. Does not save .blend."""
import bpy,sys,os,json,hashlib
from pathlib import Path
D=Path(__file__).resolve().parents[1]
source=Path(bpy.data.filepath).resolve()
assert source.parent==D/'study'
dst=D/'review'/source.stem;dst.mkdir(exist_ok=True)
args=sys.argv[sys.argv.index('--')+1:]
views=args or ['front','throat','m45','m90','back','p45','p90','side','turn']
assert bpy.context.scene.name.startswith('Study A') and len(bpy.data.scenes)==2
for name in views:
    for s in bpy.data.scenes:
        style=s.name[6];assert style in 'AB'
        bpy.context.window.scene=s
        mark=next(m for m in s.timeline_markers if m.name==name)
        s.frame_set(mark.frame)
        bpy.context.view_layer.update()
        assert s.camera==mark.camera
        s.render.resolution_x,s.render.resolution_y=((1128,1200) if name in ('side','turn','throat') else (924,1650))
        s.cycles.samples=24 if name in ('front','throat','turn','side') else 16
        path=dst/(style+'_'+name+'.png')
        if path.exists():
            print('Kept',path);continue
        s.render.filepath=str(path)
        print('Render:',s.name,s.camera.name,flush=True)
        bpy.ops.render.render(write_still=True,scene=s.name)
        assert path.is_file() and path.stat().st_size>100000
        print('Done:',path.name,flush=True)

