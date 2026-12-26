// swift plates.swift [overview detail fix]
// swift plates.swift --proof <folder> <name> streams only a reduced layout preview to stdout.
import AppKit
import CoreText
import ImageIO

let art=URL(fileURLWithPath:#filePath).deletingLastPathComponent()
let stage=art.deletingLastPathComponent()
let root=(0..<5).reduce(art) { url,_ in url.deletingLastPathComponent() }
let oldRoot=stage.deletingLastPathComponent().appendingPathComponent("stageC2-6/review")
let newRoot=stage.appendingPathComponent("review")
let ref=root.appendingPathComponent("Megumin_3D_Reference/00_live2d_originals/live2d_fullbody_front.png")
let args=Array(CommandLine.arguments.dropFirst())
let proof=args.first=="--proof"
precondition(!proof || args.count==3)
let proofRoot:URL?=proof ? URL(fileURLWithPath:args[1]) : nil
let selected=Set(proof ? [args[2]] : args)
let space=CGColorSpace(name:CGColorSpace.sRGB)!
let paper=0xF8F9FB, navy=0x172F43, slate=0x4D6579, berry=0x922E4C
let teal=0x136A6D, border=0xC5D3DF, matte=0xE2E7EF

func swatch(_ value:Int) -> CGColor {
    let channels=[16,8,0].map{CGFloat((value >> $0) & 255) / 255}
    return CGColor(colorSpace:space,components:channels+[1])!
}
func source(_ url:URL, _ w:Int, _ h:Int) -> CGImage {
    guard let src=CGImageSourceCreateWithURL(url as CFURL,nil),
          let img=CGImageSourceCreateImageAtIndex(src,0,nil) else {
        fatalError("缺少图片 " + url.path)
    }
    precondition(img.width==w && img.height==h, "分辨率不符 " + url.path)
    return img
}
func png(_ img:CGImage) -> Data {
    let buffer=NSMutableData()
    let writer=CGImageDestinationCreateWithData(buffer,"public.png" as CFString,1,nil)!
    CGImageDestinationAddImage(writer,img,nil)
    precondition(CGImageDestinationFinalize(writer))
    return buffer as Data
}
func context(_ w:Int,_ h:Int) -> CGContext {
    CGContext(data:nil,width:w,height:h,bitsPerComponent:8,bytesPerRow:0,space:space,
              bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
}

struct Plate {
    let width:Int, height:Int, g:CGContext
    init(_ w:Int, _ h:Int) {
        width=w; height=h; g=context(w,h)
        rect(0,0,w,h,paper)
    }
    func rect(_ x:Int,_ y:Int,_ w:Int,_ h:Int,_ c:Int) {
        precondition(x>=0 && y>=0 && x+w<=width && y+h<=height)
        g.setFillColor(swatch(c))
        g.fill(CGRect(x:x,y:height-y-h,width:w,height:h))
    }
    enum Anchor {case left, middle, right}
    @discardableResult
    func text(_ value:String,_ x:Int,_ y:Int,_ size:Int,_ c:Int,_ limit:Int,
              _ weight:Bool=false,_ anchor:Anchor = .left) -> Int {
        let face=weight ? "PingFangSC-Semibold" : "PingFangSC-Medium"
        let font=CTFontCreateWithName(face as CFString,CGFloat(size),nil)
        let attr:[NSAttributedString.Key:Any]=[
            NSAttributedString.Key(kCTFontAttributeName as String):font,
            NSAttributedString.Key(kCTForegroundColorAttributeName as String):swatch(c)]
        let line=CTLineCreateWithAttributedString(NSAttributedString(string:value,attributes:attr))
        var a:CGFloat=0, d:CGFloat=0
        let length=CGFloat(CTLineGetTypographicBounds(line,&a,&d,nil))
        let xx=CGFloat(x)-(anchor == .right ? length : anchor == .middle ? length/2 : 0)
        precondition(length<=CGFloat(limit) && xx>=0 && xx+length<CGFloat(width) &&
                     CGFloat(y)>(a+d)/2 && CGFloat(height-y)>(a+d)/2,value)
        g.textMatrix = .identity
        g.textPosition=CGPoint(x:xx,y:CGFloat(height-y)-(a-d)/2)
        CTLineDraw(line,g)
        return Int(ceil(length))
    }
    func heading(_ name:String,_ note:String,_ size:Int=68) {
        rect(56,46,12,84,berry)
        let used=text(name,103,89,size,navy,width-220,true)
        text(proof ? "试排    ·    含前版占位图" : note,width-56,94,43,slate,width-245-used,false,.right)
        rect(56,171,width-112,3,border)
    }
    func foot(_ left:String,_ right:String) {
        rect(56,height-126,width-112,3,border)
        let used=text(left,56,height-66,39,navy,width-124,true)
        text(right,width-56,height-66,37,slate,width-170-used,false,.right)
    }
    func image(_ img:CGImage,_ x:Int,_ y:Int,_ w:Int,_ h:Int,nearest:Bool=false) {
        precondition(x>=0 && y>=0 && x+w<=width && y+h<=height)
        precondition(abs(Double(img.width)*Double(h)/Double(img.height)-Double(w))<0.51)
        g.saveGState()
        g.setShouldAntialias(false)
        g.interpolationQuality = nearest || w == img.width ? .none : .high
        g.draw(img,in:CGRect(x:x,y:height-y-h,width:w,height:h))
        g.restoreGState()
    }
    func save(_ name:String) {
        let img=g.makeImage()!
        if proof {
            let w=1320, h=Int(round(Double(height)*Double(w)/Double(width)))
            let small=context(w,h)
            small.interpolationQuality = .high
            small.draw(img,in:CGRect(x:0,y:0,width:w,height:h))
            let blob=NSMutableData()
            let out=CGImageDestinationCreateWithData(blob,"public.jpeg" as CFString,1,nil)!
            CGImageDestinationAddImage(out,small.makeImage()!,
                [kCGImageDestinationLossyCompressionQuality:0.93] as CFDictionary)
            precondition(CGImageDestinationFinalize(out))
            FileHandle.standardOutput.write(blob as Data)
        } else {
            let bytes=png(img)
            try! bytes.write(to:art.appendingPathComponent(name+".png"),options:.atomic)
            print(name,width,height,bytes.count)
        }
    }

    // Convert the same, explicitly selected image area into the lower-resolution
    // trial's coordinate system. Release renders must match the native size.
    func shot(_ current:Bool,_ key:String,_ x:Int,_ y:Int,_ w:Int,_ h:Int,
              clay:Bool=false,crop:CGRect?=nil) {
        let close=key=="right"
        let mode=clay ? "clay" : "color"
        let path=close ? "closer/right_"+mode+".png" : mode+"/"+key+".png"
        let previous=oldRoot.appendingPathComponent((close ? "" : "C25C/")+path)
        var file=current ? newRoot.appendingPathComponent(path) : previous
        var trial=false
        if current, let tmp=proofRoot {
            let candidate=tmp.appendingPathComponent(key+(clay ? "_clay" : "")+".png")
            trial=FileManager.default.fileExists(atPath:candidate.path)
            file=trial ? candidate : previous
        }
        let (sw,sh)=close ? (880,864) : (key=="front" ? (1120,2000) : (1248,1248))
        var tw=sw, th=sh
        if trial {
            let s=CGImageSourceCreateWithURL(file as CFURL,nil)!
            let m=CGImageSourceCopyPropertiesAtIndex(s,0,nil)! as NSDictionary
            tw=(m[kCGImagePropertyPixelWidth] as! NSNumber).intValue
            th=(m[kCGImagePropertyPixelHeight] as! NSNumber).intValue
            precondition(abs(Double(sw)*Double(th)/Double(sh)-Double(tw))<1.1)
        }
        let src=source(file,tw,th)
        let area=crop ?? CGRect(x:0,y:0,width:sw,height:sh)
        precondition(abs(area.width*CGFloat(h)/area.height-CGFloat(w))<0.51)
        let sx=CGFloat(tw)/CGFloat(sw), sy=CGFloat(th)/CGFloat(sh)
        let box=CGRect(x:(area.minX*sx).rounded(),y:(area.minY*sy).rounded(),
                       width:(area.width*sx).rounded(),height:(area.height*sy).rounded())
        let region=src.cropping(to:box)!
        if trial {
            let fit=Int(round(Double(region.width)*Double(h)/Double(region.height)))
            image(region,x+(w-fit)/2,y,fit,h)
        } else {
            image(region,x,y,w,h)
        }
    }
}

func overview() {
    let p=Plate(3536,2464)
    p.rect(56,44,13,86,berry)
    p.text("惠惠    /    红魔校服",102,86,76,navy,1750,true)
    p.text(proof ? "试排    ·    非正式渲染" : "正面材质对照",3480,89,54,slate,1500,false,.right)
    p.rect(56,168,3424,3,border)
    for (i,t) in ["官方 Live2D","C26    前版","C26B    本版"].enumerated() {
        let x=56+1152*i
        p.text(t,x+560,236,62,[teal,navy,berry][i],1110,true,.middle)
    }
    let outfit=source(ref,247,567).cropping(to:CGRect(x:0,y:141,width:247,height:419))!
    p.text("服装局部    ·    单手叉腰",616,365,43,slate,1080,false,.middle)
    p.image(outfit,74,450,1085,1840)
    p.shot(false,"front",1208,300,1120,2000)
    p.shot(true,"front",2360,300,1120,2000)
    p.foot("中、右两列均为同机位 Blender 实渲。","C26 沿用 C25C 身体。两版均为中性 A-Pose，未装配头部。")
    p.save("01_overview")
}

func detail() {
    let p=Plate(3920,2960)
    p.heading("红魔校服    /    材质细节","C26B    ·    Blender 实渲",76)
    let cells=[("upper","上衣与披肩"),("braid","编绳与布褶"),("handR","右手与手套"),
               ("waist","银扣与裙褶"),("knees","肤色与腿饰"),("boots","长靴与系带")]
    for (index,item) in cells.enumerated() {
        let x=56+1280*(index%3), y=294+1370*(index/3)
        p.text(item.1,x+624,y-58,55,navy,1220,true,.middle)
        p.shot(true,item.0,x,y,1248,1248)
    }
    p.save("02_detail")
}

func fix() {
    let p=Plate(3736,3710)
    p.heading("红魔校服    /    三处修正","C26 与 C26B    ·    同机位 Blender 实渲",73)
    let xs=[56,960,1896,2800]
    for (index,x) in xs.enumerated() {
        let c=index%2==0 ? navy : berry
        p.text(index%2==0 ? "C26    前版" : "C26B    本版",x+440,235,51,c,860,true,.middle)
        p.rect(x,289,880,6,c)
    }
    func row(_ top:Int,_ left:String,_ right:String) {
        p.text(left,56,top-49,45,navy,1770,true)
        p.text(right,1896,top-49,45,navy,1770,true)
    }
    row(393,"胸扣与垂带    /    角色右侧","白模    /    扣背连接")
    row(1355,"左袖口    /    内衬与外缘","彩色放大    /    内衬分界")
    row(2223,"双靴    /    前掌与鞋跟","白模    /    靴底轮廓")
    for (i,x) in xs.enumerated() {
        let current=i%2==1
        p.shot(current,"right",x,393,880,864,clay:i>=2)
        let full=CGRect(x:115,y:260,width:960,height:840)
        let rim=CGRect(x:786,y:458,width:288,height:252)
        p.shot(current,"cuffL",x,1355,880,770,crop:i<2 ? full : rim)
        p.shot(current,"sole",x,2223,880,550,clay:i>=2,
               crop:CGRect(x:160,y:396,width:960,height:600))
    }
    let soles=source(stage.appendingPathComponent("soles/contact.png"),1940,1580)
    p.rect(56,2826,3624,3,border)
    p.text("双靴接地范围",56,3000,61,navy,1040,true)
    p.text("静态站姿下的网格测量",56,3090,43,slate,1040)
    p.rect(56,3211,32,32,teal)
    p.text("修整后的接地三角面",115,3226,43,navy,990)
    p.rect(56,3301,32,32,berry)
    p.text("修整前的最低点",115,3316,43,navy,990)
    p.text("两张底图的靴尖均朝右。",56,3454,41,slate,1040)
    for i in 0..<2 {
        let x=1152+1280*i
        p.text(i==0 ? "角色右靴" : "角色左靴",x+624,2890,46,teal,1210,true,.middle)
        let area=CGRect(x:235+838*i,y:1020,width:819,height:445)
        p.image(soles.cropping(to:area)!,x,2946,1248,678)
    }
    p.save("03_fix")
}

let choices:[(String,()->Void)]=[("overview",overview),("detail",detail),("fix",fix)]
precondition(selected.isSubset(of:Set(choices.map{$0.0})))
for (key,run) in choices where selected.isEmpty || selected.contains(key) {
    autoreleasepool {run()}
}
