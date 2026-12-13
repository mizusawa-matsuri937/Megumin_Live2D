/**
 * Task 6 Read-Only Live2D Inspection Workbench (PIXI v6 + pixi-live2d-display Cubism 4).
 *
 * Lives strictly under tools/task6/preview/ so Megumin_Live2D_Studio/js/ remains untouched (8 files).
 * Exposes window.__TASK6_PREVIEW__ for deterministic Chrome 1440x900 verification.
 */

const FLOOR_TARGET_Y = -1798.0;
const FLOOR_BAND_MIN = -1813.0;
const FLOOR_BAND_MAX = -1783.0;
const THIGH_SEAM_Y = -762.0;
const HAKAMA_HEM_Y = -1451.0;

const STAGE_BACKGROUNDS = [
  { key: 'dark', cls: 'bg-dark', label: '背景: 暗夜' },
  { key: 'slate', cls: 'bg-slate', label: '背景: 石板灰' },
  { key: 'checker', cls: 'bg-checker', label: '背景: 透明格' },
  { key: 'light', cls: 'bg-light', label: '背景: 浅灰' },
];

const QUICK_MOTION_DEFAULTS = [
  { stem: '00_Wait_01', label: '待机呼吸' },
  { stem: '00_Happy_02', label: '开心 02' },
  { stem: '00_Skill_01', label: '爆炎咏唱' },
  { stem: '00_Skill_02', label: '爆裂虚脱' },
  { stem: '00_Shame_01', label: '害羞脸红' },
];

const SHEET_LABELS = {
  'before_after_8.png': '补腿前后 8 套对照 (before_after_8.png)',
  'overview_14.png': '14 套同源模型统一接地总览 (overview_14.png)',
  'motion_8x5.png': '8 套 × 5 代表动作抽检 (motion_8x5.png)',
  'chrome_1440x900.png': '独立检视台 Chrome 实拍 (chrome_1440x900.png)',
};

const $ = (id) => document.getElementById(id);

function clamp(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

export function worldToStagePoint(model, wx, wy) {
  if (!model || !model.internalModel || !window.PIXI) {
    return { x: 0, y: 0 };
  }
  const im = model.internalModel;
  const ppu = im.pixelsPerUnit || 1;
  const lx = wx * ppu + im.originalWidth / 2;
  const ly = -wy * ppu + im.originalHeight / 2;
  const pt = new window.PIXI.Point(lx, ly);
  im.localTransform.apply(pt, pt);
  model.worldTransform.apply(pt, pt);
  return { x: pt.x, y: pt.y };
}

export function computeLiveVisibleMinY(model) {
  const core = model && model.internalModel && model.internalModel.coreModel;
  const raw = core && core._model;
  const drawables = raw && raw.drawables;
  if (!drawables || !drawables.count) return null;

  let minY = Infinity;
  for (let i = 0; i < drawables.count; i++) {
    if (drawables.opacities[i] <= 0.01) continue;
    const verts = drawables.vertexPositions[i];
    const indices = drawables.indices[i];
    if (!verts || !indices || indices.length < 3) continue;
    for (let t = 0; t + 2 < indices.length; t += 3) {
      const a = indices[t];
      const b = indices[t + 1];
      const c = indices[t + 2];
      if (a === b || b === c || a === c) continue;
      const ax = verts[a * 2];
      const ay = verts[a * 2 + 1];
      const bx = verts[b * 2];
      const by = verts[b * 2 + 1];
      const cx = verts[c * 2];
      const cy = verts[c * 2 + 1];
      const area2 = Math.abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax));
      if (area2 < 1e-4) continue;
      if (ay < minY) minY = ay;
      if (by < minY) minY = by;
      if (cy < minY) minY = cy;
    }
  }
  return Number.isFinite(minY) ? minY : null;
}

class Task6PreviewWorkbench {
  constructor() {
    this.app = null;
    this.catalog = null;
    this.modelsById = new Map();
    this.currentMeta = null;
    this.currentMode = 'after'; // 'after' | 'before'
    this.currentModelUrl = null;
    this.currentModel = null;
    this.origPhysics = null;
    this.origEyeBlink = null;
    this.currentMotion = null;
    this.activeExpression = null;
    this.defaultPoseLock = false;

    this.framing = 'full'; // 'full' | 'upper' | 'lower'
    this.floorOverlay = true;
    this.wireframeOverlay = false;
    this.physicsEnabled = true;
    this.bgIndex = 0;

    this.loadSeq = 0;
    this.ready = false;
    this.liveMinY = null;
    this.errors = [];

    this._dragging = false;
    this._dragStart = { x: 0, y: 0, mx: 0, my: 0 };
    this._fpsFrames = 0;
    this._fpsLastTs = 0;
    this._fpsValue = 0;
    this._hudLastTs = 0;
    this._toastTimer = null;
  }

  recordError(msg) {
    const text = String(msg || 'Unknown error');
    this.errors.push(text);
    const el = $('hudErrors');
    if (el) {
      el.textContent = String(this.errors.length);
      el.className = this.errors.length > 0 ? 'bad' : 'ok';
    }
  }

  showToast(msg) {
    const el = $('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    if (this._toastTimer) clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      el.classList.remove('show');
    }, 2200);
  }

  setLoading(visible, text = '') {
    const box = $('stageLoading');
    const lbl = $('stageLoadingText');
    if (lbl && text) lbl.textContent = text;
    if (box) box.classList.toggle('hidden', !visible);
  }

  async init() {
    window.addEventListener('error', (ev) => {
      this.recordError(ev.message || (ev.error && ev.error.message) || 'Window error');
    });
    window.addEventListener('unhandledrejection', (ev) => {
      this.recordError((ev.reason && ev.reason.message) || String(ev.reason || 'Unhandled rejection'));
    });

    if (!window.Live2DCubismCore || !window.PIXI || !window.PIXI.live2d) {
      const err = 'Live2D Cubism 4 runtime missing (/vendor/* failed to initialize)';
      this.recordError(err);
      this.setLoading(true, err);
      return;
    }

    const stageWrap = $('stageWrap');
    const stageCanvas = $('stageCanvas');
    this.app = new window.PIXI.Application({
      view: stageCanvas,
      resizeTo: stageWrap,
      backgroundAlpha: 0,
      antialias: true,
      preserveDrawingBuffer: true,
      resolution: Math.min(window.devicePixelRatio || 1, 2),
      autoDensity: true,
    });

    this._syncOverlaySize();
    this._bindEvents();
    this.app.ticker.add(() => this._onFrame());

    this.setLoading(true, '正在获取 14 套同源模型目录...');
    const resp = await fetch('/api/models', { cache: 'no-store' });
    if (!resp.ok) {
      throw new Error(`GET /api/models failed: HTTP ${resp.status}`);
    }
    this.catalog = await resp.json();
    this.modelsById.clear();
    for (const m of this.catalog.models || []) {
      this.modelsById.set(m.id, m);
    }

    this._populateModelSelect();
    this._renderRoster();
    this._renderQuickButtons();

    const params = new URLSearchParams(window.location.search);
    const reqModel = params.get('model');
    const reqMode = params.get('mode') === 'before' ? 'before' : 'after';
    const reqFraming = params.get('framing');
    if (reqFraming === 'upper' || reqFraming === 'lower' || reqFraming === 'full') {
      this.framing = reqFraming;
    }
    const reqMotion = params.get('motion');
    const firstModel =
      (reqModel && this.modelsById.get(reqModel)) ||
      (this.catalog.models && this.catalog.models[0]) ||
      null;

    if (firstModel) {
      await this.selectModel(firstModel.id, reqMode);
      if (reqMotion) {
        if (reqMotion.toLowerCase() === 'default') {
          this.setDefaultPose();
        } else {
          await this.playMotion(reqMotion);
        }
      }
    } else {
      this.setLoading(true, '未在 classified/Megumin/ 中发现模型');
    }

    this.ready = true;
    this._installTestHook();
  }

  _syncOverlaySize() {
    const wrap = $('stageWrap');
    const ov = $('overlayCanvas');
    if (!wrap || !ov) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.floor(wrap.clientWidth));
    const h = Math.max(1, Math.floor(wrap.clientHeight));
    const pw = Math.floor(w * dpr);
    const ph = Math.floor(h * dpr);
    if (ov.width !== pw || ov.height !== ph) {
      ov.width = pw;
      ov.height = ph;
    }
  }

  _populateModelSelect() {
    const sel = $('modelSelect');
    if (!sel || !this.catalog) return;
    sel.replaceChildren();

    const groups = [
      { label: '补腿目标模型 (8)', items: [] },
      { label: '校服验收基准 (1)', items: [] },
      { label: '原生全身模型 (5)', items: [] },
    ];
    for (const m of this.catalog.models || []) {
      if (m.patched) groups[0].items.push(m);
      else if (m.id === 'Megumin_School_Outfit') groups[1].items.push(m);
      else groups[2].items.push(m);
    }

    for (const g of groups) {
      if (g.items.length === 0) continue;
      const og = document.createElement('optgroup');
      og.label = g.label;
      for (const m of g.items) {
        const opt = document.createElement('option');
        opt.value = m.id;
        const badge = m.patched ? '[补腿]' : m.id === 'Megumin_School_Outfit' ? '[基准]' : '[原生]';
        opt.textContent = `${badge} ${m.label} (${m.id})`;
        og.appendChild(opt);
      }
      sel.appendChild(og);
    }
  }

  _renderRoster() {
    const grid = $('rosterGrid');
    const countEl = $('rosterCount');
    if (!grid || !this.catalog) return;
    const models = this.catalog.models || [];
    if (countEl) countEl.textContent = `${models.length} 套`;
    grid.replaceChildren();

    for (const m of models) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'roster-item' + (this.currentMeta && this.currentMeta.id === m.id ? ' active' : '');
      btn.dataset.modelId = m.id;

      const name = document.createElement('span');
      name.className = 'roster-name';
      name.textContent = m.label;
      name.title = `${m.id} (${m.rel_dir})`;

      const badge = document.createElement('span');
      if (m.patched) {
        badge.className = 'badge-mini patched';
        badge.textContent = '补腿';
      } else if (m.id === 'Megumin_School_Outfit') {
        badge.className = 'badge-mini bench';
        badge.textContent = '基准';
      } else {
        badge.className = 'badge-mini native';
        badge.textContent = '原生';
      }

      btn.appendChild(name);
      btn.appendChild(badge);
      btn.addEventListener('click', () => {
        const nextMode = m.has_baseline ? this.currentMode : 'after';
        this.selectModel(m.id, nextMode);
      });
      grid.appendChild(btn);
    }
  }

  _renderQuickButtons() {
    const grid = $('quickMotionGrid');
    if (!grid) return;
    grid.replaceChildren();
    for (const qm of QUICK_MOTION_DEFAULTS) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'quick-btn';
      btn.dataset.stem = qm.stem;
      const t = document.createElement('span');
      t.textContent = qm.label;
      const s = document.createElement('span');
      s.className = 'q-sub';
      s.textContent = qm.stem;
      btn.appendChild(t);
      btn.appendChild(s);
      btn.addEventListener('click', () => this.playMotion(qm.stem));
      grid.appendChild(btn);
    }
  }

  _populateMotionControls(meta) {
    const mSel = $('motionSelect');
    const eSel = $('expressionSelect');
    if (mSel) {
      mSel.replaceChildren();
      for (const m of meta.motions || []) {
        const opt = document.createElement('option');
        opt.value = m.stem;
        opt.textContent = `${m.label} (${m.stem} · ${m.duration}s)`;
        mSel.appendChild(opt);
      }
    }
    if (eSel) {
      eSel.replaceChildren();
      const noneOpt = document.createElement('option');
      noneOpt.value = '';
      noneOpt.textContent = '— 选择表情叠加 —';
      eSel.appendChild(noneOpt);
      for (const e of meta.expressions || []) {
        const opt = document.createElement('option');
        opt.value = e.stem;
        opt.textContent = `${e.label} (${e.stem})`;
        eSel.appendChild(opt);
      }
    }
  }

  _updateControlsState() {
    const meta = this.currentMeta;
    const sel = $('modelSelect');
    if (sel && meta) sel.value = meta.id;

    const btnBefore = $('btnModeBefore');
    const btnAfter = $('btnModeAfter');
    const canBefore = Boolean(meta && meta.has_baseline);
    if (btnBefore) {
      btnBefore.disabled = !canBefore;
      btnBefore.className = this.currentMode === 'before' && canBefore ? 'active-before' : '';
      btnBefore.title = canBefore
        ? '查看 task6_baseline 原始缺腿模型'
        : '此模型为只读未改动模型，无 Before 备份对比';
    }
    if (btnAfter) {
      btnAfter.className = this.currentMode === 'after' || !canBefore ? 'active-after' : '';
    }

    const hudDot = $('hudDot');
    const hudName = $('hudModelName');
    const hudTag = $('hudModeTag');
    if (meta) {
      if (hudName) hudName.textContent = `${meta.label} (${meta.id})`;
      if (hudDot && hudTag) {
        if (this.currentMode === 'before' && canBefore) {
          hudDot.className = 'hud-dot before';
          hudTag.className = 'hud-tag before';
          hudTag.textContent = 'BEFORE · 补腿前';
        } else if (meta.patched) {
          hudDot.className = 'hud-dot';
          hudTag.className = 'hud-tag after';
          hudTag.textContent = 'AFTER · 补腿后';
        } else {
          hudDot.className = 'hud-dot native';
          hudTag.className = 'hud-tag native';
          hudTag.textContent = meta.id === 'Megumin_School_Outfit' ? 'BENCHMARK' : 'NATIVE';
        }
      }
    }

    this._syncUrlParams();

    document.querySelectorAll('.roster-item').forEach((el) => {
      el.classList.toggle('active', Boolean(meta && el.dataset.modelId === meta.id));
    });

    document.querySelectorAll('.quick-btn').forEach((el) => {
      el.classList.toggle('playing', Boolean(this.currentMotion && el.dataset.stem === this.currentMotion));
    });

    this._updateMetricsPanel();
  }

  _updateMetricsPanel() {
    const meta = this.currentMeta;
    if (!meta) return;

    const liveEl = $('metricLiveMinY');
    const repEl = $('metricReportMinY');
    const deltaEl = $('metricDeltaRgb');
    const dyEl = $('metricFloorDy');
    const pfEl = $('metricPartFoot');
    const badgeEl = $('metricStatusBadge');

    if (liveEl) {
      liveEl.textContent = this.liveMinY !== null ? `${this.liveMinY.toFixed(1)} px` : '--';
    }
    if (repEl) {
      repEl.textContent = meta.min_y_default !== null && meta.min_y_default !== undefined
        ? `${Number(meta.min_y_default).toFixed(1)} px`
        : '待渲染报告';
    }
    if (deltaEl) {
      deltaEl.textContent = meta.delta_rgb_mean !== null && meta.delta_rgb_mean !== undefined
        ? `${Number(meta.delta_rgb_mean).toFixed(2)}`
        : '--';
    }
    if (dyEl) {
      dyEl.textContent = meta.floor_align_dy !== null && meta.floor_align_dy !== undefined
        ? `${Number(meta.floor_align_dy) >= 0 ? '+' : ''}${Number(meta.floor_align_dy).toFixed(1)} px`
        : '--';
    }
    if (pfEl) {
      const pf = (meta.part_foot_meshes || []).join(', ') || 'Native';
      let texList;
      if (this.currentMode === 'before') {
        texList = ['texture_00.png (baseline)'];
      } else {
        texList = (meta.textures || []).map((t) => t.split('/').pop());
      }
      pfEl.textContent = `${pf} | ${texList.join(' + ')}`;
    }
    if (badgeEl) {
      if (this.liveMinY === null) {
        badgeEl.className = 'badge-mini native';
        badgeEl.textContent = '--';
      } else if (this.liveMinY >= FLOOR_BAND_MIN && this.liveMinY <= FLOOR_BAND_MAX) {
        badgeEl.className = 'badge-mini patched';
        badgeEl.textContent = '接地达标';
      } else if (this.currentMode === 'before') {
        badgeEl.className = 'badge-mini bench';
        badgeEl.textContent = '补腿前基线';
      } else if (!meta.assert_floor_band) {
        badgeEl.className = 'badge-mini native';
        badgeEl.textContent = '原生只读';
      } else {
        badgeEl.className = 'badge-mini bench';
        badgeEl.textContent = '超出参考带';
      }
    }
  }

  _syncUrlParams() {
    if (!this.currentMeta || typeof window === 'undefined' || !window.history) return;
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('model', this.currentMeta.id);
      if (this.currentMode === 'before') {
        url.searchParams.set('mode', 'before');
      } else {
        url.searchParams.delete('mode');
      }
      url.searchParams.delete('variant');
      window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`);
    } catch (_err) {
      // Ignore history API restrictions
    }
  }

  async selectModel(modelId, mode = 'after', { preserveCamera = false } = {}) {
    const meta = this.modelsById.get(modelId);
    if (!meta) {
      throw new Error(`Unknown model id: ${modelId}`);
    }
    const effectiveMode = mode === 'before' && meta.has_baseline ? 'before' : 'after';
    const seq = ++this.loadSeq;

    const prevTransform =
      preserveCamera && this.currentModel
        ? {
            x: this.currentModel.x,
            y: this.currentModel.y,
            sx: this.currentModel.scale.x,
            sy: this.currentModel.scale.y,
          }
        : null;
    const prevMotion = preserveCamera ? this.currentMotion : null;
    const prevDefaultPose = preserveCamera ? this.defaultPoseLock : false;
    const prevExpressionStem =
      preserveCamera && this.activeExpression ? this.activeExpression.stem : null;

    this.currentMeta = meta;
    this.currentMode = effectiveMode;
    this.activeExpression = null;
    this._populateMotionControls(meta);
    if (prevExpressionStem) {
      const restoredExpr = (meta.expressions || []).find((e) => e.stem === prevExpressionStem);
      if (restoredExpr) {
        this.activeExpression = restoredExpr;
        const eSel = $('expressionSelect');
        if (eSel) eSel.value = restoredExpr.stem;
      }
    }
    this._updateControlsState();

    const modelUrl = effectiveMode === 'before' ? meta.baseline_model_url : meta.model_url;
    const modeDesc = effectiveMode === 'before' ? 'Before 补腿前' : 'After 补腿后';
    this.currentModelUrl = modelUrl;
    this.setLoading(true, `正在加载 ${meta.label} (${modeDesc})...`);

    if (this.currentModel) {
      this.app.stage.removeChild(this.currentModel);
      this.currentModel.destroy({ children: true, texture: true, baseTexture: true });
      this.currentModel = null;
      this.origPhysics = null;
      this.origEyeBlink = null;
    }

    const model = await window.PIXI.live2d.Live2DModel.from(modelUrl, {
      autoInteract: false,
      motionPreload: 'NONE',
    });

    if (seq !== this.loadSeq) {
      model.destroy({ children: true, texture: true, baseTexture: true });
      return;
    }

    this.currentModel = model;
    this.app.stage.addChild(model);

    const im = model.internalModel;
    this.origPhysics = im.physics;
    this.origEyeBlink = im.eyeBlink;
    im.updateFocus = () => {};
    if (im.focusController && typeof im.focusController.focus === 'function') {
      im.focusController.focus(0, 0, true);
    }

    im.on('beforeMotionUpdate', () => {
      im.physics = this.physicsEnabled && !this.defaultPoseLock ? this.origPhysics : undefined;
      const suppressBlink = this.defaultPoseLock || this.currentMotion === '00_Skill_02';
      im.eyeBlink = suppressBlink ? undefined : this.origEyeBlink;
    });

    im.on('beforeModelUpdate', () => {
      const cm = im.coreModel;
      const pObj = cm && cm._model && cm._model.parameters;
      if (this.defaultPoseLock && pObj) {
        const vals = pObj.values;
        const defs = pObj.defaultValues;
        for (let i = 0; i < pObj.count; i++) {
          vals[i] = defs[i];
        }
      }
      if (this.activeExpression && this.activeExpression.overlay_params && pObj) {
        for (const [pid, targetVal] of Object.entries(this.activeExpression.overlay_params)) {
          const idx = pObj.ids.indexOf(pid);
          if (idx >= 0) {
            pObj.values[idx] = clamp(targetVal, pObj.minimumValues[idx], pObj.maximumValues[idx]);
          }
        }
      }
    });

    if (prevTransform) {
      model.scale.set(prevTransform.sx, prevTransform.sy);
      model.x = prevTransform.x;
      model.y = prevTransform.y;
    } else {
      this.setFraming(this.framing);
    }

    if (prevDefaultPose) {
      this.setDefaultPose();
    } else if (prevMotion) {
      await this.playMotion(prevMotion);
    } else {
      const waitItem = (meta.motions || []).find((m) => m.stem === '00_Wait_01');
      if (waitItem) {
        await this.playMotion('00_Wait_01');
      } else {
        this.setDefaultPose();
      }
    }

    // Force immediate model update so liveMinY is available right away
    im.coreModel.update();
    this.liveMinY = computeLiveVisibleMinY(model);
    this._updateControlsState();
    this.setLoading(false);

    // Wait 2 animation frames so WebGL & overlay render cleanly before E2E callers screenshot
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    this.liveMinY = computeLiveVisibleMinY(this.currentModel);
    this._updateControlsState();
  }

  async setMode(mode) {
    if (!this.currentMeta) return;
    if (mode === 'before' && !this.currentMeta.has_baseline) {
      this.showToast('此模型没有补腿前基线（只读原生模型）');
      return;
    }
    if (mode === this.currentMode) return;
    await this.selectModel(this.currentMeta.id, mode, { preserveCamera: true });
    this.showToast(mode === 'before' ? '已切换：Before（补腿前）' : '已切换：After（补腿后）');
  }

  setDefaultPose() {
    this.defaultPoseLock = true;
    this.currentMotion = null;
    if (this.currentModel && this.currentModel.internalModel) {
      const mm = this.currentModel.internalModel.motionManager;
      if (mm && typeof mm.stopAllMotions === 'function') {
        mm.stopAllMotions();
      }
      const cm = this.currentModel.internalModel.coreModel;
      const pObj = cm && cm._model && cm._model.parameters;
      if (pObj) {
        for (let i = 0; i < pObj.count; i++) {
          pObj.values[i] = pObj.defaultValues[i];
        }
        cm.update();
      }
    }
    const hudM = $('hudMotion');
    if (hudM) hudM.textContent = 'Default Pose';
    this._updateControlsState();
  }

  async playMotion(stem) {
    if (!this.currentModel || !this.currentMeta) return;
    const item = (this.currentMeta.motions || []).find((m) => m.stem === stem);
    if (!item) {
      this.showToast(`当前模型不含动作 ${stem}`);
      return;
    }
    const loadSeq = this.loadSeq;
    this.defaultPoseLock = false;
    this.currentMotion = item.stem;
    const mSel = $('motionSelect');
    if (mSel) mSel.value = item.stem;
    const hudM = $('hudMotion');
    if (hudM) hudM.textContent = `${item.stem}`;
    this._updateControlsState();

    const im = this.currentModel.internalModel;
    const mm = im && im.motionManager;
    const suppressBlink = item.stem === '00_Skill_02';
    if (im) {
      im.eyeBlink = suppressBlink ? undefined : this.origEyeBlink;
    }

    try {
      let cubismMotion = null;
      if (mm && typeof mm.loadMotion === 'function') {
        cubismMotion = await mm.loadMotion(item.group, item.index);
        if (loadSeq !== this.loadSeq || !this.currentModel) return;
      }
      if (cubismMotion) {
        const isIdle = item.stem === '00_Wait_01';
        if (typeof cubismMotion.setIsLoop === 'function') {
          cubismMotion.setIsLoop(isIdle);
        }
        if (isIdle && typeof cubismMotion.setIsLoopFadeIn === 'function') {
          cubismMotion.setIsLoopFadeIn(false);
        }
        if (!isIdle && typeof cubismMotion.setFadeOutTime === 'function') {
          cubismMotion.setFadeOutTime(0);
        }
        if (typeof cubismMotion.setFadeInTime === 'function') {
          cubismMotion.setFadeInTime(0);
        }
      }
      if (
        mm &&
        mm.state &&
        mm.state.currentGroup === item.group &&
        mm.state.currentIndex === item.index &&
        typeof mm.stopAllMotions === 'function'
      ) {
        mm.stopAllMotions();
      }
      await this.currentModel.motion(item.group, item.index, 3);
    } catch (err) {
      this.recordError(`Motion ${stem} failed: ${err}`);
    }
  }

  applyExpression(stem) {
    if (!this.currentMeta) return;
    if (!stem) {
      this.activeExpression = null;
      this.showToast('已清除表情叠加');
      return;
    }
    const found = (this.currentMeta.expressions || []).find((e) => e.stem === stem);
    if (!found) return;
    this.activeExpression = found;
    this.showToast(`已叠加表情：${found.label}`);
  }

  setFraming(preset) {
    if (preset === 'reset') {
      preset = this.framing;
    } else if (preset === 'lower' || preset === 'upper') {
      this.framing = preset;
    } else {
      this.framing = 'full';
    }
    const btnFull = $('btnFrameFull');
    const btnUpper = $('btnFrameUpper');
    const btnLower = $('btnFrameLower');
    if (btnFull) btnFull.classList.toggle('active', this.framing === 'full');
    if (btnUpper) btnUpper.classList.toggle('active', this.framing === 'upper');
    if (btnLower) btnLower.classList.toggle('active', this.framing === 'lower');

    if (!this.currentModel || !this.app) return;
    const w = this.app.renderer.width / this.app.renderer.resolution;
    const h = this.app.renderer.height / this.app.renderer.resolution;
    const im = this.currentModel.internalModel;
    const origW = im.originalWidth || 3000;
    const origH = im.originalHeight || 4500;

    if (this.framing === 'lower') {
      // Focus squarely on world y in [-1950, -350] (1600 world px tall: thigh seam -> knees -> footwear -> floor)
      const targetWorldSpan = 1650;
      const scale = Math.min((h * 0.9) / targetWorldSpan, (w * 0.9) / 1450);
      const centerWorldY = -1150;
      const centerLocalY = origH / 2 - centerWorldY;
      this.currentModel.scale.set(scale);
      this.currentModel.x = w / 2 - (origW / 2) * scale;
      this.currentModel.y = h / 2 - centerLocalY * scale;
    } else if (this.framing === 'upper') {
      // Focus squarely on upper body, shoulders & sleeves: world y in [-780, +1950]
      const targetWorldSpan = 2760;
      const scale = Math.min((h * 0.92) / targetWorldSpan, (w * 0.9) / 2100);
      const centerWorldY = 585;
      const centerLocalY = origH / 2 - centerWorldY;
      this.currentModel.scale.set(scale);
      this.currentModel.x = w / 2 - (origW / 2) * scale;
      this.currentModel.y = h / 2 - centerLocalY * scale;
    } else {
      // Full body comfortably framing top of hat (+1750) down to below floor band (-1950)
      const targetWorldSpan = 3780;
      const scale = Math.min((h * 0.92) / targetWorldSpan, (w * 0.88) / 2100);
      const centerWorldY = -80;
      const centerLocalY = origH / 2 - centerWorldY;
      this.currentModel.scale.set(scale);
      this.currentModel.x = w / 2 - (origW / 2) * scale;
      this.currentModel.y = h / 2 - centerLocalY * scale;
    }
  }

  getCamera() {
    if (!this.currentModel || !this.app) return null;
    const w = this.app.renderer.width / this.app.renderer.resolution;
    const h = this.app.renderer.height / this.app.renderer.resolution;
    return {
      x: this.currentModel.x,
      y: this.currentModel.y,
      scale: this.currentModel.scale.x,
      stageWidth: w,
      stageHeight: h,
    };
  }

  setCamera({ x, y, scale } = {}) {
    if (!this.currentModel) return null;
    if (typeof scale === 'number' && Number.isFinite(scale)) {
      const s = clamp(scale, 0.04, 4.0);
      this.currentModel.scale.set(s);
    }
    if (typeof x === 'number' && Number.isFinite(x)) {
      this.currentModel.x = x;
    }
    if (typeof y === 'number' && Number.isFinite(y)) {
      this.currentModel.y = y;
    }
    return this.getCamera();
  }

  focusWorldBox(xMin, xMax, yMin, yMax, padRatio = 0.04) {
    if (!this.currentModel || !this.app) return null;
    const spanX = Math.max(1, Number(xMax) - Number(xMin));
    const spanY = Math.max(1, Number(yMax) - Number(yMin));
    const pad = clamp(Number(padRatio) || 0, 0, 0.3);
    const w = this.app.renderer.width / this.app.renderer.resolution;
    const h = this.app.renderer.height / this.app.renderer.resolution;
    const im = this.currentModel.internalModel;
    const origW = im.originalWidth || 3000;
    const origH = im.originalHeight || 4500;
    const scale = clamp(Math.min((w * (1 - 2 * pad)) / spanX, (h * (1 - 2 * pad)) / spanY), 0.04, 4.0);
    const cx = 0.5 * (Number(xMin) + Number(xMax));
    const cy = 0.5 * (Number(yMin) + Number(yMax));
    const localX = origW / 2 + cx;
    const localY = origH / 2 - cy;
    this.currentModel.scale.set(scale);
    this.currentModel.x = w / 2 - localX * scale;
    this.currentModel.y = h / 2 - localY * scale;
    return this.getCamera();
  }

  setOverlays({ floor, wireframe, physics } = {}) {
    if (typeof floor === 'boolean') {
      this.floorOverlay = floor;
      const btn = $('btnFloorOverlay');
      if (btn) btn.classList.toggle('active-emerald', this.floorOverlay);
    }
    if (typeof wireframe === 'boolean') {
      this.wireframeOverlay = wireframe;
      const btn = $('btnWireframe');
      if (btn) btn.classList.toggle('active-gold', this.wireframeOverlay);
    }
    if (typeof physics === 'boolean') {
      this.physicsEnabled = physics;
      const btn = $('btnPhysics');
      if (btn) btn.classList.toggle('active', this.physicsEnabled);
    }
  }

  cycleBackground() {
    const wrap = $('stageWrap');
    const btn = $('btnBg');
    if (!wrap) return;
    wrap.classList.remove(STAGE_BACKGROUNDS[this.bgIndex].cls);
    this.bgIndex = (this.bgIndex + 1) % STAGE_BACKGROUNDS.length;
    const bg = STAGE_BACKGROUNDS[this.bgIndex];
    wrap.classList.add(bg.cls);
    if (btn) btn.textContent = bg.label;
  }

  async openGallery(open) {
    const drawer = $('galleryDrawer');
    if (!drawer) return;
    const next = typeof open === 'boolean' ? open : !drawer.classList.contains('open');
    drawer.classList.toggle('open', next);
    const btn = $('btnGallery');
    if (btn) btn.classList.toggle('active', next);
    if (next) {
      await this._loadGallerySheets();
    }
  }

  _setGalleryEmptyMessage(body, text) {
    const empty = document.createElement('div');
    empty.className = 'sheet-empty';
    empty.textContent = text;
    body.replaceChildren(empty);
  }

  async _loadGallerySheets() {
    const body = $('galleryBody');
    if (!body) return;
    this._setGalleryEmptyMessage(body, '正在读取审阅图集清单...');
    try {
      const resp = await fetch('/api/models', { cache: 'no-store' });
      const data = await resp.json();
      const sheets = data.review_sheets || [];
      if (sheets.length === 0) {
        this._setGalleryEmptyMessage(
          body,
          '暂无已生成的离线图集（运行 tools/task6/render_sheets.py 后点击刷新即可查看）。',
        );
        return;
      }
      body.replaceChildren();
      for (const s of sheets) {
        const card = document.createElement('div');
        card.className = 'sheet-card';
        const head = document.createElement('div');
        head.className = 'sheet-card-head';
        const title = document.createElement('span');
        title.textContent = SHEET_LABELS[s.name] || s.name;
        const link = document.createElement('a');
        link.href = s.url;
        link.target = '_blank';
        link.rel = 'noopener';
        link.style.color = '#8bc4ff';
        link.style.fontSize = '11px';
        link.textContent = '新窗口打开';
        head.appendChild(title);
        head.appendChild(link);

        const img = document.createElement('img');
        img.src = `${s.url}?t=${Date.now()}`;
        img.alt = s.name;
        img.addEventListener('click', () => {
          const lb = $('lightbox');
          const lbImg = $('lightboxImg');
          if (lb && lbImg) {
            lbImg.src = img.src;
            lb.classList.add('open');
          }
        });
        card.appendChild(head);
        card.appendChild(img);
        body.appendChild(card);
      }
    } catch (err) {
      this._setGalleryEmptyMessage(body, `读取审阅图集失败: ${String(err)}`);
    }
  }

  captureDataUrl() {
    const glCanvas = $('stageCanvas');
    const ovCanvas = $('overlayCanvas');
    if (!glCanvas) return '';
    if (this.app && this.app.renderer && this.app.stage) {
      this.app.renderer.render(this.app.stage);
    }
    const out = document.createElement('canvas');
    out.width = glCanvas.width;
    out.height = glCanvas.height;
    const ctx = out.getContext('2d');
    ctx.fillStyle = '#111521';
    ctx.fillRect(0, 0, out.width, out.height);
    ctx.drawImage(glCanvas, 0, 0);
    if (ovCanvas) {
      ctx.drawImage(ovCanvas, 0, 0, out.width, out.height);
    }
    return out.toDataURL('image/png');
  }

  downloadSnapshot() {
    const url = this.captureDataUrl();
    if (!url) return;
    const a = document.createElement('a');
    const id = (this.currentMeta && this.currentMeta.id) || 'megumin';
    a.download = `task6_${id}_${this.currentMode}.png`;
    a.href = url;
    document.body.appendChild(a);
    a.click();
    a.remove();
    this.showToast(`已导出客户端截图：${a.download}`);
  }

  _onFrame() {
    this._syncOverlaySize();
    const now = performance.now();
    this._fpsFrames += 1;
    if (!this._fpsLastTs) this._fpsLastTs = now;
    if (now - this._fpsLastTs >= 500) {
      this._fpsValue = Math.round((this._fpsFrames * 1000) / (now - this._fpsLastTs));
      this._fpsFrames = 0;
      this._fpsLastTs = now;
      const fpsEl = $('hudFps');
      if (fpsEl) fpsEl.textContent = String(this._fpsValue);
    }

    if (this.currentModel && now - this._hudLastTs >= 180) {
      this._hudLastTs = now;
      this.liveMinY = computeLiveVisibleMinY(this.currentModel);
      const minEl = $('hudMinY');
      if (minEl) {
        if (this.liveMinY === null) {
          minEl.textContent = '--';
          minEl.className = '';
        } else {
          minEl.textContent = this.liveMinY.toFixed(1);
          const inBand = this.liveMinY >= FLOOR_BAND_MIN && this.liveMinY <= FLOOR_BAND_MAX;
          minEl.className = inBand ? 'ok' : this.currentMode === 'before' ? 'warn' : 'bad';
        }
      }
      this._updateMetricsPanel();
    }

    this._drawOverlay();
  }

  _drawOverlay() {
    const ov = $('overlayCanvas');
    if (!ov) return;
    const ctx = ov.getContext('2d');
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = ov.width / dpr;
    const h = ov.height / dpr;

    ctx.save();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const model = this.currentModel;
    if (!model) {
      ctx.restore();
      return;
    }

    // 1. Mesh wireframe overlay (highlighting PartFoot!)
    if (this.wireframeOverlay) {
      this._drawWireframe(ctx, model);
    }

    // 2. Floor line y = -1798 & [-1813, -1783] reference band + seam markers
    if (this.floorOverlay) {
      this._drawFloorGuides(ctx, model, w, h);
    }

    ctx.restore();
  }

  _drawFloorGuides(ctx, model, w, h) {
    const bandTop = worldToStagePoint(model, 0, FLOOR_BAND_MAX).y;
    const bandBot = worldToStagePoint(model, 0, FLOOR_BAND_MIN).y;
    const floorY = worldToStagePoint(model, 0, FLOOR_TARGET_Y).y;
    const seamY = worldToStagePoint(model, 0, THIGH_SEAM_Y).y;
    const hakamaY = worldToStagePoint(model, 0, HAKAMA_HEM_Y).y;

    // Reference band [-1813, -1783]
    const bandH = Math.max(2, bandBot - bandTop);
    ctx.fillStyle = 'rgba(52, 199, 123, 0.16)';
    ctx.fillRect(0, bandTop, w, bandH);
    ctx.strokeStyle = 'rgba(52, 199, 123, 0.45)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, bandTop);
    ctx.lineTo(w, bandTop);
    ctx.moveTo(0, bandBot);
    ctx.lineTo(w, bandBot);
    ctx.stroke();

    // Target floor line y = -1798
    ctx.save();
    ctx.strokeStyle = '#34c77b';
    ctx.lineWidth = 1.5;
    ctx.setLineDash([7, 5]);
    ctx.beginPath();
    ctx.moveTo(0, floorY);
    ctx.lineTo(w, floorY);
    ctx.stroke();
    ctx.restore();

    // Thigh seam reference y = -762 (subtle)
    const isKimono = this.currentMeta && this.currentMeta.id === 'Megumin_New_Year_Kimono';
    const refSeamY = isKimono ? hakamaY : seamY;
    const refSeamLabel = isKimono ? 'y = -1451 (袴摆线)' : 'y = -762 (原大腿截断线)';
    if (refSeamY > 30 && refSeamY < h - 30) {
      ctx.save();
      ctx.strokeStyle = 'rgba(240, 182, 78, 0.42)';
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 6]);
      ctx.beginPath();
      ctx.moveTo(0, refSeamY);
      ctx.lineTo(w, refSeamY);
      ctx.stroke();
      ctx.restore();
      this._drawGuideTag(ctx, w - 12, refSeamY - 6, refSeamLabel, 'rgba(240, 182, 78, 0.92)');
    }

    // Live minY indicator line
    if (this.liveMinY !== null) {
      const livePtY = worldToStagePoint(model, 0, this.liveMinY).y;
      if (livePtY > 10 && livePtY < h - 10) {
        const inBand = this.liveMinY >= FLOOR_BAND_MIN && this.liveMinY <= FLOOR_BAND_MAX;
        const col = inBand ? '#5ff5a6' : '#ff7b72';
        ctx.save();
        ctx.strokeStyle = col;
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.moveTo(w * 0.25, livePtY);
        ctx.lineTo(w * 0.75, livePtY);
        ctx.stroke();
        ctx.restore();
        this._drawGuideTag(
          ctx,
          12,
          livePtY - 6,
          `Live minY = ${this.liveMinY.toFixed(1)}`,
          col,
          'left',
        );
      }
    }

    if (floorY > 18 && floorY < h - 10) {
      this._drawGuideTag(
        ctx,
        w - 12,
        floorY - 6,
        'Floor y = -1798  [-1813, -1783]',
        '#7ef2b3',
        'right',
      );
    }
  }

  _drawGuideTag(ctx, x, y, text, color, align = 'right') {
    ctx.save();
    ctx.font = '600 11px ui-monospace, SFMono-Regular, monospace';
    const tw = ctx.measureText(text).width;
    const padX = 6;
    const bx = align === 'right' ? x - tw - padX * 2 : x;
    const by = y - 13;
    ctx.fillStyle = 'rgba(10, 13, 22, 0.82)';
    ctx.fillRect(bx, by, tw + padX * 2, 17);
    ctx.fillStyle = color;
    ctx.fillText(text, bx + padX, by + 12);
    ctx.restore();
  }

  _drawWireframe(ctx, model) {
    const core = model.internalModel && model.internalModel.coreModel;
    const raw = core && core._model;
    const drawables = raw && raw.drawables;
    if (!drawables || !drawables.count) return;

    const pfSet = new Set((this.currentMeta && this.currentMeta.part_foot_meshes) || []);
    const im = model.internalModel;
    const ppu = im.pixelsPerUnit || 1;
    const ox = im.originalWidth / 2;
    const oy = im.originalHeight / 2;
    const lt = im.localTransform;
    const wt = model.worldTransform;
    const pt = new window.PIXI.Point(0, 0);

    const mapXY = (wx, wy) => {
      pt.set(wx * ppu + ox, -wy * ppu + oy);
      lt.apply(pt, pt);
      wt.apply(pt, pt);
      return [pt.x, pt.y];
    };

    // Pass 1: non-PartFoot subtle wireframe
    ctx.save();
    ctx.strokeStyle = 'rgba(110, 200, 255, 0.22)';
    ctx.lineWidth = 0.7;
    ctx.beginPath();
    for (let i = 0; i < drawables.count; i++) {
      if (drawables.opacities[i] <= 0.01) continue;
      if (pfSet.has(drawables.ids[i])) continue;
      this._traceDrawableTriangles(ctx, drawables, i, mapXY);
    }
    ctx.stroke();

    // Pass 2: PartFoot highlighted wireframe
    ctx.strokeStyle = 'rgba(255, 198, 66, 0.94)';
    ctx.fillStyle = 'rgba(255, 190, 50, 0.09)';
    ctx.lineWidth = 1.35;
    ctx.beginPath();
    for (let i = 0; i < drawables.count; i++) {
      if (drawables.opacities[i] <= 0.01) continue;
      if (!pfSet.has(drawables.ids[i])) continue;
      this._traceDrawableTriangles(ctx, drawables, i, mapXY);
    }
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  }

  _traceDrawableTriangles(ctx, drawables, idx, mapXY) {
    const verts = drawables.vertexPositions[idx];
    const indices = drawables.indices[idx];
    if (!verts || !indices || indices.length < 3) return;
    for (let t = 0; t + 2 < indices.length; t += 3) {
      const a = indices[t];
      const b = indices[t + 1];
      const c = indices[t + 2];
      if (a === b || b === c || a === c) continue;
      const [ax, ay] = mapXY(verts[a * 2], verts[a * 2 + 1]);
      const [bx, by] = mapXY(verts[b * 2], verts[b * 2 + 1]);
      const [cx, cy] = mapXY(verts[c * 2], verts[c * 2 + 1]);
      ctx.moveTo(ax, ay);
      ctx.lineTo(bx, by);
      ctx.lineTo(cx, cy);
      ctx.lineTo(ax, ay);
    }
  }

  _stepModel(delta) {
    if (!this.catalog || !this.catalog.models || this.catalog.models.length === 0) return;
    const list = this.catalog.models;
    const curIdx = this.currentMeta ? list.findIndex((m) => m.id === this.currentMeta.id) : 0;
    const nextIdx = (curIdx + delta + list.length) % list.length;
    const next = list[nextIdx];
    this.selectModel(next.id, next.has_baseline ? this.currentMode : 'after');
  }

  _bindEvents() {
    $('modelSelect').addEventListener('change', (ev) => {
      const next = this.modelsById.get(ev.target.value);
      if (next) this.selectModel(next.id, next.has_baseline ? this.currentMode : 'after');
    });
    $('btnPrevModel').addEventListener('click', () => this._stepModel(-1));
    $('btnNextModel').addEventListener('click', () => this._stepModel(1));

    $('btnModeBefore').addEventListener('click', () => this.setMode('before'));
    $('btnModeAfter').addEventListener('click', () => this.setMode('after'));

    $('btnFrameFull').addEventListener('click', () => this.setFraming('full'));
    const btnFrameUpper = $('btnFrameUpper');
    if (btnFrameUpper) btnFrameUpper.addEventListener('click', () => this.setFraming('upper'));
    $('btnFrameLower').addEventListener('click', () => this.setFraming('lower'));
    $('btnFrameReset').addEventListener('click', () => this.setFraming('reset'));

    $('btnFloorOverlay').addEventListener('click', () =>
      this.setOverlays({ floor: !this.floorOverlay }),
    );
    $('btnWireframe').addEventListener('click', () =>
      this.setOverlays({ wireframe: !this.wireframeOverlay }),
    );
    $('btnPhysics').addEventListener('click', () =>
      this.setOverlays({ physics: !this.physicsEnabled }),
    );
    $('btnBg').addEventListener('click', () => this.cycleBackground());
    $('btnGallery').addEventListener('click', () => this.openGallery());
    $('btnCloseGallery').addEventListener('click', () => this.openGallery(false));
    $('btnRefreshGallery').addEventListener('click', () => this._loadGallerySheets());
    $('btnSnapshot').addEventListener('click', () => this.downloadSnapshot());

    $('btnDefaultPose').addEventListener('click', () => this.setDefaultPose());
    $('btnPlayMotion').addEventListener('click', () => {
      const stem = $('motionSelect').value;
      if (stem) this.playMotion(stem);
    });
    $('motionSelect').addEventListener('change', (ev) => {
      if (ev.target.value) this.playMotion(ev.target.value);
    });
    $('btnApplyExpr').addEventListener('click', () => {
      this.applyExpression($('expressionSelect').value);
    });
    $('btnClearExpr').addEventListener('click', () => {
      $('expressionSelect').value = '';
      this.applyExpression('');
    });

    const lb = $('lightbox');
    if (lb) {
      lb.addEventListener('click', () => lb.classList.remove('open'));
    }

    // Stage zoom / pan / double-click reset
    const canvas = $('stageCanvas');
    canvas.addEventListener(
      'wheel',
      (ev) => {
        if (!this.currentModel) return;
        ev.preventDefault();
        const rect = canvas.getBoundingClientRect();
        const cx = ev.clientX - rect.left;
        const cy = ev.clientY - rect.top;
        const factor = ev.deltaY < 0 ? 1.12 : 1 / 1.12;
        const oldScale = this.currentModel.scale.x;
        const newScale = clamp(oldScale * factor, 0.04, 2.5);
        const ratio = newScale / oldScale;
        this.currentModel.scale.set(newScale);
        this.currentModel.x = cx - (cx - this.currentModel.x) * ratio;
        this.currentModel.y = cy - (cy - this.currentModel.y) * ratio;
      },
      { passive: false },
    );

    canvas.addEventListener('pointerdown', (ev) => {
      if (ev.button !== 0 || !this.currentModel) return;
      this._dragging = true;
      this._dragStart = {
        x: ev.clientX,
        y: ev.clientY,
        mx: this.currentModel.x,
        my: this.currentModel.y,
      };
      canvas.setPointerCapture(ev.pointerId);
    });

    canvas.addEventListener('pointermove', (ev) => {
      if (!this._dragging || !this.currentModel) return;
      this.currentModel.x = this._dragStart.mx + (ev.clientX - this._dragStart.x);
      this.currentModel.y = this._dragStart.my + (ev.clientY - this._dragStart.y);
    });

    const endDrag = () => {
      this._dragging = false;
    };
    canvas.addEventListener('pointerup', endDrag);
    canvas.addEventListener('pointercancel', endDrag);
    canvas.addEventListener('dblclick', () => this.setFraming('reset'));

    window.addEventListener('resize', () => {
      this._syncOverlaySize();
      this.setFraming('reset');
    });

    window.addEventListener('keydown', (ev) => {
      if (ev.target && ['INPUT', 'SELECT', 'TEXTAREA'].includes(ev.target.tagName)) return;
      if (ev.key >= '1' && ev.key <= '5') {
        const qm = QUICK_MOTION_DEFAULTS[Number(ev.key) - 1];
        if (qm) this.playMotion(qm.stem);
      } else if (ev.key === 'b' || ev.key === 'B') {
        this.setMode(this.currentMode === 'before' ? 'after' : 'before');
      } else if (ev.key === 'w' || ev.key === 'W') {
        this.setOverlays({ wireframe: !this.wireframeOverlay });
      } else if (ev.key === 'f' || ev.key === 'F') {
        this.setOverlays({ floor: !this.floorOverlay });
      } else if (ev.key === 'Escape') {
        const lb = $('lightbox');
        if (lb && lb.classList.contains('open')) {
          lb.classList.remove('open');
        } else {
          this.openGallery(false);
        }
      }
    });
  }

  _installTestHook() {
    window.__TASK6_PREVIEW__ = {
      getState: () => ({
        ready: this.ready,
        modelId: this.currentMeta ? this.currentMeta.id : null,
        mode: this.currentMode,
        modelUrl: this.currentModelUrl,
        motion: this.currentMotion,
        defaultPoseLock: this.defaultPoseLock,
        framing: this.framing,
        floorOverlay: this.floorOverlay,
        wireframeOverlay: this.wireframeOverlay,
        physicsEnabled: this.physicsEnabled,
        fps: this._fpsValue,
        liveMinY: this.liveMinY,
        errorCount: this.errors.length,
        errors: [...this.errors],
        modelCount: this.catalog ? (this.catalog.models || []).length : 0,
        modelIds: this.catalog ? (this.catalog.models || []).map((m) => m.id) : [],
        textures: this.currentMeta ? [...(this.currentMeta.textures || [])] : [],
      }),
      selectModel: (id, mode = 'after', opts = {}) => this.selectModel(id, mode, opts),
      setMode: (mode) => this.setMode(mode),
      playMotion: (stem) => this.playMotion(stem),
      setDefaultPose: () => this.setDefaultPose(),
      setFraming: (preset) => this.setFraming(preset),
      getCamera: () => this.getCamera(),
      setCamera: (cam) => this.setCamera(cam),
      focusWorldBox: (xMin, xMax, yMin, yMax, padRatio = 0.04) =>
        this.focusWorldBox(xMin, xMax, yMin, yMax, padRatio),
      setOverlays: (opts) => this.setOverlays(opts),
      openGallery: (open) => this.openGallery(open),
      captureDataUrl: () => this.captureDataUrl(),
    };
  }
}

if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  const wb = new Task6PreviewWorkbench();
  window.addEventListener('DOMContentLoaded', () => {
    wb.init().catch((err) => {
      wb.recordError(err && err.stack ? err.stack : String(err));
      wb.setLoading(true, `初始化失败：${String(err)}`);
    });
  });
}
