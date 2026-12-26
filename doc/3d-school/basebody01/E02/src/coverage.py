"""E02 static display-mask lookup. Pure NumPy, no scene or source edits.

Each face stores an independent bit for each garment. Protect openings per
piece, then union only the active candidates. Call hide(mask, bits) to get a
display-copy boolean field. The complete source remains available at bits=0.
"""
from pathlib import Path
import json
import numpy as np

OUT=Path(__file__).resolve().parents[1]/'research/coverage'
BITS={'shirt':1,'shorts':2,'sock.L':4,'sock.R':8,'shoe.L':16,'shoe.R':32,'glove.L':64,'glove.R':128}
ALL=255
PRACTICE=63
def _value(active):
    if isinstance(active,str):active=[active]
    if not isinstance(active,(int,np.integer)):
        try:
            bits=0
            for name in active:bits|=BITS[name]
        except (KeyError,TypeError) as e:raise ValueError('Unknown E02 garment') from e
    else:bits=int(active)
    if not 0<=bits<=255:raise ValueError('E02 garment flags must be 0 to 255')
    return bits

def hide(mask,active_bits):
    """True only for display faces suppressed by at least one active item."""
    a=np.asarray(mask)
    if a.ndim!=1 or a.dtype.kind not in 'ui':raise ValueError('Expected 1D integer mask')
    return (a&_value(active_bits))!=0

def _source(v,f,region,parent):
    v=np.asarray(v);f=np.asarray(f);region=np.asarray(region).reshape(-1);parent=np.asarray(parent).reshape(-1)
    if v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3:raise ValueError('Expected world XYZ and triangles')
    if len(f)!=len(region) or len(f)!=len(parent):raise ValueError('Mismatched coverage domains')
    if f.dtype.kind not in 'iu' or region.dtype.kind not in 'iu' or parent.dtype.kind not in 'iu':raise ValueError('Indices and labels must be integer')
    if len(f) and (f.min()<0 or f.max()>=len(v)):raise ValueError('Face indices out of bounds')
    return v,f,region,parent

def _project(v,f,region,parent,table,limits):
    v,f,region,parent=_source(v,f,region,parent)
    mask=np.zeros(len(f),'u1');guard=np.zeros(len(f),'u1')
    with np.load(OUT/'edges.npz') as edge_map:
        rims={s:np.vstack([edge_map[k] for k in edge_map.files if k.startswith('glove.'+s+'.')]).astype(float)
              for s in 'LR'}
    for begin in range(0,len(f),250000):
        hi=min(begin+250000,len(f))
        p=parent[begin:hi];reg=region[begin:hi];m=mask[begin:hi];g=guard[begin:hi]
        valid=np.flatnonzero((p>=0)&(p<len(table)))
        if len(valid):
            ids=p[valid];same=reg[valid]==table[ids,0]
            if np.any(~same):
                # New joint strips can deliberately carry a new region. Do not
                # infer occlusion across a region boundary from an old face.
                g[valid[~same]]=table[ids[~same],1]|table[ids[~same],2]
            m[valid[same]]=table[ids[same],1]
            g[valid[same]]=table[ids[same],2]
        for side,zone in (('L',19),('R',29)):
            ix=np.flatnonzero(reg==zone)
            if not len(ix):continue
            key='glove.'+side; bit=BITS[key]; band=limits[key]
            A=np.linalg.inv(band['matrix'])
            g[ix]=g[ix]|bit
            # All three corners must be inside the uninterrupted palm strip.
            # z is affine on each triangle, so this protects the whole face.
            good=np.ones(len(ix),bool)
            for c in range(3):
                xyz=v[f[begin+ix,c]]
                z=xyz[:,0]*A[2,0]+xyz[:,1]*A[2,1]+xyz[:,2]*A[2,2]+A[2,3]
                good&=(z>band['inside'][0])&(z<band['inside'][1])
                x=xyz[:,0]*A[0,0]+xyz[:,1]*A[0,1]+xyz[:,2]*A[0,2]+A[0,3]
                y=xyz[:,0]*A[1,0]+xyz[:,1]*A[1,1]+xyz[:,2]*A[1,2]+A[1,3]
                good&=(x>.060)&(y>-.060)&(y<.045)&(z>.398)&(z<.478)
            q=ix[good]
            # Keep the entire opening set behind each outward tangent plane,
            # including both physical edges of all six stitched bands.
            for start in range(0,len(q),2048):
                sample=q[start:start+2048]
                a,b,c=v[f[begin+sample]].astype(float).transpose(1,0,2)
                n=np.cross(b-a,c-a)
                n/=np.maximum(np.linalg.norm(n,axis=1)[:,None],1.e-22)
                offset=(n*a).sum(1)
                allow=np.ones(len(n),bool)
                for j in range(0,len(rims[side]),320):
                    idx=np.flatnonzero(allow)
                    if not len(idx): break
                    bound=(n[idx]@rims[side][j:j+320].T).max(1)
                    allow[idx]&=offset[idx]-bound>.00035
                chosen=sample[allow]
                m[chosen]|=bit
                g[chosen]&=ALL^bit
    if np.any(mask&guard):raise AssertionError('Item covers its own protected opening')
    return mask,guard

def from_arrays(v,f,region,parent,include_guards=False):
    """Static E02 mapping. Returned uint8 arrays use the given triangle order.
    Inputs must be the E02 K rest pose in A03 world BU. parent=-1 is permitted
    for inserts. Hands use the actual G02 local pose, never the torso map.
    """
    with np.load(OUT/'rules.npz') as src: table=src['flags']
    limits=json.loads((OUT/'openings.json').read_text())['limits']
    mask,guard=_project(v,f,region,parent,table,limits)
    return (mask,guard) if include_guards else mask

def blender_fields(mesh,mask,guard):
    """Opt-in data attributes only. No geometry, hide state or modifier edits."""
    if len(mesh.polygons)!=len(mask) or len(mask)!=len(guard):raise ValueError('Not the E02 triangle domain')
    if np.any(mask&guard):raise ValueError('Opening conflict')
    for name,src in [('E02 Cover',mask),('E02 Guard',guard)]:
        attr=mesh.attributes.get(name)
        if attr is None:attr=mesh.attributes.new(name,'INT','FACE')
        assert attr.domain=='FACE' and attr.data_type=='INT'
        attr.data.foreach_set('value',np.asarray(src,dtype=np.int32))
