// Task 6 headless Cubism Core 5.1.0 driver & deterministic software rasterizer.
// Runs under bare macOS JavaScriptCore:
//   /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m tools/task6/cubism_headless.mjs -- <job.json> [out.json]
// Pure ES module (passes checkModuleSyntax), zero external npm dependencies.

const DEFAULT_CORE_PATH = "Megumin_Live2D_Studio/vendor/live2dcubismcore.min.js";
const JSON_START_MARKER = "<<<TASK6_JSON_START>>>";
const JSON_END_MARKER = "<<<TASK6_JSON_END>>>";

let _coreLoaded = false;

export function ensureCore(corePath = DEFAULT_CORE_PATH) {
  if (!_coreLoaded) {
    load(corePath);
    if (typeof drainMicrotasks === "function") {
      drainMicrotasks();
    }
    if (!globalThis.Live2DCubismCore) {
      throw new Error("Live2DCubismCore failed to initialize from " + corePath);
    }
    _coreLoaded = true;
  }
  return globalThis.Live2DCubismCore;
}

function readBinaryExact(filePath) {
  const raw = readFile(filePath, "binary");
  if (!(raw instanceof Uint8Array)) {
    throw new Error("readFile binary did not return Uint8Array for " + filePath);
  }
  return raw;
}

function loadModelBundle(core, mocPath, mocCache) {
  let moc = mocCache ? mocCache.get(mocPath) : null;
  if (!moc) {
    const raw = readBinaryExact(mocPath);
    const ab = raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength);
    moc = core.Moc.fromArrayBuffer(ab);
    if (!moc) {
      throw new Error("Moc.fromArrayBuffer returned null for " + mocPath);
    }
    if (mocCache) {
      mocCache.set(mocPath, moc);
    }
  }
  const model = core.Model.fromMoc(moc);
  if (!model) {
    throw new Error("Model.fromMoc returned null for " + mocPath);
  }
  model.update();

  const defaultPartOpacities = new Float32Array(model.parts.count);
  for (let i = 0; i < model.parts.count; i++) {
    defaultPartOpacities[i] = model.parts.opacities[i];
  }
  const paramMap = new Map();
  for (let i = 0; i < model.parameters.count; i++) {
    paramMap.set(model.parameters.ids[i], i);
  }
  const partMap = new Map();
  for (let i = 0; i < model.parts.count; i++) {
    partMap.set(model.parts.ids[i], i);
  }
  const drawableMap = new Map();
  for (let i = 0; i < model.drawables.count; i++) {
    drawableMap.set(model.drawables.ids[i], i);
  }
  return { moc, model, defaultPartOpacities, paramMap, partMap, drawableMap };
}

function resetModelToDefault(bundle) {
  const { model, defaultPartOpacities } = bundle;
  const pVals = model.parameters.values;
  const pDefs = model.parameters.defaultValues;
  for (let i = 0; i < model.parameters.count; i++) {
    pVals[i] = pDefs[i];
  }
  const partOps = model.parts.opacities;
  for (let i = 0; i < model.parts.count; i++) {
    partOps[i] = defaultPartOpacities[i];
  }
}

function clamp(v, lo, hi) {
  return v < lo ? lo : (v > hi ? hi : v);
}

function evalCubic1D(p0, p1, p2, p3, u) {
  const iu = 1.0 - u;
  return iu * iu * iu * p0 + 3.0 * iu * iu * u * p1 + 3.0 * iu * u * u * p2 + u * u * u * p3;
}

export function evalMotionCurve(segments, time, areBeziersRestricted = true) {
  if (!segments || segments.length < 2) {
    return 0.0;
  }
  let t0 = segments[0];
  let v0 = segments[1];
  if (time <= t0) {
    return v0;
  }
  let i = 2;
  const n = segments.length;
  while (i < n) {
    const segType = segments[i];
    if (segType === 0) {
      // Linear
      const t1 = segments[i + 1];
      const v1 = segments[i + 2];
      if (time <= t1) {
        const dt = t1 - t0;
        const u = dt > 1e-12 ? (time - t0) / dt : 1.0;
        return v0 + (v1 - v0) * u;
      }
      t0 = t1;
      v0 = v1;
      i += 3;
    } else if (segType === 1) {
      // Bezier
      const c1t = segments[i + 1];
      const c1v = segments[i + 2];
      const c2t = segments[i + 3];
      const c2v = segments[i + 4];
      const t1 = segments[i + 5];
      const v1 = segments[i + 6];
      if (time <= t1) {
        const dt = t1 - t0;
        if (dt <= 1e-12) {
          return v1;
        }
        let u;
        if (areBeziersRestricted) {
          u = (time - t0) / dt;
        } else {
          let lo = 0.0;
          let hi = 1.0;
          for (let iter = 0; iter < 24; iter++) {
            const mid = 0.5 * (lo + hi);
            const tm = evalCubic1D(t0, c1t, c2t, t1, mid);
            if (tm < time) lo = mid;
            else hi = mid;
          }
          u = 0.5 * (lo + hi);
        }
        return evalCubic1D(v0, c1v, c2v, v1, u);
      }
      t0 = t1;
      v0 = v1;
      i += 7;
    } else if (segType === 2) {
      // Stepped
      const t1 = segments[i + 1];
      const v1 = segments[i + 2];
      if (time < t1) {
        return v0;
      }
      if (time === t1 && i + 3 >= n) {
        return v1;
      }
      t0 = t1;
      v0 = v1;
      i += 3;
    } else if (segType === 3) {
      // InverseStepped
      const t1 = segments[i + 1];
      const v1 = segments[i + 2];
      if (time <= t1) {
        return v1;
      }
      t0 = t1;
      v0 = v1;
      i += 3;
    } else {
      throw new Error("Unknown motion segment type: " + segType);
    }
  }
  return v0;
}

function parseMotionJson(motionPath) {
  const txt = readFile(motionPath);
  const obj = JSON.parse(txt);
  const meta = obj.Meta || {};
  const duration = Number(meta.Duration || 0);
  const restricted = meta.AreBeziersRestricted !== false;
  const curves = obj.Curves || [];
  return { duration, restricted, curves };
}

function applyMotionAtTime(bundle, motion, time) {
  const { model, paramMap, partMap } = bundle;
  const pVals = model.parameters.values;
  const pMins = model.parameters.minimumValues;
  const pMaxs = model.parameters.maximumValues;
  const partOps = model.parts.opacities;
  const curves = motion.curves;
  const restricted = motion.restricted;

  for (let c = 0; c < curves.length; c++) {
    const curve = curves[c];
    const target = curve.Target;
    if (target === "Parameter") {
      const idx = paramMap.get(curve.Id);
      if (idx !== undefined) {
        const v = evalMotionCurve(curve.Segments, time, restricted);
        pVals[idx] = clamp(v, pMins[idx], pMaxs[idx]);
      }
    } else if (target === "PartOpacity") {
      const idx = partMap.get(curve.Id);
      if (idx !== undefined) {
        const v = evalMotionCurve(curve.Segments, time, restricted);
        partOps[idx] = clamp(v, 0.0, 1.0);
      }
    }
  }
}

function applyOverrides(bundle, paramOverrides, partOpacityOverrides) {
  const { model, paramMap, partMap } = bundle;
  if (paramOverrides) {
    const pVals = model.parameters.values;
    const pMins = model.parameters.minimumValues;
    const pMaxs = model.parameters.maximumValues;
    for (const key of Object.keys(paramOverrides)) {
      const idx = paramMap.get(key);
      if (idx !== undefined) {
        pVals[idx] = clamp(Number(paramOverrides[key]), pMins[idx], pMaxs[idx]);
      }
    }
  }
  if (partOpacityOverrides) {
    const partOps = model.parts.opacities;
    for (const key of Object.keys(partOpacityOverrides)) {
      const idx = partMap.get(key);
      if (idx !== undefined) {
        partOps[idx] = clamp(Number(partOpacityOverrides[key]), 0.0, 1.0);
      }
    }
  }
}

function computeDrawableBBoxes(vp, idx, vCount) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let v = 0; v < vCount; v++) {
    const x = vp[2 * v];
    const y = vp[2 * v + 1];
    if (x < x0) x0 = x;
    if (x > x1) x1 = x;
    if (y < y0) y0 = y;
    if (y > y1) y1 = y;
  }
  let ax0 = Infinity, ay0 = Infinity, ax1 = -Infinity, ay1 = -Infinity;
  let hasActive = false;
  for (let t = 0; t + 2 < idx.length; t += 3) {
    const a = idx[t], b = idx[t + 1], c = idx[t + 2];
    if (a === b || b === c || a === c) continue;
    hasActive = true;
    const verts = [a, b, c];
    for (let k = 0; k < 3; k++) {
      const vi = verts[k];
      const x = vp[2 * vi];
      const y = vp[2 * vi + 1];
      if (x < ax0) ax0 = x;
      if (x > ax1) ax1 = x;
      if (y < ay0) ay0 = y;
      if (y > ay1) ay1 = y;
    }
  }
  return {
    bbox: vCount > 0 ? [x0, y0, x1, y1] : null,
    active_bbox: hasActive ? [ax0, ay0, ax1, ay1] : null,
  };
}

function computeActiveBBoxFast(vp, idx) {
  let ax0 = Infinity, ay0 = Infinity, ax1 = -Infinity, ay1 = -Infinity;
  let hasActive = false;
  const n = idx.length;
  for (let t = 0; t + 2 < n; t += 3) {
    const a = idx[t], b = idx[t + 1], c = idx[t + 2];
    if (a === b || b === c || a === c) continue;
    hasActive = true;
    const xa = vp[2 * a], ya = vp[2 * a + 1];
    const xb = vp[2 * b], yb = vp[2 * b + 1];
    const xc = vp[2 * c], yc = vp[2 * c + 1];
    if (xa < ax0) ax0 = xa;
    if (xa > ax1) ax1 = xa;
    if (ya < ay0) ay0 = ya;
    if (ya > ay1) ay1 = ya;
    if (xb < ax0) ax0 = xb;
    if (xb > ax1) ax1 = xb;
    if (yb < ay0) ay0 = yb;
    if (yb > ay1) ay1 = yb;
    if (xc < ax0) ax0 = xc;
    if (xc > ax1) ax1 = xc;
    if (yc < ay0) ay0 = yc;
    if (yc > ay1) ay1 = yc;
  }
  return hasActive ? [ax0, ay0, ax1, ay1] : null;
}

function computeVisibleMinYAndBBox(core, model) {
  const d = model.drawables;
  let vx0 = Infinity, vy0 = Infinity, vx1 = -Infinity, vy1 = -Infinity;
  let minYId = null;
  for (let i = 0; i < d.count; i++) {
    if (!core.Utils.hasIsVisibleBit(d.dynamicFlags[i]) || d.opacities[i] <= 0.001) continue;
    const idx = d.indices[i];
    if (!idx || idx.length < 3) continue;
    const vp = d.vertexPositions[i];
    const bb = computeActiveBBoxFast(vp, idx);
    if (!bb) continue;
    if (bb[0] < vx0) vx0 = bb[0];
    if (bb[2] > vx1) vx1 = bb[2];
    if (bb[3] > vy1) vy1 = bb[3];
    if (bb[1] < vy0) {
      vy0 = bb[1];
      minYId = d.ids[i];
    }
  }
  return {
    min_y: Number.isFinite(vy0) ? vy0 : null,
    min_y_drawable: minYId,
    visible_bbox: Number.isFinite(vy0) ? [vx0, vy0, vx1, vy1] : null,
  };
}

function resolveMotionTime(motion, rawTime) {
  if (rawTime === "mid" || rawTime === "half") {
    return 0.5 * motion.duration;
  }
  if (rawTime === "end") {
    return motion.duration;
  }
  return Number(rawTime || 0.0);
}

// ------------------------- MODE: inspect -------------------------
function runInspect(core, job, mocCache) {
  const bundle = loadModelBundle(core, job.mocPath, mocCache);
  const { model } = bundle;

  resetModelToDefault(bundle);
  if (job.motionPath) {
    const motion = parseMotionJson(job.motionPath);
    const t = resolveMotionTime(motion, job.time);
    applyMotionAtTime(bundle, motion, t);
  }
  applyOverrides(bundle, job.paramOverrides, job.partOpacityOverrides);
  model.update();

  const visInfo = computeVisibleMinYAndBBox(core, model);
  const incAll = job.includeDrawables === "*";
  const incSet = Array.isArray(job.includeDrawables) ? new Set(job.includeDrawables) : null;
  const d = model.drawables;
  const drawablesOut = [];

  for (let i = 0; i < d.count; i++) {
    const id = d.ids[i];
    const vp = d.vertexPositions[i];
    const uv = d.vertexUvs[i];
    const idx = d.indices[i];
    const vCount = d.vertexCounts[i];
    const iCount = d.indexCounts[i];
    const bbs = computeDrawableBBoxes(vp, idx, vCount);

    let u0 = Infinity, v0 = Infinity, u1 = -Infinity, v1 = -Infinity;
    let hasUv = false;
    for (let t = 0; t + 2 < iCount; t += 3) {
      const a = idx[t], b = idx[t + 1], c = idx[t + 2];
      if (a === b || b === c || a === c) continue;
      hasUv = true;
      for (const vi of [a, b, c]) {
        const uu = uv[2 * vi];
        const vv = 1.0 - uv[2 * vi + 1];
        if (uu < u0) u0 = uu;
        if (uu > u1) u1 = uu;
        if (vv < v0) v0 = vv;
        if (vv > v1) v1 = vv;
      }
    }

    const masks = [];
    const mc = d.maskCounts[i];
    if (mc > 0 && d.masks[i]) {
      for (let m = 0; m < mc; m++) {
        masks.push(d.masks[i][m]);
      }
    }
    const parentPartIdx = d.parentPartIndices ? d.parentPartIndices[i] : -1;
    const entry = {
      index: i,
      id,
      textureIndex: d.textureIndices[i],
      drawOrder: d.drawOrders[i],
      renderOrder: d.renderOrders[i],
      opacity: d.opacities[i],
      visible: core.Utils.hasIsVisibleBit(d.dynamicFlags[i]),
      constantFlags: d.constantFlags[i],
      dynamicFlags: d.dynamicFlags[i],
      vertexCount: vCount,
      indexCount: iCount,
      parentPartIndex: parentPartIdx,
      parentPartId: parentPartIdx >= 0 && parentPartIdx < model.parts.count ? model.parts.ids[parentPartIdx] : null,
      maskCount: mc,
      masks,
      bbox: bbs.bbox,
      active_bbox: bbs.active_bbox,
      uv_bbox_top_origin: hasUv ? [u0, v0, u1, v1] : null,
    };
    if (incAll || (incSet && incSet.has(id))) {
      entry.vertexPositions = Array.from(vp);
      entry.vertexUvs = Array.from(uv);
      const topUv = new Array(uv.length);
      for (let k = 0; k < uv.length; k += 2) {
        topUv[k] = uv[k];
        topUv[k + 1] = 1.0 - uv[k + 1];
      }
      entry.vertexUvsTopOrigin = topUv;
      entry.indices = Array.from(idx);
    }
    drawablesOut.push(entry);
  }

  const out = {
    ok: true,
    mode: "inspect",
    mocPath: job.mocPath,
    coreVersion: core.Version.csmGetVersion(),
    canvasinfo: {
      width: model.canvasinfo.CanvasWidth,
      height: model.canvasinfo.CanvasHeight,
      originX: model.canvasinfo.CanvasOriginX,
      originY: model.canvasinfo.CanvasOriginY,
      ppu: model.canvasinfo.PixelsPerUnit,
    },
    counts: {
      parameters: model.parameters.count,
      parts: model.parts.count,
      drawables: d.count,
    },
    min_y_default: visInfo.min_y,
    min_y_drawable: visInfo.min_y_drawable,
    visible_bbox: visInfo.visible_bbox,
    drawables: drawablesOut,
  };

  if (job.includeParams !== false) {
    const params = [];
    for (let i = 0; i < model.parameters.count; i++) {
      params.push({
        id: model.parameters.ids[i],
        min: model.parameters.minimumValues[i],
        max: model.parameters.maximumValues[i],
        default: model.parameters.defaultValues[i],
        value: model.parameters.values[i],
      });
    }
    out.parameters = params;
  }
  if (job.includeParts !== false) {
    const parts = [];
    for (let i = 0; i < model.parts.count; i++) {
      parts.push({
        id: model.parts.ids[i],
        opacity: model.parts.opacities[i],
      });
    }
    out.parts = parts;
  }
  return out;
}

// ------------------------- MODE: validate -------------------------
function extractPhysicsOutputParamIndices(physicsPath, paramMap) {
  if (!physicsPath) return [];
  const txt = readFile(physicsPath);
  const pj = JSON.parse(txt);
  const idxSet = new Set();
  const settings = pj.PhysicsSettings || [];
  for (let i = 0; i < settings.length; i++) {
    const outputs = settings[i].Output || [];
    for (let j = 0; j < outputs.length; j++) {
      const dest = outputs[j].Destination;
      if (dest && dest.Target === "Parameter" && paramMap.has(dest.Id)) {
        idxSet.add(paramMap.get(dest.Id));
      }
    }
  }
  return Array.from(idxSet).sort((a, b) => a - b);
}

function buildPartFootBaseline(model, drawableMap, partFootIds) {
  const d = model.drawables;
  let pfIndices = [];
  if (Array.isArray(partFootIds) && partFootIds.length > 0) {
    for (const id of partFootIds) {
      if (drawableMap.has(id)) {
        pfIndices.push(drawableMap.get(id));
      }
    }
  } else {
    // Auto-detect from PartFoot / Foot / Leg part names
    for (let i = 0; i < d.count; i++) {
      const pIdx = d.parentPartIndices ? d.parentPartIndices[i] : -1;
      const pName = pIdx >= 0 ? model.parts.ids[pIdx] : "";
      if (pName === "PartFoot" || /foot|leg/i.test(pName)) {
        pfIndices.push(i);
      }
    }
  }

  const baselines = [];
  for (const di of pfIndices) {
    const vp = d.vertexPositions[di];
    const idx = d.indices[di];
    const tris = [];
    const edgeMap = new Map();
    for (let t = 0; t + 2 < idx.length; t += 3) {
      const a = idx[t], b = idx[t + 1], c = idx[t + 2];
      if (a === b || b === c || a === c) continue;
      const xa = vp[2 * a], ya = vp[2 * a + 1];
      const xb = vp[2 * b], yb = vp[2 * b + 1];
      const xc = vp[2 * c], yc = vp[2 * c + 1];
      const area = 0.5 * ((xb - xa) * (yc - ya) - (xc - xa) * (yb - ya));
      if (Math.abs(area) >= 0.5) {
        tris.push({ a, b, c, sign: area > 0 ? 1 : -1, area0: area });
        const pairs = [[a, b], [b, c], [c, a]];
        for (let k = 0; k < 3; k++) {
          let u = pairs[k][0], v = pairs[k][1];
          if (u > v) { const tmp = u; u = v; v = tmp; }
          const key = u * 65536 + v;
          if (!edgeMap.has(key)) {
            const dx = vp[2 * v] - vp[2 * u];
            const dy = vp[2 * v + 1] - vp[2 * u + 1];
            const len0 = Math.hypot(dx, dy);
            if (len0 >= 1e-3) {
              edgeMap.set(key, { u, v, len0 });
            }
          }
        }
      }
    }
    baselines.push({
      di,
      id: d.ids[di],
      tris,
      edges: Array.from(edgeMap.values()),
    });
  }
  return baselines;
}

function bboxesOverlap(a, b) {
  return a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3];
}

function runValidate(core, job, mocCache) {
  const bundle = loadModelBundle(core, job.mocPath, mocCache);
  const { model, drawableMap, paramMap } = bundle;
  const d = model.drawables;

  resetModelToDefault(bundle);
  model.update();
  const defVis = computeVisibleMinYAndBBox(core, model);
  const pfBaselines = buildPartFootBaseline(model, drawableMap, job.partFootIds);
  const pfIndices = pfBaselines.map((b) => b.di);

  const stretchMin = job.stretchMin !== undefined ? Number(job.stretchMin) : 0.80;
  const stretchMax = job.stretchMax !== undefined ? Number(job.stretchMax) : 1.25;
  const fps = Math.max(10, Number(job.fps || 10));

  const occ = job.occlusion || {};
  const aboveIndices = (occ.above || []).filter((id) => drawableMap.has(id)).map((id) => drawableMap.get(id));
  const belowIndices = (occ.below || []).filter((id) => drawableMap.has(id)).map((id) => drawableMap.get(id));
  const belowWhenNotRaisedIndices = (occ.belowWhenNotRaised || []).filter((id) => drawableMap.has(id)).map((id) => drawableMap.get(id));
  const belowParityIndices = (occ.belowParity || []).filter((id) => drawableMap.has(id)).map((id) => drawableMap.get(id));
  const allOccCheckIndices = Array.from(
    new Set([...pfIndices, ...aboveIndices, ...belowIndices, ...belowWhenNotRaisedIndices, ...belowParityIndices])
  );

  let baseBundle = null;
  if (job.baselineMocPath && belowParityIndices.length > 0) {
    baseBundle = loadModelBundle(core, job.baselineMocPath, mocCache);
  }

  const physOutIndices = extractPhysicsOutputParamIndices(job.physicsPath, paramMap);
  const variants = physOutIndices.length > 0 ? ["neutral", "phys_min", "phys_max"] : ["neutral"];

  const extrap = job.extrapolationCheck || null;
  const extrapMin = extrap ? Number(extrap.minY) : -1840.0;
  const extrapMax = extrap ? Number(extrap.maxY) : -1755.0;
  const extrapMaxJump = extrap ? Number(extrap.maxJump) : 40.0;

  const crossArmRules = [];
  const rawCrossArm = Array.isArray(job.crossArmChecks) ? job.crossArmChecks : [];
  for (let i = 0; i < rawCrossArm.length; i++) {
    const r = rawCrossArm[i];
    if (!r || !drawableMap.has(r.aboveId)) continue;
    const aboveDi = drawableMap.get(r.aboveId);
    const belowDis = (r.belowIds || []).filter((id) => drawableMap.has(id)).map((id) => drawableMap.get(id));
    if (belowDis.length === 0) continue;
    const motionSet = Array.isArray(r.motionFilter) && r.motionFilter.length > 0 ? new Set(r.motionFilter) : null;
    const paramConds = [];
    if (r.whenParamGte && typeof r.whenParamGte === "object") {
      for (const [pid, thresh] of Object.entries(r.whenParamGte)) {
        if (paramMap.has(pid)) {
          paramConds.push({ pi: paramMap.get(pid), minVal: Number(thresh) });
        }
      }
    }
    crossArmRules.push({
      name: r.name || ("cross_arm_" + i),
      aboveDi,
      belowDis,
      motionSet,
      paramConds,
      requireOverlap: Boolean(r.requireOverlap),
    });
  }

  let totalFrames = 0;
  let nanCount = 0;
  let flippedCount = 0;
  let stretchViolations = 0;
  let orderViolations = 0;
  let crossArmViolations = 0;
  let crossArmCheckedFrames = 0;
  let minEdgeRatio = Infinity;
  let maxEdgeRatio = -Infinity;
  let pfMinY = Infinity;
  let pfMaxY = -Infinity;
  let extrapBandViolations = 0;
  let extrapJumpViolations = 0;
  let extrapMaxJumpSeen = 0.0;
  let extrapMinYSeen = Infinity;
  let extrapMaxYSeen = -Infinity;

  const samples = {
    nan: [],
    flipped: [],
    stretch: [],
    order: [],
    cross_arm: [],
    extrap_band: [],
    extrap_jump: [],
  };

  const pVals = model.parameters.values;
  const pMins = model.parameters.minimumValues;
  const pMaxs = model.parameters.maximumValues;

  const motions = job.motions || [];
  const motionSummaries = [];

  for (let mi = 0; mi < motions.length; mi++) {
    const mSpec = motions[mi];
    const mName = typeof mSpec === "string" ? mSpec : mSpec.name;
    const mPath = typeof mSpec === "string" ? mSpec : mSpec.path;
    const motion = parseMotionJson(mPath);

    const times = [];
    if (motion.duration <= 0) {
      times.push(0.0);
    } else {
      const steps = Math.max(1, Math.ceil(motion.duration * fps));
      for (let k = 0; k <= steps; k++) {
        times.push(k === steps ? motion.duration : Math.min(motion.duration, k / fps));
      }
    }

    let mFrames = 0;
    for (let vi = 0; vi < variants.length; vi++) {
      const vName = variants[vi];
      let prevExtrapMinY = null;

      for (let ti = 0; ti < times.length; ti++) {
        const t = times[ti];
        resetModelToDefault(bundle);
        applyMotionAtTime(bundle, motion, t);

        if (vName === "phys_min") {
          for (let p = 0; p < physOutIndices.length; p++) {
            const pi = physOutIndices[p];
            pVals[pi] = pMins[pi];
          }
        } else if (vName === "phys_max") {
          for (let p = 0; p < physOutIndices.length; p++) {
            const pi = physOutIndices[p];
            pVals[pi] = pMaxs[pi];
          }
        }
        model.update();
        totalFrames++;
        mFrames++;

        // 1. Check NaN / Infinity across ALL drawables
        for (let i = 0; i < d.count; i++) {
          const vp = d.vertexPositions[i];
          const n2 = d.vertexCounts[i] * 2;
          for (let k = 0; k < n2; k++) {
            if (!Number.isFinite(vp[k])) {
              nanCount++;
              if (samples.nan.length < 10) {
                samples.nan.push({ motion: mName, variant: vName, t, drawable: d.ids[i], coordIndex: k });
              }
            }
          }
        }

        // 2. Check PartFoot flipped triangles, edge stretch, and PartFoot minY
        let framePfMinY = Infinity;
        for (let bi = 0; bi < pfBaselines.length; bi++) {
          const base = pfBaselines[bi];
          const di = base.di;
          if (!core.Utils.hasIsVisibleBit(d.dynamicFlags[di]) || d.opacities[di] <= 0.001) {
            continue;
          }
          const vp = d.vertexPositions[di];
          const tris = base.tris;
          for (let k = 0; k < tris.length; k++) {
            const tr = tris[k];
            const xa = vp[2 * tr.a], ya = vp[2 * tr.a + 1];
            const xb = vp[2 * tr.b], yb = vp[2 * tr.b + 1];
            const xc = vp[2 * tr.c], yc = vp[2 * tr.c + 1];
            const area = 0.5 * ((xb - xa) * (yc - ya) - (xc - xa) * (yb - ya));
            if (area * tr.sign <= 0) {
              flippedCount++;
              if (samples.flipped.length < 10) {
                samples.flipped.push({
                  motion: mName, variant: vName, t, drawable: base.id,
                  tri: [tr.a, tr.b, tr.c], area0: tr.area0, area,
                });
              }
            }
          }
          const edges = base.edges;
          for (let k = 0; k < edges.length; k++) {
            const e = edges[k];
            const dx = vp[2 * e.v] - vp[2 * e.u];
            const dy = vp[2 * e.v + 1] - vp[2 * e.u + 1];
            const ratio = Math.hypot(dx, dy) / e.len0;
            if (ratio < minEdgeRatio) minEdgeRatio = ratio;
            if (ratio > maxEdgeRatio) maxEdgeRatio = ratio;
            if (ratio < stretchMin || ratio > stretchMax) {
              stretchViolations++;
              if (samples.stretch.length < 10) {
                samples.stretch.push({
                  motion: mName, variant: vName, t, drawable: base.id,
                  edge: [e.u, e.v], ratio: Number(ratio.toFixed(4)),
                });
              }
            }
          }
          const bb = computeActiveBBoxFast(vp, d.indices[di]);
          if (bb && bb[1] < framePfMinY) {
            framePfMinY = bb[1];
          }
        }

        if (Number.isFinite(framePfMinY)) {
          if (framePfMinY < pfMinY) pfMinY = framePfMinY;
          if (framePfMinY > pfMaxY) pfMaxY = framePfMinY;
          if (extrap) {
            if (framePfMinY < extrapMinYSeen) extrapMinYSeen = framePfMinY;
            if (framePfMinY > extrapMaxYSeen) extrapMaxYSeen = framePfMinY;
            if (framePfMinY < extrapMin || framePfMinY > extrapMax) {
              extrapBandViolations++;
              if (samples.extrap_band.length < 10) {
                samples.extrap_band.push({
                  motion: mName, variant: vName, t: Number(t.toFixed(3)),
                  minY: Number(framePfMinY.toFixed(2)),
                });
              }
            }
            if (prevExtrapMinY !== null) {
              const jump = Math.abs(framePfMinY - prevExtrapMinY);
              if (jump > extrapMaxJumpSeen) extrapMaxJumpSeen = jump;
              if (jump > extrapMaxJump) {
                extrapJumpViolations++;
                if (samples.extrap_jump.length < 10) {
                  samples.extrap_jump.push({
                    motion: mName, variant: vName, t: Number(t.toFixed(3)),
                    prevMinY: Number(prevExtrapMinY.toFixed(2)),
                    minY: Number(framePfMinY.toFixed(2)),
                    jump: Number(jump.toFixed(2)),
                  });
                }
              }
            }
            prevExtrapMinY = framePfMinY;
          }
        }

        // 3. Check §3.2 occlusion renderOrder on overlapping visible drawables
        if (
          pfIndices.length > 0 &&
          (aboveIndices.length > 0 || belowIndices.length > 0 || belowWhenNotRaisedIndices.length > 0 || belowParityIndices.length > 0)
        ) {
          let baseRenderOrders = null;
          if (baseBundle) {
            resetModelToDefault(baseBundle);
            applyMotionAtTime(baseBundle, motion, t);
            const bpVals = baseBundle.model.parameters.values;
            const bpMins = baseBundle.model.parameters.minimumValues;
            const bpMaxs = baseBundle.model.parameters.maximumValues;
            if (vName === "phys_min") {
              for (let p = 0; p < physOutIndices.length; p++) {
                const pi = physOutIndices[p];
                if (pi < baseBundle.model.parameters.count) bpVals[pi] = bpMins[pi];
              }
            } else if (vName === "phys_max") {
              for (let p = 0; p < physOutIndices.length; p++) {
                const pi = physOutIndices[p];
                if (pi < baseBundle.model.parameters.count) bpVals[pi] = bpMaxs[pi];
              }
            }
            baseBundle.model.update();
            baseRenderOrders = baseBundle.model.drawables.renderOrders;
          }
          const bbCache = new Map();
          for (let k = 0; k < allOccCheckIndices.length; k++) {
            const di = allOccCheckIndices[k];
            if (!core.Utils.hasIsVisibleBit(d.dynamicFlags[di]) || d.opacities[di] <= 0.001) {
              continue;
            }
            const bb = computeActiveBBoxFast(d.vertexPositions[di], d.indices[di]);
            if (bb) bbCache.set(di, bb);
          }
          for (let p = 0; p < pfIndices.length; p++) {
            const pdi = pfIndices[p];
            const pbb = bbCache.get(pdi);
            if (!pbb) continue;
            const pro = d.renderOrders[pdi];
            const pdo = d.drawOrders[pdi];
            for (let a = 0; a < aboveIndices.length; a++) {
              const adi = aboveIndices[a];
              const abb = bbCache.get(adi);
              if (!abb) continue;
              if (bboxesOverlap(pbb, abb) && d.renderOrders[adi] <= pro) {
                orderViolations++;
                if (samples.order.length < 10) {
                  samples.order.push({
                    motion: mName, variant: vName, t,
                    relation: "above", other: d.ids[adi], otherRO: d.renderOrders[adi],
                    partFoot: d.ids[pdi], pfRO: pro,
                  });
                }
              }
            }
            for (let b = 0; b < belowIndices.length; b++) {
              const bdi = belowIndices[b];
              const bbb = bbCache.get(bdi);
              if (!bbb) continue;
              if (bboxesOverlap(pbb, bbb) && d.renderOrders[bdi] >= pro) {
                orderViolations++;
                if (samples.order.length < 10) {
                  samples.order.push({
                    motion: mName, variant: vName, t,
                    relation: "below", other: d.ids[bdi], otherRO: d.renderOrders[bdi],
                    partFoot: d.ids[pdi], pfRO: pro,
                  });
                }
              }
            }
            for (let b = 0; b < belowWhenNotRaisedIndices.length; b++) {
              const bdi = belowWhenNotRaisedIndices[b];
              const bbb = bbCache.get(bdi);
              if (!bbb) continue;
              // Motion-animated arm drawOrder: when arm DO is below leg DO (not raised in front), RO must be < pfRO
              if (d.drawOrders[bdi] < pdo && bboxesOverlap(pbb, bbb) && d.renderOrders[bdi] >= pro) {
                orderViolations++;
                if (samples.order.length < 10) {
                  samples.order.push({
                    motion: mName, variant: vName, t,
                    relation: "below_not_raised", other: d.ids[bdi], otherRO: d.renderOrders[bdi],
                    partFoot: d.ids[pdi], pfRO: pro,
                  });
                }
              }
            }
            if (baseRenderOrders) {
              const basePfRo = baseRenderOrders[pdi];
              for (let b = 0; b < belowParityIndices.length; b++) {
                const bdi = belowParityIndices[b];
                const bbb = bbCache.get(bdi);
                if (!bbb) continue;
                if (baseRenderOrders[bdi] < basePfRo && bboxesOverlap(pbb, bbb) && d.renderOrders[bdi] >= pro) {
                  orderViolations++;
                  if (samples.order.length < 10) {
                    samples.order.push({
                      motion: mName, variant: vName, t,
                      relation: "below_parity", other: d.ids[bdi], otherRO: d.renderOrders[bdi],
                      partFoot: d.ids[pdi], pfRO: pro,
                    });
                  }
                }
              }
            }
          }
        }

        // 4. Check explicit cross-arm drawOrder/renderOrder rules (e.g. Bath ArtMesh18 > ArtMesh17 & PartHandR)
        if (crossArmRules.length > 0) {
          for (let ri = 0; ri < crossArmRules.length; ri++) {
            const rule = crossArmRules[ri];
            if (rule.motionSet && !rule.motionSet.has(mName)) continue;
            let paramsMatch = true;
            for (let ci = 0; ci < rule.paramConds.length; ci++) {
              const cond = rule.paramConds[ci];
              if (pVals[cond.pi] < cond.minVal) {
                paramsMatch = false;
                break;
              }
            }
            if (!paramsMatch) continue;
            const adi = rule.aboveDi;
            if (!core.Utils.hasIsVisibleBit(d.dynamicFlags[adi]) || d.opacities[adi] <= 0.001) {
              continue;
            }
            crossArmCheckedFrames++;
            const aro = d.renderOrders[adi];
            const abb = rule.requireOverlap ? computeActiveBBoxFast(d.vertexPositions[adi], d.indices[adi]) : null;
            for (let bi = 0; bi < rule.belowDis.length; bi++) {
              const bdi = rule.belowDis[bi];
              if (!core.Utils.hasIsVisibleBit(d.dynamicFlags[bdi]) || d.opacities[bdi] <= 0.001) {
                continue;
              }
              if (rule.requireOverlap) {
                if (!abb) continue;
                const bbb = computeActiveBBoxFast(d.vertexPositions[bdi], d.indices[bdi]);
                if (!bbb || !bboxesOverlap(abb, bbb)) continue;
              }
              if (aro <= d.renderOrders[bdi]) {
                crossArmViolations++;
                if (samples.cross_arm.length < 10) {
                  samples.cross_arm.push({
                    rule: rule.name,
                    motion: mName,
                    variant: vName,
                    t: Number(t.toFixed(3)),
                    above: d.ids[adi],
                    aboveDO: d.drawOrders[adi],
                    aboveRO: aro,
                    below: d.ids[bdi],
                    belowDO: d.drawOrders[bdi],
                    belowRO: d.renderOrders[bdi],
                  });
                }
              }
            }
          }
        }
      }
    }
    motionSummaries.push({ name: mName, duration: motion.duration, samples_per_variant: times.length, frames: mFrames });
  }

  const result = {
    ok: true,
    mode: "validate",
    mocPath: job.mocPath,
    min_y_default: defVis.min_y,
    min_y_drawable: defVis.min_y_drawable,
    visible_bbox_default: defVis.visible_bbox,
    partfoot_drawables: pfBaselines.map((b) => ({ id: b.id, real_tris: b.tris.length, real_edges: b.edges.length })),
    physics_output_params: physOutIndices.map((pi) => model.parameters.ids[pi]),
    variants,
    motions_checked: motions.length,
    frames: totalFrames,
    nan: nanCount,
    flipped: flippedCount,
    stretch_violations: stretchViolations,
    order_violations: orderViolations,
    cross_arm_violations: crossArmViolations,
    cross_arm_checked_frames: crossArmCheckedFrames,
    stretch_bounds: [stretchMin, stretchMax],
    min_edge_ratio: Number.isFinite(minEdgeRatio) ? Number(minEdgeRatio.toFixed(5)) : null,
    max_edge_ratio: Number.isFinite(maxEdgeRatio) ? Number(maxEdgeRatio.toFixed(5)) : null,
    partfoot_min_y_range: Number.isFinite(pfMinY) ? [Number(pfMinY.toFixed(2)), Number(pfMaxY.toFixed(2))] : null,
    samples,
    motion_summaries: motionSummaries,
  };

  if (extrap) {
    result.extrapolation = {
      band: [extrapMin, extrapMax],
      max_jump_limit: extrapMaxJump,
      min_y_seen: Number.isFinite(extrapMinYSeen) ? Number(extrapMinYSeen.toFixed(2)) : null,
      max_y_seen: Number.isFinite(extrapMaxYSeen) ? Number(extrapMaxYSeen.toFixed(2)) : null,
      max_jump_seen: Number(extrapMaxJumpSeen.toFixed(2)),
      band_violations: extrapBandViolations,
      jump_violations: extrapJumpViolations,
    };
  }
  return result;
}

// ------------------------- MODE: render -------------------------
function loadTextureSpec(spec, texCache) {
  const key = spec.cacheKey || spec.rgbaPath;
  if (texCache && key && texCache.has(key)) {
    return texCache.get(key);
  }
  if (!spec.rgbaPath) {
    throw new Error("Texture spec missing rgbaPath (or cached cacheKey): " + JSON.stringify(spec));
  }
  const raw = readBinaryExact(spec.rgbaPath);
  const w = Number(spec.width);
  const h = Number(spec.height);
  if (raw.length !== w * h * 4) {
    throw new Error("Texture byte size mismatch for " + spec.rgbaPath + ": got " + raw.length + ", expected " + (w * h * 4));
  }
  const tex = { width: w, height: h, data: raw };
  if (texCache && key) {
    texCache.set(key, tex);
  }
  return tex;
}

function rasterizeMaskInto(maskBuf, bx0, by0, bw, bh, sxArr, syArr, uv, idx, tex, opacity) {
  const texW = tex.width;
  const texH = tex.height;
  const texData = tex.data;
  const inv255 = 1.0 / 255.0;
  const nIdx = idx.length;

  for (let t = 0; t + 2 < nIdx; t += 3) {
    const i0 = idx[t], i1 = idx[t + 1], i2 = idx[t + 2];
    if (i0 === i1 || i1 === i2 || i0 === i2) continue;
    const x0 = sxArr[i0], y0 = syArr[i0];
    const x1 = sxArr[i1], y1 = syArr[i1];
    const x2 = sxArr[i2], y2 = syArr[i2];
    let area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
    if (area > -1e-6 && area < 1e-6) continue;

    let ax = x0, ay = y0, bx = x1, by = y1, cx = x2, cy = y2;
    let au = uv[2 * i0], av = 1.0 - uv[2 * i0 + 1];
    let bu = uv[2 * i1], bv = 1.0 - uv[2 * i1 + 1];
    let cu = uv[2 * i2], cv = 1.0 - uv[2 * i2 + 1];
    if (area < 0) {
      area = -area;
      const tx = bx; bx = cx; cx = tx;
      const ty = by; by = cy; cy = ty;
      const tu = bu; bu = cu; cu = tu;
      const tv = bv; bv = cv; cv = tv;
    }
    const invArea = 1.0 / area;

    const minX = Math.max(bx0, Math.floor(Math.min(ax, bx, cx)));
    const maxX = Math.min(bx0 + bw - 1, Math.ceil(Math.max(ax, bx, cx)) - 1);
    const minY = Math.max(by0, Math.floor(Math.min(ay, by, cy)));
    const maxY = Math.min(by0 + bh - 1, Math.ceil(Math.max(ay, by, cy)) - 1);
    if (minX > maxX || minY > maxY) continue;

    const dx12 = by - cy, dy12 = cx - bx;
    const dx20 = cy - ay, dy20 = ax - cx;
    const dx01 = ay - by, dy01 = bx - ax;

    for (let py = minY; py <= maxY; py++) {
      const cyP = py + 0.5;
      const rowOff = (py - by0) * bw;
      for (let px = minX; px <= maxX; px++) {
        const cxP = px + 0.5;
        const w0 = (cxP - cx) * dx12 + (cyP - cy) * dy12;
        if (w0 < -1e-6) continue;
        const w1 = (cxP - ax) * dx20 + (cyP - ay) * dy20;
        if (w1 < -1e-6) continue;
        const w2 = (cxP - bx) * dx01 + (cyP - by) * dy01;
        if (w2 < -1e-6) continue;

        const l0 = w0 * invArea;
        const l1 = w1 * invArea;
        const l2 = w2 * invArea;
        const u = l0 * au + l1 * bu + l2 * cu;
        const v = l0 * av + l1 * bv + l2 * cv;

        let fx = u * texW - 0.5;
        let fy = v * texH - 0.5;
        if (fx < 0) fx = 0; else if (fx > texW - 1) fx = texW - 1;
        if (fy < 0) fy = 0; else if (fy > texH - 1) fy = texH - 1;
        const ix0 = fx | 0;
        const iy0 = fy | 0;
        const ix1 = ix0 + 1 < texW ? ix0 + 1 : ix0;
        const iy1 = iy0 + 1 < texH ? iy0 + 1 : iy0;
        const txF = fx - ix0;
        const tyF = fy - iy0;

        const p00 = (iy0 * texW + ix0) * 4 + 3;
        const p10 = (iy0 * texW + ix1) * 4 + 3;
        const p01 = (iy1 * texW + ix0) * 4 + 3;
        const p11 = (iy1 * texW + ix1) * 4 + 3;
        const a0 = texData[p00] + (texData[p10] - texData[p00]) * txF;
        const a1 = texData[p01] + (texData[p11] - texData[p01]) * txF;
        const ma = (a0 + (a1 - a0) * tyF) * inv255 * opacity;
        if (ma > 0) {
          const mOff = rowOff + (px - bx0);
          maskBuf[mOff] = 1.0 - (1.0 - maskBuf[mOff]) * (1.0 - ma);
        }
      }
    }
  }
}

function drawLineRgba(outBuf, width, height, x0, y0, x1, y1, color) {
  let ix0 = Math.round(x0);
  let iy0 = Math.round(y0);
  const ix1 = Math.round(x1);
  const iy1 = Math.round(y1);
  const dx = Math.abs(ix1 - ix0);
  const dy = -Math.abs(iy1 - iy0);
  const sx = ix0 < ix1 ? 1 : -1;
  const sy = iy0 < iy1 ? 1 : -1;
  let err = dx + dy;
  const cr = color[0], cg = color[1], cb = color[2], ca = color[3] / 255.0;
  const invCa = 1.0 - ca;
  for (let steps = 0; steps < 8192; steps++) {
    if (ix0 >= 0 && ix0 < width && iy0 >= 0 && iy0 < height) {
      const off = (iy0 * width + ix0) * 4;
      outBuf[off] = Math.min(255, Math.floor(cr * ca + outBuf[off] * invCa + 0.5));
      outBuf[off + 1] = Math.min(255, Math.floor(cg * ca + outBuf[off + 1] * invCa + 0.5));
      outBuf[off + 2] = Math.min(255, Math.floor(cb * ca + outBuf[off + 2] * invCa + 0.5));
      outBuf[off + 3] = Math.min(255, Math.floor(255 * (ca + (outBuf[off + 3] / 255.0) * invCa) + 0.5));
    }
    if (ix0 === ix1 && iy0 === iy1) break;
    const e2 = 2 * err;
    if (e2 >= dy) { err += dy; ix0 += sx; }
    if (e2 <= dx) { err += dx; iy0 += sy; }
  }
}

function runRender(core, job, texCache, mocCache) {
  const bundle = loadModelBundle(core, job.mocPath, mocCache);
  const { model } = bundle;
  const d = model.drawables;

  resetModelToDefault(bundle);
  if (job.motionPath) {
    const motion = parseMotionJson(job.motionPath);
    const t = resolveMotionTime(motion, job.time);
    applyMotionAtTime(bundle, motion, t);
  }
  applyOverrides(bundle, job.paramOverrides, job.partOpacityOverrides);
  model.update();

  const visInfo = computeVisibleMinYAndBBox(core, model);
  const textures = (job.textures || []).map((spec) => loadTextureSpec(spec, texCache));

  const width = Number(job.width || 360);
  const height = Number(job.height || 540);
  const vpSpec = job.viewport || {};
  const xMin = vpSpec.xMin !== undefined ? Number(vpSpec.xMin) : -1500.0;
  const xMax = vpSpec.xMax !== undefined ? Number(vpSpec.xMax) : 1500.0;
  const yMin = vpSpec.yMin !== undefined ? Number(vpSpec.yMin) : -2250.0;
  const yMax = vpSpec.yMax !== undefined ? Number(vpSpec.yMax) : 2250.0;
  const dyShift = vpSpec.dy !== undefined ? Number(vpSpec.dy) : 0.0;

  const scaleX = width / (xMax - xMin);
  const scaleY = height / (yMax - yMin);

  const bg = job.background || [0, 0, 0, 0];
  const bgA = bg[3] / 255.0;
  const bgPR = (bg[0] / 255.0) * bgA;
  const bgPG = (bg[1] / 255.0) * bgA;
  const bgPB = (bg[2] / 255.0) * bgA;

  // Premultiplied float RGBA framebuffer
  const fb = new Float32Array(width * height * 4);
  if (bgA > 0) {
    for (let p = 0; p < width * height; p++) {
      const off = p * 4;
      fb[off] = bgPR;
      fb[off + 1] = bgPG;
      fb[off + 2] = bgPB;
      fb[off + 3] = bgA;
    }
  }

  const onlySet = Array.isArray(job.onlyDrawables) ? new Set(job.onlyDrawables) : null;
  const excludeSet = Array.isArray(job.excludeDrawables) ? new Set(job.excludeDrawables) : null;

  // Project all drawable vertices once into screen coordinates
  const sxAll = new Array(d.count);
  const syAll = new Array(d.count);
  for (let i = 0; i < d.count; i++) {
    const vCount = d.vertexCounts[i];
    const vp = d.vertexPositions[i];
    const sx = new Float32Array(vCount);
    const sy = new Float32Array(vCount);
    for (let v = 0; v < vCount; v++) {
      sx[v] = (vp[2 * v] - xMin) * scaleX;
      sy[v] = (yMax - (vp[2 * v + 1] + dyShift)) * scaleY;
    }
    sxAll[i] = sx;
    syAll[i] = sy;
  }

  // Sort drawables by renderOrder ascending (tie-break by drawable index)
  const order = [];
  for (let i = 0; i < d.count; i++) {
    if (!core.Utils.hasIsVisibleBit(d.dynamicFlags[i])) continue;
    const op = d.opacities[i];
    if (op <= 1e-4) continue;
    const ti = d.textureIndices[i];
    if (ti < 0 || ti >= textures.length) continue;
    if (d.indexCounts[i] < 3) continue;
    const id = d.ids[i];
    if (onlySet && !onlySet.has(id)) continue;
    if (excludeSet && excludeSet.has(id)) continue;
    order.push(i);
  }
  order.sort((a, b) => (d.renderOrders[a] - d.renderOrders[b]) || (a - b));

  const inv255 = 1.0 / 255.0;
  const inv255Sq = inv255 * inv255;
  const multColors = d.multiplyColors;
  const screenColors = d.screenColors;
  let drawablesRendered = 0;

  for (let oi = 0; oi < order.length; oi++) {
    const di = order[oi];
    const op = d.opacities[di];
    const tex = textures[d.textureIndices[di]];
    const texW = tex.width;
    const texH = tex.height;
    const texData = tex.data;
    const sxArr = sxAll[di];
    const syArr = syAll[di];
    const uv = d.vertexUvs[di];
    const idx = d.indices[di];
    const nIdx = idx.length;
    const cFlags = d.constantFlags[di];
    const isAdditive = core.Utils.hasBlendAdditiveBit(cFlags);
    const isMultiply = core.Utils.hasBlendMultiplicativeBit(cFlags);
    const isInvertedMask = core.Utils.hasIsInvertedMaskBit(cFlags);

    // Optional multiply/screen color tint
    let mr = 1.0, mg = 1.0, mb = 1.0;
    let srC = 0.0, sgC = 0.0, sbC = 0.0;
    if (multColors && multColors.length >= (di + 1) * 4) {
      mr = multColors[4 * di];
      mg = multColors[4 * di + 1];
      mb = multColors[4 * di + 2];
    }
    if (screenColors && screenColors.length >= (di + 1) * 4) {
      srC = screenColors[4 * di];
      sgC = screenColors[4 * di + 1];
      sbC = screenColors[4 * di + 2];
    }
    const hasColorMod = (mr !== 1.0 || mg !== 1.0 || mb !== 1.0 || srC !== 0.0 || sgC !== 0.0 || sbC !== 0.0);

    // Optional alpha clipping mask
    const mc = d.maskCounts[di];
    let maskBuf = null;
    let maskBx0 = 0, maskBy0 = 0, maskBw = 0, maskBh = 0;
    if (mc > 0 && d.masks[di]) {
      let dMinX = width, dMaxX = -1, dMinY = height, dMaxY = -1;
      for (let t = 0; t + 2 < nIdx; t += 3) {
        const a = idx[t], b = idx[t + 1], c = idx[t + 2];
        if (a === b || b === c || a === c) continue;
        for (const vi of [a, b, c]) {
          const sx = sxArr[vi], sy = syArr[vi];
          if (sx < dMinX) dMinX = sx;
          if (sx > dMaxX) dMaxX = sx;
          if (sy < dMinY) dMinY = sy;
          if (sy > dMaxY) dMaxY = sy;
        }
      }
      maskBx0 = Math.max(0, Math.floor(dMinX));
      maskBy0 = Math.max(0, Math.floor(dMinY));
      const maskBx1 = Math.min(width - 1, Math.ceil(dMaxX));
      const maskBy1 = Math.min(height - 1, Math.ceil(dMaxY));
      if (maskBx0 > maskBx1 || maskBy0 > maskBy1) continue;
      maskBw = maskBx1 - maskBx0 + 1;
      maskBh = maskBy1 - maskBy0 + 1;
      maskBuf = new Float32Array(maskBw * maskBh);
      const maskArr = d.masks[di];
      for (let m = 0; m < mc; m++) {
        const mdi = maskArr[m];
        if (mdi < 0 || mdi >= d.count) continue;
        const mTi = d.textureIndices[mdi];
        if (mTi < 0 || mTi >= textures.length) continue;
        const mOp = d.opacities[mdi];
        if (mOp <= 1e-4) continue;
        rasterizeMaskInto(maskBuf, maskBx0, maskBy0, maskBw, maskBh, sxAll[mdi], syAll[mdi], d.vertexUvs[mdi], d.indices[mdi], textures[mTi], mOp);
      }
      if (isInvertedMask) {
        for (let p = 0; p < maskBuf.length; p++) {
          maskBuf[p] = 1.0 - maskBuf[p];
        }
      }
    }

    drawablesRendered++;
    for (let t = 0; t + 2 < nIdx; t += 3) {
      const i0 = idx[t], i1 = idx[t + 1], i2 = idx[t + 2];
      if (i0 === i1 || i1 === i2 || i0 === i2) continue;

      let ax = sxArr[i0], ay = syArr[i0];
      let bx = sxArr[i1], by = syArr[i1];
      let cx = sxArr[i2], cy = syArr[i2];
      let area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay);
      if (area > -1e-6 && area < 1e-6) continue;

      let au = uv[2 * i0], av = 1.0 - uv[2 * i0 + 1];
      let bu = uv[2 * i1], bv = 1.0 - uv[2 * i1 + 1];
      let cu = uv[2 * i2], cv = 1.0 - uv[2 * i2 + 1];
      if (area < 0) {
        area = -area;
        const tx = bx; bx = cx; cx = tx;
        const ty = by; by = cy; cy = ty;
        const tu = bu; bu = cu; cu = tu;
        const tv = bv; bv = cv; cv = tv;
      }
      const invArea = 1.0 / area;

      const minX = Math.max(0, Math.floor(Math.min(ax, bx, cx)));
      const maxX = Math.min(width - 1, Math.ceil(Math.max(ax, bx, cx)) - 1);
      const minY = Math.max(0, Math.floor(Math.min(ay, by, cy)));
      const maxY = Math.min(height - 1, Math.ceil(Math.max(ay, by, cy)) - 1);
      if (minX > maxX || minY > maxY) continue;

      const dx12 = by - cy, dy12 = cx - bx;
      const dx20 = cy - ay, dy20 = ax - cx;
      const dx01 = ay - by, dy01 = bx - ax;

      for (let py = minY; py <= maxY; py++) {
        const cyP = py + 0.5;
        const fbRow = py * width;
        const mRow = maskBuf ? (py - maskBy0) * maskBw : 0;
        for (let px = minX; px <= maxX; px++) {
          const cxP = px + 0.5;
          const w0 = (cxP - cx) * dx12 + (cyP - cy) * dy12;
          if (w0 < -1e-6) continue;
          const w1 = (cxP - ax) * dx20 + (cyP - ay) * dy20;
          if (w1 < -1e-6) continue;
          const w2 = (cxP - bx) * dx01 + (cyP - by) * dy01;
          if (w2 < -1e-6) continue;

          let maskA = 1.0;
          if (maskBuf) {
            maskA = maskBuf[mRow + (px - maskBx0)];
            if (maskA <= 1e-4) continue;
          }

          const l0 = w0 * invArea;
          const l1 = w1 * invArea;
          const l2 = w2 * invArea;
          const u = l0 * au + l1 * bu + l2 * cu;
          const v = l0 * av + l1 * bv + l2 * cv;

          let fx = u * texW - 0.5;
          let fy = v * texH - 0.5;
          if (fx < 0) fx = 0; else if (fx > texW - 1) fx = texW - 1;
          if (fy < 0) fy = 0; else if (fy > texH - 1) fy = texH - 1;
          const ix0 = fx | 0;
          const iy0 = fy | 0;
          const ix1 = ix0 + 1 < texW ? ix0 + 1 : ix0;
          const iy1 = iy0 + 1 < texH ? iy0 + 1 : iy0;
          const txF = fx - ix0;
          const tyF = fy - iy0;
          const itx = 1.0 - txF;
          const ity = 1.0 - tyF;

          const p00 = (iy0 * texW + ix0) * 4;
          const p10 = (iy0 * texW + ix1) * 4;
          const p01 = (iy1 * texW + ix0) * 4;
          const p11 = (iy1 * texW + ix1) * 4;

          const a00 = texData[p00 + 3];
          const a10 = texData[p10 + 3];
          const a01 = texData[p01 + 3];
          const a11 = texData[p11 + 3];
          if ((a00 | a10 | a01 | a11) === 0) continue;

          const w00 = itx * ity;
          const w10 = txF * ity;
          const w01 = itx * tyF;
          const w11 = txF * tyF;

          // Premultiplied bilinear interpolation avoids dark fringes at alpha boundaries
          const texA = (a00 * w00 + a10 * w10 + a01 * w01 + a11 * w11) * inv255;
          if (texA <= 1e-5) continue;

          const wa00 = w00 * a00, wa10 = w10 * a10, wa01 = w01 * a01, wa11 = w11 * a11;
          let pr = (texData[p00] * wa00 + texData[p10] * wa10 + texData[p01] * wa01 + texData[p11] * wa11) * inv255Sq;
          let pg = (texData[p00 + 1] * wa00 + texData[p10 + 1] * wa10 + texData[p01 + 1] * wa01 + texData[p11 + 1] * wa11) * inv255Sq;
          let pb = (texData[p00 + 2] * wa00 + texData[p10 + 2] * wa10 + texData[p01 + 2] * wa01 + texData[p11 + 2] * wa11) * inv255Sq;

          if (hasColorMod) {
            const invTa = 1.0 / texA;
            let cr = clamp(pr * invTa * mr, 0.0, 1.0);
            let cg = clamp(pg * invTa * mg, 0.0, 1.0);
            let cb = clamp(pb * invTa * mb, 0.0, 1.0);
            cr = cr + srC - cr * srC;
            cg = cg + sgC - cg * sgC;
            cb = cb + sbC - cb * sbC;
            pr = cr * texA;
            pg = cg * texA;
            pb = cb * texA;
          }

          const factor = op * maskA;
          const sa = texA * factor;
          const sr = pr * factor;
          const sg = pg * factor;
          const sb = pb * factor;
          const off = (fbRow + px) * 4;

          if (isAdditive) {
            fb[off] = Math.min(1.0, fb[off] + sr);
            fb[off + 1] = Math.min(1.0, fb[off + 1] + sg);
            fb[off + 2] = Math.min(1.0, fb[off + 2] + sb);
            fb[off + 3] = Math.min(1.0, fb[off + 3] + sa * (1.0 - fb[off + 3]));
          } else if (isMultiply) {
            const invSa = 1.0 - sa;
            fb[off] = fb[off] * (invSa + sr);
            fb[off + 1] = fb[off + 1] * (invSa + sg);
            fb[off + 2] = fb[off + 2] * (invSa + sb);
            // Multiply leaves destination alpha unchanged unless background is transparent
          } else {
            const invSa = 1.0 - sa;
            fb[off] = sr + fb[off] * invSa;
            fb[off + 1] = sg + fb[off + 1] * invSa;
            fb[off + 2] = sb + fb[off + 2] * invSa;
            fb[off + 3] = sa + fb[off + 3] * invSa;
          }
        }
      }
    }
  }

  // Quantize premultiplied float RGBA -> straight uint8 RGBA deterministically
  const outBuf = new Uint8Array(width * height * 4);
  const npix = width * height;
  for (let p = 0; p < npix; p++) {
    const off = p * 4;
    const a = fb[off + 3];
    if (a <= 1e-6) {
      outBuf[off] = 0;
      outBuf[off + 1] = 0;
      outBuf[off + 2] = 0;
      outBuf[off + 3] = 0;
    } else {
      const invA = 1.0 / a;
      let r = fb[off] * invA;
      let g = fb[off + 1] * invA;
      let b = fb[off + 2] * invA;
      if (r < 0) r = 0; else if (r > 1) r = 1;
      if (g < 0) g = 0; else if (g > 1) g = 1;
      if (b < 0) b = 0; else if (b > 1) b = 1;
      const aa = a > 1 ? 1 : a;
      outBuf[off] = (r * 255.0 + 0.5) | 0;
      outBuf[off + 1] = (g * 255.0 + 0.5) | 0;
      outBuf[off + 2] = (b * 255.0 + 0.5) | 0;
      outBuf[off + 3] = (aa * 255.0 + 0.5) | 0;
    }
  }

  // Optional wireframe overlay
  if (job.wireframe && job.wireframe.enabled) {
    const wfIds = Array.isArray(job.wireframe.ids) ? new Set(job.wireframe.ids) : null;
    const wfColor = job.wireframe.color || [0, 255, 128, 200];
    for (let oi = 0; oi < order.length; oi++) {
      const di = order[oi];
      if (wfIds && !wfIds.has(d.ids[di])) continue;
      const sxArr = sxAll[di];
      const syArr = syAll[di];
      const idx = d.indices[di];
      for (let t = 0; t + 2 < idx.length; t += 3) {
        const a = idx[t], b = idx[t + 1], c = idx[t + 2];
        if (a === b || b === c || a === c) continue;
        drawLineRgba(outBuf, width, height, sxArr[a], syArr[a], sxArr[b], syArr[b], wfColor);
        drawLineRgba(outBuf, width, height, sxArr[b], syArr[b], sxArr[c], syArr[c], wfColor);
        drawLineRgba(outBuf, width, height, sxArr[c], syArr[c], sxArr[a], syArr[a], wfColor);
      }
    }
  }

  if (job.outputRgbaPath) {
    writeFile(job.outputRgbaPath, outBuf);
  }

  return {
    ok: true,
    mode: "render",
    mocPath: job.mocPath,
    width,
    height,
    outputRgbaPath: job.outputRgbaPath || null,
    min_y: visInfo.min_y,
    min_y_drawable: visInfo.min_y_drawable,
    visible_bbox: visInfo.visible_bbox,
    drawables_rendered: drawablesRendered,
  };
}

function executeJob(core, job, texCache, mocCache) {
  const mode = job.mode;
  if (mode === "inspect" || mode === "probe") {
    return runInspect(core, job, mocCache);
  }
  if (mode === "validate") {
    return runValidate(core, job, mocCache);
  }
  if (mode === "render") {
    return runRender(core, job, texCache, mocCache);
  }
  if (mode === "batch") {
    if (job.textureCache && typeof job.textureCache === "object") {
      for (const k of Object.keys(job.textureCache)) {
        const spec = Object.assign({ cacheKey: k }, job.textureCache[k]);
        loadTextureSpec(spec, texCache);
      }
    }
    const results = [];
    const subJobs = job.jobs || [];
    for (let i = 0; i < subJobs.length; i++) {
      results.push(executeJob(core, subJobs[i], texCache, mocCache));
    }
    return { ok: true, mode: "batch", count: results.length, results };
  }
  throw new Error("Unsupported cubism_headless mode: " + mode);
}

// CLI entry point (runs only when arguments are passed via `jsc -m cubism_headless.mjs -- <job.json> [out.json]`)
const cliArgs = typeof arguments !== "undefined" ? Array.from(arguments) : [];
if (cliArgs.length > 0) {
  if (cliArgs[0] === "--help" || cliArgs[0] === "-h") {
    print("Usage: jsc -m tools/task6/cubism_headless.mjs -- <job.json> [result.json]");
  } else {
    const jobPath = cliArgs[0];
    const cliOutPath = cliArgs.length > 1 ? cliArgs[1] : null;
    const job = JSON.parse(readFile(jobPath));
    const core = ensureCore(job.corePath || DEFAULT_CORE_PATH);
    const texCache = new Map();
    const mocCache = new Map();
    const result = executeJob(core, job, texCache, mocCache);
    const jsonStr = JSON.stringify(result);
    const outPath = cliOutPath || job.resultPath || null;
    if (outPath) {
      writeFile(outPath, jsonStr);
      print("TASK6_HEADLESS_OK mode=" + job.mode + " out=" + outPath);
    } else {
      print(JSON_START_MARKER);
      print(jsonStr);
      print(JSON_END_MARKER);
    }
  }
}
