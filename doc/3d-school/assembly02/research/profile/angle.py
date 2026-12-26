"""Check the exact camera matching the supplied screenshot against the two assemblies."""
from axis import *
def read(p):return json.loads(p.read_text())
def main():
 sc=read(Q/'registration.json'); reg=sc['alignments'][0]
 assert reg['id']=='l105'
 old=next(s for s in read(O/'records/shots.json') if s['id']=='l105')
 close=next(s for s in read(A/'records/baseline_shots.json') if s['id']=='rearL')
 m,b=np.array(old['m']),np.array(close['m'])
 assert np.allclose(m[:3,:3],b[:3,:3],atol=1e-7)
 k=reg['camera_ppbu']
 x,y=reg['center_to_a01_px']
 p=m[:3,3]+m[:3,0]*(x-.5*old['w'])/k-m[:3,1]*(y-.5*old['h'])/k
 e=(p-b[:3,3])@b[:3,:3];s=reg['estimated_screenshot_ppbu']
 width,height=[n/s for n in sc['input_shape'][::-1]]
 assert abs(e[0])*2+width<close['scale'] and abs(e[1])*2+height<close['scale']
 out=dict(feedback_view=reg['id'],repeated_view=close['id'],yaw=close['angle'],screenshot_w_h_BU=[width,height],
     closeup_squared_width_BU=close['scale'],xy_offset_in_screenshot_px=(e[:2]*[s,-s]).tolist())
 for key,patch in [('C26B',None),('A01',O/'research/neck/patch.npz'),('A02',A/'research/neck/patch.npz')]:
  t=data(patch)
  # Image-left is forward at this angle. Keep +Z upright.
  tx=t.copy()
  tx[:,:,0]=t@(-b[:3,0])
  tx[:,:,1]=t@b[:3,2]
  edges=np.array([slices(tx,z) for z in [.94,.95,.96]])
  dx=edges[2,1:4]-edges[0,1:4]
  ang=np.degrees(np.arctan(dx/.02))
  out[key]=dict(slices_Z_nape_throat_mid=edges[:,:4].tolist(),nape_throat_mid_dx=dx.tolist(),nape_throat_mid_angle_from_vertical=ang.tolist())
  print(key,np.round(ang,3),np.round(dx,6))
 (Q/'angle.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()
