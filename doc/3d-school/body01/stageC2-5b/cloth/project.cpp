// Orthographic first-hit previews. Diagnostic per-face IDs only, no geometry writes.
#include <cmath>
#include <array>
#include <algorithm>
#include <vector>
#include <cstdint>
struct P{float u,v,w;};
extern "C" void raster(int W,int H,int N,int F,float multiplier,const float*view,const float*xyz,const int*tris,const unsigned char*show,int*hit){
 std::vector<float> depths(W*H,-1e10f);
 std::vector<P> uvw(N);
 for(int i=0;i<N;i++){
  auto dot=[&](int k){const float*a=view+k;return (a[0]*xyz[3*i]+a[1]*xyz[3*i+1]+a[2]*xyz[3*i+2]-a[3]);};
  uvw[i]={dot(0)*multiplier+W*.5f,-dot(4)*multiplier+H*.5f,dot(8)};
 }
 for(int i=0;i<F;i++){
  if(!show[i])continue;
  auto a=uvw[tris[3*i]], b=uvw[tris[3*i+1]], c=uvw[tris[3*i+2]];
  float ux=b.u-a.u,uy=b.v-a.v,vx=c.u-a.u,vy=c.v-a.v,inv=1/(ux*vy-vx*uy);
  if(!std::isfinite(inv))continue;
  int x0=std::max(0,(int)std::ceil(std::min({a.u,b.u,c.u}))), x1=std::min(W-1,(int)std::floor(std::max({a.u,b.u,c.u})));
  int y0=std::max(0,(int)std::ceil(std::min({a.v,b.v,c.v}))), y1=std::min(H-1,(int)std::floor(std::max({a.v,b.v,c.v})));
  for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
   float l=((x-a.u)*vy-(y-a.v)*vx)*inv,m=((y-a.v)*ux-(x-a.u)*uy)*inv;
   if(l<-.00001f||m<-.00001f||l+m>1.00001f)continue;
   float w=a.w+l*(b.w-a.w)+m*(c.w-a.w);
   int id=y*W+x;
   if(w>depths[id]){depths[id]=w;hit[id]=i;}
  }
 }
}

