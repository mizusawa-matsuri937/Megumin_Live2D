"""Reserve additional space inside the occipital recess."""
from fit import BASE, smooth, saved_candidate
from curve import rise, build2

def with_margin(v):
    p=rise(v)*1000
    p[:,2]-=.40*smooth(982.,989.,p[:,2])
    return p*.001

def build3():
    return build2(with_margin)
if __name__=='__main__':
    saved_candidate(BASE/'patch3.npz',build3())
