/**
 * Megumin Live2D Motion Choreography, Micro-Motion & Post-Speech Transition Engine.
 *
 * Pure ES module with zero top-level browser globals (100% bare `jsc -m` safe).
 * Provides:
 *   1. Four selectable combo presets (`baseline`, `preset_a`, `preset_b`, `preset_c`)
 *      plus free mix-and-match tuning (`idleStyle`, `settleStyle`, `microAmp`, `breezeAmp`,
 *      `afterglowMs`, `transitionMs`).
 *   2. Pre-physics & post-physics procedural micro-motion choreographer tailored to
 *      `Megumin_School_Outfit` artist baselines (phase-locked 3.25s breathing, 3-harmonic
 *      irrational-frequency hair breeze, head-velocity hair inertia, native CubismPhysics
 *      wind excitation, physiological eye micro-saccades, and 4 canon Megumin idle actions).
 *   3. Parameter-role classifier separating realtime lip-sync/blink bypass, discrete binary
 *      hand/eye mesh switches (80ms midpoint handoff, zero ghost hands), facial mood curves,
 *      head-lead joints, and body joints for Quintic S-curve & Critically-Damped Spring transitions.
 */

const PHI = 1.61803398875;
const OMEGA_BREATH = (2 * Math.PI) / 3.25; // Matches 00_Wait_01 exact 3.25s respiratory period
const OMEGA_SWAY1 = 0.41;
const OMEGA_SWAY2 = OMEGA_SWAY1 * PHI;

export const EYE_BLINK_PARAM_IDS = new Set(['PARAM_EYE_L_OPEN', 'PARAM_EYE_R_OPEN']);

// Realtime jaw/lip articulation bypasses slow pose damping so lip-sync stays 0ms crisp.
// PARAM_MOUTH_FORM_01 stays in 'face' so silent emotional mouth corners morph smoothly,
// while active speech overrides it in _applyLipSync at the end of beforeModelUpdate.
export const LIPSYNC_DIRECT_PARAM_IDS = new Set([
  'PARAM_MOUTH_OPEN_Y',
  'PARAM_MOUTH_SCALE',
  'PARAM_MOUTH_SCALE_Y',
  'PARAM_MOUTH_POS_Y',
]);

export const AUTO_BLINK_SUPPRESSED_MOTIONS = Object.freeze(
  new Set(['00_Skill_02', '102_めぐみん']),
);

export const NATIVE_LIGHT_PRESERVED_MOTIONS = Object.freeze(
  new Set(['102_めぐみん']),
);

export const PHYSICS_OUTPUT_PARAM_IDS = new Set([
  'PARAM_ACCE_SHAKE',
  'PARAM_APRON_SHAKE',
  'PARAM_BAST_RIBBON_SHAKE',
  'PARAM_BAST_SHAKE',
  'PARAM_BUST_RIBBON_SHAKE',
  'PARAM_BUSTFRILL_SHAKE_01',
  'PARAM_BUSTFRILL_SHAKE_02',
  'PARAM_BUSTRIBBON_SHAKE',
  'PARAM_CLOAK_SHAKE_01',
  'PARAM_CLOAK_SHAKE_02',
  'PARAM_COLLAR_SHAKE',
  'PARAM_COLLAR_SHAKE_01',
  'PARAM_COLLAR_SHAKE_02',
  'PARAM_COSTUME_SHAKE',
  'PARAM_EAR_01_SHAKE',
  'PARAM_EAR_02_SHAKE',
  'PARAM_FEATHERACC_SHAKE_01',
  'PARAM_FEATHERACC_SHAKE_02',
  'PARAM_FRILL_SHAKE',
  'PARAM_HAIR_BACK_02',
  'PARAM_HAIRACCE_SHAKE_01',
  'PARAM_HAIRACCE_SHAKE_02',
  'PARAM_HAT_BACK_SHAKE',
  'PARAM_HAT_FRONT_SHAKE',
  'PARAM_HEADDRESS_SHAKE_01',
  'PARAM_HEADDRESS_SHAKE_02',
  'PARAM_HEADRIBBON_SHAKE',
  'PARAM_HEM_SHAKE',
  'PARAM_LOWER_BODY_FLUFFY',
  'PARAM_MANTLE_SHAKE_01',
  'PARAM_MANTLE_SHAKE_02',
  'PARAM_NECKRACE_SHAKE_01',
  'PARAM_NECKRACE_SHAKE_02',
  'PARAM_RIBBON_SHAKE',
  'PARAM_RING_SHAKE',
  'PARAM_ROBE_SHAKE_01',
  'PARAM_ROBE_SHAKE_02',
  'PARAM_SKIRT_SHAKE',
  'PARAM_SKIRT_SHAKE_01',
  'PARAM_SKIRT_SHAKE_02',
  'PARAM_SKIRT_SHAKE_03',
  'PARAM_SLEEVE_SHAKE',
  'PARAM_TIE_SHAKE',
  'PARAM_UPPER_BODY_FLUFFY',
  'PARAM_WAIST_SHAKE',
]);

const DISCRETE_SWITCH_PARAM_RE =
  /^(PARAM_HAND_[LR]_\d+|PARAM_EYE_0\d+|PARAM_EYE_WHITE_0\d+|PARAM_BROW_0\d+|PARAM_MOUTH_0\d+|PARAM_ARM_[LR]_ORDER|PARAM_CLOAK_CHANGE_[LR])$/;

const FACIAL_MOOD_PARAM_RE =
  /^(PARAM_BROW_|PARAM_CHEEK_|PARAM_EYE_FORM|PARAM_EYE_[LR]_SMILE|PARAM_EYE_SCALE|PARAM_EYE_BALL_|EYE_TWINKLE_|PARAM_MOUTH_FORM_01|PARAM_FACE_|PARAM_LIGHT|PARAM_SWEAT|PARAM_TEAR)/;

const HEAD_LEAD_PARAM_IDS = new Set(['PARAM_ANGLE_X', 'PARAM_ANGLE_Y', 'PARAM_ANGLE_Z']);

export const VALID_IDLE_STYLES = new Set(['none', 'breeze', 'lively', 'crimson']);
export const VALID_SETTLE_STYLES = new Set([
  'instant',
  'afterglow_crossfade',
  'two_stage_sigh',
  'spring_inertia',
]);

export const MOTION_TEMPLATES = Object.freeze({
  baseline: Object.freeze({
    id: 'baseline',
    title: '原版对照 (Baseline)',
    badge: '对照组',
    summary: '仅自动眨眼，00_Wait_01 播满 6.5s 即静止；语音结束 0ms 硬切归位。',
    idleStyle: 'none',
    settleStyle: 'instant',
    microAmp: 0.0,
    breezeAmp: 0.0,
    afterglowMs: 0,
    transitionMs: 0,
  }),
  preset_a: Object.freeze({
    id: 'preset_a',
    title: '模板 A · 静谧微风 + 余韵慢切',
    badge: '安静陪伴',
    summary: '持续轻柔呼吸 + 前侧后发丝与披风领结微风飘动；讲完保留余韵后慢速柔化归位。',
    idleStyle: 'breeze',
    settleStyle: 'afterglow_crossfade',
    microAmp: 0.75,
    breezeAmp: 0.90,
    afterglowMs: 850,
    transitionMs: 1300,
  }),
  preset_b: Object.freeze({
    id: 'preset_b',
    title: '模板 B · 灵动呼吸 + 两段式叹气退潮',
    badge: '⭐ 推荐',
    summary: '自然呼吸重心微移 + 转头发丝惯性 + 微视线；句末先留神态余温，再轻呼气松肩眨眼软着陆。',
    idleStyle: 'lively',
    settleStyle: 'two_stage_sigh',
    microAmp: 1.00,
    breezeAmp: 1.00,
    afterglowMs: 800,
    transitionMs: 1450,
  }),
  preset_c: Object.freeze({
    id: 'preset_c',
    title: '模板 C · 红魔鲜活小动作 + 全链路弹簧',
    badge: '高鲜活桌宠',
    summary: '含 4 种惠惠日常偶发小动作；思考吸气预备 + 句间与句末双级临界阻尼弹簧丝滑流转。',
    idleStyle: 'crimson',
    settleStyle: 'spring_inertia',
    microAmp: 1.15,
    breezeAmp: 1.20,
    afterglowMs: 850,
    transitionMs: 1600,
  }),
});

export const IDLE_MICRO_ACTIONS = Object.freeze([
  Object.freeze({
    id: 'M-1_proud_chin',
    label: '😤 小得意昂首',
    desc: '红魔首席暗爽微抬下巴、轻挺胸膛，眉眼带浅笑',
    weight: 0.30,
    tIn: 0.75,
    tHold: 1.10,
    tOut: 0.95,
    needsFreeGaze: false,
  }),
  Object.freeze({
    id: 'M-2_scholar_tilt',
    label: '🤔 思索歪头',
    desc: '好奇端详屏幕轻轻歪头，带动领结与披风物理摆动',
    weight: 0.30,
    tIn: 0.85,
    tHold: 1.25,
    tOut: 1.00,
    needsFreeGaze: false,
  }),
  Object.freeze({
    id: 'M-3_side_glance',
    label: '👀 促狭侧瞥',
    desc: '小恶魔般轻眨眼移开视线偷瞄半拍，再眨眼看回正面',
    weight: 0.25,
    tIn: 0.45,
    tHold: 1.35,
    tOut: 0.80,
    needsFreeGaze: true,
  }),
  Object.freeze({
    id: 'M-4_crimson_twinkle',
    label: '✨ 星瞳微闪',
    desc: '畅想爆裂魔法时瞳孔星芒轻闪，伴极克制暗红微晕脉冲',
    weight: 0.15,
    tIn: 0.55,
    tHold: 1.05,
    tOut: 0.90,
    needsFreeGaze: false,
  }),
]);

export const EMOTION_EBB_PROFILES = Object.freeze({
  angry: Object.freeze({
    holdScale: 1.18,
    transScale: 1.22,
    faceHoldWeight: 0.72,
    bodyPreRelax: 0.24,
    breathPeak: 0.30,
    shoulderDrop: -2.1,
    headNod: -1.5,
  }),
  excited: Object.freeze({
    holdScale: 1.22,
    transScale: 1.28,
    faceHoldWeight: 0.74,
    eyeGlowHoldWeight: 0.62,
    bodyPreRelax: 0.22,
    breathPeak: 0.33,
    shoulderDrop: -2.3,
    headNod: -1.7,
  }),
  surprised: Object.freeze({
    holdScale: 0.95,
    transScale: 1.05,
    faceHoldWeight: 0.62,
    bodyPreRelax: 0.26,
    breathPeak: 0.26,
    shoulderDrop: -1.7,
    headNod: -1.1,
  }),
  shy: Object.freeze({
    holdScale: 1.15,
    transScale: 1.18,
    faceHoldWeight: 0.76,
    bodyPreRelax: 0.20,
    breathPeak: 0.24,
    shoulderDrop: -1.5,
    headNod: -1.4,
  }),
  sad: Object.freeze({
    holdScale: 1.15,
    transScale: 1.20,
    faceHoldWeight: 0.70,
    bodyPreRelax: 0.18,
    breathPeak: 0.28,
    shoulderDrop: -1.9,
    headNod: -1.6,
  }),
  proud: Object.freeze({
    holdScale: 1.02,
    transScale: 1.05,
    faceHoldWeight: 0.66,
    bodyPreRelax: 0.20,
    breathPeak: 0.21,
    shoulderDrop: -1.3,
    headNod: -0.9,
  }),
  happy: Object.freeze({
    holdScale: 0.88,
    transScale: 0.92,
    faceHoldWeight: 0.62,
    bodyPreRelax: 0.22,
    breathPeak: 0.18,
    shoulderDrop: -1.0,
    headNod: -0.8,
  }),
});

export function clamp(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

export function lerp(a, b, t) {
  return a + (b - a) * t;
}

export function easeSmoothstep(u) {
  const t = clamp(u, 0, 1);
  return t * t * (3 - 2 * t);
}

export function easeQuintic(u) {
  const t = clamp(u, 0, 1);
  return t * t * t * (t * (t * 6 - 15) + 10);
}

export function evalEase(u, curve = 'quintic') {
  if (curve === 'linear') return clamp(u, 0, 1);
  if (curve === 'smoothstep') return easeSmoothstep(u);
  return easeQuintic(u);
}

/**
 * Unconditionally stable closed-form critically-damped spring step:
 *   x'' + 2 * omega * x' + omega^2 * x = 0
 */
export function stepCriticallyDampedSpring(x0, v0, omega, dt) {
  const exp = Math.exp(-omega * dt);
  const j = v0 + omega * x0;
  return {
    x: (x0 + j * dt) * exp,
    v: (v0 - j * omega * dt) * exp,
  };
}

export function classifyParameterRole(paramId) {
  if (EYE_BLINK_PARAM_IDS.has(paramId) || LIPSYNC_DIRECT_PARAM_IDS.has(paramId)) {
    return 'bypass';
  }
  if (PHYSICS_OUTPUT_PARAM_IDS.has(paramId)) {
    return 'physics';
  }
  if (DISCRETE_SWITCH_PARAM_RE.test(paramId)) {
    return 'discrete';
  }
  if (FACIAL_MOOD_PARAM_RE.test(paramId)) {
    return 'face';
  }
  if (HEAD_LEAD_PARAM_IDS.has(paramId)) {
    return 'head';
  }
  return 'body';
}

export class MeguminIdleChoreographer {
  constructor(paramMap) {
    this.p = paramMap;
    this.idleStyle = 'lively'; // 'none' | 'breeze' | 'lively' | 'crimson'
    this.microAmp = 1.0;
    this.breezeAmp = 1.0;
    this.t = 0;

    // Smooth non-conflict envelope gates
    this.gAmbient = 1.0;
    this.gIdle = 1.0;
    this.wTrack = 0.0;
    this.gQuiet = 1.0;

    // Physiological micro-saccades
    this.sacTimer = 2.0;
    this.sacTgtX = 0;
    this.sacTgtY = 0;
    this.sacX = 0;
    this.sacY = 0;

    // Periodic character micro-actions (crimson style + on-demand preview)
    this.actCooldown = 8.5;
    this.activeAct = null; // { spec, elapsed, dir, manual }
    this.lastActId = null;
    this.tiltDir = 1;

    this._sb = 0;
    this._bc = 0;
    this._ew = 1;
  }

  bindParamMap(paramMap) {
    if (paramMap) {
      this.p = paramMap;
    }
  }

  setConfig({ idleStyle, microAmp, breezeAmp } = {}) {
    if (typeof idleStyle === 'string' && VALID_IDLE_STYLES.has(idleStyle)) {
      this.idleStyle = idleStyle;
      if (idleStyle !== 'crimson' && this.activeAct && !this.activeAct.manual) {
        this.activeAct = null;
      }
    }
    if (Number.isFinite(Number(microAmp))) {
      this.microAmp = clamp(Number(microAmp), 0, 2.0);
    }
    if (Number.isFinite(Number(breezeAmp))) {
      this.breezeAmp = clamp(Number(breezeAmp), 0, 2.0);
    }
  }

  resetClockForWait01() {
    this.t = 0;
  }

  triggerMicroAction(actionId) {
    const spec = IDLE_MICRO_ACTIONS.find((a) => a.id === actionId) || IDLE_MICRO_ACTIONS[0];
    if (!spec) return null;
    this.tiltDir = this.tiltDir > 0 ? -1 : 1;
    this.lastActId = spec.id;
    this.activeAct = {
      spec,
      elapsed: 0,
      dir: this.tiltDir,
      manual: true,
    };
    this.actCooldown = 10.5 + Math.random() * 6.5;
    return spec;
  }

  getActiveMicroAction() {
    if (!this.activeAct) return null;
    const { spec, elapsed, manual } = this.activeAct;
    const total = spec.tIn + spec.tHold + spec.tOut;
    return {
      id: spec.id,
      label: spec.label,
      manual: Boolean(manual),
      progress: clamp(elapsed / Math.max(0.01, total), 0, 1),
    };
  }

  _read(cm, id) {
    const desc = this.p.get(id);
    if (!desc) return 0;
    if (typeof cm.getParameterValueByIndex === 'function') {
      return cm.getParameterValueByIndex(desc.index);
    }
    return cm._model.parameters.values[desc.index];
  }

  _write(cm, id, val) {
    const desc = this.p.get(id);
    if (!desc || !Number.isFinite(val)) return;
    const clamped = clamp(val, desc.min, desc.max);
    if (typeof cm.setParameterValueByIndex === 'function') {
      cm.setParameterValueByIndex(desc.index, clamped);
    } else {
      cm.setParameterValueById(desc.id, clamped);
    }
  }

  _add(cm, id, delta) {
    const desc = this.p.get(id);
    if (!desc || !Number.isFinite(delta) || delta === 0) return;
    const cur = this._read(cm, id);
    this._write(cm, id, cur + delta);
  }

  getAmbientGate() {
    return this.gAmbient;
  }

  _breathWave(t) {
    const ph = OMEGA_BREATH * t;
    return 0.5 * (1 - Math.cos(ph + 0.16 * Math.sin(ph)));
  }

  _evalActEnvelope() {
    if (!this.activeAct) return 0;
    const { spec, elapsed } = this.activeAct;
    if (elapsed < spec.tIn) return easeQuintic(elapsed / spec.tIn);
    if (elapsed < spec.tIn + spec.tHold) return 1.0;
    const rem = elapsed - spec.tIn - spec.tHold;
    if (rem < spec.tOut) return 1.0 - easeQuintic(rem / spec.tOut);
    return 0;
  }

  /**
   * Stage A (Pre-Physics): Runs inside `im.updateNaturalMovements` BEFORE `_applyGazeTracking`
   * and `im.physics.evaluate` so breathing, torso sway, and native wind excite garment pendulums.
   */
  applyPrePhysics(
    cm,
    im,
    dt,
    {
      isWaitMotion = true,
      motionFinished = false,
      pointerActivelyMoving = false,
      isSpeaking = false,
      hasOverlays = false,
      inTransitionHold = false,
    } = {},
  ) {
    const ambientTarget = isWaitMotion ? 1.0 : (motionFinished || inTransitionHold ? 0.68 : 0.32);
    this.gAmbient += (ambientTarget - this.gAmbient) * (1 - Math.exp(-dt / 0.42));

    const hasManualAct = Boolean(this.activeAct && this.activeAct.manual);
    if (this.idleStyle === 'none' && !hasManualAct) {
      return;
    }

    this.t += dt;
    const t = this.t;
    const isLivelyPlus = this.idleStyle === 'lively' || this.idleStyle === 'crimson';
    const isCrimson = this.idleStyle === 'crimson';
    const mAmp = this.idleStyle === 'none' ? 0 : this.microAmp;

    // 1. Smooth gates preventing conflict with active dramatic motions, gaze, and lip-sync
    const idleTarget = isWaitMotion && !inTransitionHold ? 1.0 : (motionFinished ? 0.35 : 0.0);
    this.gIdle += (idleTarget - this.gIdle) * (1 - Math.exp(-dt / 0.45));
    this.wTrack +=
      ((pointerActivelyMoving ? 1.0 : 0.0) - this.wTrack) *
      (1 - Math.exp(-dt / (pointerActivelyMoving ? 0.08 : 0.65)));
    const quietTarget = !isSpeaking && !hasOverlays && !inTransitionHold ? 1.0 : 0.0;
    this.gQuiet +=
      (quietTarget - this.gQuiet) *
      (1 - Math.exp(-dt / (quietTarget < this.gQuiet ? 0.15 : 0.60)));

    // 2. Phase-locked continuous breathing (C1-seamless across 00_Wait_01 6.50s boundary)
    const sb = this._breathWave(t);
    const bc = sb - 0.5;
    const ew = 0.78 + 0.22 * Math.sin(0.21 * t + 0.40);
    this._sb = sb;
    this._bc = bc;
    this._ew = ew;

    if (this.idleStyle !== 'none') {
      const breathAmpScale = clamp(0.45 + 0.55 * mAmp, 0, 1.35);
      const breathTarget = clamp((0.64 + 0.10 * Math.sin(0.27 * t)) * sb * breathAmpScale, 0, 0.88);
      const baseBreath = this._read(cm, 'PARAM_BREATH');
      this._write(cm, 'PARAM_BREATH', lerp(baseBreath, breathTarget, this.gAmbient));
    }

    // 4. Organic contrapposto head-body sway & breathing-coupled shoulder/wrist relaxation
    if (isLivelyPlus && this.gIdle > 0.002 && mAmp > 0.001) {
      const aSway = this.gIdle * mAmp * (1 - 0.50 * this.wTrack);
      const bLag = this._breathWave(Math.max(0, t - 0.22)) - 0.5;

      this._add(
        cm,
        'PARAM_BODY_ANGLE_X',
        aSway * (0.65 * Math.sin(OMEGA_SWAY1 * t) + 0.32 * Math.sin(OMEGA_SWAY2 * t + 1.10)),
      );
      this._add(
        cm,
        'PARAM_BODY_ANGLE_Y',
        aSway * (0.48 * bc + 0.26 * Math.sin(0.53 * t + 0.40)),
      );
      this._add(
        cm,
        'PARAM_BODY_ANGLE_Z',
        aSway * (0.48 * Math.sin(OMEGA_SWAY1 * t - 0.35) + 0.24 * Math.sin(OMEGA_SWAY2 * t + 0.75)),
      );

      this._add(
        cm,
        'PARAM_ANGLE_X',
        aSway * (1.42 * Math.sin(OMEGA_SWAY1 * t - 0.55) + 0.68 * Math.sin(OMEGA_SWAY2 * t + 0.55)),
      );
      this._add(
        cm,
        'PARAM_ANGLE_Y',
        aSway * (0.52 + 0.88 * bc + 0.56 * Math.sin(0.37 * t + 1.30)),
      );
      this._add(
        cm,
        'PARAM_ANGLE_Z',
        aSway * (-0.98 * Math.sin(OMEGA_SWAY1 * t - 0.75) + 0.68 * Math.sin(0.59 * t + 2.00)),
      );

      const g = this.gIdle * mAmp;
      this._add(cm, 'PARAM_STRETCH', g * 0.048 * bc);
      this._add(cm, 'PARAM_SHOLDER_POSITION', g * 0.88 * bc);
      this._add(cm, 'PARAM_SHOULDER_L_ROTATE', g * (-0.56 * bLag + 0.20 * Math.sin(OMEGA_SWAY1 * t)));
      this._add(cm, 'PARAM_SHOULDER_R_ROTATE', g * (0.66 * bLag - 0.25 * Math.sin(OMEGA_SWAY1 * t)));
      this._add(cm, 'PARAM_ARM_L_ROTATE', g * (-0.35 * bLag));
      this._add(cm, 'PARAM_ARM_R_ROTATE', g * (0.30 * bLag));
      this._add(cm, 'PARAM_HAND_L_ROTATE', g * (-0.90 * bLag + 0.35 * Math.sin(OMEGA_SWAY2 * t - 0.80)));
      this._add(cm, 'PARAM_HAND_R_ROTATE', g * (-1.00 * bLag - 0.35 * Math.sin(OMEGA_SWAY2 * t - 0.80)));
    }

    // 5. Character-accurate periodic or manual micro-behaviors (Pre-Physics posture deltas)
    if (isCrimson || hasManualAct) {
      this._stepMicroActionScheduler(dt, isCrimson);
      if (this.activeAct) {
        const gate = this.activeAct.manual
          ? 1.0
          : this.gIdle * this.gQuiet * clamp(0.5 + 0.5 * mAmp, 0.3, 1.45);
        const env = this._evalActEnvelope() * gate;
        if (env > 0.001) {
          const id = this.activeAct.spec.id;
          const s = this.activeAct.dir;
          const gFree = this.activeAct.manual ? 1.0 : 1 - this.wTrack;
          if (id === 'M-1_proud_chin') {
            this._add(cm, 'PARAM_ANGLE_Y', 5.2 * env);
            this._add(cm, 'PARAM_ANGLE_Z', 3.5 * env);
            this._add(cm, 'PARAM_ANGLE_X', 2.4 * env);
            this._add(cm, 'PARAM_BODY_ANGLE_Y', 1.8 * env);
            this._add(cm, 'PARAM_STRETCH', 0.16 * env);
            this._add(cm, 'PARAM_SHOLDER_POSITION', 1.8 * env);
          } else if (id === 'M-2_scholar_tilt') {
            this._add(cm, 'PARAM_ANGLE_Z', (s > 0 ? 7.5 : -6.5) * env);
            this._add(cm, 'PARAM_ANGLE_X', 3.2 * s * env);
            this._add(cm, 'PARAM_ANGLE_Y', 1.8 * env);
            this._add(cm, 'PARAM_BODY_ANGLE_Z', 1.4 * s * env);
          } else if (id === 'M-3_side_glance') {
            this._add(cm, 'PARAM_ANGLE_X', -2.2 * env * gFree);
            this._add(cm, 'PARAM_ANGLE_Z', -2.0 * env * gFree);
          } else if (id === 'M-4_crimson_twinkle') {
            this._add(cm, 'PARAM_ANGLE_Y', 2.2 * env);
            this._add(cm, 'PARAM_STRETCH', 0.08 * env);
          }
        }
      }
    }
  }

  _stepMicroActionScheduler(dt, allowAutoSchedule) {
    const gFree = 1 - this.wTrack;
    if (this.activeAct) {
      this.activeAct.elapsed += dt;
      const { spec } = this.activeAct;
      const total = spec.tIn + spec.tHold + spec.tOut;
      if (this.activeAct.elapsed >= total) {
        this.activeAct = null;
        this.actCooldown = 9.5 + Math.random() * 6.5;
      }
      return;
    }
    if (!allowAutoSchedule) return;
    if (this.gIdle < 0.82 || this.gQuiet < 0.82) return;
    this.actCooldown -= dt;
    if (this.actCooldown > 0) return;

    const candidates = IDLE_MICRO_ACTIONS.filter(
      (item) => item.id !== this.lastActId && (!item.needsFreeGaze || gFree > 0.65),
    );
    if (candidates.length === 0) return;
    const totalW = candidates.reduce((acc, c) => acc + c.weight, 0);
    let r = Math.random() * totalW;
    let chosen = candidates[0];
    for (const c of candidates) {
      r -= c.weight;
      if (r <= 0) {
        chosen = c;
        break;
      }
    }
    this.tiltDir = Math.random() < 0.65 ? 1 : -1;
    this.lastActId = chosen.id;
    this.activeAct = { spec: chosen, elapsed: 0, dir: this.tiltDir, manual: false };
  }

  /**
   * Stage B (Post-Physics): Runs inside `beforeModelUpdate` AFTER `overlaySlots`.
   * Drives physiological eye micro-saccades, calm brow breathing, and canon facial micro-expressions
   * (secondary hair, hat & clothing dynamics are solved by `MeguminPhysicsEngine`).
   */
  applyPostPhysics(cm, dt) {
    const hasManualAct = Boolean(this.activeAct && this.activeAct.manual);
    if (this.idleStyle === 'none' && !hasManualAct) {
      return;
    }

    const t = this.t;
    const isLivelyPlus = this.idleStyle === 'lively' || this.idleStyle === 'crimson';
    const isCrimson = this.idleStyle === 'crimson';
    const mAmp = this.idleStyle === 'none' ? 0 : this.microAmp;
    const bc = this._bc;

    // 1. Physiological eye micro-saccades & calm brow breathing
    const gFree = 1 - this.wTrack;
    if (isLivelyPlus && this.gIdle > 0.002 && mAmp > 0.001) {
      this.sacTimer -= dt;
      if (this.sacTimer <= 0) {
        this.sacTimer = 1.8 + Math.random() * 2.4;
        if (Math.random() < 0.72) {
          this.sacTgtX = (Math.random() * 2 - 1) * 0.048;
          this.sacTgtY = (Math.random() * 2 - 1) * 0.032;
        } else {
          this.sacTgtX = (Math.random() * 2 - 1) * 0.115;
          this.sacTgtY = -0.072 + Math.random() * 0.135;
        }
      }
      const aSac = 1 - Math.exp(-dt / 0.055);
      this.sacX += (this.sacTgtX - this.sacX) * aSac;
      this.sacY += (this.sacTgtY - this.sacY) * aSac;

      const eyeAmp = clamp(0.4 + 0.6 * mAmp, 0, 1.4);
      const wEye = this.gIdle * gFree * eyeAmp;
      if (wEye > 0.002) {
        this._add(cm, 'PARAM_EYE_BALL_X', wEye * (this.sacX + 0.012 * Math.sin(1.37 * t)));
        this._add(cm, 'PARAM_EYE_BALL_Y', wEye * (this.sacY + 0.010 * Math.sin(1.09 * t + 0.80)));
      }
      const dBrow = this.gIdle * this.gQuiet * eyeAmp * (0.025 * bc + 0.018 * this.sacY * gFree);
      this._add(cm, 'PARAM_BROW_L_Y', dBrow);
      this._add(cm, 'PARAM_BROW_R_Y', dBrow);
    }

    // 4. Character-accurate facial micro-expressions
    if ((isCrimson || hasManualAct) && this.activeAct) {
      const gate = this.activeAct.manual
        ? 1.0
        : this.gIdle * this.gQuiet * clamp(0.5 + 0.5 * mAmp, 0.3, 1.45);
      const env = this._evalActEnvelope() * gate;
      if (env > 0.001) {
        const { spec, elapsed, manual } = this.activeAct;
        const total = spec.tIn + spec.tHold + spec.tOut;
        const effFree = manual ? 1.0 : gFree;
        if (spec.id === 'M-1_proud_chin') {
          this._add(cm, 'PARAM_BROW_L_Y', 0.14 * env);
          this._add(cm, 'PARAM_BROW_R_Y', 0.14 * env);
          this._add(cm, 'PARAM_EYE_L_SMILE', 0.28 * env);
          this._add(cm, 'PARAM_EYE_R_SMILE', 0.28 * env);
        } else if (spec.id === 'M-2_scholar_tilt') {
          this._add(cm, 'PARAM_BROW_L_Y', 0.12 * env);
          this._add(cm, 'PARAM_BROW_R_Y', -0.05 * env);
          this._add(cm, 'PARAM_EYE_FORM', 0.25 * env);
        } else if (spec.id === 'M-3_side_glance') {
          const eg = env * effFree;
          this._add(cm, 'PARAM_EYE_BALL_X', -0.34 * eg);
          this._add(cm, 'PARAM_EYE_BALL_Y', -0.10 * eg);
          const blinkPulse = (tau0) =>
            elapsed >= tau0 && elapsed <= tau0 + 0.16
              ? Math.pow(Math.sin((Math.PI * (elapsed - tau0)) / 0.16), 2)
              : 0;
          const b = Math.max(blinkPulse(0.08), blinkPulse(1.80)) * eg;
          if (b > 0.001) {
            this._write(cm, 'PARAM_EYE_L_OPEN', this._read(cm, 'PARAM_EYE_L_OPEN') * (1 - 0.96 * b));
            this._write(cm, 'PARAM_EYE_R_OPEN', this._read(cm, 'PARAM_EYE_R_OPEN') * (1 - 0.96 * b));
          }
        } else if (spec.id === 'M-4_crimson_twinkle') {
          const ripple = 0.82 + 0.18 * Math.sin(9.5 * elapsed);
          const glowDome = Math.pow(Math.sin(Math.PI * clamp(elapsed / total, 0, 1)), 2);
          this._add(cm, 'EYE_TWINKLE_01', 0.95 * env * ripple);
          this._add(cm, 'PARAM_LIGHT', 7.5 * env * glowDome);
          this._add(cm, 'PARAM_EYE_FORM', -0.22 * env);
          this._add(cm, 'PARAM_BROW_L_Y', 0.10 * env);
          this._add(cm, 'PARAM_BROW_R_Y', 0.10 * env);
        }
      }
    }
  }
}
