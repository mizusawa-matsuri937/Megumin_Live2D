// Orthographic frontmost-surface diagnostic for a local A02 neck window.
#include <algorithm>
#include <cmath>
#include <cstdint>
extern "C" void draw(const double *input, const int32_t *indices, const int8_t *parts, int nf, int width, int height, int stride, double *depth, int8_t *kind, double *second) {
  for(int i=0;i<nf;i++) {
    const auto *f=indices+3*i;
    const double *a=input+f[0]*3, *b=input+f[1]*3, *c=input+f[2]*3;
    int x0=std::max(0,int(std::ceil(std::min({a[0],b[0],c[0]})-.5)));
    int x1=std::min(width-1,int(std::floor(std::max({a[0],b[0],c[0]})-.5)));
    int y0=std::max(0,int(std::ceil(std::min({a[1],b[1],c[1]})-.5)));
    int y1=std::min(height-1,int(std::floor(std::max({a[1],b[1],c[1]})-.5)));
    if(x0>x1||y0>y1)continue;
    double u0=b[0]-a[0],u1=b[1]-a[1],v0=c[0]-a[0],v1=c[1]-a[1];
    double det=u0*v1-u1*v0;
    if(std::abs(det)<1.e-15)continue;
    for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++) {
      double dx=x+.5-a[0],dy=y+.5-a[1];
      double u=(dx*v1-dy*v0)/det,v=(dy*u0-dx*u1)/det;
      if(u< -1.e-9||v< -1.e-9||u+v>1.000000001)continue;
      double z=a[2]+u*(b[2]-a[2])+v*(c[2]-a[2]);
      int k=y*width+x;
      if(z>depth[k]){
        depth[k]=z;
        kind[k]=parts[i];
      }
      if(parts[i]==1||parts[i]==2) {
        int j=k+stride*(parts[i]-1);
        if(z>second[j])second[j]=z;
      }
    }
  }
}
