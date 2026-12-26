// Run after both full-resolution render sets are complete:
// swift art/plates.swift
// The optional arguments upper, details, angles select individual plates.
import AppKit
import CoreText
import ImageIO

let art = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
let root = (0..<5).reduce(art) { url, _ in url.deletingLastPathComponent() }
let original = root.appendingPathComponent("Megumin_3D_Reference/00_live2d_originals/live2d_halfbody_front.png")
let review = art.deletingLastPathComponent().appendingPathComponent("review")
let space = CGColorSpace(name: CGColorSpace.sRGB)!
let paper = 0xF7F9FB, navy = 0x162F43, slate = 0x4C6579, berry = 0x902E4A
let teal = 0x136A6D, border = 0xC9D6DF

func color(_ value: Int) -> CGColor {
    let channels = [16, 8, 0].map { CGFloat((value >> $0) & 255) / 255 }
    return CGColor(colorSpace: space, components: channels + [1])!
}

func load(_ url: URL, _ width: Int, _ height: Int) -> CGImage {
    guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
          let frame = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
        fatalError("无法读取 " + url.path)
    }
    precondition(frame.width == width && frame.height == height,
                 "请检查原图分辨率 " + url.path)
    return frame
}
func shot(_ group: String, _ name: String, _ w: Int = 1320, _ h: Int = 1160) -> CGImage {
    load(review.appendingPathComponent(group + "/" + name + ".png"), w, h)
}

struct Plate {
    let width: Int, height: Int, g: CGContext
    init(_ w: Int, _ h: Int) {
        width = w
        height = h
        g = CGContext(data:nil, width:w, height:h, bitsPerComponent:8, bytesPerRow:0,
                      space:space, bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
        rect(0, 0, w, h, paper)
    }
    func rect(_ x: Int, _ y: Int, _ w: Int, _ h: Int, _ c: Int) {
        g.setFillColor(color(c))
        g.fill(CGRect(x:x, y:height-y-h, width:w, height:h))
    }
    @discardableResult
    func label(_ value: String, _ x: Int, _ y: Int, _ size: Int, _ c: Int, _ limit: Int,
               bold: Bool = false, end: Bool = false) -> CGFloat {
        let name = bold ? "PingFangSC-Semibold" : "PingFangSC-Medium"
        let font = CTFontCreateWithName(name as CFString, CGFloat(size), nil)
        let attr: [NSAttributedString.Key:Any] = [
            NSAttributedString.Key(kCTFontAttributeName as String): font,
            NSAttributedString.Key(kCTForegroundColorAttributeName as String): color(c)
        ]
        let line = CTLineCreateWithAttributedString(NSAttributedString(string:value,attributes:attr))
        var a: CGFloat = 0, d: CGFloat = 0
        let len = CGFloat(CTLineGetTypographicBounds(line, &a, &d, nil))
        let px = CGFloat(x) - (end ? len : 0)
        precondition(len <= CGFloat(limit) && px >= 0 && px+len < CGFloat(width) &&
                     CGFloat(y) > (a+d)/2 && CGFloat(height-y) > (a+d)/2, value)
        g.textMatrix = .identity
        g.textPosition = CGPoint(x:px, y:CGFloat(height-y)-(a-d)/2)
        CTLineDraw(line, g)
        return len
    }
    func heading(_ title: String, _ note: String) {
        rect(56, 48, 11, 85, berry)
        let tw = label(title, 103, 90, 68, navy, width-216, bold:true)
        label(note, width-56, 96, 38, slate, width-231-Int(tw.rounded(.up)), end:true)
        rect(56, 177, width-112, 3, border)
    }
    // The image area is never used for text or arrows. Only the official
    // half-body reference is excerpted. Entire rendered frames are embedded.
    func draw(_ im: CGImage, _ x: Int, _ top: Int, _ w: Int, nearest: Bool = false) {
        let h = CGFloat(im.height)*CGFloat(w)/CGFloat(im.width)
        precondition(x >= 0 && x+w <= width && top >= 0 && CGFloat(top)+h <= CGFloat(height))
        g.interpolationQuality = nearest || im.width == w ? .none : .high
        g.draw(im, in:CGRect(x:CGFloat(x), y:CGFloat(height-top)-h, width:CGFloat(w), height:h))
    }
    func save(_ name: String) {
        let url = art.appendingPathComponent(name+".png")
        let output = NSMutableData()
        let writer = CGImageDestinationCreateWithData(output, "public.png" as CFString, 1, nil)!
        CGImageDestinationAddImage(writer, g.makeImage()!, nil)
        precondition(CGImageDestinationFinalize(writer))
        try! (output as Data).write(to:url,options:.atomic)
        print(url.lastPathComponent, width, height, output.length)
    }
}

func upper() {
    let p = Plate(4148, 1616)
    p.heading("红魔校服    /    上身正面对照", "官方 Live2D 原画与 Blender 实际渲染")
    let ref = load(original, 345, 600).cropping(to:CGRect(x:56,y:186,width:220,height:194))!
    let items = [
        ("官方 Live2D", "原画局部放大 6 倍", teal, ref),
        ("C2-4    上身精修前", "正交相机  ·  中性 A-Pose", navy, shot("before","front")),
        ("C2-5    上身精修后", "正交相机  ·  中性 A-Pose", berry, shot("after","front"))
    ]
    for (col, it) in items.enumerated() {
        let x = 56 + col*1358
        p.label(it.0, x, 237, 49, it.2, 718, bold:true)
        p.label(it.1, x+1320, 241, 36, slate, 560, end:true)
        p.draw(it.3, x, col == 0 ? 294 : 296, 1320, nearest:true)
    }
    p.rect(56, 1490, p.width-112, 2, border)
    p.label("原画中角色单手叉腰，肩线与腰带略有倾斜。两版模型的机位、灯光和取景范围相同。", 56, 1552, 39, slate, 2470)
    p.label("重点对照领带结、披肩折边、金扣与领带尖端的斜纹", p.width-56, 1552, 39, navy, 1420, bold:true, end:true)
    p.save("01_upper")
}

func details() {
    let cuts = [
        ("knot", 1220, 980, "翻领与领结", "领尖、结头与带身衔接"),
        ("clasp", 1340, 1000, "圆扣与垂带", "金属拱面、扣缘和垂带起点"),
        ("braid", 1410, 970, "披肩与编绳", "外翻折边与绳节交叠"),
        ("tip", 1190, 1000, "领带与双尾", "末段橙纹、尾端 V 口和层间距离")
    ]
    let column = 956, step = column+26
    let heights = cuts.map { ($0.2 * column + $0.1 - 1) / $0.1 }
    let p = Plate(112 + 3*column + 52, 278 + 4*86 + heights.reduce(0,+) + 94)
    p.heading("红魔校服    /    上身细节", "每行同一机位    ·    Blender 实渲")
    let columns = [("C2-4    原版材质",navy), ("C2-5    精修材质",berry), ("C2-5    白模",teal)]
    for (i,col) in columns.enumerated() {
        let x = 56 + i*step
        p.label(col.0,x,230,44,col.1,column,bold:true)
        p.rect(x,273,column,5,col.1)
    }
    var y = 278
    for (index, cut) in cuts.enumerated() {
        p.label("0\(index+1)    "+cut.3,56,y+43,36,navy,850,bold:true)
        p.label(cut.4,p.width-56,y+43,32,slate,1170,end:true)
        y += 86
        for (c, group) in ["before","after","after"].enumerated() {
            let key = cut.0 + (c == 2 ? "_clay" : "")
            p.draw(shot(group,key,cut.1,cut.2),56+c*step,y,column)
        }
        y += heights[index]
    }
    p.label("白模采用同一精修网格与统一灰色材质，可独立检查轮廓、厚度和遮挡。",56,y+45,32,slate,p.width-112)
    p.save("02_details")
}

func angles() {
    let views = [
        ("m45","角色右前 45°"), ("p45","角色左前 45°"),
        ("m90","角色右侧 90°"), ("p90","角色左侧 90°"),
        ("back","背面"), ("top","右前俯视 32°")
    ]
    // 1320 x 1160 reduced to 825 x 725 with no change in aspect ratio.
    let p = Plate(3532, 180+3*(96+725)+106)
    p.heading("红魔校服    /    转角对照", "每组左为 C2-4，右为 C2-5    ·    Blender 实渲")
    p.rect(1765,210,2,p.height-303,border)
    for (i,item) in views.enumerated() {
        let x = i%2 == 0 ? 56 : 1806
        let y = 180 + i/2 * (96+725)
        p.label(item.1,x,y+48,41,navy,975,bold:true)
        p.label("C2-4",x+825,y+48,32,slate,203,end:true)
        p.label("C2-5",x+845,y+48,32,berry,203,bold:true)
        for (j, group) in ["before","after"].enumerated() {
            p.draw(shot(group,item.0),x+j*845,y+96,825)
        }
    }
    p.label("左右按角色自身区分。每对实渲使用相同灯光与相机，便于比较领口轮廓、披肩起伏及胸前各层的距离。",56,p.height-53,34,slate,p.width-112)
    p.save("03_angles")
}

let choices: [(String, () -> Void)] = [("upper",upper),("details",details),("angles",angles)]
let args = Set(CommandLine.arguments.dropFirst())
precondition(args.isSubset(of: Set(choices.map { $0.0 })), "可选 upper、details 或 angles")
for (key, make) in choices where args.isEmpty || args.contains(key) {
    autoreleasepool { make() }
}
