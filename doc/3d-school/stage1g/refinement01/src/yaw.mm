#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <CoreText/CoreText.h>
#import <ImageIO/ImageIO.h>
#include <vector>
#include <cassert>
// Run from refinement01. This is a comparison page: no local retouch or image warp.
int main(int argc,char**argv){@autoreleasepool{
 const int w=2320,h=900;
 std::vector<unsigned char> data(w*h*4,255);
 auto cs=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
 auto ctx=CGBitmapContextCreate(data.data(),w,h,8,4*w,cs,(CGBitmapInfo)(kCGImageAlphaPremultipliedLast|kCGBitmapByteOrder32Big));
 auto text=[&](NSString* s,CGFloat size,int x,int y,bool bold,BOOL accent=NO){
  auto font=CTFontCreateWithName(bold?CFSTR("PingFangSC-Semibold"):CFSTR("PingFangSC-Regular"),size,nullptr);
  auto color=accent?CGColorCreateSRGB(.59,.16,.21,1):CGColorCreateSRGB(.15,.15,.18,1);
  NSAttributedString *str=[[NSAttributedString alloc] initWithString:s attributes:@{(__bridge NSString*)kCTFontAttributeName:(__bridge id)font,(__bridge NSString*)kCTForegroundColorAttributeName:(__bridge id)color}];
  auto line=CTLineCreateWithAttributedString((__bridge CFAttributedStringRef)str);
  CGContextSetTextPosition(ctx,x,h-y);CTLineDraw(line,ctx);
  CFRelease(line);CFRelease(font);CGColorRelease(color);
 };
 text(@"惠惠  04    /    斜侧面与远眼",48,40,73,true);
 text(@"同一模型、同一比例，逐步加大水平转角",30,1710,71,false);
 NSArray *paths=@[@"../../head-reference-pack/03_profile_and_34_closeup_anatomy.jpg",@"review/angles/yaw-p30.png",@"review/angles/yaw-p45.png",@"review/angles/yaw-p60.png"];
 NSArray *titles=@[@"03  辅助参考  ·  标注 45°",@"R2   +30°",@"R2   +45°",@"R2   +60°"];
 NSArray *marks=@[@"约 71%",@"约 48%",@"约 27%",@"约 5%"];
 for(int i=0;i<4;i++){
  int x=40+565*i;
  auto url=[NSURL fileURLWithPath:paths[i]];
  auto src=CGImageSourceCreateWithURL((__bridge CFURLRef)url,NULL);assert(src);
  auto pic=CGImageSourceCreateImageAtIndex(src,0,NULL);assert(pic);
  auto clip=CGImageCreateWithImageInRect(pic,i?CGRectMake(84,22,810,756):CGRectMake(753,92,464,433));assert(clip);
  CGContextSetInterpolationQuality(ctx,kCGInterpolationHigh);
  CGContextDrawImage(ctx,CGRectMake(x,h-680,540,504),clip);
  CGImageRelease(clip);CGImageRelease(pic);CFRelease(src);
  text(titles[i],32,x,145,true,i==2);
  text(@"远眼 / 近眼",29,x,741,false);
  text(marks[i],34,x+356,741,true,i==2);
 }
 CGContextSetRGBFillColor(ctx,.84,.84,.86,1);CGContextFillRect(ctx,CGRectMake(40,h-782,w-80,2));
 text(@"比较的是虹膜下半部红色区域的可见宽度，受眼睑、透视与光影影响。辅助图的标注角度未经相机标定。",31,40,848,false);
 NSString* name=argc>1?[NSString stringWithUTF8String:argv[1]]:@"review/yaw.png";
 assert(![[NSFileManager defaultManager] fileExistsAtPath:name]);
 auto dst=CGImageDestinationCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:name],CFSTR("public.png"),1,NULL);
 auto im=CGBitmapContextCreateImage(ctx);CGImageDestinationAddImage(dst,im,NULL);assert(CGImageDestinationFinalize(dst));
 CGImageRelease(im);CFRelease(dst);CGContextRelease(ctx);CGColorSpaceRelease(cs);
}}
