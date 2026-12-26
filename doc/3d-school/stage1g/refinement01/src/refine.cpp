// 04 / R1. Object-space retouch on the UV-mapped head. +X is forward.
// Input: five uncompressed GLB bufferViews, in their original order.
// Output: a lossless base-colour texture and the local position/normal streams.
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
#include <turbojpeg.h>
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
 auto b=readVec<B>(1779940);P=readVec<V>(N);Ns=readVec<Norm>(N);T=readVec<UV>(N);tris=readVec<Face>(F);
 auto d=tj3Init(TJINIT_DECOMPRESS);assert(!tj3DecompressHeader(d,b.data(),b.size()));
 assert(tj3Get(d,TJPARAM_JPEGWIDTH)==W&&tj3Get(d,TJPARAM_JPEGHEIGHT)==W);
 C.resize(W*W);assert(!tj3Decompress8(d,b.data(),b.size(),(B*)C.data(),0,TJPF_RGB));tj3Destroy(d);
}
V texAt(U i){return C[clamp(int(T[i].v*W),0,W-1)*W+clamp(int(T[i].u*W),0,W-1)].f();}
float jawLower(float z){return .357f+.210f*z+2.55f*z*z;}
float faceArea(V p){
 float z=fabsf(p.z);
 return win(p.y,jawLower(z),jawLower(z)+.010f,.476f,.512f)*smooth(.050f,.096f,p.x)*smooth(.16f,.145f,z);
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
   if(p.y<.35f||p.y>.65f||p.x<.04f||fabsf(p.z)>.181f)continue;
   samples.push_back({k,p});
  }
 }
 printf("in-range texels %zu\n",samples.size());
}
struct Acc{V v{};float w=0;Acc operator+(Acc b)const{return{v+b.v,w+b.w};}
 Acc operator-(Acc b)const{return{v-b.v,w-b.w};}Acc operator*(float a)const{return{v*a,w*a};}};
struct Field {
 static constexpr int A=118,Bb=91,D=166;
 static constexpr float step=.0025f;
 vector<Acc> field=vector<Acc>(A*Bb*D);
 V xyz(V p){return (p-V{.015f,.315f,-.2075f})*(1/step);}
 int index(int x,int y,int z){return x+A*(y+Bb*z);}
 void add(V p,V c,float w){
  auto x=xyz(p);int k=index(round(x.x),round(x.y),round(x.z));
  assert(k>=0&&k<field.size());field[k]=field[k]+Acc{c*w,w};
 }
 void blur(){
  vector<Acc> tmp(field.size());
  auto line=[&](int start,int n,int delta,int radius){
   Acc sum{};
   for(int j=-radius;j<n;j++){
    if(j+radius<n)sum=sum+field[start+(j+radius)*delta];
    if(j-radius>0)sum=sum-field[start+(j-radius-1)*delta];
    if(j>=0)tmp[start+j*delta]=sum*(1.f/(2*radius+1));
   }
  };
  for(int a:{4,5,4}){
   for(int z=0;z<D;z++)for(int y=0;y<Bb;y++)line(index(0,y,z),A,1,a);field.swap(tmp);
   for(int z=0;z<D;z++)for(int x=0;x<A;x++)line(index(x,0,z),Bb,A,a);field.swap(tmp);
   for(int y=0;y<Bb;y++)for(int x=0;x<A;x++)line(index(x,y,0),D,A*Bb,a);field.swap(tmp);
  }
 }
 V get(V p,V fallback){
  auto q=xyz(p);int x=q.x,y=q.y,z=q.z;
  if(x<0||y<0||z<0||x+1>=A||y+1>=Bb||z+1>=D)return fallback;
  Acc a{};
  for(int i=0;i<8;i++){
    int r=i&1,s=(i>>1)&1,t=(i>>2)&1;
    a=a+field[index(x+r,y+s,z+t)]*((1-fabsf(x+r-q.x))*(1-fabsf(y+s-q.y))*(1-fabsf(z+t-q.z)));
  }
  return a.w>.00005f?a.v*(1/a.w):fallback;
 }
} skin;
void prepareSkin(){
 // Weighted neighbourhood in 3D, continuous over UV cuts.
 for(auto [k,p]:samples){
   if(p.y>.526f||p.y<jawLower(fabsf(p.z))||p.x<.045f)continue;
   V c=C[k].f();
   if(fabsf(p.z)<.072f&&p.x>.209f&&p.y>.438f&&p.y<.468f)continue;
   float w=smooth(188,225,c.x)*smooth(122,162,c.y)*smooth(1,12,c.x-c.y);
   if(w>0)skin.add(p,c,w);
 }
 skin.blur();
}
float lipY(float z){
 float t=z/.043f;return .44736f+.00254f*t*t+.0043f*t*t*t*t;
}
V jaw(V p,V c){
 float z=fabsf(p.z),y=p.y;
 float w=faceArea(p);
 if(w==0)return c;
 const bool center=(z<.066f&&p.x>.178f);
 if(!center&&c.x<145)return c;
 V field=skin.get(p,c);
 float sub=smooth(.432f,.40f,y)*smooth(.065f,.036f,z);
 float side=smooth(.085f,.12f,z)*smooth(.206f,.155f,p.x);
 float lower=smooth(.452f,.399f,y);
 float mouth=win(y,.431f,.441f,.462f,.475f)*smooth(.071f,.060f,z)*smooth(.204f,.220f,p.x);
 float correct=max({sub,side,lower,0.35f,mouth});
 
 if(!center)w*=smooth(145,193,c.x);
 // Replace only stained skin, leaving nose, blush, locks and the silhouette alone.
 V base=mix(c,field,w*correct);
 if(sub>0)base=mix(base,V{253,229,216},.10f*sub);
 if(mouth<=0)return base;
 float t=z/.0445f, d=y-lipY(z);
 float coverage=gauss(d/(.00060f+.00021f*smooth(.5f,.88f,t)))*smooth(1.015f,.90f,t);
 V lip=mix(V{139,75,63},V{112,60,55},smooth(.1f,.93f,t));
 return mix(base,lip,.93f*coverage*mouth);
}

// Fit the outer limbus on the actual curved eye, using the depth crease measured
// at each elevation. Fade at lids instead of covering lashes or cheek colours.
struct Rim {float y,z,x;};
V eye(V p,V c){
 float z=fabsf(p.z)*1000,y=p.y*1000,x=p.x*1000;
 if(z<100||z>151||y<543||y>610||x<150||x>209)return c;
 static const Rim r[]={{543,105,196},{546,111,194},{550,115.7,191.1},{555,120,189.3},{560,122.9,187.5},{565,125.2,186.1},{570,126.6,185.5},{575,127.7,184.9},{580,128.45,184.4},{585,128.65,184.0},{590,128.6,184},{595,128.15,183.5},{600,127.4,183},{605,126.35,183.2},{610,125,184}};
 int j=0;while(y>r[j+1].y)j++;
 const auto a=r[j],b=r[j+1];float k=(y-a.y)/(b.y-a.y);
 float rz=a.z+k*(b.z-a.z)+(p.z>0?-.55f:.55f),rx=a.x+k*(b.x-a.x)+(p.z>0?.38f:-.38f);
 float d=.59f*(z-rz)-.48f*(x-rx);
 float off=x-rx+(z-rz)*.87f;
 float cov=win(d,-9.f,-4.1f,8,16)*win(off,-6,-2.6f,2.5f,5.0f);
 float vert=win(y,543.5f,548.8f,604.2f,609.f);
 if(cov*vert<=0)return c;
 float top=smooth(581,606,y),bottom=smooth(586,553,y);
 V white=mix({251,249,249},{203,193,187},top);
 // Neutral soft edge in the sclera, with a fine red-brown iris rim.
 white=white-V{7,7,6}*gauss(d/3.f);
 V rim=mix({76,31,40},{121,47,52},bottom);
 V inside=mix({118,45,62},{219,87,90},bottom);
 V pigment=mix(rim,inside,smooth(-2,-6,d));
 V value=mix(pigment,white,smooth(-.60f,.82f,d));
 float glint=smooth(185,240,min(c.x,min(c.y,c.z)))*smooth(4,.0f,d);
 if(y>590&&p.z<0)glint=max(glint,smooth(130,202,min(c.x,min(c.y,c.z)))*smooth(1.5f,-1.f,d));
 if(y>554&&y<562&&p.z>0)glint=max(glint,smooth(154,230,c.y)*smooth(1,-2,d));
 if(y<555&&d>2&&c.x-c.y>28)cov=0;
 return mix(c,value,cov*vert*(1-glint));
}

// The upper lid is a raised strip. Limit colour to the strip by matching its
// near and far surfaces separately from the globe and forehead.
V lashTips(V p,V c){
 float z=1000*fabsf(p.z),y=p.y*1000,x=p.x*1000;
 if(z>126&&z<149&&y>620&&y<632){
  // Only the raised outer wing, not the brow skin behind its tip.
  float foot=192.4f-(z-140)*1.06f+(p.z<0?.62f:-.62f);
  float w=win(x-foot,1.5f,3.8f,11,14)*win(y,620.f,624.f,628.5f,630.25f)*win(z,126.f,131.f,146.f,149.f);
  c=mix(c,{89,53,49},w);
  float base=win(x-foot,-4.f,-1.5f,1.25f,2.6f)*win(y,625.5f,628.8f,631.f,632.f)*win(z,127,135,146,149);
  c=mix(c,{251,241,232},base*.88f);
 }
 // Continue the existing outer tail over its raised bevel only.
 if(p.z<0&&z>149&&z<177&&y>562&&y<618){
  float root=151.2f+1.32f*(166-z)+.23f*(y-600);
  float border=595.9f+1.68f*(z-165)-.30f*max(0.f,z-166);
  float tip=615.15f-.557f*(z-166);
  float w=win(y,border-1.5f,border+1.1f,tip-.4f,tip+1.45f)*win(z,158,165.4f,175.5f,177)*smooth(586,598,y);
  float bump=win(x-root,-3.75f,-1.3f,5.8f,8.5f);
  c=mix(c,{121,53,47},w*bump*smooth(105,120,c.x));
 }
 if(z>51&&z<75&&x<248&&y>582&&y<619){
  float high=599+(z-53)*.79f;
  float low=585.5f+(z-53)*.642f;
  float stripe=win(x,235.75f,237.f,241.5f,244)*win(y,high-5,high-2,high+4,high+7);
  float corner=win(x,232.5f,234.7f,237.1f,239.5f)*win(y,low-1,low+.1f,low+3.3f+(z-53)*.932f,low+4.2f+(z-53)*.934f);
  c=mix(c,{103,65,60},max(stripe,corner)*win(z,50.5f,52.f,66,70)*.95f);
 }
 return c;
}
V lash(V p,V c){
 float z=1000*fabsf(p.z),y=p.y*1000,x=p.x*1000;
 struct Edge{float z,lo,hi,depth;};
 const Edge v[]={
 {52,586,589,236},{57,589,599,235},{62,592,606,234},{67,594,611,232.9},
 {72,596,615,230},{79,599,618,226.3},{85,601,621.5,224.1},{95,604.4,624,219},
 {104,606.2,626.2,214},{114,607.9,627.4,208},{125,608,628,200},
 {135,607.5,628,191},{141,606,628,182},{146,605,627.6,176},
 {151,603,622.2,170},{158,600,619.5,161},{165,598,616,150},{176,607,610,135}};
 if(z<52||z>176||y<583||y>631)return c;
 int i=0;while(z>v[i+1].z)i++;
 const auto a=v[i],b=v[i+1];float t=(z-a.z)/(b.z-a.z);
 float lo=a.lo+(b.lo-a.lo)*t,hi=a.hi+(b.hi-a.hi)*t;
 float depth=a.depth+(b.depth-a.depth)*t+(p.z<0?.53f:-.53f);
 float e=x-depth;
 float w=win(z,53,57,133,142)*win(e,-4.f,-1.75f,17,21);
 if(w<=0)return c;
 float base=win(y,lo-1.45f,lo+.3f,hi-1.1f,hi+.45f);
 float body=win(y,lo-.7f,lo+1.f,hi-3.1f,hi-1.7f);

 float side=smooth(113,170,z);
 V edge=mix({63,31,30},{99,42,40},side);
 V top=mix({90,58,54},{115,55,50},side);
 V tint=mix(mix(edge,top,smooth(lo,hi-2,y)),{105,68,61},smooth(95,57,z)*.8f);
 float coverage=max(base*smooth(75,112,c.x),body*.39f);
 if(z<69&&y>lo+5)coverage*=smooth(-1.35f,1.f,e);
 if(z>128&&y>hi-4)coverage*=smooth(4,8,e);
 return mix(c,tint,w*coverage);
}
V catchLight(V p,V c){
 if(p.z<=0)return c;
 float z=p.z*1000,y=p.y*1000,x=p.x*1000;
 if(z>71&&z<94&&y>587&&y<609){
   float d=hypotf((z-82.4f)*1.06f,y-598.7f);
   float eye=win(x+.436f*(z-82.4f),208,210.4f,215.3f,217.5f);
   float edge=win(z,70.5f,72.5f,77.4f,80.8f)*win(y,591.5f,594.7f,600.f,603.f);
   c=mix(c,{107,44,50},eye*edge*.92f);
   c=mix(c,{250,249,249},eye*smooth(7.75f,5.55f,d));
 }
 if(z>110&&z<129&&y>554&&y<565){
   float s=(z-119.4f),v=(y-559.8f)+s*.36f;
   float k=win(x+.876f*s,184,187,191.8f,194);
   c=mix(c,{255,250,250},k*smooth(1.28f,.7f,hypotf(s/4.05f,v/1.29f)));
 }
 return c;
}
void texture(){
 prepareSkin();
 auto result=C;
 vector<uint32_t> changed;
 int counts[4]{};
 for(auto [k,p]:samples){
  V c=C[k].f();V out=lashTips(p,lash(p,catchLight(p,eye(p,jaw(p,c)))));
  RGB v=asRGB(out);result[k]=v;
  if(memcmp(&v,&C[k],3)){
   changed.push_back(k);
   counts[p.y>.54f?(p.z>0?0:1):fabsf(p.z)<.07f&&p.y>.433f?2:3]++;
  }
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
 printf("modified L-eye %d R-eye %d lips %d jaw %d gutter %d\n",counts[0],counts[1],counts[2],counts[3],nPad);
 png("color.png",result);
}

// Weld only for neighbourhood calculations. Each original vertex keeps its index.
void geometry(){
 struct Point{V xyz{},axis{},delta{};float w=0;vector<int> links;};
 vector<Point> q;
 vector<int> id(N,-1);
 unordered_map<uint64_t,int> lut;
 for(int i=0;i<N;i++){
  V p=P[i];float z=fabsf(p.z);
  if(p.y<.34f||p.y>.533f||z>.184f||p.x<.03f)continue;
  auto key=[](float d){return uint64_t(llround((d+1.)*(1<<19)));};
  auto k=(key(p.x)<<40)|(key(p.y)<<20)|key(p.z);
  auto [it,fresh]=lut.emplace(k,q.size());
  if(fresh)q.push_back(Point{p});
  auto &a=q[id[i]=it->second];assert((p-a.xyz).len()==0);
  a.axis=a.axis+Ns[i].f();
  float skin=(p.x>.173f&&z<.075f)?1.f:smooth(133,184,texAt(i).x);
  a.w=max(a.w,faceArea(p)*skin);
 }
 int n=q.size();
 vector<Face> local;
 for(auto f:tris){
  int a=id[f.a],b=id[f.b],c=id[f.c];
  if(min({a,b,c})<0)continue;
  local.push_back({U(a),U(b),U(c)});
  for(auto pair:{make_pair(a,b),make_pair(b,c),make_pair(c,a)}){
   if(pair.first==pair.second)continue;
   q[pair.first].links.push_back(pair.second);q[pair.second].links.push_back(pair.first);
  }
 }
 vector<V> x(n),h(n),x2(n);
 for(int i=0;i<n;i++){
  auto &l=q[i].links;sort(l.begin(),l.end());l.erase(unique(l.begin(),l.end()),l.end());
  x[i]=q[i].xyz;h[i]=q[i].axis=q[i].axis.unit();
 }
 auto diffuse=[&](vector<V>& v,int steps){
  for(int s=0;s<steps;s++){
   for(int i=0;i<n;i++){
    auto &l=q[i].links;
    if(l.empty()){x2[i]=v[i];continue;}
    V m{};for(int j:l)m=m+v[j];
    x2[i]=mix(v[i],m*(1.f/l.size()),.56f);
   }
   v.swap(x2);
  }
 };
 diffuse(x,53);diffuse(h,19);
 vector<V> displacement(n);
 for(int i=0;i<n;i++){
  auto&a=q[i];V p=a.xyz,axis=h[i].unit();float z=fabsf(p.z);
  if(!a.w)continue;
  const float lip=win(p.y,.427f,.443f,.458f,.479f)*smooth(.072f,.047f,z);
  // Suppress surface chatter without contracting the overall profile.
  float dist=clamp((x[i]-p).dot(axis),-.00065f,.00065f);
  displacement[i]=axis*(dist*(.97f-.68f*lip));
 }
 // Average the displacement itself once to remove valence noise.
 diffuse(displacement,1);
 for(int i=0;i<n;i++){
  auto &a=q[i];V p=a.xyz;float z=fabsf(p.z);
  if(!a.w)continue;
  float fade=win(p.y,.409f,.444f,.459f,.492f)*smooth(.085f,.058f,z)*smooth(.177f,.211f,p.x);
  float corner=gauss((z-.043f)/.016f);
  V shape=V{.0026f*corner-.0013f*gauss(z/.021f),.00078f*corner,0}*fade;
  a.delta=(displacement[i]+shape)*a.w;
 }
 auto at=[&](int i){return q[i].xyz+q[i].delta;};
 int limited=0;
 for(int pass=0;pass<36;pass++){
  vector<B> limit(n);int fails=0;
  for(auto f:local){
   auto a=f.a,b=f.b,c=f.c;
   V before=(q[b].xyz-q[a].xyz).cross(q[c].xyz-q[a].xyz);
   V after=(at(b)-at(a)).cross(at(c)-at(a));
   if(before.dot(before)==0?after.dot(after)>0:before.dot(after)<.45f*before.dot(before)){
    limit[a]=limit[b]=limit[c]=1;fails++;
   }
  }
  if(!fails)break;
  limited+=fails;
  for(int i=0;i<n;i++)if(limit[i])q[i].delta=q[i].delta*(pass<18?.5f:0.f);
  assert(pass<35);
 }
 vector<V> pos=P;auto norms=Ns;
 for(int i=0;i<N;i++)if(id[i]>=0)pos[i]=at(id[i]);
 vector<V> calculated(n);
 int zeroA=0,zeroB=0,inverted=0;
 for(auto f:tris){
  auto a=f.a,b=f.b,c=f.c;
  V before=(P[b]-P[a]).cross(P[c]-P[a]);
  V after=(pos[b]-pos[a]).cross(pos[c]-pos[a]);
  if(!before.dot(before))zeroA++;
  else if(before.dot(after)<=0)inverted++;
  if(!after.dot(after))zeroB++;
  for(int j:{id[a],id[b],id[c]})if(j>=0)calculated[j]=calculated[j]+after;
 }
 assert(!inverted&&zeroA==zeroB);
 for(int i=0;i<n;i++){
  if(calculated[i].dot(q[i].axis)<=0)calculated[i]=q[i].axis;
  else calculated[i]=calculated[i].unit();
 }
 auto detail=calculated;
 diffuse(detail,3);diffuse(calculated,27);
 auto sn=[](float x){return int8_t(roundf(clamp(x,-1.f,1.f)*127));};
 int np=0,nn=0,count=0;double sqerr=0;float maxerr=0,jawmax=0;
 for(int i=0;i<N;i++)if(id[i]>=0){
  int j=id[i];auto &a=q[j];if(a.w<=0)continue;
  V p=P[i];float z=fabsf(p.z);
  float lip=win(p.y,.428f,.443f,.458f,.474f)*smooth(.072f,.048f,z);
  V newn=mix(calculated[j],detail[j],lip).unit();
  V nrm=mix(Ns[i].f(),newn,a.w).unit();
  norms[i]={sn(nrm.x),sn(nrm.y),sn(nrm.z),Ns[i].w};
  nn+=memcmp(&norms[i],&Ns[i],sizeof(Norm))!=0;
  float d=(pos[i]-p).len();np+=d>0;maxerr=max(maxerr,d);sqerr+=d*d;
  if(z>.085f||p.y<.409f)jawmax=max(jawmax,d);
  count++;
 }
 // Normal variation in the same low-curvature jaw band on both copies.
 auto bend=[&](const vector<V>& pts,const vector<Norm>& nm){
  double b=0,dev=0;int nEdges=0,nPts=0;
  vector<int> first(n,-1);for(int i=0;i<N;i++)if(id[i]>=0)first[id[i]]=i;
  for(int i=0;i<n;i++){
   auto &a=q[i];float z=fabsf(a.xyz.z);
   if(a.w<.9f||a.links.empty()||a.xyz.y>.473f||z<.078f||z>.14f)continue;
   int k=first[i];V normal=nm[k].f();V avg{};
   for(int j:a.links){int h=first[j];b+=sq((normal-nm[h].f()).len());nEdges++;avg=avg+pts[h];}
   dev+=sq((pts[k]-avg*(1.f/a.links.size())).dot(normal));nPts++;
  }
  printf("lateral jaw band n=%d local plane rms %.9g, neighbour-normal rms %.8g rad (small-angle)\n",nPts,sqrt(dev/nPts),sqrt(b/nEdges));
 };
 printf("changed positions %d normals %d / %d, max %.9g, outer jaw max %.9g, rms/active %.9g\n",np,nn,N,maxerr,jawmax,sqrt(sqerr/count));
 printf("degenerate input %d output %d; reversed or collapsed %d; damping events %d\n",zeroA,zeroB,inverted,limited);
 bend(P,Ns);bend(pos,norms);
 writeVec("positions.bin",pos);writeVec("normals.bin",norms);
}

int main(){init();makeMap();texture();geometry();return 0;}
