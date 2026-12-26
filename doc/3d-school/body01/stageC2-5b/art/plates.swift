// swift plates.swift [belt legs body]
// --proof prints a reduced PNG of the layout to stdout, with only C25 imagery.
import AppKit
import CoreText
import ImageIO

let args = Set(CommandLine.arguments.dropFirst())
let proof = args.contains("--proof")
let version = proof ? "C25   ·   样张" : "C25B"
let rightSet = proof ? "before" : "after"
let art = URL(fileURLWithPath:#filePath).deletingLastPathComponent()
let root = (0..<5).reduce(art) { url, _ in url.deletingLastPathComponent() }
let source = root.appendingPathComponent("Megumin_3D_Reference/00_live2d_originals")
let review = art.deletingLastPathComponent().appendingPathComponent("review")
let sizes = ["belt":(1592,832), "buckle":(1450,970), "legs":(918,1590),
             "overall":(890,1660), "back":(890,1660)]
let space = CGColorSpace(name: CGColorSpace.sRGB)!
let paper = 0xF7F9FB, navy = 0x162F43, slate = 0x4C6579, berry = 0x902E4A
let teal = 0x136A6D, border = 0xC9D6DF

func color(_ value: Int) -> CGColor {
    let channels = [16, 8, 0].map { CGFloat((value >> $0) & 255) / 255 }
    return CGColor(colorSpace:space,components:channels+[1])!
}
func load(_ url:URL, _ w:Int, _ h:Int) -> CGImage {
    guard let src=CGImageSourceCreateWithURL(url as CFURL,nil),
          let img=CGImageSourceCreateImageAtIndex(src,0,nil) else {
        fatalError("缺少图像 " + url.path)
    }
    precondition(img.width == w && img.height == h, "图像尺寸与相机记录不符 " + url.path)
    return img
}
func render(_ set:String, _ view:String) -> CGImage {
    let size=sizes[view]!
    return load(review.appendingPathComponent(set+"/"+view+".png"),size.0,size.1)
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
    func heading(_ title:String, _ note:String) {
        rect(56,41,10,78,berry)
        let len=label(title,98,81,60,navy,width-216,bold:true)
        let right = proof ? "仅作排版测试    ·    画面均为 C25 实渲与原画" : note
        label(right,width-56,84,36,slate,width-230-Int(ceil(len)),end:true)
        rect(56,157,width-112,2,border)
    }
    func column(_ title:String, _ detail:String, _ c:Int, _ x:Int, _ y:Int, _ w:Int) {
        let len=label(title,x,y,42,c,w,bold:true)
        if !detail.isEmpty {
            label(detail,x+w,y+3,32,slate,w-Int(ceil(len))-16,end:true)
        }
    }
    // Rendered frames are drawn once, at their native size. Only 2D originals
    // are cropped or enlarged for comparison. There are no image overlays.
    func put(_ img:CGImage, _ x:Int, _ top:Int, referenceWidth:Int? = nil) {
        let w = referenceWidth ?? img.width
        let h = CGFloat(img.height)*CGFloat(w)/CGFloat(img.width)
        precondition(x>=0 && x+w<=width && top>=0 && CGFloat(top)+h<=CGFloat(height))
        g.saveGState()
        // Avoid subpixel compositing at the lower edge of the enlarged leg reference.
        g.setShouldAntialias(false)
        g.interpolationQuality = .none
        g.draw(img,in:CGRect(x:CGFloat(x),y:CGFloat(height-top)-h,width:CGFloat(w),height:h))
        g.restoreGState()
    }
    func frame(_ set:String, _ view:String, _ x:Int, _ y:Int) {
        put(render(set,view),x,y)
    }
    func foot(_ left:String, _ right:String) {
        rect(56,height-114,width-112,2,border)
        let len=label(left,56,height-60,34,navy,width-112,bold:true)
        label(right,width-56,height-60,32,slate,width-170-Int(ceil(len)),end:true)
    }
    func save(_ name:String) {
        var img = g.makeImage()!
        if proof {
            let small = Plate(900,Int((CGFloat(height)*900/CGFloat(width)).rounded()))
            small.g.interpolationQuality = .high
            small.g.draw(img,in:CGRect(x:0,y:0,width:small.width,height:small.height))
            img = small.g.makeImage()!
        }
        let bytes=NSMutableData()
        let writer=CGImageDestinationCreateWithData(bytes,"public.png" as CFString,1,nil)!
        CGImageDestinationAddImage(writer,img,nil)
        precondition(CGImageDestinationFinalize(writer))
        if proof {
            FileHandle.standardOutput.write(bytes as Data)
        } else {
            try! (bytes as Data).write(to:art.appendingPathComponent(name+".png"),options:.atomic)
            print(name,width,height,bytes.length)
        }
    }
}

func belt() {
    let p=Plate(3336,2894)
    p.heading("红魔校服    /    腰带与银扣","Blender 实渲    ·    每行左右两图使用同一机位")
    for (i,set) in ["before",rightSet].enumerated() {
        let x=56+1632*i, c=i==0 ? navy : berry
        let v=i==0 ? "C25" : version
        p.column(v+"    正面","腰带宽度、框形与扣针",c,x,213,1592)
        p.frame(set,"belt",x,266)
        p.column(v+"    斜前方","角色右前 27°    ·    俯视 18°",c,x+71,1157,1450)
        p.frame(set,"buckle",x+71,1208)
    }
    p.rect(56,2225,p.width-112,2,border)
    p.column("官方 Live2D","半身原图局部放大 8 倍",teal,56,2284,1160)
    let ref=load(source.appendingPathComponent("live2d_halfbody_front.png"),345,600)
    p.put(ref.cropping(to:CGRect(x:111,y:343,width:145,height:62))!,56,2339,referenceWidth:1160)
    p.column("同款纹理图集","腰带转正后放大 6 倍",teal,1256,2284,1160)
    let atlas=load(art.appendingPathComponent("official.png"),2560,2180)
    p.put(atlas.cropping(to:CGRect(x:598,y:945,width:1160,height:500))!,1256,2337)
    p.column("原画细节","",teal,2456,2284,824)
    p.label("外框宽高约 1.71 ∶ 1",2456,2390,46,navy,824,bold:true)
    p.label("竖边较宽，横边较窄，四角略圆。",2456,2480,37,slate,824)
    p.label("针从画面左侧伸入，约占内宽三成。",2456,2558,37,slate,824)
    p.label("针尖下有暗部，右侧未见单独圆孔。",2456,2636,37,slate,824)
    p.rect(2456,2711,824,2,border)
    p.label("原画为侧倾站姿，实渲为中性站姿。",2456,2776,35,slate,824)
    p.save("01_belt")
}

func legs() {
    let p=Plate(2860,2014)
    p.heading("红魔校服    /    腿部与长靴","官方 Live2D 原画与 Blender 正面实渲")
    p.column("官方 Live2D","高清原画等比放大",teal,56,213,848)
    p.put(load(source.appendingPathComponent("live2d_legs_boots_highres.png"),654,1226),
          56,266,referenceWidth:848)
    for (i,set) in ["before",rightSet].enumerated() {
        let x=936+i*950
        p.column(i==0 ? "C25" : version,"正面    ·    原尺寸",i==0 ? navy : berry,x,213,918)
        p.frame(set,"legs",x,266)
    }
    p.foot("画面左侧是角色右腿的白色绷带，画面右侧是角色左腿的深色长袜。",
           "原画站姿不同。两版实渲同机位，可对照肤色、袜口、靴筒和鞋底。")
    p.save("02_legs")
}

func body() {
    let p=Plate(2846,2084)
    p.heading("红魔校服    /    身体全貌","Blender 实渲    ·    正交相机    ·    中性 A-Pose")
    for (i,set) in ["before",rightSet,rightSet].enumerated() {
        let x=56+i*922
        p.column(i==0 ? "C25" : version,i==2 ? "背面" : "正面",i==0 ? navy : berry,x,213,890)
        p.frame(set,i==2 ? "back" : "overall",x,266)
    }
    p.foot("前两列同机位对照，右列检查外套后摆与长靴背面。",
           "三列均保留完整画幅。当前仅查看身体，尚未装配头部。")
    p.save("03_body")
}

let all:[(String,() -> Void)]=[("belt",belt),("legs",legs),("body",body)]
let picks=args.subtracting(["--proof"])
precondition(picks.isSubset(of:Set(all.map{$0.0})),"可选 belt、legs 或 body")
precondition(!proof || picks.count==1,"排版测试时请指定一张图板")
for (name,make) in all where picks.isEmpty || picks.contains(name) {
    autoreleasepool { make() }
}
