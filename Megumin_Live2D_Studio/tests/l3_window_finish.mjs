/** A window change drops old L3 work, but never cuts a sentence already audible. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { DialogueController } from '../js/dialogue-controller.js';

const tick = () => new Promise(resolve => setImmediate(resolve));
const lease = { owner_client_id: 'pet-main', lease_epoch: 7, lease_expires_at: 300 };
const packet = {
  screen_mode: 'L3', source: 'screen_proactive', model_profile: 'openai_terra',
  observation_id: 'ob1', utterance_id: 'u1', expires_at: 180, lease_epoch: 7,
  audio_target_client_id: 'pet-main', should_speak: true,
};
const sentence = i => ({ lang: 'zh', zh: '测试句' + i });

function player(t) {
  const audio = [], previews = [], starts = [], reports = [];
  let stops = 0;
  function pending(opts) {
    return new Promise(resolve => {
      audio.push({ start: opts.onAudioStart, signal: opts.signal, end: () => resolve({ ok: true, chunks: 1 }) });
    });
  }
  const ctrl = new DialogueController({
    clientId: 'pet-main', clientKind: 'pet', nowFn: () => 100,
    dynamicAudioEnabled: false, subtitleFadeDelayMs: 0,
    fetchImpl: async () => { throw Error('unexpected request'); },
    audioBus: {
      supportsAudioStartSync: true,
      stop() { stops++; },
      speakStream: (_, opts) => pending(opts),
      playDecodedBuffer: (_, opts) => pending(opts),
      async synthesizeWav(_, opts) {
        previews.push(opts.signal);
        return { audioBuffer: {} };
      },
    },
    onSegmentStart: info => starts.push(info.segmentIndex),
    onProactivePlayback: info => reports.push(info.playback_state),
  });
  const settings = patch => ctrl.ingestSseEvent('settings_changed', patch);
  settings({ screen_mode: 'L3', model_profile: packet.model_profile, audio_lease: lease });
  const send = (phase, patch = {}) =>
    ctrl.ingestSseEvent('proactive_utterance', { ...packet, phase, ...patch });
  const start = () => send('stream_start', { segment_index: 0, segments: [sentence(0)] });
  const append = i => send('stream_append', { segment_index: i, segments: [sentence(i)] });
  const change = patch => send('cancel', { should_speak: false, finish_current: true, ...patch });
  t.after(() => {
    ctrl.interrupt({ notifyServer: false });
    audio.forEach(a => a.end());
  });
  return { ctrl, start, append, send, change, settings, audio, starts, reports, previews,
    get stops() { return stops; } };
}

for (const done of [false, true]) {
  test('switch preserves audible segment and drops prefetched tail, stream_done=' + done, async t => {
    const h = player(t);
    h.start();
    await tick();
    h.audio[0].start();
    h.append(1);
    await tick();
    assert.equal(h.previews.length, 1);
    if (done) h.send('stream_done');
    h.change();
    h.change();
    h.append(2);
    assert.equal(h.stops, 0);
    assert.equal(h.audio[0].signal.aborted, false);
    assert.equal(h.ctrl.state, 'speaking');
    assert.ok(h.previews[0].aborted);
    assert.deepEqual(h.ctrl.getActiveProactiveUtterance().segments.map(s => s.zh), [sentence(0).zh]);
    h.audio[0].end();
    await tick();
    assert.equal(h.ctrl.state, 'idle');
    assert.equal(h.ctrl.getActiveProactiveUtterance(), null);
    assert.equal(h.ctrl.proactivePlaybackInfo('playing'), null);
    assert.ok(!h.reports.includes('cancelled'));
    h.start();
    h.append(1);
    h.send('stream_done');
    await tick();
    assert.deepEqual(h.starts, [0]);
    assert.equal(h.audio.length, 1);
    assert.equal(h.previews.length, 1);
  });
}

test('a new L3 start racing the playback heartbeat cannot preempt a finishing sentence', async t => {
  const h = player(t);
  h.start();
  await tick();
  h.audio[0].start();
  h.change();
  const raced = { utterance_id: 'u2', observation_id: 'ob2', segments: [sentence(1)] };
  h.send('stream_start', raced);
  await tick();
  assert.equal(h.stops, 0);
  assert.equal(h.audio.length, 1);
  assert.equal(h.ctrl.getActiveProactiveUtterance().utterance_id, packet.utterance_id);
  h.audio[0].end();
  await tick();
  h.send('stream_start', raced);
  await tick();
  assert.equal(h.audio.length, 1, 'do not replay a dropped start after the old sentence ends');
  h.send('stream_start', { ...raced, utterance_id: 'u3', observation_id: 'ob3' });
  await tick();
  assert.equal(h.audio.length, 2, 'a later fresh observation must still be playable');
  h.audio[1].start();
  h.audio[1].end();
  h.send('stream_done', { utterance_id: 'u3', observation_id: 'ob3' });
  await tick();
  assert.equal(h.ctrl.state, 'idle');
});

for (const audible of [false, true]) {
  test('second segment uses its own start edge, audible=' + audible, async t => {
    const h = player(t);
    h.start();
    await tick();
    h.audio[0].start();
    h.append(1);
    h.audio[0].end();
    await tick();
    assert.equal(h.audio.length, 2);
    if (audible) h.audio[1].start();
    h.append(2);
    h.change();
    assert.equal(h.audio[1].signal.aborted, !audible);
    if (!audible) h.audio[1].start(); // late device callback after cancellation
    h.audio[1].end();
    await tick();
    assert.deepEqual(h.starts, audible ? [0, 1] : [0]);
    assert.equal(h.audio.length, 2);
    assert.equal(h.ctrl.state, 'idle');
  });
}

test('switch before first sound cancels in-flight synthesis and blocks late starts', async t => {
  const h = player(t);
  h.start();
  await tick();
  h.change();
  assert.ok(h.audio[0].signal.aborted);
  h.audio[0].start();
  h.audio[0].end();
  h.start();
  await tick();
  assert.equal(h.audio.length, 1);
  assert.deepEqual(h.starts, []);
  assert.equal(h.ctrl.state, 'idle');
});

for (const audible of [false, true]) {
  test('stream EOF does not determine whether to finish the sentence, audible=' + audible, async t => {
    const h = player(t);
    let drained;
    h.ctrl.audioBus.waitForPlaybackEnd = () => new Promise(resolve => { drained = resolve; });
    h.start();
    await tick();
    const segment = h.audio[0];
    segment.end();
    await tick();
    assert.equal(typeof drained, 'function');
    if (audible) segment.start();
    h.change();
    assert.equal(segment.signal.aborted, !audible);
    if (!audible) segment.start();
    drained();
    await tick();
    assert.deepEqual(h.starts, audible ? [0] : []);
    assert.equal(h.ctrl.state, 'idle');
  });
}

test('wrong observation or utterance cannot truncate the current queue', async t => {
  const h = player(t);
  h.start();
  await tick();
  h.audio[0].start();
  h.change({ observation_id: 'past' });
  h.change({ utterance_id: 'other' });
  h.append(1);
  h.send('stream_done');
  h.audio[0].end();
  await tick();
  assert.equal(h.audio.length, 2);
  h.audio[1].start();
  h.audio[1].end();
  await tick();
  assert.deepEqual(h.starts, [0, 1]);
  assert.equal(h.stops, 0);
});

for (const [label, stop] of Object.entries({
  revoke: h => h.send('cancel', { should_speak: false }),
  user: h => h.ctrl.interrupt({ notifyServer: false }),
  remote: h => h.ctrl.ingestSseEvent('turn_interrupted', { origin_client_id: 'web', aborted_turns: [] }),
  mute: h => h.settings({ global_muted: true }),
  screen: h => h.settings({ screen_mode: 'L0' }),
  model: h => h.settings({ model_profile: 'deepseek' }),
  lease: h => h.ctrl.setAudioLease({ ...lease, owner_client_id: 'web', lease_epoch: 8 }),
})) {
  test('hard stop remains immediate after window switch: ' + label, async t => {
    const h = player(t);
    h.start();
    await tick();
    h.audio[0].start();
    h.change();
    assert.equal(h.stops, 0);
    stop(h);
    assert.ok(h.stops > 0);
    assert.ok(h.audio[0].signal.aborted);
    assert.equal(h.ctrl.state, 'idle');
  });
}
