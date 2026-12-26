#include <algorithm>
#include <vector>
#include <array>
#include <cmath>
using V=std::array<double,3>;
using T=std::array<int,3>;
using C=std::array<unsigned char,3>;
V operator+(V a,V b){return {a[0]+b[0],a[1]+b[1],a[2]+b[2]};}
V operator-(V a,V b){return {a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
V operator*(V a,double d){return {a[0]*d,a[1]*d,a[2]*d};}
double dot(V a,V b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
double wedge(V a,V b){return a[0]*b[1]-a[1]*b[0];}
V cross(V a,V b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
V unit(V a){return a*(1./std::max(1.e-12,sqrt(dot(a,a))));}
extern "C" void raster(int w, int n, int m, V*p,T*f, C*im,double*zz,int mode){
 std::vector<V> normals(n);
 for (int i=0; i<m; ++i) {
  T r=f[i];V a=p[r[0]],b=p[r[1]],c=p[r[2]],normal=cross(b-a,c-a);
  for(int k=0;k<3;k++) normals[r[k]]=normals[r[k]]+normal;
 }
 for(auto &a:normals)a=unit(a);
 V lamp=unit({.34,.66,1.}),shade=mode==1?V{120,135,161}:(mode==2?V{214,173,89}:V{252,218,179});
 for (int i=0; i<m; ++i) {
  T r=f[i];V a=p[r[0]],b=p[r[1]],c=p[r[2]],e=b-a,h=c-a;
  double area=wedge(e,h);
  if(area<=1.e-9)continue;
  int x0=std::max(0,(int)std::ceil(std::min({a[0],b[0],c[0]}))),x1=std::min(w-1,(int)std::max({a[0],b[0],c[0]}));
  int y0=std::max(0,(int)std::ceil(std::min({a[1],b[1],c[1]}))),y1=std::min(w-1,(int)std::max({a[1],b[1],c[1]}));
  for(int j=y0;j<=y1;j++)for(int k=x0;k<=x1;k++){
   V q{double(k)-a[0],double(j)-a[1],0.};double u=wedge(q,h)/area,v=wedge(e,q)/area;
   if(u<0.||v<0.||u+v>1.)continue;
   double z=a[2]+u*e[2]+v*h[2];
   int l=(w-1-j)*w+k;
   if(z<=zz[l])continue;
   zz[l]=z;
   V normal=unit(normals[r[0]]*(1.-u-v)+normals[r[1]]*u+normals[r[2]]*v);
   double b=.26+.68*std::max(0.,dot(lamp,normal))+.1*normal[2]+.08*std::pow(std::max(0.,dot(unit({.14,.34,1}),normal)),24.);
   for(int j=0;j<3;j++)im[l][j]=std::clamp(int(shade[j]*b),0,255);
  }
 }
}
