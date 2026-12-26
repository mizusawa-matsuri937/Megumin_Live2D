"""Distal toe-strips, retaining global face and vertex IDs from N01."""
from fixtures import *
from check import samples
from world import coordinates,fk
def zones(side,skin):
    with np.load(W/'feet.npz') as d:
        fi=np.searchsorted(d['faces'],skin.faces)
        assert np.array_equal(d['faces'][fi],skin.faces)
        cage=d['Cage Face'][fi]-(1832 if side=='L' else 4584)
    out=[]
    for i in range(5):
        m=(cage>=648+92*i)&(cage<740+92*i)
        assert m.sum()==2944
        x=skin.v[skin.f[m],0]
        # The first fifth of each strip is excluded to avoid measuring
        # a shared interdigit web as a collision or a zero-distance gap.
        cut=x.min()+.20*np.ptp(x)
        keep=np.flatnonzero(m)[x.min(1)>cut]
        out.append(keep)
    for i,j in itertools.combinations(range(5),2):
        assert not np.intersect1d(skin.f[out[i]],skin.f[out[j]]).size
    return out
def test(Mesh,skin,parts):
    meshes=[Mesh(skin.q,skin.f[i]) for i in parts]
    result={}
    for i in range(4):
        a=meshes[i].check(meshes[i+1])
        result[str(i+1)+'-'+str(i+2)]=dict(contacts=a['contacts'],gap_BU=a['distance_BU'],
            global_triangles=[int(skin.faces[parts[k][g]])for k,g in zip((i,i+1),a['face_ids'])])
    return result
def main():
    M=bvh()
    out={}
    for side in 'LR':
        p={'Skin':cut(side)}
        bind(p)
        skin=p['Skin']
        ids=zones(side,skin)
        table=out[side]=dict(strip_faces=[len(i) for i in ids],samples={})
        for key,a in samples()+[('toes_15',(0,0,-15)),('ball_14',(0,14,0))]:
            pose(p,a)
            table['samples'][key]=test(M,skin,ids)
        gap=np.array([[v['gap_BU'] for v in row.values()]for row in table['samples'].values()])
        table.update(min_gap_BU=gap.min(0),max_gap_BU=gap.max(0),max_change_BU=np.max(abs(gap-gap[:1]),0))
        print(side,table['strip_faces'],table['min_gap_BU'],table['max_change_BU'])
    dump('digits.json',out)
if __name__=='__main__':main()
