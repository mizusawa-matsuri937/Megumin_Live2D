#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <CoreText/CoreText.h>
#include <png.h>
#include <cstdio>
#include <algorithm>
#include <vector>
#include <string>
using namespace std;
using U8 = unsigned char;
struct Pixel {
    U8 r, g, b, a = 255;
};
struct Row {
    const char *path;
    NSString *title;
    int w, h;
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
void detail(const char *out, const string &comparisonDir) {
    const int border = 56, pad = 28, cap = 102, head = 162, iw = 2280;
    const vector<Row> rows = {
        {"eyes", @"双眼   ·   正面 0°", 2280, 780},
        {"jaw", @"嘴角与下巴   ·   正面 0°", 1800, 1020},
        {"jaw-low", @"下巴   ·   仰视 −25°", 1800, 1020},
        {"bottom-gray", @"下颌灰模   ·   仰视 −25°   ·   下方补光", 1800, 1020}};
    int h = head + border - pad, w = 2 * iw + pad + 2 * border;
    for (auto &row : rows)
        h += cap + row.h + pad;
    vector<Pixel> px(w * h, Pixel{255, 255, 255});
    auto cs = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    auto ctx = CGBitmapContextCreate(
        px.data(), w, h, 8, 4 * w, cs,
        (CGBitmapInfo)(kCGImageAlphaPremultipliedLast | kCGBitmapByteOrder32Big));
    auto text = labeler(ctx, h);
    text(@"04   脱帽头部   /   R1 与 R2 局部对照", 64, border, 105, true);
    text(@"同一行采用相同机位与光照", 42, w - border, 102, true, true, true);
    int y = head;
    for (auto &row : rows) {
        for (int side = 0; side < 2; side++) {
            int x = border + (iw + pad) * side + (iw - row.w) / 2;
            CGContextSetRGBFillColor(ctx, .945, .949, .953, 1);
            CGContextFillRect(ctx, CGRectMake(x, h - y - cap, row.w, cap));
            text(row.title, 42, x + 36, y + 68, true);
            text(side ? @"R2   修订" : @"R1   原件", 42, x + row.w - 36, y + 68, true, true, true);
            blit((side ? comparisonDir : string("../")) + row.path + ".png", px, w, x, y + cap, row.w,
                 row.h);
        }
        y += cap + row.h + pad;
    }
    CGContextRelease(ctx);
    CGColorSpaceRelease(cs);
    png_image op{};
    op.version = PNG_IMAGE_VERSION;
    op.width = w;
    op.height = h;
    op.format = PNG_FORMAT_RGBA;
    if (!png_image_write_to_file(&op, out, 0, px.data(), 0, nullptr))
        abort();
}

void board(const char *out, const string &folder) {
    const int border = 48, pad = 24, cap = 86, head = 144, iw = 960, ih = 1200;
    const vector<Row> rows = {
        {"front", @"正面   0°"},     {"yaw-m30", @"水平   −30°"},   {"yaw-p30", @"水平   +30°"},
        {"back", @"背面   180°"},    {"yaw-m45", @"水平   −45°"},   {"yaw-p45", @"水平   +45°"},
        {"yaw-m60", @"水平   −60°"}, {"yaw-p60", @"水平   +60°"},   {"yaw-m90", @"侧面   −90°"},
        {"yaw-p90", @"侧面   +90°"}, {"pitch-p25", @"俯视   +25°"}, {"pitch-m25", @"仰视   −25°"}};
    const int w = 2 * border + 4 * iw + 3 * pad, h = head + 3 * (cap + ih) + 2 * pad + border;
    vector<Pixel> px(w * h, Pixel{255, 255, 255});
    auto cs = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    auto ctx = CGBitmapContextCreate(
        px.data(), w, h, 8, 4 * w, cs,
        (CGBitmapInfo)(kCGImageAlphaPremultipliedLast | kCGBitmapByteOrder32Big));
    auto text = labeler(ctx, h);
    text(@"04   脱帽头部   /   R2", 60, border, 95, true);
    text(@"12 个角度   ·   正交相机   ·   同一比例", 40, w - border, 93, true, true, true);
    for (int i = 0; i < 12; i++) {
        int x = border + (iw + pad) * (i % 4), y = head + (ih + cap + pad) * (i / 4);
        CGContextSetRGBFillColor(ctx, .945, .949, .953, 1);
        CGContextFillRect(ctx, CGRectMake(x, h - y - cap, iw, cap));
        text(rows[i].title, 40, x + 34, y + 59, true);
        blit(folder + rows[i].path + ".png", px, w, x, y + cap, iw, ih);
    }
    CGContextRelease(ctx);
    CGColorSpaceRelease(cs);
    png_image op{};
    op.version = PNG_IMAGE_VERSION;
    op.width = w;
    op.height = h;
    op.format = PNG_FORMAT_RGBA;
    if (!png_image_write_to_file(&op, out, 0, px.data(), 0, nullptr))
        abort();
}

int main() {
    @autoreleasepool {
        board("board.png", "angles/");
        detail("detail.png", "");
    }
}
