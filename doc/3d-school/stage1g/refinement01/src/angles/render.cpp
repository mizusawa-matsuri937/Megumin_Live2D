#include <cstdio>
#include <cmath>
#include <cassert>
#include <vector>

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <png.h>
#include <turbojpeg.h>
using namespace std;
void check(bool ok) {
    if (!ok) {
        fputs("Invalid image or stream in GLB review render.\n", stderr);
        abort();
    }
}
using byte_t = unsigned char;
struct V {
    float x, y, z;
    V operator*(float s) const { return {x * s, y * s, z * s}; }
    V operator+(V b) const { return {x + b.x, y + b.y, z + b.z}; }
    V operator-(V b) const { return {x - b.x, y - b.y, z - b.z}; }
    float dot(V b) const { return x * b.x + y * b.y + z * b.z; }
    V unit() const { return *this * (1.f / sqrtf(max(1e-9f, dot(*this)))); }
};
struct N {
    int8_t x, y, z, w;
    V toV() const { return V{float(x), float(y), float(z)}.unit(); }
};
struct UV {
    float u, v;
};
struct Face {
    uint32_t a, b, c;
};
struct Frag {
    float z = -1e10f;
    uint32_t face;
    float u, v;
};
struct RGB {
    byte_t r, g, b;
};
struct Texture {
    int w, h;
    vector<V> rgb;
    void load(vector<byte_t> &blob) {
        vector<RGB> px;
        if (blob[0] == 0x89) {
            png_image im{};
            im.version = PNG_IMAGE_VERSION;
            check(png_image_begin_read_from_memory(&im, blob.data(), blob.size()));
            w = im.width;
            h = im.height;
            px.resize(w * h);
            im.format = PNG_FORMAT_RGB;
            check(png_image_finish_read(&im, nullptr, px.data(), 0, nullptr));
            png_image_free(&im);
        } else {
            auto j = tj3Init(TJINIT_DECOMPRESS);
            check(!tj3DecompressHeader(j, blob.data(), blob.size()));
            w = tj3Get(j, TJPARAM_JPEGWIDTH);
            h = tj3Get(j, TJPARAM_JPEGHEIGHT);
            px.resize(w * h);
            check(!tj3Decompress8(j, blob.data(), blob.size(), (byte_t *)px.data(), 0, TJPF_RGB));
            tj3Destroy(j);
        }
        fprintf(stderr, "Original baseColor %d × %d\n", w, h);
        float lut[256];
        for (int i = 0; i < 256; i++) {
            float v = float(i) / 255;
            lut[i] = v <= 0.04045 ? v / 12.92 : powf((v + 0.055) / 1.055, 2.4);
        }
        rgb.reserve(w * h);
        for (auto p : px)
            rgb.push_back({lut[p.r], lut[p.g], lut[p.b]});
    }
    V texel(int i, int j) const { return rgb[((j + h) % h) * w + (i + w) % w]; }
    V sample(float u, float v) const {
        float tu = (u - floorf(u)) * w - .5f, tv = (v - floorf(v)) * h - .5f;
        int i = floorf(tu), j = floorf(tv);
        float a = tu - i, b = tv - j;
        return (texel(i, j) * (1 - a) + texel(i + 1, j) * a) * (1 - b) +
               (texel(i, j + 1) * (1 - a) + texel(i + 1, j + 1) * a) * b;
    }
};
template <typename T> vector<T> load(size_t n) {
    vector<T> a(n);
    check(fread(a.data(), sizeof(T), n, stdin) == n);
    return a;
}
void write_png(string name, int w, int h, vector<RGB> &img) {
    png_image im{};
    im.version = PNG_IMAGE_VERSION;
    im.width = w;
    im.height = h;
    im.format = PNG_FORMAT_RGB;
    check(png_image_write_to_file(&im, name.c_str(), 0, img.data(), 0, nullptr));
}
int main(int argc, char **argv) {
    if (argc != 12)
        return 1;
    const bool full = string(argv[11]) == "full", bottom = string(argv[11]) == "bottom";
    // CLI arguments: filename stem, width, height, sample grid, azimuth from +Z,
    // elevation, viewport height, mesh-local target xyz, mode.
    string name = argv[1];
    int w = atoi(argv[2]), h = atoi(argv[3]), ss = atoi(argv[4]);
    float yaw = atof(argv[5]) * M_PI / 180, pitch = atof(argv[6]) * M_PI / 180;
    auto header = load<uint32_t>(3);
    auto blob = load<byte_t>(header[0]);
    Texture tex;
    tex.load(blob);
    const int nv = header[1], nf = header[2];
    auto pos = load<V>(nv);
    auto normal = load<N>(nv);
    auto uv = load<UV>(nv);
    auto fac = load<Face>(nf);
    const int W = w * ss, H = h * ss;
    const float scale = H / atof(argv[7]);
    V center{float(atof(argv[8])), float(atof(argv[9])), float(atof(argv[10]))};
    auto cam = V{sinf(yaw) * cosf(pitch), sinf(pitch), cosf(yaw) * cosf(pitch)},
         right = V{cosf(yaw), 0, -sinf(yaw)},
         up = V{-sinf(pitch) * sinf(yaw), cosf(pitch), -sinf(pitch) * cosf(yaw)};
    float xlo = 1e10f, xhi = -1e10f, ylo = xlo, yhi = xhi;
    for (auto &p : pos) {
        p = p - center;
        p = {p.dot(right) * scale + W * .5f, H * .5f - p.dot(up) * scale, p.dot(cam)};
        xlo = min(xlo, p.x);
        xhi = max(xhi, p.x);
        ylo = min(ylo, p.y);
        yhi = max(yhi, p.y);
    }
    fprintf(stderr, "%s, x extent %.1f..%.1f / %d, y %.1f..%.1f / %d\n", name.c_str(), xlo / ss,
            xhi / ss, w, ylo / ss, yhi / ss, h);
    if (full && (xlo < 1 || xhi > W - 1 || ylo < 1 || yhi > H - 1))
        abort();
    // Keep the closest front-facing triangle and its screen-space barycentric weights.
    vector<Frag> zbuf(W * H);
    for (uint32_t f = 0; f < nf; f++) {
        auto tri = fac[f];
        V a = pos[tri.a], b = pos[tri.b], c = pos[tri.c], ab = b - a, ac = c - a;
        float area = ab.x * ac.y - ab.y * ac.x;
        if (area >= -1e-9f)
            continue;
        int x0 = max(0, (int)ceilf(min({a.x, b.x, c.x}) - .5f)),
            x1 = min(W - 1, (int)floorf(max({a.x, b.x, c.x}) - .5f));
        int y0 = max(0, (int)ceilf(min({a.y, b.y, c.y}) - .5f)),
            y1 = min(H - 1, (int)floorf(max({a.y, b.y, c.y}) - .5f));
        if (x0 > x1 || y0 > y1)
            continue;
        float inv = 1 / area;
        for (int y = y0; y <= y1; y++)
            for (int x = x0; x <= x1; x++) {
                float dx = x + .5f - a.x, dy = y + .5f - a.y;
                float u = (dx * ac.y - dy * ac.x) * inv, v = (dy * ab.x - dx * ab.y) * inv;
                if (u < 0 || v < 0 || u + v > 1)
                    continue;
                float z = a.z + ab.z * u + ac.z * v;
                auto &pix = zbuf[y * W + x];
                if (z > pix.z)
                    pix = {z, f, u, v};
            }
    }
    vector<RGB> img(w * h), clay(w * h), raw(w * h);
    // Camera-relative diffuse lighting. A separate lower light reveals the underside.
    const V light = bottom ? (right * (-.25f) + up * (-.72f) + cam * .65f).unit()
                           : (right * (-.36f) + up * .52f + cam * .79f).unit();
    auto toByte = [](float a) {
        return byte_t(
            clamp(int(.5f + 255 * (a <= .0031308f ? 12.92f * a
                                                  : 1.055f * powf(max(0.f, a), 1.f / 2.4f) - .055f)),
                  0, 255));
    };
    auto toRGB = [&](V c) { return RGB{toByte(c.x), toByte(c.y), toByte(c.z)}; };
    const V bg{.879622f, .887923f, .896269f};
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            V sum{}, gsum{}, rsum{};
            for (int yy = y * ss; yy < (y + 1) * ss; yy++)
                for (int xx = x * ss; xx < (x + 1) * ss; xx++) {
                    auto p = zbuf[yy * W + xx];
                    if (p.z < -1e9f) {
                        sum = sum + bg;
                        gsum = gsum + bg;
                        rsum = rsum + bg;
                        continue;
                    }
                    auto f = fac[p.face];
                    float b = p.u, c = p.v, a = 1 - b - c;
                    V n = (normal[f.a].toV() * a + normal[f.b].toV() * b + normal[f.c].toV() * c)
                              .unit();
                    float u = uv[f.a].u * a + uv[f.b].u * b + uv[f.c].u * c;
                    float v = uv[f.a].v * a + uv[f.b].v * b + uv[f.c].v * c;
                    float ndl = max(0.f, n.dot(light));
                    auto base = tex.sample(u, v);
                    rsum = rsum + base;
                    sum = sum + base * (.56f + .44f * ndl);

                    gsum = gsum + V{.59f, .59f, .59f} * (.26f + .74f * ndl);
                }
            raw[y * w + x] = toRGB(rsum * (1.f / (ss * ss)));
            img[y * w + x] = toRGB(sum * (1.f / (ss * ss)));
            clay[y * w + x] = toRGB(gsum * (1.f / (ss * ss)));
        }
    if (!full && !bottom)
        write_png(name + "-base.png", w, h, raw);
    write_png(name + ".png", w, h, img);
    write_png(name + "-gray.png", w, h, clay);
}
