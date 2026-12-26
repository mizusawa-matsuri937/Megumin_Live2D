// Native data plots of the C01 cross sections. Coordinates are projected from triangles.
import AppKit
import CoreText
import ImageIO
let cs=CGColorSpace(name: CGColorSpace.sRGB)!
func color(_ c:Int)->CGColor {
    let v = {(n:Int) in CGFloat((c >> n) & 255)/255}
    return CGColor(colorSpace:cs,components:[v(16),v(8),v(0),1])!
}
let navy=color(0x202F44), berry=color(0x8B294A), teal=color(0x096763)
let paper=color(0xF3F5F7), muted=color(0x496179), white=color(0xffffff), edge=color(0xCFD8E3)
let fabric=color(0xCFC2DA), body=color(0xA3DBD3), line=color(0x634D78), arrow=color(0xCE351F)
let medium="PingFangSC-Medium",bold="PingFangSC-Semibold"
struct Cross:Decodable { let lines:[[[CGFloat]]]; let nearest:[[CGFloat]]? }
let contours=try! JSONDecoder().decode([String:Cross].self,from:FileHandle.standardInput.readDataToEndOfFile())
struct Page {
    let w,h:CGFloat
    let g:CGContext
    init(_ w:CGFloat,_ h:CGFloat) {
        self.w=w;self.h=h
        g=CGContext(data:nil,width:Int(w),height:Int(h),bitsPerComponent:8,bytesPerRow:0,space:cs,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
        box(0,0,w,h,paper)
    }
    func box(_ x:CGFloat,_ y:CGFloat,_ W:CGFloat,_ H:CGFloat,_ c:CGColor){
        g.setFillColor(c);g.fill(CGRect(x:x,y:h-y-H,width:W,height:H))
    }
    func label(_ s:String,_ x:CGFloat,_ y:CGFloat,_ size:CGFloat,_ c:CGColor=navy,_ face:String=medium,_ align:CGFloat=0){
        let attr:[NSAttributedString.Key:Any]=[NSAttributedString.Key(kCTFontAttributeName as String):CTFontCreateWithName(face as CFString,size,nil),NSAttributedString.Key(kCTForegroundColorAttributeName as String):c]
        let l=CTLineCreateWithAttributedString(NSAttributedString(string:s,attributes:attr))
        var up:CGFloat=0,down:CGFloat=0
        let len=CGFloat(CTLineGetTypographicBounds(l,&up,&down,nil))
        let off=x-len*align
        precondition(off>=0 && off+len<w)
        g.textMatrix = .identity
        g.textPosition=CGPoint(x:off,y:h-y-(up-down)/2)
        CTLineDraw(l,g)
    }
    func mark(_ pt:CGPoint,_ r:CGFloat,_ c:CGColor){
        g.setFillColor(c)
        g.fillEllipse(in:CGRect(x:pt.x-r,y:pt.y-r,width:r*2,height:r*2))
    }
    func section(_ key:String,_ x:CGFloat,_ y:CGFloat,_ scale:CGFloat,_ isWrist:Bool=false){
        let cross=contours[key]!
        func xy(_ p:[CGFloat])->CGPoint {CGPoint(x:x+scale*p[1],y:h-y+scale*p[0])}
        if isWrist {
            for (j,l) in cross.lines.enumerated() {
                g.beginPath();g.addLines(between:l.map(xy));g.closePath()
                g.setFillColor(j==0 ? fabric : (j==1 ? white : body))
                g.setStrokeColor(j==2 ? teal : line)
                g.setLineWidth(2.7);g.drawPath(using:.fillStroke)
            }
        }else{
            g.beginPath()
            for l in cross.lines {g.addLines(between:l.map(xy));g.closePath()}
            g.setFillColor(body);g.setStrokeColor(teal);g.setLineWidth(2.4)
            g.drawPath(using:.eoFillStroke)
        }
        if let pair=cross.nearest,pair.count==2 {
            g.setStrokeColor(arrow);g.setLineWidth(4)
            g.strokeLineSegments(between:pair.map(xy))
            for point in pair.map(xy) {mark(point,4,arrow)}
        }
    }
    func save(_ filename:String){
        let url=URL(fileURLWithPath:FileManager.default.currentDirectoryPath).appendingPathComponent(filename+".png")
        let dst=CGImageDestinationCreateWithURL(url as CFURL,"public.png" as CFString,1,nil)!
        CGImageDestinationAddImage(dst,g.makeImage()!,nil)
        precondition(CGImageDestinationFinalize(dst))
        print(filename)
    }
}
func wrist(){
    let p=Page(1890,1440)
    p.box(48,42,8,56,berry)
    p.label("C01   由腕口向肘部逐层截取",78,70,48,navy,bold)
    p.label("左右以角色自身为准    /    六图同尺度    /    BU",1840,72,28,muted,medium,1)
    p.box(48,132,1792,2,edge)
    let text = [["最小间隙   0.01604","最小间隙   0.00209","仅余外圈"],["最小间隙   0.01163","内腔已不能包住腕部","仅余外圈"]]
    for (i,x) in [CGFloat(463),1023,1583].enumerated(){
        let m=[20,37,46][i]
        p.label(["+0.020   建议定位面","+0.037   局部接合","+0.046   袖内封闭"][i],x,190,32,i==0 ? teal:navy,bold,0.5)
        for row in 0...1 {
            let y=CGFloat(468+row*545)
            p.box(x-263,y-235,526,520,white)
            p.section((row==0 ? "R":"L")+String(m),x,y,3520,true)
            p.label(text[row][i],x,y+248,28,((i==0)||(row==0 && i==1)) ? berry:muted,medium,0.5)
        }
    }
    for j in 0...1 {
        let y=CGFloat(468+545*j)
        p.label(j==0 ? "右腕":"左腕",118,y-16,34,navy,bold,0.5)
        p.label(j==0 ? "−Y":"+Y",118,y+33,26,muted,medium,0.5)
    }
    for (i,x) in [CGFloat(54),306,584,858].enumerated() {
        p.box(x,1352,25,25,[fabric,body,white,arrow][i])
        p.label(["袖及接合区","独立腕部轮廓","截面外部或空隙","最窄处"][i],x+42,1365,25)
    }
    p.label("朝前 ↑   角色左侧 →",1130,1365,25,muted)
    p.box(1518,1362,70.4,5,navy)
    p.label("0.020 BU",1606,1365,25,muted)
    p.save("wrists")
}
func areas(){
    let p=Page(1890,1460)
    p.box(48,42,8,56,berry)
    p.label("C01   衣层与关节附近的真实截面",78,70,48,navy,bold)
    p.label("向前 ↑   角色左侧 →     /     各图比例尺如下",1840,72,27,muted,medium,1)
    p.box(48,132,1792,2,edge)
    let views:[(String,String,String,CGFloat,CGFloat)]=[
        ("neck","A    颈部 · 垂直于颈轴","0.04469 × 0.04012 BU",4830,0),
        ("z940","B    衣领附近 · Z 0.940","整体外形含衣领",4180,0.039),
        ("z788","C    肩下 · Z 0.788","两袖和躯干在主轮廓内相连",1690,0.031),
        ("z780","D    腋下 · Z 0.780","两袖各自形成外圈",1690,0.031),
        ("z740","E    肘部附近 · Z 0.740","袖内无独立的手臂轮廓",1430,0.035),
        ("z640","F    前臂附近 · Z 0.640","袖筒浅腔已结束",1080,0.038),
        ("z370","G    膝部附近 · Z 0.370","衣摆同双腿都有间隙",1200,0),
        ("z90","H    踝部附近 · Z 0.090","每只靴子只有一层外轮廓",2340,0.020)]
    for (i,v) in views.enumerated(){
        let x=CGFloat(346+(i%3)*599)
        let y=CGFloat(360+421*(i/3))
        p.box(x-286,y-190,572,401,white)
        p.label(v.1,x-257,y-147,26,navy,bold)
        p.section(v.0,x,y+v.3*v.4+13,v.3)
        p.label(v.2,x-257,y+168,22,muted)
        let length:CGFloat=v.3>=4000 ? 0.01 : 0.05
        p.box(x+135,y+136,v.3*length,4,berry)
        p.label(length<0.02 ? "0.01 BU":"0.05 BU",x+135,y+168,20,berry)
    }
    p.box(1258,1012,580,400,white)
    p.label("如何读取图中轮廓",1288,1062,30,navy,bold)
    for (i,t) in ["截取平面与原始三角面的交线。","绿色由截面轮廓的奇偶关系填充。","它不能表示某一种现成的材质。","A 沿颈部估计轴线取横截面。","B 至 H 沿角色的水平面取样。","全部坐标为 C01 自身 Blender 单位。"].enumerated(){
        p.label(t,1288,1127+CGFloat(i)*46,24,muted)
    }
    p.save("zones")
}
wrist()
areas()
func sleeve(){
    let p=Page(1890,1510)
    p.box(48,42,8,56,berry)
    p.label("C01   宽袖收向衣身时的截面变化",78,70,48,navy,bold)
    p.label("Z = 0.640 BU   /   三图同尺度   /   朝前 ↑",1840,72,28,muted,medium,1)
    p.box(48,132,1792,2,edge)
    let sc:CGFloat=2580
    for (i,k) in [0,5,7].enumerated(){
        let pair=contours["s"+String(k)]!.lines
        let y=CGFloat(364+i*418)
        let x:CGFloat=1097
        func xy(_ point:[CGFloat])->CGPoint { CGPoint(x:x+point[1]*sc,y:p.h-y+(point[0]-0.033)*sc) }
        let paths=pair.map{l -> CGPath in let p=CGMutablePath();p.addLines(between:l.map(xy));p.closeSubpath();return p}
        p.box(48,y-199,1792,398,white)
        p.label(["初始 A-Pose","向内收 5°","向内收 7°"][i],90,y-76,36,navy,bold)
        p.label(["右  0.02794 BU","右  0.00621 BU","右  2 个交点"][i],90,y+7,29,i==2 ? berry:muted)
        p.label(["左  0.02675 BU","左  0.00535 BU","左  2 个交点"][i],90,y+63,29,i==2 ? berry:muted)
        for (j,curve) in paths.enumerated(){
            p.g.addPath(curve)
            p.g.setFillColor(j==0 ? body:fabric);p.g.setStrokeColor(j==0 ? teal:line)
            p.g.setLineWidth(2.6)
            p.g.drawPath(using:.fillStroke)
        }
        p.g.saveGState()
        p.g.addPath(paths[0]);p.g.clip()
        p.g.setFillColor(arrow)
        for arm in paths.dropFirst() {p.g.addPath(arm);p.g.fillPath()}
        p.g.restoreGState()
    }
    for (i,x) in [CGFloat(54),205,371].enumerated(){
        p.box(x,1444,24,24,[fabric,body,arrow][i])
        p.label(["袖筒","衣身","重叠"][i],x+39,1457,26)
    }
    p.label("假设衣身固定、宽袖绕估计肩心刚性旋转。仅用于定位碰撞风险。",570,1457,24,muted)
    p.box(1508,1455,0.05*sc,5,navy);p.label("0.05 BU",1660,1457,25,muted)
    p.save("sweep")
}
sleeve()
