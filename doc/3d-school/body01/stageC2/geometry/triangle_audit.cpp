// Input: uint32 vertex and triangle counts, int32 XYZ positions, uint32 triangle indices.
// Exact SAT for coordinates in [-2^29,2^29). Differences < 2^30,
// cross products < 2^61, triple products < 2^93 (signed 128-bit).
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <sys/resource.h>
#include <vector>

using std::array;
using std::vector;
using i64=int64_t;
using i128=__int128_t;
using Pt=array<int32_t,3>;
using V=array<i64,3>;
using Tri=array<uint32_t,3>;
using Shape=array<Pt,3>;
using Samples=array<unsigned,3>;
enum Verdict { disjoint, natural, touch, coplanar_overlap, crossing };
struct Box {
    Pt lo,hi;
    bool meets(const Box& b) const {
        for(int k=0;k<3;k++)if(hi[k]<b.lo[k] || b.hi[k]<lo[k])return false;
        return true;
    }
    void include(const Box& b) {
        for(int k=0;k<3;k++){
            lo[k]=std::min(lo[k],b.lo[k]);hi[k]=std::max(hi[k],b.hi[k]);
        }
    }
};
V diff(Pt a,Pt b){return {i64(a[0])-b[0],i64(a[1])-b[1],i64(a[2])-b[2]};}
V cross(V a,V b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
i128 dot(V a,V b){return i128(a[0])*b[0]+i128(a[1])*b[1]+i128(a[2])*b[2];}
V normal(const Shape& t){return cross(diff(t[1],t[0]),diff(t[2],t[0]));}
bool zero(V a){return a[0]==0 && a[1]==0 && a[2]==0;}
V axis(int i){V r{}; r[i]=1;return r;}
int nonzero(V n){return n[0]?0:(n[1]?1:2);}
struct Signs {bool pos=false,neg=false; int zeros=0;};
Signs plane(const Shape& t,Pt p,V n) {
    Signs s;
    for(Pt a:t){
        auto r=dot(diff(a,p),n);
        s.pos|=r>0;s.neg|=r<0;s.zeros+=r==0;
    }
    return s;
}
// Returns true for strictly separated projections. Preserve closed contacts otherwise.
bool separates(V n,const Shape& a,const Shape& b,bool& boundary) {
    if(zero(n))return false;
    i128 amin=0,amax=0;
    for(int k=1;k<3;k++){
        i128 d=dot(n,diff(a[k],a[0]));
        amin=std::min(amin,d);amax=std::max(amax,d);
    }
    i128 bmin=dot(n,diff(b[0],a[0])),bmax=bmin;
    for(int k=1;k<3;k++){
        i128 d=dot(n,diff(b[k],a[0]));
        bmin=std::min(bmin,d);bmax=std::max(bmax,d);
    }
    boundary|=amax==bmin || bmax==amin;
    return amax<bmin || bmax<amin;
}
// When one vertex is shared and the intersection has no common interior,
// the only extra intersection can be a segment on an incident edge.
// Check its direction in the other triangle's planar cone.
bool extended(const Shape& a,const Shape& b,Pt p,V nb){
    int ib=b[0]==p?0:(b[1]==p?1:2);
    V u=diff(b[(ib+1)%3],p),v=diff(b[(ib+2)%3],p);
    int coord=nonzero(nb);
    for(Pt x:a){
        if(x==p)continue;
        V d=diff(x,p);
        if(dot(d,nb)!=0)continue;
        i64 l=cross(u,d)[coord],r=cross(d,v)[coord];
        if(nb[coord]>0 ? (l>=0 && r>=0):(l<=0 && r<=0))return true;
    }
    return false;
}
Verdict classify(const Shape& a,const Shape& b,int shared,Pt pivot){
    V na=normal(a);
    Signs sa=plane(b,a[0],na);
    if(sa.zeros==0 && !(sa.pos&&sa.neg))return disjoint;
    if(shared==2 && sa.zeros<3)return natural;
    if(shared==1 && sa.zeros==1 && !(sa.pos&&sa.neg))return natural;
    V nb=normal(b);
    bool boundary=false;
    bool coplanar=sa.zeros==3;
    if(coplanar){
        V w=axis(nonzero(na)); // orthogonal projection dropping this coordinate
        for(int i=0;i<3;i++){
            if(separates(cross(w,diff(a[(i+1)%3],a[i])),a,b,boundary))return disjoint;
            if(separates(cross(w,diff(b[(i+1)%3],b[i])),a,b,boundary))return disjoint;
        }
    }else{
        Signs sb=plane(a,b[0],nb);
        if(sb.zeros==0 && !(sb.pos&&sb.neg))return disjoint;
        if(shared==1 && sb.zeros==1 && !(sb.pos&&sb.neg))return natural;
        boundary=!(sa.pos && sa.neg && sb.pos && sb.neg);
        for(int i=0;i<3;i++){
            V u=diff(a[(i+1)%3],a[i]);
            for(int j=0;j<3;j++){
                V v=diff(b[(j+1)%3],b[j]);
                if(separates(cross(u,v),a,b,boundary))return disjoint;
            }
        }
    }
    if(!boundary)return coplanar?coplanar_overlap:crossing;
    if(shared==2)return natural;
    if(shared==1 && !(extended(a,b,pivot,nb)||extended(b,a,pivot,na)))return natural;
    return touch;
}
void sanity(){
    Shape a={Pt{0,0,0},Pt{10,0,0},Pt{0,10,0}};
    auto check=[&](Pt b0,Pt b1,Pt b2,Verdict expected){
        Shape b={b0,b1,b2};
        int shared=0;Pt pivot{};
        for(Pt p:a)for(Pt q:b)if(p==q){shared++;pivot=p;}
        for(int i=0;i<3;i++){
            assert(classify(a,b,shared,pivot)==expected);
            assert(classify(b,a,shared,pivot)==expected);
            std::rotate(b.begin(),b.begin()+1,b.end());
        }
    };
    check({12,12,1},{12,12,-1},{10,12,1},disjoint);
    check({8,8,0},{8,15,0},{11,8,0},disjoint);
    check({1,1,1},{4,1,1},{1,4,1},disjoint);
    check({0,0,0},{10,0,0},{2,-1,0},natural);
    check({0,0,0},{10,0,0},{2,1,1},natural);
    check({0,0,0},{-2,-2,0},{0,-10,0},natural);
    check({0,0,0},{-2,-2,-1},{-2,-2,1},natural);
    check({2,2,0},{2,3,3},{1,2,3},touch);
    check({0,0,0},{4,1,0},{0,2,3},touch);
    check({0,0,0},{4,0,0},{0,-2,0},touch);
    check({1,1,0},{6,1,0},{1,6,0},coplanar_overlap);
    check({0,0,0},{10,0,0},{1,6,0},coplanar_overlap);
    check({2,2,-3},{2,2,3},{6,2,1},crossing);
    check({0,0,0},{5,2,3},{5,2,-3},crossing);
}
struct Node { Box box; int first,last,left=-1,right=-1; };
vector<Node> tree;
vector<Pt> positions;
vector<Tri> faces;
vector<Box> bounds;
vector<int> order;
uint64_t counts[5][3]{};
vector<Samples> witness[5];
int build(int first,int last) {
    Box box=bounds[order[first]];
    for(int i=first+1;i<last;i++)box.include(bounds[order[i]]);
    int idx=(int)tree.size();tree.push_back(Node{box,first,last});
    if(last-first<=10)return idx;
    V extent=diff(box.hi,box.lo);
    int k=int(std::max_element(extent.begin(),extent.end())-extent.begin());
    int mid=(first+last)/2;
    std::nth_element(order.begin()+first,order.begin()+mid,order.begin()+last,[k](int i,int j){
        return bounds[i].lo[k]+bounds[i].hi[k] < bounds[j].lo[k]+bounds[j].hi[k];
    });
    int l=build(first,mid),r=build(mid,last);
    tree[idx].left=l;tree[idx].right=r;return idx;
}
void inspect(int i,int j) {
    if(!bounds[i].meets(bounds[j]))return;
    int shared=0;Pt pivot{};
    const Tri a=faces[i],b=faces[j];
    for(auto u:a)for(auto v:b)if(u==v){shared++;pivot=positions[u];}
    assert(shared<=2);
    Shape f={positions[a[0]],positions[a[1]],positions[a[2]]};
    Shape g={positions[b[0]],positions[b[1]],positions[b[2]]};
    Verdict result=classify(f,g,shared,pivot);
    assert(!(result==disjoint && shared>0));
    counts[result][shared]++;
    if(result>=touch && witness[result].size()<300000)witness[result].push_back({unsigned(i),unsigned(j),unsigned(shared)});
}
void walk(int i,int j){
    const Node &a=tree[i],&b=tree[j];
    if(!a.box.meets(b.box))return;
    if(a.left<0 && b.left<0){
        for(int k=a.first;k<a.last;k++)
            for(int l=(i==j?k+1:b.first);l<b.last;l++)inspect(order[k],order[l]);
    }else if(i==j){
        walk(a.left,a.left);walk(a.left,a.right);walk(a.right,a.right);
    }else if(a.last-a.first>=b.last-b.first){
        walk(a.left,j);walk(a.right,j);
    }else{
        walk(i,b.left);walk(i,b.right);
    }
}
int main(){
    sanity();
    uint32_t n,m;assert(fread(&n,4,1,stdin)==1 && fread(&m,4,1,stdin)==1);
    positions.resize(n);faces.resize(m);bounds.resize(m);order.resize(m);
    assert(fread(positions.data(),sizeof(Pt),n,stdin)==n);
    assert(fread(faces.data(),sizeof(Tri),m,stdin)==m);
    for(auto p:positions)for(auto v:p)assert(v>=-(1<<29) && v<(1<<29));
    for(unsigned i=0;i<m;i++){
        order[i]=i;
        Tri t=faces[i];for(auto v:t)assert(v<n);
        Box b{positions[t[0]],positions[t[0]]};
        for(int k=1;k<3;k++)b.include({positions[t[k]],positions[t[k]]});
        bounds[i]=b;
    }
    tree.reserve(m/3);build(0,m);walk(0,0);
    fwrite(counts,sizeof(counts),1,stdout);
    for(int i=2;i<5;i++){
        unsigned size=unsigned(witness[i].size());
        fwrite(&size,4,1,stdout);
        fwrite(witness[i].data(),sizeof(Samples),size,stdout);
    }
    rusage usage{};
    if(!getrusage(RUSAGE_SELF,&usage))fprintf(stderr,"C++ peak RSS %ld bytes\n",usage.ru_maxrss);
}

