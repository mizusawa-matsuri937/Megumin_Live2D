from test_shape import *
import ctypes,subprocess,tempfile
from ctypes import c_int,c_void_p
def rod(tab):
    u=np.array(tab['axis']);v=np.cross(u,[0,0,1]);v/=np.linalg.norm(v);w=np.cross(u,v)
    t=np.arange(128)*np.pi/64
    base=(np.cos(t)[:,None]*v+np.sin(t)[:,None]*w)*tab['radius']
    vertices=np.vstack([base+tab['center']+t*tab['length']*u*.5 for t in (-1,1)])
    a=np.arange(128);b=(a+1)%128;faces=np.vstack([np.column_stack([a,b,a+128]),np.column_stack([a+128,b,b+128])]).astype(np.int32)
    return vertices,faces
def screen(pose,H,G,info,tag):
    with tempfile.TemporaryDirectory(dir=here) as t:
        lib=Path(t)/'shadow.dylib'
        subprocess.run(['clang++','-std=c++17','-O3','-shared','-o',str(lib),str(here/'shadow.cpp')],check=True)
        draw=ctypes.CDLL(str(lib)).raster
        draw.argtypes=[c_int]*3+[c_void_p]*4+[c_int]
        draw.restype=None
        w=600
        result=Image.new('RGB',(w*3,w*2))
        meshes=[(H,data['HF']),(G,data['GF'])]
        if pose=='rod':meshes.append(rod(info))
        for i,cam in enumerate([[-1,.34,-.47],[-1,-.6,-.39],[.83,.47,-.53],[-.5,.95,-.36],[-.4,-.94,-.2],[-.03, .03,-1.]]):
            view=np.array(cam);view/=np.linalg.norm(view)
            right=np.cross([0,0,1.] if i!=5 else [1.,0,0],view);right/=np.linalg.norm(right)
            M=np.stack([right,np.cross(view,right),view]).T*w/.62
            pixel=np.full((w,w,3),242,np.uint8)
            depth=np.full((w,w),-1.e5)
            for mode,(p,f) in enumerate(meshes):
                xyz=np.ascontiguousarray((p-[-.054,-.012,.326])@M+w/2.)
                draw(w,len(p),len(f),xyz.ctypes.data,f.ctypes.data,pixel.ctypes.data,depth.ctypes.data,mode)
            result.paste(Image.fromarray(pixel),((i%3)*w,(i//3)*w))
        result.save(here/(tag+'.png'))
if __name__=='__main__':
    pose=sys.argv[1]
    if len(sys.argv)>2 and sys.argv[2]=='tuned':
        from fit import setter
        setter(np.load(here/'optimized.npy'))
    h,g,info=m.deform(data['H'],data['G'],pose)
    screen(pose,h,g,info,'shape_'+pose)
