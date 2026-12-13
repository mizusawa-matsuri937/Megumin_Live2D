/**
 * Megumin Live2D Decoupled Choreography Director Engine.
 *
 * Pure standard ES module with zero top-level browser DOM global references
 * (100% compatible with bare macOS JavaScriptCore `jsc -m`).
 *
 * Responsibilities:
 *   1. Normalize 4-key / 6-key segment semantics (`emotion`, `intensity`, `flavor`, `lang`).
 *   2. Resolve weighted body-motion & facial-expression pools from `directorPools` and
 *      cross-dimensional `flavorRecipes` with built-in `DEFAULT_DIRECTOR_CONFIG` fallback.
 *   3. Support runtime random sampling (`setSeed(null)`) and reproducible Mulberry32 PRNG
 *      (`setSeed(seed)`) with `N=3` tail-shrinking anti-repeat cooldown.
 *   4. Manage multi-segment `Body-Hold & Face-First` cadence, discrete/climax cross-emotion
 *      release (`00_Anger_02`, `00_Cry_01`, `00_Skill_01`, `00_Skill_02`, `00_Excite_01`,
 *      `00_Anger_03`, `00_Surprise_01`), anti-smile anger guard, canonical tiered red-eye
 *      gating (max 2 per turn), and `exprOnly` posture-lock fallback.
 */

export const VALID_EMOTIONS = new Set([
  'neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited',
]);

export const VALID_INTENSITIES = new Set(['low', 'mid', 'high']);

export const VALID_FLAVORS = new Set([
  'default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle',
  'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant', 'exhausted',
]);

export const SMILE_EXPRESSION_IDS = new Set([
  '20_Expression_Smile_01',
  '20_Expression_Puzzle_02',
]);

export const EXHAUSTED_FORBIDDEN_OVERLAYS = new Set([
  '20_Expression_Serious_01',
  '20_Expression_Anger_01',
]);

const FORCE_SWITCH_FLAVORS = new Set(['chant', 'fierce', 'sulk', 'exhausted']);
const MILD_HOLD_FAMILY = new Set(['neutral', 'happy', 'shy']);
const PROTECTED_DISCRETE_MOTIONS = new Set(['00_Anger_02', '00_Cry_01']);
const CLIMAX_RELEASE_MOTIONS = new Set([
  '00_Skill_01',
  '00_Skill_02',
  '00_Excite_01',
  '00_Anger_03',
  '00_Surprise_01',
]);

export const STANDARD_19_MOTION_NAMES = Object.freeze([
  '00_Anger_01',
  '00_Anger_02',
  '00_Anger_03',
  '00_Appeal_01',
  '00_Cry_01',
  '00_Doubt_01',
  '00_Excite_01',
  '00_Happy_01',
  '00_Happy_02',
  '00_Pride_01',
  '00_Puzzle_01',
  '00_Sad_01',
  '00_Serious_01',
  '00_Shame_01',
  '00_Skill_01',
  '00_Skill_02',
  '00_Surprise_01',
  '00_Upset_01',
  '00_Wait_01',
]);

const EXCLUSIVE_MOTION_NAMES = new Set(['00_Excite_02', '102_めぐみん']);

function mixExclusiveMotion(baseCandidates, motionName, targetWeight) {
  const list = Array.isArray(baseCandidates) ? baseCandidates : [];
  const w = clampNum(Number(targetWeight) || 0, 0, 0.95);
  if (w <= 0 || list.some((c) => c && c.name === motionName)) {
    return list;
  }
  const scale = 1 - w;
  const out = [{ name: motionName, weight: w }];
  for (let i = 0; i < list.length; i += 1) {
    const item = list[i];
    if (!item) continue;
    out.push({
      name: item.name,
      weight: Number((Math.max(0, Number(item.weight) || 0) * scale).toFixed(4)),
    });
  }
  return out;
}

export const DEFAULT_DIRECTOR_CONFIG = Object.freeze({
  neutral: {
    label: '平静待机',
    motion: '00_Wait_01',
    expression: null,
    eyeGlow: false,
    exprOnly: null,
  },
  happy: {
    label: '开心微笑',
    motion: '00_Happy_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Smile_01',
  },
  proud: {
    label: '得意自豪',
    motion: '00_Pride_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Smile_01',
  },
  angry: {
    label: '生气炸毛',
    motion: '00_Anger_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Anger_01',
  },
  sad: {
    label: '失落委屈',
    motion: '00_Sad_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Sad_01',
  },
  shy: {
    label: '害羞脸红',
    motion: '00_Shame_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Shame_01',
  },
  surprised: {
    label: '惊讶慌张',
    motion: '00_Surprise_01',
    expression: null,
    eyeGlow: false,
    exprOnly: '20_Expression_Upset_01',
  },
  excited: {
    label: '中二高燃',
    motion: '00_Excite_01',
    expression: null,
    eyeGlow: true,
    exprOnly: '20_Expression_Smile_01',
  },
  directorVersion: 2,
  redEyeRule: {
    overlay: '20_Expression_Eye_01',
    maxPerTurn: 2,
    paramLightSafeMax: 30.0,
    forbidExpressionsOnAnger: [
      '20_Expression_Smile_01',
      '20_Expression_Puzzle_02',
    ],
  },
  motionConstraints: {
    '00_Anger_02': {
      discreteEyeMesh: 'PARAM_EYE_02',
      discreteMouthMesh: 'PARAM_MOUTH_02',
      preserveTear: true,
      preferNativeFace: true,
    },
    '00_Cry_01': {
      preserveTear: true,
      preferNativeFace: true,
    },
    '00_Skill_01': {
      builtInParamLightPeak: 30.0,
      paramLightSafeMax: 30.0,
    },
    '00_Skill_02': {
      preserveClosedEyes: true,
      forbidEyeGlow: true,
      forbidExpressions: [
        '20_Expression_Serious_01',
        '20_Expression_Anger_01',
      ],
    },
  },
  flavorRecipes: {
    bluff: {
      desc: '挺胸摆谱却心虚冒冷汗或脸红死撑',
      allowedEmotions: ['neutral', 'happy', 'proud', 'sad', 'shy', 'surprised', 'excited'],
      motions: [
        { name: '00_Pride_01', weight: 0.55 },
        { name: '00_Appeal_01', weight: 0.30 },
        { name: '00_Upset_01', weight: 0.15 },
      ],
      expressions: [
        { name: '20_Expression_Upset_01', weight: 0.62 },
        { name: '20_Expression_Shame_01', weight: 0.38 },
      ],
      exprWeightRange: [0.82, 0.96],
      eyeGlowRange: [0.0, 0.0],
      forceBodySwitch: false,
    },
    wry: {
      desc: '无奈歪头或待机苦笑',
      motions: [
        { name: '00_Wait_01', weight: 0.55 },
        { name: '00_Puzzle_01', weight: 0.30 },
        { name: '00_Sad_01', weight: 0.15 },
      ],
      expressions: [
        { name: '20_Expression_Puzzle_02', weight: 1.0 },
      ],
      exprWeightRange: [0.72, 0.92],
      eyeGlowRange: [0.0, 0.0],
      microActions: [
        { id: 'M-2_scholar_tilt', weight: 0.65 },
        { id: 'M-3_side_glance', weight: 0.35 },
      ],
      forceBodySwitch: false,
    },
    fierce: {
      desc: '触及底线的冷厉红瞳威慑（严禁配笑脸）',
      allowedEmotions: ['angry'],
      motions: [
        { name: '00_Serious_01', weight: 0.42 },
        { name: '00_Anger_03', weight: 0.33 },
        { name: '00_Anger_01', weight: 0.25 },
      ],
      expressions: [
        { name: '20_Expression_Serious_01', weight: 0.55 },
        { name: '20_Expression_Anger_01', weight: 0.45 },
      ],
      exprWeightRange: [0.90, 1.0],
      eyeGlowRange: [0.88, 1.0],
      forceBodySwitch: true,
    },
    sulk: {
      desc: '气鼓鼓含泪憋屈抗议',
      allowedEmotions: ['angry', 'sad', 'shy'],
      motions: [
        { name: '00_Anger_02', weight: 0.82 },
        { name: '00_Cry_01', weight: 0.18 },
      ],
      expressions: [
        { name: null, weight: 1.0 },
      ],
      exprOnlyFallbackExpression: '20_Expression_Anger_01',
      exprWeightRange: [0.0, 0.0],
      eyeGlowRange: [0.0, 0.0],
      forceBodySwitch: true,
    },
    chant: {
      desc: '爆裂魔法蓄力咏唱与红魔共鸣',
      allowedEmotions: ['excited', 'proud'],
      motions: [
        { name: '00_Skill_01', weight: 0.72 },
        { name: '00_Excite_01', weight: 0.28 },
      ],
      expressions: [
        { name: '20_Expression_Serious_01', weight: 0.65 },
        { name: null, weight: 0.35 },
      ],
      exprWeightRange: [0.80, 0.95],
      eyeGlowByEmotion: {
        excited: [1.0, 1.0],
        proud: [0.48, 0.60],
      },
      forceBodySwitch: true,
    },
    exhausted: {
      desc: '爆裂魔法咏唱后空蓝瘫软虚脱、闭眼垂肩求背或饿肚子犯困',
      allowedEmotions: ['neutral', 'sad', 'shy', 'happy', 'proud'],
      motions: [
        { name: '00_Skill_02', weight: 0.82 },
        { name: '00_Sad_01', weight: 0.18 },
      ],
      expressions: [
        { name: null, weight: 0.55 },
        { name: '20_Expression_Sad_01', weight: 0.20 },
        { name: '20_Expression_Shame_01', weight: 0.15 },
        { name: '20_Expression_Puzzle_02', weight: 0.10 },
      ],
      exprOnlyFallbackExpression: '20_Expression_Sad_01',
      exprWeightRange: [0.62, 0.82],
      eyeGlowRange: [0.0, 0.0],
      forceBodySwitch: true,
    },
    doubt: {
      desc: '半眯眼怀疑审视',
      motions: [
        { name: '00_Doubt_01', weight: 0.72 },
        { name: '00_Serious_01', weight: 0.28 },
      ],
      expressions: [
        { name: '20_Expression_Puzzle_01', weight: 0.55 },
        { name: '20_Expression_Serious_01', weight: 0.45 },
      ],
      exprWeightRange: [0.78, 0.95],
      eyeGlowRange: [0.0, 0.0],
      forceBodySwitch: false,
    },
    puzzle: {
      desc: '歪头困惑不解',
      motions: [
        { name: '00_Puzzle_01', weight: 0.78 },
        { name: '00_Wait_01', weight: 0.22 },
      ],
      expressions: [
        { name: '20_Expression_Puzzle_01', weight: 0.75 },
        { name: '20_Expression_Puzzle_02', weight: 0.25 },
      ],
      exprWeightRange: [0.75, 0.94],
      eyeGlowRange: [0.0, 0.0],
      microActions: [
        { id: 'M-2_scholar_tilt', weight: 1.0 },
      ],
      forceBodySwitch: false,
    },
    serious: {
      desc: '端庄正色推理或警告',
      motions: [
        { name: '00_Serious_01', weight: 0.74 },
        { name: '00_Doubt_01', weight: 0.26 },
      ],
      expressions: [
        { name: '20_Expression_Serious_01', weight: 1.0 },
      ],
      exprWeightRange: [0.82, 0.98],
      eyeGlowRange: [0.0, 0.0],
      forceBodySwitch: false,
    },
    flustered: {
      desc: '慌乱动摇或害羞开心手足无措',
      allowedEmotions: ['neutral', 'happy', 'proud', 'sad', 'shy', 'surprised', 'excited'],
      motionsByEmotion: {
        happy: [
          { name: '00_Happy_01', weight: 0.75 },
          { name: '00_Shame_01', weight: 0.25 },
        ],
        default: [
          { name: '00_Upset_01', weight: 0.56 },
          { name: '00_Shame_01', weight: 0.24 },
          { name: '00_Surprise_01', weight: 0.20 },
        ],
      },
      expressionsByEmotion: {
        happy: [
          { name: '20_Expression_Shame_01', weight: 1.0 },
        ],
        shy: [
          { name: '20_Expression_Shame_01', weight: 0.65 },
          { name: '20_Expression_Upset_01', weight: 0.35 },
        ],
        default: [
          { name: '20_Expression_Upset_01', weight: 0.75 },
          { name: '20_Expression_Shame_01', weight: 0.25 },
        ],
      },
      exprWeightRange: [0.82, 0.98],
      eyeGlowRange: [0.0, 0.0],
      forceBodySwitch: false,
    },
    smug: {
      desc: '红魔首席小恶魔式暗爽摆谱',
      allowedEmotions: ['neutral', 'happy', 'proud', 'sad', 'shy', 'surprised', 'excited'],
      motions: [
        { name: '00_Pride_01', weight: 0.48 },
        { name: '00_Appeal_01', weight: 0.37 },
        { name: '00_Happy_02', weight: 0.15 },
      ],
      expressions: [
        { name: '20_Expression_Smile_01', weight: 0.72 },
        { name: '20_Expression_Puzzle_02', weight: 0.28 },
      ],
      exprWeightRange: [0.80, 0.96],
      eyeGlowRange: [0.0, 0.0],
      microActions: [
        { id: 'M-1_proud_chin', weight: 0.70 },
        { id: 'M-3_side_glance', weight: 0.30 },
      ],
      forceBodySwitch: false,
    },
    gentle: {
      desc: '深夜柔声陪伴与直球暖意',
      motionsByEmotion: {
        neutral: [{ name: '00_Wait_01', weight: 1.0 }],
        happy: [
          { name: '00_Wait_01', weight: 0.55 },
          { name: '00_Happy_01', weight: 0.45 },
        ],
        sad: [
          { name: '00_Sad_01', weight: 0.65 },
          { name: '00_Wait_01', weight: 0.35 },
        ],
        shy: [
          { name: '00_Wait_01', weight: 0.50 },
          { name: '00_Shame_01', weight: 0.50 },
        ],
        default: [{ name: '00_Wait_01', weight: 1.0 }],
      },
      expressionsByEmotion: {
        neutral: [{ name: '20_Expression_Smile_01', weight: 0.65 }, { name: null, weight: 0.35 }],
        happy: [{ name: '20_Expression_Smile_01', weight: 0.80 }, { name: '20_Expression_Shame_01', weight: 0.20 }],
        sad: [{ name: '20_Expression_Sad_01', weight: 1.0 }],
        shy: [{ name: '20_Expression_Shame_01', weight: 1.0 }],
        default: [{ name: '20_Expression_Smile_01', weight: 1.0 }],
      },
      exprWeightRange: [0.62, 0.84],
      eyeGlowRange: [0.0, 0.0],
      microActions: [
        { id: 'M-2_scholar_tilt', weight: 0.55 },
        { id: 'M-3_side_glance', weight: 0.45 },
      ],
      forceBodySwitch: false,
    },
  },
  directorPools: {
    neutral: {
      low: {
        motions: [{ name: '00_Wait_01', weight: 1.0 }],
        expressions: [{ name: null, weight: 0.70 }, { name: '20_Expression_Smile_01', weight: 0.30 }],
        exprWeightRange: [0.60, 0.75],
        microActions: [{ id: 'M-2_scholar_tilt', weight: 0.50 }, { id: 'M-3_side_glance', weight: 0.50 }],
      },
      mid: {
        motions: [{ name: '00_Wait_01', weight: 0.60 }, { name: '00_Puzzle_01', weight: 0.20 }, { name: '00_Serious_01', weight: 0.20 }],
        expressions: [{ name: null, weight: 0.50 }, { name: '20_Expression_Serious_01', weight: 0.25 }, { name: '20_Expression_Puzzle_01', weight: 0.25 }],
        exprWeightRange: [0.85, 0.95],
      },
      high: {
        motions: [{ name: '00_Serious_01', weight: 0.65 }, { name: '00_Doubt_01', weight: 0.35 }],
        expressions: [{ name: '20_Expression_Serious_01', weight: 1.0 }],
        exprWeightRange: [1.0, 1.0],
      },
    },
    happy: {
      low: {
        motions: [{ name: '00_Wait_01', weight: 0.82 }, { name: '00_Happy_01', weight: 0.18 }],
        expressions: [{ name: '20_Expression_Smile_01', weight: 0.85 }, { name: '20_Expression_Shame_01', weight: 0.15 }],
        exprWeightRange: [0.64, 0.82],
        microActions: [{ id: 'M-1_proud_chin', weight: 0.45 }, { id: 'M-3_side_glance', weight: 0.55 }],
      },
      mid: {
        motions: [{ name: '00_Happy_01', weight: 0.58 }, { name: '00_Happy_02', weight: 0.42 }],
        expressions: [{ name: '20_Expression_Smile_01', weight: 0.82 }, { name: '20_Expression_Puzzle_02', weight: 0.18 }],
        exprWeightRange: [0.86, 0.98],
      },
      high: {
        motions: [{ name: '00_Happy_02', weight: 0.68 }, { name: '00_Appeal_01', weight: 0.32 }],
        expressions: [{ name: '20_Expression_Smile_01', weight: 1.0 }],
        exprWeightRange: [1.0, 1.0],
      },
    },
    proud: {
      low: {
        motions: [{ name: '00_Wait_01', weight: 0.80 }, { name: '00_Pride_01', weight: 0.20 }],
        expressions: [{ name: '20_Expression_Smile_01', weight: 0.75 }, { name: '20_Expression_Puzzle_02', weight: 0.25 }],
        exprWeightRange: [0.65, 0.84],
        microActions: [{ id: 'M-1_proud_chin', weight: 0.75 }, { id: 'M-3_side_glance', weight: 0.25 }],
      },
      mid: {
        motions: [{ name: '00_Pride_01', weight: 0.56 }, { name: '00_Appeal_01', weight: 0.44 }],
        expressions: [{ name: '20_Expression_Smile_01', weight: 0.78 }, { name: '20_Expression_Serious_01', weight: 0.22 }],
        exprWeightRange: [0.86, 0.98],
      },
      high: {
        motions: [{ name: '00_Appeal_01', weight: 0.52 }, { name: '00_Pride_01', weight: 0.48 }],
        expressions: [{ name: '20_Expression_Smile_01', weight: 1.0 }],
        exprWeightRange: [1.0, 1.0],
      },
    },
    angry: {
      low: {
        motions: [{ name: '00_Wait_01', weight: 0.72 }, { name: '00_Doubt_01', weight: 0.28 }],
        expressions: [{ name: '20_Expression_Anger_01', weight: 0.68 }, { name: '20_Expression_Serious_01', weight: 0.32 }],
        exprWeightRange: [0.65, 0.84],
      },
      mid: {
        motions: [{ name: '00_Anger_01', weight: 0.52 }, { name: '00_Serious_01', weight: 0.26 }, { name: '00_Anger_02', weight: 0.22 }],
        expressions: [{ name: '20_Expression_Anger_01', weight: 0.72 }, { name: '20_Expression_Serious_01', weight: 0.28 }],
        exprWeightRange: [0.86, 0.98],
      },
      high: {
        motions: [{ name: '00_Anger_03', weight: 0.58 }, { name: '00_Anger_01', weight: 0.42 }],
        expressions: [{ name: '20_Expression_Anger_01', weight: 1.0 }],
        exprWeightRange: [1.0, 1.0],
      },
    },
    sad: {
      low: {
        motions: [{ name: '00_Wait_01', weight: 0.78 }, { name: '00_Sad_01', weight: 0.22 }],
        expressions: [{ name: '20_Expression_Sad_01', weight: 0.78 }, { name: '20_Expression_Puzzle_02', weight: 0.22 }],
        exprWeightRange: [0.62, 0.82],
      },
      mid: {
        motions: [{ name: '00_Sad_01', weight: 0.74 }, { name: '00_Upset_01', weight: 0.26 }],
        expressions: [{ name: '20_Expression_Sad_01', weight: 0.82 }, { name: '20_Expression_Upset_01', weight: 0.18 }],
        exprWeightRange: [0.86, 0.98],
      },
      high: {
        motions: [{ name: '00_Cry_01', weight: 0.68 }, { name: '00_Sad_01', weight: 0.32 }],
        expressions: [{ name: '20_Expression_Sad_01', weight: 1.0 }],
        exprWeightRange: [1.0, 1.0],
      },
    },
    shy: {
      low: {
        motions: [{ name: '00_Wait_01', weight: 0.76 }, { name: '00_Shame_01', weight: 0.24 }],
        expressions: [{ name: '20_Expression_Shame_01', weight: 0.84 }, { name: '20_Expression_Puzzle_02', weight: 0.16 }],
        exprWeightRange: [0.64, 0.84],
        microActions: [{ id: 'M-3_side_glance', weight: 1.0 }],
      },
      mid: {
        motions: [{ name: '00_Shame_01', weight: 0.75 }, { name: '00_Upset_01', weight: 0.25 }],
        expressions: [{ name: '20_Expression_Shame_01', weight: 0.80 }, { name: '20_Expression_Upset_01', weight: 0.20 }],
        exprWeightRange: [0.86, 0.98],
      },
      high: {
        motions: [{ name: '00_Shame_01', weight: 0.58 }, { name: '00_Upset_01', weight: 0.42 }],
        expressions: [{ name: '20_Expression_Shame_01', weight: 0.70 }, { name: '20_Expression_Upset_01', weight: 0.30 }],
        exprWeightRange: [1.0, 1.0],
      },
    },
    surprised: {
      low: {
        motions: [{ name: '00_Puzzle_01', weight: 0.58 }, { name: '00_Wait_01', weight: 0.42 }],
        expressions: [{ name: '20_Expression_Puzzle_01', weight: 0.65 }, { name: '20_Expression_Upset_01', weight: 0.35 }],
        exprWeightRange: [0.66, 0.84],
        microActions: [{ id: 'M-2_scholar_tilt', weight: 1.0 }],
      },
      mid: {
        motions: [{ name: '00_Surprise_01', weight: 0.64 }, { name: '00_Upset_01', weight: 0.36 }],
        expressions: [{ name: '20_Expression_Upset_01', weight: 0.75 }, { name: '20_Expression_Puzzle_01', weight: 0.25 }],
        exprWeightRange: [0.86, 0.98],
      },
      high: {
        motions: [{ name: '00_Surprise_01', weight: 0.68 }, { name: '00_Upset_01', weight: 0.32 }],
        expressions: [{ name: '20_Expression_Upset_01', weight: 1.0 }],
        exprWeightRange: [1.0, 1.0],
      },
    },
    excited: {
      low: {
        motions: [{ name: '00_Wait_01', weight: 0.72 }, { name: '00_Appeal_01', weight: 0.28 }],
        expressions: [{ name: '20_Expression_Smile_01', weight: 0.70 }, { name: '20_Expression_Serious_01', weight: 0.30 }],
        exprWeightRange: [0.68, 0.84],
        eyeGlowRange: [0.46, 0.58],
        microActions: [{ id: 'M-4_crimson_twinkle', weight: 1.0 }],
      },
      mid: {
        motions: [{ name: '00_Excite_01', weight: 0.72 }, { name: '00_Appeal_01', weight: 0.28 }],
        expressions: [{ name: '20_Expression_Smile_01', weight: 0.65 }, { name: '20_Expression_Serious_01', weight: 0.35 }],
        exprWeightRange: [0.88, 1.0],
        eyeGlowRange: [0.92, 1.0],
      },
      high: {
        motions: [{ name: '00_Excite_01', weight: 0.58 }, { name: '00_Skill_01', weight: 0.42 }],
        expressions: [{ name: '20_Expression_Serious_01', weight: 0.55 }, { name: '20_Expression_Smile_01', weight: 0.45 }],
        exprWeightRange: [1.0, 1.0],
        eyeGlowRange: [1.0, 1.0],
      },
    },
  },
});

function clampNum(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

function isNonEmptyPlainObject(obj) {
  return Boolean(obj && typeof obj === 'object' && !Array.isArray(obj) && Object.keys(obj).length > 0);
}

function mergeWithDefaultConfig(map) {
  if (!map || typeof map !== 'object' || Array.isArray(map)) {
    return DEFAULT_DIRECTOR_CONFIG;
  }
  const merged = {
    ...DEFAULT_DIRECTOR_CONFIG,
    ...map,
  };
  if (!isNonEmptyPlainObject(map.directorPools)) {
    merged.directorPools = DEFAULT_DIRECTOR_CONFIG.directorPools;
  }
  if (!isNonEmptyPlainObject(map.flavorRecipes)) {
    merged.flavorRecipes = DEFAULT_DIRECTOR_CONFIG.flavorRecipes;
  }
  if (!isNonEmptyPlainObject(map.motionConstraints)) {
    merged.motionConstraints = DEFAULT_DIRECTOR_CONFIG.motionConstraints;
  }
  if (!isNonEmptyPlainObject(map.redEyeRule)) {
    merged.redEyeRule = DEFAULT_DIRECTOR_CONFIG.redEyeRule;
  }
  return merged;
}

export function normalizeEmotion(raw) {
  const k = typeof raw === 'string' ? raw.trim().toLowerCase() : '';
  return VALID_EMOTIONS.has(k) ? k : 'neutral';
}

export function normalizeFlavor(raw) {
  const k = typeof raw === 'string' ? raw.trim().toLowerCase() : '';
  return VALID_FLAVORS.has(k) ? k : 'default';
}

export function normalizeIntensity(raw, emotion = 'neutral', flavor = 'default') {
  const k = typeof raw === 'string' ? raw.trim().toLowerCase() : '';
  if (VALID_INTENSITIES.has(k)) return k;
  const emo = normalizeEmotion(emotion);
  const flv = normalizeFlavor(flavor);
  return emo === 'neutral' && flv === 'default' ? 'low' : 'mid';
}

export function resolveSegmentChoreography(seg = {}) {
  const s = seg && typeof seg === 'object' ? seg : {};
  const emotion = normalizeEmotion(s.emotion);
  const flavor = normalizeFlavor(s.flavor);
  const intensity = normalizeIntensity(s.intensity, emotion, flavor);
  const lang = typeof s.lang === 'string' && s.lang.trim().toLowerCase() === 'zh' ? 'zh' : 'ja';
  return {
    ja: typeof s.ja === 'string' ? s.ja : '',
    zh: typeof s.zh === 'string' ? s.zh : '',
    emotion,
    lang,
    intensity,
    flavor,
  };
}

export function createMulberry32(seedInt) {
  let a = seedInt >>> 0;
  function nextRand() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  nextRand.getState = () => a;
  nextRand.setState = (nextState) => {
    a = Number(nextState) >>> 0;
  };
  return nextRand;
}

export function hashSeedToUint32(seed) {
  if (typeof seed === 'number' && Number.isFinite(seed)) {
    return (Math.floor(seed) >>> 0) || 1;
  }
  const str = String(seed);
  let h = 0x811c9dc5;
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0) || 1;
}

export function weightedPick(items, rngFn = Math.random) {
  if (!Array.isArray(items) || items.length === 0) return null;
  if (items.length === 1) return items[0];
  let total = 0;
  for (const item of items) {
    total += Math.max(0, Number(item.weight) || 0);
  }
  if (total <= 0) return items[0];
  const draw = typeof rngFn === 'function' ? rngFn() : Math.random();
  let r = draw * total;
  for (const item of items) {
    const w = Math.max(0, Number(item.weight) || 0);
    if (w <= 0) continue;
    r -= w;
    if (r <= 0) return item;
  }
  return items[items.length - 1];
}

export function pickMotionWithAntiRepeat(candidates, recentMotions = [], rngFn = Math.random) {
  if (!Array.isArray(candidates) || candidates.length === 0) {
    return { name: '00_Wait_01', weight: 1.0 };
  }
  if (candidates.length === 1) return candidates[0];

  const recent = Array.isArray(recentMotions) ? recentMotions : [];
  const hasNonIdleCandidate = candidates.some(
    (c) => c && c.name !== '00_Wait_01' && Number(c.weight) > 0,
  );
  for (let k = recent.length; k >= 1; k -= 1) {
    const recentSet = new Set(recent.slice(-k));
    const fresh = candidates.filter(
      (c) => c.name === '00_Wait_01' || !recentSet.has(c.name),
    );
    if (
      fresh.length > 0 &&
      (k === 1 ||
        !hasNonIdleCandidate ||
        fresh.some((c) => c && c.name !== '00_Wait_01' && Number(c.weight) > 0))
    ) {
      return weightedPick(fresh, rngFn);
    }
  }
  return weightedPick(candidates, rngFn);
}

export function shouldHoldBodyAcrossSegments({
  segmentIndex = 0,
  prevMotion = null,
  prevEmotion = 'neutral',
  prevFlavor = 'default',
  emotion = 'neutral',
  intensity = 'mid',
  flavor = 'default',
  climaxReleaseMotions = null,
} = {}) {
  if (segmentIndex <= 0 || !prevMotion) return false;
  if (prevMotion === '00_Skill_02' && (flavor !== 'exhausted' || emotion !== prevEmotion)) {
    return false;
  }
  if (prevFlavor === 'exhausted' && flavor !== 'exhausted') {
    return false;
  }
  if (FORCE_SWITCH_FLAVORS.has(flavor)) {
    if (
      flavor === 'exhausted' &&
      prevMotion === '00_Skill_02' &&
      emotion === prevEmotion &&
      intensity === 'low'
    ) {
      return true;
    }
    return false;
  }
  if (
    PROTECTED_DISCRETE_MOTIONS.has(prevMotion) &&
    !(emotion === prevEmotion && (flavor === 'sulk' || intensity === 'low'))
  ) {
    return false;
  }
  const activeClimaxSet =
    climaxReleaseMotions && typeof climaxReleaseMotions.has === 'function'
      ? climaxReleaseMotions
      : CLIMAX_RELEASE_MOTIONS;
  if (
    (activeClimaxSet.has(prevMotion) || prevMotion === '00_Excite_02') &&
    emotion !== prevEmotion
  ) {
    return false;
  }
  if (intensity === 'low') return true;
  if (intensity === 'high') return false;
  if (emotion === prevEmotion) return true;
  if (
    MILD_HOLD_FAMILY.has(prevEmotion) &&
    MILD_HOLD_FAMILY.has(emotion) &&
    (flavor === 'default' || flavor === 'gentle' || flavor === 'wry')
  ) {
    return true;
  }
  return false;
}

export function resolveTieredExprWeightRange(intensity, rawRange) {
  if (intensity === 'high') return [1.0, 1.0];
  const tierLo = intensity === 'low' ? 0.60 : 0.85;
  const tierHi = intensity === 'low' ? 0.85 : 1.00;
  const r0 = Array.isArray(rawRange) && Number.isFinite(Number(rawRange[0])) ? Number(rawRange[0]) : tierLo;
  const r1 = Array.isArray(rawRange) && Number.isFinite(Number(rawRange[1])) ? Number(rawRange[1]) : tierHi;
  const lo = clampNum(r0, tierLo, tierHi);
  const hi = clampNum(Math.max(lo, r1), tierLo, tierHi);
  return [lo, hi];
}

export function resolveCanonicalEyeGlowRange(emotion, intensity, flavor) {
  if (flavor === 'exhausted') {
    return [0.0, 0.0];
  }
  if (emotion === 'excited') {
    if (intensity === 'low') return [0.46, 0.58];
    if (intensity === 'mid') return [0.92, 1.00];
    return [1.00, 1.00];
  }
  if (emotion === 'angry' && flavor === 'fierce') {
    return intensity === 'high' ? [1.00, 1.00] : [0.88, 1.00];
  }
  if (emotion === 'proud' && flavor === 'chant') {
    return [0.48, 0.60];
  }
  return [0.0, 0.0];
}

export class ChoreographyDirector {
  constructor({
    emotionMap = null,
    seed = null,
    antiRepeatWindow = 3,
    maxRedEyePerTurn = 2,
    availableMotions = null,
  } = {}) {
    this.antiRepeatWindow = Math.max(1, Number(antiRepeatWindow) || 3);
    this.maxRedEyePerTurn = Math.max(1, Number(maxRedEyePerTurn) || 2);
    this._config = DEFAULT_DIRECTOR_CONFIG;
    this._seedMode = 'random';
    this._seed = null;
    this._rng = () => Math.random();
    this._recentMotions = [];
    this._explicitAvailableMotions = null;
    this._hasExcite02 = false;
    this._hasEveningWink = false;
    this._climaxReleaseMotions = new Set(CLIMAX_RELEASE_MOTIONS);
    this.resetTurnState({ keepCooldown: false });
    if (emotionMap) this.setEmotionMap(emotionMap);
    if (availableMotions) this.setAvailableMotions(availableMotions);
    if (seed !== null && seed !== undefined) this.setSeed(seed);
  }

  setAvailableMotions(motionNames) {
    const collected = new Set();
    if (motionNames && typeof motionNames[Symbol.iterator] === 'function' && typeof motionNames !== 'string') {
      for (const item of motionNames) {
        const name =
          typeof item === 'string'
            ? item.trim()
            : item && typeof item.name === 'string'
              ? item.name.trim()
              : '';
        if (name) collected.add(name);
      }
    }
    this._explicitAvailableMotions = collected.size > 0 ? collected : null;
    this._hasExcite02 = Boolean(this._explicitAvailableMotions && this._explicitAvailableMotions.has('00_Excite_02'));
    this._hasEveningWink = Boolean(
      this._explicitAvailableMotions && this._explicitAvailableMotions.has('102_めぐみん'),
    );

    const climax = new Set(CLIMAX_RELEASE_MOTIONS);
    if (this._hasExcite02) climax.add('00_Excite_02');
    if (this._hasEveningWink) climax.add('102_めぐみん');
    this._climaxReleaseMotions = climax;

    // Prune any dangling exclusive motions no longer supported by the active carrier
    const isMotionStillValid = (m) => {
      if (!m) return false;
      if (m === '00_Excite_02') return this._hasExcite02;
      if (m === '102_めぐみん') return this._hasEveningWink;
      if (EXCLUSIVE_MOTION_NAMES.has(m)) {
        return Boolean(this._explicitAvailableMotions && this._explicitAvailableMotions.has(m));
      }
      return true;
    };
    if (this._recentMotions.length > 0) {
      this._recentMotions = this._recentMotions.filter(isMotionStillValid);
    }
    if (this._activeBodyMotion && !isMotionStillValid(this._activeBodyMotion)) {
      this._activeBodyMotion = null;
    }
    return this.getAvailableMotions();
  }

  getAvailableMotions() {
    if (this._explicitAvailableMotions) {
      return Array.from(this._explicitAvailableMotions);
    }
    return STANDARD_19_MOTION_NAMES.slice();
  }

  setEmotionMap(map) {
    if (map && typeof map === 'object' && !Array.isArray(map)) {
      this._config = mergeWithDefaultConfig(map);
      const maxRule = Number(map.redEyeRule && map.redEyeRule.maxPerTurn);
      if (Number.isFinite(maxRule) && maxRule >= 1) {
        this.maxRedEyePerTurn = Math.floor(maxRule);
      }
    }
    return this._config;
  }

  setSeed(seed) {
    if (seed === null || seed === undefined || seed === '') {
      this._seedMode = 'random';
      this._seed = null;
      this._rng = () => Math.random();
    } else {
      const u32 = hashSeedToUint32(seed);
      this._seedMode = 'seeded';
      this._seed = seed;
      this._rng = createMulberry32(u32);
      this.resetTurnState({ keepCooldown: false });
    }
    return { seedMode: this._seedMode, seed: this._seed };
  }

  resetTurnState({ keepCooldown = true } = {}) {
    if (!keepCooldown) {
      this._recentMotions = [];
    }
    this._activeBodyMotion = null;
    this._activeEmotion = 'neutral';
    this._activeIntensity = 'low';
    this._activeFlavor = 'default';
    this._activeEffectiveFlavor = 'default';
    this._activeExpression = null;
    this._exprWeight = 0;
    this._eyeGlow = false;
    this._eyeGlowWeight = 0;
    this._bodyHeld = false;
    this._turnRedEyeCount = 0;
    this._lastPlan = null;
  }

  _resolvePoolAndRecipe(emotion, intensity, flavor) {
    const pools =
      (this._config && isNonEmptyPlainObject(this._config.directorPools) && this._config.directorPools) ||
      DEFAULT_DIRECTOR_CONFIG.directorPools;
    const emoPool =
      pools[emotion] ||
      DEFAULT_DIRECTOR_CONFIG.directorPools[emotion] ||
      pools.neutral ||
      {};
    const tierPool = emoPool[intensity] || emoPool.mid || emoPool.low || {};
    const recipes =
      (this._config && isNonEmptyPlainObject(this._config.flavorRecipes) && this._config.flavorRecipes) ||
      DEFAULT_DIRECTOR_CONFIG.flavorRecipes;
    const rawRecipe = flavor !== 'default' ? recipes[flavor] : null;
    const recipeEligible = Boolean(
      rawRecipe &&
      (!Array.isArray(rawRecipe.allowedEmotions) || rawRecipe.allowedEmotions.includes(emotion)),
    );
    const recipe = recipeEligible ? rawRecipe : null;

    let motionCandidates =
      (recipe &&
        ((recipe.motionsByEmotion && (recipe.motionsByEmotion[emotion] || recipe.motionsByEmotion.default)) ||
          recipe.motions)) ||
      tierPool.motions ||
      [{ name: (this._config[emotion] && this._config[emotion].motion) || '00_Wait_01', weight: 1.0 }];

    // Dynamic carrier-specific exclusive motion unlocking (never mutates DEFAULT_DIRECTOR_CONFIG)
    if (this._hasExcite02 && !recipe) {
      if (emotion === 'excited' && intensity === 'mid') {
        motionCandidates = mixExclusiveMotion(motionCandidates, '00_Excite_02', 0.34);
      } else if (emotion === 'excited' && intensity === 'high') {
        motionCandidates = mixExclusiveMotion(motionCandidates, '00_Excite_02', 0.42);
      } else if (emotion === 'happy' && intensity === 'high') {
        motionCandidates = mixExclusiveMotion(motionCandidates, '00_Excite_02', 0.26);
      }
    }
    if (this._hasEveningWink) {
      if (!recipe && emotion === 'proud' && intensity === 'high') {
        motionCandidates = mixExclusiveMotion(motionCandidates, '102_めぐみん', 0.45);
      } else if (recipe && flavor === 'smug' && (emotion === 'proud' || emotion === 'excited')) {
        motionCandidates = mixExclusiveMotion(motionCandidates, '102_めぐみん', 0.36);
      }
    }

    let exprCandidates =
      (recipe &&
        ((recipe.expressionsByEmotion &&
          (recipe.expressionsByEmotion[emotion] || recipe.expressionsByEmotion.default)) ||
          recipe.expressions)) ||
      tierPool.expressions ||
      [{ name: (this._config[emotion] && this._config[emotion].exprOnly) || null, weight: 1.0 }];

    if (emotion === 'angry') {
      const filtered = exprCandidates.filter((c) => !SMILE_EXPRESSION_IDS.has(c.name));
      exprCandidates =
        filtered.length > 0
          ? filtered
          : (tierPool.expressions || [{ name: '20_Expression_Anger_01', weight: 1.0 }]).filter(
              (c) => !SMILE_EXPRESSION_IDS.has(c.name),
            );
      if (exprCandidates.length === 0) {
        exprCandidates = [{ name: '20_Expression_Anger_01', weight: 1.0 }];
      }
    }

    return {
      recipeId: recipe ? `recipe:${flavor}` : `pool:${emotion}:${intensity}`,
      effectiveFlavor: recipe ? flavor : 'default',
      motionCandidates,
      exprCandidates,
      rawExprRange: (recipe && recipe.exprWeightRange) || tierPool.exprWeightRange || null,
      microCandidates: (recipe && recipe.microActions) || tierPool.microActions || null,
      fallbackExpr:
        (recipe && recipe.exprOnlyFallbackExpression) ||
        (this._config[emotion] && this._config[emotion].exprOnly) ||
        (DEFAULT_DIRECTOR_CONFIG[emotion] && DEFAULT_DIRECTOR_CONFIG[emotion].exprOnly) ||
        null,
    };
  }

  resolveExprOnlyFallback(emotion, intensity = 'mid', flavor = 'default') {
    const emo = normalizeEmotion(emotion);
    const flv = normalizeFlavor(flavor);
    const inten = normalizeIntensity(intensity, emo, flv);
    const {
      effectiveFlavor,
      exprCandidates,
      rawExprRange,
      fallbackExpr,
    } = this._resolvePoolAndRecipe(emo, inten, flv);
    if (emo === 'neutral' && effectiveFlavor !== 'exhausted') {
      return { expression: null, exprWeight: 0 };
    }
    let expression = fallbackExpr || null;
    if (!expression && Array.isArray(exprCandidates)) {
      const firstNonNull = exprCandidates.find((c) => c && typeof c.name === 'string' && c.name);
      expression = firstNonNull ? firstNonNull.name : null;
    }
    if (effectiveFlavor === 'exhausted' && expression && EXHAUSTED_FORBIDDEN_OVERLAYS.has(expression)) {
      expression = '20_Expression_Sad_01';
    }
    if (emo === 'angry' && expression && SMILE_EXPRESSION_IDS.has(expression)) {
      expression = effectiveFlavor === 'exhausted' ? null : '20_Expression_Serious_01';
    }
    if (!expression) {
      return { expression: null, exprWeight: 0 };
    }
    const [wLo, wHi] = resolveTieredExprWeightRange(inten, rawExprRange);
    const exprWeight = Number(((wLo + wHi) / 2).toFixed(3));
    return { expression, exprWeight };
  }

  planSegment(
    rawSeg,
    { segmentIndex = 0, segmentCount = 1, exprOnly = false, commit = true } = {},
  ) {
    const savedRngState =
      !commit && this._rng && typeof this._rng.getState === 'function'
        ? this._rng.getState()
        : null;
    try {
      const { emotion, intensity, flavor } = resolveSegmentChoreography(rawSeg);
      const {
        recipeId,
        effectiveFlavor,
        motionCandidates,
        exprCandidates,
        rawExprRange,
        microCandidates,
        fallbackExpr,
      } = this._resolvePoolAndRecipe(emotion, intensity, flavor);

      const holdBody = exprOnly
        ? true
        : shouldHoldBodyAcrossSegments({
            segmentIndex,
            prevMotion: this._activeBodyMotion,
            prevEmotion: this._activeEmotion,
            prevFlavor: this._activeEffectiveFlavor,
            emotion,
            intensity,
            flavor: effectiveFlavor,
            climaxReleaseMotions: this._climaxReleaseMotions,
          });

      let chosenMotion = '00_Wait_01';
      if (!exprOnly) {
        if (holdBody && this._activeBodyMotion) {
          chosenMotion = this._activeBodyMotion;
        } else {
          const pickedM = pickMotionWithAntiRepeat(motionCandidates, this._recentMotions, this._rng);
          chosenMotion = (pickedM && pickedM.name) || '00_Wait_01';
        }
      }

      const constraints =
        (this._config && isNonEmptyPlainObject(this._config.motionConstraints) && this._config.motionConstraints) ||
        DEFAULT_DIRECTOR_CONFIG.motionConstraints;
      const mConstraint = constraints[chosenMotion] || null;
      const isExhaustedContext =
        effectiveFlavor === 'exhausted' ||
        chosenMotion === '00_Skill_02' ||
        Boolean(mConstraint && mConstraint.forbidEyeGlow);
      const forbiddenByConstraint = Array.isArray(mConstraint && mConstraint.forbidExpressions)
        ? new Set(mConstraint.forbidExpressions)
        : null;
      const isForbiddenOnExhausted = (name) =>
        Boolean(
          name &&
            (EXHAUSTED_FORBIDDEN_OVERLAYS.has(name) ||
              (forbiddenByConstraint && forbiddenByConstraint.has(name))),
        );
      const isAngryMotion =
        emotion === 'angry' ||
        chosenMotion === '00_Anger_01' ||
        chosenMotion === '00_Anger_02' ||
        chosenMotion === '00_Anger_03';

      let effExprPool = exprCandidates;
      if (isAngryMotion) {
        effExprPool = effExprPool.filter((c) => !SMILE_EXPRESSION_IDS.has(c.name));
      }
      if (isExhaustedContext) {
        effExprPool = effExprPool.filter((c) => !isForbiddenOnExhausted(c.name));
      }
      if (effExprPool.length === 0) {
        effExprPool = [
          {
            name: isExhaustedContext ? null : (isAngryMotion ? '20_Expression_Anger_01' : null),
            weight: 1.0,
          },
        ];
      }

      const pickedE = weightedPick(effExprPool, this._rng);
      let expression = pickedE ? pickedE.name : null;
      if (!exprOnly && mConstraint && mConstraint.preferNativeFace) {
        expression = null;
      } else if (exprOnly && !expression && (emotion !== 'neutral' || effectiveFlavor === 'exhausted')) {
        expression = fallbackExpr;
      }
      if (isExhaustedContext && isForbiddenOnExhausted(expression)) {
        expression = exprOnly && effectiveFlavor === 'exhausted' ? '20_Expression_Sad_01' : null;
      }
      if (isAngryMotion && expression && SMILE_EXPRESSION_IDS.has(expression)) {
        expression = isExhaustedContext ? null : '20_Expression_Serious_01';
      }

      let exprWeight = 0;
      if (expression) {
        const [wLo, wHi] = resolveTieredExprWeightRange(intensity, rawExprRange);
        exprWeight = Number((wLo + (wHi - wLo) * this._rng()).toFixed(3));
      }

      const [eyeLo, eyeHi] = isExhaustedContext
        ? [0.0, 0.0]
        : resolveCanonicalEyeGlowRange(emotion, intensity, effectiveFlavor);
      let eyeGlowWeight =
        eyeHi > 0 ? Number((eyeLo + (eyeHi - eyeLo) * this._rng()).toFixed(3)) : 0;
      if (isExhaustedContext) {
        eyeGlowWeight = 0;
      }
      const effectiveRedEyeCount = segmentIndex === 0 && !commit ? 0 : this._turnRedEyeCount;
      if (eyeGlowWeight > 0) {
        if (effectiveRedEyeCount >= this.maxRedEyePerTurn) {
          eyeGlowWeight = 0;
        } else if (commit) {
          this._turnRedEyeCount += 1;
        }
      }
      const eyeGlow = eyeGlowWeight > 0;

      let microAction = null;
      if (
        Array.isArray(microCandidates) &&
        microCandidates.length > 0 &&
        (chosenMotion === '00_Wait_01' || holdBody)
      ) {
        const pickedMicro = weightedPick(microCandidates, this._rng);
        microAction = pickedMicro ? pickedMicro.id : null;
      }

      const plan = {
        segmentIndex,
        segmentCount,
        emotion,
        intensity,
        flavor,
        recipeId,
        motion: chosenMotion,
        expression,
        exprWeight,
        eyeGlow,
        eyeGlowWeight,
        microAction,
        bodyHeld: Boolean(holdBody),
        exprOnly: Boolean(exprOnly),
        protectedDiscreteMotion: PROTECTED_DISCRETE_MOTIONS.has(chosenMotion),
      };

      if (commit) {
        if (!exprOnly && !holdBody && (chosenMotion !== '00_Wait_01' || this._recentMotions.length > 0)) {
          this._recentMotions.push(chosenMotion);
          if (this._recentMotions.length > this.antiRepeatWindow) {
            this._recentMotions.splice(0, this._recentMotions.length - this.antiRepeatWindow);
          }
        }
        this._activeBodyMotion = chosenMotion;
        this._activeEmotion = emotion;
        this._activeIntensity = intensity;
        this._activeFlavor = flavor;
        this._activeEffectiveFlavor = effectiveFlavor;
        this._activeExpression = expression;
        this._exprWeight = exprWeight;
        this._eyeGlow = eyeGlow;
        this._eyeGlowWeight = eyeGlowWeight;
        this._bodyHeld = Boolean(holdBody);
        this._lastPlan = plan;
      }
      return plan;
    } finally {
      if (
        savedRngState !== null &&
        this._rng &&
        typeof this._rng.setState === 'function'
      ) {
        this._rng.setState(savedRngState);
      }
    }
  }

  planTurn(rawSegments, { exprOnly = false, resetTurn = true } = {}) {
    const list = Array.isArray(rawSegments) ? rawSegments : [];
    if (resetTurn) {
      this.resetTurnState({ keepCooldown: true });
    }
    const count = list.length;
    return list.map((seg, idx) =>
      this.planSegment(seg, {
        segmentIndex: idx,
        segmentCount: count,
        exprOnly,
        commit: true,
      }),
    );
  }

  previewPlan(spec = {}, { exprOnly = false, commit = false } = {}) {
    const s = spec && typeof spec === 'object' ? spec : {};
    const idx =
      s.segmentIndex !== null &&
      s.segmentIndex !== undefined &&
      s.segmentIndex !== '' &&
      Number.isFinite(Number(s.segmentIndex))
        ? Number(s.segmentIndex)
        : 0;
    if (idx === 0 && commit) {
      this._turnRedEyeCount = 0;
    }
    return this.planSegment(s, {
      segmentIndex: idx,
      segmentCount: Math.max(1, idx + 1),
      exprOnly: Boolean(exprOnly || s.exprOnly),
      commit,
    });
  }

  buildNeutralSettlePlan({ prevEmotion = 'neutral', exprOnly = false, commit = true } = {}) {
    const plan = {
      segmentIndex: -1,
      segmentCount: 0,
      emotion: 'neutral',
      prevEmotion: normalizeEmotion(prevEmotion),
      intensity: 'low',
      flavor: 'default',
      recipeId: 'settle:neutral',
      motion: '00_Wait_01',
      expression: null,
      exprWeight: 0,
      eyeGlow: false,
      eyeGlowWeight: 0,
      microAction: null,
      bodyHeld: Boolean(exprOnly),
      exprOnly: Boolean(exprOnly),
      protectedDiscreteMotion: false,
    };
    if (commit) {
      this.resetTurnState({ keepCooldown: true });
      this._activeBodyMotion = '00_Wait_01';
      this._lastPlan = plan;
    }
    return plan;
  }

  getState() {
    return {
      seedMode: this._seedMode,
      seed: this._seed,
      antiRepeatWindow: this.antiRepeatWindow,
      recentMotions: this._recentMotions.slice(),
      activeBodyMotion: this._activeBodyMotion,
      activeEmotion: this._activeEmotion,
      activeIntensity: this._activeIntensity,
      activeFlavor: this._activeFlavor,
      activeExpression: this._activeExpression,
      exprWeight: this._exprWeight,
      eyeGlow: this._eyeGlow,
      eyeGlowWeight: this._eyeGlowWeight,
      bodyHeld: this._bodyHeld,
      turnRedEyeCount: this._turnRedEyeCount,
      availableMotions: this.getAvailableMotions(),
      lastPlan: this._lastPlan ? { ...this._lastPlan } : null,
    };
  }
}
