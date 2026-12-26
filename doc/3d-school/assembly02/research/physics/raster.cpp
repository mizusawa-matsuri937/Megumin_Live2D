// Orthographic plot of *measured* triangles for a geometry diagram.
// Column coordinate is X at right profile, -X at left profile and Y at front.
// A triangle's scalar shading uses only its orientation, never the production textures.
#include <array>
#include <algorithm>
#include <cmath>
using namespace std;
using V=array<float,3>;
using F=array<int,3>;
extern "C" void plot(const V *vertices,const F *faces,const int *labels,
                     int face_count,int W,int H,float *depth,int *plate,float *tilt) {
    for(int i=0;i<face_count;i++){
        const F &f=faces[i];
        V a=vertices[f[0]],b=vertices[f[1]],c=vertices[f[2]];
        int x0=max(0,(int)floor(min({a[0],b[0],c[0]}))),x1=min(W-1,(int)ceil(max({a[0],b[0],c[0]})));
        int y0=max(0,(int)floor(min({a[1],b[1],c[1]}))),y1=min(H-1,(int)ceil(max({a[1],b[1],c[1]})));
        if (x0>x1||y0>y1)continue;
        V u,v;
        for(int j=0;j<3;j++){u[j]=b[j]-a[j];v[j]=c[j]-a[j];}
        double nx=u[1]*v[2]-u[2]*v[1],ny=u[2]*v[0]-u[0]*v[2],nz=u[0]*v[1]-u[1]*v[0];
        if (abs(nz)<1.e-8)continue;
        double d=(.95*nz-.28*ny-.1*nx)/sqrt(nx*nx+ny*ny+nz*nz);
        if(nz<0)d=-d;
        for(int y=y0;y<=y1;y++){
            for(int x=x0;x<=x1;x++){
                float dx=x+.5f-a[0],dy=y+.5f-a[1];
                double hu=(dx*v[1]-dy*v[0])/nz,hv=(u[0]*dy-u[1]*dx)/nz;
                if(hu<0||hv<0||hu+hv>1.)continue;
                float z=a[2]+hu*u[2]+hv*v[2];
                int ind=y*W+x;
                if(z>depth[ind]){
                    depth[ind]=z;plate[ind]=labels[i];tilt[ind]=d;
                }
            }
        }
    }
}
