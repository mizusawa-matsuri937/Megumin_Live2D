// Display-only contact sheets. Every source is embedded whole at a uniform scale.
import AppKit
import CoreText
import ImageIO

let base = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
let raw = base.appendingPathComponent("render",isDirectory:true)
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

let old=base.deletingLastPathComponent().appendingPathComponent("stageC/review/C01")
let white=ink(0xffffff)
func from(_ name:String)->URL {
  if name=="face" { return base.appendingPathComponent("../../stage1g/blender_d02/review/d02/face.png").standardizedFileURL }
  return (name.contains("_") ? raw:old).appendingPathComponent(name+".png")
}
extension Sheet {
 func fixed(_ t:String,_ x:CGFloat,_ y:CGFloat,_ limit:CGFloat,_ sz:CGFloat,_ color:CGColor,_ face:String=med){
   let font=CTFontCreateWithName(face as CFString,sz,nil)
   let str=NSAttributedString(string:t,attributes:[NSAttributedString.Key(kCTFontAttributeName as String):font])
   let len=CGFloat(CTLineGetTypographicBounds(CTLineCreateWithAttributedString(str),nil,nil,nil))
   label(t,x,y,sz*min(1,limit/max(1,len)),color,face)
 }
 func dot(_ x:CGFloat,_ y:CGFloat,_ radius:CGFloat,_ digit:String,_ dx:CGFloat,_ dy:CGFloat) {
   g.setLineWidth(4);g.setStrokeColor(red)
   g.strokeEllipse(in:CGRect(x:x-radius,y:h-y-radius,width:2*radius,height:2*radius))
   let l=hypot(dx,dy)
   g.move(to:CGPoint(x:x+dx*radius/l,y:h-y-dy*radius/l))
   g.addLine(to:CGPoint(x:x+dx,y:h-y-dy))
   g.strokePath()
   g.setFillColor(red);g.fillEllipse(in:CGRect(x:x+dx-22,y:h-y-dy-22,width:44,height:44))
   label(digit,x+dx-8,y+dy,26,white,bold)
 }
 func frame(_ name:String,_ l:CGFloat,_ top:CGFloat,_ w:CGFloat,_ ht:CGFloat,
            _ title:String,_ line:String,_ mark:(CGFloat,CGFloat,CGFloat,CGFloat,CGFloat,String)?=nil) {
  let f=from(name)
  let img=CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(f as CFURL,nil)!,0,nil)!
  let iw=CGFloat(img.width),ih=CGFloat(img.height),sc=min(w/iw,ht/ih)
  let a=l+(w-iw*sc)/2,b=top+(ht-ih*sc)/2
  box(l,top,w,ht,ink(0xe9edf3))
  g.draw(img,in:CGRect(x:a,y:h-b-ih*sc,width:iw*sc,height:ih*sc))
  if let m=mark {dot(a+m.0*iw*sc,b+m.1*ih*sc,m.2,m.5,m.3,m.4)}
  fixed(title,l+2,top+ht+43,w-4,32,blue,bold)
  fixed(line,l+2,top+ht+91,w-4,26,slate)
 }
}
let h=Sheet(1900,1590)
h.heading("双手   /   甲缘与指蹼","C2-1     01     ·     Blender 5.3     ·     C01 原网格")
h.frame("handR",40,166,590,565,"01    右手 · 原材质","指根的手套边缘发糊，中指与无名指偏挤。",(0.414,0.511,23,-95,-57,"1"))
h.frame("nailR_clay",655,166,590,565,"02    右手 · 白模","指甲前端出现不规则的小折角。",(0.264,0.601,34,-48,93,"2"))
h.frame("nailR_wire",1270,166,590,565,"右手 · 三角网格","同一机位显示原始三角面，未做细分。")
h.frame("palmL",40,885,590,565,"03    左手 · 掌侧原材质","掌面看见甲缘越过指腹，呈狭长薄片。",(0.38,0.799,23,103,35,"3"))
h.frame("nailL_clay",655,885,590,565,"04    左手 · 白模","关闭底色与法线后仍有尖长突出。",(0.484,0.716,35,-110,18,"4"))
h.frame("nailL_wire",1270,885,590,565,"左手 · 三角网格","末端轮廓由实际三角面构成。")
h.save("01_hands")
let g=Sheet(1900,1545)
g.heading("衣饰   /   需要处理的交界","C2-1     02     ·     实际近景     ·     方向按角色自身")
g.frame("neck_clay",40,166,590,480,"01    颈部与翻领","颈顶为倾斜封面，保留长度供后续接合。",(0.57,0.26,55,120,-18,"1"))
g.frame("chest",655,166,590,480,"02    胸扣与披肩","胸扣中心金属度约 0.004，与黄布接近。",(0.497,0.377,46,126,-49,"2"))
g.frame("buckle_pbr",1270,166,590,480,"03    腰扣与领带","针与带身相接，领带最后一道色界截平。",(0.462,0.54,49,-118,63,"3"))
g.frame("hem_pbr",40,856,590,480,"04    右前 45° · 短摆","前片投影搭接不足，缝内显出后方肤色。",(0.502,0.751,36,103,-80,"4"))
g.frame("cuffR_clay",655,856,590,480,"05    右袖内壁","开口处有间隙，沿腕向肘深入后封合。",(0.542,0.365,56,137,-53,"5"))
g.frame("bow_pbr",1270,856,590,480,"06    右靴口","保留 V 形翻边，重建扁带环及内靴。",(0.478,0.563,62,121,92,"6"))
g.box(40,1489,1820,2,light);g.label("全身轮廓与左右腿饰保留。局部替换需补背面和内壁，原图未提供的隐藏裁片仍属设计推定。",40,1518,23,slate)
g.save("02_costume")
let v=Sheet(1900,1268)
v.heading("肤色   /   同一组灯光下的差异","C2-1     03     ·     D02 灯光参数     ·     两个独立场景")
v.frame("face",40,166,590,635,"头部   D02 已定稿","原正脸特写。取样位置为下巴。")
v.frame("neck_d02light",655,166,590,635,"颈部   C01","保留原始身体贴图。取样位置为颈前。")
v.frame("handR_d02light",1270,166,590,635,"右手   C01","手背原机位。取样位置为中指背。")
for (i,d) in [(0xfce5d8,"#FCE5D8","0.765"),(0xf5c5ae,"#F5C5AE","0.326"),(0xf2bcb0,"#F2BCB0","0.373")].enumerated(){
 let l=40+CGFloat(i)*615
 v.box(l,952,590,122,white);v.box(l+18,967,92,92,ink(d.0))
 v.label("底色     "+d.1,l+137,989,30,blue,bold)
 v.label("粗糙度    "+d.2,l+137,1037,26,slate)
}
v.box(40,1130,1820,2,light)
v.label("色卡取自原始 UV 底色。C01 使用 D02 四灯与世界参数复渲，未调肤色或修改几何。",40,1176,30,blue,med)
v.label("保留各自原始尺度与相机。曲面朝向、遮挡和光源距离仍有差异，不能把成片色差直接当成底色差。",40,1225,26,slate)
v.save("03_skin")
let c=Sheet(1900,1375)
c.heading("腕部   /   袖内干涉试验","C2-1     04     ·     袖筒固定     ·     静态采样")
c.frame("cuffR_pbr",40,165,590,472,"右袖 · 原材质","手腕从酒红袖口中伸出。")
c.frame("cuffR_clay",655,165,590,472,"右袖 · 白模","定位环到袖内最窄间隙约 0.01604 BU。")
c.frame("cuffL_clay",1270,165,590,472,"左袖 · 白模","同方法测得约 0.01163 BU，左侧更紧。")
let data=try! JSONSerialization.jsonObject(with:Data(contentsOf:base.appendingPathComponent("records/wrist_sweep.json"))) as! [String:Any]
let states=[("right","back","右手向手背侧"),("left","back","左手向手背侧"),("right","thumb","右手向拇指侧"),("left","thumb","左手向拇指侧")]
c.box(40,796,1820,2,light)
c.label("手部绕腕心偏转",40,852,31,blue,bold)
for i in 0...8 { c.label(String(i*10)+"°",390+CGFloat(i)*167,852,27,blue,bold) }
for (idx,st) in states.enumerated(){
 let y=925+CGFloat(idx)*68
 c.label(st.2,40,y,28,blue,med)
 let obj=data[st.0] as! [String:Any], tests=obj["tests"] as! [String:Any], t=tests[st.1] as! [String:Any], vals=t["degrees_to_pair_count"] as! [String:Int]
 for i in 0...8 {
  let v=(i==0 ? 0:vals[String(i*10)] ?? -1)
  let x=348+CGFloat(i)*167
  c.box(x,y-27,154,54,v<0 ? ink(0xe9edf3):v==0 ? ink(0xdcefeb):ink(0xfae1e3))
  c.label(v<0 ? "—":v==0 ? "无交点":"相交",x+(v==0 ? 34:46),y,26,v<0 ? slate:v==0 ? green:red,bold)
 }
}
c.label("偏转试验采用腕部外圈中心和原始网格，按 10° 递增。横线表示该档未测。",40,1221,28,blue,bold)
c.label("这里检查手与袖口三角面是否相交。大角度用于暴露干涉，不能作为关节活动上限。",40,1272,26,slate)
c.label("手臂、指节和衣料均未变形，未进行正式绑定。先补通袖腔，再用实际动作复核。",40,1317,26,slate)
c.save("04_wrist")

