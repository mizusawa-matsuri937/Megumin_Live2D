/**
 * Megumin Live2D Multi-Body Coupled 2nd-Order Secondary Physics Engine.
 *
 * Pure ES module with zero top-level browser globals (100% bare `jsc -m` safe).
 * Grounded directly in `Megumin (Explosive Devotion).moc3` Cubism Core vertex & polarity audit:
 *   - Hair (4 DOFs, additive over `.motion3.json` pose curves):
 *       `PARAM_HAIR_FRONT` (+X bangs), `PARAM_HAIR_SIDE` (+X 137.5px twin side locks),
 *       `PARAM_HAIR_BACK_01` (+X back hair), `PARAM_FLUFFY` (+Y vertical bounce on bangs & hat).
 *   - Wizard Hat (2 dedicated DOFs + `PARAM_FLUFFY` vertical coupling):
 *       `PARAM_HAT_FRONT_SHAKE` (+X 89.1px hat brim/badge, previously unwired in `.physics3.json`!),
 *       `PARAM_HAT_BACK_SHAKE` (+X 85.7px rear pointed wizard cone, chain-coupled to front brim).
 *   - School Uniform & Crimson Cape (6 DOFs):
 *       `PARAM_BAST_RIBBON_SHAKE` (+X 47.3px chest bow), `PARAM_TIE_SHAKE` (+X 26.2px neck tie),
 *       `PARAM_CLOAK_SHAKE_01` (+X 81.1px upper/mid cape) -> `PARAM_CLOAK_SHAKE_02` (+X 102.4px
 *       lower cape tail whip), `PARAM_LOWER_BODY_FLUFFY` (+Y/+radial 54.9px cape wing flare & hem
 *       billow driven by vertical bounce + centrifugal aerodynamic lift), `PARAM_SKIRT_SHAKE`
 *       (+X 31.1px pleated skirt sway).
 */

const TWO_PI = Math.PI * 2;
const PHI = 1.61803398875;
const SQRT3 = 1.73205080757;
const SQRT5 = 2.2360679775;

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
    zetaScale: 1.40, // zeta ~ 0.63 - 0.79 (realistic damped cloth & silky hair)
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
    zetaScale: 1.05, // zeta ~ 0.42 - 0.52 (lively anime follow-through)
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
    zetaScale: 0.76, // zeta ~ 0.30 - 0.38 (energetic cape whip & hair bounce)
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

/**
 * 12-DOF Secondary Body Specifications calibrated to `Megumin_School_Outfit` `.moc3` meshes.
 * `mode`:
 *   - 'additive': adds physical displacement on top of `.motion3.json` authored pose baseline.
 *   - 'direct': writes full solved pendulum value (replaces weak/unwired `.physics3.json` output).
 */
const BODY_SPECS = Object.freeze([
  // --- Group 1: Hair (4 DOFs) ---
  {
    key: 'hairFront',
    paramId: 'PARAM_HAIR_FRONT',
    group: 'hair',
    axis: 'x',
    anchor: 'head',
    mode: 'additive',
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
    maxAmp: 0.76,
  },
  {
    key: 'hairSide',
    paramId: 'PARAM_HAIR_SIDE',
    group: 'hair',
    axis: 'x',
    anchor: 'head',
    mode: 'additive',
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
    maxAmp: 0.86,
  },
  {
    key: 'hairBack',
    paramId: 'PARAM_HAIR_BACK_01',
    group: 'hair',
    axis: 'x',
    anchor: 'head',
    mode: 'additive',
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
    maxAmp: 0.86,
  },
  {
    key: 'hairHatFluffy',
    paramId: 'PARAM_FLUFFY',
    group: 'hair_hat',
    axis: 'y',
    anchor: 'head',
    mode: 'additive',
    freqHz: 2.42,
    zeta: 0.44,
    velGain: 0.11,
    accGain: 0.019,
    gravGain: 0.0,
    windGain: 0.42,
    windDelay: 0.05,
    breathGain: 0.10,
    liftFromKey: 'hairSide',
    liftGain: 0.34,
    parentKey: null,
    parentCouple: 0,
    maxAmp: 0.82,
  },

  // --- Group 2: Wizard Hat (2 Horizontal DOFs; vertical coupled via PARAM_FLUFFY above) ---
  {
    key: 'hatFront',
    paramId: 'PARAM_HAT_FRONT_SHAKE',
    group: 'hat',
    axis: 'x',
    anchor: 'crown',
    mode: 'direct',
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
    maxAmp: 0.88,
  },
  {
    key: 'hatBack',
    paramId: 'PARAM_HAT_BACK_SHAKE',
    group: 'hat',
    axis: 'x',
    anchor: 'crown',
    mode: 'direct',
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
    maxAmp: 0.94,
  },

  // --- Group 3: School Uniform & Crimson Cape (6 DOFs) ---
  {
    key: 'chestRibbon',
    paramId: 'PARAM_BAST_RIBBON_SHAKE',
    group: 'clothing',
    axis: 'x',
    anchor: 'collar',
    mode: 'direct',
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
    maxAmp: 0.88,
  },
  {
    key: 'uniformTie',
    paramId: 'PARAM_TIE_SHAKE',
    group: 'clothing',
    axis: 'x',
    anchor: 'collar',
    mode: 'direct',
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
    maxAmp: 0.90,
  },
  {
    key: 'cloakUpper',
    paramId: 'PARAM_CLOAK_SHAKE_01',
    group: 'clothing',
    axis: 'x',
    anchor: 'torso',
    mode: 'direct',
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
    maxAmp: 0.92,
  },
  {
    key: 'cloakLower',
    paramId: 'PARAM_CLOAK_SHAKE_02',
    group: 'clothing',
    axis: 'x',
    anchor: 'torso',
    mode: 'direct',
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
    maxAmp: 0.96,
  },
  {
    key: 'cloakBillowY',
    paramId: 'PARAM_LOWER_BODY_FLUFFY',
    group: 'clothing',
    axis: 'y',
    anchor: 'torso',
    mode: 'direct',
    freqHz: 1.54,
    zeta: 0.44,
    velGain: 0.14,
    accGain: 0.024,
    gravGain: 0.0,
    windGain: 0.54,
    windDelay: 0.20,
    breathGain: 0.15,
    liftFromKey: 'cloakUpper',
    liftGain: 0.54,
    parentKey: null,
    parentCouple: 0,
    maxAmp: 0.92,
  },
  {
    key: 'pleatedSkirt',
    paramId: 'PARAM_SKIRT_SHAKE',
    group: 'clothing',
    axis: 'x',
    anchor: 'torso',
    mode: 'direct',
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
    maxAmp: 0.90,
  },
]);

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

const NATIVE_TELEMETRY_IDS = Object.freeze([
  'PARAM_HAT_FRONT_SHAKE',
  'PARAM_HAT_BACK_SHAKE',
  'PARAM_CLOAK_SHAKE_01',
  'PARAM_CLOAK_SHAKE_02',
  'PARAM_SKIRT_SHAKE',
]);

const BODY_COUNT = BODY_SPECS.length;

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
  constructor(paramMap) {
    this.p = paramMap;
    this.presetId = 'dramatic';
    this.physicsGain = PHYSICS_PRESETS.dramatic.defaultPhysicsGain;
    this.windGain = 1.0;
    this.t = 0;

    // Flat zero-GC body state arrays (12 DOFs)
    this._q = new Float64Array(BODY_COUNT);
    this._v = new Float64Array(BODY_COUNT);
    this._parentIdx = new Int8Array(BODY_COUNT).fill(-1);
    this._liftFromIdx = new Int8Array(BODY_COUNT).fill(-1);
    this._bodyModeAdd = new Uint8Array(BODY_COUNT);
    this._bodyAxisY = new Uint8Array(BODY_COUNT);

    // Anchor kinematic differentiators (normalized displacement units)
    const headX = new AnchorTracker();
    const crownX = new AnchorTracker();
    const collarX = new AnchorTracker();
    const torsoX = new AnchorTracker();
    const headY = new AnchorTracker();
    const torsoY = new AnchorTracker();
    this.anchors = { headX, crownX, collarX, torsoX, headY, torsoY };
    this._anchorList = [headX, crownX, collarX, torsoX, headY, torsoY];

    const keyToIdx = new Map();
    for (let i = 0; i < BODY_COUNT; i++) {
      keyToIdx.set(BODY_SPECS[i].key, i);
    }

    this._bodyAnchors = new Array(BODY_COUNT);
    for (let i = 0; i < BODY_COUNT; i++) {
      const spec = BODY_SPECS[i];
      this._bodyModeAdd[i] = spec.mode === 'additive' ? 1 : 0;
      this._bodyAxisY[i] = spec.axis === 'y' ? 1 : 0;
      if (spec.parentKey && keyToIdx.has(spec.parentKey)) {
        this._parentIdx[i] = keyToIdx.get(spec.parentKey);
      }
      if (spec.liftFromKey && keyToIdx.has(spec.liftFromKey)) {
        this._liftFromIdx[i] = keyToIdx.get(spec.liftFromKey);
      }
      if (spec.axis === 'y') {
        this._bodyAnchors[i] = spec.anchor === 'head' ? headY : torsoY;
      } else if (spec.anchor === 'head') {
        this._bodyAnchors[i] = headX;
      } else if (spec.anchor === 'crown') {
        this._bodyAnchors[i] = crownX;
      } else if (spec.anchor === 'collar') {
        this._bodyAnchors[i] = collarX;
      } else {
        this._bodyAnchors[i] = torsoX;
      }
    }

    // Bound Cubism parameter index & bounds tables (rebound automatically if paramMap grows)
    this._inIdx = new Int16Array(SKELETAL_INPUT_IDS.length).fill(-1);
    this._inDescs = new Array(SKELETAL_INPUT_IDS.length).fill(null);
    this._bodyIdx = new Int16Array(BODY_COUNT).fill(-1);
    this._bodyDescs = new Array(BODY_COUNT).fill(null);
    this._bodyMin = new Float32Array(BODY_COUNT);
    this._bodyMax = new Float32Array(BODY_COUNT);
    this._nativeIdx = new Int16Array(NATIVE_TELEMETRY_IDS.length).fill(-1);
    this._nativeDescs = new Array(NATIVE_TELEMETRY_IDS.length).fill(null);
    this._nativeMin = new Float32Array(NATIVE_TELEMETRY_IDS.length);
    this._nativeMax = new Float32Array(NATIVE_TELEMETRY_IDS.length);
    this._boundMapSize = -1;

    // Pre-allocated scalar wind scratch (zero temp {wx, wy} objects)
    this._windX = 0;
    this._windY = 0;

    // Pre-allocated telemetry output buffers (snapshot built lazily in getTelemetry / lastSnapshot)
    this._lastOut = new Float32Array(BODY_COUNT);
    this._nativeOut = new Float32Array(NATIVE_TELEMETRY_IDS.length);
    this._lastMode = 'empty'; // 'empty' | 'native' | 'custom'

    this.prevDragActive = false;
    this.prevStageX = 0;
    this.prevStageY = 0;
    this.dragNormX = 0;
    this.dragNormY = 0;

    // Interactive physics feel demo impulse state
    this.activeDemo = null; // { id, label, elapsed, durationSec, dir }
    this.demoDir = 1;

    this.bindParamMap(paramMap);
  }

  bindParamMap(paramMap = this.p) {
    if (paramMap) {
      this.p = paramMap;
    }
    const map = this.p;
    if (!map || typeof map.get !== 'function') {
      this._boundMapSize = 0;
      return;
    }
    for (let i = 0; i < SKELETAL_INPUT_IDS.length; i++) {
      const desc = map.get(SKELETAL_INPUT_IDS[i]) || null;
      this._inDescs[i] = desc;
      this._inIdx[i] = desc && typeof desc.index === 'number' && desc.index >= 0 ? desc.index : -1;
    }
    for (let i = 0; i < BODY_COUNT; i++) {
      const desc = map.get(BODY_SPECS[i].paramId) || null;
      this._bodyDescs[i] = desc;
      this._bodyIdx[i] = desc && typeof desc.index === 'number' && desc.index >= 0 ? desc.index : -1;
      this._bodyMin[i] = desc && Number.isFinite(desc.min) ? desc.min : -1;
      this._bodyMax[i] = desc && Number.isFinite(desc.max) ? desc.max : 1;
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
      for (let i = 0; i < BODY_COUNT; i++) {
        out[BODY_SPECS[i].paramId] = Number(this._lastOut[i].toFixed(4));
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
    return {
      presetId: this.presetId,
      physicsGain: this.physicsGain,
      windGain: this.windGain,
      activeDemo: this.getActiveDemo(),
      outputs: this._buildOutputsSnapshot(),
    };
  }

  _readFast(cm, vals, idx, desc) {
    if (idx >= 0) {
      if (vals && idx < vals.length) return vals[idx];
      if (cm && typeof cm.getParameterValueByIndex === 'function') {
        return cm.getParameterValueByIndex(idx);
      }
    }
    if (!desc) return 0;
    if (typeof cm.getParameterValueByIndex === 'function') {
      return cm.getParameterValueByIndex(desc.index);
    }
    return vals ? vals[desc.index] : 0;
  }

  _writeFast(cm, vals, idx, desc, lo, hi, val) {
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
    if (typeof cm.setParameterValueByIndex === 'function') {
      cm.setParameterValueByIndex(desc.index, clamped);
    } else if (typeof cm.setParameterValueById === 'function') {
      cm.setParameterValueById(desc.id, clamped);
    }
    return clamped;
  }

  _read(cm, id) {
    const desc = this.p && this.p.get(id);
    if (!desc) return 0;
    const vals = cm && cm._model && cm._model.parameters && cm._model.parameters.values;
    if (vals && typeof desc.index === 'number' && desc.index >= 0 && desc.index < vals.length) {
      return vals[desc.index];
    }
    if (typeof cm.getParameterValueByIndex === 'function') {
      return cm.getParameterValueByIndex(desc.index);
    }
    return vals ? vals[desc.index] : 0;
  }

  _write(cm, id, val) {
    const desc = this.p && this.p.get(id);
    if (!desc || !Number.isFinite(val)) return;
    const clamped = clamp(val, desc.min, desc.max);
    const vals = cm && cm._model && cm._model.parameters && cm._model.parameters.values;
    if (vals && typeof desc.index === 'number' && desc.index >= 0 && desc.index < vals.length) {
      vals[desc.index] = clamped;
      return;
    }
    if (typeof cm.setParameterValueByIndex === 'function') {
      cm.setParameterValueByIndex(desc.index, clamped);
    } else if (typeof cm.setParameterValueById === 'function') {
      cm.setParameterValueById(desc.id, clamped);
    }
  }

  _add(cm, id, delta) {
    const desc = this.p && this.p.get(id);
    if (!desc || !Number.isFinite(delta)) return;
    const cur = this._read(cm, id);
    this._write(cm, id, softRail(cur + delta, 0.90, 0.995));
  }

  /**
   *Stage A (Pre-Physics Skeletal Demo Impulses):
   * Applies repeatable skeletal turn (`turn_whip`) or hop (`bounce_drop`) maneuvers BEFORE
   * both native `im.physics` and `MeguminPhysicsEngine.stepPostPhysics`, guaranteeing 100%
   * apples-to-apples comparison between P-0 Native and P-1 / P-2 / P-3!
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
      // Brisk look-one-way -> sweep-other-way -> crisp stop at center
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
        const c = Math.cos(Math.PI * p); // +1 -> -1 fast sweep!
        yaw = 19.5 * dir * c;
        bodyYaw = 6.2 * dir * c;
        roll = 8.5 * dir * c;
      } else if (u < 0.86) {
        const p = (u - 0.62) / 0.24;
        const c = -0.5 * (1 + Math.cos(Math.PI * p)); // -1 -> 0 crisp stop!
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
      // Light tiptoe lift -> brisk landing drop -> soft knee cushion recovery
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
        const c = Math.cos(Math.PI * p); // +1 -> -1 landing compression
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
      // Feed identical manual gust into native CubismPhysics when P-0 is selected for fair A/B contrast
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
    // Fast-rising, billowing natural gust with secondary eddy ripple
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
    // Lower-frequency natural breeze carrier inside pendulum passband (organic long waves + subtle eddies)
    const carrier =
      0.58 * Math.sin(0.76 * tau + 0.35) +
      0.28 * Math.sin(0.76 * PHI * tau + 1.05) +
      0.14 * Math.sin(0.76 * SQRT5 * tau + 2.15);

    // Intermittent gust envelope: starts in an active gentle breeze at t=0, with calm lulls & natural swells
    const slowA = 0.5 + 0.5 * Math.sin(TWO_PI * r * 0.42 * tau + 0.65);
    const slowB = 0.5 + 0.5 * Math.sin(TWO_PI * r * 0.26 * SQRT3 * tau + 0.95);
    const gustPulse = Math.pow(0.22 + 0.78 * slowA * (0.38 + 0.62 * slowB), 1.45);

    // Directional breeze bias + eddy turbulence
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
   * Stage B (Post-Kinematics 12-DOF Solver):
   * Runs inside `beforeModelUpdate` AFTER motion transitions, gaze tracking, talking-head rhythm,
   * and post-speech sigh modulators so ALL real head/body/stage motions excite hair, hat & clothing.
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
      this._lastMode = 'empty';
      return;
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
    const vals = cm && cm._model && cm._model.parameters && cm._model.parameters.values;

    // P-0 Native mode: leave stock `.physics3.json` untouched and zero unwired `PARAM_HAT_FRONT_SHAKE`
    if (!preset.useCustomSolver) {
      if (!this.activeDemo && im && im.physics && typeof im.physics.getOption === 'function') {
        const opt = im.physics.getOption();
        if (opt && opt.wind) opt.wind.x = 0;
      }
      const nIdx = this._nativeIdx;
      const nDescs = this._nativeDescs;
      this._writeFast(cm, vals, nIdx[0], nDescs[0], this._nativeMin[0], this._nativeMax[0], 0);
      this._nativeOut[0] = 0;
      this._nativeOut[1] = this._readFast(cm, vals, nIdx[1], nDescs[1]);
      this._nativeOut[2] = this._readFast(cm, vals, nIdx[2], nDescs[2]);
      this._nativeOut[3] = this._readFast(cm, vals, nIdx[3], nDescs[3]);
      this._nativeOut[4] = this._readFast(cm, vals, nIdx[4], nDescs[4]);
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
    const angleX = this._readFast(cm, vals, inIdx[IN_ANGLE_X], inDescs[IN_ANGLE_X]);
    const angleY = this._readFast(cm, vals, inIdx[IN_ANGLE_Y], inDescs[IN_ANGLE_Y]);
    const angleZ = this._readFast(cm, vals, inIdx[IN_ANGLE_Z], inDescs[IN_ANGLE_Z]);
    const bodyX = this._readFast(cm, vals, inIdx[IN_BODY_ANGLE_X], inDescs[IN_BODY_ANGLE_X]);
    const bodyY = this._readFast(cm, vals, inIdx[IN_BODY_ANGLE_Y], inDescs[IN_BODY_ANGLE_Y]);
    const bodyZ = this._readFast(cm, vals, inIdx[IN_BODY_ANGLE_Z], inDescs[IN_BODY_ANGLE_Z]);
    const breath = this._readFast(cm, vals, inIdx[IN_BREATH], inDescs[IN_BREATH]);
    const stretch = this._readFast(cm, vals, inIdx[IN_STRETCH], inDescs[IN_STRETCH]);
    const shoulderY = this._readFast(cm, vals, inIdx[IN_SHOLDER_POSITION], inDescs[IN_SHOLDER_POSITION]);
    const posX = this._readFast(cm, vals, inIdx[IN_POSITION_X], inDescs[IN_POSITION_X]);
    const posY = this._readFast(cm, vals, inIdx[IN_POSITION_Y], inDescs[IN_POSITION_Y]);
    const rotZ = this._readFast(cm, vals, inIdx[IN_ROTATION_Z], inDescs[IN_ROTATION_Z]);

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
    // Hat crown sits higher on lever arm (Y = 1350..1920), experiencing stronger roll arc
    const uCrownX =
      uTorsoX +
      0.78 * (angleX / 30) +
      0.72 * (angleZ / 30) -
      0.14 * (angleY / 30);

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

    const anchors = this.anchors;
    anchors.headX.step(uHeadX, headTiltNorm, dt);
    anchors.crownX.step(uCrownX, headTiltNorm * 1.12, dt);
    anchors.collarX.step(uCollarX, torsoTiltNorm * 0.85 + headTiltNorm * 0.25, dt);
    anchors.torsoX.step(uTorsoX, torsoTiltNorm, dt);
    anchors.headY.step(uHeadY, 0, dt);
    anchors.torsoY.step(uTorsoY, 0, dt);

    const breathCentered = breath - 0.34;
    const gain = clamp(this.physicsGain, 0, 2.0);
    const inertiaMult = preset.inertiaScale * gain;
    const gravMult = preset.gravityScale * clamp(0.4 + 0.6 * gain, 0, 1.5);
    const chainMult = preset.chainScale;
    const centMult = preset.centrifugalScale * gain;
    const windGainFactor = clamp(0.35 + 0.65 * gain, 0, 1.6);
    const breathGainFactor = breathCentered * ambientGate * clamp(gain, 0, 1.4);

    // 3. Sub-stepped Semi-Implicit (Symplectic) Euler integration (<= 8.33ms per substep)
    const nSteps = Math.max(1, Math.min(12, Math.ceil(dt * 120)));
    const h = dt / nSteps;
    const qArr = this._q;
    const vArr = this._v;
    const parentIdxArr = this._parentIdx;
    const liftFromIdxArr = this._liftFromIdx;
    const axisYArr = this._bodyAxisY;
    const bodyAnchors = this._bodyAnchors;

    const tStart = this.t - dt;
    for (let s = 0; s < nSteps; s++) {
      const tSub = tStart + (s + 1) * h;
      for (let i = 0; i < BODY_COUNT; i++) {
        const spec = BODY_SPECS[i];
        const qCur = qArr[i];
        const vCur = vArr[i];
        const omega = TWO_PI * spec.freqHz * preset.freqScale;
        const zeta = clamp(spec.zeta * preset.zetaScale, 0.20, 0.96);

        const anchorKin = bodyAnchors[i];
        const isY = axisYArr[i] === 1;

        this._evalWind(tSub, spec.windDelay, preset, ambientGate);
        const windTarget = (isY ? this._windY : this._windX) * spec.windGain * windGainFactor;

        // D'Alembert inertial force: trailing behind anchor velocity & whipping on anchor deceleration
        const inertialTarget =
          -inertiaMult * (spec.velGain * anchorKin.vel + spec.accGain * anchorKin.acc);

        // Gravity plumb-line hang under head/torso tilt
        const gravTarget = isY ? 0 : gravMult * spec.gravGain * anchorKin.relTilt;

        // Subtle respiratory chest/hair coupling
        const breathTarget = spec.breathGain * breathGainFactor;

        // Multi-segment chain wave propagation (parent -> child phase delay & whip)
        let chainTarget = 0;
        const pIdx = parentIdxArr[i];
        if (pIdx >= 0) {
          chainTarget = chainMult * spec.parentCouple * (qArr[pIdx] - qCur + 0.045 * vArr[pIdx]);
        }

        // Centrifugal & aerodynamic flare lift on vertical fluff/billow axes when horizontal chains swing
        let liftTarget = 0;
        const lIdx = liftFromIdxArr[i];
        if (lIdx >= 0) {
          const speedNorm = Math.min(1.4, Math.abs(vArr[lIdx]) / Math.max(4.0, omega * 0.65));
          const dispNorm = Math.abs(qArr[lIdx]);
          liftTarget = centMult * spec.liftGain * (0.62 * speedNorm + 0.38 * dispNorm);
        }

        const qEq = inertialTarget + gravTarget + windTarget + breathTarget + chainTarget + liftTarget;
        const accel = omega * omega * (qEq - qCur) - 2 * zeta * omega * vCur;

        let vNext = vCur + accel * h;
        let qNext = qCur + vNext * h;

        // Soft inextensible strand/cloth tension boundary (prevents harsh hard-clamp kinks)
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

    // 4. Write solved 12-DOF secondary displacements into Cubism Core parameters (zero GC)
    const bIdx = this._bodyIdx;
    const bDescs = this._bodyDescs;
    const bMin = this._bodyMin;
    const bMax = this._bodyMax;
    const bModeAdd = this._bodyModeAdd;
    const lastOut = this._lastOut;

    for (let i = 0; i < BODY_COUNT; i++) {
      const spec = BODY_SPECS[i];
      const qOut = softRail(qArr[i], spec.maxAmp * 0.86, spec.maxAmp);
      const idx = bIdx[i];
      const desc = bDescs[i];
      if (bModeAdd[i] === 1) {
        const cur = this._readFast(cm, vals, idx, desc);
        const written = this._writeFast(
          cm,
          vals,
          idx,
          desc,
          bMin[i],
          bMax[i],
          softRail(cur + qOut, 0.90, 0.995),
        );
        lastOut[i] = written;
      } else {
        const written = this._writeFast(cm, vals, idx, desc, bMin[i], bMax[i], qOut);
        lastOut[i] = written;
      }
    }
    this._lastMode = 'custom';
  }
}
