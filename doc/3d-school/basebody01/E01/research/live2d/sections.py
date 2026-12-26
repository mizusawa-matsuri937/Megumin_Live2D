"""Sample only scalar opacity on horizontal cross-sections of intact default outfits."""
import numpy as np
from PIL import Image
from pathlib import Path
import hashlib,json,zipfile,subprocess
ROOT=Path(__file__).resolve().parents[6]
HERE=Path(__file__).resolve().parent
JSC='/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc'
CORE=ROOT/'Megumin_Live2D_Studio/vendor/live2dcubismcore.min.js'
DRIVER=ROOT/'tools/task6/cubism_headless.mjs'
step=.25
xx=np.arange(-800,800,step)+step*.5
def digest(data):
    return hashlib.sha256(data).hexdigest()
def source(job,z):
    p=Path(job["mocPath"])
    fd=ROOT/p
    out={'mocPath':str(p),'default_visible_mesh_bbox':job['visible_bbox'],'core':job['coreVersion'],'files':{}}
    cfg=json.loads(next(fd.parent.glob("*.model3.json")).read_text())
    for f in [fd]+[fd.parent/sub for sub in cfg['FileReferences']['Textures']]:
        sub=f.relative_to(fd.parent).as_posix()
        inzip=p.stem+'/'+sub
        cur=f.read_bytes()
        record={'model_sha256':digest(cur),'model_bytes':len(cur)}
        if inzip in z.namelist():
            orig=z.read(inzip)
            record.update(origin_sha256=digest(orig),origin_bytes=len(orig),difference_bytes=sum(a!=b for a,b in zip(cur,orig))+abs(len(cur)-len(orig)))
        else:record.update(origin_sha256=None)
        out['files'][sub]=record
    return out
def prep(job):
    p=ROOT/Path(job['mocPath']).parent
    cfg=json.loads(next(p.glob("*.model3.json")).read_text())
    tex=[np.asarray(Image.open(p/sub).getchannel("A"),dtype=np.float32)/255 for sub in cfg['FileReferences']['Textures']]
    tris=[]
    for d in sorted(job['drawables'],key=lambda r:r['renderOrder']):
        if not d['visible'] or d['opacity']<.001 or not d['active_bbox']:continue
        v=np.asarray(d['vertexPositions']).reshape(-1,2)
        uv=np.asarray(d['vertexUvsTopOrigin']).reshape(-1,2)
        tx=tex[d['textureIndex']]
        indices=np.asarray(d['indices']).reshape(-1,3)
        tri=v[indices]
        det=((tri[:,1,0]-tri[:,0,0])*(tri[:,2,1]-tri[:,0,1])-(tri[:,2,0]-tri[:,0,0])*(tri[:,1,1]-tri[:,0,1]))
        valid=np.abs(det)>1e-6
        tri=tri[valid];tuv=uv[indices[valid]]
        if len(tri)==0:continue
        tris.append((d,tri,tuv,tx,tri[:,:,1].min(axis=1),tri[:,:,1].max(axis=1),det[valid]))
    return tris
def section(t,y):
    owners=np.full(xx.size,-1,int)
    coverage=np.zeros(xx.size)
    parts={}
    for k,(d,tri,tuv,tx,low,high,dets) in enumerate(t):
        if y<d['active_bbox'][1] or y>d['active_bbox'][3]:continue
        weights=np.zeros(xx.size)
        for i in np.where((low<=y)&(high>=y))[0]:
            (ax,ay),(bx,by),(cx,cy)=tri[i]
            lo=np.searchsorted(xx,min(ax,bx,cx));hi=np.searchsorted(xx,max(ax,bx,cx),side="right")
            if hi<=lo:continue
            x=xx[lo:hi];det=dets[i]
            b=((x-ax)*(cy-ay)-(cx-ax)*(y-ay))/det
            c=((bx-ax)*(y-ay)-(x-ax)*(by-ay))/det
            a=1-b-c
            good=(a>=-1e-7)&(b>=-1e-7)&(c>=-1e-7)
            if not np.any(good):continue
            uv=np.array([a[good],b[good],c[good]]).T@tuv[i]
            u=np.clip(uv[:,0]*tx.shape[1]-.5,0,tx.shape[1]-1.001)
            v=np.clip(uv[:,1]*tx.shape[0]-.5,0,tx.shape[0]-1.001)
            x0=u.astype(int);y0=v.astype(int);fu=u-x0;fv=v-y0
            val=(1-fv)*((1-fu)*tx[y0,x0]+fu*tx[y0,x0+1])+fv*((1-fu)*tx[y0+1,x0]+fu*tx[y0+1,x0+1])
            weights[lo:hi][good]=val*d['opacity']
        parts[d['id']]=weights
        if d["maskCount"]:
            masks=[m for m in d["masks"]]
            # Facial masks do not cross the measured body sections.
            assert d['parentPartId'] in ['PartCheek','PartEyeR','PartEyeL','PartHead','PartMouth','PartMouth2','PartEyebrow','PartEyebrow2']
            continue
        owners[weights>=.5]=k
        coverage+=(1-coverage)*weights
    spans=[]
    jumps=np.diff(np.r_[0,coverage>=.5,0])
    for lo,hi in zip(np.where(jumps>0)[0],np.where(jumps<0)[0]):
        if hi-lo<5:continue
        idx=owners[lo:hi];idx=idx[idx>=0]
        if len(idx)==0:continue
        groups=[]
        for key in idx:
            tag=t[key][0]['parentPartId']
            if not groups or groups[-1][0]!=tag:groups.append([tag,step])
            else:groups[-1][1]+=step
        spans.append(dict(x0=float(xx[lo]-step/2),x1=float(xx[hi-1]+step/2),width=float((hi-lo)*step),owners=groups))
    return spans,parts

def run(payload,tmp):
    (tmp/'input.json').write_text(json.dumps(payload))
    subprocess.run([JSC,'-m',str(DRIVER),'--',str(tmp/'input.json'),str(tmp/'result.json')],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    return json.loads((tmp/'result.json').read_text())
def check_changes(z,j,tmp):
    path=Path(j["mocPath"])
    cp=tmp/'original.moc3'
    cp.write_bytes(z.read(path.stem+'/'+path.name))
    orig=run(dict(mode='inspect',mocPath=str(cp),includeDrawables='*'),tmp)
    d0={d['id']:d for d in orig['drawables']}
    items=['vertexPositions','vertexUvsTopOrigin','textureIndex','indices','visible','opacity','drawOrder','renderOrder']
    changes={}
    for d in j['drawables']:
        other=d0[d['id']]
        diff=[key for key in items if d.get(key)!=other.get(key)]
        if len(diff):changes[d['id']]=diff
    return changes
def full_check(j,tmp):
    # Unchanged model and outfit. No opacity overrides, cropped views or output images.
    p=ROOT/Path(j['mocPath']).parent
    cfg=json.loads(next(p.glob("*.model3.json")).read_text())
    tex=[]
    for i,t in enumerate(cfg['FileReferences']['Textures']):
        image_file=Image.open(p/t)
        file=tmp/('layer'+str(i)+'.rgba')
        file.write_bytes(image_file.convert("RGBA").tobytes())
        tex.append(dict(width=image_file.width,height=image_file.height,rgbaPath=str(file)))
    buf=tmp/'full.rgba'
    run(dict(mode='render',mocPath=j["mocPath"],textures=tex,width=3000,height=4500,outputRgbaPath=str(buf)),tmp)
    a=np.memmap(buf,dtype=np.uint8,mode='r',shape=(4500,3000,4))
    out=a.copy()
    del a
    return out
def validate(rows,frame):
    h,w,_=frame.shape
    maxerr=0;checked=0
    for r in rows:
        y=r['y']
        line=frame[2250-y-1,:,3]>=128
        runs=np.diff(np.r_[0,line,0])
        lo=np.where(runs>0)[0]-1500;hi=np.where(runs<0)[0]-1500
        for s in r["spans"]:
            if s["width"]<15: continue
            if len(lo)==0:continue
            errs=[min(abs(lo-s["x0"])),min(abs(hi-s["x1"]))]
            maxerr=max(maxerr,*errs);checked+=1
    return dict(checked_intervals=checked,max_edge_delta_live_units=float(maxerr),note="Whole 3000 by 4500 Cubism render, row sample offset +0.5. Shorter runs under 15 Live2D units excluded.")
def measure(job,tri):
    def first(begin,end,dirn,pred):
        for y in range(begin,end,dirn):
            rr,parts=section(tri,y)
            if pred(rr,parts):return y
    top=first(2200,1800,-1,lambda r,p:bool(r))
    chin=first(1190,1210,1,lambda r,p:p.get('ArtMesh150',np.zeros(1)).max()>.5)
    bottom=first(-1810,-1700,1,lambda r,p:bool(r))
    return dict(top_including_hat=top,chin=chin,bottom_including_shoes=bottom)
def abc(row,k):
    if k=='span':return row[-1]['x1']-row[0]['x0']
    if k=='center':
        m=next(a for a in row if a['x0']<0 and a['x1']>0)
        if any('PartArm' in name for name,wid in m['owners']):return None
        return m['width']
    if k=='arm':
        m=[a for a in row if a['x0']>0 and any('PartArm' in name and wid>10 for name,wid in a["owners"])]
        return max((a['width'] for a in m),default=None)
    if k=='leg':
        m=[a for a in row if a['x0']>0 and any('PartFoot' in name and wid>10 for name,wid in a["owners"])]
        return max((a['width'] for a in m),default=None)
def compare(records):
    data=json.loads((HERE.parent/'identity-preview-2.json').read_text())
    factor=.205/628
    table=[]
    for k,zvals in [('span',[.9095,.90,.88]),('center',[.76,.75,.74,.73,.72]),('arm',[.76,.75,.74,.73,.72,.70,.68,.66,.64,.62,.61]),('leg',[.38,.3,.08])]:
        for z in zvals:
            y=round(1195+(z-.9505)/factor)
            entry={'scope':k,'approx_z_BU':z,'model_y':y}
            for name,rec in records.items():
                spans=next(a['spans'] for a in rec['rows'] if a['y']==y)
                width=abc(spans,k)
                if width is None:continue
                entry[name]={'width_model_units':width,'width_BU':round(width*factor,6)}
            for name,rec in data['checks'].items():
                sect=next(a for a in rec['front']['sections'] if a['z_nominal_BU']==z)
                if k=='span':w=sect['outer_span_BU']
                elif k=='center':w=(sect['spans'][-2]['x_px'][1]-sect['spans'][1]['x_px'][0])*1.227/1280
                elif k=='arm':w=sect['spans'][-1]['width_BU']
                elif k=='leg':w=sect['spans'][-1]['width_BU']
                entry[name]={"width_BU":round(w,6)}
            table.append(entry)
    return table
def arm_correction(tri):
    out=[]
    def arm(y):
        spans,_=section(tri,y)
        a=next(a for a in spans if a['x0']>0 and any('PartArm' in name and wid>10 for name,wid in a['owners']))
        return (a['x0']+a['x1'])/2,a['width']
    for z in (.76,.75,.74,.73,.72,.70,.68,.66,.64,.62,.61):
        y=round(1195+(z-.9505)*628/.205)
        x,w=arm(y)
        slope=(arm(y+10)[0]-arm(y-10)[0])/20.
        out.append(dict(z=z,y=y,x=x,slope=slope,horizontal_BU=w*.205/628,normal_approx_BU=float(w*.205/628/np.hypot(1,slope))))
    return out
def create():
    from tempfile import TemporaryDirectory
    stats={}
    jobs=json.loads((HERE/'jobs.json').read_text())
    with zipfile.ZipFile(ROOT/'Megumin_Live2d.zip') as z,TemporaryDirectory(dir=HERE) as temp:
        tmp=Path(temp)
        current=run(jobs,tmp)
        for j in current['results']:
            name=Path(j['mocPath']).parent.name[8:]
            rec=source(j,z)
            stats[name]=rec
            changes=check_changes(z,j,tmp);rec['changed_default_drawables']=changes
            tri=prep(j)
            anchors=measure(j,tri)
            rec["anchors"]=anchors
            if name=="Swimsuit":rec["arm_projected_correction"]=arm_correction(tri)
            frame=full_check(j,tmp)
            ys=set([1170,1090,1070,1050,1030,1010,990,950,850,750,700,670,630,590,560,530,490,460,420,380,340,290,240,200,170,130,-310,-400,-550,-620,-700,-780,-900,-1000,-1200,-1400,-1550])
            ys.update(round(1195+(z-.9505)*628/.205) for z in [.9095,.9,.88,.76,.75,.74,.73,.72,.70,.68,.66,.64,.62,.61,.38,.3,.08])
            rec['rows']=[dict(y=y,spans=section(tri,y)[0]) for y in sorted(ys,reverse=True)]
            rec['full_render_control']=validate(rec['rows'],frame)
            if name=='Pajamas':
                rec['clothing_color_sample_pajama_leg']=frame[2250+620,1500+180,:3].tolist()
            print(name,anchors,'changes',[(k,v[:4])for k,v in changes.items()if any(q not in ('drawOrder','renderOrder')for q in v)][:15],rec['full_render_control'],rec.get('clothing_color_sample_pajama_leg'))
            del frame
    assert stats["Swimsuit"]["anchors"]["top_including_hat"]==stats["Pajamas"]["anchors"]["top_including_hat"]==1823
    assert all(rec["anchors"]["chin"]==1195 for rec in stats.values())
    result=dict(scale_BU_per_Live2D_unit=.205/628,driver_sha256=digest(DRIVER.read_bytes()),core_sha256=digest(CORE.read_bytes()),preview_metas_sha256=digest((HERE.parent/'identity-preview-2.json').read_bytes()),records=stats,comparison=compare(stats))
    for row in result['comparison']:
        print(row['scope'],row['approx_z_BU'],row['model_y'],[row.get(key,{}).get('width_BU') for key in ('Swimsuit','Pajamas','School_Outfit','K','S')])
    (HERE/'measured.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
if __name__=='__main__':create()
