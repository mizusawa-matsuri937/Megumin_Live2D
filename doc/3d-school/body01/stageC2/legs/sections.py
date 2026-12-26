"""Read-only C01 boot diagnostics, z sections and ray counts. Length 1 = 0.001 Blender unit."""
from pathlib import Path
import numpy as np
import sys
import json
from collections import defaultdict
import hashlib

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / "stageC/src"))
from finger_check import mapped_arrays, INPUT

sys.argv.append("--color")
raw, triangles, offset, (uv, texture) = mapped_arrays()
sys.argv.pop()
XYZ = np.asarray(raw[:,[0,2,1]]).astype('float64')
XYZ += offset[[0,2,1]]
XYZ *= [1000, -1000, 1000]
skin = np.asarray(texture)
def rgb(uv):
    c = np.floor((uv % 1.) * texture.size).astype(int)
    return skin[c[...,1],c[...,0]]
def extrema(tri, axis=2):
    p,q,r=[XYZ[i,axis] for i in tri.T]
    return np.minimum(np.minimum(p,q),r),np.maximum(np.maximum(p,q),r)
def below():
    pieces=[]
    for i in range(0,len(triangles),250000):
        tri=triangles[i:i+250000]
        pieces.append(tri[extrema(tri)[0] < 535])
    return np.concatenate(pieces)
lower=below()
bounds=[extrema(lower,k) for k in [0,1,2]]

def cut(h,ax=2,tex=False):
    """Intersections sorted from smaller to larger axis coordinate on each edge."""
    low,high=bounds[ax]
    assert not np.any(low==h) and not np.any(high==h)
    sub=lower[(low<h)&(high>h)]
    vals=XYZ[sub,ax]
    assert not np.any(vals==h), (ax,h)
    k=((vals<h).sum(1)==1)
    a=np.where(k,vals.argmin(1),vals.argmax(1))
    where=np.arange(len(sub))
    out=[]
    for step in [1,2]:
        b=(a+step)%3
        begin=sub[where,np.where(k,a,b)]
        end=sub[where,np.where(k,b,a)]
        av=XYZ[begin]
        dif=XYZ[end]-av
        t=((h-av[:,ax])/dif[:,ax])[:,None]
        xp=av+t*dif
        if tex:
            xp=np.column_stack([xp,uv[begin]+t*(uv[end].astype(float)-uv[begin])])
        out.append(xp)
    return np.stack(out,axis=1)

def loops(line,xy=[0,1]):
    v=line[:,:,xy]
    connects=defaultdict(list)
    for a,b in v:
        p,q=tuple(a),tuple(b)
        if p!=q: 
            connects[p].append(q)
            connects[q].append(p)
    assert all(len(z)==2 for z in connects.values())
    result=[]
    while connects:
        a,f=connects.popitem()
        x,y=a,f[0]
        arr=[x]
        while y != a:
            arr.append(y)
            f=connects.pop(y)
            x,y=y,f[0] if x!=f[0] else f[1]
        result.append(np.asarray(arr+[a]))
    return sorted(result,key=len,reverse=True)

def ray(q,v,col=1,out=0):
    """Intersect an array of section segments at a specified coordinate; return sorted hits."""
    line=q[(q[:,0,col]>v)!=(q[:,1,col]>v)]
    a,b=line[:,0],line[:,1]
    d=b-a
    p=a+d*((v-a[:,col])/d[:,col])[:,None]
    return p[p[:,out].argsort()]


def cropped_mesh(sign):
    use=(XYZ[:,2]<518)&(sign*XYZ[:,1]>4)&(sign*XYZ[:,1]<115)&(XYZ[:,0]>-30)
    f=lower[use[lower].all(axis=1)]
    ids=np.flatnonzero(use)
    pts=XYZ[ids]
    order=np.lexsort(pts.T)
    q=pts[order]
    first=np.r_[True,(q[1:]!=q[:-1]).any(axis=1)]
    m=np.zeros(len(XYZ),dtype='int32')
    m[ids[order]]=np.cumsum(first)-1
    v=q[first]
    i=m[f]
    keep=np.all(i!=i[:,[1,2,0]],axis=1)
    return v,i[keep]

def connected_leg(sign):
    """Grow edge-connected face regions. Remove collapsed faces for this diagnostic only."""
    v,f=cropped_mesh(sign)
    a=f.ravel()
    b=f[:,[1,2,0]].ravel()
    edges=np.minimum(a,b).astype(np.int64)*len(v)+np.maximum(a,b)
    idx=np.argsort(edges)
    new=np.flatnonzero(np.diff(edges[idx])==0)
    assert not np.any(np.diff(new)==1)  # up to 2 adjacent faces per edge
    border=np.ones(len(a),bool)
    border[idx[new]]=False
    border[idx[new+1]]=False
    connections=np.stack([idx[new],idx[new+1]],axis=1).astype(np.int32)//3
    parent=np.arange(len(f),dtype='int32')
    for _ in range(40):
        left,right=parent[connections].T
        if np.all(left==right): break
        np.minimum.at(parent,np.maximum(left,right),np.minimum(left,right))
        while np.any(parent[parent]!=parent):parent=parent[parent]
    assert np.all(left==right)
    roots,n=np.unique(parent,return_counts=True)
    heel_root=parent[v[f,2].min(axis=1).argmin()]
    main=parent==heel_root
    region=v[np.unique(f[main])]
    rim=v[a[border&main.repeat(3)]]
    other=v[f[~main]]
    return region,dict(face_count=int(main.sum()),vertex_count=len(region),zmin=float(region[:,2].min()),
       zmax=float(region[:,2].max()),edge_count_on_cut=len(rim),boundary_min_z=float(rim[:,2].min()),
       excluded_other_components_min_z=float(other[:,:,2].min()))

def sole(sign,spacing=1.):
    """Sample the first contact looking upward along Z on a regular XY grid."""
    gx=np.arange(-14.369,114,spacing)
    gy=np.arange(36.111,101,spacing)
    z=np.full((len(gy),len(gx)),np.inf)
    feet=(bounds[1][0],bounds[1][1])
    for idx,y in enumerate(sign*gy):
        tri=lower[(feet[0]<y)&(feet[1]>y)&(bounds[2][0]<40)]
        v=XYZ[tri]
        assert not (v[:,:,1]==y).any()
        mask=v[:,:,1]>y
        i,j=np.nonzero(mask!=mask[:,[1,2,0]])
        a=v[i,j]
        b=v[i,(j+1)%3]
        d=b-a
        seg=(a+d*((y-a[:,1])/d[:,1])[:,None]).reshape(-1,2,3)
        x=seg[:,:,0]
        zline=seg[:,:,2]
        ii,h=np.nonzero((x.min(1)[:,None]<gx)&(gx<x.max(1)[:,None]))
        t=(gx[h]-x[ii,0])/(x[ii,1]-x[ii,0])
        zz=zline[ii,0]+(zline[ii,1]-zline[ii,0])*t
        np.minimum.at(z[idx],h,zz)
    return gx,gy,z
def bottom(sign,step=1.):
    x,y,z=sole(sign,step)
    area=np.isfinite(z)
    front=(x>=61.)&(x<103.)
    back=(x>=-3.)&(x<34.)
    # Interior samples, excluding the most curved lateral sides.
    core=(y>=55)&(y<80)
    result=dict(samples=int(area.sum()),fraction_below={},regions={})
    for h in [0.5,1,2,2.5,3,4]:
        mask=(z <= h)
        reach=np.where(mask)
        result['fraction_below'][str(h)]=dict(n=int(mask.sum()),pct=float((mask.sum()/area.sum())*100),X=[float(x[reach[1]].min()),float(x[reach[1]].max())],absY=[float(y[reach[0]].min()),float(y[reach[0]].max())])
    for region,r in [('front',front),('heel',back)]:
        arr=z[core][:,r]
        assert np.isfinite(arr).all()
        result['regions'][region]=np.percentile(arr,[0,10,50,90,100]).tolist()
    return result,(x,y,z)

def hsection(h,sign):
    # Restrict to a box that contains the leg and boot, excluding the overcoat.
    p=loops(cut(h+.001))
    l=[q for q in p if (q[:,0].min()>-30 and (sign*q[:,1]).min()>4 and (sign*q[:,1]).max()<115)]
    assert l
    major=max(l,key=lambda x:np.ptp(x[:,1]))
    return dict(loops=len(l),widthY=np.ptp(major[:,1]),depthX=np.ptp(major[:,0]),bounds=[major.min(0),major.max(0)]),l

def leg_stats(sign):
    region,meta=connected_leg(sign)
    qprofiles={}
    overlays={}
    for z in [14,45,80,90,110,135,180,190,210,228,247,267,290,314,322,346,370,390,402,429,454,461,473,509]:
        q,ls=hsection(z,sign)
        qprofiles[str(z)]=q
        if z in [190,267,228,314]:
            overlays[str(z)]=[l.round(3) for l in ls]
    bottom_stats,(gx,gy,b)=bottom(sign,.5)
    bottom_test,_=bottom(sign,1.)
    index=np.argmin(region[:,2])
    bottom_stats['minimum_xyz']=region[index]
    bottom_stats["coarse_test"]={"samples":bottom_test["samples"],
        "pct_within_half":bottom_test["fraction_below"]["0.5"]["pct"],
        "front_median":bottom_test["regions"]["front"][2]}
    boot=region[region[:,2]<60]
    foot=dict(bounds=[boot.min(0),boot.max(0)],span_x=np.ptp(boot[:,0]),span_Y=np.ptp(boot[:,1]))
    lines={y:cut(y*sign,1,True) for y in [54.111,55.111,56.111,65.111,67.111]}
    def rayx(y,z):
        raypts=ray(lines[y],z,2)
        return raypts[raypts[:,0]>-30]
    cuff=rayx(54.111,267.001)
    assert len(cuff)==4
    lip=np.arange(258.131,280,.125)
    extra=np.array([z for z in lip if len(rayx(54.111,z))>2])
    laces=rayx(56.111,229.001)
    assert len(laces)==4
    rims={"X_at_Y54_Z267":cuff[:,0],"gap_X":cuff[2,0]-cuff[1,0],"rim_X_chord":cuff[3,0]-cuff[2,0],
          "interval_of_4_hits":extra[[0,-1]],"X_at_Y65_Z267":rayx(65.111,267.001)[:,0],
          "X_at_Y54_Z255":rayx(54.111,255.001)[:,0],"X_at_Y54_Z190":rayx(54.111,190.001)[:,0],
          "X_at_Y56_Z229":laces[:,0],"lace_tail_X_chord":laces[3,0]-laces[2,0],"lace_gap_X":laces[2,0]-laces[1,0]}
    details={}
    for z in [312.131,314.131,379.881,381.881,461.381,463.381,465.131,469.131,479.131,481.131,482.131]:
        hits=rayx(55.111,z)
        details[str(z)]=dict(x_hits=hits[:,0],base_rgb=rgb(hits[-1,3:]).tolist())
    foot_base={}
    for x in [25,37,76,105]:
        hits=ray(lines[67.111],x+.001,0,2)
        foot_base[str(x)]=hits[hits[:,2]<60,2]
    tread={}
    for z in [11.011,13.011,14.011,19.011,21.011,21.511,22.011]:
        q=rayx(67.111,z)[[0,-1]]
        tread[str(z)]={"rear_front_x":q[:,0],"rear_front_rgb":rgb(q[:,3:])}
    metrics=dict(topology=meta,horizontal_sections=qprofiles,boot=foot,rim_and_laces=rims,lower_leg_profile=details,
                 foot_profile_z_at_Y67=foot_base,tread_profile_at_Y67=tread,ground=bottom_stats)
    binned=np.digitize(b,[.5,1,2,3,4,6],right=True)+1
    binned[~np.isfinite(b)]=0
    cutline=lines[54.111]
    facing=cutline[(cutline[:,:,0].min(1)>35)&(cutline[:,:,2].min(1)<294)&(cutline[:,:,2].max(1)>213)]
    chart=dict(sections=overlays,
        cuff=facing[:,:,[0,2]].round(4),Xgap=cuff[1:3,0],
        img=binned.tolist(),grid=[float(gx[0]),float(gy[0]),float(gx[1]-gx[0])],
        center=region[index],sign=sign)
    return metrics,chart

def plain(data):
    if isinstance(data,dict):return {k:plain(v) for k,v in data.items()}
    if isinstance(data,(list,tuple)):return [plain(v) for v in data]
    if isinstance(data,np.ndarray):return plain(data.tolist())
    if isinstance(data,(np.floating,float)):return round(float(data),6)
    if isinstance(data,np.integer):return int(data)
    return data

if __name__=="__main__":
    digest=hashlib.sha256()
    with INPUT.open("rb") as src:
        for part in iter(lambda:src.read(1024*1024),b""):
            digest.update(part)
    assert digest.hexdigest()=="6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b"
    record=dict(sha256=digest.hexdigest(),unit_BU=.001,axes="X front / Y actor left / Z up",
        plane_note="Vertical planes abs(Y) as labeled. Horizontal section heights are label + 0.001 in the declared units.",
        sampling="Vertical bottom ray grid, 0.5 spacing. X front [61,103), heel [-3,34), abs Y [55,80). Ordered percentiles 0/10/50/90/100.",
        region="Faces with all vertices at X > -30, 4 < signed Y < 115, Z < 518, grouped by shared edges. Exact positions across UV seams.")
    charts={}
    for side,sign in [("right",-1),("left",1)]:
        record[side],charts[side]=leg_stats(sign)
    (ROOT/"measurements.json").write_text(json.dumps(plain(record),ensure_ascii=False,indent=2)+"\n")
    if "--plots" in sys.argv:print(json.dumps(plain(charts),separators=(',',':'))) 

