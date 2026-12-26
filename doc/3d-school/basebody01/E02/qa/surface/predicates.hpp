// Filtered determinant signs for finite binary32 coordinates. No tolerance is
// used to turn a close miss into a contact. Compile without floating contraction.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <utility>
using u32 = uint32_t;
using u64 = uint64_t;
using u128 = __uint128_t;
static_assert(sizeof(float)==4 && std::numeric_limits<float>::is_iec559);
struct V { float s[3]; float operator[](int i) const {return s[i];} };
struct Face { u32 s[3]; u32 operator[](int i) const {return s[i];} };
static_assert(sizeof(V)==12 && sizeof(Face)==12);
struct P {
    double x=0,y=0,z=0;
    P() = default;
    P(double a,double b,double c):x(a),y(b),z(c){}
    P(V a):x(a[0]),y(a[1]),z(a[2]){}
    P operator+(P b) const {return {x+b.x,y+b.y,z+b.z};}
    P operator-(P b) const {return {x-b.x,y-b.y,z-b.z};}
    P operator*(double k) const {return {x*k,y*k,z*k};}
    double dot(P b) const {return x*b.x+y*b.y+z*b.z;}
    P cross(P b) const {return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    double sq() const {return dot(*this);}
    double len() const {return std::sqrt(sq());}
    int dominant() const {
        double a=std::abs(x), b=std::abs(y), c=std::abs(z);
        return a>b ? (a>c ? 0:2) : (b>c ? 1:2);
    }
};

// Floats are signed integers times 2^-149. A product of three 24-bit
// significands needs 72 bits. Its shift is at most 3*253. 14 limbs suffice
// for each of two unsigned sums with up to 24 terms, including carries.
struct Exact {
    struct Bits {
        u32 mant, shift, negative;
        explicit Bits(float a) {
            u32 bits; std::memcpy(&bits,&a,sizeof(a));
            u32 e=(bits>>23)&255;
            mant=(bits&0x7fffff) | (e ? 0x800000 : 0);
            shift=e ? e-1 : 0;
            negative=bits>>31;
        }
    };
    u64 bins[2][14]={};
    static void add64(u64* a,u64 x) {
        while(x){u64 old=*a;*a+=x;x=*a<old;++a;}
    }
    void add(float a,float b,float c,bool negative) {
        Bits x(a), y(b), z(c);
        u128 q=u128(x.mant)*y.mant*z.mant;
        if(!q)return;
        unsigned pos=x.shift+y.shift+z.shift, rem=pos%64;
        u64* t=bins[negative^x.negative^y.negative^z.negative]+pos/64;
        add64(t,u64(q<<rem));
        add64(t+1,u64(q>>(64-rem)));
        if(rem)add64(t+2,u64(q>>(128-rem)));
    }
    void det(V x,V y,V z,bool minus) {
        for(int i=0;i<3;++i){
            add(x[i],y[(i+1)%3],z[(i+2)%3],minus);
            add(x[i],y[(i+2)%3],z[(i+1)%3],!minus);
        }
    }
    double value() const {
        int k=13;
        while(k>=0 && bins[0][k]==bins[1][k])--k;
        if(k<0)return 0;
        bool neg=bins[1][k]>bins[0][k];
        const u64 *a=bins[neg],*b=bins[!neg];
        u64 tmp[14]={}; u128 borrow=0;
        for(int i=0;i<=k;++i) {
            u128 t=u128(b[i])+borrow;
            tmp[i]=u64(u128(a[i])-t); borrow=u128(a[i])<t;
        }
        double result=0;
        for(int i=k;i>=0;--i)result=std::ldexp(result,64)+tmp[i];
        return std::ldexp(neg?-result:result,-447);
    }
};
inline double orient2(V a,V b,V c,int d) {
    int i=(d+1)%3,j=(d+2)%3;
    double x=(double(b[i])-a[i])*(double(c[j])-a[j]);
    double y=(double(b[j])-a[j])*(double(c[i])-a[i]);
    double z=x-y;
    if(std::abs(z)>1.e-13*(std::abs(x)+std::abs(y)))return z;
    if((a[i]==b[i]||a[j]==c[j])&&(a[j]==b[j]||a[i]==c[i]))return 0;
    Exact q;
    q.add(a[i],b[j],1,false);q.add(b[i],c[j],1,false);q.add(c[i],a[j],1,false);
    q.add(a[j],b[i],1,true);q.add(b[j],c[i],1,true);q.add(c[j],a[i],1,true);
    return q.value();
}
inline double orient3(V a,V b,V c,V d) {
    P u=P(b)-a,v=P(c)-a,w=P(d)-a;
    double l0=u.y*v.z,l1=u.z*v.x,l2=u.x*v.y;
    double r0=u.z*v.y,r1=u.x*v.z,r2=u.y*v.x;
    double det=(l0-r0)*w.x+(l1-r1)*w.y+(l2-r2)*w.z;
    using std::abs;
    double bound=(abs(l0)+abs(r0))*abs(w.x)+(abs(l1)+abs(r1))*abs(w.y)+(abs(l2)+abs(r2))*abs(w.z);
    if(abs(det)>1.e-13*bound || bound==0)return det;
    Exact q;
    q.det(b,c,d,false);q.det(a,c,d,true);q.det(b,a,d,true);q.det(b,c,a,true);
    return q.value();
}

struct Tri {
    V p[3];
    Tri(const V* x, Face f):p{x[f[0]],x[f[1]],x[f[2]]}{}
    P normal() const {
        return {orient2(p[0],p[1],p[2],0),orient2(p[0],p[1],p[2],1),orient2(p[0],p[1],p[2],2)};
    }
    P center() const {return (P(p[0])+p[1]+p[2])*(1./3.);}
    double side(V point) const {return orient3(p[0],p[1],p[2],point);}
};
inline bool opposite(double s,double t){return (s<0&&t>0)||(s>0&&t<0);}
inline bool nonnegative_or_nonpositive(double u,double v,double w) {
    return (u>=0&&v>=0&&w>=0)||(u<=0&&v<=0&&w<=0);
}
inline P interpolation(V x,V y,double u,double v){
    return P(x)+(P(y)-x)*(u/(u-v));
}
enum Contact { MISS=0, CROSS=1, TOUCH=2, OVERLAP=3, FLAT_TOUCH=4 };
struct Hit {
    P point{};
    bool found=false, span=false;
    void put(P p) {
        if(!found){found=true;point=p;}
        else if((point-p).sq()>1.e-26)span=true;
    }
};
inline bool in2(const Tri& a,V p,int d) {
    return nonnegative_or_nonpositive(orient2(a.p[0],a.p[1],p,d),orient2(a.p[1],a.p[2],p,d),
                                      orient2(a.p[2],a.p[0],p,d));
}
inline Contact coplanar(const Tri& a,const Tri& b,Hit& hit) {
    int d=a.normal().dominant();
    bool boundary=false;
    for(int pass=0;pass<2;++pass) {
        auto& left=pass?b:a;
        auto& right=pass?a:b;
        double sign=orient2(left.p[0],left.p[1],left.p[2],d)>0 ? 1:-1;
        for(int i=0;i<3;++i) {
            V x=left.p[i],y=left.p[(i+1)%3];
            double mx=-std::numeric_limits<double>::infinity();
            for(V p:right.p)mx=std::max(mx,sign*orient2(x,y,p,d));
            if(mx<0)return MISS;
            if(mx==0)boundary=true;
        }
    }
    for(V v:a.p)if(in2(b,v,d))hit.put(P(v));
    for(V v:b.p)if(in2(a,v,d))hit.put(P(v));
    for(int i=0;i<3&&!hit.found;++i)for(int j=0;j<3;++j) {
        V x=a.p[i],y=a.p[(i+1)%3],p=b.p[j],q=b.p[(j+1)%3];
        double s=orient2(p,q,x,d),t=orient2(p,q,y,d);
        if(opposite(s,t)&&opposite(orient2(x,y,p,d),orient2(x,y,q,d)))hit.put(interpolation(x,y,s,t));
    }
    return boundary ? FLAT_TOUCH : OVERLAP;
}
inline void segments(const Tri& a,const Tri& b,const double* side,Hit& hit) {
    for(int i=0;i<3;++i) {
        int j=(i+1)%3;
        double s=side[i],t=side[j];
        if((s==0&&t==0) || ((s>0&&t>0)||(s<0&&t<0)))continue;
        V x=a.p[i],y=a.p[j];
        double u=orient3(x,y,b.p[0],b.p[1]),v=orient3(x,y,b.p[1],b.p[2]);
        if(opposite(u,v))continue;
        double w=orient3(x,y,b.p[2],b.p[0]);
        if(nonnegative_or_nonpositive(u,v,w)){
            hit.put(interpolation(x,y,s,t));
            if(u!=0&&v!=0&&w!=0&&opposite(s,t))hit.span=true;
        }
    }
}
inline Contact intersect(const Tri& a,const Tri& b,Hit& hit) {
    double da[3],db[3];
    for(int i=0;i<3;++i)da[i]=b.side(a.p[i]);
    auto [amin,amax]=std::minmax({da[0],da[1],da[2]});
    if(amin>0||amax<0)return MISS;
    if(amin==0&&amax==0)return coplanar(a,b,hit);
    for(int i=0;i<3;++i)db[i]=a.side(b.p[i]);
    auto [bmin,bmax]=std::minmax({db[0],db[1],db[2]});
    if(bmin>0||bmax<0)return MISS;
    segments(a,b,da,hit);
    segments(b,a,db,hit);
    if(!hit.found)return MISS;
    return amin<0&&amax>0&&bmin<0&&bmax>0&&hit.span ? CROSS:TOUCH;
}
