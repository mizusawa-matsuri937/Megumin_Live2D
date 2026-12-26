/** Isolated SSE + audio-clock regressions. No live service, screen or microphone. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { DialogueController } from '../js/dialogue-controller.js';
import { MeguminTTSAudioBus } from '../js/tts-audio-bus.js';

const tick = (ms = 0) => new Promise(resolve => setTimeout(resolve, ms));
const lease = { owner_client_id: 'pet', lease_epoch: 7, lease_expires_at: 300 };
const packet = {
  screen_mode: 'L3', observation_id: 'ob1', source: 'screen_proactive', event_type: 'screen_change', model_profile: 'openai_terra',
  utterance_id: 'u1', expires_at: 180, lease_epoch: 7, lease_expires_at: 300,
  should_speak: true, audio_target_client_id: 'pet',
  segments: [{ lang: 'zh', zh: '第一段' }],
};
function harness(t, decode = async (_, o) => { o.onAudioStart?.(); return { ok: true }; }) {
  const calls = [];
  let now = 100;
  let release;
  const wait = new Promise(resolve => { release = resolve; });
  const ctrl = new DialogueController({
    clientId: 'pet', clientKind: 'pet', nowFn: () => now, subtitleFadeDelayMs: 0,
    ttsErrorHoldMs: 5, proactiveStreamDoneTimeoutMs: 3000,
    fetchImpl: async () => { throw Error('unexpected request'); },
    audioBus: {
      supportsAudioStartSync: true, stop() { calls.push('stop'); },
      async synthesizeWav() { calls.push('prefetch'); return { audioBuffer: {} }; },
      async playDecodedBuffer(...args) { calls.push('decoded'); return decode(...args); },
      async speakStream(p, o) {
        calls.push('stream');
        o.onAudioStart?.();
        await wait;
        return { chunks: 1 };
      },
    },
    onProactiveUtterance: () => calls.push('published'),
    onSegmentStart: info => calls.push('segment' + info.segmentIndex),
  });
  const settings = p => ctrl.ingestSseEvent('settings_changed', p);
  settings({ screen_mode: 'L3', audio_lease: lease, model_profile: packet.model_profile });
  const send = (phase, p = {}) => ctrl.ingestSseEvent('proactive_utterance', { ...packet, phase, ...p });
  const append = (index = 1) => send('stream_append', {
    segment_index: index, segments: [{ lang: 'zh', zh: '第二段' }],
  });
  t.after(() => { release(); ctrl.interrupt({ notifyServer: false }); });
  return { calls, ctrl, send, append, release, settings, advance: n => { now += n; } };
}

for (const [name, invalidate] of Object.entries({
  L2: h => h.settings({screen_mode:'L2'}),
  model: h => h.settings({model_profile:'gemini_flash'}),
  stop: h => h.ctrl.ingestSseEvent('turn_interrupted', {origin_client_id:'web', aborted_turns:[]}),
  cancel: h => h.send('cancel'),
  preempt: h => h.ctrl.ingestSseEvent('audio_lease_changed', {...lease, owner_client_id:'web', lease_epoch:8}),
})) {
  test('R17 ' + name, async t => {
    const h = harness(t);
    h.send('stream_start');
    await tick();
    h.append();
    h.send('stream_done');
    invalidate(h);
    h.release();
    await tick(20);
    assert.ok(h.calls.includes('stop'));
    assert.equal(h.ctrl.getActiveProactiveUtterance(), null);
    assert.equal(h.ctrl._activeProactiveStream, null);
    assert.ok(!h.calls.includes('decoded'));
  });
}

for (const [name, patch] of Object.entries({
  staleLease: { lease_epoch: 6 }, expired: { expires_at: 99 }, L0: {},
})) {
  test('R18 ' + name, t => {
    const h = harness(t);
    if (name === 'L0') h.settings({screen_mode:'L0'});
    h.send('stream_start', patch);
    assert.equal(h.ctrl.getAudioLease().lease_epoch, 7);
    assert.ok(!h.calls.includes('published'));
  });
}

test('R18 duplicate / reordered events', async t => {
  const h = harness(t);
  h.send('stream_start');
  h.send('stream_start');
  await tick();
  h.append(2);
  h.append();
  h.append();
  assert.equal(h.ctrl._activeProactiveStream.queue.length, 2);
  assert.equal(h.calls.filter(c => c === 'published').length, 1);
});

for (const [duration, coldMs] of [[0.35, 0], [1.8, 0], [0.35, 500]]) {
  test('R19 audible edge ' + duration + 's, cold clock ' + coldMs + 'ms', async () => {
    const states = [];
    const bus = new MeguminTTSAudioBus({ onAudioStateChange: s => states.push(s.isSpeaking) });
    const started = performance.now();
    bus.audioCtx = {
      get currentTime() { return 1 + Math.max(0, performance.now() - started - coldMs) / 1000; },
      destination: {}, state: 'running', baseLatency: 0.01,
      createBufferSource() {
        return {
          connect() {}, disconnect() {}, stop() {},
          start(at) { setTimeout(() => this.onended?.(), coldMs + (at - 1 + duration) * 1000); },
        };
      },
    };
    bus._nextPlayTime = 1.06;
    const end = bus.playDecodedBuffer({ duration });
    assert.equal(states.at(-1), false);
    await end;
    assert.equal(bus._audioStartTimers.size, 0);
    assert.ok(states.includes(true), JSON.stringify(states));
    assert.equal(states.at(-1), false);
  });
}

for (const mode of ['failed', 'aborted', 'started', 'submitted']) {
  test('R20 ' + mode, async t => {
    const h = harness(t, async (_, o) => {
      if (mode === 'started') o.onAudioStart?.();
      return { ok: false, aborted: mode === 'aborted', submitted: mode === 'submitted' };
    });
    h.send('stream_start');
    await tick();
    h.append();
    h.send('stream_done');
    h.release();
    for (let i = 0; i < 80 && h.ctrl.state !== 'idle'; i++) await tick(20);
    assert.equal(h.calls.filter(c => c === 'decoded').length, 1);
    assert.equal(h.calls.filter(c => c === 'stream').length, mode === 'failed' ? 2 : 1);
    assert.ok(h.calls.filter(c => c === 'segment1').length <= 1);
  });
}

test('R17 full response and old cancellation', async t => {
  const h = harness(t);
  h.send(undefined, { segments: [...packet.segments, ...packet.segments] });
  await tick();
  h.send('cancel', { observation_id: 'old' });
  assert.ok(h.ctrl._activeProactiveStream);
  h.send('cancel');
  h.send(undefined);
  h.release();
  await tick(40);
  assert.equal(h.calls.filter(c => c === 'published').length, 1);
  assert.equal(h.ctrl.getActiveProactiveUtterance(), null);
  assert.ok(!h.calls.includes('decoded'));
});

test('R17 manual stop from a listening peer with no local turn', async t => {
  const h = harness(t);
  let stopRequests = 0;
  h.ctrl.enableServerInterrupt = true;
  h.ctrl.fetchImpl = async url => {
    if (url === '/api/chat/interrupt') stopRequests++;
    return {ok:true};
  };
  h.ctrl.interrupt({reason:'manual_stop'});
  await tick();
  assert.equal(stopRequests, 1);
});

test('R18 silent packets keep same settings, lose authorization on model switch', async t => {
  const h = harness(t);
  const silent = { should_speak: false, audio_target_client_id: null };
  h.send('stream_start', silent);
  await tick();
  h.settings({ model_profile: packet.model_profile });
  h.send('stream_append', { ...silent, segment_index: 1 });
  assert.equal(h.ctrl.getActiveProactiveUtterance().segments.length, 2);
  h.settings({model_profile:'gemini_flash'});
  assert.equal(h.ctrl.getActiveProactiveUtterance(), null);
  assert.ok(!h.calls.includes('stream'));
});

test('R18 replay cannot rewind snapshot', t => {
  const h = harness(t);
  h.ctrl.ingestSseEvent('snapshot', { seq: 30, screen_mode: 'L3', audio_lease: lease });
  h.ctrl.ingestSseEvent('audio_lease_changed', { seq: 22, ...lease, lease_epoch: 9 });
  h.settings({ seq: 25, screen_mode: 'L2' });
  h.send('stream_start', { seq: 27 });
  assert.equal(h.ctrl.getAudioLease().lease_epoch, 7);
  assert.ok(!h.calls.includes('published'));
  h.send('stream_start', { seq: 31 });
  assert.ok(h.calls.includes('published'));
});

test('R18 expiry while the second segment is queued', async t => {
  const h = harness(t);
  h.send('stream_start');
  await tick();
  h.append();
  h.send('stream_done');
  h.advance(81);
  h.release();
  await tick(15);
  assert.equal(h.ctrl.getActiveProactiveUtterance(), null);
  assert.ok(!h.calls.includes('decoded'));
});

test('R19 no start if aborted before scheduled output', async () => {
  const states = [];
  const bus = new MeguminTTSAudioBus({ onAudioStateChange: s => states.push(s.isSpeaking) });
  const ac = new AbortController();
  bus.audioCtx = {
    currentTime: 1, destination: {}, state: 'running',
    createBufferSource: () => ({ connect() {}, disconnect() {}, stop() {}, start() {} }),
  };
  bus._nextPlayTime = 1.15;
  const p = bus.playDecodedBuffer({duration: 0.35}, {signal: ac.signal});
  ac.abort();
  assert.ok((await p).aborted);
  bus.audioCtx.currentTime = 1.32;
  assert.equal(bus.isSpeaking(), false);
  assert.equal(bus._audioStartTimers.size, 0);
  assert.ok(!states.includes(true));
});

test('R26 failure emits only content-free correlation and state', async t => {
  const h = harness(t);
  const states = [];
  h.ctrl.onProactivePlayback = info => states.push(info);
  h.ctrl.audioBus.speakStream = async () => ({ok:false});
  h.send('stream_start');
  h.send('stream_done');
  await tick();
  assert.equal(states.length, 1);
  const {playback_ms, ...meta} = states[0];
  assert.ok(playback_ms >= 0);
  assert.deepEqual(meta, {
    observation_id: packet.observation_id, utterance_id: packet.utterance_id,
    lease_epoch: packet.lease_epoch, playback_state: 'failed', segment_index: 0,
  });
});

test('R17 HTML5 recovery never plays expired or cancelled L3, normal dialogue still retries', async t => {
  let blocked = true, starts = 0;
  class Player extends EventTarget {
    pause() {}
    removeAttribute(name) { if (name === 'src') this.src = ''; }
    load() {}
    async play() {
      if (blocked) throw Object.assign(new Error('autoplay'), {name: 'NotAllowedError'});
      if (this.src?.startsWith('blob:')) starts++;
      setTimeout(() => this.dispatchEvent(new Event('ended')), 5);
    }
  }
  const replay = new Player();
  const bus = new MeguminTTSAudioBus({initialOutputDriver:'html5', replayAudioEl:replay});
  const el = new Player();
  bus._ensureSpeechAudioEl = () => el;
  bus.ensureAudioReady = async () => {};
  bus.unlockAudio = () => {};
  bus.playTestTone = async () => true;
  const wav = new Blob([new Uint8Array(1024)]);
  bus.speakStream = (_, opts) => bus._playWavBlobViaHtml5(wav, opts);
  bus.synthesizeWav = async () => ({audioBuffer:{}, wavBlob:wav});
  const h = harness(t);
  h.ctrl.audioBus = bus;
  h.send('stream_start');
  h.append();
  h.send('stream_done');
  for (let i = 0; i < 60 && h.ctrl.state !== 'idle'; i++) await tick(10);
  assert.equal(h.ctrl.state, 'idle');
  assert.equal(bus.hasPendingBlockedAudio(), false);
  assert.ok(!replay.src);
  assert.equal(bus.getAudioState().lastWavUrl, null);
  h.advance(90);
  h.send('cancel');
  blocked = false;
  assert.equal((await bus.retryBlockedAudio()).unlockedOnly, true);
  assert.equal(starts, 0);
  blocked = true;
  await assert.rejects(bus._playWavBlobViaHtml5(wav), {name:'AutoplayBlockedError'});
  assert.ok(bus.hasPendingBlockedAudio());
  blocked = false;
  await bus.retryBlockedAudio();
  assert.equal(starts, 1);
});
