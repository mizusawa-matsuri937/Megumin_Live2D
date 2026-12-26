"""Real JP-Extra integration checks. Run with Studio/.venv_sbv2/bin/python on Apple Silicon.

All traffic goes to a private, ephemeral HTTP server. No gateway, database or live
worker is involved. Pass --report PATH to save per-utterance measurements.
"""
import argparse
import base64
from contextlib import contextmanager
import http.client
import io
import json
from pathlib import Path
import sys
import threading
import unittest
import wave

import numpy as np

STUDIO = Path(__file__).resolve().parents[1] / "Megumin_Live2D_Studio"
ROOT = STUDIO / "data/sbv2_prosody_audition"
sys.path.insert(0, str(STUDIO))
import worker_sbv2_jp as worker


class Boundaries(unittest.TestCase):
    """Known quiet samples, including soft transients and real decoder window sizes."""

    def test_gaps(self):
        from sbv2_engine import Engine, pause_ms

        class Fixture(Engine):
            def __init__(self):
                self.seeds = []

            def infer(self, text, style, weight, seed, stream, **kwargs):
                self.seeds.append(seed)
                # Include a silent first window and a tail spanning multiple windows.
                # The weak 2 ms consonant on either side must survive intact.
                signal = np.zeros(72000, np.float32)
                signal[24000:44000] = 0.08
                signal[21500:21588] = signal[46412:46500] = 0.0015
                if stream:
                    yield from np.split(signal, (16384, 42000, 49200))
                else:
                    yield signal

        for style, low, high in [("Excited", 100, 150), ("Neutral", 160, 220), ("Sad", 220, 300)]:
            pauses = [pause_ms("聞いて" + mark, style) for mark in ("！」", "。", "……。")]
            self.assertTrue(low <= pauses[0] < pauses[1] < pauses[2] <= high)
            for mark, target in zip(("！」", "。", "……。"), pauses):
                with self.subTest(style=style, mark=mark):
                    fixture = Fixture()
                    args = (["聞いて" + mark, "待ってください。"], style, 1.0, 42)
                    pcm = b"".join(fixture.pcm(*args, stream=True))
                    self.assertEqual(pcm, b"".join(fixture.pcm(*args, stream=False)))
                    self.assertEqual(fixture.seeds, [42] * 4)
                    audio = np.frombuffer(pcm, dtype="<i2")
                    edges = np.flatnonzero(audio == 44)
                    self.assertEqual(len(edges), 4 * 88)
                    quiet_ms = (edges[176] - edges[175] - 1) * 1000 / 44100
                    self.assertTrue(target - 0.1 <= quiet_ms <= target + 10)
                    self.assertEqual(edges[0], 21500)
                    self.assertEqual(len(audio) - edges[-1] - 1, 25500)


class Audio(unittest.TestCase):
    report = {}

    @classmethod
    def setUpClass(cls):
        server = worker.ThreadingHTTPServer(("127.0.0.1", 0), worker.Handler)
        cls.addClassCleanup(server.server_close)
        cls.port = server.server_port
        if cls.port in (8790, 18761, 18762):
            raise RuntimeError("Refusing reserved port")
        server.worker = worker.Inference(False)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.shutdown)
        with cls.post("/load", {}) as response:
            health = json.load(response)
            if response.status != 200 or not health["loaded"]:
                raise RuntimeError(health)
        cls.report.update(port=cls.port, backend=health["backend"])
        data = json.loads((ROOT / "audition_manifest.json").read_text())
        cls.items = {x["id"]: {k: x[k] for k in ("text", "emotion", "flavor", "intensity", "seed")}
                     for x in data["items"] + data["probes"]}

    @classmethod
    @contextmanager
    def post(cls, path, data):
        conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=60)
        try:
            conn.request("POST", path, json.dumps(data).encode(), {"Content-Type": "application/json"})
            with conn.getresponse() as response:
                yield response
        finally:
            conn.close()

    def synth(self, stream, payload):
        with self.post("/synth_stream" if stream else "/synth", payload) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.getheader("X-Sample-Rate"), "44100")
            if stream:
                chunks = []
                done = None
                for line in response:
                    event = json.loads(line)
                    self.assertEqual(event["sr"], 44100)
                    if event["type"] == "done":
                        done = event
                        break
                    self.assertEqual(event["type"], "chunk")
                    data = base64.b64decode(event["pcm16_b64"], validate=True)
                    self.assertEqual(len(data), event["samples"] * 2)
                    self.assertGreater(len(data), 0)
                    chunks.append(data)
                self.assertIsNotNone(done)
                self.assertEqual(len(chunks), done["chunks"])
                pcm = b"".join(chunks)
            else:
                with wave.open(io.BytesIO(response.read())) as f:
                    self.assertEqual(f.getparams()[:3], (1, 2, 44100))
                    pcm = f.readframes(f.getnframes())
        values = np.frombuffer(pcm, dtype="<i2").astype(np.float64)
        self.assertGreater(np.max(np.abs(values)), 64)
        self.assertLess(np.max(np.abs(values)), 32767)
        return values

    def test_stream_and_wav(self):
        results = self.report["paired"] = {}
        for key, payload in self.items.items():
            with self.subTest(key=key):
                streamed = self.synth(True, payload)
                full = self.synth(False, payload)
                self.assertEqual(streamed.size, full.size)
                delta = np.abs(full - streamed)
                results[key] = dict(clauses=worker.split_clauses(payload["text"]),
                                    samples=full.size, seconds=round(full.size / 44100, 4),
                                    peak=int(np.max(np.abs(full))), max_delta_pcm=int(delta.max()))
                # Independent decoder windowing may round a sample to its neighbour.
                self.assertLessEqual(delta.max(), 2)

    def test_controls(self):
        base = dict(self.items["P3"], length_scale=1., sdp_ratio=.2, noise_scale=.6,
                    noise_scale_w=.8, style_weight=1., use_marine=False)
        reference = self.synth(False, base)
        results = self.report["controls"] = {"reference": reference.size}
        for param, val in dict(length_scale=1.12, sdp_ratio=.45, noise_scale=.4,
                               noise_scale_w=.35, style_weight=.8).items():
            with self.subTest(param=param):
                altered = self.synth(False, dict(base, **{param: val}))
                results[param] = altered.size
                self.assertFalse(np.array_equal(reference, altered))
                if param == "length_scale":
                    self.assertGreater(altered.size, reference.size)
                if param == "noise_scale":
                    self.assertEqual(altered.size, reference.size)
        # With SDP disabled, changing its sampling scale must have no effect.
        pure_dp = dict(base, sdp_ratio=0.)
        np.testing.assert_array_equal(self.synth(False, pure_dp),
                                      self.synth(False, dict(pure_dp, noise_scale_w=0.)))

    def test_interrupt_and_resume(self):
        short = self.items["R1"]
        expected = self.synth(False, short)
        with self.post("/synth_stream", dict(text=self.items["P4"]["text"] * 4)) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.readline())["type"], "chunk")
        np.testing.assert_array_equal(self.synth(False, short), expected)
        self.report["resume_exact"] = True

    def test_marine_per_request(self):
        from importlib.util import find_spec
        from sbv2_prosody import _MARINE

        if not (_MARINE / "model.pth").is_file() or not find_spec("marine"):
            self.skipTest("Optional marine weights and package unavailable")
        payload = self.items["M2"]
        off = self.synth(False, dict(payload, use_marine=False))
        on = self.synth(False, dict(payload, use_marine=True))
        streamed = self.synth(True, dict(payload, use_marine=True))
        self.assertFalse(np.array_equal(off, on))
        np.testing.assert_allclose(on, streamed, rtol=0, atol=2)
        np.testing.assert_array_equal(off, self.synth(False, dict(payload, use_marine=False)))
        self.report["marine_m2"] = dict(off_samples=off.size, on_samples=on.size,
                                        off_after_on_exact=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    tests = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    if args.report:
        args.report.write_text(json.dumps(Audio.report, ensure_ascii=False, indent=2) + "\n")
    sys.exit(not result.wasSuccessful())
