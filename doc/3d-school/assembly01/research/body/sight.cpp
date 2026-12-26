// Orthographic first hit at every pixel centre. Inputs are already in image-space
// coordinates, z is camera distance. Camera's smaller z comes first.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>
struct P {double x,y,z;};
int main() {
  int info[3];
  if(fread(info,sizeof(int),3,stdin)!=3)return 1;
  int width=info[0],height=info[1];
  std::vector<double> z(width*height,1.e20);
  for(int t=0;t<info[2];++t) {
    P v[3];
    if(fread(v,sizeof(P),3,stdin)!=3)return 2;
    int x0=std::max(0,int(std::ceil(std::min({v[0].x,v[1].x,v[2].x})-.5)));
    int x1=std::min(width-1,int(std::floor(std::max({v[0].x,v[1].x,v[2].x})-.5)));
    int y0=std::max(0,int(std::ceil(std::min({v[0].y,v[1].y,v[2].y})-.5)));
    int y1=std::min(height-1,int(std::floor(std::max({v[0].y,v[1].y,v[2].y})-.5)));
    const double a=v[1].x-v[0].x,b=v[2].x-v[0].x,c=v[1].y-v[0].y,d=v[2].y-v[0].y;
    const double det=a*d-b*c;
    if(det==0)continue;
    for(int y=y0;y<=y1;++y)for(int x=x0;x<=x1;++x) {
      double dx=x+.5-v[0].x,dy=y+.5-v[0].y;
      double u=(dx*d-dy*b)/det,w=(dy*a-dx*c)/det;
      if(u>=-1.e-11 && w>=-1.e-11 && u+w<=1+1.e-11) {
        double value=v[0].z+u*(v[1].z-v[0].z)+w*(v[2].z-v[0].z);
        z[x+width*y]=std::min(z[x+width*y],value);
      }
    }
  }
  fwrite(z.data(),sizeof(double),z.size(),stdout);
}
