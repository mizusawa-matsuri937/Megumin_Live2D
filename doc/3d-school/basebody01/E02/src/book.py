from field import *
src=readj('../E01/records/shots.json')
shots={}
def put(key,group,tag=None,title=None,note=None,ref=None,mirror=False):
 x=src[ref or key].copy()
 if mirror:
  M=np.diag([1,-1,1,1])@np.array(x['m'])@np.diag([-1,1,1,1]);M[1,3]+=.0019
  x['m']=M.tolist();x['ref']=None
 if tag:x['state']=tag
 if title:x['title']=title
 if note:x['caption']=note
 if ref:x.pop('angle',None)
 x.update(id=key,group=group,match=(None if mirror or ref else key))
 shots[key]=x
for k,t in src.items():
 if t['group']=='全身':put(k,'全身',note='沿用 E01 K 的头高、肩宽和足部支撑。切换参照可比较 A03 校服、E01 分件与这次的连续表面。')
for k in 'flat_front flat_l45 flat_l90 flat_r90 flat_back half_front half_l90 half_r90 half_back waist legs'.split():put(k,'比例对照')
for k,note in {
 'neckL':'左颈从 128 点过渡到 344 点，保留上颈切线，移除旧接合处的内部封口。',
 'neckR':'右侧颈根与耳下。A03 颈中线和头部位置保持原值。',
 'jaw':'下巴与上颈保持单环内接。头部可以独立拆下。',
 'nape':'后颈至双肩。与前侧共用同一接带，检查暗部是否留有接缝。',
 'upper':'锁骨、双鬓与领缘。保留 K 运动服的静力平衡。',
 'locksL':'发根保持原位。检查鬓发在肩前逐渐离开支撑的位置。',
 'wrist':'左腕过渡区两端直接共用原前臂的 96 点与原手的 1,121 点，保留指甲与指腹原坐标。'}.items():put(k,'连续接缝',note=note)
put('wristR','连续接缝','flat','右腕与前臂','右腕独立按原手坐标接续，机位以左侧为参照对称布置。','wrist',True)
for k in 'handL palmL glove cuffL half rod elbow knees knee_side ankle arch plantar court'.split():
 put(k,'手足')
 if k in ('handL','palmL','glove'):
  put(k[:-1]+'R' if k.endswith('L') else 'gloveR','手足','gloveR' if k=='glove' else 'flat',{'handL':'右手 · 手背','palmL':'右手 · 掌心','glove':'右手 · G02'}[k],'镜像已经烘焙，检查左右同源的掌形、拇指方向与指甲着色。',k,True)
for k,t in [('front','正面'),('l90','左侧'),('back','背面'),('wrist','左腕接续'),('neckL','颈部接续'),('ankle','踝部与五趾'),('handL','手背与指尖')]:
 put('uv_'+k,'布线与 UV','atlas','方格 · '+t,'独立 E02 Atlas 的真实棋盘格投影。在完整母体上用短袖短裤分区着色，衣层、鞋袜以及隐藏面开关全部关闭。','flat_'+k if 'flat_'+k in src else k)
for k,t in [('front','正面'),('l90','侧面'),('back','背面'),('handL','G02 掌部'),('ankle','鞋口与踝部')]:
 put('mask_'+k,'遮挡','guard','开口保护 · '+t,'深蓝和蓝绿色为允许遮挡的衣内面，金色为开口保护。所有面保持可见。手部另区分手背与五指。','flat_'+k if 'flat_'+k in src else k)
if __name__=='__main__':writej('records/shots.json',shots)
