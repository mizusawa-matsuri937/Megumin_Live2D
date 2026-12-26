"""Rare exact-predicate fallback for float32 meshes crossing a symmetry plane.
Use only when the usual fixed-point fast path has insufficient headroom.
"""
from pathlib import Path
import numpy as np
import os,subprocess
HERE=Path(__file__).resolve().parent

def wide_sat(src):
    body=src[src.index('using std::array;'):src.index('struct Node')]
    body=body.replace('using i64=int64_t;','using i64=Wide;').replace('using i128=__int128_t;','using i128=Wide;').replace('using Pt=array<int32_t,3>;','using Pt=array<Wide,3>;')
    return '\nnamespace big {\n'+(HERE/'wide.hpp').read_text()+'\n'+body+r'''
template<class Point> Pt widen(Point p){
    Pt x{};for(int i=0;i<3;i++)x[i]=Wide::from_sorted(p[i]);return x;
}
template<class Tri> Shape widen_triangle(Tri a){return {widen(a[0]),widen(a[1]),widen(a[2])};}
template<class Tri> Shape from_world(const Tri& a){
    Shape r{};for(int i=0;i<3;i++)for(int j=0;j<3;j++)r[i][j]=Wide::from_bits(std::bit_cast<uint32_t>(float(a[i][j])));
    return r;
}
}
'''

def compile_pair(src,tmp,clearance,app,short):
    folder=Path(tmp)
    (folder/'sat.hpp').write_text(short+wide_sat(src))
    cpp=Path(clearance).read_text()
    fallback='return int(big::classify(big::from_world(a),big::from_world(b),0,{}));'
    cpp='#include <bit>\n'+cpp.replace('assert(hi-lo<37);','if(hi-lo>=37)'+fallback)
    cpp=cpp.replace('assert(bits<=123);','if(bits>123)'+fallback)
    cpp=cpp.replace('    exact::sanity();','    exact::sanity();exact::big::sanity();')
    subprocess.run(['clang++','-std=c++20','-O3','-I',tmp,'-x','c++','-','-o',app],input=cpp.encode(),
                   check=True,env={**os.environ,'TMPDIR':tmp})

def compile_wide(src,tmp):
    index=src.index('using std::array;')
    cpp='#include <bit>\n'+src[:index]+wide_sat(src)+src[index:]
    cpp=cpp.replace('Verdict result=classify(f,g,shared,pivot);',
            'auto result=Verdict(big::classify(big::widen_triangle(f),big::widen_triangle(g),shared,big::widen(pivot)));')
    cpp=cpp.replace('v>=-(1<<29) && v<(1<<29)','v>=-(1<<30) && v<(1<<30)')
    cpp=cpp.replace('    sanity();','    sanity();big::sanity();')
    exe=str(Path(tmp)/'wide')
    subprocess.run(['clang++','-std=c++20','-O3','-x','c++','-','-o',exe],input=cpp.encode(),
                   check=True,env={**os.environ,'TMPDIR':tmp})
    return exe

def requires_wide(points,faces=None):
    total=0
    shifts=[]
    for v in points.T:
        x=v[v!=0]
        if not len(x):shifts.append(0);continue
        exp=np.frexp(x)[1]
        width=24+int(exp.max())-int(exp.min())
        if width>=60:return True
        shifts.append(24-int(exp.min()))
        total+=width+1
    if total<=123:return False
    if faces is None:return True
    # Overlapping bounding boxes span at most twice the largest face width on each axis.
    ext=np.zeros(3)
    for j in range(0,len(faces),120000):
        q=points[faces[j:j+120000]].astype(float)
        ext=np.maximum(ext,np.ptp(q,axis=1).max(0))
    bounds=np.ldexp(ext*2,np.asarray(shifts))
    return sum(int(np.ceil(v)).bit_length() for v in bounds)>123

def sorted_float(points):
    v=np.ascontiguousarray(points,dtype='<f4')
    assert np.array_equal(v,points) and np.all(np.abs(v)<2.)
    code=np.asarray(v.view('<u4')&0x7fffffff,dtype='<i4')
    code[v<0]*=-1
    return code,['exact IEEE-754 * 2^149']*3

def checked_shell(engine,exact,obj,shell_check):
    if not requires_wide(obj.p,obj.f):return shell_check(obj)
    if not hasattr(engine,'wide'):
        engine.wide=compile_wide(exact.source.read_text(),engine.tmp.name)
    old1,old2=exact.exact_coordinates,exact.compile_test
    try:
        exact.exact_coordinates=sorted_float
        exact.compile_test=lambda _:engine.wide
        return shell_check(obj)
    finally:
        exact.exact_coordinates=old1;exact.compile_test=old2

