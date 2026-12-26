// Display-only contact sheets. Every source is embedded whole at a uniform scale.
import AppKit
import CoreText
import ImageIO

let base = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
let raw = base.appendingPathComponent("review/C01",isDirectory:true)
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
}

// Only display full, unchanged renders on a flat page.
func contact(_ filename:String, _ title:String, _ detail:String, _ views:[(String,String)], _ cols:Int, _ tile:CGFloat, _ aspect:CGFloat) {
    let tw = tile + 18, th = tile * aspect + 77
    let rows = (views.count + cols - 1) / cols
    let page = Sheet(62 + CGFloat(cols) * tw, 164 + CGFloat(rows) * th)
    page.heading(title,detail)
    for (i,pair) in views.enumerated() {
        let x = 40 + CGFloat(i % cols) * tw
        let y = 177 + CGFloat(i / cols) * th
        page.label(pair.1,x,y,29,i==1 ? red:blue,bold)
        page.label(String(format:"%02d",i+1),x+tile,y,25,slate,reg,true)
        page.embed(raw.appendingPathComponent(pair.0+".png"),x,y+34,tile)
    }
    page.save(filename)
}
contact("01_body","C01   红魔校服","Tripo 首轮  /  Blender 实渲  /  方向按角色自身",[
    ("right45","右前 45°"),("front","正面"),("left45","左前 45°")
],3,650,1520/860)
contact("02_angles","C01   八向检查","同一网格、正交镜头与灯光  /  方向按角色自身",[
    ("front","正面"),("right45","右前 45°"),("right90","右侧 90°"),("back","背面"),
    ("left90","左侧 90°"),("left45","左前 45°"),("above","俯视 24°"),("below","仰视 12°")
],4,534,1520/860)
contact("03_hands","C01   双手复核","Blender 实渲  /  方向按角色自身",[
    ("handR","右手 · 手背"),("handL","左手 · 手背"),
    ("palmR","右手 · 掌侧"),("palmL","左手 · 掌侧")
],2,810,970/880)
let p=Sheet(1870,1250)
p.heading("C01   衣饰与腿靴","Blender 近景实渲  /  两图取景尺度不同")
p.label("领带、编绳与披肩",40,176,29,blue,bold)
p.label("右腿缠带、左腿长袜与靴口",1150,176,29,blue,bold)
p.embed(raw.appendingPathComponent("chest.png"),40,211,1080)
p.embed(raw.appendingPathComponent("boots.png"),1150,211,666)
p.save("04_costume")

