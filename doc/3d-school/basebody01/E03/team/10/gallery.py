"""Build E03 offline viewer items from verified local route evidence."""
import sys
sys.dont_write_bytecode=True
from common import *
from PIL import Image
from xml.etree import ElementTree as ET
NAMES={'A_LBS':'A · 线性窄带','A_DQ':'A · 保体积窄带','B_Cage':'B · 设计笼','C_DQ':'C · 内外分区','B2_Cage':'B2 · 单宽设计笼','C2_DQ':'C2 · 单宽直接','C3_DQ':'C3 · 双宽直接'}
ORDER=['C3_DQ','C2_DQ','A_LBS','A_DQ','B_Cage','B2_Cage','C_DQ']
def make(verify):
    gallery=[]
    path='team/10/'
    checks=[]
    records=json.loads((HERE/'renders_all.json').read_text()) if verify else []
    metrics=json.loads((HERE/'routes.json').read_text())
    for part in SAMPLES:
        deg=SAMPLES[part][-2]
        key='a'+str(deg)
        name='左肘' if part=='elbow' else '左膝'
        q=metrics[part]['C3_DQ']['cases'][key]
        orig=metrics[part]['A_DQ']['cases'][key]
        frames=[]
        for view,label,angle in [('side','沿铰链轴',0),('oblique','斜侧 30°',30)]:
            sign=-1 if part=='elbow' else 1
            cameras=[]
            for mode in ORDER:
                file=f'images/{part}_{deg}_{mode}_{view}.png'
                if verify:
                    rec=next(d for d in records if d['file']==file)
                    v=np.load(HERE/f'{part}_{mode}.npz')[key]
                    assert rec['geometry_sha256']==hashlib.sha256(v).hexdigest()
                    assert rec['png_sha256']==hashlib.sha256((HERE/file).read_bytes()).hexdigest()
                    with Image.open(HERE/file) as im:
                        assert im.size==(1024,1024)
                        im.verify()
                    cameras.append((rec['camera'],rec['ortho_scale'],rec['samples'],rec['seed']))
                frames.append(dict(src=path+file,angle=(sign*angle)%360,label=label,variant=NAMES[mode],pair=f'{part}_{deg}_{view}',mode='clay'))
            if verify:
                assert all(c==cameras[0] for c in cameras)
                checks.append(dict(part=part,view=view,matched_poses=len(cameras),camera_matches=True))
        links=[dict(title='局部测量',href=path+'routes.json'),dict(title='技术说明',href=path+'README.md'),dict(title='C3 试件',href=path+f'local_{part}_C3_DQ.blend'),dict(title='B2 试件',href=path+f'local_{part}_B2_Cage.blend')]
        note=(f'N01 {name}局部白模，Blender 5.3 Cycles 同机位压力试验。A 保体积窄带发生 {orig["self_intersections"]} 对自交。推荐 C3，内弯间隙比 C2 小，未检出自交，局部封口体积保留 {100+q["signed_volume_pct"]:.2f}%。最短边仍压到原长的 {100*q["edge_ratio"]["min"]:.1f}%。')
        gallery.append(dict(id='C_'+part,group='compare',title=f'{name} {deg}° · 蒙皮对照',note=note,frames=frames,links=links,defaultView='pair',defaultIndex=0))
        visual=f'images/diagnostic_{part}'
        if verify:
            with Image.open(HERE/(visual+'.png')) as im: im.verify()
            ET.parse(HERE/(visual+'.svg'))
        gallery.append(dict(id='T_'+part,group='tech',title=f'{name} {deg}° · 控制笼与截面',
            note='由 Blender 局部求值顶点直接投影。左图显示 C3 远端权重，中图来自 B2 设计源四边面，右图为真实面片与铰链截面的交线。三图按同一局部尺度绘制。原始补片采用不同的截取长度。',
            frames=[dict(src=path+visual+'.png',angle=0,label='铰链平面',variant='C2 / C3',pair='section_'+part,mode='section')],
            links=[dict(title='矢量原图',href=path+visual+'.svg'),*links]))
    if verify:
        projects=json.loads((HERE/'local_projects.json').read_text())
        for p in projects:
            assert p['sha256']==hashlib.sha256((HERE/p['model']).read_bytes()).hexdigest()
        assert len(projects)==14 and len(records)==28
        assert len({f['src'] for i in gallery for f in i['frames']})==30
        assert all((HERE.parents[1]/l['href']).is_file() for i in gallery for l in i['links'])
        out('gallery.json',gallery)
        out('checks.json',dict(verified_rendered_png=len(records),verified_local_blends=len(projects),technical_diagrams=2,matching_camera=checks,peak_render_mib=max(m['process_peak_mib'] for m in records),frame_vs_qa_max_BU=max(max(p['frame_vs_benchmark_max_BU']) for p in projects)))
    else:out('gallery_preview.json',gallery)
if __name__=='__main__':make('--preview' not in sys.argv)
