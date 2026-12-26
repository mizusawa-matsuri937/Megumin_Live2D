/*
  From assembly02/ in macOS, run
  clang++ -std=c++17 -fobjc-arc -framework AppKit research/identity/proportion.mm -o work/identity_chart
  work/identity_chart
  The original artwork and render are opened read-only. The two detail panels
  show the official half-body and the A02 half-body render at a common pixels-per-native-head-height.
*/
#import <AppKit/AppKit.h>
#include <cmath>
#include <cassert>
static const int slate=0x1d3546, ink=0x172f42, sub=0x4b6374,
 berry=0x983252, teal=0x0a716d, paper=0xf8fafb, gold=0x925610;
static NSColor *color(int h, double a=1){
 return [NSColor colorWithSRGBRed:((h>>16)&255)/255. green:((h>>8)&255)/255. blue:(h&255)/255. alpha:a];
}
static void rect(double x, double y, double w, double h, int c){
 [color(c) setFill];NSRectFill(NSMakeRect(x,y,w,h));
}
static void line(double x1,double y1,double x2,double y2,double w,int c,bool dashed=false){
 NSBezierPath *p=[NSBezierPath bezierPath]; [p moveToPoint:{x1,y1}];[p lineToPoint:{x2,y2}];
 if(dashed){CGFloat d[]={11,9}; [p setLineDash:d count:2 phase:0];}
 [color(c) setStroke];p.lineWidth=w;[p stroke];
}
static void dot(double x,double y,double r,int c){
 [color(c) setFill]; [[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(x-r,y-r,2*r,2*r)] fill];
}
// y is the visual midline. align -1, 0, 1: left, center, right.
static double T(NSString *v, double x,double y,double sz,int c,int align=-1,double bold=0,bool mono=false){
 NSFont *f=mono?[NSFont monospacedDigitSystemFontOfSize:sz weight:bold]:[NSFont systemFontOfSize:sz weight:bold];
 NSDictionary *att=@{NSFontAttributeName:f,NSForegroundColorAttributeName:color(c)};
 NSSize size=[v sizeWithAttributes:att];double start=x-(align+1)*size.width/2;
 [v drawAtPoint:{start,round(y-size.height*.5)} withAttributes:att];
 if(start<0||start+size.width>3600)fprintf(stderr,"overflow %s\n",v.UTF8String);
 return size.width;
}
static NSImage *img(NSString *path){
 NSImage *im=[[NSImage alloc] initWithContentsOfFile:path];
 if(!im){fprintf(stderr,"Image missing %s\n",path.UTF8String);exit(4);}
 im.size=NSMakeSize(im.representations.firstObject.pixelsWide,im.representations.firstObject.pixelsHigh);
 return im;
}
static void place(NSImage *im,double x,double y,double s){
 [im drawInRect:NSMakeRect(x,y,im.size.width*s,im.size.height*s) fromRect:NSZeroRect operation:NSCompositingOperationSourceOver fraction:1 respectFlipped:YES hints:@{NSImageHintInterpolation:@(NSImageInterpolationHigh)}];
}
static id readJ(NSString *path){
 NSData *in=[NSData dataWithContentsOfFile:path]; assert(in);
 return [NSJSONSerialization JSONObjectWithData:in options:0 error:NULL];
}
static void mark(double x,double y,double r,int n,int col){
 dot(x,y,r+3,0xffffff);dot(x,y,r,col);T(@(n).stringValue,x,y-1,r*1.29,0xffffff,0,.50,true);
}
static void point(double x,double y,double d,double dy,int n,int col){
 for(int i=0;i<2;i++){
  int c=i?col:0xffffff;double k=i?3:7;
  line(x,y,d,dy,k,c);dot(x,y,i?6:10,c);
 }
 mark(d,dy,23,n,col);
}
static void guide(double x,double y,double width,double split,NSString *label,int c){
 line(x+20,y,x+width*(0.5-split),y,2.4,c,true);
 line(x+width*(0.5+split),y,x+width-20,y,2.4,c,true);
 T(label,x+29,y-26,31,c,-1,.39);
}
int main(){@autoreleasepool{
 NSString *ref=@"../../../Megumin_3D_Reference/00_live2d_originals/";
 NSImage *off=img([ref stringByAppendingString:@"live2d_fullbody_front.png"]);
 NSImage *half=img([ref stringByAppendingString:@"live2d_halfbody_front.png"]);
 NSImage *fr=img(@"review/color/front.png");
 NSImage *body=img(@"review/color/half_front.png");
 NSDictionary *detail=readJ(@"records/shots.json")[26];
 assert([detail[@"id"] isEqual:@"half_front"]&&body.size.width==[detail[@"w"] intValue]&&body.size.height==[detail[@"h"] intValue]);
 assert([detail[@"angle"] doubleValue]==0.0&&[detail[@"elevation"] doubleValue]==0.0);
 NSDictionary *q=readJ(@"records/measurement.json")[@"fit"];
 NSDictionary *shot=readJ(@"records/shots.json")[0];
 NSArray *m=readJ(@"records/transforms.json")[@"fit"];
 assert([shot[@"id"] isEqual:@"front"] && [shot[@"elevation"] intValue]==0 && [shot[@"angle"] intValue]==0);
 assert(fr.size.width==[shot[@"w"] intValue]&&fr.size.height==[shot[@"h"] intValue]);
 double H=[q[@"H"] doubleValue], V=[q[@"H_vertical"] doubleValue], top=[q[@"top"][2] doubleValue],chin=[q[@"chin"][2] doubleValue];
 double pitch=atan2([m[2][0] doubleValue],[m[0][0] doubleValue])*180./M_PI;
 double unit=fr.size.height/[shot[@"scale"] doubleValue],oz=[shot[@"m"][2][3] doubleValue];
 auto project=[&](double z){return fr.size.height/2+(oz-z)*unit;};
 double knot=[q[@"chin_to_knot"] doubleValue],clasp=[q[@"chin_to_clasp"] doubleValue];
 double tip=(chin-([q[@"tips"][0][2] doubleValue]+[q[@"tips"][1][2] doubleValue])/2.)/H;
 double tipL=(chin-[q[@"tips"][1][2] doubleValue])/H;
 double dhunit=body.size.height/[detail[@"scale"] doubleValue];
 double dchin=body.size.height/2+([detail[@"m"][2][3] doubleValue]-chin)*dhunit;
 double sh=[q[@"clothed_span_at_02H"] doubleValue]/H;
 double ofs=[q[@"tips"][1][1] doubleValue]/H, h2=43.7679444932*770.4/248.5687845116;
 assert(fabs(V-(top-chin))<.00001&&fabs(pitch)<.002);
 auto num=[](double x,int p){return [NSString stringWithFormat:@"%.*f",p,x];};
 auto hu=[&](double x,int p){return [num(x,p) stringByAppendingString:@" H"];};
 printf("front, projected Y in px. crown %.2f, chin %.2f, shoulder %.2f, knot %.2f, clasp %.2f, hair tips %.2f, sole %.2f\n",
  project(top),project(chin),project(chin-.2*H),project(chin-knot*H),project(chin-clasp*H),project(chin-tip*H),project(0));
 const int W=3600,B=2280;
 NSBitmapImageRep *bmp=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:W pixelsHigh:B bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSCalibratedRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
 NSGraphicsContext *g=[NSGraphicsContext graphicsContextWithBitmapImageRep:bmp];
 CGContextRef cg=g.CGContext; CGContextTranslateCTM(cg,0,B); CGContextScaleCTM(cg,1,-1);
 [NSGraphicsContext setCurrentContext:[NSGraphicsContext graphicsContextWithCGContext:cg flipped:YES]];
 rect(0,0,W,B,paper);
 rect(71,56,12,78,berry);T(@"头身比例与发束落点",115,92,77,ink,-1,.48);
 T(@"惠惠   /   红魔校服",3168,95,43,sub,1,.28);T(@"A02",3526,94,64,berry,1,.55);
 line(72,176,3528,176,3,0xc5d1dc);
 double L=72,oY=286,os=3., yC=oY+135*os, yB=oY+542*os, fy=407*os/(chin*unit), qY=yB-project(0)*fy;
 double R=845,fw=fr.size.width*fy, x2=1820, xr=3528;
 T(@"官方 Live2D",L,234,46,teal,-1,.49);T(@"戴帽 · 单手叉腰",L+741,235,33,sub,1,.23);
 T(@"A02   正面",R,234,46,berry,-1,.49);T(@"脱帽 · 中性 A-Pose",R+fw,235,33,sub,1,.23);
 place(off,L,oY,os);place(fr,R,qY,fy);
 rect(R,oY,fw,qY-oY,0xe8eef4);T(@"发顶至靴底",R+32,(qY+oY)/2,36,sub,-1,.27);
 T([num(top,5) stringByAppendingString:@" BU"],R+fw-32,(qY+oY)/2,43,ink,1,.39,true);
 guide(L,yC,741,.147,@"下颏",teal);guide(L,yB,741,.21,@"靴底",teal);
 guide(R,yC,fw,.20,@"下颏",berry);guide(R,yB,fw,.23,@"靴底",berry);
 double yt=qY+project(top)*fy;double rail=R+111;
 line(rail,yt,rail,yC,3,berry);line(rail-14,yt,rail+14,yt,4,berry);
 T(@"发顶",rail-4,yt-26,31,berry,0,.39);
 T([num(V,5) stringByAppendingString:@" BU"],rail+103,(yt+yC)*.5-16,28,berry,0,.32,true);
 T(@"可见头高",rail+103,(yt+yC)*.5+22,27,berry,0,.25);
 for(int n=1;n<=5;n++){
  double y=yB-unit*fy*n*H;
  line(R+fw-50,y,R+fw-16,y,3,slate);
  T([@(n).stringValue stringByAppendingString:@" H"],R+fw-61,y,28,slate,1,.37,true);
 }
 T(@"按下颏至靴底的距离等比排版。右侧刻度从靴底起算。",L,2041,37,slate,-1,.24);
 line(1772,207,1772,2074,2,0xd2dfe7);
 T(@"A02 的头身比",x2,235,44,ink,-1,.46);
 T(@"头高不含魔法帽与下颏以下的鬓发",xr,236,33,sub,1,.17);
 auto metric=[&](double x,int c,NSString *title,double v, double d){
   T(num(v,2),x,364,118,c,-1,.50,true);
   T(title,x+290,336,37,ink,-1,.43);
   T([NSString stringWithFormat:@"%@ ÷ %@",num(top,5),num(d,5)],x+290,398,36,sub,-1,.24,true);
 };
 metric(x2,teal,@"按 D02 原生头高",top/H,H);metric(2706,berry,@"按正面可见头高",top/V,V);
 line(2660,293,2660,432,2,0xcedbe4);
 T([NSString stringWithFormat:@"整头回到水平位置。发顶至下颏为 %@ BU，标准头高与正投影相同。",num(H,3)],x2,502,35,slate,-1,.2);
 line(x2,560,xr,560,2,0xcddae2);
 double cw=839, ph=766, dh=574, cy=955, py=659;
 T(@"官方半身 · 原画",x2,611,38,teal,-1,.45);
 T(@"A02 · 正面局部",xr-cw,611,38,berry,-1,.45);
 for(int n=0;n<2;n++){
  const double left=n?xr-cw:x2, cx=left+cw/2, sc=dh/(n?dhunit*H:h2);
  NSImage *im=n?body:half;
  [NSGraphicsContext saveGraphicsState];
  NSRectClip(NSMakeRect(left,py,cw,ph));
  place(im,cx-(n?body.size.width/2.:173)*sc,cy-(n?dchin:197)*sc,sc);
  [NSGraphicsContext restoreGraphicsState];
  double a=left+48,b=left+cw-48;
  point(cx+(n?0:-2*sc),cy,b,cy-10,1,slate);
  point(cx+(n?0:3*sc),cy+(n?knot*dh:21*sc),a,cy+70,2,berry);
  double ysh=cy+.20*dh;
  point(cx+(n?sh*.5*dh:62*sc),ysh,b,ysh+14,3,teal);
  point(cx+(n?0:6*sc),cy+(n?clasp*dh:69*sc),a,cy+.49*dh,4,gold);
  point(cx+(n?ofs*dh:17*sc),cy+(n?tipL*dh:80*sc),b,cy+.67*dh,5,berry);
 }
 T(@"定位点",x2,1486,34,sub,-1,.35);T(@"原画估计",2680,1486,34,sub,1,.35);
 T(@"A02 实测",3060,1486,34,sub,1,.35);T(@"量取方向",xr-6,1486,34,sub,1,.35);
 line(x2,1525,xr,1525,2,0xb8cdd8);
 auto row=[&](int n,int c,NSString *lbl,double ref,double val,NSString *dir){
  double y=1579+107*(n-1);
  mark(x2+25,y,23,n,c);T(lbl,x2+83,y,39,ink,-1,.30);
  T(n==1?@"0":hu(ref,2),2680,y,40,teal,1,.29,true);
  T(n==1?@"0":hu(val,3),3060,y,40,berry,1,.35,true);
  T(dir,xr-6,y,34,sub,1,.17);
  if(n<5)line(x2,y+53,xr,y+53,2,0xe1e9ee);
 };
 row(1,slate,@"下颏最低点",0,0,@"纵向起点");
 row(2,berry,@"领带结上沿",21/h2,knot,@"从下颏向下");
 row(3,teal,@"着衣肩宽",122/h2,sh,@"颏下 0.20 H 处横量");
 row(4,gold,@"金色胸扣中心",69/h2,clasp,@"从下颏向下");
 row(5,berry,@"鬓尖高度均值",80/h2,tip,@"从下颏向下");
 line(72,2098,3528,2098,3,0xc5d1dc);
 T(@"原画中帽子遮挡发顶，按 D02 的双眼间距估算头高。叉腰站姿会影响肩部轮廓。",72,2162,35,slate,-1,.18);
 T([NSString stringWithFormat:@"A02 鬓尖落在胸扣两侧，平均低于扣心 %@ H。",num(tip-clasp,3)],3528,2162,37,ink,1,.34);
 T(@"官方全身与半身原图    /    A02 · Cycles 全身与半身正面    /    BU 为 Blender 单位",72,2224,30,sub,-1,.2);
 [NSGraphicsContext setCurrentContext:nil];
 NSData *data=[bmp representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
 BOOL done=[data writeToFile:@"art/proportion.png" atomically:YES];
 return done?0:1;
}}
