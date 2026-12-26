"""End-to-end L3 continuity across restarts, with isolated stores and synthetic I/O."""
import base64
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from suite_l3_play import direct_request, sequence
from suite_openai_direct import FAKE, MODELS, reply
from suite_task13_perf_token_and_l4_voice import _IsolatedApp, _RecordingPool, _invoke_handler, _invoke_json


API = "/api/memory/activities"
ORIGIN = "http://127.0.0.1:8790"
WORK = "风波剧场"
NOTES = {"杉音": "右袖有青藤", "约定": "把钥匙藏在浮桥下"}


def observation(topic=WORK, notes=None, **extra):
    return dict(segments=[], visual_gist="湖面", continuity=dict(
        topic=topic, notes=NOTES if notes is None else notes, **extra))


class ActivityPersistence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.now = 1_900_000_000.0
        self.start()
        self.addCleanup(lambda: self.app.close())

    def start(self):
        self.pool = _RecordingPool()
        self.app = _IsolatedApp(self.root, pool=self.pool, now_fn=lambda: self.now,
                                deepseek_model="deepseek-flash")
        with self.app.env_file.open("a", encoding="utf-8") as env:
            env.write(f"OPENAI_API_KEY={FAKE}\n")
        self.brain = self.app.agent_brain
        self.app.realtime_hub.update_sync_state(dict(screen_mode="L3", model_profile="deepseek"))

    def tomorrow(self):
        self.app.close()
        self.now += 86400
        self.start()

    def stage(self, title, profile="deepseek"):
        self.now += 30
        self.app.realtime_hub.update_sync_state(dict(screen_mode="L3", model_profile=profile))
        images, payload = sequence(3)
        status, staged = _invoke_json(self.app, "POST", "/api/attachments/stage", payload)
        self.assertEqual(status, 200)
        return images, dict(attachment_id=staged["attachment_id"], screen_mode="L3",
                            event_type="visual_change", app_name="Glass", window_title=title,
                            captured_at=self.now, model_profile=profile)

    def trigger(self, title, obj, profile="deepseek", *, ocr="", portrait=None):
        text = json.dumps(obj, ensure_ascii=False)
        self.pool._vision_responder = lambda *_: text
        self.pool._raw_chat_responder = lambda p, i, s: reply(text, stream=s) if profile in MODELS else text
        images, payload = self.stage(title, profile)
        if ocr:
            self.brain.record_screen_perception(dict(
                screen_mode="L3", frontmost_app={"app_name": "Glass", "window_title": title},
                ocr_text=ocr + " OCR_PRIVATE_523"))
        self.pool.vision_calls.clear()
        self.pool.chat_calls.clear()
        status, result = _invoke_json(self.app, "POST", "/api/proactive/trigger", payload)
        self.assertEqual(status, 200)
        self.assertNotIn("continuity", result)
        if obj["segments"]:
            self.assertTrue(result["accepted"])
        else:
            self.assertEqual(result.get("skip_reason"), "observed")
        self.assertFalse(self.pool.ltm_calls)
        if portrait:
            images = [portrait, *images]
        if profile in MODELS:
            self.assertFalse(self.pool.vision_calls)
            self.assertEqual(len(self.pool.chat_calls), 1)
            packet = self.pool.chat_calls[0]["payload"]
            self.assertEqual(packet["model"], MODELS[profile])
            parts = packet["input"][-1]["content"]
            self.assertEqual([p["image_url"] for p in parts if p["type"] == "input_image"],
                             ["data:image/jpeg;base64," + image for image in images])
        else:
            packet, _ = direct_request(self, self.pool, profile, images)
        return json.dumps(packet, ensure_ascii=False)

    def manage(self, **action):
        status, headers, body = _invoke_handler(self.app, "POST" if action else "GET", API,
                                                 headers={"Origin": ORIGIN}, json_body=action or None)
        self.assertEqual(status, 200)
        self.assertNotEqual(headers.get("access-control-allow-origin"), "*")
        self.assertIn("no-store", headers.get("cache-control", ""))
        return json.loads(body)

    def recall(self, text=WORK + "里杉音做了什么？"):
        return self.brain.build_recent_proactive_chat_context(user_text=text)

    def test_cold_start_chat_and_new_chapter_across_direct_providers(self):
        self.trigger(WORK + " 第三幕", observation(), "gemini_flash")
        self.trigger("石城纪 第三幕", observation("石城纪", {"杉音": "圆顶哨塔的匠人"}), "openai_luna")
        self.assertFalse(self.app.memory_store.get_history())
        self.assertFalse(self.brain.proactive_coalescer.pending_count())
        self.tomorrow()
        self.assertIn("右袖有青藤", self.recall())
        self.assertNotIn("哨塔", self.recall())
        self.assertIn("哨塔", self.recall("石城纪里杉音是谁？"))
        self.assertNotIn("青藤", self.recall("石城纪里杉音是谁？"))
        self.assertNotIn("青藤", self.recall("今天晚上吃什么？"))
        prompt = self.trigger(WORK + " 第六幕", dict(segments=[], visual_gist="远景"))
        for detail in NOTES.values():
            self.assertEqual(prompt.count(detail), 1)
        self.assertNotIn("哨塔", prompt)

    def test_cold_description_and_ambiguous_appearance(self):
        self.trigger(WORK, observation(notes={"杉音": "戴着银色发带，拿橡木盾"}))
        self.tomorrow()
        self.assertIn("杉音", self.recall("那个拿橡木盾的人是谁？"))
        self.trigger("石城纪", observation("石城纪", {"仲夏": "银色发带和短剑"}))
        self.tomorrow()
        self.assertIn("杉音", self.recall("那个拿橡木盾的人是谁？"))
        self.assertFalse(self.recall("戴银色发带的是谁？"))

    def test_ambiguous_ocr_cannot_select_the_only_cached_work(self):
        self.trigger(WORK, observation())
        self.trigger("石城纪", observation("石城纪", {"杉音": "圆顶哨塔的匠人"}))
        self.tomorrow()
        self.assertIn("青藤", self.recall())
        quiet = dict(segments=[], visual_gist="远景")
        unknown = self.trigger("第三个窗口", quiet, ocr="杉音")
        for private in ("青藤", "哨塔", "OCR_PRIVATE_523"):
            self.assertFalse(private in unknown, f"unexpected evidence from ambiguous OCR: {private}")
        known = self.trigger("第四个窗口", quiet, ocr="石城纪 杉音")
        self.assertIn("哨塔", known)
        self.assertNotIn("青藤", known)
        self.assertNotIn("OCR_PRIVATE_523", known)

    def test_spoken_revision_survives_session_clear_but_not_all(self):
        self.trigger(WORK, observation())
        obj = observation(notes={"杉音": "右袖改成了白鹭纹"})
        obj["segments"] = [dict(ja="", zh="别跑太快啦。", lang="zh", emotion="happy")]
        self.trigger(WORK, obj)
        self.assertEqual(_invoke_json(self.app, "POST", "/api/memory/clear", {"scope": "session"})[0], 200)
        self.tomorrow()
        self.assertIn("白鹭纹", self.recall())
        self.assertNotIn("青藤", self.recall())
        self.assertIn("浮桥", self.recall())
        self.assertEqual(_invoke_json(self.app, "DELETE", "/api/chat/history?scope=all")[0], 200)
        self.assertFalse(self.manage()["activities"])
        self.tomorrow()
        self.assertNotIn("白鹭纹", self.recall())
        self.assertNotIn("浮桥", self.recall())

    def test_old_fact_outside_working_set_is_retrievable_within_context_budget(self):
        limits = importlib.import_module("activity_memory")
        self.trigger(WORK, observation())
        for i in range(limits.MAX_NOTES + 1):
            self.now += 1
            candidate = dict(observation(notes={f"里程碑{i}": f"看见了第{i}扇圆窗和栏杆"}),
                             generation=self.brain._proactive_clear_gen, screen_mode="L3",
                             app_name="Glass", window_title=WORK)
            self.assertTrue(self.brain.commit_silent_observation(candidate)["ok"])
        self.tomorrow()
        excerpt = self.recall()
        self.assertIn("青藤", excerpt)
        self.assertLessEqual(len(excerpt), limits.MAX_CONTEXT)
        self.assertFalse(self.pool.chat_calls or self.pool.vision_calls or self.pool.ltm_calls)

    def draft(self):
        _, payload = self.stage(WORK)
        self.pool._raw_chat_responder = lambda *_: json.dumps(observation())
        _, meta = self.brain.generate_proactive_segments(payload, llm_client_inst=self.app.llm_client)
        candidate = meta["proactive_memory_candidate"]
        self.assertIn("青藤", str(candidate["continuity"]))
        return candidate

    def test_drafts_and_revoked_inflight_observations_are_not_published(self):
        self.draft()
        self.assertFalse(self.manage()["activities"])
        _, payload = self.stage(WORK)
        revoked = []

        def revoke(*_):
            self.app.realtime_hub.update_sync_state(dict(screen_mode="L0"))
            revoked.append(True)
            return json.dumps(observation())

        self.pool._raw_chat_responder = revoke
        _, result = _invoke_json(self.app, "POST", "/api/proactive/trigger", payload)
        self.assertTrue(revoked)
        self.assertFalse(result["accepted"])
        self.tomorrow()
        self.assertFalse(self.manage()["activities"])
        self.assertNotIn("青藤", self.recall())

    def test_selective_erase_invalidates_pending_drafts_and_hot_cache(self):
        self.trigger(WORK, observation())
        draft = self.draft()
        work, = self.manage()["activities"]
        note = next(n for n in work["notes"] if n["label"] == "杉音")
        self.manage(action="delete_note", id=note["id"])
        self.assertFalse(self.brain.commit_silent_observation(draft)["ok"])
        self.assertNotIn("青藤", self.recall())
        self.assertIn("浮桥", self.recall())
        self.tomorrow()
        self.assertNotIn("青藤", self.recall())
        self.assertIn("浮桥", self.recall())
        self.manage(action="delete_topic", id=work["id"])
        self.assertNotIn("浮桥", self.recall())
        self.tomorrow()
        self.assertFalse(self.manage()["activities"])

    def test_single_delete_preserves_unrelated_active_window(self):
        self.trigger(WORK, observation())
        work, = self.manage()["activities"]
        self.trigger("另一窗口", observation("远望台", {"守夜人":"穿着红色斗篷"}))
        self.manage(action="delete_topic", id=work["id"])
        self.assertIn("红色斗篷", self.recall("那个人呢？"))
        self.assertEqual(len(self.brain.proactive_memory), 1)

    def test_access_and_mutation_boundaries(self):
        self.trigger(WORK, observation())
        work, = self.manage()["activities"]
        action = dict(action="delete_topic", id=work["id"])
        for payload in (None, action):
            status, _, body = _invoke_handler(self.app, "POST" if payload else "GET", API,
                                              json_body=payload, headers={"Origin": "https://elsewhere.invalid"})
            self.assertEqual(status, 403)
            self.assertNotIn(WORK.encode(), body)
        for payload in (dict(action="set_portraits", enabled="false"), dict(action, id=True)):
            status, _, _ = _invoke_handler(self.app, "POST", API, json_body=payload, headers={"Origin": ORIGIN})
            self.assertEqual(status, 400)
        self.assertEqual(self.manage()["activities"], [work])
        self.manage(action="set_portraits", enabled=True)
        self.assertIs(self.manage()["portraits_enabled"], True)
        self.manage(action="set_portraits", enabled=False)
        self.tomorrow()
        self.assertIs(self.manage()["portraits_enabled"], False)
        self.manage(action="delete_portraits")
        self.assertIn("青藤", self.recall())

    def test_clear_all_never_reports_success_on_storage_failure(self):
        self.trigger(WORK, observation())
        with mock.patch.object(self.brain.activity_library, "mutate", side_effect=OSError("fixture error")):
            for method, path, data in (("POST", "/api/memory/clear", {"scope": "all"}),
                                       ("DELETE", "/api/chat/history?scope=all", None)):
                status, body = _invoke_json(self.app, method, path, data)
                self.assertGreaterEqual(status, 500)
                self.assertFalse(body.get("ok"))
                self.assertNotIn("fixture error", str(body))
        self.assertIn("青藤", self.recall())
        self.assertEqual(_invoke_json(self.app, "POST", "/api/memory/clear", {"scope": "all"})[0], 200)
        self.assertFalse(self.manage()["activities"])

    def test_no_screen_data_or_private_metadata_in_persistent_files(self):
        images, _ = sequence(3)
        self.trigger("LOCAL_ONLY_WINDOW_523", observation(notes={
            "画面": "data:image/jpeg;base64," + images[-1], "裸图": images[0],
            "路径": "/Users/private_example523", "邮箱": "private523@example.invalid",
            "位置": "文件在/Users/private_path523", "来源": "file:///private/tmp/private_uri523",
            "地址": r"路径C:\private_dir523",
            "名单": ["untrusted_523"], "杉音": "右袖有青藤"},
            portraits={"杉音": [0, 0, 1000, 1000], "错名": [12, 13, 100, 120]}))
        self.assertIn("青藤", self.recall())
        self.assertTrue((self.root / "activity_memory.sqlite3").exists())
        forbidden = [b"LOCAL_ONLY_WINDOW_523", b"private_example523", b"private523@", b"untrusted_523",
                     b"private_path523", b"private_uri523", b"private_dir523"]
        for frame in images:
            forbidden.extend([frame.encode(), base64.b64decode(frame)])
        for path in self.root.rglob("*"):
            if path.is_file():
                data = path.read_bytes()
                for value in forbidden:
                    self.assertFalse(value in data, f"fixture {value!r} leaked to {path.name}")

    def test_temporary_or_disabled_storage_never_writes_an_activity_database(self):
        for backend, enabled in (("memory", True), ("sqlite", False)):
            with self.subTest(backend=backend):
                folder = self.root / backend
                folder.mkdir()
                config = folder / "config.json"
                config.write_text(json.dumps({"long_term_memory": {"enabled": enabled}}))
                brain = type(self.brain)(memory_backend=backend, memory_db_path=folder / "memory.sqlite3",
                                         config_path=str(config), env_path=str(self.app.env_file),
                                         environ={}, pool=self.pool, now_fn=lambda: self.now)
                try:
                    candidate = dict(observation(), generation=brain._proactive_clear_gen,
                                     screen_mode="L3", app_name="Glass", window_title=WORK)
                    self.assertTrue(brain.commit_silent_observation(candidate)["ok"])
                finally:
                    brain.close()
                self.assertFalse((folder / "activity_memory.sqlite3").exists())
                for path in folder.iterdir():
                    self.assertNotIn("青藤".encode(), path.read_bytes())

    def test_disabling_long_term_memory_after_recall_keeps_old_notes_out_of_l3(self):
        self.trigger(WORK, observation())
        self.tomorrow()
        config = self.app.cfg_path

        def enable(value):
            cfg = json.loads(config.read_text())
            cfg["long_term_memory"]["enabled"] = value
            config.write_text(json.dumps(cfg))

        enable(False)
        self.assertNotIn("青藤", self.recall())
        enable(True)
        self.assertIn("青藤", self.recall())
        enable(False)
        prompt = self.trigger(WORK, observation(notes={"杉音": "临时穿深蓝雨衣"}))
        self.assertFalse("青藤" in prompt)
        self.tomorrow()
        self.assertIn("青藤", self.recall())
        self.assertNotIn("雨衣", self.recall())

    def test_portrait_only_crop_persists_and_opt_out_stops_transmission(self):
        # Stub only the Swift child. Exercise request, box checks, storage and API end-to-end.
        crop = b"\xff\xd8\xffisolated_portrait\xff\xd9"
        encoded = base64.b64encode(crop).decode()
        box = [80, 90, 380, 290]
        self.manage(action="set_portraits", enabled=True)
        stub = self.root / "stub"
        stub.write_bytes(b"--crop-portraits")
        with mock.patch("activity_library.CROPPER", stub), \
                mock.patch("activity_library.subprocess.run") as native:
            native.return_value.stdout = json.dumps([encoded]).encode()
            self.trigger(WORK, observation(portraits={
                "杉音": box, "约定": [0, 0, 1000, 1000], "错名": [50, 60, 100, 110]}))
            native.assert_called_once()
            packet = json.loads(native.call_args.kwargs["input"])
            self.assertEqual(packet["boxes"], [box])
            self.assertEqual(packet["image"], sequence(3)[0][-1])
        self.tomorrow()
        listing = self.manage()
        self.assertNotIn(encoded, str(listing))
        note, = [n for n in listing["activities"][0]["notes"] if n["has_portrait"]]
        self.assertEqual(note["label"], "杉音")
        path = API + "/portrait?id=" + str(note["id"])
        quiet = dict(segments=[], visual_gist="小路")
        for profile in ("deepseek", "gemini_flash", "gemini_helium", *MODELS):
            title = WORK + " · " + profile
            self.trigger(title, quiet, profile, portrait=encoded)
            self.trigger(title, quiet, profile)
        self.trigger("陌生窗口", quiet)
        self.tomorrow()
        self.trigger("通用窗口", quiet, ocr=WORK, portrait=encoded)
        self.trigger("通用窗口", quiet, ocr=WORK)
        self.manage(action="set_portraits", enabled=False)
        status, headers, data = _invoke_handler(self.app, "GET", path, headers={"Origin": ORIGIN})
        self.assertEqual((status, data), (200, crop))
        self.assertIn("no-store", headers.get("cache-control", ""))
        self.assertNotEqual(headers.get("access-control-allow-origin"), "*")
        self.assertEqual(headers.get("content-type"), "image/jpeg")
        self.assertEqual(_invoke_handler(self.app, "GET", path, headers={"Origin": "null"})[0], 403)
        prompt = self.trigger(WORK + " 第七幕", quiet)
        self.assertIn("青藤", prompt)
        self.assertNotIn(encoded, prompt)
        self.manage(action="delete_portraits")
        self.tomorrow()
        self.assertEqual(_invoke_handler(self.app, "GET", path, headers={"Origin": ORIGIN})[0], 404)
        self.assertIn("青藤", self.recall())
