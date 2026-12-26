// Complete dual-AABB scan of two triangle surfaces represented by Blender float32 positions.
// Contact types use exact dyadic SAT. Distances use double precision with explicit point/edge witnesses.
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <vector>
#include <sys/resource.h>
namespace exact {
#include "sat.hpp"
int contact(const std::array<std::array<double,3>,3>& a,const std::array<std::array<double,3>,3>& b){
    Shape f,g;int bits=0;
    for(int k=0;k<3;k++){
        int lo=10000,hi=-10000,pow;
        for(const auto* t:{&a,&b})for(auto& p:*t)if(p[k]!=0){
            std::frexp(p[k],&pow);
            lo=std::min(lo,pow);hi=std::max(hi,pow);
        }
        if(lo>hi)lo=0;
        assert(hi-lo<37);
        int64_t minval=0,maxval=0;const int power=24-lo;
        int64_t o=static_cast<int64_t>(std::ldexp(a[0][k],power));
        for(int j=0;j<6;j++){
            double x=(j<3?a[j][k]:b[j-3][k]);
            int64_t v=static_cast<int64_t>(std::ldexp(x,power));
            assert(std::ldexp(double(v),-power)==x);
            v-=o;minval=std::min(minval,v);maxval=std::max(maxval,v);
            (j<3?f[j][k]:g[j-3][k])=v;
        }
        if(maxval>minval)bits+=64-__builtin_clzll(uint64_t(maxval-minval));
    }
    assert(bits<=123);
    return int(classify(f,g,0,{}));
}
}
using std::vector;
using P=std::array<double,3>;
using F=std::array<float,3>;
using T=std::array<int32_t,3>;
using Triangle=std::array<P,3>;
P operator+(P a,P b){return {a[0]+b[0],a[1]+b[1],a[2]+b[2]};}
P operator-(P a,P b){return {a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
P operator*(P a,double s){return {a[0]*s,a[1]*s,a[2]*s};}
double dot(P a,P b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
P cross(P a,P b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
double sq(P v){return dot(v,v);}
struct Box {
    F lo,hi;
    void include(Box b){for(int k=0;k<3;k++){lo[k]=std::min(lo[k],b.lo[k]);hi[k]=std::max(hi[k],b.hi[k]);}}
    double distance(Box b)const {
        double r=0;
        for(int k=0;k<3;k++){
            double d=std::max({0.,double(lo[k])-b.hi[k],double(b.lo[k])-hi[k]});
            r+=d*d;
        }
        return r;
    }
};
struct Node { Box box;int start,end,left=-1,right=-1; };
struct Mesh {
    vector<F> p;
    vector<T> f;
    vector<Box> bb;
    vector<int> perm;
    vector<Node> tree;
    P point(int i)const{return {p[i][0],p[i][1],p[i][2]};}
    Triangle tri(int j)const{return {point(f[j][0]),point(f[j][1]),point(f[j][2])};}
    int build(int start,int end){
        Box box=bb[perm[start]];
        for(int k=start+1;k<end;k++)box.include(bb[perm[k]]);
        int id=(int)tree.size();tree.push_back({box,start,end});
        if(end-start<=7)return id;
        int axis=0,mid=(start+end)/2;
        for(int i=1;i<3;i++)if(box.hi[i]-box.lo[i]>box.hi[axis]-box.lo[axis])axis=i;
        std::nth_element(perm.begin()+start,perm.begin()+mid,perm.begin()+end,[&](int left,int right){
            return bb[left].lo[axis]+bb[left].hi[axis]<bb[right].lo[axis]+bb[right].hi[axis];
        });
        int a=build(start,mid),b=build(mid,end);
        tree[id].left=a;tree[id].right=b;return id;
    }
    void read(){
        uint32_t n,m;assert(fread(&n,4,1,stdin)==1 && fread(&m,4,1,stdin)==1 && n && m);
        p.resize(n);f.resize(m);bb.resize(m);perm.resize(m);
        assert(fread(p.data(),sizeof(F),n,stdin)==n);
        assert(fread(f.data(),sizeof(T),m,stdin)==m);
        for(unsigned i=0;i<m;i++){
            auto t=f[i];for(auto id:t)assert(id>=0 && id<int(n));
            F a=p[t[0]];Box box{a,a};
            for(int j=1;j<3;j++)box.include({p[t[j]],p[t[j]]});
            bb[i]=box;perm[i]=i;
        }
        tree.reserve(m*3/5+1);build(0,m);
    }
};
struct Search {
    const Mesh &a,&b;
    bool only=false;
    double best=std::numeric_limits<double>::infinity();
    uint64_t counts[5]{};
    vector<T> examples;
    int fi=-1,fj=-1,curr_i=-1,curr_j=-1;
    P pa{},pb{};
    void witness(P p,P q){
        double d=sq(p-q);
        if(d<best){
            best=d;fi=curr_i;fj=curr_j;pa=p;pb=q;
        }
    }
    bool plane(const Triangle& u,const Triangle& v,bool swapped){
        P n=cross(v[1]-v[0],v[2]-v[0]);
        double norm=sq(n),low=std::numeric_limits<double>::infinity(),high=-low;
        double d[3];
        for(int k=0;k<3;k++){d[k]=dot(n,u[k]-v[0]);low=std::min(low,d[k]);high=std::max(high,d[k]);}
        if((low>0 && low*low>best*norm*1.0000000001)||(high<0 && high*high>best*norm*1.0000000001))return true;
        for(int k=0;k<3;k++)if(d[k]*d[k]<=best*norm){
            P q=u[k]-n*(d[k]/norm);
            if(dot(cross(v[0]-q,v[1]-q),n)<0 || dot(cross(v[1]-q,v[2]-q),n)<0 || dot(cross(v[2]-q,v[0]-q),n)<0)continue;
            if(swapped)witness(q,u[k]);else witness(u[k],q);
        }
        return false;
    }
    void edge(P x,P dx,P y,P dy){
        P diff=x-y;
        double aa=sq(dx),cc=sq(dy),bb=dot(dx,dy),d=dot(dx,diff),e=dot(dy,diff);
        double den=sq(cross(dx,dy));
        double s=den>0?std::clamp((bb*e-cc*d)/den,0.,1.):0.;
        double t=(bb*s+e)/cc;
        if(t<0){t=0;s=std::clamp(-d/aa,0.,1.);}
        else if(t>1){t=1;s=std::clamp((bb-d)/aa,0.,1.);}
        witness(x+dx*s,y+dy*t);
    }
    void compare(int i,int j){
        double bound=a.bb[i].distance(b.bb[j]);if(bound>best*1.0000000001)return;
        const Triangle u=a.tri(i),v=b.tri(j);
        if(bound==0){
            int status=exact::contact(u,v);
            counts[status]++;
            if(status!=0){
                if(examples.size()<300000)examples.push_back({i,j,status});
                best=0;
                fi=i;fj=j;
            }
        }
        if(best==0||only)return;
        curr_i=i;curr_j=j;
        if(plane(u,v,false)||plane(v,u,true))return;
        for(int k=0;k<3;k++)for(int l=0;l<3;l++)edge(u[k],u[(k+1)%3]-u[k],v[l],v[(l+1)%3]-v[l]);
    }
    void walk(int i,int j,double guess=0){
        if(guess>best*1.0000000001)return;
        const Node &x=a.tree[i],&y=b.tree[j];
        if(x.left<0 && y.left<0){
            for(int k=x.start;k<x.end;k++)for(int l=y.start;l<y.end;l++)compare(a.perm[k],b.perm[l]);
        }else if(x.end-x.start>=y.end-y.start){
            double p=a.tree[x.left].box.distance(y.box),q=a.tree[x.right].box.distance(y.box);
            if(p<=q){walk(x.left,j,p);walk(x.right,j,q);}
            else {walk(x.right,j,q);walk(x.left,j,p);}
        }else{
            double p=b.tree[y.left].box.distance(x.box),q=b.tree[y.right].box.distance(x.box);
            if(p<=q){walk(i,y.left,p);walk(i,y.right,q);}
            else {walk(i,y.right,q);walk(i,y.left,p);}
        }
    }
};
int main(int argc,char**argv){
    exact::sanity();
    Mesh a,b;a.read();b.read();
    Search q{a,b};q.only=argc>1;
    if(q.only)q.best=0;
    q.walk(0,0);
    fwrite(q.counts,sizeof(q.counts),1,stdout);
    uint32_t n=q.examples.size();
    fwrite(&n,4,1,stdout);fwrite(q.examples.data(),sizeof(T),n,stdout);
    fwrite(&q.best,8,1,stdout);fwrite(&q.fi,4,1,stdout);fwrite(&q.fj,4,1,stdout);
    fwrite(q.pa.data(),8,3,stdout);fwrite(q.pb.data(),8,3,stdout);
    rusage usage{};getrusage(RUSAGE_SELF,&usage);
    fprintf(stderr,"BVH process peak RSS %ld bytes\n",usage.ru_maxrss);
}
