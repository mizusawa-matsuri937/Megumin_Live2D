from views import *
def specifics(i):
 return [detail(i,'r45','jaw',[.052,0,.932],.144,False),detail(i,'l90','side',[.038,0,.956],.263,False),detail(i,'l90','hand',[.177,.128,.544],.206,False),detail(i,'r90','hand',[-.044,-.13,.521],.192,False),detail(i,'front','chest',[.03,0,.932],.376,False)]
write('before',specifics(10))
write('after',specifics(5)+[full(5,k,'walk',False)for k in ('l90','front','r45','l45','back','r90')]+[full(2,k,'stand',False)for k in ('front','l90')]+[full(9,'r45','other',False),full(3,'l90','other',False),full(7,'l90','other',False)]+[full(i,k,'size',False) for i in (10,11)for k in ('front','l90')])
