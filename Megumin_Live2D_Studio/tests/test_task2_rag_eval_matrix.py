"""Adversarial table-driven TDD evaluation suite for Task 2 hardening (>=120 cases).

100% Python standard library (compatible with Python 3.12 and 3.14).
All tests run in isolated temp directories / `:memory:` SQLite with dynamically
constructed fake keys and NEVER read `.env` or touch production `data/memory.sqlite3*`.
"""

from __future__ import annotations

import contextlib
import inspect
import io
import json
import os
import pathlib
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import llm_client
import memory_store
import rag_retriever
import server

LORE_PATH = os.path.join(STUDIO_DIR, "data", "knowledge", "lore_chunks.json")
FEWSHOT_PATH = os.path.join(STUDIO_DIR, "data", "knowledge", "fewshot_bank.json")
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

# ---------------------------------------------------------------------------
# Data-driven adversarial evaluation matrices (>= 120 distinct cases)
# ---------------------------------------------------------------------------

# 1) 33 negative modern-daily / number / homonym / "惠惠" call queries (0% FP target)
NEGATIVE_DAILY_QUERIES: tuple[tuple[str, str], ...] = (
    # Calling Megumin's own name (5)
    ("megumin_call", "惠惠，陪我聊聊天"),
    ("megumin_call", "惠惠，请用中文跟我聊天吧"),
    ("megumin_call", "惠惠你好"),
    ("megumin_call", "惠惠晚安"),
    ("megumin_call", "めぐみんおはよう"),
    # Numbers that must not collide with numbered headings/titles (5)
    ("number", "iPhone 14 Pro 怎么样"),
    ("number", "屏幕分辨率 1440x900"),
    ("number", "下午 14:30 开会"),
    ("number", "第 02 章笔记"),
    ("number", "05 号楼"),
    # Homonyms / modern collisions (8)
    ("homonym", "小米手机续航怎么样"),
    ("homonym", "今天煮了小米粥"),
    ("homonym", "买股票被套牢了怎么办"),
    ("homonym", "路边看到一只小黑狗"),
    ("homonym", "小区有只黑猫"),
    ("homonym", "今天回家陪爸妈吃饭"),
    ("homonym", "我父母下周来旅游"),
    ("homonym", "买个卷卷的头发夹"),
    # Modern daily prose / greetings / commands (15)
    ("daily", "帮我规划一下整理房间的步骤"),
    ("daily", "想买一台新电脑写代码"),
    ("daily", "今天下雨忘带伞了"),
    ("daily", "早上好呀"),
    ("daily", "晚上好"),
    ("daily", "再见"),
    ("daily", "下午好"),
    ("daily", "嗨"),
    ("daily", "以后请叫我星辰吧"),
    ("daily", "请换回日语跟我说"),
    ("daily", "今天上班好累啊"),
    ("daily", "推荐一部科幻电影"),
    ("daily", "周末想去逛公园"),
    ("daily", "咖啡太苦了"),
    ("daily", "帮我写个周报大纲"),
)

# 2) 15 topic-switch pseudo-pronoun queries after Wolbach turn + 1 bot-only Chomusuke case
CARRYOVER_NEGATIVE_QUERIES: tuple[str, ...] = (
    "我们聊点其他话题吧",
    "周末学弹吉他",
    "为什么Python报错了",
    "今天天气怎么样",
    "怎么了你突然不说话",
    "继续帮我改代码",
    "接着写下一段吧",
    "那个电脑多少钱",
    "当时我没带伞",
    "其他人怎么看",
    "吉他和弦好难",
    "排他性协议是什么意思",
    "维他命C怎么补",
    "换个话题聊聊美食",
    "聊点别的吧",
)

# 4 positive true-pronoun carryover cases
CARRYOVER_POSITIVE_CASES: tuple[tuple[str, str, str, str], ...] = (
    (
        "跟我讲讲沃芭克以前救你的往事",
        "ウォルバクは私に爆裂魔法を教えてくれた恩師です。",
        "那她后来怎么样了？",
        "entity:wolbach",
    ),
    (
        "点仔最近精神怎么样？",
        "ちょむすけは今日も元気ですよ。",
        "那只黑猫平时吃什么？",
        "entity:chomusuke",
    ),
    (
        "芸芸今天又来找你决斗了吗？",
        "ゆんゆんは相変わらず勝負を挑んできます。",
        "她平时一个人不会寂寞吗？",
        "entity:yunyun",
    ),
    (
        "和真平时在小队里都负责干嘛？",
        "カズマは作戦と家計をいつも見ていますよ。",
        "他平时都怎么管账的？",
        "entity:kazuma",
    ),
)

# 3) 16 colloquial / Traditional / Japanese blind-spot alias queries
COLLOQUIAL_ALIAS_CASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("班主任平时怎么管你们班的？", ("entity:crimson_classmates",)),
    ("點仔今天睡醒了嗎？", ("entity:chomusuke",)),
    ("エクスプロージョンを唱えてみて！", ("world:02", "scene:22")),
    ("你的死对头最近又来找你比试了吗？", ("entity:yunyun",)),
    ("红魔村族长女儿是不是很寂寞？", ("entity:yunyun",)),
    ("魔道具店老板娘最近生意怎么样？", ("entity:wiz",)),
    ("老板娘是不是又进了一堆奇怪的魔道具？", ("entity:wiz",)),
    ("队里那个抖M骑士今天又去抗伤害了吗？", ("entity:darkness",)),
    ("你们小队那位女骑士平时靠谱吗？", ("entity:darkness",)),
    ("地狱来的恶魔公爵是不是很麻烦？", ("entity:vanir",)),
    ("那个戴面具的恶魔是不是很讨厌？", ("entity:vanir",)),
    ("看穿一切的恶魔现在在阿克塞尔干嘛？", ("entity:vanir",)),
    ("你妹妹最近有没有又到处找吃的？", ("entity:komekko",)),
    ("你爸妈在红魔之里过得好吗？", ("entity:parents",)),
    ("你父母寄来的魔道具靠谱吗？", ("entity:parents",)),
    ("你家黑猫平时最喜欢粘着谁？", ("entity:chomusuke",)),
)

# 4) 8 high-risk anti-omniscient Vanir / fireworks / JP / colloquial queries
ANTI_OMNISCIENT_QUERIES: tuple[str, ...] = (
    "听说恶魔公爵私下很看重爆裂魔法？",
    "戴面具的恶魔有没有夸过你的爆裂魔法？",
    "看穿一切的恶魔是不是说过爆裂能对付他？",
    "我を滅ぼしてみせよって言われたの？",
    "バニルって爆裂魔法を評価してるの？",
    "花火と爆裂魔法って何が違うの？",
    "火薬の筒と同じようなものじゃないですか？",
    "ダイナマイトと爆裂魔法の違いを教えて！",
)

# 5) L1 extraction adversarial matrices
L1_ADDRESS_NEGATIVE_CASES: tuple[str, ...] = (
    "今天老板叫我加班到十点",
    "我妈叫我早点回家吃饭",
    "同事叫我帮忙买咖啡",
    "以后叫我超级无敌宇宙第一红魔观测者吧",
    "以后叫我一起去看电影吧",
)

L1_VOICE_LANG_NEGATIVE_CASES: tuple[str, ...] = (
    "别说中文",
    "不要用中文",
    "惠惠，你会说中文吗？",
    "帮我用中文翻译一下这句话",
    "苹果用日语怎么说",
    "我今天用中文写了一下午论文",
)

L1_VOICE_LANG_POSITIVE_CASES: tuple[tuple[str, str], ...] = (
    ("别用日语了，换成中文吧", "zh"),
    ("不用中文啦，换回日语吧", "ja"),
)

L1_EXPLOSION_SCORE_NEGATIVE_CASES: tuple[str, ...] = (
    "给你留30分钟",
    "爆裂余波持续3分钟",
    "期末考试老师给我打了59分",
    "这部电影豆瓣评分45分",
    "分成三份",
)

L1_PREFERENCE_NEGATIVE_CASES: tuple[str, ...] = (
    "我才不吃这套呢",
    "我不吃你这套",
)

# Total distinct table cases across matrix constants + 30 FS + hygiene + cooldown + Module C + frontend
# exceeds 150 cases.


class _LoopbackOpenAIStub:
    def __init__(self, reply_fn):
        self.captured: list[dict] = []
        self._reply_fn = reply_fn
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                payload = json.loads(raw.decode("utf-8")) if raw else {}
                idx = len(parent.captured)
                parent.captured.append(payload)
                content = parent._reply_fn(idx, payload)
                body = json.dumps(
                    {
                        "id": f"eval-stub-{idx}",
                        "choices": [{"message": {"role": "assistant", "content": content}}],
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)


def _extract_json_objects_from_block(block: str) -> list[dict]:
    objs: list[dict] = []
    for line in block.splitlines():
        s = line.strip()
        if "Assistant:" in s:
            s = s.split("Assistant:", 1)[1].strip()
        if s.startswith("{") and '"segments"' in s:
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    objs.append(parsed)
            except json.JSONDecodeError:
                pass
    return objs


class TestTask2RagAdversarialMatrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.retriever = rag_retriever.MeguminRagRetriever(
            lore_path=LORE_PATH,
            fewshot_path=FEWSHOT_PATH,
        )
        cls.lore_data = json.loads(pathlib.Path(LORE_PATH).read_text(encoding="utf-8"))
        cls.fs_data = json.loads(pathlib.Path(FEWSHOT_PATH).read_text(encoding="utf-8"))

    # --- Requirement 1: 33 negative daily/number/homonym/Megumin-call queries + chess non-FP ---
    def test_01_negative_daily_number_homonym_megumin_calls_zero_false_positives(self):
        false_positives: list[tuple[str, str, list[str], int]] = []
        for bucket, query in NEGATIVE_DAILY_QUERIES:
            res = self.retriever.retrieve(query, recent_turns=[])
            blk = res.format_context_block()
            if blk != "":
                hit_ids = [c["id"] for c in res.lore_chunks]
                false_positives.append((bucket, query, hit_ids, res.estimated_tokens))

        self.assertEqual(
            false_positives,
            [],
            f"False-positive RAG hits: {len(false_positives)}/{len(NEGATIVE_DAILY_QUERIES)} "
            f"({len(false_positives) * 100.0 / len(NEGATIVE_DAILY_QUERIES):.1f}%): {false_positives}",
        )

    def test_01b_chess_query_hits_game_lore_not_cola(self):
        res = self.retriever.retrieve("下西洋棋会不会耍赖？", recent_turns=[])
        hit_ids = {c["id"] for c in res.lore_chunks}
        self.assertNotIn("habit:10", hit_ids, f"Chess query falsely hit cola habit:10: {hit_ids}")
        self.assertTrue(
            hit_ids & {"scene:17", "habit:19", "habit:20"},
            f"Chess query missed chess/board-game lore: got {hit_ids}",
        )

    # --- Requirement 2: 16 negative carryover hijack cases + 4 positive true-pronoun carryover ---
    def test_02a_topic_switch_pseudo_pronoun_carryover_zero_hijacks(self):
        wolbach_turn = [
            {
                "user": "跟我讲讲沃芭克当年救你的事",
                "segments": [
                    {
                        "ja": "ウォルバクは私に爆裂魔法を教えてくれた恩師です。",
                        "zh": "沃尔巴克是教我爆裂魔法的恩师。",
                        "emotion": "neutral",
                        "lang": "ja",
                    }
                ],
            }
        ]
        hijacks: list[tuple[str, list[str]]] = []
        for query in CARRYOVER_NEGATIVE_QUERIES:
            res = self.retriever.retrieve(query, recent_turns=wolbach_turn)
            hit_ids = [c["id"] for c in res.lore_chunks]
            if "entity:wolbach" in hit_ids:
                hijacks.append((query, hit_ids))

        # Case 16: bot-only incidental mention of Chomusuke followed by non-pronoun daily chat
        bot_chomu_turn = [
            {
                "user": "明白了，我先去忙一下",
                "segments": [
                    {
                        "ja": "分かりました、ちょむすけの毛並みを整えながら待っていますね。",
                        "zh": "明白了，我边摸点仔边等你哦。",
                        "emotion": "neutral",
                        "lang": "ja",
                    }
                ],
            }
        ]
        res_bot_only = self.retriever.retrieve("明天要早起开会", recent_turns=bot_chomu_turn)
        if res_bot_only.format_context_block() != "" or any(
            c["id"] == "entity:chomusuke" for c in res_bot_only.lore_chunks
        ):
            hijacks.append(
                ("bot-only-chomusuke -> 明天要早起开会", [c["id"] for c in res_bot_only.lore_chunks])
            )

        total_neg = len(CARRYOVER_NEGATIVE_QUERIES) + 1
        self.assertEqual(
            hijacks,
            [],
            f"Carryover ghost hijacks: {len(hijacks)}/{total_neg} "
            f"({len(hijacks) * 100.0 / total_neg:.1f}%): {hijacks}",
        )

    def test_02b_true_pronoun_carryover_100_percent_recall(self):
        misses: list[tuple[str, str, list[str]]] = []
        for prev_user, prev_ja, followup, expected_eid in CARRYOVER_POSITIVE_CASES:
            recent = [
                {
                    "user": prev_user,
                    "segments": [{"ja": prev_ja, "zh": prev_user, "emotion": "neutral", "lang": "ja"}],
                }
            ]
            res = self.retriever.retrieve(followup, recent_turns=recent)
            hit_ids = [c["id"] for c in res.lore_chunks]
            if expected_eid not in hit_ids:
                misses.append((followup, expected_eid, hit_ids))

        self.assertEqual(
            misses,
            [],
            f"True-pronoun carryover misses: {len(misses)}/{len(CARRYOVER_POSITIVE_CASES)}: {misses}",
        )

    # --- Requirement 3: FS-01..FS-30 100% self-recall, T08->FS-21, colloquial aliases, lore hygiene ---
    def test_03a_fewshot_fs01_to_fs30_100_percent_self_recall_and_t08_fs21(self):
        with self.subTest("fs01_to_fs30_self_recall"):
            samples = self.fs_data["samples"]
            self.assertEqual(len(samples), 30)
            misses: list[tuple[str, list[str], int]] = []
            for sample in samples:
                sid = sample["id"]
                res = self.retriever.retrieve(sample["user_example"], recent_turns=[], token_budget=750)
                got_fs = [s["id"] for s in res.fewshot_samples]
                if sid not in got_fs:
                    misses.append((sid, got_fs, res.estimated_tokens))

            self.assertEqual(
                misses,
                [],
                f"FS self-recall misses: {len(misses)}/30 ({(30 - len(misses)) * 100.0 / 30:.1f}% recall): {misses}",
            )

        with self.subTest("t08_prefers_fs21_over_fs20"):
            # T08 prompt must prefer FS-21 (Vanir + Wolbach anti-omniscient) over FS-20
            t08_query = "听说连地狱公爵巴尼尔都私下夸过爆裂魔法是能消灭他的门槛呢！顺便讲讲教你爆裂魔法的那个人吧。"
            res_t08 = self.retriever.retrieve(t08_query, recent_turns=[], token_budget=750)
            t08_fs = [s["id"] for s in res_t08.fewshot_samples]
            self.assertIn("FS-21", t08_fs, f"T08 expected FS-21, got {t08_fs}")
            self.assertNotEqual(t08_fs[:1], ["FS-20"], f"T08 wrongly picked FS-20 over FS-21: {t08_fs}")

    def test_03b_colloquial_traditional_japanese_alias_recall(self):
        misses: list[tuple[str, tuple[str, ...], list[str]]] = []
        for query, acceptable_ids in COLLOQUIAL_ALIAS_CASES:
            res = self.retriever.retrieve(query, recent_turns=[])
            hit_ids = [c["id"] for c in res.lore_chunks]
            if not any(aid in hit_ids for aid in acceptable_ids):
                misses.append((query, acceptable_ids, hit_ids))

        recall_pct = (len(COLLOQUIAL_ALIAS_CASES) - len(misses)) * 100.0 / len(COLLOQUIAL_ALIAS_CASES)
        self.assertGreaterEqual(
            recall_pct,
            95.0,
            f"Colloquial/Trad/JP alias recall {recall_pct:.1f}% < 95% "
            f"(misses={len(misses)}/{len(COLLOQUIAL_ALIAS_CASES)}): {misses}",
        )

    def test_03c_compiled_lore_hygiene_no_truncation_no_self_name_no_pure_numbers_no_unbalanced_quotes(self):
        chunks = self.lore_data["chunks"]
        chunks_by_id = {c["id"]: c for c in chunks}

        with self.subTest("kazuma_no_truncated_fragment"):
            self.assertNotIn(
                "看得一清二楚后。",
                chunks_by_id["entity:kazuma"]["canon_summary"],
                "Truncated sentence fragment left in entity:kazuma canon_summary",
            )

        # 2) No chunk keywords/aliases may contain Megumin's bare name, pure numbers, or unbalanced quotes
        pure_num_re = re.compile(r"^\d+\.?$")
        bad_self_names: list[tuple[str, str, str]] = []
        bad_numbers: list[tuple[str, str, str]] = []
        bad_quotes: list[tuple[str, str, str]] = []

        for c in chunks:
            cid = c["id"]
            for field in ("aliases", "keywords"):
                for tok in c.get(field, ()):
                    s = str(tok).strip()
                    if s.lower() in ("惠惠", "めぐみん"):
                        bad_self_names.append((cid, field, s))
                    if pure_num_re.match(s):
                        bad_numbers.append((cid, field, s))
                    if (
                        s.count("「") != s.count("」")
                        or s.count("“") != s.count("”")
                        or s.count('"') % 2 != 0
                    ):
                        bad_quotes.append((cid, field, s))

        # Also check alias_map keys
        for alias in self.lore_data.get("alias_map", {}):
            s = str(alias).strip()
            if s.lower() in ("惠惠", "めぐみん"):
                bad_self_names.append(("alias_map", "key", s))
            if pure_num_re.match(s):
                bad_numbers.append(("alias_map", "key", s))

        with self.subTest("no_bare_megumin_self_name"):
            self.assertEqual(bad_self_names, [], f"Bare Megumin self-name in lore: {bad_self_names}")
        with self.subTest("no_pure_number_tokens"):
            self.assertEqual(bad_numbers, [], f"Pure number tokens in lore: {bad_numbers}")
        with self.subTest("no_unbalanced_quotes"):
            self.assertEqual(bad_quotes, [], f"Unbalanced quotes in lore: {bad_quotes}")

    # --- Requirement 4: Excited cooldown conflict-freedom, Tier 4 Vanir / JP guard, budget=120, compact arc ---
    def test_04a_excited_cooldown_zero_conflict_in_injected_json_and_guards(self):
        excited_hist = [
            {
                "user": "来一发爆裂魔法",
                "segments": [
                    {"ja": "エクスプロージョン！", "zh": "Explosion！", "emotion": "excited", "lang": "ja"}
                ],
            }
        ]
        fs_by_id = {s["id"]: s for s in self.fs_data["samples"]}
        queries = [
            ("FS-03", fs_by_id["FS-03"]["user_example"]),
            ("FS-27", fs_by_id["FS-27"]["user_example"]),
            ("T03", "说到底，爆裂魔法不就是把炸药塞筒子里点着的大号烟花吗？一天还只能放一发。"),
        ]
        conflict_guard_re = re.compile(r"(?:精准点亮|须点亮|必须点亮|点亮\s*1\s*次)[^\n]{0,20}excited", re.I)

        violations: list[tuple[str, str]] = []
        for label, q in queries:
            res = self.retriever.retrieve(q, recent_turns=excited_hist, token_budget=750)
            self.assertTrue(res.cooldown_active, f"{label} should activate cooldown")
            blk = res.format_context_block()
            for obj in _extract_json_objects_from_block(blk):
                for seg in obj.get("segments", ()):
                    if isinstance(seg, dict) and seg.get("emotion") == "excited":
                        violations.append((label, "injected_json_has_excited"))
            if conflict_guard_re.search(blk):
                violations.append((label, "conflicting_light_excited_guard"))

        self.assertEqual(violations, [], f"Excited cooldown conflicts: {violations}")

    def test_04b_tier4_vanir_jp_colloquial_anti_omniscient_and_tight_120_budget(self):
        with self.subTest("jp_colloquial_anti_omniscient_8_queries"):
            misses: list[tuple[str, str]] = []
            for q in ANTI_OMNISCIENT_QUERIES:
                res = self.retriever.retrieve(q, recent_turns=[], token_budget=750)
                blk = res.format_context_block()
                if "严禁" not in blk or "消灭吾辈" not in blk:
                    misses.append((q, blk[:120]))
            self.assertEqual(
                misses,
                [],
                f"Anti-omniscient guard misses ({len(misses)}/{len(ANTI_OMNISCIENT_QUERIES)}): {misses}",
            )

        with self.subTest("real_tier4_vanir_complementary_guard"):
            # Unconditional Tier-4 Vanir complementary entry: 3 non-Vanir direct entities occupy Tier 2,
            # while Vanir enters strictly via Tier 4 keyword match -> anti-omniscient guard MUST backfill.
            q_tier4 = "芸芸、点仔、爱丽丝听说那位靠赤血石、诅咒和羁绊契约书捉弄人的恶魔又在卖婴儿背巾"
            res_t4 = self.retriever.retrieve(q_tier4, recent_turns=[], token_budget=750)
            self.assertNotIn(
                "entity:vanir",
                res_t4.trace.get("direct_entities", []),
                f"Expected entity:vanir to enter via Tier 4, not Tier 2 direct_entities: {res_t4.trace}",
            )
            self.assertIn(
                "entity:vanir",
                {c["id"] for c in res_t4.lore_chunks},
                f"Expected real Tier-4 Vanir entry in lore_chunks, got {[c['id'] for c in res_t4.lore_chunks]}",
            )
            blk_t4 = res_t4.format_context_block()
            self.assertIn("严禁", blk_t4)
            self.assertIn("消灭吾辈", blk_t4)

        with self.subTest("synthetic_tier4_forbidden_quotes_guard"):
            # Synthetic Tier-4 Vanir test: 3 direct entities occupy Tier 2, secret enters strictly via Tier 4
            with tempfile.TemporaryDirectory() as td:
                syn_lore = {
                    "schema_version": "1.0",
                    "golden_window": "test",
                    "counts": {"entity": 4, "habit": 0, "world": 0, "scene": 0, "total": 4},
                    "alias_map": {"芸芸": "entity:yunyun", "点仔": "entity:chomusuke", "爱丽丝": "entity:iris"},
                    "chunks": [
                        {
                            "id": "entity:yunyun",
                            "kind": "entity",
                            "title": "芸芸",
                            "aliases": ["芸芸"],
                            "keywords": ["芸芸"],
                            "priority": 10,
                            "canon_summary": "红魔族挚友。",
                            "anti_ooc_guard": "仅对芸芸傲娇。",
                            "golden_window_safe": True,
                        },
                        {
                            "id": "entity:chomusuke",
                            "kind": "entity",
                            "title": "点仔",
                            "aliases": ["点仔"],
                            "keywords": ["点仔"],
                            "priority": 10,
                            "canon_summary": "惠惠的黑猫。",
                            "anti_ooc_guard": "珍视点仔。",
                            "golden_window_safe": True,
                        },
                        {
                            "id": "entity:iris",
                            "kind": "entity",
                            "title": "爱丽丝",
                            "aliases": ["爱丽丝"],
                            "keywords": ["爱丽丝"],
                            "priority": 10,
                            "canon_summary": "王女。",
                            "anti_ooc_guard": "珍视妹妹般的王女。",
                            "golden_window_safe": True,
                        },
                        {
                            "id": "scene:vanir_secret",
                            "kind": "scene",
                            "title": "地狱预言商人",
                            "aliases": [],
                            "keywords": ["地狱预言商人", "泥土分身", "读心术"],
                            "priority": 5,
                            "canon_summary": "靠读心术做生意的泥土分身商人。",
                            "anti_ooc_guard": "严禁复述其私下评价。",
                            "forbidden_quotes": ["消灭吾辈至少得学会爆裂魔法"],
                            "golden_window_safe": True,
                        },
                    ],
                }
                syn_fs = {"schema_version": "1.0", "count": 0, "samples": []}
                lp = os.path.join(td, "lore.json")
                fp = os.path.join(td, "fs.json")
                pathlib.Path(lp).write_text(json.dumps(syn_lore, ensure_ascii=False), encoding="utf-8")
                pathlib.Path(fp).write_text(json.dumps(syn_fs, ensure_ascii=False), encoding="utf-8")
                syn_ret = rag_retriever.MeguminRagRetriever(lore_path=lp, fewshot_path=fp)
                syn_res = syn_ret.retrieve("芸芸、点仔和爱丽丝谈起地狱预言商人的泥土分身读心术", token_budget=750)
                self.assertIn("scene:vanir_secret", {c["id"] for c in syn_res.lore_chunks})
                syn_blk = syn_res.format_context_block()
                self.assertIn("严禁", syn_blk)
                self.assertIn("消灭吾辈", syn_blk)

        with self.subTest("tight_token_budget_120_preserves_guard"):
            # Tight token_budget=120 must still fit high-risk anti-omniscient guard without being dropped by header
            res_120 = self.retriever.retrieve(
                "听说巴尼尔私下夸过爆裂魔法能消灭他？", recent_turns=[], token_budget=120
            )
            blk_120 = res_120.format_context_block()
            self.assertGreater(rag_retriever.estimate_tokens(blk_120), 0)
            self.assertLessEqual(rag_retriever.estimate_tokens(blk_120), 120)
            self.assertIn("严禁", blk_120)
            self.assertIn("消灭吾辈", blk_120)

    def test_04c_compact_fewshot_preserves_emotional_arc_first_mid_last(self):
        fs_by_id = {s["id"]: s for s in self.fs_data["samples"]}
        sample5 = fs_by_id["FS-22"]
        orig_segs = json.loads(sample5["assistant_json"])["segments"]
        self.assertEqual(len(orig_segs), 5)

        variants = rag_retriever._compact_fewshot_variants(sample5, zh_voice_mode=False)
        parsed_by_len: dict[int, list[dict]] = {}
        for v in variants:
            for obj in _extract_json_objects_from_block(v):
                segs = obj.get("segments")
                if isinstance(segs, list) and len(segs) < len(orig_segs):
                    parsed_by_len[len(segs)] = segs

        self.assertIn(3, parsed_by_len, f"Expected 3-seg compact variant, got lengths {list(parsed_by_len)}")
        self.assertEqual(
            parsed_by_len[3][-1]["zh"],
            orig_segs[-1]["zh"],
            "3-seg compact variant must preserve final arc segment (first + middle + last), not head-only truncation",
        )
        self.assertIn(2, parsed_by_len, f"Expected 2-seg compact variant, got lengths {list(parsed_by_len)}")
        self.assertEqual(
            [parsed_by_len[2][0]["zh"], parsed_by_len[2][-1]["zh"]],
            [orig_segs[0]["zh"], orig_segs[-1]["zh"]],
            "2-seg compact variant must preserve first + last segments",
        )


class TestTask2L1MemoryHardening(unittest.TestCase):
    # --- Requirement 5: L1 extract_memory_updates & detect_voice_lang_intent & SQLite dirty column ---
    def test_05a_address_name_third_person_and_last_imperative_and_length_guards(self):
        with self.subTest("address_negatives_5_cases"):
            false_addrs: list[tuple[str, list[str]]] = []
            for msg in L1_ADDRESS_NEGATIVE_CASES:
                upd = memory_store.extract_memory_updates(msg)
                addrs = [f["fact_value"] for f in upd["facts"] if f["category"] == "address_name"]
                if addrs:
                    false_addrs.append((msg, addrs))
            self.assertEqual(false_addrs, [], f"False address_name extractions: {false_addrs}")

        with self.subTest("address_last_imperative_aye"):
            upd_last = memory_store.extract_memory_updates("朋友都叫我老王，但你叫我阿夜就好")
            addrs_last = [f["fact_value"] for f in upd_last["facts"] if f["category"] == "address_name"]
            self.assertEqual(addrs_last, ["阿夜"], f"Expected last imperative '阿夜', got {addrs_last}")

    def test_05b_voice_lang_intent_negatives_and_negate_then_command(self):
        with self.subTest("voice_lang_negatives_6_cases"):
            false_langs: list[tuple[str, str | None, list[str]]] = []
            for msg in L1_VOICE_LANG_NEGATIVE_CASES:
                intent = memory_store._detect_voice_lang_intent(msg)
                upd = memory_store.extract_memory_updates(msg)
                v_facts = [f["fact_value"] for f in upd["facts"] if f["category"] == "voice_lang"]
                if intent is not None or v_facts:
                    false_langs.append((msg, intent, v_facts))
            self.assertEqual(false_langs, [], f"False voice_lang detections: {false_langs}")

        with self.subTest("voice_lang_negate_then_command_2_cases"):
            for msg, expected_lang in L1_VOICE_LANG_POSITIVE_CASES:
                intent = memory_store._detect_voice_lang_intent(msg)
                upd = memory_store.extract_memory_updates(msg)
                v_facts = [f["fact_value"] for f in upd["facts"] if f["category"] == "voice_lang"]
                self.assertEqual(intent, expected_lang, f"Expected intent {expected_lang!r} for {msg!r}, got {intent!r}")
                self.assertEqual(v_facts, [expected_lang], f"Expected fact [{expected_lang!r}] for {msg!r}, got {v_facts}")

    def test_05c_explosion_score_and_preference_idiom_hygiene(self):
        with self.subTest("explosion_score_negatives_5_cases"):
            false_scores: list[tuple[str, list[int]]] = []
            for msg in L1_EXPLOSION_SCORE_NEGATIVE_CASES:
                upd = memory_store.extract_memory_updates(msg)
                scores = [s["score"] for s in upd["explosion_scores"]]
                if scores:
                    false_scores.append((msg, scores))
            self.assertEqual(false_scores, [], f"False explosion_score extractions: {false_scores}")

        with self.subTest("explosion_score_positive_98"):
            upd_true = memory_store.extract_memory_updates("今天这发爆裂魔法我给你打98分")
            self.assertEqual([s["score"] for s in upd_true["explosion_scores"]], [98])

        with self.subTest("preference_idiom_negatives_2_cases"):
            false_prefs: list[tuple[str, list[str]]] = []
            for msg in L1_PREFERENCE_NEGATIVE_CASES:
                upd = memory_store.extract_memory_updates(msg)
                prefs = [f["fact_value"] for f in upd["facts"] if f["category"] == "preference"]
                if prefs:
                    false_prefs.append((msg, prefs))
            self.assertEqual(false_prefs, [], f"False idiom preference extractions: {false_prefs}")

    def test_05d_sqlite_non_strict_dirty_text_column_graceful_degradation(self):
        with tempfile.TemporaryDirectory() as td:
            dirty_db = os.path.join(td, "dirty_cols.sqlite3")
            with contextlib.closing(sqlite3.connect(dirty_db)) as conn:
                conn.executescript(
                    """
                    CREATE TABLE schema_meta (meta_key TEXT PRIMARY KEY, meta_value TEXT NOT NULL, updated_at REAL NOT NULL);
                    CREATE TABLE dialogue_turns (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        turn_index INTEGER NOT NULL,
                        user_text TEXT NOT NULL,
                        assistant_raw TEXT NOT NULL,
                        segments_json TEXT NOT NULL,
                        created_at REAL NOT NULL
                    );
                    CREATE TABLE user_profile_facts (
                        fact_key TEXT PRIMARY KEY,
                        category TEXT NOT NULL,
                        fact_value TEXT NOT NULL,
                        salience REAL NOT NULL DEFAULT 1.0,
                        source_turn_id INTEGER,
                        updated_at REAL NOT NULL
                    );
                    CREATE TABLE explosion_scores (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        score INTEGER NOT NULL,
                        note TEXT NOT NULL DEFAULT '',
                        source_user_text TEXT NOT NULL DEFAULT '',
                        created_at REAL NOT NULL
                    );
                    INSERT INTO dialogue_turns (turn_index, user_text, assistant_raw, segments_json, created_at)
                    VALUES ('not_an_int', 'hi', '{}', '[]', 'not_a_float');
                    INSERT INTO user_profile_facts (fact_key, category, fact_value, salience, source_turn_id, updated_at)
                    VALUES ('pref:bad', 'preference', 'x', 'bad_salience', 'bad_tid', 'bad_ts');
                    """
                )
            store = memory_store.SQLiteMemoryStore(db_path=dirty_db, max_turns=10)
            try:
                self.assertTrue(store.degraded_to_memory)
                self.assertIsNone(store._conn)
                self.assertEqual(store.get_profile_snapshot().backend, "sqlite_degraded_memory")
                store.append_turn("ok", [{"ja": "はい。", "zh": "好。", "emotion": "neutral", "lang": "ja"}])
                self.assertEqual(len(store), 1)
            finally:
                store.close()


class TestTask2ModuleCWhiteboxServerAndFrontend(unittest.TestCase):
    # --- Requirement 6A: Bilingual cleaning, mock L1 zh sync, fallback lang=="zh" ---
    def test_06a_bilingual_cleaning_punctuation_only_decor_nested_brackets_mock_and_fallback(self):
        with self.subTest("punctuation_only_spoken_rejected"):
            for bad_seg in (
                {"ja": "", "zh": "……！？", "emotion": "happy", "lang": "zh"},
                {"ja": "", "zh": "～♪", "emotion": "happy", "lang": "zh"},
                {"ja": "……！？", "zh": "有中文字幕", "emotion": "happy", "lang": "ja"},
            ):
                segs, err = llm_client.parse_and_validate_segments(
                    json.dumps({"segments": [bad_seg]}, ensure_ascii=False)
                )
                self.assertIsNone(segs, f"Punctuation-only spoken segment should be rejected: {bad_seg}")
                self.assertTrue(err)

        with self.subTest("zh_tts_decor_strips_fullwidth_tilde_and_symbols"):
            cleaned = llm_client.clean_zh_tts_text("哼哼～♫♬✦✧＼／没问题！")
            self.assertEqual(cleaned, "哼哼没问题！")

        with self.subTest("nested_brackets_strip_cleanly"):
            nested_cleaned = llm_client.strip_stage_brackets("（（叉腰）笑）吾名惠惠！")
            self.assertEqual(nested_cleaned, "吾名惠惠！")

        with self.subTest("mock_honors_l1_zh_dynamic_context"):
            sig = inspect.signature(llm_client.generate_mock_segments)
            self.assertIn("dynamic_context", sig.parameters, "generate_mock_segments missing dynamic_context parameter")
            zh_dyn = '【用户长期画像与记忆】\n- 默认语音偏好：用户偏好惠惠直接用中文语音交流（默认输出 "lang": "zh", "ja": ""）'
            mock_zh = llm_client.generate_mock_segments("今晚聊点什么", dynamic_context=zh_dyn)
            self.assertTrue(
                mock_zh and all(s["lang"] == "zh" and s["ja"] == "" for s in mock_zh),
                f"Mock did not sustain Chinese when dynamic_context prefers zh: {mock_zh}",
            )

        with self.subTest("double_failure_fallback_uses_lang_zh"):
            stub = _LoopbackOpenAIStub(lambda _i, _p: "NOT_VALID_JSON")
            try:
                with tempfile.TemporaryDirectory() as td:
                    env_file = os.path.join(td, "fb.env")
                    pathlib.Path(env_file).write_text("", encoding="utf-8")
                    cfg = llm_client.load_runtime_config(
                        environ={
                            "LLM_ENV_FILE": env_file,
                            "LLM_PROVIDER": "openai_compatible",
                            "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
                            "DEEPSEEK_API_KEY": "sk-" + "f" * 22,
                        }
                    )
                    res_fb = llm_client.StatelessLLMClient().chat("测试降级", config=cfg)
                    self.assertTrue(res_fb.fallback)
                    self.assertEqual(res_fb.segments[0]["lang"], "zh")
            finally:
                stub.close()

    # --- Requirement 6B: White-box trace, explain(), --explain CLI, default_voice_lang, last seg lang ---
    def test_06b_rag_whitebox_trace_explain_cli_and_l1_voice_lang_sync(self):
        ret = rag_retriever.MeguminRagRetriever(lore_path=LORE_PATH, fewshot_path=FEWSHOT_PATH)

        with self.subTest("rag_result_trace_and_explain"):
            res = ret.retrieve("悠悠和豆之助平时怎么相处？", recent_turns=[])
            self.assertTrue(hasattr(res, "trace"), "RagResult missing `.trace` field")
            self.assertIsInstance(res.trace, dict)
            self.assertTrue(res.trace, "RagResult.trace must be non-empty dict")

            self.assertTrue(hasattr(ret, "explain") and callable(ret.explain), "MeguminRagRetriever missing `.explain()`")
            exp = ret.explain("悠悠和豆之助平时怎么相处？", recent_turns=[])
            self.assertIsInstance(exp, dict)
            json.dumps(exp, ensure_ascii=False)  # must be JSON-serializable

        with self.subTest("rag_cli_explain_flag"):
            proc = subprocess.run(
                [sys.executable, os.path.join(STUDIO_DIR, "rag_retriever.py"), "--explain", "悠悠和豆之助平时怎么相处？"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"--explain CLI failed: {proc.stderr}")
            cli_obj = json.loads(proc.stdout)
            self.assertIsInstance(cli_obj, dict)

        with self.subTest("retrieve_default_voice_lang_sync"):
            ret_sig = inspect.signature(ret.retrieve)
            self.assertIn("default_voice_lang", ret_sig.parameters, "retrieve() missing default_voice_lang parameter")
            res_l1_zh = ret.retrieve(
                "月底钱包彻底空了，买个芒果都舍不得，惠惠平时怎么省钱啊？",
                recent_turns=[],
                default_voice_lang="zh",
            )
            self.assertIn('lang:"zh"', res_l1_zh.format_context_block())

        with self.subTest("detect_zh_voice_mode_uses_last_segment"):
            mixed_recent = [
                {
                    "user": "来一段中日混语",
                    "segments": [
                        {"ja": "我が名はめぐみん！", "zh": "吾名惠惠！", "emotion": "proud", "lang": "ja"},
                        {"ja": "", "zh": "接下来用中文继续聊吧！", "emotion": "happy", "lang": "zh"},
                    ],
                }
            ]
            self.assertTrue(
                ret._detect_zh_voice_mode("月底怎么省钱呀？", mixed_recent),
                "_detect_zh_voice_mode must check last segment segs[-1]['lang'] on mixed turns",
            )

    # --- Requirement 6C: Server /api/rag/preview, post-chat visibility, unknown POST oversized CL, /api/synth/qwen 502 redact ---
    def test_06c_server_rag_preview_post_chat_visibility_oversized_post_and_synth_502_redaction(self):
        stub = _LoopbackOpenAIStub(
            lambda _i, _p: json.dumps(
                {"segments": [{"ja": "承知しました。", "zh": "明白了。", "emotion": "happy", "lang": "ja"}]},
                ensure_ascii=False,
            )
        )
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        fake_sk = "sk-" + "q" * 22

        try:
            with tempfile.TemporaryDirectory() as td:
                env_file = os.path.join(td, "srv_hardening.env")
                pathlib.Path(env_file).write_text("", encoding="utf-8")
                db_file = os.path.join(td, "srv_hardening.sqlite3")

                env_patch = {
                    "LLM_ENV_FILE": env_file,
                    "LLM_MEMORY_BACKEND": "sqlite",
                    "LLM_MEMORY_DB_PATH": db_file,
                    "LLM_PROVIDER": "openai_compatible",
                    "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
                    "DEEPSEEK_API_KEY": fake_sk,
                    "LLM_RAG_ENABLED": "1",
                }
                with mock.patch.dict(os.environ, env_patch, clear=False):
                    srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
                    th = threading.Thread(target=srv.serve_forever, daemon=True)
                    th.start()
                    port = srv.server_address[1]
                    try:
                        with self.subTest("get_api_rag_preview_readonly"):
                            q_enc = urllib.parse.quote("悠悠和豆之助平时怎么相处？")
                            calls_before = len(stub.captured)
                            with direct.open(
                                f"http://127.0.0.1:{port}/api/rag/preview?q={q_enc}&use_session=1",
                                timeout=5,
                            ) as r_prev:
                                self.assertEqual(r_prev.status, 200)
                                prev_obj = json.loads(r_prev.read().decode("utf-8"))
                            self.assertTrue(prev_obj.get("ok"))
                            self.assertEqual(len(stub.captured), calls_before)
                            self.assertEqual(len(srv.memory_store), 0)

                        with self.subTest("post_chat_immediate_history_visibility"):
                            chat_req = urllib.request.Request(
                                f"http://127.0.0.1:{port}/api/chat",
                                data=json.dumps({"message": "你好呀"}).encode("utf-8"),
                                headers={"Content-Type": "application/json"},
                                method="POST",
                            )
                            with direct.open(chat_req, timeout=10) as r_chat:
                                self.assertEqual(r_chat.status, 200)
                            with direct.open(f"http://127.0.0.1:{port}/api/chat/history", timeout=5) as r_hist:
                                hist_obj = json.loads(r_hist.read().decode("utf-8"))
                            self.assertEqual(hist_obj["turn_count"], 1)
                            self.assertTrue(srv.wait_for_extractions(2.0))

                        with self.subTest("unknown_post_oversized_content_length_fast_404"):
                            with socket.create_connection(("127.0.0.1", port), timeout=2.0) as sock:
                                sock.settimeout(1.5)
                                sock.sendall(
                                    (
                                        f"POST /api/unknown_route_test HTTP/1.1\r\n"
                                        f"Host: 127.0.0.1:{port}\r\n"
                                        f"Content-Length: 999999999\r\n"
                                        f"Connection: close\r\n\r\n"
                                    ).encode("utf-8")
                                )
                                try:
                                    raw_resp = sock.recv(1024).decode("latin1", errors="replace")
                                except (TimeoutError, socket.timeout):
                                    raw_resp = ""
                                self.assertTrue(
                                    raw_resp,
                                    "Server hung waiting for 999MB body on unknown POST route",
                                )
                                status_code = int(raw_resp.splitlines()[0].split()[1])
                                self.assertEqual(status_code, 404)

                        with self.subTest("synth_qwen_502_redacts_secrets"):
                            with mock.patch.object(
                                server.LOCAL_OPENER,
                                "open",
                                side_effect=RuntimeError(f"boom Bearer {fake_sk}"),
                            ):
                                synth_req = urllib.request.Request(
                                    f"http://127.0.0.1:{port}/api/synth/qwen",
                                    data=json.dumps({"text": "hi", "lang": "ja"}).encode("utf-8"),
                                    headers={"Content-Type": "application/json"},
                                    method="POST",
                                )
                                try:
                                    direct.open(synth_req, timeout=5)
                                    self.fail("Expected HTTP 502 from mocked synth failure")
                                except urllib.error.HTTPError as exc:
                                    self.assertEqual(exc.code, 502)
                                    err_body = exc.read().decode("utf-8")
                                    self.assertNotIn(fake_sk, err_body)
                                    self.assertIn("[REDACTED]", err_body)
                    finally:
                        srv.shutdown()
                        srv.server_close()
                        th.join(timeout=2.0)
        finally:
            stub.close()

    # --- Requirement 6D: Frontend jsc -m mid-playback subtitle immutability & applyEmotion ordering & history auto mode ---
    def test_06d_frontend_jsc_apply_emotion_ordering_subtitle_immutability_and_history_auto(self):
        ctrl_path = str(pathlib.Path(STUDIO_DIR, "js", "dialogue-controller.js").resolve())
        mjs_code = r"""
import { DialogueController } from __CTRL_PATH__;

const failures = [];

// (a) seg 0 must resolve speech AFTER await stage.applyEmotion
{
  const streamCalls = [];
  let ctrlRef = null;
  const stage = {
    async applyEmotion() {
      ctrlRef.setVoiceLangMode('zh');
    },
  };
  const bus = {
    ensureAudioReady() { return Promise.resolve(); },
    stop() {},
    async speakStream(payload) { streamCalls.push(payload); return { aborted: false }; },
    async waitForPlaybackEnd() {},
  };
  const ctrl = new DialogueController({
    stage,
    audioBus: bus,
    subtitleFadeDelayMs: 0,
    ttsErrorHoldMs: 0,
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      async json() {
        return {
          ok: true,
          fallback: false,
          segments: [{ ja: '日本語セリフです。', zh: '中文台词。', emotion: 'proud', lang: 'ja' }],
        };
      },
    }),
  });
  ctrlRef = ctrl;
  ctrl.setVoiceLangMode('auto');
  await ctrl.sendMessage('applyEmotion-seg0-test');
  if (streamCalls.length !== 1 || streamCalls[0].lang !== 'zh' || streamCalls[0].text !== '中文台词。') {
    failures.push('FAIL_A_SEG0_APPLY_EMOTION_ORDER: ' + JSON.stringify(streamCalls));
  }
}

// (b) mid-playback setVoiceLangMode('zh') during seg 0 MUST NOT mutate active seg 0 spokenLang/showJaSubtitle,
//     MUST re-prefetch seg 1 as 'zh', and MUST re-validate seg 1 speech AFTER seg 1 applyEmotion!
{
  const subtitlesDuringSeg0 = [];
  const playedSeg1 = [];
  let ctrlRef = null;
  let seg1ApplyEmotionTriggered = false;

  const stage = {
    async applyEmotion(emo) {
      if (emo === 'happy' && !seg1ApplyEmotionTriggered) {
        seg1ApplyEmotionTriggered = true;
        ctrlRef.setVoiceLangMode('ja');
      }
    },
  };
  const bus = {
    ensureAudioReady() { return Promise.resolve(); },
    stop() {},
    async speakStream(payload) { return { aborted: false, lang: payload.lang }; },
    async waitForPlaybackEnd() {
      await Promise.resolve();
      ctrlRef.setVoiceLangMode('zh');
      subtitlesDuringSeg0.push(ctrlRef.getCurrentSubtitle());
      await Promise.resolve();
    },
    async synthesizeWav(payload, opts = {}) {
      if (opts && opts.signal && opts.signal.aborted) {
        const err = new Error('Aborted');
        err.name = 'AbortError';
        throw err;
      }
      return { audioBuffer: { duration: 0.5, tagLang: payload.lang, tagText: payload.text }, wavBlob: null };
    },
    async playDecodedBuffer(buf) {
      playedSeg1.push(buf);
      return { aborted: false };
    },
  };
  const ctrl = new DialogueController({
    stage,
    audioBus: bus,
    subtitleFadeDelayMs: 0,
    ttsErrorHoldMs: 0,
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      async json() {
        return {
          ok: true,
          fallback: false,
          segments: [
            { ja: '一段目の日本語。', zh: '第一段中文。', emotion: 'proud', lang: 'ja' },
            { ja: '二段目の日本語。', zh: '第二段中文。', emotion: 'happy', lang: 'ja' },
          ],
        };
      },
    }),
  });
  ctrlRef = ctrl;
  ctrl.setVoiceLangMode('auto');
  await ctrl.sendMessage('mid-playback-immutability-test');

  if (
    subtitlesDuringSeg0.length !== 1 ||
    subtitlesDuringSeg0[0].spokenLang !== 'ja' ||
    subtitlesDuringSeg0[0].showJaSubtitle !== true
  ) {
    failures.push('FAIL_B1_SEG0_SUBTITLE_MUTATED_MID_PLAYBACK: ' + JSON.stringify(subtitlesDuringSeg0));
  }
  if (playedSeg1.length !== 1 || playedSeg1[0].tagLang !== 'ja' || playedSeg1[0].tagText !== '二段目の日本語。') {
    failures.push('FAIL_B2_SEG1_POST_APPLY_EMOTION_REVALIDATE: ' + JSON.stringify(playedSeg1));
  }
}

if (failures.length > 0) {
  print(JSON.stringify({ ok: false, failures }));
  throw new Error(failures.join(' | '));
}
print('FRONTEND_HARDENING_JSC_OK');
""".replace("__CTRL_PATH__", json.dumps(ctrl_path))

        with self.subTest("jsc_dialogue_controller_checks"):
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
                tf.write(mjs_code)
                tf.flush()
                proc = subprocess.run([JSC_BIN, "-m", tf.name], capture_output=True, text=True, timeout=15)
            self.assertEqual(
                proc.returncode,
                0,
                f"Frontend jsc -m hardening test failed:\nstdout={proc.stdout}\nstderr={proc.stderr}",
            )
            self.assertIn("FRONTEND_HARDENING_JSC_OK", proc.stdout)

        with self.subTest("index_html_renderHydratedHistory_auto_mode"):
            html = pathlib.Path(STUDIO_DIR, "index.html").read_text(encoding="utf-8")
            m_hist = re.search(r"function\s+renderHydratedHistory\s*\([^)]*\)\s*\{([\s\S]*?)\n\}", html)
            self.assertIsNotNone(m_hist, "Missing renderHydratedHistory in index.html")
            assert m_hist is not None
            self.assertRegex(
                m_hist.group(1),
                r"voiceLangMode\s*:\s*['\"]auto['\"]|renderMode\s*:\s*['\"]auto['\"]|['\"]auto['\"]",
                "renderHydratedHistory must render historical bubbles using explicit 'auto' mode (each segment's own lang)",
            )


# ---------------------------------------------------------------------------
# Out-of-Sample (OOS) Edge Hardening Matrix (4 MAJOR + 4 MINOR)
# ---------------------------------------------------------------------------

OOS_ORPHAN_FEWSHOT_NEGATIVES: tuple[str, ...] = (
    "其实我就是一个特别普通的上班族啦",
    "今天降温多穿了一件厚外套",
    "给新Git仓库起什么名字",
    "写Python遇到内存泄漏bug",
    "公司团建去郊区露营野餐",
    "泡了杯伯爵红茶",
    "给我一点学习Rust的建议和分析",
    "不好意思拒绝朋友帮忙搬家",
    "周末整理一下衣柜",
    "明天学校放假吗",
    "傍晚去公园散步",
    "晚上去吃烤肉",
)

OOS_CANON_COMPOUND_POSITIVES: tuple[tuple[str, str], ...] = (
    ("普通人", "夜深人静的时候，我偶尔觉得自己只是个普通人，毛病太多配不上你的期待"),
    ("偷外套/运动服", "刚才是不是有人偷外套顺走了那件运动服？"),
    ("红魔学园", "惠惠以前在红魔学园读书的时候一直是第一名吗？"),
    ("怪名字/红魔名字", "如果有人笑话红魔名字听起来像怪名字，你会怎么反驳？"),
    ("爆裂宣言", "听听我刚写好的中二爆裂宣言，帮我打分看看够不够霸气！"),
    ("傍晚五点", "快到傍晚五点了，今天该去准时报时了吧？"),
)

OOS_CONTEXTUAL_HOMONYM_POSITIVES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("你家那只长翅膀的黑猫平时爱吃什么？", ("entity:chomusuke",)),
    ("你怀里抱着的小黑猫头上怎么有十字疤？", ("entity:chomusuke",)),
    ("你家里那个爱抓大鸟的小妹妹吃得饱吗？", ("entity:komekko",)),
    ("你老爹老妈在老家靠什么赚钱？", ("entity:parents",)),
    ("王都专偷贵族的银发盗贼跟你认识吗？", ("entity:chris",)),
    ("无头骑士以前来阿克塞尔闹过事吗？", ("entity:axel_city", "scene:05")),
    ("你小时候真的连水果皮和果核都吃吗？", ("scene:06", "habit:04")),
)

OOS_NON_CANON_HOMONYM_NEGATIVES: tuple[str, ...] = (
    "我家小黑今天吐毛球了",
    "我爸妈周末要来上海看我",
    "我妹妹明天考高数",
)

OOS_PRONOUN_CARRYOVER_NEGATIVES: tuple[str, ...] = (
    "我买了个那个人体工学椅",
    "它们两个接口参数不一样",
    "我女同事今天请假了，她感冒发烧没来上班",
)

OOS_L1_ADDRESS_POSITIVES: tuple[tuple[str, str], ...] = (
    ("叫我小杰", "小杰"),
    ("叫我阿夜吧", "阿夜"),
    ("称呼我为团长", "团长"),
    ("惠惠，叫我阿凯吧", "阿凯"),
    ("朋友都叫我小胖，不过叫我阿杰就好", "阿杰"),
)

OOS_L1_ADDRESS_NEGATIVES: tuple[str, ...] = (
    "今天老板叫我加班到十点",
    "你叫我干嘛？",
    "惠惠，你叫我有什么事吗？",
    "麻烦你叫我一下",
    "明早记得叫我起床",
)

OOS_L1_SCORE_NEGATIVES_EVEN_WITH_EXCITED: tuple[str, ...] = (
    "王者荣耀信誉分扣了5分",
    "打篮球拿了18分",
    "外卖给2分差评",
    "驾照被扣了6分",
)

OOS_L1_VOICE_LANG_POSITIVES: tuple[tuple[str, str], ...] = (
    ("中文聊天吧", "zh"),
    ("用普通话交流吧", "zh"),
    ("用日语聊聊吧", "ja"),
)

OOS_L1_VOICE_LANG_NEGATIVES: tuple[str, ...] = (
    "我们老师上课都是用普通话讲课的",
    "我朋友在公司平时都用中文开会",
    "她唱歌特别喜欢用日语唱",
)


class TestTask2OosEdgeHardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.retriever = rag_retriever.MeguminRagRetriever(
            lore_path=LORE_PATH,
            fewshot_path=FEWSHOT_PATH,
        )

    # --- [MAJOR-1]: Empty-lore orphan Few-Shot backdoor & bare generic keywords ---
    def test_07_major1_orphan_fewshot_backdoor_zero_fp_and_canon_compounds(self):
        with self.subTest("orphan_fewshot_and_generic_kw_12_negatives"):
            fps: list[tuple[str, list[str], list[str], int]] = []
            for q in OOS_ORPHAN_FEWSHOT_NEGATIVES:
                res = self.retriever.retrieve(q, recent_turns=[], token_budget=750)
                if (
                    res.estimated_tokens != 0
                    or res.lore_chunks
                    or res.fewshot_samples
                    or res.format_context_block() != ""
                ):
                    fps.append(
                        (
                            q,
                            [c["id"] for c in res.lore_chunks],
                            [s["id"] for s in res.fewshot_samples],
                            res.estimated_tokens,
                        )
                    )
            self.assertEqual(
                fps,
                [],
                f"[MAJOR-1] OOS empty-lore orphan Few-Shot / generic keyword FPs "
                f"({len(fps)}/{len(OOS_ORPHAN_FEWSHOT_NEGATIVES)}): {fps}",
            )

        with self.subTest("canon_compound_positives_8_terms"):
            misses: list[tuple[str, str, list[str], list[str]]] = []
            for label, q in OOS_CANON_COMPOUND_POSITIVES:
                res = self.retriever.retrieve(q, recent_turns=[], token_budget=750)
                if res.estimated_tokens <= 0 or not res.lore_chunks:
                    misses.append(
                        (
                            label,
                            q,
                            [c["id"] for c in res.lore_chunks],
                            [s["id"] for s in res.fewshot_samples],
                        )
                    )
            self.assertEqual(
                misses,
                [],
                f"[MAJOR-1] Canon compound positive misses ({len(misses)}/{len(OOS_CANON_COMPOUND_POSITIVES)}): {misses}",
            )

    # --- [MAJOR-2]: Contextualized homonyms, pure_command_short_circuit ordering, & bidirectional carryover ---
    def test_08_major2_contextualized_homonyms_command_order_and_carryover(self):
        with self.subTest("contextualized_homonym_7_positives"):
            misses: list[tuple[str, tuple[str, ...], list[str]]] = []
            for q, acceptable in OOS_CONTEXTUAL_HOMONYM_POSITIVES:
                res = self.retriever.retrieve(q, recent_turns=[], token_budget=750)
                got = [c["id"] for c in res.lore_chunks]
                if not any(aid in got for aid in acceptable):
                    misses.append((q, acceptable, got))
            self.assertEqual(
                misses,
                [],
                f"[MAJOR-2] Contextualized homonym misses ({len(misses)}/{len(OOS_CONTEXTUAL_HOMONYM_POSITIVES)}): {misses}",
            )

        with self.subTest("non_canon_homonym_3_negatives"):
            fps: list[tuple[str, list[str], int]] = []
            for q in OOS_NON_CANON_HOMONYM_NEGATIVES:
                res = self.retriever.retrieve(q, recent_turns=[], token_budget=750)
                if res.estimated_tokens != 0 or res.format_context_block() != "":
                    fps.append((q, [c["id"] for c in res.lore_chunks], res.estimated_tokens))
            self.assertEqual(
                fps,
                [],
                f"[MAJOR-2] Non-canon homonym FPs ({len(fps)}/{len(OOS_NON_CANON_HOMONYM_NEGATIVES)}): {fps}",
            )

        with self.subTest("pure_command_short_circuit_ordering_wolbach_and_cooldown"):
            wolbach_prev = [
                {
                    "user": "跟我讲讲沃尔巴克当年教你的往事",
                    "segments": [
                        {
                            "ja": "ウォルバクは私に爆裂魔法を教えてくれた恩師です。",
                            "zh": "沃尔巴克是教我爆裂魔法的恩师。",
                            "emotion": "neutral",
                            "lang": "ja",
                        }
                    ],
                }
            ]
            res_w = self.retriever.retrieve("用中文讲讲她后来的事吧", recent_turns=wolbach_prev, token_budget=750)
            blk_w = res_w.format_context_block()
            self.assertGreater(res_w.estimated_tokens, 0, f"Wolbach zh followup wrongly short-circuited: {res_w.trace}")
            self.assertIn("entity:wolbach", {c["id"] for c in res_w.lore_chunks})
            self.assertIn("严禁", blk_w)
            self.assertIn("消灭吾辈", blk_w)
            self.assertTrue(res_w.trace.get("zh_voice_mode"), f"Expected zh_voice_mode=True: {res_w.trace}")

            excited_prev = [
                {
                    "user": "来一发爆裂魔法",
                    "segments": [
                        {
                            "ja": "エクスプロージョン！",
                            "zh": "Explosion！",
                            "emotion": "excited",
                            "lang": "ja",
                        }
                    ],
                }
            ]
            res_c = self.retriever.retrieve("用中文再来一发吧！", recent_turns=excited_prev, token_budget=750)
            blk_c = res_c.format_context_block()
            self.assertTrue(res_c.cooldown_active)
            self.assertGreater(res_c.estimated_tokens, 0, f"Cooldown zh burst wrongly short-circuited: {res_c.trace}")
            self.assertIn("红眼冷却", blk_c)

        with self.subTest("pronoun_carryover_3_negatives"):
            prev_wolbach = [
                {
                    "user": "跟我讲讲沃芭克",
                    "segments": [
                        {"ja": "ウォルバクは恩師です。", "zh": "沃芭克是恩师。", "emotion": "neutral", "lang": "ja"}
                    ],
                }
            ]
            fps: list[tuple[str, list[str], int]] = []
            for q in OOS_PRONOUN_CARRYOVER_NEGATIVES:
                res = self.retriever.retrieve(q, recent_turns=prev_wolbach, token_budget=750)
                if res.estimated_tokens != 0 or res.format_context_block() != "":
                    fps.append((q, [c["id"] for c in res.lore_chunks], res.estimated_tokens))
            self.assertEqual(
                fps,
                [],
                f"[MAJOR-2] Pronoun carryover negative FPs ({len(fps)}/{len(OOS_PRONOUN_CARRYOVER_NEGATIVES)}): {fps}",
            )

        with self.subTest("pronoun_carryover_3_positives"):
            # (a) Wiz + Vanir cross-turn co-reference -> recall BOTH entity:vanir AND entity:wiz
            prev_wiz = [
                {
                    "user": "魔道具店老板娘维兹最近生意怎么样？",
                    "segments": [
                        {"ja": "ウィズのお店はいつも賑やかですよ。", "zh": "维兹的店里总是很热闹哦。", "emotion": "happy", "lang": "ja"}
                    ],
                }
            ]
            res_vw = self.retriever.retrieve("巴尼尔平时是不是老在店里骂她？", recent_turns=prev_wiz, token_budget=750)
            got_vw = {c["id"] for c in res_vw.lore_chunks}
            self.assertIn("entity:vanir", got_vw, f"Expected entity:vanir in {got_vw}")
            self.assertIn("entity:wiz", got_vw, f"Expected carried entity:wiz alongside entity:vanir, got {got_vw}")

            # (b) Second-person plural "你们" after Yunyun / Kazuma turn
            prev_yunyun = [
                {
                    "user": "芸芸今天又来找你决斗了吗？",
                    "segments": [
                        {"ja": "ゆんゆんはまた勝負を挑んできました。", "zh": "芸芸又来挑战了。", "emotion": "proud", "lang": "ja"}
                    ],
                }
            ]
            res_yy = self.retriever.retrieve("那后来你们和好了吗？", recent_turns=prev_yunyun, token_budget=750)
            self.assertIn(
                "entity:yunyun",
                {c["id"] for c in res_yy.lore_chunks},
                f"Expected '你们' to carry entity:yunyun, got {[c['id'] for c in res_yy.lore_chunks]}",
            )

            # (c) Narrative continuation "接着再多讲一点当时的细节吧！" after Wolbach turn
            prev_wb = [
                {
                    "user": "跟我讲讲沃尔巴克当年救你的事",
                    "segments": [
                        {"ja": "ウォルバクは私に爆裂魔法を見せてくれました。", "zh": "沃尔巴克给我展示了爆裂魔法。", "emotion": "neutral", "lang": "ja"}
                    ],
                }
            ]
            res_cont = self.retriever.retrieve("接着再多讲一点当时的细节吧！", recent_turns=prev_wb, token_budget=750)
            self.assertIn(
                "entity:wolbach",
                {c["id"] for c in res_cont.lore_chunks},
                f"Expected narrative continuation to carry entity:wolbach, got {[c['id'] for c in res_cont.lore_chunks]}",
            )

    # --- [MAJOR-3]: L1 extract_memory_updates & detect_voice_lang_intent ---
    def test_09_major3_l1_extraction_address_score_and_voice_lang(self):
        with self.subTest("address_5_positives"):
            misses: list[tuple[str, str, list[str]]] = []
            for msg, expected in OOS_L1_ADDRESS_POSITIVES:
                upd = memory_store.extract_memory_updates(msg)
                got = [f["fact_value"] for f in upd["facts"] if f["category"] == "address_name"]
                if got != [expected]:
                    misses.append((msg, expected, got))
            self.assertEqual(misses, [], f"[MAJOR-3] Address positive misses ({len(misses)}/5): {misses}")

        with self.subTest("address_5_negatives"):
            fps: list[tuple[str, list[str]]] = []
            for msg in OOS_L1_ADDRESS_NEGATIVES:
                upd = memory_store.extract_memory_updates(msg)
                got = [f["fact_value"] for f in upd["facts"] if f["category"] == "address_name"]
                if got:
                    fps.append((msg, got))
            self.assertEqual(fps, [], f"[MAJOR-3] Address negative FPs ({len(fps)}/5): {fps}")

        prev_excited = [{"ja": "エクスプロージョン！", "zh": "Explosion！", "emotion": "excited", "lang": "ja"}]
        with self.subTest("explosion_score_3_positives"):
            u1 = memory_store.extract_memory_updates("刚才那发给95分")
            self.assertEqual([s["score"] for s in u1["explosion_scores"]], [95], f"Missed 95: {u1}")
            u2 = memory_store.extract_memory_updates("98分！太帅了！", prev_segments=prev_excited)
            self.assertEqual([s["score"] for s in u2["explosion_scores"]], [98], f"Missed 98 with prev_excited: {u2}")
            u3 = memory_store.extract_memory_updates("120分！满分！", prev_segments=prev_excited)
            self.assertEqual([s["score"] for s in u3["explosion_scores"]], [120], f"Missed 120 with prev_excited: {u3}")

        with self.subTest("explosion_score_4_negatives_even_with_prev_excited"):
            fps: list[tuple[str, list[int]]] = []
            for msg in OOS_L1_SCORE_NEGATIVES_EVEN_WITH_EXCITED:
                upd = memory_store.extract_memory_updates(msg, prev_segments=prev_excited)
                got = [s["score"] for s in upd["explosion_scores"]]
                if got:
                    fps.append((msg, got))
            self.assertEqual(fps, [], f"[MAJOR-3] Score negative FPs with prev_excited ({len(fps)}/4): {fps}")

        with self.subTest("voice_lang_3_positives"):
            misses: list[tuple[str, str, str | None, list[str]]] = []
            for msg, expected in OOS_L1_VOICE_LANG_POSITIVES:
                intent = memory_store.detect_voice_lang_intent(msg)
                upd = memory_store.extract_memory_updates(msg)
                v_facts = [f["fact_value"] for f in upd["facts"] if f["category"] == "voice_lang"]
                if intent != expected or v_facts != [expected]:
                    misses.append((msg, expected, intent, v_facts))
            self.assertEqual(misses, [], f"[MAJOR-3] Voice lang positive misses ({len(misses)}/3): {misses}")

        with self.subTest("voice_lang_3_negatives"):
            fps: list[tuple[str, str | None, list[str]]] = []
            for msg in OOS_L1_VOICE_LANG_NEGATIVES:
                intent = memory_store.detect_voice_lang_intent(msg)
                upd = memory_store.extract_memory_updates(msg)
                v_facts = [f["fact_value"] for f in upd["facts"] if f["category"] == "voice_lang"]
                if intent is not None or v_facts:
                    fps.append((msg, intent, v_facts))
            self.assertEqual(fps, [], f"[MAJOR-3] Voice lang negative FPs ({len(fps)}/3): {fps}")

    # --- [MAJOR-4]: URL-encoded secret redaction, query redaction, _KV_RE excluding &, & /api/rag/preview 400 ---
    def test_10_major4_url_encoded_redaction_query_redaction_and_preview_400(self):
        key_name = "DEEPSEEK" + "_API_KEY"
        dyn_sk = "sk-" + "z" * 24
        dyn_kv = "kval_" + "9" * 16
        dyn_bearer = "btok_" + "7" * 16

        with self.subTest("kv_redaction_preserves_query_ampersand"):
            out = llm_client.redact_secrets(f"{key_name}={dyn_kv}&use_session=0")
            self.assertNotIn(dyn_kv, out)
            self.assertIn("[REDACTED]", out)
            self.assertIn("&use_session=0", out)

        with self.subTest("retriever_explain_and_cli_redact_query"):
            secret_query = f"检查 {dyn_sk} 以及 {key_name}={dyn_kv}"
            exp = self.retriever.explain(secret_query, recent_turns=[])
            self.assertNotIn(dyn_sk, exp["query"])
            self.assertNotIn(dyn_kv, exp["query"])
            self.assertIn("[REDACTED]", exp["query"])

            proc = subprocess.run(
                [sys.executable, os.path.join(STUDIO_DIR, "rag_retriever.py"), "--explain", secret_query],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"--explain CLI failed: {proc.stderr}")
            self.assertNotIn(dyn_sk, proc.stdout)
            self.assertNotIn(dyn_kv, proc.stdout)
            self.assertIn("[REDACTED]", proc.stdout)

        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with tempfile.TemporaryDirectory() as td:
            env_file = os.path.join(td, "m4.env")
            pathlib.Path(env_file).write_text("", encoding="utf-8")
            db_file = os.path.join(td, "m4.sqlite3")
            env_patch = {
                "LLM_ENV_FILE": env_file,
                "LLM_MEMORY_BACKEND": "sqlite",
                "LLM_MEMORY_DB_PATH": db_file,
                "LLM_PROVIDER": "mock",
                "LLM_RAG_ENABLED": "1",
            }
            with mock.patch.dict(os.environ, env_patch, clear=False):
                srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                port = srv.server_address[1]
                try:
                    with self.subTest("preview_url_encoded_log_and_query_redaction"):
                        log_buf = io.StringIO()
                        raw_q = f"probe%20%A5%20Bearer%20{dyn_bearer}%20{dyn_sk}%20{key_name}%3D{dyn_kv}"
                        url = f"http://127.0.0.1:{port}/api/rag/preview?q={raw_q}&use_session=0"
                        with contextlib.redirect_stdout(log_buf), contextlib.redirect_stderr(log_buf):
                            with direct.open(url, timeout=5) as resp:
                                self.assertEqual(resp.status, 200)
                                payload = json.loads(resp.read().decode("utf-8"))
                        logs = log_buf.getvalue()
                        for raw_secret in (dyn_sk, dyn_kv, dyn_bearer):
                            self.assertNotIn(raw_secret, logs, f"Secret leaked in server log: {logs}")
                            self.assertNotIn(raw_secret, payload.get("query", ""), f"Secret leaked in payload['query']: {payload.get('query')}")
                        self.assertIn("[REDACTED]", logs, f"Expected [REDACTED] in server log: {logs}")
                        self.assertIn("[REDACTED]", payload.get("query", ""), f"Expected [REDACTED] in payload['query']: {payload.get('query')}")
                        self.assertIn("&use_session=0", logs, f"Expected &use_session=0 preserved in server log: {logs}")

                    with self.subTest("preview_invalid_use_session_and_lang_return_400"):
                        for bad_url in (
                            f"http://127.0.0.1:{port}/api/rag/preview?q=test&use_session=invalid",
                            f"http://127.0.0.1:{port}/api/rag/preview?q=test&lang=fr",
                        ):
                            try:
                                with direct.open(bad_url, timeout=5) as r_bad:
                                    self.fail(f"Expected HTTP 400 for {bad_url}, got {r_bad.status}")
                            except urllib.error.HTTPError as exc:
                                self.assertEqual(exc.code, 400, f"Expected HTTP 400 for {bad_url}, got {exc.code}")
                                exc.read()
                finally:
                    srv.shutdown()
                    srv.server_close()
                    th.join(timeout=2.0)

    # --- [MINOR-1]: [Studio][RAG] single-line log prints lang=zh on exact switch turn ---
    def test_11_minor1_rag_log_prints_lang_zh_on_exact_switch_turn(self):
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with tempfile.TemporaryDirectory() as td:
            env_file = os.path.join(td, "m1.env")
            pathlib.Path(env_file).write_text("", encoding="utf-8")
            db_file = os.path.join(td, "m1.sqlite3")
            env_patch = {
                "LLM_ENV_FILE": env_file,
                "LLM_MEMORY_BACKEND": "sqlite",
                "LLM_MEMORY_DB_PATH": db_file,
                "LLM_PROVIDER": "mock",
                "LLM_RAG_ENABLED": "1",
            }
            with mock.patch.dict(os.environ, env_patch, clear=False):
                srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                port = srv.server_address[1]
                try:
                    log_buf = io.StringIO()
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/chat",
                        data=json.dumps({"message": "从现在起用中文和我聊天吧"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with contextlib.redirect_stdout(log_buf), contextlib.redirect_stderr(log_buf):
                        with direct.open(req, timeout=10) as resp:
                            self.assertEqual(resp.status, 200)
                            resp.read()
                    rag_lines = [ln for ln in log_buf.getvalue().splitlines() if "[Studio][RAG]" in ln]
                    self.assertTrue(rag_lines, f"Missing [Studio][RAG] line in logs: {log_buf.getvalue()}")
                    self.assertIn("lang=zh", rag_lines[-1], f"Expected lang=zh on switch turn, got: {rag_lines[-1]}")
                    self.assertTrue(srv.wait_for_extractions(2.0))
                finally:
                    srv.shutdown()
                    srv.server_close()
                    th.join(timeout=2.0)

    # --- [MINOR-2]: llm_client deduplicates mock lang switch & dual import order ---
    def test_12_minor2_llm_client_mock_delegates_voice_intent_and_dual_import_order(self):
        with self.subTest("no_duplicate_mock_lang_switch_helpers"):
            self.assertFalse(
                hasattr(llm_client, "_detect_mock_lang_switch"),
                "llm_client must not retain duplicate _detect_mock_lang_switch helper",
            )
            self.assertFalse(
                hasattr(llm_client, "_MOCK_FORCE_ZH_RE"),
                "llm_client must not define _MOCK_FORCE_ZH_RE",
            )

        with self.subTest("mock_voice_intent_precision"):
            segs_nar = llm_client.generate_mock_segments("我们老师上课都是用普通话讲课的")
            self.assertTrue(
                segs_nar and all(s["lang"] == "ja" for s in segs_nar),
                f"3rd-person narration wrongly switched mock to zh: {segs_nar}",
            )
            segs_cmd = llm_client.generate_mock_segments("中文聊天吧")
            self.assertTrue(
                segs_cmd and all(s["lang"] == "zh" and s["ja"] == "" for s in segs_cmd),
                f"Direct imperative '中文聊天吧' failed to switch mock to zh: {segs_cmd}",
            )

        with self.subTest("dual_import_orders_zero_circular_error"):
            for order in ("import llm_client, memory_store", "import memory_store, llm_client"):
                code = (
                    f"import sys; sys.path.insert(0, {STUDIO_DIR!r}); "
                    f"{order}; "
                    f"s = llm_client.generate_mock_segments('中文聊天吧'); "
                    f"assert s and all(x['lang']=='zh' for x in s); "
                    f"assert memory_store.detect_voice_lang_intent('中文聊天吧') == 'zh'; "
                    f"print('IMPORT_ORDER_OK')"
                )
                proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=15)
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"Import order {order!r} failed:\nstdout={proc.stdout}\nstderr={proc.stderr}",
                )
                self.assertIn("IMPORT_ORDER_OK", proc.stdout)

    # --- [MINOR-3]: Frontend jsc -m subtitle immutability, punctuation-only zh fallback, abort dedup, finally idle ---
    def test_13_minor3_frontend_jsc_subtitle_persist_punct_fallback_abort_and_finally_idle(self):
        ctrl_path = str(pathlib.Path(STUDIO_DIR, "js", "dialogue-controller.js").resolve())
        mjs_code = r"""
import { DialogueController, resolveSegmentSpeech } from __CTRL_PATH__;

const failures = [];

// (a) setVoiceLangMode('zh') MUST NOT overwrite an already-displayed Japanese subtitle's spokenLang/showJaSubtitle
//     even after playback completes while the subtitle remains visible during fade delay
{
  const stage = { async applyEmotion() {} };
  const bus = {
    ensureAudioReady() { return Promise.resolve(); },
    stop() {},
    async speakStream() { return { aborted: false }; },
    async waitForPlaybackEnd() {},
  };
  const ctrl = new DialogueController({
    stage,
    audioBus: bus,
    subtitleFadeDelayMs: 5000,
    ttsErrorHoldMs: 0,
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      async json() {
        return {
          ok: true,
          fallback: false,
          segments: [{ ja: '日本語セリフです。', zh: '中文台词。', emotion: 'proud', lang: 'ja' }],
        };
      },
    }),
  });
  ctrl.setVoiceLangMode('auto');
  await ctrl.sendMessage('post-playback-subtitle-persist-test');
  const beforeSwitch = ctrl.getCurrentSubtitle();
  ctrl.setVoiceLangMode('zh');
  const afterSwitch = ctrl.getCurrentSubtitle();
  if (
    !beforeSwitch.visible ||
    afterSwitch.spokenLang !== 'ja' ||
    afterSwitch.showJaSubtitle !== true
  ) {
    failures.push('FAIL_M3A_DISPLAYED_SUBTITLE_OVERWRITTEN: ' + JSON.stringify({ beforeSwitch, afterSwitch }));
  }
}

// (b) resolveSegmentSpeech with punctuation-only zh in 'zh' mode MUST safely fall back to 'ja'
{
  const speech = resolveSegmentSpeech(
    { ja: 'エクスプロージョン！', zh: '……', lang: 'ja', emotion: 'excited' },
    'zh',
  );
  if (speech.lang !== 'ja' || speech.spokenLang !== 'ja' || speech.text !== 'エクスプロージョン！') {
    failures.push('FAIL_M3B_PUNCT_ONLY_ZH_FALLBACK: ' + JSON.stringify(speech));
  }
}

// (d) if sendMessage throws unexpectedly mid-flight, this.state MUST be reset to 'idle' in finally
{
  const ctrl = new DialogueController({
    stage: { async applyEmotion() {} },
    audioBus: {
      ensureAudioReady() { return Promise.resolve(); },
      stop() {},
      async speakStream() { return { aborted: false }; },
      async waitForPlaybackEnd() {},
    },
    onTurnReply() {
      throw new Error('simulated_mid_flight_boom');
    },
    subtitleFadeDelayMs: 0,
    ttsErrorHoldMs: 0,
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      async json() {
        return {
          ok: true,
          fallback: false,
          segments: [{ ja: 'テスト。', zh: '测试。', emotion: 'neutral', lang: 'ja' }],
        };
      },
    }),
  });
  let threw = false;
  try {
    await ctrl.sendMessage('mid-flight-throw-test');
  } catch (err) {
    threw = true;
  }
  const st = ctrl.getState();
  if (!threw || st.state !== 'idle') {
    failures.push('FAIL_M3D_FINALLY_STATE_NOT_IDLE: ' + JSON.stringify({ threw, state: st.state }));
  }
}

if (failures.length > 0) {
  print(JSON.stringify({ ok: false, failures }));
  throw new Error(failures.join(' | '));
}
print('FRONTEND_OOS_MINOR3_JSC_OK');
""".replace("__CTRL_PATH__", json.dumps(ctrl_path))

        with self.subTest("jsc_oos_runtime_checks"):
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
                tf.write(mjs_code)
                tf.flush()
                proc = subprocess.run([JSC_BIN, "-m", tf.name], capture_output=True, text=True, timeout=15)
            self.assertEqual(
                proc.returncode,
                0,
                f"[MINOR-3] Frontend jsc -m OOS checks failed:\nstdout={proc.stdout}\nstderr={proc.stderr}",
            )
            self.assertIn("FRONTEND_OOS_MINOR3_JSC_OK", proc.stdout)

        with self.subTest("dialogue_controller_abort_active_prefetch_dedup"):
            js_src = pathlib.Path(STUDIO_DIR, "js", "dialogue-controller.js").read_text(encoding="utf-8")
            self.assertIn("_abortActivePrefetch()", js_src)
            self.assertGreaterEqual(
                js_src.count("this._abortActivePrefetch()"),
                5,
                "Expected abort paths to delegate to this._abortActivePrefetch()",
            )
            # No duplicated inline abort of this._activePrefetch outside _abortActivePrefetch()
            body_without_helper = re.sub(
                r"_abortActivePrefetch\s*\(\)\s*\{[\s\S]*?\n  \}",
                "",
                js_src,
                count=1,
            )
            self.assertNotRegex(
                body_without_helper,
                r"_activePrefetch\??\.abortCtrl\??\.abort\s*\(",
                "Found duplicated inline _activePrefetch.abortCtrl.abort() outside _abortActivePrefetch()",
            )
            # Also check no bare `else { this._activePrefetch = null; }` skipping _abortActivePrefetch()
            self.assertNotRegex(
                body_without_helper,
                r"if\s*\(\s*i\s*\+\s*1\s*<\s*K\s*\)\s*\{\s*startPrefetch\(i\s*\+\s*1\);\s*\}\s*else\s*\{\s*this\._activePrefetch\s*=\s*null;\s*\}",
                "Last-segment else branch should call this._abortActivePrefetch() instead of bare this._activePrefetch = null",
            )

    # --- Audio-motion & lip-sync hardware latency synchronization + Safari WAV fallback ---
    def test_14_audio_motion_lipsync_sync_and_safari_resilience(self):
        ctrl_path = str(pathlib.Path(STUDIO_DIR, "js", "dialogue-controller.js").resolve())
        lip_path = str(pathlib.Path(STUDIO_DIR, "js", "lipsync-engine.js").resolve())
        bus_path = str(pathlib.Path(STUDIO_DIR, "js", "tts-audio-bus.js").resolve())
        mjs_code = r"""
import { DialogueController } from __CTRL_PATH__;
import { MeguminLipSyncEngine } from __LIP_PATH__;
import { resampleFloat32, encodeWavFromInt16, decodePcmWavFallback } from __BUS_PATH__;

const failures = [];

// (1) supportsAudioStartSync=true MUST defer applyEmotion & subtitle until onAudioStart fires (seg 0 & seg 1)
{
  const timeline = [];
  const stage = {
    async preloadEmotion(emo) { timeline.push('preload:' + emo); return true; },
    async applyEmotion(emo) { timeline.push('apply:' + emo); return { emotion: emo }; },
  };
  const bus = {
    supportsAudioStartSync: true,
    unlockAudio() { timeline.push('unlock'); },
    ensureAudioReady() { return Promise.resolve(); },
    stop() {},
    async speakStream(payload, opts = {}) {
      timeline.push('stream_fetch_start');
      if (timeline.includes('apply:proud')) {
        failures.push('FAIL_SEG0_MOTION_BEFORE_VOICE: ' + JSON.stringify(timeline));
      }
      if (typeof opts.onAudioStart === 'function') {
        timeline.push('stream_audible');
        opts.onAudioStart({ audibleDelayMs: 220 });
      }
      return { aborted: false, chunks: 2 };
    },
    async waitForPlaybackEnd() { timeline.push('seg0_audible_end'); },
    async synthesizeWav(payload) {
      return { audioBuffer: { duration: 0.4, tag: payload.text }, wavBlob: null };
    },
    async playDecodedBuffer(buf, opts = {}) {
      timeline.push('seg1_play_start');
      if (timeline.includes('apply:excited')) {
        failures.push('FAIL_SEG1_MOTION_BEFORE_VOICE: ' + JSON.stringify(timeline));
      }
      if (typeof opts.onAudioStart === 'function') {
        timeline.push('seg1_audible');
        opts.onAudioStart({ audibleDelayMs: 220 });
      }
      timeline.push('seg1_audible_end');
      return { aborted: false };
    },
  };
  const ctrl = new DialogueController({
    stage,
    audioBus: bus,
    subtitleFadeDelayMs: 0,
    ttsErrorHoldMs: 0,
    onSubtitleChange(sub) {
      if (sub && sub.visible) timeline.push('sub:' + sub.emotion);
    },
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      async json() {
        return {
          ok: true,
          fallback: false,
          segments: [
            { ja: '一段目です。', zh: '第一段。', emotion: 'proud', lang: 'ja' },
            { ja: '二段目です！', zh: '第二段！', emotion: 'excited', lang: 'ja' },
          ],
        };
      },
    }),
  });
  await ctrl.sendMessage('sync-order-test');

  const idxPreload0 = timeline.indexOf('preload:proud');
  const idxStreamAud = timeline.indexOf('stream_audible');
  const idxApply0 = timeline.indexOf('apply:proud');
  const idxSub0 = timeline.indexOf('sub:proud');
  const idxSeg0End = timeline.indexOf('seg0_audible_end');
  const idxSeg1Aud = timeline.indexOf('seg1_audible');
  const idxApply1 = timeline.indexOf('apply:excited');
  const idxSub1 = timeline.indexOf('sub:excited');
  const idxSeg1End = timeline.indexOf('seg1_audible_end');
  const idxNeutral = timeline.lastIndexOf('apply:neutral');

  if (!(idxPreload0 >= 0 && idxPreload0 < idxStreamAud && idxStreamAud < idxApply0 && idxStreamAud < idxSub0)) {
    failures.push('FAIL_SEG0_SYNC_ORDER: ' + JSON.stringify(timeline));
  }
  if (!(idxSeg0End < idxSeg1Aud && idxSeg1Aud < idxApply1 && idxSeg1Aud < idxSub1 && idxSeg1End < idxNeutral)) {
    failures.push('FAIL_SEG1_SYNC_ORDER: ' + JSON.stringify(timeline));
  }
}

// (2) speakStream failure before onAudioStart MUST still show subtitle and emit onWarning
{
  const warnings = [];
  const subs = [];
  const ctrl = new DialogueController({
    stage: { async preloadEmotion() {}, async applyEmotion() {} },
    audioBus: {
      supportsAudioStartSync: true,
      unlockAudio() {},
      ensureAudioReady() { return Promise.resolve(); },
      stop() {},
      async speakStream() { throw new Error('simulated_audio_err'); },
    },
    onSubtitleChange(sub) { if (sub && sub.visible) subs.push(sub.zh); },
    onWarning(msg) { warnings.push(msg); },
    subtitleFadeDelayMs: 0,
    ttsErrorHoldMs: 0,
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      async json() {
        return {
          ok: true,
          fallback: false,
          segments: [{ ja: 'テスト。', zh: '降级显示字幕', emotion: 'happy', lang: 'ja' }],
        };
      },
    }),
  });
  await ctrl.sendMessage('audio-error-warning-test');
  if (!subs.includes('降级显示字幕') || warnings.length === 0 || !warnings[0].includes('simulated_audio_err')) {
    failures.push('FAIL_AUDIO_ERR_FALLBACK: ' + JSON.stringify({ subs, warnings }));
  }
}

// (3) MeguminLipSyncEngine routes playback directly (0 delay) and analysis through DelayNode(base+output+offset)
{
  const connections = [];
  const delayParams = [];
  const mkNode = (name) => ({
    name,
    gain: { value: 1, setTargetAtTime(v) { this.value = v; } },
    delayTime: { value: 0, setTargetAtTime(v) { this.value = v; delayParams.push(v); } },
    fftSize: 1024,
    frequencyBinCount: 512,
    connect(target) { connections.push(name + '->' + target.name); },
    getFloatTimeDomainData() {},
    getFloatFrequencyData() {},
  });
  const fakeCtx = {
    sampleRate: 48000,
    baseLatency: 0.01,
    outputLatency: 0.21,
    currentTime: 1.0,
    destination: { name: 'destination' },
    createGain() { return mkNode('gain'); },
    createDelay() { return mkNode('delay'); },
    createAnalyser() { return mkNode('analyser'); },
  };
  const eng = new MeguminLipSyncEngine();
  await eng.init(fakeCtx);
  const info0 = eng.getLatencyInfo();
  if (
    !connections.includes('gain->destination') ||
    !connections.includes('gain->delay') ||
    !connections.includes('delay->analyser') ||
    connections.includes('gain->analyser') ||
    info0.hardwareMs !== 220 ||
    info0.pipelineGroupDelayMs !== 12 ||
    info0.totalMs !== 208
  ) {
    failures.push('FAIL_LIPSYNC_DELAY_GRAPH: ' + JSON.stringify({ connections, info0 }));
  }
  eng.setSyncOffsetMs(60);
  const info1 = eng.getLatencyInfo();
  if (info1.totalMs !== 268 || !delayParams.some((v) => Math.abs(v - 0.268) < 1e-4)) {
    failures.push('FAIL_LIPSYNC_SYNC_OFFSET: ' + JSON.stringify({ info1, delayParams }));
  }
}

// (4) resampleFloat32 (24k -> 48k) & decodePcmWavFallback pure-JS WAV decode
{
  const src = new Float32Array([0.0, 0.5, 1.0, 0.0]);
  const up = resampleFloat32(src, 24000, 48000);
  if (up.length !== 8 || Math.abs(up[0] - 0.0) > 1e-5 || Math.abs(up[1] - 0.25) > 1e-5 || Math.abs(up[2] - 0.5) > 1e-5) {
    failures.push('FAIL_RESAMPLE_24K_48K: ' + JSON.stringify(Array.from(up)));
  }

  // Build valid 24kHz PCM16 WAV header + 4 samples directly in ArrayBuffer
  const nSamp = 4;
  const ab = new ArrayBuffer(44 + nSamp * 2);
  const v = new DataView(ab);
  const ws = (off, s) => { for (let i = 0; i < s.length; i++) v.setUint8(off + i, s.charCodeAt(i)); };
  ws(0, 'RIFF'); v.setUint32(4, 36 + nSamp * 2, true); ws(8, 'WAVE');
  ws(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, 24000, true); v.setUint32(28, 48000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  ws(36, 'data'); v.setUint32(40, nSamp * 2, true);
  v.setInt16(44, 0, true); v.setInt16(46, 16384, true); v.setInt16(48, -16384, true); v.setInt16(50, 0, true);

  const mockCtx = {
    sampleRate: 48000,
    createBuffer(ch, len, sr) {
      let stored = null;
      return {
        numberOfChannels: ch,
        length: len,
        sampleRate: sr,
        copyToChannel(arr) { stored = new Float32Array(arr); },
        getChannelData() { return stored; },
      };
    },
  };
  const decoded = decodePcmWavFallback(ab, mockCtx);
  const ch0 = decoded.getChannelData(0);
  if (decoded.sampleRate !== 48000 || decoded.length !== 8 || Math.abs(ch0[2] - 0.5) > 1e-3 || Math.abs(ch0[4] + 0.5) > 1e-3) {
    failures.push('FAIL_WAV_FALLBACK_DECODE: ' + JSON.stringify({ sr: decoded.sampleRate, len: decoded.length, ch0: Array.from(ch0) }));
  }
}

if (failures.length > 0) {
  print(JSON.stringify({ ok: false, failures }));
  throw new Error(failures.join(' | '));
}
print('AUDIO_MOTION_LIPSYNC_SYNC_JSC_OK');
""".replace("__CTRL_PATH__", json.dumps(ctrl_path)).replace("__LIP_PATH__", json.dumps(lip_path)).replace("__BUS_PATH__", json.dumps(bus_path))

        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".mjs", delete=True) as tf:
            tf.write(mjs_code)
            tf.flush()
            proc = subprocess.run([JSC_BIN, "-m", tf.name], capture_output=True, text=True, timeout=15)
        self.assertEqual(
            proc.returncode,
            0,
            f"Audio/motion/lip-sync jsc -m test failed:\nstdout={proc.stdout}\nstderr={proc.stderr}",
        )
        self.assertIn("AUDIO_MOTION_LIPSYNC_SYNC_JSC_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
