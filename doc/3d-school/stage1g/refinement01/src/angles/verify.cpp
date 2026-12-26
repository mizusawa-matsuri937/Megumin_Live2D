#include <png.h>
#include <string>
#include <vector>
#include <cassert>
#include <cstring>
#include <cstdio>
using namespace std;
void check(bool ok) {
    if (!ok) {
        fputs("Review PNG validation failed.\n", stderr);
        abort();
    }
}
vector<unsigned char> load(string f, int w, int h) {
    png_image im{};
    im.version = PNG_IMAGE_VERSION;
    check(png_image_begin_read_from_file(&im, f.c_str()));
    check(im.width == w && im.height == h);
    im.format = PNG_FORMAT_RGB;
    vector<unsigned char> p(w * h * 3);
    check(png_image_finish_read(&im, nullptr, p.data(), 0, nullptr));
    png_image_free(&im);
    return p;
}
void verify(const vector<unsigned char> &board, int w, int x, int y, string raw, int iw, int ih) {
    auto img = load(raw + ".png", iw, ih);
    for (int j = 0; j < ih; j++)
        check(!memcmp(&board[3 * ((j + y) * w + x)], &img[j * iw * 3], iw * 3));
}
int main() {
    const vector<string> angleNames = {"front",   "yaw-m30", "yaw-p30",   "back",
                                       "yaw-m45", "yaw-p45", "yaw-m60",   "yaw-p60",
                                       "yaw-m90", "yaw-p90", "pitch-p25", "pitch-m25"};
    const vector<string> detailNames = {"eyes", "jaw", "jaw-low", "bottom-gray"};
    string dir = "angles/";
    auto board = load("board.png", 4008, 4098);
    for (int i = 0; i < 12; i++) {
        verify(board, 4008, 48 + (960 + 24) * (i % 4), 144 + 86 + (1200 + 86 + 24) * (i / 4),
               dir + angleNames[i], 960, 1200);
        auto gray = load(dir + angleNames[i] + "-gray.png", 960, 1200);
    }
    auto detail = load("detail.png", 4700, 4550);
    int y = 162;
    for (int i = 0; i < 4; i++) {
        int iw = i == 0 ? 2280 : 1800, ih = i == 0 ? 780 : 1020;
        for (int side = 0; side <= 1; side++) {
            auto path = string(!side ? "../" : "") + detailNames[i];
            verify(detail, 4700, 56 + 2308 * side + (2280 - iw) / 2, y + 102, path, iw, ih);
        }
        y += ih + 102 + 28;
    }
    puts("4008 x 4098 and 4700 x 4550 validated, all 20 placed regions pixel-identical, all 12 "
         "corresponding gray renders decoded.");
}
