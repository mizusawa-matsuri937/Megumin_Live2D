// swift reference.swift
// Only the named Live2D assets. Preserve alpha; nearest-neighbour magnification.
import AppKit
import CoreText
import ImageIO

let out = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
let root = (0..<5).reduce(out) { path, _ in path.deletingLastPathComponent() }
let official = root.appendingPathComponent("Megumin_3D_Reference/00_live2d_originals")
func source(_ url: URL, _ width: Int, _ height: Int) -> CGImage {
    let src = CGImageSourceCreateWithURL(url as CFURL, nil)!
    let img = CGImageSourceCreateImageAtIndex(src, 0, nil)!
    precondition(img.width == width && img.height == height)
    return img
}
let half = source(official.appendingPathComponent("live2d_halfbody_front.png"),345,600)
let full = source(official.appendingPathComponent("live2d_fullbody_front.png"),247,567)
let atlas = source(root.appendingPathComponent("classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/textures/texture_00.png"),2048,2048)
let cs = CGColorSpace(name: CGColorSpace.sRGB)!
let w = 2560, h = 2180
let g = CGContext(data:nil,width:w,height:h,bitsPerComponent:8,bytesPerRow:0,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
g.interpolationQuality = .none
func color(_ v: Int) -> CGColor {
    CGColor(colorSpace:cs,components:[16,8,0].map{CGFloat((v >> $0) & 255) / 255} + [1])!
}
let navy=0x162F43, slate=0x4C6579, wine=0x902E4A, rule=0xC9D6DF, paper=0xF7F9FB, tile=0xE9EEF4
func box(_ x:Int,_ y:Int,_ width:Int,_ height:Int,_ c:Int) {
    g.setFillColor(color(c))
    g.fill(CGRect(x:x,y:h-y-height,width:width,height:height))
}
func label(_ s:String,_ x:Int,_ y:Int,_ size:Int,_ c:Int,_ maxWidth:Int,_ heavy:Bool=false) {
    let font = CTFontCreateWithName((heavy ? "PingFangSC-Semibold" : "PingFangSC-Medium") as CFString, CGFloat(size), nil)
    let attr: [NSAttributedString.Key:Any] = [NSAttributedString.Key(kCTFontAttributeName as String):font,
        NSAttributedString.Key(kCTForegroundColorAttributeName as String):color(c)]
    let l = CTLineCreateWithAttributedString(NSAttributedString(string:s, attributes:attr))
    var a:CGFloat=0, d:CGFloat=0
    let length=CTLineGetTypographicBounds(l,&a,&d,nil)
    precondition(length <= Double(maxWidth) && Double(x) + length < Double(w), s)
    g.textMatrix = .identity
    g.textPosition = CGPoint(x:CGFloat(x), y:CGFloat(h-y)-(a-d)/2)
    CTLineDraw(l,g)
}
let legs = source(official.appendingPathComponent("live2d_legs_boots_highres.png"),654,1226)
func display(_ img:CGImage,_ x:Int,_ y:Int,_ factor:Int = 1) {
    g.draw(img,in:CGRect(x:x,y:h-y-img.height*factor,width:img.width*factor,height:img.height*factor))
}
func sprite() {
    // Raw texture occupies x 1075…1314 and y 720…1019. Only rotate and enlarge for inspection.
    let s=atlas.cropping(to:CGRect(x:1075,y:720,width:240,height:300))!
    g.saveGState()
    g.clip(to:CGRect(x:598,y:h-945-500,width:1160,height:500))
    g.translateBy(x:1178,y:CGFloat(h-1207))
    g.rotate(by:atan2(CGFloat(1),CGFloat(0.315)))
    g.scaleBy(x:6,y:6)
    g.draw(s,in:CGRect(x:-115,y:-153,width:240,height:300))
    g.restoreGState()
}
func chip(_ x:Int,_ y:Int,_ title:String,_ rgb:Int) {
    box(x,y,105,74,rule)
    box(x+1,y+1,103,72,rgb)
    label(title,x+124,y+16,28,navy,263,true)
    label(String(format:"#%06X",rgb),x+124,y+55,26,slate,263)
}
box(0,0,w,h,paper)
box(40,36,10,67,wine)
label("红魔校服    /    腰带与全身用色",74,70,51,navy,1440,true)
label("C2-5b     ·     官方 Live2D 原图与同款纹理图集",1732,71,31,wine,795,true)
box(40,132,2474,2,rule)
label("01    全身原图   ·   2 倍",40,178,31,navy,494,true)
label("02    佩戴位置   ·   半身原图局部 8 倍",598,178,31,navy,1160,true)
label("04    腿部与长靴   ·   原尺寸",1860,178,31,navy,654,true)
display(full,40,220,2)
display(half.cropping(to:CGRect(x:111,y:335,width:145,height:75))!,598,220,8)
display(legs,1860,220)
label("03    银扣与皮带   ·   图集局部 6 倍",598,894,31,navy,634,true)
label("逆时针旋转约 72.5°",1395,894,27,slate,363)
box(598,945,1160,500,tile)
sprite()
label("画面左侧为角色右腿，缠白绷带。",40,1397,27,slate,494)
label("画面右侧为角色左腿，穿深色长袜。",40,1437,27,slate,494)
box(40,1483,2474,85,0xE8EFF4)
label("外框宽高约 1.71 ∶ 1",68,1526,33,wine,477,true)
label("扣针从画面左侧伸向右侧，长度约为内框宽度的三成。针尖下有暗部，内框右侧未见独立圆孔。",598,1526,31,navy,1887)
label("05    代表色   /   sRGB",40,1630,34,navy,523,true)
label("前两行分别取自同款图集与高清腿靴原图，末行补充系绳、鞋底、暗面与侧饰。",598,1630,28,slate,1900)
let swatches:[(String,Int)] = [
    ("腰带皮革",0x78584D),("银扣亮面",0xC7BDC6),("粉裙亮面",0xFDC6CC),("裙摆棕边",0x75514C),("外套主色",0x4F494D),("酒红内衬",0x983B41),
    ("受光肤色",0xFDEFE3),("裙下暖影",0xEAAF9D),("白色绷带",0xF8F5F6),("深色长袜",0x594A58),("靴口翻边",0x826347),("靴筒中段",0x7B5D45),
    ("靴口系绳",0x3F2F25),("深色鞋底",0x3F2E22),("腰带暗面",0x4B3333),("银扣暗面",0x7A6B83),("粉裙暗面",0xB58596),("外套侧饰",0xF3843A)]
for (i,p) in swatches.enumerated() {chip(40+415*(i%6),1698+117*(i/6),p.0,p.1)}
box(40,2058,2474,2,rule)
label("材质校准",40,2113,31,wine,280,true)
label("腿部的大片暖色来自裙下阴影。用绷带上方的受光肤色校准皮肤底色，再由三维遮挡和灯光控制明暗。",294,2113,30,navy,2190)
let target=out.appendingPathComponent("official.png")
let dst=CGImageDestinationCreateWithURL(target as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(dst,g.makeImage()!,nil)
precondition(CGImageDestinationFinalize(dst))
print(target.path)
