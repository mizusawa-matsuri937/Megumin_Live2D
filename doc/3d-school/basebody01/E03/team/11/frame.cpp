// E03 signed normal residuals measured relative to blended bone orientation.
// Deterministic single-threaded loops, no copies of vertex or topology data.
#include <cmath>
#include <algorithm>
#include <cstdint>
#include <limits>
using std::max;
using std::min;
using u=uint32_t;
struct Vec {
 double x,y,z;
 Vec operator+(Vec b)const{return {x+b.x,y+b.y,z+b.z};}
 Vec operator-(Vec b)const{return {x-b.x,y-b.y,z-b.z};}
 Vec operator*(double k)const{return {x*k,y*k,z*k};}
 double dot(Vec b)const{return x*b.x+y*b.y+z*b.z;}
 Vec cross(Vec b)const{return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
 double len2()const{return dot(*this);}
};
struct P { float x,y,z; operator Vec()const{return {x,y,z};} };
struct Q {
 double r,i,j,k;
 double dot(Q q)const{return r*q.r+i*q.i+j*q.j+k*q.k;}
 void add(Q q,double s){r+=s*q.r;i+=s*q.i;j+=s*q.j;k+=s*q.k;}
 Vec rotate(Vec n)const{
    Vec v{i,j,k};
    return n+(n*r+v.cross(n)).cross(v)*(-2./dot(*this));
 }
};
struct W {
 const u* off;
 const u* group;
 const float* val;
 u strongest(u p)const{
   u best=off[p];
   for(u i=off[p];i<off[p+1];++i) if(val[i]>val[best])best=i;
   return group[best];
 }
};
extern "C" int check_edges(u nv,u ne,const u* edges,const u* off,const u* group,
                           const float* val,double* out,u* hist){
 W w{off,group,val};
 for(u i=0;i<ne;++i){
   u a=edges[i*2],b=edges[i*2+1];
   if(a>=nv||b>=nv)return 1;
   double common=0,total=0;
   for(u j=off[a];j<off[a+1];++j){
     total+=val[j];
     for(u k=off[b];k<off[b+1];++k)
       if(w.group[j]==w.group[k]){common+=min(val[j],val[k]);break;}
   }
   for(u k=off[b];k<off[b+1];++k)total+=val[k];
   double d=max(0.,.5*total-common);
   out[0]+=d;
   if(d>out[1]){out[1]=d;out[2]=i;}
   out[3]+=d>.25;out[4]+=d>.5;out[5]+=d>.99999;
   ++hist[int(min(1000.,d*1000.))];
 }
 return 0;
}
static inline void accumulate(double* s,u f,double a0,double a,double cosn,double dmin,double dmax){
 ++s[0]; s[1]+=a0; s[2]+=a;
 if(!a||!a0||!std::isfinite(cosn)){++s[3];s[17]=f;return;}
 s[4]+=cosn<0.;s[5]+=cosn<.5;
 if(s[0]==1||cosn<s[6]){s[6]=cosn;s[7]=f;}
 if(s[0]==1||dmax>s[8]){s[8]=dmax;s[9]=f;}
 if(s[0]==1||dmin<s[10]){s[10]=dmin;s[11]=f;}
 s[12]+=dmax>1.5;s[13]+=dmin<.5;
 s[14]+=a/a0>1.5;s[15]+=a/a0<.5;
 s[16]+=cosn;
}
extern "C" int check_frame(u nv,u nf,const P* v0,const P* v,const u* f,
                           const u* off,const u* group,const float* val,
                           const Q* rotations,u ng,u n,const u* ids,u stride,
                           double* stats,u* hist,u* samples){
 W w{off,group,val};
 u k=0;
 for(u j=0;j<n;j+=stride){
   u fi=ids?ids[j]:j;
   if(fi>=nf)return 1;
   const u* t=f+3*fi;
   for(u c=0;c<3;++c) if(t[c]>=nv||off[t[c]]==off[t[c]+1])return 2;
   u g=w.strongest(t[0]);
   if(g>=ng)return 3;
   Q q{},ref=rotations[g];
   Vec a[3],b[3];
   for(u c=0;c<3;++c){
     u p=t[c];
     a[c]=v0[p]; b[c]=v[p];
     for(u r=off[p];r<off[p+1];++r){
       if(group[r]>=ng)return 3;
       auto qc=rotations[group[r]];
       q.add(qc,qc.dot(ref)<0?-val[r]:val[r]);
     }
   }
   Vec x=(a[1]-a[0]).cross(a[2]-a[0]),y=(b[1]-b[0]).cross(b[2]-b[0]);
   double ar0=.5*std::sqrt(x.len2()),ar=.5*std::sqrt(y.len2());
   double c=q.rotate(x).dot(y)/(4.*ar0*ar);
   double lo=1e50,hi=0.;
   for(u e=0;e<3;++e){
     u d=(e+1)%3;
     double l=(b[e]-b[d]).len2()/(a[e]-a[d]).len2();
     lo=min(lo,l); hi=max(hi,l);
   }
   lo=std::sqrt(lo);hi=std::sqrt(hi);
   if(!std::isfinite(ar0)||!std::isfinite(ar)||!std::isfinite(lo)||!std::isfinite(hi))return 4;
   accumulate(stats,fi,ar0,ar,c,lo,hi);
   accumulate(stats+18*(g+1),fi,ar0,ar,c,lo,hi);
   if(c<0.&&k<16)samples[k++]=fi;
   ++hist[int(min(2000.,lo*1000.))];
   ++hist[2001+int(min(2000.,hi*1000.))];
   if(std::isfinite(c))++hist[4002+int(min(2000.,max(0.,(1.-c)*1000.)))];
 }
 return 0;
}
