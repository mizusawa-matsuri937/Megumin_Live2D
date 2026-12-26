from source import *
def masks(rgb):
    r,g,b=rgb.astype('i2').transpose(2,0,1)
    return dict(gold=(r>140)&(g>86)&(g>b+19)&(r>b+60),
                berry=(r>=94)&(r>g+53)&(r>b+36)&(g<100),
                skin=(r>198)&(g>=170)&(g>b+7)&(r>b+46),
                pink=(r>131)&(g>85)&(b>=g-5),
                dark=(r>20)&(r<91)&(g<65)&(b<76)&(b>g))
def runs(row):
    idx=np.flatnonzero(np.diff(np.r_[0,row,0]))
    return idx.reshape(-1,2)
def strongest(v,z):
    bands=runs(v)
    if len(bands)==0:return None
    return max(bands,key=lambda ab:ab[1]-ab[0])
def smooth(a,s):
    k=np.fft.rfftfreq(len(a))
    return np.fft.irfft(np.fft.rfft(a)*np.exp(-2*np.pi**2*s*s*k*k),n=len(a))
def fit_brooch(d):
    x=d['front_x']
    z0=.8425;y0=.0003
    for _ in range(5):
        t=np.arange(360)*np.pi/180;r=np.arange(.014,.024,.00010)
        py=y0+np.cos(t)[:,None]*r;pz=z0+np.sin(t)[:,None]*r
        iy=(py+.215)*2000;iz=(pz-.680)*2000
        i=np.floor(iz).astype(int);j=np.floor(iy).astype(int)
        h=iz-i;w=iy-j
        depth=(x[i,j]*(1-w)+x[i,j+1]*w)*(1-h)+(x[i+1,j]*(1-w)+x[i+1,j+1]*w)*h
        slope=depth[:,:-10]-depth[:,10:]
        k=np.argmax(slope,axis=1);dv=slope[np.arange(len(k)),k];rr=r[k+5]
        sel=dv>.0025
        u=py[np.arange(len(k)),k+5][sel];v=pz[np.arange(len(k)),k+5][sel]
        c=np.linalg.lstsq(np.stack([u*2,v*2,np.ones(len(u))],1),u*u+v*v,None)[0]
        y0,z0=c[:2]
    return dict(y=float(y0),z=float(z0),radius=float(np.sqrt(c[2]+y0*y0+z0*z0)),radius_quantiles=np.quantile(rr[sel],[.1,.5,.9]).tolist(),inliers=int(sel.sum()),x_front=float(np.nanmax(x)))
def lines(d):
    z=d['z'];ang=d['theta'];R=d['R'];rgb=d['RGB']
    m=masks(rgb)
    valid=(np.minimum(ang,2*np.pi-ang)>np.deg2rad(15))
    b=np.full((len(ang),9),np.nan)
    for j in range(len(ang)):
        g=strongest(m['gold'][:,j]&(z>.800)&(z<.876),z)
        if g is None:valid[j]=False;continue
        i,k=g
        visible_red=m['berry'][:,j]&(z>z[i]-.019)&(z<z[i])
        red=strongest(visible_red,z)
        if red is None:valid[j]=False;continue
        r0,r1=red
        if (r1-r0)<6 or (k-i)<20 or i-r1>5:
            valid[j]=False
        idx=(r0+r1-1)//2
        b[j]=[z[k-1],z[i],z[r0],z[r1-1],R[k-1,j],R[i,j],z[idx],R[idx,j],np.max(R[r0:r1,j])]
    print('missing',np.flatnonzero(~valid).tolist())
    # Interpolate only for the smooth guide curves. Keep the observed profiles unchanged.
    filled=np.stack([np.interp(ang,ang[valid],v[valid],period=2*np.pi)for v in b.T],axis=1)
    guide=np.stack([smooth(v,3.25)for v in filled.T],axis=1)
    def xyz(rad,h):return np.stack([d['origin'][0]+rad*np.cos(ang),d['origin'][1]+rad*np.sin(ang),h],axis=1)
    def unit(x):return x/np.linalg.norm(x,axis=1,keepdims=True)
    crest=xyz(guide[:,8],guide[:,6])
    tangent=np.roll(crest,-1,axis=0)-np.roll(crest,1,axis=0)
    normal=unit(np.stack([tangent[:,1],-tangent[:,0],np.zeros(len(ang))],axis=1))
    thickness=np.clip(.5*(guide[:,3]-guide[:,2]+.0005),.004,.0078)
    center=crest-normal*thickness[:,None]
    out=dict(theta=ang,valid=valid,top=xyz(guide[:,4],guide[:,0]),bottom=xyz(guide[:,5],guide[:,1]),
             rope_center_est=center,rope_surface=crest,rope_half_height=thickness,
             raw_top=xyz(b[:,4],b[:,0]),raw_bottom=xyz(b[:,5],b[:,1]),raw_rope_surface=xyz(b[:,7],b[:,6]),
             raw_rope_zlow=b[:,2],raw_rope_zhigh=b[:,3])
    return out
def report(d,v):
    b=fit_brooch(d)
    print('brooch',b)
    out={'brooch':b,'axes':{},'bands':{},'neck_blend':[]}
    for tag in ('top','bottom','rope_center_est','rope_surface','rope_half_height'):
        a=v[tag][v['valid']]
        out['bands'][tag]={'min':np.min(a,axis=0).tolist(),'max':np.max(a,axis=0).tolist()}
    for k in [.680,.694,.700,.7035,.710,.730,.750,.772,.780,.788,.800,.810,.820,.830,.840,.850,.860,.87,.880,.890,.900,.910,.920,.930,.940,.950,.9545,.9555,.9565,.960,.965,.97,.975,.980]:
        i=round((k-.68)/.0005)
        out['axes'][str(k)]={'xmin_raw':float(np.nanmin(d['back_x'][i])),'xmax_raw':float(np.nanmax(d['front_x'][i])),
            'Y_raw':[float(j(d['y'][np.isfinite(d['front_x'][i])]))for j in (np.min,np.max)],
            'r_front_left_back_right':d['r'][i,::180].tolist(),'R_front_left_back_right':d['R'][i,::180].tolist()}
    for j in range(540,561):
        rgb=d['RGB'][j].astype('i4')
        out['neck_blend'].append({'z':float(d['z'][j]),'pink':int((rgb[:,1]<rgb[:,2]).sum())})
    (D/'surfaces.json').write_text(json.dumps(out,indent=2)+'\n')
    print(out['bands'])
if __name__=='__main__':
 d=dict(np.load(D/'upper.npz'))
 v=lines(d)
 np.savez_compressed(D/'curves.npz',**v)
 report(d,v)
 for j in range(0,720,60):print(j//2,*[v[k][j].round(5) for k in ('top','bottom','rope_surface','rope_center_est')])
