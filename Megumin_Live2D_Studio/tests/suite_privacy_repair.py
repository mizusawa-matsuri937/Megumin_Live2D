"""L3 privacy regressions. Isolated SQLite fixtures, generated frames, no network."""
import contextlib
import importlib
import io
import json
import pathlib
import threading
import time
import unittest
import uuid
from unittest import mock

import suite_l3_video_audio as video
import llm_client
from suite_l3_stream import packets
from suite_task13_perf_token_and_l4_voice import _FakePooledStream, _invoke_json

brain_module = importlib.import_module("agent_brain")
library = importlib.import_module("activity_library")


def speech(text):
    return {"lang": "zh", "ja": "", "zh": text, "emotion": "neutral"}


class PrivacyRepair(unittest.TestCase):
    _stage_video_frame = video.TestL3VideoAudioBackendFusionAndMemory._stage_video_frame
    _trigger = video.TestL3VideoAudioBackendFusionAndMemory._trigger

    def setUp(self):
        self.app, self.pool = video._studio_fixture(self)
        self.brain = self.app.agent_brain

    def test_age_and_cache(self):
        clean = brain_module._normalize_video_audio_captions
        caption = "手风琴等到了最后一场雨"
        cache = brain_module._sanitize_agent_text_cached
        before = cache.cache_info()
        valid = clean([{"text": caption, "secondsAgo": 15.0}])[0]
        self.assertEqual(len(valid), 1)
        with self.subTest(case="cache"):
            self.assertEqual(before, cache.cache_info())
        for age in (-1, 15.001, 32, "4", float("nan"), float("inf"), True, None):
            with self.subTest(age=age):
                self.assertFalse(bool(clean([{"text": caption, **({"seconds_ago":age} if age is not None else {})}])[0]))

    def test_echo_never_stored(self):
        for channel in ("speech", "gist", "note", "silent", "punctuation", "fragment"):
            with self.subTest(channel=channel):
                marker = "水獭越过" + channel + "明河捡起第九颗彩贝"
                lines = [] if channel == "silent" else [speech(marker if channel == "speech" else "跑得真快")]
                gist = {"gist": marker, "silent": marker, "punctuation": marker[:3] + "！" + marker[3:],
                        "fragment": marker[2:12]}.get(channel, "黄昏时刻")
                out = {"segments": lines, "visual_gist": gist,
                       "continuity": {"topic":"星穹剑语","notes":{"缇娜":marker if channel == "note" else "黑衣剑客"}}}
                logs = io.StringIO()
                with contextlib.redirect_stdout(logs), mock.patch.object(
                        brain_module, "_sanitize_agent_text_cached", wraps=brain_module._sanitize_agent_text_cached) as cached:
                    result, payload = self._trigger(captions=[dict(text=marker, seconds_ago=.5)], obj=out)
                    self.brain.flush_pending_proactive_episodes(force=True)
                self.assertTrue(marker in json.dumps(payload, ensure_ascii=False))
                self.assertEqual(result["caption_count"], 1)
                self.assertFalse(any(marker in c.args[0] for c in cached.call_args_list))
                self.assertEqual(result.get("accepted"), bool(lines))
                if channel == "speech":
                    self.assertEqual(result["segments"][0]["zh"], marker)
                needle = gist if channel in ("punctuation","fragment") else marker
                dbs = list(pathlib.Path(self.app.memory_store.db_path).parent.glob("*.sqlite3*"))
                self.assertGreaterEqual(len([p for p in dbs if p.suffix == ".sqlite3"]), 4)
                leaks = [p.name for p in dbs if needle.encode() in p.read_bytes()]
                self.assertFalse(leaks)
                context = self.app.realtime_hub.peek_proactive_context(result.get("utterance_id"))
                for content in (logs.getvalue(), str(context), str(self.brain.proactive_memory.snapshot()),
                                self.brain.build_recent_proactive_chat_context(user_text="上一句呢？")):
                    self.assertFalse(needle in content)
        self.assertIn("黑衣剑客", self.brain.build_recent_proactive_chat_context(user_text="星穹剑语"))

    def test_published_only(self):
        self.brain.commit_proactive_utterance(record={"screen_mode":"L3","segments":[speech("第一句")],
            "memory_candidate":{"spoken_zh":"第一句 未发段","app_name":"Viewer","visual_gist":"山林"}})
        self.assertEqual(self.brain.proactive_memory.snapshot()[-1]["spoken_zh"], "第一句")

    def test_split_echo_never_stored(self):
        for split in (7, 9):
            with self.subTest(split=split):
                marker = "纸鸢" + str(split) + "飘过西湖后面那座挂满铃铛的塔"
                pieces = [marker[:split], marker[split:]]
                result, _ = self._trigger(captions=[dict(text=marker, seconds_ago=.5)],
                                          obj={"visual_gist":"风铃", "segments":[speech(s) for s in pieces]})
                self.assertEqual([seg["zh"] for seg in result["segments"]], pieces)
                self.brain.flush_pending_proactive_episodes(force=True)
                reply = self.app.realtime_hub.consume_proactive_context(result["utterance_id"])
                for piece in pieces:
                    self.assertFalse(piece in str(reply))
                    self.assertFalse(piece in str(self.brain.proactive_memory.snapshot()))
                    for path in self.app.td.glob("*.sqlite3*"):
                        self.assertFalse(piece.encode() in path.read_bytes(), path.name)

    def test_stream_echo_and_partial_failure(self):
        hub = self.app.realtime_hub
        hub.subscribe("pet-main", "pet")
        hub.update_lease(client_id="pet-main", client_kind="pet", action="acquire")
        pool = mock.Mock(spec=llm_client.KeepAliveHTTPSPool)
        self.app.llm_client._pool = pool
        for tail_ok in (False, True):
            with self.subTest(tail_ok=tail_ok):
                self.now += 1
                marker = "拿着星光宝石前往江心岛的木屋" + ("南" if tail_ok else "北")
                response = json.dumps(dict(segments=[speech(marker), speech("现在出发吧")],
                                           visual_gist=marker), ensure_ascii=False)
                _, _, first, tail = packets("deepseek-flash", response)
                pool.open_stream.return_value = _FakePooledStream(first + (tail if tail_ok else b""))
                req = dict(attachment_id=self._stage_video_frame(), screen_mode="L3",
                           event_type="visual_change", captured_at=self.now, client_id="pet-main",
                           observation_id=str(uuid.uuid4()), audio_scope=str(uuid.uuid4()), caption_version=1,
                           permission_denied=False, capture_degraded=False, app_name="IINA",
                           bundle_id="com.colliderli.iina", window_title="星穹剑语 第1集", frontmost_category="video",
                           audio_captions=[dict(text=marker, seconds_ago=1)])
                with contextlib.redirect_stdout(io.StringIO()) as logs:
                    status, result = _invoke_json(self.app, "POST", "/api/proactive/trigger", req)
                    self.brain.flush_pending_proactive_episodes(force=True)
                self.assertEqual(status, 200)
                self.assertTrue(marker.encode() in pool.open_stream.call_args.kwargs["body"])
                self.assertTrue(result.get("accepted"))
                self.assertEqual(result["caption_count"], 1)
                self.assertEqual(len(result["segments"]), 2 if tail_ok else 1)
                self.assertEqual(result["segments"][0]["zh"], marker)
                self.assertFalse(marker in logs.getvalue())
                self.assertFalse(marker in str(hub.consume_proactive_context(result["utterance_id"])))
                self.assertFalse(marker in str(self.brain.proactive_memory.snapshot()))
                if tail_ok:
                    self.assertEqual(self.brain.proactive_memory.snapshot()[-1]["spoken_zh"], "现在出发吧")
                for path in self.app.td.glob("*.sqlite3*"):
                    self.assertFalse(marker.encode() in path.read_bytes(), path.name)

    def test_text_recovery_does_not_resend_audio_or_retry_bad_reply(self):
        marker = "信鸽把金色羽毛留在邮筒边"
        result, _ = self._trigger(captions=[dict(text=marker, seconds_ago=1)],
                                  obj={"visual_gist":"邮筒", "segments":[dict(zh=None)]})
        self.assertTrue(marker in json.dumps(self.pool.chat_calls[0]["payload"], ensure_ascii=False))
        self.assertEqual(len(self.pool.chat_calls), 2)
        self.assertFalse(marker in json.dumps(self.pool.chat_calls[1]["payload"], ensure_ascii=False))
        self.assertFalse(result["accepted"])

    def test_cancelled_tool_cannot_continue_or_commit(self):
        hub = self.app.realtime_hub
        stopped = threading.Event()

        def revoke(*args, abort_event=None, **kwargs):
            hub.invalidate_l3_scope(hub._l3.current)
            if abort_event is not None and abort_event.wait(1):
                stopped.set()
            return {"ok": True}

        with mock.patch.object(self.brain, "execute_l1_tool", side_effect=revoke):
            started = time.monotonic()
            result, _ = self._trigger(captions=[dict(text="渡船于清晨出发", seconds_ago=.5)],
                                      obj={"visual_gist":"入夜", "tool_call":{
                                          "name":"web_search","args":{"query":"极光 形成原理"}}})
            self.assertLess(time.monotonic() - started, .5)
            self.assertTrue(stopped.wait(.5))
        self.assertFalse(result["accepted"])
        self.assertEqual(len(self.pool.chat_calls), 1)
        self.assertFalse(self.brain.proactive_memory.snapshot())

    def test_episodes_keep_names_only(self):
        for ep, current, previous in (("第1集", "踏上渡船", ""), ("第2集", "野餐", "踏上渡船"), ("第1集", "上岸", "野餐")):
            _, packet = self._trigger(title="星穹剑语 " + ep,
                obj={"segments": [], "visual_gist": current, "continuity":{"topic":"星穹剑语","notes":{"缇娜":"黑衣剑客"}}})
            if previous:
                prompt = json.dumps(packet, ensure_ascii=False)
                self.assertIn("黑衣剑客", prompt)
                self.assertFalse(previous in prompt)

    def test_no_continuity_title_match_is_not_episode_evidence(self):
        for ep, current, previous in (("第1集", "西岸初晴", ""), ("第2集", "冰封一夜", "西岸初晴"),
                                      ("第1集", "浪花", "冰封一夜")):
            _, packet = self._trigger(title="琉璃海 " + ep,
                                      obj={"segments": [], "visual_gist": "琉璃海" + current})
            prompt = json.dumps(packet, ensure_ascii=False)
            if previous:
                self.assertNotIn(previous, prompt)
            if current == "浪花":
                self.assertIn("西岸初晴", prompt)
        chat = self.brain.build_recent_proactive_chat_context(user_text="琉璃海刚才发生了什么？")
        self.assertNotIn("冰封一夜", chat)
        self.assertIn("浪花", chat)

    def test_no_substring_crop(self):
        with mock.patch.object(library, "crop_portraits", return_value={}) as crop:
            self._trigger(title="Rainy day", obj={"segments": [],"visual_gist":"原野",
                "continuity":{"topic":"AI","notes":{"缇娜":"黑衣剑客"},"portraits":{"缇娜":[0,0,20,20]}}})
            crop.assert_not_called()

    def test_failed_connection_keeps_portrait_eligible(self):
        self.brain.activity_library.save(
            {"topic":"星穹剑语","notes":{"缇娜":"黑衣剑客"}}, self.now, {"缇娜": b"\xff\xd8\xfftest\xff\xd9"})
        self._trigger(title="棕榈树 第5集")
        self.brain.commit_silent_observation({
            "generation": self.brain._proactive_clear_gen, "app_name": "IINA",
            "bundle_id": "com.colliderli.iina", "category":"video", "screen_mode": "L3",
            "window_title": "星穹剑语 第2集", "visual_gist": "日落",
            "continuity": {"topic":"星穹剑语","notes":{"缇娜":"黑衣剑客"}},
        }, now_ts=self.now)
        args = dict(captions=[{"seconds_ago":.1, "text":"缇娜，小心！"}])
        with mock.patch.object(self.pool, "request", side_effect=ConnectionError()) as send:
            self._trigger(**args)
            self.assertTrue("历史角色参考".encode() in send.call_args.kwargs["body"])
        _, packet = self._trigger(**args)
        self.assertTrue("历史角色参考" in json.dumps(packet, ensure_ascii=False))
