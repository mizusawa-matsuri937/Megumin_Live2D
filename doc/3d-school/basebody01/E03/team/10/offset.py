"""Analytic DQ sweep. Only actual Blender output is used for subsequent reporting."""
from measure import *
def run(part):
    d=np.load(HERE/(part+'.npz'))
    v,f=d['v'].astype(float),d['f']
    ed=boundary(f)
    a,b,c,x,t,r,z=frame(part)
    tip=((v[ed[:,0]]-b)@t)>0
    basevol=closed_volume(v,f,ed,tip)
    e=np.unique(np.sort(edges(f),axis=1),axis=0)
    adj=face_pairs(f,v)
    tang,radial,_=span(part,v)
    baseedge=norm(v[e[:,0]]-v[e[:,1]])
    basefold=dihedral(unit(tri(v,f)),adj)
    phi=np.deg2rad(SAMPLES[part][-2])
    rows=[]
    widths=[.045,.05,.055,.06,.065,.07,.075] if part=='elbow' else [.06,.066,.072,.078,.084,.09,.096,.102,.108]
    for offset in [0,.005,.01,.015,.02,.025,.03,-.005,-.01,-.015]:
      for width in [.085,.090,.095]:
        for shape in ['smooth','ramp']:
            u=np.clip(.5+.5*(b[2]+offset-v[:,2])/width,0,1)
            w={'smooth':smooth(u),'ramp':ramp(u,.2),'raised_cosine':.5-.5*np.cos(np.pi*u)}[shape]
            angle=2*np.arctan2(w*np.sin(phi/2),1-w+w*np.cos(phi/2))
            p=b+local_rotation(v-b,x,angle)
            stretch=norm(p[e[:,0]]-p[e[:,1]])/baseedge
            fold=dihedral(unit(tri(p,f)),adj)
            volume=closed_volume(p,f,ed,tip)
            vol=(volume/basevol-1)*100
            rows.append(dict(offset=offset,radius=width,blend=shape,vol_pct=vol,stretch_min=float(stretch.min()),stretch_max=float(stretch.max()),max_fold=float(fold.max()),p99_fold=float(np.quantile(fold,.99)),p99_fold_delta=float(np.quantile(abs(fold-basefold),.99))))
            print(part,offset,width,shape,'vol%',round(vol,2),'edge',np.round([stretch.min(),stretch.max()],2),'fold',np.round([fold.max(),np.quantile(fold,.99)],2))
    return rows
if __name__=='__main__':
    out('knee_offset.json',run('knee'))
