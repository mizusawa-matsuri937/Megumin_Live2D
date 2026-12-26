"""Diagram of real radial plane cuts, not a character render."""
from inspect_profile import *
def traces(v,f,a):
 n=np.array([np.cos(a),np.sin(a)]);t=n[::-1]*np.array([-1,1])
 xy=v[:,:2]-[.043,0]
 d=xy[:,0]*t[0]+xy[:,1]*t[1]
 rad=xy[:,0]*n[0]+xy[:,1]*n[1]
 e=f[(d[f].max(1)>=0)&(d[f].min(1)<0)]
 q=np.stack([rad,v[:,2]],1)*1000
 out=[]
 for p in e:
  c=[]
  for i,j in zip(p,np.roll(p,1)):
   if (d[i]<0)!=(d[j]<0):c.append(q[i]+(q[j]-q[i])*d[i]/(d[i]-d[j]))
  if len(c)==2 and np.all( np.array(c)[:,0]>=10):out.append(c)
 return np.array(out)
def svg(tag='G'):
 v=sv.copy();add(v,path/('jaw_'+tag+'.npz'));add(v,path.parent/'neck/fair.npz')
 lines=['<svg xmlns="http://www.w3.org/2000/svg" width="1730" height="990" viewBox="0 0 1730 990"><rect width="100%" height="100%" fill="#f5f7f9"/><g font-family="PingFang SC, STHeiti, sans-serif" fill="#203445">']
 def tex(x,y,z,size=21):lines.append(f'<text x="{x}" y="{y}" font-size="{size}">{z}</text>')
 tex(54,63,'R2    /    下颌承托与上颈交界',38)
 tex(54,112,'静止空间实际三角面径向切线，向右为远离颈轴。虚线段为颅内的上颈表面。')
 for k,(title,color) in enumerate([('D02 头部','#283744'),('N01 原颈','#ca6c62'),(tag+' + fair 颈部','#007e76')]):
  xx=1010+211*k;lines.append(f'<path d="M {xx} 63 h 44" stroke="{color}" stroke-width="5"/>');tex(xx+55,70,title,20)
 for i,deg in enumerate([0,35,60]):
  x=54+i*554;top=235;bottom=875
  tex(x,195,['正前 0°','斜前 35°','侧前 60°'][i],26)
  lines.append(f'<defs><clipPath id="p{i}"><rect x="{x}" y="{top}" width="515" height="640"/></clipPath></defs><rect x="{x}" y="{top}" width="515" height="640" fill="#ffffff"/><g clip-path="url(#p{i})">')
  for p in range(0,640,80):
   lines.append(f'<path d="M{x} {bottom-p} h515 M{x+p} {top} v640" stroke="#e2e8eb"/>')
  for vert,fac,col in [(sv,sf,'#ca6c62'),(v,sf,'#007e76'),(hv,hf,'#283744')]:
   tr=traces(vert,fac,np.radians(deg));r,z=tr.mean(1).T
   hide=(z>H(r,np.full(len(z),deg)))&(vert is not hv)
   for sel,hid in [(hide,True),(~hide,False)]:
    r1,z1=tr[sel].transpose(2,0,1)
    X=x+(r1-13)*16;Y=bottom-(z1-935)*16
    d=' '.join(f'M{a:.2f},{b:.2f}L{c:.2f},{d:.2f}'for (a,c),(b,d) in zip(X,Y))
    lines.append(f'<path d="{d}" stroke="{col}" stroke-width="{2 if hid else 4}" opacity="{.24 if hid else 1}" stroke-linecap="round" fill="none"/>')
  lines.append('</g>')
  tex(x+9,top+31,'Z 0.975',17);tex(x+9,bottom-10,'0.935',17)
 tex(54,950,'每格 0.005 BU    ·    轴线 X = 0.043，Y = 0    ·    浅线表示颈部在头壳内部延伸，工程图不含材质和光照。')
 lines.append('</g></svg>')
 (path/('section.svg' if tag=='I' else 'section_'+tag+'.svg')).write_text(''.join(lines).replace('虚线段为','浅色线段为'))
if __name__=='__main__':svg();svg('I');(path/'section_I.svg').write_bytes((path/'section.svg').read_bytes())
