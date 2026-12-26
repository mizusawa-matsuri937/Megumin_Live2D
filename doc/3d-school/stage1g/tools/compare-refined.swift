// Usage: run compiled binary in stage1g. Read only named source images. Geometric placement only.
import AppKit
import ImageIO
struct Source {
    let id, label, file: String
    let eyes: [CGFloat]
    let image: CGImage
    var eyeDistance: CGFloat { hypot(eyes[2]-eyes[0],eyes[3]-eyes[1]) }
    var tilt: CGFloat { atan2(eyes[3]-eyes[1],eyes[2]-eyes[0]) }
    init(_ id:String, _ label:String, _ file:String, _ eyes:[CGFloat]) {
        self.id=id;self.label=label;self.file=file;self.eyes=eyes
        let src=CGImageSourceCreateWithURL(URL(fileURLWithPath:file) as CFURL,nil)!
        image=CGImageSourceCreateImageAtIndex(src,0,nil)!
    }
}
let canon=Source("基准","官方 Live2D","NanoBanana/01_live2d.png",[141.5,152,185.5,149])
let a3=Source("原稿","A3 脱帽正面","inputs/front.png",[522,524,733.5,524])

let output="refined/compare/"
try FileManager.default.createDirectory(atPath:output,withIntermediateDirectories:true)
typealias G=CGFloat
func col(_ rgb:UInt32)->NSColor {
    return NSColor(srgbRed:G((rgb>>16)&255)/255,green:G((rgb>>8)&255)/255,blue:G(rgb&255)/255,alpha:1)
}
let plum:UInt32=0x392734, muted:UInt32=0x6C5D62, rose:UInt32=0x9C3349, paper:UInt32=0xF7F4EF, rule:UInt32=0xDAD0CD, white:UInt32=0xFFFFFF
class Sheet {
    let w,h:G
    let ctx:CGContext
    init(_ width:G,_ height:G) {
        w=width;h=height
        ctx=CGContext(data:nil,width:Int(width),height:Int(height),bitsPerComponent:8,bytesPerRow:0,space:CGColorSpace(name:CGColorSpace.sRGB)!,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
        NSGraphicsContext.current=NSGraphicsContext(cgContext:ctx,flipped:false)
        rect(0,0,w,h,paper)
    }
    func rect(_ x:G,_ y:G,_ a:G,_ b:G,_ color:UInt32) {
        ctx.setFillColor(col(color).cgColor);ctx.fill(CGRect(x:x,y:h-y-b,width:a,height:b))
    }
    func label(_ str:String,_ x:G,_ y:G,_ size:G,_ color:UInt32=plum,_ bold:Bool=false,_ center:Bool=false) {
        let font=NSFont(name:bold ? "PingFangSC-Semibold":"PingFangSC-Regular",size:size) ?? NSFont.systemFont(ofSize:size,weight:bold ? .bold:.regular)
        let rich=NSAttributedString(string:str,attributes:[.foregroundColor:col(color),.font:font])
        let s=rich.size()
        if x+(center ? s.width/2:s.width)>w+1 {print("Check text:",str)}
        rich.draw(at:CGPoint(x:center ? x-s.width/2:x,y:h-y-s.height/2))
    }
    func title(_ code:String,_ title:String,_ note:String) {
        rect(0,0,w,9,rose);label(code,40,65,30,rose,true);rect(103,43,2,43,rule)
        label(title,128,64,39,plum,true)
        label(note,40,122,24,muted)
    }
    func crop(_ f:Source,_ x:G,_ y:G,_ a:G,_ b:G,_ D:G,_ ey:G) {
        let e=f.eyes,sc=D/f.eyeDistance
        rect(x,y,a,b,white)
        ctx.saveGState()
        ctx.clip(to:CGRect(x:x,y:h-y-b,width:a,height:b))
        ctx.translateBy(x:x+a/2,y:h-y-ey)
        ctx.rotate(by:f.tilt);ctx.scaleBy(x:sc,y:sc)
        ctx.interpolationQuality = .high
        ctx.draw(f.image,in:CGRect(x:-(e[0]+e[2])/2,y:(e[1]+e[3])/2-G(f.image.height),width:G(f.image.width),height:G(f.image.height)))
        ctx.restoreGState()
    }
    func caption(_ f:Source,_ x:G,_ y:G,_ width:G) {
        rect(x,y,width,64,white);rect(x,y,7,64,rose)
        label(f.id+"   /   "+f.label,x+25,y+31,26,plum,true)
        rect(x+7,y+63,width-7,1,rule)
    }
    func ticks(_ x:G,_ y:G,_ width:G) {
        rect(x,y-1.5,13,3,rose);rect(x+width-13,y-1.5,13,3,rose)
    }
    func finish(_ name:String,_ foot:String) {
        rect(40,h-77,w-80,1,rule);label(foot,40,h-40,22,muted)
        let dst=CGImageDestinationCreateWithURL(URL(fileURLWithPath:output+name+".png") as CFURL,"public.png" as CFString,1,nil)!
        CGImageDestinationAddImage(dst,ctx.makeImage()!,nil)
        precondition(CGImageDestinationFinalize(dst)); NSGraphicsContext.current=nil
    }
}

let one=Source("01","细白弧与渐变红瞳","refined/01/front.png",[522,519,733,519])
let two=Source("02","柔和眉眼与淡腮红","refined/02/front.png",[522,522,733,522])
let three=Source("03","微收眼形与细笑线","refined/03/front.png",[523,523,732,523])
let four=Source("04","原画脸部特写延伸","refined/04/front.png",[516,534,744,534])
let all=[canon,a3,one,two,three,four]
func grid(_ refs:[Source], name:String, id:String, title:String, lead:String, foot:String, cols:Int, card:G, ht:G, D:G, eyeY:G, ticks:Bool){
    let rows=(refs.count+cols-1)/cols, gap:G=18
    let sheet=Sheet(80+G(cols)*(card+gap)-gap, 162+G(rows)*(ht+64+gap)+82)
    sheet.title(id,title,lead)
    for (i,f) in refs.enumerated(){
        let x=40+G(i%cols)*(card+gap),y=162+G(i/cols)*(ht+64+gap)
        sheet.caption(f,x,y,card)
        sheet.crop(f,x,y+64,card,ht,D,eyeY)
        if ticks {sheet.ticks(x,y+64+eyeY,card)}
    }
    sheet.finish(name,foot)
}
grid(all,name:"1-faces",id:"A",title:"正面  /  神态与脸型",lead:"上排前两张作参照。四个新版本依次编号 01 至 04，比较两眼、脸颊和嘴角。",foot:"统一虹膜中心距与眼线高度。官方图是 335 × 295 原画局部放大，保留帽影。只做整图平移、等比缩放和眼线校平。",cols:3,card:626,ht:528,D:214,eyeY:228,ticks:false)
grid(all,name:"2-eyes",id:"B",title:"眉眼  /  眼尾、红瞳与下眼白",lead:"同一眼距观察外眼角的转折、虹膜下缘留白，以及高光的位置和大小。",foot:"两侧短线标出对齐的眼线。原画像素有限，留白和高光宜看整体关系。未做锐化或补绘。",cols:2,card:960,ht:363,D:396,eyeY:240,ticks:true)
grid(all,name:"3-silhouettes",id:"C",title:"整体  /  刘海、发顶与双鬓",lead:"以眼睛为基准看发型的宽度、刘海落点和两条长鬓向内收拢的幅度。",foot:"只展示头部与鬓发所在区域。原画帽冠和帽檐外侧超出画框，脱帽后的头顶体积属于推断。",cols:3,card:614,ht:844,D:149,eyeY:356,ticks:true)
grid([one,canon,four],name:"4-closeup",id:"D",title:"两种眼神  /  官方原画居中",lead:"看上睑的走势、眼底的留白和微笑的弧度。两侧的版本都保留了斜落刘海。",foot:"左为 01，右为 04。只按虹膜中心对齐。原画仍有佩帽时的阴影。",cols:3,card:660,ht:614,D:269,eyeY:282,ticks:false)
