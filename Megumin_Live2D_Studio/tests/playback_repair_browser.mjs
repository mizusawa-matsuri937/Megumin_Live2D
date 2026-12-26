/**
 * Optional local browser smoke test. Runs an isolated, muted Chrome profile
 * on a loopback-only fixture. The oscillator is measured with an AnalyserNode.
 * No user tabs, speaker recording, audio files, TTS network or model access.
 */
import assert from 'node:assert/strict';
import http from 'node:http';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { readFileSync, mkdtempSync, rmSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const file = name => readFileSync(new URL('../' + name, import.meta.url), 'utf8');
const page = file('index.html');
const report = page.slice(page.indexOf('function clearAudioPlayingHeartbeatTimer()'),
  page.indexOf('// --- L2 Dual-End Confirmation Cards'));
assert.ok(report.includes('function reportAudioPlayingState('));
const heartbeat = Number(page.match(/const PET_AUDIO_ACTIVITY_HEARTBEAT_MS\s*=\s*([0-9]+)/)?.[1]);
assert.ok(heartbeat > 0);
const html = `<!doctype html><meta charset="utf-8"><script type="module">
import { MeguminTTSAudioBus } from '/js/tts-audio-bus.js';
const result = [];
const myClientId = 'test', PET_AUDIO_ACTIVITY_HEARTBEAT_MS = ${heartbeat};
const petViewState = { audioPlayingHeartbeatTimer: null, audioPlayingActive: false };
const dialogueController = { reportActivity: async () => {} };
let events = [];
const postPetBridgeMessage = event => events.push(event.audioPlaying);
${report}
const audioBus = new MeguminTTSAudioBus({
  onAudioStateChange: s => reportAudioPlayingState(s.isSpeaking),
});
try {
  const ctx = new AudioContext();
  await ctx.resume();
  const analyser = ctx.createAnalyser();
  analyser.connect(ctx.destination);
  audioBus.audioCtx = ctx;
  audioBus._getBusNode = () => analyser;
  for (const seconds of [0.35, 1.8, 4.5]) {
    const buf = ctx.createBuffer(1, Math.round(ctx.sampleRate * seconds), ctx.sampleRate);
    const samples = buf.getChannelData(0);
    for (let i=0; i<samples.length; i++) samples[i] = 0.05 * Math.sin(2*Math.PI*440*i/ctx.sampleRate);
    const waveform = new Float32Array(analyser.fftSize);
    let peak = 0;
    events = [];
    const probe = setInterval(() => {
      analyser.getFloatTimeDomainData(waveform);
      peak = Math.max(peak, ...waveform);
    }, 20);
    audioBus._nextPlayTime = ctx.currentTime + 0.1;
    const playback = audioBus.playDecodedBuffer(buf);
    const early = events.includes(true);
    await playback;
    clearInterval(probe);
    result.push({seconds, early, measured: peak > 0.01, events, stopped: petViewState.audioPlayingHeartbeatTimer === null});
  }
  await ctx.close();
} catch (err) { result.push({failure:err.name}); }
await fetch('/result', {method:'POST', body:JSON.stringify(result)});
</script>`;

let complete;
const finished = new Promise(resolve => { complete = resolve; });
const server = http.createServer((req, res) => {
  if (req.url === '/result' && req.method === 'POST') {
    let body = '';
    req.on('data', data => { if (body.length < 2048) body += data; });
    req.on('end', () => { res.end(); complete(body); });
  } else if (req.url === '/') {
    res.setHeader('Content-Type','text/html');
    res.end(html);
  } else if (['/js/tts-audio-bus.js', '/js/audio-dynamics.js'].includes(req.url)) {
    res.setHeader('Content-Type', 'text/javascript');
    res.end(file(req.url.slice(1)));
  } else { res.writeHead(404).end(); }
});
server.listen(0, '127.0.0.1');
await once(server, 'listening');
const profile = mkdtempSync(path.join(os.tmpdir(), 'l3-audio-smoke-'));
const chrome = spawn(process.env.CHROME_BIN || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', [
  '--headless', '--mute-audio', '--disable-background-networking', '--disable-sync',
  '--disable-component-update', '--no-first-run', '--no-default-browser-check',
  '--autoplay-policy=no-user-gesture-required', '--user-data-dir=' + profile,
  'http://127.0.0.1:' + server.address().port + '/',
], { stdio:'ignore' });
const closed = once(chrome, 'close');
let timer;
try {
  const raw = await Promise.race([
    finished, closed.then(() => { throw Error('Chrome exited'); }),
    new Promise((_, reject) => {timer = setTimeout(() => reject(Error('timeout')), 18000);}),
  ]);
  const runs = JSON.parse(raw);
  console.log(runs);
  assert.equal(runs.length, 3);
  for (const {seconds, early, measured, events, stopped} of runs) {
    assert.ok(!early && measured && stopped);
    assert.equal(events.at(-1), false);
    assert.equal(events[0], true);
    if (seconds * 1000 > heartbeat + 150) assert.ok(events.filter(Boolean).length >= 2);
  }
} finally {
  clearTimeout(timer);
  server.close();
  chrome.kill();
  await closed;
  rmSync(profile, {recursive:true,force:true,maxRetries:3});
}
