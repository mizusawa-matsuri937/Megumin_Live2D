from layout import *
label(77,57,'E03    /    06      ·      手部与露指手套',26,green,True)
label(74,113,'握拳时的虎口间隙',57,ink,True)
label(76,195,'同一只左手、同一组指骨角度，比较拇指与食指之间的权重过渡。',29,pale)
for x,col,t in [(1384,coral,'H02-S 皮肤'),(1625,teal,'G02 手套')]:
    line(x,143,x+46,143,col,6);label(x+61,129,t,26,ink,True)
data=np.load(HERE/'section.npz')
for j,tag in enumerate('AB'):
    x=73+j*907; y=267; w=868
    o=json.loads((HERE/f'full_L_fist_100_{tag}.json').read_text())
    box(x,y,x+w,1050,white,20)
    label(x+36,y+38,('A   原始窄过渡','B   加宽虎口过渡')[j],33,ink,True)
    panel=Image.new('RGB',(S*798,S*482),'#fcfaf6'); pd=ImageDraw.Draw(panel)
    cy,cz=.078,.346
    scale=17200
    def q(u,v):return point(399+(u-cy)*scale,241-(v-cz)*scale)
    for u in np.arange(.051,.11,.005):
        pd.line((*q(u,.31),*q(u,.38)),fill='#ede8e2',width=S)
    for v in np.arange(.319,.385,.005):
        pd.line((*q(.04,v),*q(.12,v)),fill='#ede8e2',width=S)
    for part,col in [('glove',teal),('hand',coral)]:
        for a,b in data[tag+part]:
            pd.line((*q(*a),*q(*b)),fill=col,width=4*S)
    im.paste(panel,point(x+35,y+112))
    scale_px=.001/SCALE*scale
    line(x+58,832,x+58+scale_px,832,pale,2);line(x+58,826,x+58,838,pale,2);line(x+58+scale_px,826,x+58+scale_px,838,pale,2)
    label(x+73+scale_px,820,'0.001 BU',20,pale)
    for col,(key,title) in enumerate([('glove_skin','手套与皮肤相交'),('glove_self','手套自身相交'),('gap','最小间隙 · BU')]):
        tx=x+36+col*264
        label(tx,902,title,24,pale)
        val=(str(o[key]['contacts'])+' 对') if col<2 else ('%.8f'%o['glove_skin']['distance_BU'])
        label(tx,958,val,35,(coral,green)[j],True)
label(77,1098,'技术剖面     H02-S 局部 X = −0.010，截线由真实三角面与平面的交线生成。尺寸与机位固定。',25,ink)
label(77,1151,'N01 手部 377 万面与手套 112 万面，独立双四元数蒙皮试算。计数覆盖整个局部，手套自交排除共点面。',25,pale)
im.resize((W,H),Image.Resampling.LANCZOS).save(HERE/'web_section.png')
