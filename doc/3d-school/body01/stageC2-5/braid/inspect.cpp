// Orthographic geometry diagnostic. Pure triangle rasterization, no editing of images.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>
#include <zlib.h>
using namespace std;
struct P{float x,y,z;};
P norm(P a){float l=sqrtf(a.x*a.x+a.y*a.y+a.z*a.z);return {a.x/l,a.y/l,a.z/l};}
P operator+(P a,P b){return {a.x+b.x,a.y+b.y,a.z+b.z};}
P operator-(P a,P b){return {a.x-b.x,a.y-b.y,a.z-b.z};}
P operator*(P a,float b){return {a.x*b,a.y*b,a.z*b};}
P cross(P a,P b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
float dot(P a,P b){return a.x*b.x+a.y*b.y+a.z*b.z;}
void put32(uint32_t n){for(int i=24;i>=0;i-=8)putchar((n>>i)&255);}
void chunk(const char *name,const unsigned char *buf,uint32_t n){
 put32(n);fwrite(name,1,4,stdout);if(n) fwrite(buf,1,n,stdout);
 uLong c=crc32(0,(const Bytef*)name,4);if(n)c=crc32(c,buf,n);put32(c);
}
int main(){
 uint32_t nv,nt;fread(&nv,4,1,stdin);fread(&nt,4,1,stdin);
 vector<P> p(nv),n(nv);
 vector<array<int,3>> t(nt);
 vector<int> part(nt);
 fread(p.data(),sizeof(P),nv,stdin);fread(t.data(),sizeof(array<int,3>),nt,stdin);fread(part.data(),4,nt,stdin);
 float bottom=1,top=0,radius=0;
 for(auto q:p){bottom=min(bottom,q.z);top=max(top,q.z);radius=max(radius,abs(q.y));}
 for(auto f:t){P m=norm(cross(p[f[1]]-p[f[0]],p[f[2]]-p[f[0]]));for(int i:f)n[i]=n[i]+m;}
 for(P& q:n)q=norm(q);
 const int SS=3,X=1380,w=SS*X,Y=2*int(ceilf((X-88)*(top-bottom)/(2*radius)+38)),h=SS*Y;
 vector<P> color(w*h,P{245,247,250});vector<float> zbuf(w*h,-1);
 auto render=[&](int side,float cy){
  vector<P> v(nv);float sc=(w-88*SS)/(2*radius);
  for(int i=0;i<nv;i++){v[i]={w*.5f+side*sc*p[i].y,cy-sc*(p[i].z-(bottom+top)*.5f),side*p[i].x};}
  for(int j=0;j<nt;j++){
   auto f=t[j];P a=v[f[0]],b=v[f[1]],c=v[f[2]];P u=b-a,vv=c-a;
   float det=u.x*vv.y-u.y*vv.x;if(det>=-1.e-7f)continue;
   int y0=max(0,(int)ceilf(min({a.y,b.y,c.y}))),y1=min(h-1,(int)floorf(max({a.y,b.y,c.y})));
   int x0=max(0,(int)ceilf(min({a.x,b.x,c.x}))),x1=min(w-1,(int)floorf(max({a.x,b.x,c.x})));
   for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
    float db=((x-a.x)*vv.y-(y-a.y)*vv.x)/det,dc=((y-a.y)*u.x-(x-a.x)*u.y)/det,da=1-db-dc;
    if(db<0||dc<0||da<0)continue;float z=a.z*da+b.z*db+c.z*dc;int id=y*w+x;
    if(z<=zbuf[id])continue;zbuf[id]=z;
    P normal=norm(n[f[0]]*da+n[f[1]]*db+n[f[2]]*dc);
    float lit=.64f+.47f*max(0.f,dot(normal,P{side*.67f,-.35f*side,.65f}));
    P base=part[j]?P{183,56,91}:P{192,61,98};color[id]=base*lit;
   }
  }
 };
 render(1,h*.25f);render(-1,h*.75f);
 vector<uint8_t> raw((3*X+1)*Y);
 for(int y=0;y<Y;y++)for(int x=0;x<X;x++){
  P v={};for(int i=0;i<SS;i++)for(int j=0;j<SS;j++)v=v+color[(SS*y+i)*w+SS*x+j];
  v=v*(1.f/(SS*SS));int k=y*(3*X+1)+3*x+1;raw[k++]=roundf(v.x);raw[k++]=roundf(v.y);raw[k]=roundf(v.z);
 }
 fwrite("\x89PNG\r\n\x1a\n",1,8,stdout);
 const uint8_t header[]={0,0,(X>>8)&255,X&255,0,0,uint8_t((Y>>8)&255),uint8_t(Y&255),8,2,0,0,0};
 chunk("IHDR",header,13);
 uLongf m=compressBound(raw.size());vector<uint8_t> data(m);
 compress2(data.data(),&m,raw.data(),raw.size(),8);
 chunk("IDAT",data.data(),m);chunk("IEND",nullptr,0);
}
