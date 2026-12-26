import json
def full(f,cam,kind='proof',draft=True):
 return dict(path=f'{"work" if draft else "review"}/{kind}_{f}_{cam}.png',cam=cam,frame=f,wh=[675,960] if draft else [1800,2560],center=[.055,0,.583],scale=1.26,samples=6 if draft else 24,draft=draft)
def detail(f,cam,title,center,scale,draft=True):
 row=full(f,cam,title,draft);row.update(wh=[760,760] if draft else [1440,1440],center=center,scale=scale)
 return row
def write(fn,rows):open('records/'+fn+'.json','w').write(json.dumps(rows,indent=1))
if __name__=='__main__':
 write('proof',[full(5,c)for c in ('l90','front','r45')]+[detail(5,'l45','neck',[.035,0,.948],.16),full(2,'front'),full(9,'r45')])
