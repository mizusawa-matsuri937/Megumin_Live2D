// Usage: python3 -B sections.py --plots | swift chart.swift
import Foundation
import CoreGraphics
import CoreText
import ImageIO
struct Plot: Decodable {
    var sections: [String:[[[Double]]]]
    var cuff: [[[Double]]]
    var Xgap: [Double]
    var center: [Double]
    var img: [[Int]]
    var grid: [Double]
    var sign: Int
}
let pair=try JSONDecoder().decode([String:Plot].self,from:FileHandle.standardInput.readDataToEndOfFile())
let right=pair["right"]!,left=pair["left"]!
let cs=CGColorSpace(name: CGColorSpace.sRGB)!
func color(_ c: Int)->CGColor{
    func v(_ i: Int) -> CGFloat { CGFloat((c >> i) & 255) / 255 }
    return CGColor(colorSpace: cs, components:[v(16),v(8),v(0),1])!
}
let paper=color(0xF1F4F8), navy=color(0x192E40), muted=color(0x526779), rule=color(0xDCE5ED), white=color(0xFFFFFF), crimson=color(0x9D264C),teal=color(0x046F74),link=color(0xC6502E)
let W=1800.0, H=1490.0
let g=CGContext(data:nil,width:Int(W),height:Int(H),bitsPerComponent:8,bytesPerRow:Int(W)*4,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
let face="PingFangSC-Medium",bold="PingFangSC-Semibold"
func box(_ x:Double,_ y:Double,_ w:Double,_ h:Double,_ c:CGColor){
    g.setFillColor(c)
    g.fill(CGRect(x:x,y:H-y-h,width:w,height:h))
}
func label(_ text:String,_ x:Double,_ y:Double,_ size:Double,_ col:CGColor=navy,_ strong:Bool=false,_ align:Double=0){
    let font=CTFontCreateWithName((strong ? bold:face) as CFString,size,nil)
    let attributes=[kCTFontAttributeName:font,kCTForegroundColorAttributeName:col] as CFDictionary
    let line=CTLineCreateWithAttributedString(CFAttributedStringCreate(nil,text as CFString,attributes))
    var asc:CGFloat=0
    var desc:CGFloat=0
    let w=CTLineGetTypographicBounds(line,&asc,&desc,nil)
    let xx=x-align*w
    precondition(xx>0 && xx+w<W)
    g.textPosition=CGPoint(x:xx,y:H-y-(asc-desc)*0.5)
    CTLineDraw(line,g)
}
func line(_ x0:Double,_ y0:Double,_ x1:Double,_ y1:Double,_ c:CGColor,_ w:Double=2){
    g.setLineCap(.round)
    g.setLineWidth(w)
    g.setStrokeColor(c)
    g.move(to:CGPoint(x:x0,y:H-y0)); g.addLine(to:CGPoint(x:x1,y:H-y1));g.strokePath()
}
func circle(_ x:Double,_ y:Double,_ r:Double,_ c:CGColor,_ width:Double=0){
    let rect=CGRect(x:x-r,y:H-y-r,width:r*2,height:r*2)
    if width==0{g.setFillColor(c);g.fillEllipse(in:rect)}
    else {g.setStrokeColor(c);g.setLineWidth(width);g.strokeEllipse(in:rect)}
}
box(0,0,W,H,paper)
box(42,45,9,53,crimson)
label("C01    腿靴网格检查",76,71,48,navy,true)
label("C2-1    /    角色自身左右    /    坐标及距离单位为 0.001 BU",1756,73,26,muted,false,1)
box(42,138,736,621,white)
box(801,138,956,621,white)
box(42,783,1715,660,white)
label("01   右靴前侧纵切",76,186,34,navy,true)
label("Y = −54.111    /    实际轮廓    /    X 向前",76,238,24,muted)
func px(_ x:Double)->Double { 160+(x-39)*6.6 }
func py(_ z:Double)->Double { 680-(z-222)*6.6 }
for z in [230.0,245,255,267,280] {
    label(String(Int(z)),142,py(z),21,muted,false,1)
    line(158,py(z),402,py(z),rule,1.5)
}
label("Z ↑",50,291,21,muted)
label("X  向前 →",298,715,21,muted,false,0.5)
g.saveGState()
g.clip(to:CGRect(x:146,y:H-680,width:288,height:390))
for seg in right.cuff {
    line(px(seg[0][0]),py(seg[0][1]),px(seg[1][0]),py(seg[1][1]),navy,3.2)
}
g.restoreGState()
let xa=px(right.Xgap[0]),xb=px(right.Xgap[1]),dy=py(267)
line(xa,dy,xb,dy,link,6)
for k in [xa,xb] {circle(k,dy,4.8,link)}
line((xa+xb)/2,dy-7,275,304,link)
line(275,304,448,304,link)
label("入口局部间隙",463,303,24,link,true)
label("沿 X 方向宽 3.72",463,342,22,muted)
line(px(61.76),py(255),444,py(255),teal)
circle(px(61.76),py(255),4,teal)
label("内凹已截止",463,py(255),24,teal,true)
label("靴筒与腿共用外轮廓",463,py(255)+38,22,muted)
line(px(70.9),py(241),447,591,crimson)
circle(px(70.9),py(241),4,crimson)
label("系绳截面",463,592,24,crimson,true)
label("局部可见绳与靴面间隙",463,630,22,muted)
label("02   右腿水平截面",839,186,34,navy,true)
label("同一比例    /    X 向上为前方，Y 向右为角色左侧",839,238,24,muted)
func contour(_ key:String,_ x:Double,_ y:Double,_ txt:String,_ tone:CGColor){
    let q=right.sections[key]!,p=q[0]
    let xc=((p.map{$0[0]}.min()!+p.map{$0[0]}.max()!)*0.5)
    let yc=((p.map{$0[1]}.min()!+p.map{$0[1]}.max()!)*0.5)
    func xx(_ p:[Double])->Double {x+3.42*(p[1]-yc)}
    func yy(_ p:[Double])->Double {y-3.42*(p[0]-xc)}
    line(x-142,y,x+142,y,rule,1)
    line(x,y-150,x,y+150,rule,1)
    for loop in q {
        g.setLineJoin(.round)
        g.setLineWidth(3.4)
        g.setStrokeColor(tone)
        g.move(to:CGPoint(x:xx(loop.first!),y:H-yy(loop.first!)))
        for pt in loop.dropFirst(){g.addLine(to:CGPoint(x:xx(pt),y:H-yy(pt)))}
        g.strokePath()
    }
    label("Z  "+key,x,614,24,tone,true,0.5)
    label(txt,x,657,26,navy,true,0.5)
}
contour("314",969,440,"缠带段",teal)
contour("267",1279,440,"靴口翻边",crimson)
contour("190",1588,440,"靴筒中段",navy)
label("三处各一条闭合轮廓。靴口有凹槽，靴筒中段看不到内壁与小腿轮廓。",839,712,22,muted)
label("03   靴底离地高度",78,841,34,navy,true)
label("向上投射 46,697 条有效射线    /    +X 鞋尖向右    /    地面取全模最低水平面",1717,845,24,muted,false,1)
let ramp=[white,color(0xCA2441),color(0xF38B45),color(0xF3CE86),color(0x73BDB6),color(0x3C8F9B),color(0x225A73),color(0x162E48)]
func heat(_ p:Plot,_ x:Double,_ title:String,_ tag:String,_ caption:String){
    let img=p.img, n=img.count, m=img[0].count
    let start=931.0,w=2.30
    let a=x-w*Double(m)/2
    g.setShouldAntialias(false)
    for (j,row) in img.enumerated(){
        for (i,b) in row.enumerated() where b != 0{
            let y=start+Double(p.sign<0 ? j:n-1-j)*w
            box(a+w*Double(i),y,w,w,ramp[b])
        }
    }
    g.setShouldAntialias(true)
    let yj=(abs(p.center[1])-p.grid[1])/p.grid[2]
    let cx=a+w*(0.5+(p.center[0]-p.grid[0])/p.grid[2])
    let cy=start+w*(0.5+(p.sign<0 ? yj:Double(n-1)-yj))
    circle(cx,cy,32,white,8)
    circle(cx,cy,32,crimson,3)
    let dy=(p.sign<0 ? 1.0:-1.0)
    line(cx,cy+dy*30,cx-36,cy+dy*65,white,7)
    line(cx,cy+dy*30,cx-36,cy+dy*65,crimson,3)
    label(title,x-286,903,25,navy,true)
    label(tag,x+286,903,23,crimson,true,1)
    label(caption,x,1272,24,muted,false,0.5)
}
heat(right,485,"右靴","近地占比  0.40%","93 / 23,346    ·    前掌中央距地中位数 2.63")
heat(left,1310,"左靴","近地占比  0.22%","51 / 23,351    ·    前掌中央距地中位数 2.63")
for (i,name) in ["≤ 0.5","0.5 − 1","1 − 2","2 − 3","3 − 4","4 − 6","> 6"].enumerated(){
    let x=241.0+198.0*Double(i)
    box(x,1317,29,23,ramp[i+1])
    label(name,x+43,1328,22,muted)
}
label("红圈标出两只鞋跟内缘的最低点。近地占比取距地 ≤ 0.5 的落点数除以本靴全部有效落点数。",900,1395,25,navy,false,0.5)
label("C01_blender.glb   /   真实三角面与平面求交   /   截面高度取标值加 0.001，避开顶点",47,1468,18,muted)
let url=URL(fileURLWithPath:#filePath).deletingLastPathComponent().appendingPathComponent("charts.png")
let dest=CGImageDestinationCreateWithURL(url as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(dest,g.makeImage()!,nil)
precondition(CGImageDestinationFinalize(dest))

