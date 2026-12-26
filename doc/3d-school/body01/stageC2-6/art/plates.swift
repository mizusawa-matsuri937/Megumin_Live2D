// swift plates.swift [overview angles body upper lower reference]
// swift plates.swift --layout overview  > ...  (layout proof streamed to stdout)
import AppKit
import CoreText
import ImageIO

let art=URL(fileURLWithPath:#filePath).deletingLastPathComponent()
let stage=art.deletingLastPathComponent()
let root=(0..<5).reduce(art) { url,_ in url.deletingLastPathComponent() }
let review=stage.appendingPathComponent("review")
let ref=root.appendingPathComponent("Megumin_3D_Reference/00_live2d_originals/live2d_fullbody_front.png")
let camera=try! JSONDecoder().decode([[String]].self,
    from:Data(contentsOf:stage.appendingPathComponent("records/shots.json")))
precondition(camera.count==30 && camera.allSatisfy{$0.count==2})
let ids=Dictionary(uniqueKeysWithValues:camera.enumerated().map{($0.element[0],$0.offset)})
let opts=Set(CommandLine.arguments.dropFirst())
let layout=opts.contains("--layout")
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
        text(layout ? "排版测试" : note,width-56,94,43,slate,width-245-used,false,.right)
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
    func shot(_ group:String,_ key:String,_ x:Int,_ y:Int,_ w:Int) {
        let view=ids[key]!
        let sw=view<10 ? 1120 : 1248, sh=view<10 ? 2000 : 1248
        let h=w*sh/sw
        precondition(h*sw == w*sh)
        if layout {
            rect(x,y,w,h,matte)
            text(key,x+w/2,y+h/2,46,slate,w,false,.middle)
        } else {
            let file=review.appendingPathComponent(group+"/"+key+".png")
            image(source(file,sw,sh),x,y,w,h)
        }
    }
    func save(_ name:String) {
        let img=g.makeImage()!
        if layout {
            let w=1050, h=Int(round(Double(height)*Double(w)/Double(width)))
            let small=context(w,h)
            small.interpolationQuality = .high
            small.draw(img,in:CGRect(x:0,y:0,width:w,height:h))
            FileHandle.standardOutput.write(png(small.makeImage()!))
        } else {
            let bytes=png(img)
            try! bytes.write(to:art.appendingPathComponent(name+".png"),options:.atomic)
            print(name,width,height,bytes.count)
        }
    }
}

let c25="C25C/color"
func overview() {
    let p=Plate(3536,2380)
    p.rect(56,53,13,88,berry)
    p.text("惠惠    /    红魔校服",104,97,86,navy,1710,true)
    p.text(layout ? "排版测试" : "C25C    ·    身体实渲",p.width-56,102,60,slate,1430,false,.right)
    for (i,key) in ["r45","front","l135"].enumerated() {
        let x=56+i*1152
        p.shot(c25,key,x,190,1120)
        let title=(i==1 ? "" : "角色")+camera[ids[key]!][1]
        p.text(title,x+560,2280,64,i==1 ? berry : navy,1100,true,.middle)
    }
    p.save("01_overview")
}

func angles() {
    let p=Plate(3552,2964)
    p.heading("红魔校服    /    十视角","C25C    ·    Blender 实渲")
    let order=["r90","r45","front","l45","l90","above","r135","back","l135","below"]
    precondition(Set(order)==Set(camera.prefix(10).map{$0[0]}))
    for (i,key) in order.enumerated() {
        let x=56+(i%5)*692, y=277+(i/5)*1318
        p.text(camera[ids[key]!][1],x+336,y-52,49,i%5==2 ? berry : navy,660,true,.middle)
        p.shot(c25,key,x,y,672)
    }
    p.foot("左右均按角色自身方向标注。","俯视机位在角色右前方 15°，仰视机位在左前方 12°。")
    p.save("02_angles")
}

let groups=["C01/color","C25C/color","C01/clay","C25C/clay"]
func columns(_ p:Plate,_ w:Int,_ gap:Int) -> [Int] {
    let x=[56,56+w+gap,112+2*w+gap,112+3*w+gap*2]
    precondition(x[3]+w+56 == p.width)
    for (i,t) in ["C01    彩色","C25C    彩色","C01    白模","C25C    白模"].enumerated() {
        let c=i%2==0 ? navy : berry
        p.text(t,x[i]+w/2,237,w==1120 ? 55 : 49,c,w,true,.middle)
        p.rect(x[i],292,w,6,c)
    }
    return x
}

func body() {
    let p=Plate(4704,2468)
    p.heading("红魔校服    /    全身正面对照","C01    原始身体       /       C25C    精修身体",75)
    let xs=columns(p,1120,28)
    for (i,group) in groups.enumerated() {
        p.shot(group,"front",xs[i],298,1120)
    }
    p.foot("画面左侧为角色右腿的白色绷带，右侧为角色左腿的深色长袜。",
           "两组均为同机位实渲。白模保留衣褶、袖口和靴筒的几何起伏。")
    p.save("03_body")
}

func details(_ top:Bool) {
    let p=Plate(3544,4140)
    let cuts=top ?
        [("handR","指尖、指缝与手套开口"),("palmL","拇指根部、掌心与手腕"),
         ("upper","披肩轮廓、编绳与胸扣"),("collar","翻领厚度与领带结")] :
        [("belt","银扣比例、扣针与皮带"),("waist","中央亮面与深褶"),
         ("legs","绷带、长袜与靴口"),("boots","系带、脚踝与鞋底")]
    let title=top ? "手部与上衣" : "腰带、裙摆与长靴"
    p.heading("红魔校服    /    "+title,"C01    原始身体       /       C25C    精修身体")
    let xs=columns(p,832,24)
    for (r,cut) in cuts.enumerated() {
        let y=298+918*r
        p.text(camera[ids[cut.0]!][1],56,y+43,43,navy,1350,true)
        p.text(cut.1,p.width-56,y+43,38,slate,1920,false,.right)
        for (i,group) in groups.enumerated() {
            p.shot(group,cut.0,xs[i],y+86,832)
        }
    }
    p.foot("每行四幅实渲取自同一机位。","左两列比较配色与反光，右两列检查实际形体。")
    p.save(top ? "04_upper" : "05_lower")
}

func reference() {
    let p=Plate(3143,2448)
    p.heading("红魔校服    /    原画与模型","官方 Live2D    ·    C25C 正面实渲")
    let full=source(ref,247,567)
    let outfit=full.cropping(to:CGRect(x:20,y:142,width:200,height:420))!
    let labels=[("官方全身原画",56,871),("原画服装局部",971,952),("C25C    正面实渲",1967,1120)]
    for (i,item) in labels.enumerated() {
        p.text(item.0,item.1+item.2/2,231,49,i==2 ? berry : teal,item.2,true,.middle)
    }
    p.image(full,56,288,871,2000,nearest:true)
    p.image(outfit,971,288,952,2000,nearest:true)
    p.shot(c25,"front",1967,288,1120)
    p.foot("左两列为同一幅原画，角色单手叉腰。","右列为中性 A-Pose，未装配头部。各列等比排版，显示尺度不同。")
    p.save("06_reference")
}

let choices:[(String,()->Void)]=[
    ("overview",overview),("angles",angles),("body",body),
    ("upper",{details(true)}),("lower",{details(false)}),("reference",reference)]
let selected=opts.subtracting(["--layout"])
precondition(selected.isSubset(of:Set(choices.map{$0.0})))
precondition(!layout || selected.count==1)
for (key,run) in choices where selected.isEmpty || selected.contains(key) {
    autoreleasepool { run() }
}
