"""Recreate only preproduction coordinate arrays, compare their original checksums."""
from pathlib import Path
import hashlib, importlib, json, sys
import numpy as np
here=Path(__file__).resolve().parent
E=here.parents[2]
D=np.load(E/'work/hand.npz')
H,G=D['H'],D['G']
def recipe(tag):
    family='prototype' if tag in ('trial1','tuned1') else 'prefit'
    m=importlib.reload(importlib.import_module(family))
    m.ANG[:]=np.array([[42,58,59,45],[67,80,86,90],[50,54,55,53]])
    m.WIDTH[1]+=.018 if family=='prototype' else .002
    m.WIDTH[2]+=.010 if family=='prototype' else -.006
    m.CENTER[:]=[-.081,-.015,.326]
    m.AXIS[:]=[.045,1.,-.18]
    m.PIV[:]=[-.030,.081,.437]
    m.U[:]=[-.27,.79,.57]
    m.TH=69.
    m.RADIUS=.0435
    if tag=='tuned2':
        m.IP_AXIS=[-.11,-.76,.63]
        m.TIP=21.
    if tag.startswith('tuned'):
        initial=np.r_[m.ANG.ravel(),m.CENTER[[0,2]],m.AXIS[[0,2]],m.PIV,m.TH,m.U[[0,2]],m.RADIUS]
        scales=np.array([7.,7.,7.,7.,8.,8.,8.,8.,6.,6.,6.,6.,.006,.007,.05,.06,.005,.003,.009,4.,.04,.05,.003])
        if tag=='tuned3':
            initial=np.r_[initial,m.TIP]
            scales=np.r_[scales,5.]
        raw=initial+np.load(here/('optimized'+tag[-1]+'.npy'))*scales
        m.ANG[:]=raw[:12].reshape(3,4)
        m.CENTER[[0,2]]=raw[12:14]
        m.AXIS[[0,2]]=raw[14:16]
        m.PIV[:]=raw[16:19]
        m.TH=raw[19]
        m.U[[0,2]]=raw[20:22]
        m.RADIUS=raw[22]
        if tag=='tuned3':m.TIP=raw[23]
    return m

if __name__=='__main__':
    for tag in ('trial1','tuned1','tuned2','tuned3'):
        m=recipe(tag)
        h,g,info=m.deform(H,G,'rod')
        report=json.loads((here/(tag+'_rod.json')).read_text())
        for k,v in [('H',h),('G',g)]:
            same=hashlib.sha256(v.tobytes()).hexdigest()==report['per_pose'][k]['native_float32_sha256']
            print(tag,k,'matches fixed test',same)
            assert same
