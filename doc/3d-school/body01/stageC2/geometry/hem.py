"""Recast the exact orthographic right45 camera rays against C01; sample nearest base texel at hit."""
import sys
import numpy as np
from connectivity import mapped_arrays,D
import json

class Hem:
    def __init__(self):
        restore="--color" not in sys.argv
        if restore:sys.argv.append("--color")
        points,faces,t,(uv,im)=mapped_arrays()
        if restore:sys.argv.remove("--color")
        p=(points+t)[:,(0,2,1)] * [1,-1,1]
        uvz=p.copy();uvz[:,0]=(p[:,0]+p[:,1])/np.sqrt(2)
        uvz[:,1]=p[:,2];uvz[:,2]=(p[:,0]-p[:,1])/np.sqrt(2)
        uvz[:,0]=uvz[:,0]/1.075*1520+430
        uvz[:,1]=760-(uvz[:,1]-.492)/1.075*1520
        mask=np.ones(len(faces),bool)
        for i,minval,maxval in [(0,448,566),(1,636,726)]:
            below=np.ones(len(faces),bool);above=below.copy()
            for j in range(3):
                q=uvz[faces[:,j],i]
                below &= q<minval
                above &= q>maxval
            mask &= ~below & ~above
        self.ids=np.flatnonzero(mask);self.tri=faces[mask]
        self.p=p;self.uv=uv;self.im=im
        self.screen=uvz[self.tri]
        self.lower=self.screen[:,:,:2].min(axis=1)
        self.upper=self.screen[:,:,:2].max(axis=1)

    def cast(self,x,y,full=True):
        assert 448<=x<=565 and 636<=y<=725
        sample=np.array([x+.5,y+.5])
        idx=np.flatnonzero((self.lower<=sample).all(axis=1)&(self.upper>=sample).all(axis=1))
        a,b,c=self.screen[idx].transpose(1,0,2)
        cross=lambda a,b:a[:,0]*b[:,1]-a[:,1]*b[:,0]
        ab=b-a;ac=c-a;aq=sample-a[:,:2]
        d=cross(ab,ac)
        with np.errstate(invalid='ignore',divide='ignore'):
            lb=cross(aq,ac)/d;lc=cross(ab,aq)/d
            weights=np.column_stack([1-lb-lc,lb,lc])
        mask=(weights>=0).all(axis=1)
        i=idx[mask];w=weights[mask]
        depth=(w*self.screen[i,:,2]).sum(axis=1)
        out=[]
        for k in np.argsort(-depth):
            j=i[k]
            rgb_tex=(w[k]@self.uv[self.tri[j]])%1
            rgb=self.im.getpixel(tuple((rgb_tex*self.im.size).astype(int)))
            xyz=w[k]@self.p[self.tri[j]]
            out.append(dict(face_index=int(self.ids[j]),xyz=xyz.round(7).tolist(),depth=round(float(depth[k]),7),
                            uv=rgb_tex.round(7).tolist(),rgb=list(rgb)))
            if not full:break
        return out

def inspect():
    h=Hem()
    rows={}
    for y in (648,660,675,684,690):
        row={x:h.cast(x,y) for x in range(496,529)}
        white=[x for x,hits in row.items() if hits[0]['depth']<.045]
        rows[y]=dict(interior=white,
                     probes={str(x):row[x] for x in (500,512,522)})
        print(y,white,[row[x][0] for x in (500,512,522)])
    D.joinpath('hem.json').write_text(json.dumps(dict(view='right45',origin='top left, zero-based, pixel center',
        resolution=[860,1520],ortho_scale=1.075,camera_center=[0,0,.492],sampled_columns=[496,528],
        rule='First hit in strip below D=0.045 BU, D=(X-Y)/sqrt(2). Nearest base color texel in 4K C01 JPEG.',
        rows=rows),ensure_ascii=False,indent=1)+'\n')
if __name__=='__main__':inspect()

