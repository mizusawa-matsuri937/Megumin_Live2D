"""Render projected local shoulder weight values on the original N01 triangle patch."""
from plates import *
from ortho import render,rgb,lut
import numpy as np
from hashlib import sha256
import sys
P=HERE.parents[1]
SH=HERE.parent/'04'
sys.path.insert(0,str(SH))
import shoulder

def load_patch(side):
    d=np.load(P/'work/shoulder.npz');v=d['v'];f=d['f']
    keep=(v[:,1]*(1. if side=='L' else -1.)>.012)&(v[:,2]>.752)&(v[:,2]<.935)
    sel=keep[f].all(axis=1)
    ids,ix=np.unique(f[sel],return_inverse=True)
    return v[ids].astype(float),ix.reshape(-1,3).astype('i'),d['ids'][ids],d['faces'][sel]
values=['#233050','#245f98','#2d9899','#81cba4','#ffe195','#f1814c','#b42742']
deltas=['#155494','#69aed8','#c7e5ed','#e9e6dc','#efc17a','#df7147','#a3273c']

def legend(x,y,w,colors,ticks):
    ramp=lut(colors,256)
    for i,c in enumerate(ramp):
        rect(x+i*w/256,y,w/256+1,15,'#%02x%02x%02x'%tuple(c.astype(int)))
    for i,t in enumerate(ticks):
        label(x+i*w/(len(ticks)-1),y+40,t,18,soft,False,'m',True)

def field():
    header('肩部蒙皮与修正区域',6,'SHOULDER   /   WEIGHTS','N01 左肩原三角面    ·    04 组局部权重函数    ·    无材质光照')
    rec={}
    for side in 'RL':
        v,f,ids,faces=load_patch(side)
        arm='upper_arm.'+side
        analytic=shoulder.analytic(v,side)[arm]
        weights=shoulder.weights(v,side)
        basic=shoulder.basic(v,side)[arm]
        actual=weights[arm]
        diff=actual-analytic
        err=float(np.abs(sum(weights.values())-1).max())
        assert err<1e-10 and all(a.min()>=0 and a.max()<=1 for a in weights.values())
        rec[side]={'vertices':len(v),'triangles':len(f),'max_sum_error':err,
            'max_point_delta':float(abs(diff).max()),'max_delta_original_id':int(ids[np.argmax(abs(diff))]),
            'significant_delta_gt_1e-6':int((abs(diff)>1.e-6).sum()),
            'original_ids_sha256':sha256(ids).hexdigest(),'original_triangle_ids_sha256':sha256(faces).hexdigest(),
            'global_ranges':{k:[float(a.min()),float(a.max())] for k,a in weights.items()}}
    views=[
        ('A   横向渐变',basic,0),
        ('B   四骨分配',analytic,0),
        ('C   四骨加局部修正',actual,0),
        ('锁骨  /  clavicle.L',weights['clavicle.L'],0),
        ('肩胛  /  scapula.L',weights['scapula.L'],180),
        ('上臂变化量  /  C 减 B',diff,0)]
    scale=max(.18,float(np.ceil(abs(diff).max()*100)/100))
    rec['projections']=[]
    for i,(title,field,yaw) in enumerate(views):
        x=48+i%3*681;y=148+i//3*552
        rect(x,y,660,532,paper,21)
        label(x+32,y+48,title,25,ink,True)
        label(x+622,y+48,'后视' if yaw else '正视',19,soft,False,'r')
        line(x+33,y+84,x+627,y+84,faint)
        rec['projections'].append(render((x+30,y+97,600,418),v,f,yaw=yaw,wire=0.,scalar=field,
                        levels=(deltas if i==5 else values),scalar_range=((-scale,scale) if i==5 else (0.,1.)),
                        center=(.034,.077,.86),scale=2925,shade=False))
    rect(48,1250,2022,136,paper,20)
    label(85,1297,'单骨权重',22,ink,True)
    legend(236,1285,742,values,['0','0.25','0.50','0.75','1.00'])
    label(1099,1297,'修正增减',22,ink,True)
    legend(1260,1285,731,deltas,[f'{j:+.2f}' if j else '0' for j in np.linspace(-scale,scale,5)])
    label(84,1359,'前三图均显示左上臂。采用同机位、同范围和同色标。',19,soft)
    label(1099,1359,f'左肩 {len(v):,} 个采样点。上臂权重最大绝对变化 {abs(diff).max():.4f}。',19,soft)
    label(49,1441,'局部模型权重。整身绑定还要叠加颈部和前臂的分配。',20,soft)
    label(2070,1441,'数据来源    work/shoulder.npz  ·  team/04/shoulder.py  ·  band.npy',20,soft,False,'r')
    save('shoulder',False)
    rec['inputs']={x.name:sha256(x.read_bytes()).hexdigest() for x in [P/'work/shoulder.npz',SH/'shoulder.py',SH/'band.npy']}
    (HERE/'shoulder_fields.json').write_text(json.dumps(rec,indent=1,ensure_ascii=False)+'\n')

if __name__=='__main__':field()
