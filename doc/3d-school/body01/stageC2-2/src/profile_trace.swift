// Draw a silhouette guide from measured 2D projection data. No raster texture or colours are copied.
import AppKit
import ImageIO
let d=URL(fileURLWithPath:#filePath).deletingLastPathComponent().deletingLastPathComponent()
let cs=CGColorSpace(name:CGColorSpace.sRGB)!
while let line=readLine() {
 let meta=try JSONSerialization.jsonObject(with:Data(line.utf8)) as! [String:Any]
 let g=CGContext(data:nil,width:1024,height:1536,bitsPerComponent:8,bytesPerRow:0,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
 g.setFillColor(CGColor(gray:1,alpha:1));g.fill(CGRect(x:0,y:0,width:1024,height:1536))
 g.setFillColor(CGColor(gray:0.22,alpha:1))
 for v in meta["rows"] as! [[Int]] {g.fill(CGRect(x:v[1],y:1535-v[0],width:v[2]-v[1]+1,height:1))}
 let u=d.appendingPathComponent("qa/"+(meta["group"] as! String)+"_target.png")
 let dest=CGImageDestinationCreateWithURL(u as CFURL,"public.png" as CFString,1,nil)!
 CGImageDestinationAddImage(dest,g.makeImage()!,nil); precondition(CGImageDestinationFinalize(dest))
}

