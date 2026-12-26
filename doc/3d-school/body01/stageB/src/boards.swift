// Display-only contact sheets. Every source is embedded whole at a uniform scale.
import AppKit
import CoreText
import ImageIO

let base = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
let raw = base.appendingPathComponent("review/D02_Scale_AB",isDirectory:true)
let art = base.appendingPathComponent("../../../../Megumin_3D_Reference/00_live2d_originals/live2d_fullbody_front.png").standardizedFileURL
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
let mapping = try! JSONDecoder().decode([String:String].self,from:Data(contentsOf:base.appendingPathComponent("records/selected.json")))
let names=["front":"正面","m45":"角色右前方 45°","p45":"角色左前方 45°","m90":"角色右侧 90°","p90":"角色左侧 90°","back":"背面"]
let angles=["front","m45","m90","back","p90","p45"]
func src(_ k:String)->URL{base.appendingPathComponent(mapping[k]!)}
func head(_ k:String)->URL{base.appendingPathComponent("guide/"+k+"_D02_depth.png")}
func height(_ k:String)->CGFloat{
 let im=CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(src(k) as CFURL,nil)!,0,nil)!
 return CGFloat(im.height)*938/CGFloat(im.width)
}
// Two independent, unretouched images on one scale for design registration only.
func place(_ plate:Sheet,_ k:String,_ x:CGFloat,_ y:CGFloat,_ width:CGFloat,overlay:Bool=true){
 let wh=height(k)
 plate.embed(src(k),x,y,width)
 if overlay{
 let d02w=width*wh/938*308/550
 plate.embed(head(k),x+0.5*(width-d02w),y,d02w)
 }
}
func full(_ k:String){
 let s=Sheet(1018,1930)
 s.label(names[k]!,40,59,38,blue,bold)
 s.label("阶段 B  /  头身套准",978,63,25,red,med,true)
 place(s,k,40,114,938)
 s.label("D02 实渲头部  +  ImageGen 衣装设计",40,1850,28,blue,bold)
 s.label("二维参考",978,1850,26,slate,med,true)
 s.save("fit_"+k)
}
for k in angles {full(k)}
func spread(_ keys:[String], _ title:String,_ out:String, _ overlay:Bool,_ col:CGFloat){
 let gap:CGFloat=24, wd=80+col*CGFloat(keys.count)+gap*CGFloat(keys.count-1)
 let s=Sheet(wd,col*1.79+330)
 s.heading(title,overlay ? "D02 头部实渲   +   ImageGen 身体参考     /     二维套准":"阶段 B     /     供确认的四张独立输入图")
 for (i,k) in keys.enumerated(){
    let x=40+CGFloat(i)*(col+gap)
    s.label(names[k]!,x,180,34,i==0 ? red:blue,bold)
    place(s,k,x,222,col,overlay:overlay)
 }
 s.label(overlay ? "同一头高与机位基准。身体、衣装及手指为 AI 设计，三维形体与穿插仍需验证。" : "正面画左为角色右腿白绷带。侧面按角色自身方位命名。此页只作对照，不能直接提交。",40,s.h-52,28,slate)
 s.save(out)
}
spread(["m45","front","p45"],"红魔校服  /  正面与两侧斜视","01_angles",true,824)
spread(["m90","back","p90"],"红魔校服  /  侧面与背面","02_profiles",true,760)
spread(["front","m90","back","p90"],"颈至靴底  /  四向核对","03_inputs",false,670)
func before(){
 let b=Sheet(1986,2022)
 b.heading("红魔校服  /  材质与造型方向","正面同尺度     /     D02 保留")
 b.tab(40,182,938,"阶段 A","三维体块",slate)
 b.tab(1008,182,938,"阶段 B","二维套准",red)
 b.embed(base.appendingPathComponent("../review/D02_Scale_AB/A_front.png"),40,228,938)
 place(b,"front",1008,228,938)
 b.label("比较手指与袖口、披肩受力、短摆折面、绑带和踝部。",40,1962,30,blue)
 b.label("右图身体为 AI 辅助参考，尚未生成网格。",1946,1962,29,slate,med,true)
 b.save("04_before_after")
}
before()

func local(_ path:String)->URL {base.appendingPathComponent(path)}
func crop(_ b:Sheet, _ name:String, _ region:CGRect, _ x:CGFloat, _ y:CGFloat, _ width:CGFloat){
 let target=local(name)
 let w=CGFloat(CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(target as CFURL,nil)!,0,nil)!.width)
 let f=width/region.width,h=region.height*f
 b.g.saveGState()
 b.g.clip(to:CGRect(x:x,y:b.h-y-h,width:width,height:h))
 b.embed(target,x-region.minX*f,y-region.minY*f,w*f)
 b.g.restoreGState()
}
func hands() {
 let b=Sheet(2100,1540)
 b.heading("手部选择  /  双手同倍率","正面局部     ·     原图放大     /     ImageGen")
 let ids=["03","04","05"]
 let note=["手腕放松，指距与背面较接近","指缝最清楚，拇指与小指张得偏开","接近 03，画右两指仍有重叠风险"]
 for i in 0...2 {
    let x=40+CGFloat(i)*680
    b.label(ids[i]+(i==0 ? "    建议":"    备选"),x,187,37,i==0 ? red:blue,bold)
    let path="front/"+ids[i]+"/figure.png"
    crop(b,path,CGRect(x:102,y:768,width:207,height:181),x,235,648)
    crop(b,path,CGRect(x:629,y:768,width:207,height:181),x,817,648)
    b.label(note[i],x,1436,28,blue)
 }
 b.label("上排为角色右手，下排为角色左手。放大用于检查指间轮廓，无法证明生成网格的手指已经分离。",40,1500,26,slate)
 b.save("05_hand_options")
}
hands()
func detailed() {
 let b=Sheet(2620,1640)
 b.heading("局部制作参考  /  指节、布料和靴型","阶段 B     ·     独立 ImageGen 特写")
 b.label("右手与露指手套",40,184,34,red,bold)
 b.label("领口、扣件和编带",848,184,34,blue,bold)
 b.label("白缠带、深袜与长靴",1925,184,34,blue,bold)
 b.embed(local("details/hand/right_hand_01.png"),40,231,784)
 b.embed(local("details/uniform/figure.png"),848,231,1050)
 crop(b,"front/03/figure.png",CGRect(x:271,y:668,width:395,height:140),848,1095,1050)
 b.embed(local("details/boots/boots_v02.png"),1925,231,654)
 b.label("短甲床、指节起伏与独立的拇指根部",40,1332,32,blue)
 b.label("保留袖口开度与手腕之间的空隙",40,1392,28,slate)
 b.label("03 腰带与短摆局部",848,1503,28,slate)
 b.label("靴距按正面全身图确定",1925,1503,28,slate)
 b.box(40,1548,2540,2,light)
 b.label("近景细节指导造型。缝线、褶皱和纹样可能与全身图有出入，统一位置以官方图与正面母图为准。",40,1593,27,slate)
 b.save("06_details")
}
detailed()

