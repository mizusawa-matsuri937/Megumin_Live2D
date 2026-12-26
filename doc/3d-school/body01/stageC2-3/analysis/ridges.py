"""Quantify small dorsal ridges visible in the hand's original neutral render."""
from check import D,np,read,Cuts,json
from sections import ray
def main():
    _,t,_,p,tr,_=read()
    h=Cuts(p+tr,t)
    report={'axis':'Y held fixed, max X along each Z ray on the dorsal surface',
            'step_BU':.0001,
            'measurement':'Largest absolute change in two neighboring secant angles at each radius, independently per trace. This is not a triangle dihedral or joint angle.',
            'regions':{}}
    for name,rows,lo,hi in [('middle',[-.029,-.022,-.015,-.008,-.001],.208,.228),('index',[.042,.049,.056,.063,.070],.118,.151)]:
        region=dict(z_range=[lo,hi],traces=[])
        for y in rows:
            contours=[q[:,::-1] for q in h.side(y)]
            z=np.arange(lo,hi,.0001)
            x=np.array([ray(contours,v)[0] for v in z])
            trace=dict(y=y,estimates={})
            for m in [10,20]:
                a=np.degrees(np.arctan2(x[m:]-x[:-m],.0001*m))
                delta=a[m:]-a[:-m]
                i=int(np.argmax(abs(delta)))
                trace['estimates'][str(.0001*m)]=dict(z=round(float(z[i+m]),6),
                      x=round(float(x[i+m]),8),degrees=round(float(delta[i]),3),
                      dorsal_image_y=round((.5+(h.h*.5-z[i+m])/(h.h*1.095))*1360-.5,2))
            region['traces'].append(trace)
        report['regions'][name]=region
    (D/'ridges.json').write_text(json.dumps(report,indent=2)+'\n')
    print([r['traces'][2] for r in report['regions'].values()])
if __name__=='__main__':main()

