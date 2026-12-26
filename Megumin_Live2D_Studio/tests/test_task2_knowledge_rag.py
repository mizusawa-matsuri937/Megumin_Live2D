"""Pure-stdlib offline tests for Task 2 offline knowledge compilation and L2 light RAG.

100% Python standard library (compatible with Python 3.12 and 3.14).
Compiles into temporary directories during tests so production `data/` and read-only
`doc/megumin_persona/` files are never mutated.
"""

from __future__ import annotations

import collections
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(STUDIO_DIR, "scripts")
WORKSPACE_DIR = os.path.dirname(STUDIO_DIR)
for _p in (STUDIO_DIR, SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import build_knowledge
import llm_client
import memory_store
import rag_retriever
import server

SPOILER_RE = re.compile(
    r"《?正传\s*1[67]|正传\s*15[–—~-]16|终战|魔晶石馈赠|一袋魔晶石|无限魔(?:晶)?石"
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

SRC_04_SHA256 = "c4cb8af35d0b6d677cb3f455c327dcbb10ea13e670b2dd3dab059ead24e22a6e"
SRC_05_SHA256 = "b26fc2f7949684e8b1b41b98ff2f7a7a7294cde76cbcedefa58ce13856ffd9ef"


class _SimpleOpenAIStub:
    def __init__(self):
        self.captured: list[dict] = []
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                parent.captured.append(json.loads(raw.decode("utf-8")) if raw else {})
                out = json.dumps(
                    {
                        "id": "rag-stub",
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": json.dumps(
                                        {
                                            "segments": [
                                                {
                                                    "ja": "もちろんです、お任せください。",
                                                    "zh": "当然啦，包在我身上。",
                                                    "emotion": "neutral",
                                                    "lang": "ja",
                                                }
                                            ]
                                        },
                                        ensure_ascii=False,
                                    ),
                                }
                            }
                        ],
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)


class TestTask2KnowledgeCompilerAndRag(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._td = tempfile.TemporaryDirectory()
        cls.tmp_lore = os.path.join(cls._td.name, "lore_chunks.json")
        cls.tmp_fs = os.path.join(cls._td.name, "fewshot_bank.json")
        cls.lore_payload_1, cls.fs_payload_1 = build_knowledge.compile_knowledge(
            out_lore_path=cls.tmp_lore,
            out_fewshot_path=cls.tmp_fs,
        )
        cls.sha_lore_1 = hashlib.sha256(pathlib.Path(cls.tmp_lore).read_bytes()).hexdigest()
        cls.sha_fs_1 = hashlib.sha256(pathlib.Path(cls.tmp_fs).read_bytes()).hexdigest()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._td.cleanup()

    def test_build_knowledge_idempotent_83_30_zero_spoilers_and_ja_guardrails(self):
        build_knowledge.compile_knowledge(
            out_lore_path=self.tmp_lore,
            out_fewshot_path=self.tmp_fs,
        )
        sha_lore_2 = hashlib.sha256(pathlib.Path(self.tmp_lore).read_bytes()).hexdigest()
        sha_fs_2 = hashlib.sha256(pathlib.Path(self.tmp_fs).read_bytes()).hexdigest()
        self.assertEqual(self.sha_lore_1, sha_lore_2)
        self.assertEqual(self.sha_fs_1, sha_fs_2)

        # Read-only source documents must remain untouched
        self.assertEqual(
            hashlib.sha256(pathlib.Path(build_knowledge.SRC_04_PATH).read_bytes()).hexdigest(),
            SRC_04_SHA256,
        )
        self.assertEqual(
            hashlib.sha256(pathlib.Path(build_knowledge.SRC_05_PATH).read_bytes()).hexdigest(),
            SRC_05_SHA256,
        )

        # If on-disk compiled artifacts exist, they must be byte-identical to deterministic compile
        if os.path.isfile(build_knowledge.OUT_LORE_PATH):
            disk_lore_sha = hashlib.sha256(
                pathlib.Path(build_knowledge.OUT_LORE_PATH).read_bytes()
            ).hexdigest()
            self.assertEqual(disk_lore_sha, self.sha_lore_1)
        if os.path.isfile(build_knowledge.OUT_FEWSHOT_PATH):
            disk_fs_sha = hashlib.sha256(
                pathlib.Path(build_knowledge.OUT_FEWSHOT_PATH).read_bytes()
            ).hexdigest()
            self.assertEqual(disk_fs_sha, self.sha_fs_1)

        lore_data = json.loads(pathlib.Path(self.tmp_lore).read_text(encoding="utf-8"))
        self.assertEqual(
            lore_data["counts"],
            {"entity": 16, "habit": 34, "world": 3, "scene": 30, "total": 83},
        )
        chunks = lore_data["chunks"]
        self.assertEqual(len(chunks), 83)
        self.assertEqual(
            dict(collections.Counter(c["kind"] for c in chunks)),
            {"entity": 16, "habit": 34, "world": 3, "scene": 30},
        )

        seen_ids: set[str] = set()
        for chunk in chunks:
            cid = chunk["id"]
            self.assertNotIn(cid, seen_ids)
            seen_ids.add(cid)
            self.assertTrue(chunk["canon_summary"].strip())
            self.assertTrue(chunk["anti_ooc_guard"].strip())
            self.assertIs(chunk["golden_window_safe"], True)
            for field_text in (
                chunk["title"],
                chunk["canon_summary"],
                chunk["anti_ooc_guard"],
                " ".join(chunk.get("aliases", [])),
                " ".join(chunk.get("keywords", [])),
            ):
                self.assertIsNone(
                    SPOILER_RE.search(field_text),
                    f"Vol 16-17 spoiler leaked in {cid}: {field_text}",
                )

        fs_data = json.loads(pathlib.Path(self.tmp_fs).read_text(encoding="utf-8"))
        self.assertEqual(fs_data["count"], 30)
        samples = fs_data["samples"]
        self.assertEqual([s["id"] for s in samples], [f"FS-{i:02d}" for i in range(1, 31)])
        for sample in samples:
            segs, err = llm_client.parse_and_validate_segments(sample["assistant_json"], max_segments=6)
            self.assertEqual(err, "", f"{sample['id']} validation failed: {err}")
            assert segs is not None
            for seg in segs:
                if seg["lang"] == "ja":
                    ja = seg["ja"]
                    for bad in BAD_JA_WORDS:
                        self.assertNotIn(bad, ja, f"{sample['id']} hit forbidden {bad!r}: {ja}")
                    self.assertIsNone(ARCHAIC_GAII_RE.search(ja), f"{sample['id']}: {ja}")
                    self.assertIsNone(BARE_BOKU_RE.search(ja), f"{sample['id']}: {ja}")
                    ja.encode("cp932")

    def test_estimate_tokens_consistency_across_modules(self):
        for sample in ("", "hello world", "爆裂魔法エクスプロージョン！", "混合 text 123 中文。"):
            self.assertEqual(
                rag_retriever.estimate_tokens(sample),
                memory_store.estimate_tokens(sample),
            )
        self.assertEqual(rag_retriever.estimate_tokens(""), 0)

    def test_rag_alias_normalization_dual_entity_carryover_and_small_talk_zero_noise(self):
        retriever = rag_retriever.MeguminRagRetriever(
            lore_path=self.tmp_lore,
            fewshot_path=self.tmp_fs,
        )
        self.assertTrue(retriever.available)

        # Dual same-kind entity recall & cross-translation aliases
        alias_cases = [
            ("悠悠和豆之助平时怎么相处？", {"entity:yunyun", "entity:chomusuke"}),
            ("讲讲沃芭克以前救你的故事吧", {"entity:wolbach"}),
            ("拉拉蒂娜平时在队里负责什么？", {"entity:darkness"}),
            ("听说王都有个银发盗贼团很出名？", {"entity:chris"}),
            ("惠惠盗贼团当年都有哪些成员？", {"entity:thief_band"}),
            ("红魔村的阿露和布丁老师怎么样？", {"entity:crimson_classmates"}),
        ]
        for query, expected_ids in alias_cases:
            res = retriever.retrieve(query, recent_turns=[])
            self.assertIsInstance(res, rag_retriever.RagResult)
            hit_ids = {c["id"] for c in res.lore_chunks}
            self.assertTrue(
                expected_ids <= hit_ids,
                f"Query {query!r} expected {expected_ids}, got {hit_ids}",
            )
            self.assertEqual(res.format_context_block(), res.context_block)
            self.assertTrue(res.format_context_block().strip())

        # 1-turn decayed pronoun carryover
        recent_wolbach = [
            {
                "user": "跟我讲讲沃芭克吧",
                "segments": [
                    {
                        "ja": "ウォルバクは恩師です。",
                        "zh": "沃尔巴克是我的启蒙恩师。",
                        "emotion": "neutral",
                        "lang": "ja",
                    }
                ],
            }
        ]
        res_carry = retriever.retrieve("那她后来怎么样了？", recent_turns=recent_wolbach)
        self.assertIn("entity:wolbach", {c["id"] for c in res_carry.lore_chunks})
        self.assertTrue(res_carry.format_context_block().strip())

        # Pure small-talk & compound acknowledgements -> 0-token empty RagResult even after heavy turn
        for ack in ("嗯嗯", "哈哈", "收到谢谢", "嗯嗯，收到谢谢！", "ok"):
            res_ack = retriever.retrieve(ack, recent_turns=recent_wolbach)
            self.assertIsInstance(res_ack, rag_retriever.RagResult)
            self.assertEqual(res_ack.format_context_block(), "")
            self.assertEqual(res_ack.estimated_tokens, 0)
            self.assertEqual(res_ack.lore_chunks, [])

    def test_chat_retrieval_preserves_facts_independent_of_performance(self):
        ret = rag_retriever.MeguminRagRetriever(lore_path=self.tmp_lore, fewshot_path=self.tmp_fs)
        message = "芸芸和沃尔巴克有什么关系？"
        earlier = [{"user": "…", "segments": [{"emotion": "excited"}]}]
        original = ret.retrieve(message, facts_only=True)
        self.assertTrue({"entity:yunyun", "entity:wolbach"} <= set(original.trace["selected_lore_ids"]))
        self.assertEqual(original.context_block, ret.retrieve(message, earlier, facts_only=True).context_block)
        for budget in (1, 200, 750):
            for query in (message, "没力气了，陪我安静发呆吧", "大家看我放爆裂魔法！"):
                with self.subTest(budget=budget, query=query):
                    result = ret.retrieve(query, earlier, token_budget=budget, facts_only=True)
                    self.assertLessEqual(rag_retriever.estimate_tokens(result.context_block), budget)
                    self.assertFalse(result.guards or result.fewshot_samples)
                    for card in result.lore_chunks:
                        self.assertNotEqual(card["kind"], "scene")
                        self.assertIn(card["canon_summary"], result.context_block)
                        if card.get("anti_ooc_guard"):
                            self.assertNotIn(card["anti_ooc_guard"], result.context_block)

    def test_rag_cooldown_forbidden_quotes_and_token_budget_caps(self):
        retriever = rag_retriever.MeguminRagRetriever(
            lore_path=self.tmp_lore,
            fewshot_path=self.tmp_fs,
        )

        # 2-turn excited cooldown gate (recent 1 or 2 turns triggers; 3 turns ago expires)
        excited_turn = {
            "user": "来一发爆裂魔法",
            "segments": [
                {"ja": "エクスプロージョン！", "zh": "Explosion！", "emotion": "excited", "lang": "ja"}
            ],
        }
        calm_turn = {
            "user": "散步",
            "segments": [
                {"ja": "のんびり歩きましょう。", "zh": "慢慢散步吧。", "emotion": "neutral", "lang": "ja"}
            ],
        }

        res_cool1 = retriever.retrieve("再来一发爆裂魔法咏唱", recent_turns=[excited_turn], token_budget=750)
        self.assertTrue(res_cool1.cooldown_active)
        blk_cool = res_cool1.format_context_block()
        self.assertTrue(any(k in blk_cool for k in ("红眼冷却", '严禁输出 "excited"', "proud")))
        self.assertLessEqual(res_cool1.estimated_tokens, 750)
        self.assertLessEqual(rag_retriever.estimate_tokens(blk_cool), 750)

        res_cool2 = retriever.retrieve(
            "今天再去荒野放爆裂吧", recent_turns=[excited_turn, calm_turn], token_budget=750
        )
        self.assertTrue(res_cool2.cooldown_active)

        res_expired = retriever.retrieve(
            "今天再去荒野放爆裂吧", recent_turns=[excited_turn, calm_turn, calm_turn], token_budget=750
        )
        self.assertFalse(res_expired.cooldown_active)

        # Vanir & fireworks/gunpowder anti-omniscient forbidden_quotes guard
        vanir_blk = retriever.retrieve(
            "听说巴尼尔私下夸过爆裂魔法能消灭他？", recent_turns=[]
        ).format_context_block()
        self.assertIn("严禁", vanir_blk)
        self.assertIn("消灭吾辈", vanir_blk)

        fw_blk = retriever.retrieve(
            "爆裂魔法不就是塞了火药的大号烟花吗？", recent_turns=[]
        ).format_context_block()
        self.assertTrue(fw_blk.strip())
        self.assertTrue(any(k in fw_blk for k in ("严禁", "消灭吾辈", "旁门左道")))

        # Hard token budget caps at default 750 and tight 260
        heavy_q = "讲讲芸芸、沃尔巴克、惠惠盗贼团、爱丽丝、巴尼尔、点仔以及月底没钱用折价券买芒果省钱的事"
        res_750 = retriever.retrieve(heavy_q, recent_turns=[], token_budget=750)
        res_260 = retriever.retrieve(heavy_q, recent_turns=[], token_budget=260)
        blk_750 = res_750.format_context_block()
        blk_260 = res_260.format_context_block()
        self.assertGreater(rag_retriever.estimate_tokens(blk_750), 0)
        self.assertLessEqual(rag_retriever.estimate_tokens(blk_750), 750)
        self.assertLessEqual(res_750.estimated_tokens, 750)
        self.assertGreater(rag_retriever.estimate_tokens(blk_260), 0)
        self.assertLessEqual(rag_retriever.estimate_tokens(blk_260), 260)
        self.assertLessEqual(res_260.estimated_tokens, 260)

    def test_rag_missing_corrupt_silent_degradation_and_mtime_hot_reload(self):
        with tempfile.TemporaryDirectory() as td:
            missing_lore = os.path.join(td, "missing_lore.json")
            missing_fs = os.path.join(td, "missing_fs.json")
            r_missing = rag_retriever.MeguminRagRetriever(
                lore_path=missing_lore,
                fewshot_path=missing_fs,
            )
            self.assertFalse(r_missing.available)
            res_m = r_missing.retrieve("沃尔巴克", recent_turns=[])
            self.assertIsInstance(res_m, rag_retriever.RagResult)
            self.assertEqual(res_m.format_context_block(), "")

            corrupt_path = os.path.join(td, "corrupt.json")
            pathlib.Path(corrupt_path).write_text("{broken-json", encoding="utf-8")
            r_corrupt = rag_retriever.MeguminRagRetriever(
                lore_path=corrupt_path,
                fewshot_path=corrupt_path,
            )
            self.assertFalse(r_corrupt.available)
            res_c = r_corrupt.retrieve("沃尔巴克", recent_turns=[])
            self.assertIsInstance(res_c, rag_retriever.RagResult)
            self.assertEqual(res_c.format_context_block(), "")

            # Hot-populate missing paths -> retriever auto-recovers via (mtime_ns, size) snapshot reload
            pathlib.Path(missing_lore).write_bytes(pathlib.Path(self.tmp_lore).read_bytes())
            pathlib.Path(missing_fs).write_bytes(pathlib.Path(self.tmp_fs).read_bytes())
            res_hot = r_missing.retrieve("沃芭克", recent_turns=[])
            self.assertTrue(r_missing.available)
            self.assertIn("entity:wolbach", {c["id"] for c in res_hot.lore_chunks})

    def test_server_rag_toggle_inject_modes_and_corrupt_degradation(self):
        stub = _SimpleOpenAIStub()
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with tempfile.TemporaryDirectory() as td:
                env_file = os.path.join(td, "rag_srv.env")
                pathlib.Path(env_file).write_text("", encoding="utf-8")
                db_file = os.path.join(td, "rag_srv.sqlite3")
                bad_json = os.path.join(td, "bad.json")
                pathlib.Path(bad_json).write_text("{corrupt", encoding="utf-8")

                env_patch = {
                    "LLM_ENV_FILE": env_file,
                    "LLM_MEMORY_BACKEND": "sqlite",
                    "LLM_MEMORY_DB_PATH": db_file,
                    "LLM_PROVIDER": "openai_compatible",
                    "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
                    "DEEPSEEK_API_KEY": "sk-" + "k" * 22,
                }
                with mock.patch.dict(os.environ, env_patch, clear=False):
                    srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
                    srv.rag_retriever = rag_retriever.MeguminRagRetriever(
                        lore_path=self.tmp_lore,
                        fewshot_path=self.tmp_fs,
                    )
                    th = threading.Thread(target=srv.serve_forever, daemon=True)
                    th.start()
                    port = srv.server_address[1]
                    try:
                        def send_fresh(msg: str) -> list[dict]:
                            del_req = urllib.request.Request(
                                f"http://127.0.0.1:{port}/api/chat/history?scope=all",
                                method="DELETE",
                            )
                            with direct.open(del_req, timeout=5) as dr:
                                self.assertEqual(dr.status, 200)
                            req = urllib.request.Request(
                                f"http://127.0.0.1:{port}/api/chat",
                                data=json.dumps({"message": msg}).encode("utf-8"),
                                headers={"Content-Type": "application/json"},
                                method="POST",
                            )
                            with direct.open(req, timeout=10) as r:
                                self.assertEqual(r.status, 200)
                            self.assertTrue(srv.wait_for_extractions(2.0))
                            return stub.captured[-1]["messages"]

                        # LLM_RAG_ENABLED=0 -> zero L2 injection
                        os.environ["LLM_RAG_ENABLED"] = "0"
                        msgs_off = send_fresh("讲讲沃尔巴克和惠惠盗贼团")
                        # A tool-enabled turn also has a system block for access and privacy.
                        # Require that it contains only the live guidance, never RAG material.
                        expected_context = []
                        if stub.captured[-1].get("tools"):
                            expected_context.append({
                                "role": "system", "content": server._AGENT_BRAIN_MOD._NATIVE_TOOL_GUIDANCE_BLOCK,
                            })
                        self.assertEqual(msgs_off[0]["role"], "system")
                        self.assertEqual(msgs_off[1:-1], expected_context)
                        self.assertEqual(msgs_off[-1]["role"], "user")
                        base_l0 = msgs_off[0]["content"]

                        # trailing_system -> messages[0] byte-identical to base_l0 across topics
                        os.environ["LLM_RAG_ENABLED"] = "1"
                        os.environ["LLM_RAG_INJECT_MODE"] = "trailing_system"
                        msgs_t1 = send_fresh("讲讲沃尔巴克当年教爆裂魔法的往事")
                        msgs_t2 = send_fresh("惠惠盗贼团和银发盗贼团有什么区别？")
                        self.assertEqual(msgs_t1[0]["content"], base_l0)
                        self.assertEqual(msgs_t2[0]["content"], base_l0)
                        self.assertEqual(msgs_t1[-2]["role"], "system")
                        self.assertIn("ウォルバク", msgs_t1[-2]["content"])
                        facts = srv.rag_retriever.retrieve(
                            "讲讲沃尔巴克当年教爆裂魔法的往事", facts_only=True
                        )
                        self.assertIn(facts.context_block, msgs_t1[-2]["content"])
                        self.assertTrue(facts.context_block)
                        self.assertNotIn('"segments"', msgs_t1[-2]["content"])

                        # merge_system -> single system message starting with base_l0
                        os.environ["LLM_RAG_INJECT_MODE"] = "merge_system"
                        msgs_merge = send_fresh("讲讲沃尔巴克和惠惠盗贼团")
                        sys_msgs = [m for m in msgs_merge if m["role"] == "system"]
                        self.assertEqual(len(sys_msgs), 1)
                        self.assertTrue(sys_msgs[0]["content"].startswith(base_l0))
                        self.assertGreater(len(sys_msgs[0]["content"]), len(base_l0))

                        # Corrupt retriever -> silent degradation, chat succeeds cleanly
                        srv.rag_retriever = rag_retriever.MeguminRagRetriever(
                            lore_path=bad_json,
                            fewshot_path=bad_json,
                        )
                        os.environ["LLM_RAG_INJECT_MODE"] = "trailing_system"
                        msgs_deg = send_fresh("讲讲沃尔巴克")
                        self.assertEqual(msgs_deg[0], msgs_off[0])
                        self.assertEqual(msgs_deg[1:-1], expected_context)
                        self.assertEqual(msgs_deg[-1], {"role": "user", "content": "讲讲沃尔巴克"})
                    finally:
                        srv.shutdown()
                        srv.server_close()
                        th.join(timeout=2.0)
        finally:
            stub.close()


if __name__ == "__main__":
    unittest.main()
