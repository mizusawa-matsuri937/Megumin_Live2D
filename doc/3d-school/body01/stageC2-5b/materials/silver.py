"""Optional C25B silver finish. Use make(key) for the same names as palette.py.
No global substitutions. Only frame and tongue materials differ.
"""
import hashlib
import palette

# Keep the dark wall distinct from the face. Surface response is solely driven by
# physical BSDF and lamp reflections, without emissive or view-dependent artwork.
FINISH={
 'buckle':     ('冷银色带扣','B2A7B4',.873,0.,.251,.275,0.,.12,.488,0.,'silver'),
 'buckle_dark':('银紫色扣壁','7F708A',.875,0.,.40,.32,0.,.14,.62,0.,'silver')
}
_CACHE={}
def make(key):
    if key not in FINISH:
        return palette.make(key)
    spec=FINISH[key]
    digest=hashlib.sha256(repr(('C25b-satin-01',key,spec)).encode()).hexdigest()[:16]
    def match(m):
        try:
            return (m is not None and m.library is None and m.get('c25b_kind')==key
                    and m.get('c25b_palette')==digest)
        except ReferenceError:
            return False
    mat=_CACHE.get(key)
    if not match(mat):
        mat=next((m for m in palette.bpy.data.materials if match(m)),None)
    if mat is None:
        mat=palette._create(key,spec,digest)
        mat['c25b_finish']='satin-01'
    _CACHE[key]=mat
    return mat

def apply(objects):
    """Optional helper for a NEW assembly. No mesh or slot order changes."""
    n=0
    for obj in objects:
        if obj.get('belt_part') in ('frame','pin'):
            slots=obj.data.materials
            assert [slot.get('c25b_kind') for slot in slots]==['buckle','buckle_dark']
            for idx,key in enumerate(('buckle','buckle_dark')):
                slots[idx]=make(key)
            n+=1
    return n

