// Render geometric paths and labels from stdin in memory. Input contains no photographs or renders.
import Foundation
import CoreGraphics
import CoreText
import ImageIO

struct Op:Decodable {
 let task:String, color:Int
 let values:[CGFloat]
 let paths:[[[CGFloat]]]?
 let text:String?
}
struct Plot:Decodable {
 let w:Int,h:Int,name:String,ops:[Op]
}
let plots=try JSONDecoder().decode([Plot].self,from:FileHandle.standardInput.readDataToEndOfFile())
let cs=CGColorSpace(name:CGColorSpace.sRGB)!
func ink(_ c:Int)->CGColor{
 let v={(n:Int) in CGFloat((c >> n) & 255)/255}
 return CGColor(colorSpace:cs,components:[v(16),v(8),v(0),1])!
}
for plot in plots {
 let H=CGFloat(plot.h)
 let ctx=CGContext(data:nil,width:plot.w,height:plot.h,bitsPerComponent:8,bytesPerRow:0,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
 ctx.setLineJoin(.round)
 ctx.setLineCap(.round)
 for op in plot.ops {
  let a=op.values
  func rect()->CGRect { CGRect(x:a[0],y:H-a[1]-a[3],width:a[2],height:a[3]) }
  ctx.setFillColor(ink(op.color))
  ctx.setStrokeColor(ink(op.color))
  switch op.task {
    case "box":ctx.fill(rect())
    case "clip":ctx.saveGState();ctx.clip(to:rect())
    case "endclip":ctx.restoreGState()
    case "circle":ctx.fillEllipse(in:rect())
    case "line":
      ctx.setLineWidth(a[4])
      if a.count>5 {ctx.setLineDash(phase:0,lengths:[a[5],a[5]])}
      ctx.move(to:CGPoint(x:a[0],y:H-a[1]));ctx.addLine(to:CGPoint(x:a[2],y:H-a[3]))
      ctx.strokePath();ctx.setLineDash(phase:0,lengths:[])
    case "cut":
      ctx.setLineWidth(a[0]);ctx.setStrokeColor(ink(Int(a[1])))
      for loop in op.paths! {
       ctx.move(to:CGPoint(x:loop[0][0],y:H-loop[0][1]))
       for p in loop.dropFirst(){ctx.addLine(to:CGPoint(x:p[0],y:H-p[1]))}
       ctx.closePath()
      }
      ctx.drawPath(using:.eoFillStroke)
    case "type":
      let family=(a[3]>0 ? "PingFangSC-Semibold":"PingFangSC-Medium")
      let attr:[NSAttributedString.Key:Any]=[NSAttributedString.Key(kCTFontAttributeName as String):CTFontCreateWithName(family as CFString,a[2],nil),NSAttributedString.Key(kCTForegroundColorAttributeName as String):ink(op.color)]
      let ln=CTLineCreateWithAttributedString(NSAttributedString(string:op.text!,attributes:attr))
      var asc:CGFloat=0,desc:CGFloat=0
      let len=CGFloat(CTLineGetTypographicBounds(ln,&asc,&desc,nil))
      let x=a[0]-a[4]*len
      if x<0 || x+len>CGFloat(plot.w) || (a.count>5 && len>a[5]) {print("Check label",op.text!,x,len)}
      ctx.textMatrix = .identity
      ctx.textPosition=CGPoint(x:x,y:H-a[1]-(asc-desc)*0.5)
      CTLineDraw(ln,ctx)
    default:fatalError("invalid operation")
  }
 }
 let url=URL(fileURLWithPath:#filePath).deletingLastPathComponent().appendingPathComponent(plot.name+".png")
 let dst=CGImageDestinationCreateWithURL(url as CFURL,"public.png" as CFString,1,nil)!
 CGImageDestinationAddImage(dst,ctx.makeImage()!,nil)
 precondition(CGImageDestinationFinalize(dst))
 print(plot.name)
}

