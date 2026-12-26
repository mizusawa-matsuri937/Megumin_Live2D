"""Sections and orthographic coverage of the C26B crimp. No scene writes."""
from pathlib import Path
import hashlib,json
import numpy as np
from section import load,vertical,obj,D,OLD,B,VIEWS
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
CAMS=read(VIEWS)
def proj(key):
    rig=CAMS['color/'+key]['rig']
    w,h=rig['size'][:2]
    r=np.array(rig['xf'])
    p=np.array(rig['projection'])
    scale=np.array([w*.5*p[0,0],-h*.5*p[1,1]])
    offset=np.array([w/2.,h/2.])
    def flat(v):return (v-r[:3,3])@np.linalg.inv(r[:3,:3]).T[:,:2]*scale+offset
    return flat
def slice_segments(t,axis,h):
    ok=(t[:,:,axis].min(1)<=h)&(t[:,:,axis].max(1)>h)
    p=t[ok];q=p[:,:,axis]
    i,j=np.where((q>h)!=(q[:,[1,2,0]]>h))
    a=p[i,j];b=p[i,(j+1)%3]
    s=(h-a[:,axis])/(b[:,axis]-a[:,axis])
    return (a*(1-s)[:,None]+b*s[:,None]).reshape(-1,2,3)
def front_check():
    plate=load('bridge')['verts'].astype(float)
    gold=load('gold')
    # The entire projected plate must lie inside a real closed section through the brooch.
    # Every half-space facing the center must contain the projected plate.
    sx=.10975
    g=gold['verts'][gold['faces']].astype(float)
    lines=slice_segments(g,0,sx)
    pts=lines.reshape(-1,3)
    _,ix,cnt=np.unique(np.round(pts,12),axis=0,return_counts=True,return_inverse=True)
    assert np.all(cnt==2)
    pairs=ix.reshape(-1,2)
    order={int(a):set() for a in np.unique(ix)}
    for x,y in pairs:order[int(x)].add(int(y));order[int(y)].add(int(x))
    seen=set();queue=[0]
    while queue:
        i=queue.pop()
        if i in seen:continue
        seen.add(i);queue.extend(order[i]-seen)
    assert len(seen)==len(cnt)
    flat=proj('front')
    eye=np.array(CAMS['color/front']['rig']['xf'])[:3,2]
    margin=(pts@eye).min()-(plate@eye).max()
    assert margin>0
    projection=flat(plate)
    ends=flat(pts).reshape(-1,2,2)
    center=flat(np.array([sx,0,.8428]))
    w=ends[:,1]-ends[:,0]
    normal=np.stack((-w[:,1],w[:,0]),axis=1)
    normal/=np.linalg.norm(normal,axis=1)[:,None]
    side=np.einsum('ij,ij->i',center-ends[:,0],normal)
    normal*=np.sign(side[:,None])
    # Testing each inward half-space also covers the interior of every projected triangle.
    score=projection@normal.T-np.einsum('ij,ij->i',ends[:,0],normal)[None,:]
    minimum=score.min(axis=1)
    assert minimum.min()>0
    return dict(view='front',section_x_BU=sx,section_segment_count=len(lines),closed_loops=1,
      vertices=len(plate),min_projected_margin_px=float(minimum.min()),min_eye_depth_clearance_BU=float(margin),
      outside=int((minimum<=0).sum()))
def screen_spans(name,key,xs):
    d=load(name)
    q=proj(key)(d['verts'].astype(float))[d['faces']]
    lo=q[:,:,0].min(1);hi=q[:,:,0].max(1)
    out=[]
    for x in xs:
        s=vertical(q[(lo<=x)&(hi>x)],x)
        out.append(sorted([a.tolist() for a in s if a[1]>346 and a[0]<363]))
    return out
def columns(key,center):
    # Per column this computes intervals of projected triangles rather than hit/miss at
    # discrete heights, and verifies coverage from the support to the full ribbon root.
    xs=center-2+(np.arange(5*64)+.5)/64
    parts={name:screen_spans(name,key,xs) for name in ['seat','bridge','tailR','tailL']}
    run=[]
    for i,x in enumerate(xs):
        a=parts['seat'][i];b=parts['bridge'][i]
        assert len(a)==1 and len(b)==1
        old=[v[0] for t in ('tailR','tailL') for v in parts[t][i]]
        run.append(dict(x_px=float(x),seat_bottom_px=a[0][1],bridge_coverage_px=b[0],
             seat_overlap_px=a[0][1]-b[0][0],tail_top_px=min(old) if old else None,
             tail_overlap_px=b[0][1]-min(old) if old else None))
    upper=min(v['seat_overlap_px'] for v in run)
    low=min(v['tail_overlap_px'] for v in run if v['tail_top_px'] is not None)
    assert upper>0
    eye_window_lo,eye_window_hi=352.,357.
    thin=[r for r in run if r["tail_overlap_px"] is not None and r["tail_overlap_px"]<0]
    in_window=[r for r in run if r['bridge_coverage_px'][0]>eye_window_lo or r['bridge_coverage_px'][1]<eye_window_hi]
    return dict(view=key,lateral_subcolumns=len(xs),minimum_upper_overlap_px=upper,
         central_rows_352_356_incomplete_subcolumns=len(in_window),
         minimum_lower_overlap_px_including_silhouette=low,subcolumns_with_tail=sum(int(v['tail_top_px'] is not None) for v in run),
         beyond_window_outline=thin,
         sample_columns=run[31::64])
def former_gaps(key):
    views=read(B/'stageC2-6'/'qa'/'clasp.json')['views']
    columns=next(v for v in views if v['view']==key)['columns']
    rows=[]
    for c in columns:
        spans=c['spans']
        for k in range(1,len(spans)-1):
            if spans[k-1]['id']==20 and spans[k]['id']==-1 and spans[k+1]['id'] in (14,15):
                x=c['x']+.5
                a,b=spans[k]['start_y'],spans[k]['end_y']
                coverage=screen_spans('bridge',key,[x])[0]
                assert len(coverage)==1
                start,end=coverage[0]
                rows.append(dict(column=c['x'],old_air_y=[a,b],new_bridge_y=[start,end],continuous_overlap=bool(start<a and end>b)))
    assert len(rows)==5 and all(x['continuous_overlap'] for x in rows)
    return rows

def cuts(lines,axis,s):
    active=(lines[:,0,axis]>s)!=(lines[:,1,axis]>s)
    a=lines[active,0];b=lines[active,1]
    u=(s-a[:,axis])/(b[:,axis]-a[:,axis])
    q=(a+(b-a)*u[:,None])[:,1-axis]
    return np.sort(q).tolist()

def section(y):
    result={}
    for key in ['seat','gold','tailL' if y>0 else 'tailR','bridge']:
        d=load(key)
        arr=slice_segments(d['verts'][d['faces']].astype(float),1,y)
        xz=arr[:,:,[0,2]]
        result[key]=dict(segment_count=len(xz),x_surface_hits_at_z_083765_BU=cuts(xz,1,.83765),
            z_surface_hits_at_x_01056_BU=cuts(xz,0,.1056))
    return result
def main():
    meta=read(B/'stageC2-6'/'qa'/'objects.json')['objects']
    check={}
    for k,number in [('gold',19),('seat',20),('tailL',14),('tailR',15),('mantle',5)]:
        m=load(k)
        check[k]=dict(world=hashlib.sha256(m['verts'].tobytes()).hexdigest(),faces=hashlib.sha256(m['faces'].tobytes()).hexdigest())
        assert check[k]['world']==meta[number]['world_sha256']
        assert check[k]['faces']==meta[number]['faces_sha256']
    report=dict(file='bridge.npz',sha256=sha(D/'bridge.npz'),materials=['gold_rim'],originals=check,
        dimensions_BU=np.ptp(load('bridge')['verts'].astype(float),axis=0).tolist(),front=front_check(),
        lateral=[columns(k,c) for k,c in [('r90',755),('l90',364)]],
        old_column_gaps={k:former_gaps(k) for k in ('r90','l90')},
        sections=[dict(y_BU=y,parts=section(y)) for y in [.00008,.001,.004,.007,.010,-.001,-.004,-.007,-.010]])
    print(report['front'])
    for row in report['lateral']:print({k:v for k,v in row.items() if k!='sample_columns'})
    (D/'inspection.json').write_text(json.dumps(report,indent=2)+'\n')
    for row in report['lateral']:assert row['central_rows_352_356_incomplete_subcolumns']==0
if __name__=='__main__':main()

