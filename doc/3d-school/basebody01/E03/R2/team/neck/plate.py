"""Orthographic section plate computed from the original local N01 triangles."""
import numpy as np,sculpt as s
old=s.V
new=s.sculpt(old,falloff=(88.,151.))
w=1600;h=1080
out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="1600" height="1080" fill="#f4f6f8"/><g font-family="PingFang SC, sans-serif" fill="#20364a">']
def text(x,y,size,body,color='#20364a',bold=False):
 out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{600 if bold else 400}">{body}</text>')
def line(pts,color='#bbcbd3',width=2,dash=False):
 d=' '.join(('%0.2f,%0.2f'%(x,y))for x,y in pts)
 attr=' stroke-dasharray="9 7"'if dash else ''
 out.append(f'<polyline points="{d}" stroke="{color}" stroke-width="{width}" fill="none"{attr}/>')
def widths(v):
 tri=v.astype('d')[s.F]; edges=tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2,3)
 e=edges[(edges[:,0,2]<edges[:,1,2])&(edges[:,1,2]>.923)&(edges[:,0,2]<.958)]
 a,b=e.transpose(1,0,2)*1000.
 points=[]
 for z in np.arange(924,957.001,.125):
  use=(a[:,2]<z)&(b[:,2]>=z);p=a[use];q=b[use];p+=(q-p)*((z-p[:,2])/(q-p)[:,2])[:,None]
  points.append([z,p[:,1].min(),p[:,1].max(),42-p[:,0].max(),42-p[:,0].min()])
 return np.array(points)
A,B=widths(old),widths(new)
text(72,76,26,'E03  /  R2     ·     颈部中段校形','#217270',True)
text(70,147,48,'从领口到下颌的弧线','#1b3043',True)
a='#9c5966';b='#037771'
for x,col,txt,dash in [(1000,a,'N01 原轮廓',True),(1260,b,'中段修订',False)]:
 line([(x,126),(x+64,126)],col,5,dash);text(x+79,135,26,txt,col,True)
text(92,225,30,'正面   /   左右宽度',bold=True)
text(868,225,30,'侧面   /   右侧为颈后',bold=True)
for cx,indices in [(410,[1,2]),(1190,[3,4])]:
 def Y(z):return 292+14.9*(957.-z)
 for z in [957,950,941,934,924]:
  y=Y(z);line([(cx-324,y),(cx+324,y)],'#bdcfd4',1.4)
  text(cx-342,y-8,20,'%.3f'%(z/1000),'#718593')
 for points,col,dash in [(A,a,True),(B,b,False)]:
  for i in indices:
   line([(cx+9.4*p[i],Y(p[0])) for p in points],col,4.6,dash)
text(70,873,28,'Z = 0.941    ·    颈宽 0.03932 → 0.03485 BU',b,True)
text(845,873,28,'Z = 0.941    ·    前后深度 0.04626 → 0.04274 BU',b,True)
line([(70,919),(1530,919)])
text(70,972,24,'来自 N01 的肩颈三角面水平截线。横向每 BU 9,400 px，纵向每 BU 14,900 px，左右两图比例一致。')
text(70,1019,24,'仅比较中段修订。Z ≥ 0.955 的颈顶保持不动，未叠加下颌接合修形、头骨缩放和动作。')
out.append('</g></svg>')
(s.HERE/'profile.svg').write_text(''.join(out))
