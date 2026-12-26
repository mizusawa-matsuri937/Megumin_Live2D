import AppKit
import CoreText
import ImageIO
// All strokes are original section polylines in C01 projected coordinates.
struct Plot:Decodable {
    let segments:[[[[CGFloat]]]];let line:[[CGFloat]]
}
let data=try! JSONDecoder().decode([Plot].self,from:FileHandle.standardInput.readDataToEndOfFile())
let cs=CGColorSpace(name:CGColorSpace.sRGB)!
func ink(_ c:Int) -> CGColor {
    let v = {(n:Int) in CGFloat((c >> n) & 255)/255}
    return CGColor(colorSpace:cs,components:[v(16),v(8),v(0),1])!
}
let paper=ink(0xF2F5F8),blue=ink(0x1A3244),slate=ink(0x506374),red=ink(0xA7304D),green=ink(0x117A77),light=ink(0xC4D0DA),violet=ink(0x5A4A93)
let med="PingFangSC-Medium",bold="PingFangSC-Semibold"
let W:CGFloat=1940,H:CGFloat=1850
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
box(46,44,8,53,red)
label("腰带端部   /   黑襟内侧压边",76,72,48,blue,bold)
label("水平切面   Z = 0.682 BU    ·    四图同倍率",1887,72,28,slate,med,1)
box(46,131,1846,2,light)
let sc:CGFloat=24900
for j in 0...1{
    let x=CGFloat(165+j*865)
    label(j==0 ? "第一版    视线穿过带端上方" : "第二版    内贴边遮住带端",x+410,183,31,j==0 ? red:green,bold,0.5)
    for i in 0...1{
        let t=CGFloat(228+i*719)
        let d=data[2*i+j]
        if j==0{
            label(i==0 ? "右襟":"左襟",87,t+300,35,blue,bold,0.5)
            label(i==0 ? "−Y":"+Y",87,t+349,25,slate,med,0.5)
        }
        box(x,t,829,700,ink(0xffffff))
        let y0:CGFloat=i==0 ? -0.045:0.042
        func point(_ pt:[CGFloat])->CGPoint {
            CGPoint(x:x+414+(pt[1]-y0)*sc,y:H-(t+349)+(pt[0]-(i==0 ? 0.081:0.083))*sc)
        }
        g.saveGState()
        g.clip(to:CGRect(x:x+18,y:H-(t+672),width:793,height:647))
        g.setLineCap(.round)
        for (k,f) in d.segments.enumerated(){
            g.setStrokeColor([blue,green,red,ink(0x995423)][k])
            g.setLineWidth([5.5,5.5,5.0,5.0][k])
            let pts=f.flatMap{$0.map(point)}
            g.strokeLineSegments(between:pts)
        }
        let line=d.line.map(point)
        g.setStrokeColor(violet);g.setLineWidth(3.6)
        g.setLineDash(phase:0,lengths:[10,10]);g.strokeLineSegments(between:line)
        g.setFillColor(violet)
        g.fillEllipse(in:CGRect(x:line[0].x-8,y:line[0].y-8,width:16,height:16))
        g.restoreGState()
    }
}
for (i,x) in [CGFloat(61),347,619,892,1171].enumerated(){
    box(x,1712,42,5,[blue,green,red,ink(0x995423),violet][i])
    label(["保留原襟","黑襟内侧","粉衫表面","皮带","52° 视线与落点"][i],x+55,1714,25,blue)
}
box(1552,1712,0.005*sc,5,blue);label("0.005 BU",1691,1714,25,slate)
label("图上方为角色正前。两列使用相同的皮带、外襟与斜向射线，圆点表示第一处命中。",63,1792,27,slate)
let out=URL(fileURLWithPath:FileManager.default.currentDirectoryPath).appendingPathComponent("relief.png")
let dest=CGImageDestinationCreateWithURL(out as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(dest,g.makeImage()!,nil)
precondition(CGImageDestinationFinalize(dest))
