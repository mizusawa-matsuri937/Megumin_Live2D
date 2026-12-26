"""Oblique side inspection in a belt-centered projection, preserving camera scale.
Only the central 20 mBU of the 26 mBU high terminal is sampled to avoid upper/lower edge reveals.
"""
import angle_sweep as sweep
from angle_sweep import *
def gen_rim_points(az,el):
    center,w,h,_,d,u,v=camera(exact=(az,el)==(52,-9),angle=(az,el))
    sign=-np.sign(az)
    # Match final native pixels. Each row follows the slanted terminal, in world Z.
    z=np.linspace(.671,.691,65)
    y=sign*(.0486-.286*(z-.682) if sign<0 else .0461-.25*(z-.682))
    x=.0805-2.35*y*y+.00245
    focus=np.column_stack((x,y,z))
    col=np.arange(-130,175)
    # Move inwards across the distant terminal in the projected screen plane.
    delta=-sign*col*(.129/1380.)
    origins=focus[:,None,:]+.5*d+delta[:,None]*u
    return origins.reshape(-1,3),-d,z,col
if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    key=sha(path)
    body,_=assembled(path)
    pieces,inputs=load_parts(sorted((STAGE/'belt').glob('*.npz')))
    strap=pieces.pop('strap')
    sweep.gen_points=gen_rim_points
    angles=[(sg*a,b) for b in (-9,0,18,-18) for a in (30,45,52,60,65,70,75,80) for sg in (1,-1)]
    result=inspect(body,pieces,strap,angles)
    assert sha(path)==key
    dst=D/('rim_'+key[:12]+'_'+inputs['belt/strap.npz'][:10]+'.json')
    dst.write_text(json.dumps(dict(patch=key,inputs=inputs,sampling='Native camera pixel spacing .129/1380 BU. 65 rows centered at far-end terminal Z .671 to .691 BU.',rows=result),indent=2)+'\n')

