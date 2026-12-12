"""Pure-stdlib unit & integration tests for Task 3 backend/config rework and low-latency stream proxy.

100% Python standard library (compatible with Python 3.12 and 3.14).
All temporary files/SQLite databases live strictly under TemporaryDirectory (/tmp)
and NEVER touch workspace `.env` or `Megumin_Live2D_Studio/data/memory.sqlite3`.
"""

from __future__ import annotations

import io
import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import llm_client
import rag_retriever
import server

JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
EXPECTED_8_EMOTIONS = frozenset(
    {"neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"}
)
EXPECTED_NON_ANGRY_7 = EXPECTED_8_EMOTIONS - {"angry"}


class TestRagRetrieverRework(unittest.TestCase):
    """Task A #4 (i)-(iv): monotonic dual-guard budget, triggers, all-flavor cooldown, has_red_eye, CLI."""

    def setUp(self) -> None:
        self.retriever = rag_retriever.MeguminRagRetriever()
        self.fierce_turn = {
            "user": "触碰底线",
            "segments": [
                {
                    "ja": "そこまでにしなさい！",
                    "zh": "适可而止吧！",
                    "emotion": "angry",
                    "lang": "ja",
                    "intensity": "high",
                    "flavor": "fierce",
                }
            ],
        }
        self.excited_turn = {
            "user": "来一发爆裂魔法",
            "segments": [
                {
                    "ja": "エクスプロージョン！",
                    "zh": "Explosion！",
                    "emotion": "excited",
                    "lang": "ja",
                    "intensity": "high",
                    "flavor": "chant",
                }
            ],
        }

    def test_01_monotonic_dual_guard_retention_across_140_to_154_and_wide_range(self):
        """_use_header must return False when l_lines and f_lines are empty so 140..154 never drops COOLDOWN_GUARD."""
        dual_query = "听说巴尼尔私下夸过爆裂魔法能消灭他？"
        min_dual_budget = rag_retriever.estimate_tokens(
            "【核心守卫】\n- "
            + rag_retriever.ANTI_OMNISCIENT_GUARD_TEXT
            + "\n- "
            + rag_retriever.COOLDOWN_GUARD_TEXT
        )
        self.assertLessEqual(min_dual_budget, 120)

        # Explicitly verify every single integer budget across 120..220 (including 140..154 cliff)
        for budget in list(range(120, 175)) + [180, 200, 220, 300, 750]:
            res = self.retriever.retrieve(
                dual_query,
                recent_turns=[self.fierce_turn],
                token_budget=budget,
            )
            blk = res.format_context_block()
            self.assertTrue(res.cooldown_active, f"budget={budget}")
            self.assertLessEqual(res.estimated_tokens, budget, f"budget={budget}")
            self.assertLessEqual(rag_retriever.estimate_tokens(blk), budget, f"budget={budget}")
            self.assertIn(
                rag_retriever.ANTI_OMNISCIENT_GUARD_TEXT,
                res.guards,
                f"ANTI_OMNISCIENT guard dropped at budget={budget}",
            )
            self.assertIn(
                rag_retriever.COOLDOWN_GUARD_TEXT,
                res.guards,
                f"COOLDOWN guard dropped at budget={budget}",
            )
            self.assertIn("红眼冷却", blk, f"Missing cooldown text at budget={budget}")
            self.assertIn("消灭吾辈", blk, f"Missing anti-omniscient text at budget={budget}")
            if not res.lore_chunks and not res.fewshot_samples:
                self.assertNotIn("[原著参考]", blk, f"Header leaked with no lore/fs at budget={budget}")

    def test_02_deterrence_triggers_and_orphan_fewshot_cooldown_guard_injection(self):
        """New deterrence triggers and orphan Few-Shot hits must inject COOLDOWN_GUARD_TEXT during cooldown."""
        for trig in ("威慑", "底线", "冷厉", "红眼", "红瞳", "瞪", "fierce"):
            self.assertIn(trig, rag_retriever._EXPLOSION_COOLDOWN_TRIGGERS)

        # Follow-up deterrence queries with zero lore hits still inject COOLDOWN_GUARD_TEXT when cooldown_active
        deterrence_queries = (
            "刚才那个威慑气场再来一次",
            "你别老拿底线说事呀",
            "语气那么冷厉吓到我了",
            "你的红眼又亮了吗",
            "红瞳瞪着我干嘛呢",
            "别一直瞪我啦",
            "再来一个 FIERCE 表情吧",
        )
        for q in deterrence_queries:
            res_cool = self.retriever.retrieve(q, recent_turns=[self.fierce_turn], token_budget=750)
            self.assertTrue(res_cool.cooldown_active, f"cooldown inactive for {q!r}")
            self.assertIn(
                rag_retriever.COOLDOWN_GUARD_TEXT,
                res_cool.guards,
                f"COOLDOWN_GUARD_TEXT missing for trigger query {q!r}",
            )
            # Without recent red-eye turn, no false cooldown guard
            res_cold = self.retriever.retrieve(q, recent_turns=[], token_budget=750)
            self.assertFalse(res_cold.cooldown_active)
            self.assertNotIn(rag_retriever.COOLDOWN_GUARD_TEXT, res_cold.guards)

        # Real production bank orphan Few-Shot hits (tier2_ids=[], cooldown_by_text=False, ranked_fs non-empty)
        real_orphan_queries = (
            "决定了！今晚之前我一定要把这堆烦人的 Bug 全清光，彻底终结这场战斗！",
            "周末一起看部新电影吧！不过先说好，这次别再挑你上次那种莫名其妙的大烂片或者假恋爱真恐怖片啦！",
        )
        for oq in real_orphan_queries:
            res_real_orphan = self.retriever.retrieve(
                oq, recent_turns=[self.fierce_turn], token_budget=750
            )
            self.assertTrue(res_real_orphan.cooldown_active)
            self.assertEqual(res_real_orphan.lore_chunks, [])
            self.assertTrue(res_real_orphan.fewshot_samples)
            self.assertIn(rag_retriever.COOLDOWN_GUARD_TEXT, res_real_orphan.guards)

        # Synthetic isolated orphan Few-Shot hit (with multi-doc IDF corpus so allow_orphan passes)
        with tempfile.TemporaryDirectory() as td:
            lore_path = os.path.join(td, "lore.json")
            fs_path = os.path.join(td, "fs.json")
            pathlib.Path(lore_path).write_text(
                json.dumps(
                    {
                        "chunks": [
                            {
                                "id": "entity:dummy",
                                "kind": "entity",
                                "title": "完全无关的设定",
                                "aliases": ["量子香蕉"],
                                "keywords": ["量子香蕉"],
                                "canon_summary": "完全无关的内容。",
                                "priority": 1,
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            filler_samples = [
                {
                    "id": f"FS-FILL-{i}",
                    "title": f"无关样本{i}",
                    "tags": [f"无关标签{i}"],
                    "keywords": [f"无关词甲{i}", f"无关词乙{i}"],
                    "linked_chunks": [],
                    "user_example": f"无关测试句子编号{i}",
                    "assistant_json": '{"segments":[{"ja":"はい。","zh":"好。","emotion":"neutral","lang":"ja"}]}',
                }
                for i in range(10)
            ]
            pathlib.Path(fs_path).write_text(
                json.dumps(
                    {
                        "samples": [
                            {
                                "id": "FS-ORPHAN",
                                "title": "孤儿样本测试",
                                "tags": ["星尘点心", "深夜补给"],
                                "keywords": ["星尘点心", "深夜补给", "烤土豆"],
                                "linked_chunks": [],
                                "user_example": "星尘点心和深夜补给烤土豆准备好了吗？",
                                "assistant_json": json.dumps(
                                    {
                                        "segments": [
                                            {
                                                "ja": "準備万端です！",
                                                "zh": "准备万全啦！",
                                                "emotion": "proud",
                                                "lang": "ja",
                                                "intensity": "mid",
                                                "flavor": "smug",
                                            }
                                        ]
                                    },
                                    ensure_ascii=False,
                                ),
                            },
                            *filler_samples,
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            syn_ret = rag_retriever.MeguminRagRetriever(lore_path=lore_path, fewshot_path=fs_path)
            res_orphan = syn_ret.retrieve(
                "星尘点心和深夜补给烤土豆准备好了吗？",
                recent_turns=[self.fierce_turn],
                token_budget=750,
            )
            self.assertTrue(res_orphan.cooldown_active)
            self.assertEqual(res_orphan.lore_chunks, [])
            self.assertEqual([s["id"] for s in res_orphan.fewshot_samples], ["FS-ORPHAN"])
            self.assertIn(rag_retriever.COOLDOWN_GUARD_TEXT, res_orphan.guards)
            self.assertIn("红眼冷却", res_orphan.format_context_block())

    def test_03_all_flavor_cooldown_downgrade_and_fenced_fewshot_sanitization(self):
        """fierce->serious and chant->smug must apply uniformly across ANY emotion, plus fence stripping."""
        for emo in ("neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"):
            d_fierce = rag_retriever._downgrade_segment_for_cooldown(
                {"ja": "a", "zh": "b", "emotion": emo, "flavor": "FIERCE"}
            )
            expected_emo = "proud" if emo == "excited" else emo
            self.assertEqual(d_fierce["emotion"], expected_emo)
            self.assertEqual(d_fierce["flavor"], "serious")

            d_chant = rag_retriever._downgrade_segment_for_cooldown(
                {"ja": "a", "zh": "b", "emotion": emo, "flavor": " chant "}
            )
            self.assertEqual(d_chant["emotion"], expected_emo)
            self.assertEqual(d_chant["flavor"], "smug")

        # Non-red-eye flavors stay untouched
        d_sulk = rag_retriever._downgrade_segment_for_cooldown(
            {"ja": "a", "zh": "b", "emotion": "angry", "flavor": "sulk"}
        )
        self.assertEqual(d_sulk["emotion"], "angry")
        self.assertEqual(d_sulk["flavor"], "sulk")

        # Fenced JSON payloads (multiline ```json, plain ```, inline fence)
        raw_payload = json.dumps(
            {
                "segments": [
                    {"ja": "1", "zh": "一", "emotion": "proud", "flavor": "chant"},
                    {"ja": "2", "zh": "二", "emotion": "happy", "flavor": "fierce"},
                    {"ja": "3", "zh": "三", "emotion": "excited", "flavor": "fierce"},
                ]
            },
            ensure_ascii=False,
        )
        fenced_variants = (
            f"```json\n{raw_payload}\n```",
            f"  ```JSON  \r\n{raw_payload}\r\n```  ",
            f"```\n{raw_payload}\n```",
            f"```json {raw_payload}```",
            f"```{raw_payload}```",
        )
        for fenced in fenced_variants:
            out_cool = rag_retriever.MeguminRagRetriever.sanitize_fewshot_json_for_cooldown(
                fenced, cooldown_active=True
            )
            segs = json.loads(out_cool)["segments"]
            self.assertEqual([(s["emotion"], s["flavor"]) for s in segs], [
                ("proud", "smug"),
                ("happy", "serious"),
                ("proud", "serious"),
            ])
            # cooldown_active=False leaves input untouched
            out_hot = rag_retriever.MeguminRagRetriever.sanitize_fewshot_json_for_cooldown(
                fenced, cooldown_active=False
            )
            self.assertEqual(out_hot, fenced)

        # Invalid JSON passes through safely
        self.assertEqual(
            rag_retriever.MeguminRagRetriever.sanitize_fewshot_json_for_cooldown(
                "```json\n{not-json\n```", cooldown_active=True
            ),
            "```json\n{not-json\n```",
        )

        # _compact_fewshot_variants also parses fenced assistant_json & downgrades during cooldown
        fenced_sample = {
            "id": "FS-FENCE",
            "title": "围栏样本",
            "user_example": "测试",
            "assistant_json": f"```json\n{raw_payload}\n```",
        }
        variants = rag_retriever._compact_fewshot_variants(
            fenced_sample, zh_voice_mode=False, cooldown_active=True
        )
        m = re.search(r"Assistant:\s*(\{.*\})", variants[0])
        self.assertIsNotNone(m)
        assert m is not None
        comp_segs = json.loads(m.group(1))["segments"]
        self.assertEqual([(s["emotion"], s["flavor"]) for s in comp_segs], [
            ("proud", "smug"),
            ("happy", "serious"),
            ("proud", "serious"),
        ])

    def test_04_build_snapshot_has_red_eye_stage2_downweight_and_trim_notes(self):
        """_build_snapshot must precompute has_red_eye for both excited and angry+fierce and apply 0.3x + trim_notes."""
        with tempfile.TemporaryDirectory() as td:
            lore_path = os.path.join(td, "lore.json")
            fs_path = os.path.join(td, "fs.json")
            pathlib.Path(lore_path).write_text(
                json.dumps(
                    {
                        "chunks": [
                            {
                                "id": "entity:test_guard",
                                "kind": "entity",
                                "title": "红魔防线",
                                "aliases": ["红魔防线"],
                                "keywords": ["红魔防线", "黑曜石", "禁区"],
                                "canon_summary": "守护重要同伴的底线。",
                                "priority": 5,
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            fierce_fenced_json = "```json\n" + json.dumps(
                {
                    "segments": [
                        {
                            "ja": "そこまでにしなさい！",
                            "zh": "适可而止吧！",
                            "emotion": "angry",
                            "lang": "ja",
                            "intensity": "high",
                            "flavor": "fierce",
                        }
                    ]
                },
                ensure_ascii=False,
            ) + "\n```"
            excited_json = json.dumps(
                {
                    "segments": [
                        {
                            "ja": "エクスプロージョン！",
                            "zh": "Explosion！",
                            "emotion": "excited",
                            "lang": "ja",
                        }
                    ]
                },
                ensure_ascii=False,
            )
            calm_angry_json = json.dumps(
                {
                    "segments": [
                        {
                            "ja": "聞き捨てなりませんね。",
                            "zh": "这话我可不能当没听见。",
                            "emotion": "angry",
                            "lang": "ja",
                            "intensity": "mid",
                            "flavor": "serious",
                        }
                    ]
                },
                ensure_ascii=False,
            )
            pathlib.Path(fs_path).write_text(
                json.dumps(
                    {
                        "samples": [
                            {
                                "id": "FS-FIERCE-ONLY",
                                "title": "冷厉红瞳样本",
                                "tags": ["黑曜石", "禁区", "警戒"],
                                "keywords": ["黑曜石", "禁区", "警戒", "红魔防线"],
                                "linked_chunks": ["entity:test_guard"],
                                "has_excited": False,
                                "user_example": "黑曜石禁区红魔防线警戒",
                                "assistant_json": fierce_fenced_json,
                            },
                            {
                                "id": "FS-EXCITED-RAW",
                                "title": "高燃样本",
                                "tags": ["银河星爆", "天际"],
                                "keywords": ["银河星爆", "天际"],
                                "linked_chunks": [],
                                "has_excited": False,
                                "user_example": "银河星爆天际",
                                "assistant_json": excited_json,
                            },
                            {
                                "id": "FS-CALM-ANGRY",
                                "title": "普通严肃生气样本",
                                "tags": ["黑曜石", "日常"],
                                "keywords": ["黑曜石", "日常"],
                                "linked_chunks": ["entity:test_guard"],
                                "has_excited": False,
                                "user_example": "黑曜石日常",
                                "assistant_json": calm_angry_json,
                            },
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            syn_ret = rag_retriever.MeguminRagRetriever(lore_path=lore_path, fewshot_path=fs_path)
            snap = syn_ret._ensure_latest_snapshot()
            self.assertIsNotNone(snap)
            assert snap is not None
            self.assertTrue(snap.samples_by_id["FS-FIERCE-ONLY"]["has_red_eye"])
            self.assertTrue(snap.samples_by_id["FS-EXCITED-RAW"]["has_red_eye"])
            self.assertFalse(snap.samples_by_id["FS-CALM-ANGRY"]["has_red_eye"])

            query = "红魔防线黑曜石禁区警戒"
            res_hot = syn_ret.retrieve(query, recent_turns=[], token_budget=750)
            res_cool = syn_ret.retrieve(query, recent_turns=[self.excited_turn], token_budget=750)

            hot_map = {c["id"]: c for c in res_hot.trace["top_fewshot_candidates"]}
            cool_map = {c["id"]: c for c in res_cool.trace["top_fewshot_candidates"]}

            self.assertTrue(cool_map["FS-FIERCE-ONLY"]["has_red_eye"])
            self.assertFalse(cool_map["FS-FIERCE-ONLY"]["has_excited"])
            self.assertTrue(cool_map["FS-FIERCE-ONLY"]["cooldown_penalized"])
            self.assertAlmostEqual(
                cool_map["FS-FIERCE-ONLY"]["total"],
                round(hot_map["FS-FIERCE-ONLY"]["total"] * 0.3, 3),
                places=2,
            )
            self.assertFalse(cool_map["FS-CALM-ANGRY"]["cooldown_penalized"])

            # When FS-FIERCE-ONLY is the only candidate and still passes min_fewshot_score under cooldown,
            # trim_notes must record cooldown_downgraded_fs_red_eye:FS-FIERCE-ONLY and downgrade flavor -> serious
            fs_only_path = os.path.join(td, "fs_only.json")
            pathlib.Path(fs_only_path).write_text(
                json.dumps(
                    {
                        "samples": [
                            {
                                "id": "FS-FIERCE-ONLY",
                                "title": "冷厉红瞳样本",
                                "tags": ["黑曜石", "禁区", "警戒", "红魔防线"],
                                "keywords": ["黑曜石", "禁区", "警戒", "红魔防线", "绝不姑息"],
                                "linked_chunks": ["entity:test_guard"],
                                "has_excited": False,
                                "user_example": "红魔防线黑曜石禁区警戒绝不姑息",
                                "assistant_json": fierce_fenced_json,
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            syn_ret2 = rag_retriever.MeguminRagRetriever(lore_path=lore_path, fewshot_path=fs_only_path)
            res_sel = syn_ret2.retrieve(
                "红魔防线黑曜石禁区警戒绝不姑息",
                recent_turns=[self.excited_turn],
                token_budget=750,
            )
            self.assertEqual([s["id"] for s in res_sel.fewshot_samples], ["FS-FIERCE-ONLY"])
            self.assertIn("cooldown_downgraded_fs_red_eye:FS-FIERCE-ONLY", res_sel.trace["trim_notes"])
            self.assertIn('"flavor":"serious"', res_sel.format_context_block())
            self.assertNotIn('"flavor":"fierce"', res_sel.format_context_block())

            exp = syn_ret2.explain(
                "红魔防线黑曜石禁区警戒绝不姑息",
                recent_turns=[self.excited_turn],
                token_budget=750,
            )
            self.assertTrue(exp["fewshot_samples"][0]["has_red_eye"])

    def test_05_cli_main_fierce_flag_and_lang_zh_empty_ja(self):
        """_cli_main must support --fierce and synthesize ja='' whenever --lang zh."""
        captured: list[dict] = []
        orig_explain = rag_retriever.MeguminRagRetriever.explain

        def _spy_explain(self_ret, user_msg, recent_turns=(), token_budget=750, default_voice_lang="ja"):
            captured.append(
                {
                    "user_msg": user_msg,
                    "recent_turns": list(recent_turns),
                    "default_voice_lang": default_voice_lang,
                }
            )
            return orig_explain(
                self_ret,
                user_msg,
                recent_turns=recent_turns,
                token_budget=token_budget,
                default_voice_lang=default_voice_lang,
            )

        with mock.patch.object(rag_retriever.MeguminRagRetriever, "explain", _spy_explain):
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf):
                rc1 = rag_retriever._cli_main(["--explain", "继续用红瞳威慑", "--fierce", "--lang", "zh"])
            self.assertEqual(rc1, 0)
            out1 = json.loads(buf.getvalue())
            self.assertTrue(out1["cooldown_active"])
            self.assertTrue(out1["zh_voice_mode"])
            self.assertIn("红眼冷却", out1["context_block"])
            seg_zh_fierce = captured[-1]["recent_turns"][0]["segments"][0]
            self.assertEqual(seg_zh_fierce["emotion"], "angry")
            self.assertEqual(seg_zh_fierce["flavor"], "fierce")
            self.assertEqual(seg_zh_fierce["lang"], "zh")
            self.assertEqual(seg_zh_fierce["ja"], "")

            # Also check --excited --lang zh and --prev --lang zh set ja=""
            buf2 = io.StringIO()
            with mock.patch("sys.stdout", buf2):
                rc2 = rag_retriever._cli_main(["--explain", "再来一发爆裂魔法", "--excited", "--lang", "zh"])
            self.assertEqual(rc2, 0)
            self.assertEqual(captured[-1]["recent_turns"][0]["segments"][0]["ja"], "")

            buf3 = io.StringIO()
            with mock.patch("sys.stdout", buf3):
                rc3 = rag_retriever._cli_main(["--explain", "她后来呢", "--prev", "沃尔巴克", "--lang", "zh"])
            self.assertEqual(rc3, 0)
            self.assertEqual(captured[-1]["recent_turns"][0]["segments"][0]["ja"], "")

            # With --lang ja, --fierce keeps non-empty ja
            buf4 = io.StringIO()
            with mock.patch("sys.stdout", buf4):
                rc4 = rag_retriever._cli_main(["--explain", "继续威慑", "--fierce", "--lang", "ja", "--table"])
            self.assertEqual(rc4, 0)
            self.assertIn("Cooldown: True", buf4.getvalue())
            seg_ja_fierce = captured[-1]["recent_turns"][0]["segments"][0]
            self.assertTrue(seg_ja_fierce["ja"])
            self.assertEqual(seg_ja_fierce["flavor"], "fierce")

        # Real subprocess invocation check
        proc = subprocess.run(
            [
                sys.executable,
                os.path.join(STUDIO_DIR, "rag_retriever.py"),
                "--explain",
                "别再红瞳威慑我了",
                "--fierce",
                "--lang",
                "zh",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        cli_obj = json.loads(proc.stdout)
        self.assertTrue(cli_obj["cooldown_active"])
        self.assertTrue(cli_obj["zh_voice_mode"])
        self.assertIn(rag_retriever.COOLDOWN_GUARD_TEXT, cli_obj["guards"])


class TestLLMClientNormalizeIntensityRework(unittest.TestCase):
    """Task A #4: normalize_intensity backwards compatibility and valid_emotions propagation."""

    def test_06_normalize_intensity_valid_non_neutral_and_custom_valid_emotions(self):
        # Explicit valid intensities always win
        self.assertEqual(llm_client.normalize_intensity("low"), "low")
        self.assertEqual(llm_client.normalize_intensity(" MID "), "mid")
        self.assertEqual(llm_client.normalize_intensity("HIGH", "neutral", "default"), "high")

        # Missing/invalid intensity with plain neutral or invalid/empty emotion -> "low"
        self.assertEqual(llm_client.normalize_intensity(None), "low")
        self.assertEqual(llm_client.normalize_intensity(None, "neutral", "default"), "low")
        self.assertEqual(llm_client.normalize_intensity("bad", "", "default"), "low")
        self.assertEqual(llm_client.normalize_intensity("bad", None, "default"), "low")
        self.assertEqual(llm_client.normalize_intensity("bad", "nonexistent", "default"), "low")

        # Neutral + valid non-default flavor -> "mid"
        self.assertEqual(llm_client.normalize_intensity(None, "neutral", "wry"), "mid")

        # Every valid non-neutral emotion -> "mid" (even with default flavor)
        for emo in EXPECTED_8_EMOTIONS - {"neutral"}:
            self.assertEqual(llm_client.normalize_intensity(None, emo), "mid")
            self.assertEqual(llm_client.normalize_intensity("bad", emotion=f" {emo.upper()} "), "mid")

        # Custom valid_emotions supported directly and wired through callers
        custom_emos = frozenset({"neutral", "ecstatic"})
        self.assertEqual(
            llm_client.normalize_intensity(None, emotion="ecstatic", valid_emotions=custom_emos),
            "mid",
        )
        self.assertEqual(
            llm_client.normalize_intensity(None, emotion="happy", valid_emotions=custom_emos),
            "low",
        )
        self.assertEqual(
            llm_client.normalize_intensity(
                None, emotion="", valid_emotions=frozenset({"", "neutral", "ecstatic"})
            ),
            "low",
        )

        # parse_and_validate_segments forwards valid_emotions to normalize_intensity
        payload = json.dumps(
            {
                "segments": [
                    {
                        "ja": "すごいですね！",
                        "zh": "太厉害了！",
                        "emotion": "ecstatic",
                        "lang": "ja",
                        "flavor": "default",
                    },
                    {
                        "ja": "ふつうです。",
                        "zh": "很普通。",
                        "emotion": "happy",
                        "lang": "ja",
                        "flavor": "default",
                    },
                ]
            },
            ensure_ascii=False,
        )
        segs, err = llm_client.parse_and_validate_segments(payload, valid_emotions=custom_emos)
        self.assertEqual(err, "")
        self.assertIsNotNone(segs)
        assert segs is not None
        self.assertEqual(segs[0]["emotion"], "ecstatic")
        self.assertEqual(segs[0]["intensity"], "mid")
        self.assertEqual(segs[1]["emotion"], "neutral")
        self.assertEqual(segs[1]["intensity"], "low")

        # resolve_segment_choreography also respects valid_emotions
        hydrated = llm_client.resolve_segment_choreography(
            {"ja": "a", "zh": "b", "emotion": "ecstatic"},
            valid_emotions=custom_emos,
        )
        self.assertEqual(hydrated["emotion"], "ecstatic")
        self.assertEqual(hydrated["intensity"], "mid")


class TestEmotionMapAllowedEmotionsRework(unittest.TestCase):
    """Task A #4: emotion_map.json allowedEmotions excluding 'angry' for smug/bluff/flustered & 19x9 intact."""

    def test_07_emotion_map_excludes_angry_only_and_preserves_19x9_reachability(self):
        emap_path = pathlib.Path(STUDIO_DIR) / "config" / "emotion_map.json"
        emap = json.loads(emap_path.read_text(encoding="utf-8"))
        recipes = emap["flavorRecipes"]

        for flavor in ("smug", "bluff", "flustered"):
            allowed = recipes[flavor].get("allowedEmotions")
            self.assertIsInstance(allowed, list, f"{flavor} missing allowedEmotions list")
            self.assertNotIn("angry", allowed, f"{flavor} must exclude 'angry'")
            self.assertEqual(
                set(allowed),
                EXPECTED_NON_ANGRY_7,
                f"{flavor} allowedEmotions must have zero unintended exclusions",
            )

        # Mathematical positive-weight reachability verification across all (emotion, intensity, flavor)
        meta = server.build_model_metadata()
        model_motions = {m["name"] for m in meta["motions"]}
        model_exprs = {e["name"] for e in meta["expressions"]}
        self.assertEqual(len(model_motions), 19)
        self.assertEqual(len(model_exprs), 9)

        reachable_motions: set[str] = set()
        reachable_exprs: set[str] = set()
        red_overlay = (emap.get("redEyeRule") or {}).get("overlay")
        if red_overlay:
            reachable_exprs.add(red_overlay)

        pools = emap["directorPools"]
        for emo in EXPECTED_8_EMOTIONS:
            for inten in ("low", "mid", "high"):
                tier = pools[emo][inten]
                for m in tier.get("motions", ()):
                    if float(m.get("weight", 0)) > 0:
                        reachable_motions.add(m["name"])
                for e in tier.get("expressions", ()):
                    if e.get("name") is not None and float(e.get("weight", 0)) > 0:
                        reachable_exprs.add(e["name"])
            for flv, rec in recipes.items():
                allowed = rec.get("allowedEmotions")
                if isinstance(allowed, list) and emo not in allowed:
                    continue
                m_list = (
                    (rec.get("motionsByEmotion") or {}).get(emo)
                    or (rec.get("motionsByEmotion") or {}).get("default")
                    or rec.get("motions")
                    or ()
                )
                for m in m_list:
                    if float(m.get("weight", 0)) > 0:
                        reachable_motions.add(m["name"])
                e_list = (
                    (rec.get("expressionsByEmotion") or {}).get(emo)
                    or (rec.get("expressionsByEmotion") or {}).get("default")
                    or rec.get("expressions")
                    or ()
                )
                for e in e_list:
                    if e.get("name") is not None and float(e.get("weight", 0)) > 0:
                        reachable_exprs.add(e["name"])
                if rec.get("exprOnlyFallbackExpression"):
                    reachable_exprs.add(rec["exprOnlyFallbackExpression"])

        self.assertEqual(reachable_motions, model_motions)
        self.assertEqual(reachable_exprs, model_exprs)

        # Runtime check via bare jsc -m (if available on macOS host) that angry+smug/bluff/flustered
        # NEVER draw smiling motion 00_Happy_02 or smile/shame expressions
        if os.path.isfile(JSC_BIN):
            dir_js = json.dumps(
                str(pathlib.Path(STUDIO_DIR) / "js" / "choreography-director.js")
            )
            script = (
                f"import {{ ChoreographyDirector }} from {dir_js};\n"
                f"const emap = {json.dumps(emap, ensure_ascii=False)};\n"
                "const d = new ChoreographyDirector({ emotionMap: emap });\n"
                "d.setSeed(42);\n"
                "const forbiddenMotions = new Set(['00_Happy_01', '00_Happy_02', '00_Pride_01', '00_Appeal_01', '00_Shame_01']);\n"
                "const forbiddenExprs = new Set(['20_Expression_Smile_01', '20_Expression_Puzzle_02', '20_Expression_Shame_01']);\n"
                "for (const flv of ['smug', 'bluff', 'flustered']) {\n"
                "  for (const inten of ['low', 'mid', 'high']) {\n"
                "    for (let i = 0; i < 30; i += 1) {\n"
                "      const [p] = d.planTurn([{ emotion: 'angry', intensity: inten, flavor: flv }]);\n"
                "      if (forbiddenMotions.has(p.motion)) {\n"
                "        throw new Error(`angry+${flv}/${inten} drew forbidden motion ${p.motion}`);\n"
                "      }\n"
                "      if (p.expression && forbiddenExprs.has(p.expression)) {\n"
                "        throw new Error(`angry+${flv}/${inten} drew forbidden expr ${p.expression}`);\n"
                "      }\n"
                "    }\n"
                "  }\n"
                "}\n"
                "print('OK');\n"
            )
            with tempfile.TemporaryDirectory() as td:
                mjs_file = pathlib.Path(td) / "check_angry_exclusions.mjs"
                mjs_file.write_text(script, encoding="utf-8")
                proc = subprocess.run(
                    [JSC_BIN, "-m", str(mjs_file)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
                self.assertEqual(proc.stdout.strip(), "OK")


class TestServerStreamProxyTcpNoDelayAndAbort(unittest.TestCase):
    """Task B #4: /api/synth/qwen/stream TCP_NODELAY (real socket + BytesIO stub) & instant abort lock release."""

    def setUp(self) -> None:
        self._orig_worker_port = server.WORKER_STATE["port"]
        self._servers: list[tuple[ThreadingHTTPServer, threading.Thread]] = []
        self._td = tempfile.TemporaryDirectory()
        self.td_path = pathlib.Path(self._td.name)
        self.env_file = str(self.td_path / "srv.env")
        self.db_path = str(self.td_path / "test_mem.sqlite3")
        pathlib.Path(self.env_file).write_text(
            f"LLM_PROVIDER=mock\nLLM_MEMORY_DB_PATH={self.db_path}\n",
            encoding="utf-8",
        )
        self._env_patch = mock.patch.dict(
            os.environ,
            {
                "LLM_ENV_FILE": self.env_file,
                "LLM_MEMORY_DB_PATH": self.db_path,
            },
            clear=False,
        )
        self._env_patch.start()

    def tearDown(self) -> None:
        server.WORKER_STATE["port"] = self._orig_worker_port
        try:
            for srv, th in reversed(self._servers):
                try:
                    srv.shutdown()
                    srv.server_close()
                except Exception:
                    pass
                th.join(timeout=2.0)
        finally:
            self._env_patch.stop()
            self._td.cleanup()

    def _start_studio(self) -> tuple[server.StudioHTTPServer, int]:
        srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
        prod_db = os.path.realpath(os.path.join(STUDIO_DIR, "data", "memory.sqlite3"))
        actual_db = os.path.realpath(getattr(srv.memory_store, "db_path", ""))
        self.assertEqual(actual_db, os.path.realpath(self.db_path))
        self.assertNotEqual(actual_db, prod_db)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        self._servers.append((srv, th))
        return srv, srv.server_address[1]

    def test_08_tcp_nodelay_helper_and_bytesio_stub_compatibility(self):
        """_try_set_tcp_nodelay and /api/synth/qwen/stream work safely with both real sockets and BytesIO stubs."""
        # Real socket
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.assertTrue(server._try_set_tcp_nodelay(s))
            self.assertNotEqual(s.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY), 0)
        finally:
            s.close()

        # Non-socket stubs (BytesIO, None, raising stub)
        self.assertFalse(server._try_set_tcp_nodelay(io.BytesIO(b"")))
        self.assertFalse(server._try_set_tcp_nodelay(None))

        class _FakeResp:
            status = 200

            def __init__(self) -> None:
                self.fp = io.BytesIO(b'{"type":"chunk","idx":0}\n{"type":"done"}\n')
                self.closed = False

            def getheader(self, _name: str, default: str | None = None) -> str | None:
                return "application/x-ndjson; charset=utf-8"

            def readline(self) -> bytes:
                return self.fp.readline()

            def close(self) -> None:
                self.closed = True

        fake_resp = _FakeResp()

        class _FakeConn:
            def __init__(self, *_a, **_kw) -> None:
                self.sock = io.BytesIO(b"")
                self.closed = False

            def request(self, *_a, **_kw) -> None:
                pass

            def getresponse(self) -> _FakeResp:
                return fake_resp

            def close(self) -> None:
                self.closed = True

        fake_conn_holder: list[_FakeConn] = []

        def _make_fake_conn(*a, **kw):
            c = _FakeConn(*a, **kw)
            fake_conn_holder.append(c)
            return c

        handler = server.StudioHandler.__new__(server.StudioHandler)
        handler.path = "/api/synth/qwen/stream"
        body = b'{"text":"hello","lang":"ja"}'
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = io.BytesIO(body)
        handler.wfile = io.BytesIO()
        handler.connection = io.BytesIO(b"")
        handler.server = mock.MagicMock()
        handler.request_version = "HTTP/1.1"
        handler.command = "POST"
        handler.requestline = "POST /api/synth/qwen/stream HTTP/1.1"
        handler.close_connection = True
        handler.log_message = lambda *a, **kw: None  # type: ignore[method-assign]

        with mock.patch("http.client.HTTPConnection", side_effect=_make_fake_conn):
            handler.do_POST()

        raw_out = handler.wfile.getvalue().decode("utf-8")
        self.assertIn("200 OK", raw_out)
        self.assertIn('{"type":"chunk","idx":0}\n', raw_out)
        self.assertIn('{"type":"done"}\n', raw_out)
        self.assertTrue(fake_resp.closed)
        self.assertTrue(fake_conn_holder[0].closed)

    def test_09_real_socket_tcp_nodelay_and_midstream_abort_releases_worker_lock_under_250ms(self):
        """Real TCP stream sets TCP_NODELAY on both sockets and mid-stream abort frees worker LOCK in < 0.25s."""
        worker_lock = threading.Lock()
        chunk0_sent = threading.Event()
        lock_released = threading.Event()
        worker_saw_broken_pipe = [False]
        release_ts = [0.0]

        class _SlowLockedStreamWorker(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                _ = self.rfile.read(length)
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    with worker_lock:
                        for idx in range(100):
                            line = (
                                json.dumps({"type": "chunk", "index": idx, "sr": 24000}) + "\n"
                            ).encode("utf-8")
                            self.wfile.write(line)
                            self.wfile.flush()
                            if idx == 0:
                                chunk0_sent.set()
                            time.sleep(0.05)
                except (BrokenPipeError, ConnectionResetError):
                    worker_saw_broken_pipe[0] = True
                finally:
                    release_ts[0] = time.monotonic()
                    lock_released.set()

        worker_srv = ThreadingHTTPServer(("127.0.0.1", 0), _SlowLockedStreamWorker)
        worker_th = threading.Thread(target=worker_srv.serve_forever, daemon=True)
        worker_th.start()
        self._servers.append((worker_srv, worker_th))
        server.WORKER_STATE["port"] = worker_srv.server_address[1]

        nodelay_calls: list[tuple[int | None, int | None, bool, int]] = []
        orig_nodelay = server._try_set_tcp_nodelay

        def _spy_nodelay(sock):
            ok = orig_nodelay(sock)
            opt = 0
            fd = None
            sock_id = id(sock) if sock is not None else None
            if ok and sock is not None:
                try:
                    opt = sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY)
                except Exception:
                    opt = 0
                try:
                    fd = sock.fileno()
                except Exception:
                    fd = None
            nodelay_calls.append((sock_id, fd, ok, opt))
            return ok

        srv, studio_port = self._start_studio()
        self.assertEqual(
            os.path.realpath(getattr(srv.memory_store, "db_path", "")),
            os.path.realpath(self.db_path),
        )

        with mock.patch.object(server, "_try_set_tcp_nodelay", side_effect=_spy_nodelay):
            cli = socket.create_connection(("127.0.0.1", studio_port), timeout=5.0)
            payload = b'{"text":"abort test","lang":"ja","streaming_interval":0.32}'
            req = (
                f"POST /api/synth/qwen/stream HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{studio_port}\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(payload)}\r\n"
                f"Connection: close\r\n\r\n"
            ).encode("utf-8") + payload
            cli.sendall(req)

            # Read response headers + first NDJSON chunk line
            buf = b""
            while b'{"type": "chunk", "index": 0' not in buf and b'{"type":"chunk","index":0' not in buf:
                piece = cli.recv(4096)
                self.assertTrue(piece, f"Unexpected EOF before chunk 0; got {buf!r}")
                buf += piece

            self.assertTrue(chunk0_sent.wait(timeout=1.0))

            # Abort client mid-stream!
            t_abort = time.monotonic()
            cli.close()

            self.assertTrue(
                lock_released.wait(timeout=1.0),
                "Upstream mock worker lock was not released after client abort",
            )
            elapsed = release_ts[0] - t_abort
            self.assertLess(
                elapsed,
                0.25,
                f"Worker lock took {elapsed:.3f}s (>= 0.25s) to release after mid-stream client abort",
            )
            self.assertTrue(worker_saw_broken_pipe[0], "Expected worker to hit BrokenPipeError/ConnectionResetError")
            self.assertTrue(worker_lock.acquire(blocking=False), "Worker lock should be free immediately")
            worker_lock.release()

        # Confirm TCP_NODELAY succeeded on BOTH distinct sockets (client socket AND upstream conn.sock)
        distinct_nodelay_sock_ids = {
            sock_id
            for sock_id, _fd, ok, opt in nodelay_calls
            if sock_id is not None and ok and opt != 0
        }
        distinct_nodelay_fds = {
            fd
            for _sock_id, fd, ok, opt in nodelay_calls
            if fd is not None and fd >= 0 and ok and opt != 0
        }
        self.assertGreaterEqual(
            len(distinct_nodelay_sock_ids),
            2,
            f"Expected TCP_NODELAY enabled on >= 2 distinct sockets (client & upstream), saw: {nodelay_calls}",
        )
        self.assertGreaterEqual(
            len(distinct_nodelay_fds),
            2,
            f"Expected TCP_NODELAY enabled on >= 2 distinct socket fds, saw: {nodelay_calls}",
        )


if __name__ == "__main__":
    unittest.main()
