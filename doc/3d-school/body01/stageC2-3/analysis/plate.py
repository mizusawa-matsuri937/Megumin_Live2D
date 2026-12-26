"""Native path plot of the H02 GLB's actual section loops, with common scales."""
from check import D,A,Cuts,np,json,read
from draw_sections import Plot,ink,muted,red,blue,outline,subprocess
from gaps import distance
def main():
    _,t,_,p,tr,_=read()
    geom=Cuts(p+tr,t)
    s=json.loads((D/'sections.json').read_text())
    L=s['length_BU']
    gaps=json.loads((D/'gaps.json').read_text())
    art=Plot('sections',2028,1630,'H02   右手指缝与腕部','Tripo 首件    /    GLB 原始网格截面')
    art.label(56,160,'自中指尖向腕部取样，腕部最窄带中线为 100% 手长。从腕端看向指尖，图下为手背，图右为拇指侧。',28)
    output={}
    names=['小指','无名指','中指','食指','拇指']
    for i,ratio in enumerate([.324,.442,1.]):
        top=[211,664,1199][i]
        ycenter=[375,874,1377][i]
        z=geom.z0+ratio*L
        loops=sorted(geom.horizontal(z),key=lambda a:a[:,0].mean())
        assert len(loops)==[4,5,1][i]
        art.box(56,top,1916,[432,512,348][i])
        xorigin=[1114,1114,523][i]
        scale=[3120,3120,1870][i]
        pos=lambda y,x:(xorigin+scale*y,ycenter+scale*(x-[.021,.012,.003][i]))
        art.paths(loops,pos,[89,top+6,1829,[419,487,331][i]],3)
        art.label(93,top+69,'%.1f%%'%(ratio*100),46,ink,True)
        art.label(93,top+129,'Z %.5f'%z,25,muted)
        if i==2:
            art.label(734,top+80,'腕宽 × 腕厚',32,ink,True)
            art.label(734,top+150,'%.5f × %.5f BU'%tuple(s['wrist_yx_widths_BU']),36,outline,True)
            art.label(734,top+222,'假设手长为 0.0925 BU，等比换算后约为 %.5f × %.5f BU。'%tuple(s['equivalent_wrist_yx_at_00925_BU']),29,ink)
            art.label(734,top+284,'前臂预留约 %.5f BU。此处仅作尺度核算，尚未试装。'%s['equivalent_arm_at_00925_BU'],28,muted)
            break
        report=[]
        for j,q in enumerate(loops):
            m=.5*(q.min(0)+q.max(0))
            x,y=pos(*m)
            if i==1 and j==4:
                art.label(x,y+75,names[j],27,outline,True,.5)
            else:
                art.label(x,y,names[j],28,outline,True,.5)
            report.append(dict(label=names[j],min_YX=q.min(0).tolist(),max_YX=q.max(0).tolist()))
        output[str(ratio)]=dict(z=z,loops=report)
        if i==0:
            text='  /  '.join('%.2f%%'%(e['over_hand_length']*100) for e in gaps['0.324']['adjacent_pairs'])
            art.label(1612,top+98,'四个长指截面',30,red,True)
            art.label(1612,top+158,'拇指尖尚未进入切面。',25,muted)
            art.label(93,top+362,'截面中的最近距离',30,ink,True)
            art.label(419,top+362,text,35,red,True)
            art.label(1136,top+362,'从小指到食指，依次为相邻两指的净距占手长比例。',27,muted)
        else:
            art.label(93,top+218,'五个独立闭环',29,red,True)
            art.label(93,top+443,'此处已切到拇指尖。继续向腕部移动，无名指与中指最先连通，位置约在 44.91% 手长。',29,ink,True)
    art.label(56,1592,'前两幅同尺度，腕部单独缩放。图中距离仅描述所测高度，指根接近处更窄。截面已通过共享边逐段闭合检查。',26,muted)
    (D/'cut_evidence.json').write_text(json.dumps(output,indent=2,ensure_ascii=False)+'\n')
    # Reuse the read-only chart renderer while placing its output in this analysis directory.
    source=(A/'plot.swift').read_text().replace('URL(fileURLWithPath:#filePath).deletingLastPathComponent()', 'URL(fileURLWithPath:FileManager.default.currentDirectoryPath)')
    assert '#filePath' not in source
    subprocess.run(['swift','-e',source],input=json.dumps([art.data]).encode(),check=True,cwd=D)
if __name__=='__main__':main()

