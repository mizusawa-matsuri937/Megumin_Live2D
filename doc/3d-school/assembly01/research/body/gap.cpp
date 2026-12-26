// Exhaustive BVH search of closest points between the two sets of triangles.
// Reads a 32-bit triangle count then packed float64 xyz triples, twice, from stdin.
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <iomanip>
#include <vector>
using namespace std;
struct Vec {
 double x,y,z;
 Vec operator+(Vec v) const {return {x+v.x,y+v.y,z+v.z};}
 Vec operator-(Vec v) const {return {x-v.x,y-v.y,z-v.z};}
 Vec operator*(double d) const {return {x*d,y*d,z*d};}
 double dot(Vec v) const {return x*v.x+y*v.y+z*v.z;}
 double norm2() const {return dot(*this);}
 Vec cross(Vec v) const {return {y*v.z-z*v.y,z*v.x-x*v.z,x*v.y-y*v.x};}
 double operator[](int a) const {return a==0?x:a==1?y:z;}
};
struct Box {
 double a[3]={1.e100,1.e100,1.e100}, b[3]={-1.e100,-1.e100,-1.e100};
 void include(Vec v){for(int i=0;i!=3;++i){a[i]=min(a[i],v[i]); b[i]=max(b[i],v[i]);}}
 double d2(const Box& other) const {
  double d=0;
  for(int i=0;i!=3;++i){double v=max(0.,max(a[i]-other.b[i],other.a[i]-b[i]));d+=v*v;}
  return d;
 }
};
struct T {
 Vec v[3], center;
 Box box;
 int id;
};
struct Node {Box bounds;int start, end, left=-1, right=-1;};
struct Tree {
 vector<T> face;
 vector<Node> bvh;
 int build(int start,int end){
  int index=(int)bvh.size();
  bvh.push_back(Node{});
  Node n;
  n.start=start;n.end=end;
  for(int i=start;i<end;++i)for(auto &v:face[i].v)n.bounds.include(v);
  if(end-start>5) {
   int ax=0;
   for(int i=1;i<3;++i)if(n.bounds.b[i]-n.bounds.a[i]>n.bounds.b[ax]-n.bounds.a[ax])ax=i;
   int mid=(start+end)/2;
   nth_element(face.begin()+start,face.begin()+mid,face.begin()+end,[ax](const T&a,const T&b){return a.center[ax]<b.center[ax];});
   n.left=build(start,mid);
   n.right=build(mid,end);
  }
  bvh[index]=n;
  return index;
 }
 void load(){
  uint32_t n;
  if(fread(&n,4,1,stdin)!=1 || n<1 || n>2000000)abort();
  face.resize(n);
  for(uint32_t i=0;i<n;++i) {
   T&t=face[i];t.id=i;
   if(fread(t.v,3*sizeof(Vec),1,stdin)!=1)abort();
   for(auto &v:t.v)t.box.include(v);
   t.center=(t.v[0]+t.v[1]+t.v[2])*(1./3);
  }
  build(0,(int)n);
 }
};
struct Best {
 double d2=1.e40;
 Vec p,q;
 int i=-1,j=-1;
 size_t intersects=0,tested=0;
 void update(Vec x,Vec y,int a,int b){
  double d=(x-y).norm2();
  if(d<d2){d2=d;p=x;q=y;i=a;j=b;}
 }
 void closest(const T&a,const T&b){
  ++tested;
  // Non-coplanar edge/face crossings test, and all vertex/face candidates.
  for(int pass=0;pass!=2;++pass) {
   const T&t=pass?a:b;
   const T&s=pass?b:a;
   Vec e=t.v[1]-t.v[0], f=t.v[2]-t.v[0], n=e.cross(f);
   double nn=n.norm2();
   if(nn==0)continue;
   auto inside=[&](Vec v){
    Vec u=v-t.v[0];
    double c=u.cross(f).dot(n),d=e.cross(u).dot(n);
    return c>=0 && d>=0 && c+d<=nn;
   };
   for(int k=0;k<3;++k) {
    Vec x=s.v[k],y=s.v[(k+1)%3];
    double h=(x-t.v[0]).dot(n),j2=(y-t.v[0]).dot(n);
    if((h<0 && j2>0)||(h>0 && j2<0)){
     Vec cut=x+(y-x)*(h/(h-j2));
     if(inside(cut)){++intersects;update(cut,cut,a.id,b.id);return;}
    }
    if(h*h<=nn*d2 && inside(x)){
     Vec proj=x-n*(h/nn);
     if(pass)update(proj,x,a.id,b.id);else update(x,proj,a.id,b.id);
    }
   }
  }
  // Every pair of bounded edges. Endpoints are included in the clamping.
  for(int k=0;k<3;++k)for(int l=0;l<3;++l){
   Vec x=a.v[k], u=a.v[(k+1)%3]-x;
   Vec y=b.v[l], v=b.v[(l+1)%3]-y;
   Vec w=x-y;
   double A=u.norm2(),B=u.dot(v),C=v.norm2(),D=u.dot(w),E=v.dot(w);
   double denom=A*C-B*B;
   double s=denom>0 ? clamp((B*E-C*D)/denom,0.,1.) : 0.;
   double t=C>0 ? (B*s+E)/C : 0.;
   if(t<=0){t=0; s=A>0 ? clamp(-D/A,0.,1.) : 0.;}
   else if(t>=1){t=1; s=A>0 ? clamp((B-D)/A,0.,1.):0.;}
   update(x+u*s,y+v*t,a.id,b.id);
  }
 }
 void find(const Tree&a,int i,const Tree&b,int j){
   const auto &x=a.bvh[i],&y=b.bvh[j];
   if(x.bounds.d2(y.bounds)>d2)return;
   if(x.left<0 && y.left<0){
    for(int k=x.start;k<x.end;++k)for(int l=y.start;l<y.end;++l)
     if(a.face[k].box.d2(b.face[l].box)<=d2) closest(a.face[k],b.face[l]);
   } else if(x.left>=0 && (y.left<0||x.end-x.start>y.end-y.start)){
    int first=x.left,second=x.right;
    if(a.bvh[first].bounds.d2(y.bounds)>a.bvh[second].bounds.d2(y.bounds))swap(first,second);
    find(a,first,b,j); find(a,second,b,j);
   } else {
    int first=y.left,second=y.right;
    if(b.bvh[first].bounds.d2(x.bounds)>b.bvh[second].bounds.d2(x.bounds))swap(first,second);
    find(a,i,b,first);find(a,i,b,second);
   }
 }
};
int main() {
 static_assert(sizeof(Vec)==24);
 Tree a,b;a.load();b.load();
 Best best; best.find(a,0,b,0);
 cout<<setprecision(16)<<sqrt(best.d2)<<" "<<best.intersects<<" "<<best.tested<<" "<<best.i<<" "<<best.j;
 for(Vec v:{best.p,best.q})cout<<" "<<v.x<<" "<<v.y<<" "<<v.z;
 cout<<"\n";
}
