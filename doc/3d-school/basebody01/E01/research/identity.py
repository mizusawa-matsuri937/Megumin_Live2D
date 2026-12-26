"""Read-only image checks of the approved A03 and four official Live2D references.

Run python3 -B identity.py to refresh identity-anchors.json. No geometry is loaded.
Voxel, bone and cloth thickness conclusions cannot be drawn from this report.
"""
from pathlib import Path
import json
from hashlib import sha256
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
A03 = HERE.parents[2] / "assembly03"
ART = HERE.parents[4] / "Megumin_3D_Reference" / "00_live2d_originals"
OFFICIAL = [ART/f"live2d_{s}.png" for s in ("fullbody_front","halfbody_front","legs_boots_highres","face_hat_closeup")]
ORIG = {p.stem:p for p in OFFICIAL}
SOURCE = {i:A03/"review"/"color"/(i+".png") for i in ("front","l90","r90")}
SHOTS = {s["id"]:s for s in json.loads((A03/"records/shots.json").read_text()) if s["id"] in SOURCE}
ASSEMBLY = json.loads((A03/"records/assembly.json").read_text())["geometry"]
H = ASSEMBLY["H"]
CHIN = ASSEMBLY["chin"][2]
SOLE = 0.
S = SHOTS["front"]["h"]/SHOTS["front"]["scale"]
OX = SHOTS["r90"]["m"][0][-1]
OZ = SHOTS["front"]["m"][2][-1]
OX_PX = SHOTS["front"]["w"]/2
OZ_PX = SHOTS["front"]["h"]/2
for s in SHOTS.values():
    assert s["w"] == 1440 and s["h"] == 2560 and s["scale"] == SHOTS["front"]["scale"]
    assert abs(s["m"][2][-1]-OZ)<1e-6
    assert abs(s["m"][2][1]-1)<1e-6
assert abs(SHOTS["l90"]["m"][0][-1]-OX)<1e-6
assert SHOTS["l90"]["m"][0][0] < -.99999 and SHOTS["r90"]["m"][0][0] > .99999
assert SHOTS["front"]["m"][1][0] > .99999

def image(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"),dtype=np.int16)

def anchors(a,boxes):
    # Centre of pixels with strong red chroma, not a pupil landmark.
    out=[]
    for x0,x1,y0,y1 in boxes:
        r,g,b = a[y0:y1,x0:x1].transpose(2,0,1)
        yy,xx=np.where((r-g>60)&(r-b>45)&(g<120))
        assert xx.size>20
        out.append([float(xx.mean()+x0+.5),float(yy.mean()+y0+.5)])
    return dict(R_xy_px=out[0],L_xy_px=out[1],distance_px=float(np.linalg.norm(np.subtract(*out))))

def run(mask, seed):
    assert mask[seed]
    lo=hi=seed
    while lo>0 and mask[lo-1]: lo-=1
    while hi<len(mask) and mask[hi]: hi+=1
    return lo,hi

def interval(xpair, axis=None):
    lo,hi=xpair
    data=dict(x_px_half_open=[lo,hi],span_px=hi-lo,mid_px=(lo+hi)*.5)
    if axis:
        # For negative X view, mirror the interval before conversion to world units.
        sign=-1 if axis=="-X" else 1
        centre=0 if axis=="Y" else OX
        lr=sorted(centre + sign*(u-OX_PX)/S for u in (lo,hi))
        data.update(axis=axis[-1],limits_BU=lr,mid_BU=sum(lr)/2,span_BU=lr[1]-lr[0])
    return data

def pairs(table, y, R,L, desc, z=None):
    args=[] if z is None else ["Y"]
    data=dict(row=y, R=interval(R,*args), L=interval(L,*args), content=desc,
              mid_distance_px=(sum(L)-sum(R))*.5, inner_gap_px=L[0]-R[1])
    if z is not None:
        data.update(z_nominal_BU=z,z_row_BU=OZ+(OZ_PX-y-.5)/S,mid_distance_BU=data["mid_distance_px"]/S,inner_gap_BU=data["inner_gap_px"]/S)
    table.append(data)

def bg(row,cutoff=16):
    return np.max(np.abs(row-row[0]),axis=1)>cutoff

def spans(mask):
    jumps=np.diff(np.r_[0,mask,0])
    return [(int(i),int(j)) for i,j in zip(np.where(jumps>0)[0],np.where(jumps<0)[0]) if j-i>3]

def row(z):return int(OZ_PX+(OZ-z)*S)

def report():
    full, half, legs, face = map(image,OFFICIAL)
    front = image(SOURCE["front"])
    crop=np.abs(half[:295,5:340]-face)
    names={k:{"sha256":sha256(p.read_bytes()).hexdigest(),"px":list(Image.open(p).size)} for k,p in {**ORIG,**SOURCE}.items()}
    data=dict(inputs=names, units=dict(A03_H_BU=H,A03_chin_BU=CHIN,A03_sole_BU=SOLE,px_per_BU=S,px_per_H=H*S),
        reference_crop_check=dict(crop="halfbody_front[0:295,5:340] vs face_hat_closeup",
            max_channel_delta=int(crop.max()),changed_pixels=int((crop.max(axis=-1)>0).sum()),total_pixels=int(np.prod(crop.shape[:2]))),
        iris_chroma_centroids=dict(full=anchors(full,[(99,114,98,116),(128,145,96,115)]),
        half=anchors(half,[(134,154,141,163),(179,199,139,160)]),face=anchors(face,[(129,149,141,163),(174,194,139,160)]),
        A03_front=anchors(front,[(618,683,320,385),(752,822,320,385)])),
        official_full_chin_to_boot_outsole_manual_px=[135.5,542.5],
        official_full_legs=[],official_isolated_legs=[],A03_front_legs=[],A03_front_clothes=[],A03_side={},A03_fingertips={})
    y0,y1=data["official_full_chin_to_boot_outsole_manual_px"]
    for y in [320,330,340,350,360,370,380,385,390,395,405,410,415]:
        r,g,b=full[y].T
        if y<340:
            m=(r>160)&(g>130)&(b<180)
            masks=[m,m]
        else:
            masks=[r>145,(r-b<26)&(b>58)]
        pairs(data["official_full_legs"],y,run(masks[0],102),run(masks[1],147),"skin projection" if y<340 else "wrap and stocking region")
        record=data["official_full_legs"][-1]
        record.update(approx_z_from_chin_to_boot_BU=CHIN*(y1-y-.5)/(y1-y0),approx_mid_distance_BU=record["mid_distance_px"]*CHIN/(y1-y0))
    for y in [30,100,180,210,235,310,365,400,430,460,500,525,550,580,600,700,750,850,950,1000,1130]:
        m=bg(legs[y],12)
        # Wrap fill places some white pixels very close to the background colour.
        # The extreme contours are inked. Take both outermost edges in each half.
        R=np.where(m[:327])[0]
        L=np.where(m[327:])[0]+327
        pairs(data["official_isolated_legs"],y,(int(R.min()),int(R.max()+1)),(int(L.min()),int(L.max()+1)),"isolated legs including legwear")
    for z in [.53,.525,.52,.515,.51,.505,.50,.495,.49,.47,.46,.45,.44,.43,.42,.41,.40,.39,.38,.37,.36,.35,.34,.33,.32,.31,.30,.29,.235,.20,.15,.1,.09,.08,.05,.03,.015,.01]:
        y=row(z)
        r,g,b=front[y].T
        if z>=.49:
            m=(r>153)&(g>100)&(b<190)
            R,L=run(m,605),run(m,820)
            desc="visible skin, coat can hide lateral edge"
        elif z>=.29:
            R,L=run((g>83)&(b>82),605),run((r-b<22),820)
            desc="wrap R, stocking L"
        else:
            R,L=run(r<185,580),run(r<185,860)
            desc="outer boots"
        pairs(data["A03_front_legs"],y,R,L,desc,z)
    for z in [.9095,.90,.89,.88,.87,.78,.76,.75,.74,.72,.70,.6816]:
        y=row(z)
        m=bg(front[y])
        # Isolate the central garment between wrists. Do not follow bright trim.
        intervals=spans(m)
        if z<.81:
            assert len(intervals)>=3
            intervals=intervals[1:-1]
        lo,hi=intervals[0][0],intervals[-1][1]
        assert 465 < lo < 600 and 840 < hi < 980
        data["A03_front_clothes"].append(dict(z_nominal_BU=z,row=y,**interval([lo,hi],"Y")))
    for side,x0,x1 in (("R",185,350),("L",1090,1260)):
        rgb=front[1340:1480,x0:x1].transpose(2,0,1)
        r,g,b=rgb
        y,x=np.where((r>228)&(r-b>12)&(g>175))
        v=int(y.max()+1340)
        u=float(np.median(x[y==y.max()])+x0+.5)
        data["A03_fingertips"][side]=dict(x_px=u,row=v,Z_BU=OZ+(OZ_PX-v-.5)/S,Y_BU=(u-OX_PX)/S)
    for nm in ("r90","l90"):
        side=image(SOURCE[nm])
        checks=[]
        for z in [.95,.91,.80,.75,.72,.70,.68,.15,.13,.12,.11,.10,.09,.08,.07,.06,.05,.04,.03,.025,.02,.015,.01,.008,.005,.003,.001]:
            y=row(z)
            xrs=spans(bg(side[y]))
            checks.append(dict(z_nominal_BU=z,row=y,sections=[interval(x,"-X" if nm=="l90" else "X") for x in xrs]))
        data["A03_side"][nm]=checks
    return data

if __name__=="__main__":
    d=report()
    path=HERE/"identity-anchors.json"
    path.write_text(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    print(path.name,d["units"],d["reference_crop_check"],d["A03_fingertips"])
    for j in d["A03_front_clothes"]:
        print("A03 garment",j["z_nominal_BU"],j["row"],j["span_px"],round(j["span_BU"],5))
