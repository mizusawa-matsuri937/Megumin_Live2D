"""Compare the fitted four lights and D02 plus two low panels with the same front framing."""
from audit_light import metadata,metrics,compare,ASSEMBLY,np,Image,json
from compare_rigs import regions
def report(folder,label):
    root=ASSEMBLY/'research'/folder
    out={}
    for view,stem in [('half','half_front'),('full','front')]:
        size,patches=regions[view]
        name=label+'_'+stem
        im=Image.open(root/(name+'.png'))
        out[name]=dict(metadata(im),patches={})
        arr=np.asarray(im)
        for key,box in patches.items():
            x0,y0,x1,y1=np.rint(np.array(box)*(np.array(list(im.size)*2)/np.array(list(size)*2))).astype(int)
            crop=arr[y0:y1,x0:x1,:3]
            out[name]['patches'][key]={'xyxy':list(map(int,(x0,y0,x1,y1))),**metrics(crop)}
    out[label+'_match_face']=compare('D02/face',root/(label+'_match_face.png'))['statistics']
    return out
if __name__=='__main__':
    all_data={**report('refine','trial'),**report('fine','extra')}
    print(json.dumps(all_data,indent=2,ensure_ascii=False))
