// Independently verify printed crops against the render directory.
// swift verify.swift [overview angles body upper lower reference]
import Foundation
import CoreGraphics
import ImageIO

let art=URL(fileURLWithPath:#filePath).deletingLastPathComponent()
let stage=art.deletingLastPathComponent()
let root=(0..<5).reduce(art) { url,_ in url.deletingLastPathComponent() }
let review=stage.appendingPathComponent("review")
let ref=root.appendingPathComponent("Megumin_3D_Reference/00_live2d_originals/live2d_fullbody_front.png")
let shots=try! JSONDecoder().decode([[String]].self,
    from:Data(contentsOf:stage.appendingPathComponent("records/shots.json")))
struct Camera:Decodable {
    let frame:Int, label:String, px:[Int], angles:[Int]?
}
let cameras=try! JSONDecoder().decode([String:Camera].self,
    from:Data(contentsOf:stage.appendingPathComponent("records/cameras.json")))
let directions=[[0,0],[-45,0],[-90,0],[-135,0],[180,0],[135,0],[90,0],[45,0],[-15,24],[12,-12]]
precondition(shots.count==30 && cameras.count==30)
for (i,shot) in shots.enumerated() {
    let c=cameras[shot[0]]!
    precondition(c.frame==i+1 && c.label==shot[1])
    precondition(c.px==(i<10 ? [1120,2000] : [1248,1248]))
    if i<10 {precondition(c.angles==directions[i])}
}
let labels=["overview","angles","body","upper","lower","reference"]
let sizes=[(3536,2380),(3552,2964),(4704,2468),(3544,4140),(3544,4140),(3143,2448)]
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

var paths=Set<String>(),native=0,reduced=0,refs=0
for (index,label) in labels.enumerated() where picked.isEmpty || picked.contains(label) {
    autoreleasepool {
        let path="0"+String(index+1)+"_"+label+".png"
        let board=read(art.appendingPathComponent(path),sizes[index].0,sizes[index].1)
        var tested=0
        func match(_ image:CGImage,_ x:Int,_ y:Int,_ w:Int,_ h:Int,_ name:String,_ nearest:Bool=false) {
            let tile=board.cropping(to:CGRect(x:x,y:y,width:w,height:h))!
            precondition(tile.width==w && tile.height==h)
            let actual=pixels(tile,w,h,.none)
            let expected=pixels(image,w,h,nearest || image.width==w ? .none : .high)
            precondition(actual==expected,"图板和来源不符 "+path+" "+name)
            tested += 1
        }
        func shot(_ n:Int,_ group:String,_ x:Int,_ y:Int,_ w:Int,_ h:Int) {
            autoreleasepool {
                let file=group+"/"+shots[n-1][0]+".png"
                let sw=n<=10 ? 1120 : 1248, sh=n<=10 ? 2000 : 1248
                let image=read(review.appendingPathComponent(file),sw,sh)
                precondition(sw*h==sh*w)
                match(image,x,y,w,h,file)
                if w==sw {native+=1} else {reduced+=1}
                paths.insert(file)
            }
        }
        let sets=["C01/color","C25C/color","C01/clay","C25C/clay"]
        switch index {
        case 0:
            for (i,n) in [2,1,6].enumerated(){shot(n,sets[1],[56,1208,2360][i],190,1120,2000)}
        case 1:
            for (i,n) in [3,2,1,8,7,9,4,5,6,10].enumerated(){
                shot(n,sets[1],56+692*(i%5),i<5 ? 277 : 1595,672,1200)
            }
        case 2:
            for (i,set) in sets.enumerated(){shot(1,set,[56,1204,2380,3528][i],298,1120,2000)}
        case 3,4:
            let keys=index==3 ? [15,18,11,12] : [22,23,26,28]
            for (r,n) in keys.enumerated(){
                for (i,set) in sets.enumerated(){
                    shot(n,set,[56,912,1800,2656][i],[384,1302,2220,3138][r],832,832)
                }
            }
        default:
            let full=read(ref,247,567)
            match(full,56,288,871,2000,"Live2D",true)
            match(full.cropping(to:CGRect(x:20,y:142,width:200,height:420))!,
                  971,288,952,2000,"Live2D 局部",true)
            refs+=2
            shot(1,sets[1],1967,288,1120,2000)
        }
        print(path,"已核对",tested,"幅")
    }
}
print("独立实渲",paths.count,"张，原尺寸排入",native,"次，等比缩小",reduced,"次，官方参考",refs,"处。")
