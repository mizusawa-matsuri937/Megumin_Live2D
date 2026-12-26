// Display-only contact sheets. Every source is embedded whole at a uniform scale.
import AppKit
import CoreText
import ImageIO

let base = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
let raw = base.appendingPathComponent("review/D02_Scale_AB",isDirectory:true)
let art = base.appendingPathComponent("../../../Megumin_3D_Reference/00_live2d_originals/live2d_fullbody_front.png").standardizedFileURL
let cs = CGColorSpace(name:CGColorSpace.sRGB)!
func ink(_ c:Int) -> CGColor {
    let v = {(n:Int) in CGFloat((c >> n) & 255)/255}
    return CGColor(colorSpace:cs,components:[v(16),v(8),v(0),1])!
}
let paper=ink(0xF7F9FB), blue=ink(0x162F43), slate=ink(0x4C6579), red=ink(0x902E4A), green=ink(0x136A6D), light=ink(0xC9D6DF)
let med="PingFangSC-Medium", bold="PingFangSC-Semibold",reg="PingFangSC-Regular"
struct Sheet {
 let w:CGFloat,h:CGFloat,g:CGContext
 init(_ w:CGFloat,_ h:CGFloat){
    self.w=w;self.h=h
    g=CGContext(data:nil,width:Int(w),height:Int(h),bitsPerComponent:8,bytesPerRow:0,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
    g.setFillColor(paper);g.fill(CGRect(x:0,y:0,width:w,height:h));g.interpolationQuality = .high
 }
 func box(_ x:CGFloat,_ y:CGFloat,_ width:CGFloat,_ height:CGFloat,_ color:CGColor) {
    g.setFillColor(color);g.fill(CGRect(x:x,y:h-y-height,width:width,height:height))
 }
 func label(_ text:String,_ x:CGFloat,_ y:CGFloat,_ size:CGFloat,_ color:CGColor,_ face:String=med,_ right:Bool=false) {
    let at:[NSAttributedString.Key:Any]=[NSAttributedString.Key(kCTFontAttributeName as String):CTFontCreateWithName(face as CFString,size,nil),NSAttributedString.Key(kCTForegroundColorAttributeName as String):color]
    let l=CTLineCreateWithAttributedString(NSAttributedString(string:text,attributes:at))
    var asc:CGFloat=0,desc:CGFloat=0
    let len=CGFloat(CTLineGetTypographicBounds(l,&asc,&desc,nil))
    let a=x-(right ? len:0)
    precondition(a>=0 && a+len<w)
    g.textMatrix = .identity;g.textPosition=CGPoint(x:a,y:h-y-(asc-desc)*0.5)
    CTLineDraw(l,g)
 }
 func embed(_ url:URL,_ x:CGFloat,_ y:CGFloat,_ width:CGFloat) {
    let img=CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(url as CFURL,nil)!,0,nil)!
    let ht=CGFloat(img.height)*width/CGFloat(img.width)
    g.draw(img,in:CGRect(x:x,y:h-y-ht,width:width,height:ht))
 }
 func save(_ name:String) {
    let url=base.appendingPathComponent("review/"+name+".png")
    let dest=CGImageDestinationCreateWithURL(url as CFURL,"public.png" as CFString,1,nil)!
    CGImageDestinationAddImage(dest,g.makeImage()!,nil)
    precondition(CGImageDestinationFinalize(dest))
    print(name)
 }
 func heading(_ name:String,_ note:String) {
    box(40,40,8,60,red);label(name,77,70,55,blue,bold)
    label(note,w-40,75,30,slate,med,true)
    box(40,130,w-80,2,light)
 }
 func tab(_ x:CGFloat,_ y:CGFloat,_ width:CGFloat,_ name:String,_ v:String,_ c:CGColor) {
    label(name,x,y,40,c,bold);label(v,x+width,y,37,c,med,true)
 }
}
func png(_ v:String)->URL { raw.appendingPathComponent(v+".png") }
let b=Sheet(2305,1906)
b.heading("同机位总览  /  D02 与着装体块","上排 A     ·     中排 B     /     下排按 A、B 成对排列")
for (index,v) in ["front","m45","m90","back","p90","p45","throat","turn","side"].enumerated(){
    for i in 0...1 {
        let x=index<6 ? 76+CGFloat(index)*365:76+CGFloat((index-6)*2+i)*365
        let y=index<6 ? 204+CGFloat(i)*639:1520
        if index<6 && i==0 {
            b.label(["正面","角色右侧  45°","角色右侧  90°","背面","角色左侧  90°","角色左侧  45°"][index],x,168,28,slate)
        }else if index>=6 {
            b.label((i==0 ? "A    ":"B    ")+["头肩正面","头肩右前方","颈部正侧"][index-6],x,1490,26,i==0 ? red:green)
        }
        b.embed(png((i==0 ? "A_":"B_")+v),x,y,index<6 ? 350:340)
    }
}
b.label("A",24,231,43,red,bold)
b.label("B",24,870,43,green,bold)
b.save("08_all_views")
