// Display-only contact sheets. Every source is embedded whole at a uniform scale.
import AppKit
import CoreText
import ImageIO

let base = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
let raw = base.appendingPathComponent("review/renders")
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
    precondition(a>=0 && a+len<w, "oversized "+text)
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

func render(_ k:String, _ mode:String)->URL {
 return raw.appendingPathComponent(k+"_"+mode+".png")
}
let angles=["dorsal","thumb45","thumb","palm","little","little45"]
let aNames=["手背","拇指侧 45°","拇指侧 90°","掌心","小指侧 90°","小指侧 45°"]
let details=["nails","pads","webs","thumbRoot","joint","tips"]
let dNames=["指甲与指端","掌侧指腹","指根与指缝","拇指及虎口","腕部与前臂","指尖仰视"]
for mode in ["pbr","clay"] {
 let p=Sheet(1900,2210)
 p.heading(mode=="pbr" ? "H02   右手原材质" : "H02   右手白模","C2-3     /     Tripo 原网格     ·     Blender 实渲")
 for (i,k) in angles.enumerated() {
  let x=40+CGFloat(i%3)*614, y=174+CGFloat(i/3)*1020
  p.label(aNames[i],x,y,31,blue,bold)
  p.embed(render(k,mode),x,y+35,578)
 }
 p.save(mode=="pbr" ? "01_views":"02_clay")
}
let h=Sheet(1880,1640)
h.heading("H02   手背与掌心","同一网格     ·     正交相机     /     Blender 实渲")
for (i,k) in ["dorsal","palm"].enumerated(){
 let x=40+CGFloat(i)*904
 h.label(i==0 ? "手背":"掌心",x,175,29,blue,bold)
 h.embed(render(k,"pbr"),x,215,832)
}
h.save("00_hand")
for j in 0...1 {
 let p=Sheet(1836,2310)
 p.heading(j==0 ? "H02   指端与指缝":"H02   虎口与手腕","原材质   /   白模     ·     同机位实渲")
 for i in 0...2 {
  let id=j*3+i, k=details[id], y=178+CGFloat(i)*699
  p.label(dNames[id],40,y,32,blue,bold)
  p.label("原材质",880,y,25,slate,med,true)
  p.label("白模",1796,y,25,slate,med,true)
  let w:CGFloat = ["thumbRoot","joint"].contains(k) ? 607:847
  for (n,mode) in ["pbr","clay"].enumerated(){
   let x=40+CGFloat(n)*900+(847-w)*0.5
   p.embed(render(k,mode),x,y+36,w)
  }
 }
 p.save(j==0 ? "03_digits":"04_wrist")
}
let z=Sheet(1836,2040)
z.heading("H02   局部复核","同一几何与灯光     /     左为原材质，右为白模")
for (n,k) in ["thumbGap","knuckle"].enumerated(){
 let y=188+CGFloat(n)*933
 z.label(n==0 ? "拇指与食指之间的空间" : "中指和食指背面的局部转折",40,y,32,blue,bold)
 for (j,m) in ["pbr","clay"].enumerated(){
  z.embed(render(k,m),40+CGFloat(j)*900,y+36,847)
 }
}
z.save("05_details")
