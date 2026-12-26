"""Step 1 L3 low-latency streaming early-publish, inline frame merge, and recall tests.

All tests run strictly offline with isolated temporary directories and synthetic payloads.
"""
from __future__ import annotations

import base64
import importlib
import io
import json
import pathlib
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

import llm_client
from suite_l3_play import sequence
from suite_l3_stream import event, packets, response
from suite_task13_perf_token_and_l4_voice import (
    _FakePooledStream,
    _IsolatedApp,
    _RecordingPool,
    _invoke_json,
)

l3_stream = importlib.import_module("l3_stream")
activity_library = importlib.import_module("activity_library")
activity_memory = importlib.import_module("activity_memory")


class _DelayedChunkStream:
    """Fake pooled stream yielding timed chunks to verify early SSE release before envelope tail."""

    def __init__(self, chunks_with_delays: list[tuple[bytes, float]], status: int = 200):
        self._items = list(chunks_with_delays)
        self._idx = 0
        self.status = status
        self.headers = {"Content-Type": "text/event-stream"}
        self.fp = None
        self.sock = None
        self.finished = False
        self.aborted = False

    def has_buffered(self) -> bool:
        return True

    def read1(self) -> bytes:
        if self._idx >= len(self._items):
            return b""
        data, delay = self._items[self._idx]
        self._idx += 1
        if delay > 0:
            time.sleep(delay)
        return data

    def readline(self) -> bytes:
        return self.read1()

    def drain_eof_quickly(self) -> bool:
        return True

    def finish(self, *, reusable: bool = True) -> None:
        self.finished = True

    def abort(self) -> None:
        self.aborted = True


class L3LowLatencyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.now = 1_950_000_000.0
        self.pool = _RecordingPool()
        self.app = _IsolatedApp(
            self.root, pool=self.pool, now_fn=lambda: self.now, deepseek_model="deepseek-flash"
        )
        self.addCleanup(self.app.close)
        with self.app.env_file.open("a", encoding="utf-8") as f:
            f.write("OPENAI_API_KEY=isolated-test-key\n")
        self.hub = self.app.realtime_hub
        self.brain = self.app.agent_brain
        self.assertEqual(
            self.hub.update_sync_state({"screen_mode": "L3", "model_profile": "openai_terra"})[0],
            200,
        )

    def _stage_inline_payload(self, count=3, *, title="星穹剑语 第1集", ocr_text="星穹剑语 莉娜"):
        images, staged_body = sequence(count)
        return images, {
            "client_id": "pet-main",
            "captured_at": self.now,
            "event_type": "visual_change",
            "screen_mode": "L3",
            "event_context": "IINA 的近期画面",
            "is_fullscreen": True,
            "voice_override": "allow_voice",
            "frontmost_category": "video",
            "app_name": "IINA",
            "bundle_id": "com.colliderli.iina",
            "window_title": title,
            "frame_diff_score": 0.32,
            "model_profile": self.hub.state.model_profile,
            "ocr_text": ocr_text,
            "inline_frame": staged_body,
        }

    def test_early_publish_before_tail_with_zh_and_ja_and_lock_free_commit(self):
        for lang_mode, seg0, seg1 in (
            (
                "ja",
                {"lang": "ja", "ja": "すごい反撃です！", "zh": "好厉害的反击！", "emotion": "excited"},
                {"lang": "ja", "ja": "次も気をつけて！", "zh": "下一击也要小心！", "emotion": "proud"},
            ),
            (
                "zh",
                {"lang": "zh", "ja": "", "zh": "魔力一下子涨回来了！", "emotion": "surprised"},
                {"lang": "zh", "ja": "", "zh": "莉娜干得漂亮！", "emotion": "happy"},
            ),
        ):
            with self.subTest(lang_mode=lang_mode):
                self.hub.update_sync_state({"voice_lang_mode": lang_mode, "model_profile": "openai_terra"})
                _, sub, _ = self.hub.subscribe("pet-main", "pet")
                self.hub.update_lease(client_id="pet-main", client_kind="pet", action="acquire")

                envelope_obj = {
                    "segments": [seg0, seg1],
                    "visual_gist": "莉娜反击魔兽成功，魔力回到90%",
                    "next_look_s": 2.5,
                    "continuity": {
                        "topic": "星穹剑语",
                        "notes": {"莉娜": "银发红蝴蝶结，持翠绿法杖，反击成功"},
                    },
                }
                full_text = json.dumps(envelope_obj, ensure_ascii=False, separators=(",", ":"))
                cut1 = full_text.index("},") + 2
                cut2 = full_text.index('],"visual_gist"') + 1
                part1 = full_text[:cut1]
                part2 = full_text[cut1:cut2]
                part3 = full_text[cut2:]

                # Segment 0 arrives quickly (0.05s); segment 1 after 0.15s; heavy tail delayed 0.45s.
                chunks = [
                    (event({"type": "response.output_text.delta", "delta": part1}), 0.05),
                    (event({"type": "response.output_text.delta", "delta": part2}), 0.15),
                    (
                        event({"type": "response.output_text.delta", "delta": part3})
                        + event({"type": "response.completed", "response": response(full_text)}),
                        0.45,
                    ),
                ]
                pool = mock.Mock(spec=llm_client.KeepAliveHTTPSPool)
                pool.open_stream.return_value = _DelayedChunkStream(chunks)
                self.app.llm_client._pool = pool

                sse_times: list[tuple[str | None, float, dict]] = []
                stop_reader = threading.Event()

                def _drain():
                    while not stop_reader.is_set():
                        try:
                            frame = sub.queue.get(timeout=0.02)
                        except Exception:
                            continue
                        if frame is None:
                            break
                        if frame.get("type") == "proactive_utterance":
                            p = frame["payload"]
                            sse_times.append((p.get("phase"), time.monotonic(), p))
                            # Simulate client starting playback on stream_start (must NOT self-abort!)
                            if p.get("phase") == "stream_start":
                                self.hub.update_activity({"client_id": "pet-main", "audio_playing": True})

                reader = threading.Thread(target=_drain, daemon=True)
                reader.start()
                t0 = time.monotonic()
                _, trigger_body = self._stage_inline_payload()
                code, res = _invoke_json(self.app, "POST", "/api/proactive/trigger", trigger_body)
                t_end = time.monotonic() - t0
                time.sleep(0.05)
                stop_reader.set()
                reader.join(timeout=1.0)
                self.hub.update_activity({"client_id": "pet-main", "audio_playing": False})

                self.assertEqual(code, 200)
                self.assertTrue(res["accepted"])
                self.assertEqual(res.get("next_look_s"), 2.5)
                self.assertEqual(len(res["segments"]), 2)
                self.assertEqual([p for p, _, _ in sse_times], ["stream_start", "stream_append", "stream_done"])
                first_sse_dt = sse_times[0][1] - t0
                # First segment must publish long before the 0.65s full envelope finishes!
                self.assertLess(first_sse_dt, 0.30)
                self.assertGreater(t_end - first_sse_dt, 0.35)
                # All 3 SSE phases share one utterance_id and never double-publish full packet.
                self.assertEqual(len({p["utterance_id"] for _, _, p in sse_times}), 1)
                # Memory and continuity committed cleanly outside hub._lock.
                self.assertIn("星穹剑语", json.dumps(self.brain.activity_library.listing(), ensure_ascii=False))
                self.assertEqual(self.brain.staging_pool.count(), 0)

    def test_cancel_before_first_segment_emits_zero_sse_and_zero_memory(self):
        for cancel_kind in ("window", "L0", "user_turn"):
            with self.subTest(cancel_kind=cancel_kind):
                self.hub.update_sync_state({"screen_mode": "L3", "model_profile": "openai_terra"})
                _, sub, _ = self.hub.subscribe("pet-main", "pet")
                self.hub.update_lease(client_id="pet-main", client_kind="pet", action="acquire")
                envelope_obj = {
                    "segments": [{"lang": "zh", "ja": "", "zh": "不应发出！", "emotion": "happy"}],
                    "visual_gist": "不应落库",
                    "next_look_s": 2.0,
                }
                full_text = json.dumps(envelope_obj, ensure_ascii=False, separators=(",", ":"))
                half = full_text[:15]
                rest = full_text[15:]

                hub_ref = self.hub
                brain_ref = self.brain
                app_ref = self.app

                class _CancelMidStream(_DelayedChunkStream):
                    def read1(self) -> bytes:
                        if self._idx == 1:
                            if cancel_kind == "window":
                                brain_ref.invalidate_screen(captured_at=self_now + 0.1)
                            elif cancel_kind == "L0":
                                hub_ref.update_sync_state({"screen_mode": "L0"})
                            else:
                                app_ref.chat_epoch += 1
                        return super().read1()

                self_now = self.now
                self.brain.clear_proactive_memory()

                chunks = [
                    (event({"type": "response.output_text.delta", "delta": half}), 0.0),
                    (
                        event({"type": "response.output_text.delta", "delta": rest})
                        + event({"type": "response.completed", "response": response(full_text)}),
                        0.0,
                    ),
                ]
                pool = mock.Mock(spec=llm_client.KeepAliveHTTPSPool)
                pool.open_stream.return_value = _CancelMidStream(chunks)
                self.app.llm_client._pool = pool

                _, trigger_body = self._stage_inline_payload()
                code, res = _invoke_json(self.app, "POST", "/api/proactive/trigger", trigger_body)
                self.assertEqual(code, 200)
                self.assertFalse(res["accepted"])
                emitted = [e for e in list(sub.queue.queue) if e and e.get("type") == "proactive_utterance"]
                self.assertEqual(emitted, [])
                self.assertFalse(self.brain.proactive_memory.snapshot())

    def test_l3_stream_resilience_gemini_null_content_and_eof_without_done(self):
        # 1. Gemini safety block returning content: null must not raise AttributeError.
        url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
        payload = {"contents": [{"parts": [{"text": "hi"}]}]}
        text = json.dumps({"segments": [], "visual_gist": "平静"}, ensure_ascii=False)
        wire = (
            event({"candidates": [{"content": None}]})
            + b"data: not-json-heartbeat\r\n\r\n"
            + event({"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]})
        )
        pool = mock.Mock()
        pool.open_stream.return_value = _FakePooledStream(wire)
        status, _, raw = l3_stream.request(pool, url, {}, payload, 5, meter=mock.Mock())
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["candidates"][0]["content"]["parts"][0]["text"], text)

        # 2. OpenAI-compatible gateway closing cleanly on finish_reason="stop" without trailing [DONE].
        ds_url = "https://api.deepseek.com/v1/chat/completions"
        ds_payload = {"model": "deepseek-flash", "messages": [{"role": "user", "content": "hi"}]}
        ds_wire = event({"choices": [{"delta": {"content": text}, "finish_reason": "stop"}]})
        pool2 = mock.Mock()
        pool2.open_stream.return_value = _FakePooledStream(ds_wire)
        st2, _, raw2 = l3_stream.request(pool2, ds_url, {}, ds_payload, 5, meter=mock.Mock())
        self.assertEqual(st2, 200)
        self.assertEqual(llm_client._extract_choice_content(json.loads(raw2)), text)

        # 3. OpenAI Responses missing delta key does not raise KeyError.
        oa_url = "https://api.openai.com/v1/responses"
        oa_payload = {"model": "gpt-6.1-terra", "input": [{"role": "user", "content": "hi"}]}
        oa_wire = (
            event({"type": "response.output_text.delta"})
            + event({"type": "response.output_text.delta", "delta": text})
            + event({"type": "response.completed", "response": response(text)})
        )
        pool3 = mock.Mock()
        pool3.open_stream.return_value = _FakePooledStream(oa_wire)
        st3, _, raw3 = l3_stream.request(pool3, oa_url, {}, oa_payload, 5, meter=mock.Mock())
        self.assertEqual(st3, 200)
        self.assertEqual(llm_client._extract_choice_content(json.loads(raw3)), text)

        # 4. Real SocketIO chunked stream with a >0.6s server pause between chunks must never poison SocketIO.
        import http.client
        import socket as std_socket

        client_sock, peer_sock = std_socket.socketpair()
        self.addCleanup(client_sock.close)
        self.addCleanup(peer_sock.close)
        client_sock.settimeout(5.0)
        conn = http.client.HTTPConnection("invalid.example")
        conn.sock = client_sock
        chunk1 = event({"type": "response.created", "response": {"status": "in_progress"}})
        chunk2 = (
            event({"type": "response.output_text.delta", "delta": text})
            + event({"type": "response.completed", "response": response(text)})
        )

        def _slow_sender():
            peer_sock.sendall(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nTransfer-Encoding: chunked\r\n\r\n"
                + f"{len(chunk1):x}\r\n".encode()
                + chunk1
                + b"\r\n"
            )
            time.sleep(0.65)
            peer_sock.sendall(
                f"{len(chunk2):x}\r\n".encode() + chunk2 + b"\r\n0\r\n\r\n"
            )

        sender = threading.Thread(target=_slow_sender, daemon=True)
        sender.start()
        real_pool = llm_client.KeepAliveHTTPSPool()
        self.addCleanup(real_pool.close_all)
        with mock.patch.object(real_pool, "_acquire", return_value=(conn, False)):
            st4, _, raw4 = l3_stream.request(real_pool, oa_url, {}, oa_payload, 5, meter=mock.Mock())
        sender.join(timeout=2.0)
        self.assertEqual(st4, 200)
        self.assertEqual(llm_client._extract_choice_content(json.loads(raw4)), text)

    def test_inline_frame_single_http_security_and_l1_guard(self):
        # L1 must reject inline_frame without calling upstream LLM.
        self.hub.update_sync_state({"screen_mode": "L1"})
        _, body = self._stage_inline_payload()
        body["screen_mode"] = "L1"
        code, res = _invoke_json(self.app, "POST", "/api/proactive/trigger", body)
        self.assertEqual(code, 200)
        self.assertFalse(res["accepted"])
        self.assertEqual(res["skip_reason"], "screen_mode_l1")
        self.assertFalse(self.pool.chat_calls or self.pool.vision_calls)

        # Non-screen_auto source in inline_frame rejected with 400.
        self.hub.update_sync_state({"screen_mode": "L3"})
        _, body2 = self._stage_inline_payload()
        body2["inline_frame"]["source"] = "paste"
        code2, res2 = _invoke_json(self.app, "POST", "/api/proactive/trigger", body2)
        self.assertEqual(code2, 400)
        self.assertFalse(res2.get("ok"))

    def test_bound_window_recalls_newly_named_character_portrait_with_cooldown(self):
        crop_a = b"\xff\xd8\xffportrait_lina\xff\xd9"
        crop_b = b"\xff\xd8\xffportrait_kyle\xff\xd9"
        b64_a = base64.b64encode(crop_a).decode()
        b64_b = base64.b64encode(crop_b).decode()

        # Seed activity library with two characters + portraits under "星穹剑语".
        self.brain.activity_library.save(
            {"topic": "星穹剑语", "notes": {"莉娜": "银发红蝴蝶结", "凯尔": "金发眼罩巨剑"}},
            self.now - 3600,
            {activity_library.key("莉娜"): crop_a, activity_library.key("凯尔"): crop_b},
            "开篇",
        )
        self.hub.update_sync_state({"screen_mode": "L3", "model_profile": "deepseek"})
        quiet_reply = json.dumps({"segments": [], "visual_gist": "桥上对峙"}, ensure_ascii=False)
        self.pool._raw_chat_responder = lambda *_: quiet_reply
        self.pool._vision_responder = lambda *_: quiet_reply

        # Round 1 (new window): binds window & sends initial references (莉娜 + 凯尔 if limit=2, wait: let's cue only 莉娜 first by making only 莉娜 exist first!)
        # Actually seed 凯尔 portrait AFTER round 1 binds window, or test with 3 characters!
        crop_c = b"\xff\xd8\xffportrait_sara\xff\xd9"
        b64_c = base64.b64encode(crop_c).decode()
        self.brain.activity_library.save(
            {"topic": "星穹剑语", "notes": {"萨拉": "黑发弓箭手"}},
            self.now - 3700,
            {activity_library.key("萨拉"): crop_c},
            "序章",
        )

        # Round 1: new window enters with 莉娜 in subtitle -> gets 莉娜 + 凯尔 (top 2), NOT 萨拉.
        self.now += 10
        _, body1 = self._stage_inline_payload(title="星穹剑语 第3集", ocr_text="星穹剑语 莉娜出场")
        self.pool.chat_calls.clear()
        self.pool.vision_calls.clear()
        code, res = _invoke_json(self.app, "POST", "/api/proactive/trigger", body1)
        self.assertEqual(code, 200)
        self.assertEqual(res["skip_reason"], "observed")
        sent1 = json.dumps((self.pool.chat_calls + self.pool.vision_calls)[-1]["payload"])
        self.assertIn(b64_a, sent1)
        self.assertNotIn(b64_c, sent1)

        # Round 2 (+20s, same bound window): subtitle names 萨拉 (never sent in this window!) -> MUST recall 萨拉 portrait!
        self.now += 20
        _, body2 = self._stage_inline_payload(title="星穹剑语 第3集", ocr_text="星穹剑语 萨拉拉弓了！")
        self.pool.chat_calls.clear()
        self.pool.vision_calls.clear()
        code, res = _invoke_json(self.app, "POST", "/api/proactive/trigger", body2)
        self.assertEqual(code, 200)
        sent2 = json.dumps((self.pool.chat_calls + self.pool.vision_calls)[-1]["payload"])
        self.assertIn(b64_c, sent2)
        self.assertNotIn(b64_a, sent2)  # 莉娜 not named & within cooldown

        # Round 3 (+20s, same bound window): subtitle names 萨拉 again within 90s / 3 rounds -> cooldown prevents duplicate!
        self.now += 20
        _, body3 = self._stage_inline_payload(title="星穹剑语 第3集", ocr_text="星穹剑语 萨拉射出一箭")
        self.pool.chat_calls.clear()
        self.pool.vision_calls.clear()
        code, res = _invoke_json(self.app, "POST", "/api/proactive/trigger", body3)
        self.assertEqual(code, 200)
        sent3 = json.dumps((self.pool.chat_calls + self.pool.vision_calls)[-1]["payload"])
        self.assertNotIn(b64_c, sent3)

        # Round 4 (+95s, same bound window): cooldown expired & subtitle names 萨拉 -> recalls 萨拉 again!
        self.now += 95
        _, body4 = self._stage_inline_payload(title="星穹剑语 第3集", ocr_text="星穹剑语 萨拉再次登场")
        self.pool.chat_calls.clear()
        self.pool.vision_calls.clear()
        code, res = _invoke_json(self.app, "POST", "/api/proactive/trigger", body4)
        self.assertEqual(code, 200)
        sent4 = json.dumps((self.pool.chat_calls + self.pool.vision_calls)[-1]["payload"])
        self.assertIn(b64_c, sent4)

    def test_activity_library_wal_close_guard_and_short_ascii_word_boundary(self):
        db_file = self.root / "agent_state.sqlite3"
        lib = activity_library.Library(db_file, lambda: True)
        lib.save({"topic": "AI", "notes": {"Go": "围棋规则", "莉娜": "银发法师"}}, 1000.0, {})
        # Verify WAL mode is active on disk SQLite DB
        mode = lib._open().execute("PRAGMA journal_mode").fetchone()[0]
        self.assertEqual(str(mode).lower(), "wal")
        # Short ASCII keys ("ai", "go") must NOT false-match inside ordinary words ("again", "good", "open")!
        self.assertIsNone(lib.recall("Daily Notes", "That is good again to open"))
        # Standalone token "AI" or "Go" DOES match cleanly!
        hit = lib.recall("AI tutorial", "")
        self.assertIsNotNone(hit)
        self.assertEqual(hit[0], "AI")
        hit2 = lib.recall("Board", "Let's play Go tonight")
        self.assertIsNotNone(hit2)
        self.assertEqual(hit2[0], "AI")
        # After close(), subsequent calls must not reopen leaked connections.
        lib.close()
        self.assertIsNone(lib.recall("AI", "Go"))
        self.assertIsNone(lib._db)

    def test_frontend_streaming_proactive_append_prefetch_and_interrupt(self):
        subprocess.run(
            ["node", "--input-type=module", "-e", r"""
import assert from 'node:assert/strict';
import { DialogueController } from './js/dialogue-controller.js';

const tick = (ms = 0) => new Promise(resolve => setTimeout(resolve, ms));
const waitIdle = async (timeoutMs = 2000) => {
  const deadline = Date.now() + timeoutMs;
  while (ctrl.state !== 'idle' && Date.now() < deadline) await tick(15);
};
const owner = 'pet-main';
const lease = { owner_client_id: owner, lease_epoch: 7, lease_expires_at: 200 };
const calls = [];
let releaseSeg0 = null;
const pcm1 = { decodedSeg: 1 };

const ctrl = new DialogueController({
  clientId: owner,
  clientKind: 'pet',
  nowFn: () => 100,
  subtitleFadeDelayMs: 0,
  ttsErrorHoldMs: 40,
  proactiveStreamDoneTimeoutMs: 5000,
  eventSourceImpl: class { constructor(url) { this.url = url; } close() {} },
  fetchImpl: async () => ({ ok: true, status: 200, json: async () => ({ ok: true }) }),
  audioBus: {
    supportsAudioStartSync: true,
    stop() { calls.push('stop'); },
    async synthesizeWav(p) {
      calls.push('prefetch:' + p.lang + ':' + p.text);
      return { audioBuffer: pcm1 };
    },
    async playDecodedBuffer(val, o) {
      assert.equal(val, pcm1);
      calls.push('decoded');
      o.onAudioStart?.();
      return { ok: true };
    },
    async speakStream(p, o) {
      calls.push('stream:' + p.lang + ':' + p.text);
      o.onAudioStart?.();
      if (releaseSeg0) {
        const wait = releaseSeg0;
        releaseSeg0 = null;
        await wait;
      }
      return { chunks: 1 };
    },
  },
  onSegmentStart: (info) => calls.push('segStart:' + info?.segmentIndex + ':' + (info?.segment?.zh || info?.segment?.ja || '')),
  onProactiveUtterance: p => calls.push('onProactive:' + (p.phase || 'full')),
});

const settings = p => ctrl.ingestSseEvent('settings_changed', p);
const send = p => ctrl.ingestSseEvent('proactive_utterance', p);

// 1. Japanese stream_start -> stream_append (background prefetch while seg0 plays) -> stream_done
settings({
  screen_mode: 'L3', voice_lang_mode: 'auto', model_profile: 'openai_terra',
  global_muted: false, pet_focus_mode: 'normal', audio_lease: lease,
});
calls.length = 0;
let doneSeg0;
releaseSeg0 = new Promise(r => { doneSeg0 = r; });

send({
  phase: 'stream_start', streaming: true, utterance_id: 'u_stream_ja',
  should_speak: true, audio_target_client_id: owner, lease_epoch: 7,
  segments: [{ lang: 'ja', ja: '第一句！', zh: '第一句！', emotion: 'excited' }],
});
await tick(10);
assert.equal(ctrl.state, 'speaking');
assert.ok(calls.includes('stream:ja:第一句！'));

send({
  phase: 'stream_append', streaming: true, utterance_id: 'u_stream_ja', segment_index: 1,
  should_speak: true, audio_target_client_id: owner, lease_epoch: 7,
  segments: [{ lang: 'ja', ja: '第二句！', zh: '第二句！', emotion: 'proud' }],
});
await tick(10);
assert.ok(calls.includes('prefetch:ja:第二句！'));

send({
  phase: 'stream_done', streaming: false, utterance_id: 'u_stream_ja',
  total_segments: 2, audio_target_client_id: owner, lease_epoch: 7,
});
doneSeg0();
await waitIdle();
assert.ok(calls.includes('decoded'), 'calls=' + JSON.stringify(calls));
assert.equal(ctrl.state, 'idle');

// 2. Chinese stream_start plays immediately without waiting for stream_done
settings({ voice_lang_mode: 'zh', global_muted: false, audio_lease: lease });
calls.length = 0;
send({
  phase: 'stream_start', streaming: true, utterance_id: 'u_stream_zh',
  should_speak: true, audio_target_client_id: owner, lease_epoch: 7,
  segments: [{ lang: 'zh', ja: '', zh: '中文首句即播！', emotion: 'happy' }],
});
await tick(10);
assert.ok(calls.includes('stream:zh:中文首句即播！'));
send({
  phase: 'stream_done', streaming: false, utterance_id: 'u_stream_zh',
  total_segments: 1, audio_target_client_id: owner, lease_epoch: 7,
});
await waitIdle();
assert.equal(ctrl.state, 'idle');

// 3. Interrupt mid-stream drops subsequent stream_append
calls.length = 0;
let doneSegInt;
releaseSeg0 = new Promise(r => { doneSegInt = r; });
send({
  phase: 'stream_start', streaming: true, utterance_id: 'u_stream_int',
  should_speak: true, audio_target_client_id: owner, lease_epoch: 7,
  segments: [{ lang: 'zh', ja: '', zh: '被打断的句子', emotion: 'happy' }],
});
await tick(10);
ctrl.interrupt({ notifyServer: false });
doneSegInt();
send({
  phase: 'stream_append', streaming: true, utterance_id: 'u_stream_int', segment_index: 1,
  should_speak: true, audio_target_client_id: owner, lease_epoch: 7,
  segments: [{ lang: 'zh', ja: '', zh: '不应播放的续段', emotion: 'happy' }],
});
await tick(30);
assert.ok(!calls.some(c => c.includes('不应播放的续段')));
assert.equal(ctrl.state, 'idle');

// 4. Silent-bubble mode: unrelated settings_changed/sync_state MUST NOT kill segment 2 bubble!
for (const silentCfg of [
  { global_muted: true, pet_focus_mode: 'normal' },
  { global_muted: false, pet_focus_mode: 'silent_bubble' },
]) {
  settings({
    screen_mode: 'L3', voice_lang_mode: 'zh', model_profile: 'openai_terra',
    audio_lease: lease, ...silentCfg,
  });
  calls.length = 0;
  send({
    phase: 'stream_start', streaming: true, utterance_id: 'u_silent_bubble',
    should_speak: false, audio_target_client_id: null, lease_epoch: 7,
    segments: [{ lang: 'zh', ja: '', zh: '静音气泡第一句', emotion: 'happy' }],
  });
  await tick(10);
  // Mid-stream unrelated settings_changed / sync_state refresh
  settings({ model_profile: 'gemini_flash', ...silentCfg, screen_mode: 'L3' });
  send({
    phase: 'stream_append', streaming: true, utterance_id: 'u_silent_bubble', segment_index: 1,
    should_speak: false, audio_target_client_id: null, lease_epoch: 7,
    segments: [{ lang: 'zh', ja: '', zh: '静音气泡第二句', emotion: 'proud' }],
  });
  send({
    phase: 'stream_done', streaming: false, utterance_id: 'u_silent_bubble',
    total_segments: 2, audio_target_client_id: null, lease_epoch: 7,
  });
  await tick(120);
  assert.ok(calls.includes('segStart:0:静音气泡第一句'), 'missing seg0: ' + JSON.stringify(calls));
  assert.ok(calls.includes('segStart:1:静音气泡第二句'), 'seg1 was killed by sync refresh: ' + JSON.stringify(calls));
  assert.ok(!calls.some(c => c.startsWith('stream:') || c.startsWith('prefetch:')), 'silent bubble must not synth audio');
  assert.equal(ctrl._activeProactiveUtterance?.segments?.length, 2);
}

// 5. Silent-bubble stream still aborts immediately on screen_mode -> L0
settings({
  screen_mode: 'L3', voice_lang_mode: 'zh', model_profile: 'openai_terra',
  global_muted: true, pet_focus_mode: 'normal', audio_lease: lease,
});
calls.length = 0;
send({
  phase: 'stream_start', streaming: true, utterance_id: 'u_silent_l0',
  should_speak: false, audio_target_client_id: null, lease_epoch: 7,
  segments: [{ lang: 'zh', ja: '', zh: '切L0前第一句', emotion: 'happy' }],
});
await tick(5);
settings({ screen_mode: 'L0', global_muted: true });
send({
  phase: 'stream_append', streaming: true, utterance_id: 'u_silent_l0', segment_index: 1,
  should_speak: false, audio_target_client_id: null, lease_epoch: 7,
  segments: [{ lang: 'zh', ja: '', zh: '切L0后不应展示', emotion: 'proud' }],
});
await tick(80);
assert.ok(!calls.some(c => c.includes('切L0后不应展示')), 'L0 must abort silent stream: ' + JSON.stringify(calls));

// 6. Voiced stream (shouldSpeak=true) STILL stops immediately when muted mid-stream
settings({
  screen_mode: 'L3', voice_lang_mode: 'zh', model_profile: 'openai_terra',
  global_muted: false, pet_focus_mode: 'normal', audio_lease: lease,
});
calls.length = 0;
let doneVoicedMute;
releaseSeg0 = new Promise(r => { doneVoicedMute = r; });
send({
  phase: 'stream_start', streaming: true, utterance_id: 'u_voiced_mute',
  should_speak: true, audio_target_client_id: owner, lease_epoch: 7,
  segments: [{ lang: 'zh', ja: '', zh: '有声播放第一句', emotion: 'happy' }],
});
await tick(10);
assert.equal(ctrl.state, 'speaking');
settings({ global_muted: true });
doneVoicedMute();
send({
  phase: 'stream_append', streaming: true, utterance_id: 'u_voiced_mute', segment_index: 1,
  should_speak: true, audio_target_client_id: owner, lease_epoch: 7,
  segments: [{ lang: 'zh', ja: '', zh: '静音后不应继续', emotion: 'proud' }],
});
await tick(80);
assert.ok(calls.includes('stop'));
assert.ok(!calls.some(c => c.includes('静音后不应继续')));
assert.equal(ctrl.state, 'idle');
"""],
            cwd=pathlib.Path(__file__).resolve().parents[1],
            timeout=15,
            check=True,
        )


if __name__ == "__main__":
    unittest.main()
