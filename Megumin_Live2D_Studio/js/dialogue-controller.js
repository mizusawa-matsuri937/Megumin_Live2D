/**
 * DialogueController — Multi-segment bilingual AI dialogue orchestrator for Megumin Live2D Studio.
 *
 * Pure ES module with zero top-level `window` / `document` dependencies (100% bare `jsc -m` safe).
 * Coordinates:
 *   - Synchronous user-gesture AudioContext keepalive before `/api/chat`
 *   - Monotonic `turnId` + host-safe AbortController turn isolation & instant interrupt
 *   - 3-way voice language routing (`auto` / `ja` / `zh`) with non-empty fallback protection
 *   - Single-lock Qwen3-TTS N-segment bilingual pipeline:
 *       seg 0 streaming (`speakStream`) -> background WAV prefetch (`settle(synthesizeWav)`)
 *       -> dynamic mid-playback prefetch invalidation on `setVoiceLangMode`
 *       -> `waitForPlaybackEnd` -> seamless `playDecodedBuffer` for seg 1..K-1
 *   - Single-segment TTS error fallback (1.8s abortable subtitle hold, zero unhandledrejection)
 *   - `fallback: true` text-only neutral mode (skips TTS, zero MemoryStore pollution)
 *   - ChoreographyDirector decoupling: per-turn plan generation, audio-start frame sync
 *     (`preloadDirectorPlan` -> `onAudioStart` -> `applyDirectorPlan`), Body-Hold telemetry,
 *     `#chkExprOnly` fallback lock, and legacy Stage stub auto-fallback
 *   - End-of-turn `neutral` reset + `turnId`-gated 3.5s subtitle auto-fade
 */

import {
  ChoreographyDirector,
  resolveSegmentChoreography,
  resolveTieredExprWeightRange,
} from './choreography-director.js';
import { buildAudioDynamicsStateSnapshot } from './audio-dynamics.js';

const VALID_EMOTIONS = new Set([
  'neutral',
  'happy',
  'proud',
  'angry',
  'sad',
  'shy',
  'surprised',
  'excited',
]);

const VALID_VOICE_LANG_MODES = new Set(['auto', 'ja', 'zh']);
const PRONOUNCEABLE_RE = /[\u4e00-\u9fff\u3040-\u30ffA-Za-z0-9]/;
const CLAUSE_SPLIT_PUNCT_RE = /[。！？!?、，…]/;
const CLAUSE_TRAILING_PUNCT_RE = /[。！？!?…]/;
const CLAUSE_CLOSING_QUOTE_RE = /[」』”）)]/;
const CLAUSE0A_STREAMING_INTERVAL = 0.25;

function hasPronounceableChar(text) {
  return typeof text === 'string' && PRONOUNCEABLE_RE.test(text);
}

/**
 * Pure first-segment micro-splitting helper (`clause0a` + `clause0b`) for low-TTFA fast-start.
 * Splits ONLY when trimmed text length >= `minTotalLen` (> 24 chars by default) AND a natural
 * pause punctuation (`。！？!?、，…`) ends within `[minSplitLen, maxSplitLen]` (`[8, 26]`).
 * Guarantees `clause0a + clause0b === text` whenever `split === true`.
 */
export function splitFirstSegmentClause(
  rawText,
  { minTotalLen = 25, minSplitLen = 8, maxSplitLen = 26 } = {},
) {
  const text = typeof rawText === 'string' ? rawText.trim() : '';
  const minTotal = Math.max(1, Number(minTotalLen) || 25);
  const minSplit = Math.max(1, Number(minSplitLen) || 8);
  const maxSplit = Math.max(minSplit, Number(maxSplitLen) || 26);

  if (!text || text.length < minTotal) {
    return { split: false, clause0a: text, clause0b: '', splitIndex: -1 };
  }

  const loIdx = minSplit - 1;
  const hiIdx = Math.min(text.length - 1, maxSplit - 1);
  for (let i = loIdx; i <= hiIdx; i += 1) {
    if (!CLAUSE_SPLIT_PUNCT_RE.test(text[i])) continue;
    let endPos = i + 1;
    while (endPos < text.length && CLAUSE_TRAILING_PUNCT_RE.test(text[endPos])) {
      endPos += 1;
    }
    while (endPos < text.length && CLAUSE_CLOSING_QUOTE_RE.test(text[endPos])) {
      endPos += 1;
    }
    const clause0a = text.slice(0, endPos);
    const clause0b = text.slice(endPos);
    if (
      clause0a.length >= minSplit &&
      clause0b.trim().length >= 2 &&
      hasPronounceableChar(clause0a) &&
      hasPronounceableChar(clause0b)
    ) {
      return {
        split: true,
        clause0a,
        clause0b,
        splitIndex: endPos,
      };
    }
    i = endPos - 1;
  }

  return { split: false, clause0a: text, clause0b: '', splitIndex: -1 };
}

/**
 * Pure NDJSON chunk line splitter (partial-line & CRLF safe, bare `jsc -m` compatible).
 */
export function parseNdjsonStreamChunk(carry = '', chunkText = '') {
  const combined =
    (typeof carry === 'string' ? carry : '') +
    (typeof chunkText === 'string' ? chunkText : '');
  const lines = combined.split('\n');
  const nextCarry = lines.pop() ?? '';
  const events = [];
  for (let i = 0; i < lines.length; i += 1) {
    const rawLine = lines[i].replace(/\r$/, '').trim();
    if (!rawLine) continue;
    try {
      const parsed = JSON.parse(rawLine);
      if (parsed && typeof parsed === 'object') {
        events.push(parsed);
      }
    } catch {
      // Ignore malformed line defensively
    }
  }
  return { events, carry: nextCarry };
}

function decodeUtf8BytesFallback(bytes) {
  let out = '';
  let i = 0;
  const n = bytes.length;
  while (i < n) {
    const b0 = bytes[i++];
    if (b0 < 0x80) {
      out += String.fromCharCode(b0);
    } else if ((b0 & 0xe0) === 0xc0 && i < n) {
      const b1 = bytes[i++];
      out += String.fromCharCode(((b0 & 0x1f) << 6) | (b1 & 0x3f));
    } else if ((b0 & 0xf0) === 0xe0 && i + 1 < n) {
      const b1 = bytes[i++];
      const b2 = bytes[i++];
      out += String.fromCharCode(((b0 & 0x0f) << 12) | ((b1 & 0x3f) << 6) | (b2 & 0x3f));
    } else if ((b0 & 0xf8) === 0xf0 && i + 2 < n) {
      const b1 = bytes[i++];
      const b2 = bytes[i++];
      const b3 = bytes[i++];
      const cp = (((b0 & 0x07) << 18) | ((b1 & 0x3f) << 12) | ((b2 & 0x3f) << 6) | (b3 & 0x3f)) - 0x10000;
      out += String.fromCharCode(0xd800 + (cp >> 10), 0xdc00 + (cp & 0x3ff));
    }
  }
  return out;
}

function hasRealUtf8TextDecoder() {
  if (typeof TextDecoder !== 'function') return false;
  try {
    return new TextDecoder('utf-8').decode(new Uint8Array([0xe3, 0x81, 0x82])) === 'あ';
  } catch {
    return false;
  }
}

function createUtf8ChunkDecoder() {
  if (hasRealUtf8TextDecoder()) {
    const dec = new TextDecoder('utf-8');
    return {
      decode(bytes) {
        return dec.decode(bytes, { stream: true });
      },
      flush() {
        return dec.decode();
      },
    };
  }
  let pending = new Uint8Array(0);
  return {
    decode(bytes) {
      let buf = bytes;
      if (pending.length > 0) {
        buf = new Uint8Array(pending.length + bytes.length);
        buf.set(pending, 0);
        buf.set(bytes, pending.length);
        pending = new Uint8Array(0);
      }
      let cut = buf.length;
      if (cut > 0 && (buf[cut - 1] & 0x80) !== 0) {
        let start = cut - 1;
        let cont = 0;
        while (start >= 0 && cont < 3 && (buf[start] & 0xc0) === 0x80) {
          start -= 1;
          cont += 1;
        }
        if (start >= 0) {
          const lead = buf[start];
          let need = 1;
          if ((lead & 0xe0) === 0xc0) need = 2;
          else if ((lead & 0xf0) === 0xe0) need = 3;
          else if ((lead & 0xf8) === 0xf0) need = 4;
          if (cut - start < need) {
            pending = buf.slice(start);
            cut = start;
          }
        }
      }
      return cut > 0 ? decodeUtf8BytesFallback(cut === buf.length ? buf : buf.subarray(0, cut)) : '';
    },
    flush() {
      if (pending.length === 0) return '';
      const out = decodeUtf8BytesFallback(pending);
      pending = new Uint8Array(0);
      return out;
    },
  };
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

function safeSetTimeout(fn, delayMs) {
  if (typeof setTimeout === 'function') {
    return setTimeout(fn, delayMs);
  }
  return null;
}

function safeClearTimeout(timerId) {
  if (timerId !== null && timerId !== undefined && typeof clearTimeout === 'function') {
    clearTimeout(timerId);
  }
}

function normalizeEmotion(raw) {
  if (typeof raw !== 'string') return 'neutral';
  const key = raw.trim().toLowerCase();
  return VALID_EMOTIONS.has(key) ? key : 'neutral';
}

export function normalizeVoiceLangMode(mode) {
  if (typeof mode !== 'string') return 'auto';
  const key = mode.trim().toLowerCase();
  return VALID_VOICE_LANG_MODES.has(key) ? key : 'auto';
}

export function normalizeModelProfile(profileId) {
  if (typeof profileId !== 'string') return null;
  const trimmed = profileId.trim();
  return trimmed || null;
}

export function normalizeSegmentLang(rawLang) {
  return typeof rawLang === 'string' && rawLang.trim().toLowerCase() === 'zh' ? 'zh' : 'ja';
}

/**
 * Pure bilingual routing table for a dialogue segment under the active `voiceLangMode`.
 * Guarantees `ja` mode never sends empty text to TTS when `seg.ja` is blank (falls back to `seg.zh`).
 */
export function resolveSegmentSpeech(seg, voiceLangMode = 'auto') {
  const mode = normalizeVoiceLangMode(voiceLangMode);
  const segLang = normalizeSegmentLang(seg && seg.lang);
  const jaText = typeof (seg && seg.ja) === 'string' ? seg.ja.trim() : '';
  const zhText = typeof (seg && seg.zh) === 'string' ? seg.zh.trim() : '';

  if (mode === 'zh') {
    if (zhText && hasPronounceableChar(zhText)) {
      return {
        text: zhText,
        lang: 'zh',
        spokenLang: 'zh',
        fallbackFromEmptyJa: false,
        showJaSubtitle: false,
      };
    }
    if (jaText) {
      return {
        text: jaText,
        lang: 'ja',
        spokenLang: 'ja',
        fallbackFromEmptyJa: false,
        showJaSubtitle: true,
      };
    }
    return {
      text: '',
      lang: 'zh',
      spokenLang: 'zh',
      fallbackFromEmptyJa: false,
      showJaSubtitle: false,
    };
  }

  if (mode === 'ja') {
    if (jaText) {
      return {
        text: jaText,
        lang: 'ja',
        spokenLang: 'ja',
        fallbackFromEmptyJa: false,
        showJaSubtitle: true,
      };
    }
    return {
      text: zhText,
      lang: 'zh',
      spokenLang: 'zh',
      fallbackFromEmptyJa: Boolean(zhText),
      showJaSubtitle: false,
    };
  }

  // mode === 'auto': follow segment lang, with safe non-empty fallback
  if (segLang === 'zh' || !jaText) {
    return {
      text: zhText,
      lang: 'zh',
      spokenLang: 'zh',
      fallbackFromEmptyJa: segLang === 'ja' && !jaText && Boolean(zhText),
      showJaSubtitle: false,
    };
  }

  return {
    text: jaText,
    lang: 'ja',
    spokenLang: 'ja',
    fallbackFromEmptyJa: false,
    showJaSubtitle: true,
  };
}

/**
 * Emotion-coupled Qwen3-TTS sampling parameter helper.
 * Modulates `temperature` within safe [0.55, 0.85] and `top_p` within [0.75, 0.92]
 * ONLY when dynamic audio is enabled in dialogue mode; preserves exact manual values
 * when disabled or in direct dubbing mode.
 */
export function resolveDynamicTtsSampling(
  baseTemp = 0.7,
  baseTopP = 0.85,
  ctx = {},
) {
  const {
    emotion = 'neutral',
    intensity = 'mid',
    flavor = 'default',
    dynamicAudioEnabled = false,
    mode = 'dialogue',
  } = ctx || {};
  const hasT0 = baseTemp !== null && baseTemp !== undefined && baseTemp !== '';
  const hasP0 = baseTopP !== null && baseTopP !== undefined && baseTopP !== '';
  const t0 = hasT0 && Number.isFinite(Number(baseTemp)) ? Number(baseTemp) : 0.7;
  const p0 = hasP0 && Number.isFinite(Number(baseTopP)) ? Number(baseTopP) : 0.85;
  const safeMode = typeof mode === 'string' ? mode.trim().toLowerCase() : 'dialogue';
  if (!dynamicAudioEnabled || safeMode === 'direct') {
    return { temperature: t0, top_p: p0, modulated: false };
  }

  const emo = String(emotion || 'neutral').trim().toLowerCase();
  const inten = String(intensity || 'mid').trim().toLowerCase();
  const flv = String(flavor || 'default').trim().toLowerCase();

  let dTemp = 0.0;
  let dTopP = 0.0;
  if (flv === 'exhausted') {
    dTemp = -0.04;
    dTopP = -0.03;
  } else if (
    flv === 'chant' ||
    flv === 'fierce' ||
    ((emo === 'excited' || emo === 'angry') && inten === 'high')
  ) {
    dTemp = 0.08;
    dTopP = 0.03;
  } else if (
    ((emo === 'excited' || emo === 'angry') && inten === 'mid') ||
    (emo === 'surprised' && inten === 'high')
  ) {
    dTemp = 0.05;
    dTopP = 0.03;
  } else if (flv === 'gentle' || ((emo === 'sad' || emo === 'shy') && inten === 'low')) {
    dTemp = -0.02;
    dTopP = -0.02;
  }

  const clampNum = (v, lo, hi) => (v < lo ? lo : (v > hi ? hi : v));
  return {
    temperature: Number(clampNum(t0 + dTemp, 0.55, 0.85).toFixed(3)),
    top_p: Number(clampNum(p0 + dTopP, 0.75, 0.92).toFixed(3)),
    modulated: dTemp !== 0 || dTopP !== 0,
  };
}

export function buildBilingualTtsPayload(baseOptions, speech, dynamicsCtx = null) {
  const base = baseOptions && typeof baseOptions === 'object' ? baseOptions : {};
  const hasStreamingInterval =
    base.streaming_interval !== null &&
    base.streaming_interval !== undefined &&
    base.streaming_interval !== '';
  const streamingInterval = hasStreamingInterval ? Number(base.streaming_interval) : NaN;
  const hasTemp =
    base.temperature !== null && base.temperature !== undefined && base.temperature !== '';
  const hasTopP = base.top_p !== null && base.top_p !== undefined && base.top_p !== '';
  const rawTemp = hasTemp ? Number(base.temperature) : NaN;
  const rawTopP = hasTopP ? Number(base.top_p) : NaN;
  const baseTemp = Number.isFinite(rawTemp) ? rawTemp : 0.7;
  const baseTopP = Number.isFinite(rawTopP) ? rawTopP : 0.85;
  const seed = Number.parseInt(base.seed, 10);
  const customMaxTokens = Number.parseInt(base.max_new_tokens, 10);

  let finalTemp = baseTemp;
  let finalTopP = baseTopP;
  if (dynamicsCtx && typeof dynamicsCtx === 'object') {
    const sampled = resolveDynamicTtsSampling(baseTemp, baseTopP, dynamicsCtx);
    finalTemp = sampled.temperature;
    finalTopP = sampled.top_p;
  }

  const payload = {
    ...base,
    precision: typeof base.precision === 'string' && base.precision ? base.precision : '8bit',
    streaming_interval:
      Number.isFinite(streamingInterval) && streamingInterval > 0 ? streamingInterval : 0.32,
    temperature: finalTemp,
    top_p: finalTopP,
    seed: Number.isFinite(seed) ? seed : 42,
    max_new_tokens: 520,
    text: String((speech && speech.text) || ''),
    lang: speech && speech.lang === 'zh' ? 'zh' : 'ja',
  };
  if (Number.isFinite(customMaxTokens) && customMaxTokens >= 80 && customMaxTokens <= 600) {
    payload.max_new_tokens = customMaxTokens;
  }
  return payload;
}

/**
 * Wrap any Promise so rejections are always captured as `{ ok: false, error }`.
 * Prevents `unhandledrejection` when background prefetches fail fast (e.g. HTTP 500)
 * while the current segment is still playing.
 */
function settle(promise) {
  return Promise.resolve(promise).then(
    (value) => ({ ok: true, value }),
    (error) => ({ ok: false, error }),
  );
}

/**
 * Abortable delay helper for single-segment TTS error subtitle hold (`ttsErrorHoldMs`).
 * Safe in bare JavaScriptCore runtimes without global `setTimeout`/`clearTimeout`.
 */
function abortableDelay(ms, signal = null) {
  const delay = Math.max(0, Number(ms) || 0);
  if (signal?.aborted) return Promise.resolve(false);
  if (delay === 0 || typeof setTimeout !== 'function') return Promise.resolve(true);

  return new Promise((resolve) => {
    let done = false;
    let timerId = null;

    const finish = (completed) => {
      if (done) return;
      done = true;
      if (timerId !== null) {
        safeClearTimeout(timerId);
        timerId = null;
      }
      if (signal) {
        signal.removeEventListener('abort', onAbort);
      }
      resolve(completed);
    };

    const onAbort = () => finish(false);

    timerId = safeSetTimeout(() => finish(true), delay);
    if (signal) {
      if (signal.aborted) {
        finish(false);
      } else {
        signal.addEventListener('abort', onAbort, { once: true });
      }
    }
  });
}

function normalizeSegmentRecord(s) {
  const base = {
    ja: typeof s?.ja === 'string' ? s.ja : '',
    zh: typeof s?.zh === 'string' ? s.zh : '',
    emotion: normalizeEmotion(s?.emotion),
    lang: normalizeSegmentLang(s?.lang),
  };
  const hasIntensity = Boolean(
    s && typeof s === 'object' && Object.prototype.hasOwnProperty.call(s, 'intensity'),
  );
  const hasFlavor = Boolean(
    s && typeof s === 'object' && Object.prototype.hasOwnProperty.call(s, 'flavor'),
  );
  if (hasIntensity || hasFlavor) {
    const resolved = resolveSegmentChoreography(s);
    base.intensity = resolved.intensity;
    base.flavor = resolved.flavor;
  }
  return base;
}

function emptySubtitle() {
  return {
    visible: false,
    zh: '',
    ja: '',
    emotion: 'neutral',
    lang: 'ja',
    spokenLang: 'ja',
    showJaSubtitle: false,
    fallback: false,
    isError: false,
    intensity: 'low',
    flavor: 'default',
    motion: '00_Wait_01',
    expression: null,
    exprWeight: 0,
    eyeGlow: false,
    eyeGlowWeight: 0,
    bodyHeld: false,
  };
}

export class DialogueController {
  constructor({
    stage = null,
    audioBus = null,
    director = null,
    getTtsOptions = null,
    ttsOptionsProvider = null,
    onStateChange = null,
    onSubtitleChange = null,
    onTurnStart = null,
    onTurnReply = null,
    onTurnError = null,
    onHistoryChange = null,
    onSegmentStart = null,
    onWarning = null,
    onMemoryProfileChange = null,
    getCostumeState = null,
    onCostumeAction = null,
    fetchImpl = null,
    subtitleFadeDelayMs = 3500,
    ttsErrorHoldMs = 1800,
    maxHistoryTurns = 25,
    exprOnlyMode = false,
    voiceLangMode = 'auto',
    modelProfile = null,
    dynamicAudioEnabled = true,
    masterVolume = 1.0,
  } = {}) {
    this.stage = stage;
    this.audioBus = audioBus;
    this.director = director || new ChoreographyDirector();
    this.getTtsOptions =
      typeof getTtsOptions === 'function'
        ? getTtsOptions
        : (typeof ttsOptionsProvider === 'function' ? ttsOptionsProvider : null);
    this.onStateChange = onStateChange;
    this.onSubtitleChange = onSubtitleChange;
    this.onTurnStart = onTurnStart;
    this.onTurnReply = onTurnReply;
    this.onTurnError = onTurnError;
    this.onHistoryChange = onHistoryChange;
    this.onSegmentStart = onSegmentStart;
    this.onWarning = onWarning;
    this.onMemoryProfileChange = onMemoryProfileChange;
    this.getCostumeState = typeof getCostumeState === 'function' ? getCostumeState : null;
    this.onCostumeAction = typeof onCostumeAction === 'function' ? onCostumeAction : null;
    this._lastCostumeAction = null;
    this._fetchImpl = typeof fetchImpl === 'function' ? fetchImpl : null;

    this.state = 'idle'; // 'idle' | 'thinking' | 'speaking' | 'error'
    this.turnId = 0;
    this._turnAbortCtrl = null;
    this._activeStreamReader = null;
    this._activeContinuationToken = null;
    this._activePrefetch = null;
    this._activeTurnContext = null;
    this._activeRawSegment = null;
    this._activeSpokenSpeech = null;
    this._isSegmentPlaying = false;
    this._appliedDirectorPlan = null;
    this._rawActiveDirectorPlan = null;
    this.segmentIndex = -1;
    this.segmentCount = 0;
    this.currentEmotion = 'neutral';
    this.fallback = false;
    this.lastError = null;
    this.prefetchReady = false;

    this.subtitleFadeDelayMs = Number.isFinite(Number(subtitleFadeDelayMs))
      ? Number(subtitleFadeDelayMs)
      : 3500;
    this.ttsErrorHoldMs = Number.isFinite(Number(ttsErrorHoldMs))
      ? Number(ttsErrorHoldMs)
      : 1800;
    this.maxHistoryTurns = Number.isFinite(Number(maxHistoryTurns))
      ? Number(maxHistoryTurns)
      : 25;

    this._exprOnlyMode = Boolean(exprOnlyMode);
    this._voiceLangMode = normalizeVoiceLangMode(voiceLangMode);
    this._modelProfile = normalizeModelProfile(modelProfile);
    this._dynamicAudioEnabled = Boolean(dynamicAudioEnabled);
    this._dynamicAudioExplicit = false;
    const rawVol =
      masterVolume === null || masterVolume === undefined || masterVolume === ''
        ? 1.0
        : Number(masterVolume);
    this._masterVolume = Number.isFinite(rawVol) ? Math.max(0.0, Math.min(1.5, rawVol)) : 1.0;
    this._masterVolumeExplicit = false;
    this._subtitle = emptySubtitle();
    this._subtitleFadeTimer = null;
    this._history = [];
    this._config = null;
    this._memoryProfile = null;
    this._ltmState = null;
  }

  get fetchImpl() {
    return this._fetchImpl;
  }

  set fetchImpl(fn) {
    this._fetchImpl = typeof fn === 'function' ? fn : null;
  }

  _getFetch() {
    if (this._fetchImpl) return this._fetchImpl;
    if (typeof globalThis.fetch === 'function') {
      return globalThis.fetch.bind(globalThis);
    }
    throw new Error('fetch API is unavailable in current runtime');
  }

  setConfig(cfg) {
    if (!cfg || typeof cfg !== 'object') return;
    this._config = { ...cfg };

    const fadeMs = Number(cfg.subtitle_fade_delay_ms);
    if (Number.isFinite(fadeMs) && fadeMs >= 0) {
      this.subtitleFadeDelayMs = fadeMs;
    }

    const holdMs = Number(cfg.tts_error_hold_ms);
    if (Number.isFinite(holdMs) && holdMs >= 0) {
      this.ttsErrorHoldMs = holdMs;
    }

    const maxTurns = Number(cfg.max_history_turns ?? cfg.max_turns);
    if (Number.isFinite(maxTurns) && maxTurns > 0) {
      this.maxHistoryTurns = Math.floor(maxTurns);
    }

    const dirCfg = cfg.director_config || cfg.emotions;
    if (dirCfg && typeof dirCfg === 'object') {
      if (this.director && typeof this.director.setEmotionMap === 'function') {
        this.director.setEmotionMap(dirCfg);
      }
      if (this.stage && typeof this.stage.setEmotionMap === 'function') {
        this.stage.setEmotionMap(dirCfg);
      }
    }
  }

  setExprOnlyMode(enabled) {
    this._exprOnlyMode = Boolean(enabled);
    const hasActiveRaw = Boolean(
      this._rawActiveDirectorPlan &&
      this._rawActiveDirectorPlan.recipeId !== 'settle:neutral',
    );

    if (hasActiveRaw) {
      const effectivePlan = this._resolveEffectivePlan(this._rawActiveDirectorPlan);
      this._appliedDirectorPlan = effectivePlan;
      Promise.resolve(
        this._applyStagePlan(this._rawActiveDirectorPlan, { immediate: false }),
      ).catch(() => {});

      if (this._subtitle.visible && !this._subtitle.fallback && !this._subtitle.isError) {
        this._setSubtitle({
          ...this._subtitle,
          intensity: effectivePlan.intensity,
          flavor: effectivePlan.flavor,
          motion: effectivePlan.motion,
          expression: effectivePlan.expression,
          exprWeight: effectivePlan.exprWeight,
          eyeGlow: effectivePlan.eyeGlow,
          eyeGlowWeight: effectivePlan.eyeGlowWeight,
          bodyHeld: effectivePlan.bodyHeld,
        });
      }
    } else if (this._exprOnlyMode) {
      const base =
        this._appliedDirectorPlan ||
        this.director.buildNeutralSettlePlan({ exprOnly: true, commit: false });
      let clamped = {
        ...base,
        motion: '00_Wait_01',
        bodyHeld: true,
        exprOnly: true,
      };
      if (!clamped.expression && clamped.emotion !== 'neutral') {
        clamped = this._fillExprOnlyFallback(clamped);
      }
      this._appliedDirectorPlan = clamped;
    } else if (this._appliedDirectorPlan && this._appliedDirectorPlan.exprOnly) {
      this._appliedDirectorPlan = {
        ...this._appliedDirectorPlan,
        exprOnly: false,
        bodyHeld: false,
      };
    }

    const turnCtx = this._activeTurnContext;
    if (turnCtx && !turnCtx.isStale?.() && Array.isArray(turnCtx.plans)) {
      const nextIdx = hasActiveRaw ? this.segmentIndex + 1 : Math.max(0, this.segmentIndex);
      if (nextIdx >= 0 && nextIdx < turnCtx.plans.length) {
        this._preloadStagePlan(turnCtx.plans[nextIdx]);
      }
    }

    return this._exprOnlyMode;
  }

  getExprOnlyMode() {
    return this._exprOnlyMode;
  }

  setDynamicAudioEnabled(enabled) {
    this._dynamicAudioEnabled = Boolean(enabled);
    this._dynamicAudioExplicit = true;
    if (this.audioBus && typeof this.audioBus.setDynamicAudioEnabled === 'function') {
      this.audioBus.setDynamicAudioEnabled(this._dynamicAudioEnabled);
    }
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
    this._masterVolumeExplicit = true;
    if (this.audioBus && typeof this.audioBus.setMasterVolume === 'function') {
      this.audioBus.setMasterVolume(clamped);
    }
    this._emitState();
    return this._masterVolume;
  }

  getMasterVolume() {
    return this._masterVolume;
  }

  getAudioDynamicsState() {
    const busSnap =
      this.audioBus && typeof this.audioBus.getAudioDynamicsState === 'function'
        ? this.audioBus.getAudioDynamicsState()
        : null;
    return buildAudioDynamicsStateSnapshot({
      dynamicAudioEnabled: this._dynamicAudioEnabled,
      masterVolume: this._masterVolume,
      lastTelemetry: busSnap && busSnap.lastSegment ? busSnap.lastSegment : null,
    });
  }

  clearAppliedDirectorPlan({ keepCooldown = true } = {}) {
    this._appliedDirectorPlan = null;
    this._rawActiveDirectorPlan = null;
    if (this.director && typeof this.director.resetTurnState === 'function') {
      this.director.resetTurnState({ keepCooldown: Boolean(keepCooldown) });
    }
    return this.getDirectorState();
  }

  setDirectorSeed(seed) {
    if (this.director && typeof this.director.setSeed === 'function') {
      return this.director.setSeed(seed);
    }
    return { seedMode: 'random', seed: null };
  }

  _fillExprOnlyFallback(plan) {
    if (!plan || typeof plan !== 'object') return plan;
    if (plan.expression || plan.emotion === 'neutral') {
      return plan;
    }
    const resolved = resolveSegmentChoreography({
      emotion: normalizeEmotion(plan.emotion),
      intensity: plan.intensity,
      flavor: plan.flavor,
    });
    if (this.director && typeof this.director.resolveExprOnlyFallback === 'function') {
      const fb = this.director.resolveExprOnlyFallback(
        resolved.emotion,
        resolved.intensity,
        resolved.flavor,
      );
      if (fb && typeof fb === 'object') {
        const fbExpr = typeof fb.expression === 'string' && fb.expression ? fb.expression : null;
        const fbWeight = fbExpr && Number.isFinite(Number(fb.exprWeight))
          ? Number(fb.exprWeight)
          : 0;
        return {
          ...plan,
          expression: fbExpr,
          exprWeight: fbExpr ? fbWeight : 0,
        };
      }
    }
    const cfgEmo = this.director?._config?.[resolved.emotion];
    const fbExpr =
      (typeof cfgEmo?.exprOnly === 'string' && cfgEmo.exprOnly) ||
      (resolved.emotion === 'angry' ? '20_Expression_Anger_01' : null);
    if (!fbExpr) {
      return { ...plan, expression: null, exprWeight: 0 };
    }
    const [wLo, wHi] = resolveTieredExprWeightRange(resolved.intensity, null);
    const midWeight = Number(((wLo + wHi) / 2).toFixed(3));
    return {
      ...plan,
      expression: fbExpr,
      exprWeight: midWeight,
    };
  }

  _resolveEffectivePlan(rawPlan) {
    if (!rawPlan || typeof rawPlan !== 'object') {
      return this.director.buildNeutralSettlePlan({
        exprOnly: this._exprOnlyMode,
        commit: false,
      });
    }
    const useExprOnly = Boolean(this._exprOnlyMode || rawPlan.forceExprOnly);
    if (useExprOnly) {
      let effective = {
        ...rawPlan,
        motion: '00_Wait_01',
        bodyHeld: true,
        exprOnly: true,
      };
      if (!effective.expression && effective.emotion !== 'neutral') {
        effective = this._fillExprOnlyFallback(effective);
      }
      return effective;
    }
    return {
      ...rawPlan,
      exprOnly: false,
    };
  }

  _preloadStagePlan(plan) {
    const effectivePlan = this._resolveEffectivePlan(plan);
    const useExprOnly = Boolean(this._exprOnlyMode || effectivePlan.exprOnly);
    if (this.stage && typeof this.stage.preloadDirectorPlan === 'function') {
      return Promise.resolve(
        this.stage.preloadDirectorPlan(effectivePlan, { exprOnly: useExprOnly }),
      ).catch(() => false);
    }
    if (this.stage && typeof this.stage.preloadEmotion === 'function') {
      return Promise.resolve(
        this.stage.preloadEmotion(effectivePlan.emotion, { exprOnly: useExprOnly }),
      ).catch(() => false);
    }
    return Promise.resolve(false);
  }

  async _applyStagePlan(plan, { immediate = false } = {}) {
    const effectivePlan = this._resolveEffectivePlan(plan);
    const useExprOnly = Boolean(this._exprOnlyMode || effectivePlan.exprOnly);
    this._appliedDirectorPlan = effectivePlan;
    if (this.stage && typeof this.stage.applyDirectorPlan === 'function') {
      return await this.stage.applyDirectorPlan(effectivePlan, {
        exprOnly: useExprOnly,
        immediate: Boolean(immediate),
      });
    }
    if (this.stage && typeof this.stage.applyEmotion === 'function') {
      return await this.stage.applyEmotion(effectivePlan.emotion, {
        exprOnly: useExprOnly,
        immediate: Boolean(immediate),
        prevEmotion: effectivePlan.prevEmotion,
      });
    }
    return null;
  }

  async _settleStageToNeutral({ prevEmotion = 'neutral', immediate = false } = {}) {
    this._rawActiveDirectorPlan = null;
    const settlePlan = this.director.buildNeutralSettlePlan({
      prevEmotion,
      exprOnly: this._exprOnlyMode,
      commit: true,
    });
    this._appliedDirectorPlan = { ...settlePlan };
    return await this._applyStagePlan(settlePlan, { immediate });
  }

  async previewDirectorPlan(spec = {}, { apply = true, commit = false } = {}) {
    const safeSpec = spec && typeof spec === 'object' ? spec : {};
    const forceExprOnly = safeSpec.exprOnly === true;
    const rawPlan = this.director.previewPlan(safeSpec, {
      exprOnly: forceExprOnly,
      commit: Boolean(commit),
    });
    if (forceExprOnly) {
      rawPlan.forceExprOnly = true;
    }
    const effectivePlan = this._resolveEffectivePlan(rawPlan);
    const shouldApply = apply !== false;
    if (shouldApply) {
      this._rawActiveDirectorPlan = { ...rawPlan };
      await this._applyStagePlan(this._rawActiveDirectorPlan, { immediate: false });
    }
    return { ok: true, applied: shouldApply, plan: effectivePlan };
  }

  getDirectorState() {
    const raw =
      this.director && typeof this.director.getState === 'function'
        ? this.director.getState()
        : {
            seedMode: 'random',
            seed: null,
            antiRepeatWindow: 3,
            recentMotions: [],
            activeBodyMotion: '00_Wait_01',
            activeEmotion: 'neutral',
            activeIntensity: 'low',
            activeFlavor: 'default',
            activeExpression: null,
            exprWeight: 0,
            eyeGlow: false,
            eyeGlowWeight: 0,
            bodyHeld: false,
            turnRedEyeCount: 0,
            lastPlan: null,
          };
    const live = this._appliedDirectorPlan;
    const awaitingFirstStageApply = !live && Boolean(this._activeTurnContext);
    const stageTel =
      typeof this.stage?.getOverlayTelemetry === 'function'
        ? this.stage.getOverlayTelemetry()
        : { activeOverlays: [], coreParamSnapshot: null };
    return {
      ...raw,
      activeBodyMotion: this._exprOnlyMode
        ? '00_Wait_01'
        : (live
          ? live.motion
          : (awaitingFirstStageApply ? '00_Wait_01' : (raw.activeBodyMotion || '00_Wait_01'))),
      activeEmotion: live
        ? live.emotion
        : (awaitingFirstStageApply ? 'neutral' : raw.activeEmotion),
      activeIntensity: live
        ? live.intensity
        : (awaitingFirstStageApply ? 'low' : raw.activeIntensity),
      activeFlavor: live
        ? live.flavor
        : (awaitingFirstStageApply ? 'default' : raw.activeFlavor),
      activeExpression: live
        ? live.expression
        : (awaitingFirstStageApply ? null : raw.activeExpression),
      exprWeight: live
        ? live.exprWeight
        : (awaitingFirstStageApply ? 0 : raw.exprWeight),
      eyeGlow: live
        ? Boolean(live.eyeGlow)
        : (awaitingFirstStageApply ? false : raw.eyeGlow),
      eyeGlowWeight: live
        ? live.eyeGlowWeight
        : (awaitingFirstStageApply ? 0 : raw.eyeGlowWeight),
      bodyHeld: this._exprOnlyMode
        ? true
        : (live ? Boolean(live.bodyHeld) : (awaitingFirstStageApply ? false : raw.bodyHeld)),
      exprOnlyMode: Boolean(this._exprOnlyMode),
      appliedPlan: live ? { ...live } : null,
      stageOverlays: Array.isArray(stageTel?.activeOverlays) ? stageTel.activeOverlays : [],
      coreParamSnapshot: stageTel?.coreParamSnapshot || null,
    };
  }

  getVoiceLangMode() {
    return this._voiceLangMode;
  }

  setVoiceLangMode(mode) {
    const nextMode = normalizeVoiceLangMode(mode);
    this._voiceLangMode = nextMode;

    // Never overwrite an already-displayed or resident subtitle's spokenLang/showJaSubtitle;
    // only dynamically invalidate & re-fetch mismatched pending prefetches for upcoming segments.
    const pref = this._activePrefetch;
    if (pref && pref.seg) {
      const expectedSpeech = resolveSegmentSpeech(pref.seg, this._voiceLangMode);
      const mismatch =
        !pref.speech ||
        expectedSpeech.lang !== pref.speech.lang ||
        expectedSpeech.text !== pref.speech.text;
      if (mismatch) {
        const targetIdx = pref.idx;
        this._abortActivePrefetch();
        this.prefetchReady = false;
        const turnCtx = this._activeTurnContext;
        if (turnCtx && !turnCtx.isStale() && typeof turnCtx.startPrefetch === 'function') {
          turnCtx.startPrefetch(targetIdx);
        }
      }
    }

    this._emitState();
    return this._voiceLangMode;
  }

  getModelProfile() {
    return this._modelProfile;
  }

  setModelProfile(profileId) {
    const nextProfile = normalizeModelProfile(profileId);
    if (nextProfile === this._modelProfile) {
      return this._modelProfile;
    }
    this._modelProfile = nextProfile;
    this._emitState();
    return this._modelProfile;
  }

  hydrateHistory(turnsOrResp) {
    const rawTurns = Array.isArray(turnsOrResp)
      ? turnsOrResp
      : (Array.isArray(turnsOrResp?.turns) ? turnsOrResp.turns : []);

    this._history = rawTurns.map((t, idx) => ({
      turnIndex: Number.isFinite(Number(t?.turn_index ?? t?.turnIndex))
        ? Number(t.turn_index ?? t.turnIndex)
        : idx + 1,
      user: typeof t?.user === 'string' ? t.user : '',
      segments: Array.isArray(t?.segments)
        ? t.segments.map((s) => normalizeSegmentRecord(s))
        : [],
      fallback: Boolean(t?.fallback),
      timestamp: Number.isFinite(Number(t?.timestamp)) ? Number(t.timestamp) : Date.now() / 1000,
    }));

    if (typeof this.onHistoryChange === 'function') {
      this.onHistoryChange(this.getHistory());
    }
    return this.getHistory();
  }

  getState() {
    return {
      state: this.state,
      turnId: this.turnId,
      segmentIndex: this.segmentIndex,
      segmentCount: this.segmentCount,
      currentEmotion: this.currentEmotion,
      fallback: this.fallback,
      lastError: this.lastError,
      prefetchReady: this.prefetchReady,
      voiceLangMode: this._voiceLangMode,
      modelProfile: this._modelProfile,
    };
  }

  getHistory() {
    return this._history.map((turn) => ({
      ...turn,
      segments: Array.isArray(turn.segments) ? turn.segments.map((s) => ({ ...s })) : [],
    }));
  }

  getCurrentSubtitle() {
    return { ...this._subtitle };
  }

  getLastCostumeAction() {
    return this._lastCostumeAction ? { ...this._lastCostumeAction } : null;
  }

  _buildChatRequestBody(text) {
    const body = { message: text };
    let rawState = null;
    if (typeof this.getCostumeState === 'function') {
      try {
        rawState = this.getCostumeState();
      } catch {
        rawState = null;
      }
    } else if (this.stage && typeof this.stage.getCostumeState === 'function') {
      try {
        rawState = this.stage.getCostumeState();
      } catch {
        rawState = null;
      }
    }
    if (
      rawState &&
      typeof rawState === 'object' &&
      typeof rawState.outfit === 'string' &&
      rawState.outfit.trim()
    ) {
      const outfit = rawState.outfit.trim();
      const slots =
        rawState.slots && typeof rawState.slots === 'object'
          ? {
              headgear: typeof rawState.slots.headgear === 'string' ? rawState.slots.headgear : 'none',
              cape: typeof rawState.slots.cape === 'string' ? rawState.slots.cape : 'off',
              eyepatch: typeof rawState.slots.eyepatch === 'string' ? rawState.slots.eyepatch : 'off',
            }
          : null;
      body.costume_state = { outfit, slots };
    }
    const modelProfile = normalizeModelProfile(this._modelProfile);
    if (modelProfile) {
      body.model_profile = modelProfile;
    }
    return body;
  }

  _emitState() {
    if (typeof this.onStateChange === 'function') {
      this.onStateChange(this.getState());
    }
  }

  _setSubtitle(nextSub) {
    const lang = normalizeSegmentLang(nextSub?.lang);
    const spokenLang = normalizeSegmentLang(nextSub?.spokenLang ?? lang);
    const jaStr = typeof nextSub?.ja === 'string' ? nextSub.ja : '';
    const showJaSubtitle = typeof nextSub?.showJaSubtitle === 'boolean'
      ? nextSub.showJaSubtitle
      : Boolean(spokenLang === 'ja' && jaStr.trim());
    const emotion = normalizeEmotion(nextSub?.emotion);
    const resolved = resolveSegmentChoreography({
      emotion,
      lang,
      intensity: nextSub?.intensity,
      flavor: nextSub?.flavor,
    });
    const motion =
      typeof nextSub?.motion === 'string' && nextSub.motion.trim()
        ? nextSub.motion.trim()
        : '00_Wait_01';
    const expression =
      typeof nextSub?.expression === 'string' && nextSub.expression.trim()
        ? nextSub.expression.trim()
        : null;
    const rawExprW = Number(nextSub?.exprWeight);
    const exprWeight =
      expression && Number.isFinite(rawExprW)
        ? Math.max(0, Math.min(1, rawExprW))
        : 0;
    const rawEyeW = Number(nextSub?.eyeGlowWeight);
    const eyeGlowWeight = Number.isFinite(rawEyeW)
      ? Math.max(0, Math.min(1, rawEyeW))
      : (nextSub?.eyeGlow ? 1 : 0);
    const eyeGlow = Boolean(nextSub?.eyeGlow) || eyeGlowWeight > 0;

    this._subtitle = {
      visible: Boolean(nextSub?.visible),
      zh: typeof nextSub?.zh === 'string' ? nextSub.zh : '',
      ja: jaStr,
      emotion,
      lang,
      spokenLang,
      showJaSubtitle,
      fallback: Boolean(nextSub?.fallback),
      isError: Boolean(nextSub?.isError),
      intensity: resolved.intensity,
      flavor: resolved.flavor,
      motion,
      expression,
      exprWeight,
      eyeGlow,
      eyeGlowWeight,
      bodyHeld: Boolean(nextSub?.bodyHeld),
    };
    if (typeof this.onSubtitleChange === 'function') {
      this.onSubtitleChange(this.getCurrentSubtitle());
    }
  }

  _hideSubtitle() {
    this._activeRawSegment = null;
    this._activeSpokenSpeech = null;
    this._isSegmentPlaying = false;
    this._setSubtitle(emptySubtitle());
  }

  _clearSubtitleFadeTimer() {
    if (this._subtitleFadeTimer !== null) {
      safeClearTimeout(this._subtitleFadeTimer);
      this._subtitleFadeTimer = null;
    }
  }

  _scheduleSubtitleFade(myTurnId) {
    this._clearSubtitleFadeTimer();
    this._subtitleFadeTimer = safeSetTimeout(() => {
      this._subtitleFadeTimer = null;
      if (this.turnId !== myTurnId) return;
      this._hideSubtitle();
    }, this.subtitleFadeDelayMs);
  }

  _cancelActiveStreamReader() {
    const reader = this._activeStreamReader;
    this._activeStreamReader = null;
    if (reader && typeof reader.cancel === 'function') {
      try {
        Promise.resolve(reader.cancel()).catch(() => {});
      } catch {}
    }
  }

  _finalizeActiveContinuation() {
    const token = this._activeContinuationToken;
    this._activeContinuationToken = null;
    if (
      token &&
      this.audioBus &&
      typeof this.audioBus.finalizeStreamContinuation === 'function'
    ) {
      try {
        Promise.resolve(this.audioBus.finalizeStreamContinuation(token)).catch(() => {});
      } catch {}
    }
  }

  _abortActivePrefetch() {
    const pref = this._activePrefetch;
    this._activePrefetch = null;
    if (pref) {
      if (typeof pref.detach === 'function') {
        try {
          pref.detach();
        } catch {}
      }
      if (pref.abortCtrl) {
        try {
          pref.abortCtrl.abort();
        } catch {}
      }
    }
  }

  _appendLocalHistory({
    user,
    segments,
    fallback = false,
    retried = false,
    provider = null,
    model = null,
    latencyMs = null,
  }) {
    const nextIdx = this._history.length > 0
      ? (Number(this._history[this._history.length - 1].turnIndex) || this._history.length) + 1
      : 1;
    const record = {
      turnIndex: nextIdx,
      user,
      segments: segments.map((s) => normalizeSegmentRecord(s)),
      fallback: Boolean(fallback),
      retried: Boolean(retried),
      provider,
      model,
      latencyMs,
      timestamp: Date.now() / 1000,
    };
    this._history.push(record);
    if (this._history.length > 50) {
      this._history = this._history.slice(-50);
    }
    if (typeof this.onHistoryChange === 'function') {
      this.onHistoryChange(this.getHistory());
    }
    return {
      ...record,
      segments: record.segments.map((s) => ({ ...s })),
    };
  }

  _buildTtsRequest(speechOrText, seg = null, plan = null) {
    const base = (typeof this.getTtsOptions === 'function' ? this.getTtsOptions() : null) || {};
    const speech = typeof speechOrText === 'string'
      ? { text: speechOrText, lang: 'ja' }
      : speechOrText;

    const dynEnabled = this._dynamicAudioExplicit
      ? this._dynamicAudioEnabled
      : (typeof base.dynamicAudioEnabled === 'boolean'
          ? base.dynamicAudioEnabled
          : this._dynamicAudioEnabled);

    let effVol = this._masterVolume;
    if (!this._masterVolumeExplicit && base.masterVolume !== undefined && base.masterVolume !== null && base.masterVolume !== '') {
      const bv = Number(base.masterVolume);
      if (Number.isFinite(bv)) effVol = Math.max(0.0, Math.min(1.5, bv));
    }

    const resolved = seg ? resolveSegmentChoreography(seg) : null;
    const emotion = (plan && plan.emotion) || (resolved && resolved.emotion) || 'neutral';
    const intensity = (plan && plan.intensity) || (resolved && resolved.intensity) || 'mid';
    const flavor = (plan && plan.flavor) || (resolved && resolved.flavor) || 'default';

    const dynamicsCtx = {
      emotion,
      intensity,
      flavor,
      dynamicAudioEnabled: dynEnabled,
      masterVolume: effVol,
      mode: 'dialogue',
    };
    const payload = buildBilingualTtsPayload(base, speech, dynamicsCtx);
    return {
      payload,
      dynamicsCtx: {
        ...dynamicsCtx,
        temperature: payload.temperature,
        topP: payload.top_p,
      },
    };
  }

  _buildTtsPayload(speechOrText, seg = null, plan = null) {
    return this._buildTtsRequest(speechOrText, seg, plan).payload;
  }

  interrupt() {
    const outgoingEmotion = this.currentEmotion || 'neutral';
    this.turnId += 1;
    if (this._turnAbortCtrl) {
      try {
        this._turnAbortCtrl.abort();
      } catch {}
      this._turnAbortCtrl = null;
    }
    this._cancelActiveStreamReader();
    this._abortActivePrefetch();
    this._finalizeActiveContinuation();
    this._activeTurnContext = null;
    this._activeSpokenSpeech = null;
    this._isSegmentPlaying = false;
    this._rawActiveDirectorPlan = null;
    this._clearSubtitleFadeTimer();
    this.prefetchReady = false;
    this.segmentIndex = -1;
    this.segmentCount = 0;

    if (this.audioBus && typeof this.audioBus.stop === 'function') {
      this.audioBus.stop({ resetEngine: true });
    }

    this.state = 'idle';
    this.currentEmotion = 'neutral';
    this._hideSubtitle();

    if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
      this.stage.setAnticipationActive(false);
    }
    Promise.resolve(
      this._settleStageToNeutral({ prevEmotion: outgoingEmotion, immediate: true }),
    ).catch(() => {});

    this._emitState();
  }

  _cacheLtmFromPayload(data) {
    if (data && typeof data === 'object' && data.ltm && typeof data.ltm === 'object') {
      this._ltmState = data.ltm;
      if (this._memoryProfile && typeof this._memoryProfile === 'object') {
        this._memoryProfile = { ...this._memoryProfile, ltm: data.ltm };
      }
    }
  }

  getCachedLongTermMemoryState() {
    if (this._ltmState && typeof this._ltmState === 'object') {
      return this._ltmState;
    }
    if (this._memoryProfile && typeof this._memoryProfile.ltm === 'object') {
      return this._memoryProfile.ltm;
    }
    return null;
  }

  async _fetchMemoryJson(url, options = {}, timeoutMs = 25000) {
    const fetchFn = this._getFetch();
    const useTimeout =
      Number.isFinite(Number(timeoutMs)) &&
      Number(timeoutMs) > 0 &&
      typeof setTimeout === 'function' &&
      typeof clearTimeout === 'function';
    const ctrl = useTimeout ? makeAbortController() : null;
    let timerId = null;
    let timedOut = false;
    if (ctrl) {
      timerId = safeSetTimeout(() => {
        timedOut = true;
        try {
          ctrl.abort();
        } catch {}
      }, Number(timeoutMs));
    }
    try {
      const reqInit = { ...options };
      if (ctrl && ctrl.signal && !reqInit.signal) {
        reqInit.signal = ctrl.signal;
      }
      const resp = await fetchFn(url, reqInit);
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.ok === false) {
        return {
          ...(data && typeof data === 'object' ? data : {}),
          ok: false,
          status: resp.status,
          error_code: (data && data.error_code) || `HTTP_${resp.status}`,
          error: (data && (data.error || data.detail)) || `HTTP ${resp.status}`,
        };
      }
      this._cacheLtmFromPayload(data);
      return {
        ...(data && typeof data === 'object' ? data : {}),
        ok: true,
      };
    } catch (err) {
      if (timedOut || (err && err.name === 'AbortError')) {
        return {
          ok: false,
          error_code: 'REQUEST_TIMEOUT',
          error: '长期记忆请求超时，请稍后刷新查看状态',
        };
      }
      return {
        ok: false,
        error_code: 'NETWORK_ERROR',
        error: err instanceof Error ? err.message : String(err),
      };
    } finally {
      if (timerId !== null) {
        safeClearTimeout(timerId);
      }
    }
  }

  async fetchMemoryProfile() {
    try {
      const fetchFn = this._getFetch();
      const resp = await fetchFn('/api/memory/profile', {
        method: 'GET',
        cache: 'no-store',
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.ok === false) {
        return {
          ok: false,
          error_code: data.error_code || `HTTP_${resp.status}`,
          error: data.error || `HTTP ${resp.status}`,
        };
      }
      this._memoryProfile = data;
      this._ltmState = data && typeof data.ltm === 'object' ? data.ltm : null;
      if (typeof this.onMemoryProfileChange === 'function') {
        this.onMemoryProfileChange(data);
      }
      return data;
    } catch (err) {
      return {
        ok: false,
        error: err instanceof Error ? err.message : String(err),
      };
    }
  }

  async consolidateMemory(opts = {}) {
    const safeOpts = opts && typeof opts === 'object' ? opts : {};
    const rawMode =
      typeof safeOpts.mode === 'string' ? safeOpts.mode.trim().toLowerCase() : 'sync';
    const mode = rawMode === 'async' ? 'async' : 'sync';
    const reqTimeout = Number(safeOpts.timeoutMs);
    const timeoutMs =
      Number.isFinite(reqTimeout) && reqTimeout > 0
        ? reqTimeout
        : (mode === 'sync' ? 115000 : 25000);
    return await this._fetchMemoryJson(
      '/api/memory/consolidate',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode }),
      },
      timeoutMs,
    );
  }

  async undoMemoryConsolidation() {
    return await this._fetchMemoryJson(
      '/api/memory/undo',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      },
      25000,
    );
  }

  async createMemoryItem(payload = {}) {
    const src = payload && typeof payload === 'object' ? { ...payload } : {};
    src.pinned = src.pinned ?? true;
    return await this._fetchMemoryJson(
      '/api/memory/item',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(src),
      },
      25000,
    );
  }

  async setMemoryItemPinned(tier, itemId, pinned = true) {
    const cleanTier = typeof tier === 'string' ? tier.trim().toLowerCase() : '';
    const cleanId = typeof itemId === 'string' ? itemId.trim() : String(itemId ?? '').trim();
    return await this._fetchMemoryJson(
      '/api/memory/item/pin',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tier: cleanTier,
          item_id: cleanId,
          pinned: Boolean(pinned),
        }),
      },
      20000,
    );
  }

  async deleteMemoryItem(tier, itemId) {
    const cleanTier = typeof tier === 'string' ? tier.trim().toLowerCase() : '';
    const cleanId = typeof itemId === 'string' ? itemId.trim() : String(itemId ?? '').trim();
    const url = `/api/memory/item?tier=${encodeURIComponent(cleanTier)}&id=${encodeURIComponent(cleanId)}`;
    return await this._fetchMemoryJson(
      url,
      {
        method: 'DELETE',
      },
      20000,
    );
  }

  async clearHistory(scope = 'session') {
    const targetScope = typeof scope === 'string' && scope.trim() ? scope.trim() : 'session';

    // UNCONDITIONALLY bump turnId and abort active turn/prefetch even when idle
    if (this.state !== 'idle') {
      this.interrupt();
    } else {
      this.turnId += 1;
      if (this._turnAbortCtrl) {
        try {
          this._turnAbortCtrl.abort();
        } catch {}
        this._turnAbortCtrl = null;
      }
      this._cancelActiveStreamReader();
      this._abortActivePrefetch();
      this._finalizeActiveContinuation();
      this._activeTurnContext = null;
      this._activeSpokenSpeech = null;
      this._isSegmentPlaying = false;
      this._clearSubtitleFadeTimer();
      this.prefetchReady = false;
      this.fallback = false;
      this.lastError = null;
      this.segmentIndex = -1;
      this.segmentCount = 0;
      this._hideSubtitle();
      this._emitState();
    }

    try {
      const fetchFn = this._getFetch();
      const url = `/api/chat/history?scope=${encodeURIComponent(targetScope)}`;
      const resp = await fetchFn(url, { method: 'DELETE' });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.ok === false) {
        return {
          ...data,
          ok: false,
          error_code: data.error_code || `HTTP_${resp.status}`,
          error: data.error || `HTTP ${resp.status}`,
        };
      }
      this._history = [];
      if (typeof this.onHistoryChange === 'function') {
        this.onHistoryChange([]);
      }
      if (targetScope === 'all') {
        this._memoryProfile = null;
        this._ltmState = null;
      }
      return {
        ...data,
        ok: true,
        scope: data.scope || targetScope,
        cleared_turns: Number(data.cleared_turns) || 0,
        cleared_facts: Number(data.cleared_facts) || 0,
        cleared_scores: Number(data.cleared_scores) || 0,
        cleared_ltm:
          typeof data.cleared_ltm === 'boolean' ? data.cleared_ltm : targetScope === 'all',
        turn_count: Number(data.turn_count) || 0,
      };
    } catch (err) {
      return {
        ok: false,
        error: err instanceof Error ? err.message : String(err),
      };
    }
  }

  async _handleErrorTurn(myTurnId, userText, errorCode, errMsg) {
    if (myTurnId !== this.turnId) {
      return { ok: false, aborted: true };
    }
    const outgoingEmotion = this.currentEmotion || 'neutral';
    this._cancelActiveStreamReader();
    this._abortActivePrefetch();
    this._finalizeActiveContinuation();
    this._activeTurnContext = null;
    this._activeRawSegment = null;
    this._activeSpokenSpeech = null;
    this._isSegmentPlaying = false;
    this.state = 'error';
    this.lastError = errMsg;
    this.fallback = false;
    this.currentEmotion = 'neutral';
    this.prefetchReady = false;
    this.segmentIndex = -1;
    this.segmentCount = 0;

    if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
      this.stage.setAnticipationActive(false);
    }
    await Promise.resolve(
      this._settleStageToNeutral({ prevEmotion: outgoingEmotion, immediate: true }),
    ).catch(() => {});
    if (myTurnId !== this.turnId) {
      return { ok: false, aborted: true };
    }

    this._setSubtitle({
      visible: true,
      zh: errMsg,
      ja: '',
      emotion: 'neutral',
      lang: 'zh',
      spokenLang: 'zh',
      showJaSubtitle: false,
      fallback: false,
      isError: true,
      intensity: 'low',
      flavor: 'default',
      motion: '00_Wait_01',
      expression: null,
      exprWeight: 0,
      eyeGlow: false,
      eyeGlowWeight: 0,
      bodyHeld: Boolean(this._exprOnlyMode),
    });
    this._emitState();

    if (typeof this.onTurnError === 'function') {
      this.onTurnError({
        turnId: myTurnId,
        user: userText,
        errorCode,
        error: errMsg,
        emotion: 'neutral',
        timestamp: Date.now() / 1000,
      });
    }

    this._scheduleSubtitleFade(myTurnId);
    return {
      ok: false,
      error_code: errorCode,
      error: errMsg,
    };
  }

  async sendMessage(rawText) {
    const text = typeof rawText === 'string' ? rawText.trim() : '';
    if (!text) {
      return { ok: false, error_code: 'EMPTY_MESSAGE', error: '请输入想对惠惠说的话' };
    }

    // 1. Preempt any previous turn synchronously with monotonic turnId
    const myTurnId = ++this.turnId;
    if (this._turnAbortCtrl) {
      try {
        this._turnAbortCtrl.abort();
      } catch {}
      this._turnAbortCtrl = null;
    }
    this._cancelActiveStreamReader();
    this._abortActivePrefetch();
    this._finalizeActiveContinuation();
    this._activeTurnContext = null;
    this._activeSpokenSpeech = null;
    this._isSegmentPlaying = false;
    this._rawActiveDirectorPlan = null;
    this._clearSubtitleFadeTimer();
    this.prefetchReady = false;
    this.fallback = false;
    this.lastError = null;
    this.segmentIndex = -1;
    this.segmentCount = 0;

    if (this.audioBus && typeof this.audioBus.stop === 'function') {
      this.audioBus.stop({ resetEngine: true });
    }

    const ctrl = makeAbortController();
    this._turnAbortCtrl = ctrl;
    const { signal } = ctrl;
    const isStale = () => myTurnId !== this.turnId || signal.aborted;

    this.state = 'thinking';
    if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
      this.stage.setAnticipationActive(true);
    }
    this._hideSubtitle();
    this._emitState();

    if (typeof this.onTurnStart === 'function') {
      this.onTurnStart({
        turnId: myTurnId,
        user: text,
        timestamp: Date.now() / 1000,
      });
    }

    // 2. Unlock Web Audio & keep CoreAudio active synchronously inside user-gesture stack BEFORE awaiting /api/chat/stream
    if (this.audioBus && typeof this.audioBus.unlockAudio === 'function') {
      try {
        this.audioBus.unlockAudio();
      } catch {}
    }
    if (this.audioBus && typeof this.audioBus.startThinkingKeepalive === 'function') {
      try {
        this.audioBus.startThinkingKeepalive();
      } catch {}
    }
    const audioReadyPromise = (this.audioBus && typeof this.audioBus.ensureAudioReady === 'function')
      ? settle(this.audioBus.ensureAudioReady())
      : Promise.resolve({ ok: true, value: null });

    let detachStreamAbortWake = null;

    try {
      // 3. Default to POST /api/chat/stream NDJSON (auto-fallback to POST /api/chat on HTTP 404)
      const fetchFn = this._getFetch();
      const reqBodyJson = JSON.stringify(this._buildChatRequestBody(text));
      let resp;
      let data = null;

      try {
        resp = await fetchFn('/api/chat/stream', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: reqBodyJson,
          signal,
        });
        if (isStale()) return { ok: false, aborted: true };

        if (resp && resp.status === 404) {
          resp = await fetchFn('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: reqBodyJson,
            signal,
          });
          if (isStale()) return { ok: false, aborted: true };
        }
      } catch (err) {
        if (isStale() || (err && err.name === 'AbortError')) {
          return { ok: false, aborted: true };
        }
        const errMsg = this._config?.error_messages?.upstream_error
          || '唔……魔力通信受到干扰，暂时没法接收到回音呢，请检查网络或配置后再试！';
        return await this._handleErrorTurn(myTurnId, text, 'NETWORK_ERROR', errMsg);
      }

      if (!resp || !resp.ok) {
        try {
          data = resp && typeof resp.json === 'function' ? await resp.json() : null;
        } catch {
          data = null;
        }
        if (isStale()) return { ok: false, aborted: true };
        const status = resp ? resp.status : 0;
        const errorCode = (data && data.error_code) || `HTTP_${status}`;
        const errMsg = (data && typeof data.error === 'string' && data.error.trim())
          ? data.error.trim()
          : (this._config?.error_messages?.upstream_error
            || `唔……魔力通信出现异常（HTTP ${status}），请稍后再试！`);
        return await this._handleErrorTurn(myTurnId, text, errorCode, errMsg);
      }

      const rawContentType =
        resp.headers && typeof resp.headers.get === 'function'
          ? String(resp.headers.get('content-type') || '').toLowerCase()
          : '';
      const hasReadableBody = Boolean(resp.body && typeof resp.body.getReader === 'function');
      const isNdjsonStream =
        hasReadableBody &&
        (rawContentType.includes('ndjson') || !rawContentType.includes('application/json'));

      const segments = [];
      const plans = [];
      let streamDone = false;
      let streamError = null;
      let doneMeta = null;
      let historyCommitted = false;
      let costumeActionDispatched = false;
      let pendingPrefetchIdx = -1;

      const dispatchCostumeActionOnce = (rawAction) => {
        if (costumeActionDispatched || isStale()) return;
        if (!rawAction || typeof rawAction !== 'object') return;
        costumeActionDispatched = true;
        this._lastCostumeAction = rawAction;
        // R11 / AC10: NEVER call this.interrupt() when applying AI turn's own costume_action.
        if (typeof this.onCostumeAction === 'function') {
          try {
            Promise.resolve(
              this.onCostumeAction(rawAction, { fromAiTurn: true, turnId: myTurnId }),
            ).catch((err) => {
              if (typeof console !== 'undefined' && typeof console.warn === 'function') {
                console.warn('[DialogueController] onCostumeAction error:', err);
              }
            });
          } catch (err) {
            if (typeof console !== 'undefined' && typeof console.warn === 'function') {
              console.warn('[DialogueController] onCostumeAction sync error:', err);
            }
          }
        }
      };
      let directorResetDone = false;
      let streamWaiters = [];
      let readerPromise = Promise.resolve();
      let startPrefetch = null;

      const syncMotionToAudio = Boolean(this.audioBus && this.audioBus.supportsAudioStartSync);

      const wakeStreamWaiters = () => {
        if (streamWaiters.length === 0) return;
        const list = streamWaiters;
        streamWaiters = [];
        for (let i = 0; i < list.length; i += 1) {
          list[i]();
        }
      };

      const waitForSegmentOrDone = (targetIdx) => {
        if (targetIdx < segments.length || streamDone || isStale()) {
          return Promise.resolve();
        }
        return new Promise((resolve) => {
          streamWaiters.push(resolve);
        });
      };

      const commitTurnReplyOnce = (meta, segList) => {
        if (historyCommitted || isStale()) return;
        historyCommitted = true;
        const turnRecord = this._appendLocalHistory({
          user: text,
          segments: segList,
          fallback: Boolean(meta && meta.fallback),
          retried: Boolean(meta && meta.retried),
          provider: (meta && meta.provider) || null,
          model: (meta && meta.model) || null,
          latencyMs: meta ? (meta.latency_ms ?? null) : null,
        });
        if (typeof this.onTurnReply === 'function') {
          this.onTurnReply(turnRecord);
        }
      };

      const warnAudioError = (err) => {
        if (!err || err.name === 'AbortError') return;
        if (typeof console !== 'undefined' && typeof console.warn === 'function') {
          console.warn('[DialogueController] TTS playback warning:', err);
        }
        if (typeof this.onWarning === 'function') {
          const msg = err.name === 'AutoplayBlockedError'
            ? err.message
            : `语音播放异常: ${err.message || String(err)}`;
          this.onWarning(msg);
        }
      };

      const handleFallbackTurn = async (fbMeta, rawFallbackSegs) => {
        const normFallback = Array.isArray(rawFallbackSegs)
          ? rawFallbackSegs.map((s) => normalizeSegmentRecord(s))
          : [];
        const fbSeg = normFallback[0]
          ? {
              ja: normFallback[0].ja,
              zh: normFallback[0].zh,
              emotion: 'neutral',
              lang: normalizeSegmentLang(normFallback[0].lang),
            }
          : {
              ja: '',
              zh: this._config?.error_messages?.invalid_json_fallback
                || '唔……爆裂魔力稍微紊乱了，没能凝结成完整的咒文呢……',
              emotion: 'neutral',
              lang: 'zh',
            };
        const fbSegments = [fbSeg];

        const outgoingEmotion = this.currentEmotion || 'neutral';
        this._activeRawSegment = null;
        this.state = 'idle';
        this.fallback = true;
        this.lastError = null;
        this.currentEmotion = 'neutral';
        this.segmentIndex = 0;
        this.segmentCount = 1;
        this.prefetchReady = false;

        await Promise.resolve(
          this._settleStageToNeutral({ prevEmotion: outgoingEmotion, immediate: false }),
        ).catch(() => {});
        if (isStale()) return { ok: false, aborted: true };

        this._setSubtitle({
          visible: true,
          zh: fbSeg.zh,
          ja: '',
          emotion: 'neutral',
          lang: fbSeg.lang,
          spokenLang: 'zh',
          showJaSubtitle: false,
          fallback: true,
          isError: false,
          intensity: 'low',
          flavor: 'default',
          motion: '00_Wait_01',
          expression: null,
          exprWeight: 0,
          eyeGlow: false,
          eyeGlowWeight: 0,
          bodyHeld: Boolean(this._exprOnlyMode),
        });

        commitTurnReplyOnce({ ...(fbMeta || {}), fallback: true }, fbSegments);
        this._emitState();
        this._scheduleSubtitleFade(myTurnId);
        return {
          ok: true,
          fallback: true,
          retried: Boolean(fbMeta && fbMeta.retried),
          segments: fbSegments,
        };
      };

      if (signal) {
        if (signal.aborted) {
          wakeStreamWaiters();
        } else {
          signal.addEventListener('abort', wakeStreamWaiters, { once: true });
          detachStreamAbortWake = () => {
            signal.removeEventListener('abort', wakeStreamWaiters);
          };
        }
      }

      startPrefetch = (idx) => {
        if (idx >= segments.length || isStale()) return null;
        this._abortActivePrefetch();

        const seg = segments[idx];
        const plan = plans[idx] || null;
        const speech = resolveSegmentSpeech(seg, this._voiceLangMode);
        const prefetchAbortCtrl = makeAbortController();

        const onTurnAbort = () => {
          try {
            prefetchAbortCtrl.abort();
          } catch {}
        };
        if (signal) {
          if (signal.aborted) {
            onTurnAbort();
          } else {
            signal.addEventListener('abort', onTurnAbort, { once: true });
          }
        }
        const detach = () => {
          if (signal) {
            signal.removeEventListener('abort', onTurnAbort);
          }
        };

        if (!speech.text || !speech.text.trim()) {
          detach();
          const emptyEntry = {
            idx,
            seg,
            speech,
            abortCtrl: prefetchAbortCtrl,
            detach: () => {},
            promise: Promise.resolve({ ok: false, error: new Error('Empty speech text') }),
          };
          this._activePrefetch = emptyEntry;
          return emptyEntry;
        }

        if (!this.audioBus || typeof this.audioBus.synthesizeWav !== 'function') {
          detach();
          const unavailEntry = {
            idx,
            seg,
            speech,
            abortCtrl: prefetchAbortCtrl,
            detach: () => {},
            promise: Promise.resolve({ ok: false, error: new Error('synthesizeWav unavailable') }),
          };
          this._activePrefetch = unavailEntry;
          return unavailEntry;
        }

        this.prefetchReady = false;
        const { payload, dynamicsCtx } = this._buildTtsRequest(speech, seg, plan);
        const promise = settle(
          this.audioBus.synthesizeWav(payload, {
            signal: prefetchAbortCtrl.signal,
            isDialogue: true,
            emotion: dynamicsCtx.emotion,
            intensity: dynamicsCtx.intensity,
            flavor: dynamicsCtx.flavor,
            audioDynamics: dynamicsCtx,
          }),
        );
        const entry = {
          idx,
          seg,
          speech,
          abortCtrl: prefetchAbortCtrl,
          detach,
          promise,
        };
        this._activePrefetch = entry;
        promise.then((res) => {
          detach();
          if (!isStale() && this._activePrefetch === entry) {
            this.prefetchReady = Boolean(res.ok);
            this._emitState();
          }
        });
        return entry;
      };

      const armOrStartPrefetch = (idx) => {
        if (isStale()) return;
        if (idx < segments.length) {
          pendingPrefetchIdx = -1;
          startPrefetch(idx);
          if (syncMotionToAudio && plans[idx]) {
            this._preloadStagePlan(plans[idx]);
          }
        } else if (!streamDone) {
          pendingPrefetchIdx = idx;
        } else {
          pendingPrefetchIdx = -1;
          this._abortActivePrefetch();
        }
      };

      this._activeTurnContext = {
        turnId: myTurnId,
        segments,
        plans,
        isStale,
        startPrefetch,
      };

      if (!isNdjsonStream) {
        // Legacy synchronous JSON path (/api/chat fallback or mock fetchImpl without body.getReader)
        try {
          data = await resp.json();
        } catch {
          data = null;
        }
        if (isStale()) return { ok: false, aborted: true };

        if (!data || data.ok === false) {
          const errorCode = (data && data.error_code) || `HTTP_${resp.status}`;
          const errMsg = (data && typeof data.error === 'string' && data.error.trim())
            ? data.error.trim()
            : (this._config?.error_messages?.upstream_error
              || `唔……魔力通信出现异常（HTTP ${resp.status}），请稍后再试！`);
          return await this._handleErrorTurn(myTurnId, text, errorCode, errMsg);
        }

        const rawSegments = Array.isArray(data.segments) ? data.segments : [];
        const normSegments = rawSegments.map((s) => normalizeSegmentRecord(s));
        if (data.fallback === true || normSegments.length === 0) {
          return await handleFallbackTurn(data, normSegments);
        }

        await audioReadyPromise;
        if (isStale()) return { ok: false, aborted: true };

        for (let i = 0; i < normSegments.length; i += 1) {
          segments.push(normSegments[i]);
        }
        const planned = this.director.planTurn(segments, { exprOnly: false });
        for (let i = 0; i < planned.length; i += 1) {
          plans.push(planned[i]);
        }
        directorResetDone = true;
        doneMeta = data;
        streamDone = true;
        commitTurnReplyOnce(data, segments);
        if (data && data.costume_action && typeof data.costume_action === 'object') {
          dispatchCostumeActionOnce(data.costume_action);
        }
      } else {
        // Incremental NDJSON streaming reader (POST /api/chat/stream)
        const reader = resp.body.getReader();
        this._activeStreamReader = reader;
        const decoder = createUtf8ChunkDecoder();

        const pushStreamEvent = (ev) => {
          if (!ev || typeof ev !== 'object' || isStale()) return;
          if (ev.type === 'segment' && ev.segment && typeof ev.segment === 'object') {
            const normSeg = normalizeSegmentRecord(ev.segment);
            const segIdx = segments.length;
            if (!directorResetDone) {
              directorResetDone = true;
              if (this.director && typeof this.director.resetTurnState === 'function') {
                this.director.resetTurnState({ keepCooldown: true });
              }
            }
            const segPlan = this.director.planSegment(normSeg, {
              segmentIndex: segIdx,
              segmentCount: segIdx + 1,
              exprOnly: false,
              commit: true,
            });
            segments.push(normSeg);
            plans.push(segPlan);
            this.segmentCount = segments.length;
            if (segIdx === 0 && syncMotionToAudio) {
              this._preloadStagePlan(segPlan);
            }
            if (pendingPrefetchIdx === segIdx) {
              pendingPrefetchIdx = -1;
              startPrefetch(segIdx);
              if (syncMotionToAudio) {
                this._preloadStagePlan(segPlan);
              }
            }
            wakeStreamWaiters();
            return;
          }

          if (ev.type === 'done') {
            doneMeta = ev;
            if (segments.length > 0 && !ev.fallback) {
              for (let j = 0; j < plans.length; j += 1) {
                plans[j].segmentCount = segments.length;
              }
              this.segmentCount = segments.length;
              commitTurnReplyOnce(ev, segments);
            }
            if (!ev.fallback && ev.costume_action && typeof ev.costume_action === 'object') {
              dispatchCostumeActionOnce(ev.costume_action);
            }
            streamDone = true;
            wakeStreamWaiters();
            return;
          }

          if (ev.type === 'error') {
            streamError = ev;
            streamDone = true;
            if (segments.length > 0) {
              warnAudioError(new Error(ev.error || ev.error_code || '流式对话中断'));
            }
            wakeStreamWaiters();
          }
        };

        readerPromise = (async () => {
          let carry = '';
          try {
            while (!isStale()) {
              const { value, done } = await reader.read();
              if (done) break;
              if (isStale()) break;
              let chunkText = '';
              if (typeof value === 'string') {
                chunkText = value;
              } else if (value instanceof Uint8Array || ArrayBuffer.isView(value)) {
                const bytes = value instanceof Uint8Array
                  ? value
                  : new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
                chunkText = decoder.decode(bytes);
              }
              if (chunkText) {
                const parsed = parseNdjsonStreamChunk(carry, chunkText);
                carry = parsed.carry;
                for (let i = 0; i < parsed.events.length; i += 1) {
                  pushStreamEvent(parsed.events[i]);
                }
              }
            }
            if (!isStale()) {
              const tail = decoder.flush();
              const finalText = carry + tail;
              if (finalText.trim()) {
                const parsed = parseNdjsonStreamChunk(finalText, '\n');
                for (let i = 0; i < parsed.events.length; i += 1) {
                  pushStreamEvent(parsed.events[i]);
                }
              }
            }
          } catch (err) {
            if (!isStale() && !(err && err.name === 'AbortError')) {
              if (!streamError) {
                streamError = {
                  type: 'error',
                  ok: false,
                  error_code: 'NETWORK_ERROR',
                  error:
                    this._config?.error_messages?.upstream_error ||
                    '唔……魔力通信受到干扰，暂时没法接收到回音呢，请检查网络或配置后再试！',
                };
              }
              if (segments.length > 0) {
                warnAudioError(err);
              }
            }
          } finally {
            if (this._activeStreamReader === reader) {
              this._activeStreamReader = null;
            }
            streamDone = true;
            wakeStreamWaiters();
          }
        })();

        // Wait for either segment 0, fallback done, or pre-segment error
        await waitForSegmentOrDone(0);
        if (isStale()) return { ok: false, aborted: true };

        if (segments.length === 0) {
          await readerPromise;
          if (isStale()) return { ok: false, aborted: true };
          if (streamError) {
            const errCode = streamError.error_code || 'UPSTREAM_ERROR';
            const errMsg =
              (typeof streamError.error === 'string' && streamError.error.trim()) ||
              this._config?.error_messages?.upstream_error ||
              '唔……魔力通信出现异常，请稍后再试！';
            return await this._handleErrorTurn(myTurnId, text, errCode, errMsg);
          }
          if (doneMeta && (doneMeta.fallback === true || !Array.isArray(doneMeta.segments) || doneMeta.segments.length === 0)) {
            return await handleFallbackTurn(doneMeta, doneMeta.segments || []);
          }
          // Defensive: backend sent done.segments without prior segment events
          if (doneMeta && Array.isArray(doneMeta.segments) && doneMeta.segments.length > 0) {
            for (let i = 0; i < doneMeta.segments.length; i += 1) {
              segments.push(normalizeSegmentRecord(doneMeta.segments[i]));
            }
            const planned = this.director.planTurn(segments, { exprOnly: false });
            for (let i = 0; i < planned.length; i += 1) {
              plans.push(planned[i]);
            }
            commitTurnReplyOnce(doneMeta, segments);
          } else {
            return await handleFallbackTurn(doneMeta || { fallback: true }, []);
          }
        }

        await audioReadyPromise;
        if (isStale()) return { ok: false, aborted: true };
      }

      // 5. Standard 1..K segments bilingual single-lock pipeline (with clause0a/0b fast-start)
      this.state = 'speaking';
      this.fallback = false;
      this.lastError = null;
      this.segmentCount = segments.length;
      this.prefetchReady = false;
      this._emitState();

      // Helper: speak segment 0 with optional clause0a (0.25s) -> clause0b seamless continuation
      const speakSeg0 = async (speech0, seg0, plan0, onAudioStartCb, wasPresentedFn) => {
        if (
          !speech0.text ||
          !speech0.text.trim() ||
          !this.audioBus ||
          typeof this.audioBus.speakStream !== 'function'
        ) {
          return { ok: false, aborted: false, chunks: 0 };
        }

        const canContinue = Boolean(this.audioBus.supportsStreamContinuation === true);
        const splitRes = canContinue
          ? splitFirstSegmentClause(speech0.text)
          : { split: false, clause0a: speech0.text, clause0b: '', splitIndex: -1 };

        if (!splitRes.split) {
          const { payload: payload0, dynamicsCtx: dyn0 } = this._buildTtsRequest(speech0, seg0, plan0);
          const speakOpts = {
            signal,
            isDialogue: true,
            emotion: dyn0.emotion,
            intensity: dyn0.intensity,
            flavor: dyn0.flavor,
            audioDynamics: dyn0,
          };
          if (typeof onAudioStartCb === 'function') {
            speakOpts.onAudioStart = onAudioStartCb;
          }
          const r0 = await this.audioBus.speakStream(payload0, speakOpts);
          return {
            ok: Boolean(r0 && !r0.aborted),
            aborted: Boolean(r0 && r0.aborted),
            chunks: typeof r0?.chunks === 'number' ? r0.chunks : null,
          };
        }

        // clause0a: fast-start with streaming_interval <= 0.25 and keepSessionOpen: true
        const speech0a = { ...speech0, text: splitRes.clause0a };
        const { payload: payload0a, dynamicsCtx: dyn0a } = this._buildTtsRequest(speech0a, seg0, plan0);
        const baseInterval = Number(payload0a.streaming_interval);
        payload0a.streaming_interval =
          Number.isFinite(baseInterval) && baseInterval > 0
            ? Math.min(baseInterval, CLAUSE0A_STREAMING_INTERVAL)
            : CLAUSE0A_STREAMING_INTERVAL;

        const opts0a = {
          signal,
          isDialogue: true,
          keepSessionOpen: true,
          emotion: dyn0a.emotion,
          intensity: dyn0a.intensity,
          flavor: dyn0a.flavor,
          audioDynamics: dyn0a,
        };
        if (typeof onAudioStartCb === 'function') {
          opts0a.onAudioStart = onAudioStartCb;
        }

        const r0a = await this.audioBus.speakStream(payload0a, opts0a);
        const token =
          r0a && typeof r0a.continuationToken === 'string' && r0a.continuationToken
            ? r0a.continuationToken
            : null;
        this._activeContinuationToken = token;

        if (isStale() || (r0a && r0a.aborted)) {
          this._finalizeActiveContinuation();
          return { ok: false, aborted: true, chunks: 0 };
        }
        if (!r0a) {
          this._finalizeActiveContinuation();
          return { ok: false, aborted: false, chunks: 0 };
        }

        // clause0a HTTP stream ended (Worker single lock released while speaker still plays clause0a).
        // Immediately continue clause0b on the SAME AudioDynamicsSession & _nextPlayTime cursor!
        const clause0bText = splitRes.clause0b.trim();
        if (!clause0bText || !token) {
          this._finalizeActiveContinuation();
          return {
            ok: true,
            aborted: false,
            chunks: typeof r0a.chunks === 'number' ? r0a.chunks : null,
          };
        }

        const speech0b = { ...speech0, text: clause0bText };
        const { payload: payload0b, dynamicsCtx: dyn0b } = this._buildTtsRequest(speech0b, seg0, plan0);
        const opts0b = {
          signal,
          isDialogue: true,
          continuationToken: token,
          emotion: dyn0b.emotion,
          intensity: dyn0b.intensity,
          flavor: dyn0b.flavor,
          audioDynamics: dyn0b,
        };
        if (typeof onAudioStartCb === 'function' && typeof wasPresentedFn === 'function' && !wasPresentedFn()) {
          opts0b.onAudioStart = onAudioStartCb;
        }

        try {
          const r0b = await this.audioBus.speakStream(payload0b, opts0b);
          this._activeContinuationToken = null;
          if (isStale() || (r0b && r0b.aborted)) {
            return { ok: false, aborted: true, chunks: 0 };
          }
          const totalChunks =
            typeof r0a.chunks === 'number' || typeof r0b?.chunks === 'number'
              ? (Number(r0a.chunks) || 0) + (Number(r0b?.chunks) || 0)
              : null;
          return { ok: true, aborted: false, chunks: totalChunks };
        } catch (err0b) {
          // Idempotently flush/close clause0a without cutting off already-scheduled audio
          this._finalizeActiveContinuation();
          if (isStale() || (err0b && err0b.name === 'AbortError')) {
            return { ok: false, aborted: true, chunks: 0 };
          }
          warnAudioError(err0b);
          return {
            ok: true,
            aborted: false,
            chunks: typeof r0a.chunks === 'number' ? r0a.chunks : null,
          };
        }
      };

      // --- Segment 0: Streaming起播 (low TTFA, frame-locked to audible voice start) ---
      const seg0 = segments[0];
      const plan0 = plans[0];
      let speech0 = null;
      let ok0 = false;

      if (syncMotionToAudio) {
        // Warm motion3.json without visually triggering pose before voice arrives
        this._preloadStagePlan(plan0);
        speech0 = resolveSegmentSpeech(seg0, this._voiceLangMode);
        this.segmentIndex = 0;
        this._activeRawSegment = { ...seg0 };
        this._activeSpokenSpeech = speech0;
        this._isSegmentPlaying = true;

        let seg0Presented = false;
        const presentSeg0 = () => {
          if (seg0Presented || isStale()) return;
          seg0Presented = true;
          this._rawActiveDirectorPlan = { ...plan0 };
          const effectivePlan0 = this._resolveEffectivePlan(this._rawActiveDirectorPlan);
          this.currentEmotion = seg0.emotion;
          Promise.resolve(
            this._applyStagePlan(this._rawActiveDirectorPlan, { immediate: false }),
          ).catch(() => {});
          this._setSubtitle({
            visible: true,
            zh: seg0.zh,
            ja: seg0.ja,
            emotion: seg0.emotion,
            lang: seg0.lang,
            spokenLang: speech0.spokenLang,
            showJaSubtitle: speech0.showJaSubtitle,
            fallback: false,
            isError: false,
            intensity: effectivePlan0.intensity,
            flavor: effectivePlan0.flavor,
            motion: effectivePlan0.motion,
            expression: effectivePlan0.expression,
            exprWeight: effectivePlan0.exprWeight,
            eyeGlow: effectivePlan0.eyeGlow,
            eyeGlowWeight: effectivePlan0.eyeGlowWeight,
            bodyHeld: effectivePlan0.bodyHeld,
          });
          this._emitState();
          if (typeof this.onSegmentStart === 'function') {
            this.onSegmentStart({
              turnId: myTurnId,
              segmentIndex: 0,
              segmentCount: segments.length,
              segment: seg0,
              speech: speech0,
              plan: { ...effectivePlan0 },
            });
          }
        };

        if (
          speech0.text &&
          speech0.text.trim() &&
          this.audioBus &&
          typeof this.audioBus.speakStream === 'function'
        ) {
          try {
            const r0 = await speakSeg0(speech0, seg0, plan0, presentSeg0, () => seg0Presented);
            if (r0.aborted || isStale()) return { ok: false, aborted: true };
            ok0 = Boolean(r0.ok);
            if (!ok0 || (typeof r0.chunks === 'number' && r0.chunks === 0)) {
              presentSeg0();
            }
          } catch (err) {
            this._finalizeActiveContinuation();
            ok0 = false;
            presentSeg0();
            warnAudioError(err);
          }
        } else {
          presentSeg0();
        }
        if (isStale()) return { ok: false, aborted: true };
      } else {
        this.segmentIndex = 0;
        this.currentEmotion = seg0.emotion;
        this._rawActiveDirectorPlan = { ...plan0 };
        await Promise.resolve(
          this._applyStagePlan(this._rawActiveDirectorPlan, { immediate: false }),
        ).catch(() => {});
        if (isStale()) return { ok: false, aborted: true };
        const effectivePlan0 =
          this._appliedDirectorPlan || this._resolveEffectivePlan(this._rawActiveDirectorPlan);

        // Resolve seg 0 speech AFTER stage plan settles so mode switches during animation take effect
        speech0 = resolveSegmentSpeech(seg0, this._voiceLangMode);
        this._activeRawSegment = { ...seg0 };
        this._activeSpokenSpeech = speech0;
        this._isSegmentPlaying = true;
        this._setSubtitle({
          visible: true,
          zh: seg0.zh,
          ja: seg0.ja,
          emotion: seg0.emotion,
          lang: seg0.lang,
          spokenLang: speech0.spokenLang,
          showJaSubtitle: speech0.showJaSubtitle,
          fallback: false,
          isError: false,
          intensity: effectivePlan0.intensity,
          flavor: effectivePlan0.flavor,
          motion: effectivePlan0.motion,
          expression: effectivePlan0.expression,
          exprWeight: effectivePlan0.exprWeight,
          eyeGlow: effectivePlan0.eyeGlow,
          eyeGlowWeight: effectivePlan0.eyeGlowWeight,
          bodyHeld: effectivePlan0.bodyHeld,
        });
        this._emitState();
        if (typeof this.onSegmentStart === 'function') {
          this.onSegmentStart({
            turnId: myTurnId,
            segmentIndex: 0,
            segmentCount: segments.length,
            segment: seg0,
            speech: speech0,
            plan: { ...effectivePlan0 },
          });
        }

        if (
          speech0.text &&
          speech0.text.trim() &&
          this.audioBus &&
          typeof this.audioBus.speakStream === 'function'
        ) {
          try {
            const r0 = await speakSeg0(speech0, seg0, plan0, null, null);
            if (r0.aborted || isStale()) return { ok: false, aborted: true };
            ok0 = Boolean(r0.ok);
          } catch (err) {
            this._finalizeActiveContinuation();
            ok0 = false;
            warnAudioError(err);
          }
        }
        if (isStale()) return { ok: false, aborted: true };
      }

      // Worker single lock is now free! Launch segment 1 prefetch immediately (or arm trigger on arrival).
      armOrStartPrefetch(1);

      if (ok0 && this.audioBus && typeof this.audioBus.waitForPlaybackEnd === 'function') {
        await this.audioBus.waitForPlaybackEnd(signal);
      } else {
        await abortableDelay(this.ttsErrorHoldMs, signal);
      }
      this._isSegmentPlaying = false;
      this._activeSpokenSpeech = null;
      if (isStale()) return { ok: false, aborted: true };

      // Helper: resolve & await prefetch for segment `idx` until its speech matches active mode
      const awaitMatchingPrefetch = async (idx) => {
        const seg = segments[idx];
        let matchedSpeech = resolveSegmentSpeech(seg, this._voiceLangMode);
        let prefResult = { ok: false, error: null };

        for (let attempt = 0; attempt < 4; attempt += 1) {
          const expectedSpeech = resolveSegmentSpeech(seg, this._voiceLangMode);
          let activePref =
            this._activePrefetch && this._activePrefetch.idx === idx ? this._activePrefetch : null;

          if (
            !activePref ||
            !activePref.speech ||
            activePref.speech.lang !== expectedSpeech.lang ||
            activePref.speech.text !== expectedSpeech.text
          ) {
            activePref = startPrefetch(idx);
          }

          prefResult = activePref ? await activePref.promise : { ok: false, error: null };
          if (isStale()) return { aborted: true, prefResult: null, speech: null };

          const postSpeech = resolveSegmentSpeech(seg, this._voiceLangMode);
          const stillMatches =
            activePref &&
            activePref.speech &&
            activePref.speech.lang === postSpeech.lang &&
            activePref.speech.text === postSpeech.text &&
            (!this._activePrefetch || this._activePrefetch === activePref);

          if (stillMatches) {
            if (this._activePrefetch === activePref) {
              this._activePrefetch = null;
            }
            matchedSpeech = activePref.speech;
            return { aborted: false, prefResult, speech: matchedSpeech };
          }
        }
        return { aborted: false, prefResult, speech: matchedSpeech };
      };

      // --- Segments 1..K-1: Pre-decoded seamless WAV playback (async streaming queue + dynamic prefetch) ---
      for (let i = 1; ; i += 1) {
        await waitForSegmentOrDone(i);
        if (isStale()) return { ok: false, aborted: true };
        if (i >= segments.length) break;

        const segI = segments[i];
        const planI = plans[i];
        let prefPack;
        let liveSpeechI;

        if (syncMotionToAudio) {
          const [pack] = await Promise.all([
            awaitMatchingPrefetch(i),
            this._preloadStagePlan(planI),
          ]);
          prefPack = pack;
          if (prefPack.aborted || isStale()) return { ok: false, aborted: true };

          liveSpeechI = resolveSegmentSpeech(segI, this._voiceLangMode);
          if (
            !prefPack.speech ||
            prefPack.speech.lang !== liveSpeechI.lang ||
            prefPack.speech.text !== liveSpeechI.text
          ) {
            prefPack = await awaitMatchingPrefetch(i);
            if (prefPack.aborted || isStale()) return { ok: false, aborted: true };
            liveSpeechI = prefPack.speech || resolveSegmentSpeech(segI, this._voiceLangMode);
          }

          const prefResult = prefPack.prefResult;
          armOrStartPrefetch(i + 1);

          this.segmentIndex = i;
          this._activeRawSegment = { ...segI };
          this._activeSpokenSpeech = liveSpeechI;
          this._isSegmentPlaying = true;

          let segIPresented = false;
          const presentSegI = () => {
            if (segIPresented || isStale()) return;
            segIPresented = true;
            this._rawActiveDirectorPlan = { ...planI };
            const effectivePlanI = this._resolveEffectivePlan(this._rawActiveDirectorPlan);
            this.currentEmotion = segI.emotion;
            Promise.resolve(
              this._applyStagePlan(this._rawActiveDirectorPlan, { immediate: false }),
            ).catch(() => {});
            this._setSubtitle({
              visible: true,
              zh: segI.zh,
              ja: segI.ja,
              emotion: segI.emotion,
              lang: segI.lang,
              spokenLang: liveSpeechI.spokenLang,
              showJaSubtitle: liveSpeechI.showJaSubtitle,
              fallback: false,
              isError: false,
              intensity: effectivePlanI.intensity,
              flavor: effectivePlanI.flavor,
              motion: effectivePlanI.motion,
              expression: effectivePlanI.expression,
              exprWeight: effectivePlanI.exprWeight,
              eyeGlow: effectivePlanI.eyeGlow,
              eyeGlowWeight: effectivePlanI.eyeGlowWeight,
              bodyHeld: effectivePlanI.bodyHeld,
            });
            this._emitState();
            if (typeof this.onSegmentStart === 'function') {
              this.onSegmentStart({
                turnId: myTurnId,
                segmentIndex: i,
                segmentCount: segments.length,
                segment: segI,
                speech: liveSpeechI,
                plan: { ...effectivePlanI },
              });
            }
          };

          let playedI = false;
          if (
            prefResult &&
            prefResult.ok &&
            prefResult.value &&
            (prefResult.value.audioBuffer || prefResult.value.pcmInfo || prefResult.value.lipSyncPcmInfo) &&
            this.audioBus &&
            typeof this.audioBus.playDecodedBuffer === 'function'
          ) {
            try {
              const rI = await this.audioBus.playDecodedBuffer(prefResult.value.audioBuffer || null, {
                signal,
                wavBlob: prefResult.value.wavBlob || null,
                pcmInfo: prefResult.value.pcmInfo || null,
                lipSyncPcmInfo: prefResult.value.lipSyncPcmInfo || prefResult.value.pcmInfo || null,
                lipSyncAudioBuffer: prefResult.value.lipSyncAudioBuffer || null,
                dynamicsTelemetry: prefResult.value.dynamicsTelemetry || null,
                dynamicsProfile: prefResult.value.dynamicsProfile || null,
                emotionOffsetDb:
                  prefResult.value.dynamicsProfile?.emotionOffsetDb ??
                  prefResult.value.dynamicsTelemetry?.emotionOffsetDb ??
                  null,
                bakedMasterVolume: prefResult.value.bakedMasterVolume ?? null,
                onAudioStart: presentSegI,
              });
              playedI = Boolean(rI && !rI.aborted);
            } catch (err) {
              playedI = false;
              presentSegI();
              warnAudioError(err);
            }
          } else {
            presentSegI();
            if (prefResult && !prefResult.ok && prefResult.error) {
              warnAudioError(prefResult.error);
            }
          }
          if (isStale()) return { ok: false, aborted: true };

          if (!playedI) {
            presentSegI();
            await abortableDelay(this.ttsErrorHoldMs, signal);
            if (isStale()) return { ok: false, aborted: true };
          }
          this._isSegmentPlaying = false;
          this._activeSpokenSpeech = null;
        } else {
          prefPack = await awaitMatchingPrefetch(i);
          if (prefPack.aborted || isStale()) return { ok: false, aborted: true };

          this.segmentIndex = i;
          this.currentEmotion = segI.emotion;
          this._rawActiveDirectorPlan = { ...planI };
          await Promise.resolve(
            this._applyStagePlan(this._rawActiveDirectorPlan, { immediate: false }),
          ).catch(() => {});
          if (isStale()) return { ok: false, aborted: true };
          const effectivePlanI =
            this._appliedDirectorPlan || this._resolveEffectivePlan(this._rawActiveDirectorPlan);

          // Post-applyPlan secondary validation: if voiceLangMode changed during stage transition,
          // discard the mismatched buffer and synthesize cleanly under the newly resolved speech.
          liveSpeechI = resolveSegmentSpeech(segI, this._voiceLangMode);
          if (
            !prefPack.speech ||
            prefPack.speech.lang !== liveSpeechI.lang ||
            prefPack.speech.text !== liveSpeechI.text
          ) {
            prefPack = await awaitMatchingPrefetch(i);
            if (prefPack.aborted || isStale()) return { ok: false, aborted: true };
            liveSpeechI = prefPack.speech || resolveSegmentSpeech(segI, this._voiceLangMode);
          }

          const prefResult = prefPack.prefResult;

          // Launch segment i+1 prefetch immediately while segment i plays
          armOrStartPrefetch(i + 1);

          this._activeRawSegment = { ...segI };
          this._activeSpokenSpeech = liveSpeechI;
          this._isSegmentPlaying = true;
          this._setSubtitle({
            visible: true,
            zh: segI.zh,
            ja: segI.ja,
            emotion: segI.emotion,
            lang: segI.lang,
            spokenLang: liveSpeechI.spokenLang,
            showJaSubtitle: liveSpeechI.showJaSubtitle,
            fallback: false,
            isError: false,
            intensity: effectivePlanI.intensity,
            flavor: effectivePlanI.flavor,
            motion: effectivePlanI.motion,
            expression: effectivePlanI.expression,
            exprWeight: effectivePlanI.exprWeight,
            eyeGlow: effectivePlanI.eyeGlow,
            eyeGlowWeight: effectivePlanI.eyeGlowWeight,
            bodyHeld: effectivePlanI.bodyHeld,
          });
          this._emitState();
          if (typeof this.onSegmentStart === 'function') {
            this.onSegmentStart({
              turnId: myTurnId,
              segmentIndex: i,
              segmentCount: segments.length,
              segment: segI,
              speech: liveSpeechI,
              plan: { ...effectivePlanI },
            });
          }

          let playedI = false;
          if (
            prefResult &&
            prefResult.ok &&
            prefResult.value &&
            (prefResult.value.audioBuffer || prefResult.value.pcmInfo || prefResult.value.lipSyncPcmInfo) &&
            this.audioBus &&
            typeof this.audioBus.playDecodedBuffer === 'function'
          ) {
            try {
              const rI = await this.audioBus.playDecodedBuffer(prefResult.value.audioBuffer || null, {
                signal,
                wavBlob: prefResult.value.wavBlob || null,
                pcmInfo: prefResult.value.pcmInfo || null,
                lipSyncPcmInfo: prefResult.value.lipSyncPcmInfo || prefResult.value.pcmInfo || null,
                lipSyncAudioBuffer: prefResult.value.lipSyncAudioBuffer || null,
                dynamicsTelemetry: prefResult.value.dynamicsTelemetry || null,
                dynamicsProfile: prefResult.value.dynamicsProfile || null,
                emotionOffsetDb:
                  prefResult.value.dynamicsProfile?.emotionOffsetDb ??
                  prefResult.value.dynamicsTelemetry?.emotionOffsetDb ??
                  null,
                bakedMasterVolume: prefResult.value.bakedMasterVolume ?? null,
              });
              playedI = Boolean(rI && !rI.aborted);
            } catch (err) {
              playedI = false;
              warnAudioError(err);
            }
          }
          if (isStale()) return { ok: false, aborted: true };

          if (!playedI) {
            await abortableDelay(this.ttsErrorHoldMs, signal);
            if (isStale()) return { ok: false, aborted: true };
          }
          this._isSegmentPlaying = false;
          this._activeSpokenSpeech = null;
        }
      }

      // Ensure background NDJSON reader has drained before finalizing turn
      await readerPromise;
      if (isStale()) return { ok: false, aborted: true };

      if (!historyCommitted && !streamError && segments.length > 0) {
        commitTurnReplyOnce(doneMeta || {}, segments);
      }

      // 6. End-of-turn gated neutral reset & subtitle auto-fade
      this._abortActivePrefetch();
      this._finalizeActiveContinuation();
      if (this._activeTurnContext && this._activeTurnContext.turnId === myTurnId) {
        this._activeTurnContext = null;
      }

      const outgoingEmotion = this.currentEmotion;
      this.state = 'idle';
      this.prefetchReady = false;
      this.currentEmotion = 'neutral';
      this.segmentIndex = -1;
      this.segmentCount = 0;

      await Promise.resolve(
        this._settleStageToNeutral({ prevEmotion: outgoingEmotion, immediate: false }),
      ).catch(() => {});
      if (isStale()) return { ok: false, aborted: true };

      this._emitState();
      this._scheduleSubtitleFade(myTurnId);

      return {
        ok: true,
        fallback: false,
        retried: Boolean(doneMeta && doneMeta.retried),
        segments,
        costume_action: (doneMeta && doneMeta.costume_action) || null,
      };
    } finally {
      if (typeof detachStreamAbortWake === 'function') {
        try {
          detachStreamAbortWake();
        } catch {}
      }
      if (this.audioBus && typeof this.audioBus.stopThinkingKeepalive === 'function') {
        try {
          this.audioBus.stopThinkingKeepalive();
        } catch {}
      }
      if (this._activeTurnContext && this._activeTurnContext.turnId === myTurnId) {
        this._cancelActiveStreamReader();
        this._abortActivePrefetch();
        this._finalizeActiveContinuation();
        this._activeTurnContext = null;
      }
      if (this.turnId === myTurnId) {
        if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
          this.stage.setAnticipationActive(false);
        }
        this._isSegmentPlaying = false;
        this._activeSpokenSpeech = null;
        if (this.state === 'thinking' || this.state === 'speaking') {
          this._cancelActiveStreamReader();
          this._abortActivePrefetch();
          this._finalizeActiveContinuation();
          this.state = 'idle';
          this.prefetchReady = false;
          this.segmentIndex = -1;
          this.segmentCount = 0;
          this._emitState();
        }
      }
      if (this._turnAbortCtrl === ctrl) {
        this._turnAbortCtrl = null;
      }
    }
  }
}

export default DialogueController;
