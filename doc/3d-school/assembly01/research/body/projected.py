"""Independent measurement of archived C26B front and side orthographic views."""
from pathlib import Path
from hashlib import file_digest
import json
from PIL import Image
import numpy as np

here = Path(__file__).resolve().parent
source = here.parents[2] / "body01/stageC2-6b"
accepted = 'eb5636c5aafe60ce4e69184bd452377347d61a315da88178b9b0bda8f11e3243'
body = "model/Megumin_School_C26B.blend"

def verify():
    files = {"records/reopened.json", "records/assembly.json", body, "index.html",
             "art/01_overview.png", "art/02_detail.png", "art/03_fix.png"}
    entries = {}
    for line in (source / "records/delivery.sha256").read_text().splitlines():
        target, key = line.split(maxsplit=1)
        if key in files or (key.startswith('review/') and key.endswith('.png')):
            path = source / key
            assert path.resolve().is_relative_to(source.resolve())
            with path.open("rb") as handle:
                assert file_digest(handle, "sha256").hexdigest() == target, key
            if key.endswith(".png"):
                with Image.open(path) as image:
                    image.verify()
            entries[key] = target
    assert len(entries) == 71 and files <= entries.keys()
    assert accepted == entries[body]
    reopened, assembly = [json.loads((source / "records" / (name + ".json")).read_text())
                          for name in ("reopened", "assembly")]
    assert reopened['bytes'] == (source/body).stat().st_size
    assert assembly["sha256"] == reopened["sha256"] == accepted
    assert reopened["material_total"] == len(set(assembly["materials"].values()))
    return dict(checked_hashes=len(entries), png_checked=sum(k.endswith('.png') for k in entries),
                bytes=reopened["bytes"], sha256=accepted, skin=assembly["skin"],
                recorded_meshes=reopened["meshes"], recorded_triangles=reopened["triangles"],
                recorded_textures=len(reopened["textures"]), recorded_materials=reopened["material_total"])

def read(name):
    with Image.open(source / f"review/color/{name}.png") as img:
        arr = np.array(img, dtype=np.int16)
    assert arr.shape == (2000, 1120, 3)
    # The background has subtle channel variation in the corners.
    mask = np.abs(arr - np.array([222,227,234])).max(axis=2)>18
    return arr,mask

def columns(mask, y):
    x = np.flatnonzero(mask[y])
    return [int(x[0]),int(x[-1]+1)]

def end(mask, x0, x1, y0, y1):
    return int(np.flatnonzero(mask[y0:y1,x0:x1].any(axis=1))[-1]+y0+1)

def firsts(mask, x0, x1, y0, y1):
    a = mask[y0:y1,x0:x1]
    assert a.any(axis=0).all()
    return a.argmax(axis=0)+y0

def measure():
    p, mask = read('front')
    r,g,b = np.moveaxis(p,2,0)
    soles = [end(mask,lo,hi,1850,2000) for lo,hi in ((370,495),(625,750))]
    hem = int(np.median(np.r_[firsts(r>180,430,460,890,935),firsts(r>180,660,690,890,935)]))
    shoulder = int(np.median(np.r_[firsts(mask,407,424,125,240),firsts(mask,696,713,125,240)]))
    metal = (b>r)&(b>140)
    buckle = np.where(metal[600:690,530:591])[0]+600
    heel = np.mean(soles)
    tail = [end(mask,x0,x1,1510,1700) for x0,x1 in ((220,330),(790,900))]
    # Clasp outer ring and first boot-cuff peaks are visually located. They have
    # similar colours to nearby pieces. The others are measured from scanlines.
    rows = dict(pink_shoulder=shoulder, chest_clasp=(319+377)/2, buckle=(int(buckle.min())+int(buckle.max())+1)/2,
                hem=hem, boot_cuff=1390., lining=end(mask,557,563,1450,1500), coat_tip=np.mean(tail))
    from_crown = np.array([1.170,1.511,2.290,2.989,4.261,4.466,4.875])
    h_above_ground=5.631-from_crown
    y_above_ground=heel-np.array(list(rows.values()))
    h_px=(y_above_ground @ h_above_ground)/(h_above_ground @ h_above_ground)
    residuals=y_above_ground-h_px*h_above_ground
    chin=heel-h_px*4.631
    tie_top=int(firsts(g<128,559,561,160,210).mean())
    front_sections={}
    for y in [120,134,145,158,199,214,245,280,316,350,390,420]:
        a,b0=columns(mask,y)
        front_sections[y]=dict(edges_px=[a,b0],width_H=(b0-a)/h_px)
    _,side=read("r90")
    side_sections={}
    for y in [118,126,136,146,152,160,174,198,240,280,300,324,348]:
        a,b0=columns(side,y)
        side_sections[y]=dict(edges_px=[a,b0],depth_H=(b0-a)/h_px)
    colours={}
    for k,x,y in [('right_wrap',452,1158),('left_stocking',672,1158),('neck',559,144),('right_hand',139,944),('left_hand',983,944)]:
        colours[k]=np.median(p[y-1:y+2,x-1:x+2],axis=(0,1)).astype(int).tolist()
    return dict(soles_right_left_px=soles, coat_tips_right_left_px=tail, rows_px=rows,
                from_crown_H=from_crown.tolist(), residuals_px=residuals.tolist(),
                fit_H_px=h_px, fit_chin_y_px=chin,tie_top_y_px=tie_top,
                fit_chin_to_tie_H=(tie_top-chin)/h_px,expected_lock_tip_y_px=chin+h_px*0.614,
                front_sections=front_sections, right_side_sections=side_sections, colours_sRGB=colours)

if __name__ == '__main__':
    data=dict(source=verify(),front=measure())
    (here/'projected.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print(data['source'])
    print({k:v for k,v in data['front'].items() if 'sections' not in k})
