"""Build browser approximations for the existing four directional lights and hemispheric ambient."""
from pathlib import Path
import sys,json
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from palette import PALETTE
upper=json.loads((D.parents[1]/'stageC2-5/material/realtime.json').read_text())
tones={
  'skirt':'F6C9CF','skirt_inner':'CA90A3','hem':'72524D',
  'coat':'4F484D','lining':'903A40','motif':'EB8746','motif_dark':'BB673B',
  'skin':'EFBCAA','stocking':'584957','wrap':'F5F2F5','wrap_edge':'DED9E9','shorts':'37303D',
  'boot':'74563F','boot_cuff':'826245','boot_inner':'493326','lace':'402C22','sole':'3B291F',
  'belt':'73564C','belt_edge':'583B36','belt_hole':'362227','buckle':'CBC4CE','buckle_dark':'84768E'
}
assert tones.keys()==PALETTE.keys()
data={}
for k,v in tones.items():
    _,_,_,_,rough,spec,_,_,metal,_,_=PALETTE[k]
    fill=.025
    if k=='skin':
        rough=.76;spec=.105;fill=.05
    if k=='lining':fill=.065
    if k=='buckle':rough=.40;metal=.28;spec=.26;fill=.145
    if k=='buckle_dark':rough=.46;metal=.38;spec=.24;fill=.155
    data[k]=dict(color='#'+v,roughness=rough,metalness=metal,specularIntensity=round(2*spec,4),emissive='#'+v,emissiveIntensity=fill)
data['coat']=upper['coat'];data['skirt']=upper['shirt']
s=json.dumps(data,indent=2)+'\n'
out=D/'realtime.json'
if out.exists():assert out.read_text()==s
else:out.write_text(s)
print('Three.js palettes',len(data),'coat and shirt matched to C25.')

