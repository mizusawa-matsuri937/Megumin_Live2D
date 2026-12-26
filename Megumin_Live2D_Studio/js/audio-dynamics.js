/**
 * Megumin Live2D Studio — Pure ES Module Audio Dynamics & Pitch-Preserving WSOLA Engine.
 *
 * Zero DOM / WebAudio top-level globals (100% bare macOS `jsc -m` loadable & testable).
 * Four-stage deterministic 24kHz mono time-domain DSP pipeline:
 *   Stage 1: 24kHz mono WSOLA pitch-preserving time-stretch (0.93x..1.14x, periodic Hann 50% COLA + NCC)
 *   Stage 2: 20ms voiced-frame gated (-32.0 dBFS) RMS loudness equalization -> -18.0 dBFS (+/-9.0 dB clamp)
 *            with pre-gain `lipSyncF32` branch decoupled from emotion offset & masterVolume
 *   Stage 3: Bidirectional (emotion, intensity, flavor) dB offset (-2.5..+4.5 dB) x masterVolume (0.0..1.5)
 *            + restrained 3-band RBJ Audio EQ Cookbook tonal shaping (250 Hz low-shelf, 2 kHz peak, 4 kHz high-shelf)
 *   Stage 4: C1-continuous True-Peak Soft-Knee limiter (knee -3.0 dBFS -> ceiling -1.0 dBFS / 0.89125)
 */

export const TARGET_VOICED_RMS_DBFS = -18.0;
export const VOICED_GATE_DBFS = -32.0;
export const MAX_MAKEUP_GAIN_DB = 9.0;
export const MIN_MAKEUP_GAIN_DB = -9.0;
export const STREAM_SEED_MAX_GAIN_DB = 4.0;
export const STREAM_SHORT_CHUNK_SEC = 0.6;
export const SOFT_KNEE_START_DBFS = -3.0;
export const LIMITER_CEILING_DBFS = -1.0;
export const SOFT_KNEE_CURVE_SAMPLES = 4097;
export const SOFT_KNEE_SHAPER_HEADROOM = 4.0;
export const PRE_SHAPER_SCALE_GAIN = 1 / SOFT_KNEE_SHAPER_HEADROOM;

export const EQ_LOW_SHELF_HZ = 250;
export const EQ_MID_PEAK_HZ = 2000;
export const EQ_MID_PEAK_Q = 1.0;
export const EQ_HIGH_SHELF_HZ = 4000;
export const EQ_MIN_GAIN_DB = -3.0;
export const EQ_MAX_GAIN_DB = 2.5;
export const EQ_BYPASS_EPS_DB = 0.05;

const _SHAPER_CURVE_CACHE = new Map();
const EMPTY_F32 = new Float32Array(0);
const EMPTY_I16 = new Int16Array(0);

const TARGET_RMS_LIN = Math.pow(10, TARGET_VOICED_RMS_DBFS / 20); // ~0.12589254
const GATE_RMS_LIN = Math.pow(10, VOICED_GATE_DBFS / 20);         // ~0.02511886
const GATE_RMS_SQ = GATE_RMS_LIN * GATE_RMS_LIN;
const MAX_GAIN_LIN = Math.pow(10, MAX_MAKEUP_GAIN_DB / 20);       // ~2.81838293
const MIN_GAIN_LIN = Math.pow(10, MIN_MAKEUP_GAIN_DB / 20);       // ~0.35481339
const STREAM_SEED_MAX_GAIN_LIN = Math.pow(10, STREAM_SEED_MAX_GAIN_DB / 20); // ~1.58489319
const KNEE_LIN = Math.pow(10, SOFT_KNEE_START_DBFS / 20);         // ~0.70794578
const CEILING_LIN = Math.pow(10, LIMITER_CEILING_DBFS / 20);      // ~0.89125094
const KNEE_WIDTH = CEILING_LIN - KNEE_LIN;                        // ~0.18330515
const INV_KNEE_WIDTH = 1 / KNEE_WIDTH;
const INV_32768 = 1 / 32768.0;

const MASTER_VOL_MIN = 0.0;
const MASTER_VOL_MAX = 1.5;
const WSOLA_BYPASS_EPS = 0.01;
const _HANN_CACHE = new Map();

function clampVal(v, lo, hi) {
  if (!Number.isFinite(v)) return lo;
  return v < lo ? lo : (v > hi ? hi : v);
}

function nowClockMs() {
  if (typeof performance !== 'undefined' && typeof performance.now === 'function') {
    return performance.now();
  }
  return Date.now();
}

function toFloat32Mono(input) {
  if (!input || !input.length) return new Float32Array(0);
  if (input instanceof Float32Array) return input;
  const n = input.length;
  const out = new Float32Array(n);
  if (input instanceof Int16Array) {
    for (let i = 0; i < n; i += 1) {
      out[i] = input[i] * INV_32768;
    }
    return out;
  }
  for (let i = 0; i < n; i += 1) {
    const v = Number(input[i]);
    out[i] = Number.isFinite(v) ? v : 0;
  }
  return out;
}

function float32ToInt16(f32) {
  const n = f32 ? f32.length : 0;
  const out = new Int16Array(n);
  for (let i = 0; i < n; i += 1) {
    const q = Math.round(f32[i] * 32767);
    out[i] = q > 32767 ? 32767 : (q < -32768 ? -32768 : q);
  }
  return out;
}

function measureVoicedStats(f32, sampleRate = 24000) {
  const n = f32 ? f32.length : 0;
  if (n === 0) {
    return { voicedSumSq: 0, voicedCount: 0, voicedFrames: 0, totalFrames: 0, voicedRms: 0 };
  }
  const frameLen = Math.max(120, Math.round((Number(sampleRate) || 24000) * 0.02));
  let voicedSumSq = 0;
  let voicedCount = 0;
  let voicedFrames = 0;
  let totalFrames = 0;
  for (let start = 0; start < n; start += frameLen) {
    const end = start + frameLen < n ? start + frameLen : n;
    const len = end - start;
    let sq = 0;
    for (let i = start; i < end; i += 1) {
      const s = f32[i];
      sq += s * s;
    }
    totalFrames += 1;
    if (sq >= GATE_RMS_SQ * len) {
      voicedSumSq += sq;
      voicedCount += len;
      voicedFrames += 1;
    }
  }
  return {
    voicedSumSq,
    voicedCount,
    voicedFrames,
    totalFrames,
    voicedRms: voicedCount > 0 ? Math.sqrt(voicedSumSq / voicedCount) : 0,
  };
}

function measureLinearRms(f32) {
  const n = f32 ? f32.length : 0;
  if (n === 0) return 0;
  let sq = 0;
  for (let i = 0; i < n; i += 1) {
    const s = f32[i];
    sq += s * s;
  }
  return Math.sqrt(sq / n);
}

function measurePeakLinear(f32) {
  const n = f32 ? f32.length : 0;
  let peak = 0;
  for (let i = 0; i < n; i += 1) {
    const a = Math.abs(f32[i]);
    if (a > peak) peak = a;
  }
  return peak;
}

function toSafeDbfs(linearVal) {
  if (!Number.isFinite(linearVal) || linearVal <= 1e-9) return -96.0;
  return Number((20 * Math.log10(linearVal)).toFixed(3));
}

/**
 * Resolve emotion-driven speed rate (WSOLA) and loudness offset (dB) from choreography context.
 * Returns `{ speedRate: 1.0, emotionOffsetDb: 0.0 }` whenever dynamic audio is disabled or in direct mode.
 */
export function resolveEmotionAudioProfile(opts = {}) {
  const {
    emotion = 'neutral',
    intensity = 'mid',
    flavor = 'default',
    dynamicAudioEnabled = true,
    mode = 'dialogue',
  } = opts || {};

  const safeMode = typeof mode === 'string' ? mode.trim().toLowerCase() : 'dialogue';
  if (!dynamicAudioEnabled || safeMode === 'direct') {
    return { speedRate: 1.0, emotionOffsetDb: 0.0 };
  }

  const emo = String(emotion || 'neutral').trim().toLowerCase();
  const inten = String(intensity || 'mid').trim().toLowerCase();
  const flv = String(flavor || 'default').trim().toLowerCase();

  let speedRate = 1.0;
  let emotionOffsetDb = 0.0;

  if (flv === 'exhausted') {
    speedRate = 0.93;
    emotionOffsetDb = -2.5;
  } else if (flv === 'chant') {
    speedRate = inten === 'high' ? 1.14 : 1.10;
    emotionOffsetDb = 4.5;
  } else if (flv === 'fierce') {
    speedRate = inten === 'high' ? 1.10 : 1.06;
    emotionOffsetDb = 4.5;
  } else if (emo === 'excited') {
    speedRate = inten === 'high' ? 1.12 : (inten === 'low' ? 1.02 : 1.07);
    emotionOffsetDb = inten === 'high' ? 4.0 : (inten === 'low' ? 1.5 : 2.5);
  } else if (emo === 'angry') {
    speedRate = inten === 'high' ? 1.09 : (inten === 'low' ? 0.98 : 1.05);
    emotionOffsetDb = inten === 'high' ? 3.8 : (inten === 'low' ? 1.5 : 2.4);
  } else if (emo === 'surprised') {
    speedRate = inten === 'high' ? 1.08 : (inten === 'low' ? 1.02 : 1.06);
    emotionOffsetDb = inten === 'high' ? 2.5 : (inten === 'low' ? 0.5 : 1.0);
  } else if (flv === 'gentle') {
    // Preserve sad+low slower cadence (0.95x) while gentle (-1.8 dB) wins over happy/neutral/proud/sad+mid/shy.
    speedRate = emo === 'sad' && inten === 'low' ? 0.95 : 0.96;
    emotionOffsetDb = -1.8;
  } else if (emo === 'happy') {
    speedRate = inten === 'high' ? 1.05 : (inten === 'low' ? 1.00 : 1.03);
    emotionOffsetDb = inten === 'high' ? 1.8 : (inten === 'low' ? 0.5 : 1.2);
  } else if (emo === 'proud') {
    if (inten === 'high') {
      speedRate = 1.00;
      emotionOffsetDb = 2.0;
    } else if (flv === 'smug') {
      speedRate = 0.98;
      emotionOffsetDb = 0.8;
    } else {
      speedRate = inten === 'low' ? 1.00 : 0.99;
      emotionOffsetDb = inten === 'low' ? 0.3 : 1.0;
    }
  } else if (emo === 'sad') {
    if (inten === 'low') {
      speedRate = 0.95;
      emotionOffsetDb = -1.8;
    } else if (inten === 'high') {
      speedRate = 0.94;
      emotionOffsetDb = -0.5;
    } else {
      speedRate = 0.97;
      emotionOffsetDb = -1.5;
    }
  } else if (emo === 'shy') {
    if (flv === 'flustered') {
      speedRate = 1.04;
      emotionOffsetDb = -0.4;
    } else if (inten === 'low') {
      speedRate = 0.96;
      emotionOffsetDb = -1.8;
    } else if (inten === 'high') {
      speedRate = 1.00;
      emotionOffsetDb = -0.5;
    } else {
      speedRate = 0.98;
      emotionOffsetDb = -1.0;
    }
  }

  return { speedRate, emotionOffsetDb };
}

function makeFlatEqProfile() {
  return { lowShelfDb: 0, midPeakDb: 0, highShelfDb: 0, bypassed: true };
}

function roundEqDb(v) {
  const clamped = clampVal(Number(v), EQ_MIN_GAIN_DB, EQ_MAX_GAIN_DB);
  const rounded = (clamped < 0 ? -1 : 1) * (Math.round(Math.abs(clamped) * 100) / 100);
  return rounded === 0 ? 0 : rounded;
}

function normalizeEqProfile(profile) {
  if (!profile || typeof profile !== 'object' || profile.bypassed === true) {
    return makeFlatEqProfile();
  }
  const rawLow = Number(profile.lowShelfDb);
  const rawMid = Number(profile.midPeakDb);
  const rawHigh = Number(profile.highShelfDb);
  const lowShelfDb = Number.isFinite(rawLow) ? roundEqDb(rawLow) : 0;
  const midPeakDb = Number.isFinite(rawMid) ? roundEqDb(rawMid) : 0;
  const highShelfDb = Number.isFinite(rawHigh) ? roundEqDb(rawHigh) : 0;
  if (
    Math.abs(lowShelfDb) < EQ_BYPASS_EPS_DB &&
    Math.abs(midPeakDb) < EQ_BYPASS_EPS_DB &&
    Math.abs(highShelfDb) < EQ_BYPASS_EPS_DB
  ) {
    return makeFlatEqProfile();
  }
  return { lowShelfDb, midPeakDb, highShelfDb, bypassed: false };
}

/**
 * Resolve restrained 3-band RBJ Audio EQ Cookbook tonal shaping gains (dB)
 * strictly clamped to `[-3.0, +2.5] dB`. Returns an exact bypassed profile
 * whenever dynamic audio is disabled, in `direct` mode, or for plain `neutral`.
 */
export function resolveEmotionEqProfile(opts = {}) {
  const {
    emotion = 'neutral',
    intensity = 'mid',
    flavor = 'default',
    dynamicAudioEnabled = true,
    mode = 'dialogue',
  } = opts || {};

  const safeMode = typeof mode === 'string' ? mode.trim().toLowerCase() : 'dialogue';
  if (!dynamicAudioEnabled || safeMode === 'direct') {
    return makeFlatEqProfile();
  }

  const emo = String(emotion || 'neutral').trim().toLowerCase();
  const inten = String(intensity || 'mid').trim().toLowerCase();
  const flv = String(flavor || 'default').trim().toLowerCase();

  if (flv === 'exhausted') {
    return normalizeEqProfile({ lowShelfDb: 1.5, midPeakDb: -0.8, highShelfDb: -2.8 });
  }
  if (flv === 'chant') {
    return normalizeEqProfile({ lowShelfDb: -0.5, midPeakDb: 1.2, highShelfDb: 2.2 });
  }
  if (flv === 'fierce') {
    return normalizeEqProfile({ lowShelfDb: 0.5, midPeakDb: 2.0, highShelfDb: -0.5 });
  }
  if (emo === 'excited') {
    const scale = inten === 'high' ? 1.0 : (inten === 'low' ? 0.6 : 0.85);
    return normalizeEqProfile({
      lowShelfDb: -0.5 * scale,
      midPeakDb: 0.8 * scale,
      highShelfDb: 2.0 * scale,
    });
  }
  if (emo === 'angry') {
    return normalizeEqProfile({ lowShelfDb: 0.5, midPeakDb: 1.8, highShelfDb: -0.6 });
  }
  if (emo === 'surprised') {
    return normalizeEqProfile({ lowShelfDb: -0.5, midPeakDb: 0.6, highShelfDb: 1.6 });
  }
  if (flv === 'gentle') {
    return normalizeEqProfile({ lowShelfDb: 1.2, midPeakDb: -0.5, highShelfDb: -2.0 });
  }
  if (emo === 'happy') {
    return normalizeEqProfile({ lowShelfDb: -0.3, midPeakDb: 0.5, highShelfDb: 1.8 });
  }
  if (emo === 'proud' || flv === 'smug') {
    return normalizeEqProfile({ lowShelfDb: 0.3, midPeakDb: 1.0, highShelfDb: 1.0 });
  }
  if (emo === 'shy') {
    return normalizeEqProfile({ lowShelfDb: 1.0, midPeakDb: -0.4, highShelfDb: -1.8 });
  }
  if (emo === 'sad') {
    return normalizeEqProfile({ lowShelfDb: 1.2, midPeakDb: -0.6, highShelfDb: -2.2 });
  }
  return makeFlatEqProfile();
}

function designRbjBiquad(type, sampleRate, freqHz, gainDb, qVal = EQ_MID_PEAK_Q) {
  if (!Number.isFinite(gainDb) || Math.abs(gainDb) < EQ_BYPASS_EPS_DB) {
    return { active: false, gainDb: 0, b0: 1, b1: 0, b2: 0, a1: 0, a2: 0, z1: 0, z2: 0 };
  }
  const sr = Math.max(8000, Number(sampleRate) || 24000);
  const f0 = clampVal(Number(freqHz) || 1000, 10, sr * 0.45);
  const g = clampVal(Number(gainDb), EQ_MIN_GAIN_DB, EQ_MAX_GAIN_DB);
  const A = Math.pow(10, g / 40);
  const w0 = (2 * Math.PI * f0) / sr;
  const cosW0 = Math.cos(w0);
  const sinW0 = Math.sin(w0);

  let b0 = 1;
  let b1 = 0;
  let b2 = 0;
  let a0 = 1;
  let a1 = 0;
  let a2 = 0;

  if (type === 'lowshelf') {
    // Shelf slope S = 1.0 (matches W3C WebAudio BiquadFilterNode 'lowshelf')
    const alpha = (sinW0 * 0.5) * Math.SQRT2;
    const twoSqrtAAlpha = 2 * Math.sqrt(A) * alpha;
    const ap1 = A + 1;
    const am1 = A - 1;
    b0 = A * (ap1 - am1 * cosW0 + twoSqrtAAlpha);
    b1 = 2 * A * (am1 - ap1 * cosW0);
    b2 = A * (ap1 - am1 * cosW0 - twoSqrtAAlpha);
    a0 = ap1 + am1 * cosW0 + twoSqrtAAlpha;
    a1 = -2 * (am1 + ap1 * cosW0);
    a2 = ap1 + am1 * cosW0 - twoSqrtAAlpha;
  } else if (type === 'highshelf') {
    // Shelf slope S = 1.0 (matches W3C WebAudio BiquadFilterNode 'highshelf')
    const alpha = (sinW0 * 0.5) * Math.SQRT2;
    const twoSqrtAAlpha = 2 * Math.sqrt(A) * alpha;
    const ap1 = A + 1;
    const am1 = A - 1;
    b0 = A * (ap1 + am1 * cosW0 + twoSqrtAAlpha);
    b1 = -2 * A * (am1 + ap1 * cosW0);
    b2 = A * (ap1 + am1 * cosW0 - twoSqrtAAlpha);
    a0 = ap1 - am1 * cosW0 + twoSqrtAAlpha;
    a1 = 2 * (am1 - ap1 * cosW0);
    a2 = ap1 - am1 * cosW0 - twoSqrtAAlpha;
  } else {
    // Peaking EQ (matches W3C WebAudio BiquadFilterNode 'peaking')
    const safeQ = Math.max(0.1, Number(qVal) || EQ_MID_PEAK_Q);
    const alpha = sinW0 / (2 * safeQ);
    b0 = 1 + alpha * A;
    b1 = -2 * cosW0;
    b2 = 1 - alpha * A;
    a0 = 1 + alpha / A;
    a1 = -2 * cosW0;
    a2 = 1 - alpha / A;
  }

  const invA0 = 1 / a0;
  return {
    active: true,
    gainDb: g,
    b0: b0 * invA0,
    b1: b1 * invA0,
    b2: b2 * invA0,
    a1: a1 * invA0,
    a2: a2 * invA0,
    z1: 0,
    z2: 0,
  };
}

function updateBandCoeffsPreservingState(prevBand, type, sampleRate, freqHz, gainDb, qVal) {
  const next = designRbjBiquad(type, sampleRate, freqHz, gainDb, qVal);
  if (prevBand && next.active) {
    next.z1 = prevBand.z1;
    next.z2 = prevBand.z2;
  }
  return next;
}

/**
 * Stateful zero-DOM 3-band RBJ Audio EQ Cookbook biquad filter (Transposed Direct Form II,
 * IEEE-754 float64 state & coefficients). Bands with `|gainDb| < 0.05` are skipped.
 */
export class EmotionEqFilter {
  constructor(opts = {}) {
    const {
      sampleRate = 24000,
      eqProfile = null,
      lowShelfDb = 0,
      midPeakDb = 0,
      highShelfDb = 0,
      bypassed = undefined,
    } = opts || {};

    this.sampleRate = Math.max(8000, Number(sampleRate) || 24000);
    this._low = designRbjBiquad('lowshelf', this.sampleRate, EQ_LOW_SHELF_HZ, 0);
    this._mid = designRbjBiquad('peaking', this.sampleRate, EQ_MID_PEAK_HZ, 0, EQ_MID_PEAK_Q);
    this._high = designRbjBiquad('highshelf', this.sampleRate, EQ_HIGH_SHELF_HZ, 0);
    this.profile = makeFlatEqProfile();
    this.bypassed = true;

    const initial = eqProfile && typeof eqProfile === 'object'
      ? eqProfile
      : { lowShelfDb, midPeakDb, highShelfDb, bypassed };
    this.setProfile(initial, this.sampleRate);
  }

  setProfile(eqProfile, sampleRate = this.sampleRate) {
    const nextSr = Math.max(8000, Number(sampleRate) || this.sampleRate || 24000);
    const next = normalizeEqProfile(eqProfile);
    const srChanged = nextSr !== this.sampleRate;
    if (
      !srChanged &&
      next.bypassed === this.profile.bypassed &&
      next.lowShelfDb === this.profile.lowShelfDb &&
      next.midPeakDb === this.profile.midPeakDb &&
      next.highShelfDb === this.profile.highShelfDb
    ) {
      return this.getProfile();
    }
    this.sampleRate = nextSr;
    this.profile = next;
    this._low = updateBandCoeffsPreservingState(this._low, 'lowshelf', nextSr, EQ_LOW_SHELF_HZ, next.lowShelfDb);
    this._mid = updateBandCoeffsPreservingState(this._mid, 'peaking', nextSr, EQ_MID_PEAK_HZ, next.midPeakDb, EQ_MID_PEAK_Q);
    this._high = updateBandCoeffsPreservingState(this._high, 'highshelf', nextSr, EQ_HIGH_SHELF_HZ, next.highShelfDb);
    this.bypassed = !(this._low.active || this._mid.active || this._high.active);
    return this.getProfile();
  }

  reset() {
    this._low.z1 = 0;
    this._low.z2 = 0;
    this._mid.z1 = 0;
    this._mid.z2 = 0;
    this._high.z1 = 0;
    this._high.z2 = 0;
  }

  isBypassed() {
    return this.bypassed;
  }

  getProfile() {
    return { ...this.profile };
  }

  processSample(sample) {
    let x = Number.isFinite(sample) ? sample : 0;
    if (this.bypassed) return x;
    if (this._low.active) {
      const b = this._low;
      const y = b.b0 * x + b.z1;
      b.z1 = b.b1 * x - b.a1 * y + b.z2;
      b.z2 = b.b2 * x - b.a2 * y;
      x = y;
    }
    if (this._mid.active) {
      const b = this._mid;
      const y = b.b0 * x + b.z1;
      b.z1 = b.b1 * x - b.a1 * y + b.z2;
      b.z2 = b.b2 * x - b.a2 * y;
      x = y;
    }
    if (this._high.active) {
      const b = this._high;
      const y = b.b0 * x + b.z1;
      b.z1 = b.b1 * x - b.a1 * y + b.z2;
      b.z2 = b.b2 * x - b.a2 * y;
      x = y;
    }
    return x;
  }

  processBlock(input, output = null) {
    const n = input ? input.length : 0;
    const dst = output || new Float32Array(n);
    if (n === 0) return dst;
    if (this.bypassed) {
      if (dst !== input) {
        if (dst instanceof Float32Array && input instanceof Float32Array) {
          dst.set(input.subarray(0, n), 0);
        } else {
          for (let i = 0; i < n; i += 1) dst[i] = input[i];
        }
      }
      return dst;
    }

    const low = this._low;
    const mid = this._mid;
    const high = this._high;
    const lowOn = low.active;
    const midOn = mid.active;
    const highOn = high.active;

    const lb0 = low.b0, lb1 = low.b1, lb2 = low.b2, la1 = low.a1, la2 = low.a2;
    let lz1 = low.z1, lz2 = low.z2;
    const mb0 = mid.b0, mb1 = mid.b1, mb2 = mid.b2, ma1 = mid.a1, ma2 = mid.a2;
    let mz1 = mid.z1, mz2 = mid.z2;
    const hb0 = high.b0, hb1 = high.b1, hb2 = high.b2, ha1 = high.a1, ha2 = high.a2;
    let hz1 = high.z1, hz2 = high.z2;

    for (let i = 0; i < n; i += 1) {
      const raw = input[i];
      let x = Number.isFinite(raw) ? raw : 0;
      if (lowOn) {
        const y = lb0 * x + lz1;
        lz1 = lb1 * x - la1 * y + lz2;
        lz2 = lb2 * x - la2 * y;
        x = y;
      }
      if (midOn) {
        const y = mb0 * x + mz1;
        mz1 = mb1 * x - ma1 * y + mz2;
        mz2 = mb2 * x - ma2 * y;
        x = y;
      }
      if (highOn) {
        const y = hb0 * x + hz1;
        hz1 = hb1 * x - ha1 * y + hz2;
        hz2 = hb2 * x - ha2 * y;
        x = y;
      }
      dst[i] = x;
    }

    low.z1 = Math.abs(lz1) < 1e-30 ? 0 : lz1;
    low.z2 = Math.abs(lz2) < 1e-30 ? 0 : lz2;
    mid.z1 = Math.abs(mz1) < 1e-30 ? 0 : mz1;
    mid.z2 = Math.abs(mz2) < 1e-30 ? 0 : mz2;
    high.z1 = Math.abs(hz1) < 1e-30 ? 0 : hz1;
    high.z2 = Math.abs(hz2) < 1e-30 ? 0 : hz2;
    return dst;
  }
}

/**
 * Stateless convenience helper applying the 3-band RBJ emotion EQ to a mono buffer
 * without mutating the input array. Accepts either `eqProfile`, explicit `lowShelfDb` /
 * `midPeakDb` / `highShelfDb`, or `emotion` / `intensity` / `flavor` / `mode` options.
 */
export function applyEmotionEqMono(samples, opts = {}) {
  const f32 = toFloat32Mono(samples);
  if (f32.length === 0) return new Float32Array(0);
  const { sampleRate = 24000, eqProfile = null } = opts || {};
  const hasExplicitGains = Boolean(
    opts && (
      opts.lowShelfDb !== undefined ||
      opts.midPeakDb !== undefined ||
      opts.highShelfDb !== undefined
    ),
  );
  const resolved = eqProfile && typeof eqProfile === 'object'
    ? normalizeEqProfile(eqProfile)
    : (hasExplicitGains ? normalizeEqProfile(opts) : resolveEmotionEqProfile(opts));
  if (resolved.bypassed) {
    return new Float32Array(f32);
  }
  const filter = new EmotionEqFilter({ sampleRate, eqProfile: resolved });
  return filter.processBlock(f32);
}

/**
 * C1-continuous True-Peak Soft-Knee limiter:
 * Linear pass-through for |x| <= -3.0 dBFS (~0.7079), smooth tanh knee approaching
 * ceiling -1.0 dBFS (~0.89125, PCM_16 <= 29205) with zero hard-clipping discontinuity.
 */
export function applySoftKneeLimiterSample(x) {
  if (!Number.isFinite(x)) {
    if (x === Infinity) return CEILING_LIN;
    if (x === -Infinity) return -CEILING_LIN;
    return 0;
  }
  const ax = Math.abs(x);
  if (ax <= KNEE_LIN) return x;
  const sat = KNEE_LIN + KNEE_WIDTH * Math.tanh((ax - KNEE_LIN) / KNEE_WIDTH);
  return x < 0 ? -sat : sat;
}

/**
 * Analytical WaveShaperNode transfer curve matching `applySoftKneeLimiterSample`
 * across `[-headroom, +headroom]` (paired with `preShaperScaleNode.gain = 1 / headroom`
 * so hot signals > 0 dBFS never hit WebAudio's [-1, +1] hard clamp).
 * Default: 4097 samples over ±4.0 headroom (< 0.001 dB parity vs CPU limiter).
 */
export function buildSoftKneeWaveShaperCurve(
  length = SOFT_KNEE_CURVE_SAMPLES,
  headroom = SOFT_KNEE_SHAPER_HEADROOM,
) {
  const n = Math.max(3, Math.floor(Number(length) || SOFT_KNEE_CURVE_SAMPLES));
  const hr = Number.isFinite(Number(headroom)) && Number(headroom) > 0
    ? Number(headroom)
    : SOFT_KNEE_SHAPER_HEADROOM;
  const cacheKey = `${n}:${hr}`;
  let cached = _SHAPER_CURVE_CACHE.get(cacheKey);
  if (!cached) {
    cached = new Float32Array(n);
    const denom = n - 1;
    for (let i = 0; i < n; i += 1) {
      const u = (2 * i) / denom - 1;
      cached[i] = applySoftKneeLimiterSample(u * hr);
    }
    _SHAPER_CURVE_CACHE.set(cacheKey, cached);
  }
  return new Float32Array(cached);
}

/**
 * Apply Stage 3 (optional 3-band RBJ emotion EQ + emotion dB offset x masterVolume) +
 * Stage 4 (Soft-Knee limiter) to pre-gain Float32 PCM (single buffer or array of chunks)
 * producing Int16 PCM for replay WAV / HTML5 fallback with < 0.02 dB parity on the limiter
 * and matching RBJ tonal shaping against the WebAudio Branch B graph.
 */
export function applySpeakerStagesToInt16(
  lipSyncF32OrChunks,
  {
    emotionOffsetDb = 0.0,
    masterVolume = 1.0,
    dynamicAudioEnabled = true,
    eqProfile = null,
    eqFilter = null,
    sampleRate = 24000,
  } = {},
) {
  const chunks = Array.isArray(lipSyncF32OrChunks)
    ? lipSyncF32OrChunks
    : (lipSyncF32OrChunks ? [lipSyncF32OrChunks] : []);
  let total = 0;
  let maxChunkLen = 0;
  for (let c = 0; c < chunks.length; c += 1) {
    if (chunks[c] && chunks[c].length) {
      total += chunks[c].length;
      if (chunks[c].length > maxChunkLen) maxChunkLen = chunks[c].length;
    }
  }
  if (total === 0) return new Int16Array(0);

  const rawVol = masterVolume === null || masterVolume === undefined || masterVolume === ''
    ? 1.0
    : Number(masterVolume);
  const safeVol = Number.isFinite(rawVol) ? clampVal(rawVol, MASTER_VOL_MIN, MASTER_VOL_MAX) : 1.0;
  const dynOn = Boolean(dynamicAudioEnabled);
  const emoDb = dynOn && Number.isFinite(Number(emotionOffsetDb)) ? Number(emotionOffsetDb) : 0.0;
  const postGain = (dynOn ? Math.pow(10, emoDb / 20) : 1.0) * safeVol;
  const out = new Int16Array(total);

  if (postGain <= 0) {
    return out;
  }

  const isBypass = !dynOn && Math.abs(safeVol - 1.0) < 1e-6;
  let w = 0;
  if (isBypass) {
    for (let c = 0; c < chunks.length; c += 1) {
      const arr = chunks[c];
      if (!arr || !arr.length) continue;
      for (let i = 0; i < arr.length; i += 1, w += 1) {
        const s16 = arr[i] * 32767;
        let q = s16 >= 0 ? (s16 + 0.5) | 0 : (s16 - 0.5) | 0;
        if (q > 32767) q = 32767;
        else if (q < -32768) q = -32768;
        out[w] = q;
      }
    }
    return out;
  }

  let activeEq = null;
  let eqScratch = null;
  if (dynOn) {
    if (eqFilter && typeof eqFilter.processBlock === 'function' && !eqFilter.bypassed) {
      activeEq = eqFilter;
    } else if (eqProfile && typeof eqProfile === 'object') {
      const normEq = normalizeEqProfile(eqProfile);
      if (!normEq.bypassed) {
        activeEq = new EmotionEqFilter({ sampleRate, eqProfile: normEq });
      }
    }
    if (activeEq) {
      eqScratch = new Float32Array(maxChunkLen);
    }
  }

  for (let c = 0; c < chunks.length; c += 1) {
    const arr = chunks[c];
    if (!arr || !arr.length) continue;
    const len = arr.length;
    const src = activeEq
      ? activeEq.processBlock(arr, eqScratch.length === len ? eqScratch : eqScratch.subarray(0, len))
      : arr;
    for (let i = 0; i < len; i += 1, w += 1) {
      const scaled = src[i] * postGain;
      const ax = scaled < 0 ? -scaled : scaled;
      let y = scaled;
      if (!(ax <= KNEE_LIN)) {
        if (ax > KNEE_LIN && Number.isFinite(scaled)) {
          const sat = KNEE_LIN + KNEE_WIDTH * Math.tanh((ax - KNEE_LIN) * INV_KNEE_WIDTH);
          y = scaled < 0 ? -sat : sat;
        } else {
          y = applySoftKneeLimiterSample(scaled);
        }
      }
      const s16 = y * 32767;
      let q = s16 >= 0 ? (s16 + 0.5) | 0 : (s16 - 0.5) | 0;
      if (q > 32767) q = 32767;
      else if (q < -32768) q = -32768;
      out[w] = q;
    }
  }
  return out;
}

function getCachedPeriodicHannWindow(winLen) {
  const nLen = Math.max(2, Math.floor(Number(winLen) || 480));
  let cached = _HANN_CACHE.get(nLen);
  if (!cached) {
    cached = new Float32Array(nLen);
    const twoPiOverN = (2 * Math.PI) / nLen;
    for (let n = 0; n < nLen; n += 1) {
      cached[n] = 0.5 * (1 - Math.cos(twoPiOverN * n));
    }
    _HANN_CACHE.set(nLen, cached);
  }
  return cached;
}

// Pre-warm standard 24kHz 20ms Hann window at module evaluation time
getCachedPeriodicHannWindow(480);

function fillPrefixSqInto(buf, len, target) {
  let acc = 0;
  target[0] = 0;
  for (let i = 0; i < len; i += 1) {
    const v = buf[i];
    acc += v * v;
    target[i + 1] = acc;
  }
  return target;
}

function buildPrefixSq(buf, len = buf.length) {
  return fillPrefixSqInto(buf, len, new Float64Array(len + 1));
}

/**
 * Periodic Hann window of even length `winLen`: satisfies exact 50% COLA
 * `w[n] + w[n + winLen/2] === 1.0` for all `0 <= n < winLen/2`.
 */
export function buildPeriodicHannWindow(winLen) {
  return new Float32Array(getCachedPeriodicHannWindow(winLen));
}

/**
 * Zero-dependency 24kHz mono streaming WSOLA pitch-preserving time-scaler
 * with pre-allocated reusable TypedArray pools (zero steady-state GC churn).
 * Maintains cross-chunk residual input buffer and 50%-overlap tail so streaming chunks
 * splice with zero phase discontinuities and < 2.0ms per 0.32s chunk (including cold 1st call).
 */
export class WsolaStreamer {
  constructor(opts = {}) {
    const { sampleRate = 24000, rate = 1.0 } = opts || {};
    this.sampleRate = Math.max(8000, Number(sampleRate) || 24000);
    this.rate = clampVal(Number(rate) || 1.0, 0.75, 1.35);
    this.bypass = Math.abs(this.rate - 1.0) < WSOLA_BYPASS_EPS;

    const halfHop = Math.max(64, Math.round(this.sampleRate * 0.01)); // 240 @ 24kHz (10ms)
    this.hopS = halfHop;
    this.winLen = halfHop * 2;                                        // 480 @ 24kHz (20ms)
    this.searchDelta = Math.max(16, Math.round(this.sampleRate * 0.006)); // 144 @ 24kHz (+/-6ms)
    this.window = getCachedPeriodicHannWindow(this.winLen);

    const initialInCap = Math.max(this.winLen * 8, Math.round(this.sampleRate * 0.75));
    const initialOutCap = Math.max(this.hopS * 32, Math.round(this.sampleRate * 0.85));
    this._inPool = new Float32Array(initialInCap);
    this._inLen = 0;
    this._prefixSqPool = new Float64Array(initialInCap + 1);
    this._outPool = new Float32Array(initialOutCap);
    this._poolAllocCount = 0;

    this._overlapTail = new Float32Array(this.hopS);
    this._primed = false;
    this._prevChosenPos = 0;
    this._nominalPos = 0;
  }

  get _inBuf() {
    return this._inPool.subarray(0, this._inLen);
  }

  get _prefixSq() {
    return this._prefixSqPool;
  }

  get _outBuf() {
    return this._outPool;
  }

  hasUnflushedAudio() {
    return !this.bypass && (this._primed || this._inLen > 0);
  }

  getPoolStats() {
    return {
      inCapacity: this._inPool.length,
      prefixSqCapacity: this._prefixSqPool.length,
      outCapacity: this._outPool.length,
      inLen: this._inLen,
      poolAllocCount: this._poolAllocCount,
    };
  }

  _ensureInCapacity(needed) {
    if (needed <= this._inPool.length) return;
    let nextCap = this._inPool.length > 0 ? this._inPool.length : 4096;
    while (nextCap < needed) nextCap *= 2;
    const grownIn = new Float32Array(nextCap);
    if (this._inLen > 0) {
      grownIn.set(this._inPool.subarray(0, this._inLen), 0);
    }
    this._inPool = grownIn;
    this._prefixSqPool = new Float64Array(nextCap + 1);
    this._poolAllocCount += 1;
  }

  _ensurePrefixSqCapacity(neededPlusOne) {
    if (neededPlusOne <= this._prefixSqPool.length) return;
    let nextCap = this._prefixSqPool.length > 0 ? this._prefixSqPool.length : 4097;
    while (nextCap < neededPlusOne) nextCap *= 2;
    this._prefixSqPool = new Float64Array(nextCap);
    this._poolAllocCount += 1;
  }

  _ensureOutCapacity(needed) {
    if (needed <= this._outPool.length) return;
    let nextCap = this._outPool.length > 0 ? this._outPool.length : 4096;
    while (nextCap < needed) nextCap *= 2;
    this._outPool = new Float32Array(nextCap);
    this._poolAllocCount += 1;
  }

  _appendInputSamples(inputSamples) {
    const n = inputSamples.length;
    const needed = this._inLen + n;
    this._ensureInCapacity(needed);
    const dst = this._inPool;
    const offset = this._inLen;
    if (inputSamples instanceof Float32Array) {
      dst.set(inputSamples, offset);
    } else if (inputSamples instanceof Int16Array) {
      for (let i = 0; i < n; i += 1) {
        dst[offset + i] = inputSamples[i] * INV_32768;
      }
    } else {
      for (let i = 0; i < n; i += 1) {
        const v = Number(inputSamples[i]);
        dst[offset + i] = Number.isFinite(v) ? v : 0;
      }
    }
    this._inLen = needed;
  }

  reset() {
    this._inLen = 0;
    this._overlapTail.fill(0);
    this._primed = false;
    this._prevChosenPos = 0;
    this._nominalPos = 0;
  }

  _findBestOffset(nomPos, buf = this._inPool, prefixSq = null, bufLen = null) {
    const L = this.hopS;
    const N = this.winLen;
    const activeLen = bufLen === null ? (buf === this._inPool ? this._inLen : buf.length) : bufLen;
    const maxValid = activeLen - N;
    if (maxValid <= 0) return 0;

    let clampedNom = Math.round(nomPos);
    if (clampedNom < 0) clampedNom = 0;
    else if (clampedNom > maxValid) clampedNom = maxValid;

    const tplStart = this._prevChosenPos + L;
    if (tplStart < 0 || tplStart + L > activeLen) return clampedNom;

    let pSq = prefixSq;
    if (!pSq) {
      this._ensurePrefixSqCapacity(activeLen + 1);
      pSq = fillPrefixSqInto(buf, activeLen, this._prefixSqPool);
    }
    const tplEnergy = pSq[tplStart + L] - pSq[tplStart];
    if (tplEnergy < 1e-10) return clampedNom;

    const delta = this.searchDelta;
    const minPos = clampedNom > delta ? clampedNom - delta : 0;
    const maxPos = clampedNom + delta < maxValid ? clampedNom + delta : maxValid;
    let bestPos = clampedNom;
    let bestSignedSq = -Infinity;

    // Stage 1 coarse scan: cand stride 4, k stride 4 (6 kHz effective rate -> Nyquist 3 kHz,
    // covering F0 + F1/F2/F3), 4x-unrolled inner dot product with O(1) prefixSq energy.
    const coarseLimit = L - 13;
    for (let cand = minPos; cand <= maxPos; cand += 4) {
      let dot = 0;
      let tIdx = tplStart;
      let cIdx = cand;
      let k = 0;
      for (; k <= coarseLimit; k += 16) {
        dot +=
          buf[tIdx] * buf[cIdx] +
          buf[tIdx + 4] * buf[cIdx + 4] +
          buf[tIdx + 8] * buf[cIdx + 8] +
          buf[tIdx + 12] * buf[cIdx + 12];
        tIdx += 16;
        cIdx += 16;
      }
      for (; k < L; k += 4) {
        dot += buf[tIdx] * buf[cIdx];
        tIdx += 4;
        cIdx += 4;
      }
      const ce = pSq[cand + L] - pSq[cand];
      const cEnergy = ce > 0 ? ce : 0;
      const signedSq = (dot >= 0 ? dot * dot : -(dot * dot)) / (cEnergy + 1e-12);
      if (signedSq > bestSignedSq) {
        bestSignedSq = signedSq;
        bestPos = cand;
      }
    }

    // Stage 2 fine refinement: +/-3 samples at stride 1, k stride 2 (12 kHz effective rate),
    // 4x-unrolled dot product with exact O(1) prefixSq energy (sqrt-free monotonic NCC metric).
    const fineLo = bestPos - 3 > minPos ? bestPos - 3 : minPos;
    const fineHi = bestPos + 3 < maxPos ? bestPos + 3 : maxPos;
    const fineLimit = L - 7;
    let bestFineMetric = -Infinity;
    for (let cand = fineLo; cand <= fineHi; cand += 1) {
      let dot = 0;
      let tIdx = tplStart;
      let cIdx = cand;
      let k = 0;
      for (; k <= fineLimit; k += 8) {
        dot +=
          buf[tIdx] * buf[cIdx] +
          buf[tIdx + 2] * buf[cIdx + 2] +
          buf[tIdx + 4] * buf[cIdx + 4] +
          buf[tIdx + 6] * buf[cIdx + 6];
        tIdx += 8;
        cIdx += 8;
      }
      for (; k < L; k += 2) {
        dot += buf[tIdx] * buf[cIdx];
        tIdx += 2;
        cIdx += 2;
      }
      const ce = pSq[cand + L] - pSq[cand];
      const cEnergy = ce > 0 ? ce : 0;
      const metric = (dot >= 0 ? dot * dot : -(dot * dot)) / (cEnergy + 1e-12);
      if (metric > bestFineMetric) {
        bestFineMetric = metric;
        bestPos = cand;
      }
    }
    return bestPos;
  }

  pushChunk(inputSamples, { zeroCopy = false } = {}) {
    if (!inputSamples || inputSamples.length === 0) {
      return zeroCopy ? EMPTY_F32 : new Float32Array(0);
    }
    if (this.bypass) {
      const n = inputSamples.length;
      if (zeroCopy) {
        this._ensureOutCapacity(n);
        const dst = this._outPool;
        if (inputSamples instanceof Float32Array) {
          dst.set(inputSamples, 0);
        } else if (inputSamples instanceof Int16Array) {
          for (let i = 0; i < n; i += 1) dst[i] = inputSamples[i] * INV_32768;
        } else {
          for (let i = 0; i < n; i += 1) {
            const v = Number(inputSamples[i]);
            dst[i] = Number.isFinite(v) ? v : 0;
          }
        }
        return dst.subarray(0, n);
      }
      const f32 = toFloat32Mono(inputSamples);
      return inputSamples instanceof Float32Array ? new Float32Array(f32) : f32;
    }

    this._appendInputSamples(inputSamples);

    const H = this.hopS;
    const N = this.winLen;
    const w = this.window;
    const hopA = H * this.rate;
    const maxNeeded = this._inLen;

    if (!this._primed && maxNeeded < N) {
      return zeroCopy ? EMPTY_F32 : new Float32Array(0);
    }

    const estBlocks = Math.max(4, Math.ceil((maxNeeded + N) / Math.max(1, hopA)) + 4);
    this._ensureOutCapacity(estBlocks * H);
    const buf = this._inPool;
    const outBuf = this._outPool;
    let outWrite = 0;

    if (!this._primed) {
      for (let i = 0; i < H; i += 1) {
        outBuf[i] = buf[i];
        this._overlapTail[i] = buf[H + i] * w[H + i];
      }
      outWrite = H;
      this._primed = true;
      this._prevChosenPos = 0;
      this._nominalPos = hopA;
    }

    const tail = this._overlapTail;
    const delta = this.searchDelta;
    let prefixSq = null;
    if (Math.round(this._nominalPos) + delta + N <= maxNeeded) {
      this._ensurePrefixSqCapacity(maxNeeded + 1);
      prefixSq = fillPrefixSqInto(buf, maxNeeded, this._prefixSqPool);
    }

    while (Math.round(this._nominalPos) + delta + N <= maxNeeded) {
      const chosen = this._findBestOffset(this._nominalPos, buf, prefixSq, maxNeeded);
      for (let i = 0; i < H; i += 1) {
        outBuf[outWrite + i] = tail[i] + buf[chosen + i] * w[i];
        tail[i] = buf[chosen + H + i] * w[H + i];
      }
      outWrite += H;
      this._prevChosenPos = chosen;
      this._nominalPos += hopA;
    }

    const safeDrop = Math.max(
      0,
      Math.min(
        this._prevChosenPos,
        Math.floor(this._nominalPos) - delta - H,
      ),
    );
    if (safeDrop > 0) {
      buf.copyWithin(0, safeDrop, maxNeeded);
      this._inLen = maxNeeded - safeDrop;
      this._prevChosenPos -= safeDrop;
      this._nominalPos -= safeDrop;
    }

    return zeroCopy ? outBuf.subarray(0, outWrite) : outBuf.slice(0, outWrite);
  }

  processChunk(inputSamples, opts) {
    return this.pushChunk(inputSamples, opts);
  }

  flush({ zeroCopy = false } = {}) {
    if (this.bypass) return zeroCopy ? EMPTY_F32 : new Float32Array(0);
    const activeLen = this._inLen;
    if (!this._primed) {
      if (activeLen === 0) return zeroCopy ? EMPTY_F32 : new Float32Array(0);
      this._ensureOutCapacity(activeLen);
      this._outPool.set(this._inPool.subarray(0, activeLen), 0);
      this._inLen = 0;
      return zeroCopy ? this._outPool.subarray(0, activeLen) : this._outPool.slice(0, activeLen);
    }

    const H = this.hopS;
    const N = this.winLen;
    const w = this.window;
    const hopA = H * this.rate;
    const buf = this._inPool;
    const tail = this._overlapTail;

    const estBlocks = Math.max(2, Math.ceil((activeLen + N) / Math.max(1, hopA)) + 3);
    this._ensureOutCapacity(estBlocks * H);
    const outBuf = this._outPool;
    let outWrite = 0;

    let prefixSq = null;
    if (Math.round(this._nominalPos) + N <= activeLen) {
      this._ensurePrefixSqCapacity(activeLen + 1);
      prefixSq = fillPrefixSqInto(buf, activeLen, this._prefixSqPool);
    }

    while (Math.round(this._nominalPos) + N <= activeLen) {
      const chosen = Math.max(
        0,
        Math.min(activeLen - N, this._findBestOffset(this._nominalPos, buf, prefixSq, activeLen)),
      );
      for (let i = 0; i < H; i += 1) {
        outBuf[outWrite + i] = tail[i] + buf[chosen + i] * w[i];
        tail[i] = buf[chosen + H + i] * w[H + i];
      }
      outWrite += H;
      this._prevChosenPos = chosen;
      this._nominalPos += hopA;
    }

    for (let i = 0; i < H; i += 1) {
      outBuf[outWrite + i] = tail[i];
    }
    outWrite += H;

    this._overlapTail.fill(0);
    this._inLen = 0;
    this._primed = false;
    this._prevChosenPos = 0;
    this._nominalPos = 0;

    return zeroCopy ? outBuf.subarray(0, outWrite) : outBuf.slice(0, outWrite);
  }

  _stretchFull(f32, zeroCopyReturn = false) {
    const n = f32.length;
    if (n === 0) return zeroCopyReturn ? EMPTY_F32 : new Float32Array(0);
    if (this.bypass) return zeroCopyReturn ? f32 : new Float32Array(f32);
    const H = this.hopS;
    const N = this.winLen;
    if (n < N) return zeroCopyReturn ? f32 : new Float32Array(f32);

    const w = this.window;
    const hopA = H * this.rate;
    const estBlocks = Math.max(4, Math.ceil((n + N) / Math.max(1, hopA)) + 3);
    this._ensureOutCapacity(estBlocks * H);
    const outBuf = this._outPool;
    const tail = this._overlapTail;

    for (let i = 0; i < H; i += 1) {
      outBuf[i] = f32[i];
      tail[i] = f32[H + i] * w[H + i];
    }
    let outWrite = H;
    this._prevChosenPos = 0;
    let nomPos = hopA;
    this._ensurePrefixSqCapacity(n + 1);
    const prefixSq = fillPrefixSqInto(f32, n, this._prefixSqPool);

    while (Math.round(nomPos) + N <= n) {
      const chosen = this._findBestOffset(nomPos, f32, prefixSq, n);
      for (let i = 0; i < H; i += 1) {
        outBuf[outWrite + i] = tail[i] + f32[chosen + i] * w[i];
        tail[i] = f32[chosen + H + i] * w[H + i];
      }
      outWrite += H;
      this._prevChosenPos = chosen;
      nomPos += hopA;
    }

    for (let i = 0; i < H; i += 1) {
      outBuf[outWrite + i] = tail[i];
    }
    outWrite += H;

    return zeroCopyReturn ? outBuf.subarray(0, outWrite) : outBuf.slice(0, outWrite);
  }
}

/**
 * Full-utterance 24kHz mono pitch-preserving WSOLA time-stretch convenience wrapper.
 */
export function timeStretchMonoWsola(samples, rate = 1.0, sampleRate = 24000) {
  if (!samples || samples.length === 0) return new Float32Array(0);
  const f32 = toFloat32Mono(samples);
  const safeRate = clampVal(Number(rate) || 1.0, 0.75, 1.35);
  if (Math.abs(safeRate - 1.0) < WSOLA_BYPASS_EPS) {
    return new Float32Array(f32);
  }
  const streamer = new WsolaStreamer({ sampleRate, rate: safeRate });
  return streamer._stretchFull(f32, false);
}

/**
 * Two-pass voiced-frame gated RMS loudness normalization for full mono buffers.
 * Excludes silence/breath frames below -32.0 dBFS, normalizes active speech to -18.0 dBFS,
 * and clamps makeup gain to [-9.0, +9.0] dB (returns 0 dB gain if no voiced frames exist).
 */
export function normalizeVoicedRmsMono(samples, sampleRate = 24000) {
  const f32 = toFloat32Mono(samples);
  const n = f32.length;
  if (n === 0) {
    return {
      normalized: new Float32Array(0),
      appliedGainDb: 0,
      voicedRmsDbfs: -96,
      voicedFrames: 0,
      totalFrames: 0,
    };
  }
  const stats = measureVoicedStats(f32, sampleRate);
  if (stats.voicedCount === 0) {
    return {
      normalized: new Float32Array(f32),
      appliedGainDb: 0,
      voicedRmsDbfs: -96,
      voicedFrames: 0,
      totalFrames: stats.totalFrames,
    };
  }

  const rawGain = clampVal(TARGET_RMS_LIN / Math.max(1e-7, stats.voicedRms), MIN_GAIN_LIN, MAX_GAIN_LIN);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i += 1) {
    out[i] = f32[i] * rawGain;
  }
  return {
    normalized: out,
    appliedGainDb: Number((20 * Math.log10(rawGain)).toFixed(3)),
    voicedRmsDbfs: Number((20 * Math.log10(stats.voicedRms)).toFixed(3)),
    voicedFrames: stats.voicedFrames,
    totalFrames: stats.totalFrames,
  };
}

/**
 * Stateful streaming voiced-frame gated RMS normalizer with:
 *   - First-voiced-chunk immediate gain initialization (zero onset jump / pumping)
 *   - 20ms subframe voiced energy tracking (leaky window)
 *   - Asymmetric envelope smoothing (35ms attack / 160ms release)
 *   - Gain freeze on silence/breath frames (< -32.0 dBFS)
 *   - Per-sample linear gain interpolation (zero zipper noise)
 */
export class StreamingVoicedRmsNormalizer {
  constructor(opts = {}) {
    const {
      sampleRate = 24000,
      attackSec = 0.035,
      releaseSec = 0.160,
      windowSec = 0.9,
    } = opts || {};

    this.sampleRate = Math.max(8000, Number(sampleRate) || 24000);
    this.frameLen = Math.max(120, Math.round(this.sampleRate * 0.02)); // 480 @ 24kHz
    this.attackSec = Math.max(0.005, Number(attackSec) || 0.035);
    this.releaseSec = Math.max(0.02, Number(releaseSec) || 0.160);
    this.windowSec = Math.max(0.2, Number(windowSec) || 0.9);

    this.reset();
  }

  reset() {
    this._initialized = false;
    this._currentGain = 1.0;
    this._leakySumSq = 0;
    this._leakySamples = 0;
    this._totalInputVoicedSq = 0;
    this._totalInputVoicedSamples = 0;
    this._appliedGainDb = 0;
  }

  pushChunk(samples) {
    const f32 = toFloat32Mono(samples);
    const n = f32.length;
    if (n === 0) {
      return {
        normalized: new Float32Array(0),
        appliedGainDb: this._appliedGainDb,
        voicedRmsDbfs: this._totalInputVoicedSamples > 0
          ? toSafeDbfs(Math.sqrt(this._totalInputVoicedSq / this._totalInputVoicedSamples))
          : -96,
      };
    }

    const frameLen = this.frameLen;
    const sr = this.sampleRate;
    const out = new Float32Array(n);
    let chunkVoicedSq = 0;
    let chunkVoicedSamples = 0;

    // Pre-scan frame energies once when uninitialized so onset seeds accurately without double scanning.
    // Clamp streaming short first-chunk (< 0.6s) seedGain ceiling to +4.0 dB across the initial short
    // chunk so initial breath/quantization noise plus emotion gain cannot spike into the soft clipper.
    const chunkSec = n / sr;
    const isShortSeedChunk = !this._initialized && chunkSec < STREAM_SHORT_CHUNK_SEC;
    const chunkMaxGainLin = isShortSeedChunk ? STREAM_SEED_MAX_GAIN_LIN : MAX_GAIN_LIN;
    let seedGain = null;
    let seedRms = 0;
    let preFrameSq = null;
    if (!this._initialized) {
      const numFrames = Math.ceil(n / frameLen);
      preFrameSq = new Float64Array(numFrames);
      let vSq = 0;
      let vCnt = 0;
      for (let f = 0, start = 0; start < n; f += 1, start += frameLen) {
        const end = start + frameLen < n ? start + frameLen : n;
        const len = end - start;
        let sq = 0;
        for (let i = start; i < end; i += 1) {
          const s = f32[i];
          sq += s * s;
        }
        preFrameSq[f] = sq;
        if (sq >= GATE_RMS_SQ * len) {
          vSq += sq;
          vCnt += len;
        }
      }
      if (vCnt > 0) {
        seedRms = Math.sqrt(vSq / vCnt);
        seedGain = clampVal(TARGET_RMS_LIN / Math.max(1e-7, seedRms), MIN_GAIN_LIN, chunkMaxGainLin);
      }
    }

    for (let f = 0, start = 0; start < n; f += 1, start += frameLen) {
      const end = start + frameLen < n ? start + frameLen : n;
      const len = end - start;
      const frameSec = len / sr;

      let sq = 0;
      if (preFrameSq !== null) {
        sq = preFrameSq[f];
      } else {
        for (let i = start; i < end; i += 1) {
          const s = f32[i];
          sq += s * s;
        }
      }
      const isVoiced = sq >= GATE_RMS_SQ * len;

      const prevGain = this._currentGain;
      let nextGain = prevGain;

      if (isVoiced) {
        chunkVoicedSq += sq;
        chunkVoicedSamples += len;
        this._totalInputVoicedSq += sq;
        this._totalInputVoicedSamples += len;

        if (!this._initialized) {
          this._initialized = true;
          const initRms = seedRms > 0 ? seedRms : Math.sqrt(sq / len);
          const initGain = seedGain !== null
            ? seedGain
            : clampVal(TARGET_RMS_LIN / Math.max(1e-7, initRms), MIN_GAIN_LIN, chunkMaxGainLin);
          this._leakySumSq = initRms * initRms * len;
          this._leakySamples = len;
          this._currentGain = initGain;
          // Short 2ms onset ramp at the very first voiced boundary to prevent step clicks
          const rampLen = Math.min(len, Math.max(1, Math.round(sr * 0.002)));
          const invRamp = 1 / rampLen;
          for (let i = 0; i < rampLen; i += 1) {
            const g = prevGain + (initGain - prevGain) * ((i + 1) * invRamp);
            out[start + i] = f32[start + i] * g;
          }
          for (let i = rampLen; i < len; i += 1) {
            out[start + i] = f32[start + i] * initGain;
          }
          this._appliedGainDb = Number((20 * Math.log10(initGain)).toFixed(3));
          continue;
        }

        const decay = Math.exp(-frameSec / this.windowSec);
        this._leakySumSq = this._leakySumSq * decay + sq;
        this._leakySamples = this._leakySamples * decay + len;
        const estVoicedRms = Math.sqrt(this._leakySumSq / Math.max(1, this._leakySamples));
        const targetGain = clampVal(
          TARGET_RMS_LIN / Math.max(1e-7, estVoicedRms),
          MIN_GAIN_LIN,
          chunkMaxGainLin,
        );

        const tc = targetGain < prevGain ? this.attackSec : this.releaseSec;
        const alpha = 1 - Math.exp(-frameSec / tc);
        nextGain = clampVal(prevGain + (targetGain - prevGain) * alpha, MIN_GAIN_LIN, chunkMaxGainLin);
        this._currentGain = nextGain;
        this._appliedGainDb = Number((20 * Math.log10(nextGain)).toFixed(3));
      }

      // Per-sample linear gain interpolation across the 20ms frame (zero zipper noise)
      if (Math.abs(nextGain - prevGain) < 1e-6) {
        for (let i = start; i < end; i += 1) {
          out[i] = f32[i] * nextGain;
        }
      } else {
        const step = (nextGain - prevGain) / len;
        let g = prevGain;
        for (let i = start; i < end; i += 1) {
          g += step;
          out[i] = f32[i] * g;
        }
      }
    }

    const inputVoicedDbfs = this._totalInputVoicedSamples > 0
      ? toSafeDbfs(Math.sqrt(this._totalInputVoicedSq / this._totalInputVoicedSamples))
      : -96;

    return {
      normalized: out,
      appliedGainDb: this._appliedGainDb,
      voicedRmsDbfs: inputVoicedDbfs,
      chunkVoicedSq,
      chunkVoicedSamples,
    };
  }

  processChunk(samples) {
    return this.pushChunk(samples);
  }

  getStats() {
    const voicedRms = this._totalInputVoicedSamples > 0
      ? Math.sqrt(this._totalInputVoicedSq / this._totalInputVoicedSamples)
      : 0;
    return {
      initialized: this._initialized,
      appliedGainDb: this._appliedGainDb,
      inputVoicedRmsDbfs: voicedRms > 0 ? toSafeDbfs(voicedRms) : null,
    };
  }
}

// The 44.1 kHz JP-Extra source already renders emotion and tempo. Applying
// Qwen's WSOLA, RMS makeup and extra EQ/gain would color it a second time.
// Use the decoded source rate so a Japanese 24 kHz fallback keeps Qwen's DSP.
function applyEmotionDynamics(enabled, sampleRate) {
  return Boolean(enabled) && sampleRate !== 44100;
}

/**
 * Stateful streaming 4-stage audio dynamics session for `speakStream` NDJSON chunks.
 * Produces synchronized `speakerF32` / `speakerPcm16` (Stage 1-4) and pre-gain `lipSyncF32` (Stage 1-2).
 */
export class AudioDynamicsSession {
  constructor(opts = {}) {
    const {
      sampleRate = 24000,
      emotion = 'neutral',
      intensity = 'mid',
      flavor = 'default',
      dynamicAudioEnabled = true,
      masterVolume = 1.0,
      mode = 'dialogue',
      driver = 'auto',
      temperature = 0.7,
      topP = 0.85,
      enableTimeStretch = true,
      hardwareSpeakerStages = false,
    } = opts || {};

    this.sampleRate = Math.max(8000, Number(sampleRate) || 24000);
    this.emotion = String(emotion || 'neutral').trim().toLowerCase();
    this.intensity = String(intensity || 'mid').trim().toLowerCase();
    this.flavor = String(flavor || 'default').trim().toLowerCase();
    this.mode = typeof mode === 'string' ? mode.trim().toLowerCase() : 'dialogue';
    this.driver = driver || 'auto';
    this.dynamicAudioEnabled = applyEmotionDynamics(dynamicAudioEnabled, this.sampleRate);
    const rawVol = masterVolume === null || masterVolume === undefined || masterVolume === '' ? 1.0 : Number(masterVolume);
    this.masterVolume = Number.isFinite(rawVol) ? clampVal(rawVol, MASTER_VOL_MIN, MASTER_VOL_MAX) : 1.0;
    this.enableTimeStretch = enableTimeStretch !== false;
    this.hardwareSpeakerStages = Boolean(hardwareSpeakerStages);
    this.temperature = Number.isFinite(Number(temperature)) ? Number(temperature) : 0.7;
    this.topP = Number.isFinite(Number(topP)) ? Number(topP) : 0.85;

    this.profile = resolveEmotionAudioProfile({
      emotion: this.emotion,
      intensity: this.intensity,
      flavor: this.flavor,
      dynamicAudioEnabled: this.dynamicAudioEnabled,
      mode: this.mode,
    });
    this.eqProfile = resolveEmotionEqProfile({
      emotion: this.emotion,
      intensity: this.intensity,
      flavor: this.flavor,
      dynamicAudioEnabled: this.dynamicAudioEnabled,
      mode: this.mode,
    });

    const effectiveRate = this.enableTimeStretch ? this.profile.speedRate : 1.0;
    this._wsola = new WsolaStreamer({ sampleRate: this.sampleRate, rate: effectiveRate });
    this._normalizer = new StreamingVoicedRmsNormalizer({ sampleRate: this.sampleRate });
    this._eqFilter = new EmotionEqFilter({ sampleRate: this.sampleRate, eqProfile: this.eqProfile });

    this._totalProcessingMs = 0;
    this._peakLinear = 0;
    this._lipSyncSumSq = 0;
    this._lipSyncSamples = 0;
    this._inputVoicedSq = 0;
    this._inputVoicedSamples = 0;
    this._lastNormGainDb = 0;
  }

  setMasterVolume(vol) {
    if (vol === null || vol === undefined || vol === '') return this.masterVolume;
    const v = Number(vol);
    if (Number.isFinite(v)) {
      this.masterVolume = clampVal(v, MASTER_VOL_MIN, MASTER_VOL_MAX);
    }
    return this.masterVolume;
  }

  setDynamicAudioEnabled(enabled) {
    this.dynamicAudioEnabled = applyEmotionDynamics(enabled, this.sampleRate);
    this.profile = resolveEmotionAudioProfile({
      emotion: this.emotion,
      intensity: this.intensity,
      flavor: this.flavor,
      dynamicAudioEnabled: this.dynamicAudioEnabled,
      mode: this.mode,
    });
    this.eqProfile = resolveEmotionEqProfile({
      emotion: this.emotion,
      intensity: this.intensity,
      flavor: this.flavor,
      dynamicAudioEnabled: this.dynamicAudioEnabled,
      mode: this.mode,
    });
    if (this._eqFilter) {
      this._eqFilter.setProfile(this.eqProfile, this.sampleRate);
    }
    return this.dynamicAudioEnabled;
  }

  hasUnflushedAudio() {
    return Boolean(this._wsola && this._wsola.hasUnflushedAudio());
  }

  getEffectiveSpeedRate() {
    return this._wsola.bypass ? 1.0 : this._wsola.rate;
  }

  getEffectiveEmotionOffsetDb() {
    return this.dynamicAudioEnabled ? this.profile.emotionOffsetDb : 0.0;
  }

  getEffectiveEqProfile() {
    return this.dynamicAudioEnabled ? { ...this.eqProfile } : makeFlatEqProfile();
  }

  _isBitExactPassthrough() {
    return (
      !this.dynamicAudioEnabled &&
      Math.abs(this.masterVolume - 1.0) < 1e-6 &&
      this._wsola.bypass
    );
  }

  _applyStage2To4(stretchedF32, originalInt16IfBypass = null, tStartMs = 0) {
    const n = stretchedF32.length;
    if (n === 0) {
      this._totalProcessingMs += Math.max(0, nowClockMs() - tStartMs);
      return {
        speakerF32: this.hardwareSpeakerStages ? null : EMPTY_F32,
        speakerPcm16: this.hardwareSpeakerStages ? null : EMPTY_I16,
        lipSyncF32: EMPTY_F32,
        outputFloat32: this.hardwareSpeakerStages ? null : EMPTY_F32,
        lipSyncFloat32: EMPTY_F32,
        profile: { ...this.profile },
        eqProfile: this.getEffectiveEqProfile(),
        telemetry: this.getTelemetry(),
      };
    }

    // Hardware dual-branch mode (WebAudio R06): CPU executes ONLY Stage 1 (WSOLA) + Stage 2
    // (-18.0 dBFS voiced RMS EQ) producing a single 24kHz pre-gain `lipSyncF32`.
    // Stage 3 (emotionGain + masterVolumeGain + 3-band BiquadFilterNode EQ) &
    // Stage 4 (softKneeWaveShaper) run in WebAudio C++ SIMD on Branch B only.
    if (this.hardwareSpeakerStages) {
      let lipSyncF32;
      if (this.dynamicAudioEnabled) {
        const normRes = this._normalizer.pushChunk(stretchedF32);
        lipSyncF32 = normRes.normalized;
        this._lastNormGainDb = normRes.appliedGainDb;
        if (normRes.chunkVoicedSamples > 0) {
          this._inputVoicedSq += normRes.chunkVoicedSq;
          this._inputVoicedSamples += normRes.chunkVoicedSamples;
        }
      } else {
        const inStats = measureVoicedStats(stretchedF32, this.sampleRate);
        if (inStats.voicedCount > 0) {
          this._inputVoicedSq += inStats.voicedSumSq;
          this._inputVoicedSamples += inStats.voicedCount;
        }
        lipSyncF32 = new Float32Array(stretchedF32);
        this._lastNormGainDb = 0.0;
      }

      let lipSq = 0;
      let maxLip = 0;
      for (let i = 0; i < n; i += 1) {
        const s = lipSyncF32[i];
        lipSq += s * s;
        const a = s < 0 ? -s : s;
        if (a > maxLip) maxLip = a;
      }
      const emotionLinear = this.dynamicAudioEnabled
        ? Math.pow(10, this.profile.emotionOffsetDb / 20)
        : 1.0;
      const postGain = emotionLinear * this.masterVolume;
      const maxEqBoostDb = this.dynamicAudioEnabled && !this.eqProfile.bypassed
        ? Math.max(0, this.eqProfile.lowShelfDb, this.eqProfile.midPeakDb, this.eqProfile.highShelfDb)
        : 0;
      const eqBoostLin = maxEqBoostDb > 0 ? Math.pow(10, maxEqBoostDb / 20) : 1.0;
      const estPeak = postGain <= 0
        ? 0
        : applySoftKneeLimiterSample(maxLip * postGain * eqBoostLin);
      if (estPeak > this._peakLinear) this._peakLinear = estPeak;
      this._lipSyncSumSq += lipSq;
      this._lipSyncSamples += n;
      this._totalProcessingMs += Math.max(0, nowClockMs() - tStartMs);

      return {
        speakerF32: null,
        speakerPcm16: null,
        lipSyncF32,
        outputFloat32: null,
        lipSyncFloat32: lipSyncF32,
        profile: { ...this.profile },
        eqProfile: this.getEffectiveEqProfile(),
        telemetry: this.getTelemetry(),
      };
    }

    // Bit-exact passthrough when dynamic audio is OFF and masterVolume === 1.0
    if (this._isBitExactPassthrough()) {
      const inStats = measureVoicedStats(stretchedF32, this.sampleRate);
      if (inStats.voicedCount > 0) {
        this._inputVoicedSq += inStats.voicedSumSq;
        this._inputVoicedSamples += inStats.voicedCount;
      }

      const speakerF32 = new Float32Array(stretchedF32);
      const lipSyncF32 = new Float32Array(stretchedF32);
      const speakerPcm16 = originalInt16IfBypass instanceof Int16Array
        ? new Int16Array(originalInt16IfBypass)
        : float32ToInt16(speakerF32);

      let pk = 0;
      let lipSq = 0;
      for (let i = 0; i < n; i += 1) {
        const s = speakerF32[i];
        const a = s < 0 ? -s : s;
        if (a > pk) pk = a;
        lipSq += s * s;
      }
      if (pk > this._peakLinear) this._peakLinear = pk;
      this._lipSyncSumSq += lipSq;
      this._lipSyncSamples += n;
      this._lastNormGainDb = 0.0;
      this._totalProcessingMs += Math.max(0, nowClockMs() - tStartMs);

      return {
        speakerF32,
        speakerPcm16,
        lipSyncF32,
        outputFloat32: speakerF32,
        lipSyncFloat32: lipSyncF32,
        profile: { ...this.profile },
        eqProfile: makeFlatEqProfile(),
        telemetry: this.getTelemetry(),
      };
    }

    // Stage 2: Voiced RMS normalization (skipped when dynamicAudioEnabled === false)
    let lipSyncF32;
    if (this.dynamicAudioEnabled) {
      const normRes = this._normalizer.pushChunk(stretchedF32);
      lipSyncF32 = normRes.normalized;
      this._lastNormGainDb = normRes.appliedGainDb;
      if (normRes.chunkVoicedSamples > 0) {
        this._inputVoicedSq += normRes.chunkVoicedSq;
        this._inputVoicedSamples += normRes.chunkVoicedSamples;
      }
    } else {
      const inStats = measureVoicedStats(stretchedF32, this.sampleRate);
      if (inStats.voicedCount > 0) {
        this._inputVoicedSq += inStats.voicedSumSq;
        this._inputVoicedSamples += inStats.voicedCount;
      }
      lipSyncF32 = new Float32Array(stretchedF32);
      this._lastNormGainDb = 0.0;
    }

    // Stage 3 (optional stateful 3-band RBJ EQ + emotion gain) + Stage 4 (Soft-Knee limiter)
    // EQ runs strictly on the speaker branch after `lipSyncF32` decoupling and before limiting.
    const emotionLinear = this.dynamicAudioEnabled
      ? Math.pow(10, this.profile.emotionOffsetDb / 20)
      : 1.0;
    const postGain = emotionLinear * this.masterVolume;
    const eqActive = Boolean(this.dynamicAudioEnabled && this._eqFilter && !this._eqFilter.bypassed);

    const speakerF32 = new Float32Array(n);
    const speakerPcm16 = new Int16Array(n);
    let localPeak = 0;
    let lipSq = 0;

    if (postGain <= 0) {
      // Newly allocated typed arrays are already zero-filled (exact digital silence)
      if (eqActive) this._eqFilter.reset();
      for (let i = 0; i < n; i += 1) {
        const lip = lipSyncF32[i];
        lipSq += lip * lip;
      }
    } else {
      const stage3Src = eqActive ? this._eqFilter.processBlock(lipSyncF32, speakerF32) : lipSyncF32;
      for (let i = 0; i < n; i += 1) {
        const lip = lipSyncF32[i];
        lipSq += lip * lip;
        const scaled = stage3Src[i] * postGain;
        const ax = scaled < 0 ? -scaled : scaled;
        let y = scaled;
        if (!(ax <= KNEE_LIN)) {
          if (ax > KNEE_LIN && Number.isFinite(scaled)) {
            const sat = KNEE_LIN + KNEE_WIDTH * Math.tanh((ax - KNEE_LIN) * INV_KNEE_WIDTH);
            y = scaled < 0 ? -sat : sat;
          } else {
            y = applySoftKneeLimiterSample(scaled);
          }
        }
        speakerF32[i] = y;
        const ay = y < 0 ? -y : y;
        if (ay > localPeak) localPeak = ay;
        const s16 = y * 32767;
        let q = s16 >= 0 ? (s16 + 0.5) | 0 : (s16 - 0.5) | 0;
        if (q > 32767) q = 32767;
        else if (q < -32768) q = -32768;
        speakerPcm16[i] = q;
      }
    }

    this._lipSyncSumSq += lipSq;
    this._lipSyncSamples += n;
    if (localPeak > this._peakLinear) this._peakLinear = localPeak;
    this._totalProcessingMs += Math.max(0, nowClockMs() - tStartMs);

    return {
      speakerF32,
      speakerPcm16,
      lipSyncF32,
      outputFloat32: speakerF32,
      lipSyncFloat32: lipSyncF32,
      profile: { ...this.profile },
      eqProfile: this.getEffectiveEqProfile(),
      telemetry: this.getTelemetry(),
    };
  }

  pushChunk(inputPcm) {
    const t0 = nowClockMs();
    if (!inputPcm || inputPcm.length === 0) {
      return this._applyStage2To4(EMPTY_F32, null, t0);
    }
    const rawInt16 = inputPcm instanceof Int16Array ? inputPcm : null;
    if (this._wsola.bypass) {
      const f32 = toFloat32Mono(inputPcm);
      return this._applyStage2To4(f32, rawInt16, t0);
    }
    const stretched = this._wsola.pushChunk(inputPcm, { zeroCopy: true });
    return this._applyStage2To4(stretched, null, t0);
  }

  processChunk(inputPcm) {
    return this.pushChunk(inputPcm);
  }

  flush() {
    const t0 = nowClockMs();
    const tail = this._wsola.flush({ zeroCopy: true });
    return this._applyStage2To4(tail, null, t0);
  }

  getTelemetry() {
    const inputVoicedRmsDbfs = this._inputVoicedSamples > 0
      ? toSafeDbfs(Math.sqrt(this._inputVoicedSq / this._inputVoicedSamples))
      : null;
    const lipSyncRmsLinear = this._lipSyncSamples > 0
      ? Number(Math.sqrt(this._lipSyncSumSq / this._lipSyncSamples).toFixed(5))
      : 0.0;
    const outputPeakLinear = Number(this._peakLinear.toFixed(5));
    const outputPeakDbfs = this._peakLinear > 0 ? toSafeDbfs(this._peakLinear) : null;

    return {
      mode: this.mode,
      driver: this.driver,
      emotion: this.emotion,
      intensity: this.intensity,
      flavor: this.flavor,
      speedRate: this._wsola.bypass ? 1.0 : this._wsola.rate,
      wsolaBypassed: Boolean(this._wsola.bypass),
      inputVoicedRmsDbfs,
      normMakeupGainDb: Number(this._lastNormGainDb.toFixed(3)),
      emotionOffsetDb: this.dynamicAudioEnabled ? this.profile.emotionOffsetDb : 0.0,
      eqProfile: this.getEffectiveEqProfile(),
      masterVolume: Number(this.masterVolume.toFixed(3)),
      outputPeakLinear,
      outputPeakDbfs,
      lipSyncRmsLinear,
      temperature: this.temperature,
      topP: this.topP,
      processingTimeMs: Number(this._totalProcessingMs.toFixed(3)),
    };
  }
}

/**
 * Full-utterance 4-stage audio dynamics processor for prefetched WAV / offline verification.
 * Uses exact two-pass voiced RMS normalization (`normalizeVoicedRmsMono`) across the entire sentence.
 */
export function processFullWavDynamics(inputPcm, opts = {}) {
  const t0 = nowClockMs();
  const {
    sampleRate = 24000,
    emotion = 'neutral',
    intensity = 'mid',
    flavor = 'default',
    dynamicAudioEnabled = true,
    masterVolume = 1.0,
    mode = 'dialogue',
    driver = 'auto',
    temperature = 0.7,
    topP = 0.85,
    enableTimeStretch = true,
    hardwareSpeakerStages = false,
  } = opts || {};

  const sr = Math.max(8000, Number(sampleRate) || 24000);
  const rawVol = masterVolume === null || masterVolume === undefined || masterVolume === '' ? 1.0 : Number(masterVolume);
  const safeVol = Number.isFinite(rawVol) ? clampVal(rawVol, MASTER_VOL_MIN, MASTER_VOL_MAX) : 1.0;
  const dynOn = applyEmotionDynamics(dynamicAudioEnabled, sr);
  const safeMode = typeof mode === 'string' ? mode.trim().toLowerCase() : 'dialogue';
  const emo = String(emotion || 'neutral').trim().toLowerCase();
  const inten = String(intensity || 'mid').trim().toLowerCase();
  const flv = String(flavor || 'default').trim().toLowerCase();

  const profile = resolveEmotionAudioProfile({
    emotion: emo,
    intensity: inten,
    flavor: flv,
    dynamicAudioEnabled: dynOn,
    mode: safeMode,
  });
  const eqProfile = resolveEmotionEqProfile({
    emotion: emo,
    intensity: inten,
    flavor: flv,
    dynamicAudioEnabled: dynOn,
    mode: safeMode,
  });

  const effectiveRate = enableTimeStretch !== false ? profile.speedRate : 1.0;
  const wsolaBypassed = Math.abs(effectiveRate - 1.0) < WSOLA_BYPASS_EPS;

  if (!inputPcm || inputPcm.length === 0) {
    const emptyF32 = new Float32Array(0);
    const emptyI16 = new Int16Array(0);
    return {
      speakerF32: emptyF32,
      speakerPcm16: emptyI16,
      lipSyncF32: emptyF32,
      outputFloat32: emptyF32,
      lipSyncFloat32: emptyF32,
      profile,
      eqProfile: { ...eqProfile },
      telemetry: {
        mode: safeMode,
        driver,
        emotion: emo,
        intensity: inten,
        flavor: flv,
        speedRate: effectiveRate,
        wsolaBypassed,
        inputVoicedRmsDbfs: null,
        normMakeupGainDb: 0.0,
        emotionOffsetDb: dynOn ? profile.emotionOffsetDb : 0.0,
        eqProfile: { ...eqProfile },
        masterVolume: Number(safeVol.toFixed(3)),
        outputPeakLinear: 0.0,
        outputPeakDbfs: null,
        lipSyncRmsLinear: 0.0,
        temperature: Number.isFinite(Number(temperature)) ? Number(temperature) : 0.7,
        topP: Number.isFinite(Number(topP)) ? Number(topP) : 0.85,
        processingTimeMs: Number(Math.max(0, nowClockMs() - t0).toFixed(3)),
      },
    };
  }

  const rawInt16 = inputPcm instanceof Int16Array ? inputPcm : null;
  const rawF32 = toFloat32Mono(inputPcm);

  // Bit-exact passthrough when dynamic audio is OFF and masterVolume === 1.0
  if (!dynOn && Math.abs(safeVol - 1.0) < 1e-6) {
    const speakerF32 = new Float32Array(rawF32);
    const lipSyncF32 = new Float32Array(rawF32);
    const speakerPcm16 = rawInt16 ? new Int16Array(rawInt16) : float32ToInt16(speakerF32);
    const inStats = measureVoicedStats(rawF32, sr);
    const peakLin = measurePeakLinear(speakerF32);
    const lipRms = measureLinearRms(lipSyncF32);
    return {
      speakerF32,
      speakerPcm16,
      lipSyncF32,
      outputFloat32: speakerF32,
      lipSyncFloat32: lipSyncF32,
      profile,
      eqProfile: makeFlatEqProfile(),
      telemetry: {
        mode: safeMode,
        driver,
        emotion: emo,
        intensity: inten,
        flavor: flv,
        speedRate: 1.0,
        wsolaBypassed: true,
        inputVoicedRmsDbfs: inStats.voicedCount > 0 ? toSafeDbfs(inStats.voicedRms) : null,
        normMakeupGainDb: 0.0,
        emotionOffsetDb: 0.0,
        eqProfile: makeFlatEqProfile(),
        masterVolume: 1.0,
        outputPeakLinear: Number(peakLin.toFixed(5)),
        outputPeakDbfs: peakLin > 0 ? toSafeDbfs(peakLin) : null,
        lipSyncRmsLinear: Number(lipRms.toFixed(5)),
        temperature: Number.isFinite(Number(temperature)) ? Number(temperature) : 0.7,
        topP: Number.isFinite(Number(topP)) ? Number(topP) : 0.85,
        processingTimeMs: Number(Math.max(0, nowClockMs() - t0).toFixed(3)),
      },
    };
  }

  // Stage 1: WSOLA pitch-preserving time-stretch (single-buffer zero-concat path)
  const stretched = wsolaBypassed
    ? rawF32
    : new WsolaStreamer({ sampleRate: sr, rate: effectiveRate })._stretchFull(rawF32, true);

  // Stage 2 Pass 1: Measure voiced RMS once across the stretched utterance
  const n = stretched.length;
  const inStats = measureVoicedStats(stretched, sr);
  const hasVoiced = inStats.voicedCount > 0;
  const inputVoicedRmsDbfs = hasVoiced ? toSafeDbfs(inStats.voicedRms) : null;
  const normGain = dynOn && hasVoiced
    ? clampVal(TARGET_RMS_LIN / Math.max(1e-7, inStats.voicedRms), MIN_GAIN_LIN, MAX_GAIN_LIN)
    : 1.0;
  const normMakeupGainDb = dynOn && hasVoiced ? Number((20 * Math.log10(normGain)).toFixed(3)) : 0.0;

  // Stage 2 Pass 2 + Stage 3 + Stage 4 fused into a single tight loop (zero extra passes)
  const emotionLinear = dynOn ? Math.pow(10, profile.emotionOffsetDb / 20) : 1.0;
  const postGain = emotionLinear * safeVol;

  if (hardwareSpeakerStages) {
    const lipSyncF32 = new Float32Array(n);
    let maxLip = 0;
    let lipSumSq = 0;
    for (let i = 0; i < n; i += 1) {
      const lip = stretched[i] * normGain;
      lipSyncF32[i] = lip;
      lipSumSq += lip * lip;
      const a = lip < 0 ? -lip : lip;
      if (a > maxLip) maxLip = a;
    }
    const maxEqBoostDb = dynOn && !eqProfile.bypassed
      ? Math.max(0, eqProfile.lowShelfDb, eqProfile.midPeakDb, eqProfile.highShelfDb)
      : 0;
    const eqBoostLin = maxEqBoostDb > 0 ? Math.pow(10, maxEqBoostDb / 20) : 1.0;
    const peakLin = postGain <= 0 ? 0 : applySoftKneeLimiterSample(maxLip * postGain * eqBoostLin);
    const lipRms = n > 0 ? Math.sqrt(lipSumSq / n) : 0;
    const procMs = Math.max(0, nowClockMs() - t0);
    return {
      speakerF32: null,
      speakerPcm16: null,
      lipSyncF32,
      outputFloat32: null,
      lipSyncFloat32: lipSyncF32,
      profile,
      eqProfile: { ...eqProfile },
      telemetry: {
        mode: safeMode,
        driver,
        emotion: emo,
        intensity: inten,
        flavor: flv,
        speedRate: effectiveRate,
        wsolaBypassed,
        inputVoicedRmsDbfs,
        normMakeupGainDb: Number(normMakeupGainDb.toFixed(3)),
        emotionOffsetDb: dynOn ? profile.emotionOffsetDb : 0.0,
        eqProfile: { ...eqProfile },
        masterVolume: Number(safeVol.toFixed(3)),
        outputPeakLinear: Number(peakLin.toFixed(5)),
        outputPeakDbfs: peakLin > 0 ? toSafeDbfs(peakLin) : null,
        lipSyncRmsLinear: Number(lipRms.toFixed(5)),
        temperature: Number.isFinite(Number(temperature)) ? Number(temperature) : 0.7,
        topP: Number.isFinite(Number(topP)) ? Number(topP) : 0.85,
        processingTimeMs: Number(procMs.toFixed(3)),
      },
    };
  }

  const lipSyncF32 = new Float32Array(n);
  const speakerF32 = new Float32Array(n);
  const speakerPcm16 = new Int16Array(n);
  const eqActive = Boolean(dynOn && !eqProfile.bypassed);
  let peakLin = 0;
  let lipSumSq = 0;

  if (postGain <= 0) {
    // Newly allocated speaker arrays are already zero-filled (exact digital silence)
    for (let i = 0; i < n; i += 1) {
      const lip = stretched[i] * normGain;
      lipSyncF32[i] = lip;
      lipSumSq += lip * lip;
    }
  } else if (eqActive) {
    for (let i = 0; i < n; i += 1) {
      const lip = stretched[i] * normGain;
      lipSyncF32[i] = lip;
      lipSumSq += lip * lip;
    }
    const eqFilter = new EmotionEqFilter({ sampleRate: sr, eqProfile });
    eqFilter.processBlock(lipSyncF32, speakerF32);
    for (let i = 0; i < n; i += 1) {
      const scaled = speakerF32[i] * postGain;
      const ax = scaled < 0 ? -scaled : scaled;
      let y = scaled;
      if (!(ax <= KNEE_LIN)) {
        if (ax > KNEE_LIN && Number.isFinite(scaled)) {
          const sat = KNEE_LIN + KNEE_WIDTH * Math.tanh((ax - KNEE_LIN) * INV_KNEE_WIDTH);
          y = scaled < 0 ? -sat : sat;
        } else {
          y = applySoftKneeLimiterSample(scaled);
        }
      }
      speakerF32[i] = y;
      const ay = y < 0 ? -y : y;
      if (ay > peakLin) peakLin = ay;
      const s16 = y * 32767;
      let q = s16 >= 0 ? (s16 + 0.5) | 0 : (s16 - 0.5) | 0;
      if (q > 32767) q = 32767;
      else if (q < -32768) q = -32768;
      speakerPcm16[i] = q;
    }
  } else {
    for (let i = 0; i < n; i += 1) {
      const lip = stretched[i] * normGain;
      lipSyncF32[i] = lip;
      lipSumSq += lip * lip;
      const scaled = lip * postGain;
      const ax = scaled < 0 ? -scaled : scaled;
      let y = scaled;
      if (!(ax <= KNEE_LIN)) {
        if (ax > KNEE_LIN && Number.isFinite(scaled)) {
          const sat = KNEE_LIN + KNEE_WIDTH * Math.tanh((ax - KNEE_LIN) * INV_KNEE_WIDTH);
          y = scaled < 0 ? -sat : sat;
        } else {
          y = applySoftKneeLimiterSample(scaled);
        }
      }
      speakerF32[i] = y;
      const ay = y < 0 ? -y : y;
      if (ay > peakLin) peakLin = ay;
      const s16 = y * 32767;
      let q = s16 >= 0 ? (s16 + 0.5) | 0 : (s16 - 0.5) | 0;
      if (q > 32767) q = 32767;
      else if (q < -32768) q = -32768;
      speakerPcm16[i] = q;
    }
  }

  const lipRms = n > 0 ? Math.sqrt(lipSumSq / n) : 0;
  const procMs = Math.max(0, nowClockMs() - t0);

  return {
    speakerF32,
    speakerPcm16,
    lipSyncF32,
    outputFloat32: speakerF32,
    lipSyncFloat32: lipSyncF32,
    profile,
    eqProfile: { ...eqProfile },
    telemetry: {
      mode: safeMode,
      driver,
      emotion: emo,
      intensity: inten,
      flavor: flv,
      speedRate: effectiveRate,
      wsolaBypassed,
      inputVoicedRmsDbfs,
      normMakeupGainDb: Number(normMakeupGainDb.toFixed(3)),
      emotionOffsetDb: dynOn ? profile.emotionOffsetDb : 0.0,
      eqProfile: { ...eqProfile },
      masterVolume: Number(safeVol.toFixed(3)),
      outputPeakLinear: Number(peakLin.toFixed(5)),
      outputPeakDbfs: peakLin > 0 ? toSafeDbfs(peakLin) : null,
      lipSyncRmsLinear: Number(lipRms.toFixed(5)),
      temperature: Number.isFinite(Number(temperature)) ? Number(temperature) : 0.7,
      topP: Number.isFinite(Number(topP)) ? Number(topP) : 0.85,
      processingTimeMs: Number(procMs.toFixed(3)),
    },
  };
}

/**
 * Build canonical telemetry snapshot for `window.__MEGUMIN_STUDIO__.getAudioDynamicsState()`.
 */
export function buildAudioDynamicsStateSnapshot(opts = {}) {
  const {
    dynamicAudioEnabled = true,
    masterVolume = 1.0,
    lastTelemetry = null,
  } = opts || {};

  const rawVol = masterVolume === null || masterVolume === undefined || masterVolume === '' ? 1.0 : Number(masterVolume);
  const vol = Number.isFinite(rawVol)
    ? Math.max(MASTER_VOL_MIN, Math.min(MASTER_VOL_MAX, Number(rawVol.toFixed(3))))
    : 1.0;

  return {
    dynamicAudioEnabled: Boolean(dynamicAudioEnabled),
    masterVolume: vol,
    masterVolumePercent: Math.round(vol * 100),
    targetVoicedRmsDbfs: TARGET_VOICED_RMS_DBFS,
    voicedGateDbfs: VOICED_GATE_DBFS,
    limiterCeilingDbfs: LIMITER_CEILING_DBFS,
    limiterCeilingLinear: 0.8913,
    lastSegment: lastTelemetry
      ? {
          mode: lastTelemetry.mode || 'dialogue',
          driver: lastTelemetry.driver || 'auto',
          emotion: lastTelemetry.emotion || 'neutral',
          intensity: lastTelemetry.intensity || 'mid',
          flavor: lastTelemetry.flavor || 'default',
          speedRate: lastTelemetry.speedRate ?? 1.0,
          wsolaBypassed: Boolean(lastTelemetry.wsolaBypassed),
          inputVoicedRmsDbfs: lastTelemetry.inputVoicedRmsDbfs ?? null,
          normMakeupGainDb: lastTelemetry.normMakeupGainDb ?? 0.0,
          emotionOffsetDb: lastTelemetry.emotionOffsetDb ?? 0.0,
          eqProfile: lastTelemetry.eqProfile && typeof lastTelemetry.eqProfile === 'object'
            ? normalizeEqProfile(lastTelemetry.eqProfile)
            : makeFlatEqProfile(),
          masterVolume: lastTelemetry.masterVolume ?? vol,
          outputPeakLinear: lastTelemetry.outputPeakLinear ?? 0.0,
          outputPeakDbfs: lastTelemetry.outputPeakDbfs ?? null,
          lipSyncRmsLinear: lastTelemetry.lipSyncRmsLinear ?? 0.0,
          temperature: lastTelemetry.temperature ?? 0.7,
          topP: lastTelemetry.topP ?? 0.85,
          processingTimeMs: lastTelemetry.processingTimeMs ?? 0.0,
        }
      : null,
  };
}

// Deterministic zero-DOM DSP kernel warmup at module load so one-time JS bytecode / JIT
// compilation happens at page/module init rather than stalling the first live 0.32s audio chunk.
function _prewarmDspKernels() {
  const n = 2400; // 100ms @ 24kHz
  const buf = new Float32Array(n);
  for (let i = 0; i < n; i += 1) {
    buf[i] = 0.25 * Math.sin(0.06283185307179587 * i);
  }
  // Include a brief hot peak so the Soft-Knee limiter branch is also pre-compiled
  buf[600] = 0.95;
  buf[601] = -0.95;
  const warmOpts = {
    sampleRate: 24000,
    emotion: 'excited',
    intensity: 'high',
    flavor: 'chant',
    dynamicAudioEnabled: true,
    masterVolume: 1.0,
    mode: 'dialogue',
  };
  processFullWavDynamics(buf, warmOpts);
  processFullWavDynamics(buf, warmOpts);
  const sess = new AudioDynamicsSession(warmOpts);
  sess.pushChunk(buf);
  sess.flush();
  buildSoftKneeWaveShaperCurve();
}
_prewarmDspKernels();
