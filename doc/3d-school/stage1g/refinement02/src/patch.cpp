// 04 R2 -> R3. Object-space colour only. Original surfaces, normals and UVs stay intact.
// Read the R2 streams from the hash-checked decoder used for the R2 static plates.
#include <cstdio>
#include <cmath>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <cassert>
#include <array>
#include <algorithm>
#include <vector>
#include <unordered_map>
#include <numeric>
#include <png.h>
#include <map>
using namespace std;
using U=uint32_t;
using B=unsigned char;
constexpr int W=4096,N=2477769,F=4823456;
struct V {
 float x,y,z;
 V operator*(float s) const {return{x*s,y*s,z*s};}
 V operator+(V q) const {return{x+q.x,y+q.y,z+q.z};}
 V operator-(V q) const {return{x-q.x,y-q.y,z-q.z};}
 float dot(V q) const {return x*q.x+y*q.y+z*q.z;}
 V cross(V q) const {return{y*q.z-z*q.y,z*q.x-x*q.z,x*q.y-y*q.x};}
 float len()const{return sqrtf(dot(*this));}
 V unit()const{return *this*(1/max(1e-15f,len()));}
};
struct Norm {int8_t x,y,z,w;
 V f()const{return V{float(x),float(y),float(z)}.unit();}
};
struct UV {float u,v;};
struct Face {U a,b,c;};
struct RGB {B r,g,b;V f()const{return {float(r),float(g),float(b)};}};
float sq(float x){return x*x;}
float smooth(float a,float b,float x){float t=clamp((x-a)/(b-a),0.f,1.f);return t*t*(3-2*t);}
float win(float x,float x0,float x1,float x2,float x3){return smooth(x0,x1,x)*smooth(x3,x2,x);}
V mix(V a,V b,float t){return a+(b-a)*t;}
float gauss(float x){return expf(-.5f*x*x);}
RGB asRGB(V c){auto u=[](float x){return B(clamp(int(x+.5f),0,255));};return {u(c.x),u(c.y),u(c.z)};}
template<class T> vector<T> readVec(size_t n){vector<T> a(n);assert(fread(a.data(),sizeof(T),n,stdin)==n);return a;}
template<class T> void writeVec(const char* name,const vector<T>&v){FILE *f=fopen(name,"wb");assert(f);assert(fwrite(v.data(),sizeof(T),v.size(),f)==v.size());fclose(f);}
void png(const char* path,const vector<RGB>& a){
 png_image im{};im.version=PNG_IMAGE_VERSION;im.width=W;im.height=W;im.format=PNG_FORMAT_RGB;
 assert(png_image_write_to_file(&im,path,0,a.data(),0,nullptr));
}
vector<V>P;vector<Norm>Ns;vector<UV>T;vector<Face>tris;vector<RGB>C;

void init(){
 auto h=readVec<U>(3);assert(h[0]==7414350&&h[1]==N&&h[2]==F);
 auto b=readVec<B>(h[0]);P=readVec<V>(N);Ns=readVec<Norm>(N);T=readVec<UV>(N);tris=readVec<Face>(F);
 png_image im{};im.version=PNG_IMAGE_VERSION;
 assert(png_image_begin_read_from_memory(&im,b.data(),b.size()));
 assert(im.width==W&&im.height==W);im.format=PNG_FORMAT_RGB;
 C.resize(W*W);assert(png_image_finish_read(&im,nullptr,C.data(),0,nullptr));
 png_image_free(&im);
}
// Isolate the two cheek surfaces from the overlying hair geometrically.
// Connected components are used for selection only, merging equal positions
// across the original UV cuts. No spatial welding of nearby surfaces.
vector<B> cheeks(N);
void selectCheeks(){
 vector<int> parent(N,-1);
 map<array<float,3>,U> lut;
 auto root=[&](int i){while(parent[i]!=i)i=parent[i]=parent[parent[i]];return i;};
 auto join=[&](int i,int j){if(parent[i]<0||parent[j]<0)return;int a=root(i),b=root(j);parent[max(a,b)]=min(a,b);};
 float best[2]={1.f,1.f};int seed[2]={-1,-1};
 for(int i=0;i<N;i++){
  V p=P[i];float z=fabsf(p.z);
  if(p.x<.026f||p.x>.184f||p.y<.417f||p.y>.561f||z<.105f||z>.19f) continue;
  // Reject the turned-under side of a lock, which can touch the skin.
  if(Ns[i].z*(p.z>0?1:-1)<30)continue;
  parent[i]=i;
  auto [it,fresh]=lut.emplace(array<float,3>{p.x,p.y,p.z},i);
  if(!fresh)join(i,it->second);
  int side=p.z>0;
  float d=(V{p.x,p.y,z}-V{.118f,.500f,.158f}).len();
  if(d<best[side])best[side]=d,seed[side]=i;
 }
 for(auto f:tris){join(f.a,f.b);join(f.a,f.c);join(f.b,f.c);}
 assert(best[0]<.003f&&best[1]<.003f);
 int cnt[2]={};
 for(int i=0;i<N;i++)if(parent[i]>=0){
  int side=P[i].z>0;
  if(root(i)!=root(seed[side]))continue;
  cheeks[i]=1;cnt[side]++;
 }
 printf("connected cheek vertices: -Z %d, +Z %d\n",cnt[0],cnt[1]);
}
struct Sample{U k;V p;};
vector<Sample>samples;
vector<B>occ(W*W,0);
void makeMap(){
 // Establish ownership before touching a texel, including unedited islands.
 for(Face f:tris){
  auto a=T[f.a],b=T[f.b],c=T[f.c];float x0=a.u*W-.5f,y0=a.v*W-.5f,x1=b.u*W-.5f,y1=b.v*W-.5f,x2=c.u*W-.5f,y2=c.v*W-.5f;
  float dx=x1-x0,dy=y1-y0,ex=x2-x0,ey=y2-y0,det=dx*ey-dy*ex;
  if(fabsf(det)<1e-10)continue;
  int l=max(0,int(ceilf(min({x0,x1,x2})))),r=min(W-1,int(floorf(max({x0,x1,x2}))));
  int t=max(0,int(ceilf(min({y0,y1,y2})))),q=min(W-1,int(floorf(max({y0,y1,y2}))));
  for(int y=t;y<=q;y++)for(int x=l;x<=r;x++){
   float u=((x-x0)*ey-(y-y0)*ex)/det,v=((y-y0)*dx-(x-x0)*dy)/det;
   if(u<-.000001f||v<-.000001f||u+v>1.000001f)continue;
   U k=y*W+x;if(occ[k])continue;occ[k]=1;
   V p=P[f.a]*(1-u-v)+P[f.b]*u+P[f.c]*v;
   bool nose=p.x>.269f&&p.y>.485f&&p.y<.535f&&fabsf(p.z)<.03f;
   if(!nose&&!(cheeks[f.a]&&cheeks[f.b]&&cheeks[f.c]))continue;
   samples.push_back({k,p*1000.f});
  }
 }
 printf("in-range texels %zu\n",samples.size());
}

// Blur only the sampled side-skin shell, in head-local X and Y, across UV cuts.
// The projected patch is single-valued thanks to the clipping and normal test.
struct Cell {
 V rgb{};float weight=0;
 Cell operator+(Cell q)const{return {rgb+q.rgb,weight+q.weight};}
 Cell operator*(float s)const{return{rgb*s,weight*s};}
};
struct Surface{
 static constexpr int A=210,H=180;
 vector<Cell> grid=vector<Cell>(A*H);
 void add(V p,V c){
  const int u=lround(p.x),v=lround(p.y)-400;
  assert(u>=0&&u<A&&v>=0&&v<H);
  float w=smooth(150,218,c.x)*smooth(96,173,c.y)*smooth(3,16,c.x-c.y);
  w*=1-.8f*smooth(228,244,c.y);
  grid[u+v*A]=grid[u+v*A]+Cell{c*w,w};
 }
 void blur(float xdev,float ydev){
  vector<Cell> tmp(grid.size());
  auto convolve=[&](int n,int stride,int m,int step,float sd){
   int r=ceilf(3.5f*sd);vector<float> kernel(2*r+1);
   for(int j=-r;j<=r;j++)kernel[j+r]=gauss(j/sd);
   for(int k=0;k<m;k++)for(int u=0;u<n;u++){
    Cell out{};
    for(int j=max(-r,-u);j<=min(r,n-u-1);j++)out=out+grid[k*step+(u+j)*stride]*kernel[r+j];
    tmp[k*step+u*stride]=out;
   }
   grid.swap(tmp);
  };
  convolve(A,1,H,A,xdev);convolve(H,A,A,1,ydev);
 }
 V get(V p,V c)const{
  int u=int(p.x),v=int(p.y)-400;float t=p.x-u,r=p.y-(v+400);
  int k=u+v*A;auto q=(grid[k]*(1-t)+grid[k+1]*t)*(1-r)+(grid[k+A]*(1-t)+grid[k+1+A]*t)*r;
  return q.weight>=1?q.rgb*(1/q.weight):c;
 }
} sideGrid[2], detail[2];

V cheek(V p,V c){
 const float x=p.x,y=p.y,z=fabsf(p.z);
 bool lightSide=p.z<0;
 float a=win(x,34,65,lightSide?152:126,lightSide?177:156);
 float b=win(y,435,474,531,556);
 float depth=win(z,113,132,173,181);
 if(a*b*depth==0)return c;
 // Avoid tinting the temple/ear edge and the existing small cheek highlight.
 float edge=smooth(119,145,c.x);
 float upper=win(x,72,86,111,119)*smooth(556,538,y);
 edge=max(edge,upper);
 float fade=smooth(19,6,hypotf(x-173,y-527))*smooth(218,237,c.y);
 float w=a*b*depth*edge*(1-fade);
 float clean=win(y,421,427,534,548)*win(z,105,109,170,179)*win(x,33,48,137,166);
 if(w<=0&&clean<=0)return c;
 if(clean>0){
   V near=detail[p.z>0].get(p,c);
   float speck=smooth(4.f,12.f,near.y-c.y)*smooth(220.f,190.f,c.y)*smooth(98,149,c.x);
   c=mix(c,near,clean*speck);
 }
 V low=sideGrid[p.z>0].get(p,c);
 return mix(c,low,w);
}
V nose(V p,V c){
 // Replace the stray vertical brush stroke on the tip with a low-contrast
 // warm half-tone underneath the tip. Preserve the bridge highlight.
 float x=p.x,y=p.y,z=p.z;
 float mask=smooth(13.5f,7.1f,hypotf(z-2.35f,(y-507.85f)*1.05f))*smooth(278,284,x);
 if(mask<=0)return c;
 V local=mix({252,225,213},{252,233,221},smooth(500,516,y));
 local=local+V{1.4f,2.f,2.f}*smooth(1.f,11.f,z);
 // Diffuse, slightly curved shade from the tip into the lower plane.
 float soft=gauss((z-.8f)/5.7f)*gauss((y-504.f+.038f*z*z)/3.25f);
 float core=gauss((z-.6f)/3.25f)*gauss((y-505.2f+.026f*z*z)/1.72f);
 V clean=local-V{4.5f,8.f,7.5f}*core-V{5.5f,11.5f,10.f}*soft;
 return mix(c,clean,mask);
}
void repair(){
 for(auto [k,p]:samples)if(p.x<190)sideGrid[p.z>0].add(p,C[k].f());
 for(int i:{0,1}){detail[i]=sideGrid[i];detail[i].blur(2.05f,2.05f);sideGrid[i].blur(18.f,13.5f);}
 vector<RGB> result=C;
 vector<U> changed;
 int counts[3]{};
 for(auto [k,p]:samples){
  V old=C[k].f();
  const bool tip=p.x>269;
  V fresh=tip?nose(p,old):cheek(p,old);
  RGB v=asRGB(fresh);if(!memcmp(&v,&C[k],3))continue;
  result[k]=v;changed.push_back(k);
  counts[tip?0:(p.z>0?1:2)]++;
 }
 // Dilate a few texels into *unused* UV gutters only to avoid pulling old
 // seam colours across bilinear and mipmapped boundaries.
 int nPad=0;
 for(int it=0;it<6;it++){
   vector<uint32_t> next;
   for(U k:changed){
    int x=k%W,y=k/W;
    if(!x||x>=W-1||!y||y>=W-1)continue;
    for(int step:{1,-1,W,-W}){
     U dest=k+step;if(occ[dest])continue;
     occ[dest]=2;result[dest]=result[k];next.push_back(dest);
    }
   }
   nPad+=next.size();changed.swap(next);
 }
 printf("texture samples modified nose %d, front-view left cheek %d, right cheek %d, unused gutter %d\n",counts[0],counts[1],counts[2],nPad);
 png("color.png",result);
}
int main(){init();selectCheeks();makeMap();repair();}
