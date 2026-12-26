/* A02 neck profile: draw matched unedited Cycles image regions and quantitative cross-sections.
   From this directory, use python3 -B diagram.py after final A02 renders have been checked. */
#import <AppKit/AppKit.h>
#include <cassert>
#include <cmath>
#include <algorithm>
using namespace std;
static const int W=2880,H=1936;
static const int ivory=0xf2f5f8, white=0xffffff, navy=0x172f43, slate=0x526a7e, light=0xd8e1e8, grid=0xe8eef3;
static const int berry=0x9d3553, teal=0x007970, steel=0x738599;
static NSColor *C(int h,double alpha=1.){return [NSColor colorWithSRGBRed:((h>>16)&255)/255. green:((h>>8)&255)/255. blue:(h&255)/255. alpha:alpha];}
static void rect(double x,double y,double w,double h,int c,double r=0){[C(c) setFill];[[NSBezierPath bezierPathWithRoundedRect:NSMakeRect(x,y,w,h) xRadius:r yRadius:r] fill];}
static void line(double a,double b,double x,double y,int c,double width=2,bool dash=false){
 NSBezierPath *p=[NSBezierPath bezierPath];[p moveToPoint:NSMakePoint(a,b)];[p lineToPoint:NSMakePoint(x,y)];
 if(dash){CGFloat d[]={12.,10.};[p setLineDash:d count:2 phase:0];}
 [C(c) setStroke];p.lineWidth=width;[p stroke];
}
static void dot(double x,double y,int c,double r=9){[C(c)setFill];[[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(x-r,y-r,2*r,2*r)] fill];}
static id readfile(NSString *p){NSData *d=[NSData dataWithContentsOfFile:p];assert(d);return [NSJSONSerialization JSONObjectWithData:d options:0 error:nil];}
static double txt(NSString *str,double x,double y,double sz,int c,double weight=.20,double align=0,bool mono=false){
 NSFont *f=mono?[NSFont monospacedDigitSystemFontOfSize:sz weight:weight]:[NSFont systemFontOfSize:sz weight:weight];
 NSDictionary *attr=@{NSFontAttributeName:f,NSForegroundColorAttributeName:C(c)};
 NSSize s=[str sizeWithAttributes:attr];double left=x-align*s.width;
 if(left<0||left+s.width>W||y<s.height/2||y+s.height/2>H){fprintf(stderr,"Text overflow %s\n",str.UTF8String);exit(4);}
 [str drawAtPoint:NSMakePoint(round(left),round(y-.5*s.height)) withAttributes:attr];
 return s.width;
}
static NSString *number(double v,int precision=2,NSString *unit=@""){return [NSString stringWithFormat:@"%.*f%@",precision,v,unit];}
static void drawRender(NSDictionary *spec,double x,double y,double w,double h){
 NSImage *im=[[NSImage alloc] initWithContentsOfFile:spec[@"path"]];assert(im);
 im.size=NSMakeSize(im.representations.firstObject.pixelsWide,im.representations.firstObject.pixelsHigh);
 NSArray *box=spec[@"crop_fraction"];
 double u0=[box[0] doubleValue],v0=[box[1] doubleValue],u1=[box[2] doubleValue],v1=[box[3] doubleValue];
 double iw=w/(u1-u0),ih=h/(v1-v0);
 assert(abs(iw/ih-im.size.width/im.size.height)<.001);
 [NSGraphicsContext saveGraphicsState];
 [[NSBezierPath bezierPathWithRoundedRect:NSMakeRect(x,y,w,h) xRadius:13 yRadius:13] addClip];
 [im drawInRect:NSMakeRect(x-u0*iw,y-v0*ih,iw,ih) fromRect:NSZeroRect operation:NSCompositingOperationSourceOver fraction:1 respectFlipped:YES hints:@{NSImageHintInterpolation:@(NSImageInterpolationHigh)}];
 [NSGraphicsContext restoreGraphicsState];
}
static void plot(NSDictionary *dat,double x,double y,int ac){
 double unit=10500, ox=x+40, oy=y+500;
 auto X=[&](double t){return ox+unit*(.095-t);};
 auto Y=[&](double z){return oy-unit*(z-.938);};
 NSArray *sec=dat[@"sections"];
 double X0=[sec[4][3] doubleValue],X1=[sec[44][3] doubleValue];
 assert(abs([sec[4][0] doubleValue]-.940)<1e-6 && abs([sec[44][0] doubleValue]-.960)<1e-6);
 double tilt=atan((X1-X0)/.02)*180/M_PI;
 rect(x,y,1080,712,white,20);
 txt(@"颈轴前倾",x+38,y+60,37,slate,.30);
 txt(number(tilt,2,@"°"),x+216,y+56,65,ac,.57,0,true);
 txt(@"向前偏移",x+664,y+60,32,slate);
 txt(number(X1-X0,5,@" BU"),x+1038,y+59,38,navy,.40,1,true);
 line(x+38,y+116,x+1040,y+116,light);
 // Original x and z retain the same units and scale. +X points left in this camera.
 for(int k=1;k<=9;k++)line(X(.01*k),Y(.938),X(.01*k),Y(.964),grid);
 for(int k=939;k<=964;k+=5)line(X(.092),Y(.001*k),X(.010),Y(.001*k),grid);
 NSBezierPath *fill=[NSBezierPath bezierPath];
 for(NSInteger i=0;i<sec.count;i++){
  NSArray *s=sec[i];NSPoint p=NSMakePoint(X([s[2] doubleValue]),Y([s[0] doubleValue]));
  if(i==0)[fill moveToPoint:p];else[fill lineToPoint:p];
 }
 for(NSInteger i=sec.count-1;i>=0;i--){NSArray *s=sec[i];[fill lineToPoint:NSMakePoint(X([s[1] doubleValue]),Y([s[0] doubleValue]))];}
 [fill closePath];[C(ac,.077) setFill];[fill fill];
 for(double z : {.940,.960}){
  line(X(.093),Y(z),X(.010),Y(z),0xbacbd5,2.2,true);
  txt(number(z,3),x+1044,Y(z)-1,29,slate,.28,1,true);
 }
 for(int col:{1,2,3}){
  NSBezierPath *path=[NSBezierPath bezierPath];
  for(NSInteger i=0;i<sec.count;i++){
   NSArray *s=sec[i];NSPoint p=NSMakePoint(X([s[col] doubleValue]),Y([s[0] doubleValue]));
   if(i==0)[path moveToPoint:p];else[path lineToPoint:p];
  }
  [C(col==3?ac:navy)setStroke];path.lineWidth=col==3?8:6;path.lineJoinStyle=NSLineJoinStyleRound;[path stroke];
 }
 line(X(X0),Y(.9637),X(X0),Y(.938),steel,4,true);
 line(X(X0),Y(.940),X(X1),Y(.960),ac,4);
 dot(X(X0),Y(.940),white,15);dot(X(X1),Y(.960),white,15);
 dot(X(X0),Y(.940),ac,10);dot(X(X1),Y(.960),ac,10);
 // Direction text anchors to actual contour ends.
 txt(@"前颈",X([sec.lastObject[2] doubleValue]),Y(.964)-35,30,navy,.33,.5);
 txt(@"后颈",X([sec.lastObject[1] doubleValue]),Y(.964)-35,30,navy,.33,.5);
 txt(@"竖直",X(X0),Y(.938)+36,30,slate,.24,.5);
 txt(@"Z",x+1012,Y(.964)-34,29,slate,.30,.5);
 line(x+38,y+583,x+1040,y+583,light);
 txt(@"颈部前后厚度",x+38,y+646,35,navy,.25);
 txt(@"Z = 0.950",x+278,y+646,30,slate,.28,0,true);
 txt(number([sec[24][6] doubleValue],5,@" BU"),x+1038,y+645,40,navy,.44,1,true);
}
int main(int argc,char **argv){@autoreleasepool{
 assert(argc==3);
 NSDictionary *data=readfile(@"measure_A02.json"),*imgs=readfile([NSString stringWithUTF8String:argv[1]]);
 NSBitmapImageRep *bmp=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:W pixelsHigh:H bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSCalibratedRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
 NSGraphicsContext *g=[NSGraphicsContext graphicsContextWithBitmapImageRep:bmp];CGContextRef cg=g.CGContext;
 CGContextTranslateCTM(cg,0,H);CGContextScaleCTM(cg,1,-1);[NSGraphicsContext setCurrentContext:[NSGraphicsContext graphicsContextWithCGContext:cg flipped:YES]];
 rect(0,0,W,H,ivory);
 rect(54,54,13,72,berry,5);
 txt(@"侧颈与头部位置",98,89,68,navy,.57);
 txt(@"惠惠    /    红魔校服",W-247,90,36,slate,.33,1);
 txt(@"A02",W-55,86,58,teal,.50,1);
 txt(@"左侧 90°",56,207,44,navy,.45);
 txt(@"下颌与领口",294,207,34,slate,.19);
 txt(@"左后侧 105°",924,207,44,navy,.45);
 txt(@"反馈截图的观察角度",1227,207,34,slate,.19);
 txt(@"实际网格侧面轮廓",1749,207,44,navy,.45);
 txt(@"水平和竖直等比例",2825,207,32,slate,.21,1);
 for(int row=0;row<=1;row++){
  int ac=row?teal:berry;double y=265+row*738;
  NSString *label=row?@"A02":@"A01";NSDictionary *info=imgs[label];
  drawRender(info[@"jawL"],55,y,821,712);drawRender(info[@"rearL"],901,y,821,712);
  rect(690,y+21,164,60,ac,12);txt(label,772,y+51,38,white,.53,.5);
  rect(923,y+21,164,60,ac,12);txt(label,1005,y+51,38,white,.53,.5);
  plot(data[label],1747,y,ac);
 }
 line(55,1762,W-55,1762,0xc5d2dd,2.5);
 txt(@"图左为角色前方。两版使用相同视线与取景范围，第一列对比头部前后位置，第二列观察后颈与翻领的关系。",55,1818,34,navy,.23);
 txt(@"彩线为各水平截面的前后边界中点。取 Z = 0.940 与 0.960 两点连线相对竖直线的夹角。",55,1880,33,slate,.17);
 txt(@"Cycles 正交实渲    /    长度单位 BU",W-55,1880,33,slate,.20,1);
 [NSGraphicsContext setCurrentContext:nil];
 NSData *d=[bmp representationUsingType:NSBitmapImageFileTypePNG properties:@{}];assert(d);
 return [d writeToFile:[NSString stringWithUTF8String:argv[2]] atomically:YES]?0:1;
}}
