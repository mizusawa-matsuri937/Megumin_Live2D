// Orthographic, opaque diagnostic view of the original triangles.
// Each view uses the same depth and barycentric weights before/after.
#include <cmath>
#include <algorithm>
#include <vector>
struct V { double x,y,z; };
extern "C" void raster(int w,int h,int n,const V *xyz,const int *tri,const double *src,float *result){
 std::vector<double> depth(w*h,-1e30);
 for(int i=0;i<n;i++){
  auto a=xyz[tri[3*i]],b=xyz[tri[3*i+1]],c=xyz[tri[3*i+2]];
  int x0=std::max(0,int(std::ceil(std::min({a.x,b.x,c.x}))));
  int x1=std::min(w-1,int(std::floor(std::max({a.x,b.x,c.x}))));
  int y0=std::max(0,int(std::ceil(std::min({a.y,b.y,c.y}))));
  int y1=std::min(h-1,int(std::floor(std::max({a.y,b.y,c.y}))));
  if(x0>x1||y0>y1)continue;
  auto bx=b.x-a.x,by=b.y-a.y,cx=c.x-a.x,cy=c.y-a.y;
  double det=bx*cy-by*cx;
  if(std::abs(det)<1e-14)continue;
  for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
   double u=((x-a.x)*cy-(y-a.y)*cx)/det,v=((y-a.y)*bx-(x-a.x)*by)/det;
   if(u<-1e-10||v<-1e-10||u+v>1.0000000001) continue;
   int ix=x+y*w;
   double z=a.z+u*(b.z-a.z)+v*(c.z-a.z);
   if(z<=depth[ix])continue;
   depth[ix]=z;
   for(int k=0;k<2;k++){
    auto p=src+6*i+3*k;
    double dye=(1-u-v)*p[0]+u*p[1]+v*p[2];
    double t=std::clamp((dye-.31)/.38,0.,1.);
    result[2*ix+k]=float(t*t*(3-2*t));
   }
  }
 }
}
