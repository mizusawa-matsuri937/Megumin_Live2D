// Double-precision first hit against static world-space triangles.
// The caller supplies surface probes and orthographic eye vectors, all in BU.
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <numeric>
#include <vector>
using V = std::array<double,3>;
using P = std::array<float,3>;
using F = std::array<uint32_t,3>;
V operator-(V a,const V& b){for(int k=0;k<3;k++)a[k]-=b[k];return a;}
V cross(V a,V b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
double dot(V a,V b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
struct Tri{V a,u,v,center;};
struct Cell{V lo,hi;int i,j,l,r;};
struct Tree{
    std::vector<Tri> t;
    std::vector<int> indices;
    std::vector<Cell> nodes;
    int build(int i,int j) {
        Cell n{{1e8,1e8,1e8},{-1e8,-1e8,-1e8},i,j,-1,-1};
        for(int p=i;p<j;p++) {
            const auto& q=t[indices[p]];
            for(int k=0;k<3;k++){
                n.lo[k]=std::min(n.lo[k],q.a[k]+std::min({0.,q.u[k],q.v[k]}));
                n.hi[k]=std::max(n.hi[k],q.a[k]+std::max({0.,q.u[k],q.v[k]}));
            }
        }
        int idx=nodes.size();nodes.push_back(n);
        if(j-i>8){
            V span=n.hi-n.lo;int axis=std::max_element(span.begin(),span.end())-span.begin();
            int m=(i+j)/2;
            std::nth_element(indices.begin()+i,indices.begin()+m,indices.begin()+j,[&](int a,int b){return t[a].center[axis]<t[b].center[axis];});
            n.l=build(i,m);n.r=build(m,j);nodes[idx]=n;
        }
        return idx;
    }
    void add(V a,V b,V c) {
        V center{};for(int j=0;j<3;j++)center[j]=(a[j]+b[j]+c[j])/3.;
        t.push_back({a,b-a,c-a,center});
    }
    void init(){indices.resize(t.size());std::iota(indices.begin(),indices.end(),0);build(0,indices.size());}
    void hit(int z,const V& p,const V& d,double& best,int &face)const {
        const Cell& n=nodes[z];
        double lo=0.,hi=best;
        for(int k=0;k<3;k++){
            double a=n.lo[k]-p[k]-1e-14,b=n.hi[k]-p[k]+1e-14;
            if(std::abs(d[k])<1e-15){if(a>0||b<0)return;continue;}
            a/=d[k];b/=d[k];
            lo=std::max(lo,std::min(a,b)); hi=std::min(hi,std::max(a,b));
            if(hi<lo)return;
        }
        if(n.l>=0){hit(n.l,p,d,best,face);hit(n.r,p,d,best,face);return;}
        for(int i=n.i;i<n.j;i++){
            int idx=indices[i];const auto &q=t[idx];
            V h=cross(d,q.v),w=p-q.a;
            double den=dot(q.u,h);
            if(std::abs(den)<1.e-24)continue;
            double x=dot(w,h)/den;
            if(x < -1e-11||x>1.+1e-11)continue;
            V s=cross(w,q.u);
            double y=dot(d,s)/den;
            if(y< -1e-11||x+y>1.+1e-11)continue;
            double dist=dot(q.v,s)/den;
            if(dist>1.e-10 && dist<best){face=idx;best=dist;}
        }
    }
};
template<class T> std::vector<T> read(size_t n){
    std::vector<T> x(n);assert(fread(x.data(),sizeof(T),n,stdin)==n);return x;
}
int main(){
    auto header=read<uint32_t>(4);
    auto p=read<P>(header[0]);auto f=read<F>(header[1]);
    auto probes=read<V>(header[2]);auto dirs=read<V>(header[3]);
    auto v=[&](uint32_t i){auto a=p.at(i);return V{a[0],a[1],a[2]};};
    Tree tree;
    for(auto& g:f)tree.add(v(g[0]),v(g[1]),v(g[2]));
    tree.init();
    std::vector<int32_t> results(probes.size());
    for(const auto& d:dirs){
        int k=0;
        for(const auto& s:probes){
            int face=-1;double best=10.;
            tree.hit(0,s,d,best,face);
            results[k++]=face;
        }
        assert(fwrite(results.data(),sizeof(int32_t),results.size(),stdout)==results.size());
    }
    return 0;
}
