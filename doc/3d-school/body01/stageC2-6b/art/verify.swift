// swift verify.swift [overview detail fix]
import Foundation
import CoreGraphics
import ImageIO
let art=URL(fileURLWithPath:#filePath).deletingLastPathComponent()
let stage=art.deletingLastPathComponent()
let root=(0..<5).reduce(art){url,_ in url.deletingLastPathComponent()}
let old=stage.deletingLastPathComponent().appendingPathComponent("stageC2-6/review")
let new=stage.appendingPathComponent("review")
let ref=root.appendingPathComponent("Megumin_3D_Reference/00_live2d_originals/live2d_fullbody_front.png")
let labels=["overview","detail","fix"]
let sizes=[(3536,2464),(3920,2960),(3736,3710)]
let picked=Set(CommandLine.arguments.dropFirst())
precondition(picked.isSubset(of:Set(labels)))
let space=CGColorSpace(name:CGColorSpace.sRGB)!
func read(_ url:URL,_ w:Int,_ h:Int) -> CGImage {
    guard let src=CGImageSourceCreateWithURL(url as CFURL,nil),
          let item=CGImageSourceCreateImageAtIndex(src,0,nil) else {fatalError(url.path)}
    precondition(item.width==w && item.height==h,url.path)
    return item
}
func pixels(_ image:CGImage,_ w:Int,_ h:Int,_ quality:CGInterpolationQuality) -> Data {
    let ctx=CGContext(data:nil,width:w,height:h,bitsPerComponent:8,bytesPerRow:4*w,space:space,
                      bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
    ctx.setShouldAntialias(false)
    ctx.interpolationQuality=quality
    ctx.draw(image,in:CGRect(x:0,y:0,width:w,height:h))
    return Data(bytes:ctx.data!,count:w*h*4)
}

var sources=Set<URL>()
for (index,label) in labels.enumerated() where picked.isEmpty || picked.contains(label) {
    autoreleasepool {
        let path="0"+String(index+1)+"_"+label+".png"
        let board=read(art.appendingPathComponent(path),sizes[index].0,sizes[index].1)
        var count=0
        func check(_ file:URL, _ native:(Int,Int), _ x:Int,_ y:Int,_ w:Int,_ h:Int,_ crop:CGRect?=nil) {
            autoreleasepool {
                let raw=read(file,native.0,native.1)
                let source=crop.map{raw.cropping(to:$0)!} ?? raw
                let tile=board.cropping(to:CGRect(x:x,y:y,width:w,height:h))!
                precondition(tile.width==w && tile.height==h)
                let actual=pixels(tile,w,h,.none)
                let expected=pixels(source,w,h,source.width==w ? .none : .high)
                precondition(actual==expected,"来源与排版不匹配 "+path+" "+file.path)
                sources.insert(file)
                count+=1
            }
        }
        switch index {
        case 0:
            check(ref,(247,567),74,450,1085,1840,CGRect(x:0,y:141,width:247,height:419))
            check(old.appendingPathComponent("C25C/color/front.png"),(1120,2000),1208,300,1120,2000)
            check(new.appendingPathComponent("color/front.png"),(1120,2000),2360,300,1120,2000)
        case 1:
            for (i,key) in ["upper","braid","handR","waist","knees","boots"].enumerated(){
                check(new.appendingPathComponent("color/"+key+".png"),(1248,1248),
                      [56,1336,2616][i%3],i<3 ? 294 : 1664,1248,1248)
            }
        default:
            for (i,x) in [56,960,1896,2800].enumerated(){
                let base=i%2==0 ? old : new
                let set=i%2==0 ? old.appendingPathComponent("C25C") : new
                let mode=i<2 ? "color" : "clay"
                check(base.appendingPathComponent("closer/right_"+mode+".png"),(880,864),x,393,880,864)
                check(set.appendingPathComponent("color/cuffL.png"),(1248,1248),x,1355,880,770,
                      i<2 ? CGRect(x:115,y:260,width:960,height:840) : CGRect(x:786,y:458,width:288,height:252))
                check(set.appendingPathComponent(mode+"/sole.png"),(1248,1248),x,2223,880,550,
                      CGRect(x:160,y:396,width:960,height:600))
            }
            for (i,x) in [1152,2432].enumerated(){
                check(stage.appendingPathComponent("soles/contact.png"),(1940,1580),x,2946,1248,678,
                      CGRect(x:i==0 ? 235 : 1073,y:1020,width:819,height:445))
            }
        }
        print(path,count,"处来源和版面核验通过")
    }
}
print("共使用",sources.count,"份独立图源。")
