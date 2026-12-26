// Display-only comparison plates. Render images shown at identical scale.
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

let prev=base.deletingLastPathComponent().appendingPathComponent("stageC2-3/review/renders")
let root=base.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
let half=root.appendingPathComponent("Megumin_3D_Reference/00_live2d_originals/live2d_halfbody_front.png")
let atlas=root.appendingPathComponent("classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/textures/texture_00.png")
let muted=ink(0x527085),ivory=ink(0xFFFFFF)
func shot(_ key:String,_ mode:String,_ slim:Bool)->URL{
 let name=key+"_"+mode+".png"
 if slim {return raw.appendingPathComponent("H02-S_"+name)}
 if key=="hand" || key=="reverse" {return raw.appendingPathComponent("H02_"+name)}
 return prev.appendingPathComponent(name)
}
func window(_ sheet:Sheet,_ path:URL,_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat,_ ox:CGFloat,_ oy:CGFloat,_ scale:CGFloat){
 let g=sheet.g,im=CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(path as CFURL,nil)!,0,nil)!
 g.saveGState()
 g.clip(to:CGRect(x:x,y:sheet.h-y-h,width:w,height:h))
 g.interpolationQuality = .none
 let ih=CGFloat(im.height)*scale
 g.draw(im,in:CGRect(x:x-ox*scale,y:sheet.h-y+oy*scale-ih,width:CGFloat(im.width)*scale,height:ih))
 g.restoreGState()
}
let r=Sheet(1760,1270)
r.heading("Live2D    指尖的收势","红魔校服   /   原画与实际网格的投影")
r.label("半身原画",40,183,30,blue,bold)
r.embed(half,40,222,345)
r.label("角色右手    ·    画面左侧",427,183,30,blue,bold)
window(r,half,427,222,620,476,91,404,10)
r.label("同款手势图集    ·    局部",1090,183,30,blue,bold)
r.box(1090,222,630,476,ink(0xDBE1EA))
window(r,atlas,1090,222,630,476,1919,1622,4.9)
r.label("原始像素放大 10 倍，保留袖口和手套。",427,747,25,muted)
r.label("另一个手势，仅用于观察末节轮廓。",1090,747,25,muted)
r.label("下面取右手画面左起第 2 至第 4 段。将网格折算到半身图尺度，从各指尖回量相同距离。",427,802,25,blue)
r.box(40,865,1680,2,light)
r.label("露指段平均宽度",40,922,31,blue,bold)
r.label("从手套边缘至指尖",40,982,25,slate)
let groups=["靠近根部    25%","中部    50%","靠近指尖    85%"]
let vals=[["5.18","4.70","3.34"],["6.05","5.42","4.46"],["5.36","4.77","3.66"]]
for (i,leg) in ["官方原画","H02","H02-S"].enumerated(){
 let yy=990+CGFloat(i)*65
 if i==2{r.box(395,yy-28,1325,57,ink(0xF1E4E9))}
 r.label(leg,430,yy,28,[green,blue,red][i],bold)
 for j in 0...2{
  let x=CGFloat(953+j*330)
  if i==0 { r.label(groups[j],x,918,26,slate,med,true) }
  r.label(vals[i][j]+" px",x,yy,34,[green,blue,red][i],bold,true)
 }
}
r.label("原画有翘腕和遮挡，边缘选取可影响约半个像素。数字用于判断收细趋势，无法据此精确还原裸手厚度。",40,1215,26,slate)
r.save("00_reference")
func compare(_ name:String,_ title:String,_ note:String,_ k:String,_ mode:String,_ foot:String) {
 let w:CGFloat=788
 let h:CGFloat=w*1290/980
 let p=Sheet(1696,h+310)
 p.heading(title,note)
 for j in 0...1{
  let x:CGFloat=40+CGFloat(j)*828
  p.label(j==0 ? "H02    原版":"H02-S    收细稿",x,183,32,j==0 ? blue:red,bold)
  p.embed(shot(k,mode,j==1),x,222,w)
 }
 p.label(foot,40,h+267,26,slate)
 p.save(name)
}
compare("01_compare","手背   /   同尺度对照","Blender 实渲    ·    原材质","hand","pbr","手长、腕部和机位不变。收细集中在三根长指的中段与末段，小指调整较小。")
compare("02_palm","掌心   /   同尺度对照","Blender 实渲    ·    原材质","reverse","pbr","保留拇指根部和指腹体积。掌心和手腕在原画中被手套、袖口遮挡，厚度依据三维形体判断。")
compare("03_clay","白模   /   同尺度对照","Blender 实渲    ·    无纹理","hand","clay","手背与指节保持自然起伏。食指和中指背侧的横向转折、甲缘下方的小平面仍需专项看样。")
let q=Sheet(1696,2035)
q.heading("指尖与指腹","同机位白模    /    左为 H02，右为 H02-S")
for (j,k) in ["nails","pads","tips"].enumerated(){
 let y=CGFloat(181+j*618)
 q.label(["短甲与指端","掌侧指腹","指尖仰视"][j],40,y,28,blue,bold)
 for i in 0...1{q.embed(shot(k,"clay",i==1),40+CGFloat(i)*828,y+30,788)}
}
q.save("04_tips")
let a=Sheet(1800,2015)
a.heading("H02-S    右手六视角","收细稿    /    Blender 原材质实渲")
for (j,k) in ["dorsal","thumb45","thumb","palm","little45","little"].enumerated(){
 let x=CGFloat(40+j%3*580),y=CGFloat(184+j/3*920)
 a.label(["手背","拇指侧 45°","拇指侧 90°","掌心","小指侧 45°","小指侧 90°"][j],x,y,27,blue,bold)
 a.embed(shot(k,"pbr",true),x,y+30,520)
}
a.save("05_angles")
