from pathlib import Path
import numpy as np,hashlib,json
from PIL import Image
root=Path('../foot-review/F01.png');a=np.array(Image.open(root));report={}
for k,x in zip(['front','inner','back'],[1,612,1208]):
 p=Path('input/'+k+'.png');b=np.array(Image.open(p))
 assert np.array_equal(a[:,x:x+566],b)
 report[k]=dict(x=x,width=566,height=887,bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),pixel_equal=True)
report['approved']=hashlib.sha256(root.read_bytes()).hexdigest()
Path('records/input.json').write_text(json.dumps(report,indent=1))
print(report)
