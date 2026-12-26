"""Read-only comparison against a separately produced cloth assignment."""
import json,numpy as np
from surface import D
from proof import render

def render_join(host):
    a=np.load(D.parent/'cloth'/'regions.npz');h=np.load(D/'regions.npz')
    s=np.load(host);p=s['verts'];t=s['faces'];zone=s['zone']
    cloth_keys=a['keys'].tolist();orig=a['ids'][a['zone']==cloth_keys.index('leg')]
    assert np.array_equal(np.sort(orig),h['ids'])
    cols=json.loads((D.parent/'materials'/'realtime.json').read_text())
    def paint(v):
        return [int(v[i:i+2],16) for i in [1,3,5]]
    cc=np.zeros((len(t),3),np.uint8)+156
    for file in [a,h]:
        for i,k in enumerate(file['keys']):
            if k=='leg':continue
            if k in cols:rgb=paint(cols[k]['color'])
            elif k=='skin':rgb=[248,205,178]
            else:rgb=[99,90,104]
            cc[file['ids'][file['zone']==i]]=rgb
    m=(zone==0)&(p[t[:,0],2]<.705)
    render('seams',p,t[m],cc[m],views=(0,180,45,-45),width=444,height=770,scale=1020,diff=.75,center=(.002,0,.35))
    pl=np.load(D/'pleat.npz')
    pl_colors=np.array([paint(cols[key]['color']) for key in ['skirt','hem','skirt_inner']],dtype=np.uint8)
    pl_v=np.concatenate((p,pl['verts']))
    pl_t=np.concatenate((t[m],pl['faces']+len(p)))
    pl_c=np.concatenate((cc[m],pl_colors[pl['zone']]))
    render('joined',pl_v,pl_t,pl_c,views=(0,180,45,-45),width=444,height=770,scale=1020,diff=.75,center=(.002,0,.35))
    cc[h['ids']]=[26,204,160]
    m=(zone==0)&(p[t[:,0],2]<.676)&(p[t[:,0],2]>.301)
    render('overlay',p,t[m],cc[m],views=(0,38,-32),width=565,height=520,scale=1870,diff=.65,center=(.02,0,.542))
    render('overlay_rear',p,t[m],cc[m],views=(135,180,-139),width=565,height=520,scale=1870,diff=.65,center=(.02,0,.542))
    
