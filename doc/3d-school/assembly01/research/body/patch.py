"""Independent neck patch validation for the C26B host, using only exported arrays."""
from gap import *
from geometry import sections
from hashlib import sha256
report={}
def apply(v,d):
    path=here.parent/'neck/patch.npz'
    report['patch_sha256']=sha256(path.read_bytes()).hexdigest()
    with np.load(path) as p:
        ids=p['ids']
        idx=np.searchsorted(d['ids'],ids)
        assert len(np.unique(ids))==len(ids) and (d['ids'][idx]==ids).all()
        M=d['matrix']
        w=p['co']@M[:3,:3].T+M[:3,3]
        assert np.array_equal(w,p['v'])
        moved=np.zeros(len(v),bool)
        moved[idx]=True
        hit=moved[d['f']].any(axis=1)
        which=np.unique(d['mat'][hit])
        assert which.tolist()==[22] and str(d['names'][22]).endswith('| neck')
        report['affected']=dict(vertices=len(idx),triangles=int(hit.sum()),material=str(d['names'][22]),
                                min_z=float(v[idx,2].min()),max_distance=float(np.linalg.norm(w-v[idx],axis=1).max()),
                                exact_world_local_match=True,highest_transition_z=float(v[d['f'][d['mat']==28],2].max()))
        def area(tris):
            p=v[tris]
            return np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
        touched=d['f'][hit]
        a=area(touched)
        v[idx]=w
        b=area(touched)
        na,nb=np.linalg.norm(a,axis=1),np.linalg.norm(b,axis=1)
        dot=(a*b).sum(axis=1)
        nz=(na>0)&(nb>0)
        report['faces']=dict(old_zero=int((na==0).sum()),new_zero=int(((nb==0)&(na!=0)).sum()),
                             same_faces_over_90deg=int((dot<0).sum()),
                             min_area_ratio=float(np.min(nb[nz]/na[nz])),
                             min_nonzero_area_BU2=float(np.min(nb[nz])*.5))
        report['neck_skin_cuts']=sections(v,d['f'][d['mat']==22],
                                         [.940,.945,.947,.950,.955,.960,.965,.970,.975,.980])
        print(report['affected'],report['faces'],flush=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        tool=Path(tmp)/'gap'
        subprocess.check_call(['clang++','-O3','-std=c++17',here/'gap.cpp','-o',tool])
        report['clearances']=run(tool,apply)
    (here/'patch.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    C=report['clearances']
    A=report['affected']
    F=report['faces']
    n=C['neck_skin']['neck']
    baseline=json.loads((here/'gap.json').read_text())
    names=dict(neck_skin='颈部肤色至翻领',skirt_neck='领口交界至翻领',
               collar_tie='颈部及交界至领下系带',knot='颈部及交界至领带结',tie='颈部及交界至领带')
    rows='\n'.join(f"| {label} | {baseline[k]['distance_BU']:.8f} | {C[k]['distance_BU']:.8f} | {C[k]['strict_crossings']} |"
                   for k,label in names.items())
    (here/'patch.md').write_text(f"""# 颈部补片复测

[补片](../neck/patch.npz) SHA-256 为 `{report['patch_sha256']}`。本表复核该补片作用于 C26B 正式网格的结果。[详细记录](patch.json)保留补片散列、间距最近点和上颈截面。

局部坐标按宿主矩阵转换后，与每一个补片世界坐标完全一致。{A['vertices']:,} 个顶点涉及 {A['triangles']:,} 个三角面，全部使用 `{A['material']}`。最低改动高程为 {A['min_z']:.7f} BU，领口交界材料最高点为 {A['highest_transition_z']:.7f} BU。受影响区域原有零面积面 {F['old_zero']} 个，新增零面积面 {F['new_zero']} 个，与原三角面法向夹角超过 90° 的面 {F['same_faces_over_90deg']} 个。

| 区域 | C26B 间距，BU | 补片后间距，BU | 补片后严格穿越对数 |
|---|---:|---:|---:|
{rows}

颈肤与双侧翻领的最近点位于颈部 ({n[0]:.6f}, {n[1]:.6f}, {n[2]:.6f})。当前间距限于中性 A-Pose，未来绑定后还需按动作检查。
""")
