// R3 material weights. Build with clang++ -std=c++17 -O3 region_mask.cpp -lpng.
// Input: decode.mjs header and mesh stream on stdin. The embedded PNG is read only.
// Output: linear RGB8 (hair, iris with reflections, sclera). The unused weight is skin.
// In Blender read this PNG as Non-Color, with the same UVs as the base texture.
#include <cstdint>

#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <vector>
#include <algorithm>
#include <string>

#include <png.h>
using namespace std;
struct P {
    float x, y, z;
    P operator+(P b) const { return {x + b.x, y + b.y, z + b.z}; }
    P operator-(P b) const { return {x - b.x, y - b.y, z - b.z}; }
    P operator*(float s) const { return {x * s, y * s, z * s}; }
    float dot(P b) const { return x * b.x + y * b.y + z * b.z; }
    float len() const { return sqrtf(dot(*this)); }
};
struct T {
    float x, y;
};
struct F {
    uint32_t a, b, c;
};
struct RGB {
    uint8_t r, g, b;
};
template <typename R> vector<R> get(size_t n) {
    vector<R> p(n);
    if (fread(p.data(), sizeof(R), n, stdin) != n)
        abort();
    return p;
}
const int W = 4096;
vector<RGB> base;
vector<P> pts;
vector<T> tex;
vector<F> faces;

void readmesh() {
    auto h = get<uint32_t>(3);
    if (h[0] != 7402711 || h[1] != 2477769 || h[2] != 4823456)
        abort();
    auto b = get<uint8_t>(h[0]);
    png_image im{};
    im.version = PNG_IMAGE_VERSION;
    if (!png_image_begin_read_from_memory(&im, b.data(), b.size()) || im.width != W || im.height != W)
        abort();
    base.resize(W * W);
    im.format = PNG_FORMAT_RGB;
    if (!png_image_finish_read(&im, nullptr, base.data(), 0, nullptr))
        abort();
    png_image_free(&im);
    pts = get<P>(h[1]);
    get<uint32_t>(h[1]); // Skip padded normals.
    tex = get<T>(h[1]);
    faces = get<F>(h[2]);
}
struct DSU {
    vector<int> a;
    DSU(int n) : a(n, -1) {}
    int root(int i) { return a[i] < 0 ? i : a[i] = root(a[i]); }
    void join(int i, int j) {
        i = root(i);
        j = root(j);
        if (i == j)
            return;
        if (a[i] > a[j])
            swap(i, j);
        a[i] += a[j];
        a[j] = i;
    }
};
RGB color(int i) {
    auto t = tex[i];
    return base[clamp(int(t.y * W), 0, W - 1) * W + clamp(int(t.x * W), 0, W - 1)];
}
// Dark brows and lashes share colors with the hair but not its 3D connectivity.
// Join texcoord seams at coincident positions for the classification only.
vector<uint8_t> hairRegion() {
    int n = pts.size();
    vector<uint8_t> candidate(n), hair(n);
    vector<int> ids(n);
    for (int i = 0; i < n; i++) {
        ids[i] = i;
        auto c = color(i);
        candidate[i] = c.r < 185 && c.g < 146 && c.b + 8 >= c.g;
    }
    auto cmp = [](int a, int b) {
        auto p = pts[a], q = pts[b];
        if (p.x != q.x)
            return p.x < q.x;
        if (p.y != q.y)
            return p.y < q.y;
        return p.z < q.z;
    };
    sort(ids.begin(), ids.end(), cmp);
    auto largest = [&](const vector<uint8_t> &allowed) {
        DSU d(n);
        auto connect = [&](int a, int b) {
            if (allowed[a] && allowed[b])
                d.join(a, b);
        };
        for (auto f : faces) {
            connect(f.a, f.b);
            connect(f.b, f.c);
            connect(f.a, f.c);
        }
        for (int i = 1; i < n; i++)
            if (!cmp(ids[i - 1], ids[i]))
                connect(ids[i - 1], ids[i]);
        auto id = min_element(d.a.begin(), d.a.end()) - d.a.begin();
        vector<uint8_t> out(n);
        for (int i = 0; i < n; i++)
            out[i] = d.root(i) == id;
        return out;
    };
    auto core = largest(candidate);
    for (int i = 0; i < n; i++)
        candidate[i] = !core[i];
    // Keep every vertex connected to the face. Close isolated glints inside hair.
    auto skin = largest(candidate);
    for (int i = 0; i < n; i++)
        hair[i] = !skin[i];
    fprintf(stderr, "Hair %zu / %d vertices\n", size_t(count(hair.begin(), hair.end(), uint8_t(1))), n);
    return hair;
}

float smooth(float a, float b, float x) {
    float t = clamp((x - a) / (b - a), 0.f, 1.f);
    return t * t * (3 - 2 * t);
}
struct Knot {
    float u, a, b;
};
template <int K> T spanAt(const Knot (&p)[K], float u) {
    if (u <= p[0].u)
        return {p[0].a, p[0].b};
    for (int i = 1; i < K; i++)
        if (u <= p[i].u) {
            auto a = p[i - 1], b = p[i];
            float t = (u - a.u) / (b.u - a.u);
            return {a.a + (b.a - a.a) * t, a.b + (b.b - a.b) * t};
        }
    return {p[K - 1].a, p[K - 1].b};
}
// Mesh-local eye silhouettes traced in an orthographic +X view at 3000 px/unit.
// Store upper/lower lid bounds by horizontal position and iris sides by height.
// The two eyes differ slightly. The sockets and raised lash geometry are excluded.
T eyeRegion(P p, RGB color) {
    if (p.x < .139f || p.x > .231f || p.y < .536f || p.y > .614f)
        return {};
    float a = fabsf(p.z), u = 800 - 3000 * a, v = (.774f - p.y) * 3000;
    if (u < 326 || u > 627 || v < 490 || v > 704)
        return {};
    bool left = p.z > 0;
    static constexpr Knot lidL[] = {
        {331, 518, 522}, {332, 517, 543}, {335, 516, 563}, {340, 514, 585}, {344, 512, 600},
        {350, 511, 617}, {363, 507, 631}, {380, 503, 653}, {400, 499, 671}, {420, 496, 685},
        {440, 496, 693}, {460, 496, 698}, {480, 499, 700}, {500, 503, 700}, {520, 508, 698},
        {540, 514, 696}, {550, 517, 692}, {560, 521, 689}, {570, 525, 682}, {580, 530, 673},
        {590, 536, 661}, {600, 544, 645}, {610, 553, 615}, {615, 558, 597}, {618, 565, 570}};
    static constexpr Knot lidR[] = {{341, 518, 522}, {344, 517, 549}, {348, 515, 575}, {355, 512, 601},
                                    {363, 509, 620}, {380, 503, 642}, {400, 499, 662}, {420, 496, 678},
                                    {440, 496, 689}, {460, 496, 695}, {480, 499, 699}, {500, 503, 700},
                                    {520, 508, 699}, {540, 515, 697}, {550, 518, 696}, {560, 522, 694},
                                    {570, 527, 691}, {580, 532, 685}, {590, 538, 675}, {600, 545, 663},
                                    {610, 552, 645}, {620, 560, 615}, {624, 572, 589}, {625, 577, 578}};
    T edge = left ? spanAt(lidL, u) : spanAt(lidR, u);
    float xref = .229f - 2.74f * a * a;
    float depth = 1 - smooth(.005f, .009f, p.x - xref);
    float lateral = min(u - (left ? 331.f : 341.f), (left ? 617.f : 623.f) - u);
    float eye = smooth(-1.7f, 1.7f, min({v - edge.x, edge.y - v, lateral})) * depth;
    if (eye <= 0.f)
        return {};
    static constexpr Knot irisL[] = {{493, 423, 574}, {510, 422, 578}, {530, 418, 583}, {550, 416, 588},
                                     {565, 416, 589}, {585, 417, 588}, {600, 420, 587}, {620, 424, 582},
                                     {635, 430, 577}, {650, 437, 569}, {660, 445, 562}, {670, 453, 553},
                                     {680, 465, 541}, {683, 473, 532}, {685, 490, 506}};
    static constexpr Knot irisR[] = {{493, 421, 598}, {510, 414, 600}, {525, 410, 600}, {538, 410, 600},
                                     {550, 412, 599}, {565, 412, 597}, {585, 414, 597}, {600, 416, 595},
                                     {620, 420, 592}, {635, 426, 587}, {650, 434, 579}, {660, 441, 572},
                                     {670, 450, 563}, {680, 464, 549}, {683, 477, 538}, {685, 493, 514}};
    T rim = left ? spanAt(irisL, v) : spanAt(irisR, v);
    float inside = smooth(-1.6f, 1.6f, min({u - rim.x, rim.y - u, 684.5f - v}));
    // Include the lower reflected light stroke that crosses the iris edge.
    float du = u - (left ? 441.f : 568.f), dv = v - (left ? 643.f : 646.f);
    float e = dv + (left ? .44f : -.44f) * du;
    float glint = 1 - smooth(.7f, 1.2f, du * du / 245.f + e * e / 15.f);
    inside = max(inside, glint);
    // At the inner canthus and lash margins, blend away warm-colored skin.
    float outer = (1.f - smooth(356.f, 370.f, u)) * smooth(516.f, 535.f, v);
    float inner = smooth(604.f, 618.f, u);
    float warm = smooth(13.f, 34.f, float(color.r) - color.b);
    float dark = 1.f - smooth(114.f, 180.f, float(color.r));
    eye *= 1 - max(inner, outer) * max(warm, dark) * (1 - inside);
    return {eye * inside, eye * (1 - inside)};
}
void saveMask(const char *file, vector<RGB> &mask) {
    auto fp = fopen(file, "wb");
    if (!fp)
        abort();
    auto png = png_create_write_struct(PNG_LIBPNG_VER_STRING, nullptr, nullptr, nullptr);
    auto info = png_create_info_struct(png);
    if (!png || !info || setjmp(png_jmpbuf(png)))
        abort();
    png_init_io(png, fp);
    // Raw linear weights. No gamma, ICC or sRGB chunks.
    png_set_IHDR(png, info, W, W, 8, PNG_COLOR_TYPE_RGB, PNG_INTERLACE_NONE,
                 PNG_COMPRESSION_TYPE_DEFAULT, PNG_FILTER_TYPE_DEFAULT);
    png_write_info(png, info);
    for (int y = 0; y < W; y++)
        png_write_row(png, (png_bytep)&mask[y * W]);
    png_write_end(png, info);
    png_destroy_write_struct(&png, &info);
    fclose(fp);
}
struct Pixel {
    uint16_t r = 0, g = 0, b = 0, k = 0;
};
int main(int argc, char **argv) {
    if (argc != 2) {
        fputs("region_mask regions.png < r3.dat\n", stderr);
        return 1;
    }
    readmesh();

    auto hair = hairRegion();
    vector<Pixel> sum(W * W);
    const int N = 3, L = W * N;
    auto q = [](T t) -> T { return {t.x * (W * N), t.y * (W * N)}; };
    for (auto f : faces) {
        T a = q(tex[f.a]), b = q(tex[f.b]), c = q(tex[f.c]);
        float x1 = b.x - a.x, y1 = b.y - a.y, x2 = c.x - a.x, y2 = c.y - a.y, det = x1 * y2 - x2 * y1;
        if (fabsf(det) < 1e-9f)
            continue;
        int xmin = max(0, (int)ceilf(min({a.x, b.x, c.x}) - .5f)),
            xmax = min(L - 1, (int)floorf(max({a.x, b.x, c.x}) - .5f));
        int ymin = max(0, (int)ceilf(min({a.y, b.y, c.y}) - .5f)),
            ymax = min(L - 1, (int)floorf(max({a.y, b.y, c.y}) - .5f));
        float inv = 1 / det;
        bool allhair = hair[f.a] && hair[f.b] && hair[f.c];
        for (int y = ymin; y <= ymax; y++)
            for (int x = xmin; x <= xmax; x++) {
                float xx = x + .5f - a.x, yy = y + .5f - a.y;
                float beta = (xx * y2 - yy * x2) * inv, gamma = (x1 * yy - y1 * xx) * inv,
                      alpha = 1 - beta - gamma;
                if (min({alpha, beta, gamma}) < 0.f)
                    continue;
                auto &dst = sum[(y / N) * W + x / N];
                if (dst.k >= 32)
                    continue;
                dst.k++;
                if (allhair) {
                    dst.r += 255;
                    continue;
                }
                float h = smooth(.03f, .97f, alpha * hair[f.a] + beta * hair[f.b] + gamma * hair[f.c]);
                auto p = pts[f.a] * alpha + pts[f.b] * beta + pts[f.c] * gamma;
                T eye = eyeRegion(p, base[(y / N) * W + x / N]);
                dst.r += roundf(255 * h);
                dst.g += roundf((255 - 255 * h) * eye.x);
                dst.b += roundf((255 - 255 * h) * eye.y);
            }
    }
    vector<RGB> result(W * W);
    vector<int> owner(W * W, -1), front;
    for (int i = 0; i < W * W; i++) {
        auto [r, g, b, k] = sum[i];
        if (!k)
            continue;
        int red = (r + k / 2) / k, green = min((g + k / 2) / k, 255 - red),
            blue = min((b + k / 2) / k, 255 - red - green);
        result[i] = {(uint8_t)red, (uint8_t)green, (uint8_t)blue};
        owner[i] = i;
        if (k < N * N)
            front.push_back(i);
    }
    for (int i = 0; i < W * W; i++)
        if (sum[i].k >= N * N) {
            int x = i % W, y = i / W;
            if ((x && owner[i - 1] < 0) || (y && owner[i - W] < 0) || (x < W - 1 && owner[i + 1] < 0) ||
                (y < W - 1 && owner[i + W] < 0))
                front.push_back(i);
        }
    // Extend into unused UV texels without overwriting any covered texel.
    // Each frontier pixel inherits from the closest source, with ties deterministic.
    for (int ring = 0; ring < 12 && !front.empty(); ring++) {
        vector<int> next;
        for (int i : front) {
            int x = i % W, y = i / W, src = owner[i];
            for (int v = max(0, y - 1); v <= min(y + 1, W - 1); v++)
                for (int u = max(0, x - 1); u <= min(x + 1, W - 1); u++) {
                    int j = v * W + u, prev = owner[j];
                    if (sum[j].k)
                        continue;
                    auto d = [&](int idx) {
                        int dx = idx % W - u, dy = idx / W - v;
                        return dx * dx + dy * dy;
                    };
                    if (prev < 0) {
                        next.push_back(j);
                        owner[j] = src;
                    } else if (d(src) < d(prev))
                        owner[j] = src;
                }
        }
        front.swap(next);
    }
    int r = 0, g = 0, b = 0, covered = 0;
    for (int i = 0; i < W * W; i++)
        if (owner[i] >= 0) {
            if (owner[i] != i)
                result[i] = result[owner[i]];
            else {
                covered++;
                auto c = result[i];
                r += c.r > 127;
                g += c.g > 127;
                b += c.b > 127;
            }
        }
    fprintf(stderr, "covered %d, dominant R=%d G=%d B=%d\n", covered, r, g, b);
    saveMask(argv[1], result);
}
