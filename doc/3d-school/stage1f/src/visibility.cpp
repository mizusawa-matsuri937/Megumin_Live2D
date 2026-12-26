// Orthographic 1F inspection. Same millimetre coordinate frame and 23-float
// triangle ABI as preview.cpp and the 1E material-ID test. Never changes a mesh.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wreturn-type"
#define main preview_not_invoked
#include "preview.cpp"
#undef main
#pragma GCC diagnostic pop
#include <array>
#include <stdexcept>
static_assert(sizeof(Tri) == 23 * sizeof(float));

namespace {
constexpr int seam=5, vestibule=6, last=8;
struct Extent {
    int count=0, xmin=INT32_MAX, ymin=INT32_MAX, xmax=-1, ymax=-1;
    void add(int x,int y) {
        ++count;
        xmin=min(x,xmin); xmax=max(x,xmax);
        ymin=min(y,ymin); ymax=max(y,ymax);
    }
    void write() const {
        if(!count) printf(" 0 0 0 0 0");
        else printf(" %d %d %d %d %d",count,xmax-xmin+1,ymax-ymin+1,xmin,ymin);
    }
};

class Probe {
    const int N;
    const float scale;
    vector<float> depth;
    vector<uint8_t> label;
    vector<int> mouth, stack;
    V right, forward, up;
    array<vector<int>,2> upper;
    array<int,2> gap;
    array<vector<float>,2> before;
    bool measure=false;
    int x0=0, x1=0, y0=0, y1=0;

    V project(V p) const {
        auto v=p-V{0,0,1335};
        return {N*.5f+v.dot(right)*scale-.5f, N*.5f-v.dot(up)*scale-.5f, v.dot(forward)};
    }

    // Restrict evaluation to a rectangle guaranteed to contain all of the
    // measured triangles. Test every occluder overlapping that rectangle.
    void set_rectangle(const vector<Tri>& tris) {
        float l=N, r=0, t=N, b=0;
        for(auto &tri:tris) if(tri.mat.c.x!=0) for(auto v:tri.p) {
            auto p=project(v);
            l=min(l,p.x); r=max(r,p.x); t=min(t,p.y); b=max(b,p.y);
        }
        x0=int(floor(l))-2; x1=int(ceil(r))+2;
        y0=int(floor(t))-2; y1=int(ceil(b))+2;
        if(x0<0 || y0<0 || x1>=N || y1>=N || x1<=x0 || y1<=y0)
            throw runtime_error("Measured object outside the field of view");
        for(int y=y0;y<=y1;++y) {
            fill(depth.begin()+y*N+x0,depth.begin()+y*N+x1+1,-1e7f);
            fill(label.begin()+y*N+x0,label.begin()+y*N+x1+1,0);
        }
    }

    void begin_gap() {
        gap.fill(INT32_MAX);
        for(auto &eye:upper) eye.assign(N,-1);
        for(auto &depths:before) depths.assign(N,0);
        for(int y=y0;y<=y1;y++) for(int x=x0;x<=x1;x++) {
            int id=label[x+y*N];
            if(id<1 || id>4) continue;
            int &top=upper[(id-1)/2][x];
            if(top<0) {top=y;before[(id-1)/2][x]=depth[x+y*N];}
        }
    }

    void raster(const Tri &tri) {
        auto p=project(tri.p[0]),q=project(tri.p[1]),r=project(tri.p[2]);
        int l=max(x0,int(ceilf(min({p.x,q.x,r.x}))));
        int h=min(x1,int(floorf(max({p.x,q.x,r.x}))));
        if(l>h) return;
        int t=max(measure ? 0 : y0,int(ceilf(min({p.y,q.y,r.y}))));
        int b=min(measure ? N-1 : y1,int(floorf(max({p.y,q.y,r.y}))));
        if(t>b) return;
        auto d=q-p, e=r-p;
        float A=d.x*e.y-d.y*e.x;
        if(abs(A)<1e-9f) return;
        for(int y=t;y<=b;y++) for(int x=l;x<=h;x++) {
            float u=((x-p.x)*e.y-(y-p.y)*e.x)/A;
            float v=((y-p.y)*d.x-(x-p.x)*d.y)/A;
            if(u<-.00001f||v<-.00001f||u+v>1.00001f) continue;
            float z=p.z+u*d.z+v*e.z;
            if(measure) {
                // Include only hat samples closer to the viewer than the
                // topmost visible ocular pigment in the same column. The
                // rear brim seen behind the head must not count as a cover.
                for(int side=0;side<2;side++) {
                    int k=upper[side][x];
                    if(k>=0 && z>before[side][x])
                        gap[side]=min(gap[side],k-y-1);
                }
                if(y<y0 || y>y1) continue;
            }
            int i=x+N*y;
            if(depth[i]>=z) continue;
            depth[i]=z;
            label[i]=uint8_t(tri.mat.c.x);
        }
    }

    // Eight-connected dark mouth regions. Border samples are known empty
    // from the two-pixel measurement margin in set_rectangle.
    void components() {
        int count=0, first=0, second=0;
        for(int i:mouth) {
            if(label[i]&128) continue;
            stack.clear();
            stack.push_back(i);
            label[i]|=128;
            for(size_t k=0;k<stack.size();k++)
                for(int row=-N;row<=N;row+=N)
                    for(int j=-1;j<=1;j++) {
                        int p=stack[k]+row+j;
                        if(label[p]==seam || label[p]==vestibule) {
                            stack.push_back(p); label[p]|=128;
                        }
                    }
            ++count;
            int n=int(stack.size());
            if(n>first) {second=first;first=n;}
            else if(n>second) second=n;
        }
        for(int i:mouth) label[i]&=127;
        printf(" %d %d %d",count,first,second);
    }

    void sample() {
        array<Extent,last+1> ext{};
        mouth.clear();
        for(int y=y0;y<=y1;y++) for(int x=x0;x<=x1;x++) {
            int i=x+y*N, id=label[i];
            if(!id) continue;
            ext[id].add(x,y);
            if(id==seam || id==vestibule) mouth.push_back(i);
        }
        for(int id=1;id<=last;++id) ext[id].write();
        components();
    }

public:
    explicit Probe(int size):N(size),scale(size/300.f),depth(N*N),label(N*N) {}
    void view(const vector<Tri>& tris, const array<int,3>& ends, int yaw, int pitch) {
        float a=yaw*M_PI/180, e=pitch*M_PI/180;
        float c=cosf(a),s=sinf(a),t=sinf(e),u=cosf(e);
        right={c,s,0}; forward={s*u,-c*u,t}; up={-s*t,c*t,u};
        set_rectangle(tris);
        printf("%d %d",yaw,pitch);
        int i=0;
        for(int layer=0;layer<3;layer++) {
            measure=(layer==2);
            if(measure) begin_gap();
            while(i<ends[layer]) raster(tris[i++]);
            sample();
        }
        printf(" %d %d\n",gap[0],gap[1]);
    }
};
}

int main(int argc,char **argv) try {
    if(argc!=7) throw runtime_error("visibility size bodyEnd hairEnd hatEnd pitch yaw,...");
    int size=stoi(argv[1]), pitch=stoi(argv[5]);
    array<int,3> ends{stoi(argv[2]),stoi(argv[3]),stoi(argv[4])};
    if(ends[0]<=0 || ends[2]>2000000 || !is_sorted(ends.begin(),ends.end()) || size<=0 || size>4096)
        throw runtime_error("Invalid geometry count or raster size");
    vector<Tri> tris(ends[2]);
    if(fread(tris.data(),sizeof(Tri),tris.size(),stdin)!=tris.size()) throw runtime_error("Short input");
    for(auto &t:tris) if(!(t.mat.c.x>=0 && t.mat.c.x<=last))
        throw runtime_error("Invalid material id");
    Probe buffer(size);
    string angles(argv[6]);
    for(size_t pos=0;pos<angles.size();) {
        size_t comma=angles.find(',',pos);
        int yaw=stoi(angles.substr(pos,comma-pos));
        buffer.view(tris,ends,yaw,pitch);
        if(comma==string::npos)break;
        pos=comma+1;
    }
    return 0;
} catch(const exception &e) {
    fprintf(stderr,"visibility: %s\n",e.what());
    return 1;
}
