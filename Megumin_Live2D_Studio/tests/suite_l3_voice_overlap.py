"""Owner-only Japanese pre-synthesis must stay invisible until stream_start."""
import json
import unittest
import uuid
from unittest import mock

import llm_client
import suite_l3_low_latency as low

VOICE = {"lang": "ja", "emotion": "happy", "intensity": "high", "flavor": "smug", "ja": "戻った！"}
FULL = {**VOICE, "zh": "回来了！"}
def delta(chunk):
    return low.event({"type": "response.output_text.delta", "delta": chunk})


class VoiceOverlap(unittest.TestCase):
    setUp = low.L3LowLatencyTests.setUp
    _stage_inline_payload = low.L3LowLatencyTests._stage_inline_payload

    @staticmethod
    def speech(sub):
        return [x["payload"] for x in list(sub.queue.queue) if x and x["type"] == "proactive_utterance"]

    def setup_stream(self, *, first=FULL, before_tail=None, cancel=False, override="allow_voice",
                     opt_in=True, muted=False, lang="ja", parts=None, updates=None):
        self.hub.update_sync_state({"voice_lang_mode": lang, "global_muted": muted})
        _, self.owner, _ = self.hub.subscribe("pet-main", "pet")
        _, self.other, _ = self.hub.subscribe("other", "web")
        self.owner.l3_prefetch = opt_in
        self.other.l3_prefetch = True
        self.hub.update_lease(client_id="pet-main", client_kind="pet", action="acquire")
        self.last_seq = self.hub._event_seq
        _, body = self._stage_inline_payload()
        self.scope = str(uuid.uuid4())
        body.update(voice_override=override, audio_scope=self.scope, observation_id=str(uuid.uuid4()),
                    permission_denied=False, capture_degraded=False, caption_version=1,
                    audio_captions=[{"text": "synthetic", "seconds_ago": 1}])
        body.update(updates or {})
        text = json.dumps({"segments": [first], "visual_gist": "室内"}, ensure_ascii=False)
        start = text.index("回来了！") + 1
        chunks = parts or [text[:start-2], text[start-2:start]]
        self.early = []
        case = self
        class Split(low._DelayedChunkStream):
            def read1(self):
                if self._idx == len(chunks):
                    case.early = case.speech(case.owner)
                    if before_tail:
                        before_tail()
                return super().read1()
        tail = b"" if cancel else delta(text[start:]) + low.event(
            {"type": "response.completed", "response": low.response(text)})
        stream = Split([(delta(chunk), 0) for chunk in chunks] + [(tail, 0)])
        pool = mock.Mock(spec=llm_client.KeepAliveHTTPSPool)
        pool.open_stream.return_value = stream
        self.app.llm_client._pool = pool
        code, result = low._invoke_json(self.app, "POST", "/api/proactive/trigger", body)
        self.assertEqual(code, 200)
        pool.open_stream.assert_called_once()
        return result

    def test_prefetch_before_subtitle_no_playback_or_replay(self):
        result = self.setup_stream()
        self.assertEqual([p["phase"] for p in self.early], ["prefetch"])
        seqs = [f["seq"] for f in list(self.owner.queue.queue) if f and f["type"] == "proactive_utterance"]
        self.assertGreater(seqs[0], self.last_seq)
        self.assertEqual(seqs, sorted(set(seqs)))
        only = self.early[0]
        self.assertIs(only["partial_zh"], True)
        self.assertEqual(only["segments"], [{**VOICE, "zh": ""}])
        self.assertEqual(only["utterance_id"], result["utterance_id"])
        self.assertEqual(only["observation_id"], result["observation_id"])
        self.assertEqual(result["segments"], [FULL])
        self.assertEqual([p["phase"] for p in self.speech(self.owner)],
                         ["prefetch", "stream_start", "stream_done"])
        self.assertEqual([p["phase"] for p in self.speech(self.other)], ["stream_start", "stream_done"])
        self.assertFalse(any(e["payload"].get("partial_zh") for e in self.hub._replay_ring))

    def test_failed_tail_discards_draft_without_publish(self):
        result = self.setup_stream(cancel=True)
        self.assertFalse(result["accepted"])
        self.assertEqual([p["phase"] for p in self.speech(self.owner)], ["prefetch", "cancel"])
        self.assertEqual(self.speech(self.other), [])
        self.assertFalse(self.hub._active_proactive_contexts)
        self.assertFalse(self.hub._l3.live)
        self.assertFalse(any(e["type"] == "proactive_utterance" for e in self.hub._replay_ring))

    def test_revoke_before_subtitle_cancels_now(self):
        self.seen = []
        def revoke():
            self.hub.invalidate_l3_scope(self.scope)
            self.seen = [p["phase"] for p in self.speech(self.owner)]
        result = self.setup_stream(before_tail=revoke)
        self.assertEqual(self.seen, ["prefetch", "cancel"])
        self.assertEqual(result["outcome"], "cancelled")
        self.assertFalse(self.hub._active_proactive_contexts)

    def test_disabled_when_not_granted(self):
        for kwargs in ({"muted": True}, {"lang": "zh"}, {"override": "silent_bubble"},
                       {"override": "auto"}, {"opt_in": False},
                       {"updates": {"audio_scope":"invalid"}}, {"updates": {"audio_captions":[]}},
                       {"updates": {"bundle_id":"com.unknown.player"}},
                       {"first": {"lang":"ja", "ja":"戻った！", "zh":"回来了！", "emotion":"happy"}}):
            with self.subTest(kwargs=kwargs):
                self.setup_stream(**kwargs)
                self.assertFalse(any(p["phase"] == "prefetch" for p in self.early))

    def test_lease_preemption_never_hands_draft_to_second_client(self):
        def steal():
            self.hub.update_lease(client_id="other", client_kind="studio", action="acquire")
        result = self.setup_stream(before_tail=steal)
        self.assertEqual(result["outcome"], "cancelled")
        self.assertEqual([p["phase"] for p in self.speech(self.owner)], ["prefetch", "cancel"])
        self.assertFalse(self.speech(self.other))
        self.assertFalse(self.hub._l3.live)
        self.assertIsNone(self.hub._l3.draft)

    def test_reconnect_does_not_inherit_old_draft(self):
        def reconnect():
            _, self.fresh, self.initial = self.hub.subscribe("pet-main", "pet", last_event_id="0")
            self.fresh.l3_prefetch = True
        result = self.setup_stream(before_tail=reconnect)
        self.assertEqual(result["outcome"], "cancelled")
        self.assertFalse(self.speech(self.fresh))
        self.assertFalse(any(e["type"] == "proactive_utterance" for e in self.initial))
        self.assertIsNone(self.hub._l3.draft)

    def test_first_only_and_no_publish_inside_incomplete_string(self):
        stream = llm_client.IncrementalSegmentStreamParser(max_segments=2)
        phrase = dict(FULL, ja='約束は「はい」、"です"。', zh='答复正确。')
        encoded = json.dumps(phrase, ensure_ascii=False)
        split = encoded.index("答复正确。")
        self.assertFalse(stream.feed('{"segments":[' + encoded[:split]))
        self.assertIsNone(stream.first_ja_draft())
        self.assertFalse(stream.feed(encoded[split:split+1]))
        self.assertEqual(stream.first_ja_draft(), {**phrase, "zh": ""})
        self.assertEqual(stream.segments, [])
        self.assertEqual(stream.feed(encoded[split+1:] + ',' + encoded[:split+1]), [phrase])
        self.assertIsNone(stream.first_ja_draft())

    def test_no_draft_for_ambiguous_voice_or_untrusted_field(self):
        for raw in (
            '{"lang":"zh","emotion":"happy","ja":"確認","zh":"确',
            '{"lang":"ja","ja":"確認","zh":"确',
            '{"lang":"ja","emotion":"surprised","ja":"確認","ja":"不正","zh":"确',
            '{"lang":"ja","emotion":"happy","ja":"確認","x":{},"zh":"确',
            '{"lang":"ja","emotion":"happy","ja":"確認","x":"zh":"确',
            '{"lang":"ja","emotion":"happy","ja":"確認","zh":"\\u4',
            '{"lang":"ja","emotion":"happy","ja":"確認","zh":"\\',
            '{"lang":"ja","emotion":"happy","ja":"確認","zh":["确',
        ):
            with self.subTest(raw=raw):
                stream = llm_client.IncrementalSegmentStreamParser()
                self.assertEqual(stream.feed('{"segments":[' + raw), [])
                self.assertIsNone(stream.first_ja_draft())

    def test_one_draft_no_extra_requests_under_incremental_chunks(self):
        text = json.dumps({"segments": [FULL], "visual_gist": "室内"}, ensure_ascii=False)
        start = text.index("回来了！") + 1
        result = self.setup_stream(parts=list(text[:start]))
        self.assertEqual([p["phase"] for p in self.early], ["prefetch"])
        self.assertTrue(result["accepted"])
        self.assertIsNone(self.hub._l3.draft)

    def test_revoke_when_sse_queue_fills_after_preview(self):
        def full_then_revoke():
            self.owner.queue.maxsize = self.owner.queue.qsize()
            self.hub.invalidate_l3_scope(self.scope)

        result = self.setup_stream(before_tail=full_then_revoke)
        self.assertEqual(result["outcome"], "cancelled")
        self.assertEqual([p["phase"] for p in self.early], ["prefetch"])
        self.assertEqual(self.speech(self.owner)[-1]["phase"], "cancel")
        self.assertTrue(self.owner.resync_required)
        self.assertEqual(self.owner.dropped_count, 1)
        self.assertFalse(self.speech(self.other))
        self.assertIsNone(self.hub._l3.draft)

    def test_prefetch_never_evicts_a_pending_frame(self):
        from importlib import import_module
        dispatch = import_module("proactive_dispatch")
        _, owner, _ = self.hub.subscribe("pet-main", "pet")
        owner.queue.maxsize = owner.queue.qsize() + 1
        marker = {"type": "settings_changed", "payload": {}}
        owner.queue.put_nowait(marker)
        with self.hub._lock:
            self.assertFalse(dispatch._send_l3_preview(self.hub, owner, {}, VOICE))
        self.assertIs(list(owner.queue.queue)[-1], marker)
        self.assertEqual(owner.dropped_count, 0)
        self.assertFalse(owner.resync_required)
