"""Pure-stdlib offline tests for Task 2 L1 SQLite memory, async extraction, APIs, and 404 security.

100% Python standard library (compatible with Python 3.12 and 3.14).
All tests run in isolated temporary directories with dynamic fake keys and NEVER
touch workspace `.env` or production `Megumin_Live2D_Studio/data/memory.sqlite3`.
"""

from __future__ import annotations

import contextlib
import json
import os
import pathlib
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import memory_store
import server


class _ControllableLLMStub:
    """Loopback OpenAI-compatible stub supporting ok, fallback, and slow barrier modes."""

    def __init__(self):
        self.mode = "ok"
        self.captured: list[dict] = []
        self.slow_entered = threading.Event()
        self.slow_release = threading.Event()
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                parent.captured.append(json.loads(raw.decode("utf-8")) if raw else {})
                if parent.mode == "slow":
                    parent.slow_entered.set()
                    parent.slow_release.wait(timeout=4.0)
                if parent.mode == "fallback":
                    content = "NOT_VALID_JSON_TEXT"
                else:
                    content = json.dumps(
                        {
                            "segments": [
                                {
                                    "ja": "しっかり覚えましたよ。",
                                    "zh": "我已经牢牢记住啦。",
                                    "emotion": "happy",
                                    "lang": "ja",
                                }
                            ]
                        },
                        ensure_ascii=False,
                    )
                body = json.dumps(
                    {
                        "id": f"mem-stub-{len(parent.captured)}",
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
        self.slow_release.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)


class TestTask2MemoryStoreAndExtractor(unittest.TestCase):
    def test_base_memory_store_polymorphic_l1_and_lang_persistence(self):
        store = memory_store.MemoryStore(max_turns=10)
        t1 = store.append_turn(
            "混合测试",
            [
                {"ja": "日本語です。", "zh": "这是日语。", "emotion": "neutral", "lang": "ja"},
                {"ja": "", "zh": "这是中文。", "emotion": "happy", "lang": "zh"},
            ],
        )
        ctx = store.get_context_messages()
        assistant_obj = json.loads(ctx[1]["content"])
        self.assertEqual([s["lang"] for s in assistant_obj["segments"]], ["ja", "zh"])

        store.upsert_fact("user:address_name", "内存模式搭档", category="address_name", salience=1.5)
        store.upsert_fact("user:voice_lang", "zh", category="voice_lang", salience=1.6)
        store.record_explosion_score(92, "内存打分")

        snap = store.get_profile_snapshot().to_dict()
        self.assertEqual(snap["backend"], "memory")
        self.assertIs(snap["degraded"], False)
        self.assertEqual(snap["default_voice_lang"], "zh")
        self.assertLessEqual(snap["l1_token_estimate"], 350)

        l1_default = store.get_long_term_context(token_budget=350)
        self.assertIn("内存模式搭档", l1_default)
        self.assertIn("92", l1_default)
        self.assertIn("偏好惠惠直接用中文语音", l1_default)

        # Immediate switch-back to Japanese suppresses stale zh preference in current turn
        l1_ja = store.get_long_term_context(token_budget=350, current_user_msg="好啦，换回日语跟我说吧")
        self.assertNotIn("偏好惠惠直接用中文语音", l1_ja)
        self.assertIn('"lang": "ja"', l1_ja)

        # scope="session" keeps L1 & monotonic _turn_seq
        res_sess = store.clear_by_scope("session")
        self.assertEqual(res_sess["scope"], "session")
        self.assertEqual(res_sess["turn_count"], 0)
        self.assertEqual(res_sess["cleared_facts"], 0)
        t2 = store.append_turn(
            "下一轮",
            [{"ja": "次です。", "zh": "下一轮。", "emotion": "neutral", "lang": "ja"}],
        )
        self.assertGreater(t2["turn_index"], t1["turn_index"])
        self.assertIn("内存模式搭档", store.get_long_term_context(token_budget=350))

        # scope="all" clears turns + facts + scores and bumps clear_generation
        gen_before = store.get_clear_generation()
        res_all = store.clear_by_scope("all")
        self.assertEqual(res_all["scope"], "all")
        self.assertEqual(res_all["turn_count"], 0)
        self.assertGreater(res_all["cleared_facts"], 0)
        self.assertGreater(res_all["cleared_scores"], 0)
        self.assertGreater(store.get_clear_generation(), gen_before)
        self.assertEqual(store.get_long_term_context(token_budget=350), "")
        store.close()

    def test_extract_memory_updates_address_secrets_preferences_scores_and_lang(self):
        # 1) Unquoted trailing particle stripping + preference + zh voice + explosion score
        upd = memory_store.extract_memory_updates(
            "以后叫我红魔观测者吧，顺便记住我深夜爱喝热可可，我每天晚上十一点睡觉，我下周有重要答辩，接下来请默认用中文陪我聊，今天这发爆裂魔法给你打98分",
            source_turn_id=7,
        )
        facts_by_key = {f["fact_key"]: f for f in upd["facts"]}
        self.assertEqual(facts_by_key["user:address_name"]["fact_value"], "红魔观测者")
        self.assertEqual(facts_by_key["user:voice_lang"]["fact_value"], "zh")
        self.assertTrue(any("热可可" in f["fact_value"] for f in upd["facts"] if f["category"] == "preference"))
        self.assertTrue(any("睡觉" in f["fact_value"] for f in upd["facts"] if f["category"] == "schedule"))
        self.assertTrue(any("答辩" in f["fact_value"] for f in upd["facts"] if f["category"] == "milestone"))
        self.assertEqual([s["score"] for s in upd["explosion_scores"]], [98])

        # 2) Symmetrical 4 quote types preserve inner value (no truncation to '为')
        for phrase, expected in (
            ("以后称呼我为「观测者」", "观测者"),
            ("你可以叫我“爆裂师”", "爆裂师"),
            ('直接叫我"星尘"', "星尘"),
            ("平时叫我'小队顾问'", "小队顾问"),
        ):
            u_q = memory_store.extract_memory_updates(phrase)
            addrs = [f["fact_value"] for f in u_q["facts"] if f["fact_key"] == "user:address_name"]
            self.assertEqual(addrs, [expected], f"Failed on {phrase!r}")

        # 3) Blacklisted address names rejected
        for bad_addr in ("以后叫我笨蛋", "以后叫我和真", "以后叫我什么吧"):
            u_bad = memory_store.extract_memory_updates(bad_addr)
            self.assertFalse(any(f["fact_key"] == "user:address_name" for f in u_bad["facts"]))

        # 4) Secret-like strings must NEVER be extracted into L1 memory
        fake_sk = "sk-" + "m" * 22
        fake_bearer = "Bearer " + "tok_" + "z" * 16
        ds_kv = "DEEPSEEK_" + "API_KEY=secret_tok_8899"
        for secret_msg in (
            f"以后叫我{fake_sk}吧，我喜欢{fake_sk}",
            f"记住我喜欢{fake_bearer}，爆裂魔法打99分",
            f"记住我喜欢{ds_kv}",
        ):
            u_sec = memory_store.extract_memory_updates(secret_msg)
            dumped = json.dumps(u_sec, ensure_ascii=False)
            self.assertNotIn(fake_sk, dumped)
            self.assertNotIn("tok_" + "z" * 16, dumped)
            self.assertNotIn("secret_tok_8899", dumped)

        # 5) Previous turn excited segment allows explosion score without repeating keyword
        u_prev_exc = memory_store.extract_memory_updates(
            "这发给你打95分！",
            prev_segments=[{"ja": "エクスプロージョン！", "zh": "Explosion！", "emotion": "excited", "lang": "ja"}],
        )
        self.assertEqual([s["score"] for s in u_prev_exc["explosion_scores"]], [95])

        # 6) Switch back to Japanese intent (including when both appear, later wins)
        u_ja = memory_store.extract_memory_updates("刚才用中文聊过了，现在请换回日语吧")
        v_langs = [f["fact_value"] for f in u_ja["facts"] if f["fact_key"] == "user:voice_lang"]
        self.assertEqual(v_langs, ["ja"])

    def test_sqlite_wal_chronological_restart_concurrency_monotonic_and_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)

            # 1) Chronological ASC restart recovery (12 sequential turns -> exact latest 3..12)
            order_db = td_p / "order.sqlite3"
            s1 = memory_store.SQLiteMemoryStore(db_path=str(order_db), max_turns=10)
            with contextlib.closing(sqlite3.connect(str(order_db))) as conn:
                self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")

            for i in range(1, 13):
                lang = "zh" if i % 2 == 0 else "ja"
                ja = "" if lang == "zh" else f"順番{i}です。"
                s1.append_turn(
                    f"seq-user-{i}",
                    [{"ja": ja, "zh": f"第{i}轮。", "emotion": "happy", "lang": lang}],
                )
            # Monotonic source_turn_id guard: newer turn_id=10 cannot be overwritten by older turn_id=4
            s1.upsert_fact("user:address_name", "新称呼", category="address_name", salience=1.5, source_turn_id=10)
            s1.upsert_fact("user:address_name", "旧称呼", category="address_name", salience=1.5, source_turn_id=4)
            s1.close()

            s2 = memory_store.SQLiteMemoryStore(db_path=str(order_db), max_turns=10)
            ctx = s2.get_context_messages()
            self.assertEqual(len(ctx), 20)
            users = [m["content"] for m in ctx if m["role"] == "user"]
            self.assertEqual(users, [f"seq-user-{i}" for i in range(3, 13)])
            hist = s2.get_history()
            self.assertEqual([t["segments"][0]["lang"] for t in hist], ["ja", "zh"] * 5)
            snap_order = s2.get_profile_snapshot().to_dict()
            addrs = [f["fact_value"] for f in snap_order["facts"] if f["fact_key"] == "user:address_name"]
            self.assertEqual(addrs, ["新称呼"])
            s2.close()

            # 2) Concurrent multi-thread WAL writes + L1 <= 350 token cap
            conc_db = td_p / "sub" / "concurrent.sqlite3"
            sc1 = memory_store.SQLiteMemoryStore(db_path=str(conc_db), max_turns=10)
            errors: list[BaseException] = []

            def write_turns(tid: int):
                try:
                    for k in range(3):
                        idx = tid * 3 + k + 1
                        lang = "zh" if idx % 2 == 0 else "ja"
                        ja_txt = "" if lang == "zh" else f"台詞{idx}です。"
                        sc1.append_turn(
                            f"conc-user-{idx}",
                            [{"ja": ja_txt, "zh": f"并发第{idx}轮。", "emotion": "happy", "lang": lang}],
                        )
                except BaseException as exc:
                    errors.append(exc)

            def write_facts():
                try:
                    for i in range(18):
                        sc1.upsert_fact(
                            f"pref:item_{i}",
                            f"长期偏好条目_{i}_热可可与烤土豆",
                            category="preference",
                            salience=0.3 + (i % 5) * 0.15,
                        )
                    sc1.upsert_fact("user:address_name", "爆裂品评搭档", category="address_name", salience=1.5)
                    sc1.upsert_fact("user:voice_lang", "zh", category="voice_lang", salience=1.6)
                    sc1.record_explosion_score(95, "荒野夕阳")
                    sc1.record_explosion_score(98, "无咏唱余波")
                except BaseException as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=write_turns, args=(t,)) for t in range(4)]
            threads.append(threading.Thread(target=write_facts))
            for th in threads:
                th.start()
            for th in threads:
                th.join(timeout=10.0)
            self.assertEqual(errors, [])
            self.assertEqual(len(sc1), 10)
            sc1.close()

            sc2 = memory_store.SQLiteMemoryStore(db_path=str(conc_db), max_turns=10)
            self.assertEqual(len(sc2), 10)
            hist2 = sc2.get_history()
            self.assertEqual(
                [t["turn_index"] for t in hist2],
                sorted(t["turn_index"] for t in hist2),
            )
            langs = {
                seg["lang"]
                for m in sc2.get_context_messages()
                if m["role"] == "assistant"
                for seg in json.loads(m["content"])["segments"]
            }
            self.assertEqual(langs, {"ja", "zh"})
            l1_blk = sc2.get_long_term_context(token_budget=350)
            self.assertIn("爆裂品评搭档", l1_blk)
            self.assertIn("98", l1_blk)
            self.assertLessEqual(memory_store.estimate_tokens(l1_blk), 350)
            sc2.close()

            # 3) Unwritable path & corrupt DB file graceful fallback to in-memory
            blocker = td_p / "not_a_dir"
            blocker.write_text("file", encoding="utf-8")
            s_unwritable = memory_store.SQLiteMemoryStore(
                db_path=str(blocker / "nested" / "db.sqlite3"), max_turns=10
            )
            s_unwritable.append_turn(
                "hi", [{"ja": "はい。", "zh": "好。", "emotion": "neutral", "lang": "ja"}]
            )
            s_unwritable.upsert_fact("user:address_name", "降级搭档", category="address_name", salience=1.5)
            snap_u = s_unwritable.get_profile_snapshot()
            self.assertTrue(snap_u.degraded)
            self.assertEqual(snap_u.backend, "sqlite_degraded_memory")
            self.assertEqual(len(s_unwritable), 1)
            s_unwritable.close()

            corrupt_db = td_p / "corrupt.sqlite3"
            corrupt_db.write_bytes(b"THIS_IS_CORRUPT_NOT_SQLITE3_HEADER")
            s_corrupt = memory_store.SQLiteMemoryStore(db_path=str(corrupt_db), max_turns=10)
            s_corrupt.append_turn(
                "hi2", [{"ja": "はい。", "zh": "好。", "emotion": "neutral", "lang": "ja"}]
            )
            snap_c = s_corrupt.get_profile_snapshot()
            self.assertTrue(snap_c.degraded)
            self.assertEqual(snap_c.backend, "sqlite_degraded_memory")
            self.assertEqual(len(s_corrupt), 1)
            s_corrupt.close()

            # 4) SQLite ":memory:" works cleanly
            s_inmem = memory_store.SQLiteMemoryStore(db_path=":memory:", max_turns=5)
            s_inmem.append_turn(
                "m1", [{"ja": "はい。", "zh": "好。", "emotion": "neutral", "lang": "ja"}]
            )
            self.assertEqual(len(s_inmem), 1)
            self.assertFalse(s_inmem.get_profile_snapshot().degraded)
            s_inmem.close()


class TestTask2ServerAsyncL1ApisAndSecurity(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.td_path = pathlib.Path(self._td.name)
        self.env_file = str(self.td_path / "srv.env")
        pathlib.Path(self.env_file).write_text("", encoding="utf-8")
        self.db_file = str(self.td_path / "srv_memory.sqlite3")
        self._direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self) -> None:
        self._td.cleanup()

    def _req_json(self, port: int, method: str, path: str, payload=None) -> tuple[int, dict]:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}", data=data, headers=headers, method=method
        )
        try:
            with self._direct.open(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_async_l1_extraction_race_guards_profile_scoped_delete_and_404_whitelist(self):
        stub = _ControllableLLMStub()
        env_patch = {
            "LLM_ENV_FILE": self.env_file,
            "LLM_MEMORY_BACKEND": "sqlite",
            "LLM_MEMORY_DB_PATH": self.db_file,
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
            "DEEPSEEK_API_KEY": "sk-" + "p" * 22,
            "LLM_RAG_ENABLED": "0",
        }
        with mock.patch.dict(os.environ, env_patch, clear=False):
            srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            port = srv.server_address[1]
            try:
                # (A) Async non-blocking L1 extraction + zero extra LLM calls + next-turn L1 recall
                calls_before = len(stub.captured)
                st, r_ok = self._req_json(
                    port,
                    "POST",
                    "/api/chat",
                    {
                        "message": "以后叫我红魔观测者吧，我喜欢喝热可可，接下来请默认用中文陪我聊，今天这发爆裂魔法给你打98分"
                    },
                )
                self.assertEqual(st, 200)
                self.assertTrue(r_ok["ok"])
                self.assertFalse(r_ok["fallback"])
                self.assertEqual(len(stub.captured), calls_before + 1)
                self.assertTrue(srv.wait_for_extractions(2.0))

                st_p, prof = self._req_json(port, "GET", "/api/memory/profile")
                self.assertEqual(st_p, 200)
                self.assertEqual(prof["backend"], "sqlite")
                self.assertEqual(prof["default_voice_lang"], "zh")
                self.assertLessEqual(prof["l1_token_estimate"], 350)
                addr_vals = [f["fact_value"] for f in prof["facts"] if f["fact_key"] == "user:address_name"]
                self.assertEqual(addr_vals, ["红魔观测者"])
                self.assertIn(98, [s["score"] for s in prof["explosion_scores"]])
                self.assertIn("热可可", json.dumps(prof, ensure_ascii=False))

                # Next turn injects persisted L1 & zh preference
                self._req_json(port, "POST", "/api/chat", {"message": "今晚喝点什么好呢？"})
                self.assertTrue(srv.wait_for_extractions(2.0))
                ctx_follow = json.dumps(stub.captured[-1]["messages"], ensure_ascii=False)
                self.assertIn("热可可", ctx_follow)
                self.assertIn("中文", ctx_follow)

                # Switch-back to Japanese immediately suppresses stale zh preference in current turn
                self._req_json(port, "POST", "/api/chat", {"message": "好啦，换回日语跟我说吧"})
                self.assertTrue(srv.wait_for_extractions(2.0))
                ctx_ja = "\n".join(m["content"] for m in stub.captured[-1]["messages"][1:])
                self.assertNotIn("偏好惠惠直接用中文语音", ctx_ja)
                self.assertIn('"lang": "ja"', ctx_ja)
                self.assertEqual(self._req_json(port, "GET", "/api/memory/profile")[1]["default_voice_lang"], "ja")

                # (B) fallback: true -> skips short-term window & L1 extraction
                turns_before_fb = len(srv.memory_store)
                stub.mode = "fallback"
                st_fb, r_fb = self._req_json(
                    port,
                    "POST",
                    "/api/chat",
                    {"message": "记住我最喜欢吃毒蘑菇，今天爆裂魔法给你打11分"},
                )
                self.assertEqual(st_fb, 200)
                self.assertTrue(r_fb["fallback"])
                self.assertTrue(srv.wait_for_extractions(2.0))
                self.assertEqual(len(srv.memory_store), turns_before_fb)
                prof_fb_obj = self._req_json(port, "GET", "/api/memory/profile")[1]
                self.assertNotIn("毒蘑菇", json.dumps(prof_fb_obj["facts"], ensure_ascii=False))
                self.assertNotIn(11, [s["score"] for s in prof_fb_obj["explosion_scores"]])

                # (C) Scoped DELETE: default == session (keeps L1 & monotonic seq), invalid -> 400
                st_d0, d0 = self._req_json(port, "DELETE", "/api/chat/history")
                self.assertEqual(st_d0, 200)
                self.assertEqual(d0["scope"], "session")
                self.assertEqual(d0["turn_count"], 0)
                self.assertIn("热可可", json.dumps(self._req_json(port, "GET", "/api/memory/profile")[1], ensure_ascii=False))

                st_bad, d_bad = self._req_json(port, "DELETE", "/api/chat/history?scope=invalid")
                self.assertEqual(st_bad, 400)
                self.assertEqual(d_bad["error_code"], "INVALID_SCOPE")

                st_dall, d_all = self._req_json(port, "DELETE", "/api/chat/history?scope=all")
                self.assertEqual(st_dall, 200)
                self.assertEqual(d_all["scope"], "all")
                self.assertNotIn("热可可", json.dumps(self._req_json(port, "GET", "/api/memory/profile")[1], ensure_ascii=False))

                # (D) Client TCP disconnect mid-flight -> zero short-term & L1 write
                stub.mode = "slow"
                stub.slow_entered.clear()
                stub.slow_release.clear()
                raw_sock = socket.create_connection(("127.0.0.1", port), timeout=5.0)
                body_disc = json.dumps({"message": "记住我喜欢断连脏数据，爆裂魔法打22分"}).encode("utf-8")
                raw_sock.sendall(
                    (
                        f"POST /api/chat HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                        f"Content-Type: application/json\r\nContent-Length: {len(body_disc)}\r\n"
                        f"Connection: close\r\n\r\n"
                    ).encode("utf-8")
                    + body_disc
                )
                self.assertTrue(stub.slow_entered.wait(timeout=2.0))
                raw_sock.close()
                time.sleep(0.05)
                stub.slow_release.set()
                self.assertTrue(srv.wait_for_extractions(2.0))
                self.assertEqual(len(srv.memory_store), 0)
                self.assertNotIn("断连脏数据", json.dumps(self._req_json(port, "GET", "/api/memory/profile")[1], ensure_ascii=False))

                # (E) chat_epoch preemption by DELETE mid-flight -> zero write
                stub.slow_entered.clear()
                stub.slow_release.clear()
                preempt_holder: list[tuple[int, dict]] = []

                def run_preempted():
                    preempt_holder.append(
                        self._req_json(
                            port,
                            "POST",
                            "/api/chat",
                            {"message": "记住我喜欢被抢占脏数据，爆裂魔法打33分"},
                        )
                    )

                t_pre = threading.Thread(target=run_preempted, daemon=True)
                t_pre.start()
                self.assertTrue(stub.slow_entered.wait(timeout=2.0))
                st_pre_del, _ = self._req_json(port, "DELETE", "/api/chat/history?scope=session")
                self.assertEqual(st_pre_del, 200)
                stub.slow_release.set()
                t_pre.join(timeout=3.0)
                self.assertTrue(srv.wait_for_extractions(2.0))
                self.assertEqual(len(srv.memory_store), 0)
                self.assertNotIn("被抢占脏数据", json.dumps(self._req_json(port, "GET", "/api/memory/profile")[1], ensure_ascii=False))

                # (F) scope=all clear-generation race guard during async lock-free extraction
                stub.mode = "ok"
                hook_entered = threading.Event()
                hook_release = threading.Event()
                orig_extract = memory_store.extract_memory_updates
                paused = {"done": False}

                def delayed_extract(*args, **kwargs):
                    out = orig_extract(*args, **kwargs)
                    if not paused["done"]:
                        paused["done"] = True
                        hook_entered.set()
                        hook_release.wait(timeout=3.0)
                    return out

                with mock.patch.object(memory_store, "extract_memory_updates", side_effect=delayed_extract):
                    st_race, _ = self._req_json(
                        port,
                        "POST",
                        "/api/chat",
                        {"message": "记住我喜欢旧世代脏数据，今天爆裂魔法给你打77分"},
                    )
                    self.assertEqual(st_race, 200)
                    self.assertTrue(hook_entered.wait(timeout=2.0))
                    st_clear, clear_res = self._req_json(port, "DELETE", "/api/chat/history?scope=all")
                    self.assertEqual(st_clear, 200)
                    self.assertEqual(clear_res["scope"], "all")
                    hook_release.set()
                    self.assertTrue(srv.wait_for_extractions(2.0))

                self.assertEqual(len(srv.memory_store), 0)
                prof_after_obj = self._req_json(port, "GET", "/api/memory/profile")[1]
                self.assertEqual(prof_after_obj["facts"], [])
                self.assertEqual(prof_after_obj["explosion_scores"], [])
                self.assertNotIn("旧世代脏数据", json.dumps(prof_after_obj, ensure_ascii=False))

                # (G) Static whitelist 404 probes via raw TCP socket (no client-side path normalization)
                forbidden_targets = (
                    "/data/memory.sqlite3",
                    "/data/memory.sqlite3-wal",
                    "/data/memory.sqlite3-shm",
                    "/data/knowledge/lore_chunks.json",
                    "/data/knowledge/fewshot_bank.json",
                    "/%64ata/memory.sqlite3",
                    "/%64ata/knowledge/lore_chunks.json",
                    "//data/knowledge/lore_chunks.json",
                    "/DATA/knowledge/lore_chunks.json",
                    "/js/../data/memory.sqlite3",
                    "/js/../data/knowledge/lore_chunks.json",
                    "/js/%2e%2e/data/knowledge/lore_chunks.json",
                    "/js/%2e%2e/config/llm_config.json",
                    "//config/llm_config.json",
                    "/CONFIG/llm_config.json",
                    "/Models/../Megumin_Live2D_Studio/config/llm_config.json",
                    "/scripts/build_knowledge.py",
                    "/config/llm_config.json",
                    "/prompts/persona.txt",
                    "/.env",
                    "/.env.example",
                    "/server.py",
                )
                for target in forbidden_targets:
                    with socket.create_connection(("127.0.0.1", port), timeout=5.0) as sock:
                        raw_req = (
                            f"GET {target} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
                        ).encode("utf-8")
                        sock.sendall(raw_req)
                        head = sock.recv(512).decode("latin1", errors="replace").splitlines()[0]
                        code = int(head.split()[1])
                        self.assertEqual(code, 404, f"Expected 404 for {target}, got {head}")
            finally:
                srv.shutdown()
                srv.server_close()
                th.join(timeout=2.0)
                stub.close()

    def test_ensure_qwen_worker_strips_secret_env_vars_from_child(self):
        fake_env = {
            "DEEPSEEK_API_KEY": "sk-" + "s" * 22,
            "LLM_API_KEY": "sk-" + "t" * 22,
            "OPENAI_API_KEY": "sk-" + "u" * 22,
            "LLM_ENV_FILE": self.env_file,
        }
        captured_popen_kwargs: dict = {}

        class _FakeProc:
            pid = 99999

        def fake_popen(cmd, **kwargs):
            captured_popen_kwargs.update(kwargs)
            return _FakeProc()

        saved_state = dict(server.WORKER_STATE)
        try:
            with (
                mock.patch.dict(os.environ, fake_env, clear=False),
                mock.patch.object(server, "STUDIO_DIR", str(self.td_path)),
                mock.patch.object(server, "fetch_health", return_value={"reachable": False}),
                mock.patch.object(server.subprocess, "Popen", side_effect=fake_popen),
            ):
                server.ensure_qwen_worker(18769, preload=False)
                log_fp = server.WORKER_STATE.get("log_fp")
                if log_fp is not None:
                    log_fp.close()
        finally:
            server.WORKER_STATE.clear()
            server.WORKER_STATE.update(saved_state)

        child_env = captured_popen_kwargs.get("env")
        self.assertIsInstance(child_env, dict)
        for stripped in ("DEEPSEEK_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY", "LLM_ENV_FILE"):
            self.assertNotIn(stripped, child_env)
        self.assertEqual(child_env.get("QWEN_PORT"), "18769")
        self.assertEqual(child_env.get("PRELOAD"), "0")


if __name__ == "__main__":
    unittest.main()
