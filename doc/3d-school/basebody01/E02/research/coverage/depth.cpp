// E02 geometric visibility sampler. The nearest hit is compared in world BU.
// Orthographic rays through pixel centers. Cloth is double-sided. Filter cropped back-facing skin. No images modified.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
using std::max;using std::min;
struct Point {double x,y,z;};
static inline double dot(const Point& a,const Point& b){return a.x*b.x+a.y*b.y+a.z*b.z;}
struct Target {
    int w;
    double s;
    std::vector<double> depth;
    std::vector<int> first;
    std::vector<Point> pts;
    Target(int res,double span):w(res),s(res/span),depth(w*w,-1.e9),first(w*w,-1){}
    void paint(const Point *v,int nv,const int *f,int nf,const Point *view,bool cloth) {
        pts.resize(nv);
        for (int i=0;i<nv;++i){
            Point t={v[i].x-view[0].x,v[i].y-view[0].y,v[i].z-view[0].z};
            pts[i]={s*dot(t,view[1])+.5*(w-1),s*dot(t,view[2])+.5*(w-1),dot(t,view[3])};
        }
        for(int t=0;t<nf;++t){
            auto &a=pts[f[3*t]],&b=pts[f[3*t+1]],&c=pts[f[3*t+2]];
            int xmin=max(0,int(std::ceil(min({a.x,b.x,c.x}))));
            int xmax=min(w-1,int(std::floor(max({a.x,b.x,c.x}))));
            int ymin=max(0,int(std::ceil(min({a.y,b.y,c.y}))));
            int ymax=min(w-1,int(std::floor(max({a.y,b.y,c.y}))));
            if (xmin>xmax||ymin>ymax) continue;
            const double x1=b.x-a.x,x2=c.x-a.x,y1=b.y-a.y,y2=c.y-a.y;
            const double det=x1*y2-x2*y1;
            if (std::abs(det)<1e-15 || (!cloth && det<0)) continue;
            const double ux=y2/det,uy=-x2/det,vx=-y1/det,vy=x1/det;
            for(int y=ymin;y<=ymax;++y){
                const int row=y*w;
                for(int x=xmin;x<=xmax;++x){
                    const double u=(x-a.x)*ux+(y-a.y)*uy, v0=(x-a.x)*vx+(y-a.y)*vy;
                    if(u>=-1e-11&&v0>=-1e-11&&u+v0<=1.00000000001){
                        const int k=row+x;
                        const double d=a.z+u*(b.z-a.z)+v0*(c.z-a.z);
                        if (d>depth[k]){depth[k]=d;first[k]=cloth?-2:t;}
                    }
                }
            }
        }
    }
};
extern "C" void probe(int res,double scale,const Point* view,
    const Point *skin,int nv,const int* f,int nf,
    const Point *shell,int ng,const int* g,int nm,
    unsigned char* seen,unsigned char* visible) {
    Target z(res,scale);
    z.paint(skin,nv,f,nf,view,false);
    for(auto j:z.first) if(j>=0) seen[j]=1;
    z.paint(shell,ng,g,nm,view,true);
    for(auto j:z.first) if(j>=0) visible[j]=1;
}
