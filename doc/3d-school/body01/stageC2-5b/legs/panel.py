"""Orthographic inspection of the central gap before and after underfold."""
import json,numpy as np
from surface import D
from proof import render
def panel(data,fold,cloth):
    p,t,ids,w=(data[k] for k in ['v','t','ids','p'])
    pal=json.loads((D.parent/'materials'/'realtime.json').read_text())
    def paint(k):
        v=pal['skin' if k=='leg' else k]['color']
        return [int(v[i:i+2],16) for i in [1,3,5]]
    slot=np.full(5173784,-1,'i');slot[cloth['ids']]=cloth['zone']
    sel=(w[:,2]>.499)&(w[:,2]<.637)&(w[:,0]>.025)&(abs(w[:,1])<.101)
    cc=np.array([paint(k) for k in cloth['keys']],np.uint8)[slot[ids[sel]]]
    fc=np.array([paint(k) for k in ['skirt','hem','skirt_inner']],np.uint8)[fold['zone']]
    v=np.concatenate((p,fold['verts']))
    t0=t[sel]
    t1=np.concatenate((t0,fold['faces']+len(p)))
    groups=[('open',t0,cc),('closed',t1,np.concatenate((cc,fc))),('visible',t1,np.concatenate((cc,np.zeros_like(fc)+[30,190,142])))]
    for name,mesh,color in groups:
        render(name,v,mesh,color,views=(0,-32,-45,-60),width=460,height=446,scale=4380,diff=.72,center=(.073,.006,.562))
        render('rake_'+name,v,mesh,color,views=((-32,-14),(-43,13),(-60,-23)),width=464,height=390,scale=3800,diff=.72,center=(.073,.006,.562))
    render('pleat_only',fold['verts'],fold['faces'],fc,views=(0,-45,-90,180),width=270,height=490,scale=7880,diff=.69,center=(.075,.006,.565))
