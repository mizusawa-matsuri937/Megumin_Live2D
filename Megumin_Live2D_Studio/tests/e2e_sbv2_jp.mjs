// Run against an isolated Studio gateway using mock LLM and real TTS workers.
// SBV2_PLAYWRIGHT_DIR must point at an external playwright-core installation.
import { createRequire } from 'node:module';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
import { writeFile } from 'node:fs/promises';

const { chromium } = createRequire(import.meta.url)(process.env.SBV2_PLAYWRIGHT_DIR || 'playwright-core');
const port = Number(process.env.STUDIO_PORT || 8791);
assert(Number.isInteger(port) && port > 0 && port !== 8790 && port <= 65535);
const origin = 'http://127.0.0.1:' + port;
const settings = await (await fetch(origin + '/api/llm/config')).json();
assert.equal(settings.provider, 'mock', 'Only for mock LLM with isolated memory');
const status = await (await fetch(origin + '/api/status')).json();
const fallback = process.env.SBV2_EXPECT_QWEN === '1';
const sr = fallback ? 24000 : 44100;
if (fallback) {
  assert.equal(status.sbv2?.reachable, false);
  assert.equal(status.qwen?.loaded, true);
} else {
  assert.equal(status.sbv2?.loaded, true);
  assert.equal(status.sbv2.variant, 'e100');
}
const browser = await chromium.launch({ channel: 'chrome', headless: true });
const errors = [];
const interruptAborts = [];
let interrupting = false;
const requests = [];
const frames = {};
const report = { chrome: browser.version(), port, sr, errors, interruptAborts, requests, frames };
const path = req => new URL(req.url()).pathname;
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.on('pageerror', e => errors.push(['pageerror', e.message.slice(0, 140)]));
  page.on('console', msg => {
    if (msg.type() === 'error') errors.push(['console', msg.text().slice(0, 140)]);
  });
  page.on('requestfailed', req => {
    const failure = [path(req), req.failure()?.errorText];
    if (interrupting && failure[1] === 'net::ERR_ABORTED' &&
        ['/api/synth/qwen/stream', '/api/synth/qwen'].includes(failure[0])) {
      interruptAborts.push(failure);
    } else {
      errors.push(failure);
    }
  });
  page.on('response', res => {
    if (res.status() >= 400) errors.push([path(res), res.status()]);
    if (path(res).startsWith('/api/synth/qwen')) {
      const { lang, emotion, flavor, intensity, seed, text } = res.request().postDataJSON();
      const headers = res.headers();
      requests.push({ path: path(res), status: res.status(), lang, emotion, flavor, intensity,
        seed, textDigest: createHash('sha256').update(text).digest('hex'),
        sr: headers['x-sample-rate'], style: headers['x-sbv2-style'], backend: headers['x-backend'] });
    }
  });
  await page.addInitScript(() => {
    // Observe native scheduling without replacing buffers or audio output.
    const original = AudioBufferSourceNode.prototype.start;
    const schedules = [];
    AudioBufferSourceNode.prototype.start = function (...args) {
      const t = this.context.currentTime;
      const res = original.apply(this, args);
      const b = this.buffer;
      if (b && b.length && [24000, 44100].includes(b.sampleRate)) {
        schedules.push({ at: Math.max(t, args[0] || 0), duration: b.duration,
          sampleRate: b.sampleRate, ctxRate: this.context.sampleRate,
          speed: this.playbackRate.value, detune: this.detune.value, t: performance.now() });
      }
      return res;
    };
    const samples = [];
    const probes = [];
    const connect = AudioNode.prototype.connect;
    AudioNode.prototype.connect = function (...args) {
      const result = connect.apply(this, args);
      if (args[0] === this.context.destination && this instanceof WaveShaperNode) {
        const node = this.context.createAnalyser();
        node.fftSize = 4096;
        connect.call(this, node);
        probes.push({ node, data: new Float32Array(node.fftSize) });
      }
      return result;
    };
    function tick() {
      const api = window.__MEGUMIN_STUDIO__;
      if (api) {
        const a = api.getAudioState(), c = api.getChatState(), lip = api.getLastLipSync();
        const m = api.getMouthParams();
        let peak = 0;
        for (const {node, data} of probes) {
          node.getFloatTimeDomainData(data);
          for (const v of data) peak = Math.max(peak, Math.abs(v));
        }
        samples.push({ ms: performance.now(), state: c.state, seg: c.segmentIndex, sr: a.sampleRate,
          active: a.isSpeaking, engine: lip?.engine, ready: lip?.wlipsyncReady,
          vowels: lip?.vowels, open: m.PARAM_MOUTH_OPEN_Y, params: lip?.params, peak });
      }
      requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
    const fetches = [];
    const originalFetch = window.fetch;
    window.fetch = function (input, ...args) {
      const url = new URL(typeof input === 'string' ? input : input.url, location.href);
      if (!url.pathname.startsWith('/api/synth/qwen')) {
        return originalFetch.call(this, input, ...args);
      }
      const entry = { path: url.pathname, start: performance.now() };
      fetches.push(entry);
      return originalFetch.call(this, input, ...args).then(response => {
        entry.headers = performance.now();
        return response;
      });
    };
    window.sbv2Observation = { samples, schedules, fetches };
  });
  await page.goto(origin, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => window.__MEGUMIN_STUDIO__?.getModelInfo()?.loaded);
  report.exports = await page.evaluate(() => {
    const s = window.__MEGUMIN_STUDIO__;
    const lock = document.getElementById('chkLockTtsSeed');
    if (!lock.checked) lock.click();
    document.getElementById('seedInput').value = '42';
    s.setDirectorSeed(42);
    s.setStudioMode('chat');
    s.setVoiceLangMode('ja');
    s.setLipSyncMode('wlipsync');
    return Object.keys(s).length;
  });
  assert.equal(report.exports, 48);
  const send = async text => {
    await page.locator('#chatInput').fill(text);
    await page.locator('#btnChatSend').click();
    await page.waitForFunction(() => window.__MEGUMIN_STUDIO__.getAudioState().isSpeaking, null, { timeout: 15000 });
  };
  const idle = async () => {
    await page.waitForFunction(() => {
      const s = window.__MEGUMIN_STUDIO__, a = s.getAudioState();
      return !a.isSpeaking && !a.activeSources && !a.streamingActive && s.getChatState().state === 'idle';
    }, null, { timeout: 100000 });
    await page.waitForTimeout(650);
  };
  const record = async label => {
    const result = await page.evaluate(() => {
      const obs = window.sbv2Observation;
      return { samples: obs.samples.splice(0), schedules: obs.schedules.splice(0),
        fetches: obs.fetches.splice(0) };
    });
    frames[label] = result;
    const active = result.samples.filter(x => x.active);
    const max = key => Math.max(...active.map(key));
    const terminal = result.samples.at(-1);
    const gaps = result.schedules.slice(1).map((s, i) =>
      Math.round(10000 * (s.at - result.schedules[i].at - result.schedules[i].duration)) / 10);
    const vowels = Object.fromEntries([...('AEIOU')].map(v => [v, max(x => x.vowels?.[v] || 0)]));
    const axes = Object.fromEntries(['FORM_01', 'SCALE', 'SCALE_Y', 'POS_Y'].map(v =>
      [v, max(x => Math.abs(x.params?.['PARAM_MOUTH_' + v] || 0))]));
    const started = result.fetches[0]?.start;
    result.audibleMs = result.samples.find(x => x.ms >= started && x.peak > 0.002)?.ms - started;
    result.bufferMs = result.schedules[0]?.t - started;
    result.streamGaps = label === 'dialogue' ? gaps.slice(0, -4) : gaps;
    result.segmentGaps = label === 'dialogue' ? gaps.slice(-4) : [];
    console.log(JSON.stringify({label, activeFrames: active.length, audibleMs: result.audibleMs,
      bufferMs: result.bufferMs, maxStreamGapMs: Math.max(0, ...result.streamGaps),
      segments: [...new Set(active.map(x => x.seg))], peak: max(x => x.peak),
      maxOpen: max(x => x.open), engine: [...new Set(active.map(x => x.engine))],
      vowels, axes, terminal: terminal?.open, gapsMs: gaps, buffers: result.schedules.length}));
    return { active, terminal, vowels, axes, gaps, schedules: result.schedules };
  };
  await send('请用五段介绍爆裂魔法');
  await idle();
  const full = await record('dialogue');
  report.interruptStart = requests.length;
  await send('再说一次爆裂魔法');
  await page.waitForTimeout(450);
  const start = Date.now();
  interrupting = true;
  await page.evaluate(() => window.__MEGUMIN_STUDIO__.interruptDialogue());
  await page.waitForFunction(() => !window.__MEGUMIN_STUDIO__.getAudioState().isSpeaking);
  report.interruptMs = Date.now() - start;
  await idle();
  interrupting = false;
  const interrupted = await record('interrupt');
  await page.evaluate(() => window.__MEGUMIN_STUDIO__.setStudioMode('tts'));
  await page.locator('#langJa').click();
  await page.evaluate(() => window.__MEGUMIN_STUDIO__.triggerSynthStream('我が名はめぐみん！'));
  await idle();
  const recovery = await record('recovery');
  for (const obs of [full, interrupted, recovery]) {
    assert(obs.active.some(x => x.engine === 'wlipsync' && x.ready && x.open > 0.05));
    assert.equal(obs.terminal.open, 0);
    assert(obs.schedules.length > 0);
    assert(obs.schedules.every(s => s.sampleRate === sr && s.ctxRate === 48000 &&
          s.speed === 1 && s.detune === 0));
  }
  for (const [name, {streamGaps, audibleMs}] of Object.entries(frames)) {
    assert(Number.isFinite(audibleMs) && audibleMs >= 0, name);
    if (!fallback) assert(streamGaps.every(ms => Math.abs(ms) <= 0.1), name + ' stream gap');
  }
  assert(Object.values(full.vowels).every(v => v > 0));
  assert(Object.values(full.axes).every(v => v > 0));
  assert(full.active.some(x => x.peak > 0.01));
  assert(full.active.every(x => x.peak < 1));
  assert.equal(report.interruptStart, 5);
  const turn = requests.slice(0, 5);
  assert.equal(turn[0].path, '/api/synth/qwen/stream');
  assert(turn.slice(1).every(x => x.path === '/api/synth/qwen' && x.sr === String(sr)));
  assert(turn.every(x => x.lang === 'ja' && x.emotion && x.flavor && x.intensity));
  assert(requests.every(x => x.seed === 42));
  assert.deepEqual(errors, []);
} finally {
  console.log(JSON.stringify({ requests, errors, interruptAborts, interruptMs: report.interruptMs }));
  if (process.env.SBV2_E2E_OUTPUT) {
    await writeFile(process.env.SBV2_E2E_OUTPUT, JSON.stringify(report));
  }
  await browser.close();
}
