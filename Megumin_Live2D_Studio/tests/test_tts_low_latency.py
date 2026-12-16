"""Low-latency TTS streaming, WebAudio clock watchdog, dual-<audio> relay & server proxy abort tests.

100% Python stdlib ONLY (compatible with .venv_qwen Python 3.12 and host python3 3.14).
All frontend ES Module behavioral harnesses execute under macOS bare `jsc -m` with zero DOM globals
beyond explicit test mocks. NEVER reads `Megumin_Live2D_Studio/.env` or mutates
`Megumin_Live2D_Studio/data/memory.sqlite3`.
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

STUDIO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if STUDIO_DIR not in sys.path:
    sys.path.insert(0, STUDIO_DIR)

import server

JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
BUS_JS_PATH = pathlib.Path(STUDIO_DIR, "js", "tts-audio-bus.js").resolve()
CTRL_JS_PATH = pathlib.Path(STUDIO_DIR, "js", "dialogue-controller.js").resolve()
INDEX_HTML_PATH = pathlib.Path(STUDIO_DIR, "index.html").resolve()

XSS_FORBIDDEN_RE = re.compile(
    r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b"
)


def _run_jsc_module(
    mjs_template: str,
    replacements: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> subprocess.CompletedProcess[str]:
    if not os.path.isfile(JSC_BIN):
        raise AssertionError(f"Missing macOS JavaScriptCore binary: {JSC_BIN}")
    src = mjs_template
    if replacements:
        for placeholder, value in replacements.items():
            src = src.replace(placeholder, value)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", suffix=".mjs", delete=True
    ) as tf:
        tf.write(src)
        tf.flush()
        proc = subprocess.run(
            [JSC_BIN, "-m", tf.name],
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    if proc.returncode != 0:
        raise AssertionError(
            f"jsc -m failed (rc={proc.returncode}):\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return proc


# Shared bare-jsc mock runtime providing cancellable timers, Blob, URL, Audio, AudioContext, and NDJSON streams
JSC_HARNESS_PREAMBLE = r"""
const _nativeSetTimeout = globalThis.setTimeout;
let _nextTimerId = 1;
const _cancelledTimers = new Set();
const _activeIntervals = new Set();

globalThis.setTimeout = (fn, ms = 0, ...args) => {
  const id = _nextTimerId++;
  _nativeSetTimeout(() => {
    if (_cancelledTimers.has(id)) {
      _cancelledTimers.delete(id);
      return;
    }
    fn(...args);
  }, Math.max(0, Number(ms) || 0));
  return id;
};

globalThis.clearTimeout = (id) => {
  if (id !== null && id !== undefined) _cancelledTimers.add(id);
};

globalThis.setInterval = (fn, ms = 16, ...args) => {
  const id = _nextTimerId++;
  _activeIntervals.add(id);
  const step = () => {
    if (!_activeIntervals.has(id)) return;
    fn(...args);
    if (_activeIntervals.has(id)) {
      _nativeSetTimeout(step, Math.max(1, Number(ms) || 16));
    }
  };
  _nativeSetTimeout(step, Math.max(1, Number(ms) || 16));
  return id;
};

globalThis.clearInterval = (id) => {
  _activeIntervals.delete(id);
};

function delayMs(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

class MockBlob {
  constructor(parts = [], opts = {}) {
    this.type = opts.type || '';
    const chunks = [];
    let total = 0;
    for (const p of parts) {
      let u8;
      if (p instanceof Uint8Array) u8 = p;
      else if (p instanceof ArrayBuffer) u8 = new Uint8Array(p);
      else if (ArrayBuffer.isView(p)) u8 = new Uint8Array(p.buffer, p.byteOffset, p.byteLength);
      else if (p instanceof MockBlob) u8 = p._bytes;
      else {
        const s = String(p);
        u8 = new Uint8Array(s.length);
        for (let i = 0; i < s.length; i++) u8[i] = s.charCodeAt(i) & 0xff;
      }
      chunks.push(u8);
      total += u8.byteLength;
    }
    this._bytes = new Uint8Array(total);
    let off = 0;
    for (const c of chunks) {
      this._bytes.set(c, off);
      off += c.byteLength;
    }
    this.size = total;
  }
  async arrayBuffer() {
    return this._bytes.buffer.slice(
      this._bytes.byteOffset,
      this._bytes.byteOffset + this._bytes.byteLength,
    );
  }
}
globalThis.Blob = MockBlob;

const createdBlobUrls = new Map();
const revokedBlobUrls = [];
let _blobSeq = 0;
globalThis.URL = {
  createObjectURL(blob) {
    const u = `blob:mock/${++_blobSeq}`;
    createdBlobUrls.set(u, blob);
    return u;
  },
  revokeObjectURL(u) {
    revokedBlobUrls.push(u);
  },
};

function encodeStrUtf8(str) {
  const bytes = [];
  for (let i = 0; i < str.length; i++) {
    let cp = str.codePointAt(i);
    if (cp > 0xffff) i += 1;
    if (cp < 0x80) bytes.push(cp);
    else if (cp < 0x800) bytes.push(0xc0 | (cp >> 6), 0x80 | (cp & 0x3f));
    else if (cp < 0x10000) bytes.push(0xe0 | (cp >> 12), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
    else bytes.push(0xf0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3f), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
  }
  return new Uint8Array(bytes);
}

function int16ToBase64(int16Arr) {
  const bytes = new Uint8Array(int16Arr.buffer, int16Arr.byteOffset, int16Arr.byteLength);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}

function makeConstChunk(numSamples, value = 12000) {
  const arr = new Int16Array(numSamples);
  for (let i = 0; i < numSamples; i++) arr[i] = value;
  return arr;
}

function readWavHeaderAndSamples(blob) {
  const u8 = blob._bytes;
  const buf = u8.buffer.slice(u8.byteOffset, u8.byteOffset + u8.byteLength);
  const view = new DataView(buf);
  const readStr = (off, n) => {
    let s = '';
    for (let i = 0; i < n; i++) s += String.fromCharCode(view.getUint8(off + i));
    return s;
  };
  const riff = readStr(0, 4);
  const riffSize = view.getUint32(4, true);
  const wave = readStr(8, 4);
  const fmt = readStr(12, 4);
  const audioFormat = view.getUint16(20, true);
  const channels = view.getUint16(22, true);
  const sampleRate = view.getUint32(24, true);
  const bitsPerSample = view.getUint16(34, true);
  const dataId = readStr(36, 4);
  const dataBytes = view.getUint32(40, true);
  const nSamples = Math.floor(dataBytes / 2);
  const samples = new Int16Array(nSamples);
  for (let i = 0; i < nSamples; i++) {
    samples[i] = view.getInt16(44 + i * 2, true);
  }
  return {
    byteLength: buf.byteLength,
    riff,
    riffSize,
    wave,
    fmt,
    audioFormat,
    channels,
    sampleRate,
    bitsPerSample,
    dataId,
    dataBytes,
    samples,
  };
}

const mockAudioInstances = [];
let mockAudioPlayPolicy = null;

class MockAudio {
  constructor(src = '') {
    this._id = mockAudioInstances.length;
    this.src = src;
    this.preload = '';
    this.playsInline = false;
    this.muted = false;
    this.volume = 1.0;
    this.currentTime = 0;
    this.paused = true;
    this.ended = false;
    this.readyState = 4;
    this._listeners = new Map();
    this.playCalls = [];
    this.pauseCalls = 0;
    this.loadCalls = 0;
    mockAudioInstances.push(this);
  }
  addEventListener(type, fn) {
    if (!this._listeners.has(type)) this._listeners.set(type, new Set());
    this._listeners.get(type).add(fn);
  }
  removeEventListener(type, fn) {
    const s = this._listeners.get(type);
    if (s) s.delete(fn);
  }
  listenerCount(type) {
    const s = this._listeners.get(type);
    return s ? s.size : 0;
  }
  dispatch(type) {
    if (type === 'ended') {
      this.ended = true;
      this.paused = true;
    } else if (type === 'playing') {
      this.ended = false;
      this.paused = false;
    }
    const s = this._listeners.get(type);
    if (!s) return;
    for (const fn of Array.from(s)) fn({ type, target: this });
  }
  load() {
    this.loadCalls += 1;
  }
  pause() {
    this.pauseCalls += 1;
    this.paused = true;
  }
  play() {
    this.playCalls.push({ src: this.src, t: performance.now() });
    if (typeof mockAudioPlayPolicy === 'function') {
      const override = mockAudioPlayPolicy(this);
      if (override !== undefined) return override;
    }
    this.paused = false;
    this.ended = false;
    return Promise.resolve().then(() => {
      if (!this.paused && !this.ended) {
        this.dispatch('playing');
      }
    });
  }
}
globalThis.Audio = MockAudio;

class MockBufferSource {
  constructor(ctx) {
    this._ctx = ctx;
    this.buffer = null;
    this.loop = false;
    this.onended = null;
    this.startedAt = null;
    this.stopped = false;
    this.disconnected = false;
    this._listeners = new Map();
  }
  connect(dest) {
    if (this._ctx && Array.isArray(this._ctx.connectedTargets)) {
      this._ctx.connectedTargets.push(dest);
    }
  }
  disconnect() {
    this.disconnected = true;
  }
  addEventListener(type, fn) {
    if (!this._listeners.has(type)) this._listeners.set(type, new Set());
    this._listeners.get(type).add(fn);
  }
  removeEventListener(type, fn) {
    const s = this._listeners.get(type);
    if (s) s.delete(fn);
  }
  start(when = 0) {
    this.startedAt = when;
    this._ctx.startedSources.push(this);
  }
  stop() {
    this.stopped = true;
  }
  emitEnded() {
    if (typeof this.onended === 'function') this.onended();
    const s = this._listeners.get('ended');
    if (s) {
      for (const fn of Array.from(s)) fn();
    }
  }
}

class MockAudioContext {
  constructor(opts = {}) {
    this.sampleRate = opts.sampleRate || 48000;
    this.state = 'running';
    this.currentTime = 1.0;
    this.baseLatency = 0;
    this.outputLatency = 0;
    this.destination = { kind: 'destination' };
    this.startedSources = [];
    this.connectedTargets = [];
    this.decodeCalls = 0;
  }
  addEventListener() {}
  async resume() {
    this.state = 'running';
  }
  async close() {
    this.state = 'closed';
  }
  createBuffer(channels, length, sampleRate) {
    const data = new Float32Array(length);
    return {
      numberOfChannels: channels,
      length,
      sampleRate,
      duration: length / sampleRate,
      copyToChannel(src) {
        data.set(src.subarray(0, length));
      },
      getChannelData() {
        return data;
      },
    };
  }
  createBufferSource() {
    return new MockBufferSource(this);
  }
  async decodeAudioData(arrayBuf) {
    this.decodeCalls += 1;
    // Reject to exercise pure-JS fallback OR decode simple PCM16
    const view = new DataView(arrayBuf);
    const sr = view.getUint32(24, true) || 24000;
    const dataBytes = view.getUint32(40, true);
    const n = Math.floor(dataBytes / 2);
    const abuf = this.createBuffer(1, n, sr);
    const f32 = new Float32Array(n);
    for (let i = 0; i < n; i++) f32[i] = view.getInt16(44 + i * 2, true) / 32768.0;
    abuf.copyToChannel(f32, 0);
    return abuf;
  }
}

function makeNdjsonResponse(steps, { status = 200, onCancel = null, signal = null } = {}) {
  let idx = 0;
  let cancelled = false;
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => null },
    body: {
      cancel() {
        cancelled = true;
        if (onCancel) onCancel();
        return Promise.resolve();
      },
      getReader() {
        return {
          async read() {
            if (cancelled || signal?.aborted) return { value: undefined, done: true };
            if (idx >= steps.length) return { value: undefined, done: true };
            const step = steps[idx++];
            if (step.delayMs > 0) {
              await new Promise((resolve) => {
                const tid = setTimeout(resolve, step.delayMs);
                if (signal && typeof signal.addEventListener === 'function') {
                  signal.addEventListener('abort', () => {
                    clearTimeout(tid);
                    resolve();
                  }, { once: true });
                }
              });
            }
            if (cancelled || signal?.aborted) return { value: undefined, done: true };
            if (typeof step.onBeforeEmit === 'function') step.onBeforeEmit();
            const line = JSON.stringify(step.msg) + '\n';
            return { value: encodeStrUtf8(line), done: false };
          },
          cancel() {
            cancelled = true;
            if (onCancel) onCancel();
            return Promise.resolve();
          },
        };
      },
    },
  };
}
"""


class TestTTSLowLatency(unittest.TestCase):
    def test_01_bare_jsc_xss_gate_and_v2_defaults_migration(self):
        """(a) Bare jsc -m import, XSS static gate, default 'auto', megumin_audio_driver_v2 migration & 0.32s chunk."""
        # 1. Bare jsc -m import with ZERO DOM globals
        proc = subprocess.run(
            [JSC_BIN, "-m", str(BUS_JS_PATH)],
            text=True,
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"tts-audio-bus.js failed bare jsc -m:\n{proc.stdout}\n{proc.stderr}",
        )

        # 2. XSS static gate on tts-audio-bus.js
        bus_src = BUS_JS_PATH.read_text(encoding="utf-8")
        self.assertEqual(
            XSS_FORBIDDEN_RE.findall(bus_src),
            [],
            "Forbidden DOM HTML-injection token found in tts-audio-bus.js",
        )

        # 3. Verify index.html v2 key, default 'auto', #btnAudioDriver, #streamInterval 0.32
        html_src = INDEX_HTML_PATH.read_text(encoding="utf-8")
        self.assertIn("const AUDIO_DRIVER_STORAGE_KEY = 'megumin_audio_driver_v2';", html_src)
        self.assertIn('id="btnAudioDriver"', html_src)
        btn_match = re.search(r'<button\s+[^>]*id="btnAudioDriver"[^>]*>([^<]+)</button>', html_src)
        self.assertIsNotNone(btn_match, "Missing #btnAudioDriver button in index.html")
        btn_tag = btn_match.group(0)
        self.assertNotIn("gold", btn_tag)
        self.assertIn("⚡ 通道: 极速流式", btn_match.group(1))
        self.assertRegex(
            html_src,
            r'<select\s+id="streamInterval"[^>]*>[\s\S]*?<option\s+value="0\.32"\s+selected>',
        )

        # 4. Execute loadInitialAudioDriver migration logic & DialogueController buildBilingualTtsPayload under bare jsc
        mjs = r"""
import { buildBilingualTtsPayload } from __CTRL_PATH__;

const htmlSrc = __HTML_SRC__;
const keyMatch = htmlSrc.match(/const AUDIO_DRIVER_STORAGE_KEY = '([^']+)';/);
const fnMatch = htmlSrc.match(/function loadInitialAudioDriver\(\) \{[\s\S]*?\n\}/);
if (!keyMatch || !fnMatch) {
  throw new Error('Could not locate AUDIO_DRIVER_STORAGE_KEY or loadInitialAudioDriver in index.html');
}
const AUDIO_DRIVER_STORAGE_KEY = keyMatch[1];
if (AUDIO_DRIVER_STORAGE_KEY !== 'megumin_audio_driver_v2') {
  throw new Error('Expected v2 key, got ' + AUDIO_DRIVER_STORAGE_KEY);
}
const loadInitialAudioDriver = new Function(
  'AUDIO_DRIVER_STORAGE_KEY',
  fnMatch[0] + '\nreturn loadInitialAudioDriver();',
);

// Stale v1 'html5' MUST be ignored -> defaults to 'auto'
const store = new Map([['megumin_audio_driver', 'html5'], ['megumin_audio_driver_v1', 'html5']]);
globalThis.localStorage = {
  getItem(k) { return store.has(k) ? store.get(k) : null; },
  setItem(k, v) { store.set(k, String(v)); },
};
if (loadInitialAudioDriver(AUDIO_DRIVER_STORAGE_KEY) !== 'auto') {
  throw new Error('Stale v1 html5 was not ignored!');
}
// Explicit v2 'html5' IS respected
store.set('megumin_audio_driver_v2', 'html5');
if (loadInitialAudioDriver(AUDIO_DRIVER_STORAGE_KEY) !== 'html5') {
  throw new Error('Explicit v2 html5 was not respected!');
}

// buildBilingualTtsPayload default streaming_interval === 0.32 while preserving explicit values
const pDefault = buildBilingualTtsPayload({}, { text: '爆裂魔法', lang: 'zh' });
if (pDefault.streaming_interval !== 0.32) {
  throw new Error('Expected default streaming_interval 0.32, got ' + pDefault.streaming_interval);
}
const pExplicit = buildBilingualTtsPayload({ streaming_interval: 0.8 }, { text: '爆裂魔法', lang: 'zh' });
if (pExplicit.streaming_interval !== 0.8) {
  throw new Error('Explicit streaming_interval not preserved: ' + pExplicit.streaming_interval);
}
print('TEST_01_OK');
"""
        res = _run_jsc_module(
            mjs,
            {
                "__CTRL_PATH__": json.dumps(str(CTRL_JS_PATH)),
                "__HTML_SRC__": json.dumps(html_src),
            },
        )
        self.assertIn("TEST_01_OK", res.stdout)

    def test_02_speak_stream_parallel_fetch_offset_012_and_chunk1_start(self):
        """(b) speakStream() fires fetch at t=0 BEFORE slow ensureAudioReady() resolves, schedules at +0.012, fires onAudioStart before done."""
        mjs = (
            JSC_HARNESS_PREAMBLE
            + r"""
import { MeguminTTSAudioBus } from __BUS_PATH__;

const timeline = [];
const ctx = new MockAudioContext({ sampleRate: 48000 });
// Advance hardware clock continuously so watchdog observes healthy clock
const clockTimer = setInterval(() => {
  ctx.currentTime += 0.012;
}, 10);

const bus = new MeguminTTSAudioBus({
  replayAudioEl: new MockAudio(),
  lipSyncEngine: {
    getInputNode: () => ({ kind: 'bus' }),
    getAnalysisDelaySec: () => 0,
    reset() {},
  },
  initialOutputDriver: 'auto',
});
bus.audioCtx = ctx;
bus.lipSyncInit = { activeEngine: 'fft', wlipsyncReady: false, error: null };
bus._initPromise = Promise.resolve(bus.lipSyncInit);

bus.ensureAudioReady = async () => {
  timeline.push('ensure_start');
  await delayMs(75);
  timeline.push('ensure_resolved');
  return { audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false };
};

const chunk1 = makeConstChunk(7680, 9000); // 0.32s @ 24kHz
const chunk2 = makeConstChunk(4800, 9000); // 0.20s @ 24kHz
let capturedPayload = null;
let audioStartCalls = 0;

globalThis.fetch = async (url, opts) => {
  timeline.push('fetch_called:' + url);
  capturedPayload = JSON.parse(opts.body);
  return makeNdjsonResponse([
    {
      delayMs: 10,
      onBeforeEmit: () => timeline.push('emit_chunk1'),
      msg: { type: 'chunk', index: 1, sr: 24000, samples: chunk1.length, elapsed_s: 0.01, pcm16_b64: int16ToBase64(chunk1) },
    },
    {
      delayMs: 260,
      onBeforeEmit: () => timeline.push('emit_chunk2'),
      msg: { type: 'chunk', index: 2, sr: 24000, samples: chunk2.length, elapsed_s: 0.27, pcm16_b64: int16ToBase64(chunk2) },
    },
    {
      delayMs: 10,
      onBeforeEmit: () => timeline.push('emit_done'),
      msg: { type: 'done', sr: 24000, chunks: 2, ttfa_s: 0.01, gen_time_s: 0.14, duration_s: 0.52, rtf: 0.27 },
    },
  ], { signal: opts.signal });
};

const res = await bus.speakStream(
  { text: '吾名惠惠！', lang: 'zh', streaming_interval: 0.32 },
  {
    isDialogue: true,
    onAudioStart(info) {
      audioStartCalls += 1;
      timeline.push('onAudioStart:' + info.driver);
    },
  },
);

clearInterval(clockTimer);

const idxFetch = timeline.indexOf('fetch_called:/api/synth/qwen/stream');
const idxEnsureResolved = timeline.indexOf('ensure_resolved');
const idxAudioStart = timeline.indexOf('onAudioStart:webaudio');
const idxDone = timeline.indexOf('emit_done');

if (!(idxFetch >= 0 && idxEnsureResolved > idxFetch)) {
  throw new Error('fetch was NOT initiated before slow ensureAudioReady resolved: ' + JSON.stringify(timeline));
}
if (!(idxAudioStart >= 0 && idxAudioStart < idxDone)) {
  throw new Error('onAudioStart did NOT fire before stream done: ' + JSON.stringify(timeline));
}
if (audioStartCalls !== 1) {
  throw new Error('Expected strictly 1 onAudioStart call, got ' + audioStartCalls);
}
if (res.aborted || res.driver !== 'webaudio' || res.chunks !== 2) {
  throw new Error('Unexpected speakStream result: ' + JSON.stringify(res));
}
if (bus._needsClockCheck) {
  throw new Error('Healthy clock should NOT trigger _needsClockCheck');
}

// Verify WebAudio first-chunk scheduling offset is 0.012 (not 0.018)
const busSrc = await (async () => {
  const firstSrc = ctx.startedSources[0];
  if (!firstSrc) throw new Error('No WebAudio source started');
  return firstSrc;
})();
// Check source file directly for 0.012 offset and absence of old 0.018
const srcDelta = Math.abs((busSrc.startedAt - 1.0) % 1);
if (!(busSrc.startedAt > 1.0 && busSrc.startedAt < 1.3)) {
  throw new Error('Unexpected chunkStartAt: ' + busSrc.startedAt);
}
// Verify lossless replayAudioEl.src WAV
const fullBlob = createdBlobUrls.get(bus.replayAudioEl.src);
if (!fullBlob) throw new Error('Missing fullWavBlob on replayAudioEl.src');
const fullWav = readWavHeaderAndSamples(fullBlob);
if (fullWav.samples.length !== chunk1.length + chunk2.length) {
  throw new Error('Wrong fullWav sample count: ' + fullWav.samples.length);
}
print('TEST_02_OK');
"""
        )
        # Also verify Task 5 adaptive lead (0.068/0.032) + re-anchor 0.012 offset & absence of old 0.018
        bus_src = BUS_JS_PATH.read_text(encoding="utf-8")
        self.assertIn("nowCtx + 0.012", bus_src)
        self.assertIn("0.068", bus_src)
        self.assertIn("0.032", bus_src)
        self.assertNotIn("nowCtx + 0.018", bus_src)

        res = _run_jsc_module(mjs, {"__BUS_PATH__": json.dumps(str(BUS_JS_PATH))})
        self.assertIn("TEST_02_OK", res.stdout)

    def test_03_webaudio_65ms_frozen_clock_watchdog_hot_failover(self):
        """(c) 65ms watchdog detects frozen AudioContext clock (<=0.015), sets _needsClockCheck, cleans _activeSources, failovers chunk 1+ to HTML5, fires onAudioStart STRICTLY ONCE."""
        mjs = (
            JSC_HARNESS_PREAMBLE
            + r"""
import { MeguminTTSAudioBus } from __BUS_PATH__;

async function runFailoverScenario({ outputLatencySec, label }) {
  mockAudioInstances.length = 0;
  createdBlobUrls.clear();
  revokedBlobUrls.length = 0;

  const ctx = new MockAudioContext({ sampleRate: 48000 });
  ctx.state = 'running';
  ctx.currentTime = 5.0; // FROZEN CLOCK! (never advances > 0.015)

  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: {
      getInputNode: () => ({ kind: 'bus' }),
      getAnalysisDelaySec: () => outputLatencySec,
      setExternalFrame() {},
      reset() {},
    },
    initialOutputDriver: 'auto',
  });
  bus.audioCtx = ctx;
  bus.lipSyncInit = { activeEngine: 'fft', wlipsyncReady: false, error: null };
  bus._initPromise = Promise.resolve(bus.lipSyncInit);
  bus._needsClockCheck = true;
  bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });

  const chunk1 = makeConstChunk(7680, 10000); // 0.32s @ 24kHz
  const chunk2 = makeConstChunk(7680, 15000); // 0.32s @ 24kHz
  let audioStartCalls = 0;
  const audioStartEvents = [];

  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    {
      delayMs: 5,
      msg: { type: 'chunk', index: 1, sr: 24000, samples: chunk1.length, elapsed_s: 0.01, pcm16_b64: int16ToBase64(chunk1) },
    },
    {
      delayMs: 260, // >= 220ms strict zero-advance so watchdog triggers BEFORE chunk 2 arrives!
      msg: { type: 'chunk', index: 2, sr: 24000, samples: chunk2.length, elapsed_s: 0.27, pcm16_b64: int16ToBase64(chunk2) },
    },
    {
      delayMs: 10,
      msg: { type: 'done', sr: 24000, chunks: 2, ttfa_s: 0.01, gen_time_s: 0.28, duration_s: 0.64 },
    },
  ], { signal: opts.signal });

  const res = await bus.speakStream(
    { text: '爆裂！', lang: 'zh', streaming_interval: 0.32 },
    {
      isDialogue: true,
      onAudioStart(info) {
        audioStartCalls += 1;
        audioStartEvents.push(info);
      },
    },
  );

  // Wait past any delayed WebAudio audioStart timer (e.g. 280ms Bluetooth latency) to prove it was cancelled!
  if (outputLatencySec > 0.22) {
    await delayMs(Math.round(outputLatencySec * 1000) + 40);
  }

  if (res.aborted || res.driver !== 'html5') {
    throw new Error(`[${label}] Expected failover driver='html5', got ` + JSON.stringify(res));
  }
  if (!bus._needsClockCheck) {
    throw new Error(`[${label}] Expected _needsClockCheck === true after frozen-clock failover`);
  }
  if (bus._activeSources.size !== 0) {
    throw new Error(`[${label}] Expected _activeSources cleared, size=` + bus._activeSources.size);
  }
  if (ctx.startedSources.length !== 1 || !ctx.startedSources[0].stopped) {
    throw new Error(`[${label}] Dead WebAudio chunk 1 source was not stopped (count=${ctx.startedSources.length})`);
  }
  if (audioStartCalls !== 1) {
    throw new Error(`[${label}] CRITICAL: onAudioStart fired ${audioStartCalls} times: ` + JSON.stringify(audioStartEvents));
  }
  if (!bus.isSpeaking()) {
    throw new Error(`[${label}] Expected isSpeaking() === true while failover HTML5 relay is playing`);
  }

  // Verify chunk 1 was hot-failovered onto elA and chunk 2 preloaded onto elB!
  const [elA, elB] = bus._speechAudioPool;
  if (elA.playCalls.length !== 1) {
    throw new Error(`[${label}] Expected elA played chunk 1 once, playCalls=${elA.playCalls.length}`);
  }
  const hop0Blob = createdBlobUrls.get(elA.src);
  const hop0Wav = readWavHeaderAndSamples(hop0Blob);
  if (hop0Wav.samples.length !== chunk1.length || hop0Wav.samples[100] !== 10000) {
    throw new Error(`[${label}] Hop 0 on elA does not contain chunk 1 PCM!`);
  }
  if (!elB.src) {
    throw new Error(`[${label}] Expected chunk 2 preloaded onto elB on done`);
  }
  const hop1Blob = createdBlobUrls.get(elB.src);
  const hop1Wav = readWavHeaderAndSamples(hop1Blob);
  if (hop1Wav.samples.length !== chunk2.length || hop1Wav.samples[100] !== 15000) {
    throw new Error(`[${label}] Hop 1 on elB does not contain chunk 2 PCM!`);
  }

  // Verify handoff on elA ended -> elB plays -> elB ended wakes waitForPlaybackEnd
  let waitResolved = false;
  const waitP = bus.waitForPlaybackEnd().then(() => { waitResolved = true; });
  await delayMs(15);
  if (waitResolved) throw new Error(`[${label}] waitForPlaybackEnd resolved prematurely during elA`);

  elA.dispatch('ended');
  await delayMs(15);
  if (elB.playCalls.length !== 1) throw new Error(`[${label}] elB did not start playing on elA ended`);
  if (!bus.isSpeaking() || waitResolved) {
    throw new Error(`[${label}] waitForPlaybackEnd resolved prematurely during elB`);
  }

  elB.dispatch('ended');
  await waitP;
  if (bus.isSpeaking()) throw new Error(`[${label}] isSpeaking() still true after final elB ended`);
  if (audioStartCalls !== 1) {
    throw new Error(`[${label}] onAudioStart fired again during relay handoff: ${audioStartCalls}`);
  }
}

// Scenario A: WebAudio onAudioStart fires at ~32ms (< 220ms), then 220ms watchdog failovers -> still strictly 1 call!
await runFailoverScenario({ outputLatencySec: 0.0, label: 'low-latency-before-220ms' });

// Scenario B: Bluetooth 280ms latency (> 220ms), watchdog cancels WebAudio timer & HTML5 fires -> still strictly 1 call!
await runFailoverScenario({ outputLatencySec: 0.28, label: 'bluetooth-latency-after-220ms' });

// Scenario C: stop() before 220ms cancels watchdog cleanly
{
  const ctx = new MockAudioContext({ sampleRate: 48000 });
  ctx.currentTime = 2.0; // frozen
  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: { getInputNode: () => ({ kind: 'bus' }), getAnalysisDelaySec: () => 0, reset() {} },
    initialOutputDriver: 'auto',
  });
  bus.audioCtx = ctx;
  bus.lipSyncInit = { activeEngine: 'fft' };
  bus._initPromise = Promise.resolve(bus.lipSyncInit);
  bus._needsClockCheck = true;
  bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });

  const c1 = makeConstChunk(7680, 8000);
  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    { delayMs: 5, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) } },
    { delayMs: 350, msg: { type: 'done', sr: 24000, chunks: 1 } },
  ], { signal: opts.signal });

  const p = bus.speakStream({ text: 'abort' });
  await delayMs(25);
  bus.stop();
  const r = await p;
  await delayMs(260); // Past 220ms
  if (!r.aborted) throw new Error('[stop-before-220ms] Expected aborted: true');
  if (bus._speechAudioPlaying) throw new Error('[stop-before-220ms] Watchdog failovered to HTML5 after stop()!');
  if (bus._watchdogTimers.size !== 0) throw new Error('[stop-before-220ms] Watchdog timer leaked!');
}

print('TEST_03_OK');
"""
        )
        res = _run_jsc_module(mjs, {"__BUS_PATH__": json.dumps(str(BUS_JS_PATH))})
        self.assertIn("TEST_03_OK", res.stdout)

    def test_04_html5_dual_audio_ping_pong_relay_ramps_lossless_and_cleanup(self):
        """(d) Pure 'html5' dual <audio> pool unlock, >=0.24s chunk 1 instant start, elB handoff, <=48-sample splice ramp, lossless fullWavBlob, 3-hop ping-pong, short/empty/stop/autoplay edge cases."""
        mjs = (
            JSC_HARNESS_PREAMBLE
            + r"""
import { MeguminTTSAudioBus } from __BUS_PATH__;

// === Sub-case 1: Unlock dual pool + 3-chunk pure 'html5' instant start + elB handoff + splice ramps + lossless fullWavBlob ===
{
  mockAudioInstances.length = 0;
  createdBlobUrls.clear();
  revokedBlobUrls.length = 0;

  const externalFrames = [];
  const replayEl = new MockAudio();
  const bus = new MeguminTTSAudioBus({
    replayAudioEl: replayEl,
    lipSyncEngine: {
      setExternalFrame(frame) { externalFrames.push(frame); },
      reset() {},
    },
    initialOutputDriver: 'html5',
  });

  // Unlock in user gesture must prime BOTH elA and elB!
  bus.unlockAudio({ allowCreate: true });
  await delayMs(10);
  if (!bus._speechAudioPool || bus._speechAudioPool.length !== 2) {
    throw new Error('Expected dual _speechAudioPool [elA, elB]');
  }
  const [elA, elB] = bus._speechAudioPool;
  if (elA.playCalls.length < 1 || elB.playCalls.length < 1) {
    throw new Error(`Expected BOTH elA and elB unlocked in _unlockHtml5MediaSession (elA=${elA.playCalls.length}, elB=${elB.playCalls.length})`);
  }
  elA.playCalls.length = 0;
  elB.playCalls.length = 0;

  const c1 = makeConstChunk(7680, 12000); // 0.32s >= 0.24s
  const c2 = makeConstChunk(7680, 12000); // 0.32s
  const c3 = makeConstChunk(4800, 12000); // 0.20s
  const events = [];
  let audioStartCalls = 0;

  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    {
      delayMs: 5,
      onBeforeEmit: () => events.push('chunk1'),
      msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) },
    },
    {
      delayMs: 35,
      onBeforeEmit: () => events.push('chunk2'),
      msg: { type: 'chunk', index: 2, sr: 24000, samples: c2.length, pcm16_b64: int16ToBase64(c2) },
    },
    {
      delayMs: 35,
      onBeforeEmit: () => events.push('chunk3'),
      msg: { type: 'chunk', index: 3, sr: 24000, samples: c3.length, pcm16_b64: int16ToBase64(c3) },
    },
    {
      delayMs: 10,
      onBeforeEmit: () => events.push('done'),
      msg: { type: 'done', sr: 24000, chunks: 3, ttfa_s: 0.01, gen_time_s: 0.08, duration_s: 0.84 },
    },
  ], { signal: opts.signal });

  const res = await bus.speakStream(
    { text: '爆裂魔法测试', lang: 'zh', streaming_interval: 0.32 },
    {
      isDialogue: true,
      onAudioStart(info) {
        audioStartCalls += 1;
        events.push('onAudioStart:' + info.driver);
      },
    },
  );

  // Chunk 1 must have triggered onAudioStart & elA.play() BEFORE done!
  const idxStart = events.indexOf('onAudioStart:html5');
  const idxDone = events.indexOf('done');
  if (!(idxStart >= 0 && idxStart < idxDone)) {
    throw new Error('HTML5 mode did NOT start on chunk 1 before done: ' + JSON.stringify(events));
  }
  if (audioStartCalls !== 1) throw new Error('Expected strictly 1 onAudioStart, got ' + audioStartCalls);
  if (res.driver !== 'html5' || res.aborted || res.chunks !== 3) {
    throw new Error('Unexpected html5 speakStream result: ' + JSON.stringify(res));
  }
  if (elA.playCalls.length !== 1) throw new Error('elA should have played hop 0 once');

  // Inspect hop 0 micro-WAV: fadeIn=0 (sample 0 === 12000), fadeOut<=48 (last sample === 0, sample len-49 === 12000)
  const hop0Url = elA.src;
  const hop0Wav = readWavHeaderAndSamples(createdBlobUrls.get(hop0Url));
  if (hop0Wav.samples.length !== c1.length) throw new Error('Hop 0 sample length mismatch');
  if (hop0Wav.samples[0] !== 12000) throw new Error('Hop 0 should have 0 fade-in, sample[0]=' + hop0Wav.samples[0]);
  if (hop0Wav.samples[hop0Wav.samples.length - 1] !== 0) {
    throw new Error('Hop 0 tail splice ramp missing, last=' + hop0Wav.samples[hop0Wav.samples.length - 1]);
  }
  if (hop0Wav.samples[hop0Wav.samples.length - 49] !== 12000) {
    throw new Error('Hop 0 fade-out exceeded 48 samples! sample[len-49]=' + hop0Wav.samples[hop0Wav.samples.length - 49]);
  }

  // Inspect preloaded hop 1 micro-WAV on elB (merged c2 + c3): fadeIn<=48 (sample 0 === 0, sample 48 === 12000), fadeOut=0 (last === 12000)
  const hop1Url = elB.src;
  const hop1Wav = readWavHeaderAndSamples(createdBlobUrls.get(hop1Url));
  if (hop1Wav.samples.length !== c2.length + c3.length) {
    throw new Error('Hop 1 should merge c2+c3, got ' + hop1Wav.samples.length);
  }
  if (hop1Wav.samples[0] !== 0) throw new Error('Hop 1 head splice ramp missing, sample[0]=' + hop1Wav.samples[0]);
  if (hop1Wav.samples[48] !== 12000) throw new Error('Hop 1 fade-in exceeded 48 samples! sample[48]=' + hop1Wav.samples[48]);
  if (hop1Wav.samples[hop1Wav.samples.length - 1] !== 12000) {
    throw new Error('Final hop 1 should have 0 fade-out, last=' + hop1Wav.samples[hop1Wav.samples.length - 1]);
  }

  // Inspect complete lossless fullWavBlob assigned to replayAudioEl.src (ZERO fade distortion anywhere!)
  const fullUrl = replayEl.src;
  if (!fullUrl || fullUrl === hop0Url || fullUrl === hop1Url) {
    throw new Error('replayAudioEl.src must hold dedicated lossless fullWavBlob URL');
  }
  const fullWav = readWavHeaderAndSamples(createdBlobUrls.get(fullUrl));
  if (fullWav.samples.length !== c1.length + c2.length + c3.length) {
    throw new Error('Lossless fullWav length mismatch');
  }
  for (const probeIdx of [0, c1.length - 1, c1.length, c1.length + 10, fullWav.samples.length - 1]) {
    if (fullWav.samples[probeIdx] !== 12000) {
      throw new Error(`Lossless fullWav mutated at index ${probeIdx}: ${fullWav.samples[probeIdx]}`);
    }
  }

  // Verify isSpeaking() stays true across hop 0 -> hop 1 handoff until FINAL elB ended!
  if (!bus.isSpeaking()) throw new Error('isSpeaking() must stay true after speakStream returns while elA plays');
  let waitDone = false;
  const waitP = bus.waitForPlaybackEnd().then(() => { waitDone = true; });
  await delayMs(20);
  if (waitDone) throw new Error('waitForPlaybackEnd resolved while elA still playing');

  const framesBeforeHandoff = externalFrames.filter(Boolean).length;
  if (framesBeforeHandoff < 1) throw new Error('Lip-sync mirror did not start on elA');

  // Handoff elA -> elB
  elA.dispatch('ended');
  await delayMs(30);
  if (!revokedBlobUrls.includes(hop0Url)) throw new Error('hop0Url was not revoked after elA ended');
  if (elB.playCalls.length !== 1) throw new Error('elB did not start on elA ended');
  if (!bus.isSpeaking() || waitDone) throw new Error('isSpeaking/waitForPlaybackEnd ended prematurely during elB');
  const framesAfterHandoff = externalFrames.filter(Boolean).length;
  if (framesAfterHandoff <= framesBeforeHandoff) throw new Error('Lip-sync mirror did not update for elB');

  // Final hop ends
  elB.dispatch('ended');
  await waitP;
  if (bus.isSpeaking()) throw new Error('isSpeaking() should be false after final hop ended');
  if (!revokedBlobUrls.includes(hop1Url)) throw new Error('hop1Url was not revoked after elB ended');
  if (revokedBlobUrls.includes(fullUrl)) throw new Error('Lossless fullWavUrl was wrongly revoked!');
  if (bus._relayTempUrls.size !== 0) throw new Error('Leaked temp relay URLs: ' + bus._relayTempUrls.size);
  if (elA.listenerCount('ended') !== 0 || elB.listenerCount('ended') !== 0) {
    throw new Error('Leaked ended listeners on speech pool!');
  }
}

// === Sub-case 2: 3-hop ping-pong (elA -> elB -> elA) ===
{
  mockAudioInstances.length = 0;
  createdBlobUrls.clear();
  revokedBlobUrls.length = 0;

  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: { setExternalFrame() {}, reset() {} },
    initialOutputDriver: 'html5',
  });
  const c1 = makeConstChunk(7680, 5000);
  const c2 = makeConstChunk(7680, 6000);
  const c3 = makeConstChunk(7680, 7000);

  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    { delayMs: 5, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) } },
    { delayMs: 30, msg: { type: 'chunk', index: 2, sr: 24000, samples: c2.length, pcm16_b64: int16ToBase64(c2) } },
    // Wait past preload lead time (~180ms for 0.32s hop0) so c2 preloads onto elB BEFORE c3 arrives
    { delayMs: 220, msg: { type: 'chunk', index: 3, sr: 24000, samples: c3.length, pcm16_b64: int16ToBase64(c3) } },
    { delayMs: 10, msg: { type: 'done', sr: 24000, chunks: 3 } },
  ], { signal: opts.signal });

  await bus.speakStream({ text: '三跳测试', lang: 'zh' }, { isDialogue: true });
  const [elA, elB] = bus._speechAudioPool;
  const waitP = bus.waitForPlaybackEnd();
  elA.dispatch('ended'); // elB starts hop 1 (c2), elA preloads hop 2 (c3)
  await delayMs(20);
  if (elB.playCalls.length !== 1) throw new Error('3-hop: elB did not start hop 1');
  elB.dispatch('ended'); // elA starts hop 2 (c3)
  await delayMs(20);
  if (elA.playCalls.length !== 2) throw new Error('3-hop: elA did not swap back for hop 2, playCalls=' + elA.playCalls.length);
  elA.dispatch('ended');
  await waitP;
  if (bus._relayTempUrls.size !== 0) throw new Error('3-hop leaked temp URLs');
}

// === Sub-case 3: Single short chunk (< 0.24s) ending at done ===
{
  mockAudioInstances.length = 0;
  createdBlobUrls.clear();
  revokedBlobUrls.length = 0;
  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: { setExternalFrame() {}, reset() {} },
    initialOutputDriver: 'html5',
  });
  const shortChunk = makeConstChunk(2400, 11000); // 0.10s < 0.24s
  let startedBeforeDone = false;
  let startCount = 0;
  let doneEmitted = false;

  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    { delayMs: 5, msg: { type: 'chunk', index: 1, sr: 24000, samples: shortChunk.length, pcm16_b64: int16ToBase64(shortChunk) } },
    {
      delayMs: 25,
      onBeforeEmit: () => { doneEmitted = true; },
      msg: { type: 'done', sr: 24000, chunks: 1 },
    },
  ], { signal: opts.signal });

  await bus.speakStream({ text: '嗯', lang: 'zh' }, {
    onAudioStart() {
      startCount += 1;
      if (!doneEmitted) startedBeforeDone = true;
    },
  });
  if (startedBeforeDone) throw new Error('Short <0.24s chunk should wait for done or more audio');
  if (startCount !== 1) throw new Error('Short chunk did not fire onAudioStart once: ' + startCount);
  const [elA] = bus._speechAudioPool;
  const wav = readWavHeaderAndSamples(createdBlobUrls.get(elA.src));
  if (wav.samples[0] !== 11000 || wav.samples[wav.samples.length - 1] !== 11000) {
    throw new Error('Single-hop short utterance should have 0 fade-in and 0 fade-out');
  }
  elA.dispatch('ended');
  await bus.waitForPlaybackEnd();
}

// === Sub-case 4: 0-chunk / empty stream ===
{
  mockAudioInstances.length = 0;
  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: { setExternalFrame() {}, reset() {} },
    initialOutputDriver: 'html5',
  });
  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    { delayMs: 5, msg: { type: 'done', sr: 24000, chunks: 0 } },
  ], { signal: opts.signal });
  const r = await bus.speakStream({ text: '' });
  if (r.aborted || r.chunks !== 0 || r.url !== null || bus.isSpeaking()) {
    throw new Error('Empty stream failed cleanly check: ' + JSON.stringify(r));
  }
}

// === Sub-case 5: stop() mid-relay cleans BOTH elA & elB, listeners, timers & temp blob URLs ===
{
  mockAudioInstances.length = 0;
  createdBlobUrls.clear();
  revokedBlobUrls.length = 0;
  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: { setExternalFrame() {}, reset() {} },
    initialOutputDriver: 'html5',
  });
  const c1 = makeConstChunk(7680, 10000);
  const c2 = makeConstChunk(7680, 10000);
  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    { delayMs: 5, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) } },
    { delayMs: 15, msg: { type: 'chunk', index: 2, sr: 24000, samples: c2.length, pcm16_b64: int16ToBase64(c2) } },
    { delayMs: 5, msg: { type: 'done', sr: 24000, chunks: 2 } },
  ], { signal: opts.signal });

  await bus.speakStream({ text: '打断测试', lang: 'zh' }, { isDialogue: true });
  const [elA, elB] = bus._speechAudioPool;
  const hop0Url = elA.src;
  const hop1Url = elB.src;
  const waitP = bus.waitForPlaybackEnd();

  bus.stop();
  await waitP;

  if (!elA.paused || !elB.paused || elA.currentTime !== 0 || elB.currentTime !== 0) {
    throw new Error('stop() did not pause & reset BOTH elA and elB');
  }
  if (elA.listenerCount('ended') !== 0 || elB.listenerCount('ended') !== 0) {
    throw new Error('stop() leaked event listeners on speech pool');
  }
  if (!revokedBlobUrls.includes(hop0Url) || !revokedBlobUrls.includes(hop1Url) || bus._relayTempUrls.size !== 0) {
    throw new Error('stop() leaked temp relay blob URLs');
  }
  if (bus.isSpeaking()) throw new Error('isSpeaking() still true after stop()');
  // Firing stray ended after stop() must NOT start elB!
  const elBPlaysBefore = elB.playCalls.length;
  elA.dispatch('ended');
  if (elB.playCalls.length !== elBPlaysBefore) {
    throw new Error('Stale ended handler fired after stop()!');
  }
}

// === Sub-case 6: .play() rejection with NotAllowedError ===
{
  mockAudioInstances.length = 0;
  createdBlobUrls.clear();
  revokedBlobUrls.length = 0;
  mockAudioPlayPolicy = () => {
    const e = new Error('blocked');
    e.name = 'NotAllowedError';
    return Promise.reject(e);
  };
  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: { setExternalFrame() {}, reset() {} },
    initialOutputDriver: 'html5',
  });
  const c1 = makeConstChunk(7680, 9000);
  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    { delayMs: 5, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) } },
    { delayMs: 15, msg: { type: 'done', sr: 24000, chunks: 1 } },
  ], { signal: opts.signal });

  let caught = null;
  try {
    await bus.speakStream({ text: 'blocked' }, { isDialogue: true });
  } catch (err) {
    caught = err;
  } finally {
    mockAudioPlayPolicy = null;
  }
  if (!caught || caught.name !== 'AutoplayBlockedError') {
    throw new Error('Expected AutoplayBlockedError on NotAllowedError, got: ' + caught);
  }
  if (!bus.hasPendingBlockedAudio() || bus.isSpeaking()) {
    throw new Error('AutoplayBlockedError state mismatch');
  }
}

print('TEST_04_OK');
"""
        )
        res = _run_jsc_module(mjs, {"__BUS_PATH__": json.dumps(str(BUS_JS_PATH))})
        self.assertIn("TEST_04_OK", res.stdout)

    def test_05_synthesize_wav_streaming_assembly_fallback_and_abort(self):
        """(e) synthesizeWav() prefers /api/synth/qwen/stream with >=0.5 interval, assembles valid 44-byte RIFF PCM16 WAV, falls back on 404/405, and aborts cleanly mid-stream."""
        mjs = (
            JSC_HARNESS_PREAMBLE
            + r"""
import { MeguminTTSAudioBus, encodeWavBufferFromInt16 } from __BUS_PATH__;

const ctx = new MockAudioContext({ sampleRate: 48000 });
const bus = new MeguminTTSAudioBus({
  replayAudioEl: new MockAudio(),
  lipSyncEngine: { reset() {} },
  initialOutputDriver: 'auto',
});
bus.audioCtx = ctx;
bus.lipSyncInit = { activeEngine: 'fft' };
bus._initPromise = Promise.resolve(bus.lipSyncInit);
bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });

// === Sub-case 1: Primary /api/synth/qwen/stream assembly + streaming_interval >= 0.5 clamp ===
{
  const c1 = new Int16Array([0, 1000, -1000, 16384, -16384, 32767]);
  const c2 = new Int16Array([-32768, 42, -42, 12345]);
  const calls = [];
  globalThis.fetch = async (url, opts) => {
    calls.push({ url, body: JSON.parse(opts.body) });
    return makeNdjsonResponse([
      { delayMs: 5, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) } },
      { delayMs: 5, msg: { type: 'chunk', index: 2, sr: 24000, samples: c2.length, pcm16_b64: int16ToBase64(c2) } },
      { delayMs: 5, msg: { type: 'done', sr: 24000, chunks: 2, ttfa_s: 0.05, gen_time_s: 0.12, duration_s: 0.42, rtf: 0.28, rss_mb: 2990, backend: 'Apple MLX 8bit' } },
    ], { signal: opts.signal });
  };

  const origPayload = { text: '预合成测试', lang: 'zh', streaming_interval: 0.32 };
  const out = await bus.synthesizeWav(origPayload);
  if (origPayload.streaming_interval !== 0.32) {
    throw new Error('synthesizeWav mutated caller payload!');
  }
  if (calls.length !== 1 || calls[0].url !== '/api/synth/qwen/stream') {
    throw new Error('Expected single call to /api/synth/qwen/stream: ' + JSON.stringify(calls));
  }
  if (calls[0].body.streaming_interval !== 0.5) {
    throw new Error('Expected streaming_interval clamped to 0.5, got ' + calls[0].body.streaming_interval);
  }
  if (!out.audioBuffer || !out.wavBlob || !out.pcmInfo || !out.meta) {
    throw new Error('Missing return fields in synthesizeWav: ' + JSON.stringify(Object.keys(out)));
  }

  const expectedSamples = [...c1, ...c2];
  const wav = readWavHeaderAndSamples(out.wavBlob);
  if (
    wav.riff !== 'RIFF' ||
    wav.wave !== 'WAVE' ||
    wav.fmt !== 'fmt ' ||
    wav.dataId !== 'data' ||
    wav.audioFormat !== 1 ||
    wav.channels !== 1 ||
    wav.sampleRate !== 24000 ||
    wav.bitsPerSample !== 16 ||
    wav.dataBytes !== expectedSamples.length * 2 ||
    wav.byteLength !== 44 + expectedSamples.length * 2 ||
    wav.riffSize !== 36 + expectedSamples.length * 2
  ) {
    throw new Error('Invalid 44-byte RIFF PCM16 WAV header: ' + JSON.stringify(wav));
  }
  for (let i = 0; i < expectedSamples.length; i++) {
    if (wav.samples[i] !== expectedSamples[i]) {
      throw new Error(`PCM mismatch at ${i}: got ${wav.samples[i]}, want ${expectedSamples[i]}`);
    }
  }
  if (out.pcmInfo.samples.length !== expectedSamples.length || out.pcmInfo.sampleRate !== 24000) {
    throw new Error('pcmInfo mismatch');
  }
  if (out.meta.sr !== 24000 || out.meta.gen_time_s !== 0.12 || out.meta.backend !== 'Apple MLX 8bit') {
    throw new Error('meta mismatch: ' + JSON.stringify(out.meta));
  }

  // Verify larger explicit streaming_interval (0.8) is preserved
  calls.length = 0;
  await bus.synthesizeWav({ text: '长块', lang: 'zh', streaming_interval: 0.8 });
  if (calls[0].body.streaming_interval !== 0.8) {
    throw new Error('Expected explicit 0.8 preserved, got ' + calls[0].body.streaming_interval);
  }
}

// === Sub-case 2: Automatic fallback to /api/synth/qwen on HTTP 404 and 405 ===
for (const statusCode of [404, 405]) {
  const fbSamples = new Int16Array([500, -500, 1200, -1200]);
  const fbBuf = encodeWavBufferFromInt16([fbSamples], 24000);
  const visited = [];
  globalThis.fetch = async (url, opts) => {
    visited.push(url);
    if (url === '/api/synth/qwen/stream') {
      return { ok: false, status: statusCode, headers: { get: () => null }, body: { cancel: () => Promise.resolve() } };
    }
    if (url === '/api/synth/qwen') {
      return {
        ok: true,
        status: 200,
        headers: {
          get(k) {
            const map = { 'X-Gen-Time': '0.31', 'X-Audio-Duration': '0.50', 'X-RTF': '0.62', 'X-Sample-Rate': '24000', 'X-Backend': 'stub' };
            return map[k] || null;
          },
        },
        async arrayBuffer() { return fbBuf.slice(0); },
      };
    }
    throw new Error('Unexpected URL ' + url);
  };

  const out = await bus.synthesizeWav({ text: 'fallback' });
  if (visited[0] !== '/api/synth/qwen/stream' || visited[1] !== '/api/synth/qwen') {
    throw new Error(`Status ${statusCode} did not fall back properly: ` + JSON.stringify(visited));
  }
  const wav = readWavHeaderAndSamples(out.wavBlob);
  if (wav.samples.length !== fbSamples.length || wav.samples[2] !== 1200 || out.meta.backend !== 'stub') {
    throw new Error(`Status ${statusCode} fallback payload mismatch`);
  }
}

// === Sub-case 3: Mid-stream AbortSignal cancels reader & aborts fetch cleanly ===
{
  let readerCancelled = false;
  let capturedFetchSignal = null;
  const listeners = [];
  const extSignal = {
    aborted: false,
    addEventListener(type, fn) { if (type === 'abort') listeners.push(fn); },
    removeEventListener(type, fn) {
      const i = listeners.indexOf(fn);
      if (i >= 0) listeners.splice(i, 1);
    },
  };
  const triggerAbort = () => {
    extSignal.aborted = true;
    for (const fn of listeners.slice()) fn();
  };

  const c1 = makeConstChunk(2400, 3000);
  globalThis.fetch = async (url, opts) => {
    capturedFetchSignal = opts.signal;
    return makeNdjsonResponse([
      { delayMs: 5, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) } },
      { delayMs: 3000, msg: { type: 'chunk', index: 2, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) } },
    ], {
      signal: opts.signal,
      onCancel: () => { readerCancelled = true; },
    });
  };

  const t0 = performance.now();
  const synthP = bus.synthesizeWav({ text: 'abort-mid-stream' }, { signal: extSignal });
  await delayMs(25);
  triggerAbort();
  let caught = null;
  try {
    await synthP;
  } catch (err) {
    caught = err;
  }
  const elapsedMs = performance.now() - t0;
  if (!caught || caught.name !== 'AbortError') {
    throw new Error('Expected AbortError on mid-stream abort, got: ' + caught);
  }
  if (!readerCancelled || !capturedFetchSignal?.aborted) {
    throw new Error(`Expected reader cancelled (${readerCancelled}) and fetch signal aborted (${capturedFetchSignal?.aborted})`);
  }
  if (elapsedMs > 400) {
    throw new Error(`Mid-stream abort took too long: ${elapsedMs}ms`);
  }
}

print('TEST_05_OK');
"""
        )
        res = _run_jsc_module(mjs, {"__BUS_PATH__": json.dumps(str(BUS_JS_PATH))})
        self.assertIn("TEST_05_OK", res.stdout)

    def test_06_server_stream_proxy_mid_stream_abort_releases_worker_lock(self):
        """(f) Integration test: aborting client on /api/synth/qwen/stream releases slow worker Lock in < 0.25s."""
        worker_lock = threading.Lock()
        lock_acquired = threading.Event()
        lock_released = threading.Event()
        second_acquired = threading.Event()
        state = {"req_count": 0, "released_ts": 0.0, "broken_pipe": False}

        pcm_b64 = base64.b64encode(struct.pack("<120h", *([1000] * 120))).decode("ascii")

        class _SlowMockWorkerHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                _ = self.rfile.read(length) if length > 0 else b""
                if self.path != "/synth_stream":
                    self.send_response(404)
                    self.end_headers()
                    return

                state["req_count"] += 1
                req_no = state["req_count"]

                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()

                with worker_lock:
                    if req_no == 1:
                        lock_acquired.set()
                        try:
                            for idx in range(1, 100):
                                line = (
                                    json.dumps(
                                        {
                                            "type": "chunk",
                                            "index": idx,
                                            "sr": 24000,
                                            "samples": 120,
                                            "pcm16_b64": pcm_b64,
                                        }
                                    )
                                    + "\n"
                                ).encode("utf-8")
                                self.wfile.write(line)
                                self.wfile.flush()
                                time.sleep(0.03)
                            done_line = (
                                json.dumps({"type": "done", "sr": 24000, "chunks": 99}) + "\n"
                            ).encode("utf-8")
                            self.wfile.write(done_line)
                            self.wfile.flush()
                        except (BrokenPipeError, ConnectionResetError, OSError):
                            state["broken_pipe"] = True
                        finally:
                            state["released_ts"] = time.perf_counter()
                            lock_released.set()
                    else:
                        second_acquired.set()
                        done_line = (
                            json.dumps({"type": "done", "sr": 24000, "chunks": 0}) + "\n"
                        ).encode("utf-8")
                        self.wfile.write(done_line)
                        self.wfile.flush()

        class _QuietStudioHandler(server.StudioHandler):
            def log_message(self, *args):
                pass

        worker_srv = ThreadingHTTPServer(("127.0.0.1", 0), _SlowMockWorkerHandler)
        worker_srv.daemon_threads = True
        worker_port = worker_srv.server_address[1]
        worker_thread = threading.Thread(target=worker_srv.serve_forever, daemon=True)
        worker_thread.start()

        studio_srv = ThreadingHTTPServer(("127.0.0.1", 0), _QuietStudioHandler)
        studio_srv.daemon_threads = True
        studio_port = studio_srv.server_address[1]
        studio_thread = threading.Thread(target=studio_srv.serve_forever, daemon=True)
        studio_thread.start()

        try:
            with mock.patch.dict(server.WORKER_STATE, {"port": worker_port}):
                conn = http.client.HTTPConnection("127.0.0.1", studio_port, timeout=5)
                payload = json.dumps(
                    {"text": "慢速流式测试", "lang": "zh", "streaming_interval": 0.5}
                ).encode("utf-8")
                conn.request(
                    "POST",
                    "/api/synth/qwen/stream",
                    body=payload,
                    headers={"Content-Type": "application/json"},
                )
                resp = conn.getresponse()
                self.assertEqual(resp.status, 200)

                first_line = resp.readline()
                self.assertTrue(first_line, "Expected first NDJSON chunk from stream proxy")
                first_msg = json.loads(first_line.decode("utf-8"))
                self.assertEqual(first_msg["type"], "chunk")
                self.assertTrue(lock_acquired.wait(timeout=1.0))
                self.assertTrue(worker_lock.locked(), "Worker should still hold LOCK mid-stream")

                # Abort client mid-stream! Close BOTH resp (which holds resp.fp) and conn
                # so the client TCP socket actually closes immediately.
                t_abort = time.perf_counter()
                resp.close()
                conn.close()

                released = lock_released.wait(timeout=2.0)
                self.assertTrue(released, "Worker lock was NOT released after client abort")
                release_latency = state["released_ts"] - t_abort
                self.assertLess(
                    release_latency,
                    0.25,
                    f"Worker lock took {release_latency:.3f}s to release (>= 0.25s limit)",
                )

                # Verify a second immediate request acquires the worker lock cleanly
                conn2 = http.client.HTTPConnection("127.0.0.1", studio_port, timeout=5)
                try:
                    conn2.request(
                        "POST",
                        "/api/synth/qwen/stream",
                        body=payload,
                        headers={"Content-Type": "application/json"},
                    )
                    resp2 = conn2.getresponse()
                    self.assertEqual(resp2.status, 200)
                    _ = resp2.read()
                finally:
                    conn2.close()
                self.assertTrue(second_acquired.wait(timeout=1.0))
        finally:
            studio_srv.shutdown()
            studio_srv.server_close()
            worker_srv.shutdown()
            worker_srv.server_close()

    def test_07_audit_regressions_frozen_lipsync_preemption_merge_and_post_return_failover(self):
        """Regression suite for all 4 frontend-auditor findings:
        (1) Frozen-clock failover skips silentTap and uses pure-JS waveform lip-sync follower.
        (2) Preempted turn's async finally does NOT clobber Turn 2's _busy/_streamingActive (and stop() resets _busy).
        (3) Same-batch Chunk 1 + Chunk 2 before elA.play() settles merges Chunks 2+3 into 2 total hops.
        (4) Post-return failover (streamFinished=true before 65ms) emits fadeOutSamples=0 on sole final hop.
        """
        mjs = (
            JSC_HARNESS_PREAMBLE
            + r"""
import { MeguminTTSAudioBus } from __BUS_PATH__;

// === Regression 1: Frozen-clock failover with getSilentAnalysisNode() MUST use pure-JS waveform follower ===
{
  mockAudioInstances.length = 0;
  createdBlobUrls.clear();
  revokedBlobUrls.length = 0;

  const ctx = new MockAudioContext({ sampleRate: 48000 });
  ctx.state = 'running';
  ctx.currentTime = 3.0; // Frozen clock!
  const silentTapNode = { kind: 'silentTap' };
  const externalFrames = [];

  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: {
      getInputNode: () => ({ kind: 'bus' }),
      getSilentAnalysisNode: () => silentTapNode,
      getAnalysisDelaySec: () => 0,
      setExternalFrame(frame) { externalFrames.push(frame); },
      reset() {},
    },
    initialOutputDriver: 'auto',
  });
  bus.audioCtx = ctx;
  bus.lipSyncInit = { activeEngine: 'wlipsync', wlipsyncReady: true, error: null };
  bus._initPromise = Promise.resolve(bus.lipSyncInit);
  bus._needsClockCheck = true;
  bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });

  // Non-silent alternating waveform so RMS > 1e-4
  const c1 = new Int16Array(7680);
  for (let i = 0; i < c1.length; i++) c1[i] = Math.round(Math.sin(i * 0.25) * 14000);

  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    { delayMs: 5, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) } },
    { delayMs: 260, msg: { type: 'done', sr: 24000, chunks: 1 } },
  ], { signal: opts.signal });

  const res = await bus.speakStream({ text: '口型回退测试', lang: 'zh' }, { isDialogue: true });
  await delayMs(40);

  const silentTapConnected = ctx.connectedTargets.filter((t) => t === silentTapNode).length;
  const nonNullFrames = externalFrames.filter((f) => f && f.rms > 0);
  if (res.driver !== 'html5' || !bus._needsClockCheck) {
    throw new Error('[Reg1] Expected frozen-clock failover to html5');
  }
  if (silentTapConnected !== 0) {
    throw new Error('[Reg1] _startHtml5LipSyncMirror fed frozen AudioContext silentTap! count=' + silentTapConnected);
  }
  if (nonNullFrames.length < 1) {
    throw new Error('[Reg1] Pure-JS waveform follower did NOT emit lip-sync frames during frozen-clock failover!');
  }
  bus._speechAudioPool[0].dispatch('ended');
  await bus.waitForPlaybackEnd();
}

// === Regression 2: Preempted Turn 1 async finally MUST NOT clobber Turn 2 _busy / _streamingActive ===
{
  mockAudioInstances.length = 0;
  createdBlobUrls.clear();
  revokedBlobUrls.length = 0;

  const ctx = new MockAudioContext({ sampleRate: 48000 });
  const clockTimer = setInterval(() => { ctx.currentTime += 0.015; }, 10);

  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: {
      getInputNode: () => ({ kind: 'bus' }),
      getAnalysisDelaySec: () => 0,
      reset() {},
    },
    initialOutputDriver: 'auto',
  });
  bus.audioCtx = ctx;
  bus.lipSyncInit = { activeEngine: 'fft' };
  bus._initPromise = Promise.resolve(bus.lipSyncInit);
  bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });

  let fetchCount = 0;
  let releaseTurn2Chunk2 = null;
  const c1 = makeConstChunk(2400, 8000);
  const c2 = makeConstChunk(2400, 9000);

  globalThis.fetch = (url, opts) => {
    const myReq = ++fetchCount;
    if (myReq === 1) {
      // Turn 1 rejects asynchronously 25ms AFTER being aborted by Turn 2
      return new Promise((_, reject) => {
        opts.signal.addEventListener('abort', () => {
          setTimeout(() => {
            const err = new Error('Aborted');
            err.name = 'AbortError';
            reject(err);
          }, 25);
        }, { once: true });
      });
    }
    // Turn 2 streams chunk 1 immediately, then waits until releaseTurn2Chunk2()
    return Promise.resolve({
      ok: true,
      status: 200,
      headers: { get: () => null },
      body: {
        getReader() {
          let step = 0;
          return {
            async read() {
              if (step === 0) {
                step += 1;
                return {
                  value: encodeStrUtf8(JSON.stringify({ type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) }) + '\n'),
                  done: false,
                };
              }
              if (step === 1) {
                step += 1;
                await new Promise((r) => { releaseTurn2Chunk2 = r; });
                return {
                  value: encodeStrUtf8(
                    JSON.stringify({ type: 'chunk', index: 2, sr: 24000, samples: c2.length, pcm16_b64: int16ToBase64(c2) }) + '\n' +
                    JSON.stringify({ type: 'done', sr: 24000, chunks: 2 }) + '\n',
                  ),
                  done: false,
                };
              }
              return { value: undefined, done: true };
            },
            cancel() { return Promise.resolve(); },
          };
        },
      },
    });
  };

  const turn1P = bus.speakStream({ text: 'turn1' });
  await delayMs(5);
  const turn2P = bus.speakStream({ text: 'turn2' });
  const r1 = await turn1P; // Turn 1 rejected & ran its finally ~25ms after Turn 2 started!
  if (!r1.aborted) throw new Error('[Reg2] Turn 1 should return aborted: true');

  // Turn 2 is STILL streaming — Turn 1's finally MUST NOT have clobbered _busy or _streamingActive!
  if (!bus._busy || !bus._streamingActive) {
    clearInterval(clockTimer);
    throw new Error(`[Reg2] Turn 1 finally clobbered Turn 2 state! _busy=${bus._busy}, _streamingActive=${bus._streamingActive}`);
  }

  // Even if Turn 2's chunk 1 WebAudio source ends mid-stream, waitForPlaybackEnd must NOT wake prematurely!
  let wokePrematurely = false;
  const waiter = (reason) => { if (reason === 'idle') wokePrematurely = true; };
  bus._playbackWaiters.add(waiter);
  const turn2Src0 = ctx.startedSources[ctx.startedSources.length - 1];
  turn2Src0.emitEnded();
  await delayMs(20);
  bus._playbackWaiters.delete(waiter);
  if (wokePrematurely) {
    clearInterval(clockTimer);
    throw new Error('[Reg2] Turn 2 src.onended woke playback waiters prematurely mid-stream!');
  }

  releaseTurn2Chunk2();
  const r2 = await turn2P;
  clearInterval(clockTimer);
  if (r2.aborted || r2.chunks !== 2 || bus._busy || bus._streamingActive) {
    throw new Error('[Reg2] Turn 2 completion state invalid: ' + JSON.stringify({ r2, busy: bus._busy, streaming: bus._streamingActive }));
  }

  // Also verify stop() alone clears _busy immediately
  globalThis.fetch = (_u, opts) => new Promise((_, reject) => {
    opts.signal.addEventListener('abort', () => {
      const e = new Error('Aborted');
      e.name = 'AbortError';
      reject(e);
    }, { once: true });
  });
  const pStop = bus.speakStream({ text: 'stop-only' });
  bus.stop();
  await pStop;
  if (bus._busy || bus._streamingActive) {
    throw new Error('[Reg2] stop() left _busy or _streamingActive stuck true');
  }
}

// === Regression 3: Same-read-batch Chunk 1 + Chunk 2 before elA.play() settles merges Chunks 2+3 into 2 hops ===
{
  mockAudioInstances.length = 0;
  createdBlobUrls.clear();
  revokedBlobUrls.length = 0;

  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: { setExternalFrame() {}, reset() {} },
    initialOutputDriver: 'html5',
  });
  const c1 = makeConstChunk(7680, 10000); // 0.32s
  const c2 = makeConstChunk(7680, 11000); // 0.32s
  const c3 = makeConstChunk(4800, 12000); // 0.20s

  // Emit chunk 1 AND chunk 2 together in the VERY SAME reader.read() batch BEFORE elA.play() microtask settles!
  globalThis.fetch = async (url, opts) => ({
    ok: true,
    status: 200,
    headers: { get: () => null },
    body: {
      getReader() {
        let step = 0;
        return {
          async read() {
            if (step === 0) {
              step += 1;
              const batch =
                JSON.stringify({ type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) }) + '\n' +
                JSON.stringify({ type: 'chunk', index: 2, sr: 24000, samples: c2.length, pcm16_b64: int16ToBase64(c2) }) + '\n';
              return { value: encodeStrUtf8(batch), done: false };
            }
            if (step === 1) {
              step += 1;
              await delayMs(20);
              const tail =
                JSON.stringify({ type: 'chunk', index: 3, sr: 24000, samples: c3.length, pcm16_b64: int16ToBase64(c3) }) + '\n' +
                JSON.stringify({ type: 'done', sr: 24000, chunks: 3 }) + '\n';
              return { value: encodeStrUtf8(tail), done: false };
            }
            return { value: undefined, done: true };
          },
          cancel() { return Promise.resolve(); },
        };
      },
    },
  });

  await bus.speakStream({ text: '同批合并测试', lang: 'zh' }, { isDialogue: true });
  const [elA, elB] = bus._speechAudioPool;
  const hop1Wav = readWavHeaderAndSamples(createdBlobUrls.get(elB.src));
  if (hop1Wav.samples.length !== c2.length + c3.length) {
    throw new Error(`[Reg3] Expected Chunks 2+3 merged into single hop on elB (${c2.length + c3.length}), got ${hop1Wav.samples.length}`);
  }
  const waitP = bus.waitForPlaybackEnd();
  elA.dispatch('ended');
  await delayMs(15);
  elB.dispatch('ended');
  await waitP;
  if (elA.playCalls.length !== 1 || elB.playCalls.length !== 1) {
    throw new Error(`[Reg3] Expected 2 total hops (elA=1, elB=1), got elA=${elA.playCalls.length}, elB=${elB.playCalls.length}`);
  }
}

// === Regression 4: Post-return failover (streamFinished=true before 65ms) MUST have 0 trailing fade-out ===
{
  mockAudioInstances.length = 0;
  createdBlobUrls.clear();
  revokedBlobUrls.length = 0;

  const ctx = new MockAudioContext({ sampleRate: 48000 });
  ctx.state = 'running';
  ctx.currentTime = 7.0; // Frozen clock!

  const bus = new MeguminTTSAudioBus({
    replayAudioEl: new MockAudio(),
    lipSyncEngine: {
      getInputNode: () => ({ kind: 'bus' }),
      getAnalysisDelaySec: () => 0,
      setExternalFrame() {},
      reset() {},
    },
    initialOutputDriver: 'auto',
  });
  bus.audioCtx = ctx;
  bus.lipSyncInit = { activeEngine: 'fft' };
  bus._initPromise = Promise.resolve(bus.lipSyncInit);
  bus._needsClockCheck = true;
  bus.ensureAudioReady = async () => ({ audioCtx: ctx, lipSyncInit: bus.lipSyncInit, autoplayBlocked: false });

  // Fast utterance: chunk 1 + done arrive in ~10ms (< 220ms), so streamFinished===true when watchdog fires!
  const c1 = makeConstChunk(7680, 12000);
  globalThis.fetch = async (url, opts) => makeNdjsonResponse([
    { delayMs: 2, msg: { type: 'chunk', index: 1, sr: 24000, samples: c1.length, pcm16_b64: int16ToBase64(c1) } },
    { delayMs: 2, msg: { type: 'done', sr: 24000, chunks: 1 } },
  ], { signal: opts.signal });

  await bus.speakStream({ text: '短句后置回退', lang: 'zh' }, { isDialogue: true });
  const waitP = bus.waitForPlaybackEnd();
  // Wait for 220ms watchdog to fire post-return failover!
  await delayMs(260);

  if (!bus._needsClockCheck || !bus._speechAudioPool) {
    throw new Error('[Reg4] Post-return failover did not trigger');
  }
  const [elA] = bus._speechAudioPool;
  const soleHopWav = readWavHeaderAndSamples(createdBlobUrls.get(elA.src));
  if (soleHopWav.samples[0] !== 12000 || soleHopWav.samples[soleHopWav.samples.length - 1] !== 12000) {
    throw new Error(
      `[Reg4] Sole final post-return failover hop had unwanted fade: first=${soleHopWav.samples[0]}, last=${soleHopWav.samples[soleHopWav.samples.length - 1]}`,
    );
  }
  elA.dispatch('ended');
  await waitP;
}

print('TEST_07_OK');
"""
        )
        res = _run_jsc_module(mjs, {"__BUS_PATH__": json.dumps(str(BUS_JS_PATH))})
        self.assertIn("TEST_07_OK", res.stdout)


if __name__ == "__main__":
    unittest.main()
