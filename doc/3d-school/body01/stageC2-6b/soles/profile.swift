import AppKit
import CoreText
import ImageIO
// All data are measured section segments and face coordinates supplied by check.py.
struct Figure: Decodable {
    let center:[CGFloat], new:[CGFloat]
    let oldHeel:[[[CGFloat]]], heel:[[[CGFloat]]]
    let oldLong:[[[CGFloat]]], longitudinal:[[[CGFloat]]]
    let outline:[[[CGFloat]]], contact:[[[CGFloat]]]
    let count:Int
}
let data=try! JSONDecoder().decode([Figure].self,from:FileHandle.standardInput.readDataToEndOfFile())
let cs=CGColorSpace(name:CGColorSpace.sRGB)!
func ink(_ c:Int) -> CGColor {
    let v = {(n:Int) in CGFloat((c >> n) & 255)/255}
    return CGColor(colorSpace:cs,components:[v(16),v(8),v(0),1])!
}
let paper=ink(0xF2F5F8),blue=ink(0x1A3244),slate=ink(0x506374),red=ink(0xA7304D),green=ink(0x117A77),light=ink(0xC4D0DA),violet=ink(0x5A4A93)
let med="PingFangSC-Medium",bold="PingFangSC-Semibold"
let W:CGFloat=1940,H:CGFloat=1580
let g=CGContext(data:nil,width:Int(W),height:Int(H),bitsPerComponent:8,bytesPerRow:0,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
func box(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat,_ c:CGColor){
    g.setFillColor(c);g.fill(CGRect(x:x,y:H-y-h,width:w,height:h))
}
func label(_ text:String,_ x:CGFloat,_ y:CGFloat,_ s:CGFloat,_ c:CGColor,_ face:String=med,_ align:CGFloat=0) {
    let at:[NSAttributedString.Key:Any]=[NSAttributedString.Key(kCTFontAttributeName as String):CTFontCreateWithName(face as CFString,s,nil),NSAttributedString.Key(kCTForegroundColorAttributeName as String):c]
    let line=CTLineCreateWithAttributedString(NSAttributedString(string:text,attributes:at))
    var a:CGFloat=0,d:CGFloat=0
    let len=CGFloat(CTLineGetTypographicBounds(line,&a,&d,nil))
    let xx=x-align*len
    precondition(xx>=0 && xx+len<W)
    g.textMatrix = .identity; g.textPosition=CGPoint(x:xx,y:H-y-(a-d)/2)
    CTLineDraw(line,g)
}
box(0,0,W,H,paper)
let white=ink(0xffffff), sea=ink(0xcceee9), ghost=ink(0xe2e9ed)
func stroke(_ segments:[[[CGFloat]]],_ tr:([CGFloat])->CGPoint,_ width:CGFloat,_ color:CGColor){
    g.setStrokeColor(color)
    g.setLineWidth(width)
    g.setLineCap(.round)
    g.strokeLineSegments(between:segments.flatMap{$0.map(tr)})
}
func dot(_ p:CGPoint,_ c:CGColor){
    g.setFillColor(white)
    g.fillEllipse(in:CGRect(x:p.x-10,y:p.y-10,width:20,height:20))
    g.setFillColor(c)
    g.fillEllipse(in:CGRect(x:p.x-7,y:p.y-7,width:14,height:14))
}
box(46,44,8,53,red)
label("双靴着地   /   C26 与 C26b 实测",76,72,47,blue,bold)
box(1161,70,54,5,red)
label("C26 原底",1232,72,27,red,bold)
box(1411,70,54,5,green)
label("C26b 修整后",1482,72,27,green,bold)
label("单位  BU",1888,72,26,slate,med,1)
box(46,131,1846,2,light)
for j in 0...1{
    let x:CGFloat=235+CGFloat(j)*838
    let item=data[j], side:CGFloat=j==0 ? -1 : 1
    label(j==0 ? "角色右靴   −Y" : "角色左靴   +Y",x+410,180,32,blue,bold,0.5)
    for row in 0...2 {
        let y:CGFloat=[226,623,1020][row]
        let high:CGFloat=row==2 ? 445:381
        box(x,y,819,high,white)
        if j==0{
            label(["纵剖面","鞋跟横切","接地范围"][row],119,y+high/2-23,30,blue,bold,0.5)
            label(["Z 放大 4 倍","Z 放大 4 倍","平面原比例"][row],119,y+high/2+23,23,slate,med,0.5)
        }
        if row==2{
            label("Z = 0    ·    "+String(item.count)+" 个水平三角面",x+31,y+42,25,green,bold)
            func mapGround(_ p:[CGFloat])->CGPoint{
                CGPoint(x:x+415+(p[0]-50)*5.72, y:H-y-244+(p[1]-side*68)*5.72)
            }
            stroke(item.outline,mapGround,3.6,slate)
            g.setFillColor(green)
            g.setStrokeColor(green)
            g.setLineWidth(0.8)
            for t in item.contact{
                let pts=t.map(mapGround)
                g.beginPath()
                g.move(to:pts[0]);g.addLine(to:pts[1]);g.addLine(to:pts[2]);g.closePath()
                g.drawPath(using:.fillStroke)
            }
            dot(mapGround(item.center),red)
            continue
        }
        let y0=y+313
        let cross=row==1
        let center:CGFloat=cross ? side*67:50
        let sc:CGFloat=cross ? 12.75:5.72
        let step:CGFloat=cross ? 2:5
        func project(_ p:[CGFloat])->CGPoint{
            CGPoint(x:x+435+(p[0]-center)*sc, y:H-y0+p[1]*sc*4)
        }
        for l in 0...2{
            let b=CGFloat(l)*step
            let lineY=y0-sc*4*b
            box(x+76,lineY,719,2,l==0 ? light : ghost)
            label(l==0 ? "0" : String(format:"%.3f",b/1000),x+67,lineY,19,slate,med,1)
        }
        g.saveGState()
        g.clip(to:CGRect(x:x+77,y:H-y0-14,width:716,height:263))
        stroke(cross ? item.oldHeel : item.oldLong,project,4.8,red)
        stroke(cross ? item.heel : item.longitudinal,project,4.8,green)
        if cross{
            dot(project(Array(item.center[1...])),red)
            dot(project(Array(item.new[1...])),green)
        }
        g.restoreGState()
        if cross{
            label(String(format:"X = %.6f",item.center[0]/1000),x+31,y+36,23,slate)
            label(String(format:"原低点   %.6f  →  %.6f",item.center[2]/1000,item.new[2]/1000),x+786,y+36,23,blue,bold,1)
            label(j==0 ? "外侧" : "内侧",x+115,y+350,23,slate,med,0.5)
            label(j==0 ? "内侧" : "外侧",x+753,y+350,23,slate,med,0.5)
        }else{
            label(j==0 ? "Y = −0.066" : "Y = +0.066",x+31,y+36,23,slate)
            label("后跟",x+221,y+350,23,slate,med,0.5)
            label("前掌",x+614,y+350,23,slate,med,0.5)
        }
    }
}
label("红点标记原最低点。底图灰线取 Z = 0.0089 的轮廓，绿色为三顶点均落地的实际三角面。靴尖朝右。",48,1524,27,slate)
let out=URL(fileURLWithPath:FileManager.default.currentDirectoryPath).appendingPathComponent("contact.png")
let dest=CGImageDestinationCreateWithURL(out as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(dest,g.makeImage()!,nil)
precondition(CGImageDestinationFinalize(dest))
