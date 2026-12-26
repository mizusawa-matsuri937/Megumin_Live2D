/**
 * MeguminLipSyncEngine
 *
 * Dual-engine real-time vowel & articulation lip-sync driver for Megumin's
 * perfected Live2D Cubism 3/4 school-uniform model (`Megumin_School_Outfit`).
 *
 * Primary engine:
 *   - `mrxz/wLipSync` (MIT, WASM + Web Audio AudioWorklet MFCC port of `hecomi/uLipSync`)
 *   - Winner + runner-up vowel emphasis inspired by `moeru-ai/airi` (`@proj-airi/model-driver-lipsync`, MIT)
 *   - Calibrated loudness range tuned to Megumin Qwen3-TTS 24kHz voice dynamics
 *
 * Automatic zero-WASM fallback:
 *   - Multi-band FFT + spectral-centroid vowel estimator on `AnalyserNode`
 *     (inspired by `wass08/wawa-lipsync`, MIT), dynamically using `audioContext.sampleRate`
 *
 * Optional A/B baseline:
 *   - `rms` mode: classic 1D volume-driven `PARAM_MOUTH_OPEN_Y`
 */

import {
  EQ_BYPASS_EPS_DB,
  EQ_HIGH_SHELF_HZ,
  EQ_LOW_SHELF_HZ,
  EQ_MAX_GAIN_DB,
  EQ_MID_PEAK_HZ,
  EQ_MID_PEAK_Q,
  EQ_MIN_GAIN_DB,
  PRE_SHAPER_SCALE_GAIN,
  SOFT_KNEE_CURVE_SAMPLES,
  SOFT_KNEE_SHAPER_HEADROOM,
  buildSoftKneeWaveShaperCurve,
} from './audio-dynamics.js';

export const VOWEL_KEYS = Object.freeze(['A', 'I', 'U', 'E', 'O']);

/**
 * Verified Megumin_School_Outfit Live2D parameter limits (UPPER_SNAKE_CASE).
 */
export const MOUTH_PARAM_LIMITS = Object.freeze({
  PARAM_MOUTH_OPEN_Y: Object.freeze([0.0, 1.0]),
  PARAM_MOUTH_FORM_01: Object.freeze([-2.0, 2.0]),
  PARAM_MOUTH_SCALE: Object.freeze([-1.0, 1.0]),
  PARAM_MOUTH_SCALE_Y: Object.freeze([-1.0, 1.0]),
  PARAM_MOUTH_POS_Y: Object.freeze([-1.0, 1.0]),
});

/**
 * Verified 4-axis (+ subtle posY) articulation targets for Megumin_School_Outfit:
 *   - PARAM_MOUTH_OPEN_Y  [0..1]   vertical jaw opening
 *   - PARAM_MOUTH_FORM_01 [-2..2]  -1 pursed/rounded (U/O), 0 neutral, +1 smile/spread (I/E/A)
 *   - PARAM_MOUTH_SCALE   [-1..1]  horizontal mouth width (-1 narrow U/O, +1 wide I/E/A)
 *   - PARAM_MOUTH_SCALE_Y [-1..1]  vertical mouth height (-1 flat I, +1 tall rounded A/O)
 *   - PARAM_MOUTH_POS_Y   [-1..1]  subtle vertical follow during wide/closed articulation
 */
export const VOWEL_POSE_PRESETS = Object.freeze({
  A: Object.freeze({ openY: 0.96, form: 0.35, scale: 0.35, scaleY: 0.55, posY: -0.10 }),
  I: Object.freeze({ openY: 0.30, form: 1.05, scale: 0.80, scaleY: -0.52, posY: 0.04 }),
  U: Object.freeze({ openY: 0.34, form: -0.95, scale: -0.78, scaleY: -0.10, posY: 0.02 }),
  E: Object.freeze({ openY: 0.62, form: 0.80, scale: 0.52, scaleY: 0.06, posY: -0.02 }),
  O: Object.freeze({ openY: 0.80, form: -0.95, scale: -0.68, scaleY: 0.62, posY: -0.08 }),
});

/**
 * Sibilant/fricative closure target (from wLipSync 'S' class or high-band FFT dominance)
 * so Chinese/Japanese s/sh/x/c/z consonants briefly narrow cleanly between vowels.
 */
const SIBILANT_POSE = Object.freeze({
  openY: 0.16,
  form: 0.35,
  scale: 0.25,
  scaleY: -0.35,
  posY: 0.02,
});

// Calibrated for -18.0 dBFS voiced-RMS normalized Megumin Qwen3-TTS speech + +2.5 dB preAnalysisGain
export const DEFAULT_MIN_LOG_RMS = -2.25;
export const DEFAULT_MAX_LOG_RMS = -0.80;
export const LIPSYNC_PIPELINE_GROUP_DELAY_SEC = 0.012;
export const MACOS_COREAUDIO_FALLBACK_LATENCY_SEC = 0.060;
export const OUTPUT_LATENCY_RELIABLE_MIN_SEC = 0.035;
export const PRE_ANALYSIS_GAIN_DB = 2.5;
export const PRE_ANALYSIS_GAIN_LIN = Math.pow(10, PRE_ANALYSIS_GAIN_DB / 20);
export const WLIPSYNC_FIXED_BLOCK_SIZE = 256;
export const RUNNING_PEAK_FLOOR = 0.13;
export const ADAPTIVE_RMS_NOISE_FLOOR = 0.022;
export const LIPSYNC_TIMING_CONSTANTS = Object.freeze({
  volAttackTc: 0.010,
  gateAttackTc: 0.008,
  vowelAttackTc: 0.016,
  openAttackTc: 0.012,
  volReleaseTc: 0.080,
  volReleaseRapidTc: 0.068,
  gateReleaseTc: 0.085,
  gateReleaseRapidTc: 0.072,
  vowelReleaseTc: 0.082,
  vowelReleaseRapidTc: 0.068,
  openReleaseTc: 0.085,
  openReleaseRapidTc: 0.068,
});

function clamp(v, min, max) {
  if (!Number.isFinite(v)) return min;
  return v < min ? min : (v > max ? max : v);
}

function finiteOr(v, fallback = 0) {
  return Number.isFinite(v) ? v : fallback;
}

function expAlpha(dt, timeConstantSec) {
  if (timeConstantSec <= 1e-5) return 1;
  return 1 - Math.exp(-dt / timeConstantSec);
}

function emptyVowels() {
  return { A: 0, I: 0, U: 0, E: 0, O: 0 };
}

function gaussianScore(value, center, width) {
  const z = (value - center) / width;
  return Math.exp(-0.5 * z * z);
}

function validateWLipSyncProfile(profile) {
  if (!profile || typeof profile !== 'object') {
    throw new Error('Invalid wLipSync profile: expected JSON object');
  }
  const required = [
    'targetSampleRate',
    'sampleCount',
    'melFilterBankChannels',
    'compareMethod',
    'mfccNum',
    'mfccDataCount',
    'mfccs',
  ];
  for (const key of required) {
    if (!(key in profile)) {
      throw new Error(`Invalid wLipSync profile: missing "${key}"`);
    }
  }
  if (!Array.isArray(profile.mfccs) || profile.mfccs.length === 0) {
    throw new Error('Invalid wLipSync profile: empty "mfccs" list');
  }
  if (!profile.means) {
    for (let i = 0; i < profile.mfccs.length; i++) {
      const entry = profile.mfccs[i];
      const list = entry && entry.mfccCalibrationDataList;
      if (!Array.isArray(list) || list.length !== profile.mfccDataCount) {
        throw new Error(`Invalid wLipSync profile: mfccs[${i}] calibration count mismatch`);
      }
    }
  }
  return profile;
}

export class MeguminLipSyncEngine {
  constructor({
    profileUrl = '/vendor/profile.json',
    wlipsyncUrl = '/vendor/wlipsync-single.js',
  } = {}) {
    this.profileUrl = profileUrl;
    this.wlipsyncUrl = wlipsyncUrl;

    this.audioContext = null;
    this.voiceSourceBus = null;
    this.inputNode = null;
    this.preAnalysisGainNode = null;
    this.netSyncDelayNode = null;
    this._analysisDelay = null;
    this._zeroDelayAnalysisNode = null;
    this.analyser = null;
    this.wlipsyncNode = null;
    this._silentSink = null;
    this.emotionGainNode = null;
    this.masterVolumeGainNode = null;
    this.eqLowShelfNode = null;
    this.eqMidPeakNode = null;
    this.eqHighShelfNode = null;
    this.preShaperScaleNode = null;
    this.softKneeWaveShaperNode = null;

    this._timeData = null;
    this._freqData = null;

    this.wlipsyncReady = false;
    this.wlipsyncError = null;
    this.requestedMode = 'wlipsync';
    this.activeEngine = 'fft';

    // User-tunable parameters & Branch B hardware dynamics states
    this._outputGain = 1.0;
    this._emotionOffsetDb = 0.0;
    this._masterVolume = 1.0;
    this._eqProfile = { lowShelfDb: 0, midPeakDb: 0, highShelfDb: 0, bypassed: true };
    this._gain = 1.15;
    this._vowelIntensity = 1.0;
    this._rapidMode = false;
    this._syncOffsetSec = 0;
    this._lastDelaySec = -1;

    // Runtime DSP states
    this.noiseFloor = ADAPTIVE_RMS_NOISE_FLOOR;
    this._smoothVowels = emptyVowels();
    this._smoothVolume = 0;
    this._fastEnv = 0;
    this._syllableRef = 0.08;
    this._runningPeak = RUNNING_PEAK_FLOOR;
    this._blendWeight = 0;
    this._voiceHoldSec = 0;
    this._lastSibilant = 0;
    this._mutedUntilSpeaking = false;
    this._externalFrame = null;

    this._params = {
      PARAM_MOUTH_OPEN_Y: 0,
      PARAM_MOUTH_FORM_01: 0,
      PARAM_MOUTH_SCALE: 0,
      PARAM_MOUTH_SCALE_Y: 0,
      PARAM_MOUTH_POS_Y: 0,
    };

    this._initPromise = null;
  }

  /**
   * Cleanly disconnect all Web Audio nodes so a stalled/interrupted AudioContext
   * can be closed and replaced by a fresh AudioContext without leaking or throwing.
   */
  teardown() {
    if (this.wlipsyncNode) {
      try {
        if (this.wlipsyncNode.port) this.wlipsyncNode.port.onmessage = null;
        this.wlipsyncNode.onprocessorerror = null;
        this.wlipsyncNode.disconnect();
      } catch {}
    }
    for (const node of [
      this._zeroDelayAnalysisNode,
      this._silentSink,
      this.analyser,
      this.netSyncDelayNode,
      this.preAnalysisGainNode,
      this.softKneeWaveShaperNode,
      this.preShaperScaleNode,
      this.eqHighShelfNode,
      this.eqMidPeakNode,
      this.eqLowShelfNode,
      this.masterVolumeGainNode,
      this.emotionGainNode,
      this.voiceSourceBus,
    ]) {
      if (node) {
        try {
          node.disconnect();
        } catch {}
      }
    }
    this.audioContext = null;
    this.voiceSourceBus = null;
    this.inputNode = null;
    this.preAnalysisGainNode = null;
    this.netSyncDelayNode = null;
    this._analysisDelay = null;
    this._zeroDelayAnalysisNode = null;
    this.analyser = null;
    this.wlipsyncNode = null;
    this._silentSink = null;
    this.emotionGainNode = null;
    this.masterVolumeGainNode = null;
    this.eqLowShelfNode = null;
    this.eqMidPeakNode = null;
    this.eqHighShelfNode = null;
    this.preShaperScaleNode = null;
    this.softKneeWaveShaperNode = null;
    this.wlipsyncReady = false;
    this.wlipsyncError = null;
    this._initPromise = null;
    this._externalFrame = null;
    this._lastDelaySec = -1;
  }

  /**
   * Feed pure-JS PCM waveform envelope `{ rms, vowels, sibilant }` when audio plays
   * through native HTML5 `<audio>` while WebAudio AudioContext is suspended/unavailable.
   */
  setExternalFrame(frameOrNull) {
    this._externalFrame = frameOrNull && typeof frameOrNull === 'object' ? frameOrNull : null;
  }

  /**
   * Persistent unity-gain entry bus shared by Branch A (pre-gain lip-sync)
   * and Branch B (speaker emotion gain + master volume + hardware soft-knee limiter).
   */
  getVoiceSourceBus() {
    return this.voiceSourceBus || this.inputNode || null;
  }

  /**
   * Legacy silent delayed analysis tap (`netSyncDelayNode -> analyser + wLipSync -> _silentSink(0)`).
   */
  getSilentAnalysisNode() {
    return this.netSyncDelayNode || this._analysisDelay || null;
  }

  /**
   * Zero-delay analysis entry node for HTML5 `<audio>` / `#replayAudio` mirror playback.
   * Connects directly into `analyser` + `wlipsyncNode`, completely bypassing `netSyncDelayNode`.
   */
  getZeroDelayAnalysisNode() {
    if (!this.audioContext || !this.analyser) return null;
    if (!this._zeroDelayAnalysisNode && typeof this.audioContext.createGain === 'function') {
      const node = this.audioContext.createGain();
      node.gain.value = PRE_ANALYSIS_GAIN_LIN;
      node.connect(this.analyser);
      if (this.wlipsyncNode) {
        try {
          node.connect(this.wlipsyncNode);
        } catch {}
      }
      this._zeroDelayAnalysisNode = node;
    }
    return this._zeroDelayAnalysisNode || this.analyser;
  }

  /**
   * Attach an HTML5 mirror `AudioBufferSourceNode` directly to zero-delay lip-sync analysis
   * without traversing `netSyncDelayNode` or emitting speaker sound.
   */
  connectZeroDelayAnalysisSource(srcNode) {
    if (!srcNode || typeof srcNode.connect !== 'function') return false;
    const target = this.getZeroDelayAnalysisNode();
    if (!target) return false;
    srcNode.connect(target);
    return true;
  }

  /**
   * Update Branch B hardware speaker gain & 3-band RBJ EQ stages without affecting
   * Branch A pre-gain lip-sync amplitude or spectral balance.
   */
  setSpeakerDynamics({ emotionOffsetDb, masterVolume, eqProfile, immediate = false } = {}) {
    if (emotionOffsetDb !== undefined && emotionOffsetDb !== null && Number.isFinite(Number(emotionOffsetDb))) {
      this._emotionOffsetDb = clamp(Number(emotionOffsetDb), -18.0, 18.0);
      if (this.emotionGainNode) {
        const emoLin = Math.pow(10, this._emotionOffsetDb / 20);
        this._applyGainParam(this.emotionGainNode, emoLin, immediate ? 0 : 0.012);
      }
    }
    if (masterVolume !== undefined && masterVolume !== null && masterVolume !== '') {
      const mv = Number(masterVolume);
      if (Number.isFinite(mv)) {
        this._masterVolume = clamp(mv, 0.0, 1.5);
        if (this.masterVolumeGainNode) {
          this._applyGainParam(
            this.masterVolumeGainNode,
            this._masterVolume * this._outputGain,
            immediate ? 0 : 0.012,
          );
        }
      }
    }
    if (eqProfile && typeof eqProfile === 'object') {
      const lowDb = eqProfile.bypassed
        ? 0
        : clamp(finiteOr(Number(eqProfile.lowShelfDb), 0), EQ_MIN_GAIN_DB, EQ_MAX_GAIN_DB);
      const midDb = eqProfile.bypassed
        ? 0
        : clamp(finiteOr(Number(eqProfile.midPeakDb), 0), EQ_MIN_GAIN_DB, EQ_MAX_GAIN_DB);
      const highDb = eqProfile.bypassed
        ? 0
        : clamp(finiteOr(Number(eqProfile.highShelfDb), 0), EQ_MIN_GAIN_DB, EQ_MAX_GAIN_DB);
      const isBypassed =
        Math.abs(lowDb) < EQ_BYPASS_EPS_DB &&
        Math.abs(midDb) < EQ_BYPASS_EPS_DB &&
        Math.abs(highDb) < EQ_BYPASS_EPS_DB;
      this._eqProfile = isBypassed
        ? { lowShelfDb: 0, midPeakDb: 0, highShelfDb: 0, bypassed: true }
        : { lowShelfDb: lowDb, midPeakDb: midDb, highShelfDb: highDb, bypassed: false };
      const tc = immediate ? 0 : 0.012;
      if (this.eqLowShelfNode) this._applyGainParam(this.eqLowShelfNode, this._eqProfile.lowShelfDb, tc);
      if (this.eqMidPeakNode) this._applyGainParam(this.eqMidPeakNode, this._eqProfile.midPeakDb, tc);
      if (this.eqHighShelfNode) this._applyGainParam(this.eqHighShelfNode, this._eqProfile.highShelfDb, tc);
    }
  }

  _applyGainParam(gainNode, targetValue, timeConstantSec = 0.012) {
    if (!gainNode || !gainNode.gain) return;
    if (
      timeConstantSec > 0 &&
      this.audioContext &&
      typeof gainNode.gain.setTargetAtTime === 'function'
    ) {
      try {
        gainNode.gain.setTargetAtTime(targetValue, this.audioContext.currentTime, timeConstantSec);
        return;
      } catch {}
    }
    try {
      if (this.audioContext && typeof gainNode.gain.setValueAtTime === 'function') {
        gainNode.gain.setValueAtTime(targetValue, this.audioContext.currentTime);
      }
    } catch {}
    try {
      gainNode.gain.value = targetValue;
    } catch {}
  }

  getHardwareGraphState() {
    return {
      initialized: Boolean(this.voiceSourceBus),
      hasWaveShaper: Boolean(this.softKneeWaveShaperNode),
      hasEmotionEq: Boolean(this.eqLowShelfNode && this.eqMidPeakNode && this.eqHighShelfNode),
      voiceSourceBus: this.voiceSourceBus,
      preAnalysisGainNode: this.preAnalysisGainNode,
      netSyncDelayNode: this.netSyncDelayNode,
      analyser: this.analyser,
      wlipsyncNode: this.wlipsyncNode,
      silentSink: this._silentSink,
      zeroDelayAnalysisNode: this._zeroDelayAnalysisNode,
      emotionGainNode: this.emotionGainNode,
      masterVolumeGainNode: this.masterVolumeGainNode,
      eqLowShelfNode: this.eqLowShelfNode,
      eqMidPeakNode: this.eqMidPeakNode,
      eqHighShelfNode: this.eqHighShelfNode,
      preShaperScaleNode: this.preShaperScaleNode,
      softKneeWaveShaperNode: this.softKneeWaveShaperNode,
      emotionOffsetDb: this._emotionOffsetDb,
      masterVolume: this._masterVolume,
      eqProfile: { ...this._eqProfile },
      blockSizeLocked: WLIPSYNC_FIXED_BLOCK_SIZE,
      pipelineGroupDelaySec: LIPSYNC_PIPELINE_GROUP_DELAY_SEC,
    };
  }

  /**
   * Initialize shared Web Audio bus, AnalyserNode, and (when supported)
   * wLipSync WASM AudioWorkletNode. Idempotent for the same AudioContext.
   */
  async init(audioContext) {
    if (!audioContext) {
      throw new Error('MeguminLipSyncEngine.init requires a valid AudioContext');
    }
    if (this._initPromise && this.audioContext === audioContext) {
      return this._initPromise;
    }
    if (this.audioContext && this.audioContext !== audioContext) {
      this.teardown();
    }

    this.audioContext = audioContext;
    this._initPromise = this._doInit(audioContext);
    return this._initPromise;
  }

  async _doInit(audioContext) {
    // 1. Single-source persistent dual-branch hardware graph (0.000 sample drift):
    //    voiceSourceBus (unity 1.0, aliased as inputNode)
    //      ├─ Branch A (pre-gain lip-sync):
    //      │    voiceSourceBus -> preAnalysisGain (+2.5 dB) -> netSyncDelayNode
    //      │      -> analyser (fftSize=512, smoothing=0.08) + wlipsyncNode (blockSize=256 locked)
    //      │      -> silentSink(0) -> destination
    //      └─ Branch B (speaker emotion loudness & HW soft-knee limiter):
    //           voiceSourceBus -> emotionGainNode (10^(emotionOffsetDb/20))
    //             -> masterVolumeGainNode (0.0..1.5, 12ms smooth)
    //             -> preShaperScaleNode (0.25) -> softKneeWaveShaperNode (4097-pt, ±4.0, 2x)
    //             -> destination
    this.voiceSourceBus = audioContext.createGain();
    this.voiceSourceBus.gain.value = 1.0;
    this.inputNode = this.voiceSourceBus;

    // Branch A: pre-gain lip-sync analysis path
    this.preAnalysisGainNode = audioContext.createGain();
    this.preAnalysisGainNode.gain.value = PRE_ANALYSIS_GAIN_LIN;
    this.voiceSourceBus.connect(this.preAnalysisGainNode);

    this.netSyncDelayNode = typeof audioContext.createDelay === 'function'
      ? audioContext.createDelay(1.0)
      : null;
    this._analysisDelay = this.netSyncDelayNode;
    const analysisTap = this.netSyncDelayNode || this.preAnalysisGainNode;
    if (this.netSyncDelayNode) {
      const initDelay = this.getAnalysisDelaySec();
      this._lastDelaySec = initDelay;
      this.netSyncDelayNode.delayTime.value = initDelay;
      this.preAnalysisGainNode.connect(this.netSyncDelayNode);
    }

    this.analyser = audioContext.createAnalyser();
    this.analyser.fftSize = 512;
    this.analyser.smoothingTimeConstant = 0.08;
    this.analyser.minDecibels = -85;
    this.analyser.maxDecibels = -10;
    analysisTap.connect(this.analyser);

    // Zero-gain sink keeps analysis nodes continuously pulled by WebAudio render threads.
    if (typeof audioContext.createGain === 'function') {
      this._silentSink = audioContext.createGain();
      this._silentSink.gain.value = 0;
      this.analyser.connect(this._silentSink);
      this._silentSink.connect(audioContext.destination);
    }

    // Branch B: speaker loudness + 3-band RBJ emotion EQ (before limiter) + hardware soft-knee limiter
    this.emotionGainNode = audioContext.createGain();
    this.emotionGainNode.gain.value = Math.pow(10, this._emotionOffsetDb / 20);
    this.masterVolumeGainNode = audioContext.createGain();
    this.masterVolumeGainNode.gain.value = this._masterVolume * this._outputGain;
    this.voiceSourceBus.connect(this.emotionGainNode);
    this.emotionGainNode.connect(this.masterVolumeGainNode);

    let branchBTail = this.masterVolumeGainNode;
    if (typeof audioContext.createBiquadFilter === 'function') {
      this.eqLowShelfNode = audioContext.createBiquadFilter();
      this.eqLowShelfNode.type = 'lowshelf';
      this.eqLowShelfNode.frequency.value = EQ_LOW_SHELF_HZ;
      this.eqLowShelfNode.gain.value = this._eqProfile.lowShelfDb;

      this.eqMidPeakNode = audioContext.createBiquadFilter();
      this.eqMidPeakNode.type = 'peaking';
      this.eqMidPeakNode.frequency.value = EQ_MID_PEAK_HZ;
      this.eqMidPeakNode.Q.value = EQ_MID_PEAK_Q;
      this.eqMidPeakNode.gain.value = this._eqProfile.midPeakDb;

      this.eqHighShelfNode = audioContext.createBiquadFilter();
      this.eqHighShelfNode.type = 'highshelf';
      this.eqHighShelfNode.frequency.value = EQ_HIGH_SHELF_HZ;
      this.eqHighShelfNode.gain.value = this._eqProfile.highShelfDb;

      this.masterVolumeGainNode.connect(this.eqLowShelfNode);
      this.eqLowShelfNode.connect(this.eqMidPeakNode);
      this.eqMidPeakNode.connect(this.eqHighShelfNode);
      branchBTail = this.eqHighShelfNode;
    } else {
      this.eqLowShelfNode = null;
      this.eqMidPeakNode = null;
      this.eqHighShelfNode = null;
    }

    if (typeof audioContext.createWaveShaper === 'function') {
      this.preShaperScaleNode = audioContext.createGain();
      this.preShaperScaleNode.gain.value = PRE_SHAPER_SCALE_GAIN;
      this.softKneeWaveShaperNode = audioContext.createWaveShaper();
      this.softKneeWaveShaperNode.curve = buildSoftKneeWaveShaperCurve(
        SOFT_KNEE_CURVE_SAMPLES,
        SOFT_KNEE_SHAPER_HEADROOM,
      );
      this.softKneeWaveShaperNode.oversample = '2x';
      branchBTail.connect(this.preShaperScaleNode);
      this.preShaperScaleNode.connect(this.softKneeWaveShaperNode);
      this.softKneeWaveShaperNode.connect(audioContext.destination);
    } else {
      this.preShaperScaleNode = null;
      this.softKneeWaveShaperNode = null;
      branchBTail.connect(audioContext.destination);
    }

    this._timeData = new Float32Array(this.analyser.fftSize);
    this._freqData = new Float32Array(this.analyser.frequencyBinCount);

    // 2. Try initializing wLipSync AudioWorklet + WASM
    this.wlipsyncReady = false;
    this.wlipsyncError = null;
    this.wlipsyncNode = null;

    try {
      const ctxSr = Number(audioContext.sampleRate) || 48000;
      // CRITICAL: wLipSync's compiled 256KB WASM ring buffer overflows with
      // `RuntimeError: Out of bounds memory access` on the AudioWorklet render thread
      // whenever hardware sampleRate > 48000 Hz (e.g. 88.2kHz / 96kHz / 192kHz MacBook Pro DAC).
      if (ctxSr > 48000 || ctxSr < 8000) {
        throw new Error(
          `AudioContext sampleRate=${ctxSr}Hz exceeds wLipSync WASM 48kHz buffer bound; using native FFT`,
        );
      }
      if (typeof window !== 'undefined' && window.isSecureContext === false) {
        throw new Error('AudioWorklet requires a secure context (use http://127.0.0.1, localhost, or https)');
      }
      if (!audioContext.audioWorklet) {
        throw new Error('AudioContext.audioWorklet is unavailable in this browser/context');
      }

      let workletTimeoutId = null;
      const initWorkletPromise = (async () => {
        const [mod, profileResp] = await Promise.all([
          import(this.wlipsyncUrl),
          fetch(this.profileUrl, { cache: 'no-cache' }),
        ]);

        if (!mod || typeof mod.createWLipSyncNode !== 'function') {
          throw new Error(`wlipsync module at ${this.wlipsyncUrl} does not export createWLipSyncNode`);
        }
        if (!profileResp.ok) {
          throw new Error(`Failed to fetch profile.json (${profileResp.status})`);
        }

        const profile = validateWLipSyncProfile(await profileResp.json());
        return mod.createWLipSyncNode(audioContext, profile);
      })();

      const node = await Promise.race([
        initWorkletPromise,
        new Promise((_, reject) => {
          if (typeof setTimeout === 'function') {
            workletTimeoutId = setTimeout(
              () => reject(new Error('AudioWorklet init timed out after 1200ms; using native FFT')),
              1200,
            );
          }
        }),
      ]).finally(() => {
        if (workletTimeoutId !== null && typeof clearTimeout === 'function') {
          clearTimeout(workletTimeoutId);
        }
      });

      // Tune node for -18 dBFS normalized voice and lock blockSize=256 ONCE at creation
      // (mutating blockSize at runtime causes a 1.365s ring-buffer wrap deadlock in wLipSync).
      node.minVolume = DEFAULT_MIN_LOG_RMS;
      node.maxVolume = DEFAULT_MAX_LOG_RMS;
      try {
        node.blockSize = WLIPSYNC_FIXED_BLOCK_SIZE;
      } catch {
        // Safe no-op if browser defers AudioParam access before context starts
      }
      this._applyWLipSyncNodeCadence(node);

      // Connect analysisTap -> wlipsyncNode -> silentSink(0) -> destination
      // (Connecting through a zero-gain sink guarantees Chrome & Safari/WebKit
      // always pull AudioWorkletNode.process() without producing double audio.)
      if (!this._silentSink) {
        this._silentSink = audioContext.createGain();
        this._silentSink.gain.value = 0;
        this._silentSink.connect(audioContext.destination);
      }
      analysisTap.connect(node);
      if (this._zeroDelayAnalysisNode) {
        try {
          this._zeroDelayAnalysisNode.connect(node);
        } catch {}
      }
      node.connect(this._silentSink);

      // Guard against WebKit/Safari AudioWorklet crashes (e.g. Bluetooth sample-rate switches)
      node.onprocessorerror = (ev) => {
        try { analysisTap.disconnect(node); } catch {}
        if (this._zeroDelayAnalysisNode) {
          try { this._zeroDelayAnalysisNode.disconnect(node); } catch {}
        }
        try { node.disconnect(); } catch {}
        this.wlipsyncReady = false;
        this.wlipsyncError = (ev && ev.message) || 'AudioWorklet processor error';
        this.wlipsyncNode = null;
        this._resolveActiveEngine();
      };

      this.wlipsyncNode = node;
      this.wlipsyncReady = true;
    } catch (err) {
      this.wlipsyncReady = false;
      this.wlipsyncError = err instanceof Error ? err.message : String(err);
      this.wlipsyncNode = null;
    }

    this._resolveActiveEngine();
    return {
      activeEngine: this.activeEngine,
      wlipsyncReady: this.wlipsyncReady,
      error: this.wlipsyncError,
    };
  }

  _applyWLipSyncNodeCadence(node) {
    if (!node) return;
    // STRICTLY update smoothness only; NEVER mutate node.blockSize at runtime (R07 / B5).
    node.smoothness = this._rapidMode ? 0.010 : 0.015;
  }

  _resolveActiveEngine() {
    if (this.requestedMode === 'rms') {
      this.activeEngine = 'rms';
    } else if (this.requestedMode === 'fft') {
      this.activeEngine = 'fft';
    } else {
      this.activeEngine = this.wlipsyncReady ? 'wlipsync' : 'fft';
    }
    return this.activeEngine;
  }

  getInputNode() {
    return this.getVoiceSourceBus();
  }

  getOutputGain() {
    return this._outputGain;
  }

  getHardwareOutputLatencySec() {
    const ctx = this.audioContext;
    if (!ctx) return 0;
    const base = Number.isFinite(ctx.baseLatency) && ctx.baseLatency > 0 ? ctx.baseLatency : 0;
    const out = Number.isFinite(ctx.outputLatency) && ctx.outputLatency > 0 ? ctx.outputLatency : 0;
    return clamp(base + out, 0, 1.0);
  }

  /**
   * Independent hardware acoustic output latency estimator.
   * macOS Safari/Chrome frequently report outputLatency=0 or <35ms despite real CoreAudio
   * HAL buffering; fall back to realistic 60ms CoreAudio baseline when <35ms or non-finite.
   */
  getEstimatedAcousticLatencySec() {
    const ctx = this.audioContext;
    if (!ctx) return MACOS_COREAUDIO_FALLBACK_LATENCY_SEC;
    const out = Number(ctx.outputLatency);
    if (!Number.isFinite(out) || out < OUTPUT_LATENCY_RELIABLE_MIN_SEC) {
      return MACOS_COREAUDIO_FALLBACK_LATENCY_SEC;
    }
    const base = Number.isFinite(ctx.baseLatency) && ctx.baseLatency > 0 ? ctx.baseLatency : 0;
    return clamp(base + out, 0, 1.0);
  }

  getAnalysisDelaySec() {
    return clamp(
      this.getEstimatedAcousticLatencySec() - LIPSYNC_PIPELINE_GROUP_DELAY_SEC + this._syncOffsetSec,
      0,
      0.75,
    );
  }

  getSyncOffsetMs() {
    return Math.round(this._syncOffsetSec * 1000);
  }

  getLatencyInfo() {
    const hwSec = this.getEstimatedAcousticLatencySec();
    const totalSec = this.getAnalysisDelaySec();
    return {
      hardwareMs: Math.round(hwSec * 1000),
      pipelineGroupDelayMs: Math.round(LIPSYNC_PIPELINE_GROUP_DELAY_SEC * 1000),
      offsetMs: this.getSyncOffsetMs(),
      totalMs: Math.round(totalSec * 1000),
    };
  }

  setSyncOffsetMs(ms) {
    if (typeof ms === 'number' && Number.isFinite(ms)) {
      this._syncOffsetSec = clamp(ms / 1000, -0.25, 0.60);
      this._syncAnalysisDelayNode();
    }
  }

  _syncAnalysisDelayNode() {
    const delayNode = this.netSyncDelayNode || this._analysisDelay;
    if (!delayNode || !this.audioContext) return;
    const target = this.getAnalysisDelaySec();
    if (Math.abs(target - this._lastDelaySec) < 0.002) return;
    this._lastDelaySec = target;
    try {
      delayNode.delayTime.setTargetAtTime(target, this.audioContext.currentTime, 0.02);
    } catch {
      delayNode.delayTime.value = target;
    }
  }

  setOutputGain(v) {
    const clamped = clamp(Number(v), 0, 2);
    this._outputGain = clamped;
    // Apply to Branch B speaker gain only so voiceSourceBus & Branch A lip-sync remain unity pre-gain.
    const targetNode = this.masterVolumeGainNode;
    if (targetNode) {
      this._applyGainParam(targetNode, this._masterVolume * clamped, 0.012);
    }
  }

  setMode(mode) {
    if (mode === 'wlipsync' || mode === 'fft' || mode === 'rms') {
      this.requestedMode = mode;
    }
    return this._resolveActiveEngine();
  }

  setTuning({ gain, vowelIntensity, rapidMode, syncOffsetMs } = {}) {
    if (typeof gain === 'number' && Number.isFinite(gain)) {
      this._gain = clamp(gain, 0.2, 3.0);
    }
    if (typeof vowelIntensity === 'number' && Number.isFinite(vowelIntensity)) {
      this._vowelIntensity = clamp(vowelIntensity, 0.0, 2.0);
    }
    if (typeof syncOffsetMs === 'number' && Number.isFinite(syncOffsetMs)) {
      this.setSyncOffsetMs(syncOffsetMs);
    }
    if (typeof rapidMode === 'boolean') {
      this._rapidMode = rapidMode;
      if (this.analyser) {
        this.analyser.smoothingTimeConstant = 0.08;
      }
      this._applyWLipSyncNodeCadence(this.wlipsyncNode);
    }
  }

  /**
   * Lightweight inter-segment envelope reset so residual open-mouth state from a prior
   * segment does not leak into the onset of the next segment before acoustic playback starts.
   */
  resetSegmentEnvelope() {
    this._externalFrame = null;
    this._smoothVowels = emptyVowels();
    this._smoothVolume = 0;
    this._fastEnv = 0;
    this._syllableRef = 0.08;
    this._runningPeak = RUNNING_PEAK_FLOOR;
    this._blendWeight = 0;
    this._voiceHoldSec = 0;
    this._lastSibilant = 0;
    this._params.PARAM_MOUTH_OPEN_Y = 0;
    this._params.PARAM_MOUTH_FORM_01 = 0;
    this._params.PARAM_MOUTH_SCALE = 0;
    this._params.PARAM_MOUTH_SCALE_Y = 0;
    this._params.PARAM_MOUTH_POS_Y = 0;
  }

  reset() {
    this.resetSegmentEnvelope();
    this._mutedUntilSpeaking = true;
  }

  /**
   * Read time-domain RMS and compute multi-band FFT features dynamically
   * from `audioContext.sampleRate`.
   */
  _analyzeSpectrum() {
    if (this._externalFrame) {
      const extRms = clamp(finiteOr(this._externalFrame.rms, 0), 0, 1);
      const logRms = extRms > 1e-6 ? Math.log10(extRms) : -6;
      const logVol = clamp(
        (logRms - DEFAULT_MIN_LOG_RMS) / (DEFAULT_MAX_LOG_RMS - DEFAULT_MIN_LOG_RMS),
        0,
        1,
      );
      return {
        rms: extRms,
        logVol,
        fftVowels: this._externalFrame.vowels || emptyVowels(),
        sibilant: clamp(finiteOr(this._externalFrame.sibilant, 0), 0, 1),
      };
    }
    if (!this.analyser || !this._timeData || !this._freqData) {
      return {
        rms: 0,
        logVol: 0,
        fftVowels: emptyVowels(),
        sibilant: 0,
      };
    }

    // 1. Time-domain RMS (exact, zero-lag loudness)
    this.analyser.getFloatTimeDomainData(this._timeData);
    let sumSq = 0;
    const len = this._timeData.length;
    for (let i = 0; i < len; i++) {
      const s = this._timeData[i];
      sumSq += s * s;
    }
    const rms = Math.sqrt(sumSq / len);
    const logRms = rms > 1e-6 ? Math.log10(rms) : -6;
    const logVol = clamp(
      (logRms - DEFAULT_MIN_LOG_RMS) / (DEFAULT_MAX_LOG_RMS - DEFAULT_MIN_LOG_RMS),
      0,
      1,
    );

    // 2. Frequency-domain bands & spectral centroid (dynamically scaled by sampleRate)
    this.analyser.getFloatFrequencyData(this._freqData);
    const sr = (this.audioContext && this.audioContext.sampleRate) || 48000;
    const binHz = sr / this.analyser.fftSize;
    const binCount = this._freqData.length;

    const hzToBin = (hz) => clamp(Math.round(hz / binHz), 1, binCount - 1);
    const bLowStart = hzToBin(120);
    const bLowEnd = hzToBin(550);
    const bMidLowEnd = hzToBin(1200);
    const bMidHighEnd = hzToBin(2600);
    const bHighEnd = hzToBin(5500);

    let eLow = 0;
    let eMidLow = 0;
    let eMidHigh = 0;
    let eHigh = 0;
    let weightedFreq = 0;
    let totalMag = 0;

    for (let b = bLowStart; b <= bHighEnd; b++) {
      const db = this._freqData[b];
      if (!Number.isFinite(db) || db <= -82) continue;
      // Convert dB to perceptual linear amplitude weight
      const mag = Math.pow(10, db / 20);
      const freq = b * binHz;
      weightedFreq += freq * mag;
      totalMag += mag;

      if (b <= bLowEnd) {
        eLow += mag;
      } else if (b <= bMidLowEnd) {
        eMidLow += mag;
      } else if (b <= bMidHighEnd) {
        eMidHigh += mag;
      } else {
        eHigh += mag;
      }
    }

    if (totalMag <= 1e-7) {
      return { rms, logVol, fftVowels: emptyVowels(), sibilant: 0 };
    }

    const rLow = eLow / totalMag;
    const rMidLow = eMidLow / totalMag;
    const rMidHigh = eMidHigh / totalMag;
    const rHigh = eHigh / totalMag;
    const centroid = weightedFreq / totalMag;

    // Formant-inspired heuristic scoring (tuned for bright female/anime voices in ZH/JA)
    const rawFft = {
      A: Math.max(0, rMidLow * 1.45 + rMidHigh * 0.55 - rHigh * 0.50) *
         (0.45 + 0.55 * gaussianScore(centroid, 1280, 520)),
      O: Math.max(0, rLow * 0.85 + rMidLow * 1.25 - rMidHigh * 0.45 - rHigh * 0.80) *
         (0.45 + 0.55 * gaussianScore(centroid, 820, 360)),
      U: Math.max(0, rLow * 1.55 + rMidLow * 0.35 - rMidHigh * 0.65 - rHigh * 0.90) *
         (0.45 + 0.55 * gaussianScore(centroid, 500, 260)),
      E: Math.max(0, rMidLow * 0.65 + rMidHigh * 1.40 - rLow * 0.25) *
         (0.45 + 0.55 * gaussianScore(centroid, 1850, 620)),
      I: Math.max(0, rLow * 0.65 + rMidHigh * 0.95 + rHigh * 0.90 - rMidLow * 0.45) *
         (0.45 + 0.55 * gaussianScore(centroid, 2550, 850)),
    };

    const sibilant = clamp((rHigh - 0.26) * 2.6, 0, 1);
    return { rms, logVol, fftVowels: rawFft, sibilant };
  }

  /**
   * Apply winner + runner-up emphasis (inspired by moeru-ai/airi vowel-driver.ts)
   * so vowel targets remain crisp and recognizable instead of muddying together.
   */
  _emphasizeVowels(rawVowels) {
    let winner = 'A';
    let runner = 'E';
    let w1 = -1;
    let w2 = -1;

    for (const k of VOWEL_KEYS) {
      const v = clamp(finiteOr(rawVowels[k], 0), 0, 10);
      if (v > w1) {
        w2 = w1;
        runner = winner;
        w1 = v;
        winner = k;
      } else if (v > w2) {
        w2 = v;
        runner = k;
      }
    }

    if (w1 <= 1e-4) {
      return emptyVowels();
    }

    const out = emptyVowels();
    for (const k of VOWEL_KEYS) {
      const v = Math.max(0, finiteOr(rawVowels[k], 0));
      if (k === winner) {
        out[k] = v;
      } else if (k === runner) {
        out[k] = v * 0.55;
      } else {
        out[k] = v * 0.14;
      }
    }

    // Normalize so the sum is 1.0 (or scaled by dominance)
    const sum = out.A + out.I + out.U + out.E + out.O;
    if (sum > 1e-5) {
      for (const k of VOWEL_KEYS) {
        out[k] = clamp(out[k] / sum, 0, 1);
      }
    }
    return out;
  }

  /**
   * Compute one frame of lip-sync articulation.
   *
   * @param {number} dtSeconds - Frame delta in seconds
   * @param {boolean} isSpeaking - Whether the audio bus currently has active speech playback
   */
  update(dtSeconds, isSpeaking = false) {
    const dt = clamp(finiteOr(dtSeconds, 1 / 60), 1 / 240, 0.1);
    const engine = this._resolveActiveEngine();
    this._syncAnalysisDelayNode();

    if (isSpeaking) {
      this._mutedUntilSpeaking = false;
    }
    if (this._mutedUntilSpeaking) {
      this._smoothVowels = emptyVowels();
      this._smoothVolume = 0;
      this._fastEnv = 0;
      this._blendWeight = 0;
      this._voiceHoldSec = 0;
      this._lastSibilant = 0;
      this._params.PARAM_MOUTH_OPEN_Y = 0;
      this._params.PARAM_MOUTH_FORM_01 = 0;
      this._params.PARAM_MOUTH_SCALE = 0;
      this._params.PARAM_MOUTH_SCALE_Y = 0;
      this._params.PARAM_MOUTH_POS_Y = 0;
      return {
        engine,
        wlipsyncReady: this.wlipsyncReady,
        speaking: false,
        blendWeight: 0,
        volume: 0,
        vowels: emptyVowels(),
        dominantVowel: '-',
        params: {
          PARAM_MOUTH_OPEN_Y: 0,
          PARAM_MOUTH_FORM_01: 0,
          PARAM_MOUTH_SCALE: 0,
          PARAM_MOUTH_SCALE_Y: 0,
          PARAM_MOUTH_POS_Y: 0,
        },
      };
    }

    const spec = this._analyzeSpectrum();
    const usingExternal = Boolean(this._externalFrame);
    const postSpeechSilent = !isSpeaking && spec.rms < 0.008;

    // --- 1. Adaptive loudness & syllable-contrast envelope ---
    // Track running voiced peak so quiet & energetic lines both articulate clearly.
    // Only engage adaptive gain when spec.rms exceeds this.noiseFloor * 1.6 (with 0.13 floor),
    // preventing utterance-start breath / quantization noise from triggering premature mouth open.
    const adaptiveGateRms = this.noiseFloor * 1.6;
    const aboveAdaptiveGate = spec.rms > adaptiveGateRms;
    let adaptiveRms = 0;
    if (aboveAdaptiveGate) {
      if (spec.rms > this._runningPeak) {
        this._runningPeak += (spec.rms - this._runningPeak) * expAlpha(dt, 0.08);
      } else {
        const decayTarget = Math.max(RUNNING_PEAK_FLOOR, spec.rms);
        this._runningPeak += (decayTarget - this._runningPeak) * expAlpha(dt, 1.35);
      }
      adaptiveRms = clamp(spec.rms / Math.max(this._runningPeak, RUNNING_PEAK_FLOOR), 0, 1.35);
    } else {
      this._runningPeak += (RUNNING_PEAK_FLOOR - this._runningPeak) * expAlpha(dt, 1.35);
    }

    // Blend calibrated log-RMS with adaptive linear RMS; fold in wLipSync volume when active.
    // Weighting adaptive linear RMS higher preserves crisp inter-syllable consonant dips
    // instead of log-compressing 15dB valleys into a constantly open jaw.
    const logWeight = this._rapidMode ? 0.22 : 0.34;
    const gatedLogVol = aboveAdaptiveGate
      ? spec.logVol
      : spec.logVol * Math.pow(clamp(spec.rms / Math.max(1e-5, adaptiveGateRms), 0, 1), 2);
    let rawVol = logWeight * gatedLogVol + (1 - logWeight) * Math.min(1, adaptiveRms);
    if (!usingExternal && engine === 'wlipsync' && this.wlipsyncNode && !postSpeechSilent) {
      const wVol = clamp(finiteOr(this.wlipsyncNode.volume, 0), 0, 1);
      const nodeWeight = this._rapidMode ? 0.20 : 0.30;
      rawVol = (1 - nodeWeight) * rawVol + nodeWeight * wVol;
    }

    // Fast vs medium envelope for syllable valley contrast (especially crucial in rapidMode!)
    this._fastEnv += (rawVol - this._fastEnv) * expAlpha(dt, this._rapidMode ? 0.014 : 0.028);
    this._syllableRef += (rawVol - this._syllableRef) * expAlpha(dt, this._rapidMode ? 0.110 : 0.180);

    let shapedVol = rawVol * this._gain;
    if (this._rapidMode && this._syllableRef > 0.05) {
      // Accentuate local peaks & inter-syllable valleys so 急速吐字 never freezes half-open
      const ratio = this._fastEnv / (this._syllableRef + 0.03);
      const contrast = clamp(0.42 + 0.68 * ratio, 0.38, 1.25);
      shapedVol *= contrast;
    }

    // Apply noise floor & perceptual curve
    const noiseFloor = this._rapidMode ? 0.045 : 0.035;
    let targetVolume = 0;
    if (shapedVol > noiseFloor) {
      const norm = clamp((shapedVol - noiseFloor) / (1.0 - noiseFloor), 0, 1);
      const gamma = this._rapidMode ? 0.90 : 0.78;
      targetVolume = Math.pow(norm, gamma);
    }

    const volAttackTc = LIPSYNC_TIMING_CONSTANTS.volAttackTc;
    const volReleaseTc = !isSpeaking
      ? 0.038
      : (this._rapidMode ? LIPSYNC_TIMING_CONSTANTS.volReleaseRapidTc : LIPSYNC_TIMING_CONSTANTS.volReleaseTc);
    const volTc = targetVolume > this._smoothVolume ? volAttackTc : volReleaseTc;
    this._smoothVolume += (targetVolume - this._smoothVolume) * expAlpha(dt, volTc);
    if (this._smoothVolume < 0.004 && !isSpeaking) {
      this._smoothVolume = 0;
    }
    const volume = clamp(this._smoothVolume, 0, 1);

    // --- 2. Voiced / Speaking Gate (blendWeight) ---
    const audioVoiced = volume > 0.032 || rawVol > 0.055;
    if (isSpeaking || (!postSpeechSilent && audioVoiced)) {
      this._voiceHoldSec = this._rapidMode ? 0.08 : 0.13;
    } else if (postSpeechSilent) {
      this._voiceHoldSec = 0;
    } else {
      this._voiceHoldSec = Math.max(0, this._voiceHoldSec - dt);
    }

    const gateActive = Boolean(isSpeaking) || this._voiceHoldSec > 0;
    const gateTarget = gateActive ? 1.0 : 0.0;
    const gateAttackTc = LIPSYNC_TIMING_CONSTANTS.gateAttackTc;
    const gateReleaseTc = postSpeechSilent
      ? 0.048
      : (this._rapidMode ? LIPSYNC_TIMING_CONSTANTS.gateReleaseRapidTc : LIPSYNC_TIMING_CONSTANTS.gateReleaseTc);
    const gateTc = gateActive ? gateAttackTc : gateReleaseTc;
    this._blendWeight += (gateTarget - this._blendWeight) * expAlpha(dt, gateTc);
    if (this._blendWeight < 0.0015 && !gateActive) {
      this._blendWeight = 0;
    }
    const blendWeight = clamp(this._blendWeight, 0, 1);

    // --- 3. Vowel Extraction per Engine ---
    let rawVowels = emptyVowels();
    let sibilantFactor = spec.sibilant;

    if (!usingExternal && engine === 'wlipsync' && this.wlipsyncNode && this.wlipsyncNode.weights) {
      const w = this.wlipsyncNode.weights;
      const wA = Math.max(0, finiteOr(w.A, 0));
      const wI = Math.max(0, finiteOr(w.I, 0));
      const wU = Math.max(0, finiteOr(w.U, 0));
      const wE = Math.max(0, finiteOr(w.E, 0));
      const wO = Math.max(0, finiteOr(w.O, 0));
      const wS = Math.max(0, finiteOr(w.S, 0));

      const vowelSum = wA + wI + wU + wE + wO;
      sibilantFactor = clamp(Math.max(wS * 0.85, spec.sibilant * 0.75), 0, 1);

      if (vowelSum > 0.02) {
        rawVowels = {
          A: wA,
          // Light I-bias on S avoids sudden jaw snaps while keeping sibilants narrow
          I: wI + wS * 0.22,
          U: wU,
          E: wE,
          O: wO,
        };
      } else if (volume > 0.04) {
        // First ~10ms onset before first AudioWorklet postMessage arrives: seamlessly seed from FFT
        rawVowels = spec.fftVowels;
      }
    } else if (engine === 'fft' || (usingExternal && engine !== 'rms')) {
      rawVowels = spec.fftVowels;
    } else {
      // 'rms' mode: 1D neutral openness
      rawVowels = { A: volume, I: 0, U: 0, E: 0, O: 0 };
      sibilantFactor = 0;
    }

    const emphasized = engine === 'rms'
      ? { A: volume, I: 0, U: 0, E: 0, O: 0 }
      : this._emphasizeVowels(rawVowels);

    // Scale reported vowel weights by live speech energy so HUD meters reflect active articulation
    const vowelAttackTc = LIPSYNC_TIMING_CONSTANTS.vowelAttackTc;
    const vowelReleaseTc = !isSpeaking
      ? 0.042
      : (this._rapidMode ? LIPSYNC_TIMING_CONSTANTS.vowelReleaseRapidTc : LIPSYNC_TIMING_CONSTANTS.vowelReleaseTc);
    const vowelsOut = emptyVowels();

    for (const k of VOWEL_KEYS) {
      const target = engine === 'rms'
        ? (k === 'A' ? volume : 0)
        : clamp(emphasized[k] * Math.min(1, volume * 1.15), 0, 1);
      const tc = target > this._smoothVowels[k] ? vowelAttackTc : vowelReleaseTc;
      this._smoothVowels[k] += (target - this._smoothVowels[k]) * expAlpha(dt, tc);
      if (this._smoothVowels[k] < 0.005 && volume < 0.02) {
        this._smoothVowels[k] = 0;
      }
      vowelsOut[k] = clamp(this._smoothVowels[k], 0, 1);
    }

    this._lastSibilant += (sibilantFactor - this._lastSibilant) * expAlpha(dt, 0.04);

    // Identify dominant vowel for telemetry HUD
    let dominantVowel = '-';
    let bestV = 0.04;
    for (const k of VOWEL_KEYS) {
      if (vowelsOut[k] > bestV) {
        bestV = vowelsOut[k];
        dominantVowel = k;
      }
    }

    // --- 4. Map Vowels + Envelope onto Megumin's 4-Axis Mouth Rig ---
    let targetOpenY = 0;
    let targetForm = 0;
    let targetScale = 0;
    let targetScaleY = 0;
    let targetPosY = 0;

    if (engine === 'rms') {
      targetOpenY = clamp(volume, 0, 1);
      targetForm = 0;
      targetScale = 0;
      targetScaleY = 0;
      targetPosY = 0;
    } else {
      const vSum = vowelsOut.A + vowelsOut.I + vowelsOut.U + vowelsOut.E + vowelsOut.O;
      if (vSum > 1e-4 && volume > 0.015) {
        let weightedOpen = 0;
        let weightedForm = 0;
        let weightedScale = 0;
        let weightedScaleY = 0;
        let weightedPosY = 0;

        for (const k of VOWEL_KEYS) {
          const share = vowelsOut[k] / vSum;
          const pose = VOWEL_POSE_PRESETS[k];
          weightedOpen += share * pose.openY;
          weightedForm += share * pose.form;
          weightedScale += share * pose.scale;
          weightedScaleY += share * pose.scaleY;
          weightedPosY += share * pose.posY;
        }

        // Fold in gentle sibilant narrowing on high-frequency consonant frames
        const sibMix = clamp(this._lastSibilant * 0.55, 0, 0.55);
        weightedOpen = weightedOpen * (1 - sibMix) + SIBILANT_POSE.openY * sibMix;
        weightedForm = weightedForm * (1 - sibMix) + SIBILANT_POSE.form * sibMix;
        weightedScale = weightedScale * (1 - sibMix) + SIBILANT_POSE.scale * sibMix;
        weightedScaleY = weightedScaleY * (1 - sibMix) + SIBILANT_POSE.scaleY * sibMix;
        weightedPosY = weightedPosY * (1 - sibMix) + SIBILANT_POSE.posY * sibMix;

        // Modulate vertical open by volume & vowel aperture; keep A/O tall vs I/U tight
        const openEnvelope = clamp(volume * (0.20 + 0.86 * weightedOpen), 0, 1);
        // Shape intensity scales smoothly with speech energy so closed pauses relax naturally
        const shapeActivity = clamp(Math.pow(volume, 0.65) * this._vowelIntensity, 0, 1.35);

        targetOpenY = openEnvelope;
        targetForm = weightedForm * shapeActivity;
        targetScale = weightedScale * shapeActivity;
        targetScaleY = weightedScaleY * shapeActivity;
        targetPosY = weightedPosY * shapeActivity;
      } else {
        targetOpenY = 0;
        targetForm = 0;
        targetScale = 0;
        targetScaleY = 0;
        targetPosY = 0;
      }
    }

    // Smooth final parameter curves with asymmetric attack/release
    const openAttackTc = LIPSYNC_TIMING_CONSTANTS.openAttackTc;
    const openReleaseTc = !isSpeaking
      ? 0.038
      : (this._rapidMode ? LIPSYNC_TIMING_CONSTANTS.openReleaseRapidTc : LIPSYNC_TIMING_CONSTANTS.openReleaseTc);
    const openTc = targetOpenY > this._params.PARAM_MOUTH_OPEN_Y ? openAttackTc : openReleaseTc;
    const shapeTc = !isSpeaking ? 0.042 : (this._rapidMode ? 0.022 : 0.030);

    this._params.PARAM_MOUTH_OPEN_Y = clamp(
      this._params.PARAM_MOUTH_OPEN_Y + (targetOpenY - this._params.PARAM_MOUTH_OPEN_Y) * expAlpha(dt, openTc),
      0.0,
      1.0,
    );
    this._params.PARAM_MOUTH_FORM_01 = clamp(
      this._params.PARAM_MOUTH_FORM_01 + (targetForm - this._params.PARAM_MOUTH_FORM_01) * expAlpha(dt, shapeTc),
      -1.45, // Keep clear of -2.0 angry shout extreme during normal speech
      1.65,
    );
    this._params.PARAM_MOUTH_SCALE = clamp(
      this._params.PARAM_MOUTH_SCALE + (targetScale - this._params.PARAM_MOUTH_SCALE) * expAlpha(dt, shapeTc),
      -1.0,
      1.0,
    );
    this._params.PARAM_MOUTH_SCALE_Y = clamp(
      this._params.PARAM_MOUTH_SCALE_Y + (targetScaleY - this._params.PARAM_MOUTH_SCALE_Y) * expAlpha(dt, shapeTc),
      -1.0,
      1.0,
    );
    this._params.PARAM_MOUTH_POS_Y = clamp(
      this._params.PARAM_MOUTH_POS_Y + (targetPosY - this._params.PARAM_MOUTH_POS_Y) * expAlpha(dt, shapeTc),
      -0.25,
      0.25,
    );

    return {
      engine,
      wlipsyncReady: this.wlipsyncReady,
      speaking: gateActive,
      blendWeight,
      volume,
      vowels: vowelsOut,
      dominantVowel,
      params: {
        PARAM_MOUTH_OPEN_Y: clamp(this._params.PARAM_MOUTH_OPEN_Y, 0.0, 1.0),
        PARAM_MOUTH_FORM_01: clamp(this._params.PARAM_MOUTH_FORM_01, -2.0, 2.0),
        PARAM_MOUTH_SCALE: clamp(this._params.PARAM_MOUTH_SCALE, -1.0, 1.0),
        PARAM_MOUTH_SCALE_Y: clamp(this._params.PARAM_MOUTH_SCALE_Y, -1.0, 1.0),
        PARAM_MOUTH_POS_Y: clamp(this._params.PARAM_MOUTH_POS_Y, -1.0, 1.0),
      },
    };
  }
}

export default MeguminLipSyncEngine;
