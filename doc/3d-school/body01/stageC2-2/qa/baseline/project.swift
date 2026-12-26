// C2-2. Draw vector diagnostics + original mesh projections passed on stdin.
import AppKit
import CoreText
import ImageIO

struct Command: Decodable {
    let kind: String
    var xy: [[CGFloat]]
    var color: String
    var size: CGFloat
    var label: String?
    var face: String?
    var align: String?
}
struct Page: Decodable {
    var name: String
    var width: Int
    var height: Int
    var commands: [Command]
}
let cs = CGColorSpace(name:CGColorSpace.sRGB)!
func color(_ str: String) -> CGColor {
    let c=Int(str,radix:16)!
    let val={(i:Int) in CGFloat((c>>i)&255)/255}
    return CGColor(colorSpace:cs,components:[val(16),val(8),val(0),1])!
}

let pages = try JSONDecoder().decode([Page].self,from:FileHandle.standardInput.readDataToEndOfFile())
for page in pages {
    let dest=URL(fileURLWithPath:FileManager.default.currentDirectoryPath).appendingPathComponent(page.name+".png")
    let g=CGContext(data:nil,width:page.width,height:page.height,bitsPerComponent:8,bytesPerRow:0,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
    g.setFillColor(color("F5F8FA"))
    g.fill(CGRect(x:0,y:0,width:CGFloat(page.width),height:CGFloat(page.height)))
    g.setLineJoin(.round)
    g.setLineCap(.round)
    let h=CGFloat(page.height)
    let w=CGFloat(page.width)
    for cmd in page.commands {
        let a=cmd.xy[0]
        let ink=color(cmd.color)
        switch cmd.kind {
        case "map":
            let intW = Int(cmd.xy[1][0])
            let intH = Int(cmd.xy[1][1])
            let bytes = Data(base64Encoded:cmd.label!)!
            let provider=CGDataProvider(data: bytes as CFData)!
            let pixels=CGImage(width:intW,height:intH,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:intW*4,space:cs,bitmapInfo:CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),provider:provider,decode:nil,shouldInterpolate:false,intent:.defaultIntent)!
            g.draw(pixels,in:CGRect(x:a[0],y:h-a[1]-CGFloat(intH),width:CGFloat(intW),height:CGFloat(intH)))
        case "text":
            let attrs:[NSAttributedString.Key:Any] = [
                NSAttributedString.Key(kCTFontAttributeName as String):CTFontCreateWithName(("PingFangSC-"+(cmd.face ?? "Regular")) as CFString,cmd.size,nil),
                NSAttributedString.Key(kCTForegroundColorAttributeName as String):ink]
            let l=CTLineCreateWithAttributedString(NSAttributedString(string:cmd.label!,attributes:attrs))
            var asc:CGFloat=0,desc:CGFloat=0
            let len=CGFloat(CTLineGetTypographicBounds(l,&asc,&desc,nil))
            let x=a[0] - (cmd.align=="right" ? len : cmd.align=="center" ? len*0.5 : 0)
            precondition(x>=0 && x+len<w && a[1]>0 && a[1]<h, "Overflow "+cmd.label!)
            g.textMatrix = .identity
            g.textPosition=CGPoint(x:x,y:h-a[1]-(asc-desc)*0.5)
            CTLineDraw(l,g)
        case "box":
            let b=cmd.xy[1]
            g.setFillColor(ink)
            g.fill(CGRect(x:a[0],y:h-a[1]-b[1],width:b[0],height:b[1]))
        case "fill","line":
            g.beginPath()
            g.move(to:CGPoint(x:a[0],y:h-a[1]))
            for v in cmd.xy.dropFirst(){g.addLine(to:CGPoint(x:v[0],y:h-v[1]))}
            if cmd.kind=="fill" {
                g.closePath()
                g.setFillColor(ink)
                g.fillPath()
            } else {
                g.setStrokeColor(ink)
                g.setLineWidth(cmd.size)
                g.strokePath()
            }
        default:
            fatalError(cmd.kind)
        }
    }
    let out=CGImageDestinationCreateWithURL(dest as CFURL,"public.png" as CFString,1,nil)!
    CGImageDestinationAddImage(out,g.makeImage()!,nil)
    precondition(CGImageDestinationFinalize(out))
    print(page.name)
}

