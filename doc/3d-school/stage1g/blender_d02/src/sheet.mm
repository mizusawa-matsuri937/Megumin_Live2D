#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <CoreText/CoreText.h>
#import <ImageIO/ImageIO.h>
#include <vector>
#include <cassert>
// Run from blender_d02. This is a comparison page: no local retouch or image warp.
int main(int argc,char**argv){@autoreleasepool{
 const int w=1616,h=606;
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
 NSArray *paths=@[@"review/detail/D01_up.png",@"review/detail/D02_up.png"];
 NSArray *titles=@[@"D01    原版",@"D02    下巴微调"];
 for(int i=0;i<2;i++){
  int x=24+796*i;
  text(titles[i],35,x,58,true,i==1);
  text(@"俯视  25°",25,x+635,56,false);
  auto url=[NSURL fileURLWithPath:paths[i]];
  auto src=CGImageSourceCreateWithURL((__bridge CFURLRef)url,NULL);assert(src);
  auto pic=CGImageSourceCreateImageAtIndex(src,0,NULL);assert(pic);
  assert(CGImageGetWidth(pic)>=920&&CGImageGetHeight(pic)==488);
  auto clip=CGImageCreateWithImageInRect(pic,CGRectMake(100,0,772,488));assert(clip);
  CGContextDrawImage(ctx,CGRectMake(x,26,772,488),clip);
  CGImageRelease(clip);CGImageRelease(pic);CFRelease(src);
 }
 NSString* name=argc>1?[NSString stringWithUTF8String:argv[1]]:@"review/chin.png";
 assert(![[NSFileManager defaultManager] fileExistsAtPath:name]);
 auto dst=CGImageDestinationCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:name],CFSTR("public.png"),1,NULL);
 auto im=CGBitmapContextCreateImage(ctx);CGImageDestinationAddImage(dst,im,NULL);assert(CGImageDestinationFinalize(dst));
 CGImageRelease(im);CFRelease(dst);CGContextRelease(ctx);CGColorSpaceRelease(cs);
}}
