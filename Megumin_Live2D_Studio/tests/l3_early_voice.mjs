/** An early Japanese voice preview is inaudible until its exact L3 authorization and text arrive. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { MeguminTTSAudioBus } from '../js/tts-audio-bus.js';
import { DialogueController } from '../js/dialogue-controller.js';

const tick = () => new Promise(resolve => setImmediate(resolve));
const lease = { owner_client_id: 'pet', lease_epoch: 5, lease_expires_at: 130 };
const auth = {
  utterance_id: 'u', observation_id: 'obs', model_profile: 'openai_terra',
  screen_mode: 'L3', source: 'screen_proactive', segment_index: 0, expires_at: 110,
  audio_target_client_id: 'pet', should_speak: true, lease_epoch: 5, lease_expires_at: 130,
};
const seg = { lang: 'ja', emotion: 'happy', intensity: 'mid', flavor: 'default', ja: 'やった！', zh: '' };
function trial(t, mode = 'ja') {
  let now = 100;
  const calls = [];
  const config = { lockSeed: true, seed: 13 };
  const preview = [];
  let synth = async () => ({ audioBuffer: {} });
  const ctl = new DialogueController({
    clientId: 'pet', clientKind: 'pet', nowFn: () => now, subtitleFadeDelayMs: 0,
    getTtsOptions: () => config,
    fetchImpl: async () => { throw Error('unexpected network'); },
    audioBus: {
      supportsAudioStartSync: true,
      stop() {},
      async synthesizeWav(p, opts) {
        calls.push('draft');
        preview.push(opts.signal);
        assert.equal(opts.skipReplayWav, true);
        assert.equal(p.text, seg.ja);
        return synth();
      },
      async playDecodedBuffer(_, o) {
        calls.push('play');
        assert.equal(o.ephemeralAudio, true);
        o.onAudioStart();
        return { ok: true };
      },
      async speakStream(p, o) { calls.push('stream'); o.onAudioStart(); return { chunks: 1 }; },
    },
    onProactiveUtterance: p => calls.push('bubble:' + p.segments[0].zh),
  });
  t.after(() => ctl.interrupt({ notifyServer: false }));
  const send = p => ctl.ingestSseEvent('proactive_utterance', { ...auth, ...p });
  const settings = p => ctl.ingestSseEvent('settings_changed', p);
  settings({ screen_mode: 'L3', voice_lang_mode: mode, audio_lease: lease, model_profile: auth.model_profile });
  return {
    calls, ctl, config, preview, settings, send,
    move: s => { now += s; },
    replace: f => { synth = f; },
    hint: (s = {}, p = {}) => send({ phase: 'prefetch', partial_zh: true, segments: [{ ...seg, ...s }], ...p }),
    finish: (s = {}, p = {}) => {
      send({ phase: 'stream_start', segments: [{ ...seg, zh: '成功！', ...s }], ...p });
      send({ phase: 'stream_done', segments: [], ...p });
    },
  };
}
for (const mode of ['ja', 'auto']) {
  test('one early synthesis and only one committed playback ' + mode, async t => {
    const x = trial(t, mode);
    x.hint();
    x.hint();
    await tick();
    assert.deepEqual(x.calls, ['draft']);
    assert.equal(x.ctl.getActiveProactiveUtterance(), null);
    x.finish();
    x.finish();
    await tick();
    assert.deepEqual(x.calls, ['draft', 'bubble:成功！', 'play']);
    assert.equal(x.ctl._l3Prefetch, null);
    assert.equal(x.ctl.state, 'idle');
  });
}
test('partial draft does not authorize a Chinese voice, malformed event or empty utterance', async t => {
  const z = trial(t, 'zh');
  z.hint();
  await tick();
  assert.deepEqual(z.calls, []);
  for (const [s,p] of [[{lang:'zh'},{}], [{lang:null},{}], [{zh:'未定'},{}], [{ja:'……'},{}],
      [{}, {segment_index:1}], [{}, {observation_id:''}], [{}, {model_profile:''}],
      [{}, {expires_at:99}], [{}, {lease_epoch:4}], [{}, {source:'other'}]]) {
    const x = trial(t);
    x.hint(s,p);
    await tick();
    assert.deepEqual(x.calls, []);
  }
});
test('full previews still match the original subtitle and voice fields', async t => {
  const x = trial(t);
  x.hint({zh:'别的字幕'}, {partial_zh:false});
  await tick();
  x.finish();
  await tick();
  assert.deepEqual(x.calls, ['draft', 'bubble:成功！', 'stream']);
});
test('revalidate segment, voice manifest, observation and settings before reusing a preview', async t => {
  for (const [fields, authChange, update] of [
    [{ja:'違います。'}], [{emotion:'angry'}], [{intensity:'high'}], [{flavor:'gentle'}],
    [{lang:'zh'}], [{},{observation_id:'other'}], [{},{},x => { x.config.temperature = 0.3; }],
  ]) {
    const x = trial(t);
    x.hint();
    await tick();
    update?.(x);
    x.finish(fields,authChange);
    await tick();
    assert.deepEqual(x.calls, ['draft', 'bubble:成功！', 'stream']);
    assert.ok(x.preview[0].aborted);
  }
});
test('failure before final text falls back only once, stale lease never retries', async t => {
  for (const leaseError of [false,true]) {
    const x = trial(t);
    x.replace(async () => {
      if (leaseError) throw Object.assign(Error('lease'), {status:409,error_code:'AUDIO_LEASE_STALE'});
      throw Error('synthesis unavailable');
    });
    x.hint();
    await tick();
    x.finish();
    await tick();
    assert.deepEqual(x.calls, ['draft','bubble:成功！',...(leaseError ? [] : ['stream'])]);
  }
});
test('discard late hints and pending responses on cancel, expiry, lost lease and disconnect', async t => {
  for (const change of [
    x => x.send({phase:'cancel'}), x => x.settings({screen_mode:'L0'}), x => x.settings({global_muted:true}),
    x => x.settings({model_profile:'gemini_flash'}), x => x.settings({voice_lang_mode:'zh'}),
    x => x.ctl.setAudioLease({...lease,lease_epoch:6}), x => x.ctl.disconnectEventStream(),
    x => x.ctl.interrupt({notifyServer:false}),
  ]) {
    const x = trial(t);
    let complete;
    x.replace(() => new Promise(res => { complete = res; }));
    x.hint();
    await tick();
    change(x);
    complete({audioBuffer:{}});
    await tick();
    assert.deepEqual(x.calls, ['draft']);
    assert.equal(x.ctl._l3Prefetch, null);
    assert.ok(x.preview[0].aborted);
  }
  const x = trial(t);
  x.hint();
  await tick();
  x.move(11);
  x.finish({}, {expires_at:120});
  await tick();
  assert.deepEqual(x.calls, ['draft', 'bubble:成功！', 'stream']);
});

function streamed(t, status) {
  const x = trial(t);
  const bus = new MeguminTTSAudioBus();
  x.ctl.audioBus = bus;
  const fetches = [];
  let reads = 0;
  t.mock.method(globalThis, 'fetch', async (url, opts) => {
    fetches.push({ url, ...opts });
    if (status === 'network') throw new Error('offline');
    if (status === 'pending') {
      await new Promise((_, reject) => opts.signal.addEventListener('abort', () =>
        reject(Object.assign(Error('cancelled'), { name: 'AbortError' }))));
    }
    if (status !== 200 && fetches.length === 1) return new Response('{}', { status });
    return {
      ok: true,
      text: async () => { reads++; return '{"type":"done"}\n'; },
    };
  });
  bus.ensureAudioReady = async () => {};
  return { ...x, bus, fetches, reads: () => reads };
}
test('claim the prepared stream once, never consume the body before final, no speech cache', async t => {
  const x = streamed(t, 200);
  x.hint();
  x.hint();
  await tick();
  assert.equal(x.fetches.length, 1);
  assert.equal(x.fetches[0].url, '/api/synth/qwen/stream');
  assert.equal(x.reads(), 0);
  assert.deepEqual(x.calls, []);
  assert.equal(x.bus.audioCtx, null);
  x.finish();
  await tick();
  assert.equal(x.reads(), 1);
  assert.equal(x.fetches.length, 1);
  assert.equal(x.bus._lastDecodedPcmByUrl.size, 0);
  assert.equal(x.ctl._l3Prefetch, null);
});
for (const status of [503,409,'network']) {
  test('stream rejection ' + status, async t => {
    const x = streamed(t, status);
    x.hint();
    await tick();
    assert.equal(x.fetches.length, 1);
    x.finish();
    await tick();
    assert.equal(x.fetches.length, status === 503 ? 2 : 1);
    assert.equal(x.reads(), status === 503 ? 1 : 0);
    if (x.fetches[1]) assert.equal(x.fetches[0].body, x.fetches[1].body);
  });
}
for (const committed of [true, false]) {
  test('revoke pending HTTP before or after start ' + committed, async t => {
    const x = streamed(t, 'pending');
    x.hint();
    await tick();
    if (committed) x.finish();
    await tick();
    x.send({phase:'cancel'});
    await tick();
    assert.equal(x.fetches.length, 1);
    assert.ok(x.fetches[0].signal.aborted);
    assert.equal(x.reads(), 0);
    assert.equal(x.ctl._l3Prefetch, null);
    assert.equal(x.ctl._activeProactiveStream, null);
    assert.equal(x.bus._lastDecodedPcmByUrl.size, 0);
  });
}
test('preview rejection is not retried after cancellation', async t => {
  const x = streamed(t, 503);
  x.hint();
  await tick();
  x.finish();
  x.send({phase:'cancel'});
  await tick();
  assert.equal(x.fetches.length, 1);
  assert.ok(x.fetches[0].signal.aborted);
  assert.equal(x.reads(), 0);
});
test('settings change discards a prepared stream and uses the new settings only', async t => {
  const x = streamed(t, 200);
  x.hint();
  await tick();
  x.config.seed++;
  x.finish();
  await tick();
  assert.equal(x.fetches.length, 2);
  assert.ok(x.fetches[0].signal.aborted);
  assert.notEqual(x.fetches[0].body, x.fetches[1].body);
  assert.equal(x.reads(), 1);
});
test('revoking a pending L3 preview also invalidates its delayed final utterance', async t => {
  for (const revoke of [
    x => x.ctl.interrupt({ notifyServer: false }),
    x => x.settings({screen_mode:'L0'}),
    x => x.settings({model_profile:'gemini_flash'}),
    x => x.settings({global_muted:true}),
    x => x.settings({pet_focus_mode:'silent_bubble'}),
    x => x.ctl.setAudioLease({...lease, lease_epoch:6, owner_client_id:'another'}),
    x => x.ctl.disconnectEventStream(),
  ]) {
    const x = trial(t);
    x.hint();
    await tick();
    revoke(x);
    assert.ok(x.preview[0].aborted);
    x.settings({screen_mode:'L3', model_profile:auth.model_profile, global_muted:false,
      pet_focus_mode:'normal', audio_lease:lease});
    x.hint();
    x.finish();
    await tick();
    assert.deepEqual(x.calls, ['draft']);
    x.finish({}, {utterance_id:'next', observation_id:'next-observation'});
    await tick();
    assert.deepEqual(x.calls, ['draft', 'bubble:成功！', 'stream']);
  }
});
test('a changed language cancels only speculative audio, not the approved final utterance', async t => {
  const x = trial(t);
  x.hint();
  await tick();
  x.settings({voice_lang_mode:'zh'});
  assert.ok(x.preview[0].aborted);
  x.finish();
  await tick();
  assert.deepEqual(x.calls, ['draft', 'bubble:成功！', 'stream']);
});
test('muting a preview still permits its matching silent bubble exactly once', async t => {
  for (const change of [{ global_muted: true }, { pet_focus_mode: 'silent_bubble' }]) {
    const x = trial(t);
    x.hint();
    await tick();
    x.settings(change);
    assert.ok(x.preview[0].aborted);
    const silent = { should_speak: false, audio_target_client_id: null };
    x.finish({}, { ...silent, observation_id: 'stale' });
    x.finish({}, silent);
    x.finish({}, silent);
    await tick();
    assert.deepEqual(x.calls, ['draft','bubble:成功！']);
  }
});
test('a stop after muting invalidates the silent bubble as well', async t => {
  const x = trial(t);
  x.hint();
  await tick();
  x.settings({global_muted:true});
  x.ctl.interrupt({ notifyServer: false });
  x.finish({}, { should_speak: false, audio_target_client_id: null });
  await tick();
  assert.deepEqual(x.calls, ['draft']);
});
test('long Japanese lines use the ordinary stream on commit and keep stop semantics', async t => {
  for (const length of [32, 33, 64]) {
    const x = streamed(t, 200);
    const line = { ja: 'あ'.repeat(length) };
    x.hint(line);
    await tick();
    assert.equal(x.fetches.length, length <= 32 ? 1 : 0);
    x.finish(line);
    await tick();
    assert.equal(x.fetches.length, 1);
    assert.equal(x.reads(), 1);
  }
  const x = trial(t);
  const long = {ja:'あ'.repeat(40)};
  x.hint(long);
  await tick();
  x.ctl.interrupt({notifyServer:false});
  x.finish(long);
  await tick();
  assert.deepEqual(x.calls, []);
});
