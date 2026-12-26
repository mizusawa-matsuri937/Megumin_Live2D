import AppKit
import CoreText
import ImageIO
struct Chart:Decodable{
    let image:Data;let w,h:Int
    let polygons:[[[[CGFloat]]]]
    let top,bottom,cord:[CGFloat]
    let valid:[Bool]
}
let d=try! JSONDecoder().decode(Chart.self,from:FileHandle.standardInput.readDataToEndOfFile())
let cs=CGColorSpace(name:CGColorSpace.sRGB)!
func ink(_ c:Int) -> CGColor {
    let v = {(n:Int) in CGFloat((c >> n) & 255)/255}
    return CGColor(colorSpace:cs,components:[v(16),v(8),v(0),1])!
}
let paper=ink(0xF5F7FA),blue=ink(0x16344C),slate=ink(0x486479),red=ink(0x9F3056),green=ink(0x00887E),light=ink(0xC9D5DD),white=ink(0xFFFFFF)
let med="PingFangSC-Medium",bold="PingFangSC-Semibold"
let W:CGFloat=2000,H:CGFloat=1540
let g=CGContext(data:nil,width:Int(W),height:Int(H),bitsPerComponent:8,bytesPerRow:0,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
func box(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat,_ c:CGColor){
    g.setFillColor(c);g.fill(CGRect(x:x,y:H-y-h,width:w,height:h))
}
func label(_ text:String,_ x:CGFloat,_ y:CGFloat,_ s:CGFloat,_ c:CGColor,_ face:String=med,_ align:CGFloat=0){
    let at:[NSAttributedString.Key:Any]=[NSAttributedString.Key(kCTFontAttributeName as String):CTFontCreateWithName(face as CFString,s,nil),NSAttributedString.Key(kCTForegroundColorAttributeName as String):c]
    let line=CTLineCreateWithAttributedString(NSAttributedString(string:text,attributes:at))
    var a:CGFloat=0,b:CGFloat=0
    let len=CGFloat(CTLineGetTypographicBounds(line,&a,&b,nil))
    let xx=x-align*len
    precondition(xx>=0 && xx+len<W)
    g.textMatrix = .identity
    g.textPosition=CGPoint(x:xx,y:H-y-(a-b)/2)
    CTLineDraw(line,g)
}
box(0,0,W,H,paper)
box(45,42,8,55,red)
label("C01    上衣轮廓与四处连接",78,71,49,blue,bold)
label("C2-5   /   角色自身方向   /   单位 BU",1955,71,28,slate,med,1)
box(45,132,1910,2,light)
label("沿水平射线展开的最外层底色",48,188,32,blue,bold)
label("白线标出披肩上下边与编绳中线，前扣遮挡区用虚线插值。",1955,188,25,slate,med,1)
let rect=CGRect(x:155,y:H-808,width:1770,height:559)
let provider=CGDataProvider(data:d.image as CFData)!
let img=CGImage(width:d.w,height:d.h,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:d.w*4,space:cs,bitmapInfo:CGBitmapInfo(rawValue:CGImageAlphaInfo.premultipliedLast.rawValue),provider:provider,decode:nil,shouldInterpolate:false,intent:.defaultIntent)!
g.interpolationQuality = .none;g.draw(img,in:rect)
func xdeg(_ i:Int)->CGFloat {155+(CGFloat(i)+0.5)*1770/720}
func yheight(_ z:CGFloat)->CGFloat {808-559*(z-0.780)/0.19}
for z in [CGFloat(0.78),0.80,0.82,0.84,0.86,0.88,0.90,0.92,0.94,0.96] {
    label(String(format:"%.3f",z),132,yheight(z),24,slate,med,1)
    box(136,yheight(z),18,1,slate)
}
for (i,z) in [d.top,d.bottom,d.cord].enumerated() {
    for k in 1..<720{
        if !d.valid[k] && (k%6>=3){continue}
        let a=CGPoint(x:xdeg(k-1),y:H-yheight(z[k-1]))
        let b=CGPoint(x:xdeg(k),y:H-yheight(z[k]))
        g.setStrokeColor(i==2 ? white : ink(0xFFFEDF));g.setLineCap(.round);g.setLineWidth(i==2 ? 2.8:3.5)
        g.strokeLineSegments(between:[a,b])
    }
}
for (i,t) in ["背  −180°","右侧  −90°","正面  0°","左侧  +90°","背  +180°"].enumerated(){
    let x=xdeg(i*180);box(x,808,1,11,slate)
    label(t,x,855,25,slate,med,0.5)
}
label("原边与新边在水平面上的投影",48,932,32,blue,bold)
for (i,k) in ["保留的原边","新上衣的边"].enumerated() {
    let x=CGFloat(1290+i*328);box(x,930,52,4,i==0 ? blue:green)
    label(k,x+70,932,25,slate)
}
let names=["腰部 · 右前襟回折局部","右袖","左袖","颈部"]
let cent:[[CGFloat]]=[[0.081,-0.038,14900],[0.02760,-0.121,4500],[0.02750,0.1206,4500],[0.044,0,6000]]
for (i,two) in d.polygons.enumerated(){
    let x=CGFloat(273+484*i)
    box(x-228,989,456,440,white)
    label(names[i],x,1034,27,blue,bold,0.5)
    let a=cent[i];let k=a[2]
    g.saveGState();g.clip(to:CGRect(x:x-197,y:H-1405,width:394,height:327))
    for (j,one) in two.enumerated(){
        let pts=one.map{CGPoint(x:x+($0[1]-a[1])*k,y:H-1240+($0[0]-a[0])*k)}
        g.setLineWidth(3.6);g.setLineJoin(.round);g.setStrokeColor(j==0 ? blue:green)
        g.beginPath();g.addLines(between:pts);g.closePath();g.strokePath()
    }
    g.restoreGState()
}
label("四图按部位分别放大，向前为上方。两圈位于不同高度，圈间由新三角面连接。",48,1485,26,slate)
let out=URL(fileURLWithPath:FileManager.default.currentDirectoryPath).appendingPathComponent("profiles.png")
let dest=CGImageDestinationCreateWithURL(out as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(dest,g.makeImage()!,nil)
precondition(CGImageDestinationFinalize(dest))
