"""Compare actual A01 first-pass render patches with fixed pose and three lighting rigs."""
from audit_light import ASSEMBLY,Image,json,np,metrics,metadata
root=ASSEMBLY/'research'/'first'
# The same projections are used across the three captures of each class.
regions={
 'half': ((1100,1320),{
 'bangs':(518,145,590,267),
 'iris image L':(449,362,491,400),'iris image R':(606,362,649,400),
 'nose':(527,372,567,411),'cheek image L':(458,413,502,448),
 'cheek image R':(598,413,642,448),'chin':(539,510,562,527),
 'mid neck':(533,552,567,589),'lock image L':(401,615,439,694),
 'lock image R':(663,615,700,694), 'shirt':(343,682,380,733),
 'cape':(237,799,372,852),'braid':(275,866,316,881),
 'gold':(524,782,575,828), 'coat':(425,918,449,1004),
 'silver':(486,1166,495,1215),
 }),
 'full':((900,1600),{
 'glove':(163,809,186,833),'bare skin above wrap':(353,866,420,916),
 'white wrap':(345,957,403,972),'sock':(481,959,543,1111),
 'boot':(358,1285,382,1382),'lining':(428,1087,474,1164),
 'boot toe':(333,1504,382,1527),
 }),
}
def data():
 out={}
 for view,(size,patches) in regions.items():
  for key in ('d02','trial','body'):
   name=key+'_'+view
   im=Image.open(root/(name+'.png'))
   out[name]=dict(metadata(im),patches={})
   arr=np.asarray(im)
   for label,box in patches.items():
    x0,y0,x1,y1=np.rint(np.array(box)*(np.array(list(im.size)*2)/np.array(list(size)*2))).astype(int)
    crop=arr[y0:y1,x0:x1,:3]
    out[name]['patches'][label]={'xyxy':list(map(int,(x0,y0,x1,y1))),**metrics(crop)}
 return out

if __name__=='__main__':
 print(json.dumps(data(),indent=2,ensure_ascii=False))
