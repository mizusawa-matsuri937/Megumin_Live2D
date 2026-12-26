// Batch companion to preview.cpp. Share the serialized triangle ABI, vector
// operators, pixel buffer and transfer functions without changing preview.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wreturn-type"
#define main unused_single_ortho_preview
#include "preview.cpp"
#undef main
#pragma GCC diagnostic pop
#include <array>
#include <stdexcept>
#include <utility>

static_assert(sizeof(Tri) == 23 * sizeof(float), "unexpected build.py record layout");

namespace {
struct RGB { uint8_t r, g, b; };
static_assert(sizeof(RGB) == 3);

struct Camera {
    V origin, right, up, toward;
    float k, distance, focal;
    int w, h;
    bool perspective;
    Camera(int w, int h, float cy, float cz, float span, float mm,
           float yaw, float elevation) :
        origin{0.f, cy, cz}, k(h/span), distance(mm*span/24.f),
        focal(h*mm/24.f), w(w), h(h), perspective(mm > 0.f) {
        yaw *= M_PI / 180.;
        elevation *= M_PI / 180.;
        float c=cosf(yaw), s=sinf(yaw), a=sinf(elevation), b=cosf(elevation);
        right={c,s,0}; toward={s*b,-c*b,a}; up={-s*a,c*a,b};
    }
    V project(V pt, float &weight) const {
        V delta=pt-origin;
        float z=delta.dot(toward);
        // All project meshes lie in front of this plane. Fail loudly rather
        // than silently throwing away geometry on an unexpected input.
        if (perspective && distance-z <= .01f)
            throw runtime_error("geometry crosses the camera plane");
        weight=perspective ? distance/(distance-z) : 1.f;
        return {w*.5f-.5f + delta.dot(right)*k*weight,
                h*.5f-.5f - delta.dot(up)*k*weight, z};
    }
    V to_eye(int x, int y) const {
        if (!perspective) return toward;
        return (toward*focal + right*(w*.5f-.5f-x) + up*(y+.5f-h*.5f)).unit();
    }
};

class Renderer {
    int W,H,aa,w,h;
    bool clay, mask, flat;
    V background, light=V{-.39f,-.74f,.56f}.unit();
    vector<Pixel> pixels;
    vector<RGB> image;

    void raster(const Tri &tri, const Camera &camera) {
        float wp,wq,wr;
        auto p=camera.project(tri.p[0],wp);
        auto q=camera.project(tri.p[1],wq);
        auto r=camera.project(tri.p[2],wr);
        int x0=max(0,(int)ceilf(min({p.x,q.x,r.x})));
        int y0=max(0,(int)ceilf(min({p.y,q.y,r.y})));
        int x1=min(w-1,(int)floorf(max({p.x,q.x,r.x})));
        int y1=min(h-1,(int)floorf(max({p.y,q.y,r.y})));
        if(x1<x0 || y1<y0) return;
        V d=q-p,e=r-p;
        float area=d.x*e.y-d.y*e.x;
        if(fabsf(area)<1e-9f) return;
        float inv=1.f/area;
        const auto &l=tri.mat;
        for(int y=y0;y<=y1;++y) for(int x=x0;x<=x1;++x) {
            float u=((x-p.x)*e.y-(y-p.y)*e.x)*inv;
            float v=((y-p.y)*d.x-(x-p.x)*d.y)*inv;
            if(u<-.00001f || v<-.00001f || u+v>1.00001f) continue;
            // Screen barycentrics become world barycentrics after reciprocal
            // eye-distance weighting. Use those same weights for depth and
            // smooth corner normals, preserving millimetres for edge tests.
            if(camera.perspective) {
                float invsum=1.f/((1.f-u-v)*wp+u*wq+v*wr);
                u*=wq*invsum;
                v*=wr*invsum;
            }
            float z=p.z+u*d.z+v*e.z;
            auto &px=pixels[x+y*w];
            if(px.z>=z) continue;
            if(flat) {
                px={mask ? V{0,0,0} : l.c,z,0,0};
                continue;
            }
            auto N=(tri.n[0]*(1-u-v)+tri.n[1]*u+tri.n[2]*v).unit();
            const V eye=camera.to_eye(x,y);
            if(N.dot(eye)<0) N=N*-1;
            float nd=N.dot(light),shape=1.f-max(N.dot(eye),0.f);
            // Match the preview's toon and clay illumination. Use neutral
            // grey for the sockets so no red eye or lip material survives.
            float strength=clay ? 1.f : l.shade;
            float gain=clay ? .55f+.45f*sat(nd*.74f+.32f)
                            : 1-strength*(.107f*(1-ramp((nd-.12f)*7.f))
                              +.086f*(1-sat(nd*.76f+.22f))+.03f*shape);
            V base=clay ? V{224,224,224} : l.c;
            px={base*gain,z,clay ? .5f : l.ink,strength};
        }
    }

    void resolve(const Camera &camera) {
        constexpr int dx[]={-1,0,1,0,-1,1,1,-1},dy[]={0,-1,0,1,-1,-1,1,1};
        float radius=max(.7f,min(2.5f,H*.0010f))*aa;
        int inkd=max(1,int(round(radius*.57f)));
        for(int y=0;y<H;++y) for(int x=0;x<W;++x) {
            V rgb={0,0,0};
            for(int j=y*aa;j<(y+1)*aa;++j) for(int i=x*aa;i<(x+1)*aa;++i) {
                const auto &px=pixels[i+j*w];
                if(px.z<-1e6f) {rgb=rgb+background;continue;}
                if(flat) {rgb=rgb+px.c;continue;}
                // Match preview's contour / occlusion radii in world units.
                float mmpp=(camera.perspective ? 1.f-px.z/camera.distance : 1.f)/camera.k;
                float edge=0,occ=0;
                for(int t=0;t<8;++t) {
                    int X=i+dx[t]*inkd,Y=j+dy[t]*inkd;
                    if(X<0 || Y<0 || X>=w || Y>=h) continue;
                    float dz=px.z-pixels[Y*w+X].z;
                    if(dz>1e5f) edge=max(edge,t<4?1.f:.76f);
                    else if(dz>max(1.2f,3.6f*inkd*mmpp))
                        edge=max(edge,sat((dz-1.f)*.09f)*(t<4?.81f:.56f));
                    int r2=int(radius*(t<4?3.f:1.9f));
                    X=i+dx[t]*r2;Y=j+dy[t]*r2;
                    if(X<0 || Y<0 || X>=w || Y>=h) continue;
                    float delta=pixels[Y*w+X].z-px.z;
                    if(delta>0 && delta<110)
                        occ+=sat((delta-r2*mmpp*.9f)/(1.5f+r2*mmpp))*.014f;
                }
                V color=px.c*(1-sat(occ*px.occ));
                float opacity=sat(edge*px.ink)*.85f*(clay?.3f:1.f);
                rgb=rgb+color*(1-opacity)+V{41,26,37}*opacity;
            }
            auto channel=[&](float f) {
                return (uint8_t)max(0.f,min(255.f,roundf(f/(aa*aa))));
            };
            image[x+y*W]={channel(rgb.x),channel(rgb.y),channel(rgb.z)};
        }
    }

public:
    Renderer(int width,int height,int samples,int mode) :
        W(width),H(height),aa(samples),w(W*aa),h(H*aa),clay(mode==1),
        mask(mode==2),flat(mode>=2 && mode<=4),
        background(mask ? V{255,255,255} : V{236,240,243}),pixels(w*h),image(W*H) {}

    void write(const vector<Tri>& tris,float cy,float cz,float span,float mm,
               float yaw,float elevation) {
        const Camera camera(w,h,cy,cz,span,mm,yaw,elevation);
        fill(pixels.begin(),pixels.end(),Pixel{{0,0,0},-1e7f,0,0});
        for(const auto &tri:tris) raster(tri,camera);
        resolve(camera);
        if(fwrite(image.data(),sizeof(RGB),image.size(),stdout)!=image.size())
            throw runtime_error("cannot write RGB tile");
    }
};
} // namespace

int main(int argc, char **argv) try {
    if(argc<12 || argc%2!=0)
        throw runtime_error("matrix TRI WIDTH HEIGHT AA MODE CY CZ SPAN MM YAW ELEV [...]");
    int W=stoi(argv[2]), H=stoi(argv[3]), aa=stoi(argv[4]), mode=stoi(argv[5]);
    float cy=stof(argv[6]),cz=stof(argv[7]),span=stof(argv[8]),mm=stof(argv[9]);
    if(W<=0 || H<=0 || aa<1 || aa>4 || W>2048 || H>2048 ||
       mode<1 || mode>6 || !(span>0) || (mm!=0 && mm!=85))
        throw runtime_error("invalid camera or output dimensions");
    auto f=fopen(argv[1],"rb");
    if(!f) throw runtime_error("cannot open triangle file");
    fseek(f,0,SEEK_END);
    long size=ftell(f);
    rewind(f);
    if(size<=0 || size%sizeof(Tri)) throw runtime_error("invalid triangle record size");
    vector<Tri> tris(size/sizeof(Tri));
    if(fread(tris.data(),sizeof(Tri),tris.size(),f)!=tris.size())
        throw runtime_error("truncated triangle file");
    fclose(f);
    Renderer renderer(W,H,aa,mode);
    for(int i=10;i<argc;i+=2)
        renderer.write(tris,cy,cz,span,mm,stof(argv[i]),stof(argv[i+1]));
    return 0;
} catch(const exception &e) {
    fprintf(stderr,"matrix: %s\n",e.what());
    return 2;
}
