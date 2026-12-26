"""Recover the reference key defaults directly, including the base key."""
import sys,os
sys.dont_write_bytecode=True
sys.path.insert(0,os.path.dirname(__file__))
from frames import *
def check(old):
 s,h=load(old);m=find(s,'E02 | K').data
 out={k.name:dict(value=k.value,relative=k.relative_key.name,hash=sig(field(k.data,'co',3,'f'))) for k in m.shape_keys.key_blocks}
 print('KEYS',out,flush=True);save(P/'qa'/('poses_before.json' if old else 'poses_final.json'),out)
check('e02' in sys.argv)
