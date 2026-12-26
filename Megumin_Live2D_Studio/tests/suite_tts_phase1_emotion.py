"""Pure-stdlib + bare macOS `jsc -m` tests for Phase 1 TTS dialogue emotion upgrades.

Covers:
1. `resolveTtsSeed` & `buildBilingualTtsPayload` dynamic seed randomization vs lock/direct/off.
2. `sanitizeJapaneseTtsText` markdown `~~` stripping and single `~` -> `～` conversion.
3. `resolveInterSegmentPauseMs` all emotion/flavor tiers, contrast bonus, bypass, and `[0, 480]` clamp.
4. `SegmentPlaybackPipeline` / `DialogueController` same-segment seed stability (prefetch/stream/409 retry),
   cross-segment seed diversity, `audioBus` emotion/dynamics forwarding, zero-TTFA seg0 start,
   non-blocking prefetch during pause, instant abortable pause cleanup on `interrupt()`,
   and timerless runtime compatibility (`setTimeout === undefined`).
5. Performance labels, cp932 prosody markers and bilingual dialogue JSON across voice modes.
6. `index.html` `#chkLockTtsSeed` (default unchecked, `localStorage` key, `lockSeed` wiring),
   module syntax, DOM ID closure, 0 dangerous HTML APIs, and exact 48 `window.__MEGUMIN_STUDIO__` keys.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

TESTS_DIR = pathlib.Path(__file__).resolve().parent
STUDIO_DIR = TESTS_DIR.parent
JS_DIR = STUDIO_DIR / "js"
CTRL_PATH = JS_DIR / "dialogue-controller.js"
INDEX_PATH = STUDIO_DIR / "index.html"
PERSONA_PATH = STUDIO_DIR / "prompts" / "persona.txt"
JSC_BIN = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

if str(STUDIO_DIR) not in sys.path:
    sys.path.insert(0, str(STUDIO_DIR))

import llm_client  # noqa: E402


def _run_jsc_module(source: str, replacements: dict[str, str] | None = None, timeout: float = 20.0) -> str:
    code = source
    if replacements:
        for k, v in replacements.items():
            code = code.replace(k, v)
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", encoding="utf-8", delete=False) as tf:
        tf.write(code)
        mjs_path = tf.name
    try:
        proc = subprocess.run(
            [JSC_BIN, "-m", mjs_path],
            text=True,
            capture_output=True,
            timeout=timeout,
            cwd=str(STUDIO_DIR),
        )
    finally:
        try:
            os.unlink(mjs_path)
        except OSError:
            pass
    if proc.returncode != 0:
        raise AssertionError(
            f"jsc -m failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return proc.stdout


@unittest.skipUnless(os.path.isfile(JSC_BIN), f"macOS jsc binary missing at {JSC_BIN}")
class TestPhase1DialogueSeedPauseAndSanitizer(unittest.TestCase):
    def test_01_bare_jsc_module_load_and_exports(self) -> None:
        proc = subprocess.run(
            [JSC_BIN, "-m", str(CTRL_PATH)],
            text=True,
            capture_output=True,
            timeout=20.0,
        )
        self.assertEqual(proc.returncode, 0, f"Bare jsc -m failed:\n{proc.stdout}\n{proc.stderr}")

        out = _run_jsc_module(
            r"""
import {
  resolveTtsSeed,
  resolveInterSegmentPauseMs,
  buildBilingualTtsPayload,
  sanitizeJapaneseTtsText,
  SegmentPlaybackPipeline,
} from __CTRL__;
if (typeof resolveTtsSeed !== 'function') throw new Error('missing resolveTtsSeed');
if (typeof resolveInterSegmentPauseMs !== 'function') throw new Error('missing resolveInterSegmentPauseMs');
if (typeof buildBilingualTtsPayload !== 'function') throw new Error('missing buildBilingualTtsPayload');
if (typeof sanitizeJapaneseTtsText !== 'function') throw new Error('missing sanitizeJapaneseTtsText');
if (typeof SegmentPlaybackPipeline.prototype.waitInterSegmentPause !== 'function') {
  throw new Error('missing SegmentPlaybackPipeline.prototype.waitInterSegmentPause');
}
print('EXPORTS_OK');
""",
            {"__CTRL__": json.dumps(str(CTRL_PATH))},
        )
        self.assertIn("EXPORTS_OK", out)

    def test_02_resolve_tts_seed_and_payload_contract(self) -> None:
        out = _run_jsc_module(
            r"""
import { resolveTtsSeed, buildBilingualTtsPayload } from __CTRL__;

const assertEq = (a, b, msg) => {
  if (a !== b) throw new Error(`${msg}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`);
};

// Absent/null ctx preserves exact finite integer or defaults to 42
assertEq(resolveTtsSeed(), 42, 'default');
assertEq(resolveTtsSeed(42), 42, '42 no ctx');
assertEq(resolveTtsSeed(42, null), 42, '42 null ctx');
assertEq(resolveTtsSeed(0, null), 0, '0 preserved');
assertEq(resolveTtsSeed(-1, null), -1, '-1 preserved');
assertEq(resolveTtsSeed('1337', null), 1337, 'string int preserved');
assertEq(resolveTtsSeed('', null), 42, 'empty -> 42');
assertEq(resolveTtsSeed(null, null), 42, 'null -> 42');
assertEq(resolveTtsSeed('abc', null), 42, 'NaN -> 42');

// Bypass when dynamicAudioEnabled is falsy, mode is direct, or lockSeed is true
assertEq(resolveTtsSeed(77, { dynamicAudioEnabled: false, mode: 'dialogue' }), 77, 'dyn off');
assertEq(resolveTtsSeed(77, { mode: 'dialogue' }), 77, 'dyn omitted');
assertEq(resolveTtsSeed(77, { dynamicAudioEnabled: true, mode: 'direct' }), 77, 'direct mode');
assertEq(resolveTtsSeed(77, { dynamicAudioEnabled: true, mode: ' DIRECT ' }), 77, 'direct trim/case');
assertEq(resolveTtsSeed(77, { dynamicAudioEnabled: true, mode: 'dialogue', lockSeed: true }), 77, 'locked');

// Injectable deterministic rng bounds [1, 2147483646]
assertEq(resolveTtsSeed(42, { dynamicAudioEnabled: true, mode: 'dialogue', rng: () => 0 }), 1, 'rng 0');
assertEq(resolveTtsSeed(42, { dynamicAudioEnabled: true, rng: () => -0.25 }), 1, 'rng negative clamped');
assertEq(resolveTtsSeed(42, { dynamicAudioEnabled: true, rng: () => 0.5 }), 1073741824, 'rng 0.5');
assertEq(resolveTtsSeed(42, { dynamicAudioEnabled: true, rng: () => 1 - Number.EPSILON }), 2147483646, 'rng ~1');
assertEq(resolveTtsSeed(42, { dynamicAudioEnabled: true, rng: () => 1.0 }), 2147483646, 'rng 1 clamped');
assertEq(resolveTtsSeed(42, { dynamicAudioEnabled: true, rng: () => 5.0 }), 2147483646, 'rng >1 clamped');

// Real Math.random diversity & range
const seen = new Set();
for (let i = 0; i < 24; i += 1) {
  const s = resolveTtsSeed(42, { dynamicAudioEnabled: true, mode: 'dialogue' });
  if (!Number.isInteger(s) || s < 1 || s > 2147483646) {
    throw new Error('Seed out of range: ' + s);
  }
  seen.add(s);
}
if (seen.size < 20) throw new Error('Insufficient seed diversity: ' + seen.size);

// buildBilingualTtsPayload integration
const base = { precision: '8bit', streaming_interval: 0.32, temperature: 0.70, top_p: 0.85, seed: 42 };
const p2 = buildBilingualTtsPayload(base, { text: 'テスト', lang: 'ja' });
assertEq(p2.seed, 42, '2-arg legacy keeps seed 42');
const p2c = buildBilingualTtsPayload({ ...base, seed: 99 }, { text: '测试', lang: 'zh' });
assertEq(p2c.seed, 99, '2-arg legacy keeps custom seed');

const pOff = buildBilingualTtsPayload(base, { text: 'テスト', lang: 'ja' }, { dynamicAudioEnabled: false, mode: 'dialogue' });
assertEq(pOff.seed, 42, 'payload dyn off');

const pDir = buildBilingualTtsPayload(base, { text: 'テスト', lang: 'ja' }, { dynamicAudioEnabled: true, mode: 'direct' });
assertEq(pDir.seed, 42, 'payload direct');

const pLockCtx = buildBilingualTtsPayload(base, { text: 'テスト', lang: 'ja' }, { dynamicAudioEnabled: true, mode: 'dialogue', lockSeed: true });
assertEq(pLockCtx.seed, 42, 'payload lockSeed ctx');

const pLockBase = buildBilingualTtsPayload({ ...base, lockSeed: true }, { text: 'テスト', lang: 'ja' }, { dynamicAudioEnabled: true, mode: 'dialogue' });
assertEq(pLockBase.seed, 42, 'payload lockSeed base');
if ('lockSeed' in pLockBase || 'rng' in pLockBase) {
  throw new Error('lockSeed/rng leaked onto wire payload: ' + JSON.stringify(pLockBase));
}

const pRand = buildBilingualTtsPayload(
  { ...base, temperature: 0.99 },
  { text: 'エクスプロージョン！', lang: 'ja' },
  { emotion: 'excited', intensity: 'high', flavor: 'chant', dynamicAudioEnabled: true, mode: 'dialogue', rng: () => 0.25 },
);
assertEq(pRand.seed, Math.floor(0.25 * 2147483646) + 1, 'payload randomized deterministic seed');
assertEq(pRand.temperature, 0.72, 'temperature cap 0.72 preserved');
if ('lockSeed' in pRand || 'rng' in pRand) {
  throw new Error('lockSeed/rng leaked onto randomized wire payload');
}
print('SEED_CONTRACT_OK');
""",
            {"__CTRL__": json.dumps(str(CTRL_PATH))},
        )
        self.assertIn("SEED_CONTRACT_OK", out)

    def test_03_sanitize_japanese_tilde_handling(self) -> None:
        out = _run_jsc_module(
            r"""
import { sanitizeJapaneseTtsText, buildBilingualTtsPayload } from __CTRL__;

const assertEq = (a, b, msg) => {
  if (a !== b) throw new Error(`${msg}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`);
};

assertEq(sanitizeJapaneseTtsText('いいですね~'), 'いいですね～', 'single ASCII tilde -> fullwidth');
assertEq(sanitizeJapaneseTtsText('そうですね～'), 'そうですね～', 'fullwidth tilde preserved');
assertEq(sanitizeJapaneseTtsText('~~削除~~ テスト'), '削除 テスト', 'markdown ~~ stripped');
assertEq(sanitizeJapaneseTtsText('~~打消し~~ と ね~'), '打消し と ね～', 'mixed ~~ and single ~');
assertEq(sanitizeJapaneseTtsText('~'), 'そのファイルです。', 'lone tilde fallback');
assertEq(sanitizeJapaneseTtsText('~~~'), 'そのファイルです。', 'triple tilde fallback');
assertEq(sanitizeJapaneseTtsText('~/Documents/notes.txt を見て'), 'そのファイル を見て', 'home path still sanitized');

const pJa = buildBilingualTtsPayload({}, { text: 'すごいですね~', lang: 'ja' });
assertEq(pJa.text, 'すごいですね～', 'payload ja tilde normalized');
print('TILDE_OK');
""",
            {"__CTRL__": json.dumps(str(CTRL_PATH))},
        )
        self.assertIn("TILDE_OK", out)

    def test_04_resolve_inter_segment_pause_ms(self) -> None:
        out = _run_jsc_module(
            r"""
import { resolveInterSegmentPauseMs } from __CTRL__;

const assertEq = (a, b, msg) => {
  if (a !== b) throw new Error(`${msg}: expected ${b}, got ${a}`);
};

const on = { dynamicAudioEnabled: true, mode: 'dialogue' };
const neutral = { emotion: 'neutral', intensity: 'mid', flavor: 'default' };
const happy = { emotion: 'happy', intensity: 'mid', flavor: 'default' };
const proud = { emotion: 'proud', intensity: 'mid', flavor: 'smug' };
const excitedHigh = { emotion: 'excited', intensity: 'high', flavor: 'default' };
const excitedMid = { emotion: 'excited', intensity: 'mid', flavor: 'default' };
const chantHigh = { emotion: 'excited', intensity: 'high', flavor: 'chant' };
const chantMid = { emotion: 'excited', intensity: 'mid', flavor: 'chant' };
const surprisedHigh = { emotion: 'surprised', intensity: 'high', flavor: 'default' };
const angryMid = { emotion: 'angry', intensity: 'mid', flavor: 'default' };
const fierceHigh = { emotion: 'angry', intensity: 'high', flavor: 'fierce' };
const sad = { emotion: 'sad', intensity: 'mid', flavor: 'default' };
const shy = { emotion: 'shy', intensity: 'mid', flavor: 'default' };
const gentle = { emotion: 'happy', intensity: 'low', flavor: 'gentle' };
const exhausted = { emotion: 'sad', intensity: 'low', flavor: 'exhausted' };
const exhaustedShy = { emotion: 'shy', intensity: 'low', flavor: 'exhausted' };

// Bypasses
assertEq(resolveInterSegmentPauseMs(null, neutral, on), 0, 'null prev');
assertEq(resolveInterSegmentPauseMs(neutral, null, on), 0, 'null next');
assertEq(resolveInterSegmentPauseMs(neutral, neutral), 0, 'missing opts');
assertEq(resolveInterSegmentPauseMs(neutral, neutral, null), 0, 'null opts');
assertEq(resolveInterSegmentPauseMs(neutral, neutral, { dynamicAudioEnabled: false, mode: 'dialogue' }), 0, 'dyn off');
assertEq(resolveInterSegmentPauseMs(chantHigh, exhausted, { dynamicAudioEnabled: true, mode: 'direct' }), 0, 'direct mode');

// Default mode (omitted) behaves as dialogue
assertEq(resolveInterSegmentPauseMs(neutral, neutral, { dynamicAudioEnabled: true }), 130, 'default mode dialogue');

// Same-tier base pauses
assertEq(resolveInterSegmentPauseMs(excitedHigh, excitedHigh, on), 0, 'excited high');
assertEq(resolveInterSegmentPauseMs(chantHigh, surprisedHigh, on), 0, 'chant/surprised high');
assertEq(resolveInterSegmentPauseMs(excitedMid, chantMid, on), 40, 'excited/chant mid');
assertEq(resolveInterSegmentPauseMs(angryMid, fierceHigh, on), 40, 'angry/fierce');
assertEq(resolveInterSegmentPauseMs(neutral, happy, on), 130, 'neutral/happy');
assertEq(resolveInterSegmentPauseMs(happy, proud, on), 130, 'happy/proud');
assertEq(resolveInterSegmentPauseMs(sad, shy, on), 240, 'sad/shy');
assertEq(resolveInterSegmentPauseMs(gentle, sad, on), 240, 'gentle overrides happy');
assertEq(resolveInterSegmentPauseMs(exhausted, exhaustedShy, on), 320, 'exhausted');

// Contrast bonus (+120ms, symmetric between high and low arousal)
assertEq(resolveInterSegmentPauseMs(chantHigh, exhausted, on), 440, 'chant -> exhausted');
assertEq(resolveInterSegmentPauseMs(exhausted, chantHigh, on), 440, 'exhausted -> chant');
assertEq(resolveInterSegmentPauseMs(exhausted, gentle, on), 320, 'exhausted -> gentle (low->low, no contrast)');
assertEq(resolveInterSegmentPauseMs(angryMid, sad, on), 360, 'angry -> sad');
assertEq(resolveInterSegmentPauseMs(sad, angryMid, on), 360, 'sad -> angry');
assertEq(resolveInterSegmentPauseMs(gentle, excitedHigh, on), 360, 'gentle -> excitedHigh');
assertEq(resolveInterSegmentPauseMs(neutral, exhausted, on), 320, 'neutral -> exhausted (mid->low)');
assertEq(resolveInterSegmentPauseMs(neutral, chantHigh, on), 130, 'neutral -> chantHigh (mid->high)');

// Clamp invariant across full Cartesian grid
const emotions = ['neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited'];
const intensities = ['low', 'mid', 'high'];
const flavors = ['default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle', 'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant', 'exhausted'];
for (const e1 of emotions) {
  for (const i1 of intensities) {
    for (const f1 of flavors) {
      const p1 = { emotion: e1, intensity: i1, flavor: f1 };
      for (const e2 of emotions) {
        const ms = resolveInterSegmentPauseMs(p1, { emotion: e2, intensity: 'low', flavor: 'exhausted' }, on);
        if (!Number.isInteger(ms) || ms < 0 || ms > 480) {
          throw new Error(`Pause out of [0,480]: ${ms}`);
        }
      }
    }
  }
}
print('PAUSE_MS_OK');
""",
            {"__CTRL__": json.dumps(str(CTRL_PATH))},
        )
        self.assertIn("PAUSE_MS_OK", out)

    def test_05_pipeline_seed_stability_audio_opts_pause_and_abort(self) -> None:
        out = _run_jsc_module(
            r"""
import { DialogueController, SegmentPlaybackPipeline } from __CTRL__;

const assertTrue = (cond, msg) => {
  if (!cond) throw new Error(msg);
};
const assertEq = (a, b, msg) => {
  if (a !== b) throw new Error(`${msg}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`);
};

// Controllable deterministic fake timer + virtual clock (no wall-clock flakiness)
const origSetTimeout = globalThis.setTimeout;
const origClearTimeout = globalThis.clearTimeout;
const origDateNow = Date.now;

let nowMs = 1000;
let nextId = 1;
const timers = new Map(); // id -> { fireAt, fn, delay }
const scheduledDelays = [];
const clearedIds = [];

Date.now = () => nowMs;
globalThis.setTimeout = (fn, ms = 0) => {
  const delay = Math.max(0, Number(ms) || 0);
  const id = nextId++;
  timers.set(id, { fireAt: nowMs + delay, fn, delay });
  scheduledDelays.push(delay);
  return id;
};
globalThis.clearTimeout = (id) => {
  if (timers.delete(id)) clearedIds.push(id);
};

async function flushMicrotasks(n = 12) {
  for (let i = 0; i < n; i += 1) await Promise.resolve();
}
async function advanceBy(ms) {
  const target = nowMs + ms;
  while (true) {
    await flushMicrotasks();
    let soonest = null;
    for (const [id, t] of timers.entries()) {
      if (t.fireAt <= target && (!soonest || t.fireAt < soonest.fireAt)) {
        soonest = { id, ...t };
      }
    }
    if (!soonest) break;
    timers.delete(soonest.id);
    nowMs = soonest.fireAt;
    soonest.fn();
  }
  nowMs = target;
  await flushMicrotasks();
}

const fakeDirector = {
  planTurn: (segs) => segs.map((s) => ({
    emotion: s.emotion || 'neutral',
    intensity: s.intensity || 'mid',
    flavor: s.flavor || 'default',
    motion: '00_Wait_01',
    expression: null,
    exprWeight: 0,
    eyeGlow: false,
    eyeGlowWeight: 0,
    bodyHeld: false,
  })),
  planSegment: (s) => ({
    emotion: s.emotion || 'neutral',
    intensity: s.intensity || 'mid',
    flavor: s.flavor || 'default',
    motion: '00_Wait_01',
    expression: null,
    exprWeight: 0,
    eyeGlow: false,
    eyeGlowWeight: 0,
    bodyHeld: false,
  }),
  resetTurnState: () => {},
  getState: () => ({}),
};

const fakeStage = {
  applyDirectorPlan: async () => {},
  preloadDirectorPlan: async () => {},
  setAnticipationActive: () => {},
  setEmotion: () => {},
};

try {
  // (A) 3-segment turn: chant -> exhausted -> gentle
  // Verify: seg0 starts with 0 timer, prefetches start before pause ends,
  // elapsed prefetch time is subtracted, seeds are unique across segs,
  // audioBus receives emotion/intensity/flavor/dynamicAudioEnabled/mode.
  const timeline = [];
  const streamCalls = [];
  const synthCalls = [];
  const rngSeq = [0.1, 0.2, 0.3, 0.4, 0.5];
  let rngIdx = 0;
  let lockSeedFlag = false;
  let dynFlag = true;
  let checkSeg0ZeroDelay = true;
  let resolveSeg1Prefetch = null;

  const segs3 = [
    { ja: 'エクスプロージョン！', zh: '爆裂！', emotion: 'excited', intensity: 'high', flavor: 'chant', lang: 'ja' },
    { ja: 'はぁ……もう動けません……', zh: '哈……动不了了……', emotion: 'sad', intensity: 'low', flavor: 'exhausted', lang: 'ja' },
    { ja: 'ゆっくり休みましょうね。', zh: '慢慢休息吧。', emotion: 'happy', intensity: 'low', flavor: 'gentle', lang: 'ja' },
  ];

  const ctrl = new DialogueController({
    stage: fakeStage,
    director: fakeDirector,
    subtitleFadeDelayMs: 0,
    ttsErrorHoldMs: 0,
    getTtsOptions: () => ({
      temperature: 0.70,
      top_p: 0.85,
      seed: 42,
      lockSeed: lockSeedFlag,
      dynamicAudioEnabled: dynFlag,
      rng: () => rngSeq[rngIdx++ % rngSeq.length],
    }),
    audioBus: {
      supportsAudioStartSync: true,
      ensureAudioReady: async () => true,
      stop: () => {},
      waitForPlaybackEnd: async () => { timeline.push(`end@${nowMs}`); return true; },
      speakStream: async (payload, opts) => {
        timeline.push(`speak:${payload.text}@${nowMs}`);
        streamCalls.push({ payload, opts });
        if (checkSeg0ZeroDelay && scheduledDelays.length !== 0 && payload.text === segs3[0].ja) {
          throw new Error('seg0 was delayed by a timer before speakStream');
        }
        if (opts.onAudioStart) opts.onAudioStart({ driver: 'webaudio' });
        return { aborted: false, chunks: 1 };
      },
      synthesizeWav: async (payload, opts) => {
        timeline.push(`synth:${payload.text}@${nowMs}`);
        synthCalls.push({ payload, opts });
        if (payload.text === segs3[1].ja && !resolveSeg1Prefetch) {
          await new Promise((r) => { resolveSeg1Prefetch = r; });
          timeline.push(`synthDone:${payload.text}@${nowMs}`);
        }
        return { audioBuffer: { duration: 0.2 }, wavBlob: {} };
      },
      playDecodedBuffer: async (_buf, opts) => {
        timeline.push(`playDec@${nowMs}`);
        if (opts.onAudioStart) opts.onAudioStart({ driver: 'webaudio' });
        return { aborted: false };
      },
    },
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      json: async () => ({ ok: true, fallback: false, segments: segs3, turn_count: 1 }),
    }),
  });

  const turnP = ctrl.sendMessage('爆裂');
  await flushMicrotasks();

  // At t=1000: seg0 streamed & finished, seg1 prefetch started concurrently,
  // 440ms pause timer (chant->exhausted) is running, seg1 NOT yet played.
  assertEq(streamCalls.length, 1, 'seg0 streamed');
  assertEq(synthCalls.length, 1, 'seg1 prefetch started immediately');
  assertTrue(timers.size === 1, `expected 1 pause timer (440ms), got ${timers.size}`);
  assertEq([...timers.values()][0].delay, 440, 'chant->exhausted pause 440ms');
  assertTrue(!timeline.some((x) => x.startsWith('playDec@')), 'seg1 must not play before 440ms pause');

  // Advance 150ms -> resolve seg1 prefetch while pause is still active.
  // seg2 prefetch MUST arm immediately at t=1150, while seg1 still waits until t=1440!
  await advanceBy(150);
  resolveSeg1Prefetch();
  await flushMicrotasks();
  assertEq(synthCalls.length, 2, 'seg2 prefetch armed before seg1 pause finished');
  assertTrue(!timeline.some((x) => x.startsWith('playDec@')), 'seg1 still waiting at t=1150');

  // Advance remaining 290ms -> seg1 plays at t=1440, then 320ms pause (exhausted->gentle) scheduled!
  await advanceBy(290);
  assertTrue(timeline.includes('playDec@1440'), 'seg1 started at exact t=1440: ' + JSON.stringify(timeline));
  assertTrue(timers.size === 1 && [...timers.values()][0].delay === 320, 'exhausted->gentle pause 320ms');

  // Advance 320ms -> seg2 plays at t=1760 and turn completes.
  await advanceBy(320);
  const res = await turnP;
  assertTrue(res.ok === true, 'turn completed ok');
  assertTrue(timeline.includes('playDec@1760'), 'seg2 started at exact t=1760: ' + JSON.stringify(timeline));

  // Verify 3 distinct randomized seeds
  const seeds = [streamCalls[0].payload.seed, synthCalls[0].payload.seed, synthCalls[1].payload.seed];
  assertEq(new Set(seeds).size, 3, '3 segments have distinct seeds: ' + JSON.stringify(seeds));

  // Verify emotion/intensity/flavor/dynamicAudioEnabled/mode forwarded on both speakStream and synthesizeWav
  for (const [label, opts, exp] of [
    ['stream0', streamCalls[0].opts, { emotion: 'excited', intensity: 'high', flavor: 'chant' }],
    ['synth1', synthCalls[0].opts, { emotion: 'sad', intensity: 'low', flavor: 'exhausted' }],
    ['synth2', synthCalls[1].opts, { emotion: 'happy', intensity: 'low', flavor: 'gentle' }],
  ]) {
    assertEq(opts.emotion, exp.emotion, `${label}.emotion`);
    assertEq(opts.intensity, exp.intensity, `${label}.intensity`);
    assertEq(opts.flavor, exp.flavor, `${label}.flavor`);
    assertEq(opts.dynamicAudioEnabled, true, `${label}.dynamicAudioEnabled`);
    assertEq(opts.mode, 'dialogue', `${label}.mode`);
    assertEq(opts.audioDynamics.emotion, exp.emotion, `${label}.ad.emotion`);
    assertEq(opts.audioDynamics.dynamicAudioEnabled, true, `${label}.ad.dyn`);
    assertEq(opts.audioDynamics.mode, 'dialogue', `${label}.ad.mode`);
  }

  // (B) Interrupt during inter-segment pause clears timer immediately and skips seg1
  checkSeg0ZeroDelay = false;
  timeline.length = 0;
  timers.clear();
  scheduledDelays.length = 0;
  clearedIds.length = 0;
  resolveSeg1Prefetch = () => {}; // non-blocking
  const turnInt = ctrl.sendMessage('打断');
  await flushMicrotasks();
  assertEq(timers.size, 1, 'pause timer active before interrupt');
  ctrl.interrupt();
  await flushMicrotasks();
  const resInt = await turnInt;
  assertEq(resInt.aborted, true, 'interrupted during pause returns aborted');
  assertEq(timers.size, 0, 'pause timer cleaned up with zero leaks');
  assertTrue(clearedIds.length >= 1, 'clearTimeout invoked on pause timer');
  assertTrue(!timeline.some((x) => x.startsWith('playDec@')), 'seg1 skipped after pause interrupt');

  // (C) Same-segment seed consistency across prefetch + stream fallback AND 409 lease retry
  rngIdx = 0;
  const pipe = new SegmentPlaybackPipeline(ctrl, {
    turnId: 99,
    signal: null,
    isStale: () => false,
    canSpeak: () => true,
  });
  const seg0 = segs3[0];
  const sp0 = { text: seg0.ja, lang: 'ja' };
  const rPref = pipe._buildSegmentTtsRequest(`i:0|ja|${seg0.ja}`, sp0, seg0, null);
  const rStream = pipe._buildSegmentTtsRequest(`i:0|ja|${seg0.ja}`, sp0, seg0, null);
  const rNext = pipe._buildSegmentTtsRequest(`i:1|ja|${seg0.ja}`, sp0, seg0, null);
  assertEq(rPref.payload.seed, rStream.payload.seed, 'prefetch and fallback stream share same seed');
  assertTrue(rPref.payload.seed !== rNext.payload.seed, 'next segment gets distinct seed even for same text');

  // Verify actual 409 retry inside createPrefetchEntry reuses the exact same seed
  let retryAttempts = 0;
  const retrySeeds = [];
  ctrl.clientId = 'studio-1';
  ctrl._ensureAudioLease = async () => true;
  ctrl._audioLease = { lease_epoch: 1, owner_client_id: 'studio-1' };
  const origSynth = ctrl.audioBus.synthesizeWav;
  ctrl.audioBus.synthesizeWav = async (payload) => {
    retrySeeds.push(payload.seed);
    retryAttempts += 1;
    if (retryAttempts === 1) {
      const err = new Error('AUDIO_LEASE_STALE');
      err.status = 409;
      err.error_code = 'AUDIO_LEASE_STALE';
      err.reason = 'stale_epoch';
      err.preempted_by_other = false;
      err.audio_lease = { lease_epoch: 2, owner_client_id: 'studio-1' };
      throw err;
    }
    return { audioBuffer: { duration: 0.1 } };
  };
  const retryEntry = pipe.createPrefetchEntry({ idx: 5, seg: seg0, leaseReason: 'retry_test' });
  const retryRes = await retryEntry.promise;
  assertTrue(retryRes.ok === true && retryAttempts === 2, '409 retry succeeded');
  assertEq(retrySeeds[0], retrySeeds[1], '409 retry kept identical seed');
  ctrl.audioBus.synthesizeWav = origSynth;
  ctrl.clientId = null;

  // (D) lockSeed=true keeps exact seed=42 on all segments; dynamicAudioEnabled=false skips pause & keeps seed=42
  lockSeedFlag = true;
  dynFlag = false;
  streamCalls.length = 0;
  synthCalls.length = 0;
  timers.clear();
  scheduledDelays.length = 0;
  const resOff = await ctrl.sendMessage('原声');
  assertTrue(resOff.ok === true, 'dyn-off turn ok without timers');
  assertEq(scheduledDelays.filter((d) => d > 0).length, 0, 'zero positive pause timers when dynamicAudioEnabled=false; got ' + JSON.stringify(scheduledDelays));
  assertEq(streamCalls[0].payload.seed, 42, 'locked/off stream seed 42');
  assertEq(synthCalls[0].payload.seed, 42, 'locked/off synth1 seed 42');

  // (E) lockSeed=true with dynamicAudioEnabled=true keeps seed=42 while still pausing
  lockSeedFlag = true;
  dynFlag = true;
  streamCalls.length = 0;
  synthCalls.length = 0;
  scheduledDelays.length = 0;
  const turnLocked = ctrl.sendMessage('锁定');
  await advanceBy(1000);
  const resLocked = await turnLocked;
  assertTrue(resLocked.ok === true, 'locked+dyn turn ok');
  assertEq(streamCalls[0].payload.seed, 42, 'locked+dyn stream seed 42');
  assertEq(synthCalls[0].payload.seed, 42, 'locked+dyn synth1 seed 42');
  assertEq(synthCalls[1].payload.seed, 42, 'locked+dyn synth2 seed 42');
  assertTrue(scheduledDelays.includes(440) && scheduledDelays.includes(320), 'locked+dyn still applies pauses');

  // (F) _playAuxiliarySegments also pauses between consecutive spoken segments when dyn on, and skips when off
  lockSeedFlag = false;
  dynFlag = true;
  timers.clear();
  scheduledDelays.length = 0;
  const auxP = ctrl._playAuxiliarySegments(segs3.slice(0, 2), { allowAudio: true, source: 'proactive' });
  await flushMicrotasks();
  assertEq(timers.size, 1, 'aux seg0->seg1 pause timer active');
  assertEq([...timers.values()][0].delay, 440, 'aux chant->exhausted pause 440ms');
  await advanceBy(440);
  const auxRes = await auxP;
  assertTrue(auxRes.ok === true, 'aux turn completed ok');

  // aux with dynamicAudioEnabled=false skips inter-segment pause
  dynFlag = false;
  timers.clear();
  scheduledDelays.length = 0;
  const auxOffRes = await ctrl._playAuxiliarySegments(segs3.slice(0, 2), { allowAudio: true, source: 'proactive' });
  assertTrue(auxOffRes.ok === true, 'aux dyn-off turn completed ok');
  assertEq(scheduledDelays.filter((d) => d > 0).length, 0, 'aux dyn-off schedules zero positive pause timers');
  dynFlag = true;

  // (G) Timerless runtime (`setTimeout === undefined`) completes without hanging
  globalThis.setTimeout = undefined;
  const resNoTimer = await ctrl.sendMessage('无定时器');
  assertTrue(resNoTimer.ok === true, 'timerless runtime completes cleanly');

  print('PIPELINE_PHASE1_OK');
} finally {
  globalThis.setTimeout = origSetTimeout;
  globalThis.clearTimeout = origClearTimeout;
  Date.now = origDateNow;
}
""",
            {"__CTRL__": json.dumps(str(CTRL_PATH))},
        )
        self.assertIn("PIPELINE_PHASE1_OK", out)


class TestPhase1PersonaAndIndexHtml(unittest.TestCase):
    def test_06_persona_performance_labels_and_cp932_replies(self) -> None:
        from persona_protocol import check_protocol, protocol_replies

        check_protocol(self, PERSONA_PATH.read_text(encoding="utf-8"))
        # Prosody markers are valid speech inputs, independent of emotion or word position.
        for marker in ("～", "ほう、", "ほら、", "まあ、", "っ", "ー", "！", "えっ、", "！？", "……", "はぁ……"):
            for emotion in llm_client.VALID_EMOTIONS:
                line = {"ja": f"{marker}そうですね。", "zh": "是呢。", "emotion": emotion, "lang": "ja"}
                segment, err = llm_client.validate_and_normalize_segment(line)
                self.assertEqual(err, "")
                self.assertEqual(segment, line)
                self.assertEqual(segment["ja"].encode("cp932").decode("cp932"), line["ja"])

        examples = list(protocol_replies())
        self.assertGreaterEqual(len(examples), 7)
        for raw in examples:
            segs, err = llm_client.parse_and_validate_segments(raw, max_segments=6)
            self.assertEqual(err, "")
            self.assertTrue(segs)
            for seg in segs:
                if seg["lang"] == "ja":
                    self.assertTrue(30 <= len(seg["ja"]) <= 95)
                    seg["ja"].encode("cp932")
                else:
                    self.assertEqual(seg["ja"], "")
                    self.assertTrue(seg["zh"])

    @unittest.skipUnless(os.path.isfile(JSC_BIN), f"macOS jsc binary missing at {JSC_BIN}")
    def test_07_index_html_lock_seed_control_safety_and_hooks(self) -> None:
        html = INDEX_PATH.read_text(encoding="utf-8")
        ctrl_src = CTRL_PATH.read_text(encoding="utf-8")

        # 0 dangerous HTML APIs
        danger_re = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment)\b")
        self.assertIsNone(danger_re.search(html), "Forbidden HTML API in index.html")
        self.assertIsNone(danger_re.search(ctrl_src), "Forbidden HTML API in dialogue-controller.js")

        # #chkLockTtsSeed exists and is unchecked by default
        m_chk = re.search(r'<input\b[^>]*\bid="chkLockTtsSeed"[^>]*>', html)
        self.assertIsNotNone(m_chk, "Missing #chkLockTtsSeed input in index.html")
        assert m_chk is not None
        self.assertIn('type="checkbox"', m_chk.group(0))
        self.assertNotIn("checked", m_chk.group(0), "#chkLockTtsSeed must default to unchecked")

        # Persistence & getTtsOptions wiring
        for token in (
            "megumin_lock_tts_seed_v1",
            "loadInitialLockTtsSeed",
            "lockSeed: Boolean($('chkLockTtsSeed')?.checked)",
        ):
            self.assertIn(token, html, f"Missing lockSeed wiring token: {token}")

        # DOM ID closure
        defined_ids = set(re.findall(r'\bid="([^"]+)"', html))
        used_ids = set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", html))
        self.assertEqual(sorted(used_ids - defined_ids), [], "Unclosed $('...') DOM IDs in index.html")

        # Exact 48 enumerable hooks on window.__MEGUMIN_STUDIO__ preserved
        m_block = re.search(r"window\.__MEGUMIN_STUDIO__\s*=\s*\{([\s\S]*?)\n\};", html)
        self.assertIsNotNone(m_block, "Missing window.__MEGUMIN_STUDIO__ block")
        assert m_block is not None
        exposed = re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", m_block.group(1), flags=re.M)
        self.assertEqual(len(exposed), 48, f"Expected 48 __MEGUMIN_STUDIO__ hooks, got {len(exposed)}")

        # <script type="module"> syntax check
        m_mod = re.search(r'<script type="module">([\s\S]*?)</script>', html)
        self.assertIsNotNone(m_mod, "Missing <script type='module'> block")
        assert m_mod is not None
        probe = "checkModuleSyntax(" + json.dumps(m_mod.group(1)) + ");"
        proc = subprocess.run([JSC_BIN, "-e", probe], text=True, capture_output=True, timeout=15.0)
        self.assertEqual(proc.returncode, 0, f"index.html module syntax error:\n{proc.stdout}\n{proc.stderr}")


if __name__ == "__main__":
    unittest.main()
