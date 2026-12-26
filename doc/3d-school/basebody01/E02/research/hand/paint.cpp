// Orthographic UV-plane density diagram. Sub-pixel triangles use the maximum
// directional stretch inside each plotted cell so narrow seams remain visible.
#include <algorithm>
#include <array>
#include <cmath>
using D=std::array<double,2>;
using T=std::array<int,3>;
double cross(D a,D b,double x,double y){return(b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]);}
extern "C" int paint(int n,int size,const T*f,const D*q,const double*ratio,unsigned char*out){
    auto put=[&](int x,int y,int value){
        if(x>=0&&x<size&&y>=0&&y<size){
            auto &v=out[(size-1-y)*size+x];v=std::max(v,(unsigned char)value);
        }
    };
    for(int i=0;i<n;i++){
        const int label=ratio[i]<1.25?1:ratio[i]<1.6?2:ratio[i]<2?3:ratio[i]<4?4:5;
        D a=q[f[i][0]],b=q[f[i][1]],c=q[f[i][2]];
        auto lower=[&](int j){return int(std::min({a[j],b[j],c[j]}));};
        auto upper=[&](int j){return int(std::max({a[j],b[j],c[j]}));};
        int x0=lower(0),x1=upper(0),y0=lower(1),y1=upper(1);
        bool any=false;
        for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
            if(cross(a,b,x+.5,y+.5)>=0&&cross(b,c,x+.5,y+.5)>=0&&cross(c,a,x+.5,y+.5)>=0){put(x,y,label);any=true;}
        }
        if(!any)put(int((a[0]+b[0]+c[0])/3),int((a[1]+b[1]+c[1])/3),label);
    }
    return 0;
}
