"""Smooth the transition near the lateral tangency without changing the nape."""
import sculpt as s,numpy as np,json
v=s.sculpt(s.V,falloff=(88.,151.))
mask=np.any(s.V!=v,axis=1)
q={'geometry':s.check(v),'profiles':s.measure(v)}
Mesh=s.mesh_type();sh=np.load(s.W/'shirt_eval.npz')
m=Mesh(v,s.F)
q['complete_patch']={'self':m.check(m,ignore_shared=True,overlap_only=True),'shirt':m.check(Mesh(sh['v'],sh['f']))}
np.savez_compressed(s.HERE/'fair.npz',ids=s.IDS[mask],old=s.V[mask],new=v[mask],faces=s.d['faces'][mask[s.F].any(1)])
(s.HERE/'fair.json').write_text(json.dumps(q,indent=1))
print(q['complete_patch'],q['geometry']['z'],q['profiles']['r120'])
