"""Actual line intersections of arm triangles with the elbow flexion plane."""
from optimize import *
from PIL import Image,ImageDraw,ImageFont

def cut(v,f,e,h):
 s=(v-e)@h
 a=s[f]
 f=f[(a.min(1)<0)&(a.max(1)>0)]
 seg=[]
 for i,j,k in ((0,1,2),(1,2,0),(2,0,1)):
  m=(s[f[:,i]]*s[f[:,j]]<0)&(s[f[:,i]]*s[f[:,k]]<0)
  x,y,z=f[m][:,[i,j,k]].T
  def line(y):
   return v[x]+(v[y]-v[x])*(s[x]/(s[x]-s[y]))[:,None]
  seg.extend(np.stack((line(y),line(z)),axis=1))
 return np.array(seg)

def plate(fn):
 data=load('arms')
 side='L'
 v,f,ids,fids=section(data,side,lambda t,r,a,u:(t>-.102)&(t<.107))
 e,w,h,t,r,fore,hand=arm.frame(side)
 T=arm.unit(t-h*(h@t))
 P=np.stack((r,T),axis=1)
 case=[(.028,.028,'smooth'),(.044,.065,'smooth'),(.065,.065,'smooth'),(.058,.058,'quartic'),(.052,.052,'smooth')]
 im=Image.new('RGB',(len(case)*465,3*492),'#edf2f2')
 draw=ImageDraw.Draw(im)
 font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',17)
 for i,(out,inn,mode) in enumerate(case):
  weights=bweight(v,side,out,inn,mode)
  for j,angle in enumerate((60,90,130)):
   z,q=deform(v,side,(angle,),weights=weights)
   seg=cut(z,f,e,h)
   dx,dy=465*i+104,492*j+299
   draw.text((dx-82,dy-285),f'{mode} {out} / {inn}     FK {angle} deg',font=font,fill='#254e5b')
   def px(x):return ((x-e)@P)*2520+[dx,dy]
   shoulder=np.array(arm.LANDMARKS[side][0])
   draw.line([tuple(p)for p in px(np.array([.5*(shoulder+e),e,rigid(.5*(w+e),side,(angle,),1)]))],width=2,fill='#b2c0c4')
   draw.ellipse((dx-4,dy-4,dx+4,dy+4),fill='#a1acb1')
   for u,vv in px(seg):
    draw.line([tuple(u),tuple(vv)],width=3,fill='#267f88')
 im.save(ROOT/fn)
if __name__=='__main__':plate('section-pilot.png')
