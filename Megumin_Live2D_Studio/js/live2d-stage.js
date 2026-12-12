/**
 * Megumin School Outfit Live2D Stage Controller (Cubism 4 Web Core + PixiJS v6).
 *
 * Strictly loads ONLY the perfected school-uniform model (`Megumin_School_Outfit`)
 * from `/api/model`, preserves gaze tracking / blink / physics / expression overlays /
 * motions, upgrades idle micro-motions & post-speech emotional decay transitions via
 * `MeguminIdleChoreographer`, and injects 4-axis mouth lip-sync in `beforeModelUpdate`
 * AFTER motionManager, overlays, and transition modulators.
 */

import {
  MOTION_TEMPLATES,
  IDLE_MICRO_ACTIONS,
  EMOTION_EBB_PROFILES,
  EYE_BLINK_PARAM_IDS,
  VALID_IDLE_STYLES,
  VALID_SETTLE_STYLES,
  clamp,
  lerp,
  easeSmoothstep,
  evalEase,
  stepCriticallyDampedSpring,
  classifyParameterRole,
  MeguminIdleChoreographer,
} from './motion-choreography.js';
import {
  PHYSICS_PRESETS,
  PHYSICS_DEMO_ACTIONS,
  VALID_PHYSICS_PRESET_IDS,
  MeguminPhysicsEngine,
} from './physics-engine.js';

const GAZE_PARAM_CANDIDATES = {
  angleX: ['PARAM_ANGLE_X', 'ParamAngleX'],
  angleY: ['PARAM_ANGLE_Y', 'ParamAngleY'],
  angleZ: ['PARAM_ANGLE_Z', 'ParamAngleZ'],
  eyeBallX: ['PARAM_EYE_BALL_X', 'ParamEyeBallX'],
  eyeBallY: ['PARAM_EYE_BALL_Y', 'ParamEyeBallY'],
  bodyAngleX: ['PARAM_BODY_ANGLE_X', 'ParamBodyAngleX'],
  bodyAngleY: ['PARAM_BODY_ANGLE_Y', 'ParamBodyAngleY'],
  breath: ['PARAM_BREATH', 'ParamBreath'],
};

const MOUTH_PARAM_IDS = [
  'PARAM_MOUTH_OPEN_Y',
  'PARAM_MOUTH_FORM_01',
  'PARAM_MOUTH_SCALE',
  'PARAM_MOUTH_SCALE_Y',
  'PARAM_MOUTH_POS_Y',
  'PARAM_MOUTH_01',
  'PARAM_MOUTH_02',
];

const EYE_MESH_CONFLICT_PARAM_IDS = new Set([
  'PARAM_EYE_01',
  'PARAM_EYE_02',
  'PARAM_EYE_05',
  'PARAM_EYE_WHITE_00',
  'PARAM_EYE_WHITE_01',
  'PARAM_EYE_L_SMILE',
  'PARAM_EYE_R_SMILE',
  'PARAM_EYE_FORM',
  'PARAM_EYE_SCALE',
]);
const MOUTH_MESH_SWITCH_PARAM_IDS = new Set(['PARAM_MOUTH_01', 'PARAM_MOUTH_02']);
const TEAR_PRESERVE_PARAM_IDS = new Set([
  'PARAM_TEAR_01',
  'PARAM_TEAR_LEAP_01',
  'PARAM_TEAR_02',
  'PARAM_TEAR_03',
]);
const SMILE_OVERLAY_NAMES = new Set([
  '20_Expression_Smile_01',
  '20_Expression_Puzzle_02',
]);
const EXHAUSTED_FORBIDDEN_OVERLAYS = new Set([
  '20_Expression_Serious_01',
  '20_Expression_Anger_01',
]);
export const CORE_SNAPSHOT_PARAM_IDS = [
  'PARAM_LIGHT',
  'PARAM_EYE_01',
  'PARAM_EYE_02',
  'PARAM_EYE_L_OPEN',
  'PARAM_EYE_R_OPEN',
  'PARAM_MOUTH_01',
  'PARAM_MOUTH_02',
  'PARAM_TEAR_01',
];
const PARAM_LIGHT_SAFE_MAX = 30.0;

const STAGE_BACKGROUNDS = [
  { key: 'dark', cls: 'bg-dark', label: '背景: 暗夜' },
  { key: 'light', cls: 'bg-light', label: '背景: 浅灰' },
  { key: 'checker', cls: 'bg-checker', label: '背景: 透明格' },
  { key: 'green', cls: 'bg-green', label: '背景: 绿幕' },
];

export const DEFAULT_EMOTION_MAP = Object.freeze({
  neutral: Object.freeze({
    label: '平静待机',
    motion: '00_Wait_01',
    expression: null,
    eyeGlow: false,
    exprOnly: null,
  }),
  happy: Object.freeze({
    label: '开心微笑',
    motion: '00_Happy_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Smile_01',
  }),
  proud: Object.freeze({
    label: '得意自豪',
    motion: '00_Pride_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Smile_01',
  }),
  angry: Object.freeze({
    label: '生气炸毛',
    motion: '00_Anger_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Anger_01',
  }),
  sad: Object.freeze({
    label: '失落委屈',
    motion: '00_Sad_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Sad_01',
  }),
  shy: Object.freeze({
    label: '害羞脸红',
    motion: '00_Shame_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Shame_01',
  }),
  surprised: Object.freeze({
    label: '惊讶慌张',
    motion: '00_Surprise_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Upset_01',
  }),
  excited: Object.freeze({
    label: '中二高燃',
    motion: '00_Excite_01',
    expression: null,
    eyeGlow: true,
    exprOnly: '20_Expression_Smile_01',
  }),
});

function nowClockMs() {
  if (typeof performance !== 'undefined' && typeof performance.now === 'function') {
    return performance.now();
  }
  return Date.now();
}

function normalizeModelUrl(rawUrl) {
  if (!rawUrl) return '/models/Megumin%20(Explosive%20Devotion).model3.json';
  const isAbs = /^https?:\/\//i.test(rawUrl);
  if (isAbs) return rawUrl;
  const leadingSlash = rawUrl.startsWith('/') ? '/' : '';
  const parts = rawUrl.replace(/^\/+/, '').split('/');
  const encoded = parts.map((seg) => {
    try {
      return encodeURIComponent(decodeURIComponent(seg));
    } catch {
      return encodeURIComponent(seg);
    }
  });
  return leadingSlash + encoded.join('/');
}

const HOT_MOUTH_OPEN_Y = 0;
const HOT_MOUTH_FORM_01 = 1;
const HOT_MOUTH_SCALE = 2;
const HOT_MOUTH_SCALE_Y = 3;
const HOT_MOUTH_POS_Y = 4;
const HOT_MOUTH_01 = 5;
const HOT_MOUTH_02 = 6;
const HOT_LIGHT = 7;
const HOT_EYE_01 = 8;
const HOT_EYE_02 = 9;
const HOT_EYE_05 = 10;
const HOT_EYE_L_OPEN = 11;
const HOT_EYE_R_OPEN = 12;
const HOT_SHOLDER_POSITION = 13;
const HOT_GAZE_ANGLE_X = 14;
const HOT_GAZE_ANGLE_Y = 15;
const HOT_GAZE_ANGLE_Z = 16;
const HOT_GAZE_EYE_BALL_X = 17;
const HOT_GAZE_EYE_BALL_Y = 18;
const HOT_GAZE_BODY_ANGLE_X = 19;
const HOT_GAZE_BODY_ANGLE_Y = 20;
const HOT_GAZE_BREATH = 21;
const HOT_PARAM_COUNT = 22;

const HOT_PARAM_FIXED_IDS = [
  'PARAM_MOUTH_OPEN_Y',
  'PARAM_MOUTH_FORM_01',
  'PARAM_MOUTH_SCALE',
  'PARAM_MOUTH_SCALE_Y',
  'PARAM_MOUTH_POS_Y',
  'PARAM_MOUTH_01',
  'PARAM_MOUTH_02',
  'PARAM_LIGHT',
  'PARAM_EYE_01',
  'PARAM_EYE_02',
  'PARAM_EYE_05',
  'PARAM_EYE_L_OPEN',
  'PARAM_EYE_R_OPEN',
  'PARAM_SHOLDER_POSITION',
];

const ROLE_BODY = 0;
const ROLE_HEAD = 1;
const ROLE_FACE = 2;
const ROLE_DISCRETE = 3;
const ROLE_PHYSICS = 4;
const ROLE_BYPASS = 5;

function roleNameToCode(role) {
  if (role === 'head') return ROLE_HEAD;
  if (role === 'face') return ROLE_FACE;
  if (role === 'discrete') return ROLE_DISCRETE;
  if (role === 'physics') return ROLE_PHYSICS;
  if (role === 'bypass') return ROLE_BYPASS;
  return ROLE_BODY;
}

function round4(v) {
  return Number.isFinite(v) ? Math.round(v * 10000) * 1e-4 : 0;
}

const _OVERLAY_ACC_W = new Map();
const _OVERLAY_ACC_VAL = new Map();
const _OVERLAY_DISC_BEST = new Map();
const _OVERLAY_DELETE_KEYS = [];

export function computeLipSyncMouthOpenY({
  baseOpenY = 0,
  targetOpenY = 0,
  blendWeight = 0,
  speaking = false,
  prevBlendWeight = 0,
} = {}) {
  const base = Number.isFinite(Number(baseOpenY)) ? Number(baseOpenY) : 0;
  const target = Number.isFinite(Number(targetOpenY)) ? Number(targetOpenY) : 0;
  const w = clamp(Number(blendWeight) || 0, 0, 1);
  const prevW = clamp(Number(prevBlendWeight) || 0, 0, 1);
  const blended = lerp(base, target, w);
  const isAttack = Boolean(speaking) || w > prevW + 1e-4;
  return isAttack ? Math.max(blended, target) : blended;
}

export function defaultReadCoreParam(cm, p) {
  if (!cm || !p) return 0;
  const idx = p.index;
  const vals = cm._model && cm._model.parameters && cm._model.parameters.values;
  if (vals && typeof idx === 'number' && idx >= 0 && idx < vals.length) {
    return vals[idx];
  }
  if (typeof cm.getParameterValueByIndex === 'function') {
    return cm.getParameterValueByIndex(idx);
  }
  if (typeof cm.getParameterValueById === 'function') {
    return cm.getParameterValueById(p.id);
  }
  return 0;
}

export function defaultWriteCoreParam(cm, p, val) {
  if (!cm || !p || !Number.isFinite(val)) return;
  const clamped = clamp(val, p.min, p.max);
  const idx = p.index;
  const vals = cm._model && cm._model.parameters && cm._model.parameters.values;
  if (vals && typeof idx === 'number' && idx >= 0 && idx < vals.length) {
    vals[idx] = clamped;
    return;
  }
  if (typeof cm.setParameterValueByIndex === 'function') {
    cm.setParameterValueByIndex(idx, clamped);
  } else if (typeof cm.setParameterValueById === 'function') {
    cm.setParameterValueById(p.id, clamped);
  }
}

function readCoreParam(cm, p) {
  return defaultReadCoreParam(cm, p);
}

function writeCoreParam(cm, p, val) {
  defaultWriteCoreParam(cm, p, val);
}

export function shouldMaskOverlayParam(
  pid,
  { hasAltEyeMesh = false, hasAltMouthMesh = false } = {},
) {
  if (hasAltEyeMesh && EYE_MESH_CONFLICT_PARAM_IDS.has(pid)) {
    return true;
  }
  if (hasAltMouthMesh && MOUTH_MESH_SWITCH_PARAM_IDS.has(pid)) {
    return true;
  }
  return false;
}

export function shouldSuppressAutoEyeBlink(motionName, directorConfig = null) {
  const key = typeof motionName === 'string' ? motionName.trim() : '';
  if (!key) return false;
  if (key === '00_Skill_02') return true;
  const mc =
    directorConfig &&
    typeof directorConfig === 'object' &&
    directorConfig.motionConstraints &&
    directorConfig.motionConstraints[key];
  return Boolean(mc && mc.preserveClosedEyes);
}

export function sanitizeRedEyeAndFacePair({
  emotion = null,
  currentEmotion = 'neutral',
  flavor = 'default',
  motion = '00_Wait_01',
  expression = null,
  exprWeight = 0,
  eyeGlowWeight = 0,
} = {}) {
  const hasExplicitEmotion = typeof emotion === 'string' && emotion.trim().length > 0;
  const emo = hasExplicitEmotion ? emotion.trim().toLowerCase() : null;
  const curEmo =
    typeof currentEmotion === 'string' && currentEmotion.trim().length > 0
      ? currentEmotion.trim().toLowerCase()
      : 'neutral';
  const flv = typeof flavor === 'string' ? flavor.trim().toLowerCase() : 'default';
  const mot = typeof motion === 'string' ? motion.trim() : '';
  const isExhaustedContext = flv === 'exhausted' || mot === '00_Skill_02';

  let safeEyeW = Number.isFinite(Number(eyeGlowWeight)) ? clamp(Number(eyeGlowWeight), 0, 1) : 0;
  if (isExhaustedContext) {
    safeEyeW = 0;
  } else if (hasExplicitEmotion) {
    const allowRedEye =
      emo === 'excited' ||
      (emo === 'angry' && flv === 'fierce') ||
      (emo === 'proud' && flv === 'chant');
    if (!allowRedEye) {
      safeEyeW = 0;
    }
  }

  let safeExpr = typeof expression === 'string' && expression.trim() ? expression.trim() : null;
  let safeExprW = safeExpr ? clamp(Number(exprWeight) || 0, 0, 1) : 0;

  const isAngryContext =
    (hasExplicitEmotion ? emo === 'angry' : curEmo === 'angry') ||
    /^00_Anger_0[123]$/.test(mot);
  if (isExhaustedContext) {
    if (
      safeExpr &&
      (EXHAUSTED_FORBIDDEN_OVERLAYS.has(safeExpr) ||
        (isAngryContext && SMILE_OVERLAY_NAMES.has(safeExpr)))
    ) {
      safeExpr = null;
      safeExprW = 0;
    }
  } else {
    if (isAngryContext && safeExpr && SMILE_OVERLAY_NAMES.has(safeExpr)) {
      safeExpr = '20_Expression_Serious_01';
      safeExprW = Math.max(0.88, safeExprW);
    }
    if (safeEyeW > 0 && isAngryContext && !safeExpr) {
      safeExpr = '20_Expression_Serious_01';
      safeExprW = 0.92;
    }
  }
  return {
    expression: safeExpr,
    exprWeight: safeExpr ? safeExprW : 0,
    eyeGlow: safeEyeW > 1e-4,
    eyeGlowWeight: safeEyeW,
  };
}

export function mixOverlayParameterValue({
  pid,
  base,
  totalW,
  sumV,
  eyeW = 0,
  pMin,
  pMax,
}) {
  if (pid === 'PARAM_LIGHT') {
    const hi = Math.min(pMax, PARAM_LIGHT_SAFE_MAX);
    const lo = Math.max(0, pMin);
    return clamp(Math.max(base * clamp(eyeW, 0, 1), sumV), lo, hi);
  }
  const blended = totalW <= 1 ? base * (1 - totalW) + sumV : sumV / totalW;
  if (TEAR_PRESERVE_PARAM_IDS.has(pid) && base > 0.05) {
    return clamp(Math.max(base, blended), pMin, pMax);
  }
  return clamp(blended, pMin, pMax);
}

export function stepOverlaysAndLightGate({
  cm,
  dt = 0.016,
  paramMap,
  overlaySlots,
  readParam = defaultReadCoreParam,
  writeParam = defaultWriteCoreParam,
} = {}) {
  if (!cm || !paramMap) return;
  const dtMs = Math.max(0, Number(dt) || 0) * 1000;
  const hasSlots = Boolean(overlaySlots && typeof overlaySlots.entries === 'function' && overlaySlots.size > 0);
  const pLight = paramMap.get('PARAM_LIGHT');
  if (!hasSlots) {
    if (pLight) {
      const baseLight = readParam(cm, pLight);
      if (baseLight > 0) {
        const hi = Math.min(pLight.max, PARAM_LIGHT_SAFE_MAX);
        const lo = Math.max(0, pLight.min);
        writeParam(cm, pLight, clamp(0, lo, hi));
      }
    }
    return;
  }

  const pEye02 = paramMap.get('PARAM_EYE_02');
  const pEye05 = paramMap.get('PARAM_EYE_05');
  const pMouth02 = paramMap.get('PARAM_MOUTH_02');
  const hasAltEyeMesh = Boolean(
    (pEye02 && readParam(cm, pEye02) > 0.5) ||
    (pEye05 && readParam(cm, pEye05) > 0.5),
  );
  const hasAltMouthMesh = Boolean(pMouth02 && readParam(cm, pMouth02) > 0.5);

  _OVERLAY_ACC_W.clear();
  _OVERLAY_ACC_VAL.clear();
  _OVERLAY_DISC_BEST.clear();
  _OVERLAY_DELETE_KEYS.length = 0;
  let eyeW = 0;
  let eyeSumV = 0;

  for (const [key, slot] of overlaySlots.entries()) {
    if (slot.holdRemainMs > 0) {
      slot.holdRemainMs = Math.max(0, slot.holdRemainMs - dtMs);
    } else if (slot.durationMs <= 0) {
      slot.currentWeight = slot.targetWeight;
    } else if (Math.abs(slot.currentWeight - slot.targetWeight) > 1e-5) {
      slot.elapsedMs = Math.min(slot.durationMs, slot.elapsedMs + dtMs);
      const e = evalEase(slot.elapsedMs / slot.durationMs, slot.curve);
      slot.currentWeight = lerp(slot.startWeight, slot.targetWeight, e);
    }

    if (slot.targetWeight === 0 && slot.holdRemainMs <= 0 && slot.currentWeight <= 1e-4) {
      _OVERLAY_DELETE_KEYS.push(key);
      continue;
    }

    const w = slot.currentWeight;
    if (key === '20_Expression_Eye_01') {
      eyeW = Math.max(eyeW, w);
    }
    if (w <= 1e-4 || !slot.params) continue;

    let entries = slot._cachedParamEntries;
    if (!entries || slot._cachedParamsRef !== slot.params) {
      entries = Object.entries(slot.params);
      slot._cachedParamEntries = entries;
      slot._cachedParamsRef = slot.params;
    }

    for (let j = 0; j < entries.length; j++) {
      const pair = entries[j];
      const pid = pair[0];
      const val = pair[1];
      if (hasAltEyeMesh && EYE_MESH_CONFLICT_PARAM_IDS.has(pid)) {
        continue;
      }
      if (hasAltMouthMesh && MOUTH_MESH_SWITCH_PARAM_IDS.has(pid)) {
        continue;
      }
      const p = paramMap.get(pid);
      if (!p) continue;
      if (pid === 'PARAM_LIGHT') {
        eyeSumV += w * val;
        continue;
      }
      if (p.role === 'discrete') {
        const prev = _OVERLAY_DISC_BEST.get(pid);
        if (!prev || w > prev.w) {
          if (prev) {
            prev.p = p;
            prev.val = val;
            prev.w = w;
          } else {
            _OVERLAY_DISC_BEST.set(pid, { p, val, w });
          }
        }
      } else {
        _OVERLAY_ACC_W.set(pid, (_OVERLAY_ACC_W.get(pid) || 0) + w);
        _OVERLAY_ACC_VAL.set(pid, (_OVERLAY_ACC_VAL.get(pid) || 0) + w * val);
      }
    }
  }

  for (let i = 0; i < _OVERLAY_DELETE_KEYS.length; i++) {
    overlaySlots.delete(_OVERLAY_DELETE_KEYS[i]);
  }
  _OVERLAY_DELETE_KEYS.length = 0;

  // Always gate & clamp PARAM_LIGHT by live Eye_01 weight (even when overlaySlots is empty)
  if (pLight) {
    const baseLight = readParam(cm, pLight);
    if (baseLight > 0 || eyeW > 0 || eyeSumV > 0) {
      const outLight = mixOverlayParameterValue({
        pid: 'PARAM_LIGHT',
        base: baseLight,
        totalW: eyeW,
        sumV: eyeSumV,
        eyeW,
        pMin: pLight.min,
        pMax: pLight.max,
      });
      writeParam(cm, pLight, outLight);
    }
  }

  for (const [pid, totalW] of _OVERLAY_ACC_W.entries()) {
    const p = paramMap.get(pid);
    const base = readParam(cm, p);
    const out = mixOverlayParameterValue({
      pid,
      base,
      totalW,
      sumV: _OVERLAY_ACC_VAL.get(pid),
      eyeW,
      pMin: p.min,
      pMax: p.max,
    });
    writeParam(cm, p, out);
  }

  for (const [pid, entry] of _OVERLAY_DISC_BEST.entries()) {
    if (entry.w >= 0.5) {
      if (TEAR_PRESERVE_PARAM_IDS.has(pid)) {
        const cur = readParam(cm, entry.p);
        if (cur > 0.05 && entry.val < cur) continue;
      }
      writeParam(cm, entry.p, entry.val);
      if (
        !hasAltEyeMesh &&
        pid === 'PARAM_EYE_01' &&
        entry.val >= 0.5 &&
        pEye02 &&
        readParam(cm, pEye02) > 0
      ) {
        writeParam(cm, pEye02, 0);
      }
      if (
        !hasAltMouthMesh &&
        pid === 'PARAM_MOUTH_01' &&
        entry.val >= 0.5 &&
        pMouth02 &&
        readParam(cm, pMouth02) > 0
      ) {
        writeParam(cm, pMouth02, 0);
      }
    }
  }
}

export function clampParamLightSafety(
  cm,
  paramMap,
  readParam = defaultReadCoreParam,
  writeParam = defaultWriteCoreParam,
) {
  if (!cm || !paramMap) return 0;
  const pLight = paramMap.get('PARAM_LIGHT');
  if (!pLight) return 0;
  const cur = readParam(cm, pLight);
  const hi = Math.min(pLight.max, PARAM_LIGHT_SAFE_MAX);
  const lo = Math.max(0, pLight.min);
  const clamped = clamp(cur, lo, hi);
  if (clamped !== cur) {
    writeParam(cm, pLight, clamped);
  }
  return clamped;
}

export function readCoreParamSnapshot(cm, paramMap, readParam = defaultReadCoreParam) {
  if (!cm || !paramMap) return null;
  const snap = {};
  for (const pid of CORE_SNAPSHOT_PARAM_IDS) {
    const p = paramMap.get(pid);
    if (!p) {
      snap[pid] = null;
    } else {
      const v = Number(readParam(cm, p));
      snap[pid] = Number.isFinite(v) ? Number(v.toFixed(4)) : null;
    }
  }
  return snap;
}

export class MeguminLive2DStage {
  constructor({
    canvas = null,
    stageArea = null,
    lipSyncEngine = null,
    isSpeakingFn = () => false,
    onLipSyncFrame = null,
    onModelLoaded = null,
    onMotionChange = null,
    onOverlayChange = null,
    onStatus = null,
    onChoreographyChange = null,
    initialTemplateId = 'preset_b',
    initialPhysicsPreset = 'dramatic',
  } = {}) {
    this.canvas = canvas;
    this.stageArea = stageArea;
    this.lipSyncEngine = lipSyncEngine;
    this.isSpeakingFn = isSpeakingFn;
    this.onLipSyncFrame = onLipSyncFrame;
    this.onModelLoaded = onModelLoaded;
    this.onMotionChange = onMotionChange;
    this.onOverlayChange = onOverlayChange;
    this.onStatus = onStatus;
    this.onChoreographyChange = onChoreographyChange;

    this.app = null;
    this.model = null;
    this.modelMeta = null;
    this.paramList = [];
    this.paramMap = new Map();
    this.mouthParams = {};

    // TypedArray parameter index & bounds tables (bound once on model load for 120fps zero-GC hot path)
    this._paramIndexById = new Map();
    this._hotParamIdx = new Int16Array(HOT_PARAM_COUNT).fill(-1);
    this._paramMins = new Float32Array(0);
    this._paramMaxs = new Float32Array(0);
    this._paramDefs = new Float32Array(0);
    this._paramRoles = new Uint8Array(0);
    this._boundParamTables = false;

    // Reusable per-frame step options (zero heap allocation in hot RAF loop)
    this._idleStepOpts = {
      isWaitMotion: true,
      motionFinished: false,
      pointerActivelyMoving: false,
      isSpeaking: false,
      hasOverlays: false,
      inTransitionHold: false,
    };
    this._physicsStepOpts = {
      physicsEnabled: true,
      ambientGate: 1.0,
      dragging: false,
      stageX: 0,
      stageY: 0,
      stageWidth: 500,
    };
    this._prevLipBlendWeight = 0;
    this._prevAppliedOpenY = 0;
    this._lipSyncWasActive = false;

    this.framing = 'halfbody'; // 'closeup' | 'halfbody' | 'full'
    this.bgIndex = 0;
    this.followPointer = true;
    this.eyeBlinkEnabled = true;
    this.physicsEnabled = true;
    this.talkMotionEnabled = true;

    this.playingMotion = null;
    this._desiredMotion = null;
    this._motionSeq = 0;
    this._currentEmotion = 'neutral';
    this.emotionMap = { ...DEFAULT_EMOTION_MAP };
    this.directorConfig = null;
    this._lastDirectorPlan = null;
    this._lastCoreModel = null;
    this._readCoreParam = defaultReadCoreParam;
    this._writeCoreParam = defaultWriteCoreParam;

    // Public logical active overlays view + animated multi-slot weighted mixer
    this.activeOverlays = new Map(); // name -> { name, label, params, weight, targetWeight }
    this.overlaySlots = new Map(); // name -> { name, label, params, currentWeight, startWeight, targetWeight, holdRemainMs, elapsedMs, durationMs, curve }

    // Choreography, Transition & Multi-Body Physics Preset State (defaults to Template B + P-3 Dramatic)
    const initTpl = MOTION_TEMPLATES[initialTemplateId] || MOTION_TEMPLATES.preset_b;
    const initPhys = PHYSICS_PRESETS[initialPhysicsPreset] || PHYSICS_PRESETS.dramatic;
    this.choreography = {
      templateId: initTpl.id,
      isCustom: false,
      idleStyle: initTpl.idleStyle,
      settleStyle: initTpl.settleStyle,
      microAmp: initTpl.microAmp,
      breezeAmp: initTpl.breezeAmp,
      afterglowMs: initTpl.afterglowMs,
      transitionMs: initTpl.transitionMs,
      physicsPreset: initPhys.id,
      physicsGain: initPhys.defaultPhysicsGain,
    };
    this.idleChoreographer = new MeguminIdleChoreographer(this.paramMap);
    this.idleChoreographer.setConfig(this.choreography);
    this.physicsEngine = new MeguminPhysicsEngine(this.paramMap);
    this.physicsEngine.setConfig(this.choreography);

    // Parameter-space pose transition buffers (isolated from realtime lip-sync & blink)
    this._rawMotionValues = null;
    this._blendedPoseValues = null;
    this._poseVelocities = null;
    this._springOffsets = null;
    this._springOffsetVels = null;
    this._poseBuffersPrimed = false;
    this._poseTransition = null;
    this._blinkMask = null;
    this._exhaleMod = null;
    this._anticipation = { weight: 0, target: 0, phase: 0 };

    // Optional Rehearsal Lab speech/mouth override (for zero-dependency silent rehearsal fallback)
    this._rehearsalSpeaking = false;
    this._rehearsalMouthOverride = null;

    this.gaze = {
      targetX: 0,
      targetY: 0,
      curX: 0,
      curY: 0,
      eyeX: 0,
      eyeY: 0,
      pointerActive: false,
      lastClientX: 0,
      lastClientY: 0,
      lastMoveMs: 0,
      params: null,
    };

    this._dragging = false;
    this._dragStart = { x: 0, y: 0, mx: 0, my: 0 };
    this._lastPoseMs = 0;
    this._lastNaturalMs = 0;
    this._lastUpdateMs = 0;
    this._lastTelemetryMs = 0;
    this._wasSpeaking = false;
    this._talkPhase = 0;
    this._talkEnergySmooth = 0;
    this._resizeObserver = null;

    this.lastLipSync = null;
    this.lastAppliedMouth = {
      PARAM_MOUTH_OPEN_Y: 0,
      PARAM_MOUTH_FORM_01: 0,
      PARAM_MOUTH_SCALE: 0,
      PARAM_MOUTH_SCALE_Y: 0,
      PARAM_MOUTH_POS_Y: 0,
      PARAM_MOUTH_01: 1,
      PARAM_MOUTH_02: 0,
    };
  }

  async init() {
    if (
      typeof window === 'undefined' ||
      typeof window.Live2DCubismCore === 'undefined' ||
      !window.PIXI ||
      !window.PIXI.live2d
    ) {
      throw new Error('Live2D Cubism 4 运行时未加载（Live2DCubismCore / PIXI.live2d 缺失）');
    }

    this._emitStatus('正在初始化 WebGL 舞台...');
    this.app = new window.PIXI.Application({
      view: this.canvas,
      resizeTo: this.stageArea,
      backgroundAlpha: 0,
      antialias: true,
      preserveDrawingBuffer: true,
      resolution: Math.min(window.devicePixelRatio || 1, 2),
      autoDensity: true,
    });

    this._bindStageInteractions();

    this._emitStatus('正在获取校服模型配置...');
    const resp = await fetch('/api/model', { cache: 'no-store' });
    if (!resp.ok) {
      throw new Error(`获取 /api/model 失败 (HTTP ${resp.status})`);
    }
    this.modelMeta = await resp.json();

    const modelUrl = normalizeModelUrl(this.modelMeta.modelUrl);
    this._emitStatus(`正在加载 ${this.modelMeta.name || '惠惠校服模型'}...`);

    const model = await window.PIXI.live2d.Live2DModel.from(modelUrl, {
      autoInteract: false,
      motionPreload: 'NONE',
    });
    this.model = model;
    this.app.stage.addChild(model);

    // Extract parameter metadata & role classification directly from loaded Cubism coreModel
    const im = model.internalModel;
    const cm = im.coreModel;
    this._lastCoreModel = cm;
    const gazeParams = this.bindCoreParameters(cm);
    const nParams = this.paramList.length;
    if (gazeParams.angleX) im.idParamAngleX = gazeParams.angleX.id;
    if (gazeParams.angleY) im.idParamAngleY = gazeParams.angleY.id;
    if (gazeParams.angleZ) im.idParamAngleZ = gazeParams.angleZ.id;
    if (gazeParams.eyeBallX) im.idParamEyeBallX = gazeParams.eyeBallX.id;
    if (gazeParams.eyeBallY) im.idParamEyeBallY = gazeParams.eyeBallY.id;
    if (gazeParams.bodyAngleX) im.idParamBodyAngleX = gazeParams.bodyAngleX.id;
    if (im.focusController && typeof im.focusController.focus === 'function') {
      im.focusController.focus(0, 0, true);
    }
    im.updateFocus = () => {};

    const origEyeBlink = im.eyeBlink;
    const origPhysics = im.physics;
    this._origEyeBlink = origEyeBlink;

    // Stage 1: beforeMotionUpdate — sync eyeBlink/physics flags & restore pure unblended motion state
    // so Cubism's saveParameters() never recursively collapses fade curves across 60Hz/120Hz frames.
    im.on('beforeMotionUpdate', () => {
      const suppressBlink = this._isAutoEyeBlinkSuppressed();
      im.eyeBlink = this.eyeBlinkEnabled && !suppressBlink ? origEyeBlink : undefined;
      if (suppressBlink) {
        this._blinkMask = null;
      }
      im.physics = this.physicsEnabled ? origPhysics : undefined;
      if (!this._poseBuffersPrimed) return;
      const vals = cm._model && cm._model.parameters && cm._model.parameters.values;
      const roles = this._paramRoles;
      const mins = this._paramMins;
      const maxs = this._paramMaxs;
      const rawVals = this._rawMotionValues;
      const physOn = this.physicsEnabled;
      for (let i = 0; i < nParams; i++) {
        const role = roles[i];
        if (role === ROLE_BYPASS || (role === ROLE_PHYSICS && physOn)) {
          continue;
        }
        const v = rawVals[i];
        const clamped = v < mins[i] ? mins[i] : (v > maxs[i] ? maxs[i] : v);
        if (vals && i < vals.length) {
          vals[i] = clamped;
        } else {
          cm.setParameterValueByIndex(i, clamped);
        }
      }
    });

    // Stage 2: afterMotionUpdate (runs right BEFORE cm.saveParameters())
    // Captures pure motion output M(t) and evaluates S-curve / Spring-Inertialization pose blend.
    im.on('afterMotionUpdate', () => {
      const now = nowClockMs();
      const dt = this._lastPoseMs ? clamp((now - this._lastPoseMs) / 1000, 1 / 240, 0.1) : 1 / 60;
      this._lastPoseMs = now;

      const vals = cm._model && cm._model.parameters && cm._model.parameters.values;
      const rawVals = this._rawMotionValues;
      if (vals && vals.length >= nParams) {
        for (let i = 0; i < nParams; i++) {
          rawVals[i] = vals[i];
        }
      } else {
        for (let i = 0; i < nParams; i++) {
          rawVals[i] = cm.getParameterValueByIndex(i);
        }
      }
      this._poseBuffersPrimed = true;
      this._applyPoseTransition(cm, dt, now);
    });

    // Stage 3: updateNaturalMovements (runs AFTER saveParameters() and BEFORE physics.evaluate())
    // Injects continuous breathing, torso/head contrapposto sway, native wind.x, and pointer gaze
    // so ALL 7 Verlet garment pendulums (hat, cloak, uniform tie, skirt, chest ribbon) swing!
    im.updateNaturalMovements = () => {
      const now = nowClockMs();
      const dt = this._lastNaturalMs ? clamp((now - this._lastNaturalMs) / 1000, 1 / 240, 0.1) : 1 / 60;
      this._lastNaturalMs = now;

      const idleName = this.modelMeta?.idleMotion || '00_Wait_01';
      const isWaitMotion = !this.playingMotion || this.playingMotion.name === idleName;
      const mm = im.motionManager;
      const motionFinished = Boolean(mm && typeof mm.isFinished === 'function' && mm.isFinished());
      const pointerActivelyMoving =
        this.followPointer && this.gaze.pointerActive && now - this.gaze.lastMoveMs < 2200;
      const isSpeaking = this._isCurrentlySpeaking();
      const inTransitionHold = Boolean(
        this._poseTransition && now - this._poseTransition.startMs < this._poseTransition.holdMs,
      );

      const idleOpts = this._idleStepOpts;
      idleOpts.isWaitMotion = isWaitMotion;
      idleOpts.motionFinished = motionFinished;
      idleOpts.pointerActivelyMoving = pointerActivelyMoving;
      idleOpts.isSpeaking = isSpeaking;
      idleOpts.hasOverlays = this.overlaySlots.size > 0;
      idleOpts.inTransitionHold = inTransitionHold;
      this.idleChoreographer.applyPrePhysics(cm, im, dt, idleOpts);

      this.physicsEngine.applyPrePhysicsDemo(cm, im, dt);
      this._applyGazeTracking(cm, dt);
    };

    // Stage 4: beforeModelUpdate (runs AFTER physics.evaluate() and BEFORE cm.update())
    // Priority order:
    //   1. Animated expression overlays (multi-slot convex fader)
    //   2. Post-physics eye micro-saccades + canon idle facials
    //   3. Transition modulators (thinking anticipation + post-speech exhale sigh + soft blink mask)
    //   4. 4-axis Lip-Sync mouth injection + subtle talking head rhythm (final authority on mouth)
    //   5. 12-DOF coupled 2nd-order Hair, Wizard Hat & Clothing physics solver (captures 100% of head/body/stage kinematics)
    im.on('beforeModelUpdate', () => {
      const now = nowClockMs();
      const dt = this._lastUpdateMs ? clamp((now - this._lastUpdateMs) / 1000, 1 / 240, 0.1) : 1 / 60;
      this._lastUpdateMs = now;

      this._updateAndApplyOverlays(cm, dt);
      this.idleChoreographer.applyPostPhysics(cm, dt);
      this._clampParamLightSafety(cm);
      this._applyTransitionModulators(cm, dt, now);
      this._applyLipSync(cm, dt, now);
      const physOpts = this._physicsStepOpts;
      physOpts.physicsEnabled = this.physicsEnabled;
      physOpts.ambientGate = this.idleChoreographer.getAmbientGate();
      physOpts.dragging = this._dragging;
      physOpts.stageX = this.model ? this.model.x : 0;
      physOpts.stageY = this.model ? this.model.y : 0;
      physOpts.stageWidth = this.model ? this.model.width : 500;
      this.physicsEngine.stepPostPhysics(cm, im, dt, physOpts);
    });

    // Apply initial framing and start idle motion immediately
    this.setFraming(this.framing);

    const idleName = this.modelMeta.idleMotion || '00_Wait_01';
    const idleItem =
      (this.modelMeta.motions || []).find((m) => m.name === idleName) ||
      (this.modelMeta.motions || [])[0] ||
      null;
    if (idleItem) {
      await this.playMotion(idleItem, { immediate: true });
    }

    if (typeof this.onModelLoaded === 'function') {
      this.onModelLoaded(this.getModelInfo(), this.modelMeta);
    }
    this._emitStatus('');
    return this.getModelInfo();
  }

  _rebuildParamTables(cm = null) {
    return this.bindCoreParameters(cm || this._lastCoreModel || null);
  }

  bindCoreParameters(cm) {
    this._lastCoreModel = cm || this._lastCoreModel || null;
    const pObj = cm && cm._model && cm._model.parameters;
    if (pObj && Number.isFinite(pObj.count) && pObj.count > 0 && pObj.ids) {
      this.paramList = [];
      this.paramMap.clear();
      for (let i = 0; i < pObj.count; i++) {
        const id = pObj.ids[i];
        const desc = {
          index: i,
          id,
          min: Number(pObj.minimumValues[i]),
          max: Number(pObj.maximumValues[i]),
          def: Number(pObj.defaultValues[i]),
          role: classifyParameterRole(id),
        };
        this.paramList.push(desc);
        this.paramMap.set(desc.id, desc);
      }
    } else if (this.paramMap.size > 0) {
      this.paramList = [];
      for (const desc of this.paramMap.values()) {
        this.paramList.push(desc);
      }
    }

    const nParams = this.paramList.length;
    this._paramIndexById.clear();
    let maxCoreIdx = nParams;
    for (let i = 0; i < nParams; i++) {
      const idx = this.paramList[i].index;
      if (typeof idx === 'number' && idx + 1 > maxCoreIdx) {
        maxCoreIdx = idx + 1;
      }
    }
    this._paramMins = new Float32Array(maxCoreIdx);
    this._paramMaxs = new Float32Array(maxCoreIdx);
    this._paramDefs = new Float32Array(maxCoreIdx);
    this._paramRoles = new Uint8Array(maxCoreIdx);
    this._rawMotionValues = new Float32Array(nParams);
    this._blendedPoseValues = new Float32Array(nParams);
    this._poseVelocities = new Float32Array(nParams);
    this._springOffsets = new Float32Array(nParams);
    this._springOffsetVels = new Float32Array(nParams);
    this._poseBuffersPrimed = false;

    for (let i = 0; i < nParams; i++) {
      const p = this.paramList[i];
      const coreIdx = typeof p.index === 'number' && p.index >= 0 ? p.index : i;
      this._paramIndexById.set(p.id, coreIdx);
      this._paramMins[coreIdx] = Number.isFinite(p.min) ? p.min : -30;
      this._paramMaxs[coreIdx] = Number.isFinite(p.max) ? p.max : 30;
      this._paramDefs[coreIdx] = Number.isFinite(p.def) ? p.def : 0;
      this._paramRoles[coreIdx] = roleNameToCode(p.role);
      const initVal = cm ? readCoreParam(cm, p) : this._paramDefs[coreIdx];
      this._rawMotionValues[i] = initVal;
      this._blendedPoseValues[i] = initVal;
    }

    this.mouthParams = {};
    for (const id of MOUTH_PARAM_IDS) {
      this.mouthParams[id] = this.paramMap.get(id) || null;
    }

    const gazeParams = this._resolveGazeParams();
    this.gaze.params = gazeParams;

    this._hotParamIdx.fill(-1);
    for (let i = 0; i < HOT_PARAM_FIXED_IDS.length; i++) {
      const idx = this._paramIndexById.get(HOT_PARAM_FIXED_IDS[i]);
      this._hotParamIdx[i] = typeof idx === 'number' && idx >= 0 && idx < maxCoreIdx ? idx : -1;
    }
    const setHotGaze = (slot, p) => {
      this._hotParamIdx[slot] =
        p && typeof p.index === 'number' && p.index >= 0 && p.index < maxCoreIdx ? p.index : -1;
    };
    setHotGaze(HOT_GAZE_ANGLE_X, gazeParams.angleX);
    setHotGaze(HOT_GAZE_ANGLE_Y, gazeParams.angleY);
    setHotGaze(HOT_GAZE_ANGLE_Z, gazeParams.angleZ);
    setHotGaze(HOT_GAZE_EYE_BALL_X, gazeParams.eyeBallX);
    setHotGaze(HOT_GAZE_EYE_BALL_Y, gazeParams.eyeBallY);
    setHotGaze(HOT_GAZE_BODY_ANGLE_X, gazeParams.bodyAngleX);
    setHotGaze(HOT_GAZE_BODY_ANGLE_Y, gazeParams.bodyAngleY);
    setHotGaze(HOT_GAZE_BREATH, gazeParams.breath);
    this._boundParamTables = nParams > 0;

    if (this.physicsEngine && typeof this.physicsEngine.bindParamMap === 'function') {
      this.physicsEngine.bindParamMap(this.paramMap);
    }
    return gazeParams;
  }

  _readParam(cm, idOrIndex) {
    if (!cm) return 0;
    const vals = cm._model && cm._model.parameters && cm._model.parameters.values;
    if (typeof idOrIndex === 'number') {
      return this._readParamByCoreIndex(cm, vals, idOrIndex);
    }
    const idx = this._paramIndexById.get(idOrIndex);
    if (typeof idx === 'number' && idx >= 0) {
      return this._readParamByCoreIndex(cm, vals, idx);
    }
    const p = this.paramMap.get(idOrIndex);
    return p ? readCoreParam(cm, p) : 0;
  }

  _writeParam(cm, idOrIndex, val) {
    if (!cm || !Number.isFinite(val)) return;
    const vals = cm._model && cm._model.parameters && cm._model.parameters.values;
    if (typeof idOrIndex === 'number') {
      this._writeParamByCoreIndex(cm, vals, idOrIndex, val);
      return;
    }
    const idx = this._paramIndexById.get(idOrIndex);
    if (typeof idx === 'number' && idx >= 0) {
      this._writeParamByCoreIndex(cm, vals, idx, val);
      return;
    }
    const p = this.paramMap.get(idOrIndex);
    if (p) writeCoreParam(cm, p, val);
  }

  _readParamByCoreIndex(cm, vals, idx) {
    if (idx < 0) return 0;
    if (vals && idx < vals.length) return vals[idx];
    if (cm && typeof cm.getParameterValueByIndex === 'function') {
      return cm.getParameterValueByIndex(idx);
    }
    return 0;
  }

  _writeParamByCoreIndex(cm, vals, idx, val) {
    if (idx < 0 || !Number.isFinite(val)) return;
    const lo = idx < this._paramMins.length ? this._paramMins[idx] : -30;
    const hi = idx < this._paramMaxs.length ? this._paramMaxs[idx] : 30;
    const clamped = val < lo ? lo : (val > hi ? hi : val);
    if (vals && idx < vals.length) {
      vals[idx] = clamped;
      return;
    }
    if (cm && typeof cm.setParameterValueByIndex === 'function') {
      cm.setParameterValueByIndex(idx, clamped);
    }
  }

  _isCurrentlySpeaking() {
    return Boolean(this._rehearsalSpeaking || (this.isSpeakingFn && this.isSpeakingFn()));
  }

  _emitStatus(msg) {
    if (typeof this.onStatus === 'function') {
      this.onStatus(msg);
    }
  }

  _emitChoreographyChange() {
    if (typeof this.onChoreographyChange === 'function') {
      this.onChoreographyChange(this.getChoreographyState());
    }
  }

  _resolveGazeParams() {
    const byUpper = new Map();
    for (const p of this.paramList) {
      byUpper.set(p.id.toUpperCase(), p);
    }
    const resolved = {};
    for (const [key, candidates] of Object.entries(GAZE_PARAM_CANDIDATES)) {
      let found = null;
      for (const cid of candidates) {
        found = this.paramMap.get(cid) || byUpper.get(cid.toUpperCase()) || null;
        if (found) break;
      }
      resolved[key] = found;
    }
    return resolved;
  }

  _bindStageInteractions() {
    const canvas = this.canvas;

    canvas.addEventListener(
      'wheel',
      (e) => {
        if (!this.model) return;
        e.preventDefault();
        const rect = canvas.getBoundingClientRect();
        const mx = e.clientX - rect.left;
        const my = e.clientY - rect.top;
        const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
        const oldScale = this.model.scale.x;
        const newScale = clamp(oldScale * factor, 0.1, 3.2);
        const ratio = newScale / oldScale;
        this.model.x = mx - (mx - this.model.x) * ratio;
        this.model.y = my - (my - this.model.y) * ratio;
        this.model.scale.set(newScale);
        if (this.followPointer && this.gaze.pointerActive) {
          this._updateGazeTargetFromClient(e.clientX, e.clientY);
        }
      },
      { passive: false },
    );

    canvas.addEventListener('pointerdown', (e) => {
      if (!this.model || e.button !== 0) return;
      this._dragging = true;
      this._dragStart = {
        x: e.clientX,
        y: e.clientY,
        mx: this.model.x,
        my: this.model.y,
      };
    });

    window.addEventListener('pointermove', (e) => {
      if (!this.model) return;
      if (this._dragging) {
        this.model.x = this._dragStart.mx + (e.clientX - this._dragStart.x);
        this.model.y = this._dragStart.my + (e.clientY - this._dragStart.y);
        return;
      }
      this._updateGazeTargetFromClient(e.clientX, e.clientY);
    });

    window.addEventListener('pointerup', (e) => {
      if (this._dragging) {
        this._dragging = false;
        if (this.model && this.followPointer) {
          this._updateGazeTargetFromClient(e.clientX, e.clientY);
        }
      }
    });

    const clearGaze = () => {
      this.gaze.pointerActive = false;
      this.gaze.targetX = 0;
      this.gaze.targetY = 0;
    };
    document.documentElement.addEventListener('mouseleave', clearGaze);
    window.addEventListener('blur', clearGaze);

    canvas.addEventListener('dblclick', () => {
      this.setFraming(this.framing);
    });

    if (typeof ResizeObserver !== 'undefined') {
      this._resizeObserver = new ResizeObserver(() => {
        if (this.app) this.app.resize();
        this.setFraming(this.framing);
      });
      this._resizeObserver.observe(this.stageArea);
    } else {
      window.addEventListener('resize', () => {
        setTimeout(() => this.setFraming(this.framing), 60);
      });
    }
  }

  _updateGazeTargetFromClient(clientX, clientY) {
    const moved =
      Math.abs(clientX - this.gaze.lastClientX) + Math.abs(clientY - this.gaze.lastClientY) > 0.5;
    this.gaze.lastClientX = clientX;
    this.gaze.lastClientY = clientY;
    if (moved || !this.gaze.pointerActive) {
      this.gaze.lastMoveMs = nowClockMs();
    }
    this.gaze.pointerActive = true;
    if (!this.followPointer || !this.model || !this.app) return;

    const rect = this.canvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;

    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const headX = this.model.x + this.model.width * 0.5;
    const headY = this.model.y + this.model.height * 0.24;

    const dx = px - headX;
    const dy = headY - py;
    const rx = Math.max(150, Math.min(rect.width * 0.44, this.model.width * 0.72));
    const ryUp = Math.max(100, Math.min(Math.max(headY, 140) * 0.85, this.model.height * 0.30));
    const ryDown = Math.max(
      150,
      Math.min(Math.max(rect.height - headY, 200) * 0.65, this.model.height * 0.55),
    );

    this.gaze.targetX = clamp(dx / rx, -1, 1);
    this.gaze.targetY = clamp(dy / (dy >= 0 ? ryUp : ryDown), -1, 1);
  }

  _applyGazeTracking(cm, dt) {
    const gaze = this.gaze;
    const gp = gaze.params;
    if (!gp) return;

    const active = this.followPointer && gaze.pointerActive;
    const tx = active ? gaze.targetX : 0;
    const ty = active ? gaze.targetY : 0;

    const eyeAlpha = 1 - Math.exp(-(active ? 16.0 : 10.0) * dt);
    const headAlpha = 1 - Math.exp(-(active ? 9.5 : 7.5) * dt);

    gaze.eyeX += (tx - gaze.eyeX) * eyeAlpha;
    gaze.eyeY += (ty - gaze.eyeY) * eyeAlpha;
    gaze.curX += (tx - gaze.curX) * headAlpha;
    gaze.curY += (ty - gaze.curY) * headAlpha;

    if (tx === 0 && Math.abs(gaze.eyeX) < 1e-4) gaze.eyeX = 0;
    if (ty === 0 && Math.abs(gaze.eyeY) < 1e-4) gaze.eyeY = 0;
    if (tx === 0 && Math.abs(gaze.curX) < 1e-4) gaze.curX = 0;
    if (ty === 0 && Math.abs(gaze.curY) < 1e-4) gaze.curY = 0;

    const { eyeX: ex, eyeY: ey, curX: hx, curY: hy } = gaze;
    if (ex === 0 && ey === 0 && hx === 0 && hy === 0) return;

    if (gp.eyeBallX && ex !== 0) {
      const p = gp.eyeBallX;
      const base = readCoreParam(cm, p);
      const w = Math.min(1, Math.abs(ex));
      const target = ex >= 0 ? ex * p.max : Math.abs(ex) * p.min;
      writeCoreParam(cm, p, base * (1 - w) + target);
    }
    if (gp.eyeBallY && ey !== 0) {
      const p = gp.eyeBallY;
      const base = readCoreParam(cm, p);
      const w = Math.min(1, Math.abs(ey));
      const target = ey >= 0 ? ey * p.max : Math.abs(ey) * p.min;
      writeCoreParam(cm, p, base * (1 - w) + target);
    }
    if (gp.angleX && hx !== 0) {
      const p = gp.angleX;
      const base = readCoreParam(cm, p);
      const scale = (p.max - p.min) / 60;
      writeCoreParam(cm, p, base * (1 - 0.35 * Math.abs(hx)) + hx * 28 * scale);
    }
    if (gp.angleY && hy !== 0) {
      const p = gp.angleY;
      const base = readCoreParam(cm, p);
      const scale = (p.max - p.min) / 60;
      writeCoreParam(cm, p, base * (1 - 0.45 * Math.abs(hy)) + hy * 26 * scale);
    }
    if (gp.angleZ && (hx !== 0 || hy !== 0)) {
      const p = gp.angleZ;
      const base = readCoreParam(cm, p);
      const scale = (p.max - p.min) / 60;
      writeCoreParam(cm, p, base + hx * hy * -12 * scale);
    }
    if (gp.bodyAngleX && hx !== 0) {
      const p = gp.bodyAngleX;
      const base = readCoreParam(cm, p);
      const scale = (p.max - p.min) / 20;
      writeCoreParam(cm, p, base * (1 - 0.25 * Math.abs(hx)) + hx * 8 * scale);
    }
    if (gp.bodyAngleY && hy !== 0) {
      const p = gp.bodyAngleY;
      const base = readCoreParam(cm, p);
      const scale = (p.max - p.min) / 20;
      writeCoreParam(cm, p, base + hy * 4 * scale);
    }
  }

  _applyPoseTransition(cm, dt, now) {
    const nParams = this.paramList.length;
    const tr = this._poseTransition;

    if (!tr) {
      for (let i = 0; i < nParams; i++) {
        const prev = this._blendedPoseValues[i];
        const raw = this._rawMotionValues[i];
        this._poseVelocities[i] = dt > 0 ? (raw - prev) / dt : 0;
        this._blendedPoseValues[i] = raw;
      }
      return;
    }

    const elapsed = Math.max(0, now - tr.startMs);
    const holdMs = Math.max(0, tr.holdMs || 0);

    // Trigger Stage-2 exhale sigh & natural blink mask the exact moment afterglow hold finishes
    if (!tr.stage2Triggered && elapsed >= holdMs) {
      tr.stage2Triggered = true;
      if (tr.exhaleOnRelease) {
        this.triggerExhaleSettle(tr.exhaleOnRelease);
      }
      if (tr.blinkOnRelease) {
        this.triggerSoftBlink(tr.blinkOnRelease);
      }
    }

    if (tr.mode === 'scurve') {
      let eBody = 0;
      let eHead = 0;
      let eFace = 0;
      const preBody = tr.bodyPreRelax || 0;
      const preFace = tr.facePreRelax || 0;

      if (elapsed < holdMs && holdMs > 0) {
        // Stage 1 Afterglow Hold: body subtly begins loosening tension while facial mood lingers!
        const uHold = clamp(elapsed / holdMs, 0, 1);
        const sHold = easeSmoothstep(uHold);
        eBody = preBody * sHold;
        eHead = preBody * 0.8 * sHold;
        eFace = preFace * sHold;
      } else {
        // Stage 2 Smooth S-Curve Settle
        const post = Math.max(0, elapsed - holdMs);
        const uBody = clamp(post / Math.max(1, tr.bodyDurationMs), 0, 1);
        const uHead = clamp(post / Math.max(1, tr.headDurationMs || tr.bodyDurationMs), 0, 1);
        const uFace = clamp(post / Math.max(1, tr.faceDurationMs || tr.bodyDurationMs), 0, 1);
        eBody = preBody + (1 - preBody) * evalEase(uBody, tr.curve);
        eHead = preBody * 0.8 + (1 - preBody * 0.8) * evalEase(uHead, tr.curve);
        eFace = preFace + (1 - preFace) * evalEase(uFace, tr.curve);
      }

      // Discrete hand/eye/mouth mesh selectors switch atomically at midpoint (zero ghost mesh overlap)
      const eDiscrete = easeSmoothstep(clamp((eBody - 0.46) / 0.08, 0, 1));

      for (let i = 0; i < nParams; i++) {
        const p = this.paramList[i];
        const raw = this._rawMotionValues[i];
        let out = raw;
        if (p.role === 'bypass' || (p.role === 'physics' && this.physicsEnabled)) {
          out = raw;
        } else if (p.role === 'discrete') {
          out = eDiscrete < 0.5 ? tr.snapshot[i] : raw;
        } else if (p.role === 'face') {
          out = lerp(tr.snapshot[i], raw, eFace);
        } else if (p.role === 'head') {
          out = lerp(tr.snapshot[i], raw, eHead);
        } else {
          out = lerp(tr.snapshot[i], raw, eBody);
        }
        this._poseVelocities[i] = dt > 0 ? (out - this._blendedPoseValues[i]) / dt : 0;
        this._blendedPoseValues[i] = out;
        if (out !== raw) writeCoreParam(cm, p, out);
      }

      const post = elapsed - holdMs;
      const maxDur = Math.max(
        tr.bodyDurationMs || 0,
        tr.headDurationMs || 0,
        tr.faceDurationMs || 0,
      );
      if (post >= maxDur) {
        this._poseTransition = null;
      }
      return;
    }

    // tr.mode === 'spring' (Closed-form Critically-Damped Spring Inertialization)
    if (elapsed < holdMs && holdMs > 0) {
      // Hold Stage 1 before releasing spring damper
      const uHold = clamp(elapsed / holdMs, 0, 1);
      const sHold = easeSmoothstep(uHold);
      const eBody = (tr.bodyPreRelax || 0) * sHold;
      const eFace = (tr.facePreRelax || 0) * sHold;
      for (let i = 0; i < nParams; i++) {
        const p = this.paramList[i];
        const raw = this._rawMotionValues[i];
        let out = raw;
        if (p.role === 'bypass' || (p.role === 'physics' && this.physicsEnabled)) {
          out = raw;
        } else if (p.role === 'discrete') {
          out = tr.snapshot[i];
        } else if (p.role === 'face') {
          out = lerp(tr.snapshot[i], raw, eFace);
        } else {
          out = lerp(tr.snapshot[i], raw, eBody);
        }
        this._poseVelocities[i] = dt > 0 ? (out - this._blendedPoseValues[i]) / dt : 0;
        this._blendedPoseValues[i] = out;
        if (out !== raw) writeCoreParam(cm, p, out);
      }
      return;
    }

    if (tr.pendingInit) {
      tr.pendingInit = false;
      tr.releaseStartMs = now;
      tr.discreteSnapshot = new Float32Array(this._blendedPoseValues);
      for (let i = 0; i < nParams; i++) {
        const p = this.paramList[i];
        if (
          p.role === 'bypass' ||
          p.role === 'discrete' ||
          (p.role === 'physics' && this.physicsEnabled)
        ) {
          this._springOffsets[i] = 0;
          this._springOffsetVels[i] = 0;
        } else {
          this._springOffsets[i] = this._blendedPoseValues[i] - this._rawMotionValues[i];
          this._springOffsetVels[i] = this._poseVelocities[i];
        }
      }
    }

    const omegaBody = 5.8 / Math.max(0.14, tr.bodySettleMs / 1000);
    const omegaHead = 5.8 / Math.max(0.14, tr.headSettleMs / 1000);
    const omegaFace = 5.8 / Math.max(0.14, tr.faceSettleMs / 1000);
    const postReleaseMs = Math.max(0, now - (tr.releaseStartMs || now));
    const uDisc = clamp(postReleaseMs / Math.max(1, tr.discreteDurationMs), 0, 1);
    const eDisc = easeSmoothstep(clamp((uDisc - 0.42) / 0.08, 0, 1));
    let maxResidual = 0;

    for (let i = 0; i < nParams; i++) {
      const p = this.paramList[i];
      const raw = this._rawMotionValues[i];
      let out = raw;
      if (p.role === 'bypass' || (p.role === 'physics' && this.physicsEnabled)) {
        out = raw;
      } else if (p.role === 'discrete') {
        out = (uDisc < 1 && eDisc < 0.5) ? tr.discreteSnapshot[i] : raw;
        if (uDisc < 1) maxResidual = Math.max(maxResidual, 1 - uDisc);
      } else {
        const omega =
          p.role === 'head' ? omegaHead : p.role === 'face' ? omegaFace : omegaBody;
        const s = stepCriticallyDampedSpring(
          this._springOffsets[i],
          this._springOffsetVels[i],
          omega,
          dt,
        );
        this._springOffsets[i] = s.x;
        this._springOffsetVels[i] = s.v;
        maxResidual = Math.max(maxResidual, Math.abs(s.x));
        out = clamp(raw + s.x, p.min, p.max);
      }
      this._poseVelocities[i] = dt > 0 ? (out - this._blendedPoseValues[i]) / dt : 0;
      this._blendedPoseValues[i] = out;
      if (out !== raw) writeCoreParam(cm, p, out);
    }

    if (maxResidual < 5e-4) {
      this._poseTransition = null;
    }
  }

  _updateAndApplyOverlays(cm, dt) {
    this._lastCoreModel = cm || this._lastCoreModel || null;
    if (this._boundParamTables && this.overlaySlots.size === 0 && this._readCoreParam === defaultReadCoreParam && this._writeCoreParam === defaultWriteCoreParam) {
      const iLight = this._hotParamIdx[HOT_LIGHT];
      if (iLight >= 0) {
        const vals = cm && cm._model && cm._model.parameters && cm._model.parameters.values;
        const baseLight = this._readParamByCoreIndex(cm, vals, iLight);
        if (baseLight > 0) {
          this._writeParamByCoreIndex(cm, vals, iLight, 0);
        }
      }
      return;
    }
    const rp = this._readCoreParam || defaultReadCoreParam;
    const wp = this._writeCoreParam || defaultWriteCoreParam;
    stepOverlaysAndLightGate({
      cm,
      dt,
      paramMap: this.paramMap,
      overlaySlots: this.overlaySlots,
      readParam: rp,
      writeParam: wp,
    });
  }

  _clampParamLightSafety(cm) {
    this._lastCoreModel = cm || this._lastCoreModel || null;
    if (this._boundParamTables && this._readCoreParam === defaultReadCoreParam && this._writeCoreParam === defaultWriteCoreParam) {
      const iLight = this._hotParamIdx[HOT_LIGHT];
      if (iLight < 0) return 0;
      const vals = cm && cm._model && cm._model.parameters && cm._model.parameters.values;
      const cur = this._readParamByCoreIndex(cm, vals, iLight);
      const hi = Math.min(this._paramMaxs[iLight], PARAM_LIGHT_SAFE_MAX);
      const lo = Math.max(0, this._paramMins[iLight]);
      const clamped = clamp(cur, lo, hi);
      if (clamped !== cur) {
        this._writeParamByCoreIndex(cm, vals, iLight, clamped);
      }
      return clamped;
    }
    const rp = this._readCoreParam || defaultReadCoreParam;
    const wp = this._writeCoreParam || defaultWriteCoreParam;
    return clampParamLightSafety(cm, this.paramMap, rp, wp);
  }

  _isAutoEyeBlinkSuppressed(motionName = null) {
    const playingName =
      typeof this.playingMotion === 'string'
        ? this.playingMotion
        : (this.playingMotion && this.playingMotion.name) || null;
    const desiredName =
      typeof this._desiredMotion === 'string'
        ? this._desiredMotion
        : (this._desiredMotion && this._desiredMotion.name) || null;
    const activeName = motionName || playingName || desiredName || null;
    return shouldSuppressAutoEyeBlink(activeName, this.directorConfig);
  }

  triggerSoftBlink({ delayMs = 45, closeMs = 75, holdMs = 45, openMs = 170 } = {}) {
    if (!this.eyeBlinkEnabled || this._isAutoEyeBlinkSuppressed()) {
      this._blinkMask = null;
      return;
    }
    this._blinkMask = { startMs: nowClockMs(), delayMs, closeMs, holdMs, openMs };
  }

  triggerExhaleSettle({
    durationMs = 1200,
    breathPeak = 0.26,
    shoulderDrop = -1.6,
    headNod = -1.2,
  } = {}) {
    this._exhaleMod = { startMs: nowClockMs(), durationMs, breathPeak, shoulderDrop, headNod };
  }

  setAnticipationActive(active) {
    const allowAnticipation = this.choreography.settleStyle === 'spring_inertia';
    this._anticipation.target = active && allowAnticipation ? 1 : 0;
  }

  _applyTransitionModulators(cm, dt, now) {
    // 1. Pre-speech thinking / inhale anticipation (Template C / spring_inertia)
    if (this._anticipation.weight > 1e-3 || this._anticipation.target > 0) {
      const alpha = 1 - Math.exp(-(this._anticipation.target > 0 ? 5.5 : 8.5) * dt);
      this._anticipation.weight += (this._anticipation.target - this._anticipation.weight) * alpha;
      if (this._anticipation.target === 0 && this._anticipation.weight < 1e-3) {
        this._anticipation.weight = 0;
      } else {
        this._anticipation.phase += dt * 2.1;
        const w = this._anticipation.weight;
        const gp = this.gaze.params;
        if (gp?.angleZ) {
          writeCoreParam(
            cm,
            gp.angleZ,
            readCoreParam(cm, gp.angleZ) + (2.6 + Math.sin(this._anticipation.phase) * 0.8) * w,
          );
        }
        if (gp?.angleY) {
          writeCoreParam(cm, gp.angleY, readCoreParam(cm, gp.angleY) + 1.6 * w);
        }
        if (gp?.breath) {
          writeCoreParam(cm, gp.breath, clamp(readCoreParam(cm, gp.breath) + 0.16 * w, 0, 1));
        }
      }
    }

    // 2. Post-speech gentle exhale swell & soft shoulder relaxation (Template B & C)
    if (this._exhaleMod) {
      const u = (now - this._exhaleMod.startMs) / Math.max(1, this._exhaleMod.durationMs);
      if (u >= 1) {
        this._exhaleMod = null;
      } else if (u > 0) {
        const env = Math.sin(Math.PI * Math.pow(u, 0.72));
        if (this._boundParamTables) {
          const vals = cm && cm._model && cm._model.parameters && cm._model.parameters.values;
          const hot = this._hotParamIdx;
          const iBreath = hot[HOT_GAZE_BREATH];
          const iShoulder = hot[HOT_SHOLDER_POSITION];
          const iAngleY = hot[HOT_GAZE_ANGLE_Y];
          if (iBreath >= 0) {
            this._writeParamByCoreIndex(cm, vals, iBreath, this._readParamByCoreIndex(cm, vals, iBreath) + this._exhaleMod.breathPeak * env);
          }
          if (iShoulder >= 0) {
            this._writeParamByCoreIndex(cm, vals, iShoulder, this._readParamByCoreIndex(cm, vals, iShoulder) + this._exhaleMod.shoulderDrop * env);
          }
          if (iAngleY >= 0) {
            this._writeParamByCoreIndex(cm, vals, iAngleY, this._readParamByCoreIndex(cm, vals, iAngleY) + this._exhaleMod.headNod * env);
          }
        } else {
          const pBreath = this.gaze.params?.breath;
          const pShoulderPos = this.paramMap.get('PARAM_SHOLDER_POSITION');
          const pAngleY = this.gaze.params?.angleY;
          if (pBreath) {
            writeCoreParam(cm, pBreath, readCoreParam(cm, pBreath) + this._exhaleMod.breathPeak * env);
          }
          if (pShoulderPos) {
            writeCoreParam(
              cm,
              pShoulderPos,
              readCoreParam(cm, pShoulderPos) + this._exhaleMod.shoulderDrop * env,
            );
          }
          if (pAngleY) {
            writeCoreParam(cm, pAngleY, readCoreParam(cm, pAngleY) + this._exhaleMod.headNod * env);
          }
        }
      }
    }

    // 3. Natural soft transition blink mask (multiplicative envelope preserves wide/closed eyes)
    if (this._isAutoEyeBlinkSuppressed()) {
      this._blinkMask = null;
    } else if (this._blinkMask && this.eyeBlinkEnabled) {
      const t = now - this._blinkMask.startMs - this._blinkMask.delayMs;
      const { closeMs, holdMs, openMs } = this._blinkMask;
      const total = closeMs + holdMs + openMs;
      if (t >= total) {
        this._blinkMask = null;
      } else if (t >= 0) {
        let factor = 1;
        if (t < closeMs) {
          const u = t / Math.max(1, closeMs);
          factor = 1 - u * u;
        } else if (t < closeMs + holdMs) {
          factor = 0;
        } else {
          const u = (t - closeMs - holdMs) / Math.max(1, openMs);
          factor = 1 - Math.pow(1 - u, 3);
        }
        if (this._boundParamTables) {
          const vals = cm && cm._model && cm._model.parameters && cm._model.parameters.values;
          const iL = this._hotParamIdx[HOT_EYE_L_OPEN];
          const iR = this._hotParamIdx[HOT_EYE_R_OPEN];
          if (iL >= 0) this._writeParamByCoreIndex(cm, vals, iL, this._readParamByCoreIndex(cm, vals, iL) * factor);
          if (iR >= 0) this._writeParamByCoreIndex(cm, vals, iR, this._readParamByCoreIndex(cm, vals, iR) * factor);
        } else {
          for (const id of EYE_BLINK_PARAM_IDS) {
            const p = this.paramMap.get(id);
            if (p) writeCoreParam(cm, p, readCoreParam(cm, p) * factor);
          }
        }
      }
    }
  }

  setRehearsalSpeechState({ speaking = false, mouthOverride = null } = {}) {
    this._rehearsalSpeaking = Boolean(speaking);
    this._rehearsalMouthOverride = mouthOverride;
  }

  _applyLipSync(cm, dt, nowMs = nowClockMs()) {
    this._lastCoreModel = cm || this._lastCoreModel || null;
    const speakingNow = this._isCurrentlySpeaking();
    let res =
      this.lipSyncEngine && typeof this.lipSyncEngine.update === 'function'
        ? this.lipSyncEngine.update(dt, Boolean(this.isSpeakingFn && this.isSpeakingFn()))
        : null;

    if (this._rehearsalMouthOverride) {
      res = this._rehearsalMouthOverride;
    }

    const vals = cm && cm._model && cm._model.parameters && cm._model.parameters.values;
    const useBound = this._boundParamTables;
    const hot = this._hotParamIdx;
    const mp = this.mouthParams;

    let iOpenY = -1;
    let iForm = -1;
    let iScale = -1;
    let iScaleY = -1;
    let iPosY = -1;
    let iMouth01 = -1;
    let iMouth02 = -1;
    let pOpenY = null;
    let pForm = null;
    let pScale = null;
    let pScaleY = null;
    let pPosY = null;
    let pMouth01 = null;
    let pMouth02 = null;

    let baseOpenY = 0;
    let baseForm = 0;
    let baseScale = 0;
    let baseScaleY = 0;
    let basePosY = 0;

    if (useBound) {
      iOpenY = hot[HOT_MOUTH_OPEN_Y];
      iForm = hot[HOT_MOUTH_FORM_01];
      iScale = hot[HOT_MOUTH_SCALE];
      iScaleY = hot[HOT_MOUTH_SCALE_Y];
      iPosY = hot[HOT_MOUTH_POS_Y];
      iMouth01 = hot[HOT_MOUTH_01];
      iMouth02 = hot[HOT_MOUTH_02];
      baseOpenY = this._readParamByCoreIndex(cm, vals, iOpenY);
      baseForm = this._readParamByCoreIndex(cm, vals, iForm);
      baseScale = this._readParamByCoreIndex(cm, vals, iScale);
      baseScaleY = this._readParamByCoreIndex(cm, vals, iScaleY);
      basePosY = this._readParamByCoreIndex(cm, vals, iPosY);
    } else {
      pOpenY = mp.PARAM_MOUTH_OPEN_Y || this.paramMap.get('PARAM_MOUTH_OPEN_Y') || null;
      pForm = mp.PARAM_MOUTH_FORM_01 || this.paramMap.get('PARAM_MOUTH_FORM_01') || null;
      pScale = mp.PARAM_MOUTH_SCALE || this.paramMap.get('PARAM_MOUTH_SCALE') || null;
      pScaleY = mp.PARAM_MOUTH_SCALE_Y || this.paramMap.get('PARAM_MOUTH_SCALE_Y') || null;
      pPosY = mp.PARAM_MOUTH_POS_Y || this.paramMap.get('PARAM_MOUTH_POS_Y') || null;
      pMouth01 = mp.PARAM_MOUTH_01 || this.paramMap.get('PARAM_MOUTH_01') || null;
      pMouth02 = mp.PARAM_MOUTH_02 || this.paramMap.get('PARAM_MOUTH_02') || null;
      baseOpenY = readCoreParam(cm, pOpenY);
      baseForm = readCoreParam(cm, pForm);
      baseScale = readCoreParam(cm, pScale);
      baseScaleY = readCoreParam(cm, pScaleY);
      basePosY = readCoreParam(cm, pPosY);
    }

    const isSpeakingRes = Boolean(res && res.speaking);
    const hasExplicitWeight = Boolean(
      res && res.blendWeight !== undefined && res.blendWeight !== null,
    );
    const w = res
      ? (hasExplicitWeight ? clamp(Number(res.blendWeight) || 0, 0, 1) : (isSpeakingRes ? 1.0 : 0.0))
      : 0;
    const tp = res && (res.params || res.targetParams) ? (res.params || res.targetParams) : null;
    const hasOpenTarget = Boolean(tp && Number.isFinite(tp.PARAM_MOUTH_OPEN_Y));
    const lipActive = Boolean(
      tp && (w > 0.002 || (isSpeakingRes && hasOpenTarget && tp.PARAM_MOUTH_OPEN_Y > 0.002)),
    );

    const openDef = useBound && iOpenY >= 0 ? this._paramDefs[iOpenY] : (pOpenY ? (pOpenY.def || 0) : 0);
    const effectiveBaseOpenY =
      !this._poseBuffersPrimed &&
      this._lipSyncWasActive &&
      Math.abs(baseOpenY - this._prevAppliedOpenY) < 1e-4
        ? openDef
        : baseOpenY;

    if (lipActive) {
      if (useBound) {
        this._writeParamByCoreIndex(cm, vals, iMouth01, 1.0);
        this._writeParamByCoreIndex(cm, vals, iMouth02, 0.0);
      } else {
        if (pMouth01) writeCoreParam(cm, pMouth01, 1.0);
        if (pMouth02) writeCoreParam(cm, pMouth02, 0.0);
      }

      if (hasOpenTarget) {
        const outOpenY = computeLipSyncMouthOpenY({
          baseOpenY: effectiveBaseOpenY,
          targetOpenY: tp.PARAM_MOUTH_OPEN_Y,
          blendWeight: w,
          speaking: isSpeakingRes,
          prevBlendWeight: this._prevLipBlendWeight,
        });
        if (useBound) {
          this._writeParamByCoreIndex(cm, vals, iOpenY, outOpenY);
        } else if (pOpenY) {
          writeCoreParam(cm, pOpenY, outOpenY);
        }
        this._prevAppliedOpenY = outOpenY;
      }
      if (Number.isFinite(tp.PARAM_MOUTH_FORM_01)) {
        const formTarget = clamp(tp.PARAM_MOUTH_FORM_01 + baseForm * 0.2, -2.0, 2.0);
        const outForm = lerp(baseForm, formTarget, w);
        if (useBound) {
          this._writeParamByCoreIndex(cm, vals, iForm, outForm);
        } else if (pForm) {
          writeCoreParam(cm, pForm, outForm);
        }
      }
      if (Number.isFinite(tp.PARAM_MOUTH_SCALE)) {
        const outScale = lerp(baseScale, tp.PARAM_MOUTH_SCALE, w);
        if (useBound) {
          this._writeParamByCoreIndex(cm, vals, iScale, outScale);
        } else if (pScale) {
          writeCoreParam(cm, pScale, outScale);
        }
      }
      if (Number.isFinite(tp.PARAM_MOUTH_SCALE_Y)) {
        const outScaleY = lerp(baseScaleY, tp.PARAM_MOUTH_SCALE_Y, w);
        if (useBound) {
          this._writeParamByCoreIndex(cm, vals, iScaleY, outScaleY);
        } else if (pScaleY) {
          writeCoreParam(cm, pScaleY, outScaleY);
        }
      }
      if (Number.isFinite(tp.PARAM_MOUTH_POS_Y)) {
        const outPosY = lerp(basePosY, tp.PARAM_MOUTH_POS_Y, w);
        if (useBound) {
          this._writeParamByCoreIndex(cm, vals, iPosY, outPosY);
        } else if (pPosY) {
          writeCoreParam(cm, pPosY, outPosY);
        }
      }
      this._lipSyncWasActive = true;
    } else if (this._lipSyncWasActive) {
      if (
        !this._poseBuffersPrimed &&
        tp &&
        hasOpenTarget &&
        Math.abs(baseOpenY - this._prevAppliedOpenY) < 1e-4
      ) {
        const settleOpenY = clamp(tp.PARAM_MOUTH_OPEN_Y, 0, 1) * w + openDef * (1 - w);
        if (useBound) {
          this._writeParamByCoreIndex(cm, vals, iOpenY, settleOpenY);
        } else if (pOpenY) {
          writeCoreParam(cm, pOpenY, settleOpenY);
        }
      }
      this._lipSyncWasActive = false;
      this._prevAppliedOpenY = openDef;
    }
    this._prevLipBlendWeight = w;

    // Subtle talking head micro-motion
    const targetEnergy =
      this.talkMotionEnabled && res && w > 0.01 ? clamp(res.volume || 0, 0, 1) * w : 0;
    const energyAlpha = 1 - Math.exp(-(targetEnergy > this._talkEnergySmooth ? 12.0 : 5.5) * dt);
    this._talkEnergySmooth += (targetEnergy - this._talkEnergySmooth) * energyAlpha;
    if (this._talkEnergySmooth > 0.004 && (useBound || this.gaze.params)) {
      this._talkPhase += dt * (4.6 + this._talkEnergySmooth * 2.4);
      const e = this._talkEnergySmooth;
      if (useBound) {
        const iAngY = hot[HOT_GAZE_ANGLE_Y];
        const iAngZ = hot[HOT_GAZE_ANGLE_Z];
        const iBrth = hot[HOT_GAZE_BREATH];
        if (iAngY >= 0) {
          this._writeParamByCoreIndex(
            cm,
            vals,
            iAngY,
            this._readParamByCoreIndex(cm, vals, iAngY) + Math.sin(this._talkPhase) * 2.4 * e,
          );
        }
        if (iAngZ >= 0) {
          this._writeParamByCoreIndex(
            cm,
            vals,
            iAngZ,
            this._readParamByCoreIndex(cm, vals, iAngZ) +
              Math.sin(this._talkPhase * 0.67 + 0.9) * 1.6 * e,
          );
        }
        if (iBrth >= 0) {
          this._writeParamByCoreIndex(
            cm,
            vals,
            iBrth,
            clamp(this._readParamByCoreIndex(cm, vals, iBrth) + 0.14 * e, 0, 1),
          );
        }
      } else if (this.gaze.params) {
        const gp = this.gaze.params;
        if (gp.angleY) {
          const cur = readCoreParam(cm, gp.angleY);
          writeCoreParam(cm, gp.angleY, cur + Math.sin(this._talkPhase) * 2.4 * e);
        }
        if (gp.angleZ) {
          const cur = readCoreParam(cm, gp.angleZ);
          writeCoreParam(cm, gp.angleZ, cur + Math.sin(this._talkPhase * 0.67 + 0.9) * 1.6 * e);
        }
        if (gp.breath) {
          const cur = readCoreParam(cm, gp.breath);
          writeCoreParam(cm, gp.breath, clamp(cur + 0.14 * e, 0, 1));
        }
      }
    }

    this.lastLipSync = res;
    const lm = this.lastAppliedMouth;
    if (useBound) {
      lm.PARAM_MOUTH_OPEN_Y = round4(this._readParamByCoreIndex(cm, vals, iOpenY));
      lm.PARAM_MOUTH_FORM_01 = round4(this._readParamByCoreIndex(cm, vals, iForm));
      lm.PARAM_MOUTH_SCALE = round4(this._readParamByCoreIndex(cm, vals, iScale));
      lm.PARAM_MOUTH_SCALE_Y = round4(this._readParamByCoreIndex(cm, vals, iScaleY));
      lm.PARAM_MOUTH_POS_Y = round4(this._readParamByCoreIndex(cm, vals, iPosY));
      lm.PARAM_MOUTH_01 = round4(this._readParamByCoreIndex(cm, vals, iMouth01));
      lm.PARAM_MOUTH_02 = round4(this._readParamByCoreIndex(cm, vals, iMouth02));
    } else {
      lm.PARAM_MOUTH_OPEN_Y = round4(readCoreParam(cm, pOpenY));
      lm.PARAM_MOUTH_FORM_01 = round4(readCoreParam(cm, pForm));
      lm.PARAM_MOUTH_SCALE = round4(readCoreParam(cm, pScale));
      lm.PARAM_MOUTH_SCALE_Y = round4(readCoreParam(cm, pScaleY));
      lm.PARAM_MOUTH_POS_Y = round4(readCoreParam(cm, pPosY));
      lm.PARAM_MOUTH_01 = round4(readCoreParam(cm, pMouth01));
      lm.PARAM_MOUTH_02 = round4(readCoreParam(cm, pMouth02));
    }

    const speakingStateChanged = speakingNow !== this._wasSpeaking;
    this._wasSpeaking = speakingNow;

    if (
      typeof this.onLipSyncFrame === 'function' &&
      (speakingStateChanged || nowMs - this._lastTelemetryMs >= 33)
    ) {
      this._lastTelemetryMs = nowMs;
      this.onLipSyncFrame(res, this.lastAppliedMouth, speakingNow);
    }
  }

  // --- Choreography & Preview Lab Public Controls ---

  setMotionTemplate(templateId) {
    const tpl = MOTION_TEMPLATES[templateId];
    if (!tpl) return this.getChoreographyState();
    this.choreography = {
      ...this.choreography,
      templateId: tpl.id,
      isCustom: false,
      idleStyle: tpl.idleStyle,
      settleStyle: tpl.settleStyle,
      microAmp: tpl.microAmp,
      breezeAmp: tpl.breezeAmp,
      afterglowMs: tpl.afterglowMs,
      transitionMs: tpl.transitionMs,
    };
    this._syncChoreographyRuntime();
    this._emitChoreographyChange();
    return this.getChoreographyState();
  }

  setPhysicsPreset(presetId) {
    const preset = PHYSICS_PRESETS[presetId];
    if (!preset) return this.getChoreographyState();
    this.choreography.physicsPreset = preset.id;
    this.choreography.physicsGain = preset.defaultPhysicsGain;
    this._syncChoreographyRuntime();
    this._emitChoreographyChange();
    return this.getChoreographyState();
  }

  setChoreographyTuning(partial = {}) {
    if (!partial || typeof partial !== 'object') return this.getChoreographyState();
    let changed = false;
    let motionFieldsChanged = false;

    if (typeof partial.idleStyle === 'string' && VALID_IDLE_STYLES.has(partial.idleStyle)) {
      if (this.choreography.idleStyle !== partial.idleStyle) {
        this.choreography.idleStyle = partial.idleStyle;
        changed = true;
        motionFieldsChanged = true;
      }
    }
    if (typeof partial.settleStyle === 'string' && VALID_SETTLE_STYLES.has(partial.settleStyle)) {
      if (this.choreography.settleStyle !== partial.settleStyle) {
        this.choreography.settleStyle = partial.settleStyle;
        changed = true;
        motionFieldsChanged = true;
      }
    }
    if (
      typeof partial.physicsPreset === 'string' &&
      VALID_PHYSICS_PRESET_IDS.has(partial.physicsPreset)
    ) {
      if (this.choreography.physicsPreset !== partial.physicsPreset) {
        this.choreography.physicsPreset = partial.physicsPreset;
        changed = true;
      }
    }
    if (Number.isFinite(Number(partial.microAmp))) {
      const v = Number(clamp(Number(partial.microAmp), 0, 1.8).toFixed(2));
      if (this.choreography.microAmp !== v) {
        this.choreography.microAmp = v;
        changed = true;
        motionFieldsChanged = true;
      }
    }
    if (Number.isFinite(Number(partial.breezeAmp))) {
      const v = Number(clamp(Number(partial.breezeAmp), 0, 1.8).toFixed(2));
      if (this.choreography.breezeAmp !== v) {
        this.choreography.breezeAmp = v;
        changed = true;
        motionFieldsChanged = true;
      }
    }
    if (Number.isFinite(Number(partial.physicsGain))) {
      const v = Number(clamp(Number(partial.physicsGain), 0, 1.8).toFixed(2));
      if (this.choreography.physicsGain !== v) {
        this.choreography.physicsGain = v;
        changed = true;
      }
    }
    if (Number.isFinite(Number(partial.afterglowMs))) {
      const v = Math.round(clamp(Number(partial.afterglowMs), 0, 2000));
      if (this.choreography.afterglowMs !== v) {
        this.choreography.afterglowMs = v;
        changed = true;
        motionFieldsChanged = true;
      }
    }
    if (Number.isFinite(Number(partial.transitionMs))) {
      const v = Math.round(clamp(Number(partial.transitionMs), 0, 2600));
      if (this.choreography.transitionMs !== v) {
        this.choreography.transitionMs = v;
        changed = true;
        motionFieldsChanged = true;
      }
    }

    if (changed) {
      if (motionFieldsChanged) {
        let matchedId = null;
        for (const tpl of Object.values(MOTION_TEMPLATES)) {
          if (
            tpl.idleStyle === this.choreography.idleStyle &&
            tpl.settleStyle === this.choreography.settleStyle &&
            Math.abs(tpl.microAmp - this.choreography.microAmp) < 1e-3 &&
            Math.abs(tpl.breezeAmp - this.choreography.breezeAmp) < 1e-3 &&
            tpl.afterglowMs === this.choreography.afterglowMs &&
            tpl.transitionMs === this.choreography.transitionMs
          ) {
            matchedId = tpl.id;
            break;
          }
        }
        if (matchedId) {
          this.choreography.templateId = matchedId;
          this.choreography.isCustom = false;
        } else {
          this.choreography.isCustom = true;
        }
      }
      this._syncChoreographyRuntime();
      this._emitChoreographyChange();
    }
    return this.getChoreographyState();
  }

  _syncChoreographyRuntime() {
    this.idleChoreographer.setConfig(this.choreography);
    this.physicsEngine.setConfig(this.choreography);
    if (this.choreography.settleStyle !== 'spring_inertia') {
      this._anticipation.target = 0;
    }

    // Dynamically update 00_Wait_01 loop state & wake finished idle motion if switching off baseline
    if (!this.model || !this.modelMeta) return;
    const idleName = this.modelMeta.idleMotion || '00_Wait_01';
    const idleItem = (this.modelMeta.motions || []).find((m) => m.name === idleName);
    if (!idleItem) return;
    const mm = this.model.internalModel?.motionManager;
    const cached = mm?.motionGroups?.['']?.[idleItem.index];
    const shouldLoop = this.choreography.idleStyle !== 'none';
    if (cached && typeof cached.setIsLoop === 'function') {
      cached.setIsLoop(shouldLoop);
      if (typeof cached.setIsLoopFadeIn === 'function') {
        cached.setIsLoopFadeIn(false);
      }
    }
    if (
      shouldLoop &&
      this.playingMotion?.name === idleName &&
      mm &&
      typeof mm.isFinished === 'function' &&
      mm.isFinished()
    ) {
      this.playMotion(idleItem, {
        crossfadeMs: 600,
        mode: 'scurve',
        _preserveDirectorPlan: true,
      }).catch(() => {});
    }
  }

  getChoreographyState() {
    return {
      ...this.choreography,
      activeMicroAction: this.idleChoreographer.getActiveMicroAction(),
      activePhysicsDemo: this.physicsEngine.getActiveDemo(),
      inPoseTransition: Boolean(this._poseTransition),
    };
  }

  triggerIdleMicroAction(actionId) {
    return this.idleChoreographer.triggerMicroAction(actionId);
  }

  triggerPhysicsDemo(demoId) {
    return this.physicsEngine.triggerDemo(demoId);
  }

  getPhysicsTelemetry() {
    return this.physicsEngine.getTelemetry();
  }

  getPhysicsDemoCatalog() {
    return PHYSICS_DEMO_ACTIONS.map((x) => ({ ...x }));
  }

  getIdleMicroActionCatalog() {
    return IDLE_MICRO_ACTIONS.map((x) => ({ ...x }));
  }

  setFraming(preset = 'halfbody') {
    this.framing = preset;
    if (!this.model || !this.app) return;

    const w = this.app.renderer.width / this.app.renderer.resolution;
    const h = this.app.renderer.height / this.app.renderer.resolution;
    const im = this.model.internalModel;
    const fullScale = Math.min((w * 0.88) / im.originalWidth, (h * 0.92) / im.originalHeight);

    let scale = fullScale;
    let x = 0;
    let y = 0;

    if (preset === 'closeup') {
      scale = Math.min((h * 2.18) / im.originalHeight, (w * 1.65) / im.originalWidth);
      this.model.scale.set(scale);
      x = (w - this.model.width) / 2;
      y = h * 0.44 - this.model.height * 0.255;
    } else if (preset === 'halfbody') {
      scale = Math.min((h * 1.44) / im.originalHeight, (w * 1.18) / im.originalWidth);
      this.model.scale.set(scale);
      x = (w - this.model.width) / 2;
      y = h * 0.36 - this.model.height * 0.25;
    } else {
      scale = fullScale;
      this.model.scale.set(scale);
      x = (w - this.model.width) / 2;
      y = (h - this.model.height) / 2;
    }

    this.model.x = x;
    this.model.y = y;

    if (this.followPointer && this.gaze.pointerActive) {
      this._updateGazeTargetFromClient(this.gaze.lastClientX, this.gaze.lastClientY);
    }
  }

  cycleBackground() {
    this.stageArea.classList.remove(STAGE_BACKGROUNDS[this.bgIndex].cls);
    this.bgIndex = (this.bgIndex + 1) % STAGE_BACKGROUNDS.length;
    this.stageArea.classList.add(STAGE_BACKGROUNDS[this.bgIndex].cls);
    return STAGE_BACKGROUNDS[this.bgIndex];
  }

  setFollowPointer(enabled) {
    this.followPointer = Boolean(enabled);
    if (!this.followPointer) {
      this.gaze.targetX = 0;
      this.gaze.targetY = 0;
    }
  }

  setEyeBlink(enabled) {
    this.eyeBlinkEnabled = Boolean(enabled);
  }

  setPhysics(enabled) {
    this.physicsEnabled = Boolean(enabled);
    if (!this.physicsEnabled) {
      this.physicsEngine.notifyPoseCut();
    }
  }

  setTalkMotion(enabled) {
    this.talkMotionEnabled = Boolean(enabled);
  }

  setEmotionMap(map) {
    if (!map || typeof map !== 'object') return;
    this.directorConfig = { ...map };
    const next = { ...DEFAULT_EMOTION_MAP };
    for (const [rawKey, spec] of Object.entries(map)) {
      if (!spec || typeof spec !== 'object') continue;
      const key = String(rawKey).trim().toLowerCase();
      if (!key || !Object.prototype.hasOwnProperty.call(DEFAULT_EMOTION_MAP, key)) continue;
      next[key] = {
        label: typeof spec.label === 'string' && spec.label ? spec.label : key,
        motion: typeof spec.motion === 'string' && spec.motion ? spec.motion : '00_Wait_01',
        expression:
          typeof spec.expression === 'string' && spec.expression ? spec.expression : null,
        eyeGlow: Boolean(spec.eyeGlow),
        exprOnly: typeof spec.exprOnly === 'string' && spec.exprOnly ? spec.exprOnly : null,
      };
    }
    this.emotionMap = next;
  }

  getEmotionMap() {
    return { ...this.emotionMap };
  }

  getDirectorConfig() {
    return this.directorConfig ? { ...this.directorConfig } : null;
  }

  _buildMotionTransitionOptions({
    isReturnToNeutral = false,
    prevEmotion = 'neutral',
    immediate = false,
  } = {}) {
    const { settleStyle, afterglowMs, transitionMs } = this.choreography;
    if (immediate || settleStyle === 'instant' || transitionMs <= 0) {
      return {
        mode: 'native',
        holdMs: 0,
        crossfadeMs: immediate ? 180 : 500,
        overlayHoldMs: 0,
        overlayFadeInMs: 0,
        overlayFadeOutMs: 0,
        blinkOnStart: null,
        blinkOnRelease: null,
        exhaleOnRelease: null,
      };
    }

    if (isReturnToNeutral && prevEmotion && prevEmotion !== 'neutral') {
      const ebb = EMOTION_EBB_PROFILES[prevEmotion] || EMOTION_EBB_PROFILES.proud;

      if (settleStyle === 'afterglow_crossfade') {
        return {
          mode: 'scurve',
          curve: 'quintic',
          holdMs: afterglowMs,
          crossfadeMs: transitionMs,
          headCrossfadeMs: Math.round(transitionMs * 0.9),
          faceCrossfadeMs: transitionMs,
          bodyPreRelax: 0.08,
          facePreRelax: 0.0,
          overlayHoldMs: afterglowMs,
          overlayFadeInMs: 320,
          overlayFadeOutMs: Math.round(transitionMs * 0.92),
          blinkOnStart: null,
          blinkOnRelease: null,
          exhaleOnRelease: null,
        };
      }

      if (settleStyle === 'two_stage_sigh') {
        const effHoldMs = Math.round(afterglowMs * ebb.holdScale);
        const effTransMs = Math.round(transitionMs * ebb.transScale);
        return {
          mode: 'scurve',
          curve: 'quintic',
          holdMs: effHoldMs,
          crossfadeMs: effTransMs,
          headCrossfadeMs: Math.round(effTransMs * 0.85),
          faceCrossfadeMs: Math.round(effTransMs * 1.18),
          bodyPreRelax: ebb.bodyPreRelax,
          facePreRelax: 0.08,
          overlayHoldMs: effHoldMs,
          overlayFadeInMs: 340,
          overlayFadeOutMs: Math.round(effTransMs * 1.05),
          blinkOnStart: null,
          blinkOnRelease: { delayMs: 55, closeMs: 78, holdMs: 46, openMs: 175 },
          exhaleOnRelease: {
            durationMs: Math.min(1400, Math.round(effTransMs * 0.85)),
            breathPeak: ebb.breathPeak,
            shoulderDrop: ebb.shoulderDrop,
            headNod: ebb.headNod,
          },
        };
      }

      // settleStyle === 'spring_inertia'
      const effHoldMs = Math.round(afterglowMs * ebb.holdScale);
      const effTransMs = Math.round(transitionMs * ebb.transScale);
      return {
        mode: 'spring',
        holdMs: effHoldMs,
        crossfadeMs: effTransMs,
        headCrossfadeMs: Math.max(460, Math.round(effTransMs * 0.68)),
        faceCrossfadeMs: Math.round(effTransMs * 1.12),
        bodyPreRelax: ebb.bodyPreRelax,
        facePreRelax: 0.06,
        overlayHoldMs: effHoldMs,
        overlayFadeInMs: 340,
        overlayFadeOutMs: Math.round(effTransMs * 1.15),
        blinkOnStart: null,
        blinkOnRelease: { delayMs: 50, closeMs: 75, holdMs: 45, openMs: 170 },
        exhaleOnRelease: {
          durationMs: Math.min(1450, Math.round(effTransMs * 0.88)),
          breathPeak: ebb.breathPeak,
          shoulderDrop: ebb.shoulderDrop,
          headNod: ebb.headNod,
        },
      };
    }

    // Inter-segment / active emotion entrance transition (0ms hold, smooth responsive morph)
    const segDur = Math.round(clamp(transitionMs * 0.60, 480, 1080));
    const isSpring = settleStyle === 'spring_inertia';
    const wantBlink =
      (settleStyle === 'two_stage_sigh' || settleStyle === 'spring_inertia') &&
      prevEmotion !== 'neutral';
    return {
      mode: isSpring ? 'spring' : 'scurve',
      curve: 'quintic',
      holdMs: 0,
      crossfadeMs: segDur,
      headCrossfadeMs: Math.max(360, Math.round(segDur * (isSpring ? 0.68 : 0.84))),
      faceCrossfadeMs: Math.max(360, Math.round(segDur * 0.78)),
      bodyPreRelax: 0,
      facePreRelax: 0,
      overlayHoldMs: 0,
      overlayFadeInMs: 320,
      overlayFadeOutMs: 440,
      blinkOnStart: wantBlink ? { delayMs: 25, closeMs: 62, holdMs: 32, openMs: 135 } : null,
      blinkOnRelease: null,
      exhaleOnRelease: null,
    };
  }

  async playMotion(motionItem, opts = {}) {
    if (!motionItem) return false;
    const preservePlan = Boolean(opts && opts._preserveDirectorPlan);
    const hadPlan = this._lastDirectorPlan !== null;
    if (!preservePlan && hadPlan) {
      this._lastDirectorPlan = null;
    }
    if (!this.model) {
      if (!preservePlan && hadPlan) {
        this._emitOverlayChange();
      }
      return false;
    }
    const seq = ++this._motionSeq;
    const im = this.model.internalModel;
    const mm = im.motionManager;

    const immediate = Boolean(opts.immediate);
    const mode = opts.mode || (immediate || this.choreography.settleStyle === 'instant' ? 'native' : 'scurve');
    const crossfadeMs = Number.isFinite(opts.crossfadeMs)
      ? opts.crossfadeMs
      : (immediate ? 180 : clamp(this.choreography.transitionMs * 0.62, 500, 1050));
    const holdMs = immediate ? 0 : Math.max(0, Number(opts.holdMs) || 0);

    let cubismMotion = null;
    if (mm && typeof mm.loadMotion === 'function') {
      try {
        cubismMotion = await mm.loadMotion('', motionItem.index);
      } catch {
        cubismMotion = null;
      }
      if (seq !== this._motionSeq) return false;
    }

    const idleName = this.modelMeta?.idleMotion || '00_Wait_01';
    const isSeamlessIdle = motionItem.category === 'idle' || motionItem.name === idleName;
    const useCustomPoseBlend =
      !immediate && mode !== 'native' && (crossfadeMs > 0 || holdMs > 0) && this._poseBuffersPrimed;

    if (cubismMotion) {
      if (isSeamlessIdle) {
        const loopIdle = this.choreography.idleStyle !== 'none';
        if (typeof cubismMotion.setIsLoop === 'function') cubismMotion.setIsLoop(loopIdle);
        if (typeof cubismMotion.setIsLoopFadeIn === 'function') cubismMotion.setIsLoopFadeIn(false);
        this.idleChoreographer.resetClockForWait01();
      } else {
        // Non-cyclic entrance+hold motions hold their final pose naturally without snapping back to t=0
        if (typeof cubismMotion.setIsLoop === 'function') cubismMotion.setIsLoop(false);
        if (typeof cubismMotion.setFadeOutTime === 'function') cubismMotion.setFadeOutTime(0);
      }
      if (typeof cubismMotion.setFadeInTime === 'function') {
        cubismMotion.setFadeInTime(useCustomPoseBlend ? 0 : clamp(crossfadeMs / 1000, 0, 2.5));
      }
    }

    this._desiredMotion = motionItem;
    this.playingMotion = motionItem;

    const suppressBlinkTarget = this._isAutoEyeBlinkSuppressed(motionItem.name);
    if (suppressBlinkTarget) {
      this._blinkMask = null;
      if (im) im.eyeBlink = undefined;
    } else if (im && this._origEyeBlink) {
      im.eyeBlink = this.eyeBlinkEnabled ? this._origEyeBlink : undefined;
    }

    if (immediate) {
      this._poseTransition = null;
      this._exhaleMod = null;
      this._blinkMask = null;
      this.physicsEngine.notifyPoseCut();
    } else if (useCustomPoseBlend) {
      const now = nowClockMs();
      const snapshot = new Float32Array(this._blendedPoseValues);
      if (mode === 'spring') {
        this._poseTransition = {
          mode: 'spring',
          snapshot,
          pendingInit: true,
          startMs: now,
          holdMs,
          bodyPreRelax: opts.bodyPreRelax || 0,
          facePreRelax: opts.facePreRelax || 0,
          bodySettleMs: crossfadeMs,
          headSettleMs: opts.headCrossfadeMs || Math.max(420, Math.round(crossfadeMs * 0.68)),
          faceSettleMs: opts.faceCrossfadeMs || crossfadeMs,
          discreteDurationMs: Math.min(Math.max(crossfadeMs, 500), 920),
          stage2Triggered: holdMs <= 0,
          blinkOnRelease: suppressBlinkTarget ? null : (opts.blinkOnRelease || null),
          exhaleOnRelease: opts.exhaleOnRelease || null,
        };
      } else {
        this._poseTransition = {
          mode: 'scurve',
          snapshot,
          startMs: now,
          holdMs,
          bodyPreRelax: opts.bodyPreRelax || 0,
          facePreRelax: opts.facePreRelax || 0,
          bodyDurationMs: crossfadeMs,
          headDurationMs: opts.headCrossfadeMs || crossfadeMs,
          faceDurationMs: opts.faceCrossfadeMs || crossfadeMs,
          curve: opts.curve || 'quintic',
          stage2Triggered: holdMs <= 0,
          blinkOnRelease: suppressBlinkTarget ? null : (opts.blinkOnRelease || null),
          exhaleOnRelease: opts.exhaleOnRelease || null,
        };
      }
      if (holdMs <= 0) {
        if (opts.exhaleOnRelease) this.triggerExhaleSettle(opts.exhaleOnRelease);
        if (!suppressBlinkTarget && opts.blinkOnRelease) this.triggerSoftBlink(opts.blinkOnRelease);
      }
    } else {
      this._poseTransition = null;
    }

    if (!immediate && !suppressBlinkTarget && opts.blinkOnStart) {
      this.triggerSoftBlink(opts.blinkOnStart);
    }

    // Bypass MotionState.reserve same-index drop when restarting a motion explicitly
    if (
      mm?.state &&
      mm.state.currentGroup === '' &&
      mm.state.currentIndex === motionItem.index &&
      typeof mm.stopAllMotions === 'function'
    ) {
      mm.stopAllMotions();
    }

    await this.model.motion('', motionItem.index, 3);
    if (seq !== this._motionSeq) return false;
    if (typeof this.onMotionChange === 'function') {
      this.onMotionChange(motionItem);
    }
    if (!preservePlan) {
      this._emitOverlayChange();
    }
    return true;
  }

  async playMotionByName(name, opts = {}) {
    const m = (this.modelMeta?.motions || []).find((x) => x.name === name);
    if (!m) return false;
    return this.playMotion(m, opts);
  }

  _setOverlaySlotTarget(
    item,
    targetW,
    { fadeInMs = 320, fadeOutMs = 460, holdMs = 0, curve = 'quintic', immediate = false } = {},
  ) {
    const safeTargetW = clamp(Number.isFinite(Number(targetW)) ? Number(targetW) : 0, 0, 1);
    const instant = immediate || this.choreography.settleStyle === 'instant';
    let slot = this.overlaySlots.get(item.name);
    if (!slot) {
      if (safeTargetW <= 0) return;
      const dur = instant ? 0 : Math.max(0, fadeInMs);
      slot = {
        name: item.name,
        label: item.label || item.name,
        params: item.overlayParams || item.params || null,
        currentWeight: dur === 0 ? safeTargetW : 0,
        startWeight: dur === 0 ? safeTargetW : 0,
        targetWeight: safeTargetW,
        holdRemainMs: 0,
        elapsedMs: 0,
        durationMs: dur,
        curve,
      };
      this.overlaySlots.set(item.name, slot);
      return;
    }

    if (instant) {
      if (safeTargetW <= 0) {
        this.overlaySlots.delete(item.name);
      } else {
        slot.currentWeight = safeTargetW;
        slot.startWeight = safeTargetW;
        slot.targetWeight = safeTargetW;
        slot.holdRemainMs = 0;
        slot.elapsedMs = 0;
        slot.durationMs = 0;
      }
      return;
    }

    if (Math.abs(slot.targetWeight - safeTargetW) > 1e-4) {
      slot.startWeight = slot.currentWeight;
      slot.targetWeight = safeTargetW;
      slot.holdRemainMs = safeTargetW < slot.currentWeight ? Math.max(0, holdMs) : 0;
      slot.elapsedMs = 0;
      slot.durationMs = Math.max(0, safeTargetW > slot.currentWeight ? fadeInMs : fadeOutMs);
      slot.curve = curve;
      if (slot.durationMs === 0 && slot.holdRemainMs === 0) {
        slot.currentWeight = safeTargetW;
      }
    }
  }

  _snapshotActiveOverlays() {
    const list = [];
    for (const [key, entry] of this.activeOverlays.entries()) {
      const slot = this.overlaySlots.get(key);
      const curW = slot
        ? clamp(slot.currentWeight, 0, 1)
        : clamp(entry.weight ?? entry.targetWeight ?? 0, 0, 1);
      const tgtW = slot
        ? clamp(slot.targetWeight, 0, 1)
        : clamp(entry.targetWeight ?? 0, 0, 1);
      list.push({
        name: entry.name,
        label: entry.label,
        params: entry.params,
        weight: Number(curW.toFixed(3)),
        targetWeight: Number(tgtW.toFixed(3)),
      });
    }
    return list;
  }

  _emitOverlayChange() {
    if (typeof this.onOverlayChange === 'function') {
      this.onOverlayChange(
        this._snapshotActiveOverlays(),
        this.getOverlayTelemetry(),
      );
    }
  }

  _syncActiveOverlaysView() {
    this.activeOverlays.clear();
    for (const [key, slot] of Array.from(this.overlaySlots.entries())) {
      if (slot.targetWeight > 0) {
        this.activeOverlays.set(key, {
          name: slot.name,
          label: slot.label,
          params: slot.params,
          weight: Number(clamp(slot.currentWeight, 0, 1).toFixed(3)),
          targetWeight: Number(clamp(slot.targetWeight, 0, 1).toFixed(3)),
        });
      } else if (slot.holdRemainMs <= 0 && slot.currentWeight <= 1e-4) {
        this.overlaySlots.delete(key);
      }
    }
    this._emitOverlayChange();
  }

  setExpressionOverlay(
    exprNameOrNull,
    {
      emotion = null,
      flavor = 'default',
      motion = null,
      exprWeight = 1.0,
      eyeGlow = false,
      eyeGlowWeight = null,
      fadeInMs = 320,
      fadeOutMs = 460,
      holdMs = 0,
      immediate = false,
      _preserveDirectorPlan = false,
    } = {},
  ) {
    if (!_preserveDirectorPlan) {
      this._lastDirectorPlan = null;
    }
    const expressions = this.modelMeta?.expressions || [];
    const rawTarget =
      typeof exprNameOrNull === 'string' && exprNameOrNull.trim() ? exprNameOrNull.trim() : null;
    const directEyeTarget = rawTarget === '20_Expression_Eye_01';
    const facialCandidate = directEyeTarget ? null : rawTarget;
    const hasExplicitExprW =
      exprWeight !== null &&
      exprWeight !== undefined &&
      exprWeight !== '' &&
      Number.isFinite(Number(exprWeight));
    const reqExprW = facialCandidate ? (hasExplicitExprW ? Number(exprWeight) : 1.0) : 0;
    const hasExplicitEyeW =
      eyeGlowWeight !== null &&
      eyeGlowWeight !== undefined &&
      eyeGlowWeight !== '' &&
      Number.isFinite(Number(eyeGlowWeight));
    const reqEyeW = hasExplicitEyeW
      ? Number(eyeGlowWeight)
      : (eyeGlow || directEyeTarget ? 1.0 : 0);

    const safe = sanitizeRedEyeAndFacePair({
      emotion,
      currentEmotion: this._currentEmotion || 'neutral',
      flavor,
      motion: motion || this.playingMotion?.name || '00_Wait_01',
      expression: facialCandidate,
      exprWeight: reqExprW,
      eyeGlowWeight: reqEyeW,
    });

    for (const [key, slot] of Array.from(this.overlaySlots.entries())) {
      if (key !== '20_Expression_Eye_01' && (key !== safe.expression || safe.exprWeight <= 0)) {
        this._setOverlaySlotTarget(slot, 0, { fadeInMs, fadeOutMs, holdMs, immediate });
      }
    }

    if (safe.expression && safe.exprWeight > 0) {
      const item = expressions.find((e) => e.name === safe.expression && e.overlayParams);
      if (item) {
        this._setOverlaySlotTarget(item, safe.exprWeight, {
          fadeInMs,
          fadeOutMs,
          holdMs: 0,
          immediate,
        });
      }
    }

    const eyeItem = expressions.find((e) => e.name === '20_Expression_Eye_01' && e.overlayParams);
    if (safe.eyeGlow && eyeItem) {
      this._setOverlaySlotTarget(eyeItem, safe.eyeGlowWeight, {
        fadeInMs,
        fadeOutMs,
        holdMs: 0,
        immediate,
      });
    } else {
      if (!safe.eyeGlow && this.idleChoreographer?.activeAct?.spec?.id === 'M-4_crimson_twinkle') {
        this.idleChoreographer.activeAct = null;
      }
      if (this.overlaySlots.has('20_Expression_Eye_01')) {
        // Let crimson eye glow cool down slightly more gradually like fading embers
        const eyeFadeOut = Math.round(fadeOutMs * 1.15);
        this._setOverlaySlotTarget(this.overlaySlots.get('20_Expression_Eye_01'), 0, {
          fadeInMs,
          fadeOutMs: eyeFadeOut,
          holdMs,
          immediate,
        });
      }
    }

    this._syncActiveOverlaysView();
    return Array.from(this.activeOverlays.keys());
  }

  async _preloadMotionByName(motionName) {
    if (!this.model || !motionName) return false;
    const m = (this.modelMeta?.motions || []).find((x) => x.name === motionName);
    if (!m) return false;
    const mm = this.model?.internalModel?.motionManager;
    if (mm && typeof mm.loadMotion === 'function') {
      try {
        await mm.loadMotion('', m.index);
        return true;
      } catch {
        return false;
      }
    }
    return false;
  }

  async preloadDirectorPlan(plan, { exprOnly = false } = {}) {
    if (!this.model || !plan || typeof plan !== 'object') return false;
    const effectiveExprOnly = Boolean(exprOnly || plan.exprOnly);
    const idleMotion = this.emotionMap.neutral?.motion || this.modelMeta?.idleMotion || '00_Wait_01';
    if (effectiveExprOnly) {
      if (this.playingMotion?.name === idleMotion) return true;
      return this._preloadMotionByName(idleMotion);
    }
    const targetMotion =
      typeof plan.motion === 'string' && plan.motion.trim() ? plan.motion.trim() : idleMotion;
    if (plan.bodyHeld && this.playingMotion?.name === targetMotion) {
      return true;
    }
    return this._preloadMotionByName(targetMotion);
  }

  async applyDirectorPlan(plan, { exprOnly = false, immediate = false } = {}) {
    if (!plan || typeof plan !== 'object') {
      return this.applyEmotion('neutral', { exprOnly, immediate });
    }

    const rawEmo = typeof plan.emotion === 'string' ? plan.emotion.trim().toLowerCase() : '';
    const normalizedEmotion = Object.prototype.hasOwnProperty.call(this.emotionMap, rawEmo)
      ? rawEmo
      : 'neutral';
    const outgoingEmotion =
      typeof plan.prevEmotion === 'string' && plan.prevEmotion.trim()
        ? plan.prevEmotion.trim().toLowerCase()
        : this._currentEmotion || 'neutral';
    const effectiveExprOnly = Boolean(exprOnly || plan.exprOnly);
    const idleMotion = this.emotionMap.neutral?.motion || this.modelMeta?.idleMotion || '00_Wait_01';
    const requestedMotion =
      typeof plan.motion === 'string' && plan.motion.trim() ? plan.motion.trim() : idleMotion;
    const requestedBodyHeld = Boolean(plan.bodyHeld);

    let effectiveMotion = requestedMotion;
    let shouldPlayMotion = false;
    let effectiveBodyHeld = requestedBodyHeld;

    if (effectiveExprOnly) {
      effectiveMotion = idleMotion;
      effectiveBodyHeld = true;
      shouldPlayMotion = this.playingMotion?.name !== idleMotion;
    } else if (
      requestedBodyHeld &&
      this.playingMotion?.name &&
      this.playingMotion.name === requestedMotion
    ) {
      effectiveMotion = this.playingMotion.name;
      effectiveBodyHeld = true;
      shouldPlayMotion = false;
    } else {
      effectiveMotion = requestedMotion;
      effectiveBodyHeld = false;
      const sameMotion = this.playingMotion?.name === effectiveMotion;
      shouldPlayMotion = effectiveMotion === idleMotion ? (!sameMotion || immediate) : true;
    }

    const rawExpr =
      typeof plan.expression === 'string' && plan.expression.trim()
        ? plan.expression.trim()
        : null;
    const directEyeTarget = rawExpr === '20_Expression_Eye_01';
    const facialCandidate = directEyeTarget ? null : rawExpr;
    const hasExplicitExprW =
      plan.exprWeight !== null &&
      plan.exprWeight !== undefined &&
      plan.exprWeight !== '' &&
      Number.isFinite(Number(plan.exprWeight));
    const reqExprW = facialCandidate ? (hasExplicitExprW ? Number(plan.exprWeight) : 1.0) : 0;
    const hasExplicitEyeW =
      plan.eyeGlowWeight !== null &&
      plan.eyeGlowWeight !== undefined &&
      plan.eyeGlowWeight !== '' &&
      Number.isFinite(Number(plan.eyeGlowWeight));
    const reqEyeW = hasExplicitEyeW
      ? Number(plan.eyeGlowWeight)
      : (plan.eyeGlow || directEyeTarget ? 1.0 : 0);

    const safe = sanitizeRedEyeAndFacePair({
      emotion: normalizedEmotion,
      currentEmotion: normalizedEmotion,
      flavor: plan.flavor || 'default',
      motion: effectiveMotion,
      expression: facialCandidate,
      exprWeight: reqExprW,
      eyeGlowWeight: reqEyeW,
    });

    this._currentEmotion = normalizedEmotion;
    this.setAnticipationActive(false);
    this._lastDirectorPlan = {
      ...plan,
      emotion: normalizedEmotion,
      motion: effectiveMotion,
      expression: safe.expression,
      exprWeight: safe.exprWeight,
      eyeGlow: safe.eyeGlow,
      eyeGlowWeight: safe.eyeGlowWeight,
      bodyHeld: effectiveBodyHeld,
      exprOnly: effectiveExprOnly,
    };

    const isReturnToNeutral = normalizedEmotion === 'neutral';
    const trOpts = this._buildMotionTransitionOptions({
      isReturnToNeutral,
      prevEmotion: outgoingEmotion,
      immediate,
    });

    this.setExpressionOverlay(safe.expression, {
      emotion: normalizedEmotion,
      flavor: plan.flavor || 'default',
      motion: effectiveMotion,
      exprWeight: safe.exprWeight,
      eyeGlow: safe.eyeGlow,
      eyeGlowWeight: safe.eyeGlowWeight,
      fadeInMs: trOpts.overlayFadeInMs,
      fadeOutMs: trOpts.overlayFadeOutMs,
      holdMs: trOpts.overlayHoldMs,
      immediate,
      _preserveDirectorPlan: true,
    });

    if (
      typeof plan.microAction === 'string' &&
      plan.microAction.trim() &&
      this.idleChoreographer &&
      typeof this.idleChoreographer.triggerMicroAction === 'function'
    ) {
      const microId = plan.microAction.trim();
      if (microId !== 'M-4_crimson_twinkle' || (safe.eyeGlow && safe.eyeGlowWeight > 0)) {
        this.idleChoreographer.triggerMicroAction(microId);
      } else if (this.idleChoreographer?.activeAct?.spec?.id === 'M-4_crimson_twinkle') {
        this.idleChoreographer.activeAct = null;
      }
    } else if (
      !safe.eyeGlow &&
      this.idleChoreographer?.activeAct?.spec?.id === 'M-4_crimson_twinkle'
    ) {
      this.idleChoreographer.activeAct = null;
    }

    if (shouldPlayMotion) {
      const played = await this.playMotionByName(effectiveMotion, {
        immediate,
        mode: trOpts.mode,
        curve: trOpts.curve,
        holdMs: trOpts.holdMs,
        crossfadeMs: trOpts.crossfadeMs,
        headCrossfadeMs: trOpts.headCrossfadeMs,
        faceCrossfadeMs: trOpts.faceCrossfadeMs,
        bodyPreRelax: trOpts.bodyPreRelax,
        facePreRelax: trOpts.facePreRelax,
        blinkOnStart: trOpts.blinkOnStart,
        blinkOnRelease: trOpts.blinkOnRelease,
        exhaleOnRelease: trOpts.exhaleOnRelease,
        _preserveDirectorPlan: true,
      });
      if (!played && !this.model) {
        const found = (this.modelMeta?.motions || []).find((x) => x.name === effectiveMotion);
        this.playingMotion = found || { name: effectiveMotion };
      }
      if (played || !this.model) {
        this._emitOverlayChange();
      }
    } else if (isReturnToNeutral && trOpts.exhaleOnRelease) {
      this.triggerExhaleSettle(trOpts.exhaleOnRelease);
      if (trOpts.blinkOnRelease) this.triggerSoftBlink(trOpts.blinkOnRelease);
    }

    return {
      emotion: normalizedEmotion,
      motion: this.playingMotion?.name || effectiveMotion,
      expression: safe.expression,
      exprWeight: safe.exprWeight,
      eyeGlow: safe.eyeGlow,
      eyeGlowWeight: safe.eyeGlowWeight,
      bodyHeld: effectiveBodyHeld,
      exprOnly: effectiveExprOnly,
      activeOverlays: Array.from(this.activeOverlays.keys()),
      directorPlan: this._lastDirectorPlan ? { ...this._lastDirectorPlan } : null,
    };
  }

  getCoreParamSnapshot() {
    const cm = this.model?.internalModel?.coreModel || this._lastCoreModel || null;
    const rp = this._readCoreParam || defaultReadCoreParam;
    return readCoreParamSnapshot(cm, this.paramMap, rp);
  }

  getOverlayTelemetry() {
    return {
      playingMotion: this.playingMotion?.name || null,
      currentEmotion: this._currentEmotion || 'neutral',
      activeOverlays: this._snapshotActiveOverlays(),
      directorPlan: this._lastDirectorPlan ? { ...this._lastDirectorPlan } : null,
      coreParamSnapshot: this.getCoreParamSnapshot(),
    };
  }

  async preloadEmotion(emotionKey, { exprOnly = false } = {}) {
    if (!this.model) return false;
    const raw = typeof emotionKey === 'string' ? emotionKey.trim().toLowerCase() : '';
    const normalizedKey = Object.prototype.hasOwnProperty.call(this.emotionMap, raw)
      ? raw
      : 'neutral';
    const cfg = this.emotionMap[normalizedKey] || DEFAULT_EMOTION_MAP.neutral;
    const idleMotion = this.emotionMap.neutral?.motion || '00_Wait_01';
    const targetMotion = exprOnly ? idleMotion : cfg.motion || idleMotion;
    const m = (this.modelMeta?.motions || []).find((x) => x.name === targetMotion);
    if (!m) return false;
    const mm = this.model?.internalModel?.motionManager;
    if (mm && typeof mm.loadMotion === 'function') {
      try {
        await mm.loadMotion('', m.index);
        return true;
      } catch {
        return false;
      }
    }
    return false;
  }

  async applyEmotion(
    emotionKey,
    { exprOnly = false, immediate = false, prevEmotion = null } = {},
  ) {
    const raw = typeof emotionKey === 'string' ? emotionKey.trim().toLowerCase() : '';
    const normalizedKey = Object.prototype.hasOwnProperty.call(this.emotionMap, raw)
      ? raw
      : 'neutral';
    const cfg = this.emotionMap[normalizedKey] || DEFAULT_EMOTION_MAP.neutral;
    const idleMotion = this.emotionMap.neutral?.motion || '00_Wait_01';

    const outgoingEmotion =
      typeof prevEmotion === 'string' && prevEmotion
        ? prevEmotion
        : this._currentEmotion || 'neutral';
    const hadDirectorPlan = this._lastDirectorPlan !== null;
    this._currentEmotion = normalizedKey;
    this._lastDirectorPlan = null;
    this.setAnticipationActive(false);

    const targetMotion = exprOnly ? idleMotion : cfg.motion || idleMotion;
    const targetExpr = exprOnly ? (cfg.exprOnly ?? null) : (cfg.expression ?? null);
    const wantEyeGlow = Boolean(cfg.eyeGlow);

    // Check strict idempotency for consecutive identical emotion segments (AC08 / AC17)
    const currentOverlayKeys = Array.from(this.activeOverlays.keys());
    const expectedOverlayKeys = [];
    if (targetExpr && targetExpr !== '20_Expression_Eye_01') expectedOverlayKeys.push(targetExpr);
    if (wantEyeGlow || targetExpr === '20_Expression_Eye_01') {
      expectedOverlayKeys.push('20_Expression_Eye_01');
    }
    const sameMotion = this.playingMotion?.name === targetMotion;
    const sameOverlays =
      currentOverlayKeys.length === expectedOverlayKeys.length &&
      expectedOverlayKeys.every((k) => this.activeOverlays.has(k));

    if (!immediate && sameMotion && sameOverlays && !this._poseTransition) {
      if (hadDirectorPlan) {
        this._emitOverlayChange();
      }
      return {
        emotion: normalizedKey,
        motion: this.playingMotion?.name || targetMotion,
        activeOverlays: Array.from(this.activeOverlays.keys()),
      };
    }

    const isReturnToNeutral = normalizedKey === 'neutral';
    const trOpts = this._buildMotionTransitionOptions({
      isReturnToNeutral,
      prevEmotion: outgoingEmotion,
      immediate,
    });

    this.setExpressionOverlay(targetExpr, {
      eyeGlow: wantEyeGlow,
      fadeInMs: trOpts.overlayFadeInMs,
      fadeOutMs: trOpts.overlayFadeOutMs,
      holdMs: trOpts.overlayHoldMs,
      immediate,
    });

    if (!sameMotion || immediate) {
      await this.playMotionByName(targetMotion, {
        immediate,
        mode: trOpts.mode,
        curve: trOpts.curve,
        holdMs: trOpts.holdMs,
        crossfadeMs: trOpts.crossfadeMs,
        headCrossfadeMs: trOpts.headCrossfadeMs,
        faceCrossfadeMs: trOpts.faceCrossfadeMs,
        bodyPreRelax: trOpts.bodyPreRelax,
        facePreRelax: trOpts.facePreRelax,
        blinkOnStart: trOpts.blinkOnStart,
        blinkOnRelease: trOpts.blinkOnRelease,
        exhaleOnRelease: trOpts.exhaleOnRelease,
      });
    } else if (isReturnToNeutral && trOpts.exhaleOnRelease) {
      // Even in exprOnly mode (where motion stayed 00_Wait_01), give gentle post-speech sigh & blink!
      this.triggerExhaleSettle(trOpts.exhaleOnRelease);
      if (trOpts.blinkOnRelease) this.triggerSoftBlink(trOpts.blinkOnRelease);
    }

    return {
      emotion: normalizedKey,
      motion: this.playingMotion?.name || targetMotion,
      activeOverlays: Array.from(this.activeOverlays.keys()),
    };
  }

  toggleExpressionOverlay(exprItem) {
    if (!exprItem || !exprItem.overlayParams) return false;
    this._lastDirectorPlan = null;
    const isEyeGlow = exprItem.name === '20_Expression_Eye_01';
    let added = false;

    if (this.activeOverlays.has(exprItem.name)) {
      const slot = this.overlaySlots.get(exprItem.name);
      if (slot) {
        this._setOverlaySlotTarget(slot, 0, { fadeOutMs: 360 });
      }
      if (isEyeGlow && this.idleChoreographer?.activeAct?.spec?.id === 'M-4_crimson_twinkle') {
        this.idleChoreographer.activeAct = null;
      }
      added = false;
    } else {
      if (!isEyeGlow) {
        for (const [k, slot] of Array.from(this.overlaySlots.entries())) {
          if (k !== '20_Expression_Eye_01') {
            this._setOverlaySlotTarget(slot, 0, { fadeOutMs: 360 });
          }
        }
      }
      this._setOverlaySlotTarget(exprItem, 1.0, { fadeInMs: 280 });
      added = true;
    }

    this._syncActiveOverlaysView();
    return added;
  }

  clearOverlays({ immediate = false } = {}) {
    this._lastDirectorPlan = null;
    if (this.idleChoreographer?.activeAct?.spec?.id === 'M-4_crimson_twinkle') {
      this.idleChoreographer.activeAct = null;
    }
    if (immediate || this.choreography.settleStyle === 'instant') {
      this.overlaySlots.clear();
    } else {
      for (const [, slot] of Array.from(this.overlaySlots.entries())) {
        this._setOverlaySlotTarget(slot, 0, { fadeOutMs: 380 });
      }
    }
    this._syncActiveOverlaysView();
  }

  async resetPose() {
    this._currentEmotion = 'neutral';
    this._lastDirectorPlan = null;
    this.setAnticipationActive(false);
    this.clearOverlays({ immediate: true });
    this.gaze.pointerActive = false;
    this.gaze.targetX = 0;
    this.gaze.targetY = 0;
    this.gaze.curX = 0;
    this.gaze.curY = 0;
    this.gaze.eyeX = 0;
    this.gaze.eyeY = 0;
    const idleName = this.modelMeta?.idleMotion || '00_Wait_01';
    const idle = (this.modelMeta?.motions || []).find((m) => m.name === idleName);
    if (idle) {
      await this.playMotion(idle, { immediate: true });
    }
  }

  captureScreenshot() {
    if (!this.app) return null;
    this.app.renderer.render(this.app.stage);
    return this.canvas.toDataURL('image/png');
  }

  getModelInfo() {
    return {
      loaded: Boolean(this.model),
      id: this.modelMeta?.id || 'Megumin_School_Outfit',
      name: this.modelMeta?.name || '惠惠 · 红魔校服（爆炎皮靴版）',
      modelUrl: this.modelMeta?.modelUrl || null,
      framing: this.framing,
      paramCount: this.paramList.length,
      mouthParamIds: MOUTH_PARAM_IDS.filter((id) => this.paramMap.has(id)),
      motionsCount: this.modelMeta?.motions?.length || 0,
      expressionsCount: this.modelMeta?.expressions?.length || 0,
      playingMotion: this.playingMotion?.name || null,
      activeOverlays: Array.from(this.activeOverlays.keys()),
      motionTemplate: this.choreography.templateId,
      physicsPreset: this.choreography.physicsPreset,
    };
  }

  getLastLipSync() {
    return this.lastLipSync;
  }

  getMouthParams() {
    return { ...this.lastAppliedMouth };
  }
}
