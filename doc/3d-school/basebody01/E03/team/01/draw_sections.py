"""True mesh/plane intersections on 04's local Blender evaluated coordinates.

Position is in BU. Face IDs refer to the original "faces" row in work/*.npz.
Separately computes the sleeve crown rise over Y=.084 .. .155 in X=.032.
"""
from plates import *
from hashlib import sha256
import numpy as np

P=HERE.parents[1]
S=HERE.parent/'04'
PLANE=.032
def segments(p,f,ids):
    h=p[:,0]-PLANE
    take=(h[f].min(1)<0)&(h[f].max(1)>=0)
    cut=f[take]
    tri,j=np.where((h[cut]<0)!=(h[cut[:,[1,2,0]]]<0))
    a=cut[tri,j]; b=cut[tri,(j+1)%3]
    t=h[a]/(h[a]-h[b])
    pts=(p[a]+t[:,None]*(p[b]-p[a])).reshape(-1,2,3)
    assert len(pts)==int(take.sum()) and abs(pts[:,:,0]-PLANE).max()<1e-11
    return pts[:,:,1:],ids[take]
def samples(lines):
    ys=np.linspace(.084,.155,711)
    heights=[]
    for y in ys:
        seg=lines[(lines[:,:,0].min(1)<y)&(lines[:,:,0].max(1)>=y)]
        s=seg[:,0];u=seg[:,1]-s
        z=s[:,1]+u[:,1]*(y-s[:,0])/u[:,0]
        heights.append(float(max(z)))
    z=np.array(heights)
    return dict(start=ys[0],end=ys[-1],count=len(ys),min_z=float(z.min()),min_y=float(ys[z.argmin()]),
        end_z=float(z[-1]),rise_BU=float(z[-1]-z.min()),series=np.column_stack((ys,z)))
def draw_cut(seg,bounds,c,width,yrange,zrange):
    x,y,w,h=bounds
    scale=min(w/(yrange[1]-yrange[0]),h/(zrange[1]-zrange[0]))
    def pos(p):return ((p[0]-yrange[0])*scale+x,y+h-(p[1]-zrange[0])*scale)
    lo=np.array([yrange[0],zrange[0]]); hi=np.array([yrange[1],zrange[1]])
    keep=((seg.min(axis=1)<hi)&(seg.max(axis=1)>lo)).all(axis=1)
    for a,b in seg[keep]:
        u=b-a
        uv=np.where(u==0.,1.e-30,u)
        t=np.stack([(lo-a)/uv,(hi-a)/uv])
        f0=max(0.,float(t.min(0).max()));f1=min(1.,float(t.max(0).min()))
        if f0<f1:
            p=pos(a+u*f0); q=pos(a+u*f1)
            line(*p,*q,c,width)
            dot(*p,width*.48,c);dot(*q,width*.48,c)
    return scale

def sections():
    source={'skin':P/'work/shoulder.npz','shirt':P/'work/shirt_eval.npz'}
    refs={k:np.load(path) for k,path in source.items()}
    report=json.loads((S/'verification.json').read_text())
    table={(r['case'],r['key']):r for r in report['rows'] if r['side']=='L'}
    header('左臂侧抬 90° 的肩袖截面',7,'SECTION   /   X = 0.032 BU','04 组 Blender 局部试件    ·    真实三角面与同一纵向平面相交')
    rec={}; extracts={}
    for i,(case,title) in enumerate(zip('ABCE',['单向梯度','锁骨与肩胛','腋窝权重修正','追加肩峰修正'])):
        path=S/'cache'/(case+'_side90.npz')
        source[case]=path
        values=np.load(path)
        info={}
        x=48+i*511
        rect(x,148,490,742,paper,22)
        label(x+31,204,case,31,red,True,'l',True)
        label(x+84,204,title,25,ink,True)
        line(x+34,248,x+452,248,faint)
        for j in range(9):
            line(x+34+j*52,288,x+34+j*52,674,faint,1.2)
            line(x+34,288+j*48,x+452,288+j*48,faint,1.2)
        for key,col in [('skin',teal),('shirt',red)]:
            v=values[key].astype('d');ref=refs[key]
            assert v.shape==ref['v'].shape
            lines,ids=segments(v,ref['f'],ref['faces'])
            mask=lines[:,:,0].max(1)>=0
            lines,ids=lines[mask],ids[mask]
            extracts[case+'_'+key+'_segments']=lines
            extracts[case+'_'+key+'_faces']=ids
            info[key+'_segments']=len(lines)
            scale=draw_cut(lines,(x+34,282,420,396),col,2.7 if key=='skin' else 1.8,(.035,.195),(.790,.940))
            if key=='shirt':
                result=samples(lines)
                extracts[case+'_envelope']=result.pop('series')
                info['sleeve']=result
        test=table[case,'side90'];neutral=table[case,'start']
        info['area_reference_BU2']=neutral['skin']['shaft_sections_BU2'][1]
        info['area_BU2']=test['skin']['shaft_sections_BU2'][1]
        info['delta_area_relative']=info['area_BU2']/info['area_reference_BU2']-1
        info['contact_pairs_3D']=test['contact']['contacts']
        info['self_3D']=[test[key]['self_contacts']for key in ('skin','shirt')]
        info['scale_px_per_BU']=scale
        line(x+33,709,x+452,709,faint)
        label(x+34,751,'衣身相交面对应数',20,soft)
        label(x+448,751,str(info['contact_pairs_3D']),25,red if info['contact_pairs_3D'] else teal,True,'r',True)
        label(x+34,803,'上臂截面积变化',20,soft)
        label(x+448,803,f"{100*info['delta_area_relative']:+.2f}%",25,ink,True,'r',True)
        label(x+34,850,'袖山回升量',20,soft)
        label(x+448,850,f"{info['sleeve']['rise_BU']:.6f} BU",22,ink,True,'r',True)
        rec[case]=info
    rect(48,911,1067,479,paper,22)
    rect(1135,911,937,479,paper,22)
    label(85,967,'袖山外缘放大',25,ink,True)
    label(1075,965,'同一比例尺   /   沿 +Y 向外',20,soft,False,'r')
    for i,(case,c) in enumerate([('C',ochre),('E',teal)]):
        label(86+i*257,1023,case+'   '+('权重修正' if i==0 else '肩峰修正'),21,c,True)
        points=extracts[case+'_envelope']
        seg=np.stack([points[:-1],points[1:]],axis=1)
        draw_cut(seg,(97,1055,961,242),c,4,(.084,.155),(.913,.930))
    for x,t in [(95,'0.084'),(577,'0.1195'),(1057,'0.155')]:
        line(x,1300,x,1312,muted)
        label(x,1332,t,19,soft,False,'m',True)
    line(95,1300,1057,1300,muted,1)
    label(1171,968,'如何阅读',25,ink,True)
    for x,c,t in [(1461,teal,'连续身体'),(1654,red,'上衣内外表面')]:
        line(x,967,x+38,967,c,4);label(x+51,968,t,20,soft)
    for i,t in enumerate(['上方四幅取相同切面和比例。相交数统计左肩局部的三维三角面。',
      '截面积另沿上臂轴向外 0.0783 BU 垂直取样，与中性位比较。',
      '袖山回升量取 Y 为 0.084 至 0.155 的外缘末点高度减去最低高度。',
      'C 和 E 的袖山形状不同，且两者的上臂截面积都大于中性位。',
      '单处截面反映局部形变，不能推断整段体积或连续运动质量。']):
        label(1172,1043+i*66,t,21,ink if i==3 else soft,i==3)
    label(49,1442,'截面前方为 +X，右方为角色左侧 +Y，向上为 +Z。',20,soft)
    label(2070,1442,'数据来源    team/04/cache/*_side90.npz    ·    04/verification.json',20,soft,False,'r')
    save('sections',False)
    np.savez_compressed(HERE/'sections.npz',**extracts)
    source['measurements']=S/'verification.json'
    out={'X':PLANE,'sample':'left arm side abduction 90°','rows':rec,
        'inputs':{p.name:sha256(p.read_bytes()).hexdigest() for p in source.values()}}
    (HERE/'sections.json').write_text(json.dumps(out,ensure_ascii=False,indent=1)+'\n')
    print([(k,d['sleeve']['rise_BU'],d['delta_area_relative']) for k,d in rec.items()])

if __name__=='__main__':sections()
