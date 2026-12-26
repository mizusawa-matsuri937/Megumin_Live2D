"""Offline SSE contracts. No real frames, providers, TTS, accounts or databases."""
import http.client
import json
import socket
import unittest
from unittest.mock import Mock, patch

from suite_task13_perf_token_and_l4_voice import _FakePooledStream
import llm_client
import importlib
l3_stream = importlib.import_module("l3_stream")


LINE = {"lang": "ja", "ja": "戻った！", "zh": "回来了！", "emotion": "happy"}
TEXT = json.dumps({"visual_gist": "地点不明", "segments": [LINE, LINE]}, ensure_ascii=False)


def event(item):
    return b"data: " + json.dumps(item, ensure_ascii=False).encode() + b"\r\n\r\n"


def response(text, status="completed"):
    return {"status": status,
            "output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}],
            "usage": {"input_tokens": 14, "total_tokens": 86}}


def packets(model, text=TEXT):
    cut = text.find("},") + 2
    a, b = text[:cut], text[cut:]
    if model.startswith("gemini"):
        url = "https://generativelanguage.googleapis.com/v1beta/models/" + model + ":generateContent"
        body = {"contents": [{"parts": [{"inlineData": {"data": "synthetic"}}]}]}
        head = event({"candidates": [{"content": {"parts": [{"text": TEXT, "thought": True}, {"text": a}]}}],
                      "usageMetadata": {"promptTokenCount": 14, "totalTokenCount": 16}})
        tail = event({"candidates": [{"content": {"parts": [{"text": b}]}, "finishReason": "STOP"}],
                      "usageMetadata": {"promptTokenCount": 14, "totalTokenCount": 86}})
    elif model.startswith("deepseek"):
        url = "https://api.deepseek.com/v1/chat/completions"
        body = {"model": model, "messages": [{"content": [{"type": "image_url", "image_url": {"url": "synthetic"}}]}]}
        head = event({"choices": [{"delta": {"reasoning_content": TEXT, "content": a}}]})
        tail = (event({"choices": [{"delta": {"content": b}, "finish_reason": "stop"}]})
                + event({"choices": [], "usage": {"prompt_tokens": 14, "total_tokens": 86}})
                + b"data: [DONE]\n\n")
    else:
        url = "https://api.openai.com/v1/responses"
        body = {"model": model, "input": [{"content": [{"type": "input_image", "image_url": "synthetic"}]}],
                "store": False}
        head = event({"type": "response.output_text.delta", "delta": a})
        tail = (event({"type": "response.output_text.delta", "delta": b})
                + event({"type": "response.output_text.done", "text": text})
                + event({"type": "response.completed", "response": response(text)}))
    return url, body, head, tail


class L3Stream(unittest.TestCase):
    def setUp(self):
        counters = patch.object(llm_client.ModelCall, "_counts", {})
        counters.start()
        self.addCleanup(counters.stop)

    def test_all_profiles_one_request_first_complete_segment_before_tail(self):
        for spec in llm_client.DEFAULT_MODEL_PROFILES.values():
            model = spec["model"]
            with self.subTest(model=model):
                url, payload, head, tail = packets(model)
                stream = _FakePooledStream(head + tail)
                pool = Mock()
                pool.open_stream.return_value = stream
                seen = []
                meter = llm_client.ModelCall("l3", model, images=1)
                status, _, result = l3_stream.request(
                    pool, url, {}, payload, 5, meter=meter,
                    on_first_segment=lambda seg: seen.append((seg, stream._buf.tell())),
                )
                self.assertEqual(status, 200)
                self.assertEqual(seen, [(LINE, len(head))])
                self.assertTrue(stream.finished)
                self.assertFalse(stream.aborted)
                pool.open_stream.assert_called_once()
                pool.request.assert_not_called()
                call = pool.open_stream.call_args
                self.assertEqual(call.args[1], url.replace(":generateContent", ":streamGenerateContent?alt=sse"))
                sent = json.loads(call.kwargs["body"])
                self.assertEqual(call.kwargs["headers"]["Accept"], "text/event-stream")
                envelope = json.loads(result)
                if "contents" in payload:
                    self.assertEqual(sent, payload)
                    self.assertEqual(envelope["candidates"][0]["content"]["parts"][0]["text"], TEXT)
                else:
                    self.assertTrue(sent["stream"])
                    self.assertEqual(sent["model"], model)
                    self.assertEqual(llm_client._extract_choice_content(envelope), TEXT)
                    if "messages" in payload:
                        self.assertTrue(sent["stream_options"]["include_usage"])
                    else:
                        self.assertFalse(sent["store"])
                row = llm_client.ModelCall.snapshot()["by_source"][meter.key]
                self.assertEqual((row["reported"], row["input_tokens"], row["total_tokens"]), (1, 14, 86))

    def test_silence_and_tool_call_do_not_prime_voice(self):
        for text in ('{"visual_gist":"test","segments":[]}', '{"visual_gist":"test","tool_call":{"name":"x"}}'):
            url, payload, head, tail = packets("chat-latest", text)
            pool, callback = Mock(), Mock()
            pool.open_stream.return_value = _FakePooledStream(head + tail)
            _, _, raw = l3_stream.request(pool, url, {}, payload, 5, meter=Mock(), on_first_segment=callback)
            callback.assert_not_called()
            self.assertEqual(llm_client._extract_choice_content(json.loads(raw)), text)

    def test_real_pool_chunked_response_and_split_utf8(self):
        # socketpair exercises stdlib HTTP parsing with no listener or network.
        agent_brain = importlib.import_module("agent_brain")
        for model in ("deepseek-flash", "gemini-3.8-flash", "gpt-6-luna"):
            with self.subTest(model=model):
                url, body, head, tail = packets(model)
                if "contents" in body:
                    body["systemInstruction"] = {"parts": [{"text": "test"}]}
                client, peer = socket.socketpair()
                self.addCleanup(client.close)
                self.addCleanup(peer.close)
                client.settimeout(1)
                conn = http.client.HTTPConnection("invalid.example")
                conn.sock = client
                data = b": keep-alive\r\n\r\n" + head + tail
                peer.sendall(b"HTTP/1.1 200 OK\r\ncontent-type: text/event-stream; charset=utf-8\r\n"
                             b"Transfer-Encoding: chunked\r\n\r\n"
                             + b"".join(b"1\r\n" + bytes([byte]) + b"\r\n" for byte in data)
                             + b"0\r\n\r\n")
                pool = llm_client.KeepAliveHTTPSPool()
                self.addCleanup(pool.close_all)
                first = []
                with patch.object(pool, "_acquire", return_value=(conn, False)):
                    (status, _, raw), meter = agent_brain._post_vision(
                        pool, url, {}, body, 2, (0.0,), model=model, purpose="proactive",
                        on_first_segment=first.append)
                self.assertEqual(status, 200)
                self.assertTrue(meter.reported)
                self.assertEqual(llm_client.ModelCall.snapshot()["by_source"][meter.key]["images"], 1)
                self.assertEqual(first, [LINE])
                packet = json.loads(raw)
                received = (packet["candidates"][0]["content"]["parts"][0]["text"]
                            if "contents" in body else llm_client._extract_choice_content(packet))
                self.assertEqual(received, TEXT)

    def test_polling_does_not_query_hub_per_token(self):
        url, payload, _, _ = packets("chat-latest")
        chunks = b"".join(event({"type": "response.output_text.delta", "delta": ch}) for ch in TEXT)
        chunks += event({"type": "response.completed", "response": response(TEXT)})
        pool, abort = Mock(), Mock(return_value=False)
        pool.open_stream.return_value = _FakePooledStream(chunks)
        with patch("l3_stream.time.monotonic", return_value=1.0):
            l3_stream.request(pool, url, {}, payload, 5, meter=Mock(), abort_check=abort,
                              on_first_segment=Mock())
        self.assertEqual(abort.call_count, 4)  # send, headers, speculative segment, completion

    def test_incomplete_or_failed_response_cannot_be_published(self):
        for model in ("deepseek-flash", "gemini-helium", "chat-latest"):
            url, payload, head, _ = packets(model)
            with self.subTest(model=model):
                pool = Mock()
                stream = pool.open_stream.return_value = _FakePooledStream(head)
                with self.assertRaises(ConnectionError):
                    l3_stream.request(pool, url, {}, payload, 5, meter=Mock())
                self.assertTrue(stream.aborted)
                self.assertFalse(stream.finished)
                pool.open_stream.assert_called_once()
                pool.request.assert_not_called()
        meter = Mock()
        stream = pool.open_stream.return_value = _FakePooledStream(
            head + event({"type": "response.incomplete", "response": response(TEXT, "incomplete")}))
        with self.assertRaises(ConnectionError):
            l3_stream.request(pool, url, {}, payload, 5, meter=meter)
        meter.report.assert_called_once()
        self.assertTrue(stream.aborted)

    def test_cancel_expired_frame_before_first_segment_or_upload(self):
        url, payload, head, tail = packets("chat-latest")
        pool, callback = Mock(), Mock()
        stream = pool.open_stream.return_value = _FakePooledStream(head + tail)
        with self.assertRaises(ConnectionAbortedError):
            l3_stream.request(pool, url, {}, payload, 5, meter=Mock(), abort_check=lambda: True)
        pool.open_stream.assert_not_called()
        with self.assertRaises(ConnectionAbortedError):
            l3_stream.request(pool, url, {}, payload, 5, meter=Mock(),
                              abort_check=lambda: stream._buf.tell() >= len(head), on_first_segment=callback)
        self.assertTrue(stream.aborted)
        callback.assert_not_called()

    def test_no_retry_on_http_error_or_server_returning_json(self):
        url, payload, *_ = packets("chat-latest")
        for status in (200, 400):
            pool = Mock()
            raw = json.dumps(response(TEXT)).encode() if status == 200 else b"private upstream echo"
            stream = pool.open_stream.return_value = _FakePooledStream(raw, status=status)
            stream.headers = {"Content-Type": "application/json"}
            actual, _, result = l3_stream.request(pool, url, {}, payload, 5, meter=Mock())
            self.assertEqual((actual, result), (status, raw if status == 200 else b""))
            pool.open_stream.assert_called_once()
            pool.request.assert_not_called()
