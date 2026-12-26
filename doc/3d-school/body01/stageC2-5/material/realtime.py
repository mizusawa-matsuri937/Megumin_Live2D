"""Approximate C2-4 Three.js controls for the locked Cycles material trial."""
import json
from pathlib import Path
D=Path(__file__).resolve().parent
source=json.loads((D/'swatches.json').read_text())['settings']
# Balanced for the existing C24 hemispheric light, without HDRI reflections.
# The real-time metal needs a lower metalness and wider highlights to stay readable.
nominal={
 'shirt':'F6C9CF','collar':'F6C9D0','collar_inner':'C798A6',
 'tie':'AC3836','stripe':'F09B77','shawl':'F2BF77','shawl_fold':'DAA462',
 'braid':'BD3C61','braid_alt':'B2375A','ribbon':'BC3C61','coat':'4F484D',
 'gold':'E4B367','gold_rim':'AD793D'
}
assert nominal.keys()==source.keys()
def material(k):
    _,hexcode,gain,fill,r,s,sheen,diff,m=source[k]
    if k=='gold':m,r,s,fill=.27,.40,.37,.15
    elif k=='gold_rim':m,r,s,fill=.42,.43,.42,.18
    else:
        fill=.025
        # Specular IOR Level 0.5 gives default F0; 1.0 in Three's Physical.
        s*=2.
    col='#'+nominal[k]
    return dict(color=col,roughness=round(r,4),metalness=round(m,4),
                specularIntensity=round(s,4),emissive=col,emissiveIntensity=round(fill,4))
data={k:material(k) for k in source}
out=D/'realtime.json'
text=json.dumps(data,ensure_ascii=False,indent=2)+'\n'
if out.exists():assert out.read_text()==text
else:out.write_text(text)
print('realtime materials',len(data))

