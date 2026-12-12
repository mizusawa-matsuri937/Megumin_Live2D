"""Pure-stdlib offline tests for Task 2 L0 persona, bilingual protocol, config, and mock cleanup.

100% Python standard library (compatible with Python 3.12 and 3.14).
All fake API keys are constructed dynamically, and all file/env tests run in
isolated temporary directories without touching workspace `.env` or production SQLite.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import llm_client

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
BAD_JA_CHAR_RE = re.compile(r"[()（）\[\]【】*＊<>_~〜♪☆♡^/\\A-Za-z]")
STAGE_BRACKET_RE = re.compile(
    r"[（(][^）)]*[）)]|\[[^\]]*\]|【[^】]*】|[＊*][^＊*]*[＊*]"
)
ZH_ASCII_WORD_RE = re.compile(r"[A-Za-z]{2,}")


class _LocalOpenAIStub:
    """Loopback OpenAI-compatible HTTP stub for deterministic offline client tests."""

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
                        "id": f"t2-stub-{idx}",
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


class TestTask2ConfigAndRedaction(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.env_file = os.path.join(self._td.name, "isolated.env")
        pathlib.Path(self.env_file).write_text("", encoding="utf-8")

    def tearDown(self) -> None:
        self._td.cleanup()

    def test_config_json_and_env_example_task2_defaults(self):
        cfg_json = json.loads(
            pathlib.Path(llm_client.DEFAULT_LLM_CONFIG_PATH).read_text(encoding="utf-8")
        )
        self.assertIs(cfg_json["rag_enabled"], True)
        self.assertEqual(cfg_json["rag_inject_mode"], "trailing_system")
        self.assertEqual(cfg_json["rag_token_budget"], 750)
        self.assertEqual(cfg_json["memory_backend"], "sqlite")
        self.assertEqual(cfg_json["memory_db_path"], "data/memory.sqlite3")
        self.assertEqual(cfg_json["zh_max_chars_hint"], 85)

        env_ex = (pathlib.Path(STUDIO_DIR) / ".env.example").read_text(encoding="utf-8")
        active_kv = [
            ln.split("#", 1)[0].strip()
            for ln in env_ex.splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")
        ]
        self.assertIn("DEEPSEEK_API_KEY=", active_kv)
        for key in (
            "LLM_RAG_ENABLED",
            "LLM_RAG_INJECT_MODE",
            "LLM_RAG_TOKEN_BUDGET",
            "LLM_MEMORY_BACKEND",
            "LLM_MEMORY_DB_PATH",
            "LLM_ZH_MAX_CHARS_HINT",
        ):
            self.assertIn(key, env_ex)

    def test_coerce_bool_all_variants(self):
        for truthy in (True, 1, 2, "1", "true", "TRUE", " yes ", "On"):
            self.assertIs(llm_client._coerce_bool(truthy, default=False), True)
        for falsy in (False, 0, "0", "false", "FALSE", " no ", "Off"):
            self.assertIs(llm_client._coerce_bool(falsy, default=True), False)
        for unknown in ("maybe", "", None, []):
            self.assertIs(llm_client._coerce_bool(unknown, default=True), True)
            self.assertIs(llm_client._coerce_bool(unknown, default=False), False)

    def test_studio_dir_path_anchoring_and_runtime_overrides(self):
        rt_default = llm_client.load_runtime_config(env_file=self.env_file, environ={})
        self.assertTrue(os.path.isabs(rt_default.memory_db_path))
        self.assertEqual(
            rt_default.memory_db_path,
            os.path.abspath(os.path.join(STUDIO_DIR, "data", "memory.sqlite3")),
        )

        rt_rel = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={
                "LLM_RAG_ENABLED": "0",
                "LLM_RAG_INJECT_MODE": "merge_system",
                "LLM_RAG_TOKEN_BUDGET": "420",
                "LLM_MEMORY_BACKEND": "memory",
                "LLM_MEMORY_DB_PATH": "data/custom.sqlite3",
                "LLM_ZH_MAX_CHARS_HINT": "72",
            },
        )
        self.assertIs(rt_rel.rag_enabled, False)
        self.assertEqual(rt_rel.rag_inject_mode, "merge_system")
        self.assertEqual(rt_rel.rag_token_budget, 420)
        self.assertEqual(rt_rel.memory_backend, "memory")
        self.assertEqual(rt_rel.zh_max_chars_hint, 72)
        self.assertEqual(
            rt_rel.memory_db_path,
            os.path.abspath(os.path.join(STUDIO_DIR, "data", "custom.sqlite3")),
        )

        # Prefix Megumin_Live2D_Studio/ anchors cleanly inside STUDIO_DIR (no doubled folder)
        rt_prefixed = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"LLM_MEMORY_DB_PATH": "Megumin_Live2D_Studio/data/sub.sqlite3"},
        )
        self.assertEqual(
            rt_prefixed.memory_db_path,
            os.path.abspath(os.path.join(STUDIO_DIR, "data", "sub.sqlite3")),
        )

        # :memory: and absolute paths stay intact
        rt_mem = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"LLM_MEMORY_DB_PATH": ":memory:"},
        )
        self.assertEqual(rt_mem.memory_db_path, ":memory:")

        abs_db = os.path.join(self._td.name, "abs.sqlite3")
        rt_abs = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={
                "LLM_MEMORY_DB_PATH": abs_db,
                "LLM_RAG_INJECT_MODE": "invalid_mode",
                "LLM_MEMORY_BACKEND": "invalid_backend",
            },
        )
        self.assertEqual(rt_abs.memory_db_path, abs_db)
        self.assertEqual(rt_abs.rag_inject_mode, "trailing_system")
        self.assertEqual(rt_abs.memory_backend, "sqlite")

        pub = rt_rel.to_public_dict()
        self.assertEqual(pub["rag_enabled"], False)
        self.assertEqual(pub["rag_inject_mode"], "merge_system")
        self.assertEqual(pub["rag_token_budget"], 420)
        self.assertEqual(pub["memory_backend"], "memory")
        self.assertEqual(pub["zh_max_chars_hint"], 72)
        self.assertNotIn("api_key", pub)
        self.assertNotIn("memory_db_path", pub)

    def test_secret_redaction_covers_bearer_sk_and_key_value_pairs(self):
        fake_sk = "sk-" + "r" * 22
        fake_bearer = "tok_" + "b" * 18
        fake_custom = "custom_secret_val_9988"
        ds_key_name = "DEEPSEEK_" + "API_KEY"
        llm_key_name = "LLM_" + "API_KEY"
        raw = (
            f"Authorization: Bearer {fake_bearer}; "
            f"raw={fake_sk}; "
            f'{ds_key_name}="{fake_custom}"; '
            f"{llm_key_name}: tok_llm_12345; "
            f'api_key="tok_inline_67890" safe_marker=ok'
        )
        redacted = llm_client.redact_secrets(raw, extra_secret="explicit_extra_99")
        for leaked in (
            fake_sk,
            fake_bearer,
            fake_custom,
            "tok_llm_12345",
            "tok_inline_67890",
        ):
            self.assertNotIn(leaked, redacted)
        self.assertIn("[REDACTED]", redacted)
        self.assertIn("safe_marker=ok", redacted)

        extra_out = llm_client.redact_secrets("echo explicit_extra_99 done", extra_secret="explicit_extra_99")
        self.assertNotIn("explicit_extra_99", extra_out)
        self.assertIn("[REDACTED]", extra_out)

        # CJK-adjacent Bearer and KV secrets must also be redacted without eating trailing Chinese text
        cjk_raw = f"请看Bearer tok_cjk_12345，以及错误{ds_key_name}=cjk_secret_7788，正常结尾"
        cjk_redacted = llm_client.redact_secrets(cjk_raw)
        self.assertNotIn("tok_cjk_12345", cjk_redacted)
        self.assertNotIn("cjk_secret_7788", cjk_redacted)
        self.assertIn("[REDACTED]", cjk_redacted)
        self.assertIn("正常结尾", cjk_redacted)


class TestTask2PersonaAndBilingualProtocol(unittest.TestCase):
    def test_l0_persona_canon_anchors_and_bilingual_examples(self):
        persona = pathlib.Path(llm_client.DEFAULT_PERSONA_PATH).read_text(encoding="utf-8")
        for anchor in (
            "爆炎",
            "16~17",
            "芸芸",
            "ウォルバク",
            "首領",
            "副首領",
            "银发盗贼团",
            "巴尼尔",
            "angry",
            "lang",
        ):
            self.assertIn(anchor, persona, f"Missing persona anchor: {anchor}")
        self.assertIsNotNone(re.search(r"eyeGlow\s*:\s*true", persona))

        examples = []
        for idx, raw_line in enumerate(persona.splitlines(), 1):
            s_line = raw_line.strip()
            if s_line.startswith("{") and '"segments"' in s_line:
                segs, err = llm_client.parse_and_validate_segments(s_line, max_segments=6)
                self.assertEqual(err, "", f"Invalid JSON example at L{idx}: {err}")
                assert segs is not None
                for seg in segs:
                    if seg["lang"] == "ja":
                        ja = seg["ja"]
                        self.assertGreaterEqual(len(ja), 30, f"L{idx} ja too short: {ja}")
                        self.assertLessEqual(len(ja), 95, f"L{idx} ja too long: {ja}")
                        self.assertIsNone(BAD_JA_CHAR_RE.search(ja), f"L{idx} bad char: {ja}")
                        for bad in BAD_JA_WORDS:
                            self.assertNotIn(bad, ja, f"L{idx} forbidden {bad!r}: {ja}")
                        self.assertIsNone(ARCHAIC_GAII_RE.search(ja), f"L{idx} archaic: {ja}")
                        self.assertIsNone(BARE_BOKU_RE.search(ja), f"L{idx} bare 僕: {ja}")
                        ja.encode("cp932")
                    else:
                        self.assertEqual(seg["lang"], "zh")
                        self.assertEqual(seg["ja"], "")
                        self.assertGreaterEqual(len(seg["zh"]), 1)
                        self.assertLessEqual(len(seg["zh"]), 85)
                        self.assertIsNone(STAGE_BRACKET_RE.search(seg["zh"]))
                examples.append(segs)

        self.assertGreaterEqual(len(examples), 3)
        covered_emotions = {s["emotion"] for ex in examples for s in ex}
        self.assertEqual(covered_emotions, set(llm_client.VALID_EMOTIONS))
        self.assertTrue(any(len(ex) == 1 for ex in examples))
        self.assertTrue(any(len(ex) >= 3 and len({s["emotion"] for s in ex}) == 1 for ex in examples))
        self.assertTrue(any(len(ex) == 5 and len({s["emotion"] for s in ex}) >= 4 for ex in examples))
        self.assertTrue(any(s["lang"] == "zh" for ex in examples for s in ex))

    def test_japanese_guardrail_regex_distinguishes_archaic_vs_modern_polite(self):
        for forbidden in ("見るがいいです！", "味わうがいいです", "覚悟するがいいです"):
            self.assertIsNotNone(ARCHAIC_GAII_RE.search(forbidden), forbidden)
        for allowed in (
            "考えた方がいいですね。",
            "休んだほうがいいですよ。",
            "今日は天気がいいですね。",
            "都合がいいです。",
            "仲がいいですよ。",
        ):
            self.assertIsNone(ARCHAIC_GAII_RE.search(allowed), allowed)

        self.assertIsNotNone(BARE_BOKU_RE.search("僕の名前はめぐみんです"))
        self.assertIsNone(BARE_BOKU_RE.search("魔王の下僕を倒します"))

    def test_bilingual_parsing_mixed_brackets_and_subtitle_gloss_preservation(self):
        # (A) <think> + code fence + default/invalid lang -> "ja", preserving mid-sentence (A) gloss in zh
        bt3 = "`" * 3
        raw_a = (
            "<think>plan</think>\n"
            f"{bt3}json\n"
            + json.dumps(
                {
                    "segments": [
                        {
                            "ja": "（杖を掲げて)一段目です。",
                            "zh": "(叉腰）第一段，我选（A）方案！[鼓掌]",
                            "emotion": "HAPPY",
                        },
                        {
                            "ja": "二段目です。",
                            "zh": "第二段。",
                            "emotion": "proud",
                            "lang": "en",
                        },
                        {
                            "ja": "三段目です。",
                            "zh": "第三段。",
                            "emotion": "neutral",
                            "lang": 123,
                        },
                    ]
                },
                ensure_ascii=False,
            )
            + f"\n{bt3}"
        )
        segs_a, err_a = llm_client.parse_and_validate_segments(raw_a)
        self.assertEqual(err_a, "")
        self.assertIsNotNone(segs_a)
        assert segs_a is not None
        self.assertEqual(len(segs_a), 3)
        self.assertEqual(segs_a[0]["ja"], "一段目です。")
        self.assertEqual(segs_a[0]["zh"], "第一段，我选（A）方案！")
        for seg in segs_a:
            self.assertEqual(set(seg.keys()), {"ja", "zh", "emotion", "lang"})
            self.assertEqual(seg["lang"], "ja")

        # (B) lang=="zh" allows empty ja and strips mixed brackets, notes, and emoji
        raw_b = json.dumps(
            {
                "segments": [
                    {
                        "ja": "",
                        "zh": "（叉腰)哼哼，用中文咏唱也没问题！(偷笑）[鼓掌]【得意】*闪光*＊点头＊♪☆~🔥",
                        "emotion": " PROUD ",
                        "lang": " ZH ",
                    }
                ]
            },
            ensure_ascii=False,
        )
        segs_b, err_b = llm_client.parse_and_validate_segments(raw_b)
        self.assertEqual(err_b, "")
        self.assertEqual(
            segs_b,
            [{"ja": "", "zh": "哼哼，用中文咏唱也没问题！", "emotion": "proud", "lang": "zh"}],
        )

        # (C) lang=="ja" with empty ja -> rejected
        segs_c, err_c = llm_client.parse_and_validate_segments(
            json.dumps({"segments": [{"ja": "", "zh": "缺日文", "emotion": "happy", "lang": "ja"}]})
        )
        self.assertIsNone(segs_c)
        self.assertTrue(err_c)

        # (D) lang=="zh" with bracket-only zh -> rejected
        segs_d, err_d = llm_client.parse_and_validate_segments(
            json.dumps(
                {"segments": [{"ja": "", "zh": "（仅动作)[沉默]♪  ", "emotion": "neutral", "lang": "zh"}]}
            )
        )
        self.assertIsNone(segs_d)
        self.assertTrue(err_d)

    def test_bilingual_retry_prompt_single_retry_and_fallback_four_keys(self):
        prompt = llm_client.build_retry_correction_prompt(6)
        self.assertIn("lang", prompt)
        self.assertIn("zh", prompt)
        self.assertIn("ja", prompt)

        replies = [
            # Attempt 1: empty ja with lang='ja' -> triggers retry
            json.dumps(
                {"segments": [{"ja": "", "zh": "忘了标zh", "emotion": "happy", "lang": "ja"}]},
                ensure_ascii=False,
            ),
            # Attempt 2: valid lang='zh'
            json.dumps(
                {"segments": [{"ja": "", "zh": "修正后用中文流畅回答啦。", "emotion": "happy", "lang": "zh"}]},
                ensure_ascii=False,
            ),
            # Double failure -> fallback must have 4 keys including lang='zh' (empty ja + Chinese fallback text)
            "plain text failure 1",
            "plain text failure 2",
        ]
        stub = _LocalOpenAIStub(lambda idx, _payload: replies[idx])
        with tempfile.TemporaryDirectory() as td:
            env_file = os.path.join(td, "retry.env")
            pathlib.Path(env_file).write_text("", encoding="utf-8")
            try:
                cfg = llm_client.load_runtime_config(
                    environ={
                        "LLM_ENV_FILE": env_file,
                        "LLM_PROVIDER": "openai_compatible",
                        "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
                        "DEEPSEEK_API_KEY": "sk-" + "c" * 22,
                    }
                )
                client = llm_client.StatelessLLMClient()

                res_ok = client.chat("请用中文回答", config=cfg)
                self.assertTrue(res_ok.retried)
                self.assertFalse(res_ok.fallback)
                self.assertEqual(
                    res_ok.segments,
                    [{"ja": "", "zh": "修正后用中文流畅回答啦。", "emotion": "happy", "lang": "zh"}],
                )
                self.assertIn("lang", stub.captured[1]["messages"][-1]["content"])

                res_fb = client.chat("触发降级", config=cfg)
                self.assertTrue(res_fb.retried)
                self.assertTrue(res_fb.fallback)
                self.assertEqual(len(res_fb.segments), 1)
                self.assertEqual(set(res_fb.segments[0].keys()), {"ja", "zh", "emotion", "lang"})
                self.assertEqual(res_fb.segments[0]["lang"], "zh")
                self.assertEqual(res_fb.segments[0]["ja"], "")
            finally:
                stub.close()

    def test_mock_priority_mixed_before_zh_before_ja_and_canon_cleanup(self):
        # 1) Mixed branch takes highest priority even when Chinese keywords appear
        mix = llm_client.generate_mock_segments("来一段中日混语双语混测，顺便用中文聊")
        self.assertGreaterEqual(len(mix), 2)
        self.assertEqual(mix[0]["lang"], "ja")
        self.assertTrue(mix[0]["ja"])
        self.assertEqual(mix[1]["lang"], "zh")
        self.assertEqual(mix[1]["ja"], "")

        # 2) Chinese branch precedes legacy '陪' and '爆裂' Japanese branches
        for zh_msg in (
            "惠惠，请用中文跟我聊天",
            "惠惠，接下来请用中文陪我聊聊爆裂魔法吧",
            "接下来用普通话和我说吧",
        ):
            zh_segs = llm_client.generate_mock_segments(zh_msg)
            self.assertGreaterEqual(len(zh_segs), 1)
            for seg in zh_segs:
                self.assertEqual(seg["lang"], "zh")
                self.assertEqual(seg["ja"], "")
                self.assertGreaterEqual(len(seg["zh"]), 1)
                self.assertLessEqual(len(seg["zh"]), 85)
                self.assertIsNone(STAGE_BRACKET_RE.search(seg["zh"]))
                self.assertIsNone(ZH_ASCII_WORD_RE.search(seg["zh"]))

        # 3) Legacy teased & default greeting branches cleaned
        teased = llm_client.generate_mock_segments("笨蛋惠惠")
        self.assertEqual([s["emotion"] for s in teased], ["angry", "shy"])
        self.assertTrue(all("べ、別に" not in s["ja"] for s in teased))

        greet = llm_client.generate_mock_segments("你好呀")
        self.assertEqual([s["emotion"] for s in greet], ["happy", "proud"])
        self.assertNotIn("excited", [s["emotion"] for s in greet])

    def test_dynamic_context_trailing_system_vs_merge_system_and_hot_reload(self):
        stub = _LocalOpenAIStub(
            lambda _idx, _payload: json.dumps(
                {"segments": [{"ja": "承知いたしました。", "zh": "明白了。", "emotion": "happy", "lang": "ja"}]},
                ensure_ascii=False,
            )
        )
        with tempfile.TemporaryDirectory() as td:
            env_file = os.path.join(td, "ctx.env")
            pathlib.Path(env_file).write_text("", encoding="utf-8")
            persona_copy = os.path.join(td, "persona_copy.txt")
            shutil.copyfile(llm_client.DEFAULT_PERSONA_PATH, persona_copy)
            try:
                client = llm_client.StatelessLLMClient(persona_path=persona_copy)
                base_env = {
                    "LLM_ENV_FILE": env_file,
                    "LLM_PROVIDER": "openai_compatible",
                    "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
                    "DEEPSEEK_API_KEY": "sk-" + "d" * 22,
                }
                history = [
                    {"role": "user", "content": "上轮问题"},
                    {
                        "role": "assistant",
                        "content": json.dumps(
                            {"segments": [{"ja": "はい。", "zh": "好。", "emotion": "neutral", "lang": "ja"}]},
                            ensure_ascii=False,
                        ),
                    },
                ]

                # trailing_system with empty dynamic_context -> no extra system message
                cfg_trail = llm_client.load_runtime_config(
                    environ={**base_env, "LLM_RAG_INJECT_MODE": "trailing_system"}
                )
                client.chat("寒暄", context_messages=history, config=cfg_trail, dynamic_context="")
                m_empty = stub.captured[-1]["messages"]
                self.assertEqual([m["role"] for m in m_empty], ["system", "user", "assistant", "user"])
                l0_prefix = m_empty[0]["content"]

                # trailing_system with non-empty dynamic_context -> messages[0] byte-identical, dynamic right before user
                client.chat(
                    "聊沃尔巴克",
                    context_messages=history,
                    config=cfg_trail,
                    dynamic_context="[动态参考] ウォルバク",
                )
                m_trail = stub.captured[-1]["messages"]
                self.assertEqual(m_trail[0]["content"], l0_prefix)
                self.assertEqual(
                    [m["role"] for m in m_trail],
                    ["system", "user", "assistant", "system", "user"],
                )
                self.assertIn("ウォルバク", m_trail[-2]["content"])

                # merge_system -> single system message starting with L0 + header + dynamic_context
                cfg_merge = llm_client.load_runtime_config(
                    environ={**base_env, "LLM_RAG_INJECT_MODE": "merge_system"}
                )
                client.chat(
                    "聊沃尔巴克",
                    context_messages=history,
                    config=cfg_merge,
                    dynamic_context="[动态参考] ウォルバク",
                )
                m_merge = stub.captured[-1]["messages"]
                self.assertEqual([m["role"] for m in m_merge], ["system", "user", "assistant", "user"])
                self.assertTrue(m_merge[0]["content"].startswith(l0_prefix))
                self.assertIn(llm_client.DYNAMIC_CONTEXT_MERGE_HEADER, m_merge[0]["content"])
                self.assertIn("ウォルバク", m_merge[0]["content"])

                # Hot reload temp persona copy without restarting client
                with open(persona_copy, "a", encoding="utf-8") as f:
                    f.write("\n# HOT_RELOAD_UNIT_PROBE\n")
                client.chat("热加载验证", config=cfg_trail)
                self.assertIn("HOT_RELOAD_UNIT_PROBE", stub.captured[-1]["messages"][0]["content"])
            finally:
                stub.close()


if __name__ == "__main__":
    unittest.main()
