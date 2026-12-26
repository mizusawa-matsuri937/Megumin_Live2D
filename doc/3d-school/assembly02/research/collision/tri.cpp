// Local-space double-precision dual AABB traversal. No Blender or geometry SDK dependency.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>
#include <numeric>
#include <limits>
#include <cassert>
using namespace std;
static constexpr double tiny=1e-10, eps2=tiny*tiny;

struct V {
    double x,y,z;
    double operator[](int i) const {return i==0?x:i==1?y:z;}
    V operator+(V b) const {return {x+b.x,y+b.y,z+b.z};}
    V operator-(V b) const {return {x-b.x,y-b.y,z-b.z};}
    V operator*(double k) const {return {x*k,y*k,z*k};}
    V cross(V b) const {return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    double dot(V b) const {return x*b.x+y*b.y+z*b.z;}
    double sq() const {return dot(*this);}
    V small(V b) const {return {min(x,b.x),min(y,b.y),min(z,b.z)};}
    V large(V b) const {return {max(x,b.x),max(y,b.y),max(z,b.z)};}
    V transform(const double *t) const {
        return {t[0]*x+t[1]*y+t[2]*z+t[3],t[4]*x+t[5]*y+t[6]*z+t[7],t[8]*x+t[9]*y+t[10]*z+t[11]};
    }
};
struct Box {
    V lo{1e100,1e100,1e100},hi{-1e100,-1e100,-1e100};
    void add(V p){lo=lo.small(p); hi=hi.large(p);}
    void join(const Box& b){lo=lo.small(b.lo);hi=hi.large(b.hi);}
    double gap(const Box& b)const {
        V d=(b.lo-hi).large(lo-b.hi).large({0,0,0});
        return d.sq();
    }
    int split()const{V d=hi-lo; return d.x>d.y?(d.x>d.z?0:2):(d.y>d.z?1:2);}
};
struct T {
    V p[3];
    V n;
    T(V a,V b,V c): p{a,b,c}, n((b-a).cross(c-a)){}
    Box box() const {Box b;for(auto v:p)b.add(v);return b;}
    bool joint(const T& o)const{for(auto a:p)for(auto b:o.p)if((a-b).sq()<eps2)return true;return false;}
    bool in(V x)const{
        // Works for points orthogonally projected onto the support plane.
        if(n.sq()==0) return false;
        for(int i=0;i<3;i++) if((p[(i+1)%3]-p[i]).cross(x-p[i]).dot(n)<-1.e-13*n.sq()) return false;
        return true;
    }
    bool cross(const T& b,V &hit)const{
        double s[3]={};
        for(int i=0;i<3;i++) s[i]=(b.p[i]-p[0]).dot(n);
        for(int j=2,i=0;i<3;j=i++){
            if(s[i]*s[j]>=0) continue;
            V q=b.p[i]+(b.p[j]-b.p[i])*(s[i]/(s[i]-s[j]));
            if(in(q)){hit=q;return true;}
        }
        return false;
    }
};
inline double sat(double x){return max(0.,min(1.,x));}
struct Near{
    double dd=1e100;
    V a{},b{};
    void test(V p,V q,bool swap=false){
        double z=(p-q).sq();
        if(z<dd){dd=z;a=swap?q:p;b=swap?p:q;}
    }
    void point(V p, const T &t,bool swap) {
        if(t.in(p)) test(p,p-t.n*((p-t.p[0]).dot(t.n)/t.n.sq()),swap);
        for(int j=2,i=0;i<3;j=i++){
            V d=t.p[j]-t.p[i];
            double k=d.sq()?sat((p-t.p[i]).dot(d)/d.sq()):0.;
            test(p,t.p[i]+d*k,swap);
        }
    }
    void edges(V p,V u,V q,V v){
        V n=u.cross(v);
        double den=n.sq(); if(!den) return;
        V a=q-p;
        double s=a.cross(v).dot(n), t=a.cross(u).dot(n);
        if(s>0 && s<den && t>0 && t<den) test(p+u*(s/den),q+v*(t/den));
    }
    // 6 segment/face crossing tests, 6 point/face (incl. point/edge), 9 edge/edge.
    bool measure(const T& l,const T& r,bool intersectPossible) {
        V x;
        if(intersectPossible&&(l.cross(r,x)||r.cross(l,x))){a=b=x;dd=0;return true;}
        for(auto v:l.p)point(v,r,false);
        for(auto v:r.p)point(v,l,true);
        for(int i=0;i<3;i++)for(int j=0;j<3;j++)edges(l.p[i],l.p[(i+1)%3]-l.p[i],r.p[j],r.p[(j+1)%3]-r.p[j]);
        return false;
    }
};
struct Node:Box {int l=0,r=0,first=0,last=0;bool leaf()const{return !l;}};
using F=array<int,3>;
struct BVH {
    vector<V> v;
    vector<F> f;
    vector<int> id;
    vector<Node> tree;
    vector<V> centre;
    T tri(int i)const{auto a=f[id[i]];return {v[a[0]],v[a[1]],v[a[2]]};}
    int build(int start,int end){
        int ix=int(tree.size());tree.emplace_back();
        Node node;
        node.first=start;node.last=end;
        if(end-start<=5){for(int i=start;i<end;i++)node.join(tri(i).box());}
        else{
            Box b;
            for(int i=start;i<end;i++)b.add(centre[id[i]]);
            int mid=(start+end)/2,d=b.split();
            nth_element(id.begin()+start,id.begin()+mid,id.begin()+end,
                [this,d](int i,int j){return centre[i][d]<centre[j][d];});
            node.l=build(start,mid);node.r=build(mid,end);
            node.join(tree[node.l]);node.join(tree[node.r]);
        }
        tree[ix]=node;
        return ix;
    }
    BVH(const V *p,int n,const F *q,int m):v(p,p+n),f(q,q+m),id(m),centre(m){
        iota(id.begin(),id.end(),0);
        for(int i=0;i<m;i++)centre[i]=v[f[i][0]]+v[f[i][1]]+v[f[i][2]];
        tree.reserve(m);build(0,m);vector<V>().swap(centre);
    }
    void move(const V *p,const double *t){
        for(int i=0;i<int(v.size());i++)v[i]=p[i].transform(t);
        for(int j=int(tree.size())-1;j>=0;j--){
            Node &a=tree[j];Box b;
            if(a.leaf()){for(int i=a.first;i<a.last;i++)b.join(tri(i).box());}
            else {b.join(tree[a.l]);b.join(tree[a.r]);}
            a.lo=b.lo;a.hi=b.hi;
        }
    }
};
struct Results{
    const BVH &a,&b;
    Near best{};
    int ia=-1,ib=-1;
    long long count=0,crossings=0,checked=0;
    Box hits;
    int flags; // 1 skip shared point, 2 check contact only, 4 check self
    int capacity=0;
    double *contacts=nullptr;
    Results(const BVH& a0,const BVH& b0,int flag):a(a0),b(b0),flags(flag){if(flags&2)best.dd=eps2;}
    double limit()const{return max(best.dd,eps2);}
    void step(int u,int w) {
        const Node& lhs=a.tree[u]; const Node& rhs=b.tree[w];
        if((flags&4)&&rhs.last<=lhs.first)return;
        if(lhs.leaf()&&rhs.leaf()){
            for(int i=lhs.first;i<lhs.last;i++){
                T l=a.tri(i);Box lb=l.box();if(lb.gap(rhs)>limit())continue;
                for(int j=rhs.first;j<rhs.last;j++){
                    if((flags&4)&&j<=i)continue;
                    T r=b.tri(j);double sep=lb.gap(r.box());
                    if(sep>limit()||((flags&1)&&l.joint(r)))continue;
                    checked++;
                    Near z;
                    bool cross=z.measure(l,r,sep==0);
                    if(z.dd<best.dd){best=z;ia=a.id[i];ib=b.id[j];}
                    if(z.dd<=eps2){
                        if(count<capacity){
                            double *dst=contacts+count*6;
                            dst[0]=a.id[i];dst[1]=b.id[j];dst[2]=z.a.x;dst[3]=z.a.y;dst[4]=z.a.z;dst[5]=cross;
                        }
                        hits.add(z.a);count++;crossings+=cross;
                    }
                }
            }
            return;
        }
        bool cutB=lhs.leaf()||(!rhs.leaf()&&(rhs.hi-rhs.lo).sq()>(lhs.hi-lhs.lo).sq());
        int p=cutB?rhs.l:lhs.l,q=cutB?rhs.r:lhs.r;
        double m=cutB?lhs.gap(b.tree[p]):rhs.gap(a.tree[p]);
        double n=cutB?lhs.gap(b.tree[q]):rhs.gap(a.tree[q]);
        if(n<m){swap(p,q);swap(m,n);}
        if(m<=limit())step(cutB?u:p,cutB?p:w);
        if(n<=limit())step(cutB?u:q,cutB?q:w);
    }
};
extern "C" {
BVH* newbvh(const V *v,int n,const F *f,int m){return new BVH(v,n,f,m);}
void freebvh(BVH *b){delete b;}
void reframe(BVH *b,const V *p,const double *t){b->move(p,t);}
void checkbvh(const BVH *a,const BVH *b,int flags,double *out,int cap,double *pairs){
    Results r(*a,*b,flags);
    r.capacity=cap;r.contacts=pairs;
    if(a->tree[0].gap(b->tree[0])<=r.limit())r.step(0,0);
    out[0]=r.count;out[1]=r.crossings;out[2]=r.checked;out[3]=sqrt(r.best.dd);out[4]=r.ia;out[5]=r.ib;
    for(int i=0;i<3;i++){
        out[6+i]=r.best.a[i];out[9+i]=r.best.b[i];out[12+i]=r.hits.lo[i];out[15+i]=r.hits.hi[i];
    }
}
}
// Exact finite projected depth difference in X over the intersection of two projected
// triangles in the YZ plane. For a nonempty polygon, minima occur at a contained vertex
// or a crossing of projected edges (both piecewise-affine X surfaces).
struct Depth {
    const BVH &a,&b;
    double *dst;
    double minGap=1.e100;
    V at{};
    long long samples=0;
    static double det(V u,V v){return u.y*v.z-u.z*v.y;}
    static bool projected(const Box &p,const Box &q){
        return p.hi.y>=q.lo.y&&q.hi.y>=p.lo.y&&p.hi.z>=q.lo.z&&q.hi.z>=p.lo.z;
    }
    static double inside(V u, const T& t){
        V p=t.p[0],v=t.p[1]-p,w=t.p[2]-p;
        double den=det(v,w);if(!den)return NAN;
        double q=det(u-p,w)/den,r=det(v,u-p)/den;
        if(q<-1.e-12||r<-1.e-12||q+r>1.+1.e-12)return NAN;
        return p.x+v.x*q+w.x*r;
    }
    void take(int k,V u,double gap){
        if(!isfinite(gap))return;
        samples++;
        if(gap<minGap){minGap=gap;at=u;}
        if(dst)dst[k]=min(dst[k],gap);
    }
    void scan(int k,const T& l,const T &r){
        for(auto p:l.p)take(k,p,p.x-inside(p,r));
        for(auto q:r.p){double x=inside(q,l);take(k,{x,q.y,q.z},x-q.x);}
        for(int i=0;i<3;i++)for(int j=0;j<3;j++){
            V p=l.p[i],q=r.p[j],u=l.p[(i+1)%3]-p,v=r.p[(j+1)%3]-q,d=q-p;
            double den=det(u,v);if(!den)continue;
            double s=det(d,v)/den,t=det(d,u)/den;
            if(s<0||t<0||s>1||t>1)continue;
            V x=p+u*s;
            take(k,x,x.x-(q.x+v.x*t));
        }
    }
    void step(int u,int w){
        const auto& l=a.tree[u];const auto& r=b.tree[w];
        if(!projected(l,r))return;
        if(!dst&&l.lo.x-r.hi.x>=minGap)return;
        if(l.leaf()&&r.leaf()){
            for(int i=l.first;i<l.last;i++){
                T t=a.tri(i);Box tb=t.box();if(!projected(tb,r))continue;
                for(int j=r.first;j<r.last;j++){T s=b.tri(j);if(projected(tb,s.box()))scan(b.id[j],t,s);}
            }
            return;
        }
        if(l.leaf()||(!r.leaf()&&(r.hi-r.lo).sq()>(l.hi-l.lo).sq())){step(u,r.l);step(u,r.r);}
        else{step(l.l,w);step(l.r,w);}
    }
};
extern "C" void projectedgap(const BVH* a,const BVH* b,double *out,double *dst){
    Depth d{*a,*b,dst};
    d.step(0,0);
    out[0]=d.minGap;for(int i=0;i<3;i++)out[i+1]=d.at[i];out[4]=d.samples;
}
