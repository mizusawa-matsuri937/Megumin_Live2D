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
let w = 2560, h = 2070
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
// Optional polygon excludes *other* sprites in transparent channels. All
// vertices are given in original texture coordinates, origin upper left.
func crop(_ image:CGImage,_ sx:Int,_ sy:Int,_ width:Int,_ height:Int,_ x:Int,_ y:Int,_ zoom:Int,
          turn:Bool=false, border:[(Int,Int)]=[]) {
    let src = image.cropping(to:CGRect(x:sx,y:sy,width:width,height:height))!
    g.saveGState()
    if !border.isEmpty {
        precondition(!turn)
        g.setShouldAntialias(false)
        for (i,p) in border.enumerated() {
            let v=CGPoint(x:x+(p.0-sx)*zoom,y:h-y-(p.1-sy)*zoom)
            if i==0 {g.move(to:v)} else {g.addLine(to:v)}
        }
        g.closePath()
        g.clip()
    }
    if turn {
        g.translateBy(x:CGFloat(x+height*zoom),y:CGFloat(h-y-width*zoom))
        g.rotate(by:CGFloat.pi/2)
    } else {
        g.translateBy(x:CGFloat(x), y:CGFloat(h-y-height*zoom))
    }
    g.draw(src,in:CGRect(x:0,y:0,width:width*zoom,height:height*zoom))
    g.restoreGState()
}
box(0,0,w,h,paper)
box(40,39,8,62,wine)
label("红魔校服    /    上身原画核对",78,70,55,navy,1600,true)
label("C2-5     ·     官方 Live2D 正面与同款纹理图集",1770,74,31,slate,755)
box(40,130,2480,2,rule)
label("01    正面穿着关系",40,179,36,navy,520,true)
label("半身原图局部    ·    5 倍",654,182,28,slate,380)
crop(half,60,199,200,190,40,222,5)
label("披肩压住领带中段，圆扣下方两条燕尾垂带分列在领带前方。",40,1212,29,navy,1010)

label("02    领带与领结",1090,179,36,navy,490,true)
box(1090,222,504,950,tile)
crop(atlas,80,1938,445,107,1116,251,2,turn:true)
let bands=[("结上一道",476),("01",427),("02",379),("03",328),("04",266),("05",193),("06    尖端",104)]
for (s,x) in bands {
    let y = 251 + (525-x)*2
    box(1348,y-1,45,2,wine)
    label(s,1410,y,29,wine,176,true)
}
label("逆时针转 90°    ·    2 倍    ·    沿中线计数",1090,1212,25,slate,510)

label("03    金扣与双垂带",1644,179,36,navy,605,true)
box(1644,222,586,950,tile)
crop(atlas,544,9,144,225,1649,247,4,border:[(578,9),(654,9),(654,78),(688,188),(688,234),(544,234),(544,183),(578,107)])
crop(atlas,583,10,68,63,2247,225,4)
label("扣面    ·    4 倍",2255,513,28,slate,275)
crop(full,0,0,247,567,2260,572,1)
label("垂带各有一个内凹的 V 口    ·    4 倍",1644,1212,28,navy,610)
label("全身原图",2317,1212,28,slate,199)

box(40,1263,2480,2,rule)
label("04    左右翻领    ·    4 倍",40,1310,33,navy,625,true)
label("05    披肩裁片    ·    3 倍",699,1310,33,navy,815,true)
label("06    编绳局部    ·    3 倍",1570,1310,33,navy,930,true)
box(40,1352,612,454,tile)
box(699,1352,822,454,tile)
box(1570,1352,950,454,tile)
crop(atlas,1680,955,153,90,40,1400,4,border:[(1680,955),(1697,955),(1745,976),(1760,980),(1813,955),(1833,955),(1833,1045),(1680,1045)])
crop(atlas,947,110,268,128,708,1387,3,border:[(947,187),(953,179),(955,135),(1030,124),(1108,118),(1130,110),(1215,110),(1215,238),(947,238)])
crop(atlas,702,55,297,145,1599,1362,3,border:[(702,147),(802,147),(913,93),(977,55),(999,55),(999,97),(912,167),(829,200),(702,200)])
label("两片独立描绘，领尖夹住结头。",40,1845,27,slate,620)
label("宽端有外翻折边，向扣端逐渐收窄。",699,1845,27,slate,810)
label("斜向亮节压住暗面。背部接法仍待确认。",1570,1845,27,slate,920)

let tones=[("粉衫",0xFDC6CC),("领带",0xBB3133),("橙纹",0xF99770),("披肩",0xF5BE6C),
           ("编绳与垂带",0xCC3261),("外套",0x4F494D),("扣面亮点",0xFAF0B1)]
for (i,p) in tones.enumerated() {
    let x=[40,365,690,1015,1340,1755,2080][i]
    box(x,1910,53,48,p.1)
    label(p.0+"   "+String(format:"#%06X",p.1),x+70,1934,26,navy,i==4 ? 325 : 254,true)
}
box(40,1995,2480,2,rule)
label("色卡取图集亮部。图块按各自标注倍率展示，穿着位置与相对大小以左上正面为准。",40,2033,27,slate,2410)
let url = out.appendingPathComponent("official.png")
let destination = CGImageDestinationCreateWithURL(url as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(destination,g.makeImage()!,nil)
precondition(CGImageDestinationFinalize(destination))
print(url.lastPathComponent,w,h)
