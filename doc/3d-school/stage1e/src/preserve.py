"""Compare positions, normals and base material attributes after Blender reopen."""
import json,hashlib,math
from pathlib import Path
import numpy as np
from studio import read,R,D

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def data(f):return json.loads((D/f).read_text())
def sig(a):return hashlib.sha256(a.tobytes()).hexdigest()
def at(name,ext):return R/(name+ext)

def eyes(objects):
    result=[]
    for side in 'RL':
        arr=objects['Face.Iris.'+side][1]
        xyz=arr[:,:9].reshape(-1,3)
        # Central vertex on the optical axis of the pupil. Bounds include the outer sclera.
        points,counts=np.unique(xyz,axis=0,return_counts=True)
        q=points[counts==48]
        assert len(q)==2 and np.allclose(np.abs(q[:,0]),44.5)
        result.append(q[np.argmin(q[:,1])].astype(float).tolist())
    return result

def main():
    base,rev=map(read,('base','final'))
    assert base.keys()==rev.keys()
    report={'objects':{},'groups':{},'cameras':{},'triangles':{},'eye_axes_mm':{'base':eyes(base),'final':eyes(rev)}}
    for name,(part,t) in base.items():
        group,q=rev[name]
        assert group==part
        change=t.tobytes()!=q.tobytes()
        if change:
            assert part=='face' or (part=='hair' and name.startswith(('H.Fringe.06','H.Temple.Arc','H.Temple.Frame','H.Trace.Temple.Frame'))),name
        report['objects'][name]={'group':part,'changed':change,'before':sig(t),'after':sig(q)}
        count=report['groups'].setdefault(part,dict(changed=0,same=0))
        count['changed' if change else 'same']+=1
    assert report['groups']['hair']=={'changed':7,'same':100}
    for n in ['base','final',*'ABCDE']:
        a=data('review/measure_'+n+'.json')['source']
        for ext in ('.tri','.json'):
            h=sha(at(n,ext))
            if n=='base':assert h==data('../stage1/review/proportions.json')['reopen_identical'][ext]
            if n=='final':assert h==sha(at('baked',ext)),ext
            assert h==a[ext[1:]+'_sha256']
        report['triangles'][n]={'readback_or_study':a['tri_sha256'],'matrix_input':sha(at(n+'full' if len(n)==1 else n,'.tri'))}
        if len(n)==1:
            head=read(n);assembly=read(n+'full')
            assert head.keys()=={k for k,p in base.items() if p[0]=='face'}
            assert all(t.tobytes()==(head if g=='face' else base)[k][1].tobytes() for k,(g,t) in assembly.items())
    assert len({r['readback_or_study'] for r in report['triangles'].values()})==7
    report['baked_tri']=sha(at('baked','.tri'))
    report['stage1_manifest']=sha(D.parent/'stage1/SHA256SUMS')
    assert report['stage1_manifest']=='3479d740ed23de0ea95d14817658ae55d54ad85ab5a1caa585533362c4c4d53b'
    old=data('../stage1/review/cameras.json')
    views=data('proof/native/1E/cameras.json')['views']
    s0=data('../stage0/rig/cameras.json')
    for v in s0['cameras']:
        k=v['name'];c=views[k];o=old['views'][k]
        assert o['position']==c['pos'] and o['rotation']==c['angles'] and c['type']==o['type']==v['type'] and o['scale']==c['scale']
        assert c['resolution']==s0['resolution']==old['resolution']
        assert c['frame']==v['frame'] and abs(c['scale']-v.get('ortho_height_m',v.get('lens_mm')))<1.e-5
        assert np.allclose(c['pos'],v['location_m'],atol=1.e-6,rtol=0)
        # Blender camera looks along local -Z. XYZ Euler rotation, in world space.
        x,y,z=c['angles']
        a,b,t=-math.sin(y)*math.cos(x),math.sin(x),-math.cos(y)*math.cos(x)
        axis=[math.cos(z)*a-math.sin(z)*b,math.sin(z)*a+math.cos(z)*b,t]
        assert np.allclose(axis,v['view_axis'],atol=2.e-6,rtol=0)
        report['cameras'][k]=dict(axis=axis,identical_to_1D=True)
    for k,v in data('proof/native/1D/cameras.json')['views'].items():assert views[k]==v,k
    report['same_native_crops']=len(data('proof/native/1D/cameras.json')['views'])
    print(report['groups'],report['eye_axes_mm'])
    (D/'review/preservation.json').write_text(json.dumps(report,indent=1,ensure_ascii=False)+'\n')
if __name__=='__main__':main()
