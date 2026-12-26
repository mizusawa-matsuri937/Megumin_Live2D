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
func trio() {
    let b=Sheet(2729,2108)
    b.heading("惠惠  /  红魔校服身体比例","阶段 A     ·     D02 原尺寸     /     正交相机     /     同灯光")
    b.tab(40,181,741,"官方原画","Live2D",slate)
    b.tab(811,181,924,"A    原画比例","5.63 H",red)
    b.tab(1765,181,924,"B    肩线放松","5.52 H",green)
    b.embed(art,40,226,741)
    for i in 0...1 {
        let x=811+CGFloat(i)*954, c=i==0 ? red:green
        b.embed(png(i==0 ? "A_front":"B_front"),x,286,924)
        for y:CGFloat in [47,135, i==0 ? 180:183, i==0 ? 248.5:250.5,i==0 ? 310:311,i==0 ? 385:382,i==0 ? 542.5:533] {
            let delta=y==47 || y>520 ? CGFloat(95):CGFloat(60)
            b.box(x,226+3*y-1,delta,3,c);b.box(x+924-delta,226+3*y-1,delta,3,c)
        }
    }
    b.label("全身 247 × 567 px   /   发顶由脸部推算",40,1982,32,slate)
    b.label("肩线、腰扣和膝高沿用原画读数",811,1982,34,red)
    b.label("肩线低 0.034 H，含靴总高少 0.108 H",1765,1982,34,green)
    b.box(40,2024,2649,2,light)
    b.label("H 为脱帽发顶至下巴的高度。按头高对齐，保留靴底高差。",40,2063,29,slate)
    b.label("左右按角色自身区分    /    右腿白绷带    ·    左腿深色长袜",2689,2063,29,slate,med,true)
    b.save("01_reference_AB")
}
func pair(_ code:String,_ view:String,_ label:String,_ footerA:String,_ footerB:String,_ crop:Bool=false){
    let w:CGFloat=crop ? 1128:924, h:CGFloat=crop ? 1200:1650
    let b=Sheet(2*w+110,h+335)
    b.heading(label,"Blender  实渲     /     着装比例体块")
    for i in 0...1 {
        let x=40+CGFloat(i)*(w+30), c=i==0 ? red:green
        b.tab(x,180,w,i==0 ? "A    原画比例":"B    肩线放松",i==0 ? "5.63 H":"5.52 H",c)
        b.embed(png((i==0 ? "A_":"B_")+view),x,225,w)
        b.label(i==0 ? footerA:footerB,x,h+280,31,blue)
    }
    b.save(code)
}
trio()
pair("02_front","front","正面  /  中性 A 字站姿","上臂外展 22°，保留原画双靴中心距。","肩距略收，腰扣低 0.023 H，膝高上移 0.034 H。")
pair("03_shoulders","throat","头肩  /  双鬓与圆扣","双鬓尖收在扣件下缘稍下方，接近原画。","下巴与领口的距离稍长，鬓尖接近扣件下缘。",true)
pair("04_oblique","m45","角色右前方  /  45°","观察披肩下方的两条红垂带、领带与腰线。","观察肩膀下降后，头部与上衣的相对分量。")
pair("05_profile","m90","角色右侧  /  90°","头部与发型保持 D02 原位，颈部为临时插接。","靴底提高 0.108 H，靴尖向前的长度保持一致。")
pair("06_back","back","背面  /  后摆轮廓","酒红内层与侧尖的高差取自正面原画。","背面裁片与暗缝没有官方背视图可供核实。")
pair("07_neck","side","角色右侧  /  头颈间隙","颈根向后接入衣领，双鬓位于披肩前。","粉肩略低，观察后发至衣领的间隙。",true)

