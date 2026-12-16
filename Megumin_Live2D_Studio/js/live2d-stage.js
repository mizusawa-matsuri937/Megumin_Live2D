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
  if (key === '00_Skill_02' || key === '102_めぐみん') return true;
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
  preserveNativeLight = false,
  activeMotion = null,
  isExhausted = false,
} = {}) {
  if (!cm || !paramMap) return;
  const dtMs = Math.max(0, Number(dt) || 0) * 1000;
  const hasSlots = Boolean(overlaySlots && typeof overlaySlots.entries === 'function' && overlaySlots.size > 0);
  const pLight = paramMap.get('PARAM_LIGHT');
  const normMotion = typeof activeMotion === 'string' ? activeMotion.trim() : '';
  const exhaustedCtx = Boolean(isExhausted || normMotion === '00_Skill_02');
  const keepNativeLight = !exhaustedCtx && (Boolean(preserveNativeLight) || normMotion === '102_めぐみん');
  if (!hasSlots) {
    if (pLight) {
      const baseLight = readParam(cm, pLight);
      if (baseLight > 0) {
        const hi = Math.min(pLight.max, PARAM_LIGHT_SAFE_MAX);
        const lo = Math.max(0, pLight.min);
        writeParam(cm, pLight, keepNativeLight ? clamp(baseLight, lo, hi) : clamp(0, lo, hi));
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

  // Always gate & clamp PARAM_LIGHT by live Eye_01 weight (or native 102_めぐみん starlight when non-exhausted)
  if (pLight) {
    const baseLight = readParam(cm, pLight);
    if (baseLight > 0 || eyeW > 0 || eyeSumV > 0) {
      const hi = Math.min(pLight.max, PARAM_LIGHT_SAFE_MAX);
      const lo = Math.max(0, pLight.min);
      const outLight = keepNativeLight
        ? clamp(Math.max(baseLight, eyeSumV), lo, hi)
        : mixOverlayParameterValue({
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

// --- Task 7: Standard 3-Slot State Machine & 12-Combo Carrier/Mask Resolver (R04 / AC03) ---

export const DEFAULT_STANDARD_SLOTS = Object.freeze({
  headgear: 'none',
  cape: 'off',
  eyepatch: 'off',
});

export const STANDARD_SLOT_EDGES = Object.freeze({
  headgear: Object.freeze({
    none: Object.freeze(['wizard_hat', 'beast_ears']),
    wizard_hat: Object.freeze(['none']),
    beast_ears: Object.freeze(['none']),
  }),
  cape: Object.freeze({
    off: Object.freeze(['on']),
    on: Object.freeze(['off']),
  }),
  eyepatch: Object.freeze({
    off: Object.freeze(['on']),
    on: Object.freeze(['off']),
  }),
});

export const CAPE_10_ARTMESH_IDS = Object.freeze([
  'ArtMesh28', 'ArtMesh33', 'ArtMesh55', 'ArtMesh56', 'ArtMesh64',
  'ArtMesh65', 'ArtMesh66', 'ArtMesh67', 'ArtMesh68', 'ArtMesh134',
]);

export const EYE_L_13_ARTMESH_IDS = Object.freeze([
  'ArtMesh190', 'ArtMesh188', 'ArtMesh187', 'ArtMesh238', 'ArtMesh237',
  'ArtMesh185', 'ArtMesh236', 'ArtMesh184', 'ArtMesh183', 'ArtMesh182',
  'ArtMesh181', 'ArtMesh180', 'ArtMesh172',
]);

const EYEPATCH_COMPANION_BONE_PARAM_IDS = Object.freeze([
  'PARAM_ANGLE_X',
  'PARAM_ANGLE_Y',
  'PARAM_ANGLE_Z',
  'PARAM_BODY_ANGLE_X',
  'PARAM_BODY_ANGLE_Y',
  'PARAM_BODY_ANGLE_Z',
  'PARAM_BREATH',
  'PARAM_STRETCH',
  'PARAM_POSITION_X',
  'PARAM_POSITION_Y',
  'PARAM_ROTATION_Z',
]);

// Reference ArtMesh150 face triangle (v34, v35, v58) & Eyepatch ArtMesh144 default bounds
// for zero-flicker affine fallback while companion Eyepatch .moc3 is still loading.
const FALLBACK_FACE_V0_X = -0.72;
const FALLBACK_FACE_V0_Y = 1500.58;
const FALLBACK_FACE_V1_X = 182.09;
const FALLBACK_FACE_V1_Y = 1503.88;
const FALLBACK_FACE_V2_X = 85.19;
const FALLBACK_FACE_V2_Y = 1302.26;
const FALLBACK_EYE_CORNERS_WORLD = Object.freeze([
  [30.68, 1484.53],  // top-left
  [189.62, 1484.53], // top-right
  [189.62, 1306.78], // bottom-right
  [30.68, 1306.78],  // bottom-left
]);
const FALLBACK_EYE_QUAD_UVS = new Float32Array([
  0.52940, 1.0 - 0.52714,
  0.57596, 1.0 - 0.52714,
  0.57596, 1.0 - 0.47507,
  0.52940, 1.0 - 0.47507,
]);
const FALLBACK_EYE_QUAD_INDICES = new Uint16Array([0, 1, 2, 0, 2, 3]);
const FALLBACK_EYE_BARY = (() => {
  const det =
    (FALLBACK_FACE_V1_Y - FALLBACK_FACE_V2_Y) * (FALLBACK_FACE_V0_X - FALLBACK_FACE_V2_X) +
    (FALLBACK_FACE_V2_X - FALLBACK_FACE_V1_X) * (FALLBACK_FACE_V0_Y - FALLBACK_FACE_V2_Y);
  const out = new Float32Array(12);
  for (let i = 0; i < 4; i++) {
    const px = FALLBACK_EYE_CORNERS_WORLD[i][0];
    const py = FALLBACK_EYE_CORNERS_WORLD[i][1];
    const w0 =
      ((FALLBACK_FACE_V1_Y - FALLBACK_FACE_V2_Y) * (px - FALLBACK_FACE_V2_X) +
        (FALLBACK_FACE_V2_X - FALLBACK_FACE_V1_X) * (py - FALLBACK_FACE_V2_Y)) / det;
    const w1 =
      ((FALLBACK_FACE_V2_Y - FALLBACK_FACE_V0_Y) * (px - FALLBACK_FACE_V2_X) +
        (FALLBACK_FACE_V0_X - FALLBACK_FACE_V2_X) * (py - FALLBACK_FACE_V2_Y)) / det;
    out[i * 3] = w0;
    out[i * 3 + 1] = w1;
    out[i * 3 + 2] = 1 - w0 - w1;
  }
  return out;
})();

export function normalizeStandardSlots(raw = null) {
  const src = raw && typeof raw === 'object' ? raw : DEFAULT_STANDARD_SLOTS;
  const headgear =
    src.headgear === 'wizard_hat' || src.headgear === 'beast_ears' ? src.headgear : 'none';
  const cape = src.cape === 'on' ? 'on' : 'off';
  const eyepatch = src.eyepatch === 'on' ? 'on' : 'off';
  return { headgear, cape, eyepatch };
}

export function planSlotTransition(state, slot, target) {
  const cur = normalizeStandardSlots(state);
  const edges = STANDARD_SLOT_EDGES[slot];
  if (!edges || !(cur[slot] in edges)) {
    return { ok: false, steps: [], nextState: cur, reason: 'unknown_slot' };
  }
  const allowedTargets = slot === 'headgear' ? ['none', 'wizard_hat', 'beast_ears'] : ['off', 'on'];
  if (!allowedTargets.includes(target)) {
    return { ok: false, steps: [], nextState: cur, reason: 'invalid_target' };
  }
  if (cur[slot] === target) {
    return { ok: true, steps: [], nextState: cur, reason: 'noop' };
  }
  if (edges[cur[slot]].includes(target)) {
    const nextState = { ...cur, [slot]: target };
    return {
      ok: true,
      steps: [{ slot, from: cur[slot], to: target }],
      nextState,
      reason: 'direct',
    };
  }
  if (slot === 'headgear' && target !== 'none' && edges.none.includes(target)) {
    const midState = { ...cur, headgear: 'none' };
    const nextState = { ...midState, headgear: target };
    return {
      ok: true,
      steps: [
        { slot: 'headgear', from: cur.headgear, to: 'none' },
        { slot: 'headgear', from: 'none', to: target },
      ],
      nextState,
      reason: 'via_none',
    };
  }
  return { ok: false, steps: [], nextState: cur, reason: 'forbidden' };
}

export function resolveStandardCarrierAndMask(rawSlots) {
  const slots = normalizeStandardSlots(rawSlots);
  if (slots.headgear === 'beast_ears') {
    return {
      carrierId: 'Megumin_Standard_BeastEars_Variant',
      hideHatPart: false,
      hideCapeMeshes: slots.cape === 'off',
      hideLeftEyeMeshes: slots.eyepatch === 'on',
      attachEyepatchMesh: slots.eyepatch === 'on',
      slots,
    };
  }
  if (slots.eyepatch === 'on') {
    return {
      carrierId: 'Megumin_Standard_Eyepatch',
      hideHatPart: slots.headgear === 'none',
      hideCapeMeshes: slots.cape === 'off',
      hideLeftEyeMeshes: false,
      attachEyepatchMesh: false,
      slots,
    };
  }
  if (slots.headgear === 'none' && slots.cape === 'off') {
    return {
      carrierId: 'Megumin_No_Hat_or_Cape',
      hideHatPart: false,
      hideCapeMeshes: false,
      hideLeftEyeMeshes: false,
      attachEyepatchMesh: false,
      slots,
    };
  }
  return {
    carrierId: 'Megumin_Standard',
    hideHatPart: slots.headgear === 'none',
    hideCapeMeshes: slots.cape === 'off',
    hideLeftEyeMeshes: false,
    attachEyepatchMesh: false,
    slots,
  };
}

// --- Task 7: Normalized Floor-Aligned Camera Framing & Easing (R07 / AC06) ---

export const FLOOR_TARGET_WORLD_Y = -1798.0;
export const CANVAS_ORIGIN_X = 1500.0;
export const CANVAS_ORIGIN_Y = 2250.0;
export const FULL_BODY_REF_SPAN_Y = 4320.0;
export const FULL_BODY_REF_SPAN_X = 2500.0;
export const HALF_BODY_WAIST_WORLD_Y = 100.0;
export const HALF_BODY_REF_SPAN_Y = 2390.0;
export const HALF_BODY_REF_SPAN_X = 2200.0;

export function computeNormalizedCameraTransform({
  mode = 'half',
  viewportW = 900,
  viewportH = 848,
  minYDefault = FLOOR_TARGET_WORLD_Y,
} = {}) {
  const w = Math.max(1, Number(viewportW) || 900);
  const h = Math.max(1, Number(viewportH) || 848);
  const minY = Number.isFinite(Number(minYDefault)) ? Number(minYDefault) : FLOOR_TARGET_WORLD_Y;
  const normMode = mode === 'halfbody' ? 'half' : mode;

  if (normMode === 'full') {
    const scale = Math.min((h * 0.92) / FULL_BODY_REF_SPAN_Y, (w * 0.88) / FULL_BODY_REF_SPAN_X);
    const floorScreenY = h * 0.95;
    const x = w * 0.5 - scale * CANVAS_ORIGIN_X;
    const y = floorScreenY - scale * (CANVAS_ORIGIN_Y - minY);
    return { mode: 'full', scale, x, y, floorScreenY };
  }

  if (normMode === 'closeup') {
    const scale = Math.min((h * 2.18) / 4500.0, (w * 1.65) / 3000.0);
    const x = w * 0.5 - scale * CANVAS_ORIGIN_X;
    const y = h * 0.44 - scale * 4500.0 * 0.255;
    return { mode: 'closeup', scale, x, y, floorScreenY: null };
  }

  // Default 'half' ('halfbody' alias compatible): locks face/eyes & waist across all 14 outfits
  const scale = Math.min((h * 0.90) / HALF_BODY_REF_SPAN_Y, (w * 0.90) / HALF_BODY_REF_SPAN_X);
  const waistScreenY = h * 0.96;
  const x = w * 0.5 - scale * CANVAS_ORIGIN_X;
  const y = waistScreenY - scale * (CANVAS_ORIGIN_Y - HALF_BODY_WAIST_WORLD_Y);
  return { mode: 'half', scale, x, y, floorScreenY: null };
}

export function easeInOutCubic(u) {
  const t = u < 0 ? 0 : u > 1 ? 1 : u;
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

// --- Task 7: Zero-GC 4+1 Costume VFX Particle Pool & Procedural WebAudio SFX (R09 / AC08) ---

export const MAX_VFX_PARTICLES = 96;

export const VFX_PRESETS = Object.freeze({
  crimson_magic_circle: Object.freeze({
    id: 'crimson_magic_circle',
    label: '红魔爆炎魔法阵',
    durationMs: 900,
    swapPeakMs: 350,
    localizedDurationMs: 400,
    localizedPeakMs: 150,
    peakVeilAlpha: 0.92,
    primaryColor: 0xff3b4e,
    secondaryColor: 0xffd166,
    veilColor: 0x4a0814,
    blendAdditive: true,
    useRings: true,
  }),
  starry_smoke: Object.freeze({
    id: 'starry_smoke',
    label: '星光魔力烟雾',
    durationMs: 900,
    swapPeakMs: 350,
    localizedDurationMs: 400,
    localizedPeakMs: 150,
    peakVeilAlpha: 0.94,
    primaryColor: 0x9d7bff,
    secondaryColor: 0xf5eeff,
    veilColor: 0x2a1d4f,
    blendAdditive: false,
    useRings: false,
  }),
  flame_burst: Object.freeze({
    id: 'flame_burst',
    label: '深红烈焰迸发',
    durationMs: 880,
    swapPeakMs: 340,
    localizedDurationMs: 400,
    localizedPeakMs: 150,
    peakVeilAlpha: 0.92,
    primaryColor: 0xe62e3a,
    secondaryColor: 0xff8c38,
    veilColor: 0x520f08,
    blendAdditive: true,
    useRings: false,
  }),
  petal_swirl: Object.freeze({
    id: 'petal_swirl',
    label: '绯樱花瓣旋风',
    durationMs: 920,
    swapPeakMs: 360,
    localizedDurationMs: 400,
    localizedPeakMs: 150,
    peakVeilAlpha: 0.90,
    primaryColor: 0xff9eb5,
    secondaryColor: 0xd9385a,
    veilColor: 0x451225,
    blendAdditive: false,
    useRings: false,
  }),
  none: Object.freeze({
    id: 'none',
    label: '无特效瞬切',
    durationMs: 0,
    swapPeakMs: 0,
    localizedDurationMs: 0,
    localizedPeakMs: 0,
    peakVeilAlpha: 0.0,
    primaryColor: 0xffffff,
    secondaryColor: 0xffffff,
    veilColor: 0x000000,
    blendAdditive: false,
    useRings: false,
  }),
});

export const VALID_VFX_PRESET_IDS = new Set(Object.keys(VFX_PRESETS));

function buildProceduralVfxTextures(PIXI) {
  if (!PIXI || typeof document === 'undefined' || typeof document.createElement !== 'function') {
    return null;
  }
  const atlas = document.createElement('canvas');
  atlas.width = 256;
  atlas.height = 64;
  const ctx = atlas.getContext('2d');
  if (!ctx) return null;

  // Quadrant 0 (0..64): soft radial smoke/glow puff
  const g0 = ctx.createRadialGradient(32, 32, 2, 32, 32, 30);
  g0.addColorStop(0.0, 'rgba(255,255,255,1.0)');
  g0.addColorStop(0.45, 'rgba(255,255,255,0.68)');
  g0.addColorStop(1.0, 'rgba(255,255,255,0.0)');
  ctx.fillStyle = g0;
  ctx.fillRect(0, 0, 64, 64);

  // Quadrant 1 (64..128): crisp 4-point star sparkle
  ctx.save();
  ctx.translate(96, 32);
  const g1 = ctx.createRadialGradient(0, 0, 1, 0, 0, 26);
  g1.addColorStop(0.0, 'rgba(255,255,255,1.0)');
  g1.addColorStop(0.4, 'rgba(255,255,255,0.85)');
  g1.addColorStop(1.0, 'rgba(255,255,255,0.0)');
  ctx.fillStyle = g1;
  ctx.beginPath();
  for (let i = 0; i < 8; i++) {
    const r = i % 2 === 0 ? 27 : 6;
    const a = (i * Math.PI) / 4;
    if (i === 0) ctx.moveTo(Math.cos(a) * r, Math.sin(a) * r);
    else ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r);
  }
  ctx.closePath();
  ctx.fill();
  ctx.restore();

  // Quadrant 2 (128..192): diamond flame tongue
  ctx.save();
  ctx.translate(160, 32);
  const g2 = ctx.createLinearGradient(0, -28, 0, 28);
  g2.addColorStop(0.0, 'rgba(255,255,255,0.15)');
  g2.addColorStop(0.45, 'rgba(255,255,255,0.95)');
  g2.addColorStop(0.8, 'rgba(255,255,255,0.85)');
  g2.addColorStop(1.0, 'rgba(255,255,255,0.0)');
  ctx.fillStyle = g2;
  ctx.beginPath();
  ctx.moveTo(0, -28);
  ctx.quadraticCurveTo(18, 2, 0, 28);
  ctx.quadraticCurveTo(-18, 2, 0, -28);
  ctx.closePath();
  ctx.fill();
  ctx.restore();

  // Quadrant 3 (192..256): sakura petal silhouette
  ctx.save();
  ctx.translate(224, 32);
  const g3 = ctx.createRadialGradient(0, 4, 2, 0, 0, 26);
  g3.addColorStop(0.0, 'rgba(255,255,255,1.0)');
  g3.addColorStop(0.7, 'rgba(255,255,255,0.88)');
  g3.addColorStop(1.0, 'rgba(255,255,255,0.0)');
  ctx.fillStyle = g3;
  ctx.beginPath();
  ctx.moveTo(0, 22);
  ctx.bezierCurveTo(-20, 10, -20, -16, -5, -22);
  ctx.lineTo(0, -14);
  ctx.lineTo(5, -22);
  ctx.bezierCurveTo(20, -16, 20, 10, 0, 22);
  ctx.closePath();
  ctx.fill();
  ctx.restore();

  // 256x256 crimson geometric magic rune ring
  const ringCanvas = document.createElement('canvas');
  ringCanvas.width = 256;
  ringCanvas.height = 256;
  const rctx = ringCanvas.getContext('2d');
  if (rctx) {
    rctx.translate(128, 128);
    rctx.strokeStyle = 'rgba(255,255,255,0.95)';
    rctx.lineWidth = 4;
    rctx.beginPath();
    rctx.arc(0, 0, 114, 0, Math.PI * 2);
    rctx.stroke();

    rctx.lineWidth = 2;
    rctx.beginPath();
    rctx.arc(0, 0, 96, 0, Math.PI * 2);
    rctx.stroke();

    rctx.beginPath();
    rctx.arc(0, 0, 62, 0, Math.PI * 2);
    rctx.stroke();

    // Dual overlapping triangles (6-point crimson mage crest)
    for (let rot = 0; rot < 2; rot++) {
      rctx.beginPath();
      for (let i = 0; i < 3; i++) {
        const a = (i * Math.PI * 2) / 3 + (rot * Math.PI) / 3 - Math.PI / 2;
        const x = Math.cos(a) * 95;
        const y = Math.sin(a) * 95;
        if (i === 0) rctx.moveTo(x, y);
        else rctx.lineTo(x, y);
      }
      rctx.closePath();
      rctx.stroke();
    }

    // Perimeter rune ticks
    rctx.lineWidth = 2.5;
    for (let i = 0; i < 24; i++) {
      const a = (i * Math.PI * 2) / 24;
      const r0 = i % 2 === 0 ? 100 : 104;
      const r1 = 111;
      rctx.beginPath();
      rctx.moveTo(Math.cos(a) * r0, Math.sin(a) * r0);
      rctx.lineTo(Math.cos(a) * r1, Math.sin(a) * r1);
      rctx.stroke();
    }
  }

  const atlasBase = new PIXI.BaseTexture(atlas);
  const ringBase = new PIXI.BaseTexture(ringCanvas);
  const quadrants = [
    new PIXI.Texture(atlasBase, new PIXI.Rectangle(0, 0, 64, 64)),
    new PIXI.Texture(atlasBase, new PIXI.Rectangle(64, 0, 64, 64)),
    new PIXI.Texture(atlasBase, new PIXI.Rectangle(128, 0, 64, 64)),
    new PIXI.Texture(atlasBase, new PIXI.Rectangle(192, 0, 64, 64)),
  ];
  const ringTexture = new PIXI.Texture(ringBase);
  return { atlasBase, ringBase, quadrants, ringTexture };
}

export class CostumeVfxPool {
  constructor({ maxParticles = MAX_VFX_PARTICLES, pixi = null, parentContainer = null } = {}) {
    const cap = Math.max(16, Math.min(256, Number(maxParticles) || MAX_VFX_PARTICLES));
    this.maxParticles = cap;

    // Pre-allocated Structure-of-Arrays TypedArrays (strictly 0 heap allocations in step())
    this._px = new Float32Array(cap);
    this._py = new Float32Array(cap);
    this._vx = new Float32Array(cap);
    this._vy = new Float32Array(cap);
    this._ay = new Float32Array(cap);
    this._swirl = new Float32Array(cap);
    this._scale0 = new Float32Array(cap);
    this._scale1 = new Float32Array(cap);
    this._rot = new Float32Array(cap);
    this._vrot = new Float32Array(cap);
    this._life = new Float32Array(cap);
    this._maxLife = new Float32Array(cap);
    this._tint = new Uint32Array(cap);
    this._quadrant = new Uint8Array(cap);
    this._alive = new Uint8Array(cap);

    this._cursor = 0;
    this._rngState = 0x9e3779b9;

    this.active = false;
    this.presetId = 'crimson_magic_circle';
    this.mode = 'full';
    this.elapsedMs = 0;
    this.durationMs = 900;
    this.swapPeakMs = 350;
    this.maxHoldMs = 1200;
    this._holdRequested = false;
    this.holdingPeak = false;
    this.holdElapsedMs = 0;
    this.peakFired = false;
    this.centerX = 450;
    this.centerY = 420;
    this.radiusX = 160;
    this.radiusY = 260;
    this.activeCount = 0;
    this.activeParticlesPeak = 0;
    this._emitAccum = 0;
    this._ringAngleOuter = 0;
    this._ringAngleInner = 0;
    this._veilAlpha = 0;
    this._onSwapPeak = null;
    this._onComplete = null;

    this.container = null;
    this.sprites = null;
    this.ringOuter = null;
    this.ringInner = null;
    this.peakVeil = null;
    this._texBundle = null;
    this._pixiBlendNormal = 0;
    this._pixiBlendAdd = 1;

    if (pixi) {
      this.attachPixi(pixi, parentContainer);
    }
  }

  attachPixi(PIXI, parentContainer = null) {
    if (!PIXI || this.container) return false;
    const bundle = buildProceduralVfxTextures(PIXI);
    const defaultTex = bundle ? bundle.quadrants[0] : (PIXI.Texture?.WHITE || null);
    const ringTex = bundle ? bundle.ringTexture : defaultTex;
    this._texBundle = bundle;
    if (PIXI.BLEND_MODES) {
      this._pixiBlendNormal = PIXI.BLEND_MODES.NORMAL ?? 0;
      this._pixiBlendAdd = PIXI.BLEND_MODES.ADD ?? 1;
    }

    const container = new PIXI.Container();
    container.visible = false;
    container.interactiveChildren = false;
    container.zIndex = 50;

    const veil = new PIXI.Sprite(defaultTex);
    if (veil.anchor?.set) veil.anchor.set(0.5);
    veil.visible = false;
    container.addChild(veil);

    const ringOuter = new PIXI.Sprite(ringTex);
    if (ringOuter.anchor?.set) ringOuter.anchor.set(0.5);
    ringOuter.visible = false;
    container.addChild(ringOuter);

    const ringInner = new PIXI.Sprite(ringTex);
    if (ringInner.anchor?.set) ringInner.anchor.set(0.5);
    ringInner.visible = false;
    container.addChild(ringInner);

    const sprites = new Array(this.maxParticles);
    for (let i = 0; i < this.maxParticles; i++) {
      const sp = new PIXI.Sprite(defaultTex);
      if (sp.anchor?.set) sp.anchor.set(0.5);
      sp.visible = false;
      container.addChild(sp);
      sprites[i] = sp;
    }

    this.container = container;
    this.peakVeil = veil;
    this.ringOuter = ringOuter;
    this.ringInner = ringInner;
    this.sprites = sprites;

    if (parentContainer && typeof parentContainer.addChild === 'function') {
      parentContainer.addChild(container);
    }
    return true;
  }

  _rand() {
    let x = this._rngState | 0;
    x ^= x << 13;
    x ^= x >>> 17;
    x ^= x << 5;
    this._rngState = x || 0x9e3779b9;
    return ((x >>> 0) % 100000) * 1e-5;
  }

  _spawnOne(presetId, localized) {
    const idx = this._cursor;
    this._cursor = (idx + 1) % this.maxParticles;
    const cx = this.centerX;
    const cy = this.centerY;
    const rx = localized ? this.radiusX * 0.42 : this.radiusX;
    const ry = localized ? this.radiusY * 0.34 : this.radiusY;
    const r1 = this._rand();
    const r2 = this._rand();
    const r3 = this._rand();
    const r4 = this._rand();
    const angle = r1 * Math.PI * 2;
    const preset = VFX_PRESETS[presetId] || VFX_PRESETS.crimson_magic_circle;

    this._alive[idx] = 1;
    this._life[idx] = 0;

    if (presetId === 'crimson_magic_circle') {
      const ringR = (0.35 + 0.65 * r2) * rx;
      this._px[idx] = cx + Math.cos(angle) * ringR;
      this._py[idx] = cy + (localized ? Math.sin(angle) * ry * 0.6 : (ry * 0.65 - r3 * ry * 1.1));
      this._vx[idx] = Math.cos(angle) * (localized ? 55 : 42) * (0.4 + r4);
      this._vy[idx] = -(localized ? 130 : 210) - r3 * 160;
      this._ay[idx] = -60;
      this._swirl[idx] = (r4 > 0.5 ? 1 : -1) * 1.6;
      this._scale0[idx] = (localized ? 0.32 : 0.48) + r2 * 0.45;
      this._scale1[idx] = 0.08;
      this._rot[idx] = angle;
      this._vrot[idx] = (r4 - 0.5) * 6.0;
      this._maxLife[idx] = (localized ? 0.28 : 0.48) + r3 * (localized ? 0.16 : 0.34);
      this._tint[idx] = r4 > 0.42 ? preset.primaryColor : preset.secondaryColor;
      this._quadrant[idx] = r2 > 0.32 ? 1 : 0;
    } else if (presetId === 'starry_smoke') {
      const isStar = r2 > 0.62;
      const dist = (0.1 + 0.55 * r3) * rx;
      this._px[idx] = cx + Math.cos(angle) * dist;
      this._py[idx] = cy + Math.sin(angle) * ry * 0.65;
      const speed = (localized ? 80 : 125) * (0.4 + r4 * 0.9);
      this._vx[idx] = Math.cos(angle) * speed;
      this._vy[idx] = Math.sin(angle) * speed * 0.7 - (localized ? 28 : 52);
      this._ay[idx] = -18;
      this._swirl[idx] = 0.45;
      this._scale0[idx] = isStar ? 0.25 + r4 * 0.35 : (localized ? 0.75 : 1.35) + r4 * 1.1;
      this._scale1[idx] = isStar ? 0.05 : this._scale0[idx] * 1.75;
      this._rot[idx] = r1 * Math.PI * 2;
      this._vrot[idx] = (r4 - 0.5) * (isStar ? 5.5 : 1.4);
      this._maxLife[idx] = (localized ? 0.32 : 0.56) + r3 * (localized ? 0.14 : 0.32);
      this._tint[idx] = isStar ? preset.secondaryColor : preset.primaryColor;
      this._quadrant[idx] = isStar ? 1 : 0;
    } else if (presetId === 'flame_burst') {
      const isSpark = r2 > 0.68;
      const spreadX = (r1 - 0.5) * 2.0 * rx * 0.75;
      this._px[idx] = cx + spreadX;
      this._py[idx] = cy + (localized ? (r3 - 0.5) * ry * 0.8 : ry * 0.82 - r3 * ry * 0.65);
      this._vx[idx] = spreadX * 1.1 + (r4 - 0.5) * 90;
      this._vy[idx] = -(localized ? 185 : 340) - r2 * (localized ? 130 : 240);
      this._ay[idx] = -140;
      this._swirl[idx] = (r4 > 0.5 ? 2.4 : -2.4);
      this._scale0[idx] = isSpark ? 0.22 + r3 * 0.28 : (localized ? 0.55 : 0.95) + r4 * 0.75;
      this._scale1[idx] = isSpark ? 0.04 : 0.22;
      this._rot[idx] = (r4 - 0.5) * 0.5;
      this._vrot[idx] = (r3 - 0.5) * 3.2;
      this._maxLife[idx] = (localized ? 0.26 : 0.42) + r4 * (localized ? 0.14 : 0.30);
      this._tint[idx] = r3 > 0.48 ? preset.primaryColor : preset.secondaryColor;
      this._quadrant[idx] = isSpark ? 1 : 2;
    } else {
      // petal_swirl
      const orbitR = (0.35 + 0.75 * r2) * rx;
      this._px[idx] = cx + Math.cos(angle) * orbitR;
      this._py[idx] = cy + (localized ? (r3 - 0.5) * ry * 0.9 : ry * 0.7 - r3 * ry * 1.3);
      this._vx[idx] = -Math.sin(angle) * (localized ? 95 : 155);
      this._vy[idx] = -(localized ? 85 : 145) - r4 * 90;
      this._ay[idx] = -25;
      this._swirl[idx] = 3.2 + r4 * 1.4;
      this._scale0[idx] = (localized ? 0.38 : 0.52) + r2 * 0.45;
      this._scale1[idx] = this._scale0[idx] * 0.62;
      this._rot[idx] = angle;
      this._vrot[idx] = 2.6 + r3 * 4.2;
      this._maxLife[idx] = (localized ? 0.34 : 0.58) + r2 * (localized ? 0.14 : 0.32);
      this._tint[idx] = r4 > 0.38 ? preset.primaryColor : preset.secondaryColor;
      this._quadrant[idx] = 3;
    }

    if (this.sprites && this._texBundle) {
      const sp = this.sprites[idx];
      sp.texture = this._texBundle.quadrants[this._quadrant[idx]];
      sp.tint = this._tint[idx];
      sp.blendMode = preset.blendAdditive ? this._pixiBlendAdd : this._pixiBlendNormal;
    }
  }

  start({
    presetId = 'crimson_magic_circle',
    mode = 'full',
    centerX = 450,
    centerY = 420,
    radiusX = 160,
    radiusY = 260,
    holdAtPeak = false,
    maxHoldMs = 1200,
    onSwapPeak = null,
    onComplete = null,
  } = {}) {
    const safeId = VALID_VFX_PRESET_IDS.has(presetId) ? presetId : 'crimson_magic_circle';
    const preset = VFX_PRESETS[safeId];
    const isLoc = mode === 'localized';

    this._alive.fill(0);
    this.activeCount = 0;
    this.activeParticlesPeak = 0;
    this._emitAccum = 0;
    this._veilAlpha = 0;
    this.presetId = safeId;
    this.mode = isLoc ? 'localized' : 'full';
    this.centerX = Number.isFinite(centerX) ? centerX : 450;
    this.centerY = Number.isFinite(centerY) ? centerY : 420;
    this.radiusX = Math.max(40, Number.isFinite(radiusX) ? radiusX : 160);
    this.radiusY = Math.max(40, Number.isFinite(radiusY) ? radiusY : 260);
    this.maxHoldMs = Math.max(0, Number.isFinite(maxHoldMs) ? maxHoldMs : 1200);
    this.elapsedMs = 0;
    this.holdingPeak = false;
    this.holdElapsedMs = 0;
    this.peakFired = false;

    if (safeId === 'none') {
      this.active = false;
      this.durationMs = 0;
      this.swapPeakMs = 0;
      this._holdRequested = false;
      this._onSwapPeak = null;
      this._onComplete = null;
      this._hideVisuals();
      this.peakFired = true;
      if (typeof onSwapPeak === 'function') onSwapPeak();
      if (typeof onComplete === 'function') onComplete();
      return { presetId: 'none', mode: this.mode, durationMs: 0, swapPeakMs: 0 };
    }

    this.durationMs = isLoc ? preset.localizedDurationMs : preset.durationMs;
    this.swapPeakMs = isLoc ? preset.localizedPeakMs : preset.swapPeakMs;
    this._holdRequested = Boolean(holdAtPeak);
    this._onSwapPeak = typeof onSwapPeak === 'function' ? onSwapPeak : null;
    this._onComplete = typeof onComplete === 'function' ? onComplete : null;
    this.active = true;
    this._ringAngleOuter = 0;
    this._ringAngleInner = 0;

    if (this.container) {
      this.container.visible = true;
      const blend = preset.blendAdditive ? this._pixiBlendAdd : this._pixiBlendNormal;
      if (this.peakVeil) {
        this.peakVeil.tint = preset.veilColor;
        this.peakVeil.blendMode = preset.blendAdditive ? this._pixiBlendAdd : this._pixiBlendNormal;
        this.peakVeil.x = this.centerX;
        this.peakVeil.y = this.centerY;
        this.peakVeil.alpha = 0;
        this.peakVeil.visible = true;
      }
      if (this.ringOuter && this.ringInner) {
        this.ringOuter.tint = preset.primaryColor;
        this.ringInner.tint = preset.secondaryColor;
        this.ringOuter.blendMode = blend;
        this.ringInner.blendMode = blend;
        this.ringOuter.visible = Boolean(preset.useRings);
        this.ringInner.visible = Boolean(preset.useRings);
      }
    }

    const burstCount = isLoc ? 24 : 36;
    for (let i = 0; i < burstCount; i++) {
      this._spawnOne(safeId, isLoc);
    }
    this.activeCount = burstCount;
    this.activeParticlesPeak = burstCount;

    return {
      presetId: safeId,
      mode: this.mode,
      durationMs: this.durationMs,
      swapPeakMs: this.swapPeakMs,
    };
  }

  releasePeakHold() {
    this._holdRequested = false;
    this.holdingPeak = false;
  }

  fadeOutCleanly() {
    this._holdRequested = false;
    this.holdingPeak = false;
    this._onSwapPeak = null;
    if (this.active && this.elapsedMs < this.swapPeakMs) {
      this.elapsedMs = this.swapPeakMs;
    }
  }

  _hideVisuals() {
    if (this.container) this.container.visible = false;
    if (this.peakVeil) this.peakVeil.visible = false;
    if (this.ringOuter) this.ringOuter.visible = false;
    if (this.ringInner) this.ringInner.visible = false;
    if (this.sprites) {
      for (let i = 0; i < this.maxParticles; i++) {
        this.sprites[i].visible = false;
      }
    }
  }

  step(dtSec) {
    if (!this.active) return 0;
    const dt = dtSec > 0.05 ? 0.05 : (dtSec < 0 ? 0 : dtSec);
    const dtMs = dt * 1000;
    const preset = VFX_PRESETS[this.presetId] || VFX_PRESETS.crimson_magic_circle;
    const isLoc = this.mode === 'localized';

    if (!this.peakFired && this.elapsedMs + dtMs >= this.swapPeakMs) {
      this.elapsedMs = this.swapPeakMs;
      this.peakFired = true;
      const peakCb = this._onSwapPeak;
      this._onSwapPeak = null;
      if (peakCb) peakCb();
      if (this._holdRequested) {
        this.holdingPeak = true;
        this.holdElapsedMs = 0;
      }
    } else if (this.holdingPeak) {
      this.holdElapsedMs += dtMs;
      this.elapsedMs = this.swapPeakMs;
      if (!this._holdRequested || this.holdElapsedMs >= this.maxHoldMs) {
        this.holdingPeak = false;
      }
    } else {
      this.elapsedMs += dtMs;
    }

    // Continuous emission during buildup & peak hold
    if (this.holdingPeak || this.elapsedMs < this.durationMs * 0.68) {
      const rate = isLoc ? 55 : 95;
      this._emitAccum += rate * dt;
      while (this._emitAccum >= 1.0) {
        this._emitAccum -= 1.0;
        this._spawnOne(this.presetId, isLoc);
      }
    }

    // Veil envelope: ramps smoothly into peak, breathes gently during hold, fades out cleanly
    const peakAlphaTarget = isLoc ? preset.peakVeilAlpha * 0.58 : preset.peakVeilAlpha;
    let veilAlpha = 0;
    if (this.holdingPeak) {
      veilAlpha = peakAlphaTarget * (0.94 + 0.06 * Math.sin(this.holdElapsedMs * 0.014));
    } else if (this.elapsedMs <= this.swapPeakMs && this.swapPeakMs > 0) {
      const u = this.elapsedMs / this.swapPeakMs;
      veilAlpha = peakAlphaTarget * easeInOutCubic(u);
    } else {
      const remSpan = Math.max(1, this.durationMs - this.swapPeakMs);
      const u = clamp((this.elapsedMs - this.swapPeakMs) / remSpan, 0, 1);
      veilAlpha = peakAlphaTarget * (1 - easeInOutCubic(u));
    }
    this._veilAlpha = veilAlpha;

    // Update particles strictly in-place (zero allocations)
    const cap = this.maxParticles;
    const alive = this._alive;
    const px = this._px;
    const py = this._py;
    const vx = this._vx;
    const vy = this._vy;
    const ay = this._ay;
    const swirl = this._swirl;
    const scale0 = this._scale0;
    const scale1 = this._scale1;
    const rot = this._rot;
    const vrot = this._vrot;
    const life = this._life;
    const maxLife = this._maxLife;
    const sprites = this.sprites;
    const cx = this.centerX;
    const cy = this.centerY;
    let liveCount = 0;

    for (let i = 0; i < cap; i++) {
      if (alive[i] === 0) {
        if (sprites) sprites[i].visible = false;
        continue;
      }
      const nextLife = life[i] + dt;
      const mLife = maxLife[i];
      if (nextLife >= mLife) {
        alive[i] = 0;
        if (sprites) sprites[i].visible = false;
        continue;
      }
      life[i] = nextLife;
      const u = nextLife / mLife;

      vy[i] += ay[i] * dt;
      const sw = swirl[i];
      if (sw !== 0) {
        const dx = px[i] - cx;
        const dy = py[i] - cy;
        vx[i] += (-dy * 0.55 * sw - dx * 0.35) * dt;
      }
      px[i] += vx[i] * dt;
      py[i] += vy[i] * dt;
      rot[i] += vrot[i] * dt;
      liveCount += 1;

      if (sprites) {
        const sp = sprites[i];
        const sc = scale0[i] + (scale1[i] - scale0[i]) * u;
        const fadeIn = u < 0.16 ? u / 0.16 : 1.0;
        const fadeOut = u > 0.62 ? 1.0 - (u - 0.62) / 0.38 : 1.0;
        sp.x = px[i];
        sp.y = py[i];
        sp.scale.x = sc;
        sp.scale.y = sc;
        sp.rotation = rot[i];
        sp.alpha = fadeIn * fadeOut;
        sp.visible = true;
      }
    }

    this.activeCount = liveCount;
    if (liveCount > this.activeParticlesPeak) {
      this.activeParticlesPeak = liveCount;
    }

    // Update magic rings & peak veil sprites
    if (this.peakVeil) {
      const rxScale = (this.radiusX * (isLoc ? 2.4 : 4.6)) / 64;
      const ryScale = (this.radiusY * (isLoc ? 2.4 : 4.2)) / 64;
      this.peakVeil.x = cx;
      this.peakVeil.y = cy;
      this.peakVeil.scale.x = rxScale;
      this.peakVeil.scale.y = ryScale;
      this.peakVeil.alpha = veilAlpha;
      this.peakVeil.visible = veilAlpha > 0.005;
    }

    if (preset.useRings && this.ringOuter && this.ringInner) {
      const progress = this.durationMs > 0 ? clamp(this.elapsedMs / this.durationMs, 0, 1) : 1;
      const ringEnv = Math.sin(Math.PI * progress);
      this._ringAngleOuter += dt * 1.95;
      this._ringAngleInner -= dt * 2.75;
      const baseR = (this.radiusX * (isLoc ? 1.15 : 2.15)) / 128;
      const expand = 0.45 + 0.82 * easeInOutCubic(Math.min(1, progress * 1.45));
      this.ringOuter.x = cx;
      this.ringOuter.y = isLoc ? cy : cy + this.radiusY * 0.25;
      this.ringOuter.scale.x = baseR * expand;
      this.ringOuter.scale.y = baseR * expand * (isLoc ? 0.95 : 0.42);
      this.ringOuter.rotation = this._ringAngleOuter;
      this.ringOuter.alpha = clamp(ringEnv * 1.15, 0, 0.95);
      this.ringOuter.visible = ringEnv > 0.01;

      this.ringInner.x = cx;
      this.ringInner.y = cy - (isLoc ? 0 : this.radiusY * 0.12);
      this.ringInner.scale.x = baseR * expand * 0.72;
      this.ringInner.scale.y = baseR * expand * 0.72;
      this.ringInner.rotation = this._ringAngleInner;
      this.ringInner.alpha = clamp(ringEnv * 0.95, 0, 0.9);
      this.ringInner.visible = ringEnv > 0.01;
    }

    if (!this.holdingPeak && (this.elapsedMs >= this.durationMs + 240 || (this.elapsedMs >= this.durationMs && liveCount === 0))) {
      this.active = false;
      this.activeCount = 0;
      this._veilAlpha = 0;
      this._hideVisuals();
      const doneCb = this._onComplete;
      this._onComplete = null;
      if (doneCb) doneCb();
    }

    return liveCount;
  }

  getTelemetry() {
    return {
      active: this.active,
      presetId: this.presetId,
      mode: this.mode,
      elapsedMs: Number(this.elapsedMs.toFixed(1)),
      durationMs: this.durationMs,
      swapPeakMs: this.swapPeakMs,
      peakFired: this.peakFired,
      holdingPeak: this.holdingPeak,
      activeCount: this.activeCount,
      activeParticlesPeak: this.activeParticlesPeak,
      veilAlpha: Number(this._veilAlpha.toFixed(3)),
      maxParticles: this.maxParticles,
    };
  }
}

/**
 * Pure WebAudio procedural magic chime synthesizer (R09 / AC08).
 * Connects directly to `audioCtx.destination` (NEVER `voiceSourceBus`), zero external audio assets.
 * Silent no-op if `sfxEnabled !== true` or `audioCtx` is absent/not running.
 */
export function playCostumeChime(audioCtx, presetId, { sfxEnabled = false, localized = false } = {}) {
  if (!sfxEnabled || !presetId || presetId === 'none') return false;
  if (!audioCtx || audioCtx.state !== 'running' || !audioCtx.destination) return false;
  if (typeof audioCtx.createGain !== 'function') return false;

  try {
    const t0 = Number(audioCtx.currentTime) || 0;
    const masterGain = audioCtx.createGain();
    const peakGain = localized ? 0.13 : 0.19; // <= -14 dBFS
    masterGain.gain.setValueAtTime(peakGain, t0);
    masterGain.connect(audioCtx.destination);

    const scheduleTone = (freqStart, freqEnd, startOff, dur, type, amp) => {
      if (typeof audioCtx.createOscillator !== 'function') return;
      const osc = audioCtx.createOscillator();
      const g = audioCtx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freqStart, t0 + startOff);
      if (freqEnd !== freqStart) {
        osc.frequency.exponentialRampToValueAtTime(Math.max(20, freqEnd), t0 + startOff + dur);
      }
      g.gain.setValueAtTime(0.0001, t0 + startOff);
      g.gain.linearRampToValueAtTime(amp, t0 + startOff + Math.min(0.02, dur * 0.25));
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + startOff + dur);
      osc.connect(g);
      g.connect(masterGain);
      osc.onended = () => {
        try {
          osc.disconnect();
          g.disconnect();
        } catch {}
      };
      osc.start(t0 + startOff);
      osc.stop(t0 + startOff + dur + 0.01);
    };

    const scheduleNoise = (filterType, fStart, fEnd, startOff, dur, amp) => {
      if (
        typeof audioCtx.createBuffer !== 'function' ||
        typeof audioCtx.createBufferSource !== 'function' ||
        typeof audioCtx.createBiquadFilter !== 'function'
      ) {
        return;
      }
      const sr = audioCtx.sampleRate || 24000;
      const len = Math.max(64, Math.floor(sr * dur));
      const buf = audioCtx.createBuffer(1, len, sr);
      const data = buf.getChannelData(0);
      let seed = 0x12345678;
      for (let i = 0; i < len; i++) {
        seed = (seed * 1664525 + 1013904223) >>> 0;
        data[i] = (seed / 0xffffffff) * 2 - 1;
      }
      const src = audioCtx.createBufferSource();
      src.buffer = buf;
      const flt = audioCtx.createBiquadFilter();
      flt.type = filterType;
      flt.frequency.setValueAtTime(fStart, t0 + startOff);
      flt.frequency.exponentialRampToValueAtTime(Math.max(40, fEnd), t0 + startOff + dur);
      const g = audioCtx.createGain();
      g.gain.setValueAtTime(0.0001, t0 + startOff);
      g.gain.linearRampToValueAtTime(amp, t0 + startOff + Math.min(0.025, dur * 0.25));
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + startOff + dur);
      src.connect(flt);
      flt.connect(g);
      g.connect(masterGain);
      src.onended = () => {
        try {
          src.disconnect();
          flt.disconnect();
          g.disconnect();
        } catch {}
      };
      src.start(t0 + startOff);
      src.stop(t0 + startOff + dur + 0.01);
    };

    let totalDur = localized ? 0.24 : 0.40;
    if (presetId === 'crimson_magic_circle') {
      const notes = localized ? [587.33, 880.0, 1174.66] : [587.33, 880.0, 1174.66, 1479.98];
      for (let i = 0; i < notes.length; i++) {
        scheduleTone(notes[i], notes[i] * 1.01, i * 0.055, 0.19, i % 2 === 0 ? 'triangle' : 'sine', 0.42);
      }
      scheduleNoise('bandpass', 2400, 4200, 0.02, localized ? 0.16 : 0.28, 0.22);
    } else if (presetId === 'starry_smoke') {
      scheduleNoise('lowpass', 900, 320, 0.0, localized ? 0.14 : 0.19, 0.48);
      scheduleTone(1318.51, 1318.51, 0.05, 0.22, 'sine', 0.36);
      scheduleTone(1975.53, 1975.53, 0.12, 0.24, 'sine', 0.30);
    } else if (presetId === 'flame_burst') {
      scheduleNoise('bandpass', 240, 680, 0.0, 0.14, 0.52);
      scheduleNoise('bandpass', 680, 180, 0.10, localized ? 0.14 : 0.26, 0.44);
      scheduleTone(110.0, 55.0, 0.0, localized ? 0.18 : 0.26, 'sine', 0.55);
    } else if (presetId === 'petal_swirl') {
      const notes = localized ? [739.99, 987.77, 1174.66] : [739.99, 880.0, 987.77, 1174.66, 1479.98];
      for (let i = 0; i < notes.length; i++) {
        scheduleTone(notes[i], notes[i], i * 0.048, 0.20, 'sine', 0.34);
      }
    } else {
      totalDur = 0.20;
      scheduleTone(880, 1174.66, 0, 0.18, 'sine', 0.30);
    }

    if (typeof setTimeout === 'function') {
      setTimeout(() => {
        try {
          masterGain.disconnect();
        } catch {}
      }, Math.round((totalDur + 0.08) * 1000));
    }
    return true;
  } catch {
    return false;
  }
}

function buildDefaultCostumeCatalog() {
  const outfits = [
    {
      id: 'standard',
      name: '红魔冒险者常服',
      category: '01_Standard_Variants',
      category_label: '常服与配饰衍生',
      summary: '红魔族标志性绯红短裙冒险装，支持魔导帽/兽耳、披风与封印眼罩自由穿脱。',
      supports_slots: true,
      default_carrier: 'Megumin_No_Hat_or_Cape',
      carriers: [
        'Megumin_No_Hat_or_Cape',
        'Megumin_Standard',
        'Megumin_Standard_Eyepatch',
        'Megumin_Standard_BeastEars_Variant',
      ],
      debut_motion: '00_Appeal_01',
      exclusive_motions: ['00_Excite_02'],
    },
    {
      id: 'school_outfit',
      name: '红魔之里校服',
      category: '02_Casual_Seasonal',
      category_label: '日常与季节',
      summary: '红魔之里魔法学园制服配深红披风、胸前蝴蝶结与爆炎长筒皮靴。',
      supports_slots: false,
      default_carrier: 'Megumin_School_Outfit',
      carriers: ['Megumin_School_Outfit'],
      debut_motion: '00_Pride_01',
      exclusive_motions: [],
    },
    {
      id: 'winter_outfit',
      name: '冬日白斗篷雪地靴装',
      category: '02_Casual_Seasonal',
      category_label: '日常与季节',
      summary: '雪白羊羔毛领暖冬斗篷配厚实雪地靴。',
      supports_slots: false,
      default_carrier: 'Megumin_Winter_Outfit',
      carriers: ['Megumin_Winter_Outfit'],
      debut_motion: '00_Happy_01',
      exclusive_motions: [],
    },
    {
      id: 'swimsuit',
      name: '夏日荷叶边泳装',
      category: '02_Casual_Seasonal',
      category_label: '日常与季节',
      summary: '红黑荷叶边夏日海滨泳装（赤脚）。',
      supports_slots: false,
      default_carrier: 'Megumin_Swimsuit',
      carriers: ['Megumin_Swimsuit'],
      debut_motion: '00_Shame_01',
      exclusive_motions: [],
    },
    {
      id: 'bath',
      name: '温泉浴巾装',
      category: '02_Casual_Seasonal',
      category_label: '日常与季节',
      summary: '温泉出浴白色裹身浴巾装（赤脚）。',
      supports_slots: false,
      default_carrier: 'Megumin_Bath',
      carriers: ['Megumin_Bath'],
      debut_motion: '00_Shame_01',
      exclusive_motions: [],
    },
    {
      id: 'pajamas',
      name: '居家宽松睡衣',
      category: '02_Casual_Seasonal',
      category_label: '日常与季节',
      summary: '舒适宽松的居家睡衣。',
      supports_slots: false,
      default_carrier: 'Megumin_Pajamas',
      carriers: ['Megumin_Pajamas'],
      debut_motion: '00_Wait_01',
      exclusive_motions: [],
    },
    {
      id: 'cafe_worker',
      name: '咖啡厅侍者制服',
      category: '03_Event_Limited',
      category_label: '限定与盛装',
      summary: '蝴蝶结发带配侍者围裙与短裙制服。',
      supports_slots: false,
      default_carrier: 'Megumin_Cafe_Worker',
      carriers: ['Megumin_Cafe_Worker'],
      debut_motion: '00_Happy_01',
      exclusive_motions: [],
    },
    {
      id: 'evening_dress',
      name: '星夜舞台晚礼服',
      category: '03_Event_Limited',
      category_label: '限定与盛装',
      summary: '华丽三层星夜舞台晚礼服配羽毛头饰，解锁专属单眼 Wink 星光定格动作 102_めぐみん。',
      supports_slots: false,
      default_carrier: 'Megumin_Evening_Dress_Star_Show',
      carriers: ['Megumin_Evening_Dress_Star_Show'],
      debut_motion: '102_めぐみん',
      exclusive_motions: ['102_めぐみん'],
    },
    {
      id: 'legendary_adventurer',
      name: '传说大魔法师盛装',
      category: '03_Event_Limited',
      category_label: '限定与盛装',
      summary: '高耸大魔导帽与华丽长袍的传说级大魔法师盛装。',
      supports_slots: false,
      default_carrier: 'Megumin_Legendary_Adventurer',
      carriers: ['Megumin_Legendary_Adventurer'],
      debut_motion: '00_Pride_01',
      exclusive_motions: [],
    },
    {
      id: 'maid',
      name: '红魔哥特女仆装',
      category: '03_Event_Limited',
      category_label: '限定与盛装',
      summary: '蕾丝头饰与白围裙哥特风女仆装。',
      supports_slots: false,
      default_carrier: 'Megumin_Maid_Matching_Pose',
      carriers: ['Megumin_Maid_Matching_Pose'],
      debut_motion: '00_Appeal_01',
      exclusive_motions: [],
    },
    {
      id: 'new_year_kimono',
      name: '新年振袖行灯袴和服',
      category: '03_Event_Limited',
      category_label: '限定与盛装',
      summary: '新年华丽宽袖振袖配椿花流苏发饰、行灯袴与白足袋草履。',
      supports_slots: false,
      default_carrier: 'Megumin_New_Year_Kimono',
      carriers: ['Megumin_New_Year_Kimono'],
      debut_motion: '00_Happy_01',
      exclusive_motions: [],
    },
  ];

  const carriers = {
    Megumin_No_Hat_or_Cape: {
      id: 'Megumin_No_Hat_or_Cape',
      outfit_id: 'standard',
      name: '惠惠 · 红魔冒险者常服（裸基底）',
      model_url: '/models/Megumin_No_Hat_or_Cape/Megumin%20(Unknown).model3.json',
      min_y_default: -1797.62,
      floor_align_dy: -0.38,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_Standard: {
      id: 'Megumin_Standard',
      outfit_id: 'standard',
      name: '惠惠 · 红魔冒险者常服（魔导帽/披风）',
      model_url: '/models/Megumin_Standard/Megumin%20(Standard).model3.json',
      min_y_default: -1797.62,
      floor_align_dy: -0.38,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_Standard_Eyepatch: {
      id: 'Megumin_Standard_Eyepatch',
      outfit_id: 'standard',
      name: '惠惠 · 红魔冒险者常服（封印眼罩）',
      model_url: '/models/Megumin_Standard_Eyepatch/Megumin%20(Unknown).model3.json',
      min_y_default: -1797.62,
      floor_align_dy: -0.38,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_Standard_BeastEars_Variant: {
      id: 'Megumin_Standard_BeastEars_Variant',
      outfit_id: 'standard',
      name: '惠惠 · 红魔冒险者常服（兽耳）',
      model_url: '/models/Megumin_Standard_BeastEars_Variant/Megumin%20(Unknown).model3.json',
      min_y_default: -1797.62,
      floor_align_dy: -0.38,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 20,
      expressions_count: 9,
      exclusive_motions: ['00_Excite_02'],
    },
    Megumin_School_Outfit: {
      id: 'Megumin_School_Outfit',
      outfit_id: 'school_outfit',
      name: '惠惠 · 红魔校服（爆炎皮靴版）',
      model_url: '/models/Megumin_School_Outfit/Megumin%20(Explosive%20Devotion).model3.json',
      min_y_default: -1797.62,
      floor_align_dy: -0.38,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_Winter_Outfit: {
      id: 'Megumin_Winter_Outfit',
      outfit_id: 'winter_outfit',
      name: '惠惠 · 冬日白斗篷雪地靴装',
      model_url: '/models/Megumin_Winter_Outfit/Megumin%20(Winter%20Layers).model3.json',
      min_y_default: -1800.15,
      floor_align_dy: 2.15,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_Swimsuit: {
      id: 'Megumin_Swimsuit',
      outfit_id: 'swimsuit',
      name: '惠惠 · 夏日荷叶边泳装',
      model_url: '/models/Megumin_Swimsuit/Megumin%20(Beachgoer).model3.json',
      min_y_default: -1801.68,
      floor_align_dy: 3.68,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_Bath: {
      id: 'Megumin_Bath',
      outfit_id: 'bath',
      name: '惠惠 · 温泉浴巾装',
      model_url: '/models/Megumin_Bath/Megumin%20(Squeaky%20Clean).model3.json',
      min_y_default: -1801.66,
      floor_align_dy: 3.66,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_Pajamas: {
      id: 'Megumin_Pajamas',
      outfit_id: 'pajamas',
      name: '惠惠 · 居家宽松睡衣',
      model_url: '/models/Megumin_Pajamas/Megumin%20(Pajama%20Party).model3.json',
      min_y_default: -1793.49,
      floor_align_dy: -4.51,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_Cafe_Worker: {
      id: 'Megumin_Cafe_Worker',
      outfit_id: 'cafe_worker',
      name: '惠惠 · 咖啡厅侍者制服',
      model_url: '/models/Megumin_Cafe_Worker/Megumi%2C%20a%20cafe%20worker..model3.json',
      min_y_default: -1773.09,
      floor_align_dy: -24.91,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_Evening_Dress_Star_Show: {
      id: 'Megumin_Evening_Dress_Star_Show',
      outfit_id: 'evening_dress',
      name: '惠惠 · 星夜舞台晚礼服',
      model_url: "/models/Megumin_Evening_Dress_Star_Show/Megumi%20is%20the%20star%20of%20tonight's%20show..model3.json",
      min_y_default: -1779.29,
      floor_align_dy: -18.71,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 20,
      expressions_count: 9,
      exclusive_motions: ['102_めぐみん'],
    },
    Megumin_Legendary_Adventurer: {
      id: 'Megumin_Legendary_Adventurer',
      outfit_id: 'legendary_adventurer',
      name: '惠惠 · 传说大魔法师盛装',
      model_url: '/models/Megumin_Legendary_Adventurer/Megumi%2C%20the%20legendary%20adventurer..model3.json',
      min_y_default: -1764.92,
      floor_align_dy: -33.08,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_Maid_Matching_Pose: {
      id: 'Megumin_Maid_Matching_Pose',
      outfit_id: 'maid',
      name: '惠惠 · 红魔哥特女仆装',
      model_url: '/models/Megumin_Maid_Matching_Pose/Matching%20pose%5D%20Megumi.model3.json',
      min_y_default: -1786.18,
      floor_align_dy: -11.82,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
    Megumin_New_Year_Kimono: {
      id: 'Megumin_New_Year_Kimono',
      outfit_id: 'new_year_kimono',
      name: '惠惠 · 新年振袖行灯袴和服',
      model_url: "/models/Megumin_New_Year_Kimono/New%20Year's%20card%20game%5D%20Megumi.model3.json",
      min_y_default: -1787.20,
      floor_align_dy: -10.80,
      head_center_y: 1492.63,
      waist_y: 100.0,
      motions_count: 19,
      expressions_count: 9,
      exclusive_motions: [],
    },
  };

  const vfxPresets = Object.values(VFX_PRESETS).map((p) => ({
    id: p.id,
    label: p.label,
    duration_ms: p.durationMs,
    swap_peak_ms: p.swapPeakMs,
  }));

  return {
    outfits,
    carriers,
    vfxPresets,
    defaultOutfit: 'school_outfit',
    standardDefaultSlots: { ...DEFAULT_STANDARD_SLOTS },
  };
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
    onCostumeChange = null,
    onCameraModeChange = null,
    audioContextProvider = null,
    fetchImpl = null,
    live2dLoader = null,
    initialTemplateId = 'preset_b',
    initialPhysicsPreset = 'dramatic',
    initialCameraMode = 'half',
    initialVfxPreset = 'crimson_magic_circle',
    initialSfxEnabled = false,
    petMode = false,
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
    this.onCostumeChange = typeof onCostumeChange === 'function' ? onCostumeChange : null;
    this.onCameraModeChange = typeof onCameraModeChange === 'function' ? onCameraModeChange : null;
    this._audioContextProvider = typeof audioContextProvider === 'function' ? audioContextProvider : null;
    this._fetchImpl = typeof fetchImpl === 'function' ? fetchImpl : null;
    this._live2dLoader = typeof live2dLoader === 'function' ? live2dLoader : null;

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

    this._cameraMode = initialCameraMode === 'full' ? 'full' : 'half';
    this.framing = this._cameraMode === 'full' ? 'full' : 'halfbody'; // 'closeup' | 'halfbody' | 'full'
    this._minYDefault = -1797.62;
    this._floorAlignDy = -0.38;
    // Pre-allocated scalar camera tween struct (strictly 0 heap allocations per frame)
    this._camTween = {
      active: false,
      startMs: 0,
      durationMs: 320,
      fromX: 0,
      fromY: 0,
      fromScale: 1,
      toX: 0,
      toY: 0,
      toScale: 1,
    };

    // Costume catalog, active outfit/carrier/slots, zero-GC masking tables & eyepatch companion cache
    this._costumeCatalog = buildDefaultCostumeCatalog();
    this._currentOutfit = 'school_outfit';
    this._currentCarrierId = 'Megumin_School_Outfit';
    this._standardSlots = { ...DEFAULT_STANDARD_SLOTS };
    this._slotMaskState = {
      hideHatPart: false,
      hideCapeMeshes: false,
      hideLeftEyeMeshes: false,
      attachEyepatchMesh: false,
    };
    this._partsHatIdx = -1;
    this._capeDrawableIdx = new Int16Array(CAPE_10_ARTMESH_IDS.length).fill(-1);
    this._eyeLDrawableIdx = new Int16Array(EYE_L_13_ARTMESH_IDS.length).fill(-1);
    this._faceFallbackIdx = -1;
    this._bone11SrcIdx = new Int16Array(EYEPATCH_COMPANION_BONE_PARAM_IDS.length).fill(-1);
    this._bone11Cache = new Float32Array(EYEPATCH_COMPANION_BONE_PARAM_IDS.length);
    this._eyepatchCache = {
      loading: false,
      ready: false,
      failed: false,
      moc: null,
      coreModel: null,
      drawableIdx: -1,
      bone11DstIdx: new Int16Array(EYEPATCH_COMPANION_BONE_PARAM_IDS.length).fill(-1),
      texture: null,
      textureUrl: '/models/Megumin_Standard_Eyepatch/textures/texture_00.png',
      mocUrl: '/models/Megumin_Standard_Eyepatch/Megumin%20(Unknown).moc3',
      mesh: null,
      usingFullMesh: false,
      vertices: new Float32Array(40),
      uvs: new Float32Array(40),
      indices: new Uint16Array(72),
      fallbackVertices: new Float32Array(8),
    };

    // Serialized model hot-swap & zero-GC VFX state
    this._switchSeq = 0;
    this._switching = false;
    this._lastCostumeAction = null;
    this._activeModelCleanup = null;
    this._vfxPreset = VALID_VFX_PRESET_IDS.has(initialVfxPreset)
      ? initialVfxPreset
      : 'crimson_magic_circle';
    this._sfxEnabled = Boolean(initialSfxEnabled);
    this._vfxPool = new CostumeVfxPool({ maxParticles: MAX_VFX_PARTICLES });
    this._lastTickerMs = 0;
    this._tickerBound = false;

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
    this._canvasRect = null;
    this._boundRefreshCanvasRect = null;
    this.petMode = Boolean(petMode);
    this._petMaskRawGrid = null;
    this._petMaskPacked = null;
    this._petMaskLastHash = 0;
    this._petMaskEncodedHash = -1;
    this._petMaskLastB64 = '';
    this._petMaskLastNonZeroCount = 0;
    this._petMaskLastHitRatio = 0;
    this._petMaskLastBounds = null;
    this._petMaskLastUiRects = [];
    this._petMaskLastFallbackUsed = false;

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

  async init(initOpts = {}) {
    if (
      typeof window === 'undefined' ||
      typeof window.Live2DCubismCore === 'undefined' ||
      !window.PIXI ||
      !window.PIXI.live2d
    ) {
      throw new Error('Live2D Cubism 4 运行时未加载（Live2DCubismCore / PIXI.live2d 缺失）');
    }

    if (initOpts && typeof initOpts === 'object') {
      if (initOpts.catalog) {
        this.setCostumeCatalog(initOpts.catalog);
      }
      if (initOpts.cameraMode === 'full' || initOpts.cameraMode === 'half' || initOpts.cameraMode === 'halfbody') {
        this._cameraMode = initOpts.cameraMode === 'full' ? 'full' : 'half';
        this.framing = this._cameraMode === 'full' ? 'full' : 'halfbody';
      }
      if (initOpts.vfxPreset || typeof initOpts.sfxEnabled === 'boolean') {
        this.setCostumeVfxPreset(initOpts.vfxPreset || this._vfxPreset, {
          sfxEnabled: typeof initOpts.sfxEnabled === 'boolean' ? initOpts.sfxEnabled : this._sfxEnabled,
        });
      }
    }

    this._emitStatus('正在初始化 WebGL 舞台...');
    this.app = new window.PIXI.Application({
      view: this.canvas,
      resizeTo: this.stageArea,
      backgroundAlpha: 0,
      antialias: true,
      preserveDrawingBuffer: false,
      resolution: Math.min(window.devicePixelRatio || 1, 2),
      autoDensity: true,
    });

    this._vfxPool.attachPixi(window.PIXI, this.app.stage);
    this._bindStageTicker();
    this._bindStageInteractions();

    // Resolve initial outfit & carrier (default: school_outfit -> bare GET /api/model for 100% backward compat)
    let targetOutfit = 'school_outfit';
    let targetSlots = { ...DEFAULT_STANDARD_SLOTS };
    if (initOpts && typeof initOpts.initialOutfit === 'string' && this._getOutfitMeta(initOpts.initialOutfit)) {
      targetOutfit = initOpts.initialOutfit;
      if (targetOutfit === 'standard') {
        targetSlots = normalizeStandardSlots(initOpts.initialSlots);
      }
    }
    let targetCarrier = 'Megumin_School_Outfit';
    let maskInfo = {
      hideHatPart: false,
      hideCapeMeshes: false,
      hideLeftEyeMeshes: false,
      attachEyepatchMesh: false,
      slots: targetSlots,
    };
    if (targetOutfit === 'standard') {
      maskInfo = resolveStandardCarrierAndMask(targetSlots);
      targetCarrier = maskInfo.carrierId;
    } else {
      const om = this._getOutfitMeta(targetOutfit);
      if (om && om.default_carrier) targetCarrier = om.default_carrier;
    }

    const fetchFn = this._getFetchFn();
    const metaUrl =
      targetOutfit === 'school_outfit' && targetCarrier === 'Megumin_School_Outfit'
        ? '/api/model'
        : `/api/model?costume=${encodeURIComponent(targetOutfit)}&carrier=${encodeURIComponent(targetCarrier)}`;

    this._emitStatus('正在获取模型配置...');
    const resp = await fetchFn(metaUrl, { cache: 'no-store' });
    if (!resp.ok) {
      throw new Error(`获取 ${metaUrl} 失败 (HTTP ${resp.status})`);
    }
    const meta = await resp.json();

    const modelUrl = normalizeModelUrl(meta.modelUrl);
    this._emitStatus(`正在加载 ${meta.name || '惠惠校服模型'}...`);

    const model = await this._loadLive2DModelFromUrl(modelUrl);
    this._mountLoadedModel(model, meta, {
      outfitId: targetOutfit,
      carrierId: targetCarrier,
      slots: targetSlots,
      maskState: maskInfo,
    });

    // Apply initial floor-aligned framing immediately and start idle motion
    this._applyImmediateCameraForCurrentMode();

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
    this._emitCostumeChange();
    this._emitStatus('');
    return this.getModelInfo();
  }

  _getFetchFn() {
    if (typeof this._fetchImpl === 'function') return this._fetchImpl;
    if (typeof globalThis.fetch === 'function') return globalThis.fetch.bind(globalThis);
    throw new Error('fetch API is unavailable in current runtime');
  }

  async _loadLive2DModelFromUrl(modelUrl) {
    if (typeof this._live2dLoader === 'function') {
      return await this._live2dLoader(modelUrl, {
        autoInteract: false,
        motionPreload: 'NONE',
      });
    }
    if (typeof window !== 'undefined' && window.PIXI?.live2d?.Live2DModel?.from) {
      return await window.PIXI.live2d.Live2DModel.from(modelUrl, {
        autoInteract: false,
        motionPreload: 'NONE',
      });
    }
    throw new Error('PIXI.live2d.Live2DModel.from 不可用');
  }

  _bindStageTicker() {
    if (this._tickerBound || !this.app || !this.app.ticker) return;
    this._tickerBound = true;
    this._lastTickerMs = nowClockMs();
    this._onStageTick = () => {
      const now = nowClockMs();
      const dt = this._lastTickerMs ? clamp((now - this._lastTickerMs) / 1000, 1 / 240, 0.05) : 1 / 60;
      this._lastTickerMs = now;
      this.stepStageFrame(dt, now);
    };
    this.app.ticker.add(this._onStageTick);
  }

  stepStageFrame(dtSec = 1 / 60, nowMs = nowClockMs()) {
    this._stepCameraTween(nowMs);
    if (this._vfxPool && this._vfxPool.active) {
      this._vfxPool.step(dtSec);
    }
  }

  _stepCameraTween(nowMs) {
    const tw = this._camTween;
    if (!tw.active || !this.model) return;
    const dur = tw.durationMs > 0 ? tw.durationMs : 1;
    const u = clamp((nowMs - tw.startMs) / dur, 0, 1);
    const e = easeInOutCubic(u);
    const s = tw.fromScale + (tw.toScale - tw.fromScale) * e;
    this.model.x = tw.fromX + (tw.toX - tw.fromX) * e;
    this.model.y = tw.fromY + (tw.toY - tw.fromY) * e;
    if (this.model.scale && typeof this.model.scale.set === 'function') {
      this.model.scale.set(s);
    } else if (this.model.scale) {
      this.model.scale.x = s;
      this.model.scale.y = s;
    }
    if (u >= 1) {
      tw.active = false;
      if (this.followPointer && this.gaze.pointerActive) {
        this._updateGazeTargetFromClient(this.gaze.lastClientX, this.gaze.lastClientY);
      }
    }
  }

  _mountLoadedModel(model, meta, { outfitId, carrierId, slots, maskState } = {}) {
    this.model = model;
    this.modelMeta = meta || {};
    this._currentOutfit = outfitId || 'school_outfit';
    this._currentCarrierId = carrierId || meta?.id || 'Megumin_School_Outfit';
    this._standardSlots =
      this._currentOutfit === 'standard'
        ? normalizeStandardSlots(slots)
        : { ...DEFAULT_STANDARD_SLOTS };
    this._slotMaskState = maskState
      ? {
          hideHatPart: Boolean(maskState.hideHatPart),
          hideCapeMeshes: Boolean(maskState.hideCapeMeshes),
          hideLeftEyeMeshes: Boolean(maskState.hideLeftEyeMeshes),
          attachEyepatchMesh: Boolean(maskState.attachEyepatchMesh),
        }
      : {
          hideHatPart: false,
          hideCapeMeshes: false,
          hideLeftEyeMeshes: false,
          attachEyepatchMesh: false,
        };

    const carrierMeta = this._getCarrierMeta(this._currentCarrierId);
    const rawMinY = Number(
      meta?.min_y_default ?? meta?.minYDefault ?? carrierMeta?.min_y_default,
    );
    this._minYDefault = Number.isFinite(rawMinY) ? rawMinY : FLOOR_TARGET_WORLD_Y;
    this._floorAlignDy = Number((FLOOR_TARGET_WORLD_Y - this._minYDefault).toFixed(4));

    if (this.app && this.app.stage) {
      if (typeof this.app.stage.addChildAt === 'function') {
        this.app.stage.addChildAt(model, 0);
      } else if (typeof this.app.stage.addChild === 'function') {
        this.app.stage.addChild(model);
      }
      if (this._vfxPool?.container && typeof this.app.stage.setChildIndex === 'function') {
        const lastIdx = Math.max(0, (this.app.stage.children?.length || 1) - 1);
        try {
          this.app.stage.setChildIndex(this._vfxPool.container, lastIdx);
        } catch {}
      }
    }

    const im = model?.internalModel;
    const cm = im?.coreModel || null;
    this._lastCoreModel = cm;
    const gazeParams = this.bindCoreParameters(cm);
    const nParams = this.paramList.length;
    this._bindModelMaskingIndices(cm);

    // Sync 14-model physics profile & standard slot gates (pass fresh cm so masked params zero on new model, never stale oldCm)
    if (this.physicsEngine && typeof this.physicsEngine.setProfile === 'function') {
      this.physicsEngine.setProfile(this._currentCarrierId, this.paramMap, {
        hideHatPart: this._slotMaskState.hideHatPart,
        hideCapeMeshes: this._slotMaskState.hideCapeMeshes,
        coreModel: cm,
      });
    } else if (this.physicsEngine && typeof this.physicsEngine.bindParamMap === 'function') {
      this.physicsEngine.bindParamMap(this.paramMap);
    }
    if (this.physicsEngine && typeof this.physicsEngine.notifyPoseCut === 'function') {
      this.physicsEngine.notifyPoseCut();
    }

    if (!im) {
      this._activeModelCleanup = null;
      return;
    }

    if (gazeParams.angleX) im.idParamAngleX = gazeParams.angleX.id;
    if (gazeParams.angleY) im.idParamAngleY = gazeParams.angleY.id;
    if (gazeParams.angleZ) im.idParamAngleZ = gazeParams.angleZ.id;
    if (gazeParams.eyeBallX) im.idParamEyeBallX = gazeParams.eyeBallX.id;
    if (gazeParams.eyeBallY) im.idParamEyeBallY = gazeParams.eyeBallY.id;
    if (gazeParams.bodyAngleX) im.idParamBodyAngleX = gazeParams.bodyAngleX.id;
    if (im.focusController && typeof im.focusController.focus === 'function') {
      im.focusController.focus(0, 0, true);
    }

    const origUpdateFocus = im.updateFocus;
    const origUpdateNaturalMovements = im.updateNaturalMovements;
    const origImUpdate = im.update;
    const origEyeBlink = im.eyeBlink;
    const origPhysics = im.physics;
    this._origEyeBlink = origEyeBlink;

    im.updateFocus = () => {};

    // Stage 1: beforeMotionUpdate
    const onBeforeMotionUpdate = () => {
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
    };

    // Stage 2: afterMotionUpdate
    const onAfterMotionUpdate = () => {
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
    };

    // Stage 3: updateNaturalMovements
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
    const onBeforeModelUpdate = () => {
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

      // Standard slot Part-level masking (PartsHat) + live 11-bone capture for Eyepatch companion
      this._applyPreCoreUpdateMasksAndCapture(cm);
    };

    if (typeof im.on === 'function') {
      im.on('beforeMotionUpdate', onBeforeMotionUpdate);
      im.on('afterMotionUpdate', onAfterMotionUpdate);
      im.on('beforeModelUpdate', onBeforeModelUpdate);
    }

    // Stage 5: Post-cm.update() / Pre-doDrawModel() zero-GC Drawable masking & Eyepatch SimpleMesh sync
    if (typeof origImUpdate === 'function') {
      im.update = (dt, now) => {
        origImUpdate.call(im, dt, now);
        this.applyPostCoreUpdateMasks(cm);
      };
    }

    this._syncEyepatchOverlayAttachment();

    this._activeModelCleanup = () => {
      const detachEv = (ev, fn) => {
        if (typeof im.off === 'function') im.off(ev, fn);
        else if (typeof im.removeListener === 'function') im.removeListener(ev, fn);
      };
      detachEv('beforeMotionUpdate', onBeforeMotionUpdate);
      detachEv('afterMotionUpdate', onAfterMotionUpdate);
      detachEv('beforeModelUpdate', onBeforeModelUpdate);
      im.updateFocus = origUpdateFocus;
      im.updateNaturalMovements = origUpdateNaturalMovements;
      im.update = origImUpdate;
      im.eyeBlink = origEyeBlink;
      im.physics = origPhysics;
      this._detachEyepatchMeshFromModel(model);
    };
  }

  _bindModelMaskingIndices(cm) {
    this._partsHatIdx = -1;
    this._capeDrawableIdx.fill(-1);
    this._eyeLDrawableIdx.fill(-1);
    this._faceFallbackIdx = -1;
    this._bone11SrcIdx.fill(-1);

    const raw = cm && cm._model;
    if (raw && raw.parts && Array.isArray(raw.parts.ids)) {
      this._partsHatIdx = raw.parts.ids.indexOf('PartsHat');
    } else if (cm && typeof cm.getPartIndex === 'function') {
      try {
        const idx = cm.getPartIndex('PartsHat');
        this._partsHatIdx = typeof idx === 'number' ? idx : -1;
      } catch {
        this._partsHatIdx = -1;
      }
    }

    const dIds = raw && raw.drawables && raw.drawables.ids;
    if (dIds && dIds.length > 0) {
      for (let i = 0; i < CAPE_10_ARTMESH_IDS.length; i++) {
        this._capeDrawableIdx[i] = dIds.indexOf(CAPE_10_ARTMESH_IDS[i]);
      }
      for (let i = 0; i < EYE_L_13_ARTMESH_IDS.length; i++) {
        this._eyeLDrawableIdx[i] = dIds.indexOf(EYE_L_13_ARTMESH_IDS[i]);
      }
      this._faceFallbackIdx = dIds.indexOf('ArtMesh150');
    }

    for (let i = 0; i < EYEPATCH_COMPANION_BONE_PARAM_IDS.length; i++) {
      const pIdx = this._paramIndexById.get(EYEPATCH_COMPANION_BONE_PARAM_IDS[i]);
      this._bone11SrcIdx[i] = typeof pIdx === 'number' && pIdx >= 0 ? pIdx : -1;
    }
  }

  _applyPreCoreUpdateMasksAndCapture(cm) {
    if (!cm) return;
    if (this._partsHatIdx >= 0) {
      const hatOp = this._slotMaskState.hideHatPart ? 0.0 : 1.0;
      if (typeof cm.setPartOpacityByIndex === 'function') {
        cm.setPartOpacityByIndex(this._partsHatIdx, hatOp);
      } else if (cm._model && cm._model.parts && cm._model.parts.opacities) {
        cm._model.parts.opacities[this._partsHatIdx] = hatOp;
      }
    }
    if (this._slotMaskState.attachEyepatchMesh) {
      const vals = cm._model && cm._model.parameters && cm._model.parameters.values;
      const srcIdx = this._bone11SrcIdx;
      const cache = this._bone11Cache;
      for (let i = 0; i < srcIdx.length; i++) {
        const idx = srcIdx[i];
        cache[i] = idx >= 0 ? this._readParamByCoreIndex(cm, vals, idx) : 0;
      }
    }
  }

  /**
   * Zero-GC post-`cm.update()` / pre-`doDrawModel()` drawable masking & eyepatch SimpleMesh update.
   * Exposed as a method for deterministic bare `jsc -m` verification against real Cubism Core models.
   */
  applyPostCoreUpdateMasks(cm = null) {
    const core = cm || this._lastCoreModel;
    const drawables = core && core._model && core._model.drawables;
    if (drawables) {
      const opacities = drawables.opacities;
      const dFlags = drawables.dynamicFlags;
      if (this._slotMaskState.hideCapeMeshes && opacities && dFlags) {
        const capeIdx = this._capeDrawableIdx;
        for (let i = 0; i < capeIdx.length; i++) {
          const idx = capeIdx[i];
          if (idx >= 0 && idx < opacities.length) {
            opacities[idx] = 0;
            dFlags[idx] &= ~1;
          }
        }
      }
      if (this._slotMaskState.hideLeftEyeMeshes && opacities && dFlags) {
        const eyeIdx = this._eyeLDrawableIdx;
        for (let i = 0; i < eyeIdx.length; i++) {
          const idx = eyeIdx[i];
          if (idx >= 0 && idx < opacities.length) {
            opacities[idx] = 0;
            dFlags[idx] &= ~1;
          }
        }
      }
    }
    if (this._slotMaskState.attachEyepatchMesh) {
      this._updateEyepatchOverlayMesh(core);
    }
  }

  _detachEyepatchMeshFromModel(targetModel = null) {
    const mesh = this._eyepatchCache.mesh;
    if (!mesh) return;
    mesh.visible = false;
    const parent = targetModel || mesh.parent;
    if (parent && mesh.parent === parent && typeof parent.removeChild === 'function') {
      parent.removeChild(mesh);
    }
  }

  _syncEyepatchOverlayAttachment() {
    if (!this._slotMaskState.attachEyepatchMesh) {
      this._detachEyepatchMeshFromModel();
      return;
    }
    this._ensureEyepatchOverlayReady();
    const ep = this._eyepatchCache;
    if (ep.mesh && this.model && ep.mesh.parent !== this.model && typeof this.model.addChild === 'function') {
      this.model.addChild(ep.mesh);
      ep.mesh.visible = true;
    }
  }

  _createIsolatedEyepatchTexture(PIXI, url) {
    if (!PIXI) return null;
    // Isolate BaseTexture from PIXI.utils.BaseTextureCache so destroying Megumin_Standard_Eyepatch
    // carrier NEVER invalidates this cached overlay texture!
    if (typeof Image === 'function' && PIXI.BaseTexture && PIXI.Texture) {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.src = url;
      const baseTex = new PIXI.BaseTexture(img);
      return new PIXI.Texture(baseTex);
    }
    if (PIXI.Texture && typeof PIXI.Texture.from === 'function') {
      return PIXI.Texture.from(url);
    }
    return null;
  }

  _ensureEyepatchOverlayReady() {
    const ep = this._eyepatchCache;
    const PIXI = typeof window !== 'undefined' ? window.PIXI : null;

    if (PIXI && (!ep.texture || ep.texture.destroyed || ep.texture.baseTexture?.destroyed)) {
      ep.texture = this._createIsolatedEyepatchTexture(PIXI, ep.textureUrl);
      if (ep.mesh && ep.texture) {
        ep.mesh.texture = ep.texture;
      }
    }

    if (PIXI && !ep.mesh && ep.texture && typeof PIXI.SimpleMesh === 'function') {
      // Build immediate 4-corner fallback mesh; upgrades cleanly to exact 20-vertex / 72-index
      // companion Core ArtMesh144 geometry the instant Eyepatch .moc3 finishes loading.
      const fv = ep.fallbackVertices;
      for (let i = 0; i < 4; i++) {
        fv[i * 2] = FALLBACK_EYE_CORNERS_WORLD[i][0] + CANVAS_ORIGIN_X;
        fv[i * 2 + 1] = CANVAS_ORIGIN_Y - FALLBACK_EYE_CORNERS_WORLD[i][1];
      }
      const mesh = new PIXI.SimpleMesh(
        ep.texture,
        fv,
        FALLBACK_EYE_QUAD_UVS,
        FALLBACK_EYE_QUAD_INDICES,
      );
      mesh.autoUpdate = true;
      mesh.visible = false;
      ep.mesh = mesh;
      ep.usingFullMesh = false;
    }

    if (ep.ready && ep.mesh && !ep.usingFullMesh && PIXI && typeof PIXI.SimpleMesh === 'function') {
      this._upgradeEyepatchSimpleMeshToFull(PIXI);
    }

    if (ep.ready || ep.loading || ep.failed) return;
    if (typeof window === 'undefined' || !window.Live2DCubismCore) return;

    ep.loading = true;
    const fetchFn = this._getFetchFn();
    fetchFn(ep.mocUrl, { cache: 'force-cache' })
      .then((resp) => {
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        return resp.arrayBuffer();
      })
      .then((ab) => {
        const Core = window.Live2DCubismCore;
        const moc = Core.Moc.fromArrayBuffer(ab);
        const coreModel = Core.Model.fromMoc(moc);
        coreModel.update();
        const dIdx = coreModel.drawables.ids.indexOf('ArtMesh144');
        if (dIdx < 0) throw new Error('ArtMesh144 not found in companion Eyepatch moc3');
        ep.moc = moc;
        ep.coreModel = coreModel;
        ep.drawableIdx = dIdx;

        // Pre-bind 11 bone param destination indices
        const dstIds = coreModel.parameters.ids;
        for (let i = 0; i < EYEPATCH_COMPANION_BONE_PARAM_IDS.length; i++) {
          ep.bone11DstIdx[i] = dstIds.indexOf(EYEPATCH_COMPANION_BONE_PARAM_IDS[i]);
        }

        // Copy UV (flip V = 1 - v to match PIXI top-down texture space vs Cubism OpenGL shader!) & indices
        const rawUvs = coreModel.drawables.vertexUvs[dIdx];
        const rawIdx = coreModel.drawables.indices[dIdx];
        const rawPos = coreModel.drawables.vertexPositions[dIdx];
        if (rawUvs.length !== ep.uvs.length) ep.uvs = new Float32Array(rawUvs.length);
        if (rawPos.length !== ep.vertices.length) ep.vertices = new Float32Array(rawPos.length);
        if (rawIdx.length !== ep.indices.length) ep.indices = new Uint16Array(rawIdx.length);
        for (let i = 0; i < rawUvs.length; i += 2) {
          ep.uvs[i] = rawUvs[i];
          ep.uvs[i + 1] = 1.0 - rawUvs[i + 1];
        }
        for (let i = 0; i < rawPos.length; i += 2) {
          ep.vertices[i] = rawPos[i] + CANVAS_ORIGIN_X;
          ep.vertices[i + 1] = CANVAS_ORIGIN_Y - rawPos[i + 1];
        }
        ep.indices.set(rawIdx);
        ep.ready = true;
        ep.loading = false;

        if (PIXI && typeof PIXI.SimpleMesh === 'function') {
          this._upgradeEyepatchSimpleMeshToFull(PIXI);
        }
      })
      .catch(() => {
        ep.loading = false;
        ep.failed = true;
      });
  }

  _upgradeEyepatchSimpleMeshToFull(PIXI) {
    const ep = this._eyepatchCache;
    if (!ep.ready || !ep.texture) return;
    const oldMesh = ep.mesh;
    const wasParent = oldMesh ? oldMesh.parent : null;
    if (oldMesh && wasParent && typeof wasParent.removeChild === 'function') {
      wasParent.removeChild(oldMesh);
    }
    if (oldMesh && typeof oldMesh.destroy === 'function') {
      try {
        oldMesh.destroy({ children: false, texture: false, baseTexture: false });
      } catch {}
    }
    const fullMesh = new PIXI.SimpleMesh(ep.texture, ep.vertices, ep.uvs, ep.indices);
    fullMesh.autoUpdate = true;
    fullMesh.visible = Boolean(this._slotMaskState.attachEyepatchMesh);
    ep.mesh = fullMesh;
    ep.usingFullMesh = true;
    if (this._slotMaskState.attachEyepatchMesh && this.model && typeof this.model.addChild === 'function') {
      this.model.addChild(fullMesh);
    }
  }

  _updateEyepatchOverlayMesh(cm) {
    const ep = this._eyepatchCache;
    if (!ep.mesh && !ep.ready) {
      this._ensureEyepatchOverlayReady();
    }
    if (ep.ready && ep.coreModel && ep.drawableIdx >= 0) {
      const dstVals = ep.coreModel.parameters.values;
      const dstIdx = ep.bone11DstIdx;
      const cache = this._bone11Cache;
      for (let i = 0; i < dstIdx.length; i++) {
        const di = dstIdx[i];
        if (di >= 0 && di < dstVals.length) {
          dstVals[di] = cache[i];
        }
      }
      ep.coreModel.update();
      const srcVerts = ep.coreModel.drawables.vertexPositions[ep.drawableIdx];
      const dstVerts = ep.mesh && ep.usingFullMesh ? ep.mesh.vertices : ep.vertices;
      const len = Math.min(srcVerts.length, dstVerts.length);
      for (let i = 0; i < len; i += 2) {
        dstVerts[i] = srcVerts[i] + CANVAS_ORIGIN_X;
        dstVerts[i + 1] = CANVAS_ORIGIN_Y - srcVerts[i + 1];
      }
      if (ep.mesh && ep.usingFullMesh) {
        ep.mesh.visible = true;
        const buf = ep.mesh.geometry && typeof ep.mesh.geometry.getBuffer === 'function'
          ? ep.mesh.geometry.getBuffer('aVertexPosition')
          : null;
        if (buf && typeof buf.update === 'function') buf.update();
      }
      return;
    }

    // Instant PartHead affine fallback (ArtMesh150 v34, v35, v58) while companion .moc3 loads
    if (ep.mesh && !ep.usingFullMesh && cm && cm._model?.drawables && this._faceFallbackIdx >= 0) {
      const fv = cm._model.drawables.vertexPositions[this._faceFallbackIdx];
      if (fv && fv.length >= 118) {
        const x0 = fv[68];
        const y0 = fv[69];
        const x1 = fv[70];
        const y1 = fv[71];
        const x2 = fv[116];
        const y2 = fv[117];
        const out = ep.mesh.vertices;
        const bary = FALLBACK_EYE_BARY;
        for (let i = 0; i < 4; i++) {
          const b0 = bary[i * 3];
          const b1 = bary[i * 3 + 1];
          const b2 = bary[i * 3 + 2];
          const wx = b0 * x0 + b1 * x1 + b2 * x2;
          const wy = b0 * y0 + b1 * y1 + b2 * y2;
          out[i * 2] = wx + CANVAS_ORIGIN_X;
          out[i * 2 + 1] = CANVAS_ORIGIN_Y - wy;
        }
        ep.mesh.visible = true;
        const buf = ep.mesh.geometry && typeof ep.mesh.geometry.getBuffer === 'function'
          ? ep.mesh.geometry.getBuffer('aVertexPosition')
          : null;
        if (buf && typeof buf.update === 'function') buf.update();
      }
    }
  }

  _destroyModelInstance(model, carrierId = null) {
    if (!model) return;
    this._detachEyepatchMeshFromModel(model);
    if (typeof model.destroy === 'function') {
      try {
        model.destroy({ children: true, texture: true, baseTexture: true });
      } catch {}
    }

    // Prune old carrier URLs from PIXI texture caches while preserving shared VFX & eyepatch textures
    const PIXI = typeof window !== 'undefined' ? window.PIXI : null;
    if (carrierId && PIXI && PIXI.utils) {
      const prefixes = [`/models/${carrierId}/`, `/model/${carrierId}/`];
      const keepTextures = new Set();
      if (this._eyepatchCache.texture) {
        keepTextures.add(this._eyepatchCache.texture);
        if (this._eyepatchCache.texture.baseTexture) {
          keepTextures.add(this._eyepatchCache.texture.baseTexture);
        }
      }
      if (this._vfxPool?._texBundle) {
        keepTextures.add(this._vfxPool._texBundle.atlasBase);
        keepTextures.add(this._vfxPool._texBundle.ringBase);
        keepTextures.add(this._vfxPool._texBundle.ringTexture);
        for (const q of this._vfxPool._texBundle.quadrants) keepTextures.add(q);
      }

      const pruneMap = (cacheMap) => {
        if (!cacheMap || typeof cacheMap !== 'object') return;
        for (const key of Object.keys(cacheMap)) {
          if (!prefixes.some((p) => key.includes(p))) continue;
          const entry = cacheMap[key];
          if (keepTextures.has(entry) || (entry && keepTextures.has(entry.baseTexture))) continue;
          try {
            if (entry && typeof entry.destroy === 'function' && !entry.destroyed) {
              entry.destroy(true);
            }
          } catch {}
          delete cacheMap[key];
        }
      };
      pruneMap(PIXI.utils.TextureCache);
      pruneMap(PIXI.utils.BaseTextureCache);
    }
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

    if (this.idleChoreographer && typeof this.idleChoreographer.bindParamMap === 'function') {
      this.idleChoreographer.bindParamMap(this.paramMap);
    }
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

  _refreshCanvasRect() {
    if (!this.canvas || typeof this.canvas.getBoundingClientRect !== 'function') {
      this._canvasRect = null;
      return null;
    }
    const r = this.canvas.getBoundingClientRect();
    if (r && r.width > 0 && r.height > 0) {
      this._canvasRect = {
        left: r.left,
        top: r.top,
        width: r.width,
        height: r.height,
      };
    } else {
      this._canvasRect = null;
    }
    return this._canvasRect;
  }

  _getCanvasRect() {
    if (this._canvasRect && this._canvasRect.width > 0 && this._canvasRect.height > 0) {
      return this._canvasRect;
    }
    return this._refreshCanvasRect();
  }

  _bindStageInteractions() {
    const canvas = this.canvas;
    this._refreshCanvasRect();

    canvas.addEventListener(
      'wheel',
      (e) => {
        if (!this.model) return;
        e.preventDefault();
        this._camTween.active = false;
        const rect = this._getCanvasRect();
        if (!rect || rect.width <= 0 || rect.height <= 0) return;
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
      this._camTween.active = false;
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
      this.setFraming(this.framing, { immediate: true });
    });

    this._boundRefreshCanvasRect = () => {
      this._refreshCanvasRect();
    };
    window.addEventListener('resize', this._boundRefreshCanvasRect, { passive: true });
    window.addEventListener('scroll', this._boundRefreshCanvasRect, { passive: true, capture: true });

    if (typeof ResizeObserver !== 'undefined') {
      this._resizeObserver = new ResizeObserver(() => {
        if (this.app) this.app.resize();
        this.setFraming(this.framing, { immediate: true });
        this._refreshCanvasRect();
      });
      if (this.stageArea) this._resizeObserver.observe(this.stageArea);
      if (canvas && canvas !== this.stageArea) this._resizeObserver.observe(canvas);
    } else {
      window.addEventListener('resize', () => {
        setTimeout(() => {
          this.setFraming(this.framing, { immediate: true });
          this._refreshCanvasRect();
        }, 60);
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

    const rect = this._getCanvasRect();
    if (!rect || rect.width <= 0 || rect.height <= 0) return;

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

  _shouldPreserveNativeLight() {
    const activeName =
      (typeof this.playingMotion === 'string' ? this.playingMotion : this.playingMotion?.name) ||
      (typeof this._desiredMotion === 'string' ? this._desiredMotion : this._desiredMotion?.name) ||
      null;
    const isExhausted =
      this._lastDirectorPlan?.flavor === 'exhausted' || activeName === '00_Skill_02';
    return !isExhausted && activeName === '102_めぐみん';
  }

  _updateAndApplyOverlays(cm, dt) {
    this._lastCoreModel = cm || this._lastCoreModel || null;
    const preserveNativeLight = this._shouldPreserveNativeLight();
    if (
      this._boundParamTables &&
      this.overlaySlots.size === 0 &&
      this._readCoreParam === defaultReadCoreParam &&
      this._writeCoreParam === defaultWriteCoreParam
    ) {
      const iLight = this._hotParamIdx[HOT_LIGHT];
      if (iLight >= 0) {
        const vals = cm && cm._model && cm._model.parameters && cm._model.parameters.values;
        const baseLight = this._readParamByCoreIndex(cm, vals, iLight);
        if (baseLight > 0) {
          if (preserveNativeLight) {
            const hi = Math.min(this._paramMaxs[iLight], PARAM_LIGHT_SAFE_MAX);
            const lo = Math.max(0, this._paramMins[iLight]);
            const clamped = clamp(baseLight, lo, hi);
            if (clamped !== baseLight) {
              this._writeParamByCoreIndex(cm, vals, iLight, clamped);
            }
          } else {
            this._writeParamByCoreIndex(cm, vals, iLight, 0);
          }
        }
      }
      return;
    }
    const rp = this._readCoreParam || defaultReadCoreParam;
    const wp = this._writeCoreParam || defaultWriteCoreParam;
    const activeMotion =
      (typeof this.playingMotion === 'string' ? this.playingMotion : this.playingMotion?.name) ||
      (typeof this._desiredMotion === 'string' ? this._desiredMotion : this._desiredMotion?.name) ||
      null;
    stepOverlaysAndLightGate({
      cm,
      dt,
      paramMap: this.paramMap,
      overlaySlots: this.overlaySlots,
      readParam: rp,
      writeParam: wp,
      preserveNativeLight,
      activeMotion,
      isExhausted: this._lastDirectorPlan?.flavor === 'exhausted' || activeMotion === '00_Skill_02',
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

  _getViewportSize() {
    if (this.app && this.app.renderer) {
      const res = this.app.renderer.resolution || 1;
      const w = this.app.renderer.width / res;
      const h = this.app.renderer.height / res;
      if (Number.isFinite(w) && w > 0 && Number.isFinite(h) && h > 0) {
        return { w, h };
      }
    }
    if (this.stageArea && this.stageArea.clientWidth > 0 && this.stageArea.clientHeight > 0) {
      return { w: this.stageArea.clientWidth, h: this.stageArea.clientHeight };
    }
    return { w: 900, h: 848 };
  }

  _applyTransformToModel(target) {
    if (!this.model || !target) return;
    if (this.model.scale && typeof this.model.scale.set === 'function') {
      this.model.scale.set(target.scale);
    } else if (this.model.scale) {
      this.model.scale.x = target.scale;
      this.model.scale.y = target.scale;
    }
    this.model.x = target.x;
    this.model.y = target.y;
  }

  _applyImmediateCameraForCurrentMode() {
    this._camTween.active = false;
    const { w, h } = this._getViewportSize();
    const effMode = this.framing === 'closeup' ? 'closeup' : this._cameraMode;
    const target = computeNormalizedCameraTransform({
      mode: effMode,
      viewportW: w,
      viewportH: h,
      minYDefault: this._minYDefault,
    });
    this._applyTransformToModel(target);
    if (this.followPointer && this.gaze.pointerActive) {
      this._updateGazeTargetFromClient(this.gaze.lastClientX, this.gaze.lastClientY);
    }
    return target;
  }

  getCameraMode() {
    const { w, h } = this._getViewportSize();
    const target = computeNormalizedCameraTransform({
      mode: this._cameraMode,
      viewportW: w,
      viewportH: h,
      minYDefault: this._minYDefault,
    });
    const curScale =
      this.model && this.model.scale && Number.isFinite(this.model.scale.x)
        ? this.model.scale.x
        : target.scale;
    const curX = this.model && Number.isFinite(this.model.x) ? this.model.x : target.x;
    const curY = this.model && Number.isFinite(this.model.y) ? this.model.y : target.y;
    return {
      mode: this._cameraMode,
      legacyFraming: this.framing,
      scale: Number(curScale.toFixed(6)),
      x: Number(curX.toFixed(3)),
      y: Number(curY.toFixed(3)),
      minYDefault: this._minYDefault,
      floorAlignDy: Number((FLOOR_TARGET_WORLD_Y - this._minYDefault).toFixed(4)),
      floorScreenY: target.floorScreenY !== null ? Number(target.floorScreenY.toFixed(3)) : null,
      transitioning: Boolean(this._camTween.active),
    };
  }

  setCameraMode(mode, opts = {}) {
    const raw = typeof mode === 'string' ? mode.trim().toLowerCase() : '';
    const normMode = raw === 'full' ? 'full' : (raw === 'half' || raw === 'halfbody' ? 'half' : null);
    if (!normMode) {
      return this.getCameraMode();
    }
    this._cameraMode = normMode;
    this.framing = normMode === 'full' ? 'full' : 'halfbody';

    const { w, h } = this._getViewportSize();
    const target = computeNormalizedCameraTransform({
      mode: normMode,
      viewportW: w,
      viewportH: h,
      minYDefault: this._minYDefault,
    });

    const immediate =
      Boolean(opts && opts.immediate) ||
      !this.model ||
      (opts && Number(opts.durationMs) === 0);

    if (immediate) {
      this._camTween.active = false;
      this._applyTransformToModel(target);
      if (this.followPointer && this.gaze.pointerActive) {
        this._updateGazeTargetFromClient(this.gaze.lastClientX, this.gaze.lastClientY);
      }
    } else {
      const durMs =
        opts && Number.isFinite(Number(opts.durationMs))
          ? Math.max(250, Number(opts.durationMs))
          : 320;
      const curScale =
        this.model.scale && Number.isFinite(this.model.scale.x)
          ? this.model.scale.x
          : target.scale;
      const curX = Number.isFinite(this.model.x) ? this.model.x : target.x;
      const curY = Number.isFinite(this.model.y) ? this.model.y : target.y;
      const tw = this._camTween;
      tw.active = true;
      tw.startMs = nowClockMs();
      tw.durationMs = durMs;
      tw.fromX = curX;
      tw.fromY = curY;
      tw.fromScale = curScale;
      tw.toX = target.x;
      tw.toY = target.y;
      tw.toScale = target.scale;
    }

    const snap = this.getCameraMode();
    if (typeof this.onCameraModeChange === 'function') {
      this.onCameraModeChange(snap);
    }
    return snap;
  }

  setFraming(preset = 'halfbody', opts = {}) {
    const raw = typeof preset === 'string' ? preset.trim().toLowerCase() : 'halfbody';
    if (raw === 'full' || raw === 'half' || raw === 'halfbody') {
      const camMode = raw === 'full' ? 'full' : 'half';
      return this.setCameraMode(camMode, {
        immediate: opts && typeof opts.immediate === 'boolean' ? opts.immediate : true,
        durationMs: opts?.durationMs,
      });
    }
    this.framing = 'closeup';
    this._camTween.active = false;
    if (!this.model) return this.getCameraMode();
    const { w, h } = this._getViewportSize();
    const target = computeNormalizedCameraTransform({
      mode: 'closeup',
      viewportW: w,
      viewportH: h,
      minYDefault: this._minYDefault,
    });
    this._applyTransformToModel(target);
    if (this.followPointer && this.gaze.pointerActive) {
      this._updateGazeTargetFromClient(this.gaze.lastClientX, this.gaze.lastClientY);
    }
    return this.getCameraMode();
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
    const rawMotionDur = Number(
      motionItem.duration ??
        (cubismMotion && typeof cubismMotion.getDuration === 'function'
          ? cubismMotion.getDuration()
          : cubismMotion?._loopDurationSeconds),
    );
    const isSnapshotPose =
      !isSeamlessIdle &&
      (motionItem.name === '102_めぐみん' ||
        (Number.isFinite(rawMotionDur) && rawMotionDur > 0 && rawMotionDur <= 0.25));
    const effMode = isSnapshotPose && !immediate && mode === 'native' ? 'scurve' : mode;
    const effCrossfadeMs =
      isSnapshotPose && !immediate
        ? (Number.isFinite(opts.crossfadeMs) ? Math.max(opts.crossfadeMs, 260) : 420)
        : crossfadeMs;
    const useCustomPoseBlend =
      !immediate &&
      this._poseBuffersPrimed &&
      (isSnapshotPose || (effMode !== 'native' && (effCrossfadeMs > 0 || holdMs > 0)));

    if (cubismMotion) {
      if (isSeamlessIdle) {
        const loopIdle = this.choreography.idleStyle !== 'none';
        if (typeof cubismMotion.setIsLoop === 'function') cubismMotion.setIsLoop(loopIdle);
        if (typeof cubismMotion.setIsLoopFadeIn === 'function') cubismMotion.setIsLoopFadeIn(false);
        this.idleChoreographer.resetClockForWait01();
      } else {
        // Non-cyclic entrance+hold motions (incl. 102_めぐみん 0.10s Wink pose) hold their final pose
        if (typeof cubismMotion.setIsLoop === 'function') cubismMotion.setIsLoop(false);
        if (typeof cubismMotion.setFadeOutTime === 'function') cubismMotion.setFadeOutTime(0);
      }
      if (typeof cubismMotion.setFadeInTime === 'function') {
        cubismMotion.setFadeInTime(useCustomPoseBlend ? 0 : clamp(effCrossfadeMs / 1000, 0, 2.5));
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
      if (effMode === 'spring') {
        this._poseTransition = {
          mode: 'spring',
          snapshot,
          pendingInit: true,
          startMs: now,
          holdMs,
          bodyPreRelax: opts.bodyPreRelax || 0,
          facePreRelax: opts.facePreRelax || 0,
          bodySettleMs: effCrossfadeMs,
          headSettleMs: opts.headCrossfadeMs || Math.max(420, Math.round(effCrossfadeMs * 0.68)),
          faceSettleMs: opts.faceCrossfadeMs || effCrossfadeMs,
          discreteDurationMs: Math.min(Math.max(effCrossfadeMs, 500), 920),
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
          bodyDurationMs: effCrossfadeMs,
          headDurationMs: opts.headCrossfadeMs || effCrossfadeMs,
          faceDurationMs: opts.faceCrossfadeMs || effCrossfadeMs,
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

  // --- Task 7: Costume Catalog, Slot State Machine, SwitchSeq Hot-Swap & VFX Public API ---

  setAudioContextProvider(fn) {
    this._audioContextProvider = typeof fn === 'function' ? fn : null;
  }

  _getAudioContext() {
    if (typeof this._audioContextProvider === 'function') {
      try {
        return this._audioContextProvider() || null;
      } catch {
        return null;
      }
    }
    return null;
  }

  setLastCostumeAction(action) {
    this._lastCostumeAction = action && typeof action === 'object' ? { ...action } : null;
    return this._lastCostumeAction ? { ...this._lastCostumeAction } : null;
  }

  setCostumeCatalog(catalog) {
    if (!catalog || typeof catalog !== 'object') return this.getCostumeCatalog();
    const def = buildDefaultCostumeCatalog();
    const outfits =
      Array.isArray(catalog.outfits) && catalog.outfits.length > 0
        ? catalog.outfits.map((o) => ({ ...o }))
        : def.outfits;
    const carriers =
      catalog.carriers && typeof catalog.carriers === 'object' && Object.keys(catalog.carriers).length > 0
        ? Object.fromEntries(Object.entries(catalog.carriers).map(([k, v]) => [k, { ...v }]))
        : def.carriers;
    const rawVfx = catalog.vfxPresets || catalog.vfx_presets;
    const vfxPresets =
      Array.isArray(rawVfx) && rawVfx.length > 0
        ? rawVfx.map((p) => ({ ...p }))
        : def.vfxPresets;
    const defaultOutfit =
      typeof (catalog.defaultOutfit || catalog.default_outfit) === 'string'
        ? catalog.defaultOutfit || catalog.default_outfit
        : 'school_outfit';
    const standardDefaultSlots = normalizeStandardSlots(
      catalog.standardDefaultSlots || catalog.standard_default_slots || DEFAULT_STANDARD_SLOTS,
    );
    this._costumeCatalog = {
      outfits,
      carriers,
      vfxPresets,
      defaultOutfit,
      standardDefaultSlots,
    };

    const curCarrier = this._getCarrierMeta(this._currentCarrierId);
    if (curCarrier && Number.isFinite(Number(curCarrier.min_y_default))) {
      this._minYDefault = Number(curCarrier.min_y_default);
      this._floorAlignDy = Number((FLOOR_TARGET_WORLD_Y - this._minYDefault).toFixed(4));
    }
    return this.getCostumeCatalog();
  }

  getCostumeCatalog() {
    const c = this._costumeCatalog || buildDefaultCostumeCatalog();
    return {
      outfits: c.outfits.map((o) => ({ ...o })),
      carriers: Object.fromEntries(Object.entries(c.carriers).map(([k, v]) => [k, { ...v }])),
      vfxPresets: c.vfxPresets.map((p) => ({ ...p })),
      defaultOutfit: c.defaultOutfit || 'school_outfit',
      standardDefaultSlots: { ...DEFAULT_STANDARD_SLOTS },
    };
  }

  _getOutfitMeta(outfitId) {
    if (typeof outfitId !== 'string' || !outfitId.trim()) return null;
    const key = outfitId.trim();
    return (this._costumeCatalog?.outfits || []).find((o) => o.id === key) || null;
  }

  _getCarrierMeta(carrierId) {
    if (typeof carrierId !== 'string' || !carrierId.trim()) return null;
    return this._costumeCatalog?.carriers?.[carrierId.trim()] || null;
  }

  _getAvailableMotionNames() {
    if (Array.isArray(this.modelMeta?.motions) && this.modelMeta.motions.length > 0) {
      return this.modelMeta.motions.map((m) => (typeof m === 'string' ? m : m.name)).filter(Boolean);
    }
    const base19 = [
      '00_Anger_01', '00_Anger_02', '00_Anger_03', '00_Appeal_01', '00_Cry_01',
      '00_Doubt_01', '00_Excite_01', '00_Happy_01', '00_Happy_02', '00_Pride_01',
      '00_Puzzle_01', '00_Sad_01', '00_Serious_01', '00_Shame_01', '00_Skill_01',
      '00_Skill_02', '00_Surprise_01', '00_Upset_01', '00_Wait_01',
    ];
    const cm = this._getCarrierMeta(this._currentCarrierId);
    const excl = Array.isArray(cm?.exclusive_motions) ? cm.exclusive_motions : [];
    return excl.length > 0 ? [...base19, ...excl] : base19;
  }

  _getExclusiveMotionNames() {
    const cm = this._getCarrierMeta(this._currentCarrierId);
    if (Array.isArray(this.modelMeta?.exclusive_motions)) {
      return [...this.modelMeta.exclusive_motions];
    }
    return Array.isArray(cm?.exclusive_motions) ? [...cm.exclusive_motions] : [];
  }

  _getPhysicsProfileInfo() {
    if (this.physicsEngine && typeof this.physicsEngine.getActiveProfileInfo === 'function') {
      const info = this.physicsEngine.getActiveProfileInfo();
      if (info && typeof info === 'object') {
        return {
          profileId: info.profileId || this._currentCarrierId,
          activeDofs: Number.isFinite(Number(info.activeDofs)) ? Number(info.activeDofs) : 0,
        };
      }
    }
    return {
      profileId: this._currentCarrierId,
      activeDofs: this.physicsEngine?._activeBodyCount ?? 12,
    };
  }

  _emitCostumeChange() {
    if (typeof this.onCostumeChange === 'function') {
      this.onCostumeChange(this.getCostumeState(), this.modelMeta);
    }
  }

  getCostumeState() {
    const outfitMeta = this._getOutfitMeta(this._currentOutfit);
    const carrierMeta = this._getCarrierMeta(this._currentCarrierId);
    const lockedHeadgearOption =
      this._currentOutfit === 'standard'
        ? (this._standardSlots.headgear === 'wizard_hat'
            ? 'beast_ears'
            : (this._standardSlots.headgear === 'beast_ears' ? 'wizard_hat' : null))
        : null;
    const physInfo = this._getPhysicsProfileInfo();
    return {
      outfit: this._currentOutfit,
      outfitName: outfitMeta?.name || this._currentOutfit,
      carrierId: this._currentCarrierId,
      modelUrl: this.modelMeta?.modelUrl || carrierMeta?.model_url || null,
      slots: { ...this._standardSlots },
      lockedHeadgearOption,
      cameraMode: this._cameraMode,
      legacyFraming: this.framing,
      vfxPreset: this._vfxPreset,
      sfxEnabled: this._sfxEnabled,
      switching: Boolean(this._switching),
      switchSeq: this._switchSeq,
      availableMotions: this._getAvailableMotionNames(),
      exclusiveMotions: this._getExclusiveMotionNames(),
      physicsProfileId: physInfo.profileId,
      activePhysicsDofs: physInfo.activeDofs,
      lastCostumeAction: this._lastCostumeAction ? { ...this._lastCostumeAction } : null,
    };
  }

  setCostumeVfxPreset(presetId, opts = {}) {
    if (presetId !== null && presetId !== undefined) {
      const key = typeof presetId === 'string' ? presetId.trim() : '';
      if (!VALID_VFX_PRESET_IDS.has(key)) {
        return {
          ok: false,
          vfxPreset: this._vfxPreset,
          sfxEnabled: this._sfxEnabled,
        };
      }
      this._vfxPreset = key;
    }
    if (opts && typeof opts.sfxEnabled === 'boolean') {
      this._sfxEnabled = opts.sfxEnabled;
    }
    return {
      ok: true,
      vfxPreset: this._vfxPreset,
      sfxEnabled: this._sfxEnabled,
    };
  }

  _computeVfxAnchor(localizedSlot = null) {
    const { w, h } = this._getViewportSize();
    const scale =
      this.model && this.model.scale && Number.isFinite(this.model.scale.x)
        ? this.model.scale.x
        : computeNormalizedCameraTransform({
            mode: this._cameraMode,
            viewportW: w,
            viewportH: h,
            minYDefault: this._minYDefault,
          }).scale;
    const mx =
      this.model && Number.isFinite(this.model.x) ? this.model.x : w * 0.5 - scale * CANVAS_ORIGIN_X;
    const my =
      this.model && Number.isFinite(this.model.y) ? this.model.y : h * 0.5 - scale * CANVAS_ORIGIN_Y;

    const toScreenX = (wx) => mx + scale * (wx + CANVAS_ORIGIN_X);
    const toScreenY = (wy) => my + scale * (CANVAS_ORIGIN_Y - wy);

    if (localizedSlot === 'headgear') {
      return {
        centerX: clamp(toScreenX(0), 60, w - 60),
        centerY: clamp(toScreenY(1750), 60, h - 60),
        radiusX: Math.max(70, 420 * scale),
        radiusY: Math.max(60, 340 * scale),
      };
    }
    if (localizedSlot === 'eyepatch') {
      return {
        centerX: clamp(toScreenX(110), 60, w - 60),
        centerY: clamp(toScreenY(1395), 60, h - 60),
        radiusX: Math.max(48, 220 * scale),
        radiusY: Math.max(48, 220 * scale),
      };
    }
    if (localizedSlot === 'cape') {
      return {
        centerX: clamp(toScreenX(0), 60, w - 60),
        centerY: clamp(toScreenY(850), 60, h - 60),
        radiusX: Math.max(95, 580 * scale),
        radiusY: Math.max(85, 520 * scale),
      };
    }
    return {
      centerX: clamp(toScreenX(0), 80, w - 80),
      centerY: clamp(this._cameraMode === 'full' ? toScreenY(220) : toScreenY(960), 80, h - 80),
      radiusX: Math.max(120, 680 * scale),
      radiusY: Math.max(170, (this._cameraMode === 'full' ? 1480 : 960) * scale),
    };
  }

  async previewCostumeVfx(presetId = null, opts = {}) {
    const targetId =
      presetId !== null && presetId !== undefined ? String(presetId).trim() : this._vfxPreset;
    if (!VALID_VFX_PRESET_IDS.has(targetId)) {
      return {
        ok: false,
        presetId: this._vfxPreset,
        mode: 'full',
        durationMs: 0,
        sfxPlayed: false,
        activeParticlesPeak: 0,
      };
    }
    const localizedSlot =
      opts && typeof opts.localizedSlot === 'string' && opts.localizedSlot.trim()
        ? opts.localizedSlot.trim()
        : null;
    const mode = localizedSlot ? 'localized' : 'full';
    const anchor = this._computeVfxAnchor(localizedSlot);
    const sfxFlag =
      opts && typeof opts.sfxEnabled === 'boolean' ? opts.sfxEnabled : this._sfxEnabled;
    const sfxPlayed = playCostumeChime(this._getAudioContext(), targetId, {
      sfxEnabled: sfxFlag,
      localized: mode === 'localized',
    });

    if (targetId === 'none') {
      this._vfxPool.start({ presetId: 'none', mode });
      return {
        ok: true,
        presetId: 'none',
        mode,
        durationMs: 0,
        sfxPlayed: false,
        activeParticlesPeak: 0,
      };
    }

    const preset = VFX_PRESETS[targetId];
    const durationMs = mode === 'localized' ? preset.localizedDurationMs : preset.durationMs;

    if (!this.app || opts?.simulateSync === true) {
      this._vfxPool.start({
        presetId: targetId,
        mode,
        centerX: anchor.centerX,
        centerY: anchor.centerY,
        radiusX: anchor.radiusX,
        radiusY: anchor.radiusY,
        holdAtPeak: false,
      });
      let guard = 0;
      while (this._vfxPool.active && guard < 240) {
        this._vfxPool.step(1 / 60);
        guard += 1;
      }
      return {
        ok: true,
        presetId: targetId,
        mode,
        durationMs,
        sfxPlayed,
        activeParticlesPeak: this._vfxPool.activeParticlesPeak,
      };
    }

    await new Promise((resolve) => {
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        resolve();
      };
      this._vfxPool.start({
        presetId: targetId,
        mode,
        centerX: anchor.centerX,
        centerY: anchor.centerY,
        radiusX: anchor.radiusX,
        radiusY: anchor.radiusY,
        holdAtPeak: false,
        onComplete: finish,
      });
      if (typeof setTimeout === 'function') {
        setTimeout(finish, durationMs + 420);
      }
    });

    return {
      ok: true,
      presetId: targetId,
      mode,
      durationMs,
      sfxPlayed,
      activeParticlesPeak: this._vfxPool.activeParticlesPeak,
    };
  }

  _delayMs(ms) {
    const d = Math.max(0, Number(ms) || 0);
    if (d === 0 || typeof setTimeout !== 'function') return Promise.resolve();
    return new Promise((resolve) => setTimeout(resolve, d));
  }

  _applyStandardSlotMaskInPlace(resolved) {
    this._standardSlots = { ...resolved.slots };
    this._slotMaskState = {
      hideHatPart: Boolean(resolved.hideHatPart),
      hideCapeMeshes: Boolean(resolved.hideCapeMeshes),
      hideLeftEyeMeshes: Boolean(resolved.hideLeftEyeMeshes),
      attachEyepatchMesh: Boolean(resolved.attachEyepatchMesh),
    };
    const liveCm =
      this._lastCoreModel &&
      (!('_model' in this._lastCoreModel) || Boolean(this._lastCoreModel._model))
        ? this._lastCoreModel
        : null;
    if (this.physicsEngine && typeof this.physicsEngine.setSlotMask === 'function') {
      this.physicsEngine.setSlotMask(
        {
          hideHatPart: this._slotMaskState.hideHatPart,
          hideCapeMeshes: this._slotMaskState.hideCapeMeshes,
        },
        liveCm,
      );
    }
    this._syncEyepatchOverlayAttachment();
    if (liveCm) {
      this._applyPreCoreUpdateMasksAndCapture(liveCm);
    }
  }

  async _loadAndMountCarrier({
    outfitId,
    carrierId,
    slots,
    maskState,
    vfxPreset = null,
    localizedSlot = null,
    playDebut = true,
    skipDebut = false,
    fromAiTurn = false,
    immediate = false,
  }) {
    const mySeq = ++this._switchSeq;
    this._switching = true;

    const effVfx =
      immediate
        ? 'none'
        : (typeof vfxPreset === 'string' && VALID_VFX_PRESET_IDS.has(vfxPreset)
            ? vfxPreset
            : this._vfxPreset);
    const vfxMode = localizedSlot ? 'localized' : 'full';
    const anchor = this._computeVfxAnchor(localizedSlot);

    if (effVfx !== 'none') {
      playCostumeChime(this._getAudioContext(), effVfx, {
        sfxEnabled: this._sfxEnabled,
        localized: vfxMode === 'localized',
      });
    }

    let peakPromise = Promise.resolve();
    if (effVfx !== 'none') {
      const preset = VFX_PRESETS[effVfx];
      const peakMs = vfxMode === 'localized' ? preset.localizedPeakMs : preset.swapPeakMs;
      if (this.app) {
        peakPromise = new Promise((resolve) => {
          let resolved = false;
          const onPeak = () => {
            if (resolved) return;
            resolved = true;
            resolve();
          };
          this._vfxPool.start({
            presetId: effVfx,
            mode: vfxMode,
            centerX: anchor.centerX,
            centerY: anchor.centerY,
            radiusX: anchor.radiusX,
            radiusY: anchor.radiusY,
            holdAtPeak: true,
            maxHoldMs: 1200,
            onSwapPeak: onPeak,
          });
          if (typeof setTimeout === 'function') {
            setTimeout(onPeak, peakMs + 60);
          }
        });
      } else {
        // Headless test mode (no PIXI ticker): start VFX deterministically without hanging
        this._vfxPool.start({
          presetId: effVfx,
          mode: vfxMode,
          centerX: anchor.centerX,
          centerY: anchor.centerY,
          radiusX: anchor.radiusX,
          radiusY: anchor.radiusY,
          holdAtPeak: false,
        });
      }
    }

    let newModel = null;
    let nextMeta = null;
    try {
      const fetchFn = this._getFetchFn();
      const metaUrl = `/api/model?costume=${encodeURIComponent(outfitId)}&carrier=${encodeURIComponent(carrierId)}`;
      const resp = await fetchFn(metaUrl, { cache: 'no-store' });
      if (mySeq !== this._switchSeq) {
        return { ok: false, superseded: true, switchSeq: mySeq };
      }
      if (!resp || !resp.ok) {
        throw new Error(`获取模型配置失败 (HTTP ${resp ? resp.status : 0})`);
      }
      nextMeta = await resp.json();
      if (mySeq !== this._switchSeq) {
        return { ok: false, superseded: true, switchSeq: mySeq };
      }

      const modelUrl = normalizeModelUrl(nextMeta.modelUrl || this._getCarrierMeta(carrierId)?.model_url);
      newModel = await this._loadLive2DModelFromUrl(modelUrl);
      if (mySeq !== this._switchSeq) {
        this._destroyModelInstance(newModel, carrierId);
        return { ok: false, superseded: true, switchSeq: mySeq };
      }

      await peakPromise;
      if (mySeq !== this._switchSeq) {
        this._destroyModelInstance(newModel, carrierId);
        return { ok: false, superseded: true, switchSeq: mySeq };
      }

      // Atomic swap at peak veil: detach & destroy old model, mount new model
      const oldModel = this.model;
      const oldCarrierId = this._currentCarrierId;
      const oldCleanup = this._activeModelCleanup;
      this._activeModelCleanup = null;
      if (typeof oldCleanup === 'function') {
        try {
          oldCleanup();
        } catch {}
      }
      if (oldModel) {
        if (this.app?.stage && typeof this.app.stage.removeChild === 'function') {
          try {
            this.app.stage.removeChild(oldModel);
          } catch {}
        }
        this._destroyModelInstance(oldModel, oldCarrierId);
      }
      this._lastCoreModel = null;

      // Clear stale motion/overlay/transition buffers while keeping lipSyncEngine untouched!
      this._poseTransition = null;
      this._poseBuffersPrimed = false;
      this._exhaleMod = null;
      this._blinkMask = null;
      if (!fromAiTurn) {
        this._lastDirectorPlan = null;
        this.overlaySlots.clear();
        this.activeOverlays.clear();
      }

      this._mountLoadedModel(newModel, nextMeta, {
        outfitId,
        carrierId,
        slots,
        maskState,
      });

      // Immediately snap floor-aligned camera so the new model never floats or slides in
      this._applyImmediateCameraForCurrentMode();

      if (effVfx !== 'none') {
        this._vfxPool.releasePeakHold();
      }

      // Trigger debut motion (or preserve active AI director motion seamlessly)
      const outfitMeta = this._getOutfitMeta(outfitId);
      const motions = Array.isArray(nextMeta.motions) ? nextMeta.motions : [];
      const idleName = nextMeta.idleMotion || '00_Wait_01';
      let targetMotionName = idleName;
      if (fromAiTurn && this._lastDirectorPlan?.motion) {
        const hasPlanMotion = motions.some((m) => m.name === this._lastDirectorPlan.motion);
        targetMotionName = hasPlanMotion ? this._lastDirectorPlan.motion : idleName;
      } else if (playDebut && !skipDebut) {
        const cand =
          (carrierId === 'Megumin_Standard_BeastEars_Variant' ? '00_Excite_02' : null) ||
          nextMeta.debut_motion ||
          outfitMeta?.debut_motion ||
          idleName;
        targetMotionName = motions.some((m) => m.name === cand) ? cand : idleName;
      }
      const motionItem =
        motions.find((m) => m.name === targetMotionName) ||
        motions.find((m) => m.name === idleName) ||
        motions[0] ||
        null;
      if (motionItem) {
        this.playMotion(motionItem, {
          immediate: targetMotionName === idleName,
          _preserveDirectorPlan: Boolean(fromAiTurn),
        }).catch(() => {});
      }

      if (mySeq === this._switchSeq) {
        this._switching = false;
      }
      this._emitCostumeChange();
      return {
        ok: true,
        outfit: this._currentOutfit,
        carrierId: this._currentCarrierId,
        slots: { ...this._standardSlots },
        switchSeq: mySeq,
        vfxPreset: effVfx,
        availableMotions: this._getAvailableMotionNames(),
      };
    } catch (err) {
      if (newModel && newModel !== this.model) {
        this._destroyModelInstance(newModel, carrierId);
      }
      this._vfxPool.fadeOutCleanly();
      if (mySeq === this._switchSeq) {
        this._switching = false;
      }
      this._emitStatus('');
      return {
        ok: false,
        error: err instanceof Error ? err.message : String(err),
        switchSeq: mySeq,
      };
    }
  }

  async setCostume(outfitId, opts = {}) {
    const key = typeof outfitId === 'string' ? outfitId.trim() : '';
    const outfitMeta = this._getOutfitMeta(key);
    if (!outfitMeta) {
      return { ok: false, reason: 'unknown_outfit' };
    }

    const effVfx =
      opts && typeof opts.vfxPreset === 'string' && VALID_VFX_PRESET_IDS.has(opts.vfxPreset)
        ? opts.vfxPreset
        : this._vfxPreset;

    // Handle standard outfit (default bare base unless opts.slots explicitly provided)
    if (key === 'standard') {
      const targetSlots = opts && opts.slots ? normalizeStandardSlots(opts.slots) : { ...DEFAULT_STANDARD_SLOTS };

      // Honor two-step via_none headgear rule even when invoked through setCostume()
      if (this._currentOutfit === 'standard') {
        const hgPlan = planSlotTransition(this._standardSlots, 'headgear', targetSlots.headgear);
        if (hgPlan.ok && hgPlan.reason === 'via_none') {
          const midSlots = { ...this._standardSlots, headgear: 'none' };
          const midRes = resolveStandardCarrierAndMask(midSlots);
          if (midRes.carrierId === this._currentCarrierId && this.model) {
            this._applyStandardSlotMaskInPlace(midRes);
            this._emitCostumeChange();
          } else {
            const rMid = await this._loadAndMountCarrier({
              outfitId: 'standard',
              carrierId: midRes.carrierId,
              slots: midSlots,
              maskState: midRes,
              vfxPreset: effVfx,
              localizedSlot: 'headgear',
              playDebut: false,
              fromAiTurn: Boolean(opts.fromAiTurn),
              immediate: Boolean(opts.immediate),
            });
            if (!rMid.ok) return rMid;
          }
          if (!opts.immediate) {
            await this._delayMs(Number.isFinite(Number(opts.stepBeatMs)) ? Number(opts.stepBeatMs) : 220);
          }
        }
      }

      const resolved = resolveStandardCarrierAndMask(targetSlots);
      if (this._currentOutfit === 'standard' && this._currentCarrierId === resolved.carrierId && this.model) {
        const seq = ++this._switchSeq;
        this._applyStandardSlotMaskInPlace(resolved);
        if (effVfx !== 'none' && !opts.immediate) {
          const anchor = this._computeVfxAnchor('headgear');
          playCostumeChime(this._getAudioContext(), effVfx, {
            sfxEnabled: this._sfxEnabled,
            localized: true,
          });
          this._vfxPool.start({
            presetId: effVfx,
            mode: 'localized',
            centerX: anchor.centerX,
            centerY: anchor.centerY,
            radiusX: anchor.radiusX,
            radiusY: anchor.radiusY,
            holdAtPeak: false,
          });
        }
        this._emitCostumeChange();
        return {
          ok: true,
          interrupted: Boolean(opts.interrupted),
          outfit: this._currentOutfit,
          carrierId: this._currentCarrierId,
          slots: { ...this._standardSlots },
          switchSeq: seq,
          vfxPreset: effVfx,
          availableMotions: this._getAvailableMotionNames(),
        };
      }

      const res = await this._loadAndMountCarrier({
        outfitId: 'standard',
        carrierId: resolved.carrierId,
        slots: resolved.slots,
        maskState: resolved,
        vfxPreset: effVfx,
        playDebut: !opts.skipDebut,
        skipDebut: Boolean(opts.skipDebut),
        fromAiTurn: Boolean(opts.fromAiTurn),
        immediate: Boolean(opts.immediate),
      });
      if (!res.ok) return res;
      return {
        ...res,
        interrupted: Boolean(opts.interrupted),
      };
    }

    // Non-standard 1:1 outfit
    const targetCarrier = outfitMeta.default_carrier;
    if (this._currentOutfit === key && this._currentCarrierId === targetCarrier && this.model) {
      return {
        ok: true,
        interrupted: Boolean(opts.interrupted),
        outfit: this._currentOutfit,
        carrierId: this._currentCarrierId,
        slots: { ...this._standardSlots },
        switchSeq: this._switchSeq,
        vfxPreset: effVfx,
        availableMotions: this._getAvailableMotionNames(),
      };
    }

    const res = await this._loadAndMountCarrier({
      outfitId: key,
      carrierId: targetCarrier,
      slots: { ...DEFAULT_STANDARD_SLOTS },
      maskState: {
        hideHatPart: false,
        hideCapeMeshes: false,
        hideLeftEyeMeshes: false,
        attachEyepatchMesh: false,
      },
      vfxPreset: effVfx,
      playDebut: !opts.skipDebut,
      skipDebut: Boolean(opts.skipDebut),
      fromAiTurn: Boolean(opts.fromAiTurn),
      immediate: Boolean(opts.immediate),
    });
    if (!res.ok) return res;
    return {
      ...res,
      interrupted: Boolean(opts.interrupted),
    };
  }

  async setStandardSlot(slot, target, opts = {}) {
    const startSlots =
      this._currentOutfit === 'standard' ? this._standardSlots : DEFAULT_STANDARD_SLOTS;
    const plan = planSlotTransition(startSlots, slot, target);
    if (!plan.ok) {
      return {
        ok: false,
        reason: plan.reason,
        steps: [],
        carrierReloaded: false,
        carrierId: this._currentCarrierId,
        slots: { ...this._standardSlots },
      };
    }

    const effVfx =
      opts && typeof opts.vfxPreset === 'string' && VALID_VFX_PRESET_IDS.has(opts.vfxPreset)
        ? opts.vfxPreset
        : this._vfxPreset;

    // If not currently in 'standard', enter standard directly at target slots (carrierReloaded = true)
    if (this._currentOutfit !== 'standard') {
      const resolved = resolveStandardCarrierAndMask(plan.nextState);
      const loadRes = await this._loadAndMountCarrier({
        outfitId: 'standard',
        carrierId: resolved.carrierId,
        slots: resolved.slots,
        maskState: resolved,
        vfxPreset: effVfx,
        localizedSlot: null,
        playDebut: !opts.skipDebut,
        skipDebut: Boolean(opts.skipDebut),
        fromAiTurn: Boolean(opts.fromAiTurn),
        immediate: Boolean(opts.immediate),
      });
      if (!loadRes.ok) {
        return {
          ok: false,
          reason: loadRes.superseded ? 'superseded' : 'load_failed',
          steps: plan.steps,
          carrierReloaded: false,
          carrierId: this._currentCarrierId,
          slots: { ...this._standardSlots },
        };
      }
      return {
        ok: true,
        reason: plan.reason,
        steps: plan.steps,
        carrierReloaded: true,
        carrierId: this._currentCarrierId,
        slots: { ...this._standardSlots },
      };
    }

    if (plan.reason === 'noop') {
      return {
        ok: true,
        reason: 'noop',
        steps: [],
        carrierReloaded: false,
        carrierId: this._currentCarrierId,
        slots: { ...this._standardSlots },
      };
    }

    let carrierReloaded = false;
    let workingSlots = { ...this._standardSlots };
    const beatMs = opts && opts.immediate ? 0 : (Number.isFinite(Number(opts.stepBeatMs)) ? Number(opts.stepBeatMs) : 220);

    for (let i = 0; i < plan.steps.length; i++) {
      const step = plan.steps[i];
      workingSlots = { ...workingSlots, [step.slot]: step.to };
      const resolved = resolveStandardCarrierAndMask(workingSlots);

      if (resolved.carrierId === this._currentCarrierId && this.model) {
        // Same-carrier zero-reload toggle!
        const seqAfterMask = ++this._switchSeq;
        if (effVfx !== 'none' && !opts.immediate) {
          const anchor = this._computeVfxAnchor(step.slot);
          playCostumeChime(this._getAudioContext(), effVfx, {
            sfxEnabled: this._sfxEnabled,
            localized: true,
          });
          this._vfxPool.start({
            presetId: effVfx,
            mode: 'localized',
            centerX: anchor.centerX,
            centerY: anchor.centerY,
            radiusX: anchor.radiusX,
            radiusY: anchor.radiusY,
            holdAtPeak: false,
          });
        }
        this._applyStandardSlotMaskInPlace(resolved);
        this._emitCostumeChange();

        if (i < plan.steps.length - 1 && beatMs > 0) {
          await this._delayMs(beatMs);
          if (this._switchSeq !== seqAfterMask) {
            return {
              ok: false,
              reason: 'superseded',
              steps: plan.steps.slice(0, i + 1),
              carrierReloaded,
              carrierId: this._currentCarrierId,
              slots: { ...this._standardSlots },
            };
          }
        }
      } else {
        // Cross-carrier hot-swap with localized VFX
        const loadRes = await this._loadAndMountCarrier({
          outfitId: 'standard',
          carrierId: resolved.carrierId,
          slots: resolved.slots,
          maskState: resolved,
          vfxPreset: effVfx,
          localizedSlot: step.slot,
          playDebut: i === plan.steps.length - 1 && !opts.skipDebut,
          skipDebut: i < plan.steps.length - 1 || Boolean(opts.skipDebut),
          fromAiTurn: Boolean(opts.fromAiTurn),
          immediate: Boolean(opts.immediate),
        });
        if (!loadRes.ok) {
          return {
            ok: false,
            reason: loadRes.superseded ? 'superseded' : 'load_failed',
            steps: plan.steps.slice(0, i + 1),
            carrierReloaded,
            carrierId: this._currentCarrierId,
            slots: { ...this._standardSlots },
          };
        }
        carrierReloaded = true;
        const seqAfterLoad = loadRes.switchSeq;
        if (i < plan.steps.length - 1 && beatMs > 0) {
          await this._delayMs(beatMs);
          if (this._switchSeq !== seqAfterLoad) {
            return {
              ok: false,
              reason: 'superseded',
              steps: plan.steps.slice(0, i + 1),
              carrierReloaded,
              carrierId: this._currentCarrierId,
              slots: { ...this._standardSlots },
            };
          }
        }
      }
    }

    return {
      ok: true,
      reason: plan.reason,
      steps: plan.steps,
      carrierReloaded,
      carrierId: this._currentCarrierId,
      slots: { ...this._standardSlots },
    };
  }

  setPetMode(enabled) {
    this.petMode = Boolean(enabled);
    return this.petMode;
  }

  /**
   * Zero-readback CPU-side Cubism geometric projection onto a cols x rows hit grid.
   * Compatible with WebGL preserveDrawingBuffer: false (zero framebuffer copy / zero GPU stall).
   */
  rasterizeModelHitGrid(outGrid, cols = 96, rows = 144, opts = {}) {
    const c = Math.max(1, (Number(cols) | 0) || 96);
    const r = Math.max(1, (Number(rows) | 0) || 144);
    const total = c * r;
    const grid = outGrid && outGrid.length >= total ? outGrid : new Uint8Array(total);
    grid.fill(0);

    const model = this.model;
    if (!model || model.visible === false || (Number.isFinite(model.alpha) && model.alpha <= 0.01)) {
      return { grid, filledCount: 0, source: 'empty' };
    }

    const safeOpts = opts && typeof opts === 'object' ? opts : {};
    const vp = this._getViewportSize();
    const vw = Number.isFinite(Number(safeOpts.viewportW)) && Number(safeOpts.viewportW) > 0
      ? Number(safeOpts.viewportW)
      : vp.w;
    const vh = Number.isFinite(Number(safeOpts.viewportH)) && Number(safeOpts.viewportH) > 0
      ? Number(safeOpts.viewportH)
      : vp.h;
    if (vw <= 0 || vh <= 0) {
      return { grid, filledCount: 0, source: 'empty' };
    }

    const fallbackCam = computeNormalizedCameraTransform({
      mode: this.framing === 'closeup' ? 'closeup' : this._cameraMode,
      viewportW: vw,
      viewportH: vh,
      minYDefault: this._minYDefault,
    });
    const scaleX =
      model.scale && Number.isFinite(model.scale.x) && model.scale.x > 0
        ? model.scale.x
        : fallbackCam.scale;
    const scaleY =
      model.scale && Number.isFinite(model.scale.y) && model.scale.y > 0
        ? model.scale.y
        : scaleX;
    const mx = Number.isFinite(model.x) ? model.x : fallbackCam.x;
    const my = Number.isFinite(model.y) ? model.y : fallbackCam.y;

    const cm = model.internalModel?.coreModel || this._lastCoreModel || null;
    const raw = cm && (cm._model || cm);
    const drawables = raw && raw.drawables;
    if (drawables && Number(drawables.count) > 0 && drawables.vertexPositions) {
      const count = drawables.count | 0;
      const ops = drawables.opacities || null;
      const flags = drawables.dynamicFlags || null;
      const vps = drawables.vertexPositions;
      const idxs = drawables.indices || null;
      const ci = raw.canvasinfo || null;
      const ppu = Number(ci?.PixelsPerUnit) > 0 ? Number(ci.PixelsPerUnit) : 1.0;
      const originX = Number.isFinite(Number(ci?.CanvasOriginX))
        ? Number(ci.CanvasOriginX)
        : CANVAS_ORIGIN_X;
      const originY = Number.isFinite(Number(ci?.CanvasOriginY))
        ? Number(ci.CanvasOriginY)
        : CANVAS_ORIGIN_Y;

      const invW = c / vw;
      const invH = r / vh;
      const sxScale = scaleX * ppu * invW;
      const syScale = scaleY * ppu * invH;
      const ox = (mx + scaleX * originX) * invW;
      const oy = (my + scaleY * originY) * invH;
      let filledCount = 0;

      for (let d = 0; d < count; d += 1) {
        if (ops && ops[d] <= 0.05) continue;
        if (flags && (flags[d] & 1) === 0) continue;
        const vpArr = vps[d];
        if (!vpArr || vpArr.length < 6) continue;
        const ind = idxs && idxs[d];

        if (ind && ind.length >= 3) {
          const indLen = ind.length;
          for (let t = 0; t < indLen; t += 3) {
            const i0 = ind[t] << 1;
            const i1 = ind[t + 1] << 1;
            const i2 = ind[t + 2] << 1;
            if (i0 + 1 >= vpArr.length || i1 + 1 >= vpArr.length || i2 + 1 >= vpArr.length) continue;
            const x0 = ox + vpArr[i0] * sxScale;
            const y0 = oy - vpArr[i0 + 1] * syScale;
            const x1 = ox + vpArr[i1] * sxScale;
            const y1 = oy - vpArr[i1 + 1] * syScale;
            const x2 = ox + vpArr[i2] * sxScale;
            const y2 = oy - vpArr[i2 + 1] * syScale;
            if (
              !Number.isFinite(x0) || !Number.isFinite(y0) ||
              !Number.isFinite(x1) || !Number.isFinite(y1) ||
              !Number.isFinite(x2) || !Number.isFinite(y2)
            ) {
              continue;
            }
            const minX = x0 < x1 ? (x0 < x2 ? x0 : x2) : (x1 < x2 ? x1 : x2);
            const maxX = x0 > x1 ? (x0 > x2 ? x0 : x2) : (x1 > x2 ? x1 : x2);
            const minY = y0 < y1 ? (y0 < y2 ? y0 : y2) : (y1 < y2 ? y1 : y2);
            const maxY = y0 > y1 ? (y0 > y2 ? y0 : y2) : (y1 > y2 ? y1 : y2);
            const gx0 = minX < 0 ? 0 : (minX >= c ? c : minX | 0);
            const gx1 = maxX < 0 ? -1 : (maxX >= c ? c - 1 : maxX | 0);
            const gy0 = minY < 0 ? 0 : (minY >= r ? r : minY | 0);
            const gy1 = maxY < 0 ? -1 : (maxY >= r ? r - 1 : maxY | 0);
            if (gx0 > gx1 || gy0 > gy1) continue;
            if (gx0 === gx1 && gy0 === gy1) {
              const cell = gy0 * c + gx0;
              if (!grid[cell]) {
                grid[cell] = 1;
                filledCount += 1;
              }
              continue;
            }
            const dx01 = x1 - x0;
            const dy01 = y1 - y0;
            const dx12 = x2 - x1;
            const dy12 = y2 - y1;
            const dx20 = x0 - x2;
            const dy20 = y0 - y2;
            const area = dx01 * (y2 - y0) - dy01 * (x2 - x0);
            if (area > -1e-4 && area < 1e-4) {
              const cell = gy0 * c + gx0;
              if (!grid[cell]) {
                grid[cell] = 1;
                filledCount += 1;
              }
              continue;
            }
            const sign = area > 0 ? 1 : -1;
            for (let gy = gy0; gy <= gy1; gy += 1) {
              const py = gy + 0.5;
              const rowOff = gy * c;
              for (let gx = gx0; gx <= gx1; gx += 1) {
                if (grid[rowOff + gx]) continue;
                const px = gx + 0.5;
                if ((dx01 * (py - y0) - dy01 * (px - x0)) * sign < -0.25) continue;
                if ((dx12 * (py - y1) - dy12 * (px - x1)) * sign < -0.25) continue;
                if ((dx20 * (py - y2) - dy20 * (px - x2)) * sign < -0.25) continue;
                grid[rowOff + gx] = 1;
                filledCount += 1;
              }
            }
          }
        } else {
          // Vertex-envelope fallback when indices are unavailable
          let minX = Infinity;
          let maxX = -Infinity;
          let minY = Infinity;
          let maxY = -Infinity;
          for (let k = 0; k < vpArr.length; k += 2) {
            const gx = ox + vpArr[k] * sxScale;
            const gy = oy - vpArr[k + 1] * syScale;
            if (!Number.isFinite(gx) || !Number.isFinite(gy)) continue;
            if (gx < minX) minX = gx;
            if (gx > maxX) maxX = gx;
            if (gy < minY) minY = gy;
            if (gy > maxY) maxY = gy;
          }
          const gx0 = minX < 0 ? 0 : (minX >= c ? c : minX | 0);
          const gx1 = maxX < 0 ? -1 : (maxX >= c ? c - 1 : maxX | 0);
          const gy0 = minY < 0 ? 0 : (minY >= r ? r : minY | 0);
          const gy1 = maxY < 0 ? -1 : (maxY >= r ? r - 1 : maxY | 0);
          for (let gy = gy0; gy <= gy1; gy += 1) {
            const rowOff = gy * c;
            for (let gx = gx0; gx <= gx1; gx += 1) {
              if (!grid[rowOff + gx]) {
                grid[rowOff + gx] = 1;
                filledCount += 1;
              }
            }
          }
        }
      }
      if (filledCount > 0) {
        return { grid, filledCount, source: 'cubism_drawables' };
      }
    }

    // Geometric parts-envelope fallback from PIXI model bounds (for lightweight/mock models)
    let bx = mx;
    let by = my;
    let bw = Number.isFinite(model.width) && model.width > 0 ? model.width : scaleX * 3000.0;
    let bh = Number.isFinite(model.height) && model.height > 0 ? model.height : scaleY * 4500.0;
    if (typeof model.getBounds === 'function') {
      try {
        const b = model.getBounds();
        if (b && Number.isFinite(b.width) && b.width > 1 && Number.isFinite(b.height) && b.height > 1) {
          bx = b.x;
          by = b.y;
          bw = b.width;
          bh = b.height;
        }
      } catch {}
    }
    const normX0 = clamp(bx / vw, 0, 1);
    const normY0 = clamp(by / vh, 0, 1);
    const normX1 = clamp((bx + bw) / vw, 0, 1);
    const normY1 = clamp((by + bh) / vh, 0, 1);
    const spanX = normX1 - normX0;
    const spanY = normY1 - normY0;
    if (spanX <= 0.01 || spanY <= 0.01) {
      return { grid, filledCount: 0, source: 'empty' };
    }

    const gyLo = Math.max(0, Math.floor(normY0 * r));
    const gyHi = Math.min(r - 1, Math.ceil(normY1 * r));
    const gxLo = Math.max(0, Math.floor(normX0 * c));
    const gxHi = Math.min(c - 1, Math.ceil(normX1 * c));
    let filledCount = 0;
    for (let gy = gyLo; gy <= gyHi; gy += 1) {
      const uY = ((gy + 0.5) / r - normY0) / spanY;
      let halfW = 0.28;
      if (uY < 0.14) halfW = 0.44;
      else if (uY < 0.30) halfW = 0.30;
      else if (uY < 0.66) halfW = 0.36;
      else halfW = 0.22;
      const rowOff = gy * c;
      for (let gx = gxLo; gx <= gxHi; gx += 1) {
        const uX = ((gx + 0.5) / c - normX0) / spanX;
        if (Math.abs(uX - 0.5) <= halfW) {
          grid[rowOff + gx] = 1;
          filledCount += 1;
        }
      }
    }
    return { grid, filledCount, source: filledCount > 0 ? 'model_bounds' : 'empty' };
  }

  /**
   * Compute 96x144 3x3-dilated 1-bit alpha hit-mask (1728 bytes) for ?mode=pet without GPU readback.
   * Lazy-skips in non-pet mode; computes FNV-1a hash first and skips Base64 encoding when unchanged.
   */
  computePetAlphaMask(opts = {}) {
    const safeOpts = opts && typeof opts === 'object' ? opts : {};
    const cols = Math.max(1, (Number(safeOpts.cols) | 0) || 96);
    const rows = Math.max(1, (Number(safeOpts.rows) | 0) || 144);
    const total = cols * rows;
    const byteLength = Math.ceil(total / 8);
    const uiRects = Array.isArray(safeOpts.uiRects) ? safeOpts.uiRects : [];

    if (
      !this.petMode &&
      safeOpts.forceCompute !== true &&
      safeOpts.forcePost !== true &&
      !safeOpts.rgbaBytes &&
      safeOpts.forceCapsuleFallback !== true
    ) {
      return {
        cols,
        rows,
        byteLength,
        maskB64: this._petMaskLastB64,
        hash: this._petMaskLastHash,
        nonZeroCount: this._petMaskLastNonZeroCount,
        hitRatio: this._petMaskLastHitRatio,
        characterBounds: this._petMaskLastBounds,
        uiRects: this._petMaskLastUiRects,
        fallbackUsed: this._petMaskLastFallbackUsed,
        skipped: true,
      };
    }

    const useDefaultBufs = cols === 96 && rows === 144;
    if (useDefaultBufs) {
      if (!this._petMaskRawGrid) this._petMaskRawGrid = new Uint8Array(total);
      if (!this._petMaskPacked) this._petMaskPacked = new Uint8Array(byteLength);
    }
    const rawHit = useDefaultBufs ? this._petMaskRawGrid : new Uint8Array(total);
    const packed = useDefaultBufs ? this._petMaskPacked : new Uint8Array(byteLength);

    if (safeOpts.rgbaBytes) {
      rawHit.fill(0);
      const alphaThreshold = Number.isFinite(Number(safeOpts.alphaThreshold))
        ? Number(safeOpts.alphaThreshold)
        : 18;
      const rgbaBytes = safeOpts.rgbaBytes;
      const maxRgba = Math.min(total, Math.floor(rgbaBytes.length / 4));
      for (let i = 0; i < maxRgba; i += 1) {
        if (rgbaBytes[i * 4 + 3] >= alphaThreshold) rawHit[i] = 1;
      }
    } else {
      this.rasterizeModelHitGrid(rawHit, cols, rows, safeOpts);
    }

    packed.fill(0);
    let hash = 0x811c9dc5;
    let nonZeroCount = 0;
    let minCol = cols;
    let minRow = rows;
    let maxCol = -1;
    let maxRow = -1;

    for (let y = 0; y < rows; y += 1) {
      const y0 = y > 0 ? y - 1 : 0;
      const y1 = y + 1 < rows ? y + 1 : rows - 1;
      for (let x = 0; x < cols; x += 1) {
        const x0 = x > 0 ? x - 1 : 0;
        const x1 = x + 1 < cols ? x + 1 : cols - 1;
        let hit = 0;
        for (let ny = y0; ny <= y1 && !hit; ny += 1) {
          const rowOff = ny * cols;
          for (let nx = x0; nx <= x1; nx += 1) {
            if (rawHit[rowOff + nx]) {
              hit = 1;
              break;
            }
          }
        }
        const idx = y * cols + x;
        if (hit) {
          packed[idx >> 3] |= 1 << (idx & 7);
          nonZeroCount += 1;
          if (x < minCol) minCol = x;
          if (x > maxCol) maxCol = x;
          if (y < minRow) minRow = y;
          if (y > maxRow) maxRow = y;
        }
        if ((idx & 7) === 7) {
          hash ^= packed[idx >> 3];
          hash = Math.imul(hash, 0x01000193) >>> 0;
        }
      }
    }

    let fallbackUsed = false;
    let characterBounds =
      nonZeroCount > 0
        ? {
            minX: Number((minCol / cols).toFixed(4)),
            minY: Number((minRow / rows).toFixed(4)),
            maxX: Number(((maxCol + 1) / cols).toFixed(4)),
            maxY: Number(((maxRow + 1) / rows).toFixed(4)),
          }
        : null;

    if (nonZeroCount === 0 && (Boolean(this.model) || safeOpts.forceCapsuleFallback === true)) {
      packed.fill(0);
      const xLo = Math.floor(0.24 * cols);
      const xHi = Math.min(cols - 1, Math.ceil(0.76 * cols));
      const yLo = Math.floor(0.08 * rows);
      const yHi = Math.min(rows - 1, Math.ceil(0.95 * rows));
      hash = 0x811c9dc5;
      nonZeroCount = 0;
      for (let y = 0; y < rows; y += 1) {
        const inY = y >= yLo && y <= yHi;
        for (let x = 0; x < cols; x += 1) {
          const idx = y * cols + x;
          if (inY && x >= xLo && x <= xHi) {
            packed[idx >> 3] |= 1 << (idx & 7);
            nonZeroCount += 1;
          }
          if ((idx & 7) === 7) {
            hash ^= packed[idx >> 3];
            hash = Math.imul(hash, 0x01000193) >>> 0;
          }
        }
      }
      characterBounds = { minX: 0.24, minY: 0.08, maxX: 0.76, maxY: 0.95 };
      fallbackUsed = true;
    }

    // Fold normalized DOM uiRects into FNV-1a hash BEFORE deciding whether to Base64-encode
    let combinedHash = hash >>> 0;
    for (let i = 0; i < uiRects.length; i += 1) {
      const rc = uiRects[i];
      if (!rc) continue;
      const vals = [
        i + 1,
        Math.round((Number(rc.x) || 0) * 10000),
        Math.round((Number(rc.y) || 0) * 10000),
        Math.round((Number(rc.w) || 0) * 10000),
        Math.round((Number(rc.h) || 0) * 10000),
      ];
      for (let j = 0; j < vals.length; j += 1) {
        const v = vals[j] | 0;
        combinedHash ^= v & 0xff;
        combinedHash = Math.imul(combinedHash, 0x01000193) >>> 0;
        combinedHash ^= (v >> 8) & 0xff;
        combinedHash = Math.imul(combinedHash, 0x01000193) >>> 0;
      }
    }
    combinedHash = combinedHash >>> 0;

    const hashChanged = combinedHash !== this._petMaskEncodedHash;
    let maskB64 = this._petMaskLastB64;
    if (hashChanged) {
      let binary = '';
      for (let i = 0; i < packed.length; i += 512) {
        const end = Math.min(packed.length, i + 512);
        for (let j = i; j < end; j += 1) {
          binary += String.fromCharCode(packed[j]);
        }
      }
      maskB64 = typeof btoa === 'function' ? btoa(binary) : '';
      this._petMaskLastB64 = maskB64;
      this._petMaskEncodedHash = combinedHash;
    }

    const hitRatio = Number((total > 0 ? nonZeroCount / total : 0).toFixed(6));
    this._petMaskLastHash = combinedHash;
    this._petMaskLastNonZeroCount = nonZeroCount;
    this._petMaskLastHitRatio = hitRatio;
    this._petMaskLastBounds = characterBounds;
    this._petMaskLastUiRects = uiRects;
    this._petMaskLastFallbackUsed = fallbackUsed;

    return {
      cols,
      rows,
      byteLength,
      maskB64,
      hash: combinedHash,
      nonZeroCount,
      hitRatio,
      characterBounds,
      uiRects,
      fallbackUsed,
    };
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
