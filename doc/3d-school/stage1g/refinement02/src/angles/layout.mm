#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <CoreText/CoreText.h>
#include <png.h>
#include <cstdio>
#include <algorithm>
#include <cstring>
#include <vector>
#include <string>
using namespace std;
using U8 = unsigned char;
struct Pixel {
    U8 r, g, b, a = 255;
};

void blit(const string &path, vector<Pixel> &px, int width, int x, int y, int iw, int ih) {
    png_image im{};
    im.version = PNG_IMAGE_VERSION;
    if (!png_image_begin_read_from_file(&im, path.c_str()) || im.width != iw || im.height != ih)
        abort();
    im.format = PNG_FORMAT_RGBA;
    if (!png_image_finish_read(&im, nullptr, &px[y * width + x], 4 * width, nullptr))
        abort();
    png_image_free(&im);
}
auto labeler(CGContextRef ctx, int h) {
    return [ctx, h](NSString *s, CGFloat size, int x, int y, bool bold, bool secondary = false,
                    bool alignedRight = false) {
        auto font = CTFontCreateWithName(
            bold ? CFSTR("PingFangSC-Semibold") : CFSTR("PingFangSC-Regular"), size, nullptr);
        auto color =
            secondary ? CGColorCreateSRGB(.32, .37, .40, 1) : CGColorCreateSRGB(.11, .15, .18, 1);
        NSAttributedString *str = [[NSAttributedString alloc]
            initWithString:s
                attributes:@{
                    (__bridge NSString *)kCTFontAttributeName : (__bridge id)font,
                    (__bridge NSString *)kCTForegroundColorAttributeName : (__bridge id)color
                }];
        auto line = CTLineCreateWithAttributedString((__bridge CFAttributedStringRef)str);
        double tw = CTLineGetTypographicBounds(line, nullptr, nullptr, nullptr);
        CGContextSetTextPosition(ctx, x - (alignedRight ? tw : 0), h - y);
        CTLineDraw(line, ctx);
        CFRelease(line);
        CFRelease(font);
        CGColorRelease(color);
    };
}
struct Tile {
    string path;
    int x, y, w, h;
};
static bool same(const string &a, const string &b, int w, int h) {
    vector<Pixel> x(w * h), y(w * h);
    blit(a, x, w, 0, 0, w, h);
    blit(b, y, w, 0, 0, w, h);
    return !memcmp(x.data(), y.data(), x.size() * sizeof(Pixel));
}
struct Sheet {
    int w, h, cap;
    vector<Pixel> pixels;
    vector<Tile> tiles;
    CGColorSpaceRef cs;
    CGContextRef context;
    Sheet(int width, int height, int bar, NSString *title, NSString *subtitle)
        : w(width), h(height), cap(bar), pixels(width * height, Pixel{255, 255, 255}) {
        cs = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        context = CGBitmapContextCreate(
            pixels.data(), w, h, 8, 4 * w, cs,
            (CGBitmapInfo)(kCGImageAlphaPremultipliedLast | kCGBitmapByteOrder32Big));
        auto text = labeler(context, h);
        text(title, 46, 36, 71, true);
        text(subtitle, 32, w - 36, 68, true, true, true);
    }
    ~Sheet() {
        CGContextRelease(context);
        CGColorSpaceRelease(cs);
    }
    void add(const string &file, int x, int y, int iw, int ih, NSString *title, NSString *label) {
        auto text = labeler(context, h);
        CGContextSetRGBFillColor(context, .945, .949, .953, 1);
        CGContextFillRect(context, CGRectMake(x, h - y - cap, iw, cap));
        text(title, 32, x + 26, y + 46, true);
        text(label, 32, x + iw - 26, y + 46, true, true, true);
        if (x < 0 || y < 0 || x + iw > w || y + cap + ih > h)
            abort();
        blit(file, pixels, w, x, y + cap, iw, ih);
        tiles.push_back({file, x, y + cap, iw, ih});
    }
    // Compare the written PNG against each original raster at its exact insertion point.
    void save(const char *output) {
        png_image op{};
        op.version = PNG_IMAGE_VERSION;
        op.width = w;
        op.height = h;
        op.format = PNG_FORMAT_RGBA;
        if (!png_image_write_to_file(&op, output, 0, pixels.data(), 0, nullptr))
            abort();
        vector<Pixel> result(w * h);
        blit(output, result, w, 0, 0, w, h);
        for (auto &t : tiles) {
            vector<Pixel> original(t.w * t.h);
            blit(t.path, original, t.w, 0, 0, t.w, t.h);
            for (int j = 0; j < t.h; j++)
                if (memcmp(&result[(t.y + j) * w + t.x], &original[j * t.w], sizeof(Pixel) * t.w))
                    abort();
        }
        fprintf(stderr, "%s %d x %d. %lu image regions are pixel-identical.\n", output, w, h,
                tiles.size());
    }
};
void detail() {
    const int iw = 1200, ih = 600, cap = 68, border = 36, gap = 20, head = 110;
    bool shared = same("r2/left-gray.png", "r3/left-gray.png", iw, ih) &&
                  same("r2/right-gray.png", "r3/right-gray.png", iw, ih);
    int rows = shared ? 5 : 6;
    Sheet board(2 * border + 2 * iw + gap, head + rows * (ih + cap + gap) - gap + border, cap,
                @"04   鼻尖与双颊局部对照", @"R2 与 R3   /   同机位、同光照");
    auto pair = [&](int row, const string &key, NSString *title) {
        int y = head + (cap + ih + gap) * row;
        board.add("r2/" + key + ".png", border, y, iw, ih, title, @"R2");
        board.add("r3/" + key + ".png", border + iw + gap, y, iw, ih, title, @"R3");
    };
    pair(0, "nose", @"鼻尖   ·   正面 0°");
    pair(1, "nose55", @"鼻尖   ·   水平 +55°");
    pair(2, "left", @"画面左颊与发梢   ·   水平 −13°   ·   仰视 14°");
    pair(3, "right", @"画面右颊与发梢   ·   水平 +13°   ·   仰视 14°");
    if (shared) {
        int y = head + 4 * (cap + ih + gap);
        board.add("r3/left-gray.png", border, y, iw, ih, @"画面左颊   ·   侧光灰模", @"两版相同");
        board.add("r3/right-gray.png", border + iw + gap, y, iw, ih, @"画面右颊   ·   侧光灰模",
                  @"两版相同");
    } else {
        pair(4, "left-gray", @"画面左颊   ·   侧光灰模");
        pair(5, "right-gray", @"画面右颊   ·   侧光灰模");
    }
    board.save("detail.png");
}
void angles() {
    const int left = 36, head = 110, gap = 20, cap = 68, fw = 1380, sw = 890, sh = 675,
              fh = 2 * sh + cap + gap;
    const int x = left + fw + gap;
    Sheet board(x + 2 * sw + gap + left, head + cap + fh + left, cap, @"04   脱帽头部   /   R3",
                @"正面与两侧   ·   正交相机");
    board.add("r3/front.png", left, head, fw, fh, @"正面", @"0°");
    board.add("r3/m45.png", x, head, sw, sh, @"斜侧面", @"−45°");
    board.add("r3/p45.png", x + sw + gap, head, sw, sh, @"斜侧面", @"+45°");
    board.add("r3/m80.png", x, head + cap + sh + gap, sw, sh, @"近侧面", @"−80°");
    board.add("r3/p80.png", x + sw + gap, head + cap + sh + gap, sw, sh, @"近侧面", @"+80°");
    board.save("board.png");
}
int main() {
    @autoreleasepool {
        detail();
        angles();
    }
}
