"""Top row +X, bottom row -X. Diagnostic view, not final material or lighting."""
from pathlib import Path
import numpy as np,struct,tempfile,subprocess,os,sys
D=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(dir=D) as tmp:
    app=Path(tmp)/'inspect'
    subprocess.run(['clang++','-std=c++17','-O3',str(D/'inspect.cpp'),'-lz','-o',app],env={**os.environ,'TMPDIR':tmp},check=True)
    for name in sys.argv[1:] or ['cord']:
        assert name in ('trial','cord','front')
        z=np.load(D/(name+'.npz'))
        v=z['verts'];f=z['faces'];part=z['part']
        with (D/(name+'_geometry.png')).open('wb') as image:
            subprocess.run([app],stdout=image,input=struct.pack('<II',len(v),len(f))+v.tobytes()+f.tobytes()+part.tobytes(),check=True)
