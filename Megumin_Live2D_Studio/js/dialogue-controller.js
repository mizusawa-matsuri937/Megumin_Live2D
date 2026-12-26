/**
 * DialogueController — Multi-segment bilingual AI dialogue orchestrator for Megumin Live2D Studio.
 *
 * Pure ES module with zero top-level `window` / `document` dependencies (100% bare `jsc -m` safe).
 * Coordinates:
 *   - Synchronous user-gesture AudioContext keepalive before `/api/chat`
 *   - Monotonic `turnId` + host-safe AbortController turn isolation & instant interrupt
 *   - 3-way voice language routing (`auto` / `ja` / `zh`) with non-empty fallback protection
 *   - Single-lock Qwen3-TTS N-segment bilingual `SegmentPlaybackPipeline`:
 *       seg 0 single-pass streaming (`speakStream`, `tempo = 1.0`, `skipReplayWav: true`)
 *       -> background binary WAV prefetch (`settle(synthesizeWav)` with `preferBinaryWav: true`)
 *       -> dynamic mid-playback prefetch invalidation on `setVoiceLangMode`
 *       -> `waitForPlaybackEnd` -> seamless `playDecodedBuffer` for seg 1..K-1
 *       -> proactive `audio_lease` renewal + non-preempted HTTP 409 auto-acquire single retry
 *       -> Japanese TTS sanitizer preserving exact `zh` filenames + dynamic `max_new_tokens`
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
const PRONOUNCEABLE_GLOBAL_RE = /[\u4e00-\u9fff\u3040-\u30ff\u3400-\u4dbfA-Za-z0-9]/g;
const CLAUSE_SPLIT_PUNCT_RE = /[。！？!?、，…]/;
const CLAUSE_TRAILING_PUNCT_RE = /[。！？!?…]/;
const CLAUSE_CLOSING_QUOTE_RE = /[」』”）)]/;
const SERVER_INTERRUPT_TIMEOUT_MS = 1500;
const STREAM_SEGMENT_WAIT_TIMEOUT_MS = 45000;
const PROACTIVE_STREAM_DONE_TIMEOUT_MS = 15000;
const AUDIO_LEASE_RENEW_MARGIN_SEC = 12;
const AUDIO_LEASE_DEFAULT_TTL_SEC = 45;
const DYNAMIC_TTS_TEMP_MIN = 0.55;
const DYNAMIC_TTS_TEMP_MAX = 0.72;
const TTS_SEED_DEFAULT = 42;
const TTS_SEED_MAX = 2147483646;
const INTER_SEGMENT_PAUSE_MAX_MS = 480;
const INTER_SEGMENT_PAUSE_CONTRAST_MS = 120;
const CONTROL_CHAR_RE = /[\u0000-\u001f\u007f]/g;

const JA_TTS_URL_RE = /https?:\/\/[^\s。！？!?、，「」『』（）()]+/gi;
const JA_TTS_FILE_EXT_PATTERN =
  '(?:pdf|docx?|xlsx?|pptx?|pages|key|numbers|md|markdown|txt|rtf|csv|tsv|json|ya?ml|toml|xml|html?|css|mjs|cjs|jsx?|tsx?|py|sh|zsh|bash|swift|java|cpp|cc|hpp|rs|go|rb|php|sql|sqlite3?|db|log|ini|cfg|conf|env|zip|tar|gz|tgz|rar|7z|dmg|pkg|app|png|jpe?g|gif|webp|svg|bmp|tiff?|heic|ico|mp3|wav|m4a|flac|aac|ogg|mp4|mov|mkv|avi|webm|epub|mobi)';
const JA_TTS_QUOTED_FILENAME_RE = new RegExp(
  `[「『"'\\\`\\(（]?(?:[~.]?\\/|\\\\|[A-Za-z]:\\\\)?(?:[\\w\\u4e00-\\u9fff\\u3400-\\u4dbf\\u3040-\\u30ff._-]+[\\/\\\\])*[\\w\\u4e00-\\u9fff\\u3400-\\u4dbf\\u3040-\\u30ff-]+(?:\\.[\\w\\u4e00-\\u9fff\\u3400-\\u4dbf\\u3040-\\u30ff-]+)*\\.${JA_TTS_FILE_EXT_PATTERN}\\b[」』"'\\\`\\)）]?`,
  'gi',
);
const JA_TTS_DIR_PATH_RE =
  /[「『"'`]?(?:~\/|\/(?:Users|Applications|Desktop|Documents|Downloads|Library|tmp|var|opt|etc|Volumes)\/|[A-Za-z]:\\)[^\s。！？!?、，「」『』（）()]+[」』"'`]?/g;
const JA_TTS_SLUG_RE = /\b[A-Za-z0-9]+(?:[_\/\\-][A-Za-z0-9]+){2,}\b/g;
const JA_TTS_LONG_ASCII_IDENT_RE = /\b[A-Za-z0-9][A-Za-z0-9_.-]{15,}\b/g;

// Unambiguous Simplified-only Chinese characters mapped to Japanese Kanji equivalents for ja TTS
const SIMPLIFIED_TO_JA_KANJI_MAP = Object.freeze({
  广: '広', 义: '義', 积: '積', 简: '簡', 历: '歴', 报: '報', 个: '個', 为: '為',
  发: '発', 动: '動', 开: '開', 关: '関', 书: '書', 车: '車', 电: '電', 脑: '脳',
  网: '網', 页: '頁', 档: '書', 录: '録', 单: '単', 据: '拠', 显: '顕', 视: '視',
  听: '聴', 说: '説', 话: '話', 语: '語', 词: '詞', 请: '請', 让: '譲', 给: '給',
  还: '還', 计: '計', 试: '試', 验: '験', 证: '証', 设: '設', 备: '備', 资: '資',
  总: '総', 结: '結', 构: '構', 图: '図', 记: '記', 账: '帳', 务: '務', 业: '業',
  经: '経', 济: '済', 导: '導', 师: '師', 练: '練', 习: '習', 题: '題', 课: '課',
  讲: '講', 编: '編', 码: '碼', 软: '軟', 统: '統', 库: '庫', 盘: '盤', 传: '伝',
  输: '輸', 处: '処', 检: '検', 测: '測', 评: '評', 价: '価', 优: '優', 质: '質',
  标: '標', 规: '規', 协: '協', 议: '議', 约: '約', 项: '項', 组: '組', 织: '織',
  联: '連', 络: '絡', 邮: '郵', 链: '連', 认: '認', 识: '識', 确: '確', 选: '選',
  择: '択', 变: '変', 换: '換', 转: '転', 删: '削', 复: '複', 贴: '貼', 读: '読',
  览: '覧', 归: '帰', 纳: '納', 汇: '彙', 详: '詳', 细: '細', 绍: '紹', 荐: '薦',
  论: '論', 馈: '饋', 问: '問', 决: '決', 骤: '驟', 进: '進', 态: '態', 错: '錯',
  误: '誤', 异: '異', 风: '風', 险: '険', 权: '権', 钥: '鍵', 凭: '憑', 环: '環',
  级: '級', 补: '補', 扩: '拡', 块: '塊', 线: '線', 频: '頻', 压: '圧', 缩: '縮',
  镜: '鏡', 临: '臨', 时: '時', 废: '廃', 纸: '紙', 签: '籤', 筛: '篩', 趋: '趨',
  势: '勢', 预: '予', 诊: '診', 调: '調', 运: '運', 维: '維', 监: '監', 审: '審',
  隐: '隠', 扫: '掃', 描: '描', 载: '載', 夹: '挟', 户: '戸',
  册: '冊', 准: '準', 范: '範',
});
const SIMPLIFIED_TO_JA_KANJI_RE = new RegExp(`[${Object.keys(SIMPLIFIED_TO_JA_KANJI_MAP).join('')}]`, 'g');

export const FROZEN_18_SSE_EVENTS = Object.freeze([
  'snapshot',
  'costume_changed',
  'settings_changed',
  'audio_lease_changed',
  'turn_started',
  'turn_transition',
  'turn_tool_status',
  'turn_segment',
  'turn_done',
  'turn_interrupted',
  'l2_confirm_required',
  'l2_confirm_resolved',
  'timer_updated',
  'timer_fired',
  'proactive_utterance',
  'screen_capture_requested',
  'eventkit_action_requested',
  'memory_updated',
]);

export const VALID_SERVER_INTERRUPT_REASONS = Object.freeze([
  'manual_stop',
  'user_stop',
  'manual_costume',
  'focus_mode',
]);

const VALID_SERVER_INTERRUPT_REASON_SET = new Set(VALID_SERVER_INTERRUPT_REASONS);

function parseSafeHttpUrlParts(rawUrl) {
  if (typeof rawUrl !== 'string') return null;
  const trimmed = rawUrl.trim();
  if (!trimmed || trimmed.length > 2048 || /[\u0000-\u001f\u007f\s]/.test(trimmed)) {
    return null;
  }
  if (typeof URL === 'function') {
    try {
      const parsed = new URL(trimmed);
      if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') {
        return null;
      }
      if (parsed.username || parsed.password || !parsed.hostname) {
        return null;
      }
      return {
        href: parsed.toString(),
        protocol: parsed.protocol,
        hostname: parsed.hostname.toLowerCase(),
      };
    } catch {
      return null;
    }
  }
  const m = /^(https?:)\/\/([^/?#]+)([/?#].*)?$/i.exec(trimmed);
  if (!m) return null;
  const protocol = m[1].toLowerCase();
  const authority = m[2];
  if (!authority || authority.includes('@')) return null;
  let hostOnly = authority;
  if (hostOnly.startsWith('[')) {
    const closeIdx = hostOnly.indexOf(']');
    if (closeIdx < 0) return null;
    hostOnly = hostOnly.slice(0, closeIdx + 1);
  } else {
    const colonIdx = hostOnly.indexOf(':');
    if (colonIdx >= 0) {
      const portPart = hostOnly.slice(colonIdx + 1);
      if (!/^\d+$/.test(portPart)) return null;
      hostOnly = hostOnly.slice(0, colonIdx);
    }
    if (!hostOnly || !/^[A-Za-z0-9.-]+$/.test(hostOnly)) return null;
  }
  return {
    href: `${protocol}//${authority}${m[3] ? m[3] : '/'}`,
    protocol,
    hostname: hostOnly.toLowerCase(),
  };
}

/**
 * Validate and normalize an external citation URL (`http:` / `https:` only).
 * Rejects `javascript:`, `data:`, `file:`, embedded credentials, and control chars.
 */
export function sanitizeCitationUrl(rawUrl) {
  const parts = parseSafeHttpUrlParts(rawUrl);
  return parts ? parts.href : null;
}

/**
 * Sanitize and deduplicate a list of search citations (top `maxItems`, safe `http(s)` only).
 */
export function sanitizeCitationsList(rawList, maxItems = 6) {
  if (!Array.isArray(rawList)) return [];
  const cap = Math.max(1, Math.min(20, Number(maxItems) || 6));
  const seen = new Set();
  const out = [];
  for (let i = 0; i < rawList.length && out.length < cap; i += 1) {
    const item = rawList[i];
    if (!item || typeof item !== 'object') continue;
    const parts = parseSafeHttpUrlParts(item.url || item.href || '');
    if (!parts || seen.has(parts.href)) continue;
    seen.add(parts.href);
    const explicitDomain =
      typeof item.domain === 'string' ? item.domain.replace(CONTROL_CHAR_RE, '').trim() : '';
    const domain = explicitDomain || parts.hostname;
    const rawTitle = typeof item.title === 'string' ? item.title.replace(CONTROL_CHAR_RE, '').trim() : '';
    const rawSnippet = typeof item.snippet === 'string' ? item.snippet.replace(CONTROL_CHAR_RE, '').trim() : '';
    const rawEngine = typeof item.engine === 'string' ? item.engine.replace(CONTROL_CHAR_RE, '').trim() : '';
    out.push({
      title: (rawTitle || domain || parts.href).slice(0, 140),
      url: parts.href,
      domain: domain.slice(0, 120),
      snippet: rawSnippet.slice(0, 240),
      engine: rawEngine.slice(0, 32) || null,
    });
  }
  return out;
}

export function isAudioLeaseStaleError(err) {
  if (!err) return false;
  if (Number(err.status) === 409 || Number(err.httpStatus) === 409) return true;
  const body =
    err.body && typeof err.body === 'object'
      ? err.body
      : (err.payload && typeof err.payload === 'object' ? err.payload : null);
  if (
    err.error_code === 'AUDIO_LEASE_STALE' ||
    err.code === 'AUDIO_LEASE_STALE' ||
    body?.error_code === 'AUDIO_LEASE_STALE' ||
    body?.code === 'AUDIO_LEASE_STALE'
  ) {
    return true;
  }
  const msg = String(err.message || err || '');
  return /409|AUDIO_LEASE_STALE|audio lease preempted/i.test(msg);
}

/**
 * Determine whether a 409 `AUDIO_LEASE_STALE` error reflects active preemption by a DIFFERENT
 * client (`true`) versus local expiry/unacquired/stale self-epoch (`false`, safe to acquire & retry once).
 */
export function isPreemptedByOtherLeaseError(err, ownClientId = null) {
  if (!err || typeof err !== 'object') return true;
  const body =
    err.body && typeof err.body === 'object'
      ? err.body
      : (err.payload && typeof err.payload === 'object' ? err.payload : err);

  if (typeof err.preempted_by_other === 'boolean') return err.preempted_by_other;
  if (typeof err.preemptedByOther === 'boolean') return err.preemptedByOther;
  if (typeof body.preempted_by_other === 'boolean') return body.preempted_by_other;
  if (typeof body.preemptedByOther === 'boolean') return body.preemptedByOther;

  const reason = String(err.reason || body.reason || '').trim().toLowerCase();
  if (reason === 'preempted_by_other') return true;

  const activeOwner = String(
    err.owner_client_id ||
      body.owner_client_id ||
      err.audio_lease?.owner_client_id ||
      body.audio_lease?.owner_client_id ||
      '',
  ).trim();
  if (activeOwner && ownClientId && activeOwner !== ownClientId) {
    return true;
  }
  if (
    reason === 'expired_or_unacquired' ||
    reason === 'stale_epoch' ||
    reason === 'invalid_lease_epoch'
  ) {
    return false;
  }

  const msg = String(err.message || body.error || '');
  if (/owned by another client|preempted/i.test(msg)) return true;
  if (/expired|unacquired/i.test(msg)) return false;
  return true;
}

/**
 * Compute per-segment Qwen3-TTS `max_new_tokens = clamp(pronounceable_chars * 14 + 48, 80, 400)`.
 * Prevents short utterances from inheriting an oversized 520-token ceiling.
 */
export function computeDynamicMaxNewTokens(rawText) {
  const text = typeof rawText === 'string' ? rawText : '';
  const matches = text.match(PRONOUNCEABLE_GLOBAL_RE);
  const count = matches ? matches.length : 0;
  const raw = count * 14 + 48;
  if (raw < 80) return 80;
  if (raw > 400) return 400;
  return raw;
}

/**
 * Sanitize spoken Japanese TTS text without modifying displayed `zh` subtitles.
 * Replaces raw URLs, file paths, mixed CN+EN filenames/extensions (e.g. `05-广义积分.pdf`),
 * long raw ASCII path slugs, and Simplified-only Chinese chars with natural Japanese speech.
 */
export function sanitizeJapaneseTtsText(rawText) {
  const original = typeof rawText === 'string' ? rawText.trim() : '';
  if (!original) return '';

  let out = original;
  // 1. Replace raw HTTP(S) URLs
  out = out.replace(JA_TTS_URL_RE, 'そのリンク');
  // 2. Replace filenames with extensions (including mixed CN+EN like 05-广义积分.pdf & full paths)
  out = out.replace(JA_TTS_QUOTED_FILENAME_RE, 'そのファイル');
  // 3. Replace remaining Unix/macOS/Windows directory paths without extension
  out = out.replace(JA_TTS_DIR_PATH_RE, 'そのフォルダ');
  // 4. Replace multi-segment raw snake/kebab/path ASCII slugs and overly long ASCII identifiers
  out = out.replace(JA_TTS_SLUG_RE, 'そのデータ');
  out = out.replace(JA_TTS_LONG_ASCII_IDENT_RE, 'そのファイル');
  // 5. Collapse colloquial phrasing duplications created by replacement
  out = out
    .replace(/そのファイル(?:という|の)ファイル/g, 'そのファイル')
    .replace(/そのフォルダ(?:という|の)フォルダ/g, 'そのフォルダ')
    .replace(/(?:そのファイル[\s、,・]*){2,}/g, 'そのファイル');
  // 6. Strip markdown formatting & raw path delimiters (strip `~~` strikethrough first,
  //    then convert remaining single ASCII `~` to full-width `～` to preserve soft trailing tone)
  out = out.replace(/~{2,}/g, '').replace(/~/g, '～').replace(/[`*_<>|\\]/g, '');
  // 7. Convert remaining unambiguous Simplified-only Chinese characters into Japanese Kanji
  out = out.replace(SIMPLIFIED_TO_JA_KANJI_RE, (ch) => SIMPLIFIED_TO_JA_KANJI_MAP[ch] || ch);
  // 8. Clean redundant whitespace
  out = out.replace(/\s{2,}/g, ' ').trim();

  if (!out || !hasPronounceableChar(out)) {
    return 'そのファイルです。';
  }
  return out;
}

function resolveThinkingMotionName(rawMotion, rawFlavor = '', rawEmotion = 'neutral') {
  if (typeof rawMotion === 'string' && rawMotion.trim()) {
    return rawMotion.trim();
  }
  const flv = typeof rawFlavor === 'string' ? rawFlavor.trim().toLowerCase() : '';
  if (flv === 'serious') return '00_Serious_01';
  if (flv === 'doubt') return '00_Doubt_01';
  if (flv === 'puzzle') return '00_Puzzle_01';
  const emo = typeof rawEmotion === 'string' ? rawEmotion.trim().toLowerCase() : 'neutral';
  if (emo === 'angry' || emo === 'serious') return '00_Serious_01';
  if (emo === 'sad' || emo === 'shy') return '00_Doubt_01';
  return '00_Puzzle_01';
}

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
 * Modulates `temperature` within tightened [0.55, 0.72] and `top_p` within [0.75, 0.92]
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
    dTemp = 0.02;
    dTopP = 0.03;
  } else if (
    ((emo === 'excited' || emo === 'angry') && inten === 'mid') ||
    (emo === 'surprised' && inten === 'high')
  ) {
    dTemp = 0.01;
    dTopP = 0.03;
  } else if (flv === 'gentle' || ((emo === 'sad' || emo === 'shy') && inten === 'low')) {
    dTemp = -0.02;
    dTopP = -0.02;
  }

  const clampNum = (v, lo, hi) => (v < lo ? lo : (v > hi ? hi : v));
  return {
    temperature: Number(clampNum(t0 + dTemp, DYNAMIC_TTS_TEMP_MIN, DYNAMIC_TTS_TEMP_MAX).toFixed(3)),
    top_p: Number(clampNum(p0 + dTopP, 0.75, 0.92).toFixed(3)),
    modulated: dTemp !== 0 || dTopP !== 0,
  };
}

/**
 * Resolve Qwen3-TTS `seed` for a segment payload.
 * Preserves the exact finite integer `baseSeed` (default 42) when `ctx` is omitted/null,
 * in `direct` mode, when `lockSeed === true`, or when `dynamicAudioEnabled` is falsy.
 * Otherwise generates a fresh positive 31-bit integer in `[1, 2147483646]` using optional
 * injectable `ctx.rng` (returning `[0, 1)`) or `Math.random()`.
 */
export function resolveTtsSeed(baseSeed = TTS_SEED_DEFAULT, ctx = null) {
  const hasBase = baseSeed !== null && baseSeed !== undefined && baseSeed !== '';
  const parsed = hasBase ? Number.parseInt(baseSeed, 10) : NaN;
  const fallbackSeed = Number.isFinite(parsed) ? parsed : TTS_SEED_DEFAULT;
  if (!ctx || typeof ctx !== 'object') {
    return fallbackSeed;
  }
  const {
    dynamicAudioEnabled = false,
    mode = 'dialogue',
    lockSeed = false,
    rng = null,
  } = ctx;
  const safeMode = typeof mode === 'string' ? mode.trim().toLowerCase() : 'dialogue';
  if (!dynamicAudioEnabled || safeMode === 'direct' || lockSeed === true) {
    return fallbackSeed;
  }
  const rngFn = typeof rng === 'function' ? rng : Math.random;
  let raw = Number(rngFn());
  if (!Number.isFinite(raw)) {
    raw = Math.random();
  }
  const clamped = raw <= 0 ? 0 : (raw >= 1 ? 1 - Number.EPSILON : raw);
  const candidate = Math.floor(clamped * TTS_SEED_MAX) + 1;
  if (candidate < 1) return 1;
  if (candidate > TTS_SEED_MAX) return TTS_SEED_MAX;
  return candidate;
}

function classifySegmentPauseProfile(seg) {
  const emo = String(seg?.emotion || 'neutral').trim().toLowerCase();
  const inten = String(seg?.intensity || 'mid').trim().toLowerCase();
  const flv = String(seg?.flavor || 'default').trim().toLowerCase();
  if (flv === 'exhausted') {
    return { baseMs: 320, arousal: 'low' };
  }
  if (flv === 'gentle') {
    return { baseMs: 240, arousal: 'low' };
  }
  if (flv === 'chant') {
    return { baseMs: inten === 'high' ? 0 : 40, arousal: 'high' };
  }
  if (flv === 'fierce') {
    return { baseMs: 40, arousal: 'high' };
  }
  if (emo === 'excited' || emo === 'surprised') {
    return { baseMs: inten === 'high' ? 0 : 40, arousal: 'high' };
  }
  if (emo === 'angry') {
    return { baseMs: 40, arousal: 'high' };
  }
  if (emo === 'sad' || emo === 'shy') {
    return { baseMs: 240, arousal: 'low' };
  }
  return { baseMs: 130, arousal: 'mid' };
}

function mergeSegmentPauseContext(seg, plan = null) {
  if (!seg || typeof seg !== 'object') return null;
  if (!plan || typeof plan !== 'object') return seg;
  return {
    ...seg,
    emotion: plan.emotion || seg.emotion,
    intensity: plan.intensity || seg.intensity,
    flavor: plan.flavor || seg.flavor,
  };
}

/**
 * Pure zero-DOM emotion-aware inter-segment silence pause helper (milliseconds).
 * Returns `0` when either segment is missing, `dynamicAudioEnabled` is falsy, or `mode === 'direct'`.
 * Combines prev/next tier base (`Math.max`) with a symmetric `+120ms` emotional-contrast bonus
 * between high-arousal (`excited`/`angry`/`surprised`/`chant`/`fierce`) and low-arousal
 * (`sad`/`shy`/`gentle`/`exhausted`) tiers, clamped to `[0, 480]`.
 */
export function resolveInterSegmentPauseMs(prevSeg, nextSeg, opts = {}) {
  if (!prevSeg || !nextSeg) return 0;
  const cfg = opts && typeof opts === 'object' ? opts : {};
  if (!cfg.dynamicAudioEnabled) return 0;
  const safeMode = String(cfg.mode || 'dialogue').trim().toLowerCase();
  if (safeMode === 'direct') return 0;

  const prev = classifySegmentPauseProfile(prevSeg);
  const next = classifySegmentPauseProfile(nextSeg);
  let pauseMs = Math.max(prev.baseMs, next.baseMs);
  const isContrast =
    (prev.arousal === 'high' && next.arousal === 'low') ||
    (prev.arousal === 'low' && next.arousal === 'high');
  if (isContrast) {
    pauseMs += INTER_SEGMENT_PAUSE_CONTRAST_MS;
  }
  if (pauseMs < 0) return 0;
  if (pauseMs > INTER_SEGMENT_PAUSE_MAX_MS) return INTER_SEGMENT_PAUSE_MAX_MS;
  return pauseMs;
}

export function buildBilingualTtsPayload(baseOptions, speech, dynamicsCtx = null) {
  const base = baseOptions && typeof baseOptions === 'object' ? baseOptions : {};
  const { lockSeed: baseLockSeed, rng: baseRng, ...restBase } = base;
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
  const customMaxTokens = Number.parseInt(base.max_new_tokens, 10);

  let finalTemp = baseTemp;
  let finalTopP = baseTopP;
  let finalSeed = resolveTtsSeed(base.seed, null);
  if (dynamicsCtx && typeof dynamicsCtx === 'object') {
    const sampled = resolveDynamicTtsSampling(baseTemp, baseTopP, dynamicsCtx);
    finalTemp = sampled.temperature;
    finalTopP = sampled.top_p;
    finalSeed = resolveTtsSeed(base.seed, {
      ...dynamicsCtx,
      lockSeed:
        typeof dynamicsCtx.lockSeed === 'boolean'
          ? dynamicsCtx.lockSeed
          : Boolean(baseLockSeed),
      rng: typeof dynamicsCtx.rng === 'function' ? dynamicsCtx.rng : baseRng,
    });
  }

  const lang = speech && speech.lang === 'zh' ? 'zh' : 'ja';
  const rawSpeechText = String((speech && speech.text) || '');
  const ttsText = lang === 'ja' ? sanitizeJapaneseTtsText(rawSpeechText) : rawSpeechText;
  const maxNewTokens =
    Number.isFinite(customMaxTokens) && customMaxTokens >= 80
      ? Math.min(400, customMaxTokens)
      : computeDynamicMaxNewTokens(ttsText);

  return {
    ...restBase,
    ...(lang === 'ja' && dynamicsCtx ? {
      emotion: dynamicsCtx.emotion || base.emotion || 'neutral',
      flavor: dynamicsCtx.flavor || base.flavor || 'default',
      intensity: dynamicsCtx.intensity || base.intensity || 'mid',
    } : {}),
    precision: typeof base.precision === 'string' && base.precision ? base.precision : '8bit',
    streaming_interval:
      Number.isFinite(streamingInterval) && streamingInterval > 0 ? streamingInterval : 0.32,
    temperature: finalTemp,
    top_p: finalTopP,
    seed: finalSeed,
    max_new_tokens: maxNewTokens,
    text: ttsText,
    lang,
  };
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

const L3_PREVIEW_MAX_JA_CHARS = 32;

function sameSpeechFields(a, b) {
  return Object.keys(a).length === Object.keys(b).length &&
    Object.keys(a).every((key) => a[key] === b[key]);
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

/**
 * Unified single-pipeline segment playback orchestrator for `DialogueController`.
 * Consolidates streamed segments, audible transitions, transition-prefetched `seg0`,
 * standard prefetched `seg1..K-1`, and proactive/timer/L2 auxiliary segments with
 * uniform `onAudioStart` synchronization, proactive audio lease renewal + 409 single retry,
 * binary WAV prefetch, and error/timeout fallback.
 */
export class SegmentPlaybackPipeline {
  constructor(
    controller,
    {
      turnId,
      signal,
      isStale,
      canSpeak,
      syncMotionToAudio = false,
      ephemeralAudio = false,
      onAudioWarning = null,
      getSegmentCount = () => 1,
    } = {},
  ) {
    this.ctrl = controller;
    this.turnId = turnId;
    this.signal = signal;
    this.isStale = typeof isStale === 'function' ? isStale : () => false;
    this.canSpeak = typeof canSpeak === 'function' ? canSpeak : () => false;
    this.syncMotionToAudio = Boolean(syncMotionToAudio);
    this.ephemeralAudio = ephemeralAudio;
    // Segment selection and subtitle presentation can both precede device playback.
    this.audioStartedIndex = -1;
    this.onAudioWarning = typeof onAudioWarning === 'function' ? onAudioWarning : () => {};
    this.getSegmentCount = typeof getSegmentCount === 'function' ? getSegmentCount : () => 1;
    this._segmentSeedCache = new Map();
  }

  _buildSegmentTtsRequest(seedKey, speech, seg, plan = null) {
    const hasKey = typeof seedKey === 'string' && seedKey.length > 0;
    const cachedSeed =
      hasKey && this._segmentSeedCache.has(seedKey) ? this._segmentSeedCache.get(seedKey) : null;
    const req = this.ctrl._buildTtsRequest(speech, seg, plan, { seedOverride: cachedSeed });
    if (hasKey && req?.dynamicsCtx?.seedRandomized && Number.isInteger(req.payload?.seed)) {
      this._segmentSeedCache.set(seedKey, req.payload.seed);
    }
    return req;
  }

  async waitInterSegmentPause(prevSeg, nextSeg, { elapsedMs = 0 } = {}) {
    if (this.isStale()) return false;
    if (!this.canSpeak()) return true;
    const dynEnabled =
      typeof this.ctrl._resolveDynamicAudioEnabled === 'function'
        ? this.ctrl._resolveDynamicAudioEnabled()
        : Boolean(this.ctrl._dynamicAudioEnabled);
    const totalMs = resolveInterSegmentPauseMs(prevSeg, nextSeg, {
      dynamicAudioEnabled: dynEnabled,
      mode: 'dialogue',
    });
    const safeElapsed = Math.max(0, Number(elapsedMs) || 0);
    const remainMs = Math.max(0, totalMs - safeElapsed);
    if (remainMs <= 0) return true;
    const completed = await abortableDelay(remainMs, this.signal);
    return completed && !this.isStale();
  }

  buildSubtitlePayload(seg, speech, effectivePlan) {
    return {
      visible: true,
      zh: seg.zh,
      ja: seg.ja,
      emotion: seg.emotion,
      lang: seg.lang,
      spokenLang: speech.spokenLang,
      showJaSubtitle: speech.showJaSubtitle,
      fallback: false,
      isError: false,
      intensity: effectivePlan.intensity,
      flavor: effectivePlan.flavor,
      motion: effectivePlan.motion,
      expression: effectivePlan.expression,
      exprWeight: effectivePlan.exprWeight,
      eyeGlow: effectivePlan.eyeGlow,
      eyeGlowWeight: effectivePlan.eyeGlowWeight,
      bodyHeld: effectivePlan.bodyHeld,
    };
  }

  createPresenter({
    seg,
    plan = null,
    speech,
    segmentIndex = -1,
    emitSegmentStart = true,
    emitState = true,
    clearAnticipation = false,
    updateCurrentEmotion = true,
    applyStage = true,
    alreadyAppliedStage = false,
  }) {
    let presented = false;
    const present = () => {
      if (presented || this.isStale()) return false;
      presented = true;
      if (
        clearAnticipation &&
        this.ctrl.stage &&
        typeof this.ctrl.stage.setAnticipationActive === 'function'
      ) {
        this.ctrl.stage.setAnticipationActive(false);
      }
      if (plan && !alreadyAppliedStage) {
        this.ctrl._rawActiveDirectorPlan = { ...plan };
      }
      const effectivePlan =
        (alreadyAppliedStage && this.ctrl._appliedDirectorPlan) ||
        this.ctrl._resolveEffectivePlan(plan ? this.ctrl._rawActiveDirectorPlan : null);
      if (updateCurrentEmotion) {
        this.ctrl.currentEmotion = seg.emotion;
      }
      if (applyStage && !alreadyAppliedStage && plan) {
        Promise.resolve(
          this.ctrl._applyStagePlan(this.ctrl._rawActiveDirectorPlan, { immediate: false }),
        ).catch(() => {});
      }
      this.ctrl._setSubtitle(this.buildSubtitlePayload(seg, speech, effectivePlan));
      if (emitState) {
        this.ctrl._emitState();
      }
      if (emitSegmentStart && typeof this.ctrl.onSegmentStart === 'function') {
        this.ctrl.onSegmentStart({
          turnId: this.turnId,
          segmentIndex,
          segmentCount: this.getSegmentCount(),
          segment: seg,
          speech,
          plan: { ...effectivePlan },
        });
      }
      return true;
    };
    present.wasPresented = () => presented;
    return present;
  }

  createPrefetchEntry({ idx, seg, plan = null, onSettled = null, leaseReason = 'prefetch_wav' }) {
    const speech = resolveSegmentSpeech(seg, this.ctrl._voiceLangMode);
    const prefetchAbortCtrl = makeAbortController();
    const turnSignal = this.signal;
    const onTurnAbort = () => {
      try {
        prefetchAbortCtrl.abort();
      } catch {}
    };
    if (turnSignal) {
      if (turnSignal.aborted) {
        onTurnAbort();
      } else {
        turnSignal.addEventListener('abort', onTurnAbort, { once: true });
      }
    }
    const detach = () => {
      if (turnSignal) {
        turnSignal.removeEventListener('abort', onTurnAbort);
      }
    };

    const makeStaticEntry = (resultObj) => {
      detach();
      return {
        idx,
        seg,
        speech,
        abortCtrl: prefetchAbortCtrl,
        detach: () => {},
        promise: Promise.resolve(resultObj),
      };
    };

    if (!this.canSpeak()) {
      return makeStaticEntry({ ok: false, silent: true, error: null });
    }
    if (!speech.text || !speech.text.trim()) {
      return makeStaticEntry({ ok: false, error: new Error('Empty speech text') });
    }
    if (!this.ctrl.audioBus || typeof this.ctrl.audioBus.synthesizeWav !== 'function') {
      return makeStaticEntry({ ok: false, error: new Error('synthesizeWav unavailable') });
    }

    const isEntryStale = () => this.isStale() || prefetchAbortCtrl.signal.aborted;
    const seedKey = `${idx >= 0 ? `i:${idx}` : `r:${leaseReason}`}|${speech.lang}|${speech.text}`;
    const promise = settle(
      this.ctrl._runTtsWithLeaseGuard(
        () => {
          const { payload, dynamicsCtx } = this._buildSegmentTtsRequest(seedKey, speech, seg, plan);
          return this.ctrl.audioBus.synthesizeWav(payload, {
            signal: prefetchAbortCtrl.signal,
            isDialogue: true,
            preferBinaryWav: true,
            skipReplayWav: true,
            emotion: dynamicsCtx.emotion,
            intensity: dynamicsCtx.intensity,
            flavor: dynamicsCtx.flavor,
            dynamicAudioEnabled: dynamicsCtx.dynamicAudioEnabled,
            mode: dynamicsCtx.mode,
            audioDynamics: dynamicsCtx,
          });
        },
        { isStale: isEntryStale, reason: leaseReason },
      ),
    );

    const entry = {
      idx,
      seg,
      speech,
      abortCtrl: prefetchAbortCtrl,
      detach,
      promise,
    };

    promise.then((res) => {
      detach();
      if (!res.ok && isAudioLeaseStaleError(res.error)) {
        this.ctrl._localTurnLeaseLost = true;
      }
      if (typeof onSettled === 'function') {
        onSettled(entry, res);
      }
    });

    return entry;
  }

  async _invokeSpeakStream({
    speech,
    seg,
    plan,
    segmentIndex = -1,
    effSignal,
    onAudioStart = null,
    preparedStream = null,
    leaseReason,
  }) {
    const seedKey = `${segmentIndex >= 0 ? `i:${segmentIndex}` : `r:${leaseReason}`}|${speech.lang}|${speech.text}`;
    try {
      const r = await this.ctrl._runTtsWithLeaseGuard(
        () => {
          const { payload, dynamicsCtx } = preparedStream?.req ||
            this._buildSegmentTtsRequest(seedKey, speech, seg, plan);
          const speakOpts = {
            signal: effSignal,
            preparedStream,
            ephemeralAudio: this.ephemeralAudio,
            isDialogue: true,
            keepSessionOpen: false,
            skipReplayWav: true,
            enableTimeStretch: false,
            tempo: 1.0,
            emotion: dynamicsCtx.emotion,
            intensity: dynamicsCtx.intensity,
            flavor: dynamicsCtx.flavor,
            dynamicAudioEnabled: dynamicsCtx.dynamicAudioEnabled,
            mode: dynamicsCtx.mode,
            audioDynamics: dynamicsCtx,
          };
          if (typeof onAudioStart === 'function') {
            speakOpts.onAudioStart = () => {
              if (this.isStale() || effSignal?.aborted) return;
              this.audioStartedIndex = segmentIndex;
              onAudioStart();
            };
          }
          return this.ctrl.audioBus.speakStream(payload, speakOpts);
        },
        {
          isStale: () => this.isStale() || Boolean(effSignal?.aborted),
          reason: leaseReason,
        },
      );
      if (this.isStale() || (r && r.aborted)) {
        return { ok: false, aborted: true, chunks: 0, error: null };
      }
      return {
        ok: Boolean(r && !r.aborted && r.ok !== false && r.chunks !== 0),
        aborted: false,
        chunks: typeof r?.chunks === 'number' ? r.chunks : null,
        error: null,
      };
    } catch (err) {
      await this.ctrl._finalizeActiveContinuation();
      if (this.isStale() || (err && err.name === 'AbortError')) {
        return { ok: false, aborted: true, chunks: 0, error: null };
      }
      return { ok: false, aborted: false, chunks: 0, error: err };
    }
  }

  async playStreamSegment({
    seg,
    plan = null,
    segmentIndex = 0,
    deferPresentation = true,
    emitSegmentStart = true,
    emitState = true,
    trackActiveSegment = true,
    anticipationDuringWait = false,
    clearAnticipationOnAudioStart = false,
    speechAbortSignal = null,
    afterStreamHook = null,
    waitEnd = true,
    holdOnError = true,
    preparedStream = null,
    leaseReason = 'speak_stream',
  }) {
    const effSignal = speechAbortSignal || this.signal;
    let speech = null;
    let present = null;
    let ok = false;
    let aborted = false;

    if (deferPresentation) {
      if (plan) this.ctrl._preloadStagePlan(plan);
      speech = resolveSegmentSpeech(seg, this.ctrl._voiceLangMode);
    } else {
      if (trackActiveSegment) this.ctrl.segmentIndex = segmentIndex;
      this.ctrl.currentEmotion = seg.emotion;
      if (plan) {
        this.ctrl._rawActiveDirectorPlan = { ...plan };
        await Promise.resolve(
          this.ctrl._applyStagePlan(this.ctrl._rawActiveDirectorPlan, { immediate: false }),
        ).catch(() => {});
        if (this.isStale()) return { ok: false, aborted: true, speech: null };
      }
      // Resolve speech AFTER stage plan settles so mode switches during legacy animation take effect
      speech = resolveSegmentSpeech(seg, this.ctrl._voiceLangMode);
    }

    if (trackActiveSegment) {
      this.ctrl.segmentIndex = segmentIndex;
      this.ctrl._activeRawSegment = { ...seg };
      this.ctrl._activeSpokenSpeech = speech;
      this.ctrl._isSegmentPlaying = true;
    }

    present = this.createPresenter({
      seg,
      plan,
      speech,
      segmentIndex,
      emitSegmentStart,
      emitState,
      clearAnticipation: deferPresentation && clearAnticipationOnAudioStart,
      alreadyAppliedStage: !deferPresentation && Boolean(plan),
    });

    if (!deferPresentation) {
      present();
    }

    const canAudioSpeak = Boolean(
      this.canSpeak() &&
        speech.text &&
        speech.text.trim() &&
        this.ctrl.audioBus &&
        typeof this.ctrl.audioBus.speakStream === 'function',
    );

    if (canAudioSpeak) {
      if (
        deferPresentation &&
        anticipationDuringWait &&
        this.ctrl.stage &&
        typeof this.ctrl.stage.setAnticipationActive === 'function'
      ) {
        this.ctrl.stage.setAnticipationActive(true);
      }
      const res = await this._invokeSpeakStream({
        speech,
        seg,
        plan,
        segmentIndex,
        effSignal,
        onAudioStart: deferPresentation ? present : null,
        preparedStream,
        leaseReason,
      });
      aborted = res.aborted;
      ok = res.ok;
      const hasAudioStartSync = Boolean(
        this.ctrl.audioBus && this.ctrl.audioBus.supportsAudioStartSync,
      );
      if (!aborted) {
        const isZeroChunk = typeof res.chunks === 'number' && res.chunks === 0;
        // When supportsAudioStartSync is active and chunks streamed cleanly, wait for the
        // queued acoustic onAudioStart callback (behind prebuffer + hardware output latency)
        // instead of presenting prematurely on HTTP stream EOF.
        if (
          deferPresentation &&
          !present.wasPresented() &&
          (!ok || Boolean(res.error) || isZeroChunk || !hasAudioStartSync)
        ) {
          present();
        }
        if (res.error) {
          this.onAudioWarning(res.error);
        }
      }
    } else if (deferPresentation) {
      present();
    }

    if (aborted || this.isStale()) {
      if (trackActiveSegment) {
        this.ctrl._isSegmentPlaying = false;
        this.ctrl._activeSpokenSpeech = null;
      }
      return { ok: false, aborted: true, speech };
    }

    if (typeof afterStreamHook === 'function') {
      afterStreamHook();
    }

    if (waitEnd) {
      if (
        ok &&
        this.canSpeak() &&
        this.ctrl.audioBus &&
        typeof this.ctrl.audioBus.waitForPlaybackEnd === 'function'
      ) {
        await this.ctrl.audioBus.waitForPlaybackEnd(this.signal);
      } else if (holdOnError && this.canSpeak()) {
        await abortableDelay(this.ctrl.ttsErrorHoldMs, this.signal);
      }
      if (deferPresentation && present && !present.wasPresented() && !this.isStale()) {
        present();
      }
      if (trackActiveSegment) {
        this.ctrl._isSegmentPlaying = false;
        this.ctrl._activeSpokenSpeech = null;
      }
      if (this.isStale()) {
        return { ok: false, aborted: true, speech };
      }
    }

    const ensurePresented = () => {
      if (present && !present.wasPresented() && !this.isStale()) {
        present();
      }
    };
    return { ok, aborted: false, speech, ensurePresented };
  }

  async playDecodedSegment({
    seg,
    plan,
    segmentIndex,
    prefResult,
    liveSpeech,
    deferPresentation = this.syncMotionToAudio,
    alreadyAppliedStage = false,
    holdOnError = true,
    retryBeforeStart = false,
  }) {
    this.ctrl.segmentIndex = segmentIndex;
    this.ctrl._activeRawSegment = { ...seg };
    this.ctrl._activeSpokenSpeech = liveSpeech;
    this.ctrl._isSegmentPlaying = true;

    const present = this.createPresenter({
      seg,
      plan,
      speech: liveSpeech,
      segmentIndex,
      emitSegmentStart: true,
      emitState: true,
      alreadyAppliedStage,
    });

    if (!deferPresentation) {
      present();
    }

    let played = false;
    let submitted = false;
    let aborted = false;
    const val = prefResult && prefResult.ok ? prefResult.value : null;
    const hasPlayableAudio = Boolean(
      this.canSpeak() &&
        val &&
        (val.audioBuffer || val.pcmInfo || val.lipSyncPcmInfo) &&
        this.ctrl.audioBus &&
        typeof this.ctrl.audioBus.playDecodedBuffer === 'function',
    );

    if (hasPlayableAudio) {
      try {
        const playOpts = {
          signal: this.signal,
          ephemeralAudio: this.ephemeralAudio,
          wavBlob: val.wavBlob || null,
          pcmInfo: val.pcmInfo || null,
          lipSyncPcmInfo: val.lipSyncPcmInfo || val.pcmInfo || null,
          lipSyncAudioBuffer: val.lipSyncAudioBuffer || null,
          dynamicsTelemetry: val.dynamicsTelemetry || null,
          dynamicsProfile: val.dynamicsProfile || null,
          emotionOffsetDb:
            val.dynamicsProfile?.emotionOffsetDb ??
            val.dynamicsTelemetry?.emotionOffsetDb ??
            null,
          bakedMasterVolume: val.bakedMasterVolume ?? null,
        };
        playOpts.onAudioStart = () => {
          if (this.isStale()) return;
          submitted = true;
          this.audioStartedIndex = segmentIndex;
          if (deferPresentation) present();
        };
        const r = await this.ctrl.audioBus.playDecodedBuffer(val.audioBuffer || null, playOpts);
        submitted ||= Boolean(r?.submitted || r?.started || r?.timedOut);
        aborted = Boolean(r?.aborted);
        played = Boolean(r && r.ok !== false && !r.timedOut && !aborted);
      } catch (err) {
        submitted ||= Boolean(err?.submitted || err?.started);
        aborted = err?.name === 'AbortError' || isAudioLeaseStaleError(err);
        this.onAudioWarning(err);
      }
    } else {
      present();
      if (prefResult && !prefResult.ok && prefResult.error) {
        this.onAudioWarning(prefResult.error);
      }
    }

    if (aborted || this.isStale()) {
      this.ctrl._isSegmentPlaying = false;
      this.ctrl._activeSpokenSpeech = null;
      return { ok: false, aborted: true };
    }

    // A failed decode may be retried exactly once via the stream path.
    // Never replay submitted audio, or present a segment a second time.
    if (!played && retryBeforeStart && !submitted && !present.wasPresented() && this.canSpeak()) {
      this.ctrl._isSegmentPlaying = false;
      this.ctrl._activeSpokenSpeech = null;
      return null;
    }
    if (!played) {
      present();
      if (holdOnError && this.canSpeak()) {
        await abortableDelay(this.ctrl.ttsErrorHoldMs, this.signal);
        if (this.isStale()) {
          this.ctrl._isSegmentPlaying = false;
          this.ctrl._activeSpokenSpeech = null;
          return { ok: false, aborted: true };
        }
      }
    }

    this.ctrl._isSegmentPlaying = false;
    this.ctrl._activeSpokenSpeech = null;
    return { ok: played, aborted: false };
  }

  /**
   * Resolve & await binary WAV prefetch for `segments[idx]` until its resolved speech matches
   * the active `voiceLangMode` (auto-re-fetching on mid-playback language switches).
   */
  async awaitMatchingPrefetch(idx, segments, startPrefetch) {
    const seg = segments[idx];
    let matchedSpeech = resolveSegmentSpeech(seg, this.ctrl._voiceLangMode);
    let prefResult = { ok: false, error: null };

    for (let attempt = 0; attempt < 4; attempt += 1) {
      const expectedSpeech = resolveSegmentSpeech(seg, this.ctrl._voiceLangMode);
      let activePref =
        this.ctrl._activePrefetch && this.ctrl._activePrefetch.idx === idx
          ? this.ctrl._activePrefetch
          : null;

      if (
        !activePref ||
        !activePref.speech ||
        activePref.speech.lang !== expectedSpeech.lang ||
        activePref.speech.text !== expectedSpeech.text
      ) {
        activePref = startPrefetch(idx);
      }

      prefResult = activePref ? await activePref.promise : { ok: false, error: null };
      if (this.isStale()) return { aborted: true, prefResult: null, speech: null };

      const postSpeech = resolveSegmentSpeech(seg, this.ctrl._voiceLangMode);
      const stillMatches =
        activePref &&
        activePref.speech &&
        activePref.speech.lang === postSpeech.lang &&
        activePref.speech.text === postSpeech.text &&
        (!this.ctrl._activePrefetch || this.ctrl._activePrefetch === activePref);

      if (stillMatches) {
        if (this.ctrl._activePrefetch === activePref) {
          this.ctrl._activePrefetch = null;
        }
        matchedSpeech = activePref.speech;
        return { aborted: false, prefResult, speech: matchedSpeech };
      }
    }
    return { aborted: false, prefResult, speech: matchedSpeech };
  }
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
    onTransition = null,
    onToolStatus = null,
    onCitations = null,
    onL2ConfirmRequired = null,
    onL2ConfirmResolved = null,
    onTimersChange = null,
    onTimerFired = null,
    onProactiveUtterance = null,
    onProactiveCancel = null,
    onProactivePlayback = null,
    onSyncStateChange = null,
    onAudioLeaseChange = null,
    onRemoteTurnEvent = null,
    onScreenCaptureRequested = null,
    onEventKitActionRequested = null,
    fetchImpl = null,
    eventSourceImpl = null,
    clientId = null,
    clientKind = 'studio',
    enableServerInterrupt = false,
    subtitleFadeDelayMs = 3500,
    ttsErrorHoldMs = 1800,
    streamSegmentWaitTimeoutMs = STREAM_SEGMENT_WAIT_TIMEOUT_MS,
    proactiveStreamDoneTimeoutMs = PROACTIVE_STREAM_DONE_TIMEOUT_MS,
    nowFn = null,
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
    this.onTransition = typeof onTransition === 'function' ? onTransition : null;
    this.onToolStatus = typeof onToolStatus === 'function' ? onToolStatus : null;
    this.onCitations = typeof onCitations === 'function' ? onCitations : null;
    this.onL2ConfirmRequired = typeof onL2ConfirmRequired === 'function' ? onL2ConfirmRequired : null;
    this.onL2ConfirmResolved = typeof onL2ConfirmResolved === 'function' ? onL2ConfirmResolved : null;
    this.onTimersChange = typeof onTimersChange === 'function' ? onTimersChange : null;
    this.onTimerFired = typeof onTimerFired === 'function' ? onTimerFired : null;
    this.onProactiveCancel = onProactiveCancel;
    this.onProactivePlayback = onProactivePlayback;
    this._seenL3 = new Set();
    this._mutedL3Preview = null;
    this._snapshotSeq = -1;
    this.onProactiveUtterance = typeof onProactiveUtterance === 'function' ? onProactiveUtterance : null;
    this.onSyncStateChange = typeof onSyncStateChange === 'function' ? onSyncStateChange : null;
    this.onAudioLeaseChange = typeof onAudioLeaseChange === 'function' ? onAudioLeaseChange : null;
    this.onRemoteTurnEvent = typeof onRemoteTurnEvent === 'function' ? onRemoteTurnEvent : null;
    this.onScreenCaptureRequested =
      typeof onScreenCaptureRequested === 'function' ? onScreenCaptureRequested : null;
    this.onEventKitActionRequested =
      typeof onEventKitActionRequested === 'function' ? onEventKitActionRequested : null;
    this._lastCostumeAction = null;
    this._fetchImpl = typeof fetchImpl === 'function' ? fetchImpl : null;
    this._eventSourceImpl = typeof eventSourceImpl === 'function' ? eventSourceImpl : null;

    this.clientId = typeof clientId === 'string' && clientId.trim() ? clientId.trim() : null;
    this.clientKind = clientKind === 'pet' ? 'pet' : 'studio';
    this.enableServerInterrupt = Boolean(enableServerInterrupt);

    this.state = 'idle'; // 'idle' | 'thinking' | 'speaking' | 'error'
    this.turnId = 0;
    this._turnAbortCtrl = null;
    this._transitionAbortCtrl = null;
    this._transitionSeg0Prefetch = null;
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
    this.streamSegmentWaitTimeoutMs = Number.isFinite(Number(streamSegmentWaitTimeoutMs))
      ? Math.max(0, Number(streamSegmentWaitTimeoutMs))
      : STREAM_SEGMENT_WAIT_TIMEOUT_MS;
    this.proactiveStreamDoneTimeoutMs = Number.isFinite(Number(proactiveStreamDoneTimeoutMs))
      ? Math.max(0, Number(proactiveStreamDoneTimeoutMs))
      : PROACTIVE_STREAM_DONE_TIMEOUT_MS;
    this._nowFn = typeof nowFn === 'function' ? nowFn : null;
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

    this._pendingAttachments = [];
    this._pendingAttachmentIds = [];
    this._pendingProactiveReplyToId = null;
    this._activeProactiveUtterance = null;
    this._pendingL2Confirm = null;
    this._lastL2UserText = '';
    this._hasActiveStreamOrPendingL2 = false;
    this._lastCitations = [];
    this._lastToolTraces = [];
    this._activeToolStatuses = [];
    this._timersState = { ok: true, timers: [], todos: [], active_timers_count: 0 };
    this._syncState = null;
    this._audioLease = null;
    this._lastOwnedLeaseEpoch = 0;
    this._awaitingOwnLeaseEpoch = false;
    this._localTurnLeaseLost = false;
    this._activeServerTurnId = null;
    this._leaseRefreshPromise = null;
    this._globalMuted = false;
    this._petFocusMode = 'normal';
    this._screenMode = 'L2';
    this._l3Prefetch = null;
    this._activeProactiveStream = null;
    this._eventSource = null;
    this._sseReconnectTimer = null;
    this._sseConnected = false;
    this._remoteMirrorSegments = [];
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
    if (nextMode !== this._voiceLangMode) this._dropL3Prefetch();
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

    const pStream = this._activeProactiveStream;
    if (pStream && pStream.prefetchEntries && pStream.prefetchEntries.size > 0) {
      for (const [idx, entry] of Array.from(pStream.prefetchEntries.entries())) {
        if (!entry || !entry.seg) continue;
        const expectedSpeech = resolveSegmentSpeech(entry.seg, this._voiceLangMode);
        const mismatch =
          !entry.speech ||
          expectedSpeech.lang !== entry.speech.lang ||
          expectedSpeech.text !== entry.speech.text;
        if (mismatch) {
          pStream.prefetchEntries.delete(idx);
          if (typeof entry.detach === 'function') {
            try {
              entry.detach();
            } catch {}
          }
          if (entry.abortCtrl) {
            try {
              entry.abortCtrl.abort();
            } catch {}
          }
          if (
            pStream.playingIdx >= 0 &&
            idx === pStream.playingIdx + 1 &&
            typeof pStream.startPrefetchIfReady === 'function'
          ) {
            pStream.startPrefetchIfReady(idx);
          }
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
    this._cancelL3();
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
      citations: sanitizeCitationsList(t?.citations),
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
      citations: Array.isArray(turn.citations) ? turn.citations.map((c) => ({ ...c })) : [],
    }));
  }

  getCurrentSubtitle() {
    return { ...this._subtitle };
  }

  getLastCostumeAction() {
    return this._lastCostumeAction ? { ...this._lastCostumeAction } : null;
  }

  setPendingAttachments(items = []) {
    if (!Array.isArray(items)) {
      this._pendingAttachments = [];
      this._pendingAttachmentIds = [];
      return [];
    }
    const cleanItems = [];
    const cleanIds = [];
    for (let i = 0; i < items.length && cleanItems.length < 6; i += 1) {
      const it = items[i];
      if (typeof it === 'string' && it.trim()) {
        const id = it.trim();
        cleanIds.push(id);
        cleanItems.push({ attachment_id: id });
      } else if (it && typeof it === 'object' && typeof it.attachment_id === 'string' && it.attachment_id.trim()) {
        const id = it.attachment_id.trim();
        cleanIds.push(id);
        cleanItems.push({ ...it, attachment_id: id });
      }
    }
    this._pendingAttachments = cleanItems;
    this._pendingAttachmentIds = cleanIds;
    return this.getPendingAttachments();
  }

  getPendingAttachments() {
    return this._pendingAttachments.map((it) => ({ ...it }));
  }

  removePendingAttachment(attachmentId) {
    const target = typeof attachmentId === 'string' ? attachmentId.trim() : '';
    if (!target) return this.getPendingAttachments();
    this._pendingAttachments = this._pendingAttachments.filter((it) => it.attachment_id !== target);
    this._pendingAttachmentIds = this._pendingAttachments.map((it) => it.attachment_id);
    return this.getPendingAttachments();
  }

  clearPendingAttachments() {
    this._pendingAttachments = [];
    this._pendingAttachmentIds = [];
  }

  setPendingProactiveReplyToId(proactiveId) {
    this._pendingProactiveReplyToId =
      typeof proactiveId === 'string' && proactiveId.trim() ? proactiveId.trim() : null;
    return this._pendingProactiveReplyToId;
  }

  getPendingProactiveReplyToId() {
    return this._pendingProactiveReplyToId;
  }

  getActiveProactiveUtterance() {
    if (!this._activeProactiveUtterance) return null;
    const rawExp = this._activeProactiveUtterance.expires_at;
    if (rawExp !== null && rawExp !== undefined && rawExp !== '') {
      const exp = Number(rawExp);
      if (Number.isFinite(exp) && this._nowSec() > exp) {
        this._activeProactiveUtterance = null;
        return null;
      }
    }
    return { ...this._activeProactiveUtterance };
  }

  clearActiveProactiveUtterance(utteranceId = null) {
    if (!this._activeProactiveUtterance) return false;
    if (utteranceId === null || utteranceId === undefined) {
      this._activeProactiveUtterance = null;
      return true;
    }
    const target = typeof utteranceId === 'string' ? utteranceId.trim() : '';
    const current =
      typeof this._activeProactiveUtterance.utterance_id === 'string'
        ? this._activeProactiveUtterance.utterance_id.trim()
        : '';
    if (target && current === target) {
      this._activeProactiveUtterance = null;
      return true;
    }
    return false;
  }

  getPendingL2Confirmation() {
    return this._pendingL2Confirm ? { ...this._pendingL2Confirm } : null;
  }

  getLastCitations() {
    return this._lastCitations.map((c) => ({ ...c }));
  }

  getLastToolTraces() {
    return this._lastToolTraces.map((t) => (t && typeof t === 'object' ? { ...t } : t));
  }

  setAudioLease(lease) {
    if (this._l3Prefetch && (lease?.owner_client_id !== this.clientId ||
        Number(lease?.lease_epoch) !== this._l3Prefetch.epoch)) this._dropL3Prefetch({ revoked: true });
    const pStream = this._activeProactiveStream;
    if (pStream) {
      const nextOwner =
        lease && typeof lease === 'object' && typeof lease.owner_client_id === 'string' && lease.owner_client_id.trim()
          ? lease.owner_client_id.trim()
          : null;
      const nextEpoch =
        lease && typeof lease === 'object' && Number.isFinite(Number(lease.lease_epoch))
          ? Number(lease.lease_epoch)
          : 0;
      const ownerLost = Boolean(pStream.shouldSpeak && this.clientId && nextOwner !== this.clientId);
      const epochChanged = Boolean(pStream.shouldSpeak && pStream.leaseEpoch > 0 && nextEpoch !== pStream.leaseEpoch);
      if (ownerLost || epochChanged) {
        this._dropProactiveStream({ abortPlayback: true });
      }
    }
    if (!lease || typeof lease !== 'object') {
      this._audioLease = null;
      return null;
    }
    const nextLease = {
      owner_client_id:
        typeof lease.owner_client_id === 'string' && lease.owner_client_id.trim()
          ? lease.owner_client_id.trim()
          : null,
      owner_kind: typeof lease.owner_kind === 'string' ? lease.owner_kind : null,
      lease_epoch: Number.isFinite(Number(lease.lease_epoch)) ? Number(lease.lease_epoch) : 0,
      lease_expires_at: Number.isFinite(Number(lease.lease_expires_at))
        ? Number(lease.lease_expires_at)
        : 0,
    };
    this._audioLease = nextLease;
    if (this.clientId && nextLease.owner_client_id === this.clientId) {
      this._awaitingOwnLeaseEpoch = false;
      if (nextLease.lease_epoch > 0) {
        this._lastOwnedLeaseEpoch = nextLease.lease_epoch;
      }
    }
    return { ...nextLease };
  }

  getAudioLease() {
    return this._audioLease ? { ...this._audioLease } : null;
  }

  isAudioOwner() {
    if (!this.clientId) return true;
    if (!this._audioLease || !this._audioLease.owner_client_id) return true;
    return this._audioLease.owner_client_id === this.clientId;
  }

  _nowSec() {
    if (typeof this._nowFn === 'function') {
      const val = Number(this._nowFn());
      if (Number.isFinite(val)) return val;
    }
    return Date.now() / 1000;
  }

  _canSpeakForLocalTurn() {
    if (this._globalMuted) return false;
    if (this.clientKind === 'pet' && this._petFocusMode === 'silent_bubble') return false;
    if (this._localTurnLeaseLost) return false;
    return true;
  }

  _captureServerTurnId(rawTurnId) {
    if (typeof rawTurnId === 'string' && rawTurnId.trim()) {
      this._activeServerTurnId = rawTurnId.trim();
    }
  }

  _updateLeaseFromTurnPacket(pkt) {
    if (!pkt || typeof pkt !== 'object') return;
    if (typeof pkt.turn_id === 'string' && pkt.turn_id.trim()) {
      this._captureServerTurnId(pkt.turn_id);
    }
    if (pkt.audio_lease && typeof pkt.audio_lease === 'object') {
      this.setAudioLease(pkt.audio_lease);
      return;
    }
    if (this.clientId && Number.isFinite(Number(pkt.lease_epoch)) && Number(pkt.lease_epoch) > 0) {
      this.setAudioLease({
        owner_client_id:
          typeof pkt.audio_owner_client_id === 'string' && pkt.audio_owner_client_id.trim()
            ? pkt.audio_owner_client_id.trim()
            : this.clientId,
        owner_kind: this.clientKind,
        lease_epoch: Number(pkt.lease_epoch),
        lease_expires_at: this._audioLease?.lease_expires_at || 0,
      });
    }
  }

  /**
   * Proactively refresh `audio_lease` before local expiration (within safety margin),
   * or force-acquire a fresh lease when recovering from a non-preempted HTTP 409.
   */
  async _ensureAudioLease({ force = false, reason = 'turn_renew' } = {}) {
    if (!this.clientId) return true;
    if (this._globalMuted) return false;
    if (this.clientKind === 'pet' && this._petFocusMode === 'silent_bubble') return false;
    if (this._localTurnLeaseLost && !force) return false;

    const nowSec = this._nowSec();
    const lease = this._audioLease;

    if (!force) {
      if (!lease || !lease.owner_client_id) {
        return !this._localTurnLeaseLost;
      }
      if (lease.owner_client_id !== this.clientId) {
        // Another client currently owns the lease; do not steal during passive check unless expired
        if (lease.lease_expires_at > 0 && nowSec < lease.lease_expires_at) {
          return false;
        }
        return !this._localTurnLeaseLost;
      }
      if (!lease.lease_expires_at || nowSec < lease.lease_expires_at - AUDIO_LEASE_RENEW_MARGIN_SEC) {
        return true;
      }
    }

    if (this._leaseRefreshPromise && !force) {
      return await this._leaseRefreshPromise;
    }

    const doRefresh = async () => {
      const action = force ? 'acquire' : 'renew';
      const res = await this.acquireAudioLease(action, reason);
      if (res && res.ok) {
        this._localTurnLeaseLost = false;
        this._awaitingOwnLeaseEpoch = false;
        return true;
      }
      if (res && Number(res.status) === 409) {
        if (res.audio_lease && typeof res.audio_lease === 'object') {
          this.setAudioLease(res.audio_lease);
        }
        if (isPreemptedByOtherLeaseError(res, this.clientId)) {
          this._localTurnLeaseLost = true;
          return false;
        }
        if (action === 'renew') {
          const acq = await this.acquireAudioLease('acquire', `${reason}_acquire`);
          if (acq && acq.ok) {
            this._localTurnLeaseLost = false;
            this._awaitingOwnLeaseEpoch = false;
            return true;
          }
          if (acq && Number(acq.status) === 409 && isPreemptedByOtherLeaseError(acq, this.clientId)) {
            this._localTurnLeaseLost = true;
            return false;
          }
        }
        return false;
      }
      // Non-409 failure (e.g. legacy mock without /api/sync/lease): degrade non-fatally on passive check
      return force ? false : !this._localTurnLeaseLost;
    };

    const p = doRefresh().finally(() => {
      if (this._leaseRefreshPromise === p) {
        this._leaseRefreshPromise = null;
      }
    });
    this._leaseRefreshPromise = p;
    return await p;
  }

  /**
   * Wrap a TTS synthesis/stream call with proactive lease renewal AND single automatic
   * re-acquire + retry when server returns HTTP 409 with `preempted_by_other === false`.
   */
  async _runTtsWithLeaseGuard(invokeFn, { isStale = () => false, reason = 'tts_call' } = {}) {
    if (isStale()) return { aborted: true };
    // L3 is bound to the lease granted for this utterance. It cannot acquire
    // a replacement lease or retry after another client has taken over.
    if (this._activeProactiveStream?.bound && reason.startsWith('proactive_stream_')) {
      if (!this._activeProactiveStream.speakAllowed()) return { aborted: true };
      return invokeFn();
    }
    if (this.clientId) {
      const leaseOk = await this._ensureAudioLease({ force: false, reason });
      if (isStale()) return { aborted: true };
      if (!leaseOk) {
        this._localTurnLeaseLost = true;
        const err = new Error('AUDIO_LEASE_STALE');
        err.status = 409;
        err.error_code = 'AUDIO_LEASE_STALE';
        err.preempted_by_other = true;
        throw err;
      }
    }
    try {
      return await invokeFn();
    } catch (err) {
      if (isStale() || (err && err.name === 'AbortError')) {
        throw err;
      }
      if (isAudioLeaseStaleError(err)) {
        const errLease =
          (err.audio_lease && typeof err.audio_lease === 'object' ? err.audio_lease : null) ||
          (err.body?.audio_lease && typeof err.body.audio_lease === 'object' ? err.body.audio_lease : null) ||
          (err.payload?.audio_lease && typeof err.payload.audio_lease === 'object' ? err.payload.audio_lease : null);
        if (errLease) {
          this.setAudioLease(errLease);
        }
        if (this.clientId && !isPreemptedByOtherLeaseError(err, this.clientId)) {
          const recovered = await this._ensureAudioLease({
            force: true,
            reason: `${reason}_409_retry`,
          });
          if (isStale()) return { aborted: true };
          if (recovered) {
            try {
              return await invokeFn();
            } catch (retryErr) {
              if (isAudioLeaseStaleError(retryErr)) {
                this._localTurnLeaseLost = true;
              }
              throw retryErr;
            }
          }
        }
        this._localTurnLeaseLost = true;
      }
      throw err;
    }
  }

  _warnAudioError(err) {
    if (!err || err.name === 'AbortError') return;
    if (isAudioLeaseStaleError(err)) {
      this._localTurnLeaseLost = true;
      return;
    }
    if (typeof console !== 'undefined' && typeof console.warn === 'function') {
      console.warn('[DialogueController] TTS playback warning:', err);
    }
    if (typeof this.onWarning === 'function') {
      const msg =
        err.name === 'AutoplayBlockedError'
          ? err.message
          : `语音播放异常: ${err.message || String(err)}`;
      this.onWarning(msg);
    }
  }

  _buildChatRequestBody(text, chatOpts = {}) {
    const safeOpts = chatOpts && typeof chatOpts === 'object' ? chatOpts : {};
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
    const effClientId =
      typeof safeOpts.clientId === 'string' && safeOpts.clientId.trim()
        ? safeOpts.clientId.trim()
        : this.clientId;
    if (effClientId) {
      body.client_id = effClientId;
    }
    const rawAttIds = Array.isArray(safeOpts.attachmentIds)
      ? safeOpts.attachmentIds
      : (Array.isArray(safeOpts.attachment_ids) ? safeOpts.attachment_ids : null);
    if (rawAttIds && rawAttIds.length > 0) {
      const cleanAttIds = rawAttIds
        .filter((id) => typeof id === 'string' && id.trim())
        .map((id) => id.trim())
        .slice(0, 6);
      if (cleanAttIds.length > 0) {
        body.attachment_ids = cleanAttIds;
      }
    }
    const rawProactiveId =
      safeOpts.proactiveReplyToId ?? safeOpts.proactive_reply_to_id ?? null;
    if (typeof rawProactiveId === 'string' && rawProactiveId.trim()) {
      body.proactive_reply_to_id = rawProactiveId.trim();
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
        return Promise.resolve(this.audioBus.finalizeStreamContinuation(token)).catch(() => null);
      } catch {
        return Promise.resolve(null);
      }
    }
    return Promise.resolve(null);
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

  _abortTransitionSlot() {
    const tCtrl = this._transitionAbortCtrl;
    this._transitionAbortCtrl = null;
    if (tCtrl) {
      try {
        tCtrl.abort();
      } catch {}
    }
    const tPref = this._transitionSeg0Prefetch;
    this._transitionSeg0Prefetch = null;
    if (tPref) {
      if (typeof tPref.detach === 'function') {
        try {
          tPref.detach();
        } catch {}
      }
      if (tPref.abortCtrl) {
        try {
          tPref.abortCtrl.abort();
        } catch {}
      }
    }
  }

  _appendLocalHistory({
    user,
    segments,
    citations = null,
    toolTraces = null,
    fallback = false,
    retried = false,
    provider = null,
    model = null,
    latencyMs = null,
  }) {
    const nextIdx = this._history.length > 0
      ? (Number(this._history[this._history.length - 1].turnIndex) || this._history.length) + 1
      : 1;
    const cleanCitations = sanitizeCitationsList(citations);
    const record = {
      turnIndex: nextIdx,
      user,
      segments: segments.map((s) => normalizeSegmentRecord(s)),
      citations: cleanCitations,
      toolTraces: Array.isArray(toolTraces) ? toolTraces.slice(0, 12) : [],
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
      citations: record.citations.map((c) => ({ ...c })),
    };
  }

  _resolveDynamicAudioEnabled(baseOverride = null) {
    if (this._dynamicAudioExplicit) return this._dynamicAudioEnabled;
    const base =
      baseOverride !== null
        ? baseOverride
        : (typeof this.getTtsOptions === 'function' ? this.getTtsOptions() : null);
    if (base && typeof base.dynamicAudioEnabled === 'boolean') {
      return base.dynamicAudioEnabled;
    }
    return this._dynamicAudioEnabled;
  }

  _buildTtsRequest(speechOrText, seg = null, plan = null, { seedOverride = null } = {}) {
    const base = (typeof this.getTtsOptions === 'function' ? this.getTtsOptions() : null) || {};
    const speech = typeof speechOrText === 'string'
      ? { text: speechOrText, lang: 'ja' }
      : speechOrText;

    const dynEnabled = this._resolveDynamicAudioEnabled(base);

    let effVol = this._masterVolume;
    if (!this._masterVolumeExplicit && base.masterVolume !== undefined && base.masterVolume !== null && base.masterVolume !== '') {
      const bv = Number(base.masterVolume);
      if (Number.isFinite(bv)) effVol = Math.max(0.0, Math.min(1.5, bv));
    }

    const resolved = seg ? resolveSegmentChoreography(seg) : null;
    const emotion = (plan && plan.emotion) || (resolved && resolved.emotion) || 'neutral';
    const intensity = (plan && plan.intensity) || (resolved && resolved.intensity) || 'mid';
    const flavor = (plan && plan.flavor) || (resolved && resolved.flavor) || 'default';
    const lockSeed = Boolean(base.lockSeed);
    const shouldRandomizeSeed = Boolean(dynEnabled && !lockSeed);
    const hasSeedOverride =
      Number.isInteger(seedOverride) && seedOverride >= 1 && seedOverride <= TTS_SEED_MAX;

    const dynamicsCtx = {
      emotion,
      intensity,
      flavor,
      dynamicAudioEnabled: dynEnabled,
      masterVolume: effVol,
      lockSeed,
      mode: 'dialogue',
    };
    const effectiveBase =
      shouldRandomizeSeed && hasSeedOverride ? { ...base, seed: seedOverride } : base;
    const effectiveCtx =
      shouldRandomizeSeed && hasSeedOverride ? { ...dynamicsCtx, lockSeed: true } : dynamicsCtx;
    const payload = buildBilingualTtsPayload(effectiveBase, speech, effectiveCtx);
    if (this.clientId && this._audioLease && !this._awaitingOwnLeaseEpoch) {
      const leaseEpoch = Number(this._audioLease.lease_epoch);
      if (Number.isFinite(leaseEpoch) && leaseEpoch > 0) {
        payload.client_id = this.clientId;
        if (
          !this._audioLease.owner_client_id ||
          this._audioLease.owner_client_id === this.clientId
        ) {
          payload.lease_epoch = leaseEpoch;
        } else {
          payload.lease_epoch =
            this._lastOwnedLeaseEpoch > 0 ? this._lastOwnedLeaseEpoch : leaseEpoch;
        }
      }
    }
    return {
      payload,
      dynamicsCtx: {
        ...dynamicsCtx,
        temperature: payload.temperature,
        topP: payload.top_p,
        seed: payload.seed,
        seedRandomized: shouldRandomizeSeed,
      },
    };
  }

  _buildTtsPayload(speechOrText, seg = null, plan = null) {
    return this._buildTtsRequest(speechOrText, seg, plan).payload;
  }

  _notifyServerInterruptFireAndForget(reason = 'manual_stop') {
    let fetchFn = null;
    try {
      fetchFn = this._getFetch();
    } catch {
      return;
    }
    const ctrl = makeAbortController();
    const timerId = safeSetTimeout(() => {
      try {
        ctrl.abort();
      } catch {}
    }, SERVER_INTERRUPT_TIMEOUT_MS);
    const bodyObj = { reason };
    if (this.clientId) {
      bodyObj.client_id = this.clientId;
    }
    Promise.resolve(
      fetchFn('/api/chat/interrupt', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(bodyObj),
        signal: ctrl.signal,
      }),
    )
      .catch(() => {})
      .finally(() => {
        if (timerId !== null) {
          safeClearTimeout(timerId);
        }
      });
  }

  interrupt(opts = {}) {
    const hadProactive = Boolean(this._activeProactiveStream || this._l3Prefetch);
    this._cancelL3();
    this._dropProactiveStream();
    const safeOpts = opts && typeof opts === 'object' ? opts : {};
    const hadActiveWork = Boolean(
      hadProactive ||
      this.state !== 'idle' ||
      this._turnAbortCtrl ||
      this._transitionAbortCtrl ||
      this._transitionSeg0Prefetch ||
      this._activeStreamReader ||
      this._activeTurnContext ||
      this._pendingL2Confirm ||
      this._hasActiveStreamOrPendingL2,
    );
    const outgoingEmotion = this.currentEmotion || 'neutral';
    this.turnId += 1;
    if (this._turnAbortCtrl) {
      try {
        this._turnAbortCtrl.abort();
      } catch {}
      this._turnAbortCtrl = null;
    }
    this._abortTransitionSlot();
    this._cancelActiveStreamReader();
    this._abortActivePrefetch();
    this._finalizeActiveContinuation();
    this._activeTurnContext = null;
    this._activeSpokenSpeech = null;
    this._isSegmentPlaying = false;
    this._rawActiveDirectorPlan = null;
    this._hasActiveStreamOrPendingL2 = false;
    this._awaitingOwnLeaseEpoch = false;
    this._localTurnLeaseLost = false;
    this._activeServerTurnId = null;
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

    if (safeOpts.fromAiTurn !== true) {
      const rawReason =
        typeof safeOpts.reason === 'string' && safeOpts.reason.trim()
          ? safeOpts.reason.trim()
          : 'manual_stop';
      const shouldNotifyServer =
        (safeOpts.notifyServer === true ||
          (safeOpts.notifyServer !== false && this.enableServerInterrupt === true)) &&
        (hadActiveWork || safeOpts.reason === 'manual_stop') &&
        VALID_SERVER_INTERRUPT_REASON_SET.has(rawReason);
      if (shouldNotifyServer) {
        this._notifyServerInterruptFireAndForget(rawReason);
      }
    }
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
    const res = await this._fetchAgentJson(url, options, timeoutMs, '长期记忆请求超时，请稍后刷新查看状态');
    if (res.ok) {
      this._cacheLtmFromPayload(res);
    }
    return res;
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
      this.interrupt({ notifyServer: false });
    } else {
      this._cancelL3();
      this.turnId += 1;
      if (this._turnAbortCtrl) {
        try {
          this._turnAbortCtrl.abort();
        } catch {}
        this._turnAbortCtrl = null;
      }
      this._abortTransitionSlot();
      this._cancelActiveStreamReader();
      this._abortActivePrefetch();
      await this._finalizeActiveContinuation();
      this._activeTurnContext = null;
      this._activeServerTurnId = null;
      this._activeSpokenSpeech = null;
      this._isSegmentPlaying = false;
      this._pendingL2Confirm = null;
      this._hasActiveStreamOrPendingL2 = false;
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
    this._abortTransitionSlot();
    this._cancelActiveStreamReader();
    this._abortActivePrefetch();
    await this._finalizeActiveContinuation();
    this._activeTurnContext = null;
    this._activeServerTurnId = null;
    this._activeRawSegment = null;
    this._activeSpokenSpeech = null;
    this._isSegmentPlaying = false;
    this._hasActiveStreamOrPendingL2 = false;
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

  async _finishAwaitingConfirmationTurn({ myTurnId, userText, metaObj, transitionSegs = [], isStale }) {
    const outgoingEmotion = this.currentEmotion || 'neutral';
    const confirmObj =
      this._pendingL2Confirm ||
      (metaObj && typeof metaObj.confirm === 'object' ? metaObj.confirm : null) ||
      (metaObj && metaObj.confirm_id ? { confirm_id: metaObj.confirm_id } : null);
    if (confirmObj && !this._pendingL2Confirm) {
      this._pendingL2Confirm = confirmObj;
      this._lastL2UserText = userText;
      if (typeof this.onL2ConfirmRequired === 'function') {
        try {
          this.onL2ConfirmRequired({ ...confirmObj });
        } catch {}
      }
    }
    this._hasActiveStreamOrPendingL2 = true;
    this._abortTransitionSlot();
    this._abortActivePrefetch();
    await this._finalizeActiveContinuation();
    if (this._activeTurnContext && this._activeTurnContext.turnId === myTurnId) {
      this._activeTurnContext = null;
    }
    if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
      this.stage.setAnticipationActive(false);
    }
    this.state = 'idle';
    this.fallback = false;
    this.lastError = null;
    this.currentEmotion = 'neutral';
    this.prefetchReady = false;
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
      awaiting_confirmation: true,
      confirm_id:
        (metaObj && metaObj.confirm_id) ||
        (confirmObj && confirmObj.confirm_id) ||
        null,
      confirm: confirmObj ? { ...confirmObj } : null,
      segments: transitionSegs,
    };
  }

  async _handleFallbackTurn({ myTurnId, fbMeta, rawFallbackSegs, isStale, commitTurnReplyOnce }) {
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
          zh:
            this._config?.error_messages?.invalid_json_fallback ||
            '唔……爆裂魔力稍微紊乱了，没能凝结成完整的咒文呢……',
          emotion: 'neutral',
          lang: 'zh',
        };
    const fbSegments = [fbSeg];

    const outgoingEmotion = this.currentEmotion || 'neutral';
    this._activeRawSegment = null;
    this._hasActiveStreamOrPendingL2 = false;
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
  }

  _showThinkingMotion(event) {
    const plan = this.director.previewPlan(
      { emotion: 'neutral', intensity: 'mid', flavor: 'puzzle' },
      { exprOnly: this._exprOnlyMode, commit: false },
    );
    // Action only. Leave subtitles, the TTS queue and first-segment sync untouched.
    Promise.resolve(this._applyStagePlan({
      ...plan,
      motion: resolveThinkingMotionName(event.thinking_motion, 'puzzle'),
    })).catch(() => {});
  }

  _presentRemoteMirrorSegment(seg, plan, { updateEmotion = false } = {}) {
    this._rawActiveDirectorPlan = { ...plan };
    if (updateEmotion) {
      this.currentEmotion = seg.emotion;
    }
    Promise.resolve(
      this._applyStagePlan(this._rawActiveDirectorPlan, { immediate: false }),
    ).catch(() => {});
    const speech = resolveSegmentSpeech(seg, this._voiceLangMode);
    this._setSubtitle({
      visible: true,
      zh: seg.zh,
      ja: seg.ja,
      emotion: seg.emotion,
      lang: seg.lang,
      spokenLang: speech.spokenLang,
      showJaSubtitle: speech.showJaSubtitle,
      fallback: false,
      isError: false,
    });
  }

  _captureChatResponseHeaders(resp) {
    if (!resp || !resp.headers || typeof resp.headers.get !== 'function') return;
    const hdrTurnId = resp.headers.get('x-megumin-turn-id');
    if (hdrTurnId) {
      this._captureServerTurnId(hdrTurnId);
    }
    if (!this.clientId) return;
    const hdrEpoch = Number(resp.headers.get('x-megumin-lease-epoch'));
    const hdrExp = Number(resp.headers.get('x-megumin-lease-expires-at'));
    if (Number.isFinite(hdrEpoch) && hdrEpoch > 0) {
      const prevSame = this._audioLease && this._audioLease.owner_client_id === this.clientId;
      const prevEpoch = prevSame ? Number(this._audioLease.lease_epoch) || 0 : 0;
      const prevExp = prevSame ? Number(this._audioLease.lease_expires_at) || 0 : 0;
      const nextExp =
        Number.isFinite(hdrExp) && hdrExp > 0
          ? hdrExp
          : hdrEpoch > prevEpoch || !prevExp
            ? this._nowSec() + AUDIO_LEASE_DEFAULT_TTL_SEC
            : prevExp;
      this.setAudioLease({
        owner_client_id: this.clientId,
        owner_kind: this.clientKind,
        lease_epoch: hdrEpoch,
        lease_expires_at: nextExp,
      });
    }
  }

  _enterSpeakingTurnState(segmentCount) {
    if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
      this.stage.setAnticipationActive(false);
    }
    this.state = 'speaking';
    this.fallback = false;
    this.lastError = null;
    this.segmentCount = segmentCount;
    this.prefetchReady = false;
    this._emitState();
  }

  async _runVoicedTransitionPhase({
    myTurnId,
    transitionEvent,
    audioReadyPromise,
    pipeline,
    signal,
    isStale,
    canSpeakHere,
    syncMotionToAudio,
    segments,
    plans,
    waitForSegmentOrDone,
    resolveEmptySegmentsTerminal,
    armOrStartPrefetch,
  }) {
    await audioReadyPromise;
    if (isStale()) return { done: true, result: { ok: false, aborted: true }, seg0Handled: false };

    const rawTrans =
      transitionEvent.transition && typeof transitionEvent.transition === 'object'
        ? transitionEvent.transition
        : transitionEvent;
    const transSeg = normalizeSegmentRecord(rawTrans);
    const rawFlavor =
      typeof rawTrans.flavor === 'string' && rawTrans.flavor.trim()
        ? rawTrans.flavor.trim().toLowerCase()
        : 'puzzle';
    const thinkingMotion = resolveThinkingMotionName(
      transitionEvent.thinking_motion,
      rawFlavor,
      transSeg.emotion,
    );
    const transPlan = {
      ...this.director.previewPlan(
        {
          emotion: transSeg.emotion || 'neutral',
          intensity: transSeg.intensity || 'mid',
          flavor: rawFlavor,
        },
        { exprOnly: this._exprOnlyMode, commit: false },
      ),
      motion: this._exprOnlyMode ? '00_Wait_01' : thinkingMotion,
    };
    const transSpeechPreview = resolveSegmentSpeech(transSeg, this._voiceLangMode);

    if (typeof this.onTransition === 'function') {
      try {
        this.onTransition({
          turnId: myTurnId,
          transition: { ...transSeg },
          speech: { ...transSpeechPreview },
          thinkingMotion,
          toolNames: Array.isArray(transitionEvent.tool_names)
            ? transitionEvent.tool_names.slice()
            : [],
        });
      } catch {}
    }

    // Stream transition voice through unified pipeline (strict onAudioStart sync, zero premature pose/subtitle)
    let transSpokeOk = false;
    let ensureTransitionPresented = () => {};
    const transAbortCtrl = makeAbortController();
    this._transitionAbortCtrl = transAbortCtrl;
    const onAbortTransition = () => {
      try {
        transAbortCtrl.abort();
      } catch {}
    };
    if (signal) {
      if (signal.aborted) onAbortTransition();
      else signal.addEventListener('abort', onAbortTransition, { once: true });
    }

    try {
      const rTrans = await pipeline.playStreamSegment({
        seg: transSeg,
        plan: transPlan,
        segmentIndex: -1,
        deferPresentation: true,
        emitSegmentStart: false,
        emitState: false,
        trackActiveSegment: false,
        anticipationDuringWait: true,
        clearAnticipationOnAudioStart: false,
        speechAbortSignal: transAbortCtrl.signal,
        waitEnd: false,
        holdOnError: false,
        leaseReason: 'transition_stream',
      });
      transSpokeOk = Boolean(rTrans && rTrans.ok && !rTrans.aborted);
      if (rTrans && typeof rTrans.ensurePresented === 'function') {
        ensureTransitionPresented = rTrans.ensurePresented;
      }
    } finally {
      if (signal) {
        signal.removeEventListener('abort', onAbortTransition);
      }
      if (this._transitionAbortCtrl === transAbortCtrl) {
        this._transitionAbortCtrl = null;
      }
    }

    if (isStale()) return { done: true, result: { ok: false, aborted: true }, seg0Handled: false };

    await waitForSegmentOrDone(0);
    if (isStale()) return { done: true, result: { ok: false, aborted: true }, seg0Handled: false };

    if (segments.length === 0) {
      const term = await resolveEmptySegmentsTerminal({
        waitTransitionTail: transSpokeOk,
        afterTransitionTail: ensureTransitionPresented,
      });
      if (term.done) return { done: true, result: term.result, seg0Handled: false };
    }

    // Pre-synthesize seg0 in DEDICATED _transitionSeg0Prefetch slot in parallel with transition tail playback
    if (
      segments.length > 0 &&
      canSpeakHere() &&
      this.audioBus &&
      typeof this.audioBus.synthesizeWav === 'function' &&
      typeof this.audioBus.playDecodedBuffer === 'function'
    ) {
      const seg0 = segments[0];
      const plan0 = plans[0];
      if (syncMotionToAudio) {
        this._preloadStagePlan(plan0);
      }
      const seg0PrefEntry = pipeline.createPrefetchEntry({
        idx: 0,
        seg: seg0,
        plan: plan0,
        leaseReason: 'transition_seg0_prefetch',
      });
      this._transitionSeg0Prefetch = seg0PrefEntry;

      const playbackTailPromise =
        transSpokeOk && typeof this.audioBus.waitForPlaybackEnd === 'function'
          ? settle(this.audioBus.waitForPlaybackEnd(signal))
          : Promise.resolve({ ok: true, value: null });

      const [seg0Res] = await Promise.all([seg0PrefEntry.promise, playbackTailPromise]);
      if (this._transitionSeg0Prefetch === seg0PrefEntry) {
        this._transitionSeg0Prefetch = null;
      }
      if (isStale()) return { done: true, result: { ok: false, aborted: true }, seg0Handled: false };
      ensureTransitionPresented();

      this._enterSpeakingTurnState(segments.length);

      const liveSpeech0 = resolveSegmentSpeech(seg0, this._voiceLangMode);
      const matchesLang0 =
        seg0PrefEntry.speech &&
        seg0PrefEntry.speech.lang === liveSpeech0.lang &&
        seg0PrefEntry.speech.text === liveSpeech0.text;

      if (
        matchesLang0 &&
        seg0Res &&
        seg0Res.ok &&
        seg0Res.value &&
        (seg0Res.value.audioBuffer || seg0Res.value.pcmInfo || seg0Res.value.lipSyncPcmInfo) &&
        canSpeakHere()
      ) {
        armOrStartPrefetch(1);
        const rDec0 = await pipeline.playDecodedSegment({
          seg: seg0,
          plan: plan0,
          segmentIndex: 0,
          prefResult: seg0Res,
          liveSpeech: liveSpeech0,
          deferPresentation: syncMotionToAudio,
        });
        if (rDec0.aborted || isStale()) {
          return { done: true, result: { ok: false, aborted: true }, seg0Handled: false };
        }
        return { done: false, result: null, seg0Handled: true };
      }
    } else if (
      transSpokeOk &&
      canSpeakHere() &&
      this.audioBus &&
      typeof this.audioBus.waitForPlaybackEnd === 'function'
    ) {
      await this.audioBus.waitForPlaybackEnd(signal);
      if (isStale()) return { done: true, result: { ok: false, aborted: true }, seg0Handled: false };
      ensureTransitionPresented();
    } else {
      ensureTransitionPresented();
    }
    return { done: false, result: null, seg0Handled: false };
  }

  async sendMessage(rawText, chatOpts = {}) {
    const text = typeof rawText === 'string' ? rawText.trim() : '';
    if (!text) {
      return { ok: false, error_code: 'EMPTY_MESSAGE', error: '请输入想对惠惠说的话' };
    }
    const safeChatOpts = chatOpts && typeof chatOpts === 'object' ? chatOpts : {};
    const explicitAttIds = Array.isArray(safeChatOpts.attachmentIds)
      ? safeChatOpts.attachmentIds
      : (Array.isArray(safeChatOpts.attachment_ids) ? safeChatOpts.attachment_ids : null);
    const turnAttachmentIds = explicitAttIds
      ? explicitAttIds.slice(0, 6)
      : this._pendingAttachmentIds.slice(0, 6);
    if (!explicitAttIds && this._pendingAttachmentIds.length > 0) {
      this.clearPendingAttachments();
    }
    const explicitProactiveId =
      safeChatOpts.proactiveReplyToId ?? safeChatOpts.proactive_reply_to_id ?? null;
    const turnProactiveReplyToId =
      typeof explicitProactiveId === 'string' && explicitProactiveId.trim()
        ? explicitProactiveId.trim()
        : this._pendingProactiveReplyToId;
    this._pendingProactiveReplyToId = null;
    if (turnProactiveReplyToId) {
      this._activeProactiveUtterance = null;
    }

    this._cancelL3();
    this._dropProactiveStream();
    // 1. Preempt any previous turn synchronously with monotonic turnId
    const myTurnId = ++this.turnId;
    if (this._turnAbortCtrl) {
      try {
        this._turnAbortCtrl.abort();
      } catch {}
      this._turnAbortCtrl = null;
    }
    this._abortTransitionSlot();
    this._cancelActiveStreamReader();
    this._abortActivePrefetch();
    const prevContinuationPromise = this._finalizeActiveContinuation();
    this._activeTurnContext = null;
    this._activeServerTurnId = null;
    this._activeSpokenSpeech = null;
    this._isSegmentPlaying = false;
    this._rawActiveDirectorPlan = null;
    this._pendingL2Confirm = null;
    this._hasActiveStreamOrPendingL2 = true;
    this._localTurnLeaseLost = Boolean(safeChatOpts.silent === true);
    this._awaitingOwnLeaseEpoch = Boolean(
      this.clientId &&
      this._audioLease &&
      this._audioLease.owner_client_id &&
      this._audioLease.owner_client_id !== this.clientId,
    );
    this._activeToolStatuses = [];
    this._lastCitations = [];
    this._lastToolTraces = [];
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
    const canSpeakHere = () => !isStale() && this._canSpeakForLocalTurn();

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
        attachmentIds: turnAttachmentIds,
        proactiveReplyToId: turnProactiveReplyToId || null,
        timestamp: Date.now() / 1000,
      });
    }

    // 2. Unlock Web Audio & keep CoreAudio active synchronously inside user-gesture stack BEFORE awaiting network
    if (canSpeakHere()) {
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
    }
    const audioReadyPromise =
      canSpeakHere() && this.audioBus && typeof this.audioBus.ensureAudioReady === 'function'
        ? settle(this.audioBus.ensureAudioReady())
        : Promise.resolve({ ok: true, value: null });

    let detachStreamAbortWake = null;

    try {
      await prevContinuationPromise;
      if (isStale()) return { ok: false, aborted: true };

      // Proactively refresh locally-expiring audio lease before issuing turn TTS if already owned
      const preLeasePromise =
        this.clientId &&
        canSpeakHere() &&
        this._audioLease &&
        this._audioLease.owner_client_id === this.clientId
          ? settle(this._ensureAudioLease({ force: false, reason: 'turn_start_renew' }))
          : Promise.resolve({ ok: true, value: true });

      // 3. Default to POST /api/chat/stream NDJSON (auto-fallback to POST /api/chat on HTTP 404)
      const fetchFn = this._getFetch();
      const reqBodyJson = JSON.stringify(
        this._buildChatRequestBody(text, {
          clientId: safeChatOpts.clientId,
          attachmentIds: turnAttachmentIds,
          proactiveReplyToId: turnProactiveReplyToId,
        }),
      );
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
        const errMsg =
          this._config?.error_messages?.upstream_error ||
          '唔……魔力通信受到干扰，暂时没法接收到回音呢，请检查网络或配置后再试！';
        return await this._handleErrorTurn(myTurnId, text, 'NETWORK_ERROR', errMsg);
      }

      await preLeasePromise;
      if (isStale()) return { ok: false, aborted: true };

      if (!resp || !resp.ok) {
        try {
          data = resp && typeof resp.json === 'function' ? await resp.json() : null;
        } catch {
          data = null;
        }
        if (isStale()) return { ok: false, aborted: true };
        const status = resp ? resp.status : 0;
        const errorCode = (data && data.error_code) || `HTTP_${status}`;
        const errMsg =
          data && typeof data.error === 'string' && data.error.trim()
            ? data.error.trim()
            : this._config?.error_messages?.upstream_error ||
              `唔……魔力通信出现异常（HTTP ${status}），请稍后再试！`;
        return await this._handleErrorTurn(myTurnId, text, errorCode, errMsg);
      }

      this._captureChatResponseHeaders(resp);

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
      let streamTimedOut = false;
      let streamError = null;
      let doneMeta = null;
      let historyCommitted = false;
      let costumeActionDispatched = false;
      let pendingPrefetchIdx = -1;
      let transitionEvent = null;
      let transitionHandled = false;
      let directorResetDone = false;
      let streamWaiters = [];
      let readerPromise = Promise.resolve();

      const syncMotionToAudio = Boolean(this.audioBus && this.audioBus.supportsAudioStartSync);
      const warnAudioError = (err) => this._warnAudioError(err);

      const pipeline = new SegmentPlaybackPipeline(this, {
        turnId: myTurnId,
        signal,
        isStale,
        canSpeak: canSpeakHere,
        syncMotionToAudio,
        onAudioWarning: warnAudioError,
        getSegmentCount: () => segments.length,
      });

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

      const wakeStreamWaiters = () => {
        if (streamWaiters.length === 0) return;
        const list = streamWaiters;
        streamWaiters = [];
        for (let i = 0; i < list.length; i += 1) {
          list[i]();
        }
      };

      // Bounded 45s stream stall guard: prevents infinite hang if upstream stalls mid-turn
      const waitStreamWithCap = (isReadyFn) => {
        if (isReadyFn()) return Promise.resolve(true);
        const capMs = this.streamSegmentWaitTimeoutMs;
        return new Promise((resolve) => {
          let settled = false;
          let timerId = null;
          const wake = () => {
            if (settled) return;
            settled = true;
            if (timerId !== null) {
              safeClearTimeout(timerId);
              timerId = null;
            }
            resolve(true);
          };
          streamWaiters.push(wake);
          if (
            Number.isFinite(capMs) &&
            capMs > 0 &&
            typeof setTimeout === 'function' &&
            typeof clearTimeout === 'function'
          ) {
            const onTimeout = () => {
              if (settled) return;
              settled = true;
              timerId = null;
              const idx = streamWaiters.indexOf(wake);
              if (idx >= 0) streamWaiters.splice(idx, 1);
              if (!streamDone && !isStale()) {
                streamTimedOut = true;
                if (!streamError) {
                  streamError = {
                    type: 'error',
                    ok: false,
                    error_code: 'STREAM_STALL_TIMEOUT',
                    error:
                      this._config?.error_messages?.upstream_error ||
                      '唔……魔力回音等待超时了，请再试一次吧！',
                  };
                }
                if (segments.length > 0) {
                  warnAudioError(new Error(streamError.error || 'STREAM_STALL_TIMEOUT'));
                }
                streamDone = true;
                this._cancelActiveStreamReader();
                wakeStreamWaiters();
              }
              resolve(false);
            };
            // Single-shot timer in browsers; stepped deadline in headless JSC where shimmed clearTimeout
            // cannot cancel an underlying native 45s timer keeping the CLI process alive.
            const stepCapMs = typeof window === 'undefined' ? 100 : capMs;
            const deadlineMs = Date.now() + capMs;
            const scheduleTick = () => {
              if (settled) return;
              const rem = deadlineMs - Date.now();
              if (rem <= 0) {
                onTimeout();
                return;
              }
              timerId = safeSetTimeout(scheduleTick, Math.min(rem, stepCapMs));
            };
            scheduleTick();
          }
        });
      };

      const waitForSegmentOrDone = (targetIdx) =>
        waitStreamWithCap(() => targetIdx < segments.length || streamDone || isStale());

      const waitForInitialStreamSignal = () =>
        waitStreamWithCap(
          () => Boolean(transitionEvent) || segments.length > 0 || streamDone || isStale(),
        );

      const drainReaderSafely = async () => {
        if (streamTimedOut) {
          await Promise.race([
            readerPromise.catch(() => {}),
            abortableDelay(100, signal),
          ]);
          return;
        }
        await readerPromise;
      };

      const captureMetaExtras = (meta) => {
        if (!meta || typeof meta !== 'object') return;
        this._updateLeaseFromTurnPacket(meta);
        if (Array.isArray(meta.citations)) {
          this._lastCitations = sanitizeCitationsList(meta.citations);
          if (this._lastCitations.length > 0 && typeof this.onCitations === 'function') {
            try {
              this.onCitations(this.getLastCitations(), { turnId: myTurnId });
            } catch {}
          }
        }
        if (Array.isArray(meta.tool_traces)) {
          this._lastToolTraces = meta.tool_traces.slice(0, 12);
        }
      };

      const commitTurnReplyOnce = (meta, segList) => {
        if (historyCommitted || isStale()) return;
        captureMetaExtras(meta);
        historyCommitted = true;
        const turnRecord = this._appendLocalHistory({
          user: text,
          segments: segList,
          citations: this._lastCitations,
          toolTraces: this._lastToolTraces,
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

      const finishAwaitingConfirmationTurn = (metaObj, transitionSegs = []) =>
        this._finishAwaitingConfirmationTurn({
          myTurnId,
          userText: text,
          metaObj,
          transitionSegs,
          isStale,
        });

      const handleFallbackTurn = (fbMeta, rawFallbackSegs) =>
        this._handleFallbackTurn({
          myTurnId,
          fbMeta,
          rawFallbackSegs,
          isStale,
          commitTurnReplyOnce,
        });

      const resolveEmptySegmentsTerminal = async ({
        waitTransitionTail = false,
        afterTransitionTail = null,
      } = {}) => {
        await drainReaderSafely();
        if (isStale()) return { done: true, result: { ok: false, aborted: true } };
        if (
          waitTransitionTail &&
          canSpeakHere() &&
          this.audioBus &&
          typeof this.audioBus.waitForPlaybackEnd === 'function'
        ) {
          await this.audioBus.waitForPlaybackEnd(signal);
          if (isStale()) return { done: true, result: { ok: false, aborted: true } };
        }
        if (typeof afterTransitionTail === 'function') {
          afterTransitionTail();
        }
        if (doneMeta && doneMeta.awaiting_confirmation === true) {
          return { done: true, result: await finishAwaitingConfirmationTurn(doneMeta, []) };
        }
        if (streamError) {
          const errCode = streamError.error_code || 'UPSTREAM_ERROR';
          const errMsg =
            (typeof streamError.error === 'string' && streamError.error.trim()) ||
            this._config?.error_messages?.upstream_error ||
            '唔……魔力通信出现异常，请稍后再试！';
          return { done: true, result: await this._handleErrorTurn(myTurnId, text, errCode, errMsg) };
        }
        if (
          doneMeta &&
          !doneMeta.fallback &&
          Array.isArray(doneMeta.segments) &&
          doneMeta.segments.length > 0
        ) {
          for (let i = 0; i < doneMeta.segments.length; i += 1) {
            segments.push(normalizeSegmentRecord(doneMeta.segments[i]));
          }
          const planned = this.director.planTurn(segments, { exprOnly: false });
          for (let i = 0; i < planned.length; i += 1) {
            plans.push(planned[i]);
          }
          commitTurnReplyOnce(doneMeta, segments);
          return { done: false, result: null };
        }
        return {
          done: true,
          result: await handleFallbackTurn(
            doneMeta || { fallback: true },
            doneMeta?.segments || [],
          ),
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

      const startPrefetch = (idx) => {
        if (idx >= segments.length || isStale()) return null;
        this._abortActivePrefetch();
        this.prefetchReady = false;
        const entry = pipeline.createPrefetchEntry({
          idx,
          seg: segments[idx],
          plan: plans[idx] || null,
          leaseReason: `prefetch_seg_${idx}`,
          onSettled: (settledEntry, res) => {
            if (!isStale() && this._activePrefetch === settledEntry) {
              this.prefetchReady = Boolean(res.ok);
              this._emitState();
            }
          },
        });
        this._activePrefetch = entry;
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

      let seg0HandledViaTransitionSlot = false;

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
          const errMsg =
            data && typeof data.error === 'string' && data.error.trim()
              ? data.error.trim()
              : this._config?.error_messages?.upstream_error ||
                `唔……魔力通信出现异常（HTTP ${resp.status}），请稍后再试！`;
          return await this._handleErrorTurn(myTurnId, text, errorCode, errMsg);
        }

        captureMetaExtras(data);
        const normSegments = (Array.isArray(data.segments) ? data.segments : []).map((s) =>
          normalizeSegmentRecord(s),
        );

        // L2 pending confirmation on non-streaming /api/chat: NEVER trigger fallback error or write transition to history
        if (data.awaiting_confirmation === true) {
          if (data.confirm || data.confirm_id) {
            this._pendingL2Confirm =
              (data.confirm && typeof data.confirm === 'object' ? data.confirm : null) || {
                confirm_id: data.confirm_id,
              };
            this._lastL2UserText = text;
            if (typeof this.onL2ConfirmRequired === 'function') {
              try {
                this.onL2ConfirmRequired({ ...this._pendingL2Confirm });
              } catch {}
            }
          }
          if (normSegments.length > 0) {
            await audioReadyPromise;
            if (isStale()) return { ok: false, aborted: true };
            const rConf = await pipeline.playStreamSegment({
              seg: normSegments[0],
              plan: null,
              segmentIndex: -1,
              deferPresentation: true,
              emitSegmentStart: false,
              emitState: false,
              trackActiveSegment: false,
              waitEnd: true,
              holdOnError: false,
              leaseReason: 'l2_confirm_transition',
            });
            if (rConf.aborted || isStale()) return { ok: false, aborted: true };
          }
          return await finishAwaitingConfirmationTurn(data, normSegments);
        }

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
        const pushStreamEvent = (ev) => {
          if (!ev || typeof ev !== 'object' || isStale()) return;
          this._updateLeaseFromTurnPacket(ev);

          if (ev.type === 'transition') {
            if (ev.transition === null) {
              if (!transitionEvent && !segments.length) this._showThinkingMotion(ev);
              return;
            }
            if (!transitionEvent && segments.length === 0) {
              transitionEvent = ev;
              wakeStreamWaiters();
            }
            return;
          }

          if (ev.type === 'tool_status') {
            this._activeToolStatuses.push({ ...ev });
            if (typeof this.onToolStatus === 'function') {
              try {
                this.onToolStatus({ ...ev, turnId: myTurnId });
              } catch {}
            }
            return;
          }

          if (ev.type === 'l2_confirm_required') {
            const confirmObj =
              ev.confirm && typeof ev.confirm === 'object' ? { ...ev.confirm } : { ...ev };
            this._pendingL2Confirm = confirmObj;
            this._lastL2UserText = text;
            this._hasActiveStreamOrPendingL2 = true;
            if (typeof this.onL2ConfirmRequired === 'function') {
              try {
                this.onL2ConfirmRequired({ ...confirmObj });
              } catch {}
            }
            wakeStreamWaiters();
            return;
          }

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
            if (segIdx === 0 && syncMotionToAudio && !transitionEvent) {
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
            captureMetaExtras(ev);
            if (segments.length > 0 && !ev.fallback && !ev.awaiting_confirmation) {
              for (let j = 0; j < plans.length; j += 1) {
                plans[j].segmentCount = segments.length;
              }
              this.segmentCount = segments.length;
              commitTurnReplyOnce(ev, segments);
            }
            if (
              !ev.fallback &&
              !ev.awaiting_confirmation &&
              ev.costume_action &&
              typeof ev.costume_action === 'object'
            ) {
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
          try {
            await this._readNdjsonBody(resp.body, pushStreamEvent, {
              isStale,
              trackActiveReader: true,
            });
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
            streamDone = true;
            wakeStreamWaiters();
          }
        })();

        await waitForInitialStreamSignal();
        if (isStale()) return { ok: false, aborted: true };

        // --- Voiced Transition + Dedicated _transitionSeg0Prefetch Pipeline ---
        if (transitionEvent && !transitionHandled) {
          transitionHandled = true;
          const tPhase = await this._runVoicedTransitionPhase({
            myTurnId,
            transitionEvent,
            audioReadyPromise,
            pipeline,
            signal,
            isStale,
            canSpeakHere,
            syncMotionToAudio,
            segments,
            plans,
            waitForSegmentOrDone,
            resolveEmptySegmentsTerminal,
            armOrStartPrefetch,
          });
          if (tPhase.done) return tPhase.result;
          seg0HandledViaTransitionSlot = Boolean(tPhase.seg0Handled);
        } else {
          await waitForSegmentOrDone(0);
          if (isStale()) return { ok: false, aborted: true };

          if (segments.length === 0) {
            const term = await resolveEmptySegmentsTerminal({ waitTransitionTail: false });
            if (term.done) return term.result;
          }

          await audioReadyPromise;
          if (isStale()) return { ok: false, aborted: true };
        }
      }

      // 5. Standard Segment 0 (single coherent streaming request — zero comma split!)
      let prevSegEndedAtMs = Date.now();
      let prevSegPlayed = false;
      if (!seg0HandledViaTransitionSlot) {
        this._enterSpeakingTurnState(segments.length);

        const rSeg0 = await pipeline.playStreamSegment({
          seg: segments[0],
          plan: plans[0],
          segmentIndex: 0,
          deferPresentation: syncMotionToAudio,
          emitSegmentStart: true,
          emitState: true,
          trackActiveSegment: true,
          afterStreamHook: () => armOrStartPrefetch(1),
          waitEnd: true,
          holdOnError: true,
          leaseReason: 'seg0_stream',
        });
        if (rSeg0.aborted || isStale()) return { ok: false, aborted: true };
        prevSegEndedAtMs = Date.now();
        prevSegPlayed = Boolean(rSeg0.ok);
      } else {
        prevSegEndedAtMs = Date.now();
        prevSegPlayed = true;
      }

      // --- Segments 1..K-1: Unified pre-decoded seamless binary WAV playback ---
      for (let i = 1; ; i += 1) {
        await waitForSegmentOrDone(i);
        if (isStale()) return { ok: false, aborted: true };
        if (i >= segments.length) break;

        const segI = segments[i];
        const planI = plans[i];
        const pausePromise = prevSegPlayed
          ? pipeline.waitInterSegmentPause(
              mergeSegmentPauseContext(segments[i - 1], plans[i - 1]),
              mergeSegmentPauseContext(segI, planI),
              { elapsedMs: Math.max(0, Date.now() - prevSegEndedAtMs) },
            )
          : Promise.resolve(true);
        let prefPack;

        if (syncMotionToAudio) {
          const [pack] = await Promise.all([
            pipeline.awaitMatchingPrefetch(i, segments, startPrefetch),
            this._preloadStagePlan(planI),
          ]);
          prefPack = pack;
          if (prefPack.aborted || isStale()) return { ok: false, aborted: true };
        } else {
          prefPack = await pipeline.awaitMatchingPrefetch(i, segments, startPrefetch);
          if (prefPack.aborted || isStale()) return { ok: false, aborted: true };
          this.segmentIndex = i;
          this.currentEmotion = segI.emotion;
          this._rawActiveDirectorPlan = { ...planI };
          await Promise.resolve(
            this._applyStagePlan(this._rawActiveDirectorPlan, { immediate: false }),
          ).catch(() => {});
          if (isStale()) return { ok: false, aborted: true };
        }

        let liveSpeechI = resolveSegmentSpeech(segI, this._voiceLangMode);
        if (
          !prefPack.speech ||
          prefPack.speech.lang !== liveSpeechI.lang ||
          prefPack.speech.text !== liveSpeechI.text
        ) {
          prefPack = await pipeline.awaitMatchingPrefetch(i, segments, startPrefetch);
          if (prefPack.aborted || isStale()) return { ok: false, aborted: true };
          liveSpeechI = prefPack.speech || resolveSegmentSpeech(segI, this._voiceLangMode);
        }

        armOrStartPrefetch(i + 1);

        const pauseOk = await pausePromise;
        if (!pauseOk || isStale()) return { ok: false, aborted: true };

        const rSegI = await pipeline.playDecodedSegment({
          seg: segI,
          plan: planI,
          segmentIndex: i,
          prefResult: prefPack.prefResult,
          liveSpeech: liveSpeechI,
          deferPresentation: syncMotionToAudio,
          alreadyAppliedStage: !syncMotionToAudio,
        });
        if (rSegI.aborted || isStale()) return { ok: false, aborted: true };
        prevSegEndedAtMs = Date.now();
        prevSegPlayed = Boolean(rSegI.ok);
      }

      // Ensure background NDJSON reader has drained cleanly before finalizing turn
      await drainReaderSafely();
      if (isStale()) return { ok: false, aborted: true };

      if (!historyCommitted && !streamError && segments.length > 0) {
        commitTurnReplyOnce(doneMeta || {}, segments);
      }

      // 6. End-of-turn gated neutral reset & subtitle auto-fade
      this._abortTransitionSlot();
      this._abortActivePrefetch();
      await this._finalizeActiveContinuation();
      if (this._activeTurnContext && this._activeTurnContext.turnId === myTurnId) {
        this._activeTurnContext = null;
      }

      const outgoingEmotion = this.currentEmotion;
      this.state = 'idle';
      this._activeServerTurnId = null;
      this._hasActiveStreamOrPendingL2 = Boolean(this._pendingL2Confirm);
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
        citations: this.getLastCitations(),
        tool_traces: this.getLastToolTraces(),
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
        this._abortTransitionSlot();
        this._cancelActiveStreamReader();
        this._abortActivePrefetch();
        await this._finalizeActiveContinuation();
        this._activeTurnContext = null;
      }
      if (this.turnId === myTurnId) {
        if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
          this.stage.setAnticipationActive(false);
        }
        this._awaitingOwnLeaseEpoch = false;
        this._activeServerTurnId = null;
        this._hasActiveStreamOrPendingL2 = Boolean(this._pendingL2Confirm);
        this._isSegmentPlaying = false;
        this._activeSpokenSpeech = null;
        if (this.state === 'thinking' || this.state === 'speaking') {
          this._abortTransitionSlot();
          this._cancelActiveStreamReader();
          this._abortActivePrefetch();
          await this._finalizeActiveContinuation();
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

  // --- Task 9 AgentBrain REST Helpers, Proactive Playback & Bounded 18-Event SSE Consumer ---

  getAgentBrainState() {
    return {
      ok: true,
      clientId: this.clientId,
      clientKind: this.clientKind,
      state: this.state,
      sseConnected: Boolean(this._sseConnected),
      audioLease: this.getAudioLease(),
      isAudioOwner: this.isAudioOwner(),
      globalMuted: Boolean(this._globalMuted),
      petFocusMode: this._petFocusMode,
      screenMode: this._screenMode,
      pendingAttachments: this.getPendingAttachments(),
      pendingProactiveReplyToId: this._pendingProactiveReplyToId,
      activeProactiveUtterance: this.getActiveProactiveUtterance(),
      pendingL2Confirm: this.getPendingL2Confirmation(),
      lastCitations: this.getLastCitations(),
      lastToolTraces: this.getLastToolTraces(),
      activeToolStatuses: this._activeToolStatuses.map((t) => ({ ...t })),
      timers: {
        ...this._timersState,
        timers: Array.isArray(this._timersState?.timers)
          ? this._timersState.timers.map((t) => ({ ...t }))
          : [],
        todos: Array.isArray(this._timersState?.todos)
          ? this._timersState.todos.map((t) => ({ ...t }))
          : [],
      },
      config:
        this._config && typeof (this._config.agent_capabilities || this._config.agent_brain) === 'object'
          ? { ...(this._config.agent_capabilities || this._config.agent_brain) }
          : null,
      capabilities:
        this._config && typeof (this._config.agent_capabilities || this._config.agent_brain) === 'object'
          ? { ...(this._config.agent_capabilities || this._config.agent_brain) }
          : null,
    };
  }

  async _fetchAgentJson(url, options = {}, timeoutMs = 20000, timeoutMsg = '请求超时，请稍后再试') {
    let fetchFn;
    try {
      fetchFn = this._getFetch();
    } catch (err) {
      return {
        ok: false,
        error_code: 'FETCH_UNAVAILABLE',
        error: err instanceof Error ? err.message : String(err),
      };
    }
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
      return {
        ...(data && typeof data === 'object' ? data : {}),
        ok: true,
      };
    } catch (err) {
      if (timedOut || (err && err.name === 'AbortError')) {
        return {
          ok: false,
          error_code: 'REQUEST_TIMEOUT',
          error: timeoutMsg,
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

  async stageImageAttachment(payload = {}) {
    const src = payload && typeof payload === 'object' ? payload : {};
    const rawB64 = src.data_b64 || src.dataB64 || src.data_base64 || '';
    const cleanB64 = typeof rawB64 === 'string'
      ? rawB64.replace(/^data:image\/[a-zA-Z0-9.+-]+;base64,/, '').trim()
      : '';
    if (!cleanB64) {
      return { ok: false, error_code: 'EMPTY_IMAGE_DATA', error: '未提供有效的图片数据' };
    }
    const mimeType =
      typeof (src.mime_type || src.mimeType) === 'string' && (src.mime_type || src.mimeType).trim()
        ? (src.mime_type || src.mimeType).trim().toLowerCase()
        : 'image/jpeg';
    const sourceKind =
      typeof src.source === 'string' && src.source.trim() ? src.source.trim() : 'upload';
    const width = Number.isFinite(Number(src.width)) ? Math.max(1, Math.round(Number(src.width))) : 0;
    const height = Number.isFinite(Number(src.height)) ? Math.max(1, Math.round(Number(src.height))) : 0;

    const reqBody = {
      source: sourceKind,
      mime_type: mimeType,
      data_b64: cleanB64,
    };
    if (width > 0) reqBody.width = width;
    if (height > 0) reqBody.height = height;
    const effClientId = src.client_id || src.clientId || this.clientId;
    if (effClientId) reqBody.client_id = effClientId;

    const res = await this._fetchAgentJson(
      '/api/attachments/stage',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(reqBody),
      },
      25000,
    );
    if (res.ok && typeof res.attachment_id === 'string' && res.attachment_id.trim()) {
      if (src.autoQueue !== false) {
        const nextList = this.getPendingAttachments();
        if (nextList.length < 6) {
          nextList.push({
            attachment_id: res.attachment_id.trim(),
            mime_type: mimeType,
            source: sourceKind,
            width,
            height,
            previewDataUrl:
              typeof src.previewDataUrl === 'string' && src.previewDataUrl
                ? src.previewDataUrl
                : `data:${mimeType};base64,${cleanB64}`,
          });
          this.setPendingAttachments(nextList);
        }
      }
    }
    return res;
  }

  _rememberL3(id) {
    if (!id) return;
    this._seenL3.add(id);
    if (this._seenL3.size > 256) this._seenL3.delete(this._seenL3.values().next().value);
  }

  _clearProactiveUI(id) {
    if (!id) return;
    if (this._pendingProactiveReplyToId === id) this._pendingProactiveReplyToId = null;
    if (this.clearActiveProactiveUtterance(id) && !this._activeTurnContext) {
      this._clearSubtitleFadeTimer();
      this._hideSubtitle();
    }
    try { this.onProactiveCancel?.(id); } catch {}
  }

  _cancelL3(id = null) {
    if (!id || id === this._mutedL3Preview?.id) this._mutedL3Preview = null;
    const draft = this._l3Prefetch;
    if (draft && (!id || draft.id === id)) this._dropL3Prefetch({ revoked: true });
    const stream = this._activeProactiveStream;
    if (stream && (!id || stream.id === id)) this._dropProactiveStream({ abortPlayback: true });
    const active = this._activeProactiveUtterance;
    if (active && (id ? active.utterance_id === id : active.screen_mode === 'L3' || active.phase === 'stream_start')) {
      this._clearProactiveUI(active.utterance_id);
    }
  }

  _l3Current(packet) {
    return this._screenMode === 'L3' &&
      (!packet.screen_mode || packet.screen_mode === this._screenMode) &&
      (!packet.model_profile || packet.model_profile === this._modelProfile) &&
      (packet.expires_at == null || (Number.isFinite(packet.expires_at) && packet.expires_at > this._nowSec())) &&
      !this._activeTurnContext && !this._hasActiveStreamOrPendingL2;
  }

  // Called on the audio bus edge and heartbeat, never on HTTP completion.
  proactivePlaybackInfo(playback_state) {
    const stream = this._activeProactiveStream;
    if (!stream?.bound || !stream.shouldSpeak || stream.turnId !== this.turnId) return null;
    return {
      observation_id: stream.observationId, utterance_id: stream.id, lease_epoch: stream.leaseEpoch,
      segment_index: Math.max(0, stream.playingIdx), playback_state,
      playback_ms: Math.round((globalThis.performance?.now?.() ?? Date.now()) - stream.receivedAt),
    };
  }

  _reportProactivePlayback(state) {
    const info = this.proactivePlaybackInfo(state);
    if (info) {
      try { this.onProactivePlayback?.(info); } catch {}
    }
  }

  _dropL3Prefetch({ revoked = false } = {}) {
    const draft = this._l3Prefetch;
    if (!draft) return;
    // A local interruption can beat both the server cancellation and the
    // first committed segment. Re-enabling L3 must not revive that segment.
    if (revoked && draft.observationId) this._rememberL3(draft.id);
    this._l3Prefetch = null;
    safeClearTimeout(draft.timer);
    draft.ctrl.abort();
  }

  _l3LeaseValid(epoch) {
    const lease = this._audioLease;
    return this._screenMode === 'L3' && this.clientId && lease?.owner_client_id === this.clientId &&
      epoch > 0 && epoch === lease.lease_epoch && this._nowSec() < lease.lease_expires_at &&
      !this._awaitingOwnLeaseEpoch && !this._globalMuted && this._petFocusMode === 'normal';
  }

  _prefetchL3Segment(packet) {
    const id = packet.utterance_id;
    const epoch = Number(packet.lease_epoch);
    if (!id || this._l3Prefetch?.id === id || this.state !== 'idle' || this._activeTurnContext ||
        this._hasActiveStreamOrPendingL2 || !this.audioBus?.synthesizeWav ||
        !this.audioBus.playDecodedBuffer || this._audioLease?.owner_client_id !== this.clientId ||
        epoch !== this._audioLease?.lease_epoch) return;
    // A Japanese line can be complete while its Chinese subtitle is still
    // streaming. Only the owner may prepare that voice, never display it.
    const partialZh = packet.partial_zh === true;
    const raw = packet.segments?.[0];
    if (partialZh && (
      packet.phase !== 'prefetch' || packet.source !== 'screen_proactive' ||
      packet.screen_mode !== 'L3' || packet.model_profile !== this._modelProfile ||
      !packet.observation_id || packet.segment_index !== 0 ||
      !Number.isFinite(packet.expires_at) || !Number.isFinite(packet.lease_expires_at) ||
      this._voiceLangMode === 'zh' || raw?.lang !== 'ja' || raw.zh !== '' ||
      typeof raw.ja !== 'string' || !hasPronounceableChar(raw.ja)
    )) return;
    // Activity can extend an existing lease on the hub without an SSE handoff.
    // Accept its updated deadline only for this same owner and epoch.
    if (Number.isFinite(packet.lease_expires_at)) {
      if (packet.lease_expires_at <= this._nowSec()) return;
      this._audioLease.lease_expires_at = Math.max(packet.lease_expires_at, this._audioLease.lease_expires_at);
    }
    if (!this._l3LeaseValid(epoch)) return;
    const segment = normalizeSegmentRecord(raw);
    const speech = resolveSegmentSpeech(segment, this._voiceLangMode);
    // Qwen can start Chinese playback from a short PCM chunk. Waiting for a
    // whole WAV would delay that path.
    if (!speech.text || speech.lang !== 'ja') return;
    this._dropL3Prefetch({ revoked: true });
    const ctrl = makeAbortController();
    const draft = {
      id, epoch, ctrl, model: this._modelProfile, mode: this._voiceLangMode,
      observationId: packet.observation_id, partialZh,
      deadline: Math.min(this._audioLease.lease_expires_at, packet.expires_at ?? Infinity),
    };
    this._l3Prefetch = draft;
    draft.timer = safeSetTimeout(() => {
      if (this._l3Prefetch === draft) this._dropL3Prefetch();
    }, Math.min(12000, (draft.deadline - this._nowSec()) * 1000));
    // Long lines showed inconsistent time to first PCM under load. Keep
    // cancellation routing only and synthesize once on the normal stream.
    if (partialZh && Array.from(speech.text).length > L3_PREVIEW_MAX_JA_CHARS) return;
    const req = this._buildTtsRequest(speech, segment);
    if (req.payload.client_id !== this.clientId || req.payload.lease_epoch !== epoch) return;
    draft.req = req;
    draft.segment = segment;
    // Never acquire or renew a lease speculatively. The server validates
    // client_id/lease_epoch on this one local request, and no audio is queued.
    if (partialZh && this.audioBus.prepareL3Stream) {
      draft.response = this.audioBus.prepareL3Stream(req.payload, req.dynamicsCtx, ctrl.signal);
    } else {
      draft.promise = settle(Promise.resolve().then(() =>
        ctrl.signal.aborted ? null : this.audioBus.synthesizeWav(req.payload, {
          signal: ctrl.signal, isDialogue: true, preferBinaryWav: true,
          skipReplayWav: true, ...req.dynamicsCtx, audioDynamics: req.dynamicsCtx,
        })));
    }
  }

  _closeProactiveQueue(stream) {
    safeClearTimeout(stream.timer);
    stream.timer = null;
    stream.done = true;
    if (stream.prefetchEntries && typeof stream.prefetchEntries.values === 'function') {
      for (const entry of stream.prefetchEntries.values()) {
        if (entry && typeof entry.detach === 'function') {
          try {
            entry.detach();
          } catch {}
        }
        if (entry && entry.abortCtrl) {
          try {
            entry.abortCtrl.abort();
          } catch {}
        }
      }
      stream.prefetchEntries.clear();
    }
    const wakeFn = stream.wake;
    stream.wake = null;
    if (typeof wakeFn === 'function') {
      try {
        wakeFn();
      } catch {}
    }
  }

  _finishAudibleL3Segment(packet) {
    const stream = this._activeProactiveStream;
    if (!stream?.bound || !stream.observationId || stream.id !== packet.utterance_id ||
        stream.observationId !== packet.observation_id || packet.screen_mode !== 'L3' ||
        stream.leaseEpoch !== packet.lease_epoch || !stream.speakAllowed() ||
        stream.playingIdx < 0 || stream.pipeline.audioStartedIndex !== stream.playingIdx) return false;
    // Keep the current audio and its lease/expiry guards. Never start an old-window tail.
    const keep = stream.playingIdx + 1;
    stream.queue.length = keep;
    stream.plans.length = keep;
    if (this._activeProactiveUtterance?.utterance_id === stream.id) {
      this._activeProactiveUtterance.segments = stream.queue.map(seg => ({ ...seg }));
    }
    this.segmentCount = keep;
    stream.finishing = true;
    this._closeProactiveQueue(stream);
    return true;
  }

  _dropProactiveStream({ abortPlayback = false } = {}) {
    const stream = this._activeProactiveStream;
    if (!stream) return;
    if (abortPlayback) this._reportProactivePlayback('cancelled');
    this._activeProactiveStream = null;
    if (abortPlayback || stream.finishing) this._clearProactiveUI(stream.id);
    safeClearTimeout(stream.expiryTimer);
    this._closeProactiveQueue(stream);
    if (abortPlayback) {
      if (stream.ctrl) {
        try {
          stream.ctrl.abort();
        } catch {}
      }
      if (this.turnId === stream.turnId) {
        this._localTurnLeaseLost = true;
        this._finalizeActiveContinuation();
        if (this.audioBus && typeof this.audioBus.stop === 'function') {
          this.audioBus.stop({ resetEngine: true });
        }
        if (this.state === 'speaking') {
          this.state = 'idle';
          this.segmentIndex = -1;
          this.segmentCount = 0;
          this._emitState();
        }
      }
    }
  }

  _planStreamingProactiveSegment(seg, idx, total) {
    if (this.director && typeof this.director.planSegment === 'function') {
      return this.director.planSegment(seg, {
        segmentIndex: idx,
        segmentCount: total,
        exprOnly: false,
        commit: true,
      });
    }
    if (this.director && typeof this.director.planTurn === 'function') {
      const planned = this.director.planTurn([seg], { exprOnly: false });
      return planned && planned[0] ? planned[0] : null;
    }
    return null;
  }

  _handleProactiveStreamAppend(payload) {
    const stream = this._activeProactiveStream;
    if (!stream || stream.done) return;
    const uid =
      typeof payload?.utterance_id === 'string' && payload.utterance_id.trim()
        ? payload.utterance_id.trim()
        : '';
    if (!uid || uid !== stream.id || this.turnId !== stream.turnId) return;
    if (payload.segment_index !== stream.queue.length ||
        (stream.observationId && payload.observation_id !== stream.observationId) ||
        (payload.lease_epoch != null && Number(payload.lease_epoch) !== stream.leaseEpoch) ||
        (stream.shouldSpeak && (payload.should_speak === false ||
          payload.audio_target_client_id !== this.clientId))) return;
    if (
      !this._l3Current(payload) ||
      !stream.current() ||
      (stream.shouldSpeak && !stream.speakAllowed())
    ) {
      this._dropProactiveStream({ abortPlayback: true });
      return;
    }

    const incoming = Array.isArray(payload.segments)
      ? payload.segments.map((s) => normalizeSegmentRecord(s)).filter((s) => s.zh || s.ja)
      : [];
    if (incoming.length === 0) return;

    const startIdx = stream.queue.length;
    for (let i = 0; i < incoming.length; i += 1) {
      const seg = incoming[i];
      const idx = stream.queue.length;
      stream.queue.push(seg);
      stream.plans.push(this._planStreamingProactiveSegment(seg, idx, stream.queue.length));
    }
    for (let j = 0; j < stream.plans.length; j += 1) {
      if (stream.plans[j]) {
        stream.plans[j].segmentCount = stream.queue.length;
      }
    }
    this.segmentCount = stream.queue.length;
    if (
      this._activeProactiveUtterance &&
      this._activeProactiveUtterance.utterance_id === stream.id
    ) {
      this._activeProactiveUtterance = {
        ...this._activeProactiveUtterance,
        segments: stream.queue.map((s) => ({ ...s })),
      };
    }

    if (
      stream.playingIdx >= 0 &&
      startIdx > stream.playingIdx &&
      stream.speakAllowed() &&
      typeof stream.startPrefetchIfReady === 'function'
    ) {
      stream.startPrefetchIfReady(stream.playingIdx + 1);
    }

    const wakeFn = stream.wake;
    stream.wake = null;
    if (typeof wakeFn === 'function') {
      try {
        wakeFn();
      } catch {}
    }
  }

  _handleProactiveStreamDone(payload) {
    const stream = this._activeProactiveStream;
    if (!stream) return;
    const uid =
      typeof payload?.utterance_id === 'string' && payload.utterance_id.trim()
        ? payload.utterance_id.trim()
        : '';
    if (!uid || uid !== stream.id ||
        (stream.observationId && payload.observation_id !== stream.observationId)) return;
    safeClearTimeout(stream.timer);
    stream.timer = null;
    stream.done = true;
    const wakeFn = stream.wake;
    stream.wake = null;
    if (typeof wakeFn === 'function') {
      try {
        wakeFn();
      } catch {}
    }
  }

  async _playStreamingProactiveUtterance(payload, { shouldSpeak = true } = {}) {
    const normSegments = Array.isArray(payload?.segments)
      ? payload.segments.map((s) => normalizeSegmentRecord(s)).filter((s) => s.zh || s.ja)
      : [];
    if (normSegments.length === 0) {
      return { ok: true, segments: [] };
    }

    const bound = Boolean(payload.source || payload.observation_id || payload.screen_mode || shouldSpeak);
    const startModel = this._modelProfile;
    const draft = this._l3Prefetch;
    const useDraft = shouldSpeak && draft?.req && draft.id === payload.utterance_id &&
      draft.observationId === payload.observation_id && draft.epoch === Number(payload.lease_epoch) &&
      draft.model === startModel && draft.mode === this._voiceLangMode && draft.deadline > this._nowSec() &&
      (draft.partialZh
        ? payload.phase === 'stream_start' && normSegments[0].zh.trim() &&
          sameSpeechFields({ ...normSegments[0], zh: '' }, draft.segment)
        : sameSpeechFields(normSegments[0], draft.segment));
    if (!useDraft) this._dropL3Prefetch();
    this._dropProactiveStream({ abortPlayback: true });

    const myTurnId = ++this.turnId;
    if (this._turnAbortCtrl) {
      try {
        this._turnAbortCtrl.abort();
      } catch {}
      this._turnAbortCtrl = null;
    }
    this._abortTransitionSlot();
    this._cancelActiveStreamReader();
    this._abortActivePrefetch();
    const prevContinuationPromise = this._finalizeActiveContinuation();

    const ctrl = makeAbortController();
    this._turnAbortCtrl = ctrl;
    const { signal } = ctrl;
    const current = () => this._l3Current(payload) &&
      (!bound || this._modelProfile === startModel) &&
      (!bound || !shouldSpeak || this._l3LeaseValid(Number(payload.lease_epoch)));
    const isStale = () => myTurnId !== this.turnId || signal.aborted || !current();
    const speakAllowed = () =>
      Boolean(
        shouldSpeak &&
        !isStale() &&
        !this._globalMuted &&
        !(this.clientKind === 'pet' && this._petFocusMode === 'silent_bubble') &&
        this._screenMode !== 'L0' &&
        !this._localTurnLeaseLost,
      );

    this._localTurnLeaseLost = false;
    this.state = speakAllowed() ? 'speaking' : 'idle';
    this.fallback = false;
    this.lastError = null;
    this.segmentCount = normSegments.length;
    this._emitState();

    if (this.director && typeof this.director.resetTurnState === 'function') {
      this.director.resetTurnState({ keepCooldown: true });
    }
    const queue = normSegments.slice();
    const plans = queue.map((seg, idx) =>
      this._planStreamingProactiveSegment(seg, idx, queue.length),
    );
    const syncMotionToAudio = Boolean(this.audioBus && this.audioBus.supportsAudioStartSync);

    const pipeline = new SegmentPlaybackPipeline(this, {
      turnId: myTurnId,
      signal,
      isStale,
      canSpeak: speakAllowed,
      ephemeralAudio: true,
      syncMotionToAudio,
      onAudioWarning: (err) => {
        if (isAudioLeaseStaleError(err)) {
          this._localTurnLeaseLost = true;
        }
      },
      getSegmentCount: () => queue.length,
    });

    const utteranceId =
      typeof payload?.utterance_id === 'string' && payload.utterance_id.trim()
        ? payload.utterance_id.trim()
        : '';
    const explicitLeaseEpoch = Number(payload?.lease_epoch);
    const fallbackLeaseEpoch =
      this.clientId && this._audioLease?.owner_client_id === this.clientId
        ? Number(this._audioLease.lease_epoch) || 0
        : 0;
    const leaseEpoch =
      Number.isFinite(explicitLeaseEpoch) && explicitLeaseEpoch > 0
        ? explicitLeaseEpoch
        : fallbackLeaseEpoch;

    const stream = {
      id: utteranceId,
      turnId: myTurnId,
      queue,
      plans,
      bound, current, observationId: payload.observation_id,
      receivedAt: globalThis.performance?.now?.() ?? Date.now(),
      done: payload.phase !== 'stream_start',
      prefetchEntries: new Map(),
      wake: null,
      shouldSpeak: Boolean(shouldSpeak),
      leaseEpoch,
      timer: null,
      pipeline,
      speakAllowed,
      ctrl,
      playingIdx: -1,
      startPrefetchIfReady: null,
    };

    const startStreamPrefetchIfReady = (nextIdx) => {
      if (
        isStale() ||
        this._activeProactiveStream !== stream ||
        !speakAllowed() ||
        nextIdx < 0 ||
        nextIdx >= queue.length ||
        stream.prefetchEntries.has(nextIdx)
      ) {
        return;
      }
      if (
        !this.audioBus ||
        typeof this.audioBus.synthesizeWav !== 'function' ||
        typeof this.audioBus.playDecodedBuffer !== 'function'
      ) {
        return;
      }
      const nextSeg = queue[nextIdx];
      const nextPlan = plans[nextIdx] || null;
      if (syncMotionToAudio && nextPlan) {
        this._preloadStagePlan(nextPlan);
      }
      const entry = pipeline.createPrefetchEntry({
        idx: nextIdx,
        seg: nextSeg,
        plan: nextPlan,
        leaseReason: 'proactive_stream_prefetch',
      });
      stream.prefetchEntries.set(nextIdx, entry);
    };
    stream.startPrefetchIfReady = startStreamPrefetchIfReady;

    this._activeProactiveStream = stream;

    // A lease can be extended by an activity snapshot without changing epoch.
    const checkExpiry = () => {
      if (this._activeProactiveStream !== stream) return;
      if (!current()) {
        this._cancelL3(stream.id);
        return;
      }
      const deadline = Math.min(payload.expires_at ?? Infinity,
        shouldSpeak ? this._audioLease?.lease_expires_at ?? 0 : Infinity);
      if (Number.isFinite(deadline)) {
        stream.expiryTimer = safeSetTimeout(checkExpiry, Math.max(1, Math.ceil((deadline - this._nowSec()) * 1000)));
      }
    };
    if (bound) checkExpiry();

    if (!stream.done && this.proactiveStreamDoneTimeoutMs > 0) {
      stream.timer = safeSetTimeout(() => {
        stream.timer = null;
        if (stream.done) return;
        stream.done = true;
        const wakeFn = stream.wake;
        stream.wake = null;
        if (typeof wakeFn === 'function') {
          try {
            wakeFn();
          } catch {}
        }
      }, this.proactiveStreamDoneTimeoutMs);
    }

    const wakeOnAbort = () => {
      const wakeFn = stream.wake;
      stream.wake = null;
      if (typeof wakeFn === 'function') {
        try {
          wakeFn();
        } catch {}
      }
    };
    if (signal) {
      if (signal.aborted) {
        wakeOnAbort();
      } else {
        signal.addEventListener('abort', wakeOnAbort, { once: true });
      }
    }

    try {
      await prevContinuationPromise;
      if (isStale()) return { ok: false, aborted: true };

      let prevSegEndedAtMs = Date.now();
      let prevSegPlayed = false;

      for (let i = 0; ; i += 1) {
        while (i >= queue.length && !stream.done && !isStale()) {
          stream.playingIdx = -1;
          await new Promise((resolve) => {
            stream.wake = resolve;
          });
        }
        if (isStale()) return { ok: false, aborted: true };
        if (i >= queue.length) break;

        const segI = queue[i];
        const planI = plans[i] || null;
        stream.playingIdx = i;

        const pausePromise =
          i > 0
            ? (!speakAllowed()
                ? abortableDelay(Math.min(1200, this.ttsErrorHoldMs), signal)
                : (prevSegPlayed
                    ? pipeline.waitInterSegmentPause(
                        mergeSegmentPauseContext(queue[i - 1], plans[i - 1]),
                        mergeSegmentPauseContext(segI, planI),
                        { elapsedMs: Math.max(0, Date.now() - prevSegEndedAtMs) },
                      )
                    : Promise.resolve(true)))
            : Promise.resolve(true);

        let resI = null;
        let preparedStream = null;
        if (i === 0 && useDraft && this._l3Prefetch === draft) {
          const req = this._buildTtsRequest(resolveSegmentSpeech(segI, this._voiceLangMode), segI, planI, {
            seedOverride: draft.req.payload.seed,
          });
          if (draft.deadline > this._nowSec() && sameSpeechFields(req.payload, draft.req.payload) &&
              sameSpeechFields(req.dynamicsCtx, draft.req.dynamicsCtx)) {
            if (draft.response) {
              preparedStream = draft;
            } else {
              stream.prefetchEntries.set(0, {
                speech: resolveSegmentSpeech(draft.segment, draft.mode), promise: draft.promise,
                abortCtrl: draft.ctrl,
              });
            }
          } else this._dropL3Prefetch();
        }
        const prefEntry = stream.prefetchEntries.get(i) || null;
        if (prefEntry) {
          stream.prefetchEntries.delete(i);
          const [prefResult, pauseOk] = await Promise.all([prefEntry.promise, pausePromise]);
          if (!pauseOk || isStale()) return { ok: false, aborted: true };
          if (i === 0 && useDraft) {
            if (this._l3Prefetch !== draft) return { ok: false, aborted: true };
            this._dropL3Prefetch();
            if (isAudioLeaseStaleError(prefResult?.error)) return { ok: false, aborted: true };
          }

          const liveSpeechI = resolveSegmentSpeech(segI, this._voiceLangMode);
          const speechMatches = Boolean(
            prefEntry.speech &&
            prefEntry.speech.lang === liveSpeechI.lang &&
            prefEntry.speech.text === liveSpeechI.text,
          );
          const val = prefResult && prefResult.ok ? prefResult.value : null;
          const hasPlayableAudio = Boolean(
            speakAllowed() &&
            speechMatches &&
            val &&
            (val.audioBuffer || val.pcmInfo || val.lipSyncPcmInfo) &&
            this.audioBus &&
            typeof this.audioBus.playDecodedBuffer === 'function',
          );
          if (hasPlayableAudio) {
            startStreamPrefetchIfReady(i + 1);
            resI = await pipeline.playDecodedSegment({
              seg: segI,
              plan: planI,
              segmentIndex: i,
              prefResult,
              liveSpeech: liveSpeechI,
              deferPresentation: true,
              retryBeforeStart: true,
              holdOnError: false,
            });
          }
        } else {
          const pauseOk = await pausePromise;
          if (!pauseOk || isStale()) return { ok: false, aborted: true };
        }

        if (!resI) {
          if (preparedStream) {
            if (this._l3Prefetch !== preparedStream) return { ok: false, aborted: true };
            // Transfer the single in-flight request to the normal stream abort path.
            safeClearTimeout(preparedStream.timer);
            this._l3Prefetch = null;
          }
          resI = await pipeline.playStreamSegment({
            preparedStream,
            seg: segI,
            plan: planI,
            segmentIndex: i,
            deferPresentation: true,
            emitSegmentStart: true,
            emitState: true,
            trackActiveSegment: true,
            anticipationDuringWait: i === 0,
            clearAnticipationOnAudioStart: true,
            afterStreamHook: () => startStreamPrefetchIfReady(i + 1),
            waitEnd: true,
            holdOnError: false,
            leaseReason: `proactive_stream_seg_${i}`,
          }).finally(() => preparedStream?.ctrl.abort());
        }

        if (resI.aborted || isStale()) return { ok: false, aborted: true };
        if (!resI.ok && shouldSpeak) this._reportProactivePlayback('failed');
        prevSegEndedAtMs = Date.now();
        prevSegPlayed = Boolean(resI.ok);

        if (i + 1 < queue.length && !stream.prefetchEntries.has(i + 1)) {
          startStreamPrefetchIfReady(i + 1);
        }
      }

      if (isStale()) return { ok: false, aborted: true };
      if (this._activeProactiveStream === stream) {
        this._dropProactiveStream();
      }
      const outgoing = this.currentEmotion || 'neutral';
      this.state = 'idle';
      this.currentEmotion = 'neutral';
      this.segmentIndex = -1;
      this.segmentCount = 0;
      await Promise.resolve(
        this._settleStageToNeutral({ prevEmotion: outgoing, immediate: false }),
      ).catch(() => {});
      if (isStale()) return { ok: false, aborted: true };
      this._emitState();
      this._scheduleSubtitleFade(myTurnId);
      return { ok: true, segments: queue.slice() };
    } finally {
      if (signal) {
        signal.removeEventListener('abort', wakeOnAbort);
      }
      safeClearTimeout(stream.timer);
      stream.timer = null;
      if (this._activeProactiveStream === stream) {
        this._dropProactiveStream({ abortPlayback: true });
      }
      if (this.turnId === myTurnId) {
        if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
          this.stage.setAnticipationActive(false);
        }
        await this._finalizeActiveContinuation();
      }
      if (this._turnAbortCtrl === ctrl) {
        this._turnAbortCtrl = null;
      }
      if (this.turnId === myTurnId && this.state === 'speaking') {
        this.state = 'idle';
        this._emitState();
      }
    }
  }

  async _playAuxiliarySegments(
    rawSegments,
    {
      shouldSpeak = true,
      l3Draft = null,
      commitHistory = false,
      userText = '',
      meta = null,
    } = {},
  ) {
    const normSegments = Array.isArray(rawSegments)
      ? rawSegments.map((s) => normalizeSegmentRecord(s)).filter((s) => s.zh || s.ja)
      : [];
    if (normSegments.length === 0) {
      return { ok: true, segments: [] };
    }

    if (!l3Draft?.req || !sameSpeechFields(normSegments[0], l3Draft.segment)) {
      this._dropL3Prefetch();
      l3Draft = null;
    }
    const myTurnId = ++this.turnId;
    if (this._turnAbortCtrl) {
      try {
        this._turnAbortCtrl.abort();
      } catch {}
      this._turnAbortCtrl = null;
    }
    this._abortTransitionSlot();
    this._cancelActiveStreamReader();
    this._abortActivePrefetch();
    await this._finalizeActiveContinuation();
    if (myTurnId !== this.turnId) return { ok: false, aborted: true };

    const ctrl = makeAbortController();
    this._turnAbortCtrl = ctrl;
    const { signal } = ctrl;
    const isStale = () => myTurnId !== this.turnId || signal.aborted;
    const speakAllowed = () =>
      Boolean(
        shouldSpeak &&
        !isStale() &&
        !this._globalMuted &&
        !(this.clientKind === 'pet' && this._petFocusMode === 'silent_bubble') &&
        !this._localTurnLeaseLost,
      );

    this._localTurnLeaseLost = false;
    this.state = speakAllowed() ? 'speaking' : 'idle';
    this.fallback = false;
    this.lastError = null;
    this.segmentCount = normSegments.length;
    this._emitState();

    const planned = this.director.planTurn(normSegments, { exprOnly: false });
    if (commitHistory && userText) {
      const turnRecord = this._appendLocalHistory({
        user: userText,
        segments: normSegments,
        citations: meta?.citations || [],
        toolTraces: meta?.tool_traces || [],
        fallback: false,
        provider: meta?.provider || null,
        model: meta?.model || null,
        latencyMs: meta?.latency_ms ?? null,
      });
      if (typeof this.onTurnReply === 'function') {
        this.onTurnReply(turnRecord);
      }
    }

    const pipeline = new SegmentPlaybackPipeline(this, {
      turnId: myTurnId,
      signal,
      isStale,
      canSpeak: speakAllowed,
      syncMotionToAudio: Boolean(this.audioBus && this.audioBus.supportsAudioStartSync),
      onAudioWarning: (err) => {
        if (isAudioLeaseStaleError(err)) {
          this._localTurnLeaseLost = true;
        }
      },
      getSegmentCount: () => normSegments.length,
    });

    try {
      for (let i = 0; i < normSegments.length; i += 1) {
        if (isStale()) return { ok: false, aborted: true };
        let resI;
        if (i === 0 && l3Draft) {
          const prefResult = await l3Draft.promise;
          if (isStale() || this._l3Prefetch !== l3Draft) return { ok: false, aborted: true };
          const speech = resolveSegmentSpeech(normSegments[0], this._voiceLangMode);
          const req = this._buildTtsRequest(speech, normSegments[0], planned[0], {
            seedOverride: l3Draft.req.payload.seed,
          });
          this._dropL3Prefetch();
          if (speakAllowed() && this._l3LeaseValid(l3Draft.epoch) &&
              prefResult.ok && prefResult.value?.audioBuffer &&
              sameSpeechFields(req.payload, l3Draft.req.payload) &&
              sameSpeechFields(req.dynamicsCtx, l3Draft.req.dynamicsCtx)) {
            resI = await pipeline.playDecodedSegment({
              seg: normSegments[0], plan: planned[0], segmentIndex: 0,
              prefResult, liveSpeech: speech, deferPresentation: true, holdOnError: false,
            });
          }
        }
        if (!resI) resI = await pipeline.playStreamSegment({
          seg: normSegments[i],
          plan: planned[i],
          segmentIndex: i,
          deferPresentation: true,
          emitSegmentStart: true,
          emitState: true,
          trackActiveSegment: true,
          anticipationDuringWait: true,
          clearAnticipationOnAudioStart: true,
          waitEnd: true,
          holdOnError: false,
          leaseReason: `auxiliary_seg_${i}`,
        });
        if (resI.aborted || isStale()) return { ok: false, aborted: true };
        if (normSegments.length > 1 && i + 1 < normSegments.length) {
          if (!speakAllowed()) {
            await abortableDelay(Math.min(1200, this.ttsErrorHoldMs), signal);
          } else if (resI.ok) {
            const pauseOk = await pipeline.waitInterSegmentPause(
              mergeSegmentPauseContext(normSegments[i], planned[i]),
              mergeSegmentPauseContext(normSegments[i + 1], planned[i + 1]),
            );
            if (!pauseOk || isStale()) return { ok: false, aborted: true };
          }
        }
      }

      if (isStale()) return { ok: false, aborted: true };
      const outgoing = this.currentEmotion || 'neutral';
      this.state = 'idle';
      this.currentEmotion = 'neutral';
      this.segmentIndex = -1;
      this.segmentCount = 0;
      await Promise.resolve(
        this._settleStageToNeutral({ prevEmotion: outgoing, immediate: false }),
      ).catch(() => {});
      if (isStale()) return { ok: false, aborted: true };
      this._emitState();
      this._scheduleSubtitleFade(myTurnId);
      return { ok: true, segments: normSegments };
    } finally {
      if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
        this.stage.setAnticipationActive(false);
      }
      await this._finalizeActiveContinuation();
      if (this._turnAbortCtrl === ctrl) {
        this._turnAbortCtrl = null;
      }
      if (this.turnId === myTurnId && this.state === 'speaking') {
        this.state = 'idle';
        this._emitState();
      }
    }
  }

  async _readNdjsonBody(body, onEvent, { isStale = () => false, trackActiveReader = false } = {}) {
    const reader = body.getReader();
    if (trackActiveReader) {
      this._activeStreamReader = reader;
    }
    const decoder = createUtf8ChunkDecoder();
    let carry = '';
    try {
      while (!isStale()) {
        const { value, done } = await reader.read();
        if (done || isStale()) break;
        let chunkText = '';
        if (typeof value === 'string') {
          chunkText = value;
        } else if (value instanceof Uint8Array || ArrayBuffer.isView(value)) {
          const bytes =
            value instanceof Uint8Array
              ? value
              : new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
          chunkText = decoder.decode(bytes);
        }
        if (chunkText) {
          const parsed = parseNdjsonStreamChunk(carry, chunkText);
          carry = parsed.carry;
          for (let i = 0; i < parsed.events.length; i += 1) {
            onEvent(parsed.events[i]);
          }
        }
      }
      if (!isStale()) {
        const finalText = carry + decoder.flush();
        if (finalText.trim()) {
          const parsed = parseNdjsonStreamChunk(finalText, '\n');
          for (let i = 0; i < parsed.events.length; i += 1) {
            onEvent(parsed.events[i]);
          }
        }
      }
    } finally {
      if (trackActiveReader && this._activeStreamReader === reader) {
        this._activeStreamReader = null;
      }
    }
  }

  async submitToolConfirmation(confirmId, decision = 'approve') {
    const cleanId =
      typeof confirmId === 'string' && confirmId.trim()
        ? confirmId.trim()
        : (this._pendingL2Confirm?.confirm_id || '');
    if (!cleanId) {
      return { ok: false, error_code: 'MISSING_CONFIRM_ID', error: '缺少待确认的操作 ID' };
    }
    const cleanDecision =
      typeof decision === 'string' && decision.trim().toLowerCase() === 'reject'
        ? 'reject'
        : 'approve';

    const reqBody = {
      confirm_id: cleanId,
      decision: cleanDecision,
    };
    if (this.clientId) {
      reqBody.client_id = this.clientId;
    }

    let fetchFn;
    try {
      fetchFn = this._getFetch();
    } catch (err) {
      return {
        ok: false,
        error_code: 'FETCH_UNAVAILABLE',
        error: err instanceof Error ? err.message : String(err),
      };
    }

    try {
      const resp = await fetchFn('/api/tools/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(reqBody),
      });
      const rawCt =
        resp.headers && typeof resp.headers.get === 'function'
          ? String(resp.headers.get('content-type') || '').toLowerCase()
          : '';
      const isStream =
        Boolean(resp.body && typeof resp.body.getReader === 'function') &&
        rawCt.includes('ndjson');

      let data = null;
      if (isStream) {
        const collectedSegs = [];
        let lastDone = null;
        await this._readNdjsonBody(resp.body, (ev) => {
          if (ev.type === 'segment' && ev.segment) collectedSegs.push(ev.segment);
          else if (ev.type === 'done') lastDone = ev;
        });
        data = {
          ...(lastDone || {}),
          ok: resp.ok && (!lastDone || lastDone.ok !== false),
          confirm_id: cleanId,
          segments:
            collectedSegs.length > 0
              ? collectedSegs
              : (Array.isArray(lastDone?.segments) ? lastDone.segments : []),
        };
      } else {
        data = await resp.json().catch(() => ({}));
      }

      if (!resp.ok || (data && data.ok === false)) {
        return {
          ...(data && typeof data === 'object' ? data : {}),
          ok: false,
          status: resp.status,
          error_code: (data && data.error_code) || `HTTP_${resp.status}`,
          error: (data && data.error) || `HTTP ${resp.status}`,
        };
      }

      const savedUserText =
        (typeof data.user_message === 'string' && data.user_message.trim()) ||
        this._lastL2UserText ||
        '';
      this._pendingL2Confirm = null;
      this._lastL2UserText = '';
      this._hasActiveStreamOrPendingL2 = false;
      this._updateLeaseFromTurnPacket(data);

      if (typeof this.onL2ConfirmResolved === 'function') {
        try {
          this.onL2ConfirmResolved({
            confirm_id: cleanId,
            decision: cleanDecision,
            status: data.status || (cleanDecision === 'approve' ? 'approved' : 'rejected'),
            idempotent_replay: Boolean(data.idempotent_replay),
          });
        } catch {}
      }

      if (data.idempotent_replay) {
        return { ...data, ok: true, idempotent_replay: true };
      }

      if (Array.isArray(data.citations)) {
        this._lastCitations = sanitizeCitationsList(data.citations);
      }
      if (Array.isArray(data.tool_traces)) {
        this._lastToolTraces = data.tool_traces.slice(0, 12);
      }
      if (data.costume_action && typeof data.costume_action === 'object' && typeof this.onCostumeAction === 'function') {
        try {
          Promise.resolve(
            this.onCostumeAction(data.costume_action, { fromAiTurn: true, turnId: this.turnId }),
          ).catch(() => {});
        } catch {}
      }

      if (Array.isArray(data.segments) && data.segments.length > 0) {
        await this._playAuxiliarySegments(data.segments, {
          shouldSpeak: this._canSpeakForLocalTurn(),
          commitHistory: Boolean(savedUserText),
          userText: savedUserText,
          meta: data,
        });
      }
      return { ...data, ok: true };
    } catch (err) {
      return {
        ok: false,
        error_code: 'NETWORK_ERROR',
        error: err instanceof Error ? err.message : String(err),
      };
    }
  }

  async getTimersState() {
    const res = await this._fetchAgentJson('/api/timers', { method: 'GET', cache: 'no-store' }, 15000);
    if (res.ok) {
      this._timersState = {
        ...res,
        timers: Array.isArray(res.timers) ? res.timers : [],
        todos: Array.isArray(res.todos) ? res.todos : [],
        active_timers_count: Number.isFinite(Number(res.active_timers_count))
          ? Number(res.active_timers_count)
          : (Array.isArray(res.timers)
              ? res.timers.filter((t) => t && t.status === 'active').length
              : 0),
      };
      if (typeof this.onTimersChange === 'function') {
        try {
          this.onTimersChange({ ...this._timersState });
        } catch {}
      }
    }
    return res;
  }

  async createOrUpdateTimer(payload = {}) {
    const src = payload && typeof payload === 'object' ? { ...payload } : {};
    if (this.clientId && !src.client_id) {
      src.client_id = this.clientId;
    }
    if (src.duration_sec === undefined && (src.duration_s !== undefined || src.duration_seconds !== undefined)) {
      src.duration_sec = src.duration_s ?? src.duration_seconds;
    }
    const res = await this._fetchAgentJson(
      '/api/timers',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(src),
      },
      15000,
    );
    if (res.ok) {
      if (Array.isArray(res.timers) || Array.isArray(res.todos)) {
        this._timersState = {
          ...this._timersState,
          ...res,
          timers: Array.isArray(res.timers) ? res.timers : (this._timersState.timers || []),
          todos: Array.isArray(res.todos) ? res.todos : (this._timersState.todos || []),
        };
        if (typeof this.onTimersChange === 'function') {
          try {
            this.onTimersChange({ ...this._timersState });
          } catch {}
        }
      } else {
        await this.getTimersState();
      }
    }
    return res;
  }

  async deleteTimer({ timerId = null, todoId = null } = {}) {
    const params = [];
    if (typeof timerId === 'string' && timerId.trim()) {
      params.push(`timer_id=${encodeURIComponent(timerId.trim())}`);
    }
    if (typeof todoId === 'string' && todoId.trim()) {
      params.push(`todo_id=${encodeURIComponent(todoId.trim())}`);
    }
    if (params.length === 0) {
      return { ok: false, error_code: 'MISSING_ID', error: '未指定 timer_id 或 todo_id' };
    }
    const res = await this._fetchAgentJson(`/api/timers?${params.join('&')}`, { method: 'DELETE' }, 15000);
    if (res.ok) {
      await this.getTimersState();
    }
    return res;
  }

  _applySyncSnapshotFields(snap, { eventName = 'snapshot', isFromSelf = false } = {}) {
    if (!snap || typeof snap !== 'object') return;
    this._syncState = { ...(this._syncState || {}), ...snap };
    if (snap.audio_lease && typeof snap.audio_lease === 'object') {
      this.setAudioLease(snap.audio_lease);
    }
    if (typeof snap.global_muted === 'boolean') {
      this._globalMuted = snap.global_muted;
    }
    if (typeof snap.pet_focus_mode === 'string' && snap.pet_focus_mode.trim()) {
      this._petFocusMode = snap.pet_focus_mode.trim();
    }
    if (typeof snap.screen_mode === 'string' && snap.screen_mode.trim()) {
      this._screenMode = snap.screen_mode.trim();
    }
    if (!isFromSelf && typeof snap.voice_lang_mode === 'string') {
      const nextVoice = normalizeVoiceLangMode(snap.voice_lang_mode);
      if (nextVoice !== this._voiceLangMode) {
        this._voiceLangMode = nextVoice;
      }
    }
    if (!isFromSelf && typeof snap.model_profile === 'string') {
      const nextModel = normalizeModelProfile(snap.model_profile);
      if (nextModel && nextModel !== this._modelProfile) {
        this._modelProfile = nextModel;
      }
    }
    const draft = this._l3Prefetch;
    const muted = this._globalMuted || this._petFocusMode === 'silent_bubble';
    if (this._mutedL3Preview && (!muted || this._mutedL3Preview.model !== this._modelProfile)) {
      this._mutedL3Preview = null;
    }
    if (draft) {
      const revoked = !this._l3LeaseValid(draft.epoch) || this._modelProfile !== draft.model ||
        Boolean(snap.pending_l2_confirm);
      // Muting revokes audio. The hub can still commit a silent bubble for
      // this observation. Keep only its routing fields, never its text or PCM.
      if (muted && draft.partialZh && draft.model === this._modelProfile) {
        const { id, observationId, model, epoch, deadline } = draft;
        this._mutedL3Preview = { id, observationId, model, epoch, deadline };
      }
      if (revoked || this._voiceLangMode !== draft.mode) this._dropL3Prefetch({ revoked });
    }
    if (this._screenMode !== 'L3' || snap.pending_l2_confirm ||
        (this._activeProactiveStream?.bound && !this._activeProactiveStream.current()) ||
        (this._activeProactiveUtterance?.screen_mode === 'L3' &&
          !this._l3Current(this._activeProactiveUtterance))) {
      this._cancelL3();
    }
    const activePStream = this._activeProactiveStream;
    if (activePStream) {
      const lease = this._audioLease;
      const leaseInvalid = Boolean(
        activePStream.shouldSpeak &&
        this.clientId &&
        lease &&
        (
          (lease.owner_client_id && lease.owner_client_id !== this.clientId) ||
          (activePStream.leaseEpoch > 0 && Number(lease.lease_epoch) !== activePStream.leaseEpoch) ||
          (lease.lease_expires_at > 0 && this._nowSec() >= lease.lease_expires_at)
        ),
      );
      const voiceSilenced = Boolean(
        activePStream.shouldSpeak &&
        (this._globalMuted || (this.clientKind === 'pet' && this._petFocusMode === 'silent_bubble')),
      );
      if (
        voiceSilenced ||
        this._screenMode === 'L0' ||
        leaseInvalid
      ) {
        this._dropProactiveStream({ abortPlayback: true });
      }
    }
    if (Object.prototype.hasOwnProperty.call(snap, 'pending_l2_confirm')) {
      this._pendingL2Confirm = snap.pending_l2_confirm || null;
      this._hasActiveStreamOrPendingL2 = Boolean(this._pendingL2Confirm || this._activeTurnContext);
    }
    if (
      (this._globalMuted || (this.clientKind === 'pet' && this._petFocusMode === 'silent_bubble')) &&
      this.audioBus &&
      typeof this.audioBus.stop === 'function'
    ) {
      this._localTurnLeaseLost = true;
      this._abortTransitionSlot();
      this._abortActivePrefetch();
      this._finalizeActiveContinuation();
      this.audioBus.stop({ resetEngine: true });
    }
    if (typeof this.onSyncStateChange === 'function') {
      try {
        this.onSyncStateChange({ ...this._syncState }, { event: eventName, payload: snap, isFromSelf });
      } catch {}
    }
  }

  async getSyncState(opts = {}) {
    const safeOpts = opts && typeof opts === 'object' ? opts : {};
    if (safeOpts.cached === true && this._syncState) {
      return { ...this._syncState, ok: true };
    }
    const res = await this._fetchAgentJson('/api/sync/state', { method: 'GET', cache: 'no-store' }, 15000);
    if (res.ok) {
      this._applySyncSnapshotFields(res, { eventName: 'sync_fetch', isFromSelf: false });
    }
    return res;
  }

  async updateSyncState(patch = {}) {
    const bodyObj = patch && typeof patch === 'object' ? { ...patch } : {};
    if (this.clientId && !bodyObj.client_id) {
      bodyObj.client_id = this.clientId;
    }
    const res = await this._fetchAgentJson(
      '/api/sync/state',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(bodyObj),
      },
      15000,
    );
    if (res.ok) {
      this._applySyncSnapshotFields(res, { eventName: 'sync_post', isFromSelf: true });
    }
    return res;
  }

  async acquireAudioLease(action = 'acquire', reason = 'manual') {
    const cleanAction =
      typeof action === 'string' && ['acquire', 'renew', 'release'].includes(action.trim())
        ? action.trim()
        : 'acquire';
    const bodyObj = {
      client_id: this.clientId || 'studio-default',
      client_kind: this.clientKind,
      action: cleanAction,
      reason: typeof reason === 'string' && reason.trim() ? reason.trim() : 'manual',
    };
    const res = await this._fetchAgentJson(
      '/api/sync/lease',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(bodyObj),
      },
      10000,
    );
    if (res.ok) {
      const leaseObj = res.audio_lease && typeof res.audio_lease === 'object' ? res.audio_lease : res;
      if (leaseObj && (leaseObj.owner_client_id !== undefined || leaseObj.lease_epoch !== undefined)) {
        const updated = this.setAudioLease(leaseObj);
        if (typeof this.onAudioLeaseChange === 'function') {
          try {
            this.onAudioLeaseChange(updated, { isFromSelf: true });
          } catch {}
        }
      }
    }
    return res;
  }

  async reportActivity(payload = {}) {
    const bodyObj = payload && typeof payload === 'object' ? { ...payload } : {};
    if (this.clientId && !bodyObj.client_id) {
      bodyObj.client_id = this.clientId;
    }
    return await this._fetchAgentJson(
      '/api/sync/activity',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(bodyObj),
      },
      8000,
    );
  }

  ingestSseEvent(eventType, rawData) {
    if (typeof eventType !== 'string' || !eventType) return;
    let payload = rawData;
    if (typeof rawData === 'string') {
      try {
        payload = JSON.parse(rawData);
      } catch {
        return;
      }
    }
    if (!payload || typeof payload !== 'object') return;

    const originId = payload.origin_client_id || payload.client_id || null;
    const isFromSelf = Boolean(this.clientId && originId && originId === this.clientId);

    // Reconnect sends a fresh snapshot *before* replaying older events.
    // Never let replay rewind mode, model or the audio lease underneath it.
    if (eventType === 'snapshot') this._snapshotSeq = Number(payload.seq ?? -1);
    else if (Number.isInteger(payload.seq) && payload.seq <= this._snapshotSeq &&
        (eventType === 'settings_changed' || eventType === 'audio_lease_changed' ||
          (eventType === 'proactive_utterance' && payload.source === 'screen_proactive' &&
            payload.phase !== 'cancel'))) return;

    switch (eventType) {
      case 'snapshot': {
        this._applySyncSnapshotFields(payload, { eventName: 'snapshot', isFromSelf: false });
        if (payload.pending_l2_confirm && typeof this.onL2ConfirmRequired === 'function') {
          try {
            this.onL2ConfirmRequired({ ...payload.pending_l2_confirm });
          } catch {}
        }
        break;
      }
      case 'costume_changed': {
        if (payload.costume_state && typeof payload.costume_state === 'object') {
          this._syncState = { ...(this._syncState || {}), costume_state: payload.costume_state };
        }
        if (typeof this.onSyncStateChange === 'function') {
          try {
            this.onSyncStateChange(
              { ...(this._syncState || {}) },
              { event: 'costume_changed', payload, isFromSelf },
            );
          } catch {}
        }
        break;
      }
      case 'settings_changed': {
        this._applySyncSnapshotFields(payload, { eventName: 'settings_changed', isFromSelf });
        break;
      }
      case 'audio_lease_changed': {
        const leaseObj =
          payload.audio_lease && typeof payload.audio_lease === 'object'
            ? payload.audio_lease
            : payload;
        if (Number(leaseObj.lease_epoch) < Number(this._audioLease?.lease_epoch)) break;
        const nextLease = this.setAudioLease(leaseObj);
        if (this._syncState) {
          this._syncState = { ...this._syncState, audio_lease: nextLease };
        }
        if (
          this.clientId &&
          nextLease &&
          nextLease.owner_client_id &&
          nextLease.owner_client_id !== this.clientId
        ) {
          // Preempted by another client: immediately silence local audio/prefetch (zero dual-voice!)
          this._dropProactiveStream({ abortPlayback: true });
          this._localTurnLeaseLost = true;
          this._abortTransitionSlot();
          this._abortActivePrefetch();
          this._finalizeActiveContinuation();
          if (this.audioBus && typeof this.audioBus.stop === 'function') {
            this.audioBus.stop({ resetEngine: true });
          }
        }
        if (typeof this.onAudioLeaseChange === 'function') {
          try {
            this.onAudioLeaseChange(nextLease, { isFromSelf });
          } catch {}
        }
        break;
      }
      case 'turn_started': {
        this._cancelL3();
        this._hasActiveStreamOrPendingL2 = true;
        if (isFromSelf && this._activeTurnContext && !this._activeServerTurnId) {
          this._captureServerTurnId(payload.turn_id);
        }
        if (!isFromSelf && !this._activeTurnContext) {
          this._remoteMirrorSegments = [];
          this._clearSubtitleFadeTimer();
          if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
            this.stage.setAnticipationActive(true);
          }
        }
        if (typeof this.onRemoteTurnEvent === 'function') {
          try {
            this.onRemoteTurnEvent('turn_started', payload, { isFromSelf });
          } catch {}
        }
        break;
      }
      case 'turn_transition': {
        if (!isFromSelf && !this._activeTurnContext && payload.transition === null) {
          this._showThinkingMotion(payload);
        } else if (!isFromSelf && !this._activeTurnContext) {
          const rawTrans =
            payload.transition && typeof payload.transition === 'object'
              ? payload.transition
              : payload;
          const transSeg = normalizeSegmentRecord(rawTrans);
          const thinkingMotion = resolveThinkingMotionName(
            payload.thinking_motion,
            rawTrans.flavor,
            transSeg.emotion,
          );
          const transPlan = {
            ...this.director.previewPlan(
              {
                emotion: transSeg.emotion,
                intensity: transSeg.intensity || 'mid',
                flavor: rawTrans.flavor || 'puzzle',
              },
              { exprOnly: this._exprOnlyMode, commit: false },
            ),
            motion: this._exprOnlyMode ? '00_Wait_01' : thinkingMotion,
          };
          this._presentRemoteMirrorSegment(transSeg, transPlan, { updateEmotion: false });
        }
        if (typeof this.onRemoteTurnEvent === 'function') {
          try {
            this.onRemoteTurnEvent('turn_transition', payload, { isFromSelf });
          } catch {}
        }
        break;
      }
      case 'turn_tool_status': {
        if (!isFromSelf) {
          this._activeToolStatuses.push({ ...payload });
          if (typeof this.onToolStatus === 'function') {
            try {
              this.onToolStatus({ ...payload, isRemote: true });
            } catch {}
          }
        }
        if (typeof this.onRemoteTurnEvent === 'function') {
          try {
            this.onRemoteTurnEvent('turn_tool_status', payload, { isFromSelf });
          } catch {}
        }
        break;
      }
      case 'turn_segment': {
        // Non-owner / mirror window silently mirrors subtitle, bubble, and Live2D choreography (ZERO TTS!)
        if (!isFromSelf && !this._activeTurnContext && payload.segment) {
          if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
            this.stage.setAnticipationActive(false);
          }
          const normSeg = normalizeSegmentRecord(payload.segment);
          const idx = this._remoteMirrorSegments.length;
          this._remoteMirrorSegments.push(normSeg);
          const segPlan = this.director.planSegment(normSeg, {
            segmentIndex: idx,
            segmentCount: idx + 1,
            exprOnly: false,
            commit: true,
          });
          this._presentRemoteMirrorSegment(normSeg, segPlan, { updateEmotion: true });
        }
        if (typeof this.onRemoteTurnEvent === 'function') {
          try {
            this.onRemoteTurnEvent('turn_segment', payload, { isFromSelf });
          } catch {}
        }
        break;
      }
      case 'turn_done': {
        if (Array.isArray(payload.citations)) {
          this._lastCitations = sanitizeCitationsList(payload.citations);
        }
        if (Array.isArray(payload.tool_traces)) {
          this._lastToolTraces = payload.tool_traces.slice(0, 12);
        }
        if (!isFromSelf && !this._activeTurnContext) {
          if (this.stage && typeof this.stage.setAnticipationActive === 'function') {
            this.stage.setAnticipationActive(false);
          }
          const segs =
            this._remoteMirrorSegments.length > 0
              ? this._remoteMirrorSegments.slice()
              : (Array.isArray(payload.segments)
                  ? payload.segments.map((s) => normalizeSegmentRecord(s))
                  : []);
          this._remoteMirrorSegments = [];
          if (!payload.awaiting_confirmation && segs.length > 0 && payload.user_message) {
            const turnRecord = this._appendLocalHistory({
              user: String(payload.user_message),
              segments: segs,
              citations: this._lastCitations,
              toolTraces: this._lastToolTraces,
              fallback: Boolean(payload.fallback),
              provider: payload.provider || null,
              model: payload.model || null,
            });
            if (typeof this.onTurnReply === 'function') {
              this.onTurnReply(turnRecord);
            }
          }
          if (
            !payload.awaiting_confirmation &&
            payload.costume_action &&
            typeof payload.costume_action === 'object' &&
            typeof this.onCostumeAction === 'function'
          ) {
            try {
              Promise.resolve(
                this.onCostumeAction(payload.costume_action, {
                  fromAiTurn: true,
                  turnId: this.turnId,
                }),
              ).catch(() => {});
            } catch {}
          }
          this._hasActiveStreamOrPendingL2 = Boolean(
            payload.awaiting_confirmation || this._pendingL2Confirm,
          );
          const outgoing = this.currentEmotion || 'neutral';
          this.currentEmotion = 'neutral';
          Promise.resolve(
            this._settleStageToNeutral({ prevEmotion: outgoing, immediate: false }),
          ).catch(() => {});
          this._scheduleSubtitleFade(this.turnId);
        }
        if (typeof this.onRemoteTurnEvent === 'function') {
          try {
            this.onRemoteTurnEvent('turn_done', payload, { isFromSelf });
          } catch {}
        }
        break;
      }
      case 'turn_interrupted': {
        // Ignore delayed SSE self-echo immediately so it NEVER kills a newly sent local turn!
        if (isFromSelf) {
          if (typeof this.onRemoteTurnEvent === 'function') {
            try {
              this.onRemoteTurnEvent('turn_interrupted', payload, {
                isFromSelf: true,
                ignoredSelfEcho: true,
              });
            } catch {}
          }
          break;
        }
        // For remote interrupts, verify turn_id / aborted_turns matches our active turn
        const payloadTurnId =
          typeof payload.turn_id === 'string' && payload.turn_id.trim()
            ? payload.turn_id.trim()
            : '';
        const abortedTurns = Array.isArray(payload.aborted_turns)
          ? payload.aborted_turns
              .filter((t) => typeof t === 'string' && t.trim())
              .map((t) => t.trim())
          : [];
        const hasTurnFilter = Boolean(payloadTurnId || abortedTurns.length > 0);
        if (!hasTurnFilter && !this._activeTurnContext &&
            (this._activeProactiveStream || this._l3Prefetch ||
             this._activeProactiveUtterance?.screen_mode === 'L3')) {
          this._cancelL3(payload.utterance_id || null);
          break;
        }
        let matchesActiveTurn = true;
        if (this._activeTurnContext || this.state !== 'idle') {
          if (this._activeServerTurnId) {
            if (hasTurnFilter) {
              matchesActiveTurn =
                payloadTurnId === this._activeServerTurnId ||
                abortedTurns.includes(this._activeServerTurnId);
            } else {
              matchesActiveTurn = !Array.isArray(payload.aborted_turns);
            }
          } else if (Array.isArray(payload.aborted_turns) && abortedTurns.length === 0 && !payloadTurnId) {
            matchesActiveTurn = false;
          }
        }
        if (!matchesActiveTurn) {
          if (typeof this.onRemoteTurnEvent === 'function') {
            try {
              this.onRemoteTurnEvent('turn_interrupted', payload, {
                isFromSelf: false,
                ignoredStaleTurn: true,
              });
            } catch {}
          }
          break;
        }
        this._remoteMirrorSegments = [];
        this.interrupt({ notifyServer: false, reason: 'remote_interrupted' });
        if (typeof this.onRemoteTurnEvent === 'function') {
          try {
            this.onRemoteTurnEvent('turn_interrupted', payload, { isFromSelf: false });
          } catch {}
        }
        break;
      }
      case 'l2_confirm_required': {
        this._cancelL3();
        const confirmObj =
          payload.confirm && typeof payload.confirm === 'object'
            ? { ...payload.confirm }
            : { ...payload };
        this._pendingL2Confirm = confirmObj;
        this._hasActiveStreamOrPendingL2 = true;
        if (typeof this.onL2ConfirmRequired === 'function') {
          try {
            this.onL2ConfirmRequired({ ...confirmObj });
          } catch {}
        }
        break;
      }
      case 'l2_confirm_resolved': {
        this._pendingL2Confirm = null;
        this._hasActiveStreamOrPendingL2 = Boolean(this._activeTurnContext);
        if (typeof this.onL2ConfirmResolved === 'function') {
          try {
            this.onL2ConfirmResolved({ ...payload });
          } catch {}
        }
        break;
      }
      case 'timer_updated': {
        if (Array.isArray(payload.timers) || Array.isArray(payload.todos)) {
          this._timersState = {
            ...this._timersState,
            ...payload,
            timers: Array.isArray(payload.timers) ? payload.timers : (this._timersState.timers || []),
            todos: Array.isArray(payload.todos) ? payload.todos : (this._timersState.todos || []),
          };
        }
        if (typeof this.onTimersChange === 'function') {
          try {
            this.onTimersChange({ ...this._timersState, eventPayload: payload });
          } catch {}
        }
        break;
      }
      case 'timer_fired': {
        if (typeof this.onTimerFired === 'function') {
          try {
            this.onTimerFired({ ...payload });
          } catch {}
        }
        break;
      }
      case 'proactive_utterance': {
        const shouldSpeakOnThisClient = Boolean(
          this.clientId &&
          payload.audio_target_client_id === this.clientId &&
          payload.should_speak === true &&
          !this._globalMuted &&
          !(this.clientKind === 'pet' && this._petFocusMode === 'silent_bubble'),
        );
        const id = payload.utterance_id;
        if (payload.phase === 'cancel') {
          if (id) {
            if (payload.observation_id && this._activeProactiveStream?.id === id &&
                payload.observation_id !== this._activeProactiveStream.observationId) break;
            this._rememberL3(id);
            if (payload.finish_current === true && this._finishAudibleL3Segment(payload)) break;
            this._cancelL3(id);
          }
          break;
        }
        const bound = payload.screen_mode === 'L3' || Boolean(payload.observation_id) ||
          (payload.source === 'screen_proactive' && Boolean(payload.phase)) ||
          (payload.phase === 'stream_start' && payload.should_speak === true);
        if (payload.phase === 'prefetch') {
          if (shouldSpeakOnThisClient && this._l3Current(payload) &&
              (!bound || !this._seenL3.has(id))) this._prefetchL3Segment(payload);
          break;
        }
        if (payload.phase === 'stream_start' || (bound && !payload.phase)) {
          // A new observation can race the first audio heartbeat to the hub.
          if (payload.screen_mode === 'L3' && this._activeProactiveStream?.finishing &&
              this._activeProactiveStream.speakAllowed()) {
            this._rememberL3(id);
            break;
          }
          // Only the lease event or a snapshot grants ownership. A speech
          // packet may refresh the deadline for that very same lease.
          const lease = this._audioLease;
          const epoch = Number(payload.lease_epoch);
          const preview = this._mutedL3Preview;
          const silentCommit = preview && preview.id === id && preview.epoch === epoch &&
            preview.observationId === payload.observation_id && preview.model === payload.model_profile &&
            preview.deadline > this._nowSec() && payload.phase === 'stream_start' &&
            payload.should_speak === false && payload.audio_target_client_id === null;
          if (!id || !this._l3Current(payload) || this._activeProactiveStream?.id === id ||
              (bound && this._seenL3.has(id) && !silentCommit) ||
              (payload.segment_index != null && payload.segment_index !== 0) ||
              (lease && epoch < lease.lease_epoch)) break;
          const startSegs = Array.isArray(payload.segments)
            ? payload.segments.map((s) => normalizeSegmentRecord(s)).filter((s) => s.zh || s.ja)
            : [];
          if (!startSegs.length) break;
          if (shouldSpeakOnThisClient) {
            if (!lease || epoch !== lease.lease_epoch || lease.owner_client_id !== this.clientId) break;
            if (Number.isFinite(payload.lease_expires_at)) {
              if (payload.lease_expires_at <= this._nowSec()) break;
              lease.lease_expires_at = Math.max(payload.lease_expires_at, lease.lease_expires_at);
            }
            if (!this._l3LeaseValid(epoch)) break;
          }
          if (bound) {
            this._mutedL3Preview = null;
            this._rememberL3(id);
          }
          this._dropProactiveStream({ abortPlayback: true });
          this._activeProactiveUtterance = {
            ...payload,
            segments: startSegs.map((s) => ({ ...s })),
          };
          if (typeof this.onProactiveUtterance === 'function') {
            try {
              this.onProactiveUtterance({ ...payload, willSpeakLocally: shouldSpeakOnThisClient });
            } catch {}
          }
          if (this.state === 'idle' && this._activeProactiveUtterance?.utterance_id === id &&
              this._l3Current(payload)) {
            this._playStreamingProactiveUtterance(
              { ...payload, segments: startSegs },
              { shouldSpeak: shouldSpeakOnThisClient },
            ).catch(() => this._cancelL3(id));
          }
          break;
        }
        if (payload.phase === 'stream_append') {
          this._handleProactiveStreamAppend(payload);
          break;
        }
        if (payload.phase === 'stream_done') {
          this._handleProactiveStreamDone(payload);
          break;
        }
        if (payload.phase || (payload.source === 'screen_proactive' && this._screenMode === 'L0') ||
            (payload.expires_at != null && !(payload.expires_at > this._nowSec())) ||
            (this._audioLease && Number(payload.lease_epoch) < this._audioLease.lease_epoch)) break;
        this._dropProactiveStream({ abortPlayback: true });
        this._activeProactiveUtterance = { ...payload };
        const draft = this._l3Prefetch;
        if (draft && (!shouldSpeakOnThisClient || draft.id !== payload.utterance_id ||
            draft.epoch !== Number(payload.lease_epoch) || !this._l3LeaseValid(draft.epoch))) {
          this._dropL3Prefetch();
        }
        if (shouldSpeakOnThisClient && Number.isFinite(Number(payload.lease_epoch)) && Number(payload.lease_epoch) > 0) {
          this.setAudioLease({
            owner_client_id: this.clientId,
            owner_kind: this.clientKind,
            lease_epoch: Number(payload.lease_epoch),
            lease_expires_at: this._audioLease?.lease_expires_at || 0,
          });
        }
        if (typeof this.onProactiveUtterance === 'function') {
          try {
            this.onProactiveUtterance({
              ...payload,
              willSpeakLocally: shouldSpeakOnThisClient,
            });
          } catch {}
        }
        // Only run stage/audio presentation if no P0 user turn is actively streaming on this client
        if (
          this.state === 'idle' &&
          !this._activeTurnContext &&
          Array.isArray(payload.segments) &&
          payload.segments.length > 0
        ) {
          Promise.resolve(
            this._playAuxiliarySegments(payload.segments, {
              shouldSpeak: shouldSpeakOnThisClient,
              l3Draft: this._l3Prefetch,
              commitHistory: false,
            }),
          ).catch(() => {});
        }
        break;
      }
      case 'screen_capture_requested': {
        if (typeof this.onScreenCaptureRequested === 'function') {
          try {
            this.onScreenCaptureRequested({ ...payload });
          } catch {}
        }
        break;
      }
      case 'eventkit_action_requested': {
        if (typeof this.onEventKitActionRequested === 'function') {
          try {
            this.onEventKitActionRequested({ ...payload });
          } catch {}
        }
        break;
      }
      case 'memory_updated': {
        Promise.resolve(this.fetchMemoryProfile()).catch(() => {});
        if (typeof this.onRemoteTurnEvent === 'function') {
          try {
            this.onRemoteTurnEvent('memory_updated', payload, { isFromSelf });
          } catch {}
        }
        break;
      }
      default:
        break;
    }
  }

  connectEventStream(opts = {}) {
    const safeOpts = opts && typeof opts === 'object' ? opts : {};
    this.disconnectEventStream();

    const effClientId =
      typeof safeOpts.clientId === 'string' && safeOpts.clientId.trim()
        ? safeOpts.clientId.trim()
        : this.clientId;
    if (effClientId) {
      this.clientId = effClientId;
    }
    const effKind = safeOpts.clientKind === 'pet' ? 'pet' : this.clientKind;
    this.clientKind = effKind;

    const EventSourceCtor =
      this._eventSourceImpl ||
      (typeof globalThis.EventSource === 'function' ? globalThis.EventSource : null);
    if (!EventSourceCtor || !this.clientId) {
      return null;
    }

    const url =
      `/api/events/stream?client_id=${encodeURIComponent(this.clientId)}` +
      `&client_kind=${encodeURIComponent(this.clientKind)}&l3_prefetch=1`;
    let es;
    try {
      es = new EventSourceCtor(url);
    } catch {
      return null;
    }
    this._eventSource = es;

    es.onopen = () => {
      if (this._eventSource !== es) return;
      this._sseConnected = true;
    };
    es.onerror = () => {
      if (this._eventSource !== es) return;
      this._sseConnected = false;
      this._cancelL3();
    };

    for (let i = 0; i < FROZEN_18_SSE_EVENTS.length; i += 1) {
      const evName = FROZEN_18_SSE_EVENTS[i];
      if (typeof es.addEventListener === 'function') {
        es.addEventListener(evName, (evt) => {
          if (this._eventSource !== es) return;
          this.ingestSseEvent(evName, evt && evt.data ? evt.data : '{}');
        });
      }
    }

    return es;
  }

  disconnectEventStream() {
    this._cancelL3();
    if (this._sseReconnectTimer !== null) {
      safeClearTimeout(this._sseReconnectTimer);
      this._sseReconnectTimer = null;
    }
    const es = this._eventSource;
    this._eventSource = null;
    this._sseConnected = false;
    if (es && typeof es.close === 'function') {
      try {
        es.close();
      } catch {}
    }
  }
}

export default DialogueController;
