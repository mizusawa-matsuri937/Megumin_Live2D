"""Comprehensive unit & in-process HTTP integration tests for Gemini Helium multi-model support.

Covers:
- Multi-profile config loading (`deepseek` default + `gemini_flash` + `gemini_helium`), backward compatibility
  without `model_profiles`, env override precedence, and Gemini Helium reasoning_effort normalization
- Strict API key isolation (`DEEPSEEK_API_KEY`/`LLM_API_KEY` vs `GEMINI_API_KEY`/`GOOGLE_API_KEY`),
  placeholder rejection, AIza/GEMINI_API_KEY redaction in `llm_client` & `memory_store`,
  and `_WORKER_STRIPPED_ENV_KEYS`
- Request payload shaping (Gemini omits `temperature`, sets `reasoning_effort="minimal"`,
  `max_tokens=4096`, `response_format={"type": "json_object"}`, never enables `include_thoughts`;
  DeepSeek payload unchanged)
- `rag_inject_mode="user_prefix"` message layout (single immutable system message + history +
  wrapped final user message; dynamic context never stored in `MemoryStore`)
- `StatelessLLMClient.chat()`, `chat_stream()`, and `StudioHandler` routes (`/api/llm/config`,
  `/api/chat`, `/api/chat/stream`) with `gemini_helium`, `gemini_flash`, `deepseek`, unknown/non-string
  `model_profile` -> HTTP 400 `INVALID_REQUEST`, and legacy no-arg `get_runtime_config()` stubs
"""

from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
from typing import Any, Callable, Mapping
from unittest import mock

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import llm_client
import memory_store
import server

FAKE_DS_KEY = "sk" + "-test-deepseek-key-1234567890"
FAKE_DS_FALLBACK_KEY = "sk" + "-test-llm-fallback-key-9876543210"
FAKE_DS_DOTENV_KEY = "sk" + "-test-dotenv-deepseek-1122334455"
FAKE_GEMINI_KEY = "AIza" + "SyTestGeminiHeliumKey0123456789ABCDEF"
FAKE_GOOGLE_KEY = "AIza" + "SyTestGoogleFallbackKey9876543210WXYZ"
FAKE_GEMINI_DOTENV_KEY = "AIza" + "SyTestDotenvGeminiKey5566778899EFGH"


class _FakePooledStream:
    """In-memory PooledStreamResponse substitute for testing chat_stream() without sockets."""

    def __init__(
        self,
        status: int = 200,
        headers: Mapping[str, str] | None = None,
        body: bytes = b"",
        reason: str = "OK",
    ) -> None:
        self.status = status
        self.reason = reason
        self.headers = dict(headers or {"Content-Type": "text/event-stream; charset=utf-8"})
        self.fp = None
        self._buf = io.BytesIO(body)
        self.finished = False
        self.aborted = False
        self.reusable_flag: bool | None = None

    def has_buffered(self) -> bool:
        return True

    def readline(self) -> bytes:
        return self._buf.readline()

    def read(self, amt: int = -1) -> bytes:
        return self._buf.read(amt)

    def drain_eof_quickly(self, max_wait_s: float = 0.05) -> bool:
        return True

    def finish(self, *, reusable: bool = False) -> None:
        self.finished = True
        self.reusable_flag = reusable

    def abort(self, *, linger_rst: bool = False) -> None:
        self.aborted = True


class _FakeKeepAlivePool:
    """Drop-in KeepAliveHTTPSPool double recording every outgoing request & returning scripted replies."""

    def __init__(
        self,
        sync_responder: Callable[[dict[str, Any]], tuple[int, dict[str, str], bytes]] | None = None,
        stream_responder: Callable[[dict[str, Any]], _FakePooledStream] | None = None,
    ) -> None:
        self.sync_responder = sync_responder
        self.stream_responder = stream_responder
        self.sync_calls: list[dict[str, Any]] = []
        self.stream_calls: list[dict[str, Any]] = []

    def request(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> tuple[int, dict[str, str], bytes]:
        rec = {
            "method": method,
            "url": url,
            "headers": dict(headers or {}),
            "payload": json.loads(body.decode("utf-8")) if body else None,
            "timeout": timeout,
        }
        self.sync_calls.append(rec)
        if self.sync_responder is not None:
            return self.sync_responder(rec)
        reply = {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "segments": [
                                    {
                                        "ja": "エクスプロージョン！",
                                        "zh": "爆裂魔法！",
                                        "emotion": "excited",
                                    }
                                ]
                            },
                            ensure_ascii=False,
                        ),
                    }
                }
            ]
        }
        return (
            200,
            {"Content-Type": "application/json; charset=utf-8"},
            json.dumps(reply, ensure_ascii=False).encode("utf-8"),
        )

    def open_stream(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> _FakePooledStream:
        rec = {
            "method": method,
            "url": url,
            "headers": dict(headers or {}),
            "payload": json.loads(body.decode("utf-8")) if body else None,
            "timeout": timeout,
        }
        self.stream_calls.append(rec)
        if self.stream_responder is not None:
            return self.stream_responder(rec)
        content_json = json.dumps(
            {
                "segments": [
                    {
                        "ja": "我が名はめぐみん！",
                        "zh": "吾名惠惠！",
                        "emotion": "proud",
                    }
                ]
            },
            ensure_ascii=False,
        )
        chunks = [content_json[:18], content_json[18:]]
        lines = []
        for ch in chunks:
            lines.append(
                "data: "
                + json.dumps({"choices": [{"delta": {"content": ch}}]}, ensure_ascii=False)
                + "\n\n"
            )
        lines.append("data: [DONE]\n\n")
        return _FakePooledStream(
            status=200,
            headers={"Content-Type": "text/event-stream; charset=utf-8"},
            body="".join(lines).encode("utf-8"),
        )

    def close_all(self) -> None:
        pass


class _InProcessRequest:
    """Minimal socket-like object feeding raw HTTP/1.1 bytes into StudioHandler."""

    def __init__(self, raw_request: bytes) -> None:
        self._rfile = io.BytesIO(raw_request)
        self.wfile = io.BytesIO()

    def makefile(self, mode: str, *_args: Any, **_kwargs: Any) -> io.BytesIO:
        if "r" in mode:
            return self._rfile
        return self.wfile

    def sendall(self, data: bytes) -> None:
        self.wfile.write(data)


class _InProcessServer:
    """Minimal StudioHTTPServer substitute holding real MemoryStore & StatelessLLMClient."""

    def __init__(
        self,
        llm_client_obj: llm_client.StatelessLLMClient,
        store: memory_store.MemoryStore | None = None,
        rag_retriever: Any = None,
    ) -> None:
        self.llm_client = llm_client_obj
        self.memory_store = store if store is not None else memory_store.MemoryStore(max_turns=10)
        self.rag_retriever = rag_retriever
        self.chat_lock = threading.Lock()
        self.chat_epoch = 0
        self.memory_clear_epoch = 0
        self._costume_ledger = server._new_costume_ledger()


def _invoke_studio_handler(
    srv: _InProcessServer,
    method: str,
    target: str,
    json_body: Any = None,
) -> tuple[int, dict[str, str], bytes]:
    """Execute one real HTTP/1.1 request through StudioHandler without binding any TCP socket."""
    body_bytes = b""
    headers_lines = [
        f"{method} {target} HTTP/1.1",
        "Host: 127.0.0.1:8790",
        "Connection: close",
    ]
    if json_body is not None:
        body_bytes = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
        headers_lines.append("Content-Type: application/json; charset=utf-8")
        headers_lines.append(f"Content-Length: {len(body_bytes)}")
    raw_req = ("\r\n".join(headers_lines) + "\r\n\r\n").encode("utf-8") + body_bytes
    req = _InProcessRequest(raw_req)
    server.StudioHandler(req, ("127.0.0.1", 54321), srv)  # type: ignore[arg-type]

    raw_resp = req.wfile.getvalue()
    head_bytes, _, body = raw_resp.partition(b"\r\n\r\n")
    head_lines = head_bytes.decode("iso-8859-1").split("\r\n")
    status_code = int(head_lines[0].split(" ", 2)[1])
    resp_headers: dict[str, str] = {}
    for line in head_lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            resp_headers[k.strip().lower()] = v.strip()
    return status_code, resp_headers, body


class _StaticRagRetriever:
    """Deterministic stub retriever injecting a known dynamic context block."""

    def __init__(self, block: str) -> None:
        self._block = block

    def retrieve(self, *_args: Any, **_kwargs: Any) -> Any:
        block = self._block

        class _Res:
            lore_chunks = [{"id": "lore_test_1"}]
            fewshot_samples: list[dict[str, Any]] = []
            cooldown_active = False
            estimated_tokens = 42
            trace = {"gate_reason": "hit", "voice_lang": "ja"}

            @staticmethod
            def format_context_block() -> str:
                return block

        return _Res()


class TestGeminiConfigAndKeyIsolation(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.env_file = os.path.join(self._td.name, "test.env")
        pathlib.Path(self.env_file).write_text("", encoding="utf-8")

    def tearDown(self) -> None:
        self._td.cleanup()

    def test_default_and_gemini_profile_loading_and_public_dict(self) -> None:
        cfg_ds = llm_client.load_runtime_config(env_file=self.env_file, environ={})
        self.assertEqual(cfg_ds.model_profile, "deepseek")
        self.assertEqual(cfg_ds.provider, "openai_compatible")
        self.assertEqual(cfg_ds.model, "deepseek-flash")
        self.assertEqual(cfg_ds.base_url, "https://api.deepseek.com/v1")
        self.assertEqual(cfg_ds.endpoint, "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(cfg_ds.max_tokens, 2048)
        self.assertTrue(cfg_ds.send_temperature)
        self.assertAlmostEqual(cfg_ds.temperature, 0.8)
        self.assertEqual(cfg_ds.reasoning_effort, "none")
        self.assertEqual(cfg_ds.rag_inject_mode, "trailing_system")
        self.assertEqual(cfg_ds.missing_api_key_hint, "DEEPSEEK_API_KEY")

        cfg_gem = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={},
            model_profile="gemini_helium",
        )
        self.assertEqual(cfg_gem.model_profile, "gemini_helium")
        self.assertEqual(cfg_gem.provider, "openai_compatible")
        self.assertEqual(cfg_gem.model, "gemini-helium")
        self.assertEqual(
            cfg_gem.base_url,
            "https://generativelanguage.googleapis.com/v1beta/openai",
        )
        self.assertEqual(
            cfg_gem.endpoint,
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        )
        self.assertEqual(cfg_gem.max_tokens, 4096)
        self.assertFalse(cfg_gem.send_temperature)
        self.assertEqual(cfg_gem.reasoning_effort, "minimal")
        self.assertEqual(cfg_gem.rag_inject_mode, "user_prefix")
        self.assertEqual(cfg_gem.missing_api_key_hint, "GEMINI_API_KEY")

        expected_keys = {
            "id",
            "label",
            "short_label",
            "provider",
            "model",
            "base_url",
            "reasoning_effort",
            "rag_inject_mode",
            "max_tokens",
            "api_key_configured",
            "missing_api_key_hint",
        }
        self.assertEqual(
            [m["id"] for m in cfg_gem.available_models],
            ["deepseek", "gemini_flash", "gemini_helium", "openai_luna", "openai_terra", "openai_chat"],
        )
        for entry in cfg_gem.available_models:
            self.assertEqual(set(entry.keys()), expected_keys)
            self.assertNotIn("api_key", entry)

        pub = cfg_gem.to_public_dict()
        self.assertEqual(pub["model_profile"], "gemini_helium")
        self.assertEqual(pub["reasoning_effort"], "minimal")
        self.assertEqual(pub["missing_api_key_hint"], "GEMINI_API_KEY")
        self.assertEqual(pub["max_tokens"], 4096)
        self.assertEqual(pub["rag_inject_mode"], "user_prefix")
        self.assertEqual(len(pub["available_models"]), 6)
        self.assertNotIn("api_key", pub)

        cfg_flash = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={},
            model_profile="gemini_flash",
        )
        self.assertEqual(cfg_flash.model_profile, "gemini_flash")
        self.assertEqual(cfg_flash.model, "gemini-3.8-flash")
        self.assertEqual(
            cfg_flash.endpoint,
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        )
        self.assertEqual(cfg_flash.max_tokens, 4096)
        self.assertFalse(cfg_flash.send_temperature)
        self.assertEqual(cfg_flash.reasoning_effort, "low")
        self.assertEqual(cfg_flash.rag_inject_mode, "user_prefix")
        self.assertEqual(cfg_flash.missing_api_key_hint, "GEMINI_API_KEY")

    def test_unknown_model_profile_raises_value_error(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            llm_client.load_runtime_config(
                env_file=self.env_file,
                environ={},
                model_profile="nonexistent_profile",
            )
        self.assertIn("Unknown model_profile", str(ctx.exception))

        # Empty/whitespace string treated as omitted -> default profile
        cfg_empty = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={},
            model_profile="   ",
        )
        self.assertEqual(cfg_empty.model_profile, "deepseek")

    def test_strict_key_isolation_and_precedence(self) -> None:
        # 1) Only DeepSeek / LLM_API_KEY present -> Gemini must stay unconfigured
        cfg_gem_only_ds = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"DEEPSEEK_API_KEY": FAKE_DS_KEY, "LLM_API_KEY": FAKE_DS_FALLBACK_KEY},
            model_profile="gemini_helium",
        )
        self.assertFalse(cfg_gem_only_ds.api_key_configured)
        self.assertEqual(cfg_gem_only_ds.api_key, "")
        avail_map = {m["id"]: m for m in cfg_gem_only_ds.available_models}
        self.assertTrue(avail_map["deepseek"]["api_key_configured"])
        self.assertFalse(avail_map["gemini_helium"]["api_key_configured"])

        # 2) Only Gemini / Google key present -> DeepSeek must stay unconfigured
        cfg_ds_only_gem = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"GEMINI_API_KEY": FAKE_GEMINI_KEY, "GOOGLE_API_KEY": FAKE_GOOGLE_KEY},
            model_profile="deepseek",
        )
        self.assertFalse(cfg_ds_only_gem.api_key_configured)
        self.assertEqual(cfg_ds_only_gem.api_key, "")
        avail_map2 = {m["id"]: m for m in cfg_ds_only_gem.available_models}
        self.assertFalse(avail_map2["deepseek"]["api_key_configured"])
        self.assertTrue(avail_map2["gemini_helium"]["api_key_configured"])

        # 3) Precedence: environ[GEMINI_API_KEY] > environ[GOOGLE_API_KEY] > dotenv[GEMINI_API_KEY] > dotenv[GOOGLE_API_KEY]
        pathlib.Path(self.env_file).write_text(
            f"DEEPSEEK_API_KEY={FAKE_DS_DOTENV_KEY}\n"
            f"GEMINI_API_KEY={FAKE_GEMINI_DOTENV_KEY}\n"
            f"GOOGLE_API_KEY={FAKE_GOOGLE_KEY}\n",
            encoding="utf-8",
        )
        cfg_dot = llm_client.load_runtime_config(
            env_file=self.env_file, environ={}, model_profile="gemini_helium"
        )
        self.assertEqual(cfg_dot.api_key, FAKE_GEMINI_DOTENV_KEY)

        # Env GOOGLE_API_KEY beats dotenv GEMINI_API_KEY (all env_map keys checked before dotenv)
        cfg_env_google = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"GOOGLE_API_KEY": FAKE_GOOGLE_KEY},
            model_profile="gemini_helium",
        )
        self.assertEqual(cfg_env_google.api_key, FAKE_GOOGLE_KEY)

        # Env GEMINI_API_KEY beats env GOOGLE_API_KEY
        cfg_env_gem = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"GEMINI_API_KEY": FAKE_GEMINI_KEY, "GOOGLE_API_KEY": FAKE_GOOGLE_KEY},
            model_profile="gemini_helium",
        )
        self.assertEqual(cfg_env_gem.api_key, FAKE_GEMINI_KEY)

        # Public dict never leaks either secret
        pub_json = json.dumps(cfg_env_gem.to_public_dict(), ensure_ascii=False)
        self.assertNotIn(FAKE_GEMINI_KEY, pub_json)
        self.assertNotIn(FAKE_GOOGLE_KEY, pub_json)
        self.assertNotIn(FAKE_DS_DOTENV_KEY, pub_json)

        # DeepSeek precedence unchanged: env DEEPSEEK > env LLM_API_KEY > dotenv DEEPSEEK > dotenv LLM_API_KEY
        cfg_ds_env = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"LLM_API_KEY": FAKE_DS_FALLBACK_KEY},
            model_profile="deepseek",
        )
        self.assertEqual(cfg_ds_env.api_key, FAKE_DS_FALLBACK_KEY)

    def test_placeholder_keys_rejected_for_gemini(self) -> None:
        placeholders = (
            "",
            "AIza-your-gemini-api-key-here",
            "AIza-your-api-key-here",
            "your-gemini-api-key-here",
            "your-api-key-here",
            "CHANGE_ME",
            "aiza-your-gemini-api-key-here",
        )
        for ph in placeholders:
            pathlib.Path(self.env_file).write_text(f"GEMINI_API_KEY={ph}\n", encoding="utf-8")
            cfg = llm_client.load_runtime_config(
                env_file=self.env_file,
                environ={"GEMINI_API_KEY": ph, "GOOGLE_API_KEY": ph},
                model_profile="gemini_helium",
            )
            self.assertFalse(cfg.api_key_configured, f"Placeholder should be rejected: {ph!r}")
            self.assertEqual(cfg.api_key, "")

    def test_env_overrides_and_gemini_helium_effort_normalization(self) -> None:
        # LLM_MODEL_PROFILE changes default; explicit model_profile still overrides
        cfg_def_gem = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"LLM_MODEL_PROFILE": "gemini_helium"},
        )
        self.assertEqual(cfg_def_gem.model_profile, "gemini_helium")

        cfg_explicit_ds = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"LLM_MODEL_PROFILE": "gemini_helium"},
            model_profile="deepseek",
        )
        self.assertEqual(cfg_explicit_ds.model_profile, "deepseek")

        # LLM_PROVIDER=mock overrides all profiles
        cfg_mock = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"LLM_PROVIDER": "mock"},
            model_profile="gemini_helium",
        )
        self.assertEqual(cfg_mock.provider, "mock")
        self.assertTrue(all(m["provider"] == "mock" for m in cfg_mock.available_models))

        # Per-profile base_url & model isolation
        env_both = {
            "LLM_BASE_URL": "http://127.0.0.1:19111/v1",
            "LLM_MODEL": "deepseek-custom",
            "LLM_GEMINI_BASE_URL": "http://127.0.0.1:19222/v1beta/openai",
            "LLM_GEMINI_MODEL": "gemini-helium",
            "LLM_GEMINI_REASONING_EFFORT": "none",
        }
        cfg_g = llm_client.load_runtime_config(
            env_file=self.env_file, environ=env_both, model_profile="gemini_helium"
        )
        self.assertEqual(cfg_g.base_url, "http://127.0.0.1:19222/v1beta/openai")
        self.assertEqual(cfg_g.endpoint, "http://127.0.0.1:19222/v1beta/openai/chat/completions")
        self.assertEqual(cfg_g.model, "gemini-helium")
        # Gemini Helium clamps "none" -> "minimal"
        self.assertEqual(cfg_g.reasoning_effort, "minimal")

        cfg_d = llm_client.load_runtime_config(
            env_file=self.env_file, environ=env_both, model_profile="deepseek"
        )
        self.assertEqual(cfg_d.base_url, "http://127.0.0.1:19111/v1")
        self.assertEqual(cfg_d.model, "deepseek-custom")
        self.assertIsNone(cfg_d.reasoning_effort)

        # Invalid/none reasoning_effort on Gemini Helium falls back safely to "minimal"
        for bad_effort in ("none", "invalid_tier"):
            cfg_bad = llm_client.load_runtime_config(
                env_file=self.env_file,
                environ={"LLM_GEMINI_REASONING_EFFORT": bad_effort},
                model_profile="gemini_helium",
            )
            self.assertEqual(cfg_bad.reasoning_effort, "minimal")

        # Valid Gemini Helium tiers ("minimal", "low", "medium", "high", "xhigh") accepted
        for valid_effort in ("minimal", "low", "medium", "high", "xhigh"):
            cfg_ok = llm_client.load_runtime_config(
                env_file=self.env_file,
                environ={"LLM_GEMINI_REASONING_EFFORT": valid_effort},
                model_profile="gemini_helium",
            )
            self.assertEqual(cfg_ok.reasoning_effort, valid_effort)

        # Selected-profile overrides for LLM_RAG_INJECT_MODE / LLM_MAX_TOKENS / LLM_TEMPERATURE
        cfg_ov = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={
                "LLM_RAG_INJECT_MODE": "merge_system",
                "LLM_MAX_TOKENS": "3072",
                "LLM_TEMPERATURE": "0.6",
            },
            model_profile="gemini_helium",
        )
        self.assertEqual(cfg_ov.rag_inject_mode, "merge_system")
        self.assertEqual(cfg_ov.max_tokens, 3072)
        self.assertAlmostEqual(cfg_ov.temperature, 0.6)
        self.assertFalse(cfg_ov.send_temperature)

    def test_backward_compat_custom_config_without_model_profiles(self) -> None:
        custom_cfg_path = os.path.join(self._td.name, "legacy_llm_config.json")
        pathlib.Path(custom_cfg_path).write_text(
            json.dumps(
                {
                    "provider": "openai_compatible",
                    "base_url": "http://127.0.0.1:18888/v1",
                    "model": "legacy-deepseek-v2",
                    "temperature": 0.45,
                    "max_tokens": 1024,
                    "rag_inject_mode": "merge_system",
                }
            ),
            encoding="utf-8",
        )
        cfg = llm_client.load_runtime_config(
            config_path=custom_cfg_path,
            env_file=self.env_file,
            environ={},
        )
        self.assertEqual(cfg.model_profile, "deepseek")
        self.assertEqual(cfg.base_url, "http://127.0.0.1:18888/v1")
        self.assertEqual(cfg.model, "legacy-deepseek-v2")
        self.assertAlmostEqual(cfg.temperature, 0.45)
        self.assertEqual(cfg.max_tokens, 1024)
        self.assertEqual(cfg.rag_inject_mode, "merge_system")
        # Built-in gemini_helium profile remains available
        self.assertIn("gemini_helium", [m["id"] for m in cfg.available_models])

    def test_secret_redaction_and_worker_stripped_env_keys(self) -> None:
        raw = (
            f"key={FAKE_GEMINI_KEY} GEMINI_API_KEY=custom_gem_val "
            f"GOOGLE_API_KEY=custom_goog_val Bearer {FAKE_DS_KEY}"
        )
        redacted = llm_client.redact_secrets(raw)
        self.assertNotIn(FAKE_GEMINI_KEY, redacted)
        self.assertNotIn("custom_gem_val", redacted)
        self.assertNotIn("custom_goog_val", redacted)
        self.assertNotIn(FAKE_DS_KEY, redacted)
        self.assertIn("[REDACTED]", redacted)

        # memory_store secret helpers delegate to llm_client and block/redact AIza & GEMINI/GOOGLE keys
        self.assertTrue(memory_store._looks_like_secret(FAKE_GEMINI_KEY))
        self.assertTrue(
            memory_store._looks_like_secret("GEMINI_API_KEY=plain_secret_token")
        )
        self.assertTrue(
            memory_store._looks_like_secret("GOOGLE_API_KEY=plain_google_token")
        )
        redacted_mem = memory_store._redact_for_log(
            f"leak {FAKE_GEMINI_KEY} GEMINI_API_KEY=plain_secret_token GOOGLE_API_KEY=plain_google_token"
        )
        self.assertNotIn(FAKE_GEMINI_KEY, redacted_mem)
        self.assertNotIn("plain_secret_token", redacted_mem)
        self.assertNotIn("plain_google_token", redacted_mem)
        self.assertIn("[REDACTED]", redacted_mem)
        updates = memory_store.extract_memory_updates(
            f"记住我喜欢 {FAKE_GEMINI_KEY} 和 GEMINI_API_KEY=secret12345",
            [{"ja": "はい", "zh": "好", "emotion": "neutral", "lang": "ja"}],
            [],
            source_turn_id=1,
        )
        dumped = json.dumps(updates, ensure_ascii=False)
        self.assertNotIn(FAKE_GEMINI_KEY, dumped)
        self.assertNotIn("secret12345", dumped)

        # Qwen worker env stripping includes Gemini/Google keys alongside DeepSeek/OpenAI keys
        stripped = set(server._WORKER_STRIPPED_ENV_KEYS)
        for key in (
            "DEEPSEEK_API_KEY",
            "GEMINI_API_KEY",
            "GOOGLE_API_KEY",
            "LLM_API_KEY",
            "OPENAI_API_KEY",
            "LLM_ENV_FILE",
        ):
            self.assertIn(key, stripped)


class TestGeminiPayloadAndUserPrefix(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.env_file = os.path.join(self._td.name, "test.env")
        pathlib.Path(self.env_file).write_text("", encoding="utf-8")
        self.client = llm_client.StatelessLLMClient()

    def tearDown(self) -> None:
        self._td.cleanup()

    def test_gemini_payload_shape_and_deepseek_unchanged(self) -> None:
        cfg_gem = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"GEMINI_API_KEY": FAKE_GEMINI_KEY},
            model_profile="gemini_helium",
        )
        msgs = [
            {"role": "system", "content": "persona json"},
            {"role": "user", "content": "hello"},
        ]
        payload = self.client._build_openai_request_payload(msgs, cfg_gem, stream=False)
        self.assertEqual(payload["model"], "gemini-helium")
        self.assertEqual(payload["reasoning_effort"], "minimal")
        self.assertEqual(payload["max_tokens"], 4096)
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertNotIn("temperature", payload)
        self.assertNotIn("include_thoughts", payload)
        self.assertNotIn("stream", payload)

        stream_payload = self.client._build_openai_request_payload(msgs, cfg_gem, stream=True)
        self.assertIs(stream_payload["stream"], True)
        self.assertNotIn("temperature", stream_payload)
        self.assertEqual(stream_payload["reasoning_effort"], "minimal")

        # Direct LLMRuntimeConfig with None/empty/none/invalid on gemini-helium (with or without models/ prefix)
        # MUST always clamp/fallback to "minimal" and never omit reasoning_effort (which defaults to expensive "high")
        for model_name in ("gemini-helium", "models/gemini-helium"):
            for bad_effort in (None, "", "none", "invalid_tier"):
                cfg_bad = llm_client.LLMRuntimeConfig(
                    **{
                        **cfg_gem.__dict__,
                        "model": model_name,
                        "reasoning_effort": bad_effort,
                    }
                )
                payload_bad = self.client._build_openai_request_payload(
                    msgs, cfg_bad, stream=False
                )
                self.assertEqual(
                    payload_bad["reasoning_effort"],
                    "minimal",
                    f"Expected 'minimal' for model={model_name!r}, reasoning_effort={bad_effort!r}",
                )

        # Custom llm_config.json with reasoning_effort=null for gemini_helium also resolves to "minimal"
        custom_gem_cfg_path = os.path.join(self._td.name, "custom_helium_null.json")
        pathlib.Path(custom_gem_cfg_path).write_text(
            json.dumps(
                {
                    "model_profiles": {
                        "gemini_helium": {
                            "model": "models/gemini-helium",
                            "reasoning_effort": None,
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        cfg_null_gem = llm_client.load_runtime_config(
            config_path=custom_gem_cfg_path,
            env_file=self.env_file,
            environ={"GEMINI_API_KEY": FAKE_GEMINI_KEY},
            model_profile="gemini_helium",
        )
        self.assertEqual(cfg_null_gem.reasoning_effort, "minimal")

        # DeepSeek V4.1 Flash payload keeps temperature and explicitly sends reasoning_effort="none"
        cfg_ds = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"DEEPSEEK_API_KEY": FAKE_DS_KEY},
            model_profile="deepseek",
        )
        ds_payload = self.client._build_openai_request_payload(msgs, cfg_ds, stream=False)
        self.assertEqual(ds_payload["model"], "deepseek-flash")
        self.assertAlmostEqual(ds_payload["temperature"], 0.8)
        self.assertEqual(ds_payload["max_tokens"], 2048)
        self.assertEqual(ds_payload["response_format"], {"type": "json_object"})
        self.assertEqual(ds_payload["reasoning_effort"], "none")

        # DeepSeek V4.1 Flash reasoning_effort normalization & safety clamping
        for raw_eff, expected_eff in (
            (None, "none"),
            ("none", "none"),
            ("low", "low"),
            ("minimal", "low"),
            ("medium", "high"),
            ("high", "high"),
            ("xhigh", "high"),
            ("max", "max"),
            ("invalid_tier", "none"),
        ):
            cfg_ds_eff = llm_client.LLMRuntimeConfig(
                **{**cfg_ds.__dict__, "model": "deepseek-flash", "reasoning_effort": raw_eff}
            )
            payload_eff = self.client._build_openai_request_payload(msgs, cfg_ds_eff, stream=False)
            self.assertEqual(payload_eff["reasoning_effort"], expected_eff)

        # Legacy deepseek-chat without reasoning_effort still omits the field
        cfg_ds_legacy = llm_client.LLMRuntimeConfig(
            **{**cfg_ds.__dict__, "model": "deepseek-chat", "reasoning_effort": None}
        )
        legacy_payload = self.client._build_openai_request_payload(msgs, cfg_ds_legacy, stream=False)
        self.assertEqual(legacy_payload["model"], "deepseek-chat")
        self.assertNotIn("reasoning_effort", legacy_payload)

        # Gemini Helium clamps "none" to "minimal"
        cfg_gem_none = llm_client.LLMRuntimeConfig(
            **{**cfg_gem.__dict__, "model": "gemini-helium", "reasoning_effort": "none"}
        )
        gem_none_payload = self.client._build_openai_request_payload(msgs, cfg_gem_none, stream=False)
        self.assertEqual(gem_none_payload["reasoning_effort"], "minimal")

    def test_user_prefix_layout_preserves_immutable_prefix(self) -> None:
        cfg_gem = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"GEMINI_API_KEY": FAKE_GEMINI_KEY},
            model_profile="gemini_helium",
        )
        history = [
            {"role": "user", "content": "第一轮问题"},
            {"role": "assistant", "content": '{"segments":[{"ja":"はい","zh":"好","emotion":"happy"}]}'},
        ]
        persona = "你是惠惠，请仅输出 JSON。"
        dyn = "[长期记忆] 用户称呼：主人\n[原著参考] 爆裂魔法一天一发。"

        msgs = self.client._build_chat_messages(
            "今天去打史莱姆吗？",
            history,
            cfg_gem,
            persona_text=persona,
            dynamic_context=dyn,
        )
        # Exactly one system message at index 0 (immutable prefix for Gemini 4 implicit caching)
        system_msgs = [m for m in msgs if m["role"] == "system"]
        self.assertEqual(len(system_msgs), 1)
        self.assertEqual(msgs[0], {"role": "system", "content": persona})
        self.assertEqual(msgs[1], history[0])
        self.assertEqual(msgs[2], history[1])
        self.assertEqual(len(msgs), 4)
        self.assertEqual(msgs[-1]["role"], "user")
        self.assertIn(dyn, msgs[-1]["content"])
        self.assertIn("今天去打史莱姆吗？", msgs[-1]["content"])

        # Empty dynamic_context leaves user message unwrapped
        msgs_no_dyn = self.client._build_chat_messages(
            "纯消息",
            history,
            cfg_gem,
            persona_text=persona,
            dynamic_context="",
        )
        self.assertEqual(msgs_no_dyn[-1], {"role": "user", "content": "纯消息"})

        # trailing_system unchanged for DeepSeek
        cfg_ds = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"DEEPSEEK_API_KEY": FAKE_DS_KEY},
            model_profile="deepseek",
        )
        msgs_ds = self.client._build_chat_messages(
            "今天去打史莱姆吗？",
            history,
            cfg_ds,
            persona_text=persona,
            dynamic_context=dyn,
        )
        self.assertEqual([m["role"] for m in msgs_ds], ["system", "user", "assistant", "system", "user"])
        self.assertEqual(msgs_ds[3]["content"], dyn)
        self.assertEqual(msgs_ds[4]["content"], "今天去打史莱姆吗？")

    def test_preflight_missing_key_messages(self) -> None:
        cfg_ds = llm_client.load_runtime_config(
            env_file=self.env_file, environ={}, model_profile="deepseek"
        )
        with self.assertRaises(llm_client.LLMClientError) as ctx_ds:
            self.client._validate_openai_preflight(cfg_ds)
        self.assertEqual(ctx_ds.exception.status_code, 503)
        self.assertEqual(ctx_ds.exception.error_code, "MISSING_API_KEY")
        self.assertEqual(
            ctx_ds.exception.message,
            cfg_ds.error_messages["missing_api_key"],
        )
        self.assertEqual(
            ctx_ds.exception.detail,
            "DEEPSEEK_API_KEY is not configured for provider=openai_compatible",
        )

        cfg_gem = llm_client.load_runtime_config(
            env_file=self.env_file, environ={}, model_profile="gemini_helium"
        )
        with self.assertRaises(llm_client.LLMClientError) as ctx_gem:
            self.client._validate_openai_preflight(cfg_gem)
        self.assertEqual(ctx_gem.exception.status_code, 503)
        self.assertEqual(ctx_gem.exception.error_code, "MISSING_API_KEY")
        self.assertIn("GEMINI_API_KEY", ctx_gem.exception.message)
        self.assertNotIn("DEEPSEEK_API_KEY", ctx_gem.exception.message)
        self.assertEqual(
            ctx_gem.exception.detail,
            "GEMINI_API_KEY is not configured for provider=openai_compatible",
        )


class TestGeminiClientChatAndStreamWithFakePool(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.env_file = os.path.join(self._td.name, "test.env")
        pathlib.Path(self.env_file).write_text("", encoding="utf-8")

    def tearDown(self) -> None:
        self._td.cleanup()

    def test_chat_sync_and_retry_payloads_for_gemini(self) -> None:
        attempt = {"n": 0}

        def responder(_rec: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
            attempt["n"] += 1
            if attempt["n"] == 1:
                content = "not valid json"
            else:
                content = json.dumps(
                    {
                        "segments": [
                            {
                                "ja": "ふふん、成功です！",
                                "zh": "哼哼，成功了！",
                                "emotion": "proud",
                            }
                        ]
                    },
                    ensure_ascii=False,
                )
            outer = {"choices": [{"message": {"role": "assistant", "content": content}}]}
            return (
                200,
                {"Content-Type": "application/json; charset=utf-8"},
                json.dumps(outer, ensure_ascii=False).encode("utf-8"),
            )

        pool = _FakeKeepAlivePool(sync_responder=responder)
        client = llm_client.StatelessLLMClient(pool=pool)  # type: ignore[arg-type]
        cfg_gem = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"GEMINI_API_KEY": FAKE_GEMINI_KEY},
            model_profile="gemini_helium",
        )
        res = client.chat("试试看", config=cfg_gem, dynamic_context="[记忆] 测试上下文")
        self.assertTrue(res.ok)
        self.assertFalse(res.fallback)
        self.assertTrue(res.retried)
        self.assertEqual(res.model, "gemini-helium")
        self.assertEqual(res.model_profile, "gemini_helium")
        self.assertEqual(res.reasoning_effort, "minimal")

        resp_dict = res.to_response_dict(turn_count=1)
        self.assertEqual(resp_dict["model_profile"], "gemini_helium")
        self.assertEqual(resp_dict["reasoning_effort"], "minimal")

        self.assertEqual(len(pool.sync_calls), 2)
        for call in pool.sync_calls:
            self.assertEqual(
                call["url"],
                "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            )
            self.assertEqual(call["headers"].get("Authorization"), f"Bearer {FAKE_GEMINI_KEY}")
            payload = call["payload"]
            self.assertEqual(payload["model"], "gemini-helium")
            self.assertEqual(payload["reasoning_effort"], "minimal")
            self.assertEqual(payload["max_tokens"], 4096)
            self.assertEqual(payload["response_format"], {"type": "json_object"})
            self.assertNotIn("temperature", payload)
            self.assertNotIn("include_thoughts", payload)
            # Single system message prefix on both attempt 1 and retry attempt 2
            self.assertEqual(sum(1 for m in payload["messages"] if m["role"] == "system"), 1)

    def test_chat_stream_gemini_and_error_redaction(self) -> None:
        pool = _FakeKeepAlivePool()
        client = llm_client.StatelessLLMClient(pool=pool)  # type: ignore[arg-type]
        cfg_gem = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={"GEMINI_API_KEY": FAKE_GEMINI_KEY},
            model_profile="gemini_helium",
        )
        events = list(
            client.chat_stream("打个招呼", config=cfg_gem, dynamic_context="[记忆] 好友")
        )
        seg_evs = [e for e in events if e["type"] == "segment"]
        done_evs = [e for e in events if e["type"] == "done"]
        self.assertEqual(len(seg_evs), 1)
        self.assertEqual(len(done_evs), 1)
        self.assertEqual(done_evs[0]["model"], "gemini-helium")
        self.assertEqual(done_evs[0]["model_profile"], "gemini_helium")
        self.assertEqual(done_evs[0]["reasoning_effort"], "minimal")

        self.assertEqual(len(pool.stream_calls), 1)
        sent = pool.stream_calls[0]
        self.assertEqual(
            sent["url"],
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        )
        self.assertEqual(sent["headers"].get("Authorization"), f"Bearer {FAKE_GEMINI_KEY}")
        self.assertIs(sent["payload"]["stream"], True)
        self.assertEqual(sent["payload"]["reasoning_effort"], "minimal")
        self.assertNotIn("temperature", sent["payload"])

        # Upstream HTTP 401 echoing AIza key must be redacted
        err_pool = _FakeKeepAlivePool(
            stream_responder=lambda _rec: _FakePooledStream(
                status=401,
                headers={"Content-Type": "application/json"},
                body=f'{{"error":"invalid key {FAKE_GEMINI_KEY}"}}'.encode("utf-8"),
                reason="Unauthorized",
            )
        )
        err_client = llm_client.StatelessLLMClient(pool=err_pool)  # type: ignore[arg-type]
        with self.assertRaises(llm_client.LLMClientError) as ctx:
            list(err_client.chat_stream("test", config=cfg_gem))
        self.assertEqual(ctx.exception.status_code, 502)
        self.assertNotIn(FAKE_GEMINI_KEY, ctx.exception.detail)
        self.assertIn("[REDACTED]", ctx.exception.detail)

    def test_mock_provider_for_both_profiles(self) -> None:
        client = llm_client.StatelessLLMClient()
        for profile, expected_effort in (("deepseek", "none"), ("gemini_helium", "minimal")):
            cfg = llm_client.load_runtime_config(
                env_file=self.env_file,
                environ={"LLM_PROVIDER": "mock"},
                model_profile=profile,
            )
            res = client.chat("你好", config=cfg)
            self.assertEqual(res.provider, "mock")
            self.assertEqual(res.model_profile, profile)
            self.assertEqual(res.reasoning_effort, expected_effort)

            evs = list(client.chat_stream("你好", config=cfg))
            done = [e for e in evs if e["type"] == "done"][0]
            self.assertEqual(done["provider"], "mock")
            self.assertEqual(done["model_profile"], profile)
            self.assertEqual(done["reasoning_effort"], expected_effort)


class TestStudioHandlerMultiModelRoutes(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.env_file = os.path.join(self._td.name, "studio.env")
        pathlib.Path(self.env_file).write_text(
            f"DEEPSEEK_API_KEY={FAKE_DS_KEY}\nGEMINI_API_KEY={FAKE_GEMINI_KEY}\n",
            encoding="utf-8",
        )
        self._env_patcher = mock.patch.dict(
            os.environ,
            {
                "LLM_ENV_FILE": self.env_file,
                "LLM_PROVIDER": "openai_compatible",
            },
            clear=False,
        )
        self._env_patcher.start()
        for k in (
            "DEEPSEEK_API_KEY",
            "LLM_API_KEY",
            "GEMINI_API_KEY",
            "GOOGLE_API_KEY",
            "OPENAI_API_KEY",
            "LLM_MODEL_PROFILE",
            "LLM_BASE_URL",
            "LLM_MODEL",
            "LLM_GEMINI_BASE_URL",
            "LLM_GEMINI_MODEL",
            "LLM_GEMINI_REASONING_EFFORT",
            "LLM_RAG_INJECT_MODE",
            "LLM_MAX_TOKENS",
        ):
            os.environ.pop(k, None)

    def tearDown(self) -> None:
        self._env_patcher.stop()
        self._td.cleanup()

    def test_get_llm_config_default_query_and_unknown_400(self) -> None:
        pool = _FakeKeepAlivePool()
        client = llm_client.StatelessLLMClient(pool=pool)  # type: ignore[arg-type]
        srv = _InProcessServer(client)

        st, _, raw = _invoke_studio_handler(srv, "GET", "/api/llm/config")
        self.assertEqual(st, 200)
        cfg = json.loads(raw.decode("utf-8"))
        self.assertTrue(cfg["ok"])
        self.assertEqual(cfg["model_profile"], "deepseek")
        self.assertEqual(cfg["model"], "deepseek-flash")
        self.assertEqual(cfg["reasoning_effort"], "none")
        self.assertEqual(len(cfg["available_models"]), 6)
        self.assertEqual({m["id"] for m in cfg["available_models"] if m["api_key_configured"]},
                         {"deepseek", "gemini_flash", "gemini_helium"})
        self.assertNotIn(FAKE_DS_KEY, raw.decode("utf-8"))
        self.assertNotIn(FAKE_GEMINI_KEY, raw.decode("utf-8"))

        st_f, _, raw_f = _invoke_studio_handler(
            srv, "GET", "/api/llm/config?model_profile=gemini_flash"
        )
        self.assertEqual(st_f, 200)
        cfg_f = json.loads(raw_f.decode("utf-8"))
        self.assertEqual(cfg_f["model_profile"], "gemini_flash")
        self.assertEqual(cfg_f["model"], "gemini-3.8-flash")
        self.assertEqual(cfg_f["reasoning_effort"], "low")
        self.assertEqual(cfg_f["rag_inject_mode"], "user_prefix")
        self.assertEqual(cfg_f["max_tokens"], 4096)

        st_g, _, raw_g = _invoke_studio_handler(
            srv, "GET", "/api/llm/config?model_profile=gemini_helium"
        )
        self.assertEqual(st_g, 200)
        cfg_g = json.loads(raw_g.decode("utf-8"))
        self.assertEqual(cfg_g["model_profile"], "gemini_helium")
        self.assertEqual(cfg_g["model"], "gemini-helium")
        self.assertEqual(cfg_g["reasoning_effort"], "minimal")
        self.assertEqual(cfg_g["rag_inject_mode"], "user_prefix")
        self.assertEqual(cfg_g["max_tokens"], 4096)

        st_bad, _, raw_bad = _invoke_studio_handler(
            srv, "GET", "/api/llm/config?model_profile=does_not_exist"
        )
        self.assertEqual(st_bad, 400)
        err_bad = json.loads(raw_bad.decode("utf-8"))
        self.assertFalse(err_bad["ok"])
        self.assertEqual(err_bad["error_code"], "INVALID_REQUEST")

        st_dup, _, raw_dup = _invoke_studio_handler(
            srv, "GET", "/api/llm/config?model_profile=deepseek&model_profile=gemini_helium"
        )
        self.assertEqual(st_dup, 400)
        self.assertEqual(json.loads(raw_dup.decode("utf-8"))["error_code"], "INVALID_REQUEST")

    def test_post_chat_and_stream_model_profile_routing_and_memory_isolation(self) -> None:
        pool = _FakeKeepAlivePool()
        client = llm_client.StatelessLLMClient(pool=pool)  # type: ignore[arg-type]
        store = memory_store.MemoryStore(max_turns=10)
        rag_block = "[原著参考] 不可写入历史记录的动态知识块"
        srv = _InProcessServer(client, store=store, rag_retriever=_StaticRagRetriever(rag_block))

        # 1) POST /api/chat -> gemini_helium
        st1, _, raw1 = _invoke_studio_handler(
            srv,
            "POST",
            "/api/chat",
            json_body={"message": "你好惠惠！", "model_profile": "gemini_helium"},
        )
        self.assertEqual(st1, 200)
        body1 = json.loads(raw1.decode("utf-8"))
        self.assertTrue(body1["ok"])
        self.assertEqual(body1["model_profile"], "gemini_helium")
        self.assertEqual(body1["model"], "gemini-helium")
        self.assertEqual(body1["reasoning_effort"], "minimal")

        self.assertEqual(len(pool.sync_calls), 1)
        gem_call = pool.sync_calls[0]
        self.assertEqual(
            gem_call["url"],
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        )
        self.assertEqual(gem_call["headers"].get("Authorization"), f"Bearer {FAKE_GEMINI_KEY}")
        self.assertNotIn("temperature", gem_call["payload"])
        self.assertEqual(gem_call["payload"]["reasoning_effort"], "minimal")
        self.assertEqual(
            sum(1 for m in gem_call["payload"]["messages"] if m["role"] == "system"), 1
        )
        self.assertIn(rag_block, gem_call["payload"]["messages"][-1]["content"])

        # MemoryStore stores ONLY raw user message (dynamic_context must NEVER be persisted)
        hist1 = store.get_history()
        self.assertEqual(len(hist1), 1)
        self.assertEqual(hist1[0]["user"], "你好惠惠！")
        self.assertNotIn(rag_block, hist1[0]["user"])

        # 2) POST /api/chat -> deepseek
        st2, _, raw2 = _invoke_studio_handler(
            srv,
            "POST",
            "/api/chat",
            json_body={"message": "继续聊吧", "model_profile": "deepseek"},
        )
        self.assertEqual(st2, 200)
        body2 = json.loads(raw2.decode("utf-8"))
        self.assertEqual(body2["model_profile"], "deepseek")
        self.assertEqual(body2["model"], "deepseek-flash")
        self.assertEqual(body2["reasoning_effort"], "none")

        ds_call = pool.sync_calls[1]
        self.assertEqual(ds_call["url"], "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(ds_call["headers"].get("Authorization"), f"Bearer {FAKE_DS_KEY}")
        self.assertIn("temperature", ds_call["payload"])
        self.assertEqual(ds_call["payload"]["reasoning_effort"], "none")

        # 3) POST /api/chat/stream -> gemini_helium
        st3, hdrs3, raw3 = _invoke_studio_handler(
            srv,
            "POST",
            "/api/chat/stream",
            json_body={"message": "来一发爆裂魔法！", "model_profile": "gemini_helium"},
        )
        self.assertEqual(st3, 200)
        self.assertIn("application/x-ndjson", hdrs3.get("content-type", ""))
        ndjson_lines = [
            json.loads(line)
            for line in raw3.decode("utf-8").splitlines()
            if line.strip()
        ]
        done_evs = [ev for ev in ndjson_lines if ev.get("type") == "done"]
        self.assertEqual(len(done_evs), 1)
        self.assertEqual(done_evs[0]["model_profile"], "gemini_helium")
        self.assertEqual(done_evs[0]["model"], "gemini-helium")
        self.assertEqual(done_evs[0]["reasoning_effort"], "minimal")
        self.assertEqual(len(pool.stream_calls), 1)
        self.assertEqual(
            pool.stream_calls[0]["url"],
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        )
        self.assertEqual(store.get_history()[-1]["user"], "来一发爆裂魔法！")
        self.assertNotIn(rag_block, store.get_history()[-1]["user"])

    def test_unknown_and_non_string_model_profile_rejected_400_no_fallback(self) -> None:
        pool = _FakeKeepAlivePool()
        client = llm_client.StatelessLLMClient(pool=pool)  # type: ignore[arg-type]
        store = memory_store.MemoryStore(max_turns=10)
        srv = _InProcessServer(client, store=store)

        # Unknown model_profile on /api/chat -> 400 INVALID_REQUEST, 0 upstream calls, epoch untouched
        st1, _, raw1 = _invoke_studio_handler(
            srv,
            "POST",
            "/api/chat",
            json_body={"message": "hello", "model_profile": "gpt_nonexistent"},
        )
        self.assertEqual(st1, 400)
        self.assertEqual(json.loads(raw1.decode("utf-8"))["error_code"], "INVALID_REQUEST")
        self.assertEqual(len(pool.sync_calls), 0)
        self.assertEqual(srv.chat_epoch, 0)
        self.assertEqual(len(store), 0)

        # Unknown model_profile on /api/chat/stream -> 400 INVALID_REQUEST, 0 upstream calls
        st2, _, raw2 = _invoke_studio_handler(
            srv,
            "POST",
            "/api/chat/stream",
            json_body={"message": "hello", "model_profile": "gpt_nonexistent"},
        )
        self.assertEqual(st2, 400)
        self.assertEqual(json.loads(raw2.decode("utf-8"))["error_code"], "INVALID_REQUEST")
        self.assertEqual(len(pool.stream_calls), 0)
        self.assertEqual(srv.chat_epoch, 0)

        # Non-string model_profile -> 400 INVALID_REQUEST
        for bad_val in (123, True, ["gemini_helium"], {"id": "deepseek"}):
            st_ns, _, raw_ns = _invoke_studio_handler(
                srv,
                "POST",
                "/api/chat",
                json_body={"message": "hello", "model_profile": bad_val},
            )
            self.assertEqual(st_ns, 400, f"Expected 400 for model_profile={bad_val!r}")
            self.assertEqual(json.loads(raw_ns.decode("utf-8"))["error_code"], "INVALID_REQUEST")

        # Omitted / None / empty string -> default deepseek succeeds
        for empty_val in (None, "", "  "):
            st_ok, _, raw_ok = _invoke_studio_handler(
                srv,
                "POST",
                "/api/chat",
                json_body={"message": "hi", "model_profile": empty_val},
            )
            self.assertEqual(st_ok, 200)
            self.assertEqual(json.loads(raw_ok.decode("utf-8"))["model_profile"], "deepseek")

    def test_legacy_no_arg_get_runtime_config_stub_compatibility(self) -> None:
        """Mirror test_task7_costume_system.StubLLMClient defining get_runtime_config(self) with no args."""

        class _LegacyNoArgStub(llm_client.StatelessLLMClient):
            def get_runtime_config(self) -> llm_client.LLMRuntimeConfig:  # type: ignore[override]
                return llm_client.LLMRuntimeConfig(
                    provider="mock",
                    base_url="https://stub.invalid/v1",
                    endpoint="https://stub.invalid/v1/chat/completions",
                    model="stub-model",
                    temperature=0.7,
                    max_tokens=1024,
                    timeout_s=10.0,
                    max_history_turns=10,
                    max_segments=6,
                    ja_max_chars_hint=90,
                    subtitle_fade_delay_ms=3500,
                    tts_error_hold_ms=1800,
                    api_key="",
                    api_key_configured=False,
                    persona_file="prompts/persona.txt",
                    error_messages=dict(llm_client.DEFAULT_ERROR_MESSAGES),
                )

        srv = _InProcessServer(_LegacyNoArgStub())
        st_cfg, _, raw_cfg = _invoke_studio_handler(srv, "GET", "/api/llm/config")
        self.assertEqual(st_cfg, 200)
        self.assertEqual(json.loads(raw_cfg.decode("utf-8"))["model"], "stub-model")

        st_chat, _, raw_chat = _invoke_studio_handler(
            srv, "POST", "/api/chat", json_body={"message": "你好"}
        )
        self.assertEqual(st_chat, 200)
        self.assertTrue(json.loads(raw_chat.decode("utf-8"))["ok"])

        st_stream, _, raw_stream = _invoke_studio_handler(
            srv, "POST", "/api/chat/stream", json_body={"message": "你好"}
        )
        self.assertEqual(st_stream, 200)
        evs = [json.loads(ln) for ln in raw_stream.decode("utf-8").splitlines() if ln.strip()]
        self.assertTrue(any(e.get("type") == "done" and e.get("ok") for e in evs))

    def test_unrelated_internal_type_error_not_swallowed_into_fallback(self) -> None:
        """An internal TypeError inside get_runtime_config must NOT silently fall back to DeepSeek."""

        class _BrokenTypeErrorClient(llm_client.StatelessLLMClient):
            def get_runtime_config(self, model_profile: str | None = None) -> llm_client.LLMRuntimeConfig:
                if model_profile == "gemini_helium":
                    raise TypeError("internal bug: cannot add int and str")
                return super().get_runtime_config(model_profile=model_profile)

        srv = _InProcessServer(_BrokenTypeErrorClient())
        st_cfg, _, raw_cfg = _invoke_studio_handler(
            srv, "GET", "/api/llm/config?model_profile=gemini_helium"
        )
        self.assertEqual(st_cfg, 500)
        self.assertFalse(json.loads(raw_cfg.decode("utf-8"))["ok"])

        with self.assertRaises(TypeError):
            _invoke_studio_handler(
                srv,
                "POST",
                "/api/chat",
                json_body={"message": "hi", "model_profile": "gemini_helium"},
            )

    def test_gemini_flash_profile_routing_clamping_and_stream(self) -> None:
        # Clamping checks: none/minimal/xhigh/None/invalid clamp to low on gemini-3.8-flash
        for model_name in ("gemini-3.8-flash", "models/gemini-3.8-flash"):
            for valid_effort in ("low", "medium", "high"):
                cfg_valid = llm_client.LLMRuntimeConfig(
                    provider="openai_compatible",
                    base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                    endpoint="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                    model=model_name,
                    temperature=1.0,
                    max_tokens=4096,
                    timeout_s=30.0,
                    max_history_turns=10,
                    max_segments=6,
                    ja_max_chars_hint=100,
                    subtitle_fade_delay_ms=3500,
                    tts_error_hold_ms=1800,
                    api_key=FAKE_GEMINI_KEY,
                    api_key_configured=True,
                    persona_file="prompts/persona.txt",
                    error_messages=dict(llm_client.DEFAULT_ERROR_MESSAGES),
                    model_profile="gemini_flash",
                    reasoning_effort=valid_effort,
                    send_temperature=False,
                    missing_api_key_hint="GEMINI_API_KEY",
                )
                payload_v = llm_client.StatelessLLMClient._build_openai_request_payload(
                    [{"role": "user", "content": "hi"}], cfg_valid
                )
                self.assertEqual(payload_v["reasoning_effort"], valid_effort)
                self.assertNotIn("temperature", payload_v)
                self.assertEqual(payload_v["response_format"], {"type": "json_object"})
            for bad_effort in (None, "", "none", "minimal", "xhigh", "invalid_tier"):
                cfg_direct = llm_client.LLMRuntimeConfig(
                    provider="openai_compatible",
                    base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                    endpoint="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                    model=model_name,
                    temperature=1.0,
                    max_tokens=4096,
                    timeout_s=30.0,
                    max_history_turns=10,
                    max_segments=6,
                    ja_max_chars_hint=100,
                    subtitle_fade_delay_ms=3500,
                    tts_error_hold_ms=1800,
                    api_key=FAKE_GEMINI_KEY,
                    api_key_configured=True,
                    persona_file="prompts/persona.txt",
                    error_messages=dict(llm_client.DEFAULT_ERROR_MESSAGES),
                    model_profile="gemini_flash",
                    reasoning_effort=bad_effort,
                    send_temperature=False,
                    missing_api_key_hint="GEMINI_API_KEY",
                )
                payload = llm_client.StatelessLLMClient._build_openai_request_payload(
                    [{"role": "user", "content": "hi"}], cfg_direct
                )
                self.assertEqual(payload["reasoning_effort"], "low")
                self.assertNotIn("temperature", payload)
                self.assertEqual(payload["response_format"], {"type": "json_object"})

        # Legacy gemini-3.6-flash clamping stays intact when overridden manually
        for bad_36 in (None, "", "none", "xhigh", "invalid_tier"):
            self.assertEqual(
                llm_client._normalize_reasoning_effort(bad_36, model="gemini-3.6-flash", fallback="minimal"),
                "minimal",
            )

        # End-to-end /api/chat & /api/chat/stream routing for gemini_flash
        pool = _FakeKeepAlivePool()
        client = llm_client.StatelessLLMClient(pool=pool)  # type: ignore[arg-type]
        srv = _InProcessServer(client)

        st1, _, raw1 = _invoke_studio_handler(
            srv,
            "POST",
            "/api/chat",
            json_body={"message": "你好惠惠！", "model_profile": "gemini_flash"},
        )
        self.assertEqual(st1, 200)
        d1 = json.loads(raw1.decode("utf-8"))
        self.assertTrue(d1["ok"])
        self.assertEqual(d1["model"], "gemini-3.8-flash")
        self.assertEqual(d1["model_profile"], "gemini_flash")
        self.assertEqual(d1["reasoning_effort"], "low")
        self.assertEqual(pool.sync_calls[0]["payload"]["model"], "gemini-3.8-flash")
        self.assertEqual(pool.sync_calls[0]["payload"]["reasoning_effort"], "low")
        self.assertNotIn("temperature", pool.sync_calls[0]["payload"])
        self.assertEqual(
            pool.sync_calls[0]["headers"]["Authorization"],
            f"Bearer {FAKE_GEMINI_KEY}",
        )

        st2, _, raw2 = _invoke_studio_handler(
            srv,
            "POST",
            "/api/chat/stream",
            json_body={"message": "再来一句！", "model_profile": "gemini_flash"},
        )
        self.assertEqual(st2, 200)
        evs = [json.loads(ln) for ln in raw2.decode("utf-8").splitlines() if ln.strip()]
        done = [e for e in evs if e.get("type") == "done"][-1]
        self.assertEqual(done["model"], "gemini-3.8-flash")
        self.assertEqual(done["model_profile"], "gemini_flash")
        self.assertEqual(done["reasoning_effort"], "low")
        self.assertEqual(pool.stream_calls[0]["payload"]["reasoning_effort"], "low")

        # Anti-fufun runtime sanitizer checks
        seg_a, err_a = llm_client.validate_and_normalize_segment(
            {
                "ja": "ふふん、総費用がゼロ表示ではありませんか！",
                "zh": "哼哼，总费用居然显示是零！",
                "emotion": "proud",
                "lang": "ja",
            }
        )
        self.assertEqual(err_a, "")
        assert seg_a is not None
        self.assertEqual(seg_a["ja"], "総費用がゼロ表示ではありませんか！")
        self.assertEqual(seg_a["zh"], "总费用居然显示是零！")

        for raw_ja_tic in (
            "ふっふーん、当然ですよ！",
            "ふふっ、お任せください！",
            "フフン、朝飯前です！",
            "ふ、ふふん、見ていてください！",
            "……ふふ、なかなかですね。",
        ):
            seg_t, err_t = llm_client.validate_and_normalize_segment(
                {"ja": raw_ja_tic, "zh": "哼哼，交给我吧！", "emotion": "proud", "lang": "ja"}
            )
            self.assertEqual(err_t, "")
            assert seg_t is not None
            self.assertNotIn("ふふん", seg_t["ja"])
            self.assertNotIn("フフン", seg_t["ja"])
            self.assertFalse(seg_t["ja"].startswith("ふふ"))
            self.assertEqual(seg_t["zh"], "交给我吧！")

        seg_only, err_only = llm_client.validate_and_normalize_segment(
            {"ja": "ふふん！", "zh": "看好了！", "emotion": "proud", "lang": "ja"}
        )
        self.assertEqual(err_only, "")
        assert seg_only is not None
        self.assertEqual(seg_only["ja"], "ほう！")

        seg_safe, err_safe = llm_client.validate_and_normalize_segment(
            {"ja": "ふふくですが仕方ありません。", "zh": "虽然不服但也没办法。", "emotion": "angry", "lang": "ja"}
        )
        self.assertEqual(err_safe, "")
        assert seg_safe is not None
        self.assertEqual(seg_safe["ja"], "ふふくですが仕方ありません。")

    def test_gemini_helium_profile_routing_effort_clamping_and_stream(self) -> None:
        # Gemini Helium supports minimal/low/medium/high/xhigh and clamps none/empty/invalid to minimal
        for model_name in ("gemini-helium", "models/gemini-helium"):
            for valid_effort in ("minimal", "low", "medium", "high", "xhigh"):
                cfg_valid = llm_client.LLMRuntimeConfig(
                    provider="openai_compatible",
                    base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                    endpoint="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                    model=model_name,
                    temperature=1.0,
                    max_tokens=4096,
                    timeout_s=30.0,
                    max_history_turns=10,
                    max_segments=6,
                    ja_max_chars_hint=100,
                    subtitle_fade_delay_ms=3500,
                    tts_error_hold_ms=1800,
                    api_key=FAKE_GEMINI_KEY,
                    api_key_configured=True,
                    persona_file="prompts/persona.txt",
                    error_messages=dict(llm_client.DEFAULT_ERROR_MESSAGES),
                    model_profile="gemini_helium",
                    reasoning_effort=valid_effort,
                    send_temperature=False,
                    missing_api_key_hint="GEMINI_API_KEY",
                )
                payload = llm_client.StatelessLLMClient._build_openai_request_payload(
                    [{"role": "user", "content": "hi"}], cfg_valid
                )
                self.assertEqual(payload["reasoning_effort"], valid_effort)
                self.assertNotIn("temperature", payload)
                self.assertEqual(payload["response_format"], {"type": "json_object"})

            for clamped_effort in (None, "", "none", "invalid_tier"):
                cfg_clamped = llm_client.LLMRuntimeConfig(
                    provider="openai_compatible",
                    base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                    endpoint="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                    model=model_name,
                    temperature=1.0,
                    max_tokens=4096,
                    timeout_s=30.0,
                    max_history_turns=10,
                    max_segments=6,
                    ja_max_chars_hint=100,
                    subtitle_fade_delay_ms=3500,
                    tts_error_hold_ms=1800,
                    api_key=FAKE_GEMINI_KEY,
                    api_key_configured=True,
                    persona_file="prompts/persona.txt",
                    error_messages=dict(llm_client.DEFAULT_ERROR_MESSAGES),
                    model_profile="gemini_helium",
                    reasoning_effort=clamped_effort,
                    send_temperature=False,
                    missing_api_key_hint="GEMINI_API_KEY",
                )
                payload = llm_client.StatelessLLMClient._build_openai_request_payload(
                    [{"role": "user", "content": "hi"}], cfg_clamped
                )
                self.assertEqual(payload["reasoning_effort"], "minimal")

        # Env overrides: LLM_GEMINI_HELIUM_MODEL & LLM_GEMINI_HELIUM_REASONING_EFFORT
        cfg_env = llm_client.load_runtime_config(
            env_file=self.env_file,
            environ={
                "GEMINI_API_KEY": FAKE_GEMINI_KEY,
                "LLM_GEMINI_HELIUM_MODEL": "gemini-helium",
                "LLM_GEMINI_HELIUM_REASONING_EFFORT": "low",
            },
            model_profile="gemini_helium",
        )
        self.assertEqual(cfg_env.model, "gemini-helium")
        self.assertEqual(cfg_env.reasoning_effort, "low")

        # End-to-end /api/llm/config, /api/chat & /api/chat/stream routing for gemini_helium
        pool = _FakeKeepAlivePool()
        client = llm_client.StatelessLLMClient(pool=pool)  # type: ignore[arg-type]
        srv = _InProcessServer(client)

        st_cfg, _, raw_cfg = _invoke_studio_handler(
            srv, "GET", "/api/llm/config?model_profile=gemini_helium"
        )
        self.assertEqual(st_cfg, 200)
        cfg_h = json.loads(raw_cfg.decode("utf-8"))
        self.assertEqual(cfg_h["model_profile"], "gemini_helium")
        self.assertEqual(cfg_h["model"], "gemini-helium")
        self.assertEqual(cfg_h["reasoning_effort"], "minimal")
        self.assertEqual(cfg_h["rag_inject_mode"], "user_prefix")
        self.assertEqual(cfg_h["max_tokens"], 4096)

        st1, _, raw1 = _invoke_studio_handler(
            srv,
            "POST",
            "/api/chat",
            json_body={"message": "你好惠惠！", "model_profile": "gemini_helium"},
        )
        self.assertEqual(st1, 200)
        d1 = json.loads(raw1.decode("utf-8"))
        self.assertTrue(d1["ok"])
        self.assertEqual(d1["model"], "gemini-helium")
        self.assertEqual(d1["model_profile"], "gemini_helium")
        self.assertEqual(d1["reasoning_effort"], "minimal")
        self.assertEqual(pool.sync_calls[0]["payload"]["model"], "gemini-helium")
        self.assertEqual(pool.sync_calls[0]["payload"]["reasoning_effort"], "minimal")
        self.assertNotIn("temperature", pool.sync_calls[0]["payload"])
        self.assertEqual(
            pool.sync_calls[0]["headers"]["Authorization"],
            f"Bearer {FAKE_GEMINI_KEY}",
        )

        st2, _, raw2 = _invoke_studio_handler(
            srv,
            "POST",
            "/api/chat/stream",
            json_body={"message": "再来一句！", "model_profile": "gemini_helium"},
        )
        self.assertEqual(st2, 200)
        evs = [json.loads(ln) for ln in raw2.decode("utf-8").splitlines() if ln.strip()]
        done = [e for e in evs if e.get("type") == "done"][-1]
        self.assertEqual(done["model"], "gemini-helium")
        self.assertEqual(done["model_profile"], "gemini_helium")
        self.assertEqual(done["reasoning_effort"], "minimal")
        self.assertEqual(pool.stream_calls[0]["payload"]["model"], "gemini-helium")
        self.assertEqual(pool.stream_calls[0]["payload"]["reasoning_effort"], "minimal")


if __name__ == "__main__":
    unittest.main()
