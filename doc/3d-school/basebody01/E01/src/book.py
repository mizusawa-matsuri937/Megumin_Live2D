from assembly import *
def layout():
 # An item denotes an actual render pair unless marked as a technical wire.
 result={}
 shape=np.load(E/'work/hand.npz')['L'].astype(float);M=shape[:3,:3];T=shape[:3,3]
 def add(key,group,title,note,spec=None,state='main',ref=None):
  q=spec if spec is not None else SHOTS[key];same=key if key in SHOTS else ref
  a=dict(id=key,title=title,caption=note,group=group,w=q['w'],h=q['h'],m=q['m'],scale=q['scale'],state=state,ref=same)
  if group=='全身' and key not in ['above','below']:a['angle']=q['angle']
  if group not in ('全身','比例','候选') and a['w']==a['h']:a['w']=a['h']=1920
  result[key]=a
 for k,q in SHOTS.items():
  if q['group']=='full':
   add(k,'全身',q['title'],'K · 低帮运动鞋。A03 原正交机位与六灯布置。H = 0.205 BU，发顶至外底 5.6366 H。用并排或滑动检查原头位、肩线和腿轴。' if k not in ['above','below'] else '俯仰机位检查肩部厚度、肘部、脚尖和后颈。两版相机矩阵相同。')
 for k in ['front','l90','r90','back','l45']:
  add('flat_'+k,'比例','独立足底 · '+SHOTS[k]['title'],'关闭两只鞋与短袜。足底 Z=0.018，发顶到足底 1.1375 BU，即 5.5488 H。此处保留原装配坐标，平地放置时根节点整体下移 0.018 BU。',SHOTS[k],'flat',k)
 for k,note in [('half_front','头位不动，保留 A03 脸与短发。双鬓随运动服重新求解。'),('half_l90','下颏 Z=0.9505。上颈 Z=0.940–0.960 段侧影中线前倾 7.83°。'),('half_r90','检查耳下、颈根及肩前鬓发的离衣走势。'),('half_back','抬臂前先看斜方肌至肩峰的衔接，肩胛与锁骨骨点为设计推断。'),('waist','银扣中心仅是服饰标志。腰部控制面位于约 Z=0.735，髋中心约为 0.619。'),('legs','按脚底支撑面与原靴外底区别裸足和着靴高度。膝轴约 Z=0.369，踝轴约 Z=0.054。'),('boots','同一站距与踝位。独立足长 0.109020 BU，脚掌未沿 Z 拉伸。')]:
  add(k,'比例',SHOTS[k]['title'],note,state=('flat' if k in ['legs','boots']else 'main'))
 for k,note in [('upper','从衣领向肩前检查鬓发、上臂与肩窝。胸廓厚度和衣料余量分别建模。'),('jaw','重新使用 A03 上颈。独立头部与颈上段为皮肤内接。'),('neckL','查看颈根延展接头。两级细分后的接合线各端点度数为 2。'),('neckR','头部与颈部保留拆装能力。两侧耳下以 12 个角度、每角度 500 层另验。'),('nape','后发保持原位置。圆领与颈根均可单独检查。'),('locksL','发根固定，发尾自由。此处为当前短袖的独立平衡形态。'),('knees','膝前凸点和膝后压缩带独立于绷带和长袜。')]:
  add(k,'关节',SHOTS[k]['title'],note,state='flat')
 def detail(k,title,desc,tar,eye,sz,state='flat',group='关节'):
  add(k,group,title,desc,camat(tar,eye,sz),state)
 detail('elbow','左肘 · 斜前','肘心 (0.026, 0.147, 0.731) BU。上臂与前臂折线留有轻微后偏。',(.03,.145,.735),(.87,.6,.09),.215)
 detail('arm','前臂 · 旋转带','肘至腕分配两处旋转参考点，近腕沿 H02-S 收束。',(.033,.176,.655),(.38,1,.18),.207)
 detail('knee_side','膝后 · 侧面','前缘过渡与小腿外展分开观察。膝与胫骨的轴仍须试弯。',(.034,.054,.365),(-.18,1,.04),.203)
 detail('ankle','足背与踝部','双足连续五趾。比较脚跟、内外踝、足背和趾根高度。',(.043,0,.077),(.84,.43,.49),.266)
 detail('arch','足弓与支点','正侧观察足弓和跟掌接地，另见足靴剖面。',(.042,.066,.052),(-.03,1,.032),.162)
 detail('plantar','足底 · 趾列','低角度检查双足、趾缝和支撑带。未建生产级脚趾骨架。',(.041,0,.034),(.45,.17,-1.25),.235)
 detail('court','低帮鞋 · 支撑','独立的鞋、袜筒与身体。中性姿态双鞋外底 Z=0。',(.04,0,.082),(.75,.57,.31),.266,'main')
 def palm(k,t,desc,cam,state):
  add(k,'左腕',t,desc,camat(T+M@[-.054,-.012,.326],M@cam,.127),state)
 detail('wrist','前臂与手腕','前臂和 H02-S 在 d≈0.035 BU 接续，腕心位于更靠手掌处。',(.047,.195,.610),(.65,1,.18),.114,'flat','左腕')
 for k,t,desc,st,q in [
  ('handL','伸掌 · 手背','H02-S 原掌与短甲。对照 A03 佩戴 G02 的同一机位。','flat','handL'),
  ('palmL','伸掌 · 掌心','拇指、虎口与指腹均保留原始几何。','flat','palmL'),
  ('glove','G02 · 手背开口','五个指套保持独立开口。装回手套后不隐藏任何手部皮肤。','glove','handL'),
  ('cuffL','袖口与内衬','左袖口独立截开封边，保留原内衬及色区。新臂至袖腔最近约 0.008117 BU。','cuff','cuffL')]:
  add(k,'左腕',t,desc,SHOTS[q],st,q)
 detail('cuff_high','左袖口 · 俯视','观察截断面和手臂可通过的内腔。这是袖口试件，完整宽袖后续另做。',(.046,.200,.602),(.39,1,1.29),.19,'cuff','左腕')
 axis=[-1,.34,-.47]
 palm('open','伸掌 · 装套','手腕空间先按伸掌校准。原手与手套表面均完整。',axis,'glove')
 palm('bare_half','半握 · 独立手','连续曲率场试弯 46%。检查裸手虎口与四指卷曲。',axis,'half')
 palm('half','半握 · 装套','G02 使用相同形变场，手套与手表面最小间距约 0.000180 BU。',axis,'ghalf')
 palm('bare_rod','握杆 · 独立手','相同杆心与杆径，查看指腹对掌和可见间隙。',axis,'rod')
 palm('rod','握杆 · 装套','杆半径 0.007370 BU。手套与手最小间距约 0.000116 BU。当前是无穿透静态试件，不代表已能施力。',axis,'grod')
 palm('rod_side','握杆 · 虎口','拇指套口局部拉伸较大。后续需独立布线、滑移与体积修正。',[-1,-.60,-.39],'grod')
 palm('rod_end','握杆 · 轴向','圆杆使用 256 边截面。按杆轴观察包握关系。',[.31,1,.24],'grod')
 for k,tar,eye,sz,t in [('wire_full',None,None,None,'全身控制网格'),('wire_neck',(.035,0,.864),(.93,.5,.18),.335,'颈根与肩部'),('wire_elbow',(.03,.148,.730),(.8,.75,.1),.177,'肘部支撑环'),('wire_hip',(.03,0,.644),(.97,.39,.18),.288,'腰胯与腿根'),('wire_knee',(.037,.054,.369),(.64,.9,.02),.18,'膝部折线'),('wire_foot',(.043,.066,.063),(.94,.6,.86),.175,'踝部与五趾')]:
  add(k,'布线',t,'真实控制面边界在二级细分表面上的投影。按运动服区域分色，关节带用暖色区分。上下颈和双手接头另验。',SHOTS['front'] if tar is None else camat(tar,eye,sz),'wire')
 for k in ['front','l45','l90','back','half_front']:
  add('alt_'+k,'候选','K 与 S · '+SHOTS[k]['title'],'左为 S，肩坡更低、腰身与四肢略窄。右为推荐 K，肩臂和膝下承托更充分。两版同头位、鞋袜、灯光、相机和姿态，各自重算双鬓。',SHOTS[k],'alt',k)
 for key,label in {'waist':'腰线与裤脚','legs':'腿长与独立足底','boots':'校靴与足弓','upper':'锁骨与肩线','knees':'膝轴与小腿','neckL':'左颈与肩坡','neckR':'右颈与肩坡'}.items():result[key]['title']=label
 return result
