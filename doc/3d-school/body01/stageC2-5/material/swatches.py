"""Small material-only test under the exact rig, without loading a body or head."""
from pathlib import Path
import json,sys,math
import bpy
import numpy as np
from mathutils import Vector
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D));sys.path.insert(0,str(D.parents[1]/'stageC2-4/src'))
from cameras import rig
from fabric import make,PALETTE,_CACHE

def drape(kind,y,z):
    # Smooth woven patch with tilted creases. The central normal is +X.
    cols,rows=112,67
    a,b=.026,.019
    vertices=[]
    for j in range(rows+1):
        v=2*j/rows-1.
        for i in range(cols+1):
            u=2*i/cols-1.
            phase=u+.035*math.sin(2*v)+.065*v*u
            h=(.00455*(-math.cos(phase*5.8)-.28*math.cos(phase*10.5))
               +.0020*(1.-v*v)+.006)
            vertices.append((.087+h,y+a*u,z+b*v))
    quads=[]
    for j in range(rows):
        for i in range(cols):
            k=j*(cols+1)+i
            quads.append((k,k+1,k+cols+2,k+cols+1))
    me=bpy.data.meshes.new(kind)
    me.from_pydata(vertices,[],quads)
    me.polygons.foreach_set('use_smooth',np.ones(len(quads),dtype=bool))
    me.materials.append(make(kind))
    o=bpy.data.objects.new(kind,me)
    bpy.context.scene.collection.objects.link(o)
def clasp(kind,y,z,both=False):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=88,ring_count=56,radius=.0185,location=(.092,y,z))
    obj=bpy.context.object;obj.scale.x=.58
    obj.data.materials.append(make(kind))
    for p in obj.data.polygons:p.use_smooth=True
    if both:
        bpy.ops.mesh.primitive_torus_add(major_segments=96,minor_segments=32,major_radius=.018,minor_radius=.0025,location=(.094,y,z),rotation=(0,math.pi/2,0))
        obj=bpy.context.object;obj.data.materials.append(make('gold_rim'))
        for p in obj.data.polygons:p.use_smooth=True

def main(tag):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for k in PALETTE:
        x=make(k);assert make(k)==x
        _CACHE.clear();assert make(k)==x
        assert all(p.is_valid for p in x.node_tree.links)
    assert not bpy.data.objects
    s=bpy.context.scene
    rig(s)
    assert len([o for o in s.objects if o.type=='LIGHT'])==4
    w,h=1200,1000
    z0=.818
    order=[['shirt','collar','collar_inner','coat'],['tie','stripe','ribbon','braid'],['shawl','shawl_fold','braid_alt','coat'],['gold','gold_rim','clasp','ribbon']]
    for j,row in enumerate(order):
        for i,k in enumerate(row):
            z=z0+(1.5-j)*.05
            y=(i-1.5)*.060
            if k.startswith('gold'):clasp(k,y,z)
            elif k=='clasp':clasp('gold',y,z,True)
            else:drape(k,y,z)
    camdata=bpy.data.cameras.new('Material calibration')
    camdata.type='ORTHO';camdata.ortho_scale=.24;camdata.clip_start=.001
    cam=bpy.data.objects.new('Calibration',camdata)
    s.collection.objects.link(cam)
    cam.location=(2.785,0,z0)
    cam.rotation_euler=Vector((-1,0,0)).to_track_quat('-Z','Y').to_euler()
    s.camera=cam;s.render.resolution_x=w;s.render.resolution_y=h
    s.render.threads=4
    s.render.filepath=str(D/(tag+'.png'))
    bpy.ops.render.render(write_still=True)
    inventory={'app':bpy.app.version_string,'order':order,'settings':PALETTE,'rig':'stageC2-4/src/cameras.py:rig','resolution':[w,h],'samples':s.cycles.samples,'camera_center':[.085,0,z0],'lens_scale':.24}
    (D/(tag+'.json')).write_text(json.dumps(inventory,ensure_ascii=False,indent=2)+'\n')
    print('Verified',len(PALETTE),'materials and rig',tag)
if __name__=='__main__':main(sys.argv[-1] if '--' in sys.argv else 'swatches')

