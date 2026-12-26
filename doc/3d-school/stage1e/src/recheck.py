"""Run inside a fresh background Blender with factory settings, never a live session.
Write only to stage1e/work. Reopen all 7 saved study files and compare to recorded measurements.
"""
import sys, runpy, json, hashlib
from pathlib import Path
import bpy
assert bpy.app.background and '--factory-startup' in sys.argv and not bpy.data.filepath
D=Path(__file__).resolve().parents[1]
W=D/'work/root'
W.mkdir(parents=True,exist_ok=True)
def read(rel):return json.loads((D/rel).read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
sources={'base':'../stage1/Megumin_School_Outfit_S1.blend','final':'Megumin_School_Outfit_1E.blend'}
sources.update({k:'candidates/Head_'+k+'.blend' for k in 'ABCDE'})
s0=read('../stage0/rig/cameras.json')
report={}
argv=sys.argv[:]
def generate(out,args):
    sys.argv=argv+['--','--out','work/root/'+out,'--angles','','--save-tri']+args
    runpy.run_path(str(D/'src/build.py'),run_name='__main__')
    sys.argv=argv
generate('baked',[])
for key,p in sources.items():
    orig=sha(D/p)
    generate(key,['--source',p])
    assert orig==sha(D/p)
    record=read('review/measure_'+key+'.json')['source']
    for suffix in ('.tri','.json'):
        h=sha(W/(key+suffix))
        assert h==record[suffix[1:]+'_sha256'],(key,suffix,h)
        if key=='final':assert sha(W/('baked'+suffix))==h
    sc=bpy.context.scene
    group=[m for m in sc.objects if m.type=='MESH']
    assert not bpy.data.libraries
    assert sum(bool(a.packed_file) for a in bpy.data.images)==5
    assert not any(a.source=='FILE' and not a.packed_file for a in bpy.data.images)
    drivers=sum(len(b.animation_data.drivers) for b in [*group,*[o.data for o in group],sc] if b.animation_data)
    assert drivers==0 and all(o.data.shape_keys is None for o in group)
    cameras=[]
    for item in s0['cameras']:
        sc.frame_set(item['frame'])
        c=sc.camera
        assert c.name==item['name'] and c.data.type==item['type'] and c.data.sensor_fit==item['sensor_fit']
        assert abs(c.data.shift_x)+abs(c.data.shift_y)<1.e-6
        assert not c.data.show_background_images
        assert all(abs(a-b)<1.e-6 for a,b in zip(c.matrix_world.translation,item['location_m']))
        axis=-c.matrix_world.col[2].xyz
        assert all(abs(a-b)<2.e-6 for a,b in zip(axis,item['view_axis']))
        if c.data.type=='ORTHO':
            assert abs(c.data.ortho_scale-item['ortho_height_m'])<1.e-6
        else:
            assert c.data.lens==item['lens_mm'] and c.data.sensor_height==item['sensor_height_mm']
        cameras.append(c.name)
    report[key]=dict(path=p,sha256=orig,tri=record['tri_sha256'],readonly=True,meshes=len(group),
                     cameras=cameras,mesh_drivers=drivers,packed=5,linked_libraries=0)
    print('Verified',key,len(group),'meshes and',len(cameras),'cameras')
result=dict(blender=bpy.app.version_string,regenerated_tri=sha(W/'baked.tri'),files=report)
(W/'reopened.json').write_text(json.dumps(result,indent=1)+'\n')
print('Verified 1E regeneration and 7 file reopenings.')
