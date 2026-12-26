#include <vector>
#include <cmath>
#include <algorithm>
#include <cstdlib>
#include <cstdio>
#include <cstdint>
#include <string>
using namespace std;
struct V { float x,y,z;
 V operator+(V a)const{return {x+a.x,y+a.y,z+a.z};}
 V operator-(V a)const{return {x-a.x,y-a.y,z-a.z};}
 V operator*(float s)const{return{x*s,y*s,z*s};}
 float dot(V a)const{return x*a.x+y*a.y+z*a.z;}
 V cross(V a)const{return{y*a.z-z*a.y,z*a.x-x*a.z,x*a.y-y*a.x};}
 V unit()const{return (*this)*(1.f/sqrtf(max(.00000001f,dot(*this))));}
};
struct M { V c; float shade,ink; };
struct Tri { V p[3], n[3]; M mat;};
struct Pixel { V c; float z,ink,occ; };
struct RGBA {uint8_t r,g,b,a;};
float sat(float v){return max(0.f,min(1.f,v));}
float ramp(float v){v=sat(v);return v*v*(3-2*v);}
int main(int argc,char**argv){
 auto f=fopen(argv[1],"rb");
 fseek(f,0,SEEK_END);size_t n=ftell(f)/sizeof(Tri);rewind(f);
 vector<Tri> tris(n);if(fread(tris.data(),sizeof(Tri),n,f)!=n)return 2;fclose(f);
 int W=atoi(argv[3]),H=atoi(argv[4]),AA=atoi(argv[5]),w=W*AA,h=H*AA;
 float cx=atof(argv[6]),cz=atof(argv[7]),k=h/atof(argv[8]),yaw=atof(argv[9])*M_PI/180,el=atof(argv[10])*M_PI/180;
 int mode=atoi(argv[11]);float c=cosf(yaw),s=sinf(yaw),a=sinf(el),b=cosf(el);
 V R={c,s,0},F={s*b,-c*b,a},U={-s*a,c*a,b},O={cx,0,cz};if(argc>12)O=O+R*atof(argv[12]);
 V L=(V{.54,-.66,.69}).unit();vector<Pixel> out(w*h,{{0,0,0},-1e7,0,0});
 for(const auto &tri:tris){
   V pts[3];
   for(int i=0;i<3;i++){
     auto v=tri.p[i]-O;
     pts[i]={w*.5f+v.dot(R)*k-.5f,h*.5f-v.dot(U)*k-.5f,v.dot(F)};
   }
   auto p=pts[0],q=pts[1],r=pts[2];
   int x0=max(0,(int)ceilf(min({p.x,q.x,r.x}))),y0=max(0,(int)ceilf(min({p.y,q.y,r.y})));
   int x1=min(w-1,(int)floorf(max({p.x,q.x,r.x}))),y1=min(h-1,(int)floorf(max({p.y,q.y,r.y})));
   if(x1<x0||y1<y0)continue;
   auto d=q-p,e=r-p;float A=d.x*e.y-d.y*e.x;if(abs(A)<1e-9)continue;
   auto l=tri.mat;
   for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
      float u=((x-p.x)*e.y-(y-p.y)*e.x)/A,v=((y-p.y)*d.x-(x-p.x)*d.y)/A;
      if(u<-.00001||v<-.00001||u+v>1.00001)continue;
      float z=p.z+u*d.z+v*e.z;
      auto& px=out[x+w*y];if(px.z>=z)continue;
      auto N=(tri.n[0]*(1-u-v)+tri.n[1]*u+tri.n[2]*v).unit();
      if(N.dot(F)<0)N=N*-1;
      float nd=N.dot(L),shape=1.f-max(N.dot(F),0.f);
      float strength=mode==1?1:l.shade;
      float gain=mode==1?.55f+.45f*sat(nd*.74f+.32f):1-strength*(.107f*(1-ramp((nd-.12f)*7.f))+.086f*(1-sat(nd*.76f+.22f))+.03f*shape);
      auto base=mode==1?V{224,227,230}:l.c;
      if(mode==2)gain=1;
      px={base*gain,z,l.ink,strength};
   }
 }
 vector<RGBA> result(W*H);
 const float radius=max(.7f,min(2.5f,H*.0010f))*AA;
 const int inkd=max(1,int(round(radius*.57f)));
 for(int y=0;y<H;y++)for(int x=0;x<W;x++){
    V rgb={0,0,0};int cnt=0;
    for(int j=y*AA;j<(y+1)*AA;j++)for(int i=x*AA;i<(x+1)*AA;i++){
      int idx=i+j*w;auto &px=out[idx];if(px.z<-1e6)continue;
      float edge=0,occ=0;
      if(mode!=2){
        for(int t=0;t<8;t++){
          int dx[8]={-1,0,1,0,-1,1,1,-1},dy[8]={0,-1,0,1,-1,-1,1,1};
          int X=i+dx[t]*inkd,Y=j+dy[t]*inkd;
          if(X<0||Y<0||X>=w||Y>=h)continue;
          float dz=px.z-out[Y*w+X].z;
          if(dz>1e5)edge=max(edge,t<4?1.f:.76f);
          else if(dz>max(1.2f,3.6f*inkd/k))edge=max(edge,sat((dz-1.0f)*.09f)*(t<4?.81f:.56f));
          int radius2=int(radius*(t<4?3:1.9f));
          X=i+dx[t]*radius2;Y=j+dy[t]*radius2;
          if(X<0||Y<0||X>=w||Y>=h)continue;
          float delta=out[Y*w+X].z-px.z;
          if(delta>0&&delta<110)occ+=sat((delta-radius2/k*.9f)/(1.5f+radius2/k))*.014f;
        }
      }
      V color=px.c*(1-sat(occ*px.occ));
      float opacity=sat(edge*px.ink)*.85f;
      if(mode==1)opacity*=.3f;
      rgb=rgb+color*(1-opacity)+V{41,26,37}*opacity;cnt++;
    }
    if(cnt){
       rgb=rgb*(1.f/cnt);
       auto u8=[](float f){return (uint8_t)max(0.f,min(255.f,roundf(f)));};
       result[x+y*W]={u8(rgb.x),u8(rgb.y),u8(rgb.z),u8(255.f*cnt/(AA*AA))};
    }
 }
 auto of=fopen(argv[2],"wb");fwrite(result.data(),sizeof(RGBA),result.size(),of);fclose(of);
}
