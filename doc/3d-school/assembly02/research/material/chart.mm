// Draw a data chart. Source renders are only read by the measurement script.
#import <Cocoa/Cocoa.h>
#include <cmath>
static const NSInteger W=1960, H=1250;
static NSString *ink=@"272333",*dim=@"655F72",*accent=@"912D4E",*fog=@"ECE8EE";
static NSColor *clr(NSString *s){
    if([s hasPrefix:@"#"]) s=[s substringFromIndex:1];
    unsigned long n=strtoul(s.UTF8String,nullptr,16);
    return [NSColor colorWithSRGBRed:((n>>16)&255)/255. green:((n>>8)&255)/255. blue:(n&255)/255. alpha:1];
}
static void box(double x,double y,double w,double h,NSString *color,double r=0,NSString *stroke=nil) {
    NSRect rect=NSMakeRect(x,H-y-h,w,h);
    NSBezierPath *shape=[NSBezierPath bezierPathWithRoundedRect:rect xRadius:r yRadius:r];
    [clr(color) setFill];[shape fill];
    if(stroke) { [clr(stroke) setStroke];shape.lineWidth=1.25;[shape stroke]; }
}
static void type(double x,double y,NSString *s,double size,NSString *color,CGFloat weight=NSFontWeightRegular,double width=999,bool mono=false){
    NSFont *font=mono?[NSFont monospacedSystemFontOfSize:size weight:weight]:[NSFont systemFontOfSize:size weight:weight];
    NSDictionary *attrs=@{NSFontAttributeName:font,NSForegroundColorAttributeName:clr(color)};
    NSSize extent=[s sizeWithAttributes:attrs];
    if(extent.width>width+1) NSLog(@"WARNING text too wide %.1f > %.1f for %@",extent.width,width,s);
    [s drawAtPoint:NSMakePoint(x,H-y-extent.height) withAttributes:attrs];
}
static void swatch(double x,double y,NSDictionary *p){
    box(x,y,76,46,p[@"hex"],9,@"E0DADB");
    type(x+95,y+4,p[@"hex"],30,ink,NSFontWeightMedium,170,true);
}
int main(int argc,const char *argv[]) {
 @autoreleasepool {
    if(argc!=3) return 2;
    NSData *input=[NSData dataWithContentsOfFile:@(argv[1])];
    if(!input) return 3;
    NSDictionary *j=[NSJSONSerialization JSONObjectWithData:input options:0 error:nil];
    if(![j[@"rows"] count] || ![j[@"profile"] count]) return 4;
    CGColorSpaceRef cs=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef ctx=CGBitmapContextCreate(nullptr,W,H,8,W*4,cs,kCGImageAlphaPremultipliedLast|kCGBitmapByteOrder32Big);
    NSGraphicsContext *context=[NSGraphicsContext graphicsContextWithCGContext:ctx flipped:NO];
    [NSGraphicsContext saveGraphicsState]; [NSGraphicsContext setCurrentContext:context];
    box(0,0,W,H,@"F7F7F9");
    box(65,60,10,92,accent,5);
    type(103,47,@"肤色与光影",58,ink,NSFontWeightBold);
    type(105,126,@"头位与后颈修订前后 · 正面实渲取样",29,dim,NSFontWeightMedium);
    type(1372,57,@"A02    /    红魔校服",35,accent,NSFontWeightSemibold);
    type(1372,115,@"Cycles     ·     sRGB     ·     CIE Lab D65",26,dim);
    box(64,206,1170,929,@"FFFFFF",26,@"E7E4EA");
    box(1260,206,636,929,@"FFFFFF",26,@"E7E4EA");
    type(105,241,@"正面同位置对照",35,ink,NSFontWeightSemibold);
    type(913,247,@"左右均指角色自身",28,dim);
    box(102,313,1092,60,@"F4F2F6",11);
    type(125,325,@"取样区域",27,dim,NSFontWeightMedium);
    type(395,325,@"A01",27,dim,NSFontWeightMedium);
    type(697,325,@"A02",27,dim,NSFontWeightMedium);
    type(1019,325,@"ΔE76",27,dim,NSFontWeightMedium);
    int i=0;
    for(NSDictionary *row in j[@"rows"]){
        double y=392+72*i;
        type(124,y+4,row[@"label"],29,ink,NSFontWeightMedium,254);
        swatch(395,y,row[@"before"]);swatch(697,y,row[@"now"]);
        type(1022,y+5,[NSString stringWithFormat:@"%5.2f",[row[@"dE"] doubleValue]],29,accent,NSFontWeightMedium,150,true);
        if(i<9) box(107,y+58,1083,1,fog);
        i++;
    }
    type(1305,241,@"下巴到颈根",35,ink,NSFontWeightSemibold);
    type(1305,302,@"沿面部中线另取五点，观察明暗过渡。",28,dim,NSFontWeightRegular,550);
    type(1305,372,@"位置",26,dim,NSFontWeightMedium);
    type(1488,372,@"合体肤色",26,dim,NSFontWeightMedium);
    type(1744,372,@"明度 L*",26,dim,NSFontWeightMedium);
    i=0;
    for(NSDictionary *row in j[@"profile"]){
        double y=441+88*i;
        NSDictionary *p=row[@"now"];
        type(1305,y+5,row[@"label"],28,ink,NSFontWeightMedium,170);
        swatch(1488,y,p);
        type(1758,y+5,[NSString stringWithFormat:@"%4.1f",[p[@"Lab"][0] doubleValue]],28,dim,NSFontWeightMedium,99,true);
        i++;
    }
    box(1296,895,562,201,@"FAF3F4",18);
    type(1321,915,@"怎样看色差",29,accent,NSFontWeightSemibold);
    i=0;
    for(NSString *line in j[@"notes"]){
        type(1321,968+37*i,line,26,ink,NSFontWeightRegular,518);
        i++;
    }
    type(66,1172,j[@"footer"],27,dim,NSFontWeightRegular,1828);
    [NSGraphicsContext restoreGraphicsState];
    CGImageRef image=CGBitmapContextCreateImage(ctx);
    NSURL *url=[NSURL fileURLWithPath:@(argv[2])];
    CGImageDestinationRef dest=CGImageDestinationCreateWithURL((__bridge CFURLRef)url,CFSTR("public.png"),1,nullptr);
    CGImageDestinationAddImage(dest,image,nullptr);
    bool ok=CGImageDestinationFinalize(dest);
    CFRelease(dest);CGImageRelease(image);CGContextRelease(ctx);CGColorSpaceRelease(cs);
    return ok?0:1;
 }
}
