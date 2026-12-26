"""L3 screen sequences through Studio's HTTP handlers, with no live screen or network."""

import base64
import contextlib
import io
import json
import pathlib
import tempfile
import unittest

from suite_task13_perf_token_and_l4_voice import _IsolatedApp, _RecordingPool, _invoke_json


def sequence(count=5):
    images = [base64.b64encode(b"\xff\xd8\xff" + bytes([i]) * 32 + b"\xff\xd9").decode("ascii")
              for i in range(count)]
    return images, {
        "source": "screen_auto", "mime_type": "image/jpeg", "data_b64": images[-1],
        "preceding_frames": [
            {"data_b64": data, "seconds_ago": (count - i - 1) * 5}
            for i, data in enumerate(images[:-1])
        ],
    }


def configure_deepseek(app, model="deepseek-flash"):
    """Update this fixture's temporary settings only, leaving legacy fixtures untouched."""
    cfg = json.loads(app.cfg_path.read_text(encoding="utf-8"))
    cfg["model"] = cfg["model_profiles"]["deepseek"]["model"] = model
    app.cfg_path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")


def direct_request(case, pool, profile, images, *, count=1):
    """Check the exact endpoint, single submission and order of a batch of distinct frames."""
    if profile == "deepseek":
        case.assertEqual(len(pool.vision_calls), 0)
        case.assertEqual(len(pool.chat_calls), count)
        call = pool.chat_calls[-1]
        case.assertEqual(call["url"], "https://api.deepseek.com/v1/chat/completions")
        packet = call["payload"]
        case.assertEqual(packet["model"], "deepseek-flash")
        parts = packet["messages"][-1]["content"]
        case.assertIsInstance(parts, list)
        case.assertEqual([p["image_url"]["url"] for p in parts if p["type"] == "image_url"],
                         ["data:image/jpeg;base64," + data for data in images])
    else:
        case.assertEqual(len(pool.chat_calls), 0)
        case.assertEqual(len(pool.vision_calls), count)
        call = pool.vision_calls[-1]
        model = {"gemini_flash": "gemini-3.8-flash", "gemini_helium": "gemini-helium"}[profile]
        case.assertTrue(call["url"].endswith(f"/{model}:generateContent"))
        packet = call["payload"]
        parts = packet["contents"][0]["parts"]
        case.assertEqual([p["inlineData"]["data"] for p in parts if "inlineData" in p], images)
    for data in images:
        case.assertEqual(json.dumps(packet).count(data), 1)
    return packet, parts


class L3PlayTests(unittest.TestCase):
    def studio(self, profile="deepseek"):
        temp = tempfile.TemporaryDirectory(prefix="megumin_l3_")
        self.addCleanup(temp.cleanup)
        gist = "血量下降，随后回升，最后停在结算页"
        response = json.dumps({
            "visual_gist": gist,
            "segments": [{"ja": "危なかったですね！", "zh": "刚才真险呀！", "emotion": "excited", "lang": "ja"}],
        }, ensure_ascii=False)
        pool = _RecordingPool(
            vision_responder=lambda *_: response, raw_chat_responder=lambda *_: response,
        )
        app = _IsolatedApp(pathlib.Path(temp.name), pool=pool, default_model_profile=profile)
        self.addCleanup(app.close)
        configure_deepseek(app)
        status, _ = _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L3", "model_profile": profile})
        self.assertEqual(status, 200)
        return app, pool

    def test_ordered_sequence_across_selected_models(self):
        for profile, count in (("gemini_flash", 5), ("gemini_helium", 4), ("deepseek", 3), ("deepseek", 2)):
            with self.subTest(profile=profile):
                app, pool = self.studio(profile)
                images, payload = sequence(count)
                status, staged = _invoke_json(app, "POST", "/api/attachments/stage", payload)
                self.assertEqual(status, 200)
                self.assertNotIn("preceding_frames", staged)
                aid = staged["attachment_id"]
                status, reply = _invoke_json(app, "POST", "/api/proactive/trigger", {
                    "client_id": "pet-main", "screen_mode": "L3", "event_type": "visual_change",
                    "frontmost_category": "game", "attachment_id": aid, "app_name": "Game",
                    "is_fullscreen": True, "voice_override": "allow_voice",
                })
                self.assertEqual((status, reply.get("accepted")), (200, True))
                self.assertEqual(len(reply["segments"]), 1)
                self.assertTrue(reply["should_speak"])
                self.assertIsNone(app.agent_brain.staging_pool.get(aid))
                packet, parts = direct_request(self, pool, profile, images)
                self.assertEqual([p["text"] for p in parts[:-1:2]], [
                    f"【{age:.1f}秒前】" for age in range((count - 1) * 5, 0, -5)
                ] + ["【现在】"])
                prompt = parts[-1]["text"]
                self.assertTrue(prompt)
                observation = app.agent_brain.proactive_memory.snapshot()[-1]
                # The full change must reach memory, even if her remark is only an exclamation.
                self.assertEqual(observation["visual_gist"], "血量下降，随后回升，最后停在结算页")
                self.assertEqual(observation["spoken_zh"], reply["segments"][0]["zh"])
                self.assertEqual(reply["segments"], [{"ja": "危なかったですね！", "zh": "刚才真险呀！",
                                                      "emotion": "excited", "lang": "ja"}])
                public = json.dumps([reply, app.agent_brain.proactive_memory.snapshot()])
                for data in images:
                    self.assertNotIn(data, public)
                # The direct model produces this evidence. There is no prior caption request.
                self.assertNotIn(observation["visual_gist"], json.dumps(packet, ensure_ascii=False))

    def test_closed_chat_does_not_become_a_new_watch_request(self):
        for profile in ("deepseek", "gemini_flash", "gemini_helium"):
            with self.subTest(profile=profile):
                app, pool = self.studio(profile)
                app.memory_store.append_turn("明信片我已经寄走了", [
                    {"lang": "zh", "ja": "", "zh": "一定能按时送达。", "emotion": "happy"}
                ])
                receipts = []
                for offset in (0, 5):
                    images, batch = sequence()
                    if offset:
                        images = [base64.b64encode(b"\xff\xd8\xff" + bytes([offset+i])*32 + b"\xff\xd9").decode()
                                  for i in range(5)]
                        batch["data_b64"] = images[-1]
                        for before, image in zip(batch["preceding_frames"], images):
                            before["data_b64"] = image
                    _, staged = _invoke_json(app, "POST", "/api/attachments/stage", batch)
                    _, out = _invoke_json(app, "POST", "/api/proactive/trigger", {
                        "screen_mode": "L3", "event_type": "visual_change", "app_name": "View",
                        "attachment_id": staged["attachment_id"],
                    })
                    self.assertTrue(out["accepted"])
                    receipts.append(out)
                    packet, parts = direct_request(self, pool, profile, images, count=len(receipts))
                    self.assertEqual(parts[-1]["text"].count("血量下降"), len(receipts) - 1)
                    self.assertNotIn("明信片", json.dumps(packet, ensure_ascii=False))
                    self.assertNotIn("按时送达", json.dumps(packet, ensure_ascii=False))
                    if profile == "deepseek":
                        messages = packet["messages"]
                        self.assertEqual([m["role"] for m in messages if m["role"] != "system"], ["user"])
                self.assertGreater(receipts[1]["event_seq"], receipts[0]["event_seq"])
                self.assertNotEqual(receipts[1]["utterance_id"], receipts[0]["utterance_id"])
                # The fixture deliberately returns the same valid reaction for both sets.
                self.assertEqual(receipts[1]["segments"], receipts[0]["segments"])
                self.assertEqual(app.memory_store.get_history()[0]["user"], "明信片我已经寄走了")

    def test_repeated_frames_and_irregular_gaps_in_metadata_only_log(self):
        app, pool = self.studio("gemini_flash")
        images, payload = sequence(4)
        payload["preceding_frames"][0]["seconds_ago"] = 21.75
        payload["preceding_frames"][1]["data_b64"] = images[0]
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            for _ in range(2):
                _, stage = _invoke_json(app, "POST", "/api/attachments/stage", payload)
                _, reply = _invoke_json(app, "POST", "/api/proactive/trigger", {
                    "screen_mode": "L3", "event_type": "visual_change", "app_name": "PrivateGame",
                    "frontmost_category": "game", "attachment_id": stage["attachment_id"],
                })
                self.assertTrue(reply["accepted"])
        parts = pool.vision_calls[-1]["payload"]["contents"][0]["parts"]
        self.assertIn("21.8秒前", parts[0]["text"])
        self.assertNotIn("本帧", parts[-1]["text"])
        self.assertEqual(log.getvalue().count("frames=4 distinct=3 span_s=21.8 http=200"), 2)
        self.assertEqual(log.getvalue().count("[L3Result] status=observed segments=1"), 2)
        for forbidden in [*images, "PrivateGame", "血量", "真险"]:
            self.assertNotIn(forbidden, log.getvalue())

    def test_identical_run_shares_pixels_but_a_single_changed_middle_frame_survives(self):
        app, pool = self.studio("gemini_flash")
        for sequence_ids in ((0, 0, 0, 0, 0), (0, 0, 1, 0, 0), (0, 1, 1, 1, 2)):
            with self.subTest(sequence_ids=sequence_ids):
                images, batch = sequence()
                samples = [images[i] for i in sequence_ids]
                for p, data in zip(batch["preceding_frames"], samples):
                    p["data_b64"] = data
                batch["data_b64"] = samples[-1]
                _, staged = _invoke_json(app, "POST", "/api/attachments/stage", batch)
                _, out = _invoke_json(app, "POST", "/api/proactive/trigger", {
                    "screen_mode": "L3", "event_type": "visual_change", "attachment_id": staged["attachment_id"],
                })
                self.assertTrue(out["accepted"])
                parts = pool.vision_calls[-1]["payload"]["contents"][0]["parts"]
                actual = [p["inlineData"]["data"] for p in parts if "inlineData" in p]
                self.assertEqual(len(actual), {1: 3, 2: 5, 3: 4}[len(set(samples))])
                timeline = []
                for i, p in enumerate(parts[:-1]):
                    if "text" in p:
                        age = 20 - len(timeline) * 5
                        self.assertIn(f"{age:.1f}秒前" if age else "现在", p["text"])
                        timeline.append(parts[i+1]["inlineData"]["data"] if "inlineData" in parts[i+1] else timeline[-1])
                self.assertEqual(timeline, samples)
                self.assertNotIn("mediaResolution", parts[-2])

    def test_reject_invalid_and_discard_whole_batch_on_l0(self):
        app, pool = self.studio()
        _, payload = sequence()
        prior = payload["preceding_frames"]
        for invalid in (prior[::-1], [], prior * 2, [None, None],
                        [dict(prior[0], seconds_ago=31), prior[1]],
                        [dict(prior[0], data_b64="!"), prior[1]]):
            status, _ = _invoke_json(app, "POST", "/api/attachments/stage", dict(payload, preceding_frames=invalid))
            self.assertEqual(status, 400)
        status, _ = _invoke_json(app, "POST", "/api/attachments/stage", dict(payload, source="paste"))
        self.assertEqual(status, 400)
        _, staged = _invoke_json(app, "POST", "/api/attachments/stage", payload)
        _invoke_json(app, "POST", "/api/sync/state", {"screen_mode": "L0"})
        self.assertIsNone(app.agent_brain.staging_pool.get(staged["attachment_id"]))
        _, reply = _invoke_json(app, "POST", "/api/proactive/trigger", {
            "event_type": "visual_change", "attachment_id": staged["attachment_id"], "screen_mode": "L3",
        })
        self.assertFalse(reply["accepted"])
        self.assertFalse(reply["discarded_attachment"])  # revocation purged it before this late trigger
        self.assertIsNone(app.agent_brain.staging_pool.get(staged["attachment_id"]))
        self.assertFalse(pool.vision_calls)
        self.assertFalse(pool.chat_calls)


if __name__ == "__main__":
    unittest.main()
