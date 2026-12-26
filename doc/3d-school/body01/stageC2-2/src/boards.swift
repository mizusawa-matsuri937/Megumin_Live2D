// Display-only contact sheets. Every source is embedded whole at a uniform scale.
import AppKit
import CoreText
import ImageIO

let base = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
let raw = base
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


typealias V=[String:String]
let choices=try JSONDecoder().decode([String:V].self,from:Data(contentsOf:base.appendingPathComponent("records/shortlist.json")))
let keys=["H01","H02"]
func file(_ cand:String,_ angle:String)->URL{
 if cand=="C01" {return base.appendingPathComponent("qa/C01/"+angle+".png")}
 return base.appendingPathComponent(cand+"/"+angle+"/"+choices[cand]![angle]!+".png")
}
let codes=["front","left","back","right"],titles=["手背正面","拇指侧","掌心正面","小指侧"]
for i in 0...1 {
 let c=keys[i], page=Sheet(2140,1098)
 page.heading(c+(i==0 ? "   自然靠拢":"   预留指缝"),"右手   /   ImageGen 二维参考   /   四向候选")
 for j in 0...3 {
   let x=40+CGFloat(j)*520
   page.label(titles[j],x,184,35,blue,bold)
   page.label(codes[j]+"   ·   "+choices[c]![codes[j]]!,x+500,188,25,slate,med,true)
   page.embed(file(c,codes[j]),x,230,500)
 }
 page.box(40,1015,2060,2,light)
 page.label("同一只右手，腕上指下。侧面按近侧手指命名，长指在侧面自然遮挡。",40,1057,28,slate)
 page.label("C2-2     /     审阅图",2100,1057,26,red,bold,true)
 page.save(i==0 ? "02_H01":"03_H02")
}
let angled=Sheet(1720,1842)
angled.heading("手背与斜侧复核","两组同尺度画幅   /   ImageGen 二维参考")
for j in 0...2 {
 let x=40+CGFloat(j)*553
 angled.label(["小指侧约 45°","手背正面","拇指侧约 45°"][j],x+266,185,30,blue,bold,true)
 for i in 0...1 {
   let y=CGFloat(222+i*788)
   angled.embed(file(keys[i],["right45","front","left45"][j]),x,y,511)
   angled.label(keys[i],x+20,y+40,29,i==0 ? red:green,bold)
 }
}
angled.save("04_turn")
let control=Sheet(1840,850)
control.heading("C01   原始右手机位","Blender 正交实渲   /   保留旧手套与甲缘")
for (i,k) in ["front","left45","left","back","right","right45"].enumerated(){
 let x=40+CGFloat(i)*295
 control.label(["手背","拇指侧 45°","拇指侧 90°","掌心","小指侧 90°","小指侧 45°"][i],x,195,29,blue,bold)
 control.embed(file("C01",k),x,240,282)
}
control.label("仅用于朝向与遮挡复核。腕上方截面来自旧网格的裁取边界，未补前臂，未重建新手。",40,793,29,slate)
control.save("05_C01")


extension Sheet {
 // Display a read-only local viewport; never save a replacement image.
 func viewport(_ name:String,_ candidate:String,_ x:CGFloat,_ y:CGFloat,_ box:CGRect,_ scale:CGFloat){
  let target=file(candidate,name)
  let src=CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(target as CFURL,nil)!,0,nil)!
  g.saveGState()
  g.clip(to:CGRect(x:x,y:h-y-scale*box.height,width:box.width*scale,height:box.height*scale))
  let rect=CGRect(x:x-box.minX*scale,y:h-y-(CGFloat(src.height)-box.minY)*scale,width:CGFloat(src.width)*scale,height:CGFloat(src.height)*scale)
  g.draw(src,in:rect);g.restoreGState()
 }
}
let details=Sheet(2020,1650)
details.heading("局部检查   /   指甲、指腹与手腕","C2-2     ·     同倍率视窗     ·     AI 参考")
for i in 0...1 {
 let c=keys[i],top=CGFloat(200+714*i)
 details.label(c+"     /     手背",40,top,32,i==0 ? red:green,bold)
 details.label("掌心与指腹",694,top,32,blue,bold)
 details.label("腕掌过渡",1348,top,32,blue,bold)
 details.viewport("front",c,40,top+48,CGRect(x:193,y:911,width:630,height:609),1)
 details.viewport("back",c,694,top+48,CGRect(x:181,y:911,width:630,height:609),1)
 details.viewport("front",c,1348,top+48,CGRect(x:191,y:317,width:630,height:609),1)
}
details.label("各视窗按原图像素展示。截取的局部不用于重建，轮廓和指缝需结合完整视图验收。",40,1610,27,slate)
details.save("06_closeup")

