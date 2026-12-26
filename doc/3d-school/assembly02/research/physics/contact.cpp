// Externalized BVH primitive arithmetic is shared with the collision team.
// Material-coordinate segmentation, component recovery and reporting are independent.
#include "../collision/tri.cpp"
static int root(int *idx, int i) {
    while (idx[i]!=i){idx[i]=idx[idx[i]];i=idx[i];}
    return i;
}
extern "C" void dsu(int n,int *p,int m,const F *f){
    iota(p,p+n,0);
    for(int i=0;i<m;i++){
        int r=root(p,f[i][0]);
        for (int j=1;j<3;j++){
            int s=root(p,f[i][j]); if(r!=s) p[s]=r;
        }
    }
    for(int i=0;i<n;i++)p[i]=root(p,i);
}
extern "C" int nearest(const double *p,const V *v,const F *f,int m,double *out){
    V at={p[0],p[1],p[2]}; Near near; int best=-1;
    for (int i=0;i<m;i++) {
        auto &face=f[i];
        T tri(v[face[0]],v[face[1]],v[face[2]]);
        double prev=near.dd;
        near.point(at,tri,false);
        if(near.dd<prev)best=i;
    }
    out[0]=near.b.x;out[1]=near.b.y;out[2]=near.b.z;
    return best;
}
