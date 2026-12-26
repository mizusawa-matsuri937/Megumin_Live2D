import AppKit
import CoreText
import ImageIO
// All strokes are original section polylines in C01 projected coordinates.
struct Plot:Decodable {
    let preserved,old,new,fit:[[[CGFloat]]]
}
let data=try! JSONDecoder().decode([Plot].self,from:FileHandle.standardInput.readDataToEndOfFile())
let cs=CGColorSpace(name:CGColorSpace.sRGB)!
func ink(_ c:Int) -> CGColor {
    let v = {(n:Int) in CGFloat((c >> n) & 255)/255}
    return CGColor(colorSpace:cs,components:[v(16),v(8),v(0),1])!
}
let paper=ink(0xF2F5F8),blue=ink(0x1A3244),slate=ink(0x506374),red=ink(0xA7304D),green=ink(0x117A77),light=ink(0xC4D0DA),violet=ink(0x5A4A93)
let med="PingFangSC-Medium",bold="PingFangSC-Semibold"
let W:CGFloat=1940,H:CGFloat=1860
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
label("袖口纵剖   /   原始衣袖与加深后的内壁",76,72,47,blue,bold)
label("C2-4   ·   同一切面与比例   ·   单位 BU",1892,72,27,slate,med,1)
box(46,131,1846,2,light)
let sc:CGFloat=5190
for j in 0...1 {
    let x:CGFloat=CGFloat(180+j*858)
    label(j==0 ? "C01    原腕与袖底连成一体" : "新内壁    前臂保持独立",x+408,185,33,j==0 ? red:green,bold,0.5)
    for i in 0...1 {
        let top:CGFloat=CGFloat(239+i*715)
        let y=top+309
        let d=data[i]
        if j==0 {
            label(i==0 ? "右袖":"左袖",99,y-24,40,blue,bold,0.5)
            label(i==0 ? "−Y":"+Y",99,y+29,28,slate,med,0.5)
        }
        box(x,top,824,696,ink(0xffffff))
        func xx(_ s:CGFloat)->CGFloat {x+224+s*sc}
        g.saveGState()
        g.clip(to:CGRect(x:x+28,y:H-(top+627),width:765,height:603))
        g.setStrokeColor(light);g.setLineWidth(1.1);g.setLineDash(phase:0,lengths:[6,8])
        for s in [CGFloat(0),0.020,0.056,0.086] {
            g.strokeLineSegments(between:[CGPoint(x:xx(s),y:H-top),CGPoint(x:xx(s),y:H-top-620)])
        }
        g.strokeLineSegments(between:[CGPoint(x:x,y:H-y),CGPoint(x:x+807,y:H-y)])
        g.setLineDash(phase:0,lengths:[]);g.setLineCap(.round)
        func draw(_ seg:[[[CGFloat]]],_ c:CGColor,_ w:CGFloat){
            g.setLineWidth(w); g.setStrokeColor(c)
            let pts=seg.flatMap{$0.map{CGPoint(x:xx($0[0]),y:H-y+$0[1]*sc)}}
            g.strokeLineSegments(between:pts)
        }
        draw(d.preserved,blue,5)
        if j==0 {draw(d.old,red,5)}
        else {draw(d.new,green,5);draw(d.fit,violet,4.4)}
        g.restoreGState()
        for (s,t) in [(CGFloat(0),"腕口"),(0.020,"0.020"),(0.056,"0.056"),(0.086,"0.086")] {
            label(t,xx(s),top+658,24,slate,med,0.5)
        }
    }
}
for (i,x) in [CGFloat(63),367,699,1034].enumerated(){
    box(x,1721,43,5,[blue,red,green,violet][i])
    label(["保留的原袖","移除的旧网格","新增袖内壁","已定位的 H02-S 裸手与前臂"][i],x+61,1724,26,blue)
}
box(1588,1722,0.02*sc,5,blue); label("0.02 BU",1734,1724,25,slate)
label("左端朝手指，右端朝肘。通过腕部定位轴切取三角面交线，图中不含独立手套。",63,1802,28,slate)
let out=URL(fileURLWithPath:FileManager.default.currentDirectoryPath).appendingPathComponent("sections.png")
let dest=CGImageDestinationCreateWithURL(out as CFURL,"public.png" as CFString,1,nil)!
CGImageDestinationAddImage(dest,g.makeImage()!,nil)
precondition(CGImageDestinationFinalize(dest))
