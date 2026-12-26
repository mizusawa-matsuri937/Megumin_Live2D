"""Check H02-S texture-space colour, with matched camera patches and pre-recorded D02/C01.
No Blender, web requests, mesh writes or image outputs. NumPy/Pillow in project Python.
"""
from pathlib import Path
import json, hashlib, io, sys
import numpy as np
from PIL import Image
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
BODY=HERE.parents[1]
MAT=BODY/'stageC2'/'material'
H=BODY/'stageC2-3b'
sys.path.insert(0,str(H/'src'))
from shape import gl,DST
def read(path):return json.loads(path.read_text())
def write(name,x):
    p=HERE/name
    v=json.dumps(x,indent=2,ensure_ascii=False)+'\n'
    if p.exists():assert p.read_text()==v, 'Existing record differs: '+name
    else:p.write_text(v)
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def lin(rgb8):
    c=np.asarray(rgb8,dtype=float)/255.
    return np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)
def screen(linear):
    v=np.clip(linear,0.,1.)
    return 255.*np.where(v<=.0031308,12.92*v,1.055*v**(1./2.4)-.055)
def lab(rgb):
    xyz=np.dot(lin(rgb),np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.072175],[.0193339,.119192,.9503041]]).T)/np.array([.95047,1.,1.08883])
    d=6/29
    x,y,z=np.where(xyz>d**3,np.cbrt(xyz),xyz/(3*d*d)+4/29)
    return np.array([116*y-16,500*(x-y),200*(y-z)])
def distance(a,b):
    return round(float(np.linalg.norm(lab(a)-lab(b))),3)
def rnd(x,places=6):return np.asarray(x).round(places).tolist()
def pct(x,places=6):return rnd(np.percentile(x,[10,50,90],axis=0),places)
def tone(rgb):
    q=lin(rgb)*gain+offset
    return screen(q)
def roughness(green):
    return np.clip(.765+.6*(green/255.-.65),.56,.82)
def projected_uv(mode,patches):
    # Orthographic, +(X,Y) dorsal, +(Y,-X) thumb and -(X,Y) palm.
    hp,hv={'dorsal':(x,y),'palm':(-x,-y),'thumb':(y,-x)}[mode]
    sc=1360/(h*1.095)
    pixel=np.stack([410+sc*hv,680-sc*z],axis=1)
    candidates={k:[] for k in patches}
    for start in range(0,len(tri),160000):
        t=pixel[tri[start:start+160000]]
        lo=np.minimum(np.minimum(t[:,0],t[:,1]),t[:,2])
        hi=np.maximum(np.maximum(t[:,0],t[:,1]),t[:,2])
        for k,(cx,cy,r) in patches.items():
            hit=(lo[:,0]<=cx+.5+r)&(hi[:,0]>=cx+.5-r)&(lo[:,1]<=cy+.5+r)&(hi[:,1]>=cy+.5-r)
            if np.any(hit):candidates[k].append(start+np.flatnonzero(hit))
    for k,idx in candidates.items():
        cx,cy,r=patches[k]
        iy,ix=np.mgrid[-r:r+1,-r:r+1]
        sx=ix.ravel()+cx+.5
        sy=iy.ravel()+cy+.5
        front=np.full(len(sx),-np.inf)
        tex=np.full((len(sx),2),np.nan)
        ids=np.concatenate(idx)
        for start in range(0,len(ids),384):
            vv=tri[ids[start:start+384]]
            a,b,c=pixel[vv.T]
            b,c=b-a,c-a
            det=b[:,0]*c[:,1]-b[:,1]*c[:,0]
            det[abs(det)<1e-16]=np.nan
            q,w=sx[:,None]-a[:,0],sy[:,None]-a[:,1]
            wb=(q*c[:,1]-w*c[:,0])/det
            wc=(w*b[:,0]-q*b[:,1])/det
            wa=1-wb-wc
            depth=np.where(np.minimum(np.minimum(wa,wb),wc)>=-1e-9,
                   wa*hp[vv[:,0]]+wb*hp[vv[:,1]]+wc*hp[vv[:,2]],-np.inf)
            ii=depth.argmax(axis=1)
            db=depth[np.arange(len(ii)),ii]
            upd=np.flatnonzero(db>front)
            if not len(upd):continue
            front[upd]=db[upd]
            kk=ii[upd]
            vals=np.stack([t[upd,kk] for t in (wa,wb,wc)],axis=1)
            tex[upd]=np.einsum('ij,ijk->ik',vals,uv[vv[kk]])
        assert np.isfinite(tex).all(),k
        yield k,tex
def mapf(key):
    view=j['bufferViews'][j['images'][j['textures'][key['index']]['source']]['bufferView']]
    start=view.get('byteOffset',0)
    v=buf[start:start+view['byteLength']]
    a=np.asarray(Image.open(io.BytesIO(v)).convert('RGB'))
    assert a.shape==(4096,4096,3)
    return a
def at(img,tex):
    ix,iy=np.floor((tex%1)*4096).astype(int).T
    return img[iy,ix]
def measures(col,rm):
    c=np.median(col,axis=0)
    y=tone(c)
    return dict(base_srgb_p10_p50_p90=pct(col,3),corrected_srgb_median=rnd(y,3),
        de76_to_D02_before=distance(c,ref),de76_to_D02_after=distance(y,ref),
        de76_to_C01_neck_before=distance(c,neck),de76_to_C01_neck_after=distance(y,neck),
        de76_to_C01_thigh_before=distance(c,leg),de76_to_C01_thigh_after=distance(y,leg),
        roughness_p10_p50_p90=pct(rm[:,1]/255.),metallic_p10_p50_p90=pct(rm[:,2]/255.),
        corrected_roughness_p10_p50_p90=pct(roughness(rm[:,1])))
assert sha(DST)=='22eb46617dcd7c7d02cda3c0ccd936c624d0f082215892bedeec1b92ce5835e5'
src=read(MAT/'surface_samples.json')
graph=read(MAT/'d02_graph.json')
assert graph['scene'].startswith('D02')
nodes=next(iter(graph['material'].values()))
d02=next(n['inputs'] for n in nodes if n['name']=='Skin & lines')
d02raw=np.array([src['d02'][k]['base_p10_p50_p90'][1] for k in ('chin','jaw_screenL','jaw_screenR','bridge')])
ref=np.median(d02raw,axis=0)
assert ref.tolist()==src['d02_base_reference_median']
neck=np.array(src['c01']['neck']['base_p10_p50_p90'][1])
leg=np.mean([src['c01'][k]['base_p10_p50_p90'][1] for k in ('thigh_R','thigh_L')],axis=0)
j,buf,attr=gl(DST)
p=attr(0);uv=attr(2);tri=attr(3).reshape(-1,3)
mat=j['materials'][0]
pbr=mat['pbrMetallicRoughness']
rgb=mapf(pbr['baseColorTexture']);mr=mapf(pbr['metallicRoughnessTexture'])
assert 'baseColorFactor' not in pbr
info=read(H/'records/H02-S_blender.json')
h=info['size_BU'][2]
x,y,z=((p[:,[0,2,1]]+np.asarray(j['nodes'][0]['translation'])[[0,2,1]])*[1,-1,1]-np.array(info['render_center'])).T
vcol=at(rgb,uv);vrm=at(mr,uv)
anchor=np.median(vcol,axis=0)
assert np.all(anchor==[246,162,130])
gain=np.asarray([.68,1.15,1.31])
blend=.625
c01mid=(lin(neck)+lin(leg))/2
goal=lin(ref)*blend+c01mid*(1-blend)
offset=goal-lin(anchor)*gain
params=dict(skin_base_sRGB=rnd(anchor),D02_reference_sRGB=rnd(ref),C01_neck_sRGB=rnd(neck),C01_leg_sRGB=rnd(leg),
        gain=rnd(gain),blend=blend,add=rnd(offset,9),add_at_0=rnd(c01mid-lin(anchor)*gain,9),add_at_1=rnd(lin(ref)-lin(anchor)*gain,9),
        predicted_anchor_sRGB=rnd(screen(goal),4),roughness_scale=.60,roughness_add=.375,roughness_bounds=[.56,.82],
        metallic=0.,ior=1.50,specular=.12,base_scale=.7,emission_strength=.30,normal_strength=.22)
patches={
 'dorsal':{'forearm':(399,310,11),'wrist':(405,533,11),'dorsal':(387,750,11),
            'little_skin':(232,1043,7),'ring_skin':(305,1131,7),'middle_skin':(390,1148,7),'index_skin':(474,1105,7),
            'little_nail':(225,1095,5),'ring_nail':(305,1212,6),'middle_nail':(389,1270,6),'index_nail':(474,1203,5)},
 'thumb':{'thumb_skin':(452,856,7),'thumb_nail':(450,928,6)},
 'palm':{'palm':(419,777,11),'thumb_pad':(234,919,7),'little_pad':(588,1087,7),'ring_pad':(510,1203,7),'middle_pad':(429,1262,7),'index_pad':(348,1190,7)}}
results={}
for mode,keys in patches.items():
    im=np.asarray(Image.open(H/'review/renders'/f'H02-S_{mode}_pbr.png').convert('RGB'))
    for name,tex in projected_uv(mode,keys):
        px,py,r=keys[name]
        v=at(rgb,tex)
        results[name]=dict(mode=mode,xy_radius=keys[name],num_samples=len(tex),unique_texels=len(np.unique(np.floor(tex*4096).astype(int),axis=0)),
            original_render_sRGB=rnd(np.median(im[py-r:py+r+1,px-r:px+r+1],axis=(0,1))),
            **measures(v,at(mr,tex)))
checks={}
for finger in ['middle','ring','index','little','thumb']:
    nail=results[finger+'_nail']
    skin=results[finger+'_skin']
    checks[finger]={'nail_vs_adjacent_skin_de76_before':distance(nail['base_srgb_p10_p50_p90'][1],skin['base_srgb_p10_p50_p90'][1]),'nail_vs_adjacent_skin_de76_after':distance(nail['corrected_srgb_median'],skin['corrected_srgb_median'])}
    assert checks[finger]['nail_vs_adjacent_skin_de76_after']>2.0
adjusted=lin(vcol)*gain+offset
d=dict(source_sha256={str(path.relative_to(BODY)):sha(path) for path in [DST,MAT/'d02_graph.json',MAT/'surface_samples.json',H/'records/H02-S_blender.json']},
       basis='D02 saved neutral face base + C01 saved neck/legs. H02-S camera-aligned projected world-space first surface, nearest-texel glTF UVs. Original sRGB base, corrected sRGB equivalent before 70/30 response. No C2-4 renders used.',
       target=params,head_skin_inputs=d02,whole_vertex_rows={'count':len(vcol),**measures(vcol,vrm),'any_linear_above_one':int((adjusted>1.).any(1).sum()),'any_linear_below_zero':int((adjusted<0.).any(1).sum())},
       samples=results,nail_contrast=checks)
write('parameters.json',params);write('samples.json',d)
print('Calibration',params)
for k,v in results.items():print(k,v['base_srgb_p10_p50_p90'][1],v['corrected_srgb_median'],v['corrected_roughness_p10_p50_p90'][1])
print('Delta E',checks)
print('Clips',d['whole_vertex_rows']['any_linear_above_one'],d['whole_vertex_rows']['any_linear_below_zero'])
