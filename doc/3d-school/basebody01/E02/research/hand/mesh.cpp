// Face-corner connectivity on the cut E01 hand. UV coordinates in original 4K texels.
#include <algorithm>
#include <vector>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdint>
using std::vector;
using std::array;
using std::min;
using std::max;
using std::abs;
using T=array<int,3>;
using D=array<double,2>;
using F=array<float,2>;
using V=array<float,3>;
struct UF{
    vector<int> p;
    UF(int n):p(n,-1){}
    int root(int i){int r=i;while(p[r]>=0)r=p[r];while(p[i]>=0){int j=p[i];p[i]=r;i=j;}return r;}
    void unite(int i,int j){i=root(i);j=root(j);if(i==j)return;if(p[i]>p[j])std::swap(i,j);p[i]+=p[j];p[j]=i;}
};
struct Edge{int a,b,i;bool operator<(const Edge&e)const{return a<e.a||(a==e.a&&b<e.b);}};
int nxt(int i){return i%3==2?i-2:i+1;}
int prev(int i){return i%3==0?i+2:i-1;}
extern "C" int build(int n,const int*f,const F*uv,int*indices,int*color,int*boundary,int*counts){
    vector<Edge> edges;edges.reserve(3*n);
    for(int i=0;i<3*n;i++){int a=f[i],b=f[nxt(i)];assert(a!=b);edges.push_back({min(a,b),max(a,b),i});}
    std::sort(edges.begin(),edges.end());
    UF corners(3*n),faces(n);
    vector<int> seams;
    int joined=0,opened=0;
    for(int i=0;i<3*n;i++){
        int q=edges[i].i;
        if(i+1<3*n&&edges[i].a==edges[i+1].a&&edges[i].b==edges[i+1].b){
            int r=edges[++i].i;
            assert(f[q]==f[nxt(r)]&&f[r]==f[nxt(q)]);
            if(uv[q]==uv[nxt(r)]&&uv[r]==uv[nxt(q)]){
                corners.unite(q,nxt(r));corners.unite(r,nxt(q));faces.unite(q/3,r/3);joined++;
            }else{seams.push_back(q);seams.push_back(r);}
        }else{seams.push_back(q);opened++;}
    }
    int nv=0,nf=0;
    vector<int> label(3*n,-1);
    for(int i=0;i<3*n;i++){
        int r=corners.root(i);
        if(label[r]<0)label[r]=nv++;
        indices[i]=label[r];
    }
    std::fill(label.begin(),label.begin()+n,-1);
    for(int i=0;i<n;i++){
        int r=faces.root(i);
        if(label[r]<0)label[r]=nf++;
        color[i]=label[r];
    }
    vector<int> outer(nv,-1);
    int k=0;
    for(int q:seams){int a=indices[q],b=indices[nxt(q)];assert(outer[a]==-1);outer[a]=b;boundary[k++]=q;}
    counts[0]=nv;counts[1]=nf;counts[2]=k;counts[3]=joined;counts[4]=opened;
    return nv;
}
D operator+(D a,D b){return{a[0]+b[0],a[1]+b[1]};}
D operator-(D a,D b){return{a[0]-b[0],a[1]-b[1]};}
D operator*(D a,double k){return{a[0]*k,a[1]*k};}
double cross(D a,D b){return a[0]*b[1]-a[1]*b[0];}
double dot(D a,D b){return a[0]*b[0]+a[1]*b[1];}
double sq(D a){return dot(a,a);}
double len(V a,V b){double s=0;for(int k=0;k<3;k++){double d=(double)a[k]-b[k];s+=d*d;}return std::sqrt(s);}
struct Weight{int id;float k;};
extern "C" int relax(int n,int nf,int ne,const V*v,const T*t,const array<int,2>*edge,D*q,int steps,double screen,double boundary){
    vector<int> count(n+1),start(n+1);
    vector<double> total(n);
    vector<array<int,2>> border(n,{-1,-1});
    for(int j=0;j<ne;j++) {
        const int a=edge[j][0],b=edge[j][1];
        border[a][1]=b;border[b][0]=a;
    }
    for(int j=0;j<nf;j++)for(int a:t[j])count[a]++;
    for(int i=0;i<n;i++)start[i+1]=start[i]+(border[i][0]<0?2*count[i]:2);
    vector<Weight> weights(start[n]);count=start;
    auto add=[&](int i,int j,double W){weights[count[i]++]={j,float(W)};total[i]+=W;};
    for(int j=0;j<nf;j++){
        int a=t[j][0],b=t[j][1],c=t[j][2];
        double x=len(v[a],v[b]),y=len(v[b],v[c]),z=len(v[c],v[a]);
        const double p=(x+y+z)*.5;
        auto put=[&](int i,int j,int k,double ij,double ik,double jk){
            if(border[i][0]>=0)return;
            double th=std::sqrt(max(1.e-24,(p-ij)*(p-ik))/max(1.e-24,p*(p-jk)));
            add(i,j,th/ij);
            add(i,k,th/ik);
        };
        put(a,b,c,x,z,y);put(b,c,a,y,x,z);put(c,a,b,z,y,x);
    }
    for(int i=0;i<n;i++)if(border[i][0]>=0){
        for(int j:border[i])add(i,j,1./len(v[i],v[j]));
    }
    for(int i=0;i<n;i++){
        assert(count[i]==start[i+1] && total[i]>0);
        for(int k=start[i];k<start[i+1];k++)weights[k].k/=total[i];
    }
    vector<D> base(q,q+n);
    for(int s=0;s<steps;s++){
        int negative=0;double minimum=1.e9;
        for(int l=0;l<n;l++){
            int i=s%2?n-1-l:l;
            D r{0,0};
            for(int k=start[i];k<start[i+1];k++){
                const auto &p=weights[k];
                r=r+q[p.id]*p.k;
            }
            double w=(border[i][0]>=0?boundary:screen);
            q[i]=base[i]*w+r*(1.-w);
        }
        for(int j=0;j<nf;j++){
            auto [a,b,c]=t[j];double det=cross(q[b]-q[a],q[c]-q[a]);negative+=(det<=.0);minimum=min(minimum,det);
        }
        fprintf(stderr,"pass %2d negative %6d min %8.5f\n",s,negative,minimum);
    }
    return 0;
}
D normal(D a){return {a[1],-a[0]};}
extern "C" int shape(int nf,const T*t,D*q,double min_area,double min_quality,int steps){
    vector<int> active;
    auto bad=[&](int j,double area,double factor){
        auto [a,b,c]=t[j]; D u=q[b]-q[a],v=q[c]-q[a];
        return cross(u,v)<max(area,factor*(sq(u)+sq(v)+sq(u-v)));
    };
    double k=min_quality/(2.*std::sqrt(3.));
    for(int pass=0;pass<steps;pass++){
        if(pass%12==0){
            active.clear();
            for(int j=0;j<nf;j++)if(bad(j,min_area*2,k*1.5))active.push_back(j);
        }
        int acted=0;
        for(int tx:active){
            auto [a,b,c]=t[tx]; D u=q[b]-q[a],v=q[c]-q[a];
            const double delta=cross(u,v),ss=sq(u)+sq(v)+sq(u-v);
            if(delta>=max(min_area,k*ss))continue;
            acted++;
            const double h=min_area>=k*ss?0:k;
            D gb=normal(v)-(u*2.-v)*(2*h);
            D gc=normal(u)*(-1.)-(v*2.-u)*(2*h);
            D ga=(gb+gc)*(-1.);
            const double step=1.03*(max(min_area,k*ss)-delta)/max(1.e-18,sq(ga)+sq(gb)+sq(gc));
            q[a]=q[a]+ga*step;q[b]=q[b]+gb*step;q[c]=q[c]+gc*step;
        }
        if(pass%24==0)fprintf(stderr,"shape pass %d %d / %zu\n",pass,acted,active.size());
        if(acted==0){
            int remaining=0;
            for(int j=0;j<nf;j++)if(bad(j,min_area*.9999,k*.9999))remaining++;
            if(remaining==0)return pass;
            pass+=11-pass%12;
        }
    }
    return steps;
}

using I=array<int,2>;
using L=long long;
L orient(I a,I b,I c){
    return L(b[0]-a[0])*(c[1]-a[1])-L(b[1]-a[1])*(c[0]-a[0]);
}
struct Box{
    int x0,y0,x1,y1;
};
Box rect(T f,const I*q){
    auto [a,b,c]=f;
    return {min({q[a][0],q[b][0],q[c][0]}),min({q[a][1],q[b][1],q[c][1]}),max({q[a][0],q[b][0],q[c][0]}),max({q[a][1],q[b][1],q[c][1]})};
}
bool separated(T a,T b,const I*q,bool& touching){
    for(int i=0;i<3;i++){
        auto p=q[a[i]],r=q[a[(i+1)%3]];
        L x=orient(p,r,q[b[0]]);
        if(x>0)continue;
        L y=orient(p,r,q[b[1]]);
        if(y>0)continue;
        L z=orient(p,r,q[b[2]]);
        if(z>0)continue;
        if(x<0&&y<0&&z<0)return true;
        touching=true;
    }
    return false;
}
// Fixed point integer SAT on every candidate triangle pair. Distinguishes
// shared-topology contacts, other touches, and positive-area overlaps.
extern "C" int overlap(int nf,const T*t,const I*q,const int*chart,int unit,int*examples,L*totals){
    vector<Box> boxes(nf);
    const int width=1024;
    vector<int> count(width*width+1),cursor;
    int nx=unit/width;
    for(int j=0;j<nf;j++){
        auto [a,b,c]=t[j];assert(orient(q[a],q[b],q[c])>0);
        const auto x=boxes[j]=rect(t[j],q);
        assert(x.x0>=0 && x.y0>=0 && x.x1<unit && x.y1<unit);
        for(int v=x.y0/nx;v<=x.y1/nx;v++)for(int u=x.x0/nx;u<=x.x1/nx;u++)count[v*width+u+1]++;
    }
    for(size_t j=1;j<count.size();j++)count[j]+=count[j-1];
    vector<int> cells(count.back());cursor=count;
    for(int j=0;j<nf;j++){
        const auto x=boxes[j];
        for(int v=x.y0/nx;v<=x.y1/nx;v++)for(int u=x.x0/nx;u<=x.x1/nx;u++)cells[cursor[v*width+u]++]=j;
    }
    int k=0;
    for(int b=0;b<width*width;b++){
        for(int li=count[b];li<count[b+1];li++){
            const int i=cells[li];auto a=t[i];auto x=boxes[i];
            for(int lj=li+1;lj<count[b+1];lj++){
                int j=cells[lj];auto y=boxes[j];
                if(x.x0>y.x1||x.y0>y.y1||y.x0>x.x1||y.y0>x.y1)continue;
                if(max(x.x0,y.x0)/nx+width*(max(x.y0,y.y0)/nx)!=b)continue;
                totals[0]++;
                auto u=t[j];bool touch=false;
                if(separated(a,u,q,touch)||separated(u,a,q,touch))continue;
                int shared=0;
                for(int r:a)for(int s:u)shared+=r==s;
                if(touch&&shared>0){
                    bool extra=false;
                    if(shared==1){
                        auto extended=[&](T v,T w){
                            for(int r:v)if(r!=w[0]&&r!=w[1]&&r!=w[2]){
                                for(int s=0;s<3;s++){
                                    I p=q[r],l=q[w[s]],h=q[w[(s+1)%3]];
                                    if(orient(p,l,h)==0&&
                                        min(l[0],h[0])<=p[0]&&max(l[0],h[0])>=p[0]&&
                                        min(l[1],h[1])<=p[1]&&max(l[1],h[1])>=p[1])return true;
                                }
                            }
                            return false;
                        };
                        extra=extended(a,u)||extended(u,a);
                    }
                    if(!extra){totals[1]++;continue;}
                }
                const int cls=2+(chart[i]!=chart[j]?2:0)+(touch?1:0);
                totals[cls]++;
                if(k<40000){
                    examples[k*3]=i;examples[k*3+1]=j;examples[k*3+2]=cls;k++;
                }
            }
        }
    }
    return k;
}
double pseg(D point,D a,D b){
    D d=b-a;
    const auto l=std::clamp(dot(point-a,d)/sq(d),0.,1.);
    return sq(point-(a+d*l));
}
extern "C" double boundary_gap(int size,const array<int,2>*edges,const D*q,const int*c,int*witness){
    vector<int> ix(size);
    for(int j=0;j<size;j++)ix[j]=j;
    auto lower=[&](int k){return min(q[edges[k][0]][0],q[edges[k][1]][0]);};
    std::sort(ix.begin(),ix.end(),[&](int a,int b){return lower(a)<lower(b);});
    double best=1.e15;
    for(int j=0;j<size;j++){
        auto [a,b]=edges[ix[j]];
        auto x=max(q[a][0],q[b][0]);
        for(int k=j+1;k<size;k++){
            auto [g,h]=edges[ix[k]];
            if(lower(ix[k])-x>std::sqrt(best))break;
            if(c[a]==c[g])continue;
            double r=min({pseg(q[a],q[g],q[h]),pseg(q[b],q[g],q[h]),pseg(q[g],q[a],q[b]),pseg(q[h],q[a],q[b])});
            if(r<best){best=r;witness[0]=ix[j];witness[1]=ix[k];}
        }
    }
    return std::sqrt(best);
}
struct Metric{double a,b,c,area;};
// q rows are two UV edges. Trace(J^T J) scaled by twice physical area
// gives a quadratic form with inverse first fundamental form coefficients.
extern "C" int improve(int nf,const V*v,const T*t,D*q,double ratio,double floor,double limit,int steps){
    vector<Metric> M(nf);
    double alpha=1./(ratio+1./ratio);
    for(int j=0;j<nf;j++){
        auto [a,b,c]=t[j];double l=len(v[a],v[b]),k=len(v[a],v[c]),h=len(v[b],v[c]);
        double s=.5*(l*l+k*k-h*h),ar=std::sqrt(max(1.e-36,l*l*k*k-s*s));
        M[j]={k*k/ar,-s/ar,l*l/ar,ar*8.82e8};
    }
    vector<int> active;
    for(int pass=0;pass<steps;pass++){
        if(pass%8==0){
            active.clear();
            for(int j=0;j<nf;j++){
                auto [a,b,c]=t[j]; D u=q[b]-q[a],w=q[c]-q[a];
                auto m=M[j];
                const double det=cross(u,w),r=dot(u,u)*m.a+2*dot(u,w)*m.b+dot(w,w)*m.c;
                if(det<max({.25,limit*m.area*1.3,alpha*1.05*r})||det>1.8*m.area)active.push_back(j);
            }
        }
        for(int n=0;n<(int)active.size();n++){
            int j=active[pass%2?n:active.size()-1-n];
            auto [a,b,c]=t[j]; D u=q[b]-q[a],w=q[c]-q[a];
            auto m=M[j];
            const double det=cross(u,w),r=dot(u,u)*m.a+2*dot(u,w)*m.b+dot(w,w)*m.c;
            double target=max({floor,limit*m.area,alpha*r});
            bool high=det>2.2*m.area&&det>target;
            if(high)target=max({floor,2.2*m.area,alpha*r});
            if(!high&&det>=target)continue;
            D gb=normal(w);
            D gc=normal(u)*(-1.);
            if(!high&&target==alpha*r){
                gb=gb-(u*m.a+w*m.b)*(2*alpha);
                gc=gc-(u*m.b+w*m.c)*(2*alpha);
            }
            D ga=(gb+gc)*(-1.);
            double step=.87*(target-det)/max(1.e-18,sq(ga)+sq(gb)+sq(gc));
            q[a]=q[a]+ga*step;q[b]=q[b]+gb*step;q[c]=q[c]+gc*step;
        }
    }
    return 0;
}
