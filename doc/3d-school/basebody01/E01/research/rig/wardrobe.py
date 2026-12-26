"""Versioned E01 interface manifest and validation. No GUI or scene edits.
'planning' records are future slots, not exported garments or runtime promises.
"""
from pathlib import Path
import json,hashlib
import numpy as np
here=Path(__file__).resolve().parent
E=here.parents[1]
joint=json.loads((E/'records/joints.json').read_text())
coverage=json.loads((here/'coverage.json').read_text())
q=joint['joints']
def stable(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def sha(v):
    return hashlib.sha256(np.ascontiguousarray(v).view(np.uint8)).hexdigest()
rest=stable({k:[m['xyz'],m['axes_xyz'],m['parent']] for k,m in q.items()})
zones={1:'颈根',2:'胸廓与肩前',3:'腰腹',4:'骨盆'}
for group,side in [(10,'左'),(20,'右')]:
    for n,s in enumerate('上臂 肘 前臂 腕接头 大腿 膝 小腿 足 手'.split(),1):
        zones[group+n]=side+s
proxy={v['key'] for v in joint['proxies']}
items={}
def add(name,label,slot,region,parents,anchors,probes,rims,layer,shader,simulation,stage='planning',mask=None):
    items[name]=dict(label=label,slot=slot,stage=stage,body='E01',pose_digest=rest,
        side='L' if name.endswith('.L') else ('R' if name.endswith('.R') else 'center_or_pair'),
        regions=region,requires=parents.split(),attach=anchors.split(),proxies=probes.split(),
        protect=rims.split(),surface=layer,shade=shader,physics=simulation,
        mask=mask or 'off',weight_route='同侧同区，逐面比法线与距离，面内重心插值。手指独立检索。')
add('practice_top','练习短袖','inner_top',[1,2,3,11,21],'',
    'neck clavicle.L clavicle.R chest','neck chest waist shoulder.L shoulder.R upper_arm.L upper_arm.R',
    'neck sleeve.L sleeve.R hem','短袖内面跟随身体，外面支撑鬓发与手臂接触',
    '暖白、插肩色区与织带仅属本件','颈根与肩缝定位，下摆和袖缘可滑移','E01','shirt_interior')
add('practice_shorts','训练短裤','lower',[3,4,15,25],'','spine pelvis hip.L hip.R',
    'waist pelvis thigh.L thigh.R','belt leg.L leg.R','腰头位于上衣下方，裤管分腿',
    '侧缘颜色随短裤退出','裤腰固定，裤脚保留两圈','E01','shorts_interior')
add('cuff.L','原袖口左侧技术试件','outer_sleeve.L',[13,14,19],'','twist_2.L seam.L',
    'forearm.L palm.L','近肘截口 远端袖缘','局部外料、内衬和封边。限左腕局部检查',
    '原色区 3、4、34','只作静态截面试装，近肘端需对接新袖筒','coupon')
for side,base,lab in [('L',10,'左'),('R',20,'右')]:
    add('glove.'+side,'G02 '+lab+'手套','glove.'+side,[base+4,base+9],'',
        'wrist.'+side+' palm.'+side,'palm.'+side+' forearm.'+side,
        '手背开口 五个露指边 腕口','手套内面贴 H02-S，外面供袖口与握杆接触',
        '保留 ClothTone、Glove zone，禁烘入手背开口','逐指蒙皮，手背开口边独立。旋前旋后另测','E01')
    add('court.'+side,lab+'运动鞋','shoe.'+side,[base+7,base+8],'',
        'ankle.'+side+' toe.'+side+' heel.'+side+' ball.'+side,
        'shin.'+side+' foot.'+side,'鞋口 鞋舌 搭带边',
        '内底在完整脚掌下方，分层外底按原装配地面核对','鞋底、滚边和鞋舌阴影只在运动鞋内',
        '足部带动，外底 Z=0，后续检查抬跟、前掌弯折与内外侧鞋口','E01')
    add('anklet.'+side,lab+'短袜筒','legwear.'+side,[base+7,base+8],'court.'+side,
        'ankle.'+side,'shin.'+side+' foot.'+side,'罗口 鞋内下口',
        '袜筒下口止于低帮鞋内，E01 与对应侧运动鞋配套','罗口亮边随袜筒切换',
        '上口随小腿，下口与鞋内侧滑移，未来完整袜另行制版','E01')
    add('boots.'+side,lab+'校靴','shoe.'+side,[base+7,base+8],'',
        'ankle.'+side+' toe.'+side+' heel.'+side+' ball.'+side,
        'shin.'+side+' foot.'+side,'靴口 翻边 鞋底足弓区',
        '鞋垫贴合足底，靴筒与鞋帮分区，外底承担接地','缝线与靴口阴影随靴切换',
        '重算鞋底接地与支撑点，区分脚跟和前掌的高度')
    add('sleeve.'+side,lab+'宽袖','outer_sleeve.'+side,[base+1,base+2,base+3,base+4],
        'coat','shoulder.'+side+' elbow.'+side,
        'shoulder.'+side+' upper_arm.'+side+' forearm.'+side+' palm.'+side,
        '内衬翻边 腕口 腋下','上臂内层跟随，内衬和外层分面','翻边和袖腔阴影保留在袖件',
        '肩部约束，肘部留松量，宽口与手、躯干、杆架滑动')
add('school_top','粉色衬衫','inner_top',[1,2,3,11,21],'',
    'neck clavicle.L clavicle.R chest','neck chest waist shoulder.L shoulder.R',
    '领座 袖窿 下摆','贴身衬衫内外分层','腋下和领座遮蔽随本件切换',
    '按胸廓、锁骨与呼吸形变，支撑披肩和发丝')
add('collar','翻领与领座','collar',[1,2],'school_top','neck thorax',
    'neck chest','颈口 前中缺口 翻领边','领座内层留颈根余量，领片外面接鬓发',
    'A03 翻领修色随领片启停','颈段和上胸分摊，抬头、低头复查')
add('tie','领结与领带','tie',[1,2,3],'collar','neck thorax','neck chest waist',
    '领结下 带尾','带结固定，带身与衬衫分开','带下接触影跟随领带','带尾自由，胸扣前后顺序单独测')
add('coat','外套上身与后摆','coat',[2,3,4,15,25],'school_top',
    'clavicle.L clavicle.R chest waist pelvis','chest waist pelvis thigh.L thigh.R',
    '前襟 后摆 开衩','外套在衬衫和裙装外，内衬方向独立','A03 菱纹权重、里衬均仅属外套',
    '肩腰固定，后摆在裙装外侧滑动，坐姿检查夹腿')
add('skirt','短裙','lower',[3,4,15,25],'','spine pelvis','waist pelvis thigh.L thigh.R',
    '腰口 内褶 下摆','腰头与裙摆分片，裙摆外侧和外套接触',
    '裙下腿部遮蔽按当前下摆高度及遮挡重算','腰头固定，裙摆与双腿独立。开边不作永久隐藏')
add('belt','腰带与银扣','belt',[3,4],'skirt','spine pelvis','waist pelvis',
    '扣孔 扣针 带尾','腰带内面贴腰头，外侧容纳外套','带孔和银扣留在独立件','银扣保持刚性，带身跟随腰部')
add('shawl','黄色披肩','shawl',[2,11,21],'school_top',
    'clavicle.L clavicle.R chest','chest shoulder.L shoulder.R',
    '肩线 前中交叠 下角','外侧支撑鬓发和编绳，内侧贴衣',
    'A03 左肩修色只跟随披肩','锁骨附近固定，披肩外缘在袖上滑动，重新求解鬓发')
add('braid','编绳','braid',[2,11,21],'shawl','clavicle.L clavicle.R chest',
    'shoulder.L shoulder.R chest','绳缘 前中交点','披肩边界曲线约束','绳下接触影随绳',
    '以披肩实际曲面作驱动，鬓发接触优先按外层')
add('clasp','胸扣与背夹','clasp',[2],'shawl','chest thorax','chest',
    '扣面 背夹 与衣料接点','刚性扣件固定在披肩上，A03 高程仅作复穿参照',
    '高光留在扣件，接触阴影跟随接点','扣面与背夹同一刚性参考架，附属带根共轴')
add('ribbons','垂带','ribbons',[2,3],'clasp','chest','chest waist',
    '带根 带尾','带根固定在扣件，外面独立接发束','接触影随带尾',
    '末端可摆动，与领带及外套分层')
add('stocking.L','左腿深袜','legwear.L',[15,16,17,18],'','hip.L knee.L ankle.L toe.L',
    'thigh.L shin.L foot.L','袜口 鞋内趾根','左腿贴身层，鞋帮下方',
    '袜口亮边与压痕随袜切换','膝前延展、膝后压缩，按左侧独立寻面')
add('wrap.R','右腿绷带','legwear.R',[25,26,27],'','hip.R knee.R ankle.R',
    'thigh.R shin.R','带首 反折 带尾','右腿独立叠层，靴口处复核收边',
    '绷带接触亮边随带切换','膝后滑移，保护反折，按右侧独立寻面')
add('hat','魔法帽','headwear',[],'','head brim','','帽檐 发束出口',
    '帽内壁贴合发量，帽檐作用于外发','帽檐遮光随帽体','发根不随帽自由端固定，改帽型重验发束')
add('staff','法杖','held',[],'','staff.L','palm.L','虎口 指腹 手套指缘',
    '临时试杆仅用于掌形，正式法杖另定','握持阴影绑定道具','按当前握形重定轴心，验证双手约束')
def validate(keys,design=False):
    seen={};checked=set()
    for key in keys:
        if key not in items:raise ValueError('unknown '+key)
        obj=items[key];slot=obj['slot']
        if slot in seen:raise ValueError('slot '+slot)
        if not design and obj['stage']=='planning':raise ValueError('future '+key)
        seen[slot]=key
        if any(x not in keys for x in obj['requires']):raise ValueError('missing '+key)
        if not set(obj['attach'])<=set(q):raise ValueError('attachment '+key)
        if not set(obj['proxies'])<=proxy:raise ValueError('proxy '+key)
        if not set(obj['regions'])<=set(zones):raise ValueError('region '+key)
        if obj['pose_digest']!=rest:raise ValueError('pose '+key)
    def expand(key,stack):
        if key in stack:raise ValueError('cycle '+key)
        if key in checked:return
        for item in items[key]['requires']:expand(item,stack|{key})
        checked.add(key)
    for key in keys:expand(key,set())
    return True
def resolve(mode,keys,expected_pose=rest,expected_vertices=None):
    validate(keys)
    if expected_pose!=rest:raise ValueError('pose digest')
    c=coverage[mode]['cage']
    if expected_vertices is not None and expected_vertices!=c['vertex_sha256']:raise ValueError('rest shape')
    a=np.zeros(c['faces'],dtype=bool)
    with np.load(here/f'masks_{mode}.npz') as z:
        if sha(z['region_by_face'])!=c['region_sha256']:raise ValueError('region domain')
        for key in keys:
            reference=items[key]['mask']
            if reference!='off':a|=z[reference]
    return dict(mode=mode,items=sorted(keys),candidate_mask_sha256=sha(a),candidate_faces=int(a.sum()),
        rest_sha256=expected_pose,vertices=c['vertex_sha256'],faces=c['faces_sha256'],
        active_shades=sorted([items[k]['shade'] for k in keys]))
def selftest():
    sports=['practice_top','practice_shorts']
    shod=sports+['court.L','anklet.L','court.R','anklet.R']
    tests={};negative={}
    full=[key for key,v in items.items() if not key.startswith(('practice_','cuff.','court.','anklet.'))]
    assert validate(full,True)
    assert all(validate([key]+[item for item in full if item!=key],True) for key in full)
    assert validate(sports+['glove.L','glove.R','cuff.L'])
    for mode in ('K','S'):
        a=resolve(mode,sports);b=resolve(mode,sports+['glove.L','cuff.L'])
        c=resolve(mode,list(reversed(sports)))
        assert a==c and a['candidate_mask_sha256']==b['candidate_mask_sha256']
        assert a['candidate_faces']==coverage[mode]['round_trip'][2]['candidate_faces']
        stable_after_failure=a.copy()
        checks={'unknown_slot':lambda:resolve(mode,sports+['absent']),
           'missing_parent':lambda:validate(['ribbons'],True),
           'slot_conflict':lambda:validate(sports+['school_top'],True),
           'future_asset':lambda:resolve(mode,full),
           'old_pose':lambda:resolve(mode,sports,'outdated'),
           'other_body':lambda:resolve(mode,sports,rest,coverage['K' if mode=='S' else 'S']['cage']['vertex_sha256'])}
        negative[mode]={}
        for case,attempt in checks.items():
            try:attempt()
            except ValueError as ex:negative[mode][case]=str(ex)
            else:raise AssertionError(case)
            assert a==stable_after_failure
        shoe_set=resolve(mode,shod)
        assert shoe_set['candidate_mask_sha256']==a['candidate_mask_sha256']
        tests[mode]=[a,b,c,shoe_set]
    return dict(current_sets=tests,invalid_sets_rejected=negative,prepared_modules=len(items),
                school_dependencies_only=full,full_school_geometry_tested=False,
                runtime_changes=False,no_body_faces_deleted=True)
def main():
    trial=selftest()
    manifest=dict(version='E01',pose='A-Pose / +X 前 +Y 角色左 +Z 上 / BU',pose_digest=rest,
      frames='../../records/joints.json',regions=zones,
      domain_note='1 至 4、11 至 18、21 至 28 来自 E01 Region 面域。19 和 29 仅为独立 H02-S 对象路由，腕部接头另存。头与帽独立。',
      body={mode:coverage[mode]['cage'] for mode in ('K','S')},
      support_delta_to_ground=dict(independent_Z=-joint['support']['ground_Z'],school_boot_Z=0.,practice_shoes_Z=0.),
      high_precision='D02/A03 头部、独立上颈、H02-S 与 G02 作为高模参照。修改产生独立工作副本。',
      runtime='未生成实时网格。重拓扑后以区、侧、法线、距离限制候选，再存三角面索引与重心权重。保留每次转移的丢失率和双向误差。',
      activation=['核对静止点、形体、拓扑、面区摘要及槽位依赖','恢复上一次有效组合的临时副本，读取映射和开口保护',
       '逐件减去开口与自由边，求遮挡并集，母体保留完整','按当前鞋底求刚性接地补偿，检查双足和内底高差',
       '清除已脱下衣装的局部遮蔽与亮边，再应用当前衣层着色',
       '更新身体代理、衣物外层与自由边，从原始发束导向重求静态接触',
       '复测可见开口与主动接触，成功再替换显示副本，失败保留上一有效组合'],
      modules=items,validation=trial)
    (here/'wardrobe.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print('E01 interface modules',len(items),'negative tests',sum(len(v) for v in trial['invalid_sets_rejected'].values()))
if __name__=='__main__':main()
