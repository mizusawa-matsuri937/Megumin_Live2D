"""Offline manifest, thumbnail generation and data-only comparison entries. Original PNGs stay intact."""
from pathlib import Path
import json,sys,os
from PIL import Image
from fit import A,R,file
T=A/'review/thumb';T.mkdir(exist_ok=True,parents=True)
staging='--progress' in sys.argv
def collect():
 views=file('shots.json')
 def make(d):
  i=d['id']
  before=d.get('before')
  keep=('id','frame','group','angle','title','w','h','spin','before','beforeTitle','desc','aligned')
  p={k:v for k,v in d.items() if k in keep}
  p['src']=d.get('src','review/color/'+i+'.png')
  p['clay']=d.get('clay','review/clay/'+i+'.png')
  if not p['clay']:p.pop('clay')
  if before and (A/before).is_file():
   with Image.open(A/before) as im:p['beforeW'],p['beforeH']=im.size
  if d.get('elevation'):p['elevation']=d['elevation']
  return p
 items=[make(d) for d in views]; lookup={x['id']:x for x in items}
 def compare(k,src,title,old,label,desc,aligned=True):
  a=dict(lookup[src],group='compare',id=k,spin=False,title=title,before=old,beforeTitle=label,desc=desc,aligned=aligned)
  items.append(make(a))
 ref='../../../Megumin_3D_Reference/00_live2d_originals/live2d_'
 for k,src,n,img in [('official','front','全身正面','fullbody_front'),('official_half','half_front','半身正面','halfbody_front'),('official_face','head_front','神态与发型','face_hat_closeup'),('official_legs','legs','双腿与长靴','legs_boots_highres')]:
  compare(k,src,'原画 · '+n,ref+img+'.png','官方 Live2D','官方原画戴帽、单手叉腰。A01 脱帽，保留中性 A-Pose。两图各按整幅适配，姿势与尺度有别。',False)
 for k,t in [('front','全身正面'),('half_front','半身正面'),('half_r90','右侧面')]:
  pic={'front':'full','half_front':'half','half_r90':'side'}[k]
  compare('first_'+pic,k,'初装 · '+t,'research/unified/initial_'+k+'.png','首次试装','初装保留原颈顶，鬓发穿入衣料。定稿等比校准整头，并重塑身体上颈。相机与画幅一致。')
 for k,t in [('upper','上衣'),('handR','右手与手套'),('waist','裙褶'),('legs','腿饰'),('boots','长靴')]:
  compare('old_'+k,k,'C26B · '+t,lookup[k]['before'],'C26B · 身体定稿','沿用身体定稿的原相机，核对细节、色彩和高光。')
 for k,t,path,desc in [
  ('proportion','头身比例','art/proportion.png','按正交相机和三维坐标测量，单位头高不含鬓尖。'),
  ('section_neck','颈部纵剖','research/neck/sections.png','颈部向前收窄接入下颌，头和身体仍然可拆。'),
  ('section_hair','鬓发与衣物','research/collision/sections.png','沿真实网格切片，取三角面之间的最短距离。'),
  ('section_clasp','胸扣与垂带剖面','research/body/clasp.png','鬓发在侧面遮住一部分胸扣。用原结构的剖面检查金属背夹与垂带。'),
  ('motion','静态姿态抽检','research/collision/motion.png','只对刚性头部做小幅姿态抽检。未来动作需要颈部和发束共同变形。'),
  ('skin','肤色取样','research/material/skin.png','按实渲取样比较向光处、颏下与裙下的明暗及肤色。')]:
  if (A/path).is_file():
   with Image.open(A/path) as im:w,h=im.size
   items.append(dict(id=k,group='analysis',title=t,src=path,w=w,h=h,spin=False,desc=desc))
  elif not staging:raise FileNotFoundError(path)
 notes={
  'front':'全身每 15° 一个实渲机位。水平拖动环视，滚轮放大后拖动平移。脱帽高度为 5.64 个 D02 标准头高。',
  'half_front':'下颏到领带结约 0.15 个头高。双鬓尖落在金扣两侧、略低于扣心。可拖动环视。',
  'jaw':'颈部上端顺着下颌收窄。正面画右的旧凸起已修顺，衣领与领结保持原样。',
  'low':'斜下方观察下颌转入颈部的弧线。头颈独立内接，几何剖面见检查记录。',
  'under':'仰视 47°。从极低角度能看到领带结和下段领带之间的一小段粉衫，沿用 C26B 原始分件。',
  'napeL':'左后斜下近景。耳后深浅交界含近侧颈缘遮挡下颌的轮廓，接合区仍有轻微色差。',
  'napeR':'右后斜下近景。耳后深浅交界含近侧颈缘遮挡下颌的轮廓，接合区仍有轻微色差。',
  'nape':'后发与颈部最小间距约 0.00069 BU。翻领前缘保留原结构。',
  'locks':'左右发尖都在编绳前方。最近处为角色右侧 0.00214 BU、左侧 0.00146 BU。',
  'claspR':'右侧鬓发遮住部分金属背夹。检查记录中另有胸扣与垂带结构剖面。',
  'claspL':'左侧鬓发遮住部分金属背夹。检查记录中另有胸扣与垂带结构剖面。',
  'boots':'保留 C26B 靴面、翻口和鞋底。可并排对照同机位的身体定稿。',
  'sole':'双靴共 4,017 个三角面位于地平面。可切换白模核对鞋跟和前掌。'
 }
 for item in items:
  if item['id'] in notes:item['desc']=notes[item['id']]
 ordered=[d for d in items if d['group']!='compare' and d['group']!='analysis']
 for prefix in ['official','match_', 'old_', 'first_']:
  ordered.extend(d for d in items if d['group']=='compare' and d['id'].startswith(prefix))
 ordered.extend(d for d in items if d['group']=='analysis')
 assert len(ordered)==len(items)
 return ordered
def main():
 items=collect()
 for d in items:
  p=A/d['src'];t=T/(d['id']+'.webp');d['thumb']=str(t.relative_to(A))
  if p.is_file() and (not t.exists() or t.stat().st_mtime<p.stat().st_mtime):
   with Image.open(p) as im:
    assert im.size==(d['w'],d['h'])
    im.thumbnail((176,200),Image.Resampling.LANCZOS);im.save(t,'WEBP',quality=89)
  if not staging:
   for k in ['src','before','clay','thumb']:
    if k in d:assert (A/d[k]).is_file(),d[k]
 if not staging:
  (R/'gallery.js').write_text('window.GALLERY='+json.dumps(items,ensure_ascii=False,indent=1)+';\n')
 print(len(items),'entries',len(list(T.glob('*.webp'))),'thumbnails')
if __name__=='__main__':main()
