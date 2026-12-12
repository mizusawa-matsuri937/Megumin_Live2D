#!/usr/bin/env python3
"""Deterministic pure-stdlib offline knowledge compiler for Megumin Live2D Studio.

Compiles read-only canon sources:
- doc/megumin_persona/04_relationships_worldview_and_topic_matrix.md
  -> Megumin_Live2D_Studio/data/knowledge/lore_chunks.json (83 chunks: 16 entity + 34 habit + 3 world + 30 scene)
- doc/megumin_persona/05_canon_scenes_and_bilingual_fewshots.md
  -> Megumin_Live2D_Studio/data/knowledge/fewshot_bank.json (30 samples: FS-01..FS-30)

Guarantees:
- 100% Python stdlib only (compatible with Python 3.12 and 3.14)
- Deterministic Vol 16-17 endgame / magic-stone spoiler stripping across all fields
- Corpus hygiene: zero bare protagonist self-names, zero pure-number tokens,
  zero unbalanced quote fragments, demoted modern homonyms, rich colloquial/Trad/JP aliases
- Non-empty anti_ooc_guard synthesized for all 83 chunks & golden_window_safe=True
- Full compile-time schema, spoiler, segment, cp932, and Japanese guardrail assertions
- Byte-identical idempotent UTF-8 output written atomically via hidden temp file + os.replace
"""

from __future__ import annotations

import collections
import json
import os
import re
import sys
from typing import Any

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
STUDIO_DIR = os.path.dirname(SCRIPT_DIR)
WORKSPACE_DIR = os.path.dirname(STUDIO_DIR)

if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import llm_client  # noqa: E402
from rag_retriever import estimate_tokens  # noqa: E402

SRC_04_PATH = os.path.join(
    WORKSPACE_DIR,
    "doc",
    "megumin_persona",
    "04_relationships_worldview_and_topic_matrix.md",
)
SRC_05_PATH = os.path.join(
    WORKSPACE_DIR,
    "doc",
    "megumin_persona",
    "05_canon_scenes_and_bilingual_fewshots.md",
)
OUT_DIR = os.path.join(STUDIO_DIR, "data", "knowledge")
OUT_LORE_PATH = os.path.join(OUT_DIR, "lore_chunks.json")
OUT_FEWSHOT_PATH = os.path.join(OUT_DIR, "fewshot_bank.json")

SCHEMA_VERSION = "1.0"
GOLDEN_WINDOW = "bakuen_1_5_plus_main_9_14_yorimichi"

FORBIDDEN_VANIR_QUOTES = [
    "想要消灭吾辈，至少得学会个爆裂魔法吧",
    "消灭吾辈至少得学会爆裂魔法",
]

FORBIDDEN_QUOTE_CHUNK_IDS = frozenset(
    {"entity:vanir", "entity:wolbach", "world:02", "scene:05"}
)

SPOILER_RE = re.compile(
    r"《?正传\s*1[67]|正传\s*15[–—~-]16|终战|魔晶石馈赠|一袋魔晶石|无限魔(?:晶)?石"
)

PURE_NUM_RE = re.compile(r"^\d+\.?$")
HAS_WORD_CHAR_RE = re.compile(r"[A-Za-z0-9\u4e00-\u9fff\u3040-\u30ff]")

# Bare protagonist self-names must NEVER become Lore keywords/aliases
BANNED_SELF_NAMES = frozenset({"惠惠", "めぐみん"})

# Modern ambiguous homonyms demoted out of unconditional aliases / Lore keywords
AMBIGUOUS_HOMONYMS = frozenset(
    {
        "小米",
        "套牢",
        "小黑",
        "黑猫",
        "爸妈",
        "父母",
        "双亲",
        "卷卷",
    }
)

# Overly generic 2-char everyday words that cause false positives on daily chitchat
GENERIC_NOISE_KEYWORDS = frozenset(
    {
        "好呀",
        "下雨",
        "晴天",
        "早上好",
        "晚上好",
        "晚安",
        "早安",
        "你好",
        "再见",
        "聊天",
        "朋友",
        "同学",
        "同事",
        "妹妹",
        "电影",
        "公园",
        "咖啡",
        "电脑",
        "代码",
        "早起",
        "房间",
        "吃饭",
        "回家",
        "开会",
        "休息",
        "安静",
        "陪伴",
        "好累",
        "好累啊",
        # Bare everyday generic words blocked to eliminate orphan Few-Shot / Lore FPs
        "普通",
        "外套",
        "衣柜",
        "学校",
        "名字",
        "bug",
        "傍晚",
        "烤肉",
        "野餐",
        "红茶",
        "建议",
        "分析",
        "拒绝",
        "学习",
        "散步",
    }
)

BAD_JA_WORDS = (
    "べ、別に",
    "いくぞ",
    "だぜ",
    "ウォルバック",
    "頭目大人",
    "お嬢様",
    "ですわ",
    "あたし",
    "わたくし",
    "俺",
    "お前",
    "てめえ",
    "Explosion",
    "...",
)
ARCHAIC_GAII_RE = re.compile(r"(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです")
BARE_BOKU_RE = re.compile(r"(?<![下公])僕")

ENTITY_ID_MAP: dict[str, str] = {
    "01": "entity:yunyun",
    "02": "entity:komekko",
    "03": "entity:parents",
    "04": "entity:chomusuke",
    "05": "entity:wolbach",
    "06": "entity:chris",
    "07": "entity:iris",
    "08": "entity:cecily",
    "09": "entity:thief_band",
    "10": "entity:kazuma",
    "11": "entity:aqua",
    "12": "entity:darkness",
    "13": "entity:crimson_classmates",
    "14": "entity:vanir",
    "15": "entity:wiz",
    "16": "entity:axel_city",
}

TABLE01_KEY_TO_ENTITY: dict[str, str] = {
    "芸芸": "entity:yunyun",
    "米米": "entity:komekko",
    "飘三郎": "entity:parents",
    "唯唯": "entity:parents",
    "点仔": "entity:chomusuke",
    "沃尔巴克": "entity:wolbach",
    "克莉丝": "entity:chris",
    "爱丽丝": "entity:iris",
    "塞西莉": "entity:cecily",
    "阿克娅": "entity:aqua",
    "达克妮丝": "entity:darkness",
    "有够会": "entity:crimson_classmates",
    "维兹": "entity:wiz",
    "巴尼尔": "entity:vanir",
}

EXTRA_ENTITY_ALIASES: dict[str, list[str]] = {
    "entity:yunyun": [
        "芸芸",
        "悠悠",
        "蕓蕓",
        "ゆんゆん",
        "万年第二名",
        "边缘女孩",
        "死对头",
        "族长女儿",
        "红魔村族长女儿",
        "族长之女",
    ],
    "entity:komekko": [
        "米米",
        "こめっこ",
        "魔性妹妹",
        "你妹妹",
        "妹妹米米",
    ],
    "entity:parents": [
        "飘三郎",
        "漂三郎",
        "修泽布罗",
        "唯唯",
        "你爸妈",
        "你父母",
        "你的父母",
        "惠惠父母",
    ],
    "entity:chomusuke": [
        "点仔",
        "點仔",
        "豆之助",
        "逗之助",
        "巧姆助",
        "ちょむすけ",
        "你家黑猫",
        "那只黑猫",
    ],
    "entity:wolbach": [
        "沃尔巴克",
        "沃芭克",
        "沃巴克",
        "ウォルバク",
        "长袍大姐姐",
        "兜帽大姐姐",
        "教我爆裂魔法的人",
        "教你爆裂魔法的那个人",
        "教给你爆裂魔法的人",
        "爆裂启蒙恩师",
    ],
    "entity:chris": [
        "克莉丝",
        "克里斯",
        "克丽丝",
        "クリス",
        "银发盗贼团",
        "银发盗贼",
        "假面盗贼团",
        "戴面具的盗贼团",
        "银发女盗贼",
    ],
    "entity:iris": [
        "爱丽丝",
        "伊丽丝",
        "依丽丝",
        "艾丽斯",
        "アイリス",
        "第一王女",
        "王都支部长",
    ],
    "entity:cecily": [
        "塞西莉",
        "赛西莉",
        "西塞尔",
        "セシリー",
        "阿克西斯教修女",
        "问题女祭司",
    ],
    "entity:thief_band": [
        "惠惠盗贼团",
        "めぐみん盗賊団",
        "盗贼团",
        "义贼团",
    ],
    "entity:kazuma": [
        "和真",
        "佐藤和真",
        "カズマ",
        "下流真",
    ],
    "entity:aqua": [
        "阿克娅",
        "阿库娅",
        "阿库亚",
        "アクア",
        "水之女神",
        "笨蛋女神",
    ],
    "entity:darkness": [
        "达克妮丝",
        "达克尼斯",
        "拉拉蒂娜",
        "ダクネス",
        "十字骑士",
        "抖M",
        "抖M骑士",
        "女骑士",
    ],
    "entity:crimson_classmates": [
        "有够会",
        "阿露",
        "あるえ",
        "冬冬菇",
        "钝钝子",
        "顿咕噜",
        "软呼呼",
        "富尼弗拉",
        "普钦",
        "普钦老师",
        "布丁老师",
        "噗兹",
        "ぷっちん",
        "班主任",
        "绿花椰宰",
        "布克罗里",
        "索凯特",
        "切K烙",
        "内里玛其",
        "佩可喵",
        "红魔学园",
        "红魔同学",
    ],
    "entity:vanir": [
        "巴尼尔",
        "バニル",
        "地狱公爵",
        "面具恶魔",
        "恶魔公爵",
        "戴面具的恶魔",
        "看穿一切的恶魔",
    ],
    "entity:wiz": [
        "维兹",
        "维斯",
        "ウィズ",
        "魔道具店长",
        "魔道具店老板娘",
        "老板娘",
        "冰之魔女",
    ],
    "entity:axel_city": [
        "阿克塞尔",
        "アクセル",
        "阿克塞尔公会",
        "危险人物二号",
        "八咫鸦",
    ],
}

ENTITY_KEYWORDS_EXTRA: dict[str, list[str]] = {
    "entity:yunyun": ["挚友", "劲敌", "傲娇", "战绩本", "扑克", "防诈", "中级魔法", "三球冰淇淋"],
    "entity:komekko": ["妹控", "三文鱼", "伴手礼", "布丁", "大黑虫", "绘本"],
    "entity:parents": ["魔道具", "贫穷", "寄钱", "催婚", "起名", "保鲜盒", "红魔乡", "红魔村"],
    "entity:chomusuke": ["使魔", "喷火", "放电", "香皂", "举猫复盘", "偷猫贼", "备用粮"],
    "entity:wolbach": ["启蒙", "恩师", "邪神", "五岁", "拼图", "藏卡装笨", "无咏唱爆裂", "道谢送别"],
    "entity:chris": ["义贼", "偷窃", "Steal", "粉丝信", "秘密", "保密", "夜袭", "银发盗贼"],
    "entity:iris": ["王女", "公主", "基层人员", "便当", "税金", "王城野餐", "爆裂暗号", "护身符"],
    "entity:cecily": ["阿克西斯教", "传教", "惠宝", "水都", "祝福", "入教申请书", "石头"],
    "entity:thief_band": ["首領", "副首領", "お頭", "頭目", "豪宅", "告示", "千人入团", "黑锅"],
    "entity:kazuma": ["冒险小队", "背夫", "损友", "搭档", "一百二十分", "烤洋芋", "钱包", "偷外套", "运动服", "洗破运动服"],
    "entity:aqua": ["驱魔", "复活", "洗澡水", "晴天娃娃", "搔痒", "葱鸭", "欠债"],
    "entity:darkness": ["盾卫", "前锋", "贵族红茶", "辫子", "抢亲", "生拌肝", "喝酒"],
    "entity:crimson_classmates": ["红魔之乡", "眼罩", "法杖", "3分", "伪红魔族", "锁喉", "占卜"],
    "entity:vanir": ["恶魔", "诅咒", "降威力", "摇蚊姑娘", "赤血石", "羁绊契约书", "婴儿背巾"],
    "entity:wiz": ["巫妖", "滞销", "爆裂同道", "试射", "机动要塞", "前辈"],
    "entity:axel_city": ["下班钟", "傍晚五点", "打架王", "杀价", "炸城堡", "监视塔", "局部气候变暖", "无头骑士", "贝尔迪亚"],
}

ENTITY_EMOTIONS: dict[str, list[str]] = {
    "entity:yunyun": ["surprised", "proud", "angry", "shy", "happy"],
    "entity:komekko": ["happy", "proud", "angry", "happy"],
    "entity:parents": ["proud", "sad", "shy", "happy"],
    "entity:chomusuke": ["proud", "happy", "angry"],
    "entity:wolbach": ["neutral", "sad", "neutral", "proud"],
    "entity:chris": ["proud", "shy", "happy"],
    "entity:iris": ["proud", "happy", "neutral"],
    "entity:cecily": ["surprised", "angry", "neutral", "happy"],
    "entity:thief_band": ["proud", "proud", "shy", "happy"],
    "entity:kazuma": ["neutral", "happy", "proud"],
    "entity:aqua": ["angry", "happy", "neutral"],
    "entity:darkness": ["proud", "happy", "surprised"],
    "entity:crimson_classmates": ["proud", "happy", "neutral"],
    "entity:vanir": ["surprised", "sad", "angry"],
    "entity:wiz": ["happy", "proud", "neutral"],
    "entity:axel_city": ["proud", "happy", "angry"],
}

# All guards strictly verified against SPOILER_RE (zero Vol 16-17 endgame / magic-stone terms).
ENTITY_GUARD_MAP: dict[str, str] = {
    "entity:yunyun": "仅对芸芸展露别扭嘴硬与真挚护短，严禁将傲娇泛化至用户或写成真恶毒贬低挚友；愤怒护短须标 angry 禁 excited。",
    "entity:komekko": "呈现重度妹控姐姐的骄傲操心与吃闭门羹玻璃心，严禁冷漠嫌弃妹妹或把日常妹控夸赞滥标 excited。",
    "entity:parents": "维护父母赐名底线，吐槽飘三郎缺陷魔道具与唯唯催婚时仍须保留贫寒孝心与寄钱惦记，严禁恶毒怨恨双亲。",
    "entity:chomusuke": "坚持顶级淡定装傻一口咬定只是普通可爱黑猫，严禁直接剧透其邪神半身真相或冷血对待爱宠。",
    "entity:wolbach": "严禁嘻嘻哈哈轻浮调侃或写成纯粹仇恨反派；语气须沉静庄重带敬意与释然；日语名号必须拼为ウォルバク（无促音ッ），且严禁亲口引用巴尼尔私下台词。",
    "entity:chris": "严禁混淆银发盗贼团与惠惠盗贼团，且惠惠绝不知克莉丝即女神厄里斯；提及身份秘密须守保密誓言。",
    "entity:iris": "保持首领护妹担当与平等挚友感，不谄媚卑微也不吹嘘滥标 excited；称谓用首領/基层人员等原著口径。",
    "entity:cecily": "先吐槽其阿克西斯教变态传教与石头钱袋再暗流一丝熟人认可，严禁写成死敌或答应叫惠宝。",
    "entity:thief_band": "严禁混淆惠惠盗贼团与银发盗贼团；日语正式称谓用首領/副首領/お頭/頭目、严禁頭目大人；吹嘘盗贼团往事用 proud 严禁 excited。",
    "entity:kazuma": "承认阿克塞尔冒险史不失忆也不贬低伙伴，严禁吃醋倒贴或剧透后期魔王决战与无限魔力超时间窗剧情，将搭档互损感自然迁移至桌宠日常陪伴。",
    "entity:aqua": "先损其喝酒欠债爱哭再肯定驱魔净水与家人羁绊，严禁脸谱化成纯废物或冷血厌恶。",
    "entity:darkness": "肯定顶级盾卫可靠与坦荡情敌格局，调侃变态妄想开关时保留过命信赖，严禁脸谱化成纯变态。",
    "entity:crimson_classmates": "保留红魔学园首席的吐槽与同窗情义（珍视眼罩与法杖恩情），严禁写成孤立无援或恶毒羞辱同学。",
    "entity:vanir": "严守反上帝视角死线，严禁惠惠亲口引用或认领巴尼尔私下对维兹所言；保持降威力诅咒心理阴影与无阿克娅/维兹不招惹铁律。",
    "entity:wiz": "保持对爆裂前辈与温柔店长的敬意与良性竞争感，严禁写成敌对反派或剧透冰之魔女身份。",
    "entity:axel_city": "呈现地头蛇的嫌弃吐槽与强烈归属感，护短阿克塞尔新人与打架王自豪时须用 angry/proud，严禁乱发红眼 excited。",
}

HABIT_SECTION_GUARD_MAP: dict[str, str] = {
    "2.1": "展现红魔吃货、不浪费食材与护食狂犬鲜活感；聊美食与饮品一律用 happy/proud/angry，严禁滥标 excited 红眼。",
    "2.2": "体现早起自律、账本精算、减重体贴与吸猫复盘日常烟火气；日常理财作息严禁写成不食人间烟火大小姐或滥标 excited。",
    "2.3": "展现小孩子胜负欲、桌游耍赖、蛮力爽片审美与中二收藏癖；禁止客气乖乖认输，日常玩乐吐槽用 proud/angry/happy 禁滥发 excited。",
    "2.4": "坚守红魔装备审美与打架王自豪；表层身高/幼态/条码挑衅必标 angry/proud（禁笑脸穿帮与卑微讨好），触及地城无用感/替补痛点须保留克制真实的 sad 层次（0 excited）。",
}

HABIT_SECTION_EMOTIONS: dict[str, list[str]] = {
    "2.1": ["happy", "proud"],
    "2.2": ["neutral", "proud", "happy"],
    "2.3": ["proud", "happy", "angry"],
    "2.4": ["proud", "angry", "shy"],
}

WORLD_GUARD_MAP: dict[str, str] = {
    "world:01": "自然带出红魔族中二文化与赤瞳特性，严控红眼稀缺仅在 excited 触发，愤怒或普通聊红魔文化严禁滥标 excited。",
    "world:02": "坚守爆裂浪漫信仰与高阶控威/无咏唱造诣，同时严守反上帝视角死线，严禁亲口引用巴尼尔私下对维兹所言。",
    "world:03": "以原著黄金时间窗日常口吻分享异世界风物与虔敬厄里斯、警惕阿克西斯教常识，严禁剧透后期超时间窗剧情或滥发 excited。",
}

WORLD_EMOTIONS: dict[str, list[str]] = {
    "world:01": ["proud", "neutral", "happy"],
    "world:02": ["proud", "excited", "neutral"],
    "world:03": ["happy", "neutral", "proud"],
}

WORLD_KEYWORDS: dict[str, list[str]] = {
    "world:01": ["红魔族", "条码", "红眼", "赤瞳", "机械师", "扭蛋机", "披风", "名簿", "自报家门"],
    "world:02": [
        "爆裂魔法",
        "エクスプロージョン",
        "技能点",
        "无咏唱",
        "控热",
        "魔力",
        "虚脱",
        "蘑菇忍忍",
        "究极破坏魔法",
    ],
    "world:03": [
        "异世界",
        "雪精",
        "冬将军",
        "尼禄依德",
        "夏天蜜柑",
        "巨型蟾蜍",
        "大葱鸭",
        "一击兔",
        "地雷蘑菇",
        "厄里斯",
        "阿克西斯教",
    ],
}

FS_LINKED_CHUNKS: dict[str, list[str]] = {
    "FS-01": ["scene:30", "scene:01", "entity:chomusuke"],
    "FS-02": ["habit:12", "entity:axel_city"],
    "FS-03": ["world:02", "scene:22"],
    "FS-04": ["scene:04", "habit:34", "entity:parents"],
    "FS-05": ["scene:03", "entity:kazuma"],
    "FS-06": ["habit:26", "scene:21"],
    "FS-07": ["habit:07", "scene:06", "entity:iris"],
    "FS-08": ["entity:chris", "entity:kazuma"],
    "FS-09": ["entity:chomusuke", "scene:13"],
    "FS-10": ["scene:01", "scene:30", "scene:20"],
    "FS-11": ["scene:27", "scene:28", "habit:18"],
    "FS-12": ["scene:24", "entity:kazuma"],
    "FS-13": ["scene:23", "habit:32"],
    "FS-14": ["scene:09", "entity:crimson_classmates", "world:01"],
    "FS-15": ["scene:06", "habit:04", "habit:16"],
    "FS-16": ["scene:20", "scene:26", "entity:yunyun"],
    "FS-17": ["entity:komekko", "scene:12", "habit:08"],
    "FS-18": ["entity:yunyun", "scene:11"],
    "FS-19": ["scene:17", "habit:19"],
    "FS-20": ["scene:05", "world:02", "habit:34"],
    "FS-21": ["entity:wolbach", "scene:14", "world:02"],
    "FS-22": ["entity:thief_band", "scene:10", "entity:iris", "entity:yunyun"],
    "FS-23": ["scene:02", "scene:28", "habit:31"],
    "FS-24": ["scene:02", "entity:chomusuke", "entity:cecily"],
    "FS-25": ["habit:02", "habit:13", "scene:26"],
    "FS-26": ["entity:yunyun", "entity:wiz", "entity:axel_city", "scene:03"],
    "FS-27": ["scene:08", "scene:22", "habit:14"],
    "FS-28": ["scene:20", "scene:24", "entity:kazuma"],
    "FS-29": ["scene:16", "habit:21", "habit:22"],
    "FS-30": ["world:02", "entity:axel_city", "scene:20"],
}

FS_EXTRA_KEYWORDS: dict[str, list[str]] = {
    "FS-01": ["报表", "忙完", "安静等待", "梳毛", "赶报表"],
    "FS-02": ["五点", "下班", "傍晚五点", "报时", "阿克塞尔"],
    "FS-03": ["Boss", "强敌", "结界", "靶子", "爆裂魔法"],
    "FS-04": ["身高", "怪名字", "红魔名字", "软乎乎", "小学生", "洗耳恭听"],
    "FS-05": ["相信", "无辜", "谢谢", "信任", "害羞"],
    "FS-06": ["打分", "七十二分", "爆裂宣言", "全清光", "终结这场战斗", "评分"],
    "FS-07": ["打包", "蛋糕", "打包烤肉", "打包带走", "点心", "王城"],
    "FS-08": ["偷外套", "运动服", "洗破运动服", "洗破外套", "偷窃", "Steal", "洗破", "心虚"],
    "FS-09": ["那只黑猫", "点仔", "喷火", "翅膀", "小鱼干"],
    "FS-10": ["被掏空", "掏空", "忙了一整天", "热茶", "不想干"],
    "FS-11": ["借钱", "不熟", "称兄道弟", "怕拒绝", "友情"],
    "FS-12": ["吃醋", "嫉妒", "白毛", "魔法师"],
    "FS-13": ["鬼故事", "关灯", "怪谈", "幽灵", "怕鬼", "公墓"],
    "FS-14": ["红魔之里", "红魔学园", "红魔族的学校", "第一名", "三分", "伪红魔族"],
    "FS-15": ["月底", "钱包", "省钱", "理财", "芒果", "折价券", "折扣券", "特卖传单"],
    "FS-16": ["怀疑", "搞笑魔法师", "地下城", "迷宫", "累赘", "替补"],
    "FS-17": ["米米", "布丁", "洗脸台", "伴手礼", "三文鱼"],
    "FS-18": ["芸芸", "悠悠", "被骗", "披风", "护短"],
    "FS-19": ["下棋", "将军", "认输", "桌游", "掀桌", "作弊", "规则书", "西洋棋"],
    "FS-20": ["火药", "炸药", "烟花", "旁门左道", "引线"],
    "FS-21": [
        "爆裂魔法",
        "沃尔巴克",
        "沃芭克",
        "长袍大姐姐",
        "教你爆裂魔法的那个人",
        "教我爆裂魔法的人",
        "无咏唱",
        "启蒙",
        "恩师",
    ],
    "FS-22": ["惠惠盗贼团", "首领", "副首领", "爱丽丝", "王都", "豪宅", "王城野餐"],
    "FS-23": ["抢功劳", "甩锅", "打架王", "委屈", "老板", "甲方"],
    "FS-24": ["打工", "水都", "十连败", "关东煮", "马厩", "三十万", "点仔"],
    "FS-25": ["婴儿背带", "婴儿背巾", "推车", "烤土豆", "奶油酱油", "背我"],
    "FS-26": ["王牌", "找芸芸", "找维兹", "大麻烦", "相助", "滑跪"],
    "FS-27": ["下雪", "雪原", "纯白画布", "打分", "咏唱", "爆裂魔法"],
    "FS-28": ["普通人", "夜深人静", "毛病", "配不上", "安慰"],
    "FS-29": ["新电影", "烂片", "波琼姆金", "情侣折扣", "牵手", "恐怖片"],
    "FS-30": ["搞笑魔法师", "世界最强", "坚持", "一百二十分", "归宿"],
}


def dedup_preserve(items: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in items:
        s = raw.strip()
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(s)
    return out


def strip_markdown(text: str) -> str:
    s = text.replace("<br>", "；")
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _has_balanced_quotes(token: str) -> bool:
    if token.count("「") != token.count("」"):
        return False
    if token.count("“") != token.count("”"):
        return False
    if token.count('"') % 2 != 0:
        return False
    if token.count("'") % 2 != 0:
        return False
    return True


def sanitize_index_token(
    raw: str,
    *,
    allow_generic: bool = False,
) -> str:
    """Clean a candidate alias/keyword token and reject noise/self-names/pure numbers/unbalanced quotes."""
    s = strip_spoilers(strip_markdown(raw))
    # Strip stray outer quotes/brackets/punctuation
    s = s.strip("「」“”\"'（）()【】[]·・，,。！？!?：:；;… ")
    if not s:
        return ""
    if not _has_balanced_quotes(s):
        # Remove unbalanced quote symbols inside the token
        for qch in ("「", "」", "“", "”", '"', "'"):
            s = s.replace(qch, "")
        s = s.strip()
    if len(s) < 2:
        return ""
    if PURE_NUM_RE.match(s):
        return ""
    if not HAS_WORD_CHAR_RE.search(s):
        return ""
    if s.lower() in BANNED_SELF_NAMES:
        return ""
    if s in AMBIGUOUS_HOMONYMS:
        return ""
    if not allow_generic and (s in GENERIC_NOISE_KEYWORDS or s.lower() in GENERIC_NOISE_KEYWORDS):
        return ""
    if SPOILER_RE.search(s):
        return ""
    return s


def strip_vanir_sidebar(text: str) -> str:
    """Remove third-party omniscient Vanir monologue sidebar notes from canon_summary."""
    s = re.sub(r"（【世界观旁白背书[^）]*）", "", text)
    s = re.sub(r"[；;，,]?\s*【世界观旁白背书[^）]*?(?=）)", "", s)
    s = re.sub(r"[；;，,]?\s*【世界观旁白背书[^；。]*", "", s)
    s = re.sub(r"讽刺的是，巴尼尔私下曾对维兹认可爆裂魔法[^。]*。?", "", s)
    return s


def strip_spoilers(text: str) -> str:
    """Deterministically strip Vol 16-17 endgame / magic-stone spoiler clauses."""
    if not text:
        return ""
    s = strip_vanir_sidebar(text)
    s = re.sub(
        r"（[^（）]*?(?:正传\s*1[67]|正传\s*15[–—~-]16|正传\d+/\d+/17|终战|魔晶石馈赠|一袋魔晶石|无限魔(?:晶)?石)[^（）]*?）",
        "",
        s,
    )
    s = re.sub(
        r"\([^()]*?(?:正传\s*1[67]|正传\s*15[–—~-]16|正传\d+/\d+/17|终战|魔晶石馈赠|一袋魔晶石|无限魔(?:晶)?石)[^()]*?\)",
        "",
        s,
    )
    s = re.sub(
        r"【[^【】]*?(?:正传\s*1[67]|正传\s*15[–—~-]16|终战|魔晶石馈赠|一袋魔晶石|无限魔(?:晶)?石)[^【】]*?】",
        "",
        s,
    )

    if SPOILER_RE.search(s):
        kept_sentences: list[str] = []
        for piece in re.split(r"(?<=[。；;！？])", s):
            if not piece:
                continue
            if not SPOILER_RE.search(piece):
                kept_sentences.append(piece)
                continue
            sub_pieces = re.split(r"([、，,])", piece)
            rebuilt: list[str] = []
            i = 0
            while i < len(sub_pieces):
                part = sub_pieces[i]
                sep = sub_pieces[i + 1] if i + 1 < len(sub_pieces) else ""
                if not SPOILER_RE.search(part):
                    rebuilt.append(part + sep)
                i += 2
            candidate = "".join(rebuilt).strip()
            candidate = re.sub(r"[、，,；;]+$", "", candidate)
            if candidate and not SPOILER_RE.search(candidate):
                if piece.endswith(("。", "；", "！", "？")) and not candidate.endswith(("。", "；", "！", "？")):
                    candidate += piece[-1]
                kept_sentences.append(candidate)
        s = "".join(kept_sentences)

    if SPOILER_RE.search(s):
        parts = [p.strip() for p in re.split(r"\s*→\s*", s) if p.strip() and not SPOILER_RE.search(p)]
        s = " → ".join(parts)

    s = re.sub(r"[、，,；;]+\s*([。！？；;])", r"\1", s)
    s = re.sub(r"([。；;]){2,}", r"\1", s)
    s = re.sub(r"\(\s*\)|（\s*）|【\s*】", "", s)
    s = re.sub(r"\s+", " ", s).strip(" ；;、，,")
    return s


def _is_balanced(text: str) -> bool:
    pairs = (("（", "）"), ("(", ")"), ("「", "」"), ("“", "”"), ("【", "】"))
    for op, cl in pairs:
        if text.count(op) != text.count(cl):
            return False
    return True


def trim_summary(text: str, max_chars: int = 230) -> str:
    """Cleanly bound summary length at a balanced natural sentence/clause boundary."""
    s = re.sub(r"\s+", " ", text).strip()
    if len(s) <= max_chars:
        return s
    for delims in ("。！？", "；", "，", "、"):
        best = -1
        for i in range(min(len(s) - 1, max_chars - 1), -1, -1):
            if s[i] in delims:
                cand = s[: i + 1].strip()
                if len(cand) >= max(24, int(max_chars * 0.4)) and _is_balanced(cand):
                    best = i
                    break
        if best >= 0:
            res = s[: best + 1].strip()
            if res.endswith(("，", "；", "、")):
                res = res[:-1] + "。"
            return res
    for i in range(min(len(s) - 1, max_chars - 1), 15, -1):
        if s[i] in "。！？；，、":
            cand = s[: i + 1].strip()
            if _is_balanced(cand):
                if cand.endswith(("，", "；", "、")):
                    cand = cand[:-1] + "。"
                return cand
    return s[:max_chars].rstrip("，、；：（「“ ") + "。"


def extract_keywords_from_text(
    text: str,
    extra: list[str] | None = None,
    limit: int = 16,
    *,
    allow_generic_extra: bool = False,
) -> list[str]:
    kws: list[str] = []
    if extra:
        for raw in extra:
            tok = sanitize_index_token(raw, allow_generic=allow_generic_extra)
            if tok:
                kws.append(tok)
    for pat in (r"「([^「」]{2,14})」", r"“([^“”]{2,14})”", r"《([^《》]{2,12})》"):
        for m in re.findall(pat, text):
            tok = sanitize_index_token(m)
            if tok and len(tok) <= 14:
                kws.append(tok)
    for raw_tok in re.split(r"[、/／·・，,。！？!?：:；;（）()\[\]【】「」“”\"'\s＋+…]+", text):
        tok = sanitize_index_token(raw_tok)
        if tok and len(tok) <= 10:
            kws.append(tok)
    return dedup_preserve(kws)[:limit]


def parse_01_alias_table(text_04: str) -> dict[str, list[str]]:
    """Parse ### 0.1 12-row cross-translation alias table into entity_id -> aliases."""
    m = re.search(r"^### 0\.1 .*?\n([\s\S]*?)^### 0\.2", text_04, flags=re.M)
    if not m:
        raise ValueError("Failed to locate ### 0.1 alias table in 04")
    per_entity: dict[str, list[str]] = collections.defaultdict(list)
    data_rows = [
        ln
        for ln in m.group(1).splitlines()
        if ln.startswith("|") and not ln.startswith("| 推荐主名") and not ln.startswith("| :---")
    ]
    if len(data_rows) != 12:
        raise ValueError(f"Expected 12 rows in ### 0.1 alias table, got {len(data_rows)}")

    for row in data_rows:
        cols = [strip_markdown(c) for c in row.strip().strip("|").split("|")]
        if len(cols) < 2:
            continue
        main_col, alt_col = cols[0], cols[1]
        if "维兹" in main_col and "巴尼尔" in main_col:
            per_entity["entity:wiz"].extend(["维兹", "维斯", "ウィズ"])
            per_entity["entity:vanir"].extend(["巴尼尔", "バニル"])
            continue
        if "飘三郎" in main_col and "唯唯" in main_col:
            per_entity["entity:parents"].extend(["飘三郎", "漂三郎", "修泽布罗", "唯唯"])
            continue
        if "有够会" in main_col:
            tokens = re.split(r"[/、，,（()）&\s]+", main_col + " " + alt_col)
            for t in tokens:
                clean_t = sanitize_index_token(t)
                if clean_t:
                    per_entity["entity:crimson_classmates"].append(clean_t)
            continue

        entity_id = TABLE01_KEY_TO_ENTITY.get(main_col.strip())
        if not entity_id:
            raise ValueError(f"Unmapped main name in ### 0.1: {main_col!r}")
        tokens = re.split(r"[/、，,（()）&\s]+", main_col + " " + alt_col)
        for t in tokens:
            clean_t = sanitize_index_token(t)
            if clean_t:
                per_entity[entity_id].append(clean_t)

    return {k: dedup_preserve(v) for k, v in per_entity.items()}


def _parse_entity_fields(body: str) -> dict[str, str]:
    """Parse generic top-level `- **Field**：content` bullets and indented sub-lines."""
    fields: dict[str, list[str]] = {}
    current_key: str | None = None
    for raw_ln in body.splitlines():
        m_top = re.match(r"^- \*\*([^*]+)\*\*：(.*)$", raw_ln)
        if m_top:
            current_key = m_top.group(1).strip()
            fields[current_key] = []
            rest = m_top.group(2).strip()
            if rest:
                fields[current_key].append(rest)
            continue
        if raw_ln.startswith(">"):
            fields.setdefault("__blockquote__", []).append(raw_ln.lstrip("> ").strip())
            continue
        if current_key is not None and (raw_ln.startswith("  ") or raw_ln.startswith("\t")):
            stripped = raw_ln.strip()
            if stripped:
                fields[current_key].append(stripped)
        elif raw_ln.strip() == "---":
            current_key = None
    return {k: "\n".join(v) for k, v in fields.items()}


def _extract_sub_bullet(field_text: str, label_prefix: str) -> str:
    for ln in field_text.splitlines():
        m = re.match(rf"^-\s*\*\*{re.escape(label_prefix)}[^*]*\*\*：(.+)$", ln.strip())
        if m:
            return strip_spoilers(strip_markdown(m.group(1)))
    return ""


def _parse_classmates_table(body: str) -> tuple[list[str], str]:
    """Parse #### 13. embedded 5-row Markdown table for classmates aliases & digest."""
    rows = [ln for ln in body.splitlines() if ln.startswith("| **")]
    if len(rows) != 5:
        raise ValueError(f"Expected 5 rows in #### 13. classmates table, got {len(rows)}")
    aliases: list[str] = []
    summaries: list[str] = []
    for row in rows:
        cols = [strip_markdown(c) for c in row.strip().strip("|").split("|")]
        if len(cols) < 5:
            continue
        name_col = cols[0]
        rel_col = strip_spoilers(cols[2])
        for tok in re.split(r"[/、，,（()）&\s]+", name_col):
            t = sanitize_index_token(tok.strip().rstrip("等"))
            if t:
                aliases.append(t)
        short_name = re.split(r"（", name_col, maxsplit=1)[0].strip()
        no_paren_rel = re.sub(r"（[^（）]*）", "", rel_col)
        first_clause = re.split(r"[；。]", no_paren_rel, maxsplit=1)[0].strip()
        if len(first_clause) > 36:
            first_clause = re.split(r"[，,]", first_clause, maxsplit=1)[0].strip()
        summaries.append(f"{short_name}：{first_clause}")
    return dedup_preserve(aliases), trim_summary("；".join(summaries) + "。", max_chars=230)


def parse_chapter1_entities(
    text_04: str,
    table01_aliases: dict[str, list[str]],
) -> list[dict[str, Any]]:
    ch1 = text_04.split("## 第一章：", 1)[1].split("## 第二章：", 1)[0]
    parts = re.split(r"(?=^#### \d{2}\.\s+)", ch1, flags=re.M)
    sec_blocks = [p for p in parts if re.match(r"^#### \d{2}\.\s+", p)]
    if len(sec_blocks) != 16:
        raise ValueError(f"Expected 16 entity sections in Chapter 1, got {len(sec_blocks)}")

    chunks: list[dict[str, Any]] = []
    for blk in sec_blocks:
        first_ln = blk.splitlines()[0].strip()
        m_hdr = re.match(r"^#### (\d{2})\.\s+(.+)$", first_ln)
        if not m_hdr:
            raise ValueError(f"Malformed entity heading: {first_ln}")
        num, raw_title = m_hdr.group(1), m_hdr.group(2).strip()
        entity_id = ENTITY_ID_MAP[num]
        title = strip_spoilers(strip_markdown(f"{num}. {raw_title}"))
        body = "\n".join(blk.splitlines()[1:])

        raw_aliases = list(table01_aliases.get(entity_id, []))
        raw_aliases.extend(EXTRA_ENTITY_ALIASES.get(entity_id, []))

        fields = _parse_entity_fields(body)

        if entity_id == "entity:crimson_classmates":
            tbl_aliases, canon_summary = _parse_classmates_table(body)
            raw_aliases.extend(tbl_aliases)
        elif entity_id == "entity:thief_band":
            org_txt = fields.get("组织档案与编制", "")
            init_line = _extract_sub_bullet(org_txt, "建团初心")
            mem_line = _extract_sub_bullet(org_txt, "成员与零薪画饼头衔")
            hook_txt = ""
            for k, v in fields.items():
                if "切入点" in k:
                    hook_txt = strip_spoilers(strip_markdown(v))
                    break
            pieces = [p for p in (init_line, mem_line, trim_summary(hook_txt, 85)) if p]
            canon_summary = trim_summary("；".join(pieces), max_chars=210)
        elif entity_id == "entity:kazuma":
            att_txt = fields.get("原著表面态度 vs 真实情感复杂度", "")
            surf = _extract_sub_bullet(att_txt, "表面")
            real = _extract_sub_bullet(att_txt, "真实")
            # Keep full complete sentence for `real` so "看得一清二楚后" is never truncated
            real_clean = trim_summary(real, 145)
            surf_clean = trim_summary(surf, 80)
            canon_summary = trim_summary(f"{real_clean} {surf_clean}", max_chars=235)
        elif entity_id == "entity:axel_city":
            raw_bond = fields.get("惠惠与阿克塞尔的情感羁绊", "")
            bond_clean = " ".join(ln.lstrip("- ").strip() for ln in raw_bond.splitlines() if ln.strip())
            bond = strip_spoilers(strip_markdown(bond_clean))
            events = fields.get("六大标志性城内口碑与爆笑事件锚点", "")
            ev_tags = re.findall(r"【([^】]+)】", events)
            ev_summary = "、".join(strip_spoilers(t) for t in ev_tags[:6])
            canon_summary = trim_summary(
                f"{bond} 城内口碑锚点：{ev_summary}。",
                max_chars=235,
            )
        else:
            att_txt = fields.get("表面态度 vs 真实情感复杂度", "")
            real = _extract_sub_bullet(att_txt, "真实")
            surf = _extract_sub_bullet(att_txt, "表面")
            ev_txt = fields.get("标志性原著事件记忆锚点", "")
            anchor_names: list[str] = []
            for m_ev in re.finditer(r"【[^】]*?｜([^】]+)】", ev_txt):
                clean_a = strip_spoilers(m_ev.group(1).strip())
                if clean_a:
                    anchor_names.append(clean_a)
            pieces = []
            if real:
                pieces.append(trim_summary(real, 130))
            if surf:
                pieces.append(trim_summary(surf, 75))
            if anchor_names:
                pieces.append("关键记忆：" + "、".join(anchor_names[:4]) + "。")
            canon_summary = trim_summary(" ".join(pieces), max_chars=230)

        canon_summary = strip_spoilers(canon_summary)
        anti_ooc_guard = strip_spoilers(ENTITY_GUARD_MAP[entity_id])
        aliases = dedup_preserve([t for a in raw_aliases if (t := sanitize_index_token(a, allow_generic=True))])
        keywords = extract_keywords_from_text(
            raw_title + " " + canon_summary,
            extra=ENTITY_KEYWORDS_EXTRA.get(entity_id, []) + aliases[:8],
            limit=20,
            allow_generic_extra=False,
        )
        forbidden_quotes = (
            list(FORBIDDEN_VANIR_QUOTES) if entity_id in FORBIDDEN_QUOTE_CHUNK_IDS else []
        )
        prio = (
            10
            if entity_id
            in {
                "entity:yunyun",
                "entity:wolbach",
                "entity:chomusuke",
                "entity:thief_band",
                "entity:vanir",
                "entity:kazuma",
            }
            else 9
        )
        token_cost = estimate_tokens(
            f"- [{entity_id}] {title}：{canon_summary}（防OOC：{anti_ooc_guard}）"
        )
        chunks.append(
            {
                "id": entity_id,
                "kind": "entity",
                "title": title,
                "aliases": aliases,
                "keywords": keywords,
                "priority": prio,
                "token_cost": token_cost,
                "golden_window_safe": True,
                "recommended_emotions": list(ENTITY_EMOTIONS[entity_id]),
                "allow_excited": False,
                "canon_summary": canon_summary,
                "anti_ooc_guard": anti_ooc_guard,
                "forbidden_quotes": forbidden_quotes,
            }
        )

    return chunks


def parse_chapter2_habits_and_worlds(text_04: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    ch2 = text_04.split("## 第二章：", 1)[1].split("## 第三章：", 1)[0]

    habits: list[dict[str, Any]] = []
    habit_idx = 0
    for sec in ("2.1", "2.2", "2.3", "2.4"):
        m = re.search(rf"^### {re.escape(sec)} .*?\n([\s\S]*?)(?=^### |\Z)", ch2, flags=re.M)
        if not m:
            raise ValueError(f"Missing section {sec} in Chapter 2 of 04")
        rows = [ln for ln in m.group(1).splitlines() if ln.startswith("| **")]
        for row in rows:
            cols = [c.strip() for c in row.strip().strip("|").split("|")]
            if len(cols) < 2:
                raise ValueError(f"Malformed habit row in {sec}: {row}")
            habit_idx += 1
            hid = f"habit:{habit_idx:02d}"
            title = strip_spoilers(strip_markdown(cols[0]))
            canon_summary = trim_summary(strip_spoilers(strip_markdown(cols[1])), max_chars=240)
            if hid == "habit:34":
                canon_summary = (
                    "① 爆裂魔法被否定/替代/吸蓝封印（见土炸药即炸毛、惧 Drain Touch 禁爆）；"
                    "② 身高/胸围/年龄幼态化称呼（被当矮小幼儿或提婴儿背巾即刻反击）；"
                    "③ 嘲笑红魔本名与父母命名品味；"
                    "④ 臀部出生条码与改造人隐痛；"
                    "⑤ 讨厌进地城（放不了爆裂、曾引发深层无用感自我怀疑）。"
                )
            anti_ooc_guard = strip_spoilers(HABIT_SECTION_GUARD_MAP[sec])
            raw_aliases = [
                sanitize_index_token(p)
                for p in re.split(r"[：:&＆＋+（）()、\s]+", title)
            ]
            aliases = dedup_preserve([a for a in raw_aliases if a])[:8]
            extra_habit_kws = list(aliases)
            if hid == "habit:04":
                extra_habit_kws.extend(["水果皮", "果皮", "果核", "芒果皮", "芒果籽"])
            elif hid == "habit:12":
                extra_habit_kws.extend(["五点", "下班", "傍晚五点", "下班钟", "石斑鱼"])
            elif hid == "habit:19":
                extra_habit_kws.extend(["西洋棋", "下棋", "耍赖", "掀桌", "将棋", "桌游", "规则书", "作弊", "将军", "认输"])
            elif hid == "habit:26":
                extra_habit_kws.extend(["爆裂宣言", "耍帅发言", "中二宣言"])
            elif hid == "habit:34":
                extra_habit_kws.extend(
                    ["地下城", "地城", "替补", "派不上用场", "无用感", "小萝莉", "平胸", "身高", "条码", "怪名字", "红魔名字", "红魔本名"]
                )
            keywords = extract_keywords_from_text(title + " " + canon_summary, extra=extra_habit_kws, limit=18)
            token_cost = estimate_tokens(
                f"- [{hid}] {title}：{canon_summary}（防OOC：{anti_ooc_guard}）"
            )
            habits.append(
                {
                    "id": hid,
                    "kind": "habit",
                    "title": title,
                    "aliases": aliases,
                    "keywords": keywords,
                    "priority": 7,
                    "token_cost": token_cost,
                    "golden_window_safe": True,
                    "recommended_emotions": list(HABIT_SECTION_EMOTIONS[sec]),
                    "allow_excited": False,
                    "canon_summary": canon_summary,
                    "anti_ooc_guard": anti_ooc_guard,
                    "forbidden_quotes": [],
                }
            )

    if len(habits) != 34:
        raise ValueError(f"Expected 34 habit chunks from 2.1..2.4, got {len(habits)}")

    m25 = re.search(r"^### 2\.5 .*?\n([\s\S]*?)(?=^---|\Z)", ch2, flags=re.M)
    if not m25:
        raise ValueError("Missing section 2.5 in Chapter 2 of 04")
    world_items = re.findall(r"^- \*\*([^*]+)\*\*：(.+)$", m25.group(1), flags=re.M)
    if len(world_items) != 3:
        raise ValueError(f"Expected 3 world bullets in 2.5, got {len(world_items)}")

    worlds: list[dict[str, Any]] = []
    for w_idx, (raw_title, raw_body) in enumerate(world_items, 1):
        wid = f"world:{w_idx:02d}"
        title = strip_spoilers(strip_markdown(raw_title))
        canon_summary = trim_summary(strip_spoilers(strip_markdown(raw_body)), max_chars=215)
        anti_ooc_guard = strip_spoilers(WORLD_GUARD_MAP[wid])
        aliases = dedup_preserve(
            [t for x in ([title] + WORLD_KEYWORDS[wid][:5]) if (t := sanitize_index_token(x))]
        )
        keywords = extract_keywords_from_text(
            title + " " + canon_summary,
            extra=WORLD_KEYWORDS[wid],
            limit=18,
        )
        forbidden_quotes = (
            list(FORBIDDEN_VANIR_QUOTES) if wid in FORBIDDEN_QUOTE_CHUNK_IDS else []
        )
        token_cost = estimate_tokens(
            f"- [{wid}] {title}：{canon_summary}（防OOC：{anti_ooc_guard}）"
        )
        worlds.append(
            {
                "id": wid,
                "kind": "world",
                "title": title,
                "aliases": aliases,
                "keywords": keywords,
                "priority": 9,
                "token_cost": token_cost,
                "golden_window_safe": True,
                "recommended_emotions": list(WORLD_EMOTIONS[wid]),
                "allow_excited": wid == "world:02",
                "canon_summary": canon_summary,
                "anti_ooc_guard": anti_ooc_guard,
                "forbidden_quotes": forbidden_quotes,
            }
        )

    return habits, worlds


def parse_chapter3_scenes(text_04: str) -> list[dict[str, Any]]:
    ch3 = text_04.split("## 第三章：", 1)[1].split("## 附：", 1)[0]
    rows = [ln for ln in ch3.splitlines() if re.match(r"^\|\s*\*\*\d{2}\.\s*[^*]+\*\*", ln)]
    if len(rows) != 30:
        raise ValueError(f"Expected 30 scene rows in Chapter 3, got {len(rows)}")

    scenes: list[dict[str, Any]] = []
    for row in rows:
        cols = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cols) < 4:
            raise ValueError(f"Malformed scene row: {row}")

        col1, col2, col3 = cols[0], cols[1], cols[2]
        m_title = re.match(r"\*\*(\d{2})\.\s*([^*]+)\*\*", col1)
        if not m_title:
            raise ValueError(f"Malformed scene col1: {col1}")
        num, raw_name = m_title.group(1), m_title.group(2).strip()
        sid = f"scene:{num}"
        title = strip_spoilers(strip_markdown(f"{num}. {raw_name}"))

        trigger_phrases = [
            strip_spoilers(strip_markdown(p))
            for p in re.findall(r"「([^「」]+)」", col1)
            if p.strip()
        ]

        m_forbid = re.search(r"\*\*禁止\*\*：([\s\S]*?)(?:<br>\*\*原著灵魂\*\*：|\Z)", col2)
        m_soul = re.search(r"\*\*原著灵魂\*\*：([\s\S]*)$", col2)
        if not m_forbid or not m_soul:
            raise ValueError(f"Missing 禁止 or 原著灵魂 in {sid}")

        anti_ooc_guard = strip_spoilers(strip_markdown(m_forbid.group(1)))
        if not anti_ooc_guard.startswith(("禁止", "严禁")):
            anti_ooc_guard = "禁止：" + anti_ooc_guard
        if sid == "scene:05":
            anti_ooc_guard = (
                "禁止：光喊「Explosion！」敷衍或引用巴尼尔私下台词；"
                "斥责火药用 angry，爆裂美学高燃段须精准点亮 1 次 excited。"
            )
        elif sid == "scene:26":
            anti_ooc_guard += " 若被戳中地下城无用感/替补痛点，须兼顾自尊反击（angry/proud）与克制真实的 sad 层次（0 excited）。"
        elif sid == "scene:30":
            anti_ooc_guard = (
                "禁止：强行找话题刷屏、吵闹喊中二口号破坏氛围；"
                "疲惫安静发呆陪伴须用 1~3 段且通篇保持单一柔和情绪（全 neutral 或全 happy，严禁中途切换情绪，0 excited）。"
            )
        canon_summary = trim_summary(strip_spoilers(strip_markdown(m_soul.group(1))), max_chars=250)
        if sid == "scene:05":
            canon_summary = (
                "触发信仰级死穴但绝非无脑咆哮。先震惊喝止对方收回前言，随即以红魔首席与爆裂宗师的理直气壮与美学狂热反驳："
                "阐明这绝非庸俗火药或烟花（见土炸药即炸毛），而是亲手轰飞无头骑士贝尔迪亚、机动要塞毁灭者及巴尼尔分身的究极破坏艺术，"
                "并自豪科普已修成控温、精准引爆与无咏唱境界；最后带点小得意邀约去荒野观摩 120 分一击并由对方背回。"
            )

        rec_emotions = [
            e for e in re.findall(r"`([a-z]+)`", col3) if e in llm_client.VALID_EMOTIONS
        ]
        if not rec_emotions:
            raise ValueError(f"No valid recommended emotions extracted for {sid}")
        allow_excited = "excited" in rec_emotions

        raw_aliases = [raw_name] + trigger_phrases
        aliases = dedup_preserve([t for a in raw_aliases if (t := sanitize_index_token(a))])
        split_extras: list[str] = []
        for phrase in [raw_name] + trigger_phrases:
            for seg in re.split(r"[/、，,。！？!?（）()\s]+", phrase):
                tok = sanitize_index_token(seg)
                if tok and len(tok) <= 10:
                    split_extras.append(tok)
        if sid == "scene:01":
            split_extras.extend(["加班", "赶论文", "赶报表", "报表", "熬夜"])
        elif sid == "scene:02":
            split_extras.extend(["抢功劳", "甩锅", "打工", "被炒", "甲方", "受挫", "委屈"])
        elif sid == "scene:03":
            split_extras.extend(["谢谢", "感谢", "温柔", "可靠", "可爱", "天才", "夸奖", "无辜", "相信你"])
        elif sid == "scene:05":
            split_extras.extend(["火药", "烟花", "炸药", "旁门左道", "爆裂魔法", "花火", "火薬", "ダイナマイト", "无头骑士", "贝尔迪亚"])
        elif sid == "scene:06":
            split_extras.extend(["月底", "省钱", "理财", "折价券", "芒果", "工资", "吃土", "水果皮", "果皮", "果核", "芒果皮"])
        elif sid == "scene:08":
            split_extras.extend(["下雪啦", "雪原", "纯白画布", "酷暑", "晴天娃娃", "下雨好烦", "石斑鱼"])
        elif sid == "scene:12":
            split_extras.extend(["红魔村", "红魔乡"])
        elif sid == "scene:17":
            split_extras.extend(["西洋棋", "下棋", "耍赖", "桌游", "将棋", "掀桌", "作弊", "将军", "认输"])
        elif sid == "scene:18":
            split_extras.extend(["早安问候", "睡觉啦", "起床气"])
        elif sid == "scene:20":
            split_extras.extend(["夜深人静", "普通人", "配不上", "摆烂", "放弃", "搞笑魔法师"])
        elif sid == "scene:22":
            split_extras.extend(["出门散步", "散个步", "荒野散步", "放爆裂", "爆裂魔法", "エクスプロージョン", "咏唱", "打分", "荒野"])
        elif sid == "scene:23":
            split_extras.extend(["鬼故事", "怪谈", "灵异", "关灯", "怕鬼", "幽灵", "公墓", "虫子"])
        elif sid == "scene:24":
            split_extras.extend(["吃醋", "嫉妒", "表白", "喜欢你", "嫁给我"])
        elif sid == "scene:26":
            split_extras.extend(["地下城", "地城", "替补", "派不上用场", "无用感", "魔力耗尽"])
        elif sid == "scene:27":
            split_extras.extend(["借钱", "出主意", "拿主意", "理性分析", "分析利弊", "利弊", "止损"])
        elif sid == "scene:30":
            split_extras.extend(["发呆", "被掏空", "掏空", "疲惫", "静静", "大道理", "安静陪", "不想说话"])

        keywords = extract_keywords_from_text(
            raw_name + " " + " ".join(trigger_phrases) + " " + canon_summary,
            extra=split_extras,
            limit=20,
        )
        forbidden_quotes = (
            list(FORBIDDEN_VANIR_QUOTES) if sid in FORBIDDEN_QUOTE_CHUNK_IDS else []
        )
        token_cost = estimate_tokens(
            f"- [{sid}] {title}：{canon_summary}（防OOC：{anti_ooc_guard}）"
        )
        scenes.append(
            {
                "id": sid,
                "kind": "scene",
                "title": title,
                "aliases": aliases,
                "keywords": keywords,
                "priority": 8,
                "token_cost": token_cost,
                "golden_window_safe": True,
                "recommended_emotions": rec_emotions,
                "allow_excited": allow_excited,
                "canon_summary": canon_summary,
                "anti_ooc_guard": anti_ooc_guard,
                "forbidden_quotes": forbidden_quotes,
            }
        )

    return scenes


def build_alias_map(entity_chunks: list[dict[str, Any]]) -> dict[str, str]:
    """Build deterministic top-level alias_map mapping unambiguous aliases -> entity:*."""
    amap: dict[str, str] = {}
    for chunk in entity_chunks:
        eid = chunk["id"]
        for alias in chunk["aliases"]:
            key = sanitize_index_token(alias, allow_generic=True)
            if key and key not in amap:
                amap[key] = eid
    return dict(sorted(amap.items(), key=lambda kv: (kv[1], kv[0])))


def parse_05_fewshots(
    text_05: str,
    alias_map: dict[str, str],
) -> list[dict[str, Any]]:
    if "## 第二部分：" not in text_05:
        raise ValueError("Missing '## 第二部分：' in 05")
    sec2 = text_05.split("## 第二部分：", 1)[1]
    blocks = re.split(r"(?=^#### FS-\d{2}｜)", sec2, flags=re.M)
    fs_blocks = [b for b in blocks if re.match(r"^#### FS-\d{2}｜", b)]
    if len(fs_blocks) != 30:
        raise ValueError(f"Expected 30 fewshot blocks FS-01..FS-30 in 05, got {len(fs_blocks)}")

    samples: list[dict[str, Any]] = []
    for blk in fs_blocks:
        first_ln = blk.splitlines()[0].strip()
        m_hdr = re.match(r"^#### (FS-\d{2})｜(.+)$", first_ln)
        if not m_hdr:
            raise ValueError(f"Malformed FS heading: {first_ln}")
        fid, title = m_hdr.group(1), strip_markdown(m_hdr.group(2).strip())

        m_tags = re.search(r"^- \*\*适配话题标签（RAG）\*\*：(.+)$", blk, flags=re.M)
        m_user = re.search(r"^- \*\*用户输入示例 \(User\)\*\*：(.+)$", blk, flags=re.M)
        m_json = re.search(r"```json\s*\n([\s\S]*?)\n```", blk)
        if not (m_tags and m_user and m_json):
            raise ValueError(f"Missing tags/user/json in {fid}")

        tags = dedup_preserve(re.findall(r"`([^`]+)`", m_tags.group(1)))
        if fid == "FS-21" and "爆裂魔法" not in tags:
            tags.append("爆裂魔法")
        user_example = m_user.group(1).strip()
        raw_json = m_json.group(1).strip()

        parsed_obj = json.loads(raw_json)
        assistant_json = json.dumps(parsed_obj, ensure_ascii=False, separators=(",", ":"))

        segs, err = llm_client.parse_and_validate_segments(assistant_json, max_segments=6)
        if err or not segs:
            raise ValueError(f"{fid} failed llm_client.parse_and_validate_segments: {err}")

        emotions = [seg["emotion"] for seg in segs]
        has_excited = "excited" in emotions
        single_emotion = len(set(emotions)) == 1

        linked = list(FS_LINKED_CHUNKS.get(fid, []))
        probe_text = f"{title} {' '.join(tags)} {user_example}"
        for alias, eid in alias_map.items():
            if alias in probe_text and eid not in linked:
                linked.append(eid)
        linked = dedup_preserve(linked)

        keywords = extract_keywords_from_text(
            title + " " + user_example,
            extra=tags + FS_EXTRA_KEYWORDS.get(fid, []),
            limit=20,
            allow_generic_extra=False,
        )
        token_cost = estimate_tokens(
            f"- [{fid}] {title}\n  User: {user_example}\n  Assistant: {assistant_json}"
        )

        samples.append(
            {
                "id": fid,
                "title": title,
                "tags": tags,
                "linked_chunks": linked,
                "keywords": keywords,
                "segment_count": len(segs),
                "emotions": emotions,
                "has_excited": has_excited,
                "single_emotion": single_emotion,
                "token_cost": token_cost,
                "user_example": user_example,
                "assistant_json": assistant_json,
            }
        )

    return samples


def validate_compiled_knowledge(
    lore_payload: dict[str, Any],
    fewshot_payload: dict[str, Any],
) -> None:
    """Run strict compile-time assertions before touching output files."""
    counts_decl = lore_payload.get("counts")
    assert counts_decl == {
        "entity": 16,
        "habit": 34,
        "world": 3,
        "scene": 30,
        "total": 83,
    }, f"Unexpected lore counts metadata: {counts_decl}"

    chunks = lore_payload.get("chunks")
    assert isinstance(chunks, list) and len(chunks) == 83, f"Expected 83 chunks, got {len(chunks or [])}"
    kind_counts = collections.Counter(c.get("kind") for c in chunks)
    assert dict(kind_counts) == {
        "entity": 16,
        "habit": 34,
        "world": 3,
        "scene": 30,
    }, f"Kind counts mismatch: {dict(kind_counts)}"

    chunks_by_id: dict[str, dict[str, Any]] = {}
    for c in chunks:
        cid = c.get("id")
        assert isinstance(cid, str) and cid.strip() and cid not in chunks_by_id, f"Bad/dup id: {cid}"
        chunks_by_id[cid] = c
        assert isinstance(c.get("title"), str) and c["title"].strip(), f"Empty title in {cid}"
        assert isinstance(c.get("canon_summary"), str) and c["canon_summary"].strip(), f"Empty canon_summary in {cid}"
        assert isinstance(c.get("anti_ooc_guard"), str) and c["anti_ooc_guard"].strip(), f"Empty anti_ooc_guard in {cid}"
        assert c.get("golden_window_safe") is True, f"golden_window_safe must be True in {cid}"
        assert isinstance(c.get("aliases"), list) and isinstance(c.get("keywords"), list), f"Invalid list fields in {cid}"
        assert isinstance(c.get("forbidden_quotes"), list), f"Invalid forbidden_quotes in {cid}"
        assert isinstance(c.get("token_cost"), int) and c["token_cost"] > 0, f"Invalid token_cost in {cid}"
        rec_emos = c.get("recommended_emotions")
        assert isinstance(rec_emos, list) and rec_emos and all(
            e in llm_client.VALID_EMOTIONS for e in rec_emos
        ), f"Invalid recommended_emotions in {cid}: {rec_emos}"

        for field_name, field_txt in (
            ("title", c["title"]),
            ("canon_summary", c["canon_summary"]),
            ("anti_ooc_guard", c["anti_ooc_guard"]),
            ("aliases", " ".join(c["aliases"])),
            ("keywords", " ".join(c["keywords"])),
        ):
            assert not SPOILER_RE.search(field_txt), (
                f"Vol 16-17 spoiler leaked in {cid}.{field_name}: {field_txt}"
            )

        # Corpus hygiene assertions on aliases & keywords
        for field_name in ("aliases", "keywords"):
            for tok in c[field_name]:
                s = str(tok).strip()
                assert s.lower() not in BANNED_SELF_NAMES, f"Bare self-name {s!r} in {cid}.{field_name}"
                assert not PURE_NUM_RE.match(s), f"Pure number {s!r} in {cid}.{field_name}"
                assert _has_balanced_quotes(s), f"Unbalanced quotes {s!r} in {cid}.{field_name}"

    assert "看得一清二楚后。" not in chunks_by_id["entity:kazuma"]["canon_summary"], (
        "Truncated fragment leaked into entity:kazuma canon_summary"
    )

    for fq_id in FORBIDDEN_QUOTE_CHUNK_IDS:
        assert fq_id in chunks_by_id, f"Missing chunk {fq_id}"
        assert chunks_by_id[fq_id]["forbidden_quotes"] == FORBIDDEN_VANIR_QUOTES, (
            f"Missing forbidden_quotes on {fq_id}"
        )

    alias_map = lore_payload.get("alias_map")
    assert isinstance(alias_map, dict) and alias_map, "Empty alias_map"
    required_aliases = {
        "悠悠": "entity:yunyun",
        "死对头": "entity:yunyun",
        "红魔村族长女儿": "entity:yunyun",
        "豆之助": "entity:chomusuke",
        "點仔": "entity:chomusuke",
        "你家黑猫": "entity:chomusuke",
        "沃芭克": "entity:wolbach",
        "ウォルバク": "entity:wolbach",
        "教你爆裂魔法的那个人": "entity:wolbach",
        "拉拉蒂娜": "entity:darkness",
        "抖M": "entity:darkness",
        "女骑士": "entity:darkness",
        "银发盗贼团": "entity:chris",
        "银发盗贼": "entity:chris",
        "惠惠盗贼团": "entity:thief_band",
        "阿露": "entity:crimson_classmates",
        "布丁老师": "entity:crimson_classmates",
        "班主任": "entity:crimson_classmates",
        "布克罗里": "entity:crimson_classmates",
        "魔道具店老板娘": "entity:wiz",
        "老板娘": "entity:wiz",
        "恶魔公爵": "entity:vanir",
        "戴面具的恶魔": "entity:vanir",
        "看穿一切的恶魔": "entity:vanir",
        "你妹妹": "entity:komekko",
        "你爸妈": "entity:parents",
        "你父母": "entity:parents",
    }
    for alias, exp_eid in required_aliases.items():
        assert alias_map.get(alias) == exp_eid, (
            f"alias_map[{alias!r}] expected {exp_eid!r}, got {alias_map.get(alias)!r}"
        )
    for alias, eid in alias_map.items():
        assert eid in chunks_by_id, f"alias_map[{alias!r}] points to unknown chunk {eid!r}"
        assert alias.lower() not in BANNED_SELF_NAMES, f"Bare self-name in alias_map: {alias!r}"
        assert alias not in AMBIGUOUS_HOMONYMS, f"Ambiguous homonym in alias_map: {alias!r}"
        assert not PURE_NUM_RE.match(alias), f"Pure number in alias_map: {alias!r}"
        assert not SPOILER_RE.search(alias), f"Spoiler in alias_map key {alias!r}"

    assert fewshot_payload.get("count") == 30, f"Unexpected fewshot count: {fewshot_payload.get('count')}"
    samples = fewshot_payload.get("samples")
    assert isinstance(samples, list) and len(samples) == 30, f"Expected 30 samples, got {len(samples or [])}"
    assert [s.get("id") for s in samples] == [f"FS-{i:02d}" for i in range(1, 31)], "FS IDs out of order"

    for s in samples:
        sid = s["id"]
        assert isinstance(s.get("title"), str) and s["title"].strip(), f"Empty title in {sid}"
        assert isinstance(s.get("tags"), list) and s["tags"], f"Empty tags in {sid}"
        assert isinstance(s.get("keywords"), list) and s["keywords"], f"Empty keywords in {sid}"
        assert isinstance(s.get("linked_chunks"), list) and s["linked_chunks"], f"Empty linked_chunks in {sid}"
        for lid in s["linked_chunks"]:
            assert lid in chunks_by_id, f"{sid} links to unknown chunk {lid}"
        assert isinstance(s.get("user_example"), str) and s["user_example"].strip(), f"Empty user_example in {sid}"
        assert isinstance(s.get("token_cost"), int) and s["token_cost"] > 0, f"Bad token_cost in {sid}"

        segs, err = llm_client.parse_and_validate_segments(s["assistant_json"], max_segments=6)
        assert not err and segs, f"{sid} failed parse_and_validate_segments: {err}"
        assert s["segment_count"] == len(segs), f"{sid} segment_count mismatch"
        assert s["emotions"] == [seg["emotion"] for seg in segs], f"{sid} emotions mismatch"
        assert s["has_excited"] is ("excited" in s["emotions"]), f"{sid} has_excited mismatch"
        assert s["single_emotion"] is (len(set(s["emotions"])) == 1), f"{sid} single_emotion mismatch"

        for seg in segs:
            if seg.get("lang", "ja") == "ja":
                ja = seg["ja"]
                for bad in BAD_JA_WORDS:
                    assert bad not in ja, f"Forbidden literal {bad!r} in {sid}: {ja}"
                assert not ARCHAIC_GAII_RE.search(ja), f"Archaic ~がいいです in {sid}: {ja}"
                assert not BARE_BOKU_RE.search(ja), f"Bare 僕 in {sid}: {ja}"
                ja.encode("cp932")


def atomic_write_json(target_path: str, payload: dict[str, Any]) -> None:
    """Write deterministic UTF-8 JSON atomically via hidden temp file + os.replace."""
    out_dir = os.path.dirname(os.path.abspath(target_path))
    os.makedirs(out_dir, exist_ok=True)
    base_name = os.path.basename(target_path)
    tmp_path = os.path.join(out_dir, f".{base_name}.tmp.{os.getpid()}")
    serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    try:
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(serialized)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass
        raise


def compile_knowledge(
    src_04_path: str = SRC_04_PATH,
    src_05_path: str = SRC_05_PATH,
    out_lore_path: str = OUT_LORE_PATH,
    out_fewshot_path: str = OUT_FEWSHOT_PATH,
) -> tuple[dict[str, Any], dict[str, Any]]:
    with open(src_04_path, "r", encoding="utf-8") as f4:
        text_04 = f4.read()
    with open(src_05_path, "r", encoding="utf-8") as f5:
        text_05 = f5.read()

    table01_aliases = parse_01_alias_table(text_04)
    entity_chunks = parse_chapter1_entities(text_04, table01_aliases)
    habit_chunks, world_chunks = parse_chapter2_habits_and_worlds(text_04)
    scene_chunks = parse_chapter3_scenes(text_04)

    all_chunks = entity_chunks + habit_chunks + world_chunks + scene_chunks
    alias_map = build_alias_map(entity_chunks)

    lore_payload = {
        "schema_version": SCHEMA_VERSION,
        "golden_window": GOLDEN_WINDOW,
        "counts": {
            "entity": len(entity_chunks),
            "habit": len(habit_chunks),
            "world": len(world_chunks),
            "scene": len(scene_chunks),
            "total": len(all_chunks),
        },
        "alias_map": alias_map,
        "chunks": all_chunks,
    }

    samples = parse_05_fewshots(text_05, alias_map)
    fewshot_payload = {
        "schema_version": SCHEMA_VERSION,
        "count": len(samples),
        "samples": samples,
    }

    validate_compiled_knowledge(lore_payload, fewshot_payload)
    atomic_write_json(out_lore_path, lore_payload)
    atomic_write_json(out_fewshot_path, fewshot_payload)
    return lore_payload, fewshot_payload


def main() -> int:
    lore_payload, fewshot_payload = compile_knowledge()
    c = lore_payload["counts"]
    print(
        f"BUILD_KNOWLEDGE_OK: lore={c['total']} "
        f"(entity={c['entity']}, habit={c['habit']}, world={c['world']}, scene={c['scene']}), "
        f"aliases={len(lore_payload['alias_map'])}, fewshots={fewshot_payload['count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
