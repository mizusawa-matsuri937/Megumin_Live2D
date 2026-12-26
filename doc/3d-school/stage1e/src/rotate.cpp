// Batch ID scan. Same triangle ABI and camera axes as the flat preview.
// Reuse the vector and mesh definitions, skipping lighting and image I/O.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wreturn-type"
#define main unused_single_preview
#include "preview.cpp"
#undef main
#pragma GCC diagnostic pop
#include <array>
#include <stdexcept>

static_assert(sizeof(Tri) == 23 * sizeof(float));

namespace {
constexpr int Seam=5, Inner=6, Last=8;
struct Span {
    int count=0, low=100000, high=-1;
    void add(int x) {++count; low=min(x,low); high=max(x,high);}
    int width() const {return count ? high-low+1 : 0;}
};
struct Islands {
    int count=0, first=0, second=0;
    void add(int n) {
        ++count;
        if(n>first) {second=first; first=n;}
        else if(n>second) second=n;
    }
};

class Buffer {
    int size;
    vector<float> depth;
    vector<uint8_t> mask;
    vector<int> mouth, stack;

    Islands connected(int maxId) {
        // Seed pixels cannot touch an image edge (checked in render).
        // Marks are cleared between the seam and seam+vestibule scans.
        Islands result;
        for(int index:mouth) {
            if(mask[index] > maxId) continue;
            stack.clear();
            stack.push_back(index);
            mask[index]|=128;
            for(size_t i=0;i<stack.size();++i) {
                int p=stack[i];
                for(int offset=-size;offset<=size;offset+=size)
                    for(int j=p+offset-1;j<=p+offset+1;++j)
                        if(mask[j]>=Seam && mask[j]<=maxId) {
                            stack.push_back(j);
                            mask[j]|=128;
                        }
            }
            result.add(int(stack.size()));
        }
        for(int p:mouth) mask[p]&=127;
        return result;
    }

public:
    explicit Buffer(int pixels):size(pixels),depth(size*size),mask(size*size){}
    void render(const vector<Tri> &tris, int angle, int elevation, float centerZ, float span) {
        const float yaw=angle*M_PI/180, el=elevation*M_PI/180;
        float c=cosf(yaw),s=sinf(yaw),a=sinf(el),b=cosf(el),k=size/span;
        V R={c,s,0},F={s*b,-c*b,a},U={-s*a,c*a,b},O={0,0,centerZ};
        fill(depth.begin(),depth.end(),-1e7f);
        fill(mask.begin(),mask.end(),0);
        for(const auto &tri:tris) {
            V pts[3];
            for(int i=0;i<3;i++) {
                auto v=tri.p[i]-O;
                pts[i]={size*.5f+v.dot(R)*k-.5f,size*.5f-v.dot(U)*k-.5f,v.dot(F)};
            }
            auto p=pts[0],q=pts[1],r=pts[2];
            int x0=max(0,(int)ceilf(min({p.x,q.x,r.x}))),y0=max(0,(int)ceilf(min({p.y,q.y,r.y})));
            int x1=min(size-1,(int)floorf(max({p.x,q.x,r.x}))),y1=min(size-1,(int)floorf(max({p.y,q.y,r.y})));
            if(x1<x0 || y1<y0) continue;
            auto d=q-p,e=r-p;
            float A=d.x*e.y-d.y*e.x;
            if(abs(A)<1e-9f) continue;
            auto id=uint8_t(tri.mat.c.x);
            for(int y=y0;y<=y1;y++) for(int x=x0;x<=x1;x++) {
                float u=((x-p.x)*e.y-(y-p.y)*e.x)/A,v=((y-p.y)*d.x-(x-p.x)*d.y)/A;
                if(u<-.00001f||v<-.00001f||u+v>1.00001f) continue;
                float z=p.z+u*d.z+v*e.z;
                int i=x+size*y;
                if(depth[i]>=z) continue;
                depth[i]=z;
                mask[i]=id;
            }
        }
        array<Span,Last+1> counts{};
        mouth.clear();
        for(int y=0;y<size;++y) for(int x=0;x<size;++x) {
            int i=x+size*y, id=mask[i];
            if(!id) continue;
            if(x==0 || x==size-1 || y==0 || y==size-1)
                throw runtime_error("a measured material touches the frame boundary");
            counts[id].add(x);
            if(id==Seam || id==Inner) mouth.push_back(i);
        }
        printf("%d",angle);
        for(int id=1;id<=Last;++id) printf(" %d %d",counts[id].count,counts[id].width());
        for(int id:{Seam,Inner}) {
            auto r=connected(id);
            printf(" %d %d %d",r.count,r.first,r.second);
        }
        printf("\n");
    }
};
}

int main(int argc,char **argv) try {
    if(argc!=6) throw runtime_error("rotate N_TRIS SIZE ELEVATION CZ SPAN < labelled.tri");
    int n=stoi(argv[1]), size=stoi(argv[2]), elevation=stoi(argv[3]);
    float centerZ=stof(argv[4]), span=stof(argv[5]);
    if(n<=0 || n>1000000 || size<=0 || size>4096 || !(span>0))
        throw runtime_error("invalid size");
    vector<Tri> tris(n);
    if(fread(tris.data(),sizeof(Tri),n,stdin)!=tris.size())
        throw runtime_error("short triangle stream");
    for(const auto &tri:tris) if(!(tri.mat.c.x>=0 && tri.mat.c.x<=Last))
        throw runtime_error("invalid material ID");
    Buffer buffer(size);
    for(int angle=-90;angle<=90;++angle) buffer.render(tris,angle,elevation,centerZ,span);
    return 0;
} catch(const exception &e) {
    fprintf(stderr,"rotate: %s\n",e.what());
    return 1;
}
