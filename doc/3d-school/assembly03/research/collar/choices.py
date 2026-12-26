"""Side-by-side candidate views at original 120° and 105° locations."""
from measure import *
grid=Image.new('RGB',(1360,800),'#ffffff')
for j in [1,2]:
 im=Image.open(P/f'research/trial{j}/collar120.png')
 w=im.width/1960
 box=tuple(round(x*w)for x in [750,535,1550,1035])
 im=im.crop(box).resize((678,399))
 grid.paste(im,((j-1)*680,0))
 other=Image.open(P/f'research/trial{j}/rearL.png')
 box=tuple(int(t*other.width)for t in (.34,.425,.93,.77))
 other=other.crop(box).resize((678,396));grid.paste(other,((j-1)*680,402))
grid.save(Q/'choices.png')
