/**
 * Unified SBV2 JP / Qwen3-TTS client + resilient dual-path (Web Audio + Native HTML5 <audio>) playback bus
 * for Megumin Live2D Studio.
 *
 * Key reliability guarantees against browser/macOS silent-playback bugs:
 *   1. Requests `{ sampleRate: 48000, latencyHint: 'interactive' }` so 88.2k/96k/192kHz DACs never
 *      trigger wLipSync's 48kHz WASM buffer overflow on the AudioWorklet thread.
 *   2. Never traps `<audio id="replayAudio">` in `createMediaElementSource` (which permanently
 *      breaks `<audio>` when an `AudioContext` goes stale after macOS sleep or Bluetooth switch).
 *   3. Unlocks BOTH `AudioContext` AND macOS/Safari's native `HTMLAudioElement` Media Session
 *      inside user gestures, and keeps CoreAudio alive during multi-second LLM `/api/chat` waits.
 *   4. Self-healing hardware clock watchdog: detects `closed`/`interrupted` states, `devicechange`
 *      events, and frozen `currentTime` clocks (`state === 'running'` with `Δt === 0`), rebuilding
 *      a fresh `AudioContext` automatically.
 *   5. Automatic & user-selectable native HTML5 `<audio>` output fallback (`outputDriver: 'auto' | 'html5'`)
 *      with full lip-sync (via silent `_analysisDelay` tap or pure-JS PCM waveform vowel follower)
 *      plus one-click recovery if strict browser autoplay blocks ungestured playback.
 */

import {
  AudioDynamicsSession,
  EmotionEqFilter,
  applySpeakerStagesToInt16,
  buildAudioDynamicsStateSnapshot,
  processFullWavDynamics,
  resolveEmotionEqProfile,
} from './audio-dynamics.js';

const FLAT_EQ_PROFILE = Object.freeze({
  lowShelfDb: 0,
  midPeakDb: 0,
  highShelfDb: 0,
  bypassed: true,
});

export const CLOCK_WATCHDOG_DELAY_MS = 220;
export const STREAM_INITIAL_PREBUFFER_SEC = 0.095;
export const STREAM_COSINE_RAMP_SEC = 0.0025;
export const TTS_CHUNK_IDLE_TIMEOUT_MS = 15000;

// Task 9.5: raise streaming first-chunk jitter pre-buffer from 0.032s (0.068s WSOLA)
// to 0.095s (95ms) so macOS CoreAudio + chunk arrival jitter never underruns.
export function computeInitialLeadSec(speedRate = 1.0) {
  const r = Number(speedRate);
  return Number.isFinite(r) && r > 1.01
    ? STREAM_INITIAL_PREBUFFER_SEC
    : STREAM_INITIAL_PREBUFFER_SEC;
}

/**
 * Apply a 2.5ms raised-cosine micro-ramp on splice/final boundaries (without mutating the input array)
 * so mid-stream underrun re-anchoring and final chunk endings produce zero audible clicks or pops.
 */
export function applyCosineMicroRamp(
  samples,
  sampleRate = 24000,
  { fadeIn = true, fadeOut = false, rampSec = STREAM_COSINE_RAMP_SEC } = {},
) {
  if (!samples || !samples.length) return new Float32Array(0);
  const out = new Float32Array(samples);
  const sr = Math.max(8000, Number(sampleRate) || 24000);
  const requestedSec =
    Number.isFinite(Number(rampSec)) && Number(rampSec) > 0
      ? Number(rampSec)
      : STREAM_COSINE_RAMP_SEC;
  const maxRamp = fadeIn && fadeOut ? Math.floor(out.length / 2) : out.length;
  const rampN = Math.min(maxRamp, Math.max(1, Math.round(sr * requestedSec)));
  if (rampN <= 0) return out;
  if (fadeIn) {
    for (let i = 0; i < rampN; i += 1) {
      out[i] *= 0.5 * (1 - Math.cos((Math.PI * i) / rampN));
    }
  }
  if (fadeOut) {
    const start = out.length - rampN;
    for (let i = 0; i < rampN; i += 1) {
      out[start + i] *= 0.5 * (1 + Math.cos((Math.PI * (i + 1)) / rampN));
    }
  }
  return out;
}

export const PRESETS = {
  zh: [
    {
      label: '💥 爆裂中二',
      text: '吾名惠惠！乃红魔族首屈一指的大魔法师，今天就在你的电脑本机上展示最强的爆裂魔法吧！',
    },
    {
      label: '😤 傲娇吐槽',
      text: '喂！你盯着屏幕笑什么呢！？再敢小看我的魔法威力，我可真的要把你连同键盘一起炸飞哦！',
    },
    {
      label: '🌸 温柔闲聊',
      text: '辛苦你啦，忙了这么久，要不要先休息一会儿，和我一起去外面吹吹风呢？',
    },
    {
      label: '😳 害羞邀约',
      text: '那、那个……今晚刚好有空，你要不要陪我去散散步？才、才不是特意在等你呢！',
    },
    {
      label: '⚡ 短句极速',
      text: '太好了！今天状态绝佳，马上出发去练习爆裂魔法吧！',
    },
  ],
  ja: [
    {
      label: '💥 爆裂名乗り',
      text: '我が名はめぐみん！紅魔族随一の魔法の使い手にして、爆裂魔法を操りし者！我が力、見るがいい！',
    },
    {
      label: '😤 ツンデレ',
      text: 'ちょっと！どこを見ているんですか！？子供扱いしたら、本当に吹き飛ばしてあげますからね！',
    },
    {
      label: '☀️ 日常会話',
      text: '今日はいい天気ですね。紅魔族は日に一度爆裂魔法を撃たないと死ぬのですよ？本当ですよ？',
    },
    {
      label: '🌸 優しい',
      text: 'いつも爆裂魔法の練習に付き合ってくれてありがとうございます。たまにはゆっくり話すのもいいですね。',
    },
  ],
};

function nowClockMs() {
  if (typeof performance !== 'undefined' && typeof performance.now === 'function') {
    return performance.now();
  }
  return Date.now();
}

// Direct dubbing also goes through this bus. Only put the three voice controls
// on Japanese requests, never UI options, lockSeed, callbacks or signal objects.
function voicePayload(payload, { emotion, flavor, intensity }) {
  if (!['ja', 'jp', 'japanese'].includes(String(payload?.lang).trim().toLowerCase())) {
    return payload;
  }
  return { ...payload, emotion, flavor, intensity };
}

async function requestSpeechStream(payload, dynamics, signal) {
  return fetch('/api/synth/qwen/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(voicePayload(payload, dynamics)),
    signal,
  });
}

export function base64ToInt16(b64) {
  const bin = atob(b64);
  const len = bin.length;
  const bytes = new Uint8Array(len);
  for (let i = 0; i < len; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return new Int16Array(bytes.buffer, bytes.byteOffset, Math.floor(bytes.byteLength / 2));
}

/**
 * Linear-interpolation Float32 resampler so 24kHz TTS chunks play at the AudioContext's
 * native hardware sampleRate (e.g. 48kHz on macOS / AirPods Pro) without WebKit/Safari
 * non-native sample-rate dropouts or silence.
 */
export function resampleFloat32(samples, fromRate, toRate) {
  if (!samples || !samples.length) return new Float32Array(0);
  const srcRate = Number(fromRate);
  const dstRate = Number(toRate);
  if (
    !Number.isFinite(srcRate) ||
    !Number.isFinite(dstRate) ||
    srcRate <= 0 ||
    dstRate <= 0 ||
    Math.abs(srcRate - dstRate) < 1
  ) {
    return samples instanceof Float32Array ? samples : new Float32Array(samples);
  }
  const ratio = dstRate / srcRate;
  const outLen = Math.max(1, Math.round(samples.length * ratio));
  const out = new Float32Array(outLen);
  const lastIdx = samples.length - 1;
  for (let i = 0; i < outLen; i++) {
    const srcPos = i / ratio;
    const lo = Math.floor(srcPos);
    const hi = lo < lastIdx ? lo + 1 : lastIdx;
    const frac = srcPos - lo;
    out[i] = samples[lo] * (1 - frac) + samples[hi] * frac;
  }
  return out;
}

/**
 * Pure-JS RIFF/WAVE PCM extractor (works even without an initialized AudioContext).
 */
export function extractPcmMonoFromWav(arrayBuf) {
  if (!arrayBuf || arrayBuf.byteLength < 44) {
    throw new Error('Invalid WAV buffer for PCM decode');
  }
  const view = new DataView(arrayBuf);
  const readStr = (off, len) => {
    let s = '';
    for (let i = 0; i < len; i++) s += String.fromCharCode(view.getUint8(off + i));
    return s;
  };
  if (readStr(0, 4) !== 'RIFF' || readStr(8, 4) !== 'WAVE') {
    throw new Error('Not a RIFF/WAVE buffer');
  }

  let audioFormat = 1;
  let numChannels = 1;
  let sampleRate = 24000;
  let bitsPerSample = 16;
  let dataOffset = -1;
  let dataSize = 0;

  let off = 12;
  const totalBytes = view.byteLength;
  while (off + 8 <= totalBytes) {
    const chunkId = readStr(off, 4);
    const chunkSize = view.getUint32(off + 4, true);
    const payloadStart = off + 8;
    if (chunkId === 'fmt ' && payloadStart + 16 <= totalBytes) {
      audioFormat = view.getUint16(payloadStart, true);
      numChannels = Math.max(1, view.getUint16(payloadStart + 2, true));
      sampleRate = view.getUint32(payloadStart + 4, true) || 24000;
      bitsPerSample = view.getUint16(payloadStart + 14, true) || 16;
    } else if (chunkId === 'data') {
      dataOffset = payloadStart;
      dataSize = Math.min(chunkSize, Math.max(0, totalBytes - payloadStart));
      break;
    }
    off = payloadStart + chunkSize + (chunkSize & 1);
  }

  if (dataOffset < 0 || dataSize <= 0) {
    throw new Error('WAV missing data chunk');
  }
  const bytesPerSample = Math.max(1, bitsPerSample >> 3);
  const frameBytes = bytesPerSample * numChannels;
  const frameCount = Math.floor(dataSize / frameBytes);
  if (frameCount <= 0) {
    throw new Error('WAV contains zero audio frames');
  }

  const mono = new Float32Array(frameCount);
  for (let i = 0; i < frameCount; i++) {
    let acc = 0;
    const framePos = dataOffset + i * frameBytes;
    for (let ch = 0; ch < numChannels; ch++) {
      const p = framePos + ch * bytesPerSample;
      if (audioFormat === 3 && bitsPerSample === 32) {
        acc += view.getFloat32(p, true);
      } else if (bitsPerSample === 16) {
        acc += view.getInt16(p, true) / 32768.0;
      } else if (bitsPerSample === 8) {
        acc += (view.getUint8(p) - 128) / 128.0;
      } else {
        throw new Error(`Unsupported WAV PCM format=${audioFormat} bits=${bitsPerSample}`);
      }
    }
    mono[i] = acc / numChannels;
  }

  return { samples: mono, sampleRate, duration: frameCount / sampleRate };
}

/**
 * Pure-JS RIFF/WAVE PCM16 / Float32 decoder fallback for Safari/WebKit when
 * `audioCtx.decodeAudioData()` rejects or returns null on 24kHz WAV buffers.
 */
export function decodePcmWavFallback(arrayBuf, audioCtx) {
  if (!arrayBuf || !audioCtx || arrayBuf.byteLength < 44) {
    throw new Error('Invalid WAV buffer for fallback decode');
  }
  const { samples, sampleRate } = extractPcmMonoFromWav(arrayBuf);
  const targetRate = audioCtx.sampleRate || sampleRate;
  const resampled = resampleFloat32(samples, sampleRate, targetRate);
  const abuf = audioCtx.createBuffer(1, resampled.length, targetRate);
  abuf.copyToChannel(resampled, 0);
  return abuf;
}

export function computeSpliceRampSamples(sampleRate = 24000) {
  const sr = Number(sampleRate) || 24000;
  const twoMs = Math.max(1, Math.round(sr * 0.002));
  return sr === 44100 ? twoMs : Math.min(48, twoMs);
}

export function encodeWavBufferFromInt16(
  chunks,
  sampleRate = 24000,
  { fadeInSamples = 0, fadeOutSamples = 0 } = {},
) {
  let totalSamples = 0;
  for (const c of chunks) totalSamples += c.length;
  const dataBytes = totalSamples * 2;
  const buf = new ArrayBuffer(44 + dataBytes);
  const view = new DataView(buf);
  const writeStr = (off, str) => {
    for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i));
  };

  writeStr(0, 'RIFF');
  view.setUint32(4, 36 + dataBytes, true);
  writeStr(8, 'WAVE');
  writeStr(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, 'data');
  view.setUint32(40, dataBytes, true);

  const halfSamples = Math.floor(totalSamples / 2);
  const rampLimit = sampleRate === 44100 ? computeSpliceRampSamples(sampleRate) : 48;
  const nIn = Math.min(rampLimit, Math.max(0, Math.floor(Number(fadeInSamples) || 0)), halfSamples);
  const nOut = Math.min(rampLimit, Math.max(0, Math.floor(Number(fadeOutSamples) || 0)), halfSamples);
  const fadeOutStart = totalSamples - nOut;

  let off = 44;
  let sampleIdx = 0;
  for (const c of chunks) {
    for (let i = 0; i < c.length; i++, off += 2, sampleIdx += 1) {
      let sample = c[i];
      if (nIn > 0 && sampleIdx < nIn) {
        sample = Math.round(sample * (sampleIdx / nIn));
      }
      if (nOut > 0 && sampleIdx >= fadeOutStart) {
        sample = Math.round(sample * ((totalSamples - 1 - sampleIdx) / nOut));
      }
      if (sample > 32767) sample = 32767;
      else if (sample < -32768) sample = -32768;
      view.setInt16(off, sample, true);
    }
  }
  return buf;
}

export function encodeWavFromInt16(chunks, sampleRate = 24000, opts = {}) {
  const buf = encodeWavBufferFromInt16(chunks, sampleRate, opts);
  return new Blob([buf], { type: 'audio/wav' });
}

function createUtf8StreamDecoder() {
  if (typeof TextDecoder === 'function') {
    return new TextDecoder();
  }
  let carry = [];
  const decodeBytes = (bytes, flush) => {
    const merged = carry.length ? new Uint8Array(carry.length + bytes.length) : bytes;
    if (carry.length) {
      merged.set(carry, 0);
      merged.set(bytes, carry.length);
      carry = [];
    }
    let out = '';
    let i = 0;
    const len = merged.length;
    while (i < len) {
      const b0 = merged[i];
      if (b0 < 0x80) {
        out += String.fromCharCode(b0);
        i += 1;
      } else if ((b0 & 0xe0) === 0xc0) {
        if (i + 1 >= len) {
          if (!flush) {
            carry = Array.from(merged.subarray(i));
            break;
          }
          i += 1;
          continue;
        }
        out += String.fromCharCode(((b0 & 0x1f) << 6) | (merged[i + 1] & 0x3f));
        i += 2;
      } else if ((b0 & 0xf0) === 0xe0) {
        if (i + 2 >= len) {
          if (!flush) {
            carry = Array.from(merged.subarray(i));
            break;
          }
          i += 1;
          continue;
        }
        out += String.fromCharCode(
          ((b0 & 0x0f) << 12) | ((merged[i + 1] & 0x3f) << 6) | (merged[i + 2] & 0x3f),
        );
        i += 3;
      } else if ((b0 & 0xf8) === 0xf0) {
        if (i + 3 >= len) {
          if (!flush) {
            carry = Array.from(merged.subarray(i));
            break;
          }
          i += 1;
          continue;
        }
        const cp =
          ((b0 & 0x07) << 18) |
          ((merged[i + 1] & 0x3f) << 12) |
          ((merged[i + 2] & 0x3f) << 6) |
          (merged[i + 3] & 0x3f);
        out += String.fromCodePoint(cp);
        i += 4;
      } else {
        i += 1;
      }
    }
    return out;
  };
  return {
    decode(chunk, opts = {}) {
      if (chunk === undefined || chunk === null) {
        return decodeBytes(new Uint8Array(0), true);
      }
      if (typeof chunk === 'string') return chunk;
      const bytes =
        chunk instanceof Uint8Array
          ? chunk
          : chunk instanceof ArrayBuffer
            ? new Uint8Array(chunk)
            : new Uint8Array(chunk.buffer, chunk.byteOffset || 0, chunk.byteLength || 0);
      return decodeBytes(bytes, !opts.stream);
    },
  };
}

function buildSilentUnlockWavDataUri() {
  if (typeof btoa !== 'function') return null;
  const nSamples = 240; // 10ms @ 24kHz silent PCM16
  const dataBytes = nSamples * 2;
  const buf = new ArrayBuffer(44 + dataBytes);
  const view = new DataView(buf);
  const writeStr = (off, str) => {
    for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i));
  };
  writeStr(0, 'RIFF');
  view.setUint32(4, 36 + dataBytes, true);
  writeStr(8, 'WAVE');
  writeStr(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, 24000, true);
  view.setUint32(28, 48000, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, 'data');
  view.setUint32(40, dataBytes, true);
  const bytes = new Uint8Array(buf);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return 'data:audio/wav;base64,' + btoa(bin);
}

/**
 * Pure-JS time-domain RMS + zero-crossing formant estimator so native HTML5 `<audio>`
 * playback articulates 5-vowel mouth shapes (`A/I/U/E/O`) even if WebAudio is suspended.
 */
export function estimateWaveformLipSyncFrame(samples, sampleRate, currentTimeSec) {
  if (!samples || !samples.length || !Number.isFinite(currentTimeSec) || currentTimeSec < 0) {
    return { rms: 0, vowels: { A: 0, I: 0, U: 0, E: 0, O: 0 }, sibilant: 0 };
  }
  const sr = Math.max(8000, Number(sampleRate) || 24000);
  const center = Math.floor(currentTimeSec * sr);
  const win = Math.min(1024, Math.max(256, Math.floor(sr * 0.032)));
  const start = Math.max(0, center - (win >> 1));
  const end = Math.min(samples.length, start + win);
  const count = end - start;
  if (count < 32) {
    return { rms: 0, vowels: { A: 0, I: 0, U: 0, E: 0, O: 0 }, sibilant: 0 };
  }

  let sumSq = 0;
  let diffSq = 0;
  let zc = 0;
  let prev = samples[start];
  for (let i = start; i < end; i++) {
    const s = samples[i];
    sumSq += s * s;
    const d = s - prev;
    diffSq += d * d;
    if ((s >= 0 && prev < 0) || (s < 0 && prev >= 0)) zc += 1;
    prev = s;
  }
  const rms = Math.sqrt(sumSq / count);
  if (rms < 1e-4) {
    return { rms: 0, vowels: { A: 0, I: 0, U: 0, E: 0, O: 0 }, sibilant: 0 };
  }

  // Approximate dominant frequency centroid via ZCR and high-frequency energy ratio
  const zcrHz = (zc * sr) / (2 * count);
  const hfRatio = Math.min(2.0, Math.sqrt(diffSq / Math.max(1e-9, sumSq)));
  const sibilant = zcrHz > 2600 ? Math.min(1, (zcrHz - 2600) / 2400) : 0;

  const g = (val, c, w) => {
    const z = (val - c) / w;
    return Math.exp(-0.5 * z * z);
  };
  const vowels = {
    U: g(zcrHz, 420, 220) * (1.15 - 0.35 * Math.min(1, hfRatio)),
    O: g(zcrHz, 720, 280),
    A: g(zcrHz, 1180, 420) * (0.75 + 0.35 * Math.min(1, rms * 5)),
    E: g(zcrHz, 1750, 520),
    I: g(zcrHz, 2450, 750) * (0.7 + 0.4 * Math.min(1, hfRatio)),
  };
  return { rms, vowels, sibilant };
}

function makeAbortError(message = 'Aborted') {
  if (typeof DOMException !== 'undefined') {
    return new DOMException(message, 'AbortError');
  }
  const err = new Error(message);
  err.name = 'AbortError';
  return err;
}

function makeAbortController() {
  if (typeof AbortController === 'function') {
    return new AbortController();
  }
  let listeners = [];
  const fallbackSignal = {
    aborted: false,
    addEventListener(type, fn) {
      if (type === 'abort' && typeof fn === 'function') {
        listeners.push(fn);
      }
    },
    removeEventListener(type, fn) {
      if (type === 'abort') {
        listeners = listeners.filter((item) => item !== fn);
      }
    },
  };
  return {
    signal: fallbackSignal,
    abort() {
      if (fallbackSignal.aborted) return;
      fallbackSignal.aborted = true;
      for (const fn of listeners.slice()) {
        fn();
      }
    },
  };
}

export function makeAutoplayBlockedError(
  message = '浏览器暂停了自动发声，请点击页面右上角「🔊 恢复声音」或「🔊 测音」按钮解锁音频',
) {
  const err = new Error(message);
  err.name = 'AutoplayBlockedError';
  err.code = 'AUTOPLAY_BLOCKED';
  return err;
}

export class MeguminTTSAudioBus {
  constructor({
    replayAudioEl = null,
    lipSyncEngine = null,
    lipSync = null,
    onAudioStateChange = null,
    onStreamProgress = null,
    onLipSyncReady = null,
    onAutoplayBlocked = null,
    initialOutputDriver = 'auto',
    dynamicAudioEnabled = false,
    masterVolume = 1.0,
  } = {}) {
    this.replayAudioEl = replayAudioEl;
    this.lipSyncEngine = lipSyncEngine || lipSync || null;
    this.onAudioStateChange = onAudioStateChange;
    this.onStreamProgress = onStreamProgress;
    this.onLipSyncReady = onLipSyncReady;
    this.onAutoplayBlocked = onAutoplayBlocked;

    this._dynamicAudioEnabled = Boolean(dynamicAudioEnabled);
    const rawInitVol =
      masterVolume === null || masterVolume === undefined || masterVolume === ''
        ? 1.0
        : Number(masterVolume);
    this._masterVolume = Number.isFinite(rawInitVol)
      ? Math.max(0.0, Math.min(1.5, rawInitVol))
      : 1.0;
    this._lastDynamicsTelemetry = null;
    this._activeDynamicsSession = null;
    this._activeEmotionOffsetDb = 0.0;
    this._activeEqProfile = { ...FLAT_EQ_PROFILE };

    this.audioCtx = null;
    this.lipSyncInit = null;
    this._initPromise = null;
    this._ctxVersion = 0;
    this.supportsAudioStartSync = true;
    this.supportsStreamContinuation = true;

    // 'auto': WebAudio low-latency stream + automatic HTML5 <audio> fallback
    // 'html5': Direct native OS HTML5 <audio> media pipeline for all audible output
    this._outputDriver = initialOutputDriver === 'html5' ? 'html5' : 'auto';

    this._unlockWavUri = null;
    this._unlockEl = null;
    this._unlockInFlightEls = typeof WeakSet === 'function' ? new WeakSet() : new Set();
    this._mediaSessionUnlocked = false;
    this._speechAudioPool = null;
    this._speechAudioEl = null;
    this._speechAudioPlaying = false;
    this._activeRelay = null;
    this._relayTempUrls = new Set();
    this._watchdogTimers = new Set();
    this._streamTurnToken = 0;
    this._keepaliveSrc = null;
    this._continuationSession = null;
    this._continuationSeq = 0;

    this._deviceChanged = false;
    this._needsClockCheck = false;
    this._clockProvenLive = false;
    this._gestureEpoch = 0;
    this._lastResumeAttemptEpoch = -1;
    this._envListenersBound = false;

    this._abortCtrl = null;
    this._activeSources = new Set();
    this._html5MirrorSources = new Set();
    this._pcmFollowerTimer = null;
    this._lastDecodedPcmByUrl = new Map();
    this._pendingBlockedBlob = null;
    this._unlockOnly = false;

    this._playbackWaiters = new Set();
    this._audioStartTimers = new Set();
    this._audioEndTimers = new Set();
    this._nextPlayTime = 0;
    this._audibleStartTime = 0;
    this._audibleEndTime = 0;
    this._streamingActive = false;
    this._busy = false;
    this._autoplayBlocked = false;
    this._lastMode = 'idle';
    this._lastWavUrl = null;
    this._lastDialogueWavUrl = null;
    this._ephemeralUrls = new Set();

    this._bindEnvironmentWatchers();

    if (this.replayAudioEl) {
      const notify = () => {
        if (!this._isElemPlaying(this.replayAudioEl) && !this._speechAudioPlaying) {
          this._stopHtml5LipSyncMirror();
        }
        this._emitState();
      };
      this.replayAudioEl.addEventListener('play', () => {
        try {
          this.replayAudioEl.muted = false;
          if (this.replayAudioEl.volume <= 0) this.replayAudioEl.volume = 1.0;
        } catch {}
        this._attachReplayLipSyncIfAvailable();
        this._emitState();
      });
      this.replayAudioEl.addEventListener('playing', notify);
      this.replayAudioEl.addEventListener('pause', notify);
      this.replayAudioEl.addEventListener('ended', notify);
      this.replayAudioEl.addEventListener('error', notify);
    }
  }

  _bindEnvironmentWatchers() {
    if (this._envListenersBound) return;
    this._envListenersBound = true;
    try {
      if (
        typeof navigator !== 'undefined' &&
        navigator.mediaDevices &&
        typeof navigator.mediaDevices.addEventListener === 'function'
      ) {
        navigator.mediaDevices.addEventListener('devicechange', () => {
          this._deviceChanged = true;
          this._needsClockCheck = true;
          this._clockProvenLive = false;
        });
      }
    } catch {}
    try {
      if (typeof document !== 'undefined' && typeof document.addEventListener === 'function') {
        document.addEventListener('visibilitychange', () => {
          if (!document.hidden && !this._hasActivePlayback()) {
            this._needsClockCheck = true;
          }
        });
      }
    } catch {}
  }

  _hasActivePlayback() {
    return Boolean(
      this._activeSources.size > 0 ||
      this._streamingActive ||
      this._speechAudioPlaying ||
      this._continuationSession,
    );
  }

  _hasUnflushedWsola() {
    if (
      this._activeDynamicsSession &&
      typeof this._activeDynamicsSession.hasUnflushedAudio === 'function' &&
      this._activeDynamicsSession.hasUnflushedAudio()
    ) {
      return true;
    }
    if (
      this._continuationSession &&
      this._continuationSession.dynamicsSession &&
      typeof this._continuationSession.dynamicsSession.hasUnflushedAudio === 'function' &&
      this._continuationSession.dynamicsSession.hasUnflushedAudio()
    ) {
      return true;
    }
    return false;
  }

  _syncHardwareSpeakerDynamics(
    emotionOffsetDb = this._activeEmotionOffsetDb,
    { immediate = false, eqProfile = undefined } = {},
  ) {
    if (emotionOffsetDb !== undefined && emotionOffsetDb !== null && Number.isFinite(Number(emotionOffsetDb))) {
      this._activeEmotionOffsetDb = Number(emotionOffsetDb);
    }
    if (eqProfile && typeof eqProfile === 'object') {
      this._activeEqProfile = { ...eqProfile };
    }
    if (this.lipSyncEngine && typeof this.lipSyncEngine.setSpeakerDynamics === 'function') {
      this.lipSyncEngine.setSpeakerDynamics({
        emotionOffsetDb: this._activeEmotionOffsetDb,
        masterVolume: this._masterVolume,
        eqProfile: this._activeEqProfile,
        immediate,
      });
    }
  }

  setOutputDriver(driver) {
    this._outputDriver = driver === 'html5' ? 'html5' : 'auto';
    this._emitState();
    return this._outputDriver;
  }

  getOutputDriver() {
    return this._outputDriver;
  }

  setDynamicAudioEnabled(enabled) {
    this._dynamicAudioEnabled = Boolean(enabled);
    let nextEmoDb = 0.0;
    let nextEqProfile = FLAT_EQ_PROFILE;
    if (
      this._activeDynamicsSession &&
      typeof this._activeDynamicsSession.setDynamicAudioEnabled === 'function'
    ) {
      this._activeDynamicsSession.setDynamicAudioEnabled(this._dynamicAudioEnabled);
      if (typeof this._activeDynamicsSession.getEffectiveEmotionOffsetDb === 'function') {
        nextEmoDb = this._activeDynamicsSession.getEffectiveEmotionOffsetDb();
      }
      if (typeof this._activeDynamicsSession.getEffectiveEqProfile === 'function') {
        nextEqProfile = this._activeDynamicsSession.getEffectiveEqProfile();
      }
    } else if (this._dynamicAudioEnabled) {
      nextEmoDb = this._activeEmotionOffsetDb;
      nextEqProfile = this._activeEqProfile;
    }
    this._syncHardwareSpeakerDynamics(nextEmoDb, { immediate: false, eqProfile: nextEqProfile });
    this._emitState();
    return this._dynamicAudioEnabled;
  }

  getDynamicAudioEnabled() {
    return this._dynamicAudioEnabled;
  }

  setMasterVolume(multiplier) {
    if (multiplier === null || multiplier === undefined || multiplier === '') {
      return this._masterVolume;
    }
    const v = Number(multiplier);
    if (!Number.isFinite(v)) return this._masterVolume;
    const clamped = Math.max(0.0, Math.min(1.5, v));
    this._masterVolume = clamped;
    if (
      this._activeDynamicsSession &&
      typeof this._activeDynamicsSession.setMasterVolume === 'function'
    ) {
      this._activeDynamicsSession.setMasterVolume(clamped);
    }
    if (this.lipSyncEngine && typeof this.lipSyncEngine.setSpeakerDynamics === 'function') {
      this.lipSyncEngine.setSpeakerDynamics({ masterVolume: clamped, immediate: false });
    }
    this._emitState();
    return this._masterVolume;
  }

  getMasterVolume() {
    return this._masterVolume;
  }

  getAudioDynamicsState() {
    return buildAudioDynamicsStateSnapshot({
      dynamicAudioEnabled: this._dynamicAudioEnabled,
      masterVolume: this._masterVolume,
      lastTelemetry: this._lastDynamicsTelemetry,
    });
  }

  _resolveSegmentDynamicsOpts(
    payload = null,
    opts = {},
    { defaultEnableTimeStretch = true } = {},
  ) {
    const ad =
      opts && opts.audioDynamics && typeof opts.audioDynamics === 'object'
        ? opts.audioDynamics
        : null;

    const hasDynOverride = Boolean(
      (ad && typeof ad.dynamicAudioEnabled === 'boolean') ||
      typeof opts?.dynamicAudioEnabled === 'boolean',
    );
    const dynamicAudioEnabled = hasDynOverride
      ? Boolean(
          ad && typeof ad.dynamicAudioEnabled === 'boolean'
            ? ad.dynamicAudioEnabled
            : opts.dynamicAudioEnabled,
        )
      : this._dynamicAudioEnabled;

    const rawVol =
      ad && ad.masterVolume !== undefined && ad.masterVolume !== null && ad.masterVolume !== ''
        ? Number(ad.masterVolume)
        : (opts?.masterVolume !== undefined && opts?.masterVolume !== null && opts?.masterVolume !== ''
            ? Number(opts.masterVolume)
            : this._masterVolume);
    const masterVolume = Number.isFinite(rawVol)
      ? Math.max(0.0, Math.min(1.5, rawVol))
      : this._masterVolume;

    const mode =
      (ad && typeof ad.mode === 'string' && ad.mode) ||
      (typeof opts?.mode === 'string' && opts.mode) ||
      (opts?.isDialogue || ad ? 'dialogue' : 'direct');

    const emotion =
      (ad && ad.emotion) || opts?.emotion || (payload && payload.emotion) || 'neutral';
    const intensity =
      (ad && ad.intensity) || opts?.intensity || (payload && payload.intensity) || 'mid';
    const flavor =
      (ad && ad.flavor) || opts?.flavor || (payload && payload.flavor) || 'default';

    const rawTemp = Number(ad?.temperature ?? payload?.temperature);
    const rawTopP = Number(ad?.topP ?? payload?.top_p);
    const temperature = Number.isFinite(rawTemp) ? rawTemp : 0.7;
    const topP = Number.isFinite(rawTopP) ? rawTopP : 0.85;

    const rawTempo = Number(ad?.tempo ?? opts?.tempo);
    const hasNonUnitTempo = Number.isFinite(rawTempo) && Math.abs(rawTempo - 1.0) >= 0.01;
    const enableTimeStretch =
      ad && typeof ad.enableTimeStretch === 'boolean'
        ? ad.enableTimeStretch
        : (typeof opts?.enableTimeStretch === 'boolean'
            ? opts.enableTimeStretch
            : (hasNonUnitTempo ? true : Boolean(defaultEnableTimeStretch)));

    return {
      dynamicAudioEnabled,
      masterVolume,
      mode: String(mode).trim().toLowerCase() || 'dialogue',
      emotion: String(emotion).trim().toLowerCase() || 'neutral',
      intensity: String(intensity).trim().toLowerCase() || 'mid',
      flavor: String(flavor).trim().toLowerCase() || 'default',
      temperature,
      topP,
      enableTimeStretch,
      isPassthrough: !dynamicAudioEnabled && Math.abs(masterVolume - 1.0) < 1e-6,
    };
  }

  _stopHtml5MirrorSources() {
    for (const src of Array.from(this._html5MirrorSources)) {
      try {
        src.onended = null;
        src.stop();
        src.disconnect();
      } catch {}
    }
    this._html5MirrorSources.clear();
  }

  hasPendingBlockedAudio() {
    return Boolean(this._pendingBlockedBlob);
  }

  getOutputLatencySec() {
    if (
      this.lipSyncEngine &&
      typeof this.lipSyncEngine.getEstimatedAcousticLatencySec === 'function'
    ) {
      return this.lipSyncEngine.getEstimatedAcousticLatencySec();
    }
    const ctx = this.audioCtx;
    if (!ctx) return 0.060;
    const out = Number(ctx.outputLatency);
    if (!Number.isFinite(out) || out < 0.035) {
      return 0.060;
    }
    const base = Number.isFinite(ctx.baseLatency) && ctx.baseLatency > 0 ? ctx.baseLatency : 0;
    return Math.max(0, Math.min(1.0, base + out));
  }

  async _resumeAudioContextIfNeeded(timeoutMs = 280) {
    const ctx = this.audioCtx;
    if (!ctx || this._outputDriver === 'html5') return false;
    if (ctx.state !== 'suspended' && ctx.state !== 'interrupted') {
      return ctx.state === 'running';
    }
    if (typeof ctx.resume !== 'function') {
      return false;
    }
    let timerId = null;
    try {
      await Promise.race([
        Promise.resolve(ctx.resume()).catch(() => {}),
        new Promise((resolve) => {
          if (typeof setTimeout === 'function') {
            timerId = setTimeout(resolve, timeoutMs);
          } else {
            resolve();
          }
        }),
      ]);
    } finally {
      if (timerId !== null && typeof clearTimeout === 'function') {
        clearTimeout(timerId);
      }
    }
    this._autoplayBlocked = !this.audioCtx || this.audioCtx.state !== 'running';
    return Boolean(this.audioCtx && this.audioCtx.state === 'running');
  }

  async _buildHttpError(resp) {
    let errMsg = `HTTP ${resp.status}`;
    let body = null;
    try {
      if (typeof resp.json === 'function') {
        const j = await resp.json();
        if (j && typeof j === 'object') {
          body = j;
          if (j.error) errMsg = j.error;
        }
      }
    } catch {}
    const err = new Error(errMsg);
    err.status = resp.status;
    err.httpStatus = resp.status;
    if (body) {
      err.body = body;
      err.payload = body;
      const errCode = body.error_code || body.code || null;
      if (errCode) {
        err.code = errCode;
        err.error_code = errCode;
      }
      if ('reason' in body) {
        err.reason = body.reason;
      }
      if ('preempted_by_other' in body) {
        err.preempted_by_other = Boolean(body.preempted_by_other);
        err.preemptedByOther = Boolean(body.preempted_by_other);
      }
      if ('owner_client_id' in body) {
        err.owner_client_id = body.owner_client_id;
      } else if (body.audio_lease && 'owner_client_id' in body.audio_lease) {
        err.owner_client_id = body.audio_lease.owner_client_id;
      }
      if ('lease_epoch' in body) {
        err.lease_epoch = body.lease_epoch;
      } else if (body.audio_lease && 'lease_epoch' in body.audio_lease) {
        err.lease_epoch = body.audio_lease.lease_epoch;
      }
      if (body.audio_lease && typeof body.audio_lease === 'object') {
        err.audio_lease = body.audio_lease;
      }
    }
    return err;
  }

  _scheduleDeadlineTimer(delayMs, onFire) {
    if (typeof setTimeout !== 'function') {
      return { cancel() {} };
    }
    const ms = Math.max(0, Math.round(Number(delayMs) || 0));
    const deadline = nowClockMs() + ms;
    let cancelled = false;
    let tid = null;
    const step = () => {
      tid = null;
      if (cancelled) return;
      const remain = deadline - nowClockMs();
      if (remain <= 2) {
        cancelled = true;
        onFire();
        return;
      }
      tid = setTimeout(step, Math.min(200, Math.ceil(remain)));
    };
    tid = setTimeout(step, Math.min(200, ms));
    return {
      cancel() {
        if (cancelled) return;
        cancelled = true;
        if (tid !== null && typeof clearTimeout === 'function') {
          try {
            clearTimeout(tid);
          } catch {}
          tid = null;
        }
      },
    };
  }

  _withIdleTimeout(promise, timeoutMs = TTS_CHUNK_IDLE_TIMEOUT_MS, onTimeout = null) {
    const ms = Number(timeoutMs);
    if (!Number.isFinite(ms) || ms <= 0 || typeof setTimeout !== 'function') {
      return promise;
    }
    let handle = null;
    const timeoutPromise = new Promise((_, reject) => {
      handle = this._scheduleDeadlineTimer(ms, () => {
        handle = null;
        try {
          if (typeof onTimeout === 'function') onTimeout();
        } catch {}
        const err = new Error(`TTS 合成响应超时（${Math.max(1, Math.round(ms / 1000))}s 无数据）`);
        err.name = 'TimeoutError';
        err.code = 'TTS_IDLE_TIMEOUT';
        err.timeoutMs = ms;
        reject(err);
      });
    });
    return Promise.race([promise, timeoutPromise]).finally(() => {
      if (handle) {
        handle.cancel();
        handle = null;
      }
    });
  }

  _getAudioContextCtor() {
    const g = typeof window !== 'undefined' ? window : globalThis;
    return g.AudioContext || g.webkitAudioContext || null;
  }

  _createFreshAudioContext() {
    const AudioCtxCtor = this._getAudioContextCtor();
    if (!AudioCtxCtor) return null;

    let ctx = null;
    try {
      // Request 48kHz explicitly to avoid 88.2k/96k/192kHz WASM worklet overflow and resampling quirks
      ctx = new AudioCtxCtor({ sampleRate: 48000, latencyHint: 'interactive' });
    } catch {
      ctx = new AudioCtxCtor();
    }

    this._ctxVersion += 1;
    this._nextPlayTime = 0;
    this._audibleStartTime = 0;
    this._audibleEndTime = 0;
    this._deviceChanged = false;
    // Enable strict zero-advance clock check once on fresh start (cleared permanently once clock advances)
    this._needsClockCheck = true;
    this._clockProvenLive = false;
    this._lastResumeAttemptEpoch = -1;

    if (ctx && typeof ctx.addEventListener === 'function') {
      const myVer = this._ctxVersion;
      ctx.addEventListener('statechange', () => {
        if (this._ctxVersion !== myVer) return;
        this._autoplayBlocked = !this.audioCtx || this.audioCtx.state !== 'running';
        if (this.audioCtx && this.audioCtx.state === 'interrupted') {
          this._needsClockCheck = true;
          this._clockProvenLive = false;
        }
        this._emitState();
      });
    }
    return ctx;
  }

  _teardownCurrentAudioContext() {
    this.stopThinkingKeepalive();
    this._clearWatchdogTimers();
    this._clearAudioStartTimers();
    this._clearAudioEndTimers();
    this._continuationSession = null;
    this._streamingActive = false;
    this._activeDynamicsSession = null;
    this._clockProvenLive = false;

    // CRITICAL (R03 / B1): Wake all pending playback waiters BEFORE nulling src.onended
    // and tearing down AudioContext so waitForPlaybackEnd / playDecodedBuffer never deadlock!
    this._wakePlaybackWaiters('stop');

    for (const src of Array.from(this._activeSources)) {
      try {
        src.onended = null;
        src.stop();
        src.disconnect();
      } catch {}
    }
    this._activeSources.clear();
    this._stopHtml5LipSyncMirror();

    if (this.lipSyncEngine && typeof this.lipSyncEngine.teardown === 'function') {
      this.lipSyncEngine.teardown();
    }
    if (this.audioCtx) {
      const old = this.audioCtx;
      this.audioCtx = null;
      if (old.state !== 'closed' && typeof old.close === 'function') {
        try {
          Promise.resolve(old.close()).catch(() => {});
        } catch {}
      }
    }
    this._initPromise = null;
    this.lipSyncInit = null;
    this._nextPlayTime = 0;
    this._audibleStartTime = 0;
    this._audibleEndTime = 0;
  }

  _releaseAudioElementSrc(el) {
    if (!el) return;
    try {
      el.pause();
      el.currentTime = 0;
    } catch {}
    try {
      if (typeof el.removeAttribute === 'function') {
        el.removeAttribute('src');
      } else {
        el.src = '';
      }
      if (typeof el.load === 'function') {
        el.load();
      }
    } catch {}
  }

  _ensureSpeechAudioPool() {
    if (this._speechAudioPool && this._speechAudioPool.length === 2) {
      return this._speechAudioPool;
    }
    if (typeof Audio !== 'function') return null;
    const elA = this._speechAudioEl || new Audio();
    const elB = new Audio();
    for (const el of [elA, elB]) {
      el.preload = 'auto';
      el.playsInline = true;
    }
    this._speechAudioEl = elA;
    this._speechAudioPool = [elA, elB];
    return this._speechAudioPool;
  }

  _ensureSpeechAudioEl() {
    const pool = this._ensureSpeechAudioPool();
    return pool ? pool[0] : null;
  }

  _isAnySpeechPoolPlaying() {
    if (this._speechAudioPool) {
      for (const el of this._speechAudioPool) {
        if (this._isElemPlaying(el)) return true;
      }
    }
    return this._isElemPlaying(this._speechAudioEl);
  }

  _unlockHtml5MediaSession() {
    if (typeof Audio !== 'function') return;
    try {
      if (!this._unlockWavUri) {
        this._unlockWavUri = buildSilentUnlockWavDataUri();
      }
      if (!this._unlockWavUri) return;
      if (!this._unlockEl) {
        this._unlockEl = new Audio(this._unlockWavUri);
        this._unlockEl.preload = 'auto';
        this._unlockEl.playsInline = true;
        this._unlockEl.volume = 0.01;
      }
      if (!this._mediaSessionUnlocked || (this.audioCtx && this.audioCtx.state !== 'running')) {
        this._unlockEl.currentTime = 0;
        const p = this._unlockEl.play();
        if (p && typeof p.then === 'function') {
          p.then(() => {
            this._mediaSessionUnlocked = true;
          }).catch(() => {});
        }
      }
      // Re-warm ALL idle elements in `[elA, elB]` on EVERY user gesture (R04 / B2) so Safari/WebKit
      // never falls back to a one-shot stale unlocked state after prior relay src release.
      // Guard in-flight unlocks so back-to-back unlockAudio() + ensureAudioReady() never abort each other.
      const pool = this._ensureSpeechAudioPool();
      if (pool && !this._speechAudioPlaying && !this._activeRelay) {
        const unlockUri = this._unlockWavUri;
        for (const speechEl of pool) {
          if (
            !speechEl ||
            this._isElemPlaying(speechEl) ||
            this._unlockInFlightEls.has(speechEl)
          ) {
            continue;
          }
          this._unlockInFlightEls.add(speechEl);
          speechEl.src = unlockUri;
          speechEl.volume = 0.01;
          const cleanupUnlock = () => {
            this._unlockInFlightEls.delete(speechEl);
            if (!this._speechAudioPlaying && !this._activeRelay && speechEl.src === unlockUri) {
              this._releaseAudioElementSrc(speechEl);
              try {
                speechEl.volume = 1.0;
              } catch {}
            }
          };
          const sp = speechEl.play();
          if (sp && typeof sp.then === 'function') {
            sp.then(cleanupUnlock, cleanupUnlock);
          } else {
            this._unlockInFlightEls.delete(speechEl);
          }
        }
      }
    } catch {}
  }

  /**
   * Synchronously create/resume AudioContext AND unlock native HTML5 Media Session inside a
   * user-gesture call stack (`click`, `pointerup`, `touchend`, valid `keydown`).
   */
  unlockAudio({ allowCreate = true } = {}) {
    if (allowCreate) {
      this._gestureEpoch += 1;
      this._unlockHtml5MediaSession();
    }

    const AudioCtxCtor = this._getAudioContextCtor();
    if (!AudioCtxCtor) return null;

    if (this.audioCtx && this.audioCtx.state === 'closed') {
      this._teardownCurrentAudioContext();
    }

    if (!this.audioCtx) {
      if (!allowCreate) return null;
      this.audioCtx = this._createFreshAudioContext();
    }

    if (this.audioCtx && this.audioCtx.state !== 'running' && typeof this.audioCtx.resume === 'function') {
      try {
        Promise.resolve(this.audioCtx.resume()).catch(() => {});
      } catch {}
    }

    if (this.audioCtx) {
      try {
        const sr = this.audioCtx.sampleRate || 48000;
        const silentBuf = this.audioCtx.createBuffer(1, 1, sr);
        const silentSrc = this.audioCtx.createBufferSource();
        silentSrc.buffer = silentBuf;
        silentSrc.connect(this.audioCtx.destination);
        silentSrc.start(0);
      } catch {}
    }
    return this.audioCtx;
  }

  /**
   * Keep CoreAudio HAL active during 4-10s `/api/chat` LLM waits so Safari/macOS App Nap
   * does not suspend `AudioContext` before Segment 0 arrives.
   */
  startThinkingKeepalive() {
    this.stopThinkingKeepalive();
    if (!this.audioCtx || typeof this.audioCtx.createBuffer !== 'function') return;
    try {
      const sr = this.audioCtx.sampleRate || 48000;
      const silentBuf = this.audioCtx.createBuffer(1, Math.max(128, Math.floor(sr * 0.2)), sr);
      const src = this.audioCtx.createBufferSource();
      src.buffer = silentBuf;
      src.loop = true;
      src.connect(this.audioCtx.destination);
      src.start(0);
      this._keepaliveSrc = src;
    } catch {}
  }

  stopThinkingKeepalive() {
    if (this._keepaliveSrc) {
      try {
        this._keepaliveSrc.stop();
        this._keepaliveSrc.disconnect();
      } catch {}
      this._keepaliveSrc = null;
    }
  }

  /**
   * Detects zombie AudioContexts (`closed`, `interrupted`, `>48kHz`, or `state === 'running'`
   * with a frozen `currentTime` clock after sleep / Bluetooth device change) and rebuilds
   * ONLY when idle (strictly forbidden while playback/streaming is active — R03 / B1).
   */
  async _verifyAndHealAudioContext() {
    if (!this.audioCtx) return false;
    if (this._hasActivePlayback()) {
      return Boolean(this.audioCtx && this.audioCtx.state === 'running');
    }

    const badState = this.audioCtx.state === 'closed' || this.audioCtx.state === 'interrupted';
    const badRate = Number(this.audioCtx.sampleRate) > 48000;

    if (badState || badRate || this._deviceChanged) {
      this._teardownCurrentAudioContext();
      this.audioCtx = this._createFreshAudioContext();
    }

    if (this.audioCtx && this.audioCtx.state !== 'running' && typeof this.audioCtx.resume === 'function') {
      const shouldAwaitResume =
        this._outputDriver !== 'html5' && this._lastResumeAttemptEpoch !== this._gestureEpoch;
      this._lastResumeAttemptEpoch = this._gestureEpoch;
      if (shouldAwaitResume) {
        let timerId = null;
        try {
          await Promise.race([
            Promise.resolve(this.audioCtx.resume()).catch(() => {}),
            new Promise((resolve) => {
              if (typeof setTimeout === 'function') {
                timerId = setTimeout(resolve, 280);
              } else {
                resolve();
              }
            }),
          ]);
        } finally {
          if (timerId !== null && typeof clearTimeout === 'function') clearTimeout(timerId);
        }
      } else {
        try {
          Promise.resolve(this.audioCtx.resume()).catch(() => {});
        } catch {}
      }
    }

    // Idle hardware clock heartbeat check when waking from interrupted/idle or device switch
    if (
      !this._hasActivePlayback() &&
      this._outputDriver !== 'html5' &&
      this.audioCtx &&
      this.audioCtx.state === 'running' &&
      this._needsClockCheck &&
      typeof setTimeout === 'function'
    ) {
      const t0 = Number(this.audioCtx.currentTime) || 0;
      await new Promise((resolve) => setTimeout(resolve, 36));
      if (this._hasActivePlayback()) {
        return Boolean(this.audioCtx && this.audioCtx.state === 'running');
      }
      const t1 = this.audioCtx ? Number(this.audioCtx.currentTime) || 0 : 0;
      if (this.audioCtx && this.audioCtx.state === 'running' && t1 > t0) {
        this._clockProvenLive = true;
        this._needsClockCheck = false;
      } else if (this.audioCtx && this.audioCtx.state === 'running' && t1 <= t0) {
        // CoreAudio HAL clock is frozen! Rebuild fresh AudioContext on current default device.
        this._teardownCurrentAudioContext();
        this.audioCtx = this._createFreshAudioContext();
        if (this.audioCtx && this.audioCtx.state !== 'running' && typeof this.audioCtx.resume === 'function') {
          let tid = null;
          try {
            await Promise.race([
              Promise.resolve(this.audioCtx.resume()).catch(() => {}),
              new Promise((r) => {
                tid = setTimeout(r, 500);
              }),
            ]);
          } finally {
            if (tid !== null) clearTimeout(tid);
          }
        }
      }
    }

    return Boolean(this.audioCtx && this.audioCtx.state === 'running');
  }

  async ensureAudioReady() {
    // CRITICAL (R03 / B1): Never touch or rebuild AudioContext while active playback/streaming runs.
    if (this._hasActivePlayback()) {
      if (this._initPromise) {
        await this._initPromise.catch(() => {});
      }
      this._autoplayBlocked = !this.audioCtx || this.audioCtx.state !== 'running';
      return {
        audioCtx: this.audioCtx,
        lipSyncInit: this.lipSyncInit,
        autoplayBlocked: this._autoplayBlocked,
      };
    }

    const AudioCtxCtor = this._getAudioContextCtor();
    if (!AudioCtxCtor && this._outputDriver !== 'html5') {
      throw new Error('当前浏览器不支持 Web Audio API');
    }

    if (AudioCtxCtor) {
      this.unlockAudio({ allowCreate: true });
      await this._verifyAndHealAudioContext();
    }

    this._autoplayBlocked = !this.audioCtx || this.audioCtx.state !== 'running';

    if (this.audioCtx && !this._initPromise) {
      const targetCtx = this.audioCtx;
      this._initPromise = (async () => {
        let initRes = { activeEngine: 'fft', wlipsyncReady: false, error: null };
        if (this.lipSyncEngine && typeof this.lipSyncEngine.init === 'function') {
          try {
            initRes = await this.lipSyncEngine.init(targetCtx);
          } catch (err) {
            initRes = {
              activeEngine: 'fft',
              wlipsyncReady: false,
              error: err instanceof Error ? err.message : String(err),
            };
          }
        }
        if (this.lipSyncEngine && typeof this.lipSyncEngine.setOutputGain === 'function') {
          this.lipSyncEngine.setOutputGain(1.0);
        }
        this._syncHardwareSpeakerDynamics(this._activeEmotionOffsetDb, { immediate: true });
        this.lipSyncInit = initRes;

        if (typeof this.onLipSyncReady === 'function') {
          this.onLipSyncReady(initRes);
        }
        this._emitState();
        return initRes;
      })();
    }

    if (this._initPromise) {
      await this._initPromise;
    }
    if (this.lipSyncEngine && typeof this.lipSyncEngine.setOutputGain === 'function') {
      this.lipSyncEngine.setOutputGain(1.0);
    }
    this._syncHardwareSpeakerDynamics(this._activeEmotionOffsetDb, { immediate: true });
    this._autoplayBlocked = !this.audioCtx || this.audioCtx.state !== 'running';
    return {
      audioCtx: this.audioCtx,
      lipSyncInit: this.lipSyncInit,
      autoplayBlocked: this._autoplayBlocked,
    };
  }

  _getBusNode() {
    if (this.lipSyncEngine) {
      if (typeof this.lipSyncEngine.getVoiceSourceBus === 'function') {
        const vBus = this.lipSyncEngine.getVoiceSourceBus();
        if (vBus) return vBus;
      }
      if (typeof this.lipSyncEngine.getInputNode === 'function') {
        const inp = this.lipSyncEngine.getInputNode();
        if (inp) return inp;
      }
    }
    return this.audioCtx ? this.audioCtx.destination : null;
  }

  _emitState() {
    if (typeof this.onAudioStateChange === 'function') {
      this.onAudioStateChange(this.getAudioState());
    }
  }

  _isElemPlaying(el = this.replayAudioEl) {
    return Boolean(el && !el.paused && !el.ended && el.readyState >= 2);
  }

  _cachePcmForUrl(url, pcmInfo) {
    if (!url || !pcmInfo) return;
    this._lastDecodedPcmByUrl.set(url, pcmInfo);
    if (this._lastDecodedPcmByUrl.size > 16) {
      const oldest = this._lastDecodedPcmByUrl.keys().next().value;
      this._lastDecodedPcmByUrl.delete(oldest);
    }
  }

  _stopHtml5LipSyncMirror() {
    if (this._pcmFollowerTimer !== null && typeof clearInterval === 'function') {
      clearInterval(this._pcmFollowerTimer);
      this._pcmFollowerTimer = null;
    }
    // Strictly isolated to `_html5MirrorSources` — NEVER touches active WebAudio sources (R06 / B4).
    this._stopHtml5MirrorSources();
    if (this.lipSyncEngine && typeof this.lipSyncEngine.setExternalFrame === 'function') {
      this.lipSyncEngine.setExternalFrame(null);
    }
  }

  /**
   * Drives full Live2D mouth lip-sync while an un-hijacked native `<audio>` element plays
   * directly through the OS media speaker pipeline (zero double audio, zero netSyncDelayNode delay!).
   */
  _startHtml5LipSyncMirror(audioEl, pcmInfo, audioBuffer = null) {
    this._stopHtml5LipSyncMirror();
    if (!audioEl || !this.lipSyncEngine) return;

    // 1. If AudioContext is running and its hardware clock is healthy, feed ZERO-DELAY analysis
    //    input (bypassing `netSyncDelayNode` completely per R08 / B6) with a native-rate AudioBuffer
    //    isolated in `_html5MirrorSources`. Skip when `_needsClockCheck` marks an unverified/frozen clock.
    const hasZeroDelayAttach =
      typeof this.lipSyncEngine.connectZeroDelayAnalysisSource === 'function' ||
      typeof this.lipSyncEngine.getZeroDelayAnalysisNode === 'function';
    if (!this._needsClockCheck && this.audioCtx && this.audioCtx.state === 'running' && hasZeroDelayAttach) {
      try {
        let abuf = audioBuffer && !audioBuffer._pcmFallbackOnly ? audioBuffer : null;
        if (!abuf && pcmInfo && pcmInfo.samples && pcmInfo.samples.length > 0 && typeof this.audioCtx.createBuffer === 'function') {
          const nativeSr = Math.max(8000, Number(pcmInfo.sampleRate) || 24000);
          abuf = this.audioCtx.createBuffer(1, pcmInfo.samples.length, nativeSr);
          abuf.copyToChannel(pcmInfo.samples, 0);
        }
        if (abuf) {
          const src = this.audioCtx.createBufferSource();
          src.buffer = abuf;
          let attached = false;
          if (typeof this.lipSyncEngine.connectZeroDelayAnalysisSource === 'function') {
            attached = Boolean(this.lipSyncEngine.connectZeroDelayAnalysisSource(src));
          } else {
            const zdNode = this.lipSyncEngine.getZeroDelayAnalysisNode();
            if (zdNode) {
              src.connect(zdNode);
              attached = true;
            }
          }
          if (attached) {
            const offset = Math.max(0, Math.min(abuf.duration - 0.01, Number(audioEl.currentTime) || 0));
            src.start(0, offset);
            this._html5MirrorSources.add(src);
            src.onended = () => {
              this._html5MirrorSources.delete(src);
              try {
                src.disconnect();
              } catch {}
            };
            return;
          }
          try {
            src.disconnect();
          } catch {}
        }
      } catch {}
    }

    // 2. Pure-JS PCM waveform vowel follower (works even when AudioContext is completely suspended!)
    //    Sample exact currentTime (zero future lookahead) to prevent premature mouth opening.
    if (
      pcmInfo &&
      pcmInfo.samples &&
      typeof this.lipSyncEngine.setExternalFrame === 'function' &&
      typeof setInterval === 'function'
    ) {
      const tick = () => {
        if (!audioEl || audioEl.paused || audioEl.ended) {
          this._stopHtml5LipSyncMirror();
          return;
        }
        const frame = estimateWaveformLipSyncFrame(
          pcmInfo.samples,
          pcmInfo.sampleRate,
          Math.max(0, Number(audioEl.currentTime) || 0),
        );
        this.lipSyncEngine.setExternalFrame(frame);
      };
      tick();
      this._pcmFollowerTimer = setInterval(tick, 24);
    }
  }

  _attachReplayLipSyncIfAvailable() {
    if (!this.replayAudioEl || !this.replayAudioEl.src) return;
    const cached = this._lastDecodedPcmByUrl.get(this.replayAudioEl.src);
    if (cached) {
      this._startHtml5LipSyncMirror(this.replayAudioEl, cached.pcmInfo, cached.audioBuffer || null);
    }
  }

  /**
   * Plays a WAV Blob directly through native OS `HTMLAudioElement` (`CoreMedia`) with full
   * lip-sync and clean AbortSignal cancellation. Used both when `outputDriver === 'html5'`
   * and as automatic fail-safe fallback whenever WebAudio `AudioContext` is blocked/stalled.
   */
  async _playWavBlobViaHtml5(
    wavBlob,
    {
      signal = null,
      ephemeralAudio = false,
      onAudioStart = null,
      pcmInfo = null,
      audioBuffer = null,
      useReplayEl = false,
      existingUrl = null,
      waitForEnded = true,
    } = {},
  ) {
    if (signal?.aborted) return { aborted: true };
    this._stopActiveRelay();
    const el = useReplayEl && this.replayAudioEl ? this.replayAudioEl : this._ensureSpeechAudioEl();
    if (!el) {
      throw makeAutoplayBlockedError('当前运行环境不支持 HTML5 Audio 播放');
    }

    let resolvedPcm = pcmInfo;
    if (!resolvedPcm && wavBlob && typeof wavBlob.arrayBuffer === 'function') {
      try {
        const arr = await wavBlob.arrayBuffer();
        resolvedPcm = extractPcmMonoFromWav(arr);
      } catch {}
    }
    if (signal?.aborted) return { aborted: true };

    const wavUrl = existingUrl || URL.createObjectURL(wavBlob);
    // L3 playback is scoped to this turn. Never promote its audio into
    // the unscoped replay element, download link or recovery cache.
    if (!existingUrl && !ephemeralAudio) {
      if (!useReplayEl) {
        this._revokeLastDialogueWavUrl();
        this._lastDialogueWavUrl = wavUrl;
      } else {
        this._ephemeralUrls.add(wavUrl);
      }
      this._lastWavUrl = wavUrl;
    }
    if (!ephemeralAudio) this._cachePcmForUrl(wavUrl, { pcmInfo: resolvedPcm, audioBuffer });

    if (!ephemeralAudio && !useReplayEl && this.replayAudioEl) {
      this.replayAudioEl.src = wavUrl;
    }

    el.pause();
    el.muted = false;
    el.volume = 1.0;
    el.src = wavUrl;
    el.currentTime = 0;

    return new Promise((resolve, reject) => {
      let settled = false;
      let callerResolved = false;
      let startedNotified = false;

      const resolveCallerOnce = (val) => {
        if (callerResolved) return;
        callerResolved = true;
        resolve(val);
      };

      const finish = (aborted = false, err = null) => {
        if (settled) return;
        settled = true;
        this._speechAudioPlaying = false;
        this._stopHtml5LipSyncMirror();
        this._playbackWaiters.delete(onWaiterWake);
        el.removeEventListener('playing', onPlaying);
        el.removeEventListener('ended', onEnded);
        el.removeEventListener('error', onError);
        if (signal) signal.removeEventListener('abort', onAbort);
        if (!useReplayEl) {
          this._releaseAudioElementSrc(el);
        } else if (aborted) {
          try {
            el.pause();
          } catch {}
        }
        if (ephemeralAudio && !existingUrl) this._revokeRelayTempUrl(wavUrl);
        this._emitState();
        if (!aborted && !err) {
          this._wakePlaybackWaiters('idle');
        }
        if (err && !callerResolved) {
          callerResolved = true;
          reject(err);
        } else {
          resolveCallerOnce({ aborted, url: wavUrl });
        }
      };

      const notifyStart = () => {
        if (startedNotified || settled || signal?.aborted) return;
        startedNotified = true;
        this._speechAudioPlaying = true;
        this._pendingBlockedBlob = null;
        this._startHtml5LipSyncMirror(el, resolvedPcm, audioBuffer);
        if (typeof onAudioStart === 'function') {
          try {
            onAudioStart({ audibleDelayMs: 0, driver: 'html5' });
          } catch {}
        }
        this._emitState();
        if (!waitForEnded) {
          resolveCallerOnce({ aborted: false, url: wavUrl });
        }
      };

      const onPlaying = () => notifyStart();
      const onEnded = () => finish(false);
      const onError = () => finish(false, new Error('HTML5 音频解码或输出失败'));
      const onAbort = () => finish(true);
      const onWaiterWake = (reason) => {
        if (reason === 'stop') finish(true);
      };

      el.addEventListener('playing', onPlaying);
      el.addEventListener('ended', onEnded);
      el.addEventListener('error', onError);
      this._playbackWaiters.add(onWaiterWake);

      if (signal) {
        if (signal.aborted) {
          finish(true);
          return;
        }
        signal.addEventListener('abort', onAbort, { once: true });
      }

      Promise.resolve(el.play())
        .then(() => {
          notifyStart();
        })
        .catch((playErr) => {
          if (signal?.aborted || settled) {
            finish(true);
            return;
          }
          if (playErr && (playErr.name === 'NotAllowedError' || playErr.name === 'AutoplayBlockedError')) {
            this._unlockOnly = ephemeralAudio;
            if (!ephemeralAudio) this._pendingBlockedBlob = wavBlob;
            this._autoplayBlocked = true;
            if (typeof this.onAutoplayBlocked === 'function') {
              try {
                this.onAutoplayBlocked({ url: wavUrl });
              } catch {}
            }
            finish(false, makeAutoplayBlockedError());
          } else {
            finish(false, playErr instanceof Error ? playErr : new Error(String(playErr)));
          }
        });
    });
  }

  /**
   * One-click user-gesture recovery: unlocks audio and immediately replays the blocked utterance.
   */
  async retryBlockedAudio() {
    this.unlockAudio({ allowCreate: true });
    await this.ensureAudioReady().catch(() => {});
    if (this._unlockOnly) {
      this._unlockOnly = false;
      return { ok: true, unlockedOnly: true };
    }
    const blob = this._pendingBlockedBlob;
    this._pendingBlockedBlob = null;
    if (blob) {
      return this._playWavBlobViaHtml5(blob, { useReplayEl: true });
    }
    if (this.replayAudioEl && this.replayAudioEl.src) {
      this.replayAudioEl.muted = false;
      this.replayAudioEl.volume = 1.0;
      this.replayAudioEl.currentTime = 0;
      await this.replayAudioEl.play();
      this._attachReplayLipSyncIfAvailable();
      this._emitState();
      return { ok: true, replayedLast: true };
    }
    return this.playTestTone();
  }

  _wakePlaybackWaiters(reason = 'stop') {
    if (this._playbackWaiters.size === 0) return;
    const waiters = Array.from(this._playbackWaiters);
    if (reason === 'stop') {
      this._playbackWaiters.clear();
    }
    for (const wake of waiters) {
      try {
        wake(reason);
      } catch {}
    }
  }

  _revokeLastDialogueWavUrl() {
    if (this._lastDialogueWavUrl) {
      this._lastDecodedPcmByUrl.delete(this._lastDialogueWavUrl);
      try {
        URL.revokeObjectURL(this._lastDialogueWavUrl);
      } catch {}
      this._lastDialogueWavUrl = null;
    }
  }

  _revokeRelayTempUrl(url) {
    if (!url) return;
    this._relayTempUrls.delete(url);
    this._lastDecodedPcmByUrl.delete(url);
    try {
      if (typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
        URL.revokeObjectURL(url);
      }
    } catch {}
  }

  _revokeAllRelayTempUrls() {
    for (const url of Array.from(this._relayTempUrls)) {
      this._revokeRelayTempUrl(url);
    }
    this._relayTempUrls.clear();
  }

  _clearWatchdogTimers() {
    for (const entry of Array.from(this._watchdogTimers)) {
      entry.cancelled = true;
      try {
        if (entry.id !== null && typeof clearTimeout === 'function') clearTimeout(entry.id);
      } catch {}
      entry.id = null;
      if (entry.signal && entry.onAbort) {
        try {
          entry.signal.removeEventListener('abort', entry.onAbort);
        } catch {}
      }
    }
    this._watchdogTimers.clear();
  }

  _stopActiveRelay() {
    const relay = this._activeRelay;
    this._activeRelay = null;
    if (relay && typeof relay.abort === 'function') {
      try {
        relay.abort();
      } catch {}
    }
    this._revokeAllRelayTempUrls();
  }

  /**
   * Dual `<audio>` ping-pong seamless micro-WAV relay for pure `'html5'` mode and
   * WebAudio frozen-clock hot-failover. Starts playback on `elA` as soon as pending PCM
   * reaches `>= 0.24s` (or stream `done`), merges subsequent chunks onto standby `elB`,
   * swaps active/standby on `ended`, applies `<= 48`-sample boundary micro-ramps without
   * mutating raw PCM, and keeps `_speechAudioPlaying = true` until the final hop ends.
   */
  _createHtml5StreamRelay({ signal = null, ctrlSignal = null, onAudioStart = null, ephemeralAudio = false } = {}) {
    const pool = this._ensureSpeechAudioPool();
    if (!pool) return null;

    this._stopActiveRelay();

    const FIRST_HOP_MIN_SEC = 0.24;
    const PRELOAD_LEAD_SEC = 0.14;

    let aborted = false;
    let closed = false;
    let streamDone = false;
    let waitingForNextChunk = false;
    let hopCount = 0;
    let lastSlot = 0;
    let activeHop = null;
    let preloadedHop = null;
    let preloadTimer = null;
    let preloadGen = 0;
    let preloadWindowOpen = false;
    let sampleRate = 24000;
    let pendingPcm = [];
    let pendingFloat = [];
    let pendingSamples = 0;
    let firstHopSettled = false;
    let resolveFirstHop = null;
    const firstHopStartPromise = new Promise((resolve) => {
      resolveFirstHop = resolve;
    });

    const allTempUrls = new Set();
    const attachedListeners = new Map();

    const settleFirstHop = (res) => {
      if (firstHopSettled) return;
      firstHopSettled = true;
      if (resolveFirstHop) resolveFirstHop(res);
    };

    const clearPreloadTimer = () => {
      preloadGen += 1;
      if (preloadTimer !== null) {
        try {
          if (typeof clearTimeout === 'function') clearTimeout(preloadTimer);
        } catch {}
        preloadTimer = null;
      }
    };

    const detachElListeners = (el) => {
      const rec = attachedListeners.get(el);
      if (!rec) return;
      attachedListeners.delete(el);
      try {
        el.removeEventListener('playing', rec.onPlaying);
        el.removeEventListener('ended', rec.onEnded);
        el.removeEventListener('error', rec.onError);
      } catch {}
    };

    const revokeHopUrl = (url) => {
      if (!url) return;
      allTempUrls.delete(url);
      this._revokeRelayTempUrl(url);
    };

    const detachExternalSignals = () => {
      if (signal) {
        try {
          signal.removeEventListener('abort', onExternalAbort);
        } catch {}
      }
      if (ctrlSignal) {
        try {
          ctrlSignal.removeEventListener('abort', onExternalAbort);
        } catch {}
      }
    };

    const finishRelay = ({ isAborted = false, error = null } = {}) => {
      if (closed) return;
      closed = true;
      if (isAborted) aborted = true;
      clearPreloadTimer();
      detachExternalSignals();

      for (const el of pool) {
        detachElListeners(el);
        this._releaseAudioElementSrc(el);
      }

      activeHop = null;
      preloadedHop = null;
      pendingPcm = [];
      pendingFloat = [];
      pendingSamples = 0;
      waitingForNextChunk = false;

      for (const url of Array.from(allTempUrls)) {
        revokeHopUrl(url);
      }
      allTempUrls.clear();

      if (this._activeRelay === relay) {
        this._activeRelay = null;
      }
      this._speechAudioPlaying = false;
      this._stopHtml5LipSyncMirror();
      this._emitState();

      if (!isAborted) {
        this._wakePlaybackWaiters('idle');
      }

      if (isAborted) {
        settleFirstHop({ ok: false, aborted: true, error: null });
      } else if (error) {
        settleFirstHop({ ok: false, aborted: false, error });
      } else {
        settleFirstHop({ ok: true, aborted: false, error: null });
      }
    };

    const buildHopFromPending = (slot, isFinal) => {
      if (pendingSamples <= 0) return null;
      const chunks = pendingPcm;
      const floats = pendingFloat;
      const total = pendingSamples;
      pendingPcm = [];
      pendingFloat = [];
      pendingSamples = 0;

      const hopIndex = hopCount;
      hopCount += 1;
      const sr = sampleRate || 24000;
      const ramp = computeSpliceRampSamples(sr);
      const fadeInSamples = hopIndex > 0 ? ramp : 0;
      const fadeOutSamples = isFinal ? 0 : ramp;

      const wavBlob = encodeWavFromInt16(chunks, sr, { fadeInSamples, fadeOutSamples });
      const url = URL.createObjectURL(wavBlob);
      allTempUrls.add(url);
      this._relayTempUrls.add(url);

      const mergedFloat = new Float32Array(total);
      let off = 0;
      for (const fc of floats) {
        mergedFloat.set(fc, off);
        off += fc.length;
      }
      const durationSec = total / sr;
      return {
        slot,
        el: pool[slot],
        url,
        wavBlob,
        pcmInfo: { samples: mergedFloat, sampleRate: sr, duration: durationSec },
        durationSec,
        hopIndex,
        started: false,
      };
    };

    const preloadStandbyHop = () => {
      if (aborted || closed || !activeHop || preloadedHop || pendingSamples <= 0) return;
      clearPreloadTimer();
      preloadWindowOpen = false;
      const standbySlot = 1 - activeHop.slot;
      const hop = buildHopFromPending(standbySlot, streamDone);
      if (!hop) return;
      detachElListeners(hop.el);
      try {
        hop.el.pause();
      } catch {}
      try {
        hop.el.muted = false;
        hop.el.volume = 1.0;
        hop.el.src = hop.url;
        if (typeof hop.el.load === 'function') {
          hop.el.load();
        }
      } catch {}
      preloadedHop = hop;
    };

    const schedulePreloadForActiveHop = (hop) => {
      clearPreloadTimer();
      if (aborted || closed || activeHop !== hop || preloadedHop) return;
      if (streamDone) {
        preloadWindowOpen = true;
        if (pendingSamples > 0) {
          preloadStandbyHop();
        }
        return;
      }
      if (typeof setTimeout !== 'function') {
        preloadWindowOpen = true;
        if (pendingSamples > 0) {
          preloadStandbyHop();
        }
        return;
      }
      const leadMs =
        hop.durationSec > PRELOAD_LEAD_SEC + 0.03
          ? Math.max(20, Math.round((hop.durationSec - PRELOAD_LEAD_SEC) * 1000))
          : Math.max(15, Math.round(hop.durationSec * 450));
      const myPreloadGen = ++preloadGen;
      preloadTimer = setTimeout(() => {
        if (preloadGen !== myPreloadGen) return;
        preloadTimer = null;
        if (aborted || closed || activeHop !== hop || preloadedHop) return;
        preloadWindowOpen = true;
        if (pendingSamples > 0) {
          preloadStandbyHop();
        }
      }, leadMs);
    };

    const startHop = (hop) => {
      if (!hop || aborted || closed) return;
      clearPreloadTimer();
      preloadWindowOpen = false;
      activeHop = hop;
      lastSlot = hop.slot;
      waitingForNextChunk = false;
      this._speechAudioPlaying = true;

      const el = hop.el;
      detachElListeners(el);

      const notifyHopStart = () => {
        if (hop.started || aborted || closed || activeHop !== hop) return;
        hop.started = true;
        this._speechAudioPlaying = true;
        this._pendingBlockedBlob = null;
        this._startHtml5LipSyncMirror(el, hop.pcmInfo, null);
        if (hop.hopIndex === 0) {
          if (typeof onAudioStart === 'function') {
            try {
              onAudioStart({ audibleDelayMs: 0, driver: 'html5', hopIndex: 0 });
            } catch {}
          }
          settleFirstHop({ ok: true, aborted: false, error: null });
        }
        this._emitState();
        schedulePreloadForActiveHop(hop);
      };

      const onPlaying = () => notifyHopStart();

      const onEnded = () => {
        if (aborted || closed || activeHop !== hop) return;
        if (hop.hopIndex === 0 && !hop.started) {
          notifyHopStart();
        }
        clearPreloadTimer();
        detachElListeners(el);
        const endedSlot = hop.slot;
        const endedUrl = hop.url;
        activeHop = null;
        revokeHopUrl(endedUrl);

        if (preloadedHop) {
          const next = preloadedHop;
          preloadedHop = null;
          startHop(next);
          return;
        }
        if (pendingSamples > 0) {
          const nextSlot = 1 - endedSlot;
          const next = buildHopFromPending(nextSlot, streamDone);
          if (next) {
            startHop(next);
            return;
          }
        }
        if (!streamDone) {
          waitingForNextChunk = true;
          this._speechAudioPlaying = true;
          this._stopHtml5LipSyncMirror();
          this._emitState();
          return;
        }
        finishRelay({ isAborted: false, error: null });
      };

      const onError = () => {
        if (aborted || closed || activeHop !== hop) return;
        finishRelay({ isAborted: false, error: new Error('HTML5 音频解码或输出失败') });
      };

      attachedListeners.set(el, { onPlaying, onEnded, onError });
      el.addEventListener('playing', onPlaying);
      el.addEventListener('ended', onEnded);
      el.addEventListener('error', onError);

      try {
        el.muted = false;
        el.volume = 1.0;
        if (el.src !== hop.url) {
          el.src = hop.url;
        }
        el.currentTime = 0;
      } catch {}

      Promise.resolve(el.play())
        .then(() => {
          notifyHopStart();
        })
        .catch((playErr) => {
          if (aborted || closed || signal?.aborted || ctrlSignal?.aborted) {
            finishRelay({ isAborted: true, error: null });
            return;
          }
          if (
            playErr &&
            (playErr.name === 'NotAllowedError' || playErr.name === 'AutoplayBlockedError')
          ) {
            this._unlockOnly = ephemeralAudio;
            if (!ephemeralAudio) this._pendingBlockedBlob = hop.wavBlob;
            this._autoplayBlocked = true;
            if (typeof this.onAutoplayBlocked === 'function') {
              try {
                this.onAutoplayBlocked({ url: hop.url });
              } catch {}
            }
            finishRelay({ isAborted: false, error: makeAutoplayBlockedError() });
          } else {
            finishRelay({
              isAborted: false,
              error: playErr instanceof Error ? playErr : new Error(String(playErr)),
            });
          }
        });
    };

    const maybeFlushPending = () => {
      if (aborted || closed || pendingSamples <= 0) return;
      if (!activeHop && hopCount === 0) {
        if (pendingSamples / sampleRate >= FIRST_HOP_MIN_SEC || streamDone) {
          const hop0 = buildHopFromPending(0, streamDone);
          if (hop0) startHop(hop0);
        }
        return;
      }
      if (waitingForNextChunk && !activeHop) {
        const nextSlot = 1 - lastSlot;
        const hop = buildHopFromPending(nextSlot, streamDone);
        if (hop) startHop(hop);
        return;
      }
      if (activeHop && !preloadedHop && (streamDone || preloadWindowOpen)) {
        preloadStandbyHop();
      }
    };

    const onExternalAbort = () => {
      finishRelay({ isAborted: true, error: null });
    };

    if (signal) {
      if (signal.aborted) {
        aborted = true;
      } else {
        signal.addEventListener('abort', onExternalAbort, { once: true });
      }
    }
    if (ctrlSignal) {
      if (ctrlSignal.aborted) {
        aborted = true;
      } else {
        ctrlSignal.addEventListener('abort', onExternalAbort, { once: true });
      }
    }

    const relay = {
      pushChunk(pcm16, f32Raw, sr) {
        if (aborted || closed || !pcm16 || !pcm16.length) return;
        sampleRate = Number(sr) || sampleRate;
        pendingPcm.push(pcm16);
        pendingFloat.push(f32Raw);
        pendingSamples += pcm16.length;
        maybeFlushPending();
      },
      pushChunksBatch(pcmList, floatList, sr, { isFinal = false } = {}) {
        if (aborted || closed || !pcmList || !pcmList.length) return;
        sampleRate = Number(sr) || sampleRate;
        if (isFinal) {
          streamDone = true;
          preloadWindowOpen = true;
        }
        for (let i = 0; i < pcmList.length; i++) {
          const p = pcmList[i];
          if (!p || !p.length) continue;
          pendingPcm.push(p);
          pendingFloat.push(floatList[i]);
          pendingSamples += p.length;
        }
        maybeFlushPending();
      },
      onStreamDone() {
        streamDone = true;
        preloadWindowOpen = true;
        if (aborted || closed) {
          settleFirstHop({ ok: false, aborted, error: null });
          return;
        }
        if (hopCount === 0) {
          if (pendingSamples > 0) {
            const hop0 = buildHopFromPending(0, true);
            if (hop0) startHop(hop0);
          } else {
            finishRelay({ isAborted: false, error: null });
          }
          return;
        }
        if (waitingForNextChunk && !activeHop) {
          if (pendingSamples > 0) {
            const next = buildHopFromPending(1 - lastSlot, true);
            if (next) startHop(next);
          } else {
            finishRelay({ isAborted: false, error: null });
          }
          return;
        }
        if (activeHop) {
          clearPreloadTimer();
          if (!preloadedHop && pendingSamples > 0) {
            preloadStandbyHop();
          }
        }
      },
      waitForFirstHopStarted() {
        return firstHopStartPromise;
      },
      abort() {
        finishRelay({ isAborted: true, error: null });
      },
    };

    if (aborted) {
      finishRelay({ isAborted: true, error: null });
    } else {
      this._activeRelay = relay;
    }
    return relay;
  }

  _clearAudioStartTimers() {
    for (const entry of Array.from(this._audioStartTimers)) {
      entry.cancelled = true;
      try {
        if (entry.id !== null && typeof clearTimeout === 'function') clearTimeout(entry.id);
      } catch {}
      entry.id = null;
      if (entry.signal && entry.onAbort) {
        try {
          entry.signal.removeEventListener('abort', entry.onAbort);
        } catch {}
      }
    }
    this._audioStartTimers.clear();
  }

  _clearAudioEndTimers() {
    for (const entry of Array.from(this._audioEndTimers)) {
      try {
        if (entry && typeof entry.cancel === 'function') {
          entry.cancel();
        } else {
          clearTimeout(entry);
        }
      } catch {}
    }
    this._audioEndTimers.clear();
  }

  _scheduleAudioStart(delayMs, fn, signal = null, info = {}, clockWaitMs = CLOCK_WATCHDOG_DELAY_MS) {
    if (signal?.aborted) return;
    const web = info.driver === 'webaudio' && Number.isFinite(info.audibleStartAt);
    const token = this._streamTurnToken;
    const ms = Math.max(0, Math.ceil(Number(delayMs) || 0));
    // Motion/subtitle synchronization uses the scheduled wall-clock edge
    // (including clause continuations). It must not depend on the observer.
    const notifyPresentation = () => {
      if (typeof fn === 'function') {
        try { fn({ ...info, audibleDelayMs: ms }); } catch {}
      }
    };
    if (typeof setTimeout !== 'function') {
      notifyPresentation();
      if (web && this.isSpeaking()) this._emitState();
      return;
    }
    const entry = { id: null, signal, onAbort: null, cancelled: false };
    const cleanup = () => {
      this._audioStartTimers.delete(entry);
      if (signal && entry.onAbort) {
        try {
          signal.removeEventListener('abort', entry.onAbort);
        } catch {}
      }
    };
    entry.onAbort = () => {
      entry.cancelled = true;
      if (entry.id !== null) {
        try {
          if (typeof clearTimeout === 'function') clearTimeout(entry.id);
        } catch {}
        entry.id = null;
      }
      cleanup();
    };
    // The streaming watchdog switches drivers after 220 ms. A decoded
    // buffer has its own deadline and can still start after a cold device
    // spends longer than that opening. Keep observing until its own timeout.
    let checksLeft = Math.ceil(clockWaitMs / 8);
    const check = () => {
      entry.id = null;
      if (entry.cancelled || signal?.aborted || token !== this._streamTurnToken ||
          !web || !this.onAudioStateChange || !this.audioCtx ||
          this._audibleEndTime < info.audibleStartAt) return cleanup();
      if (this.audioCtx.currentTime < info.audibleStartAt && checksLeft-- > 0) {
        entry.id = setTimeout(check, 8);
        return;
      }
      cleanup();
      if (this.audioCtx.currentTime >= info.audibleStartAt && this.isSpeaking()) this._emitState();
    };
    entry.id = setTimeout(() => {
      if (!entry.cancelled && !signal?.aborted && token === this._streamTurnToken) notifyPresentation();
      check();
    }, ms);
    this._audioStartTimers.add(entry);
    if (signal) {
      signal.addEventListener('abort', entry.onAbort, { once: true });
    }
    return entry.onAbort;
  }

  _recordAudibleWindow(startAt, durationSec) {
    const lat = this.getOutputLatencySec();
    const nowCtx = this.audioCtx ? this.audioCtx.currentTime : 0;
    const audStart = startAt + lat;
    const audEnd = startAt + Math.max(0, Number(durationSec) || 0) + lat;
    if (this._audibleEndTime <= nowCtx || this._audibleStartTime <= 0) {
      this._audibleStartTime = audStart;
    }
    this._audibleEndTime = Math.max(this._audibleEndTime, audEnd);
    return { audStart, audEnd, lat };
  }

  isSpeaking() {
    const nowCtx = this.audioCtx ? this.audioCtx.currentTime : 0;
    const inAudibleWindow = Boolean(
      this.audioCtx &&
        this._audibleEndTime > 0 &&
        nowCtx >= this._audibleStartTime &&
        nowCtx <= this._audibleEndTime + 0.02,
    );
    return (
      inAudibleWindow ||
      this._speechAudioPlaying ||
      this._isAnySpeechPoolPlaying() ||
      this._isElemPlaying(this.replayAudioEl)
    );
  }

  getAudioState() {
    const latInfo =
      this.lipSyncEngine && typeof this.lipSyncEngine.getLatencyInfo === 'function'
        ? this.lipSyncEngine.getLatencyInfo()
        : {
            hardwareMs: Math.round(this.getOutputLatencySec() * 1000),
            offsetMs: 0,
            totalMs: Math.round(this.getOutputLatencySec() * 1000),
          };
    return {
      ready: Boolean((this.audioCtx && this.lipSyncInit) || this._outputDriver === 'html5'),
      sampleRate: this.audioCtx ? this.audioCtx.sampleRate : null,
      ctxState: this.audioCtx ? this.audioCtx.state : 'uninitialized',
      outputDriver: this._outputDriver,
      hasPendingBlockedAudio: Boolean(this._pendingBlockedBlob),
      autoplayBlocked: this._autoplayBlocked,
      busy: this._busy,
      streamingActive: this._streamingActive,
      activeSources: this._activeSources.size,
      isSpeaking: this.isSpeaking(),
      hardwareLatencyMs: latInfo.hardwareMs,
      syncOffsetMs: latInfo.offsetMs,
      analysisDelayMs: latInfo.totalMs,
      lastMode: this._lastMode,
      lastWavUrl: this._lastWavUrl,
      lipSyncInit: this.lipSyncInit,
    };
  }

  stop({ resetEngine = true } = {}) {
    this._streamTurnToken += 1;
    this.stopThinkingKeepalive();
    this._continuationSession = null;
    this._activeDynamicsSession = null;

    if (this._abortCtrl) {
      try {
        this._abortCtrl.abort();
      } catch {}
      this._abortCtrl = null;
    }

    this._clearWatchdogTimers();
    this._clearAudioStartTimers();
    this._clearAudioEndTimers();
    this._stopActiveRelay();
    this._stopHtml5LipSyncMirror();

    // Wake all pending playback waiters BEFORE nulling src.onended and stopping sources
    this._wakePlaybackWaiters('stop');

    for (const src of Array.from(this._activeSources)) {
      try {
        src.onended = null;
        src.stop();
        src.disconnect();
      } catch {}
    }
    this._activeSources.clear();
    this._nextPlayTime = 0;
    this._audibleStartTime = 0;
    this._audibleEndTime = 0;
    this._busy = false;
    this._streamingActive = false;
    this._speechAudioPlaying = false;

    const poolToStop = this._speechAudioPool
      ? this._speechAudioPool
      : this._speechAudioEl
        ? [this._speechAudioEl]
        : [];
    for (const el of poolToStop) {
      this._unlockInFlightEls.delete(el);
      this._releaseAudioElementSrc(el);
    }

    if (this.replayAudioEl) {
      try {
        this.replayAudioEl.pause();
        this.replayAudioEl.currentTime = 0;
      } catch {}
    }

    if (resetEngine && this.lipSyncEngine && typeof this.lipSyncEngine.reset === 'function') {
      this.lipSyncEngine.reset();
    }
    this._emitState();
  }

  /**
   * Play a short, pleasant 2-note test chime through the active output driver (`webaudio`
   * with automatic native `<audio>` fallback, or direct `html5` native mode).
   */
  async playTestTone() {
    this.unlockAudio({ allowCreate: true });
    await this.ensureAudioReady().catch(() => {});

    const sr = (this.audioCtx && this.audioCtx.sampleRate) || 24000;
    const durSec = 0.44;
    const totalSamples = Math.max(1, Math.round(sr * durSec));
    const data = new Float32Array(totalSamples);
    const pcm16 = new Int16Array(totalSamples);
    const half = Math.floor(totalSamples * 0.48);

    for (let i = 0; i < totalSamples; i++) {
      const t = i / sr;
      const inFirst = i < half;
      const freq = inFirst ? 523.25 : 659.25; // C5 -> E5
      const localT = inFirst ? t : (i - half) / sr;
      const noteDur = inFirst ? half / sr : (totalSamples - half) / sr;
      const env = Math.min(1, localT / 0.015) * Math.min(1, Math.max(0, (noteDur - localT) / 0.05));
      const v = Math.sin(2 * Math.PI * freq * t) * env * 0.28;
      data[i] = v;
      pcm16[i] = Math.max(-32767, Math.min(32767, Math.round(v * 32767)));
    }

    const useHtml5 =
      this._outputDriver === 'html5' || !this.audioCtx || this.audioCtx.state !== 'running';

    if (useHtml5) {
      const wavBlob = encodeWavFromInt16([pcm16], sr);
      await this._playWavBlobViaHtml5(wavBlob, {
        pcmInfo: { samples: data, sampleRate: sr, duration: durSec },
        useReplayEl: false,
      });
      const st = this.getAudioState();
      return {
        ok: true,
        driver: 'html5',
        ctxState: st.ctxState,
        sampleRate: sr,
        hardwareLatencyMs: 0,
        syncOffsetMs: st.syncOffsetMs,
        analysisDelayMs: 0,
        activeEngine: this.lipSyncEngine ? this.lipSyncEngine.activeEngine : 'fft',
        duration_s: durSec,
      };
    }

    const busNode = this._getBusNode();
    if (!busNode) {
      throw new Error('音频总线未就绪');
    }

    this._syncHardwareSpeakerDynamics(0.0, { immediate: true, eqProfile: FLAT_EQ_PROFILE });
    const abuf = this.audioCtx.createBuffer(1, totalSamples, sr);
    abuf.copyToChannel(data, 0);

    const startAt = this.audioCtx.currentTime + 0.01;
    const src = this.audioCtx.createBufferSource();
    src.buffer = abuf;
    src.connect(busNode);
    this._recordAudibleWindow(startAt, durSec);
    this._activeSources.add(src);
    src.onended = () => {
      this._activeSources.delete(src);
      try {
        src.disconnect();
      } catch {}
      this._emitState();
    };
    src.start(startAt);
    this._pendingBlockedBlob = null;
    this._emitState();

    const st = this.getAudioState();
    return {
      ok: true,
      driver: 'webaudio',
      ctxState: st.ctxState,
      sampleRate: st.sampleRate,
      hardwareLatencyMs: st.hardwareLatencyMs,
      syncOffsetMs: st.syncOffsetMs,
      analysisDelayMs: st.analysisDelayMs,
      activeEngine: this.lipSyncEngine ? this.lipSyncEngine.activeEngine : 'none',
      duration_s: durSec,
    };
  }

  async fetchStatus() {
    const resp = await fetch('/api/status', { cache: 'no-store' });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return resp.json();
  }

  async switchPrecision(precision) {
    const resp = await fetch('/api/qwen/precision', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ precision }),
    });
    const data = await resp.json();
    if (!resp.ok || data.ok === false) {
      throw new Error(data.error || `HTTP ${resp.status}`);
    }
    return data;
  }

  async engineControl(action) {
    const resp = await fetch(`/api/engine/qwen/${encodeURIComponent(action)}`, {
      method: 'POST',
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || data.ok === false) {
      throw new Error(data.error || `HTTP ${resp.status}`);
    }
    return data;
  }

  _buildReplayWavFromSession(session) {
    const sr = session.sampleRate || 24000;
    const total = session.totalPcmSamples || 0;
    if (session.ephemeralAudio || total <= 0) return { wavUrl: null, wavBlob: null, mergedLipFloat: null };

    let wavBlob = null;
    if (session.dynOpts.isPassthrough && session.passthroughPcm16Chunks.length > 0) {
      wavBlob = encodeWavFromInt16(session.passthroughPcm16Chunks, sr);
    } else if (
      session.speakerPcmChunks.length === session.lipChunks.length &&
      session.speakerPcmChunks.length > 0
    ) {
      wavBlob = encodeWavFromInt16(session.speakerPcmChunks, sr);
    } else if (session.lipChunks.length > 0) {
      const emoDb = session.dynamicsSession
        ? session.dynamicsSession.getEffectiveEmotionOffsetDb()
        : 0.0;
      const eqProfile =
        session.dynamicsSession && typeof session.dynamicsSession.getEffectiveEqProfile === 'function'
          ? session.dynamicsSession.getEffectiveEqProfile()
          : FLAT_EQ_PROFILE;
      const speakerInt16 = applySpeakerStagesToInt16(session.lipChunks, {
        emotionOffsetDb: emoDb,
        masterVolume: this._masterVolume,
        dynamicAudioEnabled: session.dynOpts.dynamicAudioEnabled,
        eqProfile,
        sampleRate: sr,
      });
      wavBlob = encodeWavFromInt16([speakerInt16], sr);
    }

    const mergedLipFloat = new Float32Array(total);
    let writeOff = 0;
    for (const fc of session.lipChunks) {
      if (!fc || !fc.length) continue;
      mergedLipFloat.set(fc, writeOff);
      writeOff += fc.length;
    }

    let wavUrl = null;
    if (wavBlob) {
      if (session.isDialogue) {
        this._revokeLastDialogueWavUrl();
      }
      wavUrl = URL.createObjectURL(wavBlob);
      if (session.isDialogue) {
        this._lastDialogueWavUrl = wavUrl;
      }
      this._lastWavUrl = wavUrl;
      this._cachePcmForUrl(wavUrl, {
        pcmInfo: {
          samples: mergedLipFloat,
          sampleRate: sr,
          duration: total / sr,
        },
        audioBuffer: null,
      });
      if (this.replayAudioEl) {
        this.replayAudioEl.src = wavUrl;
      }
    }
    return { wavUrl, wavBlob, mergedLipFloat };
  }

  _scheduleWebAudioTailIdleWake() {
    if (
      this._activeSources.size !== 0 ||
      this._streamingActive ||
      this._continuationSession ||
      this._hasUnflushedWsola() ||
      this._speechAudioPlaying ||
      this._isAnySpeechPoolPlaying() ||
      this._isElemPlaying(this.replayAudioEl)
    ) {
      return;
    }
    const curCtxTime = this.audioCtx ? this.audioCtx.currentTime : this._audibleEndTime;
    const remainMs = Math.max(
      0,
      Math.round((this._audibleEndTime - curCtxTime + 0.025) * 1000),
    );
    if (remainMs <= 4 || typeof setTimeout !== 'function') {
      this._wakePlaybackWaiters('idle');
    } else {
      const tid = setTimeout(() => {
        this._audioEndTimers.delete(tid);
        if (
          this._activeSources.size === 0 &&
          !this._streamingActive &&
          !this._continuationSession &&
          !this._hasUnflushedWsola() &&
          !this._speechAudioPlaying &&
          !this._isAnySpeechPoolPlaying() &&
          !this._isElemPlaying(this.replayAudioEl)
        ) {
          this._emitState();
          this._wakePlaybackWaiters('idle');
        }
      }, remainMs);
      this._audioEndTimers.add(tid);
    }
  }

  /**
   * Idempotently flush & close an open `clause0a` streaming continuation session when
   * `clause0b` is skipped or aborted before calling `speakStream({ continuationToken })`.
   */
  async finalizeStreamContinuation(continuationToken = null) {
    const session = this._continuationSession;
    if (!session) {
      return { finalized: false, url: null };
    }
    if (continuationToken && session.token !== continuationToken) {
      return { finalized: false, url: null };
    }
    this._continuationSession = null;

    const myTurnToken = session.turnToken;
    const isCurrentTurn = this._streamTurnToken === myTurnToken;

    if (isCurrentTurn && session.dynamicsSession) {
      try {
        const flushed = session.dynamicsSession.flush();
        if (flushed && flushed.lipSyncF32 && flushed.lipSyncF32.length > 0) {
          session.lipChunks.push(flushed.lipSyncF32);
          session.totalPcmSamples += flushed.lipSyncF32.length;
          if (flushed.speakerPcm16 && flushed.speakerPcm16.length > 0) {
            session.speakerPcmChunks.push(flushed.speakerPcm16);
          }
          if (session.webAudioHealthy && this.audioCtx && session.busNode) {
            const sr = session.sampleRate || 24000;
            const nowCtx = this.audioCtx.currentTime;
            const isReanchor = this._nextPlayTime < nowCtx;
            if (isReanchor) {
              this._nextPlayTime = nowCtx + 0.012;
            } else if (this._nextPlayTime <= 0 || this._nextPlayTime > nowCtx + 30) {
              this._nextPlayTime = nowCtx + computeInitialLeadSec(session.dynamicsSession.getEffectiveSpeedRate());
            }
            const playF32 = applyCosineMicroRamp(flushed.lipSyncF32, sr, {
              fadeIn: isReanchor,
              fadeOut: true,
              rampSec: STREAM_COSINE_RAMP_SEC,
            });
            const abuf = this.audioCtx.createBuffer(1, playF32.length, sr);
            abuf.copyToChannel(playF32, 0);
            const src = this.audioCtx.createBufferSource();
            src.buffer = abuf;
            src.connect(session.busNode);
            const startAt = this._nextPlayTime;
            try {
              src.start(startAt);
              this._nextPlayTime += abuf.duration;
              this._recordAudibleWindow(startAt, abuf.duration);
              this._activeSources.add(src);
              src.onended = () => {
                this._activeSources.delete(src);
                try {
                  src.disconnect();
                } catch {}
                this._emitState();
                this._scheduleWebAudioTailIdleWake();
              };
            } catch {
              try {
                src.disconnect();
              } catch {}
            }
          } else if (session.html5Relay) {
            const sr = session.sampleRate || 24000;
            const eqProfile =
              typeof session.dynamicsSession.getEffectiveEqProfile === 'function'
                ? session.dynamicsSession.getEffectiveEqProfile()
                : FLAT_EQ_PROFILE;
            const spk16 = flushed.speakerPcm16 || applySpeakerStagesToInt16(flushed.lipSyncF32, {
              emotionOffsetDb: session.dynamicsSession.getEffectiveEmotionOffsetDb(),
              masterVolume: this._masterVolume,
              dynamicAudioEnabled: session.dynOpts.dynamicAudioEnabled,
              eqProfile,
              eqFilter: session.dynamicsSession._eqFilter || null,
              sampleRate: sr,
            });
            session.html5Relay.pushChunk(spk16, flushed.lipSyncF32, sr);
          }
        }
        this._lastDynamicsTelemetry = {
          ...session.dynamicsSession.getTelemetry(),
          driver: session.webAudioHealthy ? 'webaudio' : 'html5',
        };
      } catch {}
    }

    if (session.dynamicsSession && this._activeDynamicsSession === session.dynamicsSession) {
      this._activeDynamicsSession = null;
    }

    let wavUrl = null;
    if (isCurrentTurn) {
      this._streamingActive = false;
      this._busy = false;
      if (!(session.skipReplayWav && session.webAudioHealthy)) {
        const built = this._buildReplayWavFromSession(session);
        wavUrl = built.wavUrl;
      }
      if (!session.webAudioHealthy && session.html5Relay) {
        session.html5Relay.onStreamDone();
      } else {
        this._scheduleWebAudioTailIdleWake();
      }
      this._emitState();
    }
    return { finalized: true, url: wavUrl };
  }

  // Start local synthesis without opening an AudioContext, consuming PCM, or
  // changing playback state. Only the validated stream_start can take the body.
  prepareL3Stream(payload, dynamics, signal) {
    return requestSpeechStream(payload, dynamics, signal).then(
      response => ({ response }), error => ({ error }),
    );
  }

  async speakStream(payload, opts = {}) {
    const {
      signal = null,
      isDialogue = false,
      onAudioStart = null,
      keepSessionOpen = false,
      continuationToken = null,
      skipReplayWav = false,
      chunkIdleTimeoutMs = TTS_CHUNK_IDLE_TIMEOUT_MS,
    } = opts || {};
    if (signal?.aborted) {
      return { aborted: true };
    }

    const activeCont =
      continuationToken &&
      this._continuationSession &&
      this._continuationSession.token === continuationToken
        ? this._continuationSession
        : null;
    const isContinuation = Boolean(activeCont);

    if (isContinuation) {
      this._continuationSession = null;
    } else {
      this.stop({ resetEngine: true });
    }

    const dynOpts = isContinuation
      ? activeCont.dynOpts
      : this._resolveSegmentDynamicsOpts(payload, opts, { defaultEnableTimeStretch: false });

    const preview = opts?.ephemeralAudio && !isContinuation ? opts?.preparedStream : null;
    const ctrl = preview?.ctrl || makeAbortController();
    if (ctrl.signal.aborted) return { aborted: true };
    let activeReader = null;
    let idleTimedOut = false;
    const cancelReader = () => {
      if (activeReader && typeof activeReader.cancel === 'function') {
        try {
          Promise.resolve(activeReader.cancel()).catch(() => {});
        } catch {}
      }
    };
    const triggerIdleAbort = () => {
      idleTimedOut = true;
      try {
        ctrl.abort();
      } catch {}
      cancelReader();
    };
    const onExternalAbort = () => {
      try {
        ctrl.abort();
      } catch {}
      cancelReader();
    };
    if (signal) {
      if (signal.aborted) {
        if (isContinuation) {
          this.stop({ resetEngine: true });
        }
        return { aborted: true };
      }
      signal.addEventListener('abort', onExternalAbort, { once: true });
    }
    if (ctrl.signal && typeof ctrl.signal.addEventListener === 'function') {
      ctrl.signal.addEventListener('abort', cancelReader, { once: true });
    }

    const myTurnToken = isContinuation ? activeCont.turnToken : ++this._streamTurnToken;
    this._abortCtrl = ctrl;
    this._busy = true;
    this._streamingActive = true;
    this._lastMode = 'stream';
    if (!isContinuation) {
      this._nextPlayTime = 0;
      this._audibleStartTime = 0;
      this._audibleEndTime = 0;
    }
    this._emitState();

    const tClient0 = nowClockMs();

    // Zero-serial parallel launch at t = 0ms: fire streaming fetch immediately,
    // overlapping in parallel with on-demand AudioContext readiness / lip-sync init.
    const request = () => requestSpeechStream(payload, dynOpts, ctrl.signal);
    const fetchPromise = preview
      ? preview.response.then(({ response, error }) => {
          if (error) throw error;
          // Retry only an explicit pre-audio service rejection. A lease loss,
          // disconnect or partially read stream must never cause another POST.
          if (response.status === 503 && !ctrl.signal.aborted) {
            Promise.resolve(response.body?.cancel?.()).catch(() => {});
            return request();
          }
          return response;
        })
      : request();
    const audioReadyPromise =
      !isContinuation && this._outputDriver !== 'html5'
        ? this.ensureAudioReady().catch(() => {})
        : Promise.resolve();

    const session = isContinuation
      ? activeCont
      : {
          token: null,
          turnToken: myTurnToken,
          dynOpts,
          dynamicsSession: null,
          audioDecided: false,
          webAudioHealthy: false,
          busNode: null,
          html5Relay: null,
          audioStartFired: false,
          scheduledBlockCount: 0,
          totalPcmSamples: 0,
          sampleRate: 24000,
          lipChunks: [],
          speakerPcmChunks: [],
          passthroughPcm16Chunks: [],
          isDialogue: Boolean(isDialogue),
          skipReplayWav: Boolean(skipReplayWav),
          ephemeralAudio: Boolean(opts?.ephemeralAudio),
          lastScheduledBuf: null,
          lastScheduledEndAt: 0,
        };
    if (isDialogue) {
      session.isDialogue = true;
    }
    if (typeof opts?.skipReplayWav === 'boolean') {
      session.skipReplayWav = opts.skipReplayWav;
    }

    let streamFinished = false;
    let watchT0 = null;
    let watchdogEntry = null;
    let firstChunkClientS = null;
    let finalMeta = null;
    let chunkCount = 0;
    let handedOffToContinuation = false;

    const fireAudioStartOnce = (info = {}) => {
      if (session.audioStartFired || ctrl.signal.aborted || signal?.aborted) return;
      session.audioStartFired = true;
      if (typeof onAudioStart === 'function') {
        try {
          onAudioStart(info);
        } catch {}
      }
    };

    const clearWatchdog = () => {
      if (!watchdogEntry) return;
      const entry = watchdogEntry;
      watchdogEntry = null;
      entry.cancelled = true;
      this._watchdogTimers.delete(entry);
      if (entry.id !== null) {
        try {
          if (typeof clearTimeout === 'function') clearTimeout(entry.id);
        } catch {}
        entry.id = null;
      }
      if (entry.signal && entry.onAbort) {
        try {
          entry.signal.removeEventListener('abort', entry.onAbort);
        } catch {}
      }
    };

    const ensureHtml5Relay = () => {
      if (session.html5Relay) return session.html5Relay;
      session.html5Relay = this._createHtml5StreamRelay({
        signal,
        ctrlSignal: ctrl.signal,
        onAudioStart: fireAudioStartOnce,
        ephemeralAudio: session.ephemeralAudio,
      });
      return session.html5Relay;
    };

    const buildFailoverPcmList = () => {
      if (session.dynOpts.isPassthrough && session.passthroughPcm16Chunks.length > 0) {
        return session.passthroughPcm16Chunks.slice();
      }
      if (session.speakerPcmChunks.length === session.lipChunks.length && session.speakerPcmChunks.length > 0) {
        return session.speakerPcmChunks.slice();
      }
      const sr = session.sampleRate || 24000;
      const emoDb = session.dynamicsSession
        ? session.dynamicsSession.getEffectiveEmotionOffsetDb()
        : 0.0;
      const eqProfile =
        session.dynamicsSession && typeof session.dynamicsSession.getEffectiveEqProfile === 'function'
          ? session.dynamicsSession.getEffectiveEqProfile()
          : FLAT_EQ_PROFILE;
      let sharedEqFilter = null;
      if (session.dynOpts.dynamicAudioEnabled && !eqProfile.bypassed) {
        if (session.dynamicsSession && session.dynamicsSession._eqFilter) {
          session.dynamicsSession._eqFilter.reset();
          sharedEqFilter = session.dynamicsSession._eqFilter;
        } else {
          sharedEqFilter = new EmotionEqFilter({ sampleRate: sr, eqProfile });
        }
      }
      return session.lipChunks.map((lc) =>
        applySpeakerStagesToInt16(lc, {
          emotionOffsetDb: emoDb,
          masterVolume: this._masterVolume,
          dynamicAudioEnabled: session.dynOpts.dynamicAudioEnabled,
          eqProfile,
          eqFilter: sharedEqFilter,
          sampleRate: sr,
        }),
      );
    };

    const triggerWebAudioFailover = () => {
      if (!session.webAudioHealthy) return;
      if (ctrl.signal.aborted || signal?.aborted || this._streamTurnToken !== myTurnToken) return;
      clearWatchdog();
      session.webAudioHealthy = false;
      session.busNode = null;
      this._needsClockCheck = true;
      this._clockProvenLive = false;

      if (session.dynamicsSession) {
        session.dynamicsSession.hardwareSpeakerStages = false;
      }

      const failoverPcmList = buildFailoverPcmList();
      const relay = ensureHtml5Relay();
      if (relay && failoverPcmList.length > 0) {
        this._speechAudioPlaying = true;
      }

      for (const s of Array.from(this._activeSources)) {
        try {
          s.onended = null;
          s.stop();
          s.disconnect();
        } catch {}
      }
      this._activeSources.clear();
      this._clearAudioStartTimers();
      this._clearAudioEndTimers();
      this._nextPlayTime = 0;
      this._audibleStartTime = 0;
      this._audibleEndTime = 0;

      if (this._lastDynamicsTelemetry) {
        this._lastDynamicsTelemetry = { ...this._lastDynamicsTelemetry, driver: 'html5' };
      }

      if (relay && failoverPcmList.length > 0) {
        relay.pushChunksBatch(failoverPcmList, session.lipChunks, session.sampleRate, {
          isFinal: streamFinished && !keepSessionOpen,
        });
        if (streamFinished && !keepSessionOpen) {
          relay.onStreamDone();
        }
      } else {
        this._speechAudioPlaying = false;
        this._wakePlaybackWaiters('idle');
      }
      this._emitState();
    };

    // R04 / B2 + Task 9.5: Strict zero-advance clock watchdog (>= 220ms, audioCtx.currentTime === watchT0)
    // runs on every WebAudio playback (removed permanent _clockProvenLive blinding short-circuit)
    // so post-sleep / Bluetooth HAL clock freezes are always detected and auto-failovered.
    const armWebAudioClockWatchdog = () => {
      clearWatchdog();
      if (!this.audioCtx || typeof setTimeout !== 'function') {
        return;
      }
      watchT0 = Number(this.audioCtx.currentTime) || 0;
      const entry = { id: null, signal: ctrl.signal, onAbort: null, cancelled: false };
      entry.onAbort = () => {
        clearWatchdog();
      };
      entry.id = setTimeout(() => {
        if (entry.cancelled) return;
        entry.id = null;
        clearWatchdog();
        if (ctrl.signal.aborted || signal?.aborted || this._streamTurnToken !== myTurnToken) {
          return;
        }
        if (!session.webAudioHealthy) return;
        if (streamFinished && !keepSessionOpen && this._activeSources.size === 0) return;
        const curTime = this.audioCtx ? Number(this.audioCtx.currentTime) : watchT0;
        const clockAdvanced = Boolean(
          this.audioCtx &&
          this.audioCtx.state === 'running' &&
          curTime > watchT0,
        );
        if (clockAdvanced) {
          this._clockProvenLive = true;
          this._needsClockCheck = false;
          return;
        }
        const strictlyFrozen = Boolean(
          !this.audioCtx ||
          this.audioCtx.state !== 'running' ||
          curTime === watchT0,
        );
        if (strictlyFrozen) {
          triggerWebAudioFailover();
        }
      }, CLOCK_WATCHDOG_DELAY_MS);
      watchdogEntry = entry;
      this._watchdogTimers.add(entry);
      if (ctrl.signal && typeof ctrl.signal.addEventListener === 'function') {
        if (ctrl.signal.aborted) {
          clearWatchdog();
        } else {
          ctrl.signal.addEventListener('abort', entry.onAbort, { once: true });
        }
      }
    };

    const ensureAudioPathDecided = async () => {
      if (session.audioDecided) {
        if (
          session.webAudioHealthy &&
          this.audioCtx &&
          (this.audioCtx.state === 'suspended' || this.audioCtx.state === 'interrupted')
        ) {
          await this._resumeAudioContextIfNeeded(280);
        }
        return;
      }
      if (this._outputDriver !== 'html5') {
        await audioReadyPromise;
        if (
          this.audioCtx &&
          (this.audioCtx.state === 'suspended' || this.audioCtx.state === 'interrupted')
        ) {
          await this._resumeAudioContextIfNeeded(280);
        }
      }
      session.audioDecided = true;
      if (ctrl.signal.aborted || signal?.aborted) return;
      session.busNode = this._outputDriver !== 'html5' ? this._getBusNode() : null;
      session.webAudioHealthy =
        this._outputDriver !== 'html5' &&
        Boolean(this.audioCtx && this.audioCtx.state === 'running' && session.busNode);
    };

    const emitProcessedBlock = (
      speakerPcm16,
      lipSyncF32,
      rawPassthroughPcm16 = null,
      { isFinalChunk = false } = {},
    ) => {
      if (!lipSyncF32 || !lipSyncF32.length) return;
      session.lipChunks.push(lipSyncF32);
      if (speakerPcm16 && speakerPcm16.length > 0) {
        session.speakerPcmChunks.push(speakerPcm16);
      }
      if (rawPassthroughPcm16 && rawPassthroughPcm16.length > 0) {
        session.passthroughPcm16Chunks.push(rawPassthroughPcm16);
      }
      session.totalPcmSamples += lipSyncF32.length;
      session.scheduledBlockCount += 1;
      const isFirstScheduledBlock = session.scheduledBlockCount === 1;

      if (session.webAudioHealthy && this.audioCtx && session.busNode) {
        if (
          watchdogEntry &&
          watchT0 !== null &&
          this.audioCtx.state === 'running' &&
          Number(this.audioCtx.currentTime) > watchT0
        ) {
          this._clockProvenLive = true;
          this._needsClockCheck = false;
          clearWatchdog();
        }

        if (
          (this.audioCtx.state === 'suspended' || this.audioCtx.state === 'interrupted') &&
          typeof this.audioCtx.resume === 'function'
        ) {
          try {
            Promise.resolve(this.audioCtx.resume()).catch(() => {});
          } catch {}
        }

        const sr = session.sampleRate || 24000;
        const emoDb = session.dynamicsSession
          ? session.dynamicsSession.getEffectiveEmotionOffsetDb()
          : 0.0;
        const eqProfile =
          session.dynamicsSession && typeof session.dynamicsSession.getEffectiveEqProfile === 'function'
            ? session.dynamicsSession.getEffectiveEqProfile()
            : FLAT_EQ_PROFILE;
        this._syncHardwareSpeakerDynamics(emoDb, {
          immediate: isFirstScheduledBlock,
          eqProfile,
        });

        const speedRate = session.dynamicsSession
          ? session.dynamicsSession.getEffectiveSpeedRate()
          : 1.0;
        // JP-Extra sends its first 32-frame window (~367 ms of audio) in
        // consecutive blocks. Keep a short CoreAudio scheduling margin.
        const initialLeadSec = sr === 44100 ? 0.024 : computeInitialLeadSec(speedRate);

        const nowCtx = this.audioCtx.currentTime;
        let playbackF32 = lipSyncF32;
        let isReanchor = false;
        // Fast 44.1 kHz synthesis can legitimately queue more than 30 s.
        // Trust the cursor only when it belongs to this session's previous block.
        const queuedHere = sr === 44100 && this._nextPlayTime === session.lastScheduledEndAt;
        if (isFirstScheduledBlock || this._nextPlayTime <= 0 || (!queuedHere && this._nextPlayTime > nowCtx + 30)) {
          this._nextPlayTime = nowCtx + initialLeadSec;
        } else if (this._nextPlayTime < nowCtx) {
          // R05 / B3 + Task 9.5: System jitter underrun -> re-anchor with 2.5ms cosine micro-ramp
          this._nextPlayTime = nowCtx + 0.012;
          isReanchor = true;
        }
        if (isReanchor || isFinalChunk) {
          playbackF32 = applyCosineMicroRamp(lipSyncF32, sr, {
            fadeIn: isReanchor,
            fadeOut: Boolean(isFinalChunk),
            rampSec: STREAM_COSINE_RAMP_SEC,
          });
        }
        const chunkStartAt = this._nextPlayTime;

        // R06 / B4: One native-rate AudioBuffer (44.1 or 24 kHz) -> voiceSourceBus
        // (zero JS resampleFloat32; browser C++ SIMD resamples cleanly -> 0.000 sample drift)
        const abuf = this.audioCtx.createBuffer(1, playbackF32.length, sr);
        abuf.copyToChannel(playbackF32, 0);
        const src = this.audioCtx.createBufferSource();
        src.buffer = abuf;
        src.connect(session.busNode);

        let startedOk = false;
        try {
          src.start(chunkStartAt);
          startedOk = true;
        } catch {
          try {
            src.disconnect();
          } catch {}
          triggerWebAudioFailover();
        }

        if (startedOk && session.webAudioHealthy) {
          this._nextPlayTime += abuf.duration;
          session.lastScheduledBuf = abuf;
          session.lastScheduledEndAt = this._nextPlayTime;
          const win = this._recordAudibleWindow(chunkStartAt, abuf.duration);

          this._activeSources.add(src);
          src.onended = () => {
            this._activeSources.delete(src);
            try {
              src.disconnect();
            } catch {}
            this._emitState();
            if (
              this._activeSources.size === 0 &&
              !this._streamingActive &&
              !this._continuationSession &&
              !this._hasUnflushedWsola()
            ) {
              clearWatchdog();
              this._scheduleWebAudioTailIdleWake();
            }
          };

          if (isFirstScheduledBlock) {
            this._pendingBlockedBlob = null;
            armWebAudioClockWatchdog();
            const audibleDelayMs = Math.max(0, Math.round((win.audStart - nowCtx) * 1000));
            this._scheduleAudioStart(audibleDelayMs, fireAudioStartOnce, ctrl.signal, {
              startAt: chunkStartAt,
              audibleStartAt: win.audStart,
              outputLatencySec: win.lat,
              driver: 'webaudio',
            });
          }
        }
      } else {
        const relay = ensureHtml5Relay();
        if (!relay) {
          throw makeAutoplayBlockedError('当前运行环境不支持 HTML5 Audio 播放');
        }
        const sr = session.sampleRate || 24000;
        const eqProfile =
          session.dynamicsSession && typeof session.dynamicsSession.getEffectiveEqProfile === 'function'
            ? session.dynamicsSession.getEffectiveEqProfile()
            : FLAT_EQ_PROFILE;
        const spk16 = speakerPcm16 || rawPassthroughPcm16 || applySpeakerStagesToInt16(lipSyncF32, {
          emotionOffsetDb: session.dynamicsSession ? session.dynamicsSession.getEffectiveEmotionOffsetDb() : 0.0,
          masterVolume: this._masterVolume,
          dynamicAudioEnabled: session.dynOpts.dynamicAudioEnabled,
          eqProfile,
          eqFilter: session.dynamicsSession ? session.dynamicsSession._eqFilter || null : null,
          sampleRate: sr,
        });
        relay.pushChunk(spk16, lipSyncF32, sr);
      }
    };

    const handleLine = async (rawLine) => {
      if (ctrl.signal.aborted || signal?.aborted) return;
      const line = rawLine.trim();
      if (!line) return;
      const msg = JSON.parse(line);
      if (msg.type === 'error') {
        throw new Error(msg.error || '流式推理返回错误');
      }
      if (msg.type === 'chunk') {
        if (ctrl.signal.aborted || signal?.aborted) return;
        session.sampleRate = Number(msg.sr) || session.sampleRate || 24000;
        const pcm16 = base64ToInt16(msg.pcm16_b64);
        if (!pcm16.length) return;

        if (!session.audioDecided) {
          await ensureAudioPathDecided();
          if (ctrl.signal.aborted || signal?.aborted) return;
        }

        chunkCount += 1;
        if (firstChunkClientS === null) {
          firstChunkClientS = (nowClockMs() - tClient0) / 1000;
        }

        if (session.dynOpts.isPassthrough) {
          const f32Raw = new Float32Array(pcm16.length);
          for (let i = 0; i < pcm16.length; i++) {
            f32Raw[i] = pcm16[i] / 32768.0;
          }
          emitProcessedBlock(
            session.webAudioHealthy ? null : pcm16,
            f32Raw,
            pcm16,
            { isFinalChunk: Boolean(msg.is_final || msg.final) },
          );
        } else {
          if (!session.dynamicsSession) {
            session.dynamicsSession = new AudioDynamicsSession({
              sampleRate: session.sampleRate,
              emotion: session.dynOpts.emotion,
              intensity: session.dynOpts.intensity,
              flavor: session.dynOpts.flavor,
              dynamicAudioEnabled: session.dynOpts.dynamicAudioEnabled,
              masterVolume: session.dynOpts.masterVolume,
              mode: session.dynOpts.mode,
              driver: session.webAudioHealthy ? 'webaudio' : 'html5',
              temperature: session.dynOpts.temperature,
              topP: session.dynOpts.topP,
              enableTimeStretch: session.dynOpts.enableTimeStretch,
              hardwareSpeakerStages: session.webAudioHealthy,
            });
            this._activeDynamicsSession = session.dynamicsSession;
          } else {
            session.dynamicsSession.hardwareSpeakerStages = session.webAudioHealthy;
          }
          const processed = session.dynamicsSession.pushChunk(pcm16);
          this._lastDynamicsTelemetry = {
            ...processed.telemetry,
            driver: session.webAudioHealthy ? 'webaudio' : 'html5',
          };
          emitProcessedBlock(processed.speakerPcm16, processed.lipSyncF32, null, {
            isFinalChunk: Boolean(msg.is_final || msg.final),
          });
        }

        this._emitState();
        if (typeof this.onStreamProgress === 'function') {
          this.onStreamProgress({
            chunkIndex: msg.index ?? chunkCount - 1,
            chunkCount,
            firstChunkClientS,
            elapsedS: msg.elapsed_s,
            sr: session.sampleRate,
          });
        }
      } else if (msg.type === 'done') {
        finalMeta = msg;
      }
    };

    try {
      const resp = await this._withIdleTimeout(
        fetchPromise,
        chunkIdleTimeoutMs,
        triggerIdleAbort,
      );
      if (ctrl.signal.aborted || signal?.aborted) {
        return { aborted: true };
      }
      if (!resp.ok) {
        throw await this._buildHttpError(resp);
      }

      if (resp.body && typeof resp.body.getReader === 'function') {
        const reader = resp.body.getReader();
        activeReader = reader;
        const dec = createUtf8StreamDecoder();
        let leftover = '';

        while (true) {
          const { value, done } = await this._withIdleTimeout(
            reader.read(),
            chunkIdleTimeoutMs,
            triggerIdleAbort,
          );
          if (done) break;
          leftover += dec.decode(value, { stream: true });
          const lines = leftover.split('\n');
          leftover = lines.pop();
          for (const line of lines) {
            await handleLine(line);
            if (ctrl.signal.aborted || signal?.aborted) break;
          }
          if (ctrl.signal.aborted || signal?.aborted) break;
        }
        leftover += dec.decode();
        if (leftover.trim() && !ctrl.signal.aborted && !signal?.aborted) {
          await handleLine(leftover);
        }
      } else {
        const rawText = await this._withIdleTimeout(
          resp.text(),
          chunkIdleTimeoutMs,
          triggerIdleAbort,
        );
        for (const line of rawText.split('\n')) {
          await handleLine(line);
          if (ctrl.signal.aborted || signal?.aborted) break;
        }
      }

      if (ctrl.signal.aborted || signal?.aborted) {
        if (session.html5Relay) session.html5Relay.abort();
        clearWatchdog();
        return { aborted: true };
      }

      // Seamless clause0a -> clause0b continuation (R13): release Worker lock immediately while
      // keeping AudioDynamicsSession, _nextPlayTime cursor, HTML5 relay & _streamingActive open!
      if (keepSessionOpen && this._streamTurnToken === myTurnToken) {
        const nextToken = `cont_${++this._continuationSeq}_${myTurnToken}`;
        session.token = nextToken;
        this._continuationSession = session;
        handedOffToContinuation = true;

        const ttfaShow = firstChunkClientS ?? finalMeta?.ttfa_s ?? null;
        const durationShow = !session.dynOpts.isPassthrough && session.totalPcmSamples > 0
          ? Number((session.totalPcmSamples / session.sampleRate).toFixed(3))
          : (finalMeta?.duration_s ?? null);
        return {
          aborted: false,
          driver: session.webAudioHealthy ? 'webaudio' : 'html5',
          url: null,
          sr: session.sampleRate,
          chunks: chunkCount,
          ttfa_s: ttfaShow,
          gen_time_s: finalMeta?.gen_time_s ?? null,
          duration_s: durationShow,
          rtf: finalMeta?.rtf ?? null,
          rss_mb: finalMeta?.rss_mb ?? null,
          backend: finalMeta?.backend ?? null,
          dynamicsTelemetry: this._lastDynamicsTelemetry ? { ...this._lastDynamicsTelemetry } : null,
          continuationToken: nextToken,
        };
      }

      // Flush WSOLA overlap tail before closing the stream so final 10ms tail is never truncated;
      // apply 2.5ms cosine micro fade-out on the final chunk to eliminate ending step clicks.
      let emittedFinalFlush = false;
      if (session.dynamicsSession) {
        const flushed = session.dynamicsSession.flush();
        if (flushed && flushed.lipSyncF32 && flushed.lipSyncF32.length > 0) {
          emitProcessedBlock(flushed.speakerPcm16, flushed.lipSyncF32, null, {
            isFinalChunk: true,
          });
          emittedFinalFlush = true;
        }
        this._lastDynamicsTelemetry = {
          ...session.dynamicsSession.getTelemetry(),
          driver: session.webAudioHealthy ? 'webaudio' : 'html5',
        };
      } else if (session.dynOpts.isPassthrough && session.totalPcmSamples > 0) {
        let peakLin = 0;
        let sumSq = 0;
        for (const fc of session.lipChunks) {
          for (let i = 0; i < fc.length; i += 1) {
            const s = fc[i];
            const a = Math.abs(s);
            if (a > peakLin) peakLin = a;
            sumSq += s * s;
          }
        }
        this._lastDynamicsTelemetry = {
          mode: session.dynOpts.mode,
          driver: session.webAudioHealthy ? 'webaudio' : 'html5',
          emotion: session.dynOpts.emotion,
          intensity: session.dynOpts.intensity,
          flavor: session.dynOpts.flavor,
          speedRate: 1.0,
          wsolaBypassed: true,
          inputVoicedRmsDbfs: null,
          normMakeupGainDb: 0.0,
          emotionOffsetDb: 0.0,
          eqProfile: { ...FLAT_EQ_PROFILE },
          masterVolume: 1.0,
          outputPeakLinear: Number(peakLin.toFixed(5)),
          outputPeakDbfs: peakLin > 1e-9 ? Number((20 * Math.log10(peakLin)).toFixed(3)) : null,
          lipSyncRmsLinear: Number(Math.sqrt(sumSq / Math.max(1, session.totalPcmSamples)).toFixed(5)),
          temperature: session.dynOpts.temperature,
          topP: session.dynOpts.topP,
          processingTimeMs: 0.0,
        };
      }

      // For non-WSOLA streams where done arrives while the final chunk's tail is still queued in
      // WebAudio, apply a 2.5ms cosine micro fade-out on the queued AudioBuffer tail (without mutating
      // session.lipChunks or adding extra AudioBufferSourceNodes).
      if (
        !emittedFinalFlush &&
        session.webAudioHealthy &&
        session.lastScheduledBuf &&
        this.audioCtx &&
        session.lastScheduledEndAt > (Number(this.audioCtx.currentTime) || 0) + 0.015 &&
        typeof session.lastScheduledBuf.getChannelData === 'function'
      ) {
        try {
          const ch0 = session.lastScheduledBuf.getChannelData(0);
          const sr = session.lastScheduledBuf.sampleRate || session.sampleRate || 24000;
          const rampN = Math.min(
            Math.floor(ch0.length / 2),
            Math.max(1, Math.round(sr * STREAM_COSINE_RAMP_SEC)),
          );
          if (rampN > 0) {
            const startIdx = ch0.length - rampN;
            for (let i = 0; i < rampN; i += 1) {
              ch0[startIdx + i] *= 0.5 * (1 + Math.cos((Math.PI * (i + 1)) / rampN));
            }
          }
        } catch {}
      }

      streamFinished = true;
      if (this._streamTurnToken === myTurnToken) {
        this._streamingActive = false;
      }

      let wavUrl = null;
      let wavBlob = null;
      if (session.totalPcmSamples > 0) {
        if (!(session.skipReplayWav && session.webAudioHealthy)) {
          const built = this._buildReplayWavFromSession(session);
          wavUrl = built.wavUrl;
          wavBlob = built.wavBlob;
        }

        if (!session.webAudioHealthy) {
          const relay = ensureHtml5Relay();
          if (!relay) {
            throw makeAutoplayBlockedError('当前运行环境不支持 HTML5 Audio 播放');
          }
          relay.onStreamDone();
          const firstHopRes = await relay.waitForFirstHopStarted();
          if (firstHopRes && firstHopRes.error) {
            if (firstHopRes.error.name === 'AutoplayBlockedError' && wavBlob) {
              this._pendingBlockedBlob = wavBlob;
            }
            throw firstHopRes.error;
          }
          if ((firstHopRes && firstHopRes.aborted) || ctrl.signal.aborted || signal?.aborted) {
            return { aborted: true };
          }
        } else {
          const clockLive = Boolean(
            this.audioCtx &&
              this.audioCtx.state === 'running' &&
              watchT0 !== null &&
              Number(this.audioCtx.currentTime) > watchT0,
          );
          if (clockLive) {
            this._clockProvenLive = true;
            this._needsClockCheck = false;
            clearWatchdog();
          } else if (this._activeSources.size === 0) {
            clearWatchdog();
          }
          this._scheduleWebAudioTailIdleWake();
        }
      } else {
        clearWatchdog();
        if (session.html5Relay) {
          session.html5Relay.onStreamDone();
        }
        this._scheduleWebAudioTailIdleWake();
      }

      const ttfaShow = firstChunkClientS ?? finalMeta?.ttfa_s ?? null;
      const durationShow = !session.dynOpts.isPassthrough && session.totalPcmSamples > 0
        ? Number((session.totalPcmSamples / session.sampleRate).toFixed(3))
        : (finalMeta?.duration_s ?? null);
      return {
        aborted: false,
        driver: session.webAudioHealthy ? 'webaudio' : 'html5',
        url: wavUrl,
        sr: session.sampleRate,
        chunks: chunkCount,
        ttfa_s: ttfaShow,
        gen_time_s: finalMeta?.gen_time_s ?? null,
        duration_s: durationShow,
        rtf: finalMeta?.rtf ?? null,
        rss_mb: finalMeta?.rss_mb ?? null,
        backend: finalMeta?.backend ?? null,
        dynamicsTelemetry: this._lastDynamicsTelemetry ? { ...this._lastDynamicsTelemetry } : null,
      };
    } catch (err) {
      const isIdleTimeout = Boolean(idleTimedOut || err?.code === 'TTS_IDLE_TIMEOUT');
      const isAbort =
        !isIdleTimeout &&
        Boolean((err && err.name === 'AbortError') || ctrl.signal.aborted || signal?.aborted);
      if (isAbort) {
        clearWatchdog();
        if (session.html5Relay) {
          session.html5Relay.abort();
        }
        if (this._streamTurnToken === myTurnToken && this._activeSources.size > 0) {
          for (const s of Array.from(this._activeSources)) {
            try {
              s.onended = null;
              s.stop();
              s.disconnect();
            } catch {}
          }
          this._activeSources.clear();
          this._clearAudioStartTimers();
          this._clearAudioEndTimers();
        }
        return { aborted: true };
      }

      // Non-abort error during clause0b continuation while clause0a audio is already playing:
      // gracefully flush/finalize clause0a without cutting off audible speaker playback!
      if (isContinuation && session.totalPcmSamples > 0 && this._streamTurnToken === myTurnToken) {
        if (session.dynamicsSession) {
          try {
            const flushed = session.dynamicsSession.flush();
            if (flushed && flushed.lipSyncF32 && flushed.lipSyncF32.length > 0) {
              emitProcessedBlock(flushed.speakerPcm16, flushed.lipSyncF32, null);
            }
          } catch {}
        }
        this._streamingActive = false;
        this._buildReplayWavFromSession(session);
        if (!session.webAudioHealthy && session.html5Relay) {
          session.html5Relay.onStreamDone();
        } else {
          this._scheduleWebAudioTailIdleWake();
        }
        throw err;
      }

      clearWatchdog();
      if (session.html5Relay) {
        session.html5Relay.abort();
      }
      if (this._streamTurnToken === myTurnToken && this._activeSources.size > 0) {
        for (const s of Array.from(this._activeSources)) {
          try {
            s.onended = null;
            s.stop();
            s.disconnect();
          } catch {}
        }
        this._activeSources.clear();
        this._clearAudioStartTimers();
        this._clearAudioEndTimers();
      }
      throw err;
    } finally {
      activeReader = null;
      if (signal) {
        signal.removeEventListener('abort', onExternalAbort);
      }
      if (ctrl.signal && typeof ctrl.signal.removeEventListener === 'function') {
        ctrl.signal.removeEventListener('abort', cancelReader);
      }
      if (this._abortCtrl === ctrl) {
        this._abortCtrl = null;
      }
      if (!handedOffToContinuation) {
        if (session.dynamicsSession && this._activeDynamicsSession === session.dynamicsSession) {
          this._activeDynamicsSession = null;
        }
        if (this._streamTurnToken === myTurnToken) {
          this._busy = false;
          this._streamingActive = false;
          this._emitState();
          this._scheduleWebAudioTailIdleWake();
        }
      }
    }
  }

  /**
   * Non-destructive background WAV synthesis & decode for pipelined dialogue prefetch.
   * CRITICAL (R03 / B1): ONLY fetches HTTP stream/WAV & decodes PCM in memory; NEVER calls
   * `ensureAudioReady()` or `_verifyAndHealAudioContext()` so live Segment 0 playback is
   * never interrupted or torn down. Produces at most ONE native-rate AudioBuffer (R06 / B4).
   * Pass `{ preferBinaryWav: true }` to directly fetch binary WAV from `/api/synth/qwen`
   * (zero Base64 bloat) and `{ skipReplayWav: true }` to skip synchronous CPU `Math.tanh`
   * speaker WAV re-encoding on the WebAudio dialogue path.
   */
  async synthesizeWav(payload, opts = {}) {
    const {
      signal = null,
      preferBinaryWav = false,
      skipReplayWav = false,
      chunkIdleTimeoutMs = TTS_CHUNK_IDLE_TIMEOUT_MS,
    } = opts || {};
    if (signal?.aborted) {
      throw makeAbortError();
    }

    const dynOpts = this._resolveSegmentDynamicsOpts(payload, opts);
    const requestPayload = voicePayload(payload, dynOpts);

    const reqCtrl = makeAbortController();
    let activeReader = null;
    let idleTimedOut = false;
    const cancelActiveReader = () => {
      if (activeReader && typeof activeReader.cancel === 'function') {
        try {
          Promise.resolve(activeReader.cancel()).catch(() => {});
        } catch {}
      }
    };
    const triggerIdleAbort = () => {
      idleTimedOut = true;
      try {
        reqCtrl.abort();
      } catch {}
      cancelActiveReader();
    };
    const onExternalAbort = () => {
      try {
        reqCtrl.abort();
      } catch {}
      cancelActiveReader();
    };
    if (signal) {
      if (signal.aborted) {
        throw makeAbortError();
      }
      signal.addEventListener('abort', onExternalAbort, { once: true });
    }

    const decodeBinaryWavResponse = async (wavResp) => {
      if (!wavResp.ok) {
        throw await this._buildHttpError(wavResp);
      }
      const nextMeta = {
        gen_time_s: parseFloat(wavResp.headers?.get?.('X-Gen-Time') || '0') || null,
        duration_s: parseFloat(wavResp.headers?.get?.('X-Audio-Duration') || '0') || null,
        rtf: parseFloat(wavResp.headers?.get?.('X-RTF') || '0') || null,
        rss_mb: parseFloat(wavResp.headers?.get?.('X-RSS-MB') || '0') || null,
        sr: parseInt(wavResp.headers?.get?.('X-Sample-Rate') || '24000', 10),
        backend: wavResp.headers?.get?.('X-Backend') || null,
      };
      let nextArrayBuf = await this._withIdleTimeout(
        wavResp.arrayBuffer(),
        chunkIdleTimeoutMs,
        triggerIdleAbort,
      );
      if (signal?.aborted || reqCtrl.signal.aborted) {
        throw makeAbortError();
      }
      let nextPcmInfo = null;
      let nextSpeakerPcm = null;
      let nextLipPcm = null;
      let nextDynResult = null;
      try {
        nextPcmInfo = extractPcmMonoFromWav(nextArrayBuf);
        nextMeta.sr = nextPcmInfo.sampleRate;
      } catch {}

      if (!dynOpts.isPassthrough && nextPcmInfo && nextPcmInfo.samples && nextPcmInfo.samples.length > 0) {
        const useHwStages = Boolean(skipReplayWav);
        nextDynResult = processFullWavDynamics(nextPcmInfo.samples, {
          sampleRate: nextPcmInfo.sampleRate,
          emotion: dynOpts.emotion,
          intensity: dynOpts.intensity,
          flavor: dynOpts.flavor,
          dynamicAudioEnabled: dynOpts.dynamicAudioEnabled,
          masterVolume: dynOpts.masterVolume,
          mode: dynOpts.mode,
          driver: this._outputDriver,
          temperature: dynOpts.temperature,
          topP: dynOpts.topP,
          enableTimeStretch: dynOpts.enableTimeStretch,
          hardwareSpeakerStages: useHwStages,
        });
        const sr = nextPcmInfo.sampleRate;
        const dur = nextDynResult.lipSyncF32.length / sr;
        nextLipPcm = { samples: nextDynResult.lipSyncF32, sampleRate: sr, duration: dur };
        if (!useHwStages && nextDynResult.speakerPcm16 && nextDynResult.speakerF32) {
          nextArrayBuf = encodeWavBufferFromInt16([nextDynResult.speakerPcm16], sr);
          nextSpeakerPcm = { samples: nextDynResult.speakerF32, sampleRate: sr, duration: dur };
        }
        nextPcmInfo = nextLipPcm;
        nextMeta.duration_s = Number(dur.toFixed(3));
      }
      return {
        arrayBuf: nextArrayBuf,
        pcmInfo: nextPcmInfo,
        speakerPcmInfo: nextSpeakerPcm,
        lipSyncPcmInfo: nextLipPcm,
        dynResult: nextDynResult,
        meta: nextMeta,
      };
    };

    try {
      let arrayBuf = null;
      let pcmInfo = null;
      let speakerPcmInfo = null;
      let lipSyncPcmInfo = null;
      let dynResult = null;
      let meta = null;

      if (preferBinaryWav) {
        const binaryPayload = requestPayload && typeof requestPayload === 'object' ? requestPayload : {};
        const binResp = await this._withIdleTimeout(
          fetch('/api/synth/qwen', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(binaryPayload),
            signal: reqCtrl.signal,
          }),
          chunkIdleTimeoutMs,
          triggerIdleAbort,
        );
        if (signal?.aborted || reqCtrl.signal.aborted) {
          throw makeAbortError();
        }
        const decoded = await decodeBinaryWavResponse(binResp);
        ({ arrayBuf, pcmInfo, speakerPcmInfo, lipSyncPcmInfo, dynResult, meta } = decoded);
      } else {
        const streamPayload = {
          ...(requestPayload && typeof requestPayload === 'object' ? requestPayload : {}),
          streaming_interval: Math.max(0.5, Number(payload?.streaming_interval) || 0.5),
        };

        const resp = await this._withIdleTimeout(
          fetch('/api/synth/qwen/stream', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(streamPayload),
            signal: reqCtrl.signal,
          }),
          chunkIdleTimeoutMs,
          triggerIdleAbort,
        );
        if (signal?.aborted || reqCtrl.signal.aborted) {
          throw makeAbortError();
        }

        if (resp.status === 404 || resp.status === 405) {
          if (resp.body && typeof resp.body.cancel === 'function') {
            try {
              Promise.resolve(resp.body.cancel()).catch(() => {});
            } catch {}
          }
          const fbResp = await this._withIdleTimeout(
            fetch('/api/synth/qwen', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(requestPayload),
              signal: reqCtrl.signal,
            }),
            chunkIdleTimeoutMs,
            triggerIdleAbort,
          );
          if (signal?.aborted || reqCtrl.signal.aborted) {
            throw makeAbortError();
          }
          const decoded = await decodeBinaryWavResponse(fbResp);
          ({ arrayBuf, pcmInfo, speakerPcmInfo, lipSyncPcmInfo, dynResult, meta } = decoded);
        } else {
          if (!resp.ok) {
            throw await this._buildHttpError(resp);
          }

          const pcmChunks = [];
          let totalSamples = 0;
          let sampleRate = 24000;
          let finalMeta = null;

          const parseNdjsonLine = (rawLine) => {
            if (signal?.aborted || reqCtrl.signal.aborted) {
              throw makeAbortError();
            }
            const line = rawLine.trim();
            if (!line) return;
            const msg = JSON.parse(line);
            if (msg.type === 'error') {
              throw new Error(msg.error || '流式推理返回错误');
            }
            if (msg.type === 'chunk') {
              sampleRate = Number(msg.sr) || sampleRate;
              const pcm16 = base64ToInt16(msg.pcm16_b64);
              if (pcm16.length > 0) {
                pcmChunks.push(pcm16);
                totalSamples += pcm16.length;
              }
            } else if (msg.type === 'done') {
              finalMeta = msg;
            }
          };

          if (resp.body && typeof resp.body.getReader === 'function') {
            const reader = resp.body.getReader();
            activeReader = reader;
            const dec = createUtf8StreamDecoder();
            let leftover = '';
            try {
              while (true) {
                if (signal?.aborted || reqCtrl.signal.aborted) {
                  throw makeAbortError();
                }
                const { value, done } = await this._withIdleTimeout(
                  reader.read(),
                  chunkIdleTimeoutMs,
                  triggerIdleAbort,
                );
                if (signal?.aborted || reqCtrl.signal.aborted) {
                  throw makeAbortError();
                }
                if (done) break;
                leftover += dec.decode(value, { stream: true });
                const lines = leftover.split('\n');
                leftover = lines.pop();
                for (const line of lines) {
                  parseNdjsonLine(line);
                }
              }
              leftover += dec.decode();
              if (leftover.trim()) {
                parseNdjsonLine(leftover);
              }
            } finally {
              activeReader = null;
              if (signal?.aborted || reqCtrl.signal.aborted) {
                try {
                  Promise.resolve(reader.cancel()).catch(() => {});
                } catch {}
              }
            }
          } else {
            const rawText = await this._withIdleTimeout(
              resp.text(),
              chunkIdleTimeoutMs,
              triggerIdleAbort,
            );
            for (const line of rawText.split('\n')) {
              parseNdjsonLine(line);
            }
          }

          if (signal?.aborted || reqCtrl.signal.aborted) {
            throw makeAbortError();
          }
          if (totalSamples <= 0) {
            throw new Error('流式合成返回空音频');
          }

          if (dynOpts.isPassthrough) {
            if (!skipReplayWav) {
              arrayBuf = encodeWavBufferFromInt16(pcmChunks, sampleRate);
            }
            const samples = new Float32Array(totalSamples);
            let writeOff = 0;
            for (const c of pcmChunks) {
              for (let i = 0; i < c.length; i++) {
                samples[writeOff++] = c[i] / 32768.0;
              }
            }
            const durationSec = totalSamples / sampleRate;
            pcmInfo = { samples, sampleRate, duration: durationSec };
            meta = {
              gen_time_s: finalMeta?.gen_time_s ?? null,
              duration_s: finalMeta?.duration_s ?? Number(durationSec.toFixed(2)),
              rtf: finalMeta?.rtf ?? null,
              rss_mb: finalMeta?.rss_mb ?? null,
              sr: sampleRate,
              backend: finalMeta?.backend ?? null,
              ttfa_s: finalMeta?.ttfa_s ?? null,
              chunks: finalMeta?.chunks ?? pcmChunks.length,
            };
          } else {
            const mergedRaw16 = new Int16Array(totalSamples);
            let rawOff = 0;
            for (const c of pcmChunks) {
              mergedRaw16.set(c, rawOff);
              rawOff += c.length;
            }
            const useHwStages = Boolean(skipReplayWav);
            dynResult = processFullWavDynamics(mergedRaw16, {
              sampleRate,
              emotion: dynOpts.emotion,
              intensity: dynOpts.intensity,
              flavor: dynOpts.flavor,
              dynamicAudioEnabled: dynOpts.dynamicAudioEnabled,
              masterVolume: dynOpts.masterVolume,
              mode: dynOpts.mode,
              driver: this._outputDriver,
              temperature: dynOpts.temperature,
              topP: dynOpts.topP,
              enableTimeStretch: dynOpts.enableTimeStretch,
              hardwareSpeakerStages: useHwStages,
            });
            const durationSec = dynResult.lipSyncF32.length / sampleRate;
            lipSyncPcmInfo = { samples: dynResult.lipSyncF32, sampleRate, duration: durationSec };
            if (!useHwStages && dynResult.speakerPcm16 && dynResult.speakerF32) {
              arrayBuf = encodeWavBufferFromInt16([dynResult.speakerPcm16], sampleRate);
              speakerPcmInfo = { samples: dynResult.speakerF32, sampleRate, duration: durationSec };
            }
            pcmInfo = lipSyncPcmInfo;
            meta = {
              gen_time_s: finalMeta?.gen_time_s ?? null,
              duration_s: Number(durationSec.toFixed(3)),
              rtf: finalMeta?.rtf ?? null,
              rss_mb: finalMeta?.rss_mb ?? null,
              sr: sampleRate,
              backend: finalMeta?.backend ?? null,
              ttfa_s: finalMeta?.ttfa_s ?? null,
              chunks: finalMeta?.chunks ?? pcmChunks.length,
            };
          }
        }
      }

      if (signal?.aborted || reqCtrl.signal.aborted) {
        throw makeAbortError();
      }

      const wavBlob = arrayBuf && typeof Blob === 'function' ? new Blob([arrayBuf], { type: 'audio/wav' }) : null;
      const effectiveLipPcm = lipSyncPcmInfo || pcmInfo;
      let audioBuffer = null;

      // Build at most ONE native-rate AudioBuffer directly from pre-gain PCM ONLY if an
      // AudioContext already exists and is open (never calling ensureAudioReady / heal).
      if (
        this.audioCtx &&
        this.audioCtx.state !== 'closed' &&
        effectiveLipPcm &&
        effectiveLipPcm.samples &&
        effectiveLipPcm.samples.length > 0 &&
        typeof this.audioCtx.createBuffer === 'function'
      ) {
        try {
          const nativeSr = Math.max(8000, Number(effectiveLipPcm.sampleRate) || 24000);
          audioBuffer = this.audioCtx.createBuffer(1, effectiveLipPcm.samples.length, nativeSr);
          audioBuffer.copyToChannel(effectiveLipPcm.samples, 0);
          audioBuffer._ctxVersion = this._ctxVersion;
        } catch {
          audioBuffer = null;
        }
      }

      if (!audioBuffer && (effectiveLipPcm || speakerPcmInfo)) {
        const refInfo = effectiveLipPcm || speakerPcmInfo;
        // Lightweight descriptor so `prefResult.value.audioBuffer` truthy check passes and
        // `playDecodedBuffer()` materializes a native-rate AudioBuffer lazily on demand.
        audioBuffer = {
          duration: refInfo.duration,
          length: refInfo.samples.length,
          sampleRate: refInfo.sampleRate,
          _pcmFallbackOnly: true,
        };
      }
      if (signal?.aborted || reqCtrl.signal.aborted) {
        throw makeAbortError();
      }

      return {
        audioBuffer,
        lipSyncAudioBuffer: null,
        wavBlob,
        pcmInfo,
        lipSyncPcmInfo: effectiveLipPcm,
        speakerPcmInfo: speakerPcmInfo || pcmInfo,
        dynamicsTelemetry: dynResult ? dynResult.telemetry : null,
        dynamicsProfile: dynResult ? dynResult.profile : null,
        dynamicsEqProfile: dynResult ? dynResult.eqProfile : null,
        bakedMasterVolume: dynOpts.masterVolume,
        meta,
      };
    } catch (err) {
      const isIdleTimeout = Boolean(idleTimedOut || err?.code === 'TTS_IDLE_TIMEOUT');
      if (!isIdleTimeout && ((err && err.name === 'AbortError') || signal?.aborted || reqCtrl.signal.aborted)) {
        throw makeAbortError();
      }
      throw err;
    } finally {
      activeReader = null;
      if (signal) {
        signal.removeEventListener('abort', onExternalAbort);
      }
    }
  }

  /**
   * Play a pre-decoded AudioBuffer through WebAudio using the exact same single native-rate
   * AudioBufferSourceNode -> persistent `voiceSourceBus` hardware graph as `speakStream` (R06),
   * or automatically via native HTML5 `<audio>` (`outputDriver === 'html5'` or fallback).
   */
  async playDecodedBuffer(
    audioBuffer,
    {
      signal = null,
      wavBlob = null,
      pcmInfo = null,
      lipSyncPcmInfo = null,
      lipSyncAudioBuffer = null,
      dynamicsTelemetry = null,
      dynamicsProfile = null,
      dynamicsEqProfile = null,
      eqProfile = null,
      emotionOffsetDb = null,
      emotion = null,
      intensity = null,
      flavor = null,
      mode = null,
      bakedMasterVolume = null,
      onAudioStart = null,
      skipReplayWav = false,
      ephemeralAudio = false,
    } = {},
  ) {
    if (!audioBuffer && !wavBlob && !pcmInfo && !lipSyncPcmInfo) {
      return { ok: false, submitted: false, aborted: Boolean(signal?.aborted) };
    }
    if (signal?.aborted) {
      return { aborted: true };
    }
    this._streamTurnToken += 1;
    this._continuationSession = null;
    this._clearWatchdogTimers();
    this._stopActiveRelay();

    if (this._outputDriver !== 'html5') {
      if (
        this.audioCtx &&
        (this.audioCtx.state === 'suspended' || this.audioCtx.state === 'interrupted')
      ) {
        await this._resumeAudioContextIfNeeded(280);
      }
      if (!this.audioCtx || this.audioCtx.state !== 'running') {
        await this.ensureAudioReady().catch(() => {});
      }
      if (signal?.aborted) {
        return { aborted: true };
      }
    }

    const effectiveLipPcm = lipSyncPcmInfo || pcmInfo;
    let playBuf =
      audioBuffer &&
      !audioBuffer._pcmFallbackOnly &&
      (!audioBuffer._ctxVersion || audioBuffer._ctxVersion === this._ctxVersion)
        ? audioBuffer
        : null;
    if (
      !playBuf &&
      this._outputDriver !== 'html5' &&
      this.audioCtx &&
      this.audioCtx.state === 'running' &&
      effectiveLipPcm &&
      effectiveLipPcm.samples &&
      effectiveLipPcm.samples.length > 0 &&
      typeof this.audioCtx.createBuffer === 'function'
    ) {
      try {
        const nativeSr = Math.max(8000, Number(effectiveLipPcm.sampleRate) || 24000);
        const ramped = applyCosineMicroRamp(effectiveLipPcm.samples, nativeSr, {
          fadeIn: true,
          fadeOut: true,
          rampSec: STREAM_COSINE_RAMP_SEC,
        });
        playBuf = this.audioCtx.createBuffer(1, ramped.length, nativeSr);
        playBuf.copyToChannel(ramped, 0);
        playBuf._ctxVersion = this._ctxVersion;
      } catch {
        playBuf = null;
      }
    }

    const busNode = this._outputDriver !== 'html5' ? this._getBusNode() : null;
    const canUseWebAudio =
      this._outputDriver !== 'html5' &&
      Boolean(playBuf) &&
      Boolean(this.audioCtx && this.audioCtx.state === 'running' && busNode);

    if (dynamicsTelemetry && typeof dynamicsTelemetry === 'object') {
      this._lastDynamicsTelemetry = {
        ...dynamicsTelemetry,
        driver: canUseWebAudio ? 'webaudio' : 'html5',
      };
    }

    // Task 9.5 (BUG 1): Clear residual inter-segment lip-sync mouth envelope before playback starts
    // so prior segment open-mouth state never leaks into the onset of the next segment.
    if (
      this.lipSyncEngine &&
      typeof this.lipSyncEngine.resetSegmentEnvelope === 'function'
    ) {
      this.lipSyncEngine.resetSegmentEnvelope();
    }

    if (!canUseWebAudio) {
      if (wavBlob) {
        this._lastMode = 'dialogue';
        return this._playWavBlobViaHtml5(wavBlob, {
          signal,
          onAudioStart,
          ephemeralAudio,
          pcmInfo: effectiveLipPcm,
          audioBuffer:
            lipSyncAudioBuffer ||
            (playBuf && !playBuf._pcmFallbackOnly ? playBuf : null),
          useReplayEl: false,
        });
      }
      throw makeAutoplayBlockedError();
    }

    let resolvedEmoDb = 0.0;
    if (emotionOffsetDb !== null && emotionOffsetDb !== undefined && Number.isFinite(Number(emotionOffsetDb))) {
      resolvedEmoDb = Number(emotionOffsetDb);
    } else if (this._dynamicAudioEnabled) {
      if (dynamicsProfile && Number.isFinite(Number(dynamicsProfile.emotionOffsetDb))) {
        resolvedEmoDb = Number(dynamicsProfile.emotionOffsetDb);
      } else if (dynamicsTelemetry && Number.isFinite(Number(dynamicsTelemetry.emotionOffsetDb))) {
        resolvedEmoDb = Number(dynamicsTelemetry.emotionOffsetDb);
      }
    }
    let resolvedEqProfile = FLAT_EQ_PROFILE;
    if (eqProfile && typeof eqProfile === 'object') {
      resolvedEqProfile = eqProfile;
    } else if (this._dynamicAudioEnabled) {
      if (dynamicsEqProfile && typeof dynamicsEqProfile === 'object') {
        resolvedEqProfile = dynamicsEqProfile;
      } else if (dynamicsTelemetry && dynamicsTelemetry.eqProfile && typeof dynamicsTelemetry.eqProfile === 'object') {
        resolvedEqProfile = dynamicsTelemetry.eqProfile;
      } else if (dynamicsProfile && dynamicsProfile.eqProfile && typeof dynamicsProfile.eqProfile === 'object') {
        resolvedEqProfile = dynamicsProfile.eqProfile;
      } else if (emotion || flavor || (dynamicsTelemetry && dynamicsTelemetry.mode !== 'direct')) {
        resolvedEqProfile = resolveEmotionEqProfile({
          emotion: emotion ?? dynamicsTelemetry?.emotion ?? 'neutral',
          intensity: intensity ?? dynamicsTelemetry?.intensity ?? 'mid',
          flavor: flavor ?? dynamicsTelemetry?.flavor ?? 'default',
          dynamicAudioEnabled: true,
          mode: mode ?? dynamicsTelemetry?.mode ?? 'dialogue',
        });
      }
    }
    this._syncHardwareSpeakerDynamics(resolvedEmoDb, {
      immediate: true,
      eqProfile: resolvedEqProfile,
    });

    const nowCtx = this.audioCtx.currentTime;
    const safeNext =
      this._nextPlayTime > nowCtx && this._nextPlayTime <= nowCtx + 30 ? this._nextPlayTime : 0;
    const startAt = Math.max(nowCtx + 0.005, safeNext);

    // R06 / B4: Single native-rate AudioBufferSourceNode -> persistent voiceSourceBus
    // (splits in hardware to both speaker destination path and lip-sync analysis path)
    const src = this.audioCtx.createBufferSource();
    src.buffer = playBuf;
    src.connect(busNode);

    this._nextPlayTime = startAt + playBuf.duration;
    const win = this._recordAudibleWindow(startAt, playBuf.duration);
    this._lastMode = 'dialogue';
    this._pendingBlockedBlob = null;

    if (wavBlob && !skipReplayWav && !ephemeralAudio) {
      this._revokeLastDialogueWavUrl();
      const wavUrl = URL.createObjectURL(wavBlob);
      this._lastDialogueWavUrl = wavUrl;
      this._lastWavUrl = wavUrl;
      this._cachePcmForUrl(wavUrl, {
        pcmInfo: effectiveLipPcm,
        audioBuffer: playBuf,
      });
      if (this.replayAudioEl) {
        this.replayAudioEl.src = wavUrl;
      }
    }

    this._activeSources.add(src);
    const expectedRemainingSec = Math.max(
      0,
      win.audEnd - (this.audioCtx ? Number(this.audioCtx.currentTime) || 0 : startAt),
    );
    const maxWallWaitMs = Math.ceil(expectedRemainingSec * 1500 + 1800);

    return new Promise((resolve, reject) => {
      let settled = false;
      let submitted = false;
      let cancelStart = null;
      let tailTimerId = null;
      let wallTimerHandle = null;

      const clearTimers = () => {
        cancelStart?.();
        cancelStart = null;
        if (tailTimerId !== null) {
          clearTimeout(tailTimerId);
          this._audioEndTimers.delete(tailTimerId);
          tailTimerId = null;
        }
        if (wallTimerHandle !== null) {
          wallTimerHandle.cancel();
          this._audioEndTimers.delete(wallTimerHandle);
          wallTimerHandle = null;
        }
      };

      const finish = (aborted = false, { timedOut = false } = {}) => {
        if (settled) return;
        settled = true;
        clearTimers();
        this._playbackWaiters.delete(onWaiterWake);
        if (signal) {
          signal.removeEventListener('abort', onAbort);
        }
        src.onended = null;
        if (aborted || timedOut) {
          try {
            src.stop();
          } catch {}
        }
        this._activeSources.delete(src);
        try {
          src.disconnect();
        } catch {}
        if (this._activeSources.size === 0 && this._audibleEndTime === win.audEnd) {
          this._audibleStartTime = this._audibleEndTime = this._nextPlayTime = 0;
        }
        if (timedOut) {
          this._needsClockCheck = true;
          for (const residual of Array.from(this._activeSources)) {
            try {
              residual.onended = null;
              residual.stop();
              residual.disconnect();
            } catch {}
          }
          this._activeSources.clear();
          this._audibleStartTime = 0;
          this._audibleEndTime = 0;
          this._nextPlayTime = 0;
        }
        this._emitState();
        if (
          !aborted &&
          this._activeSources.size === 0 &&
          !this._streamingActive &&
          !this._continuationSession &&
          !this._hasUnflushedWsola() &&
          !this.isSpeaking()
        ) {
          this._wakePlaybackWaiters('idle');
        }
        resolve({ ok: !aborted && !timedOut, submitted, aborted, driver: 'webaudio', timedOut });
      };

      const onWaiterWake = (reason) => {
        if (reason === 'stop') {
          finish(true);
        }
      };

      const onAbort = () => {
        finish(true);
      };

      src.onended = () => {
        if (settled) return;
        const curTime = this.audioCtx ? this.audioCtx.currentTime : win.audEnd;
        const remainMs = Math.max(
          0,
          Math.round((win.audEnd - curTime + 0.02) * 1000),
        );
        if (remainMs <= 4 || typeof setTimeout !== 'function') {
          finish(false);
        } else {
          tailTimerId = setTimeout(() => {
            if (tailTimerId !== null) {
              this._audioEndTimers.delete(tailTimerId);
              tailTimerId = null;
            }
            finish(false);
          }, remainMs);
          this._audioEndTimers.add(tailTimerId);
        }
      };

      this._playbackWaiters.add(onWaiterWake);
      if (signal) {
        if (signal.aborted) {
          finish(true);
          return;
        }
        signal.addEventListener('abort', onAbort, { once: true });
      }

      try {
        src.start(startAt);
        submitted = true;
        if (typeof setTimeout === 'function') {
          wallTimerHandle = this._scheduleDeadlineTimer(maxWallWaitMs, () => {
            if (wallTimerHandle) {
              this._audioEndTimers.delete(wallTimerHandle);
              wallTimerHandle = null;
            }
            finish(false, { timedOut: true });
          });
          this._audioEndTimers.add(wallTimerHandle);
        }
        const audibleDelayMs = Math.max(
          0,
          Math.round((win.audStart - this.audioCtx.currentTime) * 1000),
        );
        cancelStart = this._scheduleAudioStart(audibleDelayMs, onAudioStart, signal, {
          startAt,
          audibleStartAt: win.audStart,
          outputLatencySec: win.lat,
          driver: 'webaudio',
        }, maxWallWaitMs);
        this._emitState();
      } catch (err) {
        clearTimers();
        this._playbackWaiters.delete(onWaiterWake);
        if (signal) {
          signal.removeEventListener('abort', onAbort);
        }
        src.onended = null;
        this._activeSources.delete(src);
        try {
          src.disconnect();
        } catch {}
        settled = true;
        if (submitted) {
          try { src.stop(); } catch {}
        }
        if (this._activeSources.size === 0 && this._audibleEndTime === win.audEnd) {
          this._audibleStartTime = this._audibleEndTime = this._nextPlayTime = 0;
        }
        if (submitted) {
          resolve({ ok: false, submitted: true, aborted: false });
          return;
        }
        this._emitState();
        if (wavBlob) {
          if (this._lastDynamicsTelemetry) {
            this._lastDynamicsTelemetry = { ...this._lastDynamicsTelemetry, driver: 'html5' };
          }
          this._playWavBlobViaHtml5(wavBlob, {
            signal,
            onAudioStart,
            ephemeralAudio,
            pcmInfo: effectiveLipPcm,
            audioBuffer: playBuf,
          }).then(resolve, reject);
          return;
        }
        reject(err);
      }
    });
  }

  /**
   * Wait until all active Web Audio sources and any playing native `<audio>` elements finish,
   * or until stop() / external AbortSignal fires.
   * CRITICAL (R03 / B1): NEVER resolves early while `_streamingActive`, continuation session
   * is open, WSOLA session is unflushed, or `audioCtx.currentTime < _audibleEndTime`.
   */
  async waitForPlaybackEnd(signal = null) {
    if (signal?.aborted) return;
    const isStillStreamingOrUnflushed = () =>
      Boolean(this._streamingActive || this._continuationSession || this._hasUnflushedWsola());
    const isPastAudibleTail = () => {
      if (!this.audioCtx || this._audibleEndTime <= 0) return true;
      return this.audioCtx.currentTime >= this._audibleEndTime + 0.02;
    };
    const anyHtmlPlaying = () =>
      this._speechAudioPlaying ||
      this._isAnySpeechPoolPlaying() ||
      this._isElemPlaying(this.replayAudioEl);

    if (
      !isStillStreamingOrUnflushed() &&
      this._activeSources.size === 0 &&
      isPastAudibleTail() &&
      !anyHtmlPlaying()
    ) {
      return;
    }

    return new Promise((resolve) => {
      let settled = false;
      const watchedSources = Array.from(this._activeSources);
      const watchedEls = Array.from(
        new Set(
          [...(this._speechAudioPool || []), this._speechAudioEl, this.replayAudioEl].filter(
            Boolean,
          ),
        ),
      );
      let pollId = null;
      let wallTimerHandle = null;
      let lastAudibleEndSeen = this._audibleEndTime;

      const clearWallTimer = () => {
        if (wallTimerHandle !== null) {
          wallTimerHandle.cancel();
          this._audioEndTimers.delete(wallTimerHandle);
          wallTimerHandle = null;
        }
      };

      const computeExpectedRemainingSec = () => {
        let rem = 0;
        if (this.audioCtx && this._audibleEndTime > 0) {
          const cur = Number(this.audioCtx.currentTime) || 0;
          if (this._audibleEndTime > cur) {
            rem = Math.max(rem, this._audibleEndTime - cur);
          }
        }
        for (const el of watchedEls) {
          if (this._isElemPlaying(el)) {
            const dur = Number(el.duration);
            const cur = Number(el.currentTime) || 0;
            if (Number.isFinite(dur) && dur > cur) {
              rem = Math.max(rem, dur - cur);
            } else {
              rem = Math.max(rem, 1.0);
            }
          }
        }
        return Math.max(0, rem);
      };

      const isDone = () => {
        if (signal?.aborted) return true;
        if (isStillStreamingOrUnflushed()) return false;
        if (anyHtmlPlaying()) return false;
        if (this._activeSources.size === 0 && isPastAudibleTail()) return true;
        if (
          this.audioCtx &&
          this.audioCtx.state === 'running' &&
          this._audibleEndTime > 0 &&
          this.audioCtx.currentTime >= this._audibleEndTime + 0.06
        ) {
          return true;
        }
        return false;
      };

      const finish = () => {
        if (settled) return;
        settled = true;
        clearWallTimer();
        if (pollId !== null) {
          clearInterval(pollId);
          pollId = null;
        }
        this._playbackWaiters.delete(onWaiterWake);
        if (signal) {
          signal.removeEventListener('abort', finish);
        }
        for (const src of watchedSources) {
          try {
            src.removeEventListener('ended', onSourceEnded);
          } catch {}
        }
        for (const el of watchedEls) {
          el.removeEventListener('ended', onElemEvent);
          el.removeEventListener('pause', onElemEvent);
        }
        resolve();
      };

      const armWallTimer = () => {
        clearWallTimer();
        if (typeof setTimeout !== 'function') return;
        const expectedRemainingSec = computeExpectedRemainingSec();
        const maxWallWaitMs = Math.ceil(expectedRemainingSec * 1500 + 1800);
        wallTimerHandle = this._scheduleDeadlineTimer(maxWallWaitMs, () => {
          if (wallTimerHandle) {
            this._audioEndTimers.delete(wallTimerHandle);
            wallTimerHandle = null;
          }
          if (settled) return;
          if (
            this._streamingActive &&
            this._audibleEndTime > lastAudibleEndSeen + 0.05
          ) {
            lastAudibleEndSeen = this._audibleEndTime;
            armWallTimer();
            return;
          }
          // Hard anti-deadlock wall-clock timeout: force-clean residual sources and resolve
          this._needsClockCheck = true;
          this._clearWatchdogTimers();
          this._clearAudioStartTimers();
          this._clearAudioEndTimers();
          this._stopActiveRelay();
          this._stopHtml5LipSyncMirror();
          for (const src of Array.from(this._activeSources)) {
            try {
              src.onended = null;
              src.stop();
              src.disconnect();
            } catch {}
          }
          this._activeSources.clear();
          this._streamingActive = false;
          this._continuationSession = null;
          this._speechAudioPlaying = false;
          this._audibleStartTime = 0;
          this._audibleEndTime = 0;
          this._nextPlayTime = 0;
          this._emitState();
          finish();
        });
        this._audioEndTimers.add(wallTimerHandle);
      };

      const onWaiterWake = (reason) => {
        if (reason === 'stop' || isDone()) {
          finish();
        }
      };

      const onSourceEnded = () => {
        if (isDone()) finish();
      };

      const onElemEvent = () => {
        if (isDone()) finish();
      };

      this._playbackWaiters.add(onWaiterWake);

      if (signal) {
        if (signal.aborted) {
          finish();
          return;
        }
        signal.addEventListener('abort', finish, { once: true });
      }

      for (const src of watchedSources) {
        try {
          src.addEventListener('ended', onSourceEnded, { once: true });
        } catch {}
      }

      for (const el of watchedEls) {
        el.addEventListener('ended', onElemEvent);
        el.addEventListener('pause', onElemEvent);
      }

      if (typeof setInterval === 'function') {
        pollId = setInterval(() => {
          if (isDone()) finish();
        }, 60);
      }

      if (isDone()) {
        finish();
      } else {
        armWallTimer();
      }
    });
  }

  async speakFull(payload, opts = {}) {
    this.stop({ resetEngine: true });
    await this.ensureAudioReady().catch(() => {});

    const dynOpts = this._resolveSegmentDynamicsOpts(payload, {
      ...(opts || {}),
      mode: (opts && opts.mode) || 'direct',
    });

    const ctrl = makeAbortController();
    const chunkIdleTimeoutMs =
      opts && Number.isFinite(Number(opts.chunkIdleTimeoutMs))
        ? Number(opts.chunkIdleTimeoutMs)
        : TTS_CHUNK_IDLE_TIMEOUT_MS;
    let idleTimedOut = false;
    const triggerIdleAbort = () => {
      idleTimedOut = true;
      try {
        ctrl.abort();
      } catch {}
    };
    this._abortCtrl = ctrl;
    this._busy = true;
    this._lastMode = 'full';
    this._emitState();

    try {
      const resp = await this._withIdleTimeout(
        fetch('/api/synth/qwen', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(voicePayload(payload, dynOpts)),
          signal: ctrl.signal,
        }),
        chunkIdleTimeoutMs,
        triggerIdleAbort,
      );
      if (!resp.ok) {
        throw await this._buildHttpError(resp);
      }

      let arrayBuf = await this._withIdleTimeout(
        resp.arrayBuffer(),
        chunkIdleTimeoutMs,
        triggerIdleAbort,
      );
      let pcmInfo = null;
      try {
        pcmInfo = extractPcmMonoFromWav(arrayBuf);
      } catch {}

      let lipSyncPcm = pcmInfo;
      if (!dynOpts.isPassthrough && pcmInfo && pcmInfo.samples && pcmInfo.samples.length > 0) {
        const dynRes = processFullWavDynamics(pcmInfo.samples, {
          sampleRate: pcmInfo.sampleRate,
          emotion: dynOpts.emotion,
          intensity: dynOpts.intensity,
          flavor: dynOpts.flavor,
          dynamicAudioEnabled: dynOpts.dynamicAudioEnabled,
          masterVolume: dynOpts.masterVolume,
          mode: dynOpts.mode,
          driver: 'html5',
          temperature: dynOpts.temperature,
          topP: dynOpts.topP,
          enableTimeStretch: dynOpts.enableTimeStretch,
        });
        arrayBuf = encodeWavBufferFromInt16([dynRes.speakerPcm16], pcmInfo.sampleRate);
        lipSyncPcm = {
          samples: dynRes.lipSyncF32,
          sampleRate: pcmInfo.sampleRate,
          duration: dynRes.lipSyncF32.length / pcmInfo.sampleRate,
        };
        this._lastDynamicsTelemetry = { ...dynRes.telemetry, driver: 'html5' };
      }

      const blob = new Blob([arrayBuf], { type: 'audio/wav' });
      const url = URL.createObjectURL(blob);
      this._lastWavUrl = url;
      this._cachePcmForUrl(url, { pcmInfo: lipSyncPcm, audioBuffer: null });

      const genTime = parseFloat(resp.headers.get('X-Gen-Time') || '0') || null;
      const duration = parseFloat(resp.headers.get('X-Audio-Duration') || '0') || null;
      const rtf = parseFloat(resp.headers.get('X-RTF') || '0') || null;
      const rssMb = parseFloat(resp.headers.get('X-RSS-MB') || '0') || null;
      const sr = pcmInfo?.sampleRate || parseInt(resp.headers.get('X-Sample-Rate') || '24000', 10);
      const backend = resp.headers.get('X-Backend') || null;

      let autoplayBlocked = false;
      if (this.replayAudioEl) {
        this.replayAudioEl.muted = false;
        this.replayAudioEl.volume = 1.0;
        this.replayAudioEl.src = url;
        this.replayAudioEl.currentTime = 0;
        try {
          await this.replayAudioEl.play();
          this._startHtml5LipSyncMirror(this.replayAudioEl, lipSyncPcm);
        } catch (playErr) {
          if (playErr && playErr.name === 'NotAllowedError') {
            autoplayBlocked = true;
            this._unlockOnly = false;
            this._pendingBlockedBlob = blob;
            if (typeof this.onAutoplayBlocked === 'function') {
              try {
                this.onAutoplayBlocked({ url });
              } catch {}
            }
          } else {
            throw playErr;
          }
        }
      }
      this._emitState();

      return {
        aborted: false,
        autoplayBlocked,
        url,
        sr,
        ttfa_s: genTime,
        gen_time_s: genTime,
        duration_s: duration,
        rtf,
        rss_mb: rssMb,
        backend,
      };
    } catch (err) {
      const isIdleTimeout = Boolean(idleTimedOut || err?.code === 'TTS_IDLE_TIMEOUT');
      if (!isIdleTimeout && err && err.name === 'AbortError') {
        return { aborted: true };
      }
      throw err;
    } finally {
      if (this._abortCtrl === ctrl) {
        this._abortCtrl = null;
        this._busy = false;
        this._emitState();
      }
    }
  }

  async playDemoSample() {
    this.stop({ resetEngine: true });
    await this.ensureAudioReady().catch(() => {});

    const ctrl = makeAbortController();
    this._abortCtrl = ctrl;
    this._busy = true;
    this._lastMode = 'demo';
    this._emitState();

    try {
      const resp = await fetch('/api/demo_sample', {
        cache: 'no-store',
        signal: ctrl.signal,
      });
      if (!resp.ok) {
        throw new Error(`示例音频不可用 (HTTP ${resp.status})`);
      }
      const sampleName = resp.headers.get('X-Sample-Name') || 'megumin_demo.wav';
      const arrayBuf = await resp.arrayBuffer();
      const blob = new Blob([arrayBuf], { type: 'audio/wav' });
      const url = URL.createObjectURL(blob);
      this._ephemeralUrls.add(url);
      this._lastWavUrl = url;

      let pcmInfo = null;
      try {
        pcmInfo = extractPcmMonoFromWav(arrayBuf);
      } catch {}
      this._cachePcmForUrl(url, { pcmInfo, audioBuffer: null });

      if (this.replayAudioEl) {
        this.replayAudioEl.muted = false;
        this.replayAudioEl.volume = 1.0;
        this.replayAudioEl.src = url;
        this.replayAudioEl.currentTime = 0;
        await this.replayAudioEl.play();
        this._startHtml5LipSyncMirror(this.replayAudioEl, pcmInfo);
      }
      this._emitState();
      return { aborted: false, url, sampleName };
    } catch (err) {
      if (err && err.name === 'AbortError') {
        return { aborted: true };
      }
      throw err;
    } finally {
      if (this._abortCtrl === ctrl) {
        this._abortCtrl = null;
        this._busy = false;
        this._emitState();
      }
    }
  }

  async playAudioUrl(url) {
    if (!url || !this.replayAudioEl) return;
    this.stop({ resetEngine: true });
    await this.ensureAudioReady().catch(() => {});
    this._lastMode = 'replay';

    if (!this._lastDecodedPcmByUrl.has(url)) {
      try {
        const r = await fetch(url);
        if (r.ok) {
          const arr = await r.arrayBuffer();
          this._cachePcmForUrl(url, { pcmInfo: extractPcmMonoFromWav(arr), audioBuffer: null });
        }
      } catch {}
    }

    this.replayAudioEl.muted = false;
    this.replayAudioEl.volume = 1.0;
    this.replayAudioEl.src = url;
    this.replayAudioEl.currentTime = 0;
    await this.replayAudioEl.play();
    this._attachReplayLipSyncIfAvailable();
    this._emitState();
  }
}
