// Numeric measurement plate. Draw the two untouched official files in clipped plot regions.
import AppKit
import CoreText
import ImageIO
import Foundation

let root=URL(fileURLWithPath:#filePath).deletingLastPathComponent()
let archive=root.appendingPathComponent("../../../../../../Megumin_3D_Reference/00_live2d_originals").standardizedFileURL
struct Row:Decodable {
 let axis_px:[[CGFloat]]
}
struct Record:Decodable {
 let halfbody:[String:Row]
 let fullbody:[String:Row]
}
let data=try JSONDecoder().decode(Record.self,from:Data(contentsOf:root.appendingPathComponent("measurements.json")))
let cs=CGColorSpace(name:CGColorSpace.sRGB)!
func color(_ c:Int)->CGColor {
 let a={(i:Int) in CGFloat((c>>i)&255)/255}
 return CGColor(colorSpace:cs,components:[a(16),a(8),a(0),1])!
}
let bg=color(0xf5f8fa), white=color(0xffffff), ink=color(0x173345), gray=color(0x476176)
let deep=color(0x186462),orange=color(0xf6713c),mint=color(0x2fdfda),edge=color(0x993653)
let W:CGFloat=1740,H:CGFloat=1640
let g=CGContext(data:nil,width:Int(W),height:Int(H),bitsPerComponent:8,bytesPerRow:0,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
func box(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat,_ col:CGColor) {
 g.setFillColor(col)
 g.fill(CGRect(x:x,y:H-y-h,width:w,height:h))
}
func text(_ str:String,_ x:CGFloat,_ y:CGFloat,_ size:CGFloat,_ col:CGColor,_ align:CGFloat=0) {
 let at:[NSAttributedString.Key:Any]=[NSAttributedString.Key(kCTFontAttributeName as String):CTFontCreateWithName("PingFangSC-Medium" as CFString,size,nil),NSAttributedString.Key(kCTForegroundColorAttributeName as String):col]
 let line=CTLineCreateWithAttributedString(NSAttributedString(string:str,attributes:at))
 var asc:CGFloat=0,desc:CGFloat=0
 let len=CGFloat(CTLineGetTypographicBounds(line,&asc,&desc,nil))
 precondition(x-len*align>=0 && x+len*(1-align)<W)
 g.textMatrix = .identity
 g.textPosition=CGPoint(x:x-len*align,y:H-y-(asc-desc)*0.5)
 CTLineDraw(line,g)
}
func line(_ a:CGPoint,_ b:CGPoint,_ col:CGColor,_ w:CGFloat) {
 g.beginPath();g.move(to:a);g.addLine(to:b);g.setStrokeColor(col);g.setLineWidth(w);g.strokePath()
}
func display(_ part:String,_ key:String,_ x:CGFloat,_ y:CGFloat) {
 let url=archive.appendingPathComponent("live2d_"+part+"_front.png")
 guard let src=CGImageSourceCreateWithURL(url as CFURL,nil),let img=CGImageSourceCreateImageAtIndex(src,0,nil) else{fatalError(url.path)}
 let half=part=="halfbody"
 let right=key=="R"
 let k:CGFloat=half ? 10.0:15.6369
 let mx:CGFloat=right ? 122:252
 let my:CGFloat=right ? 426:492
 let ox=x+405-k*((half ? mx:(mx+19.45505)/1.56369)+0.5)
 let oy=y+330-k*((half ? my:(my+14.16201)/1.56369)+0.5)
 box(x,y,810,596,white)
 text((half ? "半身图":"全身图")+"   ·   "+(right ? "角色右手":"角色左手"),x+18,y+33,25,ink)
 text(half ? "原图像素 × 10":"原图像素 × 15.64",x+788,y+33,20,gray,1)
 g.saveGState()
 g.clip(to:CGRect(x:x+12,y:H-y-580,width:786,height:510))
 g.interpolationQuality = .none
 let w=CGFloat(img.width)*k,h=CGFloat(img.height)*k
 g.draw(img,in:CGRect(x:ox,y:H-oy-h,width:w,height:h))
 let rows=half ? data.halfbody:data.fullbody
 for n in 1...(right ? 4 : 3){
   let name=key+String(n)
   let v=rows[name]!.axis_px
   let ax=ox+(v[0][0]+0.5)*k
   let ay=H-oy-(v[0][1]+0.5)*k
   let dx=(v[1][0]-v[0][0])*k
   let dy = -(v[1][1]-v[0][1])*k
   let length=hypot(dx,dy)
   let sx:CGFloat=right ? 175+120*CGFloat(n-1):210+180*CGFloat(n-1)
   let sy=y+105
   let ex=ax-0.04*dx,ey=ay-0.04*dy
   line(CGPoint(x:x+sx,y:H-sy-13),CGPoint(x:ex,y:ey),ink,4.5)
   line(CGPoint(x:x+sx,y:H-sy-13),CGPoint(x:ex,y:ey),white,1.8)
   box(x+sx-26,sy-17,52,34,ink)
   text(name,x+sx,sy,21,white,0.5)
   for t:CGFloat in [0.50,0.85] {
    if !half && !right && n != 2 && t>0.8 {continue}
    let ux=dy/length*31,uy = -dx/length*31
    let p=CGPoint(x:ax+t*dx-ux,y:ay+t*dy-uy),q=CGPoint(x:ax+t*dx+ux,y:ay+t*dy+uy)
    line(p,q,ink,5)
    line(p,q,t<0.8 ? mint:orange,3.3)
   }
 }
 g.restoreGState()
}
box(0,0,W,H,bg)
box(42,35,7,48,edge)
text("官方露指段   /   原图取样位置",70,59,43,ink)
text("C2-3b   ·   局部比例诊断",1695,59,25,gray,1)
text("保持原始像素，局部等头高展示。每手按画面从左到右编号，线段只标方向和取样位置，长度不代表指宽。",42,124,25,gray)
box(45,164,57,7,mint)
text("可见段中部   50%",119,167,23,ink)
box(380,164,57,7,orange)
text("靠近指端   85%",455,167,23,ink)
text("全身图 L1、L3 远端轮廓无法可靠区分，省略橙线。",1694,167,23,gray,1)
display("halfbody","R",45,205)
display("halfbody","L",885,205)
display("fullbody","R",45,825)
display("fullbody","L",885,825)
text("按约 137.6 px 一个头高折算到半身图，右手 R2–R4 的平均投影宽度",45,1471,25,gray)
text("中段    官图 4.70   /   H02  5.42   /   S  4.77 px",45,1525,28,ink)
text("远端    官图 3.34   /   H02  4.46   /   S  3.66 px",899,1525,28,ink)
text("两图是同一姿势。翘腕、袖口与手套遮挡、约半像素的边界误差，均限制了对三维粗细的直接推断。",45,1590,24,gray)
let dest=CGImageDestinationCreateWithURL(root.appendingPathComponent("stations.png") as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(dest,g.makeImage()!,nil)
precondition(CGImageDestinationFinalize(dest))

