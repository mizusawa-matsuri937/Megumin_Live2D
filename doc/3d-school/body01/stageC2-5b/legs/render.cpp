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
P norm(P a){float l=sqrtf(a.x*a.x+a.y*a.y+a.z*a.z);return l>1.e-15f?P{a.x/l,a.y/l,a.z/l}:P{};}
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
 int dims[5]; if(fread(dims,4,5,stdin)!=5)return 1;
 int nv=dims[0],nt=dims[1],X=dims[2],Y=dims[3],N=dims[4],SS=2,w=SS*X,h=SS*Y;
 vector<P> p(nv),n(nv);
 vector<array<int,3>> t(nt);
 vector<array<unsigned char,3>> base(nt);
 fread(p.data(),sizeof(P),nv,stdin);fread(t.data(),sizeof(array<int,3>),nt,stdin);fread(base.data(),3,nt,stdin);
 for(auto f:t){P m=norm(cross(p[f[1]]-p[f[0]],p[f[2]]-p[f[0]]));for(int i:f)n[i]=n[i]+m;}
 for(P& q:n)q=norm(q);
 vector<P> color(w*h,P{239,241,246});vector<float> zbuf(w*h,-100.f);
 for(int view=0;view<N;view++){
  float a[10];fread(a,4,10,stdin);
  float cx=a[0]*SS,cy=a[1]*SS;P ctr={a[2],a[3],a[4]};float sc=a[5]*SS,az=a[6],el=a[7],diff=a[8],width=a[9]*SS;
  P eye={cosf(az)*cosf(el),sinf(az)*cosf(el),sinf(el)},right={-sinf(az),cosf(az),0},up=cross(eye,right);
  P light=norm(eye*.72f+up*.56f-right*.41f);
  vector<P> v(nv);
  for(int i=0;i<nv;i++){P q=p[i]-ctr;v[i]={cx+sc*dot(q,right),cy-sc*dot(q,up),dot(q,eye)};}
  for(int j=0;j<nt;j++){
   auto f=t[j];P a=v[f[0]],b=v[f[1]],c=v[f[2]];P u=b-a,vv=c-a;
   float det=u.x*vv.y-u.y*vv.x;if(det>=-1.e-7f)continue;
   int y0=max(0,(int)ceilf(min({a.y,b.y,c.y}))),y1=min(h-1,(int)floorf(max({a.y,b.y,c.y})));
   int x0=max(max(0,(int)(cx-width*.5f)),(int)ceilf(min({a.x,b.x,c.x}))),x1=min(min(w-1,(int)(cx+width*.5f)),(int)floorf(max({a.x,b.x,c.x})));
   if(x0>x1||y0>y1)continue;
   for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
    float db=((x-a.x)*vv.y-(y-a.y)*vv.x)/det,dc=((y-a.y)*u.x-(x-a.x)*u.y)/det,da=1-db-dc;
    if(db<0||dc<0||da<0)continue;float z=a.z*da+b.z*db+c.z*dc;int id=y*w+x;
    if(z<=zbuf[id])continue;zbuf[id]=z;
    P normal=norm(n[f[0]]*da+n[f[1]]*db+n[f[2]]*dc);
    float lit=1.f-diff*(.43f-.47f*max(0.f,dot(normal,light)));
    color[id]=P{float(base[j][0]),float(base[j][1]),float(base[j][2])}*lit;
   }
  }
 }
 vector<uint8_t> raw((3*X+1)*Y);
 for(int y=0;y<Y;y++)for(int x=0;x<X;x++){
  P v={};for(int i=0;i<SS;i++)for(int j=0;j<SS;j++)v=v+color[(SS*y+i)*w+SS*x+j];
  v=v*(1.f/(SS*SS));int k=y*(3*X+1)+3*x+1;raw[k++]=min(255.f,roundf(v.x));raw[k++]=min(255.f,roundf(v.y));raw[k]=min(255.f,roundf(v.z));
 }
 fwrite("\x89PNG\r\n\x1a\n",1,8,stdout);
 const uint8_t header[]={0,0,uint8_t((X>>8)&255),uint8_t(X&255),0,0,uint8_t((Y>>8)&255),uint8_t(Y&255),8,2,0,0,0};
 chunk("IHDR",header,13);
 uLongf m=compressBound(raw.size());vector<uint8_t> data(m);
 compress2(data.data(),&m,raw.data(),raw.size(),8);
 chunk("IDAT",data.data(),m);chunk("IEND",nullptr,0);
}

