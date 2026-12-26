// Silhouette comparison of two opposing image references, in normalized height coordinates.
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


typealias Lines=[[[Double]]]
let q=try JSONDecoder().decode([String:[String:Lines]].self,from:FileHandle.standardInput.readDataToEndOfFile())
let values=try! JSONSerialization.jsonObject(with:Data(contentsOf:base.appendingPathComponent("records/measurements.json"))) as! [String:Any]
let canvas=Sheet(1900,1530)
canvas.heading("四向轮廓   /   误差分布","C2-2     ·     位置及高度归一     ·     二维测量")
let common=ink(0x344d63),onlyA=ink(0xc22f56),onlyB=ink(0x1b9b9c)
for (i,k) in [("重合区",common),("仅手背或拇指侧",onlyA),("仅掌面或小指侧",onlyB)].enumerated(){
 let x=40+CGFloat(i)*445
 canvas.box(x,165,32,23,k.1);canvas.label(k.0,x+50,178,27,blue,med)
}
canvas.label("交并比越高，外轮廓越接近",1860,178,25,slate,reg,true)
func inside(_ t:Double,_ pieces:[[Double]])->Bool{
 for seg in pieces{if min(seg[0],seg[1])<=t && max(seg[0],seg[1])>=t{return true}}
 return false
}
for group in 0..<4 {
 let cand=group<2 ? "H01":"H02", fb=(group%2)==0
 let a=q[cand]![fb ? "front":"left"]!,b=q[cand]![fb ? "back":"right"]!
 let m=values[cand] as! [String:Any],val=m[fb ? "fb":"lr"] as! [String:Any]
 let x=40+CGFloat(group)*460
 canvas.box(x,234,440,1094,ink(0xffffff))
 canvas.label(cand+"    "+(fb ? "手背与掌心":"两个侧面"),x+24,286,30,blue,bold)
 let ctr=x+220
 for n in 0..<501 {
  let r=a[n],p=b[n],xs=(r+p).flatMap{$0}.sorted()
  for (l,u) in zip(xs,xs.dropFirst()) {
   let c=(l+u)/2
   let ca=inside(c,r),cb=inside(c,p)
   if !ca && !cb {continue}
   canvas.box(ctr+l*770,349+Double(n)*1.54,(u-l)*770,1.8,(ca && cb) ? common:(ca ? onlyA:onlyB))
  }
 }
 for (j,d) in [("整体","all"),("指端区","tips")].enumerated(){
  let ty=1186+CGFloat(j)*77
  canvas.label(d.0,x+30,ty,28,slate,med)
  canvas.label(String(format:"%.2f%%",val[d.1] as! Double),x+410,ty,37,j==0 ? green:blue,bold,true)
 }
}
canvas.label("同一物件的一对正交机位应共享外轮廓。图中只反转测量坐标并对齐前臂中线，指端区取整件下方约 29%。",40,1393,29,blue,med)
canvas.label("两张对向参考采用了共同的轮廓约束。相近的投影不能证明手掌厚度、各指深度或内部遮挡完全一致。",40,1454,28,slate,med)
canvas.save("07_profiles")

