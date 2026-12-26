"""Compare two shoulder-free hand field candidates and select a stable fist."""
from collisions import *
import hands, inspect
A=inspect.getsource(hands._fields)
B=A.replace('-.079*web','-.060*web').replace('.013*web','.025*web').replace('.10'+ '0,.086','.122,.093').replace('-.005,.062','-.035,.070').replace('.079,.122','.076,.125')
C=A.replace('-.079*web','-.060*web').replace('.013*web','.025*web').replace('.10'+ '0,.086','.130,.080').replace('-.005,.062','-.035,.070').replace('.079,.122','.076,.125')
D=A.replace('-.079*web','-.060*web').replace('.013*web','.024*web').replace('.10'+ '0,.086','.125,.085')
def run():
  ANGLES['fist']=[[69,83,53],[81,88,59],[81,88,59],[65,85,54]]
  p=np.vstack((get('handL')[::70],get('gloveL')[::70]))
  for srcname,src in [('A',A),('B',B),('C',C),('D',D)]:
    exec(src,vars(hands))
    for strength in (.87,.94):
        THUMB['fist']=strength
        print(srcname,strength,[(k,round(v['dist']*1e3,4),v['count']) for k,v in close(pose='fist',stride=24).items() if v['dist']<.001])
        assess(p,'L','fist',emit=True)
if __name__=='__main__':run()
