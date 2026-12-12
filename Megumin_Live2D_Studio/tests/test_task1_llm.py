"""Pure-stdlib unit and integration tests for Task 1 LLM backend (T1-02 & T1-03).

All fake API keys are constructed dynamically (e.g. "sk-" + "a" * 24) to avoid
false positives in static secret scanning, and all tests isolate .env access via
temporary LLM_ENV_FILE paths so workspace Megumin_Live2D_Studio/.env is untouched.
"""

from __future__ import annotations

import io
import json
import os
import pathlib
import re
import socket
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

import llm_client
import server
from memory_store import MemoryStore

DUMMY_KEY = "sk-" + "a" * 24
DUMMY_DOTENV_KEY = "sk-" + "b" * 24
BRACKET_SCAN_RE = re.compile(r"[（(\[【*＊].*?[）)\]】*＊]")


class _QueuedOpenAIStub:
    """Reusable loopback OpenAI-compatible HTTP stub with clean server_close()."""

    def __init__(self, handler_fn):
        self.captured: list[dict] = []
        self.paths: list[str] = []
        self.auth_headers: list[str] = []
        self.user_agents: list[str] = []
        self._handler_fn = handler_fn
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
                parent.paths.append(self.path)
                parent.auth_headers.append(self.headers.get("Authorization", ""))
                parent.user_agents.append(self.headers.get("User-Agent", ""))
                status, body_bytes, content_type = parent._handler_fn(
                    idx, self.path, payload, self.headers
                )
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body_bytes)))
                self.end_headers()
                self.wfile.write(body_bytes)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)


def _ok_openai_reply(content: str, reply_id: str = "chatcmpl-test") -> tuple[int, bytes, str]:
    body = json.dumps(
        {
            "id": reply_id,
            "choices": [{"message": {"role": "assistant", "content": content}}],
        },
        ensure_ascii=False,
    ).encode("utf-8")
    return 200, body, "application/json; charset=utf-8"


class TestDotenvAndConfig(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", suffix=".env", delete=False
        )
        self._tmp.close()
        self.env_file = self._tmp.name

    def tearDown(self) -> None:
        try:
            os.unlink(self.env_file)
        except OSError:
            pass

    def test_dotenv_parsing_bom_export_quotes_inline_comments_no_environ_mutation(self):
        pathlib.Path(self.env_file).write_text(
            "\ufeff# comment line\n"
            "\n"
            "MALFORMED_LINE_WITHOUT_EQUALS\n"
            f'export LLM_API_KEY="{DUMMY_DOTENV_KEY}" # inline comment\n'
            "LLM_MODEL='custom-model' # single quoted comment\n"
            "LLM_BASE_URL=http://127.0.0.1:19999/v1 # unquoted comment\n",
            encoding="utf-8",
        )
        before_env = dict(os.environ)
        isolated_env = {"LLM_ENV_FILE": self.env_file}
        cfg = llm_client.load_runtime_config(environ=isolated_env)

        self.assertEqual(os.environ, before_env)
        self.assertTrue(cfg.api_key_configured)
        self.assertEqual(cfg.api_key, DUMMY_DOTENV_KEY)
        self.assertEqual(cfg.model, "custom-model")
        self.assertEqual(cfg.base_url, "http://127.0.0.1:19999/v1")
        self.assertEqual(cfg.endpoint, "http://127.0.0.1:19999/v1/chat/completions")
        self.assertEqual(cfg.max_tokens, 2048)
        self.assertEqual(cfg.max_segments, 6)
        self.assertEqual(cfg.ja_max_chars_hint, 100)

        public = cfg.to_public_dict()
        self.assertTrue(public["api_key_configured"])
        self.assertEqual(public["max_tokens"], 2048)
        self.assertEqual(public["max_segments"], 6)
        self.assertEqual(public["ja_max_chars_hint"], 100)
        self.assertNotIn("api_key", public)
        self.assertNotIn(DUMMY_DOTENV_KEY, json.dumps(public))

        cfg_seg_override = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"LLM_MAX_SEGMENTS": "5"},
        )
        self.assertEqual(cfg_seg_override.max_segments, 5)
        self.assertIn("1~5", llm_client.build_retry_correction_prompt(5))
        self.assertIn("1~6", llm_client.RETRY_CORRECTION_PROMPT)

    def test_placeholder_keys_rejected_and_key_precedence(self):
        for placeholder in ("", "sk-your-api-key-here", "sk-xxx", "your-api-key-here", "CHANGE_ME"):
            pathlib.Path(self.env_file).write_text(
                f"DEEPSEEK_API_KEY={placeholder}\n", encoding="utf-8"
            )
            cfg = llm_client.load_runtime_config(
                environ={"LLM_ENV_FILE": self.env_file, "DEEPSEEK_API_KEY": placeholder}
            )
            self.assertFalse(cfg.api_key_configured, f"Placeholder accepted: {placeholder!r}")

        # Precedence: os.environ DEEPSEEK > os.environ LLM_API_KEY > dotenv DEEPSEEK > dotenv LLM_API_KEY
        pathlib.Path(self.env_file).write_text(
            f"DEEPSEEK_API_KEY={DUMMY_DOTENV_KEY}\n", encoding="utf-8"
        )
        cfg_env = llm_client.load_runtime_config(
            environ={"LLM_ENV_FILE": self.env_file, "LLM_API_KEY": DUMMY_KEY}
        )
        self.assertEqual(cfg_env.api_key, DUMMY_KEY)

    def test_base_url_three_branch_normalization_and_scheme_whitelist(self):
        self.assertEqual(
            llm_client.normalize_chat_completions_url("http://127.0.0.1:19000"),
            "http://127.0.0.1:19000/v1/chat/completions",
        )
        self.assertEqual(
            llm_client.normalize_chat_completions_url("http://127.0.0.1:19000/v1"),
            "http://127.0.0.1:19000/v1/chat/completions",
        )
        self.assertEqual(
            llm_client.normalize_chat_completions_url("http://127.0.0.1:19000/v1/"),
            "http://127.0.0.1:19000/v1/chat/completions",
        )
        self.assertEqual(
            llm_client.normalize_chat_completions_url("http://127.0.0.1:19000/v1beta/openai/"),
            "http://127.0.0.1:19000/v1beta/openai/chat/completions",
        )
        self.assertEqual(
            llm_client.normalize_chat_completions_url(
                "https://api.deepseek.com/v1/chat/completions"
            ),
            "https://api.deepseek.com/v1/chat/completions",
        )

        for bad_url in ("file:///etc/passwd", "ftp://example.com/v1", "not-a-url", ""):
            with self.assertRaises(ValueError):
                llm_client.normalize_chat_completions_url(bad_url)

    def test_secret_redaction(self):
        raw = f"Authorization: Bearer {DUMMY_KEY} raw={DUMMY_DOTENV_KEY} task-123"
        redacted = llm_client.redact_secrets(raw, extra_secret=DUMMY_KEY)
        self.assertNotIn(DUMMY_KEY, redacted)
        self.assertNotIn(DUMMY_DOTENV_KEY, redacted)
        self.assertIn("[REDACTED]", redacted)
        self.assertIn("task-123", redacted)


class TestValidationAndMock(unittest.TestCase):
    def test_seven_step_validation_think_fence_slice_brackets_emotions(self):
        bt3 = "`" * 3
        raw = (
            "<think>internal reasoning</think>\n"
            f"{bt3}JSON\n"
            + json.dumps(
                {
                    "segments": [
                        {"ja": "（杖を掲げて）一段目！", "zh": "第一段！", "emotion": " PROUD "},
                        {"ja": "(微笑んで)*ふふ*二段目！", "zh": "第二段！", "emotion": "confused"},
                        {"ja": "[拍手]【高燃】＊わぁ＊三段目！", "zh": "第三段！", "emotion": None},
                        {"ja": "", "zh": 123, "emotion": "invalid"},  # 4th segment sliced away before checks!
                    ]
                },
                ensure_ascii=False,
            )
            + f"\n{bt3}\n"
        )
        segs, err = llm_client.parse_and_validate_segments(raw, max_segments=3)
        self.assertEqual(err, "")
        self.assertIsNotNone(segs)
        assert segs is not None
        self.assertEqual(len(segs), 3)
        self.assertEqual(segs[0], {"ja": "一段目！", "zh": "第一段！", "emotion": "proud", "lang": "ja"})
        self.assertEqual(segs[1], {"ja": "二段目！", "zh": "第二段！", "emotion": "neutral", "lang": "ja"})
        self.assertEqual(segs[2], {"ja": "三段目！", "zh": "第三段！", "emotion": "neutral", "lang": "ja"})
        for seg in segs:
            self.assertIsNone(BRACKET_SCAN_RE.search(seg["ja"]))

        # Default max_segments=6 truncates 7-segment reply cleanly to first 6
        seven_raw = json.dumps(
            {
                "segments": [
                    {
                        "ja": f"これはテスト用の長めの日本語セリフ第{i}段でございますよ！",
                        "zh": f"这是测试用的较长中文字幕第{i}段！",
                        "emotion": "happy" if i < 7 else "invalid",
                    }
                    for i in range(1, 8)
                ]
            },
            ensure_ascii=False,
        )
        segs_6, err_6 = llm_client.parse_and_validate_segments(seven_raw)
        self.assertEqual(err_6, "")
        self.assertIsNotNone(segs_6)
        assert segs_6 is not None
        self.assertEqual(len(segs_6), 6)

    def test_invalid_segments_rejected(self):
        # Bracket-only ja becomes empty after stripping
        segs, _ = llm_client.parse_and_validate_segments(
            json.dumps({"segments": [{"ja": "（杖を掲げて）  ", "zh": "举起法杖", "emotion": "proud"}]})
        )
        self.assertIsNone(segs)

        # Empty segments list
        segs, _ = llm_client.parse_and_validate_segments(json.dumps({"segments": []}))
        self.assertIsNone(segs)

        # Missing zh
        segs, _ = llm_client.parse_and_validate_segments(
            json.dumps({"segments": [{"ja": "こんにちは", "emotion": "happy"}]})
        )
        self.assertIsNone(segs)

    def test_deterministic_mock_provider(self):
        client = llm_client.StatelessLLMClient()
        cfg = llm_client.load_runtime_config(
            environ={"LLM_PROVIDER": "mock", "LLM_ENV_FILE": "/nonexistent-test-env"}
        )

        # 1) 5-segment dramatic multi-emotion progression ("爆裂" / "多段" / "五段")
        res_exp = client.chat("请来一段爆裂魔法！", config=cfg)
        self.assertFalse(res_exp.fallback)
        self.assertEqual(len(res_exp.segments), 5)
        self.assertEqual(
            [s["emotion"] for s in res_exp.segments],
            ["surprised", "angry", "proud", "excited", "shy"],
        )
        self.assertGreater(max(len(s["ja"]) for s in res_exp.segments), 40)

        res_multi = client.chat("给我多段回复", config=cfg)
        self.assertEqual(len(res_multi.segments), 5)

        # 2) Sustained single-emotion multi-segment companionship ("累" / "陪" / "单一")
        res_single = client.chat("今天好累，安静陪陪我", config=cfg)
        self.assertFalse(res_single.fallback)
        self.assertGreaterEqual(len(res_single.segments), 3)
        self.assertEqual(len({s["emotion"] for s in res_single.segments}), 1)
        self.assertEqual(res_single.segments[0]["emotion"], "happy")
        self.assertGreater(max(len(s["ja"]) for s in res_single.segments), 40)

        # 3) Concise 1-segment neutral reply ("明白" / "简短" / "收到")
        res_short = client.chat("简短明白", config=cfg)
        self.assertEqual(len(res_short.segments), 1)
        self.assertEqual(res_short.segments[0]["emotion"], "neutral")

        # 4) Teased 2-segment reply (cleaned of forbidden べ、別に) & default greeting (no excited red-eye)
        res_angry = client.chat("笨蛋惠惠", config=cfg)
        self.assertEqual(len(res_angry.segments), 2)
        self.assertEqual([s["emotion"] for s in res_angry.segments], ["angry", "shy"])
        self.assertTrue(all("べ、別に" not in s["ja"] for s in res_angry.segments))

        res_default = client.chat("你好呀", config=cfg)
        self.assertEqual(len(res_default.segments), 2)
        self.assertEqual([s["emotion"] for s in res_default.segments], ["happy", "proud"])
        self.assertNotIn("excited", [s["emotion"] for s in res_default.segments])

        for res in (res_exp, res_multi, res_single, res_short, res_angry, res_default):
            self.assertGreaterEqual(len(res.segments), 1)
            self.assertLessEqual(len(res.segments), 6)
            for seg in res.segments:
                self.assertEqual(seg["lang"], "ja")
                self.assertGreater(len(seg["ja"]), 0)
                self.assertLessEqual(len(seg["ja"]), 100)
                self.assertGreater(len(seg["zh"]), 0)
                self.assertIsNone(BRACKET_SCAN_RE.search(seg["ja"]))

    def test_persona_txt_contains_three_diverse_json_examples(self):
        persona = pathlib.Path(llm_client.DEFAULT_PERSONA_PATH).read_text(encoding="utf-8")
        self.assertIn("JSON", persona.upper())
        examples: list[list[dict[str, str]]] = []
        for raw_line in persona.splitlines():
            s_line = raw_line.strip()
            if s_line.startswith("{") and '"segments"' in s_line:
                segs, err = llm_client.parse_and_validate_segments(s_line, max_segments=6)
                self.assertEqual(err, "")
                assert segs is not None
                for seg in segs:
                    self.assertIn(seg["lang"], ("ja", "zh"))
                    if seg["lang"] == "zh":
                        self.assertEqual(seg["ja"], "")
                        self.assertGreaterEqual(len(seg["zh"]), 1)
                        self.assertLessEqual(len(seg["zh"]), 85)
                    else:
                        self.assertGreater(len(seg["ja"]), 0)
                        self.assertLessEqual(len(seg["ja"]), 100)
                        self.assertGreater(len(seg["zh"]), 0)
                examples.append(segs)
        self.assertGreaterEqual(len(examples), 3)
        self.assertTrue(any(len(ex) >= 3 and len({s["emotion"] for s in ex}) == 1 for ex in examples))
        self.assertTrue(any(len(ex) == 5 and len({s["emotion"] for s in ex}) >= 4 for ex in examples))
        self.assertTrue(any(len(ex) == 1 for ex in examples))
        self.assertTrue(any(s["lang"] == "zh" for ex in examples for s in ex))
        covered_emotions = {s["emotion"] for ex in examples for s in ex}
        self.assertEqual(covered_emotions, set(llm_client.VALID_EMOTIONS))


class TestMemoryStore(unittest.TestCase):
    def test_sliding_window_10_turns_canonical_json_and_clear(self):
        store = MemoryStore(max_turns=10)
        for i in range(1, 13):
            store.append_turn(
                f"user-{i}",
                [{"ja": f"台詞{i}", "zh": f"字幕{i}", "emotion": "happy"}],
            )
        self.assertEqual(len(store), 10)
        ctx = store.get_context_messages()
        self.assertEqual(len(ctx), 20)
        user_msgs = [m["content"] for m in ctx if m["role"] == "user"]
        self.assertEqual(user_msgs, [f"user-{i}" for i in range(3, 13)])

        for m in ctx:
            if m["role"] == "assistant":
                self.assertNotIn("```", m["content"])
                parsed = json.loads(m["content"])
                self.assertIn("segments", parsed)

        hist = store.get_history()
        self.assertEqual(len(hist), 10)
        cleared = store.clear()
        self.assertEqual(cleared, 10)
        self.assertEqual(len(store), 0)
        self.assertEqual(store.get_context_messages(), [])


class TestLLMClientIntegrationWithStub(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_env = tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", suffix=".env", delete=False
        )
        self._tmp_env.close()
        self.env_file = self._tmp_env.name
        self._stubs: list[_QueuedOpenAIStub] = []

    def tearDown(self) -> None:
        for s in self._stubs:
            s.close()
        try:
            os.unlink(self.env_file)
        except OSError:
            pass

    def _make_stub(self, fn) -> _QueuedOpenAIStub:
        s = _QueuedOpenAIStub(fn)
        self._stubs.append(s)
        return s

    def test_four_base_urls_response_format_and_timeout_passed(self):
        stub = self._make_stub(
            lambda idx, path, payload, hdrs: _ok_openai_reply(
                json.dumps(
                    {"segments": [{"ja": "我が名はめぐみん！", "zh": "吾名惠惠！", "emotion": "proud"}]},
                    ensure_ascii=False,
                )
            )
        )
        observed_timeouts: list[float] = []
        orig_open = urllib.request.OpenerDirector.open

        def spy_open(self_opener, fullurl, data=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT):
            url_s = fullurl.full_url if hasattr(fullurl, "full_url") else str(fullurl)
            if "/chat/completions" in url_s:
                observed_timeouts.append(timeout)
            return orig_open(self_opener, fullurl, data=data, timeout=timeout)

        client = llm_client.StatelessLLMClient()
        cases = [
            (f"http://127.0.0.1:{stub.port}", "/v1/chat/completions"),
            (f"http://127.0.0.1:{stub.port}/v1", "/v1/chat/completions"),
            (f"http://127.0.0.1:{stub.port}/v1/", "/v1/chat/completions"),
            (f"http://127.0.0.1:{stub.port}/v1beta/openai/", "/v1beta/openai/chat/completions"),
        ]
        with mock.patch.object(urllib.request.OpenerDirector, "open", spy_open):
            for base_url, expected_path in cases:
                cfg = llm_client.load_runtime_config(
                    environ={
                        "LLM_ENV_FILE": self.env_file,
                        "LLM_PROVIDER": "openai_compatible",
                        "LLM_BASE_URL": base_url,
                        "DEEPSEEK_API_KEY": DUMMY_KEY,
                    }
                )
                res = client.chat("你好", config=cfg)
                self.assertFalse(res.fallback)
                self.assertEqual(stub.paths[-1], expected_path)
                self.assertEqual(stub.captured[-1]["response_format"], {"type": "json_object"})
                self.assertEqual(stub.captured[-1]["max_tokens"], 2048)
                self.assertIn("json", stub.captured[-1]["messages"][0]["content"].lower())
                self.assertEqual(stub.auth_headers[-1], f"Bearer {DUMMY_KEY}")
                self.assertEqual(stub.user_agents[-1], llm_client.USER_AGENT)

        self.assertEqual(len(observed_timeouts), 4)
        self.assertTrue(all(float(t) == 30.0 for t in observed_timeouts))

    def test_retry_once_on_invalid_json_and_empty_choices_then_fallback(self):
        replies = [
            # Case A: invalid json -> valid json on retry
            _ok_openai_reply("NOT_JSON_AT_ALL"),
            _ok_openai_reply(
                json.dumps({"segments": [{"ja": "復活！", "zh": "恢复！", "emotion": "happy"}]})
            ),
            # Case B: empty choices twice -> fallback with non-empty placeholder in retry
            (200, json.dumps({"id": "e1", "choices": []}).encode("utf-8"), "application/json"),
            (200, json.dumps({"id": "e2", "choices": []}).encode("utf-8"), "application/json"),
            # Case C: non-json text twice -> fallback preserves cleaned text (<=240)
            _ok_openai_reply("唔……爆裂魔力稍微紊乱了 <img src=x onerror=\"window.__xss=1\">"),
            _ok_openai_reply("唔……爆裂魔力稍微紊乱了 <img src=x onerror=\"window.__xss=1\">"),
        ]
        stub = self._make_stub(lambda idx, *_: replies[idx])
        cfg = llm_client.load_runtime_config(
            environ={
                "LLM_ENV_FILE": self.env_file,
                "LLM_PROVIDER": "openai_compatible",
                "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
                "DEEPSEEK_API_KEY": DUMMY_KEY,
            }
        )
        client = llm_client.StatelessLLMClient()

        res_a = client.chat("retry recover", config=cfg)
        self.assertTrue(res_a.retried)
        self.assertFalse(res_a.fallback)
        self.assertEqual(res_a.segments[0]["zh"], "恢复！")

        res_b = client.chat("empty choices", config=cfg)
        self.assertTrue(res_b.retried)
        self.assertTrue(res_b.fallback)
        self.assertEqual(res_b.segments[0]["ja"], "")
        self.assertEqual(res_b.segments[0]["emotion"], "neutral")
        self.assertTrue(res_b.segments[0]["zh"].strip())
        # Retry assistant message must use non-empty placeholder "<empty response>" and dynamic 1~6 prompt
        self.assertEqual(stub.captured[3]["messages"][-2]["role"], "assistant")
        self.assertEqual(stub.captured[3]["messages"][-2]["content"], "<empty response>")
        self.assertIn("1~6", stub.captured[3]["messages"][-1]["content"])

        res_c = client.chat("double bad text", config=cfg)
        self.assertTrue(res_c.retried)
        self.assertTrue(res_c.fallback)
        self.assertEqual(res_c.segments[0]["ja"], "")
        self.assertIn("唔……爆裂魔力稍微紊乱了", res_c.segments[0]["zh"])
        self.assertEqual(len(stub.captured), 6)

    def test_zero_retry_on_timeout_http_error_and_non_json_outer_body(self):
        # 1) Timeout -> 504 UPSTREAM_TIMEOUT, 0 retries
        def slow_handler(idx, path, payload, hdrs):
            time.sleep(0.45)
            return _ok_openai_reply("{}")

        slow_stub = self._make_stub(slow_handler)
        client = llm_client.StatelessLLMClient()
        cfg_to = llm_client.load_runtime_config(
            environ={
                "LLM_ENV_FILE": self.env_file,
                "LLM_PROVIDER": "openai_compatible",
                "LLM_BASE_URL": f"http://127.0.0.1:{slow_stub.port}/v1",
                "DEEPSEEK_API_KEY": DUMMY_KEY,
                "LLM_TIMEOUT_S": "0.15",
            }
        )
        with self.assertRaises(llm_client.LLMClientError) as ctx_to:
            client.chat("timeout", config=cfg_to)
        self.assertEqual(ctx_to.exception.status_code, 504)
        self.assertEqual(ctx_to.exception.error_code, "UPSTREAM_TIMEOUT")
        self.assertEqual(len(slow_stub.captured), 1)

        # 2) HTTP 401 echoing secret -> 502 UPSTREAM_ERROR, redacted, 0 retries
        err_stub = self._make_stub(
            lambda idx, path, payload, hdrs: (
                401,
                json.dumps({"error": f"bad auth {hdrs.get('Authorization', '')}"}).encode("utf-8"),
                "application/json",
            )
        )
        cfg_401 = llm_client.load_runtime_config(
            environ={
                "LLM_ENV_FILE": self.env_file,
                "LLM_PROVIDER": "openai_compatible",
                "LLM_BASE_URL": f"http://127.0.0.1:{err_stub.port}/v1",
                "DEEPSEEK_API_KEY": DUMMY_KEY,
            }
        )
        with self.assertRaises(llm_client.LLMClientError) as ctx_401:
            client.chat("auth err", config=cfg_401)
        self.assertEqual(ctx_401.exception.status_code, 502)
        self.assertEqual(ctx_401.exception.error_code, "UPSTREAM_ERROR")
        self.assertNotIn(DUMMY_KEY, ctx_401.exception.detail)
        self.assertEqual(len(err_stub.captured), 1)

        # 3) HTTP 200 non-JSON outer HTML body -> 502 UPSTREAM_ERROR, 0 retries
        html_stub = self._make_stub(
            lambda idx, *_: (200, b"<html>502 gateway</html>", "text/html")
        )
        cfg_html = llm_client.load_runtime_config(
            environ={
                "LLM_ENV_FILE": self.env_file,
                "LLM_PROVIDER": "openai_compatible",
                "LLM_BASE_URL": f"http://127.0.0.1:{html_stub.port}/v1",
                "DEEPSEEK_API_KEY": DUMMY_KEY,
            }
        )
        with self.assertRaises(llm_client.LLMClientError) as ctx_html:
            client.chat("html outer", config=cfg_html)
        self.assertEqual(ctx_html.exception.status_code, 502)
        self.assertEqual(ctx_html.exception.error_code, "UPSTREAM_ERROR")
        self.assertEqual(len(html_stub.captured), 1)

    def test_persona_dynamic_reload_and_missing_json_guard(self):
        stub = self._make_stub(
            lambda idx, *_: _ok_openai_reply(
                json.dumps({"segments": [{"ja": "はい！", "zh": "好！", "emotion": "happy"}]})
            )
        )
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as tf:
            tf.write("初始惠惠人设，输出 JSON。")
            persona_file = tf.name
        try:
            client = llm_client.StatelessLLMClient(persona_path=persona_file)
            cfg = llm_client.load_runtime_config(
                environ={
                    "LLM_ENV_FILE": self.env_file,
                    "LLM_PROVIDER": "openai_compatible",
                    "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
                    "DEEPSEEK_API_KEY": DUMMY_KEY,
                }
            )
            client.chat("first", config=cfg)
            self.assertIn("初始惠惠人设", stub.captured[0]["messages"][0]["content"])

            pathlib.Path(persona_file).write_text("你是红魔族大魔法师惠惠，请用温柔可爱的语气陪伴用户。", encoding="utf-8")
            client.chat("second", config=cfg)
            sys_msg = stub.captured[1]["messages"][0]["content"]
            self.assertIn("红魔族大魔法师惠惠", sys_msg)
            self.assertIn("json", sys_msg.lower())
            # Disk file itself must remain unmodified
            self.assertNotIn("json", pathlib.Path(persona_file).read_text(encoding="utf-8").lower())
        finally:
            os.unlink(persona_file)

    def test_loopback_bypasses_proxy_while_external_uses_proxy(self):
        proxy_hits: list[str] = []
        loopback_hits: list[str] = []

        proxy_stub = self._make_stub(
            lambda idx, path, payload, hdrs: (
                proxy_hits.append(path)
                or _ok_openai_reply(
                    json.dumps({"segments": [{"ja": "外部！", "zh": "外部代理！", "emotion": "happy"}]})
                )
            )
        )
        local_stub = self._make_stub(
            lambda idx, path, payload, hdrs: (
                loopback_hits.append(path)
                or _ok_openai_reply(
                    json.dumps({"segments": [{"ja": "直結！", "zh": "回环直连！", "emotion": "proud"}]})
                )
            )
        )

        client = llm_client.StatelessLLMClient()
        proxy_url = f"http://127.0.0.1:{proxy_stub.port}"
        saved_opener = urllib.request._opener
        try:
            with mock.patch.dict(
                os.environ,
                {"HTTP_PROXY": proxy_url, "http_proxy": proxy_url},
                clear=False,
            ):
                os.environ.pop("NO_PROXY", None)
                os.environ.pop("no_proxy", None)
                urllib.request._opener = None

                # External host -> goes via system HTTP_PROXY
                cfg_ext = llm_client.load_runtime_config(
                    environ={
                        "LLM_ENV_FILE": self.env_file,
                        "LLM_PROVIDER": "openai_compatible",
                        "LLM_BASE_URL": "http://llm-upstream.example/v1",
                        "DEEPSEEK_API_KEY": DUMMY_KEY,
                    }
                )
                r_ext = client.chat("ext", config=cfg_ext)
                self.assertEqual(r_ext.segments[0]["emotion"], "happy")

                # Loopback host -> bypasses HTTP_PROXY
                cfg_loc = llm_client.load_runtime_config(
                    environ={
                        "LLM_ENV_FILE": self.env_file,
                        "LLM_PROVIDER": "openai_compatible",
                        "LLM_BASE_URL": f"http://127.0.0.1:{local_stub.port}/v1",
                        "DEEPSEEK_API_KEY": DUMMY_KEY,
                    }
                )
                r_loc = client.chat("loc", config=cfg_loc)
                self.assertEqual(r_loc.segments[0]["emotion"], "proud")
        finally:
            urllib.request._opener = saved_opener

        self.assertEqual(len(proxy_hits), 1)
        self.assertIn("llm-upstream.example", proxy_hits[0])
        self.assertEqual(len(loopback_hits), 1)


class TestStudioServerRoutes(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_env = tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", suffix=".env", delete=False
        )
        self._tmp_env.close()
        self.env_file = self._tmp_env.name
        self._stubs: list[_QueuedOpenAIStub] = []
        self._servers: list[tuple[ThreadingHTTPServer, threading.Thread]] = []
        self._direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._saved_worker_port = server.WORKER_STATE["port"]
        self._env_patcher = mock.patch.dict(
            os.environ,
            {"LLM_ENV_FILE": self.env_file, "LLM_MEMORY_BACKEND": "memory"},
            clear=False,
        )
        self._env_patcher.start()

    def tearDown(self) -> None:
        try:
            server.WORKER_STATE["port"] = self._saved_worker_port
            for srv, th in self._servers:
                srv.shutdown()
                srv.server_close()
                th.join(timeout=2.0)
            for s in self._stubs:
                s.close()
        finally:
            self._env_patcher.stop()
            try:
                os.unlink(self.env_file)
            except OSError:
                pass

    def _start_studio(self) -> tuple[server.StudioHTTPServer, int]:
        srv = server.StudioHTTPServer(("127.0.0.1", 0), server.StudioHandler)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        self._servers.append((srv, th))
        return srv, srv.server_address[1]

    def _make_stub(self, fn) -> _QueuedOpenAIStub:
        s = _QueuedOpenAIStub(fn)
        self._stubs.append(s)
        return s

    def _req(
        self,
        port: int,
        method: str,
        path: str,
        raw_body: bytes | None = None,
        json_body: object | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict, object]:
        req_headers = dict(headers or {})
        data = raw_body
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}",
            data=data,
            headers=req_headers,
            method=method,
        )
        try:
            with self._direct.open(req, timeout=10) as r:
                raw = r.read()
                resp_headers = dict(r.headers.items())
                return r.status, resp_headers, raw
        except urllib.error.HTTPError as e:
            raw = e.read()
            resp_headers = dict(e.headers.items())
            return e.code, resp_headers, raw

    def test_config_redaction_static_whitelist_and_legacy_routes(self):
        _, port = self._start_studio()
        env_patch = {
            "LLM_ENV_FILE": self.env_file,
            "LLM_PROVIDER": "openai_compatible",
            "DEEPSEEK_API_KEY": "",
            "LLM_API_KEY": "",
        }
        with mock.patch.dict(os.environ, env_patch, clear=False):
            st, _, raw = self._req(port, "GET", "/api/llm/config")
            self.assertEqual(st, 200)
            cfg = json.loads(raw.decode("utf-8"))
            self.assertTrue(cfg["ok"])
            self.assertFalse(cfg["api_key_configured"])
            self.assertNotIn("api_key", cfg)
            self.assertEqual(len(cfg["emotions"]), 8)

            # Update isolated temp .env -> immediate hot recognition without restart
            pathlib.Path(self.env_file).write_text(
                f"DEEPSEEK_API_KEY={DUMMY_DOTENV_KEY}\n", encoding="utf-8"
            )
            st2, _, raw2 = self._req(port, "GET", "/api/llm/config")
            self.assertEqual(st2, 200)
            self.assertNotIn(DUMMY_DOTENV_KEY, raw2.decode("utf-8"))
            cfg2 = json.loads(raw2.decode("utf-8"))
            self.assertTrue(cfg2["api_key_configured"])

        # Static whitelist must block config/, prompts/, .env, .env.example
        for forbidden_path in (
            "/config/llm_config.json",
            "/config/emotion_map.json",
            "/prompts/persona.txt",
            "/.env",
            "/.env.example",
            "/llm_client.py",
        ):
            st_f, _, _ = self._req(port, "GET", forbidden_path)
            self.assertEqual(st_f, 404, f"Expected 404 for {forbidden_path}, got {st_f}")

        # CORS OPTIONS advertises DELETE
        st_opt, hdrs_opt, _ = self._req(port, "OPTIONS", "/api/chat/history")
        self.assertEqual(st_opt, 204)
        allow_methods = hdrs_opt.get("Access-Control-Allow-Methods", "")
        self.assertIn("DELETE", allow_methods)

        # Legacy endpoints still operational
        st_model, _, raw_model = self._req(port, "GET", "/api/model")
        self.assertEqual(st_model, 200)
        self.assertEqual(json.loads(raw_model.decode("utf-8"))["id"], "Megumin_School_Outfit")

        st_status, _, raw_status = self._req(port, "GET", "/api/status")
        self.assertEqual(st_status, 200)
        self.assertIn("hardware", json.loads(raw_status.decode("utf-8")))

    def test_chat_validation_truncation_and_instance_isolation(self):
        stub = self._make_stub(
            lambda idx, path, payload, hdrs: _ok_openai_reply(
                json.dumps({"segments": [{"ja": "了解！", "zh": "收到！", "emotion": "happy"}]})
            )
        )
        _, port_a = self._start_studio()
        _, port_b = self._start_studio()

        env_patch = {
            "LLM_ENV_FILE": self.env_file,
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
            "DEEPSEEK_API_KEY": DUMMY_KEY,
        }
        with mock.patch.dict(os.environ, env_patch, clear=False):
            # >65536 body rejected
            st, _, raw = self._req(
                port_a,
                "POST",
                "/api/chat",
                raw_body=b"{" + b"a" * 66000 + b"}",
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(st, 400)
            self.assertEqual(json.loads(raw.decode("utf-8"))["error_code"], "INVALID_REQUEST")

            # Invalid JSON
            st, _, raw = self._req(
                port_a, "POST", "/api/chat", raw_body=b"{not-json", headers={"Content-Type": "application/json"}
            )
            self.assertEqual(st, 400)
            self.assertEqual(json.loads(raw.decode("utf-8"))["error_code"], "INVALID_REQUEST")

            # Non-dict JSON & non-str message
            for bad_payload in (["hello"], {"message": 42}):
                st, _, raw = self._req(port_a, "POST", "/api/chat", json_body=bad_payload)
                self.assertEqual(st, 400)
                self.assertEqual(json.loads(raw.decode("utf-8"))["error_code"], "INVALID_REQUEST")

            # Empty / whitespace message
            st, _, raw = self._req(port_a, "POST", "/api/chat", json_body={"message": "   "})
            self.assertEqual(st, 400)
            self.assertEqual(json.loads(raw.decode("utf-8"))["error_code"], "EMPTY_MESSAGE")

            # >2000 chars message truncated cleanly to 2000
            long_msg = "爆" * 2500
            st, _, raw = self._req(port_a, "POST", "/api/chat", json_body={"message": long_msg})
            self.assertEqual(st, 200)
            body = json.loads(raw.decode("utf-8"))
            self.assertEqual(body["turn_count"], 1)
            self.assertEqual(len(stub.captured[-1]["messages"][-1]["content"]), 2000)

            # Server B must have isolated empty MemoryStore
            st_b, _, raw_b = self._req(port_b, "GET", "/api/chat/history")
            self.assertEqual(st_b, 200)
            self.assertEqual(json.loads(raw_b.decode("utf-8"))["turn_count"], 0)

    def test_chat_epoch_preemption_and_client_disconnect_skip_persist(self):
        release_evt = threading.Event()
        entered_evt = threading.Event()

        def slow_stub_fn(idx, path, payload, hdrs):
            entered_evt.set()
            release_evt.wait(timeout=3.0)
            return _ok_openai_reply(
                json.dumps({"segments": [{"ja": "遅い返事！", "zh": "慢回复！", "emotion": "neutral"}]})
            )

        stub = self._make_stub(slow_stub_fn)
        srv, port = self._start_studio()

        env_patch = {
            "LLM_ENV_FILE": self.env_file,
            "LLM_PROVIDER": "openai_compatible",
            "LLM_BASE_URL": f"http://127.0.0.1:{stub.port}/v1",
            "DEEPSEEK_API_KEY": DUMMY_KEY,
        }
        with mock.patch.dict(os.environ, env_patch, clear=False):
            # 1) Preemption by DELETE /api/chat/history while slow chat is in flight
            res_holder: list[tuple[int, dict]] = []

            def run_slow_chat():
                st, _, raw = self._req(port, "POST", "/api/chat", json_body={"message": "slow-preempted"})
                res_holder.append((st, json.loads(raw.decode("utf-8"))))

            t = threading.Thread(target=run_slow_chat, daemon=True)
            t.start()
            self.assertTrue(entered_evt.wait(timeout=2.0))
            st_del, _, _ = self._req(port, "DELETE", "/api/chat/history")
            self.assertEqual(st_del, 200)
            release_evt.set()
            t.join(timeout=3.0)
            self.assertEqual(len(srv.memory_store), 0)

            # 2) Client disconnects mid-flight -> server must not persist turn
            entered_evt.clear()
            release_evt.clear()
            raw_sock = socket.create_connection(("127.0.0.1", port), timeout=5.0)
            payload_bytes = json.dumps({"message": "client-aborts"}).encode("utf-8")
            http_req = (
                f"POST /api/chat HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{port}\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(payload_bytes)}\r\n"
                f"Connection: close\r\n\r\n"
            ).encode("utf-8") + payload_bytes
            raw_sock.sendall(http_req)
            self.assertTrue(entered_evt.wait(timeout=2.0))
            raw_sock.close()
            time.sleep(0.05)
            release_evt.set()
            time.sleep(0.15)
            self.assertEqual(len(srv.memory_store), 0)

    def test_magicmock_server_fallback_and_stream_proxy_coalesced_lines(self):
        # Verify StudioHandler helpers degrade cleanly when server/connection are mocks
        handler = server.StudioHandler.__new__(server.StudioHandler)
        handler.server = mock.MagicMock()
        handler.connection = io.BytesIO(b"")
        self.assertIs(handler._get_memory_store(), server.DEFAULT_MEMORY_STORE)
        self.assertIs(handler._get_chat_lock(), server.DEFAULT_CHAT_LOCK)
        self.assertIs(handler._get_llm_client(), server.DEFAULT_LLM_CLIENT)
        self.assertFalse(handler._is_client_disconnected())

        # Verify /api/synth/qwen/stream forwards coalesced NDJSON lines without stalling
        class _StreamWorkerHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.end_headers()
                # Send two coalesced lines in one TCP write, then a delayed third line
                self.wfile.write(b'{"type":"chunk","idx":0}\n{"type":"chunk","idx":1}\n')
                self.wfile.flush()
                time.sleep(0.05)
                self.wfile.write(b'{"type":"done"}\n')
                self.wfile.flush()

        worker_srv = ThreadingHTTPServer(("127.0.0.1", 0), _StreamWorkerHandler)
        worker_th = threading.Thread(target=worker_srv.serve_forever, daemon=True)
        worker_th.start()
        self._servers.append((worker_srv, worker_th))
        server.WORKER_STATE["port"] = worker_srv.server_address[1]

        _, port = self._start_studio()
        st, _, raw = self._req(port, "POST", "/api/synth/qwen/stream", json_body={"text": "test", "lang": "ja"})
        self.assertEqual(st, 200)
        lines = [json.loads(ln) for ln in raw.decode("utf-8").splitlines() if ln.strip()]
        self.assertEqual([x["type"] for x in lines], ["chunk", "chunk", "done"])


if __name__ == "__main__":
    unittest.main()
