// swift plate.swift   (or --proof for a layout-only PNG stream)
import AppKit
import CoreText
import ImageIO

let proof=CommandLine.arguments.contains("--proof")
let art=URL(fileURLWithPath:#filePath).deletingLastPathComponent()
let root=(0..<5).reduce(art) {url,_ in url.deletingLastPathComponent()}
let body=art.deletingLastPathComponent().deletingLastPathComponent()
let original=root.appendingPathComponent("Megumin_3D_Reference/00_live2d_originals/live2d_halfbody_front.png")
let atlasPath=root.appendingPathComponent("classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/textures/texture_00.png")
let beforePath=body.appendingPathComponent("stageC2-5b/review/after/waist.png")
let afterPath=body.appendingPathComponent("stageC2-5c/review/waist.png")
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
        let right = proof ? "仅作排版测试    ·    画面均为 C25B 实渲与原画" : note
        label(right,width-56,84,36,slate,width-230-Int(ceil(len)),end:true)
        rect(56,157,width-112,2,border)
    }
    func column(_ title:String, _ detail:String, _ c:Int, _ x:Int, _ y:Int, _ w:Int) {
        let len=label(title,x,y,42,c,w,bold:true)
        if !detail.isEmpty {
            label(detail,x+w,y+3,32,slate,w-Int(ceil(len))-16,end:true)
        }
    }
    func put(_ img:CGImage, _ x:Int, _ top:Int, referenceWidth:Int? = nil) {
        let w = referenceWidth ?? img.width
        let h = CGFloat(img.height)*CGFloat(w)/CGFloat(img.width)
        precondition(x>=0 && x+w<=width && top>=0 && CGFloat(top)+h<=CGFloat(height))
        g.saveGState()
        g.setShouldAntialias(false)
        g.interpolationQuality = .none
        g.draw(img,in:CGRect(x:CGFloat(x),y:CGFloat(height-top)-h,width:CGFloat(w),height:h))
        g.restoreGState()
    }
    func foot(_ left:String, _ right:String) {
        rect(56,height-114,width-112,2,border)
        let len=label(left,56,height-60,34,navy,width-112,bold:true)
        label(right,width-56,height-60,32,slate,width-170-Int(ceil(len)),end:true)
    }
    func save(_ name:String) {
        var img = g.makeImage()!
        if proof {
            let small = Plate(1120,Int((CGFloat(height)*1120/CGFloat(width)).rounded()))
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

let before=load(beforePath,1280,1140)
let after=proof ? before : load(afterPath,1280,1140)
let half=load(original,345,600)
let atlas=load(atlasPath,2048,2048)
let p=Plate(4032,2856)
let version=proof ? "C25B    试排" : "C25C"
p.heading("红魔校服    /    裙摆中央褶皱","官方 Live2D 与 Blender 实渲    ·    两版模型采用相同正面机位")
p.column("官方 Live2D","半身原画局部放大 6 倍",teal,56,213,1280)
p.put(half.cropping(to:CGRect(x:74,y:298,width:212,height:190))!,60,266,referenceWidth:1272)
p.rect(56,1446,3920,2,border)
p.column("官方同款纹理图集","裙片局部放大 4 倍",teal,56,1501,1280)
p.rect(56,1554,1280,1140,0xE9EEF4)
p.put(atlas.cropping(to:CGRect(x:727,y:791,width:320,height:285))!,56,1554,referenceWidth:1280)
for (i,img) in [before,after].enumerated() {
    let x=1376+1320*i, col=i==0 ? navy : berry, label=i==0 ? "C25B" : version
    p.column(label,"腰部正面    ·    原尺寸",col,x,213,1280)
    p.put(img,x,266)
    p.column(label,"中央褶皱局部放大 2 倍",col,x,1501,1280)
    p.put(img.cropping(to:CGRect(x:320,y:530,width:640,height:570))!,x,1554,referenceWidth:1280)
}
p.foot("原画中，中央亮粉色与两侧裙片同色，亮面向下收窄，在褶皱约一半深处收尖。",
       "左列原画与图集的姿态不同。中、右两列均采用相同取景范围。")
p.save("01_pleat")
