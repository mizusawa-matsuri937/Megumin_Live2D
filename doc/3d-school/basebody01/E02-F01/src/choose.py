"""Compose only reviewed zones. Base stance, ankle height and leg length stay fixed."""
from combine import *
from pathlib import Path
def digest(a):return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()
def convert(s):
 i='LR'.index(s)
 d=np.load(W/('fit'+s+'.npz'))
 surf=np.load(S/'sole.npz')[s]
 t=np.load(T/('silk'+s+'.npz'))
 lateral=np.load(P/'team/06-contact/lateral.npz')[s]
 web=np.load(P/'team/05-topology/web_locked.npz')[s]
 crest=np.load(T/'crest.npz')[s]
 heel=surf-np.load(S/'satin.npz')[s]
 base_trial=(d['v']+(surf-heel)+t['delta']+lateral).astype('f')
 fine=np.load(W/('fine'+s+'.npz'));assert np.max(np.abs(base_trial-fine['v']))<2e-8
 assert np.array_equal(fine['uvw'],t['uvw'])
 for patch in (lateral,web,heel):
  assert patch.shape==base_trial.shape and np.isfinite(patch).all()
 assert not np.any(np.logical_and(np.any(web!=0,axis=1),np.any((lateral!=0)|(heel!=0),axis=1)))
 v=(fine['v']+web+heel+crest).astype('f')
 assert v[:,2].min()>.01799995 and np.isfinite(v).all()
 v[v[:,2]<.01800001,2]=.018
 # Preserve right-to-left point correspondence from E02 rather than mirroring the stance.
 g=base[i]
 v0=g['v'];f=g['f']
 def fn(p):
  a,b,c=p[f].astype(float).transpose(1,0,2);return unit(np.cross(b-a,c-a))
 facing=np.einsum('ij,ij->i',fn(v),fn(v0))
 assert facing.min()>0 and np.array_equal(v0[v0[:,2]>.3],v[v0[:,2]>.3])
 rec={'input':{n:digest(a)for n,a in [('fit',d['v']),('surface',surf),('digits',t['delta']),('support',lateral),('web',web),('crest',crest)]},
      'min_dot':float(facing.min()),'reversed':int(sum(facing<=0)),'xyz':digest(v),'uvw':digest(t['uvw']),'nail':digest(t['nail'])}
 dest=W/('selected'+s+'.npz')
 np.savez_compressed(dest,v=v,nail=t['nail'],uvw=t['uvw'])
 print(s,rec['xyz'],rec['min_dot'])
 return rec
if __name__=='__main__':
 assert not (P/'model/Megumin_BaseBody_E02_F01.blend').exists()
 (P/'records/selection.json').write_text(json.dumps({s:convert(s) for s in 'LR'},indent=1)+'\n')
