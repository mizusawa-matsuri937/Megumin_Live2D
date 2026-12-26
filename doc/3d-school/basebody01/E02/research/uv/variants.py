"""在完全相同的 3D 几何上，仅改变趾部分缝，比较局部 UV 结果。"""
from pathlib import Path
import sys,json
import numpy as np

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
sys.path.insert(0,str(ROOT/'src'))
from body_uv import islands,boundary,flatten,tensor_stats,describe,crossings,place


def run():
    z=np.load(ROOT/'work'/'cage.npz')
    v=z['v'].astype(float)
    f,parent,base_q=z['f'],z['parent'],z['base_q']
    stored=np.load(OUT/'body.npz')['uv']
    result={}
    for mode in ('joined','long','T'):
        all_toes=[]
        charts=[]
        for name,idx,p,t in islands(v,f,parent,base_q,mode):
            if not ('Toe' in name or 'Dorsal' in name or 'Sole' in name):
                continue
            b=boundary(len(p),t)
            uv,_=flatten(p,t,b,steps=40)
            r,k,a=tensor_stats(p,t,uv)
            if mode=='T':
                assert np.allclose(place(name,p,uv)[t],stored[idx],atol=2e-7,rtol=0)
            charts.append(dict(chart=name,count=len(idx),self_contacts=crossings(uv[b]),
                nonpositive=int((r<=0).sum())))
            is_toe=(parent[idx]-1040)%2752>=1440
            assert ((parent[idx]-1040)%2752<1900).all()
            all_toes.append(np.stack([r[is_toe],k[is_toe],a[is_toe]],axis=0))
        toe=describe(*np.concatenate(all_toes,axis=1))
        assert toe['triangles']==29440
        result[mode]=dict(foot_charts=charts,toes=toe)
        print(mode,len(charts),'foot charts',
            sum(r['self_contacts'] for r in charts),'boundary contacts',
            'toe anisotropy max',toe['anisotropy']['max'],'rms',toe['area_rms_error'])
    (OUT/'variants.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    run()
