// E02. Memory-bounded single-mesh audit. All arrays provided by the caller
// remain read-only. Current topology and collision workspaces never coexist.
#include "predicates.hpp"
#include <array>
#include <vector>
#include <numeric>
#include <chrono>
#include <new>

using std::vector;
using Tick = std::chrono::steady_clock;
using Emit = void (*)(const char*,double,int,int,double,double,double);
struct Output {
    Emit emit;
    void value(const char* label,double v)const{emit(label,v,-1,-1,0,0,0);}
    void sample(const char* label,u32 i,int j,P p,double v=0)const{emit(label,v,int(i),j,p.x,p.y,p.z);}
    void time(const char* label,Tick::time_point t) const {
        value(label,std::chrono::duration<double>(Tick::now()-t).count());
    }
};
struct Sum {
    double sum=0,c=0;
    void add(double v){double y=v-c,t=sum+y;c=(t-sum)-y;sum=t;}
};
struct Groups {
    vector<u32> root;
    u32 n;
    explicit Groups(u32 count):root(count),n(count){std::iota(root.begin(),root.end(),0);}
    u32 find(u32 x){
        while(root[x]!=x){root[x]=root[root[x]];x=root[x];}
        return x;
    }
    void join(u32 x,u32 y){
        x=find(x);y=find(y);
        if(x!=y){root[std::max(x,y)]=std::min(x,y);--n;}
    }
};
struct Box {
    V lo,hi;
    explicit Box(const Tri& a):lo(a.p[0]),hi(a.p[0]){
        for(int k=0;k<3;++k){
            lo.s[k]=std::min({a.p[0][k],a.p[1][k],a.p[2][k]});
            hi.s[k]=std::max({a.p[0][k],a.p[1][k],a.p[2][k]});
        }
    }
    explicit Box(V a):lo(a),hi(a){}
    void grow(V p){
        for(int k=0;k<3;++k){lo.s[k]=std::min(lo[k],p[k]);hi.s[k]=std::max(hi[k],p[k]);}
    }
    void grow(const Box& b){grow(b.lo);grow(b.hi);}
    bool meets(const Box& b)const{
        for(int k=0;k<3;++k)if(hi[k]<b.lo[k]||b.hi[k]<lo[k])return false;
        return true;
    }
    P center()const{return (P(lo)+hi)*.5;}
    double diag2()const{return (P(hi)-lo).sq();}
};
struct Data {
    const V* v;
    const Face* f;
    u32 nv,nf;
    Output out;
    Box bounds;
    u32 next(u32 c)const{return c%3==2?c-2:c+1;}
    u32 vertex(u32 c)const{return f[c/3][c%3];}
    Tri tri(u32 i)const{return Tri(v,f[i]);}
    bool valid() {
        u32 bad=0, invalid=0;
        for(u32 i=0;i<nv;++i) {
            V p=v[i];
            if(!std::isfinite(p[0])||!std::isfinite(p[1])||!std::isfinite(p[2])){
                if(++bad<=16)out.sample("invalid_vertex",i,-1,P());
            }else bounds.grow(p);
        }
        for(u32 i=0;i<nf;++i){
            Face t=f[i];
            if(std::max({t[0],t[1],t[2]})>=nv){
                if(++invalid<=16)out.sample("invalid_face",i,-1,P());
            }
        }
        out.value("invalid_vertices",bad);
        out.value("invalid_faces",invalid);
        if(!bad){out.sample("bounds",0,-1,bounds.lo);out.sample("bounds",1,-1,bounds.hi);}
        return !bad&&!invalid;
    }
    void duplicates()const{
        u32 vd=0,fd=0;
        {
            vector<u32> ids(nv);
            std::iota(ids.begin(),ids.end(),0);
            std::sort(ids.begin(),ids.end(),[&](u32 x,u32 y){
                for(int k=0;k<3;++k)if(v[x][k]!=v[y][k])return v[x][k]<v[y][k];
                return x<y;
            });
            for(u32 i=1;i<nv;++i){
                u32 x=ids[i-1],y=ids[i];
                if((P(v[x])-v[y]).sq()==0&&++vd<=16)out.sample("duplicate_vertex",x,y,v[x]);
            }
        }
        {
            vector<std::array<u32,4>> keys(nf);
            for(u32 i=0;i<nf;++i){
                auto& a=keys[i];
                a={f[i][0],f[i][1],f[i][2],i};
                if(a[0]>a[1])std::swap(a[0],a[1]);
                if(a[1]>a[2])std::swap(a[1],a[2]);
                if(a[0]>a[1])std::swap(a[0],a[1]);
            }
            std::sort(keys.begin(),keys.end());
            for(u32 i=1;i<nf;++i){
                auto a=keys[i-1],b=keys[i];
                if(a[0]==b[0]&&a[1]==b[1]&&a[2]==b[2]&&++fd<=16)
                    out.sample("duplicate_face",a[3],b[3],tri(a[3]).center());
            }
        }
        out.value("duplicate_vertices",vd);out.value("duplicate_faces",fd);
    }

    void geometric(vector<uint8_t>& zero)const{
        u32 degenerate=0,repeated=0,tiny=0,badshape=0;
        u32 amin_i=0,quality_i=0;
        double amin=std::numeric_limits<double>::infinity(),qmin=2;
        Sum surface,volume,cx,cy,cz;
        P ref=bounds.center();
        vector<P> sum(nv);vector<double> weight(nv);
        for(u32 i=0;i<nf;++i) {
            Face face=f[i];Tri t=tri(i);
            if(face[0]==face[1]||face[1]==face[2]||face[2]==face[0]){
                if(++repeated<=16)out.sample("repeated_index",i,-1,t.center());
            }
            P n=t.normal();
            double twice=n.len(),area=twice*.5;
            if(area<amin){amin=area;amin_i=i;}
            if(!twice){
                zero[i]=1;
                if(++degenerate<=16)out.sample("zero_area",i,-1,t.center());
                continue;
            }
            if(area<=1.e-14&&++tiny<=16)out.sample("tiny_area",i,-1,t.center(),area);
            double edges2=0;
            for(int k=0;k<3;++k){
                u32 j=face[k];
                sum[j]=sum[j]+n;weight[j]+=twice;
                edges2+=(P(t.p[k])-t.p[(k+1)%3]).sq();
            }
            double quality=2*std::sqrt(3.)*twice/edges2;
            if(quality<qmin){qmin=quality;quality_i=i;}
            if(quality<1.e-4&&++badshape<=16)out.sample("thin_triangle",i,-1,t.center(),quality);
            surface.add(area);
            double q=(P(t.p[0])-ref).dot(n)/6.;
            volume.add(q);
            P center=(P(t.p[0])+t.p[1]+t.p[2]+ref)*.25;
            cx.add(center.x*q);cy.add(center.y*q);cz.add(center.z*q);
        }
        out.value("repeated_index_faces",repeated);
        out.value("zero_area_faces",degenerate);out.value("tiny_positive_faces",tiny);
        out.value("area_BU2",surface.sum);
        out.value("signed_volume_BU3",volume.sum);
        out.sample("smallest_area",amin_i,-1,tri(amin_i).center(),amin);
        out.value("min_triangle_area_BU2",amin);
        out.value("thin_faces",badshape);
        if(degenerate<nf)out.sample("lowest_quality",quality_i,-1,tri(quality_i).center(),qmin);
        if(volume.sum!=0)
            out.sample("uniform_centroid",0,-1,P(cx.sum,cy.sum,cz.sum)*(1./volume.sum));
        // Area-weighted vertex direction is only a geometric cancellation
        // diagnostic, never a prediction of artist-authored Blender normals.
        u32 cancel=0,opposed=0,all=0;
        for(u32 i=0;i<nv;++i){
            if(weight[i]==0)continue;
            double ratio=sum[i].len()/weight[i];
            if(ratio<1.e-3&&++cancel<=16)out.sample("one_ring_cancellation",i,-1,v[i],ratio);
        }
        for(u32 i=0;i<nf;++i){
            if(zero[i])continue;
            Tri t=tri(i);P n=t.normal();int back=0;
            for(u32 j:f[i].s)if(n.dot(sum[j])<0)++back;
            if(back){++opposed;if(back==3&&++all<=16)out.sample("opposed_one_ring",i,-1,t.center());}
        }
        out.value("area_weighted_cancellation_vertices",cancel);
        out.value("faces_opposing_one_or_more_vertex_averages",opposed);
        out.value("faces_opposing_all_vertex_averages",all);
    }

    void topology(const vector<uint8_t>& zero)const{
        struct E{u32 low,high,c;};
        vector<E> lines(3*nf);
        for(u32 c=0;c<3*nf;++c){
            u32 a=vertex(c),b=vertex(next(c));
            lines[c]={std::min(a,b),std::max(a,b),c};
        }
        std::sort(lines.begin(),lines.end(),[](E a,E b){
            return a.low==b.low ? (a.high==b.high?a.c<b.c:a.high<b.high) : a.low<b.low;
        });
        Groups vertices(nv),faces(nf),corners(3*nf);
        vector<u32> degree(nv),fans(nv);
        vector<uint8_t> reversed(nf);
        u32 ne=0,boundary=0,multi=0,winding=0,zero_edges=0;
        u32 sharp90=0,sharp120=0,sharp150=0,sharp175=0;
        double lowest=2;
        E extreme={};u32 right_extreme=0;
        for(u32 i=0,j;i<3*nf;i=j){
            E first=lines[i];
            u32 a=first.low,b=first.high,x=first.c;
            j=i+1;
            while(j<3*nf&&lines[j].low==a&&lines[j].high==b)++j;
            ++ne;
            ++degree[a];++degree[b];vertices.join(a,b);
            auto midpoint=[&](){return (P(v[a])+v[b])*.5;};
            if((P(v[a])-v[b]).sq()==0&&++zero_edges<=16)out.sample("zero_edge",a,b,midpoint());
            if(j-i==1){
                if(++boundary<=24)out.sample("boundary",a,b,midpoint(),x/3);
            }else if(j-i>2&&++multi<=24)out.sample("multi_face_edge",a,b,midpoint(),j-i);
            for(u32 k=i+1;k<j;++k){
                u32 y=lines[k].c;
                bool same=vertex(x)==vertex(y);
                faces.join(x/3,y/3);
                corners.join(x,same?y:next(y));
                corners.join(next(x),same?next(y):y);
                if(j-i!=2)continue;
                if(same){
                    ++reversed[x/3];++reversed[y/3];
                    if(++winding<=24)out.sample("same_direction_faces",x/3,y/3,midpoint());
                }
                if(zero[x/3]||zero[y/3])continue;
                P u=tri(x/3).normal(),w=tri(y/3).normal();
                double cosine=std::clamp(u.dot(w)/(u.len()*w.len()),-1.,1.);
                if(cosine<lowest){lowest=cosine;extreme=first;right_extreme=y;}
                if(cosine<0)++sharp90;
                if(cosine<-.5)++sharp120;
                if(cosine<-0.8660254037844386){
                    ++sharp150;
                    if(sharp150<=24)out.sample("fold_over_150",x/3,y/3,midpoint(),std::acos(cosine)*180/M_PI);
                }
                if(cosine<-0.9961946980917455)++sharp175;
            }
        }
        for(u32 c=0;c<3*nf;++c)if(corners.root[c]==c)++fans[vertex(c)];
        u32 pinched=0,loose=0,high=0,three=0;
        for(u32 i=0;i<nv;++i){
            if(!degree[i]&&++loose<=16)out.sample("loose_vertex",i,-1,v[i]);
            if(fans[i]>1&&++pinched<=24)out.sample("disconnected_vertex_fan",i,-1,v[i],fans[i]);
            if(degree[i]>=12&&++high<=16)out.sample("high_valence",i,-1,v[i],degree[i]);
        }
        for(u32 i=0;i<nf;++i){
            if(reversed[i]==3&&++three<=16)out.sample("three_opposite_edges",i,-1,tri(i).center());
        }
        out.value("edges",ne);out.value("euler",double(nv)-ne+nf);
        out.value("boundary_edges",boundary);out.value("more_than_two_faces",multi);
        out.value("nonmanifold_edges",boundary+multi);
        out.value("inconsistent_winding_edges",winding);
        out.value("faces_inconsistent_on_all_edges",three);
        out.value("zero_length_edges",zero_edges);out.value("loose_vertices",loose);
        out.value("vertices_multiple_fans",pinched);out.value("vertices_valence_ge_12",high);
        out.value("vertex_components",vertices.n);out.value("face_components",faces.n);
        out.value("dihedral_over_90",sharp90);out.value("dihedral_over_120",sharp120);
        out.value("dihedral_over_150",sharp150);out.value("dihedral_over_175",sharp175);
        if(lowest<=1){
            double angle=std::acos(lowest)*180/M_PI;
            out.value("max_dihedral_deg",angle);
            out.sample("maximum_fold",extreme.c/3,right_extreme/3,
                       (P(v[extreme.low])+v[extreme.high])*.5,angle);
        }
        if(faces.n>1){
            vector<u32> sizes(nf);
            for(u32 i=0;i<nf;++i)++sizes[faces.find(i)];
            u32 ns=0;
            for(u32 i=0;i<nf;++i)if(sizes[i]&&++ns<=24)out.sample("face_component",i,-1,tri(i).center(),sizes[i]);
        }
    }
};

// Morton codes only order leaves. Bounds below always enclose the exact
// binary32 vertices. Each unordered leaf pair is visited at most once.
static inline u64 spread(u64 x){
    x=(x|(x<<32))&0x1f00000000ffffULL;
    x=(x|(x<<16))&0x1f0000ff0000ffULL;
    x=(x|(x<<8))&0x100f00f00f00f00fULL;
    x=(x|(x<<4))&0x10c30c30c30c30c3ULL;
    return (x|(x<<2))&0x1249249249249249ULL;
}
struct BVH {
    struct Key{u64 key;u32 id;};
    struct Entry{Box box;u32 id;};
    struct Node{Box box;u32 start,end,left,right;};
    const Data& d;
    vector<Entry> items;
    vector<Node> nodes;
    u64 checks=0,shared=0;
    u64 totals[5]={};
    explicit BVH(const Data& data):d(data){}
    u32 build(const vector<Key>& keys,u32 lo,u32 hi){
        u32 at=nodes.size();
        nodes.push_back({items[lo].box,lo,hi,0,0});
        if(hi-lo<=4){
            for(u32 k=lo+1;k<hi;++k)nodes[at].box.grow(items[k].box);
        }else{
            u32 mid=(hi-lo)/2+lo;
            u64 diff=keys[lo].key^keys[hi-1].key;
            if(diff){
                u64 bit=1ULL<<(63-__builtin_clzll(diff));
                mid=std::partition_point(keys.begin()+lo,keys.begin()+hi,[bit](const Key& a){return !(a.key&bit);})-keys.begin();
            }
            u32 a=build(keys,lo,mid),b=build(keys,mid,hi);
            nodes[at].left=a;nodes[at].right=b;
            nodes[at].box=nodes[a].box;nodes[at].box.grow(nodes[b].box);
        }
        return at;
    }
    void compare(const Entry& one,const Entry& two){
        if(!one.box.meets(two.box))return;
        Face a=d.f[one.id],b=d.f[two.id];
        for(u32 i:a.s)for(u32 j:b.s)if(i==j){++shared;return;}
        ++checks;
        Hit hit;
        Contact code=intersect(d.tri(one.id),d.tri(two.id),hit);
        if(code==MISS)return;
        static const char* labels[]={"miss","cross","touch","coplanar_overlap","coplanar_touch"};
        if(++totals[code]<=48)d.out.sample(labels[code],one.id,two.id,hit.point);
    }
    void step(u32 ia,u32 ib){
        const auto& a=nodes[ia];
        const auto& b=nodes[ib];
        if(ia!=ib&&!a.box.meets(b.box))return;
        if(!a.left&&!b.left) {
            for(u32 i=a.start;i<a.end;++i){
                if(!items[i].box.meets(b.box))continue;
                for(u32 j=ia==ib?i+1:b.start;j<b.end;++j)compare(items[i],items[j]);
            }
        }else if(ia==ib){
            step(a.left,a.left);step(a.left,a.right);step(a.right,a.right);
        }else if(!b.left || (a.left&&a.box.diag2()>=b.box.diag2())){
            step(a.left,ib);step(a.right,ib);
        }else{
            step(ia,b.left);step(ia,b.right);
        }
    }
    void run(const vector<uint8_t>& zero){
        auto t=Tick::now();
        {
            vector<Key> keys;keys.reserve(d.nf);
            double scale[3];
            for(int k=0;k<3;++k){
                double span=double(d.bounds.hi[k])-d.bounds.lo[k];
                scale[k]=span>0?2097151./(span*3):0;
            }
            for(u32 i=0;i<d.nf;++i){
                if(zero[i])continue;
                Face f=d.f[i];u64 code=0;
                for(int k=0;k<3;++k){
                    double c=double(d.v[f[0]][k])+d.v[f[1]][k]+d.v[f[2]][k]-3.*d.bounds.lo[k];
                    code|=spread(u64(std::clamp(c*scale[k],0.,2097151.)))<<k;
                }
                keys.push_back({code,i});
            }
            std::sort(keys.begin(),keys.end(),[](Key a,Key b){return a.key==b.key?a.id<b.id:a.key<b.key;});
            items.reserve(keys.size());
            for(auto k:keys)items.push_back({Box(d.tri(k.id)),k.id});
            nodes.reserve(keys.size()*4/5+4);
            if(!keys.empty())build(keys,0,keys.size());
        }
        d.out.time("bvh_build_s",t);
        t=Tick::now();
        if(!nodes.empty())step(0,0);
        d.out.time("bvh_pairs_s",t);
        d.out.value("bvh_triangles",items.size());
        d.out.value("shared_vertex_pairs_skipped",shared);d.out.value("candidate_pairs",checks);
        d.out.value("strict_crossings",totals[CROSS]);d.out.value("other_touches",totals[TOUCH]);
        d.out.value("coplanar_overlaps",totals[OVERLAP]);d.out.value("coplanar_touches",totals[FLAT_TOUCH]);
        d.out.value("self_intersections",totals[CROSS]+totals[TOUCH]+totals[OVERLAP]+totals[FLAT_TOUCH]);
    }
};

extern "C" int inspect_surface(const V* v,const Face* f,u32 nv,u32 nf,Emit emit){
    if(!nv||!nf||nv>100000000U||nf>100000000U)return 1;
    try {
        Data data{v,f,nv,nf,{emit},Box(v[0])};
        if(!data.valid())return 0;
        auto t=Tick::now();
        data.duplicates();data.out.time("duplicates_s",t);
        t=Tick::now();vector<uint8_t> zero(nf);
        data.geometric(zero);data.out.time("geometry_s",t);
        t=Tick::now();data.topology(zero);data.out.time("topology_s",t);
        BVH(data).run(zero);
        return 0;
    }catch(const std::bad_alloc&){return 2;}catch(...){return 3;}
}
extern "C" int probe_pair(const V* v){
    Hit h;
    return intersect(Tri(v,{0,1,2}),Tri(v,{3,4,5}),h);
}
extern "C" double probe_orient3(const V* v){return orient3(v[0],v[1],v[2],v[3]);}
extern "C" double probe_orient2(const V* v){return orient2(v[0],v[1],v[2],2);}
