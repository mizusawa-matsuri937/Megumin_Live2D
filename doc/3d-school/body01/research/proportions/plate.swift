// Run from this directory with swift plate.swift. No file other than
// official_measurements.png is written. The illustration is embedded in full.
import AppKit
import CoreText
import ImageIO

let folder = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
let root = (0..<5).reduce(folder) { url, _ in url.deletingLastPathComponent() }
let input = root.appendingPathComponent("Megumin_3D_Reference/00_live2d_originals/live2d_fullbody_front.png")
let output = folder.appendingPathComponent("official_measurements.png")
let live2D = CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(input as CFURL, nil)!, 0, nil)!
precondition(live2D.width == 247 && live2D.height == 567)

let W: CGFloat = 1801, H: CGFloat = 2200
let space = CGColorSpace(name: CGColorSpace.sRGB)!
let g = CGContext(data: nil, width: Int(W), height: Int(H), bitsPerComponent: 8,
                  bytesPerRow: 0, space: space,
                  bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
func color(_ v: Int) -> CGColor {
    let f = { (n: Int) in CGFloat((v >> n) & 255) / 255 }
    return CGColor(colorSpace: space, components: [f(16), f(8), f(0), 1])!
}
let paper = color(0xF7F9FB), ink = color(0x163047), muted = color(0x52687A)
let wine = color(0x922E4D), teal = color(0x176D6C), hairline = color(0xC9D6DF)
let reg = "PingFangSC-Regular", medium = "PingFangSC-Medium", semi = "PingFangSC-Semibold"
let mono = "Menlo-Regular"

func txt(_ s: String, _ x: CGFloat, _ y: CGFloat, _ size: CGFloat, _ face: String,
         _ fill: CGColor, _ alignment: CGFloat = 0, maxWidth: CGFloat = 1700) {
    let font = CTFontCreateWithName(face as CFString, size, nil)
    let attrib: [NSAttributedString.Key: Any] = [
        NSAttributedString.Key(kCTFontAttributeName as String): font,
        NSAttributedString.Key(kCTForegroundColorAttributeName as String): fill
    ]
    let line = CTLineCreateWithAttributedString(NSAttributedString(string: s, attributes: attrib))
    var asc: CGFloat = 0, desc: CGFloat = 0
    let w = CGFloat(CTLineGetTypographicBounds(line, &asc, &desc, nil))
    precondition(w <= maxWidth, "Too wide: \(s) (\(w) / \(maxWidth))")
    g.textMatrix = .identity
    g.textPosition = CGPoint(x: x - w * alignment, y: H - y - (asc - desc)*0.5)
    CTLineDraw(line, g)
}
func line(_ x1: CGFloat, _ y1: CGFloat, _ x2: CGFloat, _ y2: CGFloat,
          _ c: CGColor, _ weight: CGFloat = 2, dashed: Bool = false) {
    g.saveGState()
    g.setStrokeColor(c)
    g.setLineWidth(weight)
    if dashed { g.setLineDash(phase: 0, lengths: [10, 8]) }
    g.move(to: CGPoint(x: x1, y: H-y1))
    g.addLine(to: CGPoint(x: x2, y: H-y2))
    g.strokePath()
    g.restoreGState()
}
func dot(_ x: CGFloat, _ y: CGFloat, _ c: CGColor, hollow: Bool = false) {
    let r: CGFloat = hollow ? 6 : 5
    let rect = CGRect(x: x-r, y: H-y-r, width: r*2, height: r*2)
    g.setFillColor(hollow ? paper : c)
    g.fillEllipse(in: rect)
    g.setStrokeColor(c)
    g.setLineWidth(2.5)
    g.strokeEllipse(in: rect)
}
func legend(_ x: CGFloat, _ y: CGFloat, _ text: String, guess: Bool = false) {
    let c = guess ? wine : teal
    line(x, y, x + 57, y, c, 2.5, dashed: guess)
    dot(x + 57, y, c, hollow: guess)
    txt(text, x + 76, y, 24, medium, c)
}
let scale: CGFloat = 3, sourceX: CGFloat = 530, sourceY: CGFloat = 274
let sourceW: CGFloat = CGFloat(live2D.width)*scale
let sourceH: CGFloat = CGFloat(live2D.height)*scale
func pos(_ y: CGFloat) -> CGFloat { sourceY + scale * (y + 0.5) }
let crown: CGFloat = 47.04, chin: CGFloat = 135.04, floorY: CGFloat = 542.5
func heads(_ y: CGFloat) -> String { String(format: "%.2f", Double((y-crown)/(chin-crown))) }
enum Side { case left, right }
func callout(_ side: Side, _ y: CGFloat, _ name: String, _ px: String,
             guess: Bool = false, height: String? = nil) {
    let isLeft = side == .left
    let tx: CGFloat = isLeft ? 378 : W - 378
    let anchor: CGFloat = isLeft ? sourceX-14 : sourceX+sourceW+14
    let inner: CGFloat = isLeft ? tx+23 : tx-23
    let align: CGFloat = isLeft ? 1 : 0
    let yy = pos(y)
    let c = guess ? wine : teal
    line(inner, yy, anchor, yy, c, 2.5, dashed: guess)
    dot(anchor, yy, c, hollow: guess)
    txt(name, tx, yy-19, 32, semi, guess ? wine : ink, align, maxWidth: 325)
    let h = height ?? (heads(y) + " H")
    let sub = "y " + px + " px" + (h.isEmpty ? "" : "  ·  " + h)
    txt(sub, tx, yy+24, 23, mono, guess ? wine : teal, align, maxWidth: 335)
}

g.setFillColor(paper)
g.fill(CGRect(x: 0, y: 0, width: W, height: H))
line(75, 50, 130, 50, wine, 6)
txt("身体研究   /   阶段 A", 151, 50, 26, semi, wine)
txt("红魔校服  /  原画量测", 72, 119, 58, semi, ink)
txt("5.63 H", W-74, 85, 68, semi, wine, 1)
txt("脱帽含靴   ·   推算范围 5.53–5.79 H", W-75, 152, 26, medium, muted, 1)
legend(77, 203, "原画可见")
legend(295, 203, "推断位置", guess: true)
txt("y 从原图顶边向下计，H 从推算发顶向下计", 562, 203, 24, reg, muted)
txt("Live2D   /   247 × 567 px", W-76, 203, 24, medium, muted, 1)
line(75, 241, W-75, 241, hairline)

callout(.left, 9.5, "帽顶（不计入）", "9–10", height: "")
callout(.right, crown, "脱帽发顶", "47", guess: true)
line(449, pos(crown), 516, pos(crown), wine, 2.5, dashed: true)
dot(516, pos(crown), wine, hollow: true)
line(449, pos(crown), 449, pos(chin), wine, 2, dashed: true)
line(413, pos((crown+chin)/2), 449, pos((crown+chin)/2), wine)
txt("1 H ≈ 88 px", 378, pos((crown+chin)/2)-18, 34, semi, wine, 1)
txt("D02 发顶至颏底", 378, pos((crown+chin)/2)+24, 24, medium, muted, 1)
callout(.right, 104.2, "双瞳中点", "104")
callout(.left, chin, "下颏", "135.04")
callout(.right, 150.5, "粉色衣肩上缘", "149–152")
callout(.left, 180, "胸前圆扣", "180")
callout(.right, 222.5, "外衣收腰处", "220–225", guess: true)
callout(.left, 248.5, "腰带扣中心", "248–249")
callout(.right, 309.5, "下摆棕边", "307–312")
callout(.left, 336.5, "袜口 / 缠带起线", "335–338")
callout(.right, 385, "膝关节中心", "385±6", guess: true)
callout(.left, 422, "靴口侧峰", "422")
callout(.right, 439.5, "里衬中央下沿", "439–440")
callout(.left, 475.5, "后摆两侧尖端", "475–476")
callout(.right, floorY, "靴底", "542.5")

// The illustration is drawn last to keep all annotation strictly outside it.
g.interpolationQuality = .high
g.draw(live2D, in: CGRect(x: sourceX, y: H-sourceY-sourceH, width: sourceW, height: sourceH))

line(75, 2012, W-75, 2012, hairline)
txt("画左  ·  角色右腿", 78, 2070, 28, semi, ink)
txt("白色缠带", 78, 2122, 30, semi, teal)
txt("全身图靴头中心距", W/2, 2070, 28, semi, ink, 0.5)
txt("58 px  ≈  0.66 H", W/2, 2122, 30, medium, teal, 0.5)
txt("画右  ·  角色左腿", W-78, 2070, 28, semi, ink, 1)
txt("黑色长袜", W-78, 2122, 30, semi, teal, 1)

let image = g.makeImage()!
let destination = CGImageDestinationCreateWithURL(output as CFURL, "public.png" as CFString, 1, nil)!
CGImageDestinationAddImage(destination, image, nil)
precondition(CGImageDestinationFinalize(destination))
print("Wrote \(output.lastPathComponent) (\(image.width) × \(image.height))")
