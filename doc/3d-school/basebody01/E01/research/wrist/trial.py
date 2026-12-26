"""Optimise the overlap of two closed meshes on a local cage, never load A03."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
import numpy as np
OUT=Path(__file__).resolve().parent
E=OUT.parents[1]
sys.path.insert(0,str(E/'src'))
CANDIDATES = [
    [.68,.45,.31,.19,.13,.095,.073,.041,0,-.045,-.095,-.28,-.8,-2.2,-6],
    [1.40,.80,.39,.21,.13,.105,.097,.058,.018,-.05,-.11,-.28,-.8,-2.2,-6],
    [1.75,.88,.39,.21,.13,.11,.105,.072,.015,-.05,-.115,-.28,-.8,-2.2,-6],
    [1.15,.75,.39,.21,.13,.11,.09,.059,.021,-.035,-.100,-.28,-.8,-2.2,-6],
    [1.25,.80,.39,.21,.13,.12,.11,.082,.025,-.035,-.100,-.28,-.8,-2.2,-6],
    [1.20,.75,.39,.21,.13,.12,.10,.075,.027,-.02,-.08,-.28,-.8,-2.2,-6],
]

def export():
    import bpy, bmesh, form
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rings = np.load(OUT/'initial.npy')
    k = np.linalg.norm(np.load(E/'work/hand.npz')['L'][:3,2])
    a=.555-np.arange(24)*np.pi/12
    radial = np.c_[np.cos(a),np.sin(a)]/k*.001
    V=[]; F=[]
    for n,delta in enumerate(CANDIDATES):
        amp=np.asarray(delta)-np.asarray(CANDIDATES[0])
        points=rings.copy()
        points[:,:,:2]+=amp[:,None,None]*(1+4*np.sin(np.pi/24)**2*.162)*radial[None,:,:]
        form.wrist_loops=lambda: points
        v,f,*_=form.make('K')
        mesh=bpy.data.meshes.new('test')
        mesh.from_pydata(v,[],f);mesh.update()
        bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:])
        if bm.calc_volume(signed=True)<0:bmesh.ops.reverse_faces(bm,faces=bm.faces[:])
        bm.to_mesh(mesh);bm.free();mesh.update()
        ob=bpy.data.objects.new('test',mesh)
        bpy.context.scene.collection.objects.link(ob)
        mod=ob.modifiers.new('test','SUBSURF');mod.levels=mod.render_levels=2
        bpy.context.view_layer.update()
        m=ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        vs=np.empty(len(m.vertices)*3,dtype='f4');m.vertices.foreach_get('co',vs);vs=vs.reshape(-1,3)
        fs=np.empty(len(m.loop_triangles)*3,dtype='i4');m.loop_triangles.foreach_get('vertices',fs);fs=fs.reshape(-1,3)
        valid=(np.abs(vs[:,1])>.13)&(vs[:,2]>.580)&(vs[:,2]<.660)
        mask=valid[fs].any(axis=1)
        ids,idx=np.unique(fs[mask],return_inverse=True)
        V.append(vs[ids]);F.append(idx.reshape(-1,3))
        bpy.data.objects.remove(ob,do_unlink=True)
        bpy.data.meshes.remove(mesh)
    np.savez(OUT/'trials.npz',**{str(i)+'v':v for i,v in enumerate(V)},**{str(i)+'f':f for i,f in enumerate(F)})

def check():
    import cuff, json
    eng=cuff.Distance()
    h=np.load(E/'work/hand.npz');sample=np.load(OUT/'trials.npz')
    results=[]
    for side in 'LR':
        origin,axes=cuff.frame(h,side)
        v=cuff.transform(h['H'],h[side].astype('f8'));f=h['HF']
        d=-(v-origin)@axes[:,2]
        v,f,_=cuff.subset(v,f,(d<.005)|((d>=.030)&(d<=.040)))
        a=eng.mesh(v,f)
        for i,delta in enumerate(CANDIDATES):
            v0=sample[str(i)+'v'].astype('f8')
            f0=sample[str(i)+'f']
            b=eng.mesh(v0,f0)
            pairs=np.zeros((100000,6))
            out=np.zeros(18)
            eng.lib.checkbvh(b,a,2,out.ctypes.data,len(pairs),pairs.ctypes.data)
            pairs=pairs[:int(out[0])]
            t0=v0[f0[pairs[:,0].astype(int)]]
            t1=v[f[pairs[:,1].astype(int)]]
            seam=cuff.seam_test(t0,t1,origin,axes)
            results.append({'side':side,'delta':delta,'seam':seam})
            print(side,i,seam['loop_count'],seam['single_loop'],[(k['n'],np.round(np.r_[k['perimeter_BU'],k['d_range']]*1000,3).tolist()) for k in seam['components']][:5])
            eng.lib.freebvh(b)
        eng.lib.freebvh(a)
    (OUT/'trials.json').write_text(json.dumps(results,indent=2)+'\n')
    (OUT/'trials.npz').unlink()

if __name__=='__main__':
    if 'bpy' in sys.modules:export()
    else:check()
