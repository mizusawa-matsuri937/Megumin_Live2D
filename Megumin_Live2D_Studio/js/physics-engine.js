/**
 * Megumin Live2D Multi-Body Coupled 2nd-Order Secondary Physics Engine.
 *
 * Pure ES module with zero top-level browser globals (100% bare `jsc -m` safe).
 * Supports all 14 KonoFan Megumin `.moc3` carriers via verified `PHYSICS_PROFILES`:
 *   - Pre-allocated fixed-capacity `MAX_BODY_DOFS = 20` TypedArrays (zero per-frame heap allocs).
 *   - Automatic per-parameter `_bodyHalfSpan[i] = 0.5 * (max - min)` scaling so
 *     `Megumin_Legendary_Adventurer`'s 7 `[-10, 10]` accessory/skirt params scale cleanly by 10.0.
 *   - 7th kinematic anchor `armX` coupling shoulder/arm/hand rotations + `uTorsoX` into
 *     `Megumin_New_Year_Kimono`'s wide furisode `PARAM_SLEEVE_SHAKE`.
 *   - In-place `Uint8Array` dynamic slot masking (`slotGate: 'hat' | 'cape' | null`) for Standard
 *     3-slot accessory hiding without reallocating buffers.
 *   - 100% backward compatible with `Megumin_School_Outfit` default profile & `P-0..P-3` presets.
 */

const TWO_PI = Math.PI * 2;
const PHI = 1.61803398875;
const SQRT3 = 1.73205080757;
const SQRT5 = 2.2360679775;

export const MAX_BODY_DOFS = 20;

function clamp(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

function softRail(x, knee = 0.88, limit = 0.99) {
  const ax = Math.abs(x);
  if (ax <= knee) return x;
  const span = Math.max(0.02, limit - knee);
  const excess = (ax - knee) / span;
  const compressed = knee + span * Math.tanh(excess);
  return x >= 0 ? compressed : -compressed;
}

function isCoreModelAlive(cm) {
  if (!cm || typeof cm !== 'object') return false;
  if ('_model' in cm) {
    return Boolean(cm._model && cm._model.parameters);
  }
  if ('parameters' in cm) {
    return Boolean(cm.parameters && cm.parameters.values);
  }
  return (
    typeof cm.setParameterValueByIndex === 'function' ||
    typeof cm.setParameterValueById === 'function'
  );
}

function readParamFast(cm, vals, idx, desc) {
  if (idx >= 0) {
    if (vals && idx < vals.length) return vals[idx];
    if (cm && typeof cm.getParameterValueByIndex === 'function') {
      return cm.getParameterValueByIndex(idx);
    }
  }
  if (!desc) return 0;
  if (cm && typeof cm.getParameterValueByIndex === 'function') {
    return cm.getParameterValueByIndex(desc.index);
  }
  return vals && desc.index >= 0 && desc.index < vals.length ? vals[desc.index] : 0;
}

function writeParamFast(cm, vals, idx, desc, lo, hi, val) {
  if (!Number.isFinite(val)) return 0;
  const clamped = val < lo ? lo : (val > hi ? hi : val);
  if (idx >= 0) {
    if (vals && idx < vals.length) {
      vals[idx] = clamped;
      return clamped;
    }
    if (cm && typeof cm.setParameterValueByIndex === 'function') {
      cm.setParameterValueByIndex(idx, clamped);
      return clamped;
    }
  }
  if (!desc) return 0;
  if (cm && typeof cm.setParameterValueByIndex === 'function') {
    cm.setParameterValueByIndex(desc.index, clamped);
  } else if (cm && typeof cm.setParameterValueById === 'function') {
    cm.setParameterValueById(desc.id, clamped);
  }
  return clamped;
}

export function writeSolvedPhysicsDofs({
  cm,
  vals,
  count,
  activeMask,
  qArr,
  specs,
  bIdx,
  bDescs,
  bMin,
  bMax,
  bHalfSpan,
  bModeAdd,
  lastOut,
  softRailFn = softRail,
  readFastFn = readParamFast,
  writeFastFn = writeParamFast,
}) {
  for (let i = 0; i < count; i++) {
    const idx = bIdx[i];
    const desc = bDescs[i];
    if (activeMask[i] === 0) {
      if (bModeAdd[i] === 0 && (idx >= 0 || desc) && (cm || vals)) {
        writeFastFn(cm, vals, idx, desc, bMin[i], bMax[i], 0);
      }
      lastOut[i] = 0;
      continue;
    }
    const spec = specs[i];
    const qNorm = softRailFn(qArr[i], spec.maxAmp * 0.86, spec.maxAmp);
    const halfSpan = bHalfSpan[i];
    const scaled = qNorm * halfSpan;
    if (bModeAdd[i] === 1) {
      const cur = readFastFn(cm, vals, idx, desc);
      const railLim = halfSpan * 0.995;
      const railKnee = halfSpan * 0.90;
      lastOut[i] = writeFastFn(
        cm,
        vals,
        idx,
        desc,
        bMin[i],
        bMax[i],
        softRailFn(cur + scaled, railKnee, railLim),
      );
    } else {
      lastOut[i] = writeFastFn(cm, vals, idx, desc, bMin[i], bMax[i], scaled);
    }
  }
}

export const VALID_PHYSICS_PRESET_IDS = new Set(['native', 'silky', 'airy', 'dramatic']);

export const PHYSICS_PRESETS = Object.freeze({
  native: Object.freeze({
    id: 'native',
    title: '物理 P-0 · 原版自带物理',
    shortLabel: 'P-0 原版物理',
    badge: '对照组',
    summary: '原模型自带解算：头发与巫师帽前檐无物理，披风、领带与百褶裙仅微弱单摆。',
    useCustomSolver: false,
    zetaScale: 1.0,
    freqScale: 1.0,
    inertiaScale: 0.0,
    chainScale: 0.0,
    centrifugalScale: 0.0,
    windBase: 0.0,
    gustAmp: 0.0,
    gustRate: 0.22,
    gravityScale: 0.0,
    defaultPhysicsGain: 1.0,
  }),
  silky: Object.freeze({
    id: 'silky',
    title: '物理 P-1 · 写实柔顺版（丝绸垂坠）',
    shortLabel: 'P-1 写实柔顺',
    badge: '沉稳自然',
    summary: '高阻尼写实重力垂坠感：帽檐帽尖、发丝与披风裙摆柔和跟随动作，沉稳收住不乱弹。',
    useCustomSolver: true,
    zetaScale: 1.40,
    freqScale: 0.94,
    inertiaScale: 0.76,
    chainScale: 0.82,
    centrifugalScale: 0.65,
    windBase: 0.20,
    gustAmp: 0.22,
    gustRate: 0.22,
    gravityScale: 0.88,
    defaultPhysicsGain: 1.0,
  }),
  airy: Object.freeze({
    id: 'airy',
    title: '物理 P-2 · 灵动空气版（多节传导）',
    shortLabel: 'P-2 灵动空气',
    badge: '均衡传导',
    summary: '动画级空气弹性与多节波浪传导：帽尖滞后帽檐、披风二段鞭梢与离心外扩、发丝裙摆灵动回弹。',
    useCustomSolver: true,
    zetaScale: 1.05,
    freqScale: 1.0,
    inertiaScale: 0.92,
    chainScale: 1.05,
    centrifugalScale: 1.0,
    windBase: 0.28,
    gustAmp: 0.34,
    gustRate: 0.28,
    gravityScale: 1.0,
    defaultPhysicsGain: 1.0,
  }),
  dramatic: Object.freeze({
    id: 'dramatic',
    title: '物理 P-3 · 红魔猎猎版（高张力魔风）',
    shortLabel: 'P-3 红魔猎猎 (默认)',
    badge: '⭐ 当前默认',
    summary: '充沛魔力阵风与大幅惯性甩动：转身或高燃台词时巫师帽大幅摇曳、红魔披风猎猎扬起翻飞。',
    useCustomSolver: true,
    zetaScale: 0.76,
    freqScale: 1.06,
    inertiaScale: 1.30,
    chainScale: 1.25,
    centrifugalScale: 1.38,
    windBase: 0.36,
    gustAmp: 0.48,
    gustRate: 0.35,
    gravityScale: 1.15,
    defaultPhysicsGain: 1.15,
  }),
});

export const PHYSICS_DEMO_ACTIONS = Object.freeze([
  Object.freeze({
    id: 'gust',
    label: '💨 阵风拂动',
    desc: '吹过一阵空间行波微风，依次拂动巫师帽檐→刘海→侧鬓→领结缎带→披风与百褶裙',
    durationSec: 2.3,
  }),
  Object.freeze({
    id: 'turn_whip',
    label: '🔄 转身甩披风',
    desc: '轻巧左右顾盼转身再急停回正，观察帽尖滞后、双侧长发鞭梢与披风二段波浪外扩',
    durationSec: 2.5,
  }),
  Object.freeze({
    id: 'bounce_drop',
    label: '💃 轻跳测弹性',
    desc: '踮脚轻跃再松肩落地，测试发丝与帽翼上下蓬松弹跳及披风裙摆的重力垂坠回弹',
    durationSec: 1.95,
  }),
]);

// --- Shared Standard Hair 4 DOFs (additive over `.motion3.json` authored pose curves) ---
const HAIR_FRONT_DOF = Object.freeze({
  key: 'hairFront',
  paramId: 'PARAM_HAIR_FRONT',
  group: 'hair',
  axis: 'x',
  anchor: 'head',
  mode: 'additive',
  slotGate: null,
  freqHz: 2.28,
  zeta: 0.46,
  velGain: 0.10,
  accGain: 0.017,
  gravGain: 0.18,
  windGain: 0.74,
  windDelay: 0.02,
  breathGain: 0.03,
  parentKey: null,
  parentCouple: 0,
  liftFromKey: null,
  liftGain: 0,
  maxAmp: 0.76,
});

const HAIR_SIDE_DOF = Object.freeze({
  key: 'hairSide',
  paramId: 'PARAM_HAIR_SIDE',
  group: 'hair',
  axis: 'x',
  anchor: 'head',
  mode: 'additive',
  slotGate: null,
  freqHz: 1.66,
  zeta: 0.42,
  velGain: 0.13,
  accGain: 0.022,
  gravGain: 0.25,
  windGain: 0.88,
  windDelay: 0.09,
  breathGain: 0.04,
  parentKey: 'hairFront',
  parentCouple: 0.26,
  liftFromKey: null,
  liftGain: 0,
  maxAmp: 0.86,
});

const HAIR_BACK_01_DOF = Object.freeze({
  key: 'hairBack',
  paramId: 'PARAM_HAIR_BACK_01',
  group: 'hair',
  axis: 'x',
  anchor: 'head',
  mode: 'additive',
  slotGate: null,
  freqHz: 1.32,
  zeta: 0.44,
  velGain: 0.14,
  accGain: 0.025,
  gravGain: 0.28,
  windGain: 0.82,
  windDelay: 0.18,
  breathGain: 0.03,
  parentKey: 'hairSide',
  parentCouple: 0.32,
  liftFromKey: null,
  liftGain: 0,
  maxAmp: 0.86,
});

const HAIR_FLUFFY_DOF = Object.freeze({
  key: 'hairHatFluffy',
  paramId: 'PARAM_FLUFFY',
  group: 'hair_hat',
  axis: 'y',
  anchor: 'head',
  mode: 'additive',
  slotGate: null,
  freqHz: 2.42,
  zeta: 0.44,
  velGain: 0.11,
  accGain: 0.019,
  gravGain: 0.0,
  windGain: 0.42,
  windDelay: 0.05,
  breathGain: 0.10,
  parentKey: null,
  parentCouple: 0,
  liftFromKey: 'hairSide',
  liftGain: 0.34,
  maxAmp: 0.82,
});

const STANDARD_HAIR_4 = Object.freeze([
  HAIR_FRONT_DOF,
  HAIR_SIDE_DOF,
  HAIR_BACK_01_DOF,
  HAIR_FLUFFY_DOF,
]);

// --- Shared Standard Outfit Garment DOFs (Standard / Eyepatch / BeastEars) ---
const STANDARD_COLLAR_AND_MANTLE_DOFS = Object.freeze([
  Object.freeze({
    key: 'collar01',
    paramId: 'PARAM_COLLAR_SHAKE_01',
    group: 'clothing',
    axis: 'x',
    anchor: 'collar',
    mode: 'direct',
    slotGate: null,
    freqHz: 2.30,
    zeta: 0.46,
    velGain: 0.14,
    accGain: 0.023,
    gravGain: 0.22,
    windGain: 0.72,
    windDelay: 0.07,
    breathGain: 0.12,
    parentKey: null,
    parentCouple: 0,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.86,
  }),
  Object.freeze({
    key: 'collar02',
    paramId: 'PARAM_COLLAR_SHAKE_02',
    group: 'clothing',
    axis: 'x',
    anchor: 'collar',
    mode: 'direct',
    slotGate: null,
    freqHz: 1.82,
    zeta: 0.43,
    velGain: 0.16,
    accGain: 0.026,
    gravGain: 0.28,
    windGain: 0.82,
    windDelay: 0.12,
    breathGain: 0.10,
    parentKey: 'collar01',
    parentCouple: 0.28,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.90,
  }),
  Object.freeze({
    key: 'mantle01',
    paramId: 'PARAM_MANTLE_SHAKE_01',
    group: 'clothing',
    axis: 'x',
    anchor: 'torso',
    mode: 'direct',
    slotGate: 'cape',
    freqHz: 1.14,
    zeta: 0.43,
    velGain: 0.20,
    accGain: 0.034,
    gravGain: 0.34,
    windGain: 0.96,
    windDelay: 0.15,
    breathGain: 0.07,
    parentKey: null,
    parentCouple: 0,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.92,
  }),
  Object.freeze({
    key: 'mantle02',
    paramId: 'PARAM_MANTLE_SHAKE_02',
    group: 'clothing',
    axis: 'x',
    anchor: 'torso',
    mode: 'direct',
    slotGate: 'cape',
    freqHz: 0.90,
    zeta: 0.38,
    velGain: 0.18,
    accGain: 0.031,
    gravGain: 0.30,
    windGain: 1.08,
    windDelay: 0.27,
    breathGain: 0.06,
    parentKey: 'mantle01',
    parentCouple: 0.52,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.96,
  }),
  Object.freeze({
    key: 'upperBodyFluffy',
    paramId: 'PARAM_UPPER_BODY_FLUFFY',
    group: 'clothing',
    axis: 'y',
    anchor: 'torso',
    mode: 'direct',
    slotGate: 'cape',
    freqHz: 1.62,
    zeta: 0.44,
    velGain: 0.13,
    accGain: 0.022,
    gravGain: 0.0,
    windGain: 0.50,
    windDelay: 0.18,
    breathGain: 0.14,
    parentKey: null,
    parentCouple: 0,
    liftFromKey: 'mantle01',
    liftGain: 0.48,
    maxAmp: 0.90,
  }),
  Object.freeze({
    key: 'lowerBodyFluffy',
    paramId: 'PARAM_LOWER_BODY_FLUFFY',
    group: 'clothing',
    axis: 'y',
    anchor: 'torso',
    mode: 'direct',
    slotGate: null,
    freqHz: 1.52,
    zeta: 0.45,
    velGain: 0.13,
    accGain: 0.022,
    gravGain: 0.0,
    windGain: 0.48,
    windDelay: 0.22,
    breathGain: 0.12,
    parentKey: null,
    parentCouple: 0,
    liftFromKey: 'mantle01',
    liftGain: 0.34,
    maxAmp: 0.88,
  }),
]);

const STANDARD_HAT_2 = Object.freeze([
  Object.freeze({
    key: 'hatFront',
    paramId: 'PARAM_HAT_FRONT_SHAKE',
    group: 'hat',
    axis: 'x',
    anchor: 'crown',
    mode: 'direct',
    slotGate: 'hat',
    freqHz: 1.88,
    zeta: 0.45,
    velGain: 0.12,
    accGain: 0.020,
    gravGain: 0.22,
    windGain: 0.76,
    windDelay: 0.04,
    breathGain: 0.04,
    parentKey: null,
    parentCouple: 0,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.88,
  }),
  Object.freeze({
    key: 'hatBack',
    paramId: 'PARAM_HAT_BACK_SHAKE',
    group: 'hat',
    axis: 'x',
    anchor: 'crown',
    mode: 'direct',
    slotGate: 'hat',
    freqHz: 1.24,
    zeta: 0.40,
    velGain: 0.15,
    accGain: 0.026,
    gravGain: 0.30,
    windGain: 0.96,
    windDelay: 0.16,
    breathGain: 0.05,
    parentKey: 'hatFront',
    parentCouple: 0.38,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.94,
  }),
]);

// --- 100% Preserved Verified School_Outfit Baseline 12 DOFs ---
const SCHOOL_OUTFIT_BODIES = Object.freeze([
  ...STANDARD_HAIR_4,
  Object.freeze({
    key: 'hatFront',
    paramId: 'PARAM_HAT_FRONT_SHAKE',
    group: 'hat',
    axis: 'x',
    anchor: 'crown',
    mode: 'direct',
    slotGate: null,
    freqHz: 1.88,
    zeta: 0.45,
    velGain: 0.12,
    accGain: 0.020,
    gravGain: 0.22,
    windGain: 0.76,
    windDelay: 0.04,
    breathGain: 0.04,
    parentKey: null,
    parentCouple: 0,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.88,
  }),
  Object.freeze({
    key: 'hatBack',
    paramId: 'PARAM_HAT_BACK_SHAKE',
    group: 'hat',
    axis: 'x',
    anchor: 'crown',
    mode: 'direct',
    slotGate: null,
    freqHz: 1.24,
    zeta: 0.40,
    velGain: 0.15,
    accGain: 0.026,
    gravGain: 0.30,
    windGain: 0.96,
    windDelay: 0.16,
    breathGain: 0.05,
    parentKey: 'hatFront',
    parentCouple: 0.38,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.94,
  }),
  Object.freeze({
    key: 'chestRibbon',
    paramId: 'PARAM_BAST_RIBBON_SHAKE',
    group: 'clothing',
    axis: 'x',
    anchor: 'collar',
    mode: 'direct',
    slotGate: null,
    freqHz: 2.34,
    zeta: 0.45,
    velGain: 0.14,
    accGain: 0.024,
    gravGain: 0.24,
    windGain: 0.78,
    windDelay: 0.07,
    breathGain: 0.14,
    parentKey: null,
    parentCouple: 0,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.88,
  }),
  Object.freeze({
    key: 'uniformTie',
    paramId: 'PARAM_TIE_SHAKE',
    group: 'clothing',
    axis: 'x',
    anchor: 'collar',
    mode: 'direct',
    slotGate: null,
    freqHz: 1.76,
    zeta: 0.43,
    velGain: 0.17,
    accGain: 0.028,
    gravGain: 0.32,
    windGain: 0.86,
    windDelay: 0.11,
    breathGain: 0.10,
    parentKey: 'chestRibbon',
    parentCouple: 0.16,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.90,
  }),
  Object.freeze({
    key: 'cloakUpper',
    paramId: 'PARAM_CLOAK_SHAKE_01',
    group: 'clothing',
    axis: 'x',
    anchor: 'torso',
    mode: 'direct',
    slotGate: null,
    freqHz: 1.18,
    zeta: 0.44,
    velGain: 0.20,
    accGain: 0.034,
    gravGain: 0.34,
    windGain: 0.94,
    windDelay: 0.15,
    breathGain: 0.07,
    parentKey: null,
    parentCouple: 0,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.92,
  }),
  Object.freeze({
    key: 'cloakLower',
    paramId: 'PARAM_CLOAK_SHAKE_02',
    group: 'clothing',
    axis: 'x',
    anchor: 'torso',
    mode: 'direct',
    slotGate: null,
    freqHz: 0.92,
    zeta: 0.39,
    velGain: 0.18,
    accGain: 0.031,
    gravGain: 0.30,
    windGain: 1.08,
    windDelay: 0.27,
    breathGain: 0.06,
    parentKey: 'cloakUpper',
    parentCouple: 0.52,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.96,
  }),
  Object.freeze({
    key: 'cloakBillowY',
    paramId: 'PARAM_LOWER_BODY_FLUFFY',
    group: 'clothing',
    axis: 'y',
    anchor: 'torso',
    mode: 'direct',
    slotGate: null,
    freqHz: 1.54,
    zeta: 0.44,
    velGain: 0.14,
    accGain: 0.024,
    gravGain: 0.0,
    windGain: 0.54,
    windDelay: 0.20,
    breathGain: 0.15,
    parentKey: null,
    parentCouple: 0,
    liftFromKey: 'cloakUpper',
    liftGain: 0.54,
    maxAmp: 0.92,
  }),
  Object.freeze({
    key: 'pleatedSkirt',
    paramId: 'PARAM_SKIRT_SHAKE',
    group: 'clothing',
    axis: 'x',
    anchor: 'torso',
    mode: 'direct',
    slotGate: null,
    freqHz: 1.48,
    zeta: 0.45,
    velGain: 0.18,
    accGain: 0.030,
    gravGain: 0.28,
    windGain: 0.84,
    windDelay: 0.22,
    breathGain: 0.05,
    parentKey: 'cloakUpper',
    parentCouple: 0.22,
    liftFromKey: null,
    liftGain: 0,
    maxAmp: 0.90,
  }),
]);

const STANDARD_OUTFIT_BODIES = Object.freeze([
  ...STANDARD_HAIR_4,
  ...STANDARD_HAT_2,
  ...STANDARD_COLLAR_AND_MANTLE_DOFS,
]);

/**
 * All 14 KonoFan Megumin carrier physics profiles, verified against real `.moc3` parameters,
 * parameter ranges (`[-1, 1]` vs Legendary `[-10, 10]`), and non-zero vertex displacement.
 */
export const PHYSICS_PROFILES = Object.freeze({
  Megumin_No_Hat_or_Cape: Object.freeze({
    id: 'Megumin_No_Hat_or_Cape',
    zetaScale: 1.0,
    bodies: Object.freeze([
      ...STANDARD_HAIR_4,
      Object.freeze({
        key: 'lowerBodyFluffy',
        paramId: 'PARAM_LOWER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.56,
        zeta: 0.45,
        velGain: 0.13,
        accGain: 0.022,
        gravGain: 0.0,
        windGain: 0.48,
        windDelay: 0.20,
        breathGain: 0.13,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'hairSide',
        liftGain: 0.36,
        maxAmp: 0.88,
      }),
    ]),
  }),

  Megumin_Standard: Object.freeze({
    id: 'Megumin_Standard',
    zetaScale: 1.0,
    bodies: STANDARD_OUTFIT_BODIES,
  }),

  Megumin_Standard_Eyepatch: Object.freeze({
    id: 'Megumin_Standard_Eyepatch',
    zetaScale: 1.0,
    bodies: STANDARD_OUTFIT_BODIES,
  }),

  Megumin_Standard_BeastEars_Variant: Object.freeze({
    id: 'Megumin_Standard_BeastEars_Variant',
    zetaScale: 1.0,
    bodies: Object.freeze([
      ...STANDARD_HAIR_4,
      Object.freeze({
        key: 'ear01',
        paramId: 'PARAM_EAR_01_SHAKE',
        group: 'ear',
        axis: 'x',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.65,
        zeta: 0.36,
        velGain: 0.13,
        accGain: 0.022,
        gravGain: 0.18,
        windGain: 0.72,
        windDelay: 0.03,
        breathGain: 0.05,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'ear02',
        paramId: 'PARAM_EAR_02_SHAKE',
        group: 'ear',
        axis: 'x',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.15,
        zeta: 0.33,
        velGain: 0.15,
        accGain: 0.025,
        gravGain: 0.24,
        windGain: 0.88,
        windDelay: 0.09,
        breathGain: 0.05,
        parentKey: 'ear01',
        parentCouple: 0.44,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.94,
      }),
      ...STANDARD_COLLAR_AND_MANTLE_DOFS,
    ]),
  }),

  Megumin_School_Outfit: Object.freeze({
    id: 'Megumin_School_Outfit',
    zetaScale: 1.0,
    bodies: SCHOOL_OUTFIT_BODIES,
  }),

  Megumin_Winter_Outfit: Object.freeze({
    id: 'Megumin_Winter_Outfit',
    zetaScale: 1.0,
    // Strictly excludes discrete cloak switches PARAM_CLOAK_CHANGE_R / PARAM_CLOAK_CHANGE_L
    // and zero-displacement PARAM_BAST_SHAKE / PARAM_LOWER_BODY_FLUFFY.
    bodies: Object.freeze([
      ...STANDARD_HAIR_4,
      Object.freeze({
        key: 'hairBack02',
        paramId: 'PARAM_HAIR_BACK_02',
        group: 'hair',
        axis: 'x',
        anchor: 'head',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.18,
        zeta: 0.44,
        velGain: 0.15,
        accGain: 0.026,
        gravGain: 0.28,
        windGain: 0.86,
        windDelay: 0.22,
        breathGain: 0.04,
        parentKey: 'hairBack',
        parentCouple: 0.36,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'upperBodyFluffy',
        paramId: 'PARAM_UPPER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.95,
        zeta: 0.48,
        velGain: 0.11,
        accGain: 0.019,
        gravGain: 0.0,
        windGain: 0.40,
        windDelay: 0.14,
        breathGain: 0.15,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'hairSide',
        liftGain: 0.28,
        maxAmp: 0.84,
      }),
    ]),
  }),

  Megumin_Swimsuit: Object.freeze({
    id: 'Megumin_Swimsuit',
    zetaScale: 1.0,
    bodies: Object.freeze([
      ...STANDARD_HAIR_4,
      Object.freeze({
        key: 'bustRibbon',
        paramId: 'PARAM_BUST_RIBBON_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.45,
        zeta: 0.42,
        velGain: 0.14,
        accGain: 0.023,
        gravGain: 0.22,
        windGain: 0.80,
        windDelay: 0.07,
        breathGain: 0.14,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'bustFrill01',
        paramId: 'PARAM_BUSTFRILL_SHAKE_01',
        group: 'clothing',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.20,
        zeta: 0.40,
        velGain: 0.15,
        accGain: 0.025,
        gravGain: 0.24,
        windGain: 0.84,
        windDelay: 0.09,
        breathGain: 0.12,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'bustFrill02',
        paramId: 'PARAM_BUSTFRILL_SHAKE_02',
        group: 'clothing',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.85,
        zeta: 0.38,
        velGain: 0.16,
        accGain: 0.027,
        gravGain: 0.26,
        windGain: 0.90,
        windDelay: 0.14,
        breathGain: 0.10,
        parentKey: 'bustFrill01',
        parentCouple: 0.36,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'frill',
        paramId: 'PARAM_FRILL_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.92,
        zeta: 0.42,
        velGain: 0.16,
        accGain: 0.026,
        gravGain: 0.24,
        windGain: 0.82,
        windDelay: 0.18,
        breathGain: 0.06,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'upperBodyFluffy',
        paramId: 'PARAM_UPPER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.90,
        zeta: 0.44,
        velGain: 0.12,
        accGain: 0.020,
        gravGain: 0.0,
        windGain: 0.44,
        windDelay: 0.12,
        breathGain: 0.14,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'bustFrill01',
        liftGain: 0.30,
        maxAmp: 0.86,
      }),
      Object.freeze({
        key: 'lowerBodyFluffy',
        paramId: 'PARAM_LOWER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.78,
        zeta: 0.45,
        velGain: 0.12,
        accGain: 0.020,
        gravGain: 0.0,
        windGain: 0.42,
        windDelay: 0.20,
        breathGain: 0.10,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'frill',
        liftGain: 0.28,
        maxAmp: 0.86,
      }),
    ]),
  }),

  Megumin_Bath: Object.freeze({
    id: 'Megumin_Bath',
    zetaScale: 1.08, // Slightly heavier wet-hair damping; zero-disp inherited params excluded
    bodies: STANDARD_HAIR_4,
  }),

  Megumin_Pajamas: Object.freeze({
    id: 'Megumin_Pajamas',
    zetaScale: 1.0,
    bodies: Object.freeze([
      ...STANDARD_HAIR_4,
      Object.freeze({
        key: 'collar',
        paramId: 'PARAM_COLLAR_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.96,
        zeta: 0.46,
        velGain: 0.15,
        accGain: 0.025,
        gravGain: 0.26,
        windGain: 0.78,
        windDelay: 0.10,
        breathGain: 0.14,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
    ]),
  }),

  Megumin_Cafe_Worker: Object.freeze({
    id: 'Megumin_Cafe_Worker',
    zetaScale: 1.0,
    bodies: Object.freeze([
      ...STANDARD_HAIR_4,
      Object.freeze({
        key: 'headRibbon',
        paramId: 'PARAM_HEADRIBBON_SHAKE',
        group: 'accessory',
        axis: 'y',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.48,
        zeta: 0.39,
        velGain: 0.13,
        accGain: 0.022,
        gravGain: 0.0,
        windGain: 0.46,
        windDelay: 0.05,
        breathGain: 0.06,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'hairSide',
        liftGain: 0.34,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'bustRibbon',
        paramId: 'PARAM_BUSTRIBBON_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.24,
        zeta: 0.43,
        velGain: 0.15,
        accGain: 0.025,
        gravGain: 0.25,
        windGain: 0.82,
        windDelay: 0.08,
        breathGain: 0.14,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'apron',
        paramId: 'PARAM_APRON_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.38,
        zeta: 0.44,
        velGain: 0.19,
        accGain: 0.032,
        gravGain: 0.32,
        windGain: 0.90,
        windDelay: 0.15,
        breathGain: 0.07,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'skirt',
        paramId: 'PARAM_SKIRT_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.22,
        zeta: 0.42,
        velGain: 0.18,
        accGain: 0.030,
        gravGain: 0.30,
        windGain: 0.92,
        windDelay: 0.21,
        breathGain: 0.06,
        parentKey: 'apron',
        parentCouple: 0.30,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'frill',
        paramId: 'PARAM_FRILL_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.56,
        zeta: 0.40,
        velGain: 0.17,
        accGain: 0.028,
        gravGain: 0.26,
        windGain: 0.96,
        windDelay: 0.26,
        breathGain: 0.05,
        parentKey: 'skirt',
        parentCouple: 0.28,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'upperBodyFluffy',
        paramId: 'PARAM_UPPER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.84,
        zeta: 0.45,
        velGain: 0.12,
        accGain: 0.020,
        gravGain: 0.0,
        windGain: 0.44,
        windDelay: 0.12,
        breathGain: 0.14,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'bustRibbon',
        liftGain: 0.26,
        maxAmp: 0.86,
      }),
      Object.freeze({
        key: 'lowerBodyFluffy',
        paramId: 'PARAM_LOWER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.50,
        zeta: 0.44,
        velGain: 0.14,
        accGain: 0.023,
        gravGain: 0.0,
        windGain: 0.52,
        windDelay: 0.20,
        breathGain: 0.12,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'apron',
        liftGain: 0.44,
        maxAmp: 0.90,
      }),
    ]),
  }),

  Megumin_Evening_Dress_Star_Show: Object.freeze({
    id: 'Megumin_Evening_Dress_Star_Show',
    zetaScale: 1.0,
    // Replaces dead PARAM_HAIR_BACK_01 (maxDisp=0) with direct PARAM_HAIR_BACK_02 (maxDisp=219.33).
    bodies: Object.freeze([
      HAIR_FRONT_DOF,
      HAIR_SIDE_DOF,
      HAIR_FLUFFY_DOF,
      Object.freeze({
        key: 'hairBack02',
        paramId: 'PARAM_HAIR_BACK_02',
        group: 'hair',
        axis: 'x',
        anchor: 'head',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.16,
        zeta: 0.41,
        velGain: 0.16,
        accGain: 0.028,
        gravGain: 0.30,
        windGain: 0.94,
        windDelay: 0.19,
        breathGain: 0.04,
        parentKey: 'hairSide',
        parentCouple: 0.34,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.90,
      }),
      Object.freeze({
        key: 'feather01',
        paramId: 'PARAM_FEATHERACC_SHAKE_01',
        group: 'accessory',
        axis: 'x',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.08,
        zeta: 0.38,
        velGain: 0.14,
        accGain: 0.024,
        gravGain: 0.22,
        windGain: 0.86,
        windDelay: 0.04,
        breathGain: 0.04,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.90,
      }),
      Object.freeze({
        key: 'feather02',
        paramId: 'PARAM_FEATHERACC_SHAKE_02',
        group: 'accessory',
        axis: 'x',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.68,
        zeta: 0.35,
        velGain: 0.15,
        accGain: 0.026,
        gravGain: 0.26,
        windGain: 0.96,
        windDelay: 0.12,
        breathGain: 0.04,
        parentKey: 'feather01',
        parentCouple: 0.42,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.94,
      }),
      Object.freeze({
        key: 'skirt01',
        paramId: 'PARAM_SKIRT_SHAKE_01',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.12,
        zeta: 0.44,
        velGain: 0.20,
        accGain: 0.034,
        gravGain: 0.34,
        windGain: 0.92,
        windDelay: 0.16,
        breathGain: 0.06,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'skirt02',
        paramId: 'PARAM_SKIRT_SHAKE_02',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 0.96,
        zeta: 0.41,
        velGain: 0.19,
        accGain: 0.032,
        gravGain: 0.32,
        windGain: 1.00,
        windDelay: 0.24,
        breathGain: 0.05,
        parentKey: 'skirt01',
        parentCouple: 0.40,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.94,
      }),
      Object.freeze({
        key: 'skirt03',
        paramId: 'PARAM_SKIRT_SHAKE_03',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 0.84,
        zeta: 0.38,
        velGain: 0.18,
        accGain: 0.030,
        gravGain: 0.30,
        windGain: 1.08,
        windDelay: 0.32,
        breathGain: 0.05,
        parentKey: 'skirt02',
        parentCouple: 0.48,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.96,
      }),
      Object.freeze({
        key: 'lowerBodyFluffy',
        paramId: 'PARAM_LOWER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.36,
        zeta: 0.44,
        velGain: 0.14,
        accGain: 0.024,
        gravGain: 0.0,
        windGain: 0.54,
        windDelay: 0.22,
        breathGain: 0.12,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'skirt01',
        liftGain: 0.50,
        maxAmp: 0.92,
      }),
    ]),
  }),

  Megumin_Legendary_Adventurer: Object.freeze({
    id: 'Megumin_Legendary_Adventurer',
    zetaScale: 1.0,
    // 17 DOFs: 4 hair + 6 [-1,1] hat/robe/fluffy + 7 [-10,10] accessory/skirt (auto-scaled by halfSpan=10.0).
    bodies: Object.freeze([
      ...STANDARD_HAIR_4,
      Object.freeze({
        key: 'hatFront',
        paramId: 'PARAM_HAT_FRONT_SHAKE',
        group: 'hat',
        axis: 'x',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.72,
        zeta: 0.44,
        velGain: 0.13,
        accGain: 0.022,
        gravGain: 0.24,
        windGain: 0.80,
        windDelay: 0.04,
        breathGain: 0.04,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'hatBack',
        paramId: 'PARAM_HAT_BACK_SHAKE',
        group: 'hat',
        axis: 'x',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.14,
        zeta: 0.39,
        velGain: 0.16,
        accGain: 0.027,
        gravGain: 0.32,
        windGain: 0.98,
        windDelay: 0.17,
        breathGain: 0.05,
        parentKey: 'hatFront',
        parentCouple: 0.40,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.94,
      }),
      Object.freeze({
        key: 'robe01',
        paramId: 'PARAM_ROBE_SHAKE_01',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.04,
        zeta: 0.43,
        velGain: 0.20,
        accGain: 0.034,
        gravGain: 0.34,
        windGain: 0.96,
        windDelay: 0.16,
        breathGain: 0.06,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'robe02',
        paramId: 'PARAM_ROBE_SHAKE_02',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 0.82,
        zeta: 0.37,
        velGain: 0.18,
        accGain: 0.031,
        gravGain: 0.32,
        windGain: 1.10,
        windDelay: 0.28,
        breathGain: 0.05,
        parentKey: 'robe01',
        parentCouple: 0.55,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.96,
      }),
      Object.freeze({
        key: 'upperBodyFluffy',
        paramId: 'PARAM_UPPER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.48,
        zeta: 0.44,
        velGain: 0.14,
        accGain: 0.023,
        gravGain: 0.0,
        windGain: 0.52,
        windDelay: 0.18,
        breathGain: 0.14,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'robe01',
        liftGain: 0.48,
        maxAmp: 0.90,
      }),
      Object.freeze({
        key: 'lowerBodyFluffy',
        paramId: 'PARAM_LOWER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.32,
        zeta: 0.43,
        velGain: 0.14,
        accGain: 0.024,
        gravGain: 0.0,
        windGain: 0.54,
        windDelay: 0.26,
        breathGain: 0.12,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'robe02',
        liftGain: 0.52,
        maxAmp: 0.92,
      }),
      // 7 [-10, 10] parameters (scaled automatically via _bodyHalfSpan[i] = 10.0)
      Object.freeze({
        key: 'ring',
        paramId: 'PARAM_RING_SHAKE',
        group: 'accessory',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.55,
        zeta: 0.35,
        velGain: 0.15,
        accGain: 0.025,
        gravGain: 0.24,
        windGain: 0.76,
        windDelay: 0.06,
        breathGain: 0.10,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'necklace01',
        paramId: 'PARAM_NECKRACE_SHAKE_01',
        group: 'accessory',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.18,
        zeta: 0.40,
        velGain: 0.15,
        accGain: 0.025,
        gravGain: 0.26,
        windGain: 0.78,
        windDelay: 0.08,
        breathGain: 0.12,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'necklace02',
        paramId: 'PARAM_NECKRACE_SHAKE_02',
        group: 'accessory',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.82,
        zeta: 0.38,
        velGain: 0.16,
        accGain: 0.027,
        gravGain: 0.28,
        windGain: 0.86,
        windDelay: 0.13,
        breathGain: 0.10,
        parentKey: 'necklace01',
        parentCouple: 0.34,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'ribbon',
        paramId: 'PARAM_RIBBON_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.54,
        zeta: 0.41,
        velGain: 0.18,
        accGain: 0.030,
        gravGain: 0.30,
        windGain: 0.92,
        windDelay: 0.14,
        breathGain: 0.10,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'skirt01',
        paramId: 'PARAM_SKIRT_SHAKE_01',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.28,
        zeta: 0.44,
        velGain: 0.18,
        accGain: 0.030,
        gravGain: 0.30,
        windGain: 0.88,
        windDelay: 0.19,
        breathGain: 0.06,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.90,
      }),
      Object.freeze({
        key: 'skirt02',
        paramId: 'PARAM_SKIRT_SHAKE_02',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.06,
        zeta: 0.41,
        velGain: 0.18,
        accGain: 0.030,
        gravGain: 0.28,
        windGain: 0.96,
        windDelay: 0.25,
        breathGain: 0.05,
        parentKey: 'skirt01',
        parentCouple: 0.35,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'frill',
        paramId: 'PARAM_FRILL_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.62,
        zeta: 0.42,
        velGain: 0.16,
        accGain: 0.026,
        gravGain: 0.24,
        windGain: 0.92,
        windDelay: 0.28,
        breathGain: 0.05,
        parentKey: 'skirt02',
        parentCouple: 0.25,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.90,
      }),
    ]),
  }),

  Megumin_Maid_Matching_Pose: Object.freeze({
    id: 'Megumin_Maid_Matching_Pose',
    zetaScale: 1.0,
    bodies: Object.freeze([
      ...STANDARD_HAIR_4,
      Object.freeze({
        key: 'headdress01',
        paramId: 'PARAM_HEADDRESS_SHAKE_01',
        group: 'accessory',
        axis: 'x',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.36,
        zeta: 0.42,
        velGain: 0.13,
        accGain: 0.022,
        gravGain: 0.20,
        windGain: 0.78,
        windDelay: 0.04,
        breathGain: 0.04,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'headdress02',
        paramId: 'PARAM_HEADDRESS_SHAKE_02',
        group: 'accessory',
        axis: 'x',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.84,
        zeta: 0.38,
        velGain: 0.15,
        accGain: 0.026,
        gravGain: 0.28,
        windGain: 0.94,
        windDelay: 0.12,
        breathGain: 0.04,
        parentKey: 'headdress01',
        parentCouple: 0.40,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'collar',
        paramId: 'PARAM_COLLAR_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.28,
        zeta: 0.45,
        velGain: 0.14,
        accGain: 0.023,
        gravGain: 0.22,
        windGain: 0.74,
        windDelay: 0.07,
        breathGain: 0.12,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.86,
      }),
      Object.freeze({
        key: 'ribbon',
        paramId: 'PARAM_RIBBON_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.90,
        zeta: 0.42,
        velGain: 0.16,
        accGain: 0.026,
        gravGain: 0.28,
        windGain: 0.86,
        windDelay: 0.11,
        breathGain: 0.12,
        parentKey: 'collar',
        parentCouple: 0.26,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.90,
      }),
      Object.freeze({
        key: 'costume',
        paramId: 'PARAM_COSTUME_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.58,
        zeta: 0.44,
        velGain: 0.17,
        accGain: 0.028,
        gravGain: 0.28,
        windGain: 0.84,
        windDelay: 0.14,
        breathGain: 0.08,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.90,
      }),
      Object.freeze({
        key: 'apron',
        paramId: 'PARAM_APRON_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.42,
        zeta: 0.43,
        velGain: 0.18,
        accGain: 0.030,
        gravGain: 0.30,
        windGain: 0.88,
        windDelay: 0.16,
        breathGain: 0.07,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.90,
      }),
      Object.freeze({
        key: 'skirt',
        paramId: 'PARAM_SKIRT_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.24,
        zeta: 0.42,
        velGain: 0.18,
        accGain: 0.031,
        gravGain: 0.30,
        windGain: 0.92,
        windDelay: 0.21,
        breathGain: 0.06,
        parentKey: 'apron',
        parentCouple: 0.32,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'hem',
        paramId: 'PARAM_HEM_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 0.98,
        zeta: 0.39,
        velGain: 0.19,
        accGain: 0.032,
        gravGain: 0.32,
        windGain: 1.04,
        windDelay: 0.28,
        breathGain: 0.05,
        parentKey: 'skirt',
        parentCouple: 0.46,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.95,
      }),
      Object.freeze({
        key: 'frill',
        paramId: 'PARAM_FRILL_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.48,
        zeta: 0.41,
        velGain: 0.16,
        accGain: 0.027,
        gravGain: 0.26,
        windGain: 0.96,
        windDelay: 0.31,
        breathGain: 0.05,
        parentKey: 'hem',
        parentCouple: 0.28,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'bast',
        paramId: 'PARAM_BAST_SHAKE',
        group: 'clothing',
        axis: 'y',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.35,
        zeta: 0.46,
        velGain: 0.11,
        accGain: 0.018,
        gravGain: 0.0,
        windGain: 0.30,
        windDelay: 0.08,
        breathGain: 0.16,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.82,
      }),
      Object.freeze({
        key: 'upperBodyFluffy',
        paramId: 'PARAM_UPPER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.76,
        zeta: 0.45,
        velGain: 0.12,
        accGain: 0.020,
        gravGain: 0.0,
        windGain: 0.44,
        windDelay: 0.12,
        breathGain: 0.14,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'ribbon',
        liftGain: 0.26,
        maxAmp: 0.86,
      }),
      Object.freeze({
        key: 'lowerBodyFluffy',
        paramId: 'PARAM_LOWER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.38,
        zeta: 0.44,
        velGain: 0.14,
        accGain: 0.024,
        gravGain: 0.0,
        windGain: 0.54,
        windDelay: 0.24,
        breathGain: 0.12,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'hem',
        liftGain: 0.48,
        maxAmp: 0.92,
      }),
    ]),
  }),

  Megumin_New_Year_Kimono: Object.freeze({
    id: 'Megumin_New_Year_Kimono',
    zetaScale: 1.0,
    bodies: Object.freeze([
      ...STANDARD_HAIR_4,
      Object.freeze({
        key: 'hairAcce01',
        paramId: 'PARAM_HAIRACCE_SHAKE_01',
        group: 'accessory',
        axis: 'x',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 2.12,
        zeta: 0.40,
        velGain: 0.14,
        accGain: 0.024,
        gravGain: 0.24,
        windGain: 0.82,
        windDelay: 0.05,
        breathGain: 0.04,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'hairAcce02',
        paramId: 'PARAM_HAIRACCE_SHAKE_02',
        group: 'accessory',
        axis: 'x',
        anchor: 'crown',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.64,
        zeta: 0.36,
        velGain: 0.16,
        accGain: 0.027,
        gravGain: 0.30,
        windGain: 0.96,
        windDelay: 0.14,
        breathGain: 0.04,
        parentKey: 'hairAcce01',
        parentCouple: 0.44,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.94,
      }),
      Object.freeze({
        key: 'acce',
        paramId: 'PARAM_ACCE_SHAKE',
        group: 'accessory',
        axis: 'x',
        anchor: 'collar',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.94,
        zeta: 0.42,
        velGain: 0.16,
        accGain: 0.026,
        gravGain: 0.28,
        windGain: 0.84,
        windDelay: 0.10,
        breathGain: 0.10,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.90,
      }),
      Object.freeze({
        key: 'waist',
        paramId: 'PARAM_WAIST_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.32,
        zeta: 0.43,
        velGain: 0.18,
        accGain: 0.030,
        gravGain: 0.32,
        windGain: 0.90,
        windDelay: 0.18,
        breathGain: 0.07,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.92,
      }),
      Object.freeze({
        key: 'sleeve',
        paramId: 'PARAM_SLEEVE_SHAKE',
        group: 'clothing',
        axis: 'x',
        anchor: 'arm', // 7th kinematic anchor coupling shoulder/arm/hand rotation + uTorsoX
        mode: 'direct',
        slotGate: null,
        freqHz: 1.18,
        zeta: 0.41,
        velGain: 0.22,
        accGain: 0.036,
        gravGain: 0.34,
        windGain: 0.96,
        windDelay: 0.16,
        breathGain: 0.06,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: null,
        liftGain: 0,
        maxAmp: 0.94,
      }),
      Object.freeze({
        key: 'upperBodyFluffy',
        paramId: 'PARAM_UPPER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.68,
        zeta: 0.45,
        velGain: 0.13,
        accGain: 0.021,
        gravGain: 0.0,
        windGain: 0.46,
        windDelay: 0.16,
        breathGain: 0.14,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'sleeve',
        liftGain: 0.30,
        maxAmp: 0.88,
      }),
      Object.freeze({
        key: 'lowerBodyFluffy',
        paramId: 'PARAM_LOWER_BODY_FLUFFY',
        group: 'clothing',
        axis: 'y',
        anchor: 'torso',
        mode: 'direct',
        slotGate: null,
        freqHz: 1.44,
        zeta: 0.44,
        velGain: 0.14,
        accGain: 0.023,
        gravGain: 0.0,
        windGain: 0.50,
        windDelay: 0.22,
        breathGain: 0.12,
        parentKey: null,
        parentCouple: 0,
        liftFromKey: 'sleeve',
        liftGain: 0.44,
        maxAmp: 0.90,
      }),
    ]),
  }),
});

const SKELETAL_INPUT_IDS = Object.freeze([
  'PARAM_ANGLE_X',
  'PARAM_ANGLE_Y',
  'PARAM_ANGLE_Z',
  'PARAM_BODY_ANGLE_X',
  'PARAM_BODY_ANGLE_Y',
  'PARAM_BODY_ANGLE_Z',
  'PARAM_BREATH',
  'PARAM_STRETCH',
  'PARAM_SHOLDER_POSITION',
  'PARAM_POSITION_X',
  'PARAM_POSITION_Y',
  'PARAM_ROTATION_Z',
  'PARAM_SHOULDER_R_ROTATE',
  'PARAM_SHOULDER_L_ROTATE',
  'PARAM_ARM_R_ROTATE',
  'PARAM_ARM_L_ROTATE',
  'PARAM_HAND_R_ROTATE',
  'PARAM_HAND_L_ROTATE',
]);

const IN_ANGLE_X = 0;
const IN_ANGLE_Y = 1;
const IN_ANGLE_Z = 2;
const IN_BODY_ANGLE_X = 3;
const IN_BODY_ANGLE_Y = 4;
const IN_BODY_ANGLE_Z = 5;
const IN_BREATH = 6;
const IN_STRETCH = 7;
const IN_SHOLDER_POSITION = 8;
const IN_POSITION_X = 9;
const IN_POSITION_Y = 10;
const IN_ROTATION_Z = 11;
const IN_SHOULDER_R_ROTATE = 12;
const IN_SHOULDER_L_ROTATE = 13;
const IN_ARM_R_ROTATE = 14;
const IN_ARM_L_ROTATE = 15;
const IN_HAND_R_ROTATE = 16;
const IN_HAND_L_ROTATE = 17;

const NATIVE_TELEMETRY_IDS = Object.freeze([
  'PARAM_HAT_FRONT_SHAKE',
  'PARAM_HAT_BACK_SHAKE',
  'PARAM_CLOAK_SHAKE_01',
  'PARAM_CLOAK_SHAKE_02',
  'PARAM_SKIRT_SHAKE',
]);

const SLOT_GATE_NONE = 0;
const SLOT_GATE_HAT = 1;
const SLOT_GATE_CAPE = 2;

function extractParamMapFromCoreOrMap(paramMapOrCoreModel) {
  if (!paramMapOrCoreModel) return { map: null, coreModel: null };
  if (typeof paramMapOrCoreModel.get === 'function') {
    return { map: paramMapOrCoreModel, coreModel: null };
  }
  const params =
    (paramMapOrCoreModel._model && paramMapOrCoreModel._model.parameters) ||
    (paramMapOrCoreModel.parameters && paramMapOrCoreModel.parameters.ids
      ? paramMapOrCoreModel.parameters
      : null);
  if (params && params.ids) {
    const map = new Map();
    const count = Number.isFinite(params.count) ? params.count : params.ids.length;
    const mins = params.minimumValues;
    const maxs = params.maximumValues;
    const defs = params.defaultValues;
    for (let i = 0; i < count; i++) {
      const id = params.ids[i];
      if (!id) continue;
      map.set(id, {
        id,
        index: i,
        min: mins && Number.isFinite(mins[i]) ? mins[i] : -1,
        max: maxs && Number.isFinite(maxs[i]) ? maxs[i] : 1,
        def: defs && Number.isFinite(defs[i]) ? defs[i] : 0,
      });
    }
    return { map, coreModel: paramMapOrCoreModel };
  }
  if (
    typeof paramMapOrCoreModel.getParameterCount === 'function' &&
    typeof paramMapOrCoreModel.getParameterId === 'function'
  ) {
    const map = new Map();
    const count = paramMapOrCoreModel.getParameterCount();
    for (let i = 0; i < count; i++) {
      const id = paramMapOrCoreModel.getParameterId(i);
      if (!id) continue;
      const min =
        typeof paramMapOrCoreModel.getParameterMinimumValue === 'function'
          ? paramMapOrCoreModel.getParameterMinimumValue(i)
          : -1;
      const max =
        typeof paramMapOrCoreModel.getParameterMaximumValue === 'function'
          ? paramMapOrCoreModel.getParameterMaximumValue(i)
          : 1;
      const def =
        typeof paramMapOrCoreModel.getParameterDefaultValue === 'function'
          ? paramMapOrCoreModel.getParameterDefaultValue(i)
          : 0;
      map.set(id, { id, index: i, min, max, def });
    }
    return { map, coreModel: paramMapOrCoreModel };
  }
  return { map: null, coreModel: null };
}

class AnchorTracker {
  constructor() {
    this.primed = false;
    this.prevPos = 0;
    this.vel = 0;
    this.acc = 0;
    this.restBaseline = 0;
    this.relTilt = 0;
  }

  reset(pos = 0, tilt = 0) {
    this.primed = false;
    this.prevPos = pos;
    this.vel = 0;
    this.acc = 0;
    this.restBaseline = tilt;
    this.relTilt = 0;
  }

  step(pos, tilt, dt) {
    if (!this.primed || dt <= 0) {
      this.primed = true;
      this.prevPos = pos;
      this.vel = 0;
      this.acc = 0;
      this.restBaseline = tilt;
      this.relTilt = 0;
      return;
    }

    // High-pass adapt rest tilt slowly (tau ~ 3.5s) so non-zero artist idle poses (e.g. AngleZ = -12 deg)
    // stay centered at rest while actual leans/tilts pull pendulums downward with gravity.
    this.restBaseline += (tilt - this.restBaseline) * (1 - Math.exp(-dt / 3.5));
    this.relTilt = clamp(tilt - this.restBaseline, -1.2, 1.2);

    const rawVel = clamp((pos - this.prevPos) / dt, -8.5, 8.5);
    this.prevPos = pos;

    const alphaV = 1 - Math.exp(-dt / 0.028);
    const nextVel = this.vel + (rawVel - this.vel) * alphaV;
    const rawAcc = clamp((nextVel - this.vel) / dt, -65.0, 65.0);
    this.vel = nextVel;

    const alphaA = 1 - Math.exp(-dt / 0.032);
    this.acc += (rawAcc - this.acc) * alphaA;
  }
}

export class MeguminPhysicsEngine {
  constructor(paramMapOrCoreModel = null, carrierId = 'Megumin_School_Outfit', slotMaskOpts = null) {
    this.p = null;
    this._lastCoreModel = null;
    this.presetId = 'dramatic';
    this.physicsGain = PHYSICS_PRESETS.dramatic.defaultPhysicsGain;
    this.windGain = 1.0;
    this.t = 0;

    // Fixed-capacity MAX_BODY_DOFS = 20 zero-GC TypedArrays (allocated once in constructor)
    this._q = new Float64Array(MAX_BODY_DOFS);
    this._v = new Float64Array(MAX_BODY_DOFS);
    this._parentIdx = new Int8Array(MAX_BODY_DOFS).fill(-1);
    this._liftFromIdx = new Int8Array(MAX_BODY_DOFS).fill(-1);
    this._bodyModeAdd = new Uint8Array(MAX_BODY_DOFS);
    this._bodyAxisY = new Uint8Array(MAX_BODY_DOFS);
    this._bodyActiveMask = new Uint8Array(MAX_BODY_DOFS);
    this._bodySlotGate = new Uint8Array(MAX_BODY_DOFS);
    this._bodyIdx = new Int16Array(MAX_BODY_DOFS).fill(-1);
    this._bodyDescs = new Array(MAX_BODY_DOFS).fill(null);
    this._bodyMin = new Float32Array(MAX_BODY_DOFS).fill(-1);
    this._bodyMax = new Float32Array(MAX_BODY_DOFS).fill(1);
    this._bodyDefault = new Float32Array(MAX_BODY_DOFS);
    this._bodyHalfSpan = new Float32Array(MAX_BODY_DOFS).fill(1.0);
    this._lastOut = new Float32Array(MAX_BODY_DOFS);
    this._bodyAnchors = new Array(MAX_BODY_DOFS).fill(null);

    // 7 anchor kinematic differentiators (including armX for Kimono sleeves)
    const headX = new AnchorTracker();
    const crownX = new AnchorTracker();
    const collarX = new AnchorTracker();
    const torsoX = new AnchorTracker();
    const headY = new AnchorTracker();
    const torsoY = new AnchorTracker();
    const armX = new AnchorTracker();
    this.anchors = { headX, crownX, collarX, torsoX, headY, torsoY, armX };
    this._anchorList = [headX, crownX, collarX, torsoX, headY, torsoY, armX];

    // Bound Cubism skeletal input & native telemetry index tables
    this._inIdx = new Int16Array(SKELETAL_INPUT_IDS.length).fill(-1);
    this._inDescs = new Array(SKELETAL_INPUT_IDS.length).fill(null);
    this._nativeIdx = new Int16Array(NATIVE_TELEMETRY_IDS.length).fill(-1);
    this._nativeDescs = new Array(NATIVE_TELEMETRY_IDS.length).fill(null);
    this._nativeMin = new Float32Array(NATIVE_TELEMETRY_IDS.length).fill(-1);
    this._nativeMax = new Float32Array(NATIVE_TELEMETRY_IDS.length).fill(1);
    this._nativeOut = new Float32Array(NATIVE_TELEMETRY_IDS.length);
    this._boundMapSize = -1;

    // Pre-allocated scalar wind scratch & writeSolvedPhysicsDofs argument scratch (zero GC)
    this._windX = 0;
    this._windY = 0;
    this._lastMode = 'empty'; // 'empty' | 'native' | 'custom'
    this._writeArgs = {
      cm: null,
      vals: null,
      count: 0,
      activeMask: this._bodyActiveMask,
      qArr: this._q,
      specs: null,
      bIdx: this._bodyIdx,
      bDescs: this._bodyDescs,
      bMin: this._bodyMin,
      bMax: this._bodyMax,
      bHalfSpan: this._bodyHalfSpan,
      bModeAdd: this._bodyModeAdd,
      lastOut: this._lastOut,
      softRailFn: softRail,
      readFastFn: readParamFast,
      writeFastFn: writeParamFast,
    };

    // Active profile state
    this._profileId = 'Megumin_School_Outfit';
    this._profile = PHYSICS_PROFILES.Megumin_School_Outfit;
    this._profileZetaScale = 1.0;
    this._activeSpecs = this._profile.bodies;
    this._activeBodyCount = 0;
    this._slotMaskOpts = { hideHatPart: false, hideCapeMeshes: false };

    this.prevDragActive = false;
    this.prevStageX = 0;
    this.prevStageY = 0;
    this.dragNormX = 0;
    this.dragNormY = 0;

    // Interactive physics feel demo impulse state
    this.activeDemo = null; // { id, label, elapsed, durationSec, dir }
    this.demoDir = 1;

    this.setProfile(carrierId, paramMapOrCoreModel, slotMaskOpts || {});
  }

  _configureProfileTopology(profile) {
    const specs = profile.bodies;
    const count = Math.min(MAX_BODY_DOFS, specs.length);
    this._profile = profile;
    this._profileId = profile.id;
    this._profileZetaScale = Number.isFinite(profile.zetaScale) ? profile.zetaScale : 1.0;
    this._activeSpecs = specs;
    this._activeBodyCount = count;

    this._parentIdx.fill(-1);
    this._liftFromIdx.fill(-1);
    this._bodyModeAdd.fill(0);
    this._bodyAxisY.fill(0);
    this._bodySlotGate.fill(SLOT_GATE_NONE);
    this._bodyActiveMask.fill(0);

    const keyToIdx = new Map();
    for (let i = 0; i < count; i++) {
      keyToIdx.set(specs[i].key, i);
    }

    const { headX, crownX, collarX, torsoX, headY, torsoY, armX } = this.anchors;
    for (let i = 0; i < count; i++) {
      const spec = specs[i];
      this._bodyModeAdd[i] = spec.mode === 'additive' ? 1 : 0;
      this._bodyAxisY[i] = spec.axis === 'y' ? 1 : 0;
      this._bodyActiveMask[i] = 1;
      this._bodySlotGate[i] =
        spec.slotGate === 'hat'
          ? SLOT_GATE_HAT
          : spec.slotGate === 'cape'
            ? SLOT_GATE_CAPE
            : SLOT_GATE_NONE;

      if (spec.parentKey && keyToIdx.has(spec.parentKey)) {
        this._parentIdx[i] = keyToIdx.get(spec.parentKey);
      }
      if (spec.liftFromKey && keyToIdx.has(spec.liftFromKey)) {
        this._liftFromIdx[i] = keyToIdx.get(spec.liftFromKey);
      }

      if (spec.axis === 'y') {
        this._bodyAnchors[i] =
          spec.anchor === 'head' || spec.anchor === 'crown' ? headY : torsoY;
      } else if (spec.anchor === 'head') {
        this._bodyAnchors[i] = headX;
      } else if (spec.anchor === 'crown') {
        this._bodyAnchors[i] = crownX;
      } else if (spec.anchor === 'collar') {
        this._bodyAnchors[i] = collarX;
      } else if (spec.anchor === 'arm') {
        this._bodyAnchors[i] = armX;
      } else {
        this._bodyAnchors[i] = torsoX;
      }
    }
    for (let i = count; i < MAX_BODY_DOFS; i++) {
      this._bodyAnchors[i] = null;
    }
  }

  setProfile(carrierId, paramMapOrCoreModel = null, slotMaskOpts = {}) {
    const resolvedId =
      typeof carrierId === 'string' &&
      Object.prototype.hasOwnProperty.call(PHYSICS_PROFILES, carrierId)
        ? carrierId
        : 'Megumin_School_Outfit';
    const profile = PHYSICS_PROFILES[resolvedId];
    this._configureProfileTopology(profile);
    this.notifyPoseCut();
    this._lastOut.fill(0);
    // Clear stale reference to any previously destroyed carrier coreModel before binding/masking.
    this._lastCoreModel = null;

    const optsObj = slotMaskOpts && typeof slotMaskOpts === 'object' ? slotMaskOpts : {};
    let passedCore = optsObj.coreModel || null;
    if (paramMapOrCoreModel) {
      const extracted = extractParamMapFromCoreOrMap(paramMapOrCoreModel);
      if (extracted.coreModel) {
        passedCore = extracted.coreModel;
      }
      if (extracted.map) {
        this.bindParamMap(extracted.map);
      } else {
        this.bindParamMap(this.p);
      }
    } else {
      this.bindParamMap(this.p);
    }

    const liveCore = isCoreModelAlive(passedCore) ? passedCore : null;
    if (liveCore) {
      this._lastCoreModel = liveCore;
    }

    this.setSlotMask(optsObj, liveCore);
    return this.getActiveProfileInfo();
  }

  setSlotMask(
    { hideHatPart = false, hideCapeMeshes = false, coreModel: optCoreModel = null } = {},
    coreModel = null,
  ) {
    const hideHat = Boolean(hideHatPart);
    const hideCape = Boolean(hideCapeMeshes);
    this._slotMaskOpts.hideHatPart = hideHat;
    this._slotMaskOpts.hideCapeMeshes = hideCape;

    const explicitCore = coreModel || optCoreModel || null;
    let cm = null;
    if (explicitCore) {
      if (isCoreModelAlive(explicitCore)) {
        cm = explicitCore;
        this._lastCoreModel = explicitCore;
      }
    } else if (this._lastCoreModel) {
      if (isCoreModelAlive(this._lastCoreModel)) {
        cm = this._lastCoreModel;
      } else {
        this._lastCoreModel = null;
      }
    }

    const vals =
      (cm && cm._model && cm._model.parameters && cm._model.parameters.values) ||
      (cm && cm.parameters && cm.parameters.values) ||
      null;
    const count = this._activeBodyCount;
    for (let i = 0; i < count; i++) {
      const gate = this._bodySlotGate[i];
      const masked =
        (gate === SLOT_GATE_HAT && hideHat) ||
        (gate === SLOT_GATE_CAPE && hideCape);
      this._bodyActiveMask[i] = masked ? 0 : 1;
      if (masked) {
        this._q[i] = 0;
        this._v[i] = 0;
        this._lastOut[i] = 0;
        if (cm && this._bodyModeAdd[i] === 0 && (this._bodyIdx[i] >= 0 || this._bodyDescs[i])) {
          writeParamFast(
            cm,
            vals,
            this._bodyIdx[i],
            this._bodyDescs[i],
            this._bodyMin[i],
            this._bodyMax[i],
            this._bodyDefault[i],
          );
        }
      }
    }
    for (let i = count; i < MAX_BODY_DOFS; i++) {
      this._bodyActiveMask[i] = 0;
      this._q[i] = 0;
      this._v[i] = 0;
      this._lastOut[i] = 0;
    }
    return this.getActiveProfileInfo();
  }

  getActiveProfileInfo() {
    let activeDofs = 0;
    const totalDofs = this._activeBodyCount;
    for (let i = 0; i < totalDofs; i++) {
      if (this._bodyActiveMask[i] === 1) activeDofs += 1;
    }
    return {
      profileId: this._profileId,
      activeDofs,
      totalDofs,
    };
  }

  bindParamMap(paramMapOrCoreModel = this.p) {
    if (paramMapOrCoreModel && paramMapOrCoreModel !== this.p) {
      const extracted = extractParamMapFromCoreOrMap(paramMapOrCoreModel);
      if (extracted.coreModel && isCoreModelAlive(extracted.coreModel)) {
        this._lastCoreModel = extracted.coreModel;
      }
      if (extracted.map) {
        this.p = extracted.map;
      }
    }
    const map = this.p;
    if (!map || typeof map.get !== 'function') {
      this._inIdx.fill(-1);
      this._inDescs.fill(null);
      this._bodyIdx.fill(-1);
      this._bodyDescs.fill(null);
      this._bodyMin.fill(-1);
      this._bodyMax.fill(1);
      this._bodyDefault.fill(0);
      this._bodyHalfSpan.fill(1.0);
      this._nativeIdx.fill(-1);
      this._nativeDescs.fill(null);
      this._boundMapSize = 0;
      return;
    }

    for (let i = 0; i < SKELETAL_INPUT_IDS.length; i++) {
      const desc = map.get(SKELETAL_INPUT_IDS[i]) || null;
      this._inDescs[i] = desc;
      this._inIdx[i] = desc && typeof desc.index === 'number' && desc.index >= 0 ? desc.index : -1;
    }

    const specs = this._activeSpecs;
    const count = this._activeBodyCount;
    for (let i = 0; i < count; i++) {
      const desc = map.get(specs[i].paramId) || null;
      this._bodyDescs[i] = desc;
      this._bodyIdx[i] = desc && typeof desc.index === 'number' && desc.index >= 0 ? desc.index : -1;
      const minV = desc && Number.isFinite(desc.min) ? desc.min : -1;
      const maxV = desc && Number.isFinite(desc.max) ? desc.max : 1;
      const defV = desc && Number.isFinite(desc.def) ? desc.def : 0;
      const rawSpan = 0.5 * (maxV - minV);
      this._bodyMin[i] = minV;
      this._bodyMax[i] = maxV;
      this._bodyDefault[i] = defV;
      this._bodyHalfSpan[i] = Number.isFinite(rawSpan) && rawSpan > 1e-4 ? rawSpan : 1.0;
    }
    for (let i = count; i < MAX_BODY_DOFS; i++) {
      this._bodyDescs[i] = null;
      this._bodyIdx[i] = -1;
      this._bodyMin[i] = -1;
      this._bodyMax[i] = 1;
      this._bodyDefault[i] = 0;
      this._bodyHalfSpan[i] = 1.0;
    }

    for (let i = 0; i < NATIVE_TELEMETRY_IDS.length; i++) {
      const desc = map.get(NATIVE_TELEMETRY_IDS[i]) || null;
      this._nativeDescs[i] = desc;
      this._nativeIdx[i] = desc && typeof desc.index === 'number' && desc.index >= 0 ? desc.index : -1;
      this._nativeMin[i] = desc && Number.isFinite(desc.min) ? desc.min : -1;
      this._nativeMax[i] = desc && Number.isFinite(desc.max) ? desc.max : 1;
    }
    this._boundMapSize = map.size;
  }

  setConfig({ physicsPreset, physicsGain, breezeAmp } = {}) {
    if (typeof physicsPreset === 'string' && VALID_PHYSICS_PRESET_IDS.has(physicsPreset)) {
      if (this.presetId !== physicsPreset) {
        this.presetId = physicsPreset;
        if (physicsPreset === 'native') {
          this._q.fill(0);
          this._v.fill(0);
          this._lastOut.fill(0);
        }
      }
    }
    if (Number.isFinite(Number(physicsGain))) {
      this.physicsGain = clamp(Number(physicsGain), 0, 2.0);
    }
    if (Number.isFinite(Number(breezeAmp))) {
      this.windGain = clamp(Number(breezeAmp), 0, 2.0);
    }
  }

  setPreset(presetId) {
    this.setConfig({ physicsPreset: presetId });
    return this.getPreset();
  }

  getPreset() {
    return PHYSICS_PRESETS[this.presetId] || PHYSICS_PRESETS.dramatic;
  }

  notifyPoseCut() {
    const list = this._anchorList;
    for (let i = 0; i < list.length; i++) {
      const tracker = list[i];
      tracker.primed = false;
      tracker.vel = 0;
      tracker.acc = 0;
      tracker.relTilt = 0;
    }
    this._q.fill(0);
    this._v.fill(0);
  }

  triggerDemo(demoId) {
    const spec = PHYSICS_DEMO_ACTIONS.find((d) => d.id === demoId) || PHYSICS_DEMO_ACTIONS[0];
    if (!spec) return null;
    this.demoDir = this.demoDir > 0 ? -1 : 1;
    this.activeDemo = {
      id: spec.id,
      label: spec.label,
      desc: spec.desc,
      elapsed: 0,
      durationSec: spec.durationSec,
      dir: this.demoDir,
    };
    return { ...spec, dir: this.demoDir };
  }

  getActiveDemo() {
    if (!this.activeDemo) return null;
    return {
      id: this.activeDemo.id,
      label: this.activeDemo.label,
      progress: clamp(this.activeDemo.elapsed / Math.max(0.01, this.activeDemo.durationSec), 0, 1),
    };
  }

  _buildOutputsSnapshot() {
    const out = {};
    if (this._lastMode === 'custom') {
      const specs = this._activeSpecs;
      const count = this._activeBodyCount;
      for (let i = 0; i < count; i++) {
        out[specs[i].paramId] = Number(this._lastOut[i].toFixed(4));
      }
    } else if (this._lastMode === 'native') {
      for (let i = 0; i < NATIVE_TELEMETRY_IDS.length; i++) {
        out[NATIVE_TELEMETRY_IDS[i]] = Number(this._nativeOut[i].toFixed(4));
      }
    }
    return out;
  }

  get lastSnapshot() {
    return this._buildOutputsSnapshot();
  }

  getTelemetry() {
    const info = this.getActiveProfileInfo();
    return {
      presetId: this.presetId,
      profileId: info.profileId,
      activeDofs: info.activeDofs,
      totalDofs: info.totalDofs,
      physicsGain: this.physicsGain,
      windGain: this.windGain,
      activeDemo: this.getActiveDemo(),
      outputs: this._buildOutputsSnapshot(),
    };
  }

  _readFast(cm, vals, idx, desc) {
    return readParamFast(cm, vals, idx, desc);
  }

  _writeFast(cm, vals, idx, desc, lo, hi, val) {
    return writeParamFast(cm, vals, idx, desc, lo, hi, val);
  }

  _read(cm, id) {
    const desc = this.p && this.p.get(id);
    if (!desc) return 0;
    const vals =
      (cm && cm._model && cm._model.parameters && cm._model.parameters.values) ||
      (cm && cm.parameters && cm.parameters.values) ||
      null;
    return readParamFast(cm, vals, desc.index, desc);
  }

  _write(cm, id, val) {
    const desc = this.p && this.p.get(id);
    if (!desc || !Number.isFinite(val)) return;
    const vals =
      (cm && cm._model && cm._model.parameters && cm._model.parameters.values) ||
      (cm && cm.parameters && cm.parameters.values) ||
      null;
    writeParamFast(cm, vals, desc.index, desc, desc.min, desc.max, val);
  }

  _add(cm, id, delta) {
    const desc = this.p && this.p.get(id);
    if (!desc || !Number.isFinite(delta)) return;
    const cur = this._read(cm, id);
    const halfSpan = Math.max(1e-4, 0.5 * (desc.max - desc.min));
    this._write(cm, id, softRail(cur + delta, halfSpan * 0.90, halfSpan * 0.995));
  }

  /**
   * Stage A (Pre-Physics Skeletal Demo Impulses):
   * Applies repeatable skeletal turn (`turn_whip`) or hop (`bounce_drop`) maneuvers BEFORE
   * both native `im.physics` and `MeguminPhysicsEngine.stepPostPhysics`, guaranteeing 100%
   * apples-to-apples comparison between P-0 Native and P-1 / P-2 / P-3.
   */
  applyPrePhysicsDemo(cm, im, dt) {
    if (!this.activeDemo) return;
    this.activeDemo.elapsed += dt;
    const { id, elapsed, durationSec, dir } = this.activeDemo;
    if (elapsed >= durationSec) {
      this.activeDemo = null;
      return;
    }

    const u = clamp(elapsed / durationSec, 0, 1);

    if (id === 'turn_whip') {
      let yaw = 0;
      let bodyYaw = 0;
      let roll = 0;
      if (u < 0.26) {
        const s = Math.sin((Math.PI * 0.5 * u) / 0.26);
        yaw = 19.5 * dir * s;
        bodyYaw = 6.2 * dir * s;
        roll = 8.5 * dir * s;
      } else if (u < 0.62) {
        const p = (u - 0.26) / 0.36;
        const c = Math.cos(Math.PI * p);
        yaw = 19.5 * dir * c;
        bodyYaw = 6.2 * dir * c;
        roll = 8.5 * dir * c;
      } else if (u < 0.86) {
        const p = (u - 0.62) / 0.24;
        const c = -0.5 * (1 + Math.cos(Math.PI * p));
        yaw = 19.5 * dir * c;
        bodyYaw = 6.2 * dir * c;
        roll = 8.5 * dir * c;
      }
      this._write(cm, 'PARAM_ANGLE_X', this._read(cm, 'PARAM_ANGLE_X') + yaw);
      this._write(cm, 'PARAM_ANGLE_Z', this._read(cm, 'PARAM_ANGLE_Z') + roll);
      this._write(cm, 'PARAM_BODY_ANGLE_X', this._read(cm, 'PARAM_BODY_ANGLE_X') + bodyYaw);
      this._write(cm, 'PARAM_BODY_ANGLE_Z', this._read(cm, 'PARAM_BODY_ANGLE_Z') + roll * 0.42);
      this._write(cm, 'PARAM_ROTATION_Z', this._read(cm, 'PARAM_ROTATION_Z') + 0.22 * dir * (yaw / 19.5));
    } else if (id === 'bounce_drop') {
      let lift = 0;
      let nod = 0;
      let shrug = 0;
      if (u < 0.30) {
        const s = Math.sin((Math.PI * u) / 0.60);
        lift = 0.52 * s;
        nod = 6.5 * s;
        shrug = 5.5 * s;
      } else if (u < 0.56) {
        const p = (u - 0.30) / 0.26;
        const c = Math.cos(Math.PI * p);
        lift = 0.40 * c - 0.12 * (1 - c);
        nod = 5.0 * c - 2.0 * (1 - c);
        shrug = 4.5 * c - 2.2 * (1 - c);
      } else {
        const p = (u - 0.56) / 0.44;
        const r = -0.52 * (1 - p) * Math.cos(Math.PI * 0.5 * p);
        lift = r;
        nod = r * 11.0;
        shrug = r * 9.5;
      }
      this._write(cm, 'PARAM_STRETCH', this._read(cm, 'PARAM_STRETCH') + lift);
      this._write(cm, 'PARAM_POSITION_Y', this._read(cm, 'PARAM_POSITION_Y') + lift * 0.16);
      this._write(cm, 'PARAM_BODY_ANGLE_Y', this._read(cm, 'PARAM_BODY_ANGLE_Y') + lift * 6.5);
      this._write(cm, 'PARAM_SHOLDER_POSITION', this._read(cm, 'PARAM_SHOLDER_POSITION') + shrug);
      this._write(cm, 'PARAM_ANGLE_Y', this._read(cm, 'PARAM_ANGLE_Y') + nod);
    } else if (id === 'gust' && this.presetId === 'native') {
      if (im && im.physics && typeof im.physics.getOption === 'function') {
        const opt = im.physics.getOption();
        if (opt && opt.wind) {
          opt.wind.x = this._evalManualGust(0.08);
        }
      }
    }
  }

  _evalManualGust(transitDelaySec = 0) {
    if (!this.activeDemo || this.activeDemo.id !== 'gust') return 0;
    const localT = this.activeDemo.elapsed - transitDelaySec;
    const effDur = Math.max(0.4, this.activeDemo.durationSec - 0.25);
    if (localT <= 0 || localT >= effDur) return 0;
    const u = localT / effDur;
    const env = Math.pow(Math.sin(Math.PI * Math.pow(u, 0.68)), 1.35);
    const eddy = 0.82 + 0.18 * Math.sin(TWO_PI * 2.4 * u);
    return this.activeDemo.dir * 0.72 * env * eddy;
  }

  /**
   * Evaluates spatially advected turbulent wind field at `tSample - transitDelay`.
   * Writes directly into pre-allocated scalar fields `this._windX` / `this._windY` (zero GC).
   */
  _evalWind(tSample, transitDelay, preset, ambientGate) {
    const manualGust = this._evalManualGust(transitDelay);
    const effWindGain = this.windGain * ambientGate;
    if (effWindGain <= 1e-4 && Math.abs(manualGust) <= 1e-4) {
      this._windX = 0;
      this._windY = 0;
      return;
    }

    const tau = tSample - transitDelay;

    const r = preset.gustRate;
    const carrier =
      0.58 * Math.sin(0.76 * tau + 0.35) +
      0.28 * Math.sin(0.76 * PHI * tau + 1.05) +
      0.14 * Math.sin(0.76 * SQRT5 * tau + 2.15);

    const slowA = 0.5 + 0.5 * Math.sin(TWO_PI * r * 0.42 * tau + 0.65);
    const slowB = 0.5 + 0.5 * Math.sin(TWO_PI * r * 0.26 * SQRT3 * tau + 0.95);
    const gustPulse = Math.pow(0.22 + 0.78 * slowA * (0.38 + 0.62 * slowB), 1.45);

    const drift = 0.38 * Math.sin(0.34 * tau + 0.5);
    const ampX = effWindGain * (preset.windBase * carrier + preset.gustAmp * gustPulse * (0.75 * carrier + drift));
    this._windX = clamp(ampX + manualGust, -1.15, 1.15);
    this._windY = clamp(
      0.38 * Math.abs(manualGust) +
        effWindGain * preset.gustAmp * 0.42 * gustPulse * (0.5 + 0.5 * Math.sin(2.3 * tau)),
      -0.4,
      0.85,
    );
  }

  /**
   * Stage B (Post-Kinematics Multi-Body Solver, up to `MAX_BODY_DOFS = 20`):
   * Runs inside `beforeModelUpdate` AFTER motion transitions, gaze tracking, talking-head rhythm,
   * and post-speech sigh modulators so ALL real head/body/arm/stage motions excite hair, hat & clothing.
   * Strictly zero per-frame heap allocations in steady state.
   */
  stepPostPhysics(cm, imOrDt, dtArg, optsArg) {
    const shortSig = typeof imOrDt === 'number';
    const im = shortSig ? null : imOrDt;
    const dt = shortSig ? imOrDt : dtArg;
    const opts = shortSig ? (typeof dtArg === 'object' ? dtArg : optsArg) : optsArg;
    const physicsEnabled = opts ? opts.physicsEnabled !== false : true;
    if (!physicsEnabled) {
      this.notifyPoseCut();
      this._lastOut.fill(0);
      this._lastMode = 'empty';
      return;
    }
    if (!Number.isFinite(dt) || dt <= 0) {
      return;
    }

    if (cm) {
      if (!isCoreModelAlive(cm)) {
        if (this._lastCoreModel === cm) this._lastCoreModel = null;
        return;
      }
      this._lastCoreModel = cm;
    }
    if (this.p && this.p.size !== this._boundMapSize) {
      this.bindParamMap(this.p);
    }

    const ambientGate = opts && Number.isFinite(opts.ambientGate) ? opts.ambientGate : 1.0;
    const dragging = Boolean(opts && opts.dragging);
    const stageX = opts && Number.isFinite(opts.stageX) ? opts.stageX : 0;
    const stageY = opts && Number.isFinite(opts.stageY) ? opts.stageY : 0;
    const stageWidth = opts && Number.isFinite(opts.stageWidth) ? opts.stageWidth : 500;

    this.t += dt;
    const preset = this.getPreset();
    const vals =
      (cm && cm._model && cm._model.parameters && cm._model.parameters.values) ||
      (cm && cm.parameters && cm.parameters.values) ||
      null;
    const count = this._activeBodyCount;
    const specs = this._activeSpecs;

    // P-0 Native mode: leave browser `.physics3.json` untouched when `im` is active (zeroing unwired
    // `PARAM_HAT_FRONT_SHAKE` and any slot-masked direct params); in headless mode without `im`,
    // keep custom solver outputs strictly zeroed.
    if (!preset.useCustomSolver) {
      if (!this.activeDemo && im && im.physics && typeof im.physics.getOption === 'function') {
        const opt = im.physics.getOption();
        if (opt && opt.wind) opt.wind.x = 0;
      }
      this._q.fill(0);
      this._v.fill(0);
      this._lastOut.fill(0);
      if (!im) {
        const bIdx = this._bodyIdx;
        const bDescs = this._bodyDescs;
        const bMin = this._bodyMin;
        const bMax = this._bodyMax;
        const bModeAdd = this._bodyModeAdd;
        for (let i = 0; i < count; i++) {
          if (bModeAdd[i] === 0 && (bIdx[i] >= 0 || bDescs[i])) {
            writeParamFast(cm, vals, bIdx[i], bDescs[i], bMin[i], bMax[i], 0);
          }
        }
      } else {
        const bIdx = this._bodyIdx;
        const bDescs = this._bodyDescs;
        const bMin = this._bodyMin;
        const bMax = this._bodyMax;
        const bModeAdd = this._bodyModeAdd;
        const activeMask = this._bodyActiveMask;
        for (let i = 0; i < count; i++) {
          if (activeMask[i] === 0 && bModeAdd[i] === 0 && (bIdx[i] >= 0 || bDescs[i])) {
            writeParamFast(cm, vals, bIdx[i], bDescs[i], bMin[i], bMax[i], 0);
          }
        }
      }
      const nIdx = this._nativeIdx;
      const nDescs = this._nativeDescs;
      if (nIdx[0] >= 0 || nDescs[0]) {
        writeParamFast(cm, vals, nIdx[0], nDescs[0], this._nativeMin[0], this._nativeMax[0], 0);
      }
      this._nativeOut[0] = 0;
      this._nativeOut[1] = readParamFast(cm, vals, nIdx[1], nDescs[1]);
      this._nativeOut[2] = readParamFast(cm, vals, nIdx[2], nDescs[2]);
      this._nativeOut[3] = readParamFast(cm, vals, nIdx[3], nDescs[3]);
      this._nativeOut[4] = readParamFast(cm, vals, nIdx[4], nDescs[4]);
      this._lastMode = 'native';
      return;
    }

    // 1. Track interactive canvas drag kinematics (screen +Y is down, Live2D +Y is up)
    if (dragging) {
      if (this.prevDragActive) {
        const normSpan = Math.max(180, stageWidth * 0.45);
        this.dragNormX += clamp((stageX - this.prevStageX) / normSpan, -0.35, 0.35);
        this.dragNormY += clamp(-(stageY - this.prevStageY) / normSpan, -0.35, 0.35);
      }
      this.prevStageX = stageX;
      this.prevStageY = stageY;
      this.prevDragActive = true;
    } else {
      this.prevDragActive = false;
    }

    // 2. Read full composite skeletal pose via pre-bound index table (zero Map lookups)
    const inIdx = this._inIdx;
    const inDescs = this._inDescs;
    const angleX = readParamFast(cm, vals, inIdx[IN_ANGLE_X], inDescs[IN_ANGLE_X]);
    const angleY = readParamFast(cm, vals, inIdx[IN_ANGLE_Y], inDescs[IN_ANGLE_Y]);
    const angleZ = readParamFast(cm, vals, inIdx[IN_ANGLE_Z], inDescs[IN_ANGLE_Z]);
    const bodyX = readParamFast(cm, vals, inIdx[IN_BODY_ANGLE_X], inDescs[IN_BODY_ANGLE_X]);
    const bodyY = readParamFast(cm, vals, inIdx[IN_BODY_ANGLE_Y], inDescs[IN_BODY_ANGLE_Y]);
    const bodyZ = readParamFast(cm, vals, inIdx[IN_BODY_ANGLE_Z], inDescs[IN_BODY_ANGLE_Z]);
    const breath = readParamFast(cm, vals, inIdx[IN_BREATH], inDescs[IN_BREATH]);
    const stretch = readParamFast(cm, vals, inIdx[IN_STRETCH], inDescs[IN_STRETCH]);
    const shoulderY = readParamFast(cm, vals, inIdx[IN_SHOLDER_POSITION], inDescs[IN_SHOLDER_POSITION]);
    const posX = readParamFast(cm, vals, inIdx[IN_POSITION_X], inDescs[IN_POSITION_X]);
    const posY = readParamFast(cm, vals, inIdx[IN_POSITION_Y], inDescs[IN_POSITION_Y]);
    const rotZ = readParamFast(cm, vals, inIdx[IN_ROTATION_Z], inDescs[IN_ROTATION_Z]);
    const shoulderR = readParamFast(cm, vals, inIdx[IN_SHOULDER_R_ROTATE], inDescs[IN_SHOULDER_R_ROTATE]);
    const shoulderL = readParamFast(cm, vals, inIdx[IN_SHOULDER_L_ROTATE], inDescs[IN_SHOULDER_L_ROTATE]);
    const armR = readParamFast(cm, vals, inIdx[IN_ARM_R_ROTATE], inDescs[IN_ARM_R_ROTATE]);
    const armL = readParamFast(cm, vals, inIdx[IN_ARM_L_ROTATE], inDescs[IN_ARM_L_ROTATE]);
    const handR = readParamFast(cm, vals, inIdx[IN_HAND_R_ROTATE], inDescs[IN_HAND_R_ROTATE]);
    const handL = readParamFast(cm, vals, inIdx[IN_HAND_L_ROTATE], inDescs[IN_HAND_L_ROTATE]);

    // Normalized anchor coordinates in roughly [-1.5, 1.5] displacement-equivalent units
    const uTorsoX =
      0.42 * (bodyX / 10) +
      0.62 * (bodyZ / 10) +
      0.72 * rotZ +
      0.85 * posX +
      this.dragNormX;
    const uCollarX = uTorsoX + 0.16 * (angleX / 30) + 0.14 * (angleZ / 30);
    const uHeadX =
      uTorsoX +
      0.74 * (angleX / 30) +
      0.44 * (angleZ / 30);
    const uCrownX =
      uTorsoX +
      0.78 * (angleX / 30) +
      0.72 * (angleZ / 30) -
      0.14 * (angleY / 30);
    // 7th anchor for Kimono wide furisode sleeves: torso swing + opposing R/L shoulder/arm/hand rotation
    const uArmX =
      uTorsoX +
      0.14 * (shoulderR / 30) -
      0.11 * (shoulderL / 30) +
      0.34 * (armR / 40) -
      0.28 * (armL / 40) +
      0.10 * (handR / 30) -
      0.08 * (handL / 30);

    const uTorsoY =
      0.38 * (bodyY / 10) +
      0.68 * stretch +
      0.28 * (shoulderY / 10) +
      0.16 * breath +
      0.85 * posY +
      this.dragNormY;
    const uHeadY = uTorsoY + 0.56 * (angleY / 30);

    const headTiltNorm = (angleZ / 30) * 0.72 + (bodyZ / 10) * 0.48 + rotZ * 0.45;
    const torsoTiltNorm = (bodyZ / 10) * 0.72 + rotZ * 0.55;
    const armTiltNorm = torsoTiltNorm + 0.18 * ((armR - armL) / 40);

    const anchors = this.anchors;
    anchors.headX.step(uHeadX, headTiltNorm, dt);
    anchors.crownX.step(uCrownX, headTiltNorm * 1.12, dt);
    anchors.collarX.step(uCollarX, torsoTiltNorm * 0.85 + headTiltNorm * 0.25, dt);
    anchors.torsoX.step(uTorsoX, torsoTiltNorm, dt);
    anchors.headY.step(uHeadY, 0, dt);
    anchors.torsoY.step(uTorsoY, 0, dt);
    anchors.armX.step(uArmX, armTiltNorm, dt);

    const breathCentered = breath - 0.34;
    const gain = clamp(this.physicsGain, 0, 2.0);
    const inertiaMult = preset.inertiaScale * gain;
    const gravMult = preset.gravityScale * clamp(0.4 + 0.6 * gain, 0, 1.5);
    const chainMult = preset.chainScale;
    const centMult = preset.centrifugalScale * gain;
    const windGainFactor = clamp(0.35 + 0.65 * gain, 0, 1.6);
    const breathGainFactor = breathCentered * ambientGate * clamp(gain, 0, 1.4);
    const profileZetaScale = this._profileZetaScale;

    // 3. Sub-stepped Semi-Implicit (Symplectic) Euler integration (<= 8.33ms per substep)
    const nSteps = Math.max(1, Math.min(12, Math.ceil(dt * 120)));
    const h = dt / nSteps;
    const qArr = this._q;
    const vArr = this._v;
    const parentIdxArr = this._parentIdx;
    const liftFromIdxArr = this._liftFromIdx;
    const axisYArr = this._bodyAxisY;
    const activeMask = this._bodyActiveMask;
    const bodyAnchors = this._bodyAnchors;

    const tStart = this.t - dt;
    for (let s = 0; s < nSteps; s++) {
      const tSub = tStart + (s + 1) * h;
      for (let i = 0; i < count; i++) {
        if (activeMask[i] === 0) continue;
        const spec = specs[i];
        const qCur = qArr[i];
        const vCur = vArr[i];
        const omega = TWO_PI * spec.freqHz * preset.freqScale;
        const zeta = clamp(spec.zeta * preset.zetaScale * profileZetaScale, 0.20, 0.96);

        const anchorKin = bodyAnchors[i];
        const isY = axisYArr[i] === 1;

        this._evalWind(tSub, spec.windDelay, preset, ambientGate);
        const windTarget = (isY ? this._windY : this._windX) * spec.windGain * windGainFactor;

        const inertialTarget =
          -inertiaMult * (spec.velGain * anchorKin.vel + spec.accGain * anchorKin.acc);

        const gravTarget = isY ? 0 : gravMult * spec.gravGain * anchorKin.relTilt;

        const breathTarget = spec.breathGain * breathGainFactor;

        let chainTarget = 0;
        const pIdx = parentIdxArr[i];
        if (pIdx >= 0 && activeMask[pIdx] === 1) {
          chainTarget = chainMult * spec.parentCouple * (qArr[pIdx] - qCur + 0.045 * vArr[pIdx]);
        }

        let liftTarget = 0;
        const lIdx = liftFromIdxArr[i];
        if (lIdx >= 0 && activeMask[lIdx] === 1) {
          const speedNorm = Math.min(1.4, Math.abs(vArr[lIdx]) / Math.max(4.0, omega * 0.65));
          const dispNorm = Math.abs(qArr[lIdx]);
          liftTarget = centMult * spec.liftGain * (0.62 * speedNorm + 0.38 * dispNorm);
        }

        const qEq = inertialTarget + gravTarget + windTarget + breathTarget + chainTarget + liftTarget;
        const accel = omega * omega * (qEq - qCur) - 2 * zeta * omega * vCur;

        let vNext = vCur + accel * h;
        let qNext = qCur + vNext * h;

        if (Math.abs(qNext) > spec.maxAmp) {
          const over = qNext > 0 ? qNext - spec.maxAmp : qNext + spec.maxAmp;
          qNext -= over * 0.45;
          if (qNext * vNext > 0) {
            vNext *= 0.68;
          }
        }
        qArr[i] = qNext;
        vArr[i] = vNext;
      }
    }

    // 4. Write solved active DOFs into Cubism Core parameters with halfSpan scaling (zero GC)
    const wa = this._writeArgs;
    wa.cm = cm;
    wa.vals = vals;
    wa.count = count;
    wa.specs = specs;
    writeSolvedPhysicsDofs(wa);
    wa.cm = null;
    wa.vals = null;
    this._lastMode = 'custom';
  }
}
