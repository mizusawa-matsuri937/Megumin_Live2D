"""Read C01 via indexed GLB UV rays at the original render cameras.
Requires Python with Pillow and NumPy. No Blender process and no geometry writes.
"""
from pathlib import Path
from math import radians,sin,cos
import hashlib, io, json, struct
import numpy as np
from PIL import Image

D=Path(__file__).resolve().parent
C=D.parents[1]/'stageC'
H=D.parents[2]/'stage1g/blender_d02/review/d02'
INPUT=C/'compatible/C01_blender.glb'
with INPUT.open('rb') as stream:
    assert hashlib.file_digest(stream,'sha256').hexdigest()=='6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b'
    stream.seek(12)
    n,magic=struct.unpack('<I4s',stream.read(8))
    assert magic==b'JSON'
    doc=json.loads(stream.read(n))
    assert stream.read(8)[4:]==b'BIN\x00'
    offset=stream.tell()
node,=doc['nodes']
assert not {'matrix','scale','rotation'}.intersection(node)
prim,=doc['meshes'][node['mesh']]['primitives']
mat=doc['materials'][prim['material']]
pbr=mat['pbrMetallicRoughness']
assert not {'baseColorFactor','roughnessFactor','metallicFactor'}.intersection(pbr)

def load(index,code,size,dtype):
    a=doc['accessors'][index]
    b=doc['bufferViews'][a['bufferView']]
    assert a['componentType']==code and b.get('byteStride',4*size)==4*size
    return np.memmap(INPUT,dtype=dtype,mode='r',offset=offset+b.get('byteOffset',0)+a.get('byteOffset',0),shape=(a['count'],size))
def img(slot):
    t=doc['textures'][slot['index']]
    assert 'extensions' not in slot and slot.get('texCoord',0)==0
    view=doc['bufferViews'][doc['images'][t['source']]['bufferView']]
    with INPUT.open('rb') as f:
        f.seek(offset+view.get('byteOffset',0))
        return np.asarray(Image.open(io.BytesIO(f.read(view['byteLength']))).convert('RGB'))
p=load(prim['attributes']['POSITION'],5126,3,'<f4')
uvs=load(prim['attributes']['TEXCOORD_0'],5126,2,'<f4')
f=load(prim['indices'],5125,1,'<u4').reshape(-1,3)
rgb=img(pbr['baseColorTexture'])
mr=img(pbr['metallicRoughnessTexture'])
normal=img(mat['normalTexture'])
assert rgb.shape==mr.shape==normal.shape==(4096,4096,3)
tr=np.asarray(node['translation'])
world=(p[:,[0,2,1]]+tr[[0,2,1]])*[1,-1,1]
def perc(a):
    return np.round(np.percentile(a,[10,50,90],axis=0),4).tolist()
def hexrgb(a):
    return '#'+''.join('%02X'%int(round(x)) for x in a)
def projected(camera,shape):
    a,b,r,ctr=camera
    a,b=radians(a),radians(b)
    w,h=shape
    basis=np.array([[-sin(a),cos(a),0],[sin(b)*cos(a),sin(b)*sin(a),-cos(b)],[cos(b)*cos(a),cos(b)*sin(a),sin(b)]])
    q=(world-np.array(ctr))@basis.T
    q[:,:2]=q[:,:2]*(max(shape)/r)+np.array([w*.5,h*.5])
    return q
def uvcast(screen,patches):
    # Exact bounding-box rejection. No fixed spatial radius or backface culling.
    candidates={k:[] for k in patches}
    for start in range(0,len(f),180000):
        tri=screen[f[start:start+180000],:2]
        lo=np.minimum(np.minimum(tri[:,0],tri[:,1]),tri[:,2])
        hi=np.maximum(np.maximum(tri[:,0],tri[:,1]),tri[:,2])
        for key,(x,y,r) in patches.items():
            selected=(hi[:,0]>=x+.5-r)&(lo[:,0]<=x+.5+r)&(hi[:,1]>=y+.5-r)&(lo[:,1]<=y+.5+r)
            candidates[key].append(start+np.flatnonzero(selected))
    for k,sets in candidates.items():
        ids=np.concatenate(sets)
        x,y,r=patches[k]
        h,w=np.mgrid[-r:r+1,-r:r+1]
        sx=w.ravel()+x+.5;sy=h.ravel()+y+.5
        top=np.full(len(sx),-np.inf)
        uvt=np.zeros((len(sx),2))
        obj=np.zeros((len(sx),3))
        fids=np.full(len(sx),-1)
        for n in range(0,len(ids),350):
            face=ids[n:n+350]
            v=f[face]
            a,b,c=screen[v.T]
            b=b-a;c=c-a
            det=b[:,0]*c[:,1]-b[:,1]*c[:,0]
            det[abs(det)<1e-17]=np.nan
            tx=sx[:,None]-a[:,0];ty=sy[:,None]-a[:,1]
            wb=(tx*c[:,1]-ty*c[:,0])/det
            wc=(ty*b[:,0]-tx*b[:,1])/det
            valid=(wb>=-1e-9)&(wc>=-1e-9)&(wb+wc<=1+1e-9)
            z=np.where(valid,a[:,2]+b[:,2]*wb+c[:,2]*wc,-np.inf)
            nearest=z.argmax(axis=1)
            depth=z[np.arange(len(sx)),nearest]
            rows=np.flatnonzero(depth>top)
            if not len(rows):continue
            top[rows]=depth[rows]
            idx=nearest[rows]
            bb=wb[rows,idx];cc=wc[rows,idx]
            weights=np.stack([1-bb-cc,bb,cc],axis=1)
            uvt[rows]=np.einsum('ij,ijk->ik',weights,uvs[v[idx]])
            obj[rows]=np.einsum('ij,ijk->ik',weights,world[v[idx]])
            fids[rows]=face[idx]
        assert (fids>=0).all(),k
        yield k,uvt,obj,fids
def render_patch(im,x,y,r):
    return perc(im[y-r:y+r+1,x-r:x+r+1].reshape(-1,3))
def quantify(view,cam,patches):
    arr=np.asarray(Image.open(C/'review/C01'/f'{view}.png').convert('RGB'))
    q=projected(cam,arr.shape[:2][::-1])
    out={}
    for name,uv,pos,face in uvcast(q,patches):
        x,y,r=patches[name]
        center=len(face)//2
        ns=np.floor(uv*4096).astype(int)%4096
        ii=ns[:,1],ns[:,0]
        base=perc(rgb[ii])
        met=perc(mr[ii][:,2]/255)
        rough=perc(mr[ii][:,1]/255)
        normal_xy=perc(np.linalg.norm(normal[ii][:,:2].astype(float)*2/255-1,axis=1))
        out[name]=dict(view=view,origin_px=[x,y],radius_px=r,samples=len(face),face_center=int(face[center]),point_center_BU=pos[center].round(7).tolist(),uv_center=uv[center].round(7).tolist(),
                       unique_texels=len(np.unique(ns,axis=0)),base_p10_p50_p90=base,
                       roughness_p10_p50_p90=rough,metallic_p10_p50_p90=met,
                       normal_xy_magnitude_p10_p50_p90=normal_xy,render_p10_p50_p90=render_patch(arr,x,y,r))
    return out
def uv_hand_budget():
    # Use the same mirrored hand-axis convention as the previous C01 geometric assessment.
    probe=json.loads((C/'records/geometry.json').read_text())['hand_cuff_probe']
    budget={}
    for axis,side,sign in [('-Y','R',-1),('+Y','L',1)]:
        anchor=probe[axis]
        u,x,dz=anchor['axis_outward_depth_down']
        direction=np.array([x,sign*u,-dz])
        mask=(world[:,1]*sign>.17)&(world[:,2]>.48)&(world[:,2]<.645)&(world[:,0]>.02)
        tri=f[mask[f].any(axis=1)]
        centroids=world[tri].mean(axis=1)
        frac=((np.array(anchor['tip_BU'])-centroids)@direction)/probe['height_BU']
        sel=(centroids[:,1]*sign>.17)&(centroids[:,2]>.48)&(centroids[:,2]<.645)&(centroids[:,0]>.02)&(frac>=-.015)
        def area(limit):
            ids=tri[sel & (frac<=limit)]
            a,b,c=uvs[ids.T].astype(float)
            u=b-a; v=c-a
            region=.5*abs(u[:,0]*v[:,1]-u[:,1]*v[:,0]).sum()
            tex=np.floor((a+b+c)/3.0*4096).astype(int)%4096
            crgb=rgb[tex[:,1],tex[:,0],:]
            return dict(triangle_count=len(ids),uv_px_area=round(region*4096**2),percent_atlas=round(100*region,4),
                        equivalent_side_px=round(np.sqrt(region)*4096,2),color_red_pct_over_180=round(100*np.mean(crgb[:,0]>180),2),
                        bbox_low_BU=world[ids].min(axis=(0,1)).round(5).tolist(),bbox_high_BU=world[ids].max(axis=(0,1)).round(5).tolist())
        budget[side]={str(n):area(n) for n in (.03,.06,.07)}
    return budget
def cielab(c):
    rgb=np.asarray(c,dtype=float)/255
    lin=np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
    xyz=np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.1191920,.9503041]])@lin/[.95047,1,1.08883]
    q=6/29
    a,b,c=np.where(xyz>q**3,np.cbrt(xyz),xyz/(3*q*q)+4/29)
    return np.array([116*b-16,500*(a-b),200*(b-c)])
def main():
    head=json.loads((D/'d02_graph.json').read_text())
    hp=head['front_samples']
    front=np.asarray(Image.open(H/'front.png').convert('RGB'))
    for sample in hp.values():
        sample['render_p10_p50_p90']=render_patch(front,*sample['origin_px'],sample['radius_px'])
    out={}
    patches={
        'neck':(430,111,9),'thigh_R':(358,744,9),'thigh_L':(498,738,9),
        'wrap_R':(347,933,9),'stocking_L':(515,933,9),'boot_R':(341,1217,9),'boot_L':(522,1217,9),
        'hem_back_lining':(424,1050,9),'sleeve_R':(171,550,9),'sleeve_L':(682,550,9),
        'shoulder_pink':(357,210,9),'skirt_pink':(393,616,9),'amber_patch':(223,991,4),
        'glove_wrist_R':(140,642,7),'glove_wrist_L':(718,642,7)
    }
    out.update(quantify('front',(0,0,1.075,[0,0,.492]),patches))
    patches={
        'pin_gold':(580,417,9),'pin_right':(631,416,3),'pin_lower':(580,467,3),'shawl_gold':(323,407,9),'shawl_cord':(396,486,6),
        'belt_silver':(500,999,5),'belt_leather':(595,963,9),'belt_hole':(625,969,3),
        'belt_pin':(548,969,3),'tie_red':(572,310,9),'tie_gold':(581,263,7),
        'neck_check':(590,64,9)}
    out.update(quantify('chest',(5,0,.344,[.061,0,.805]),patches))
    for side,sign,patches in [
        ('R',-1,dict(middle=(364,622,9),thumb=(636,471,9),middle_nail=(340,767,7),glove=(493,331,9),glove_wrist_close=(521,182,8))),
        ('L',1,dict(middle=(512,596,9),thumb=(273,468,9),middle_nail=(556,765,7),glove=(382,329,9),glove_wrist_close=(371,151,8)))]:
        out.update(quantify('hand'+side,(10*sign,-4,.131,[.062,.216*sign,.544]),{n+'_'+side:v for n,v in patches.items()}))
    for k,g in {**hp,**out}.items():
        g['base']=hexrgb(g['base_p10_p50_p90'][1])
        g['render']=hexrgb(g['render_p10_p50_p90'][1])
        print(k,g['base'],g['render'],g.get('roughness_p10_p50_p90'),g.get('metallic_p10_p50_p90'),g.get('unique_texels'))
    budget=uv_hand_budget()
    print(budget)
    ref=np.median([hp[k]['base_p10_p50_p90'][1] for k in ('chin','jaw_screenL','jaw_screenR','bridge')],axis=0)
    for k in ('neck','neck_check','thigh_R','thigh_L','middle_R','middle_L','thumb_R','thumb_L'):
        g=out[k]
        base=np.array(g['base_p10_p50_p90'][1])
        g['base_dRGB_vs_head']=list(base-ref)
        g['base_dE76_vs_head']=round(float(np.linalg.norm(cielab(base)-cielab(ref))),2)
    dirs=np.array([a['facing'] for a in head['lights']])
    p0=np.array([a['location'] for a in head['lights']])
    proj=np.eye(3)-dirs[:,:,None]*dirs[:,None,:]
    focus=np.linalg.solve(proj.sum(axis=0),(proj@p0[...,None]).sum(axis=0)).ravel()
    doc=dict(d02_base_reference_median=ref.tolist(),d02_lamp_focus_BU=focus.round(6).tolist(),
             c01_uv_area_by_distal_fraction=budget,
             method='Nearest texel from projected first surface and barycentric UV. Pixel top left origin. Per-channel percentiles. GLB roughness in G and metallic in B, factors 1. Hand UV area is the sum of triangle areas selected by centroid; no overlap correction. D02 median of chin, jaw L, jaw R and bridge. Distances in CIE Lab D65, standard sRGB decoding, raw base map only. D02 is measured before tint/saturation and diffuse/emission split.',d02=hp,c01=out)
    (D/'surface_samples.json').write_text(json.dumps(doc,indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':main()

