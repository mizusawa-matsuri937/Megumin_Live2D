// swift src/plates.swift
// Full-frame contact sheets. Each input is drawn at native resolution.
import AppKit
import CoreText
import ImageIO

let root = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
let review = root.appendingPathComponent("review")
let current = review.appendingPathComponent("renders")
let previous = root.deletingLastPathComponent().appendingPathComponent("stageC/review/C01")
let space = CGColorSpace(name: CGColorSpace.sRGB)!

func ink(_ n: Int) -> CGColor {
    let rgb = [16, 8, 0].map { CGFloat((n >> $0) & 255) / 255 }
    return CGColor(colorSpace: space, components: rgb + [1])!
}
let paper = ink(0xF7F9FB), blue = ink(0x162F43), slate = ink(0x4C6579)
let accent = ink(0x902E4A), line = ink(0xC9D6DF)

struct Tile {
    let label: String
    let image: CGImage
    let color: CGColor

    init(_ directory: URL, _ name: String, _ label: String, _ color: CGColor = blue) {
        let path = directory.appendingPathComponent(name + ".png")
        guard let source = CGImageSourceCreateWithURL(path as CFURL, nil),
              let picture = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            fatalError("无法读取 " + path.path)
        }
        self.label = label
        self.image = picture
        self.color = color
    }
}

func plate(_ name: String, _ title: String, _ note: String, _ footer: String, _ rows: [[Tile]]) {
    precondition(!rows.isEmpty)
    for row in rows {
        precondition(row.count == 2 && row[0].image.width == row[1].image.width &&
                     row[0].image.height == row[1].image.height, "同一行应使用相同分辨率")
    }
    let margin = 40, gutter = 40
    let cell = rows.map { $0[0].image.width }.max()!
    let w = 2 * margin + 2 * cell + gutter
    let h = 132 + rows.reduce(0) { $0 + 88 + $1[0].image.height } + 88
    let g = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                      space: space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    g.interpolationQuality = .none
    g.setFillColor(paper)
    g.fill(CGRect(x: 0, y: 0, width: w, height: h))
    func label(_ value: String, _ x: Int, _ y: Int, _ size: CGFloat, _ color: CGColor,
               _ bold: Bool, _ alignRight: Bool, _ limit: Int) -> CGFloat {
        let family = bold ? "PingFangSC-Semibold" : "PingFangSC-Medium"
        let font = CTFontCreateWithName(family as CFString, size, nil)
        let attributes: [NSAttributedString.Key: Any] = [
            NSAttributedString.Key(kCTFontAttributeName as String): font,
            NSAttributedString.Key(kCTForegroundColorAttributeName as String): color
        ]
        let text = CTLineCreateWithAttributedString(NSAttributedString(string: value, attributes: attributes))
        var asc: CGFloat = 0, desc: CGFloat = 0
        let length = CGFloat(CTLineGetTypographicBounds(text, &asc, &desc, nil))
        let x0 = CGFloat(x) - (alignRight ? length : 0)
        precondition(length <= CGFloat(limit) && x0 >= 0 && x0 + length < CGFloat(w), value)
        g.textMatrix = .identity
        g.textPosition = CGPoint(x: x0, y: CGFloat(h - y) - (asc - desc) / 2)
        CTLineDraw(text, g)
        return length
    }
    g.setFillColor(accent)
    g.fill(CGRect(x: margin, y: h - 100, width: 8, height: 60))
    let tw = label(title, 77, 70, 54, blue, true, false, w - 117)
    _ = label(note, w - margin, 75, 30, slate, false, true, w - 157 - Int(tw.rounded(.up)))
    g.setFillColor(line)
    g.fill(CGRect(x: margin, y: h - 132, width: w - 2 * margin, height: 2))
    var top = 132
    for row in rows {
        for (column, tile) in row.enumerated() {
            let iw = tile.image.width, ih = tile.image.height
            let x = margin + column * (cell + gutter) + (cell - iw) / 2
            _ = label(tile.label, x, top + 46, 33, tile.color, true, false, iw)
            g.draw(tile.image, in: CGRect(x: x, y: h - top - 88 - ih, width: iw, height: ih))
        }
        top += 88 + row[0].image.height
    }
    precondition(top == h - 88)
    _ = label(footer, margin, top + 42, 27, slate, false, false, w - 2 * margin)
    let output = review.appendingPathComponent(name + ".png")
    let dest = CGImageDestinationCreateWithURL(output as CFURL, "public.png" as CFString, 1, nil)!
    CGImageDestinationAddImage(dest, g.makeImage()!, nil)
    precondition(CGImageDestinationFinalize(dest))
    print(name, w, h)
}

let sides = [("R", "角色右手"), ("L", "角色左手")]
func hands(_ file: String, _ key: String, _ title: String, _ note: String) {
    plate(file, title, "同机位   /   同尺度   /   Blender 实渲", note, sides.map { side, who in
        [Tile(previous, key + side, "C01    原版    ·    " + who),
         Tile(current, key + side, "C2-4    H02-S 与独立手套    ·    " + who, accent)]
    })
}
hands("01_hands", "hand", "双手对照    /    手背",
      "左右按角色自身标注。请对照指尖轮廓、短甲、手套指口与腕背开口。")
hands("02_palms", "palm", "双手对照    /    掌面",
      "左右按角色自身标注。请对照指腹、拇指根、掌面与手套收边。")
plate("03_cuffs", "C2-4    手腕与袖口", "H02-S   /   独立手套   /   Blender 实渲",
      "上排看腕背开口与袖缘，下排从袖口向内看前臂与酒红色袖里。", [
    sides.map { side, who in Tile(current, "cuff" + side, who + "    ·    腕背与袖缘") },
    sides.map { side, who in Tile(current, "interior" + side, who + "    ·    袖筒内侧") }
])
plate("04_overview", "无头身体    /    正面对照", "身体比例不变   ·   同机位 Blender 实渲",
      "两版保持相同站姿与取景。请对照双手的大小、露指长度及手套与宽袖的颜色。", [
    [Tile(previous, "front", "C01    原版"),
     Tile(current, "front", "C2-4    H02-S 与独立手套", accent)]
])
