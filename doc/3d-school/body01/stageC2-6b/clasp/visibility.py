"""Orthographic sightline samples from each triangle centroid toward the recorded cameras."""
from verify import *
import os,subprocess,tempfile,struct

def run():
    keys=['front','above','below','r45','l45','r90','l90']
    obj=['bridge','gold','seat','mantle','tailL','tailR']
    meshes=[load(k) for k in obj]
    centers=meshes[0]['verts'][meshes[0]['faces']].astype(float).mean(1)
    vertices=[m['verts'] for m in meshes]
    offsets=np.cumsum([0]+[len(p) for p in vertices[:-1]])
    faces=np.vstack([m['faces']+offset for m,offset in zip(meshes,offsets)]).astype('<u4')
    xyz=np.vstack(vertices).astype('<f4')
    dirs=np.array([np.array(CAMS['color/'+k]['rig']['xf'])[:3,2] for k in keys],'<f8')
    tri=xyz[faces[:len(centers)]].astype(float)
    normal=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    with tempfile.TemporaryDirectory(dir=D) as wd:
        exe=wd+'/trace'
        subprocess.run(['clang++','-std=c++20','-O3',str(B/'stageC2-5b'/'qa'/'occlusion.cpp'),'-o',exe],
                       env={**os.environ,'TMPDIR':wd},check=True)
        head=struct.pack('<IIII',len(xyz),len(faces),len(centers),len(dirs))
        data=head+xyz.tobytes()+faces.tobytes()+centers.astype('<f8').tobytes()+dirs.tobytes()
        out=subprocess.run([exe],input=data,stdout=subprocess.PIPE,cwd=wd,check=True).stdout
        result=np.frombuffer(out,'<i4').reshape(len(keys),len(centers))
    report=dict(sha256=sha(D/'bridge.npz'),samples_per_view=len(centers),occluder_subset=obj,views={})
    for k,d,hit in zip(keys,dirs,result):
        front=normal@d>0
        seen=(hit<0)&front
        where=proj(k)(centers[seen])
        report['views'][k]=dict(front_facing=int(front.sum()),visible_centroids=int(seen.sum()),
            bounds_px=[where.min(0).tolist(),where.max(0).tolist()] if seen.any() else [])
    assert report['views']['front']['visible_centroids']==0
    (D/'visibility.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report['views'])
if __name__=='__main__':run()

