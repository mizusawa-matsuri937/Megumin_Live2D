"""Small temporary calibration grid for the round pin. Parameters only."""
from pathlib import Path
import sys,json
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import swatches as st
from fabric import make,PALETTE
drape_ref=st.drape
clasp_ref=st.clasp
order={}
def invoke(kind,y,z,both=False):
    i,j=round(y/.060+1.5),round(1.5-(z-.818)/.05)
    metal=[.25,.40,.58,.76][j]
    rough=[.17,.26,.35,.46][i]
    lab='test'+str(j*4+i)
    PALETTE[lab]=(lab,'F1C174',.865,.022,rough,.31,0.,.085,metal)
    clasp_ref(lab,y,z)
    order[lab]=[(y,z),metal,rough]
st.drape=st.clasp=invoke
st.main('gold_test')
print(order)


grid=D/'gold_test.json'
inv=json.loads(grid.read_text())
inv['order']=[['test'+str(4*j+i) for i in range(4)] for j in range(4)]
inv['settings']={k:v for k,v in inv['settings'].items() if k.startswith('test')}
grid.write_text(json.dumps(inv,ensure_ascii=False,indent=2)+'\n')
