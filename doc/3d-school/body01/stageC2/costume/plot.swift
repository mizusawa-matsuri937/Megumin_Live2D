// A diagnostic plot of unedited C01 mesh sections. No render or original artwork embedded.
import AppKit
import CoreText
import ImageIO

let data = try JSONSerialization.jsonObject(with: FileHandle.standardInput.readDataToEndOfFile()) as! [String:Any]
let W:CGFloat=1920, H:CGFloat=1580
let cs=CGColorSpace(name:CGColorSpace.sRGB)!
let ctx=CGContext(data:nil,width:Int(W),height:Int(H),bitsPerComponent:8,bytesPerRow:0,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
func c(_ v:String) -> CGColor {
  let i=Int(String(v.suffix(6)),radix:16)!
  let f = { (bit:Int) in CGFloat((i>>bit)&255)/255 }
  return CGColor(colorSpace:cs,components:[f(16),f(8),f(0),1])!
}
let paper=c("F1F4F8"), ink=c("162F43"), grey=c("486478"), accent=c("A32C4B")
let green=c("036E68"), blue=c("215A74"), linec=c("D4DFE4"), white=c("FFFFFF")
let med="PingFangSC-Medium", bold="PingFangSC-Semibold"
func box(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat,_ co:CGColor) {
  ctx.setFillColor(co)
  ctx.fill(CGRect(x:x,y:H-y-h,width:w,height:h))
}
func line(_ x:CGFloat,_ y:CGFloat,_ x2:CGFloat,_ y2:CGFloat,_ co:CGColor,_ size:CGFloat=2){
  ctx.setStrokeColor(co);ctx.setLineWidth(size)
  ctx.move(to:CGPoint(x:x,y:H-y));ctx.addLine(to:CGPoint(x:x2,y:H-y2));ctx.strokePath()
}
func dot(_ x:CGFloat,_ y:CGFloat,_ r:CGFloat,_ color:CGColor){
  ctx.setFillColor(color)
  ctx.fillEllipse(in:CGRect(x:x-r,y:H-y-r,width:r*2,height:r*2))
}
func label(_ txt:String,_ x:CGFloat,_ y:CGFloat,_ size:CGFloat,_ co:CGColor,_ face:String=med,_ justify:CGFloat=0) {
  let at:[NSAttributedString.Key:Any]=[NSAttributedString.Key(kCTFontAttributeName as String):CTFontCreateWithName(face as CFString,size,nil),NSAttributedString.Key(kCTForegroundColorAttributeName as String):co]
  let l=CTLineCreateWithAttributedString(NSAttributedString(string:txt,attributes:at))
  var asc:CGFloat=0,desc:CGFloat=0
  let len=CGFloat(CTLineGetTypographicBounds(l,&asc,&desc,nil))
  let left=x-justify*len
  precondition(left>=0 && left+len<W)
  ctx.textMatrix = .identity;ctx.textPosition=CGPoint(x:left,y:H-y-(asc-desc)*0.5)
  CTLineDraw(l,ctx)
}
func val(_ o:Any)->CGFloat{CGFloat((o as! NSNumber).doubleValue)}
func arrow(_ x:CGFloat,_ y:CGFloat,_ x2:CGFloat,_ y2:CGFloat,_ color:CGColor){
  line(x,y,x2,y2,color,4)
  let a=atan2(y2-y,x2-x)
  for t in [a-0.45,a+0.45]{line(x2-18*cos(t),y2-18*sin(t),x2,y2,color,4)}
}
box(0,0,W,H,paper)
box(41,44,8,61,accent)
label("C01   短摆遮挡与衣物分层",75,74,48,ink,bold)
label("C2-1    /    实际网格截面    /    单位 BU",1878,78,29,grey,med,1)
box(40,140,905,702,white)
box(969,140,911,702,white)
label("A   正面搭接 0.00541",76,192,35,ink,bold)
label("短摆中央横切面  ·  高度 Z = 0.54964",76,242,25,grey)
func pu(_ v:CGFloat)->CGFloat{480+v*9600}
func pv(_ v:CGFloat)->CGFloat{290+(0.100-v)*9600}
box(pu(-0.025),pv(0.1),0.056*9600,0.05*9600,c("F7F8FA"))
for arr in data["span"] as! [[Any]] {
    let x=pu(val(arr[0])), y=pv(val(arr[1])), b=pv(val(arr[2]))
    box(x-0.55,y,1.14,b-y,c(arr[3] as! String))
}
let f = data["front"] as! [NSNumber], r = data["right"] as! [NSNumber]
let rx=pu(val(r[1])), ry=pv(val(r[0]))
let fx=pu(val(f[1])), fy=pv(val(f[0]))
arrow(fx,289,fx,fy-9,green)
dot(fx,fy,7,green)
arrow(rx-(ry-290),290,rx-9,ry-9,accent)
dot(rx,ry,7,accent)
label("正面",fx+20,315,24,green,bold)
label("右前 45°",rx-(ry-290)-16,313,24,accent,bold,1)
label("外折片",840,376,24,ink,bold)
line(820,375,693,338,grey,2)
dot(691,338,5,white)
label("内折片",92,486,24,ink,bold)
line(193,487,286,487,grey)
dot(286,487,5,white)
label("后方肤色面",590,713,24,ink,bold)
line(275,730,371,730,grey,3)
line(275,723,275,737,grey,2)
line(371,723,371,737,grey,2)
label("0.010",322,700,20,grey,med,0.5)
label("正面视线先遇外折片，斜向视线从两片之间穿过。",76,804,24,grey)
label("B   右前 45° 投影空隙 0.00856",1005,192,35,ink,bold)
label("同高截线  ·  最近表面深度  ·  柱色取首个交点的底色",1005,242,25,grey)
func px(_ v:CGFloat)->CGFloat{1100+(v-490)*17.65}
func py(_ v:CGFloat)->CGFloat{700-(v-0.025)*7200}
box(px(504.5),py(0.080),12*17.65,396,c("FDEDF0"))
for i in 3...8{
 let v=CGFloat(i)*0.01
 line(1086,py(v),1822,py(v),linec)
 label(String(format:"%.2f",Double(v)),1070,py(v),21,grey,med,1)
}
for row in data["depth"] as! [[Any]] {
 let x=px(val(row[0])), y=py(val(row[1]))
 box(x-7.9,y,15.8,700-y,c(row[2] as! String))
}
for val in [490,500,505,510,516,520,530] {
 let x=px(CGFloat(val))
 label(String(val),x,725,21,[505,516].contains(val) ? accent:grey,bold,0.5)
}
let mid=px(510.5)
label("505 – 516",mid,376,26,accent,bold,0.5)
label("12 像素",mid,414,24,accent,med,0.5)
line(mid,455,mid,617,accent,2)
dot(mid,617,5,accent)
label("第 678 行，缺口内先碰到肤色面。数值越大越靠近镜头。",1005,804,24,grey)
box(40,866,1840,675,white)
label("C   正面穿过衣物的射线",76,918,35,ink,bold)
label("从前到后    →    蓝色为成对交点之间的区间，白色为空隙",1834,919,24,grey,med,1)
func ax(_ v:CGFloat)->CGFloat{444+(0.110-v)*7350}
let edge:CGFloat=1546.5
let cols:[CGFloat]=[0.1,0.08,0.06,0.04,0.02,0,-0.02]
label("位置",77,983,23,grey)
label("像素 x, y",258,983,23,grey)
label("交点数量",1654,983,23,grey)
for z in cols{
 label(String(format:"%.2f",Double(z)),ax(z),983,22,grey,med,0.5)
 line(ax(z),1005,ax(z),1467,linec,1.2)
}
for (i,rec) in (data["rows"] as! [[String:Any]]).enumerated(){
 let y:CGFloat=1038+CGFloat(i)*50
 let hits=rec["hits"] as! [NSNumber]
 label(rec["name"] as! String,77,y,25,ink,bold)
 label("\(rec["x"]!), \(rec["y"]!)",258,y,23,grey)
 line(444,y,edge,y,linec,1.2)
 for j in stride(from:0,to:hits.count,by:2){
    let start=ax(val(hits[j])), stop=ax(val(hits[j+1]))
    box(start,y-12,stop-start,24,blue)
 }
 label("\(hits.count)",1700,y,24,hits.count==2 ? accent:green,bold,0.5)
}
line(76,1474,1834,1474,linec)
label("正面与右前 45° 均沿用 860 × 1520 的正交机位，像素从左上角 0 起算。单条射线只能证明局部分层，无法判定部件可整体拆卸。",76,1506,22,grey)
let out=URL(fileURLWithPath:#filePath).deletingLastPathComponent().appendingPathComponent("sections.png")
let dest=CGImageDestinationCreateWithURL(out as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(dest,ctx.makeImage()!,nil)
precondition(CGImageDestinationFinalize(dest))

