"""Lightweight posterior neck comparison. In E02-neck run python3 -B team/01/check.py work/name.npz."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re

import numpy as np

HERE = Path(__file__).resolve().parent
WORK = HERE.parents[1]/'work'
spec=importlib.util.spec_from_file_location('neck_extra',HERE/'extra.py')
extra=importlib.util.module_from_spec(spec)
spec.loader.exec_module(extra)
with np.load(WORK/'neck.npz',allow_pickle=False) as source:
    V0=source['v']
    F=source['f']
    IDS=source['ids']
    FACE_IDS=source['faces']
with np.load(WORK/'shirt.npz',allow_pickle=False) as source:
    SHIRT=source['v']
    SHIRT_F=source['f']

HEIGHTS=np.arange(7200,7841,dtype='d')/8000  # world Z=.9000..9800, spacing .000125
Y_OFFSETS=np.arange(-14,15,2)*.001
YAW=np.array([-60,-45,-30,-15,0,15,30,45,60])
BANDS={'collar':(.913,.9265),'base':(.9265,.9355),'join':(.9355,.9405),
       'upper':(.9405,.9505),'nape':(.9505,.9655),'high':(.9655,.9765)}


def sha(a):
    return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()


def edges(f,n):
    a=f.ravel()
    b=np.roll(f,-1,axis=1).ravel()
    keys=np.minimum(a,b).astype('i8')*n+np.maximum(a,b)
    order=np.argsort(keys)
    unique,starts,counts=np.unique(keys[order],return_index=True,return_counts=True)
    if counts.max()>2:
        raise ValueError('nonmanifold source')
    e=np.column_stack(divmod(unique,n)).astype('i')
    pairs=starts[counts==2]
    return e,np.unique(e[counts==1]),order[pairs]//3,order[pairs+1]//3


EDGES,RIM,I,J=edges(F,len(V0))
SHIRT_EDGES=edges(SHIRT_F,len(SHIRT))[0]


def scan(p,q):
    """Enumerate all height-plane intersections of a set of nonhorizontal segments."""
    za,zb=p[:,2],q[:,2]
    lo=np.searchsorted(HEIGHTS,np.minimum(za,zb))
    hi=np.searchsorted(HEIGHTS,np.maximum(za,zb),side='right')
    count=np.where(za!=zb,hi-lo,0)
    leg=np.repeat(np.arange(len(p)),count)
    h=np.arange(len(leg))+np.repeat(lo-np.cumsum(count)+count,count)
    t=(HEIGHTS[h]-za[leg])/(zb[leg]-za[leg])
    xy=p[leg,:2]+t[:,None]*(q[leg,:2]-p[leg,:2])
    return h,xy


def silhouettes(v,e):
    """Posterior support functions. For 0 degrees the result is min X."""
    h,xy=scan(v[e[:,0]],v[e[:,1]])
    rad=np.radians(YAW)
    out=np.full((len(YAW),len(HEIGHTS)),np.inf)
    for k,(a,b) in enumerate(zip(np.cos(rad),np.sin(rad))):
        np.minimum.at(out[k],h,xy[:,0]*a+xy[:,1]*b)
    out[~np.isfinite(out)]=np.nan
    return out


def sagittal(v,f,y=Y_OFFSETS):
    """Constant-Y sections of actual triangles. Retain the most posterior X at each height."""
    yy=v[f,1]
    left,right=yy.min(1),yy.max(1)
    out=np.full((len(y),len(HEIGHTS)),np.inf)
    for k,offset in enumerate(y):
        tri=f[(left<=offset)&(offset<right)]
        a=tri.ravel()
        b=np.roll(tri,-1,axis=1).ravel()
        use=(v[a,1]>offset)!=(v[b,1]>offset)
        a,b=a[use],b[use]
        t=(offset-v[a,1])/(v[b,1]-v[a,1])
        hits=(v[a]+t[:,None]*(v[b]-v[a])).reshape(-1,2,3)
        h,xy=scan(hits[:,0],hits[:,1])
        np.minimum.at(out[k],h,xy[:,0])
    out[~np.isfinite(out)]=np.nan
    return out


def metric(curves,offset=8):
    """Signed turn angles and sag from a centered chord. Positive denotes an outward bulge."""
    a,b,c=curves[:,:-2*offset],curves[:,offset:-offset],curves[:,2*offset:]
    h=offset/8000
    left=(b-a)/h
    right=(c-b)/h
    turn=np.degrees(np.arctan(right)-np.arctan(left))
    curvature=(right-left)/h/(1+(.5*(right+left))**2)**1.5
    return HEIGHTS[offset:-offset],turn,(a+c)*.5-b,curvature


def unit(v):
    return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1.e-28)


def angle(n,m):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(n,m),axis=1),(n*m).sum(1)))


def tri(v):
    p,q,r=v[F].transpose(1,0,2)
    area=np.cross(q-p,r-p)
    return unit(area),np.linalg.norm(area,axis=1)*.5


def stats(a):
    return dict(zip(('min','median','p95','p99','max'),np.percentile(a,[0,50,95,99,100]).tolist()))


def mesh(v):
    old=V0.astype('d')
    delta=v-old
    d=np.linalg.norm(delta,axis=1)
    changed=d>0
    touched=changed[F].any(1)
    n0,a0=tri(old)
    n,a=tri(v)
    turn=angle(n0,n)
    fold=angle(n[I],n[J])
    fold0=angle(n0[I],n0[J])
    reversed_faces=(n*n0).sum(1)<=0
    moved=np.flatnonzero(changed)
    seam=touched[I]^touched[J]
    report=dict(vertices=len(v),triangles=len(F),max_displacement_BU=float(d.max()),
                moved=int(changed.sum()),moved_on_cut=int(changed[RIM].sum()),
                touched_triangles=int(touched.sum()),zero_area=int((a<=0).sum()),
                min_area_BU2=float(a.min()),nonpositive_normal_dot=int(reversed_faces.sum()),
                reversed_face_ids=FACE_IDS[reversed_faces][:20].tolist(),
                ratio=stats(a/a0),rotation_deg=stats(turn),fold_before_deg=stats(fold0),fold_after_deg=stats(fold))
    if len(moved):
        worst=int(d.argmax())
        report.update(max_vertex_id=int(IDS[worst]),max_delta_BU=delta[worst].tolist(),
                      changed_before_bounds_BU=[old[moved].min(0).tolist(),old[moved].max(0).tolist()],
                      changed_after_bounds_BU=[v[moved].min(0).tolist(),v[moved].max(0).tolist()],
                      edited_ratio=stats((a/a0)[touched]),edited_rotation_deg=stats(turn[touched]),
                      worst_rotation_face_id=int(FACE_IDS[turn.argmax()]))
    for name,mask in [('patch',touched[I]|touched[J]),('seam',seam)]:
        if mask.any():
            report[name]=dict(edges=int(mask.sum()),before_deg=stats(fold0[mask]),after_deg=stats(fold[mask]),
                              added_ge_30=int(((fold0<30)&(fold>=30)&mask).sum()),
                              max_increase_deg=float((fold-fold0)[mask].max()))
    report['ok']=not(report['zero_area'] or report['nonpositive_normal_dot'] or report['moved_on_cut'])
    return report


def summarize(matrix,labels,lo,hi,step=8):
    levels,turn,sag,curvature=metric(matrix,step)
    inside=(levels>=lo)&(levels<hi)
    def peak(sign):
        masked=np.where(inside,turn*sign,np.nan)
        i,j=np.unravel_index(np.nanargmax(masked),turn.shape)
        return dict(present=bool(masked[i,j]>0),section=float(labels[i]),z_BU=float(levels[j]),turn_deg=float(turn[i,j]),
                    sag_BU=float(sag[i,j]),curvature_per_BU=float(curvature[i,j]))
    values=turn[:,inside]
    return dict(outward=peak(1),inward=peak(-1),outward_samples=int((values>0).sum()),
                finite_samples=int(np.isfinite(values).sum()),peak_abs_deg=float(np.nanmax(np.abs(values))),
                p95_abs_deg=float(np.nanpercentile(np.abs(values),95)),
                rms_deg=float(np.sqrt(np.nanmean(values**2))),
                max_abs_curvature_per_BU=float(np.nanmax(np.abs(curvature[:,inside]))))


def summary(v):
    y=sagittal(v,F)
    silhouettes_by_angle=silhouettes(v,EDGES)
    domains={'sagittal':(y,Y_OFFSETS),'silhouette':(silhouettes_by_angle,YAW)}
    data={name:{key:summarize(matrix,labels,lo,hi) for key,(matrix,labels) in domains.items()}
          for name,(lo,hi) in BANDS.items()}
    for step in (4,8,16):
        data['back_'+str(step)]={key:summarize(m,labels,.930,.941,step)
                                for key,(m,labels) in domains.items()}
    return data,y,silhouettes_by_angle


BEFORE,BASE_Y,BASE_SIL=summary(V0.astype('d'))


def evaluate(v):
    """Compare a same-order world-coordinate (28060,3) array to the frozen local neck."""
    v=np.asarray(v)
    if v.shape!=V0.shape or not np.issubdtype(v.dtype,np.floating) or not np.isfinite(v).all():
        raise ValueError('expected same-order, finite Nx3 floating point world coordinates')
    v=v.astype('d')
    geometry=mesh(v)
    touched=((v!=V0).any(axis=1))[F].any(axis=1)
    affected=v[F[touched]]
    contact=extra.collar(affected,SHIRT[SHIRT_F])
    radial=extra.radial(v,F,RIM)
    radial['edits_inside_band']=bool(not len(affected) or
        (affected[:,:,2].min()>=.925 and affected[:,:,2].max()<=.951))
    after,cur_y,cur_sil=summary(v)
    limits={}
    for k,(lo,hi) in BANDS.items():
        z=(HEIGHTS>=lo)&(HEIGHTS<hi)
        limits[k]=dict(sagittal_max_movement_BU=float(np.nanmax(np.abs(cur_y[:,z]-BASE_Y[:,z]))),
                       silhouette_max_movement_BU=float(np.nanmax(np.abs(cur_sil[:,z]-BASE_SIL[:,z]))))
    return dict(ok=geometry['ok'],mesh=geometry,before=BEFORE,after=after,outline_shift=limits,
                collar=contact,radial=radial,
                original_sha256=sha(V0),candidate_xyz_float64_sha256=sha(v),
                method=dict(heights_BU=[.900,.980],sampling_step_BU=.000125,
                            sagittal_y_BU=Y_OFFSETS.tolist(),silhouette_degrees=YAW.tolist(),
                            bands_world_z_BU=BANDS,default_half_chord_BU=.001,
                            back_half_chords_BU={'back_4':.0005,'back_8':.001,'back_16':.002}),
                scope='ok 检查原切口、退化与翻转。radial 单列后颈带角度覆盖，collar 仅查变化面与上衣局部。完整身体及外观另验。')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('candidate',type=Path,nargs='?',default=WORK/'neck.npz')
    ap.add_argument('--label',help='filename stem for JSON')
    args=ap.parse_args()
    path=args.candidate.resolve()
    if path.suffix not in ('.npz','.npy') or not path.is_relative_to(HERE.parents[1]):
        ap.error('input must be a local E02-neck patch')
    label=args.label or path.stem
    if not re.fullmatch('[0-9a-zA-Z_-]+',label):
        ap.error('expected plain label')
    if path.suffix=='.npy':
        v=np.load(path,allow_pickle=False)
    else:
        with np.load(path,allow_pickle=False) as candidate:
            v=candidate['v']
            for name,original in [('f',F),('ids',IDS),('faces',FACE_IDS)]:
                if name in candidate and not np.array_equal(candidate[name],original):
                    raise ValueError('inconsistent '+name)
    report=evaluate(v)
    report.update(input_file=str(path.relative_to(HERE.parents[1])),input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  support_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (HERE/'extra.py',WORK/'neck.npz',WORK/'shirt.npz')})
    (HERE/(label+'.json')).write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
    print(label,'ok',report['ok'],'moved',report['mesh']['moved'],'reversals',report['mesh']['nonpositive_normal_dot'])
    for key in ('sagittal','silhouette'):
        print(key,[(zone,round(report['before'][zone][key]['peak_abs_deg'],3),
                    round(report['after'][zone][key]['peak_abs_deg'],3)) for zone in BANDS])
    return 0 if report['ok'] else 1


if __name__=='__main__':
    raise SystemExit(main())
