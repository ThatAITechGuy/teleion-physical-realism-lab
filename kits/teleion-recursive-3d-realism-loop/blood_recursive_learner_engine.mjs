#!/usr/bin/env node
/**
 * Wave 42 — Pure-Blood Zero-Import Wasm Engine Driver (`blood_recursive_learner_engine.mjs`).
 *
 * Loads BOTH zero-import compiled Blood v0.0.28 Wasm modules in-process:
 *   1. `build/blood_recursive_learner.wasm` (3-scene zero-GPU SDF raytracer + 7-facet critic + Pareto rollback + recurrent memory)
 *   2. `vendor_wasm/blood_guard_v3.wasm` (AP-R17..R22 physical realism critic)
 * Also verifies `vendor_wasm/blood_optics_v2.wasm` has 0 imports & valid Wasm magic.
 *
 * Executes Pass 0 -> Pass N across 3 distinct non-monoculture Flagship 3D scenes:
 *   - Flagship 1 (scene 0, overcast_daylight): learns h_0 -> h_1
 *   - Flagship 2 (scene 1, tactile_editorial): carries h_1 -> h_2
 *   - Flagship 3 Cold-Start (scene 2, golden_hour_exterior, use_memory=0, fresh h_0): demonstrates caught Goodhart rollback on Pass 2
 *   - Flagship 3 Recurrent Transfer (scene 2, golden_hour_exterior, use_memory=1, carries h_2): demonstrates transfer gain & 0 rollbacks
 */

import { readFile, writeFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const STYLE_IDS = {
  overcast_daylight: 0,
  golden_hour_exterior: 1,
  tactile_editorial: 2,
  wet_noir_ar: 3,
  auto: 4,
};
const STYLE_NAMES = ["overcast_daylight", "golden_hour_exterior", "tactile_editorial", "wet_noir_ar"];
const VERDICT_NAMES = ["PASS_V3", "WARN_V3", "FAIL_V3"];
const FACET_NAMES = [
  "F1_GEOM_SILHOUETTE",
  "F2_PBR_ENTROPY",
  "F3_ANTI_GLARE_AP_R17",
  "F4_THICKNESS_OPTICS",
  "F5_CONTACT_STYLE",
  "F6_PHOTO_SETPOINT",
  "F7_MACRO_STABILITY",
];

function decodeFlagMask(mask) {
  const flags = [];
  if (mask & 1) flags.push("AP_R17_EDGE_WHITE_GLARE");
  if (mask & 2) flags.push("AP_R17_HARD_HIGHLIGHT_CLIP");
  if (mask & 4) flags.push("AP_R19_UNBLURRED_MIRROR_FLOOR");
  if (mask & 8) flags.push("AP_R22_WEAK_CONTACT_GROUNDING");
  if (mask & 16) flags.push("AP_R18_PAPER_THIN_OR_MILKY_OPTICS");
  if (mask & 32) flags.push("AP_R14_NEON_CARTOON_CHROMA");
  if (mask & 64) flags.push("AP_R21_STYLE_ENVELOPE_MISMATCH");
  return flags;
}

async function instantiateZeroImport(wasmPath) {
  const bytes = new Uint8Array(await readFile(wasmPath));
  const mod = await WebAssembly.compile(bytes);
  const imports = WebAssembly.Module.imports(mod);
  if (imports.length !== 0) {
    throw new Error(`${path.basename(wasmPath)} expected 0 imports, got ${imports.length}`);
  }
  const inst = await WebAssembly.instantiate(mod, {});
  return { bytes: bytes.byteLength, imports: 0, ex: inst.exports };
}

function makeAllocHelpers(ex) {
  return {
    alloc(n, align = 16) {
      const p = ex.blood_alloc(Math.max(16, n), align) >>> 0;
      if (!p) throw new Error(`blood_alloc(${n}) failed`);
      return p;
    },
    free(p, n) {
      if (p) ex.blood_free(p >>> 0, Math.max(16, n));
    },
    u8(p, n) {
      return new Uint8Array(ex.memory.buffer, p, n);
    },
    dv() {
      return new DataView(ex.memory.buffer);
    },
  };
}

function writeSceneParams(dv, ptr, p) {
  dv.setFloat64(ptr + 0, p.ar_damp, true);
  dv.setFloat64(ptr + 8, p.edge_feather, true);
  dv.setFloat64(ptr + 16, p.soft_knee, true);
  dv.setFloat64(ptr + 24, p.mist_density, true);
  dv.setFloat64(ptr + 32, p.roughness_floor, true);
  dv.setFloat64(ptr + 40, p.weathering_micro, true);
  dv.setFloat64(ptr + 48, p.contact_ao, true);
  dv.setFloat64(ptr + 56, p.refraction_thick, true);
}

function readSceneParams(dv, ptr) {
  return {
    ar_damp: Number(dv.getFloat64(ptr + 0, true).toFixed(4)),
    edge_feather: Number(dv.getFloat64(ptr + 8, true).toFixed(4)),
    soft_knee: Number(dv.getFloat64(ptr + 16, true).toFixed(4)),
    mist_density: Number(dv.getFloat64(ptr + 24, true).toFixed(4)),
    roughness_floor: Number(dv.getFloat64(ptr + 32, true).toFixed(4)),
    weathering_micro: Number(dv.getFloat64(ptr + 40, true).toFixed(4)),
    contact_ao: Number(dv.getFloat64(ptr + 48, true).toFixed(4)),
    refraction_thick: Number(dv.getFloat64(ptr + 56, true).toFixed(4)),
  };
}

function writeFacetVector(dv, ptr, f) {
  dv.setFloat64(ptr + 0, f.f1_geom, true);
  dv.setFloat64(ptr + 8, f.f2_pbr_entropy, true);
  dv.setFloat64(ptr + 16, f.f3_anti_glare, true);
  dv.setFloat64(ptr + 24, f.f4_thickness_optics, true);
  dv.setFloat64(ptr + 32, f.f5_contact_style, true);
  dv.setFloat64(ptr + 40, f.f6_photo_setpoint, true);
  dv.setFloat64(ptr + 48, f.f7_macro_stability, true);
  dv.setFloat64(ptr + 56, f.composite, true);
}

function readFacetVector(dv, ptr) {
  return {
    f1_geom: Number(dv.getFloat64(ptr + 0, true).toFixed(3)),
    f2_pbr_entropy: Number(dv.getFloat64(ptr + 8, true).toFixed(3)),
    f3_anti_glare: Number(dv.getFloat64(ptr + 16, true).toFixed(3)),
    f4_thickness_optics: Number(dv.getFloat64(ptr + 24, true).toFixed(3)),
    f5_contact_style: Number(dv.getFloat64(ptr + 32, true).toFixed(3)),
    f6_photo_setpoint: Number(dv.getFloat64(ptr + 40, true).toFixed(3)),
    f7_macro_stability: Number(dv.getFloat64(ptr + 48, true).toFixed(3)),
    composite: Number(dv.getFloat64(ptr + 56, true).toFixed(3)),
  };
}

function parseArgs(argv) {
  const cfg = {
    width: 480,
    height: 270,
    maxPasses: 5,
    maxFacetRegression: 3.0,
    alpha: 0.45,
    outDir: path.join(__dirname, "_tmp_raw"),
    jsonOut: path.join(__dirname, "_tmp_engine_out.json"),
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--width") cfg.width = parseInt(argv[++i], 10);
    else if (a === "--height") cfg.height = parseInt(argv[++i], 10);
    else if (a === "--max-passes") cfg.maxPasses = parseInt(argv[++i], 10);
    else if (a === "--max-facet-regression") cfg.maxFacetRegression = parseFloat(argv[++i]);
    else if (a === "--alpha") cfg.alpha = parseFloat(argv[++i]);
    else if (a === "--out-dir") cfg.outDir = argv[++i];
    else if (a === "--json-out") cfg.jsonOut = argv[++i];
  }
  return cfg;
}

async function main() {
  const cfg = parseArgs(process.argv.slice(2));
  await mkdir(cfg.outDir, { recursive: true });

  const brlMod = await instantiateZeroImport(path.join(__dirname, "build", "blood_recursive_learner.wasm"));
  const bg3Mod = await instantiateZeroImport(path.join(__dirname, "vendor_wasm", "blood_guard_v3.wasm"));
  const optMod = await instantiateZeroImport(path.join(__dirname, "vendor_wasm", "blood_optics_v2.wasm"));

  const brl = makeAllocHelpers(brlMod.ex);
  const bg3 = makeAllocHelpers(bg3Mod.ex);

  function evalGuardV3(rgbaBytes, w, h, styleName) {
    const styleId = STYLE_IDS[styleName] ?? 4;
    const n = w * h;
    const rLen = n * 4;
    const scLen = n * 5;
    const rPtr = bg3.alloc(rLen);
    const scPtr = bg3.alloc(scLen * 8);
    const cPtr = bg3.alloc(64);
    const aPtr = bg3.alloc(64);
    try {
      bg3.u8(rPtr, rLen).set(rgbaBytes);
      const t0 = performance.now();
      const rc = bg3Mod.ex.bg3_eval_physical_realism(rPtr, rLen, w | 0, h | 0, styleId | 0, scPtr, scLen, cPtr, aPtr);
      const ms = performance.now() - t0;
      if (rc !== 0) throw new Error(`bg3_eval_physical_realism rc=${rc}`);
      const dv = bg3.dv();
      const flagMask = dv.getInt32(aPtr + 52, true);
      return {
        edge_white_glare_ratio: Number(dv.getFloat64(cPtr + 0, true).toFixed(6)),
        edge_luma_p99: Number(dv.getFloat64(cPtr + 8, true).toFixed(2)),
        highlight_clip_ratio: Number(dv.getFloat64(cPtr + 16, true).toFixed(6)),
        mirror_reflection_unblurred_score: Number(dv.getFloat64(cPtr + 24, true).toFixed(3)),
        contact_grounding_score: Number(dv.getFloat64(cPtr + 32, true).toFixed(3)),
        optical_thickness_refraction_score: Number(dv.getFloat64(cPtr + 40, true).toFixed(3)),
        style_envelope_score: Number(dv.getFloat64(cPtr + 48, true).toFixed(3)),
        composite_v3_score: Number(dv.getFloat64(cPtr + 56, true).toFixed(3)),
        mean_y: Number(dv.getFloat64(aPtr + 0, true).toFixed(2)),
        luma_p05: Number(dv.getFloat64(aPtr + 8, true).toFixed(2)),
        luma_p50: Number(dv.getFloat64(aPtr + 16, true).toFixed(2)),
        luma_p95: Number(dv.getFloat64(aPtr + 24, true).toFixed(2)),
        oklab_p90: Number(dv.getFloat64(aPtr + 32, true).toFixed(5)),
        floor_spec_sharp: Number(dv.getFloat64(aPtr + 40, true).toFixed(5)),
        detected_style: STYLE_NAMES[dv.getInt32(aPtr + 48, true)] ?? "wet_noir_ar",
        flag_mask: flagMask,
        flags: decodeFlagMask(flagMask),
        dark_monoculture_flag: dv.getInt32(aPtr + 56, true) !== 0,
        verdict: VERDICT_NAMES[dv.getInt32(aPtr + 60, true)] ?? "FAIL_V3",
        blood_wasm_ms: Number(ms.toFixed(2)),
      };
    } finally {
      bg3.free(rPtr, rLen);
      bg3.free(scPtr, scLen * 8);
      bg3.free(cPtr, 64);
      bg3.free(aPtr, 64);
    }
  }

  function renderAndEval(sceneId, w, h, params, seed, styleName) {
    const rLen = w * h * 4;
    const pPtr = brl.alloc(64);
    const rPtr = brl.alloc(rLen);
    const extPtr = brl.alloc(64);
    const fvPtr = brl.alloc(64);
    const mtPtr = brl.alloc(32);
    try {
      writeSceneParams(brl.dv(), pPtr, params);
      const t0 = performance.now();
      const rc1 = brlMod.ex.brl_render_flagship_scene(sceneId | 0, w | 0, h | 0, pPtr, seed >>> 0, rPtr, rLen);
      const renderMs = performance.now() - t0;
      if (rc1 !== 0) throw new Error(`brl_render_flagship_scene rc=${rc1}`);
      const rgba = new Uint8Array(rLen);
      rgba.set(brl.u8(rPtr, rLen));

      const g3 = evalGuardV3(rgba, w, h, styleName);
      const dv = brl.dv();
      dv.setFloat64(extPtr + 0, g3.composite_v3_score, true);
      dv.setFloat64(extPtr + 8, g3.edge_white_glare_ratio, true);
      dv.setFloat64(extPtr + 16, g3.highlight_clip_ratio, true);
      dv.setFloat64(extPtr + 24, g3.optical_thickness_refraction_score, true);
      dv.setFloat64(extPtr + 32, g3.mirror_reflection_unblurred_score, true);
      dv.setFloat64(extPtr + 40, g3.contact_grounding_score, true);
      dv.setFloat64(extPtr + 48, g3.style_envelope_score, true);
      dv.setFloat64(extPtr + 56, g3.oklab_p90, true);

      const rc2 = brlMod.ex.brl_eval_7_facets_and_macro(rPtr, rLen, w | 0, h | 0, extPtr, 8, fvPtr, mtPtr);
      if (rc2 !== 0) throw new Error(`brl_eval_7_facets_and_macro rc=${rc2}`);
      const dv2 = brl.dv();
      const facets = readFacetVector(dv2, fvPtr);
      const macroTarget = {
        crop_x: dv2.getInt32(mtPtr + 0, true),
        crop_y: dv2.getInt32(mtPtr + 4, true),
        crop_w: dv2.getInt32(mtPtr + 8, true),
        crop_h: dv2.getInt32(mtPtr + 12, true),
        worst_facet_id: dv2.getInt32(mtPtr + 16, true),
        worst_facet_name: FACET_NAMES[dv2.getInt32(mtPtr + 16, true)] ?? "F1_GEOM_SILHOUETTE",
        worst_score: Number(dv2.getFloat64(mtPtr + 24, true).toFixed(3)),
      };
      return { rgba, g3, facets, macroTarget, renderMs: Number(renderMs.toFixed(2)) };
    } finally {
      brl.free(pPtr, 64);
      brl.free(rPtr, rLen);
      brl.free(extPtr, 64);
      brl.free(fvPtr, 64);
      brl.free(mtPtr, 32);
    }
  }

  function proposeMutation(curParams, worstFacetId, hMem, passIdx, useMemory) {
    const curPtr = brl.alloc(64);
    const hPtr = brl.alloc(64 * 8);
    const outPtr = brl.alloc(64);
    try {
      const dv = brl.dv();
      writeSceneParams(dv, curPtr, curParams);
      for (let i = 0; i < 64; i++) dv.setFloat64(hPtr + i * 8, hMem[i], true);
      const rc = brlMod.ex.brl_propose_mutation(curPtr, worstFacetId | 0, hPtr, 64, passIdx | 0, useMemory | 0, outPtr);
      if (rc !== 0) throw new Error(`brl_propose_mutation rc=${rc}`);
      return readSceneParams(brl.dv(), outPtr);
    } finally {
      brl.free(curPtr, 64);
      brl.free(hPtr, 64 * 8);
      brl.free(outPtr, 64);
    }
  }

  function paretoAcceptOrRollback(prevF, candF, prevP, candP, maxReg) {
    const pfPtr = brl.alloc(64);
    const cfPtr = brl.alloc(64);
    const ppPtr = brl.alloc(64);
    const cpPtr = brl.alloc(64);
    const outPtr = brl.alloc(64);
    try {
      const dv = brl.dv();
      writeFacetVector(dv, pfPtr, prevF);
      writeFacetVector(dv, cfPtr, candF);
      writeSceneParams(dv, ppPtr, prevP);
      writeSceneParams(dv, cpPtr, candP);
      const accepted = brlMod.ex.brl_pareto_accept_or_rollback(pfPtr, cfPtr, ppPtr, cpPtr, maxReg, outPtr);
      return { accepted: accepted === 1, params: readSceneParams(brl.dv(), outPtr) };
    } finally {
      brl.free(pfPtr, 64);
      brl.free(cfPtr, 64);
      brl.free(ppPtr, 64);
      brl.free(cpPtr, 64);
      brl.free(outPtr, 64);
    }
  }

  function recurrentUpdate(hMem, failureSig, prevP, candP, rewardDelta, alpha) {
    const hPtr = brl.alloc(64 * 8);
    const ppPtr = brl.alloc(64);
    const cpPtr = brl.alloc(64);
    try {
      const dv = brl.dv();
      for (let i = 0; i < 64; i++) dv.setFloat64(hPtr + i * 8, hMem[i], true);
      writeSceneParams(dv, ppPtr, prevP);
      writeSceneParams(dv, cpPtr, candP);
      const rc = brlMod.ex.brl_recurrent_update(hPtr, 64, failureSig | 0, ppPtr, cpPtr, rewardDelta, alpha);
      if (rc !== 0) throw new Error(`brl_recurrent_update rc=${rc}`);
      const dv2 = brl.dv();
      const nextH = new Float64Array(64);
      for (let i = 0; i < 64; i++) nextH[i] = dv2.getFloat64(hPtr + i * 8, true);
      return nextH;
    } finally {
      brl.free(hPtr, 64 * 8);
      brl.free(ppPtr, 64);
      brl.free(cpPtr, 64);
    }
  }

  const NAIVE_BASELINE = {
    ar_damp: 0.0,
    edge_feather: 0.0,
    soft_knee: 0.98,
    mist_density: 0.0,
    roughness_floor: 0.05,
    weathering_micro: 0.05,
    contact_ao: 0.10,
    refraction_thick: 0.08,
  };

  async function runEpisode({ episodeId, sceneId, title, styleName, useMemory, initMemory, seedBase }) {
    let hMem = new Float64Array(initMemory);
    let curParams = { ...NAIVE_BASELINE };
    const passes = [];
    let rollbackCount = 0;

    // Pass 0: Naive glare/flat baseline
    const r0 = renderAndEval(sceneId, cfg.width, cfg.height, curParams, seedBase, styleName);
    const raw0 = path.join(cfg.outDir, `${episodeId}_pass0.rgba`);
    await writeFile(raw0, r0.rgba);
    let curFacets = r0.facets;
    let curMacro = r0.macroTarget;
    let curRgba = r0.rgba;

    passes.push({
      pass: 0,
      action: "BASELINE_PASS0",
      accepted: true,
      rolled_back: false,
      params: { ...curParams },
      facets: curFacets,
      guard_v3: r0.g3,
      macro_target: curMacro,
      memory_l1_norm: Number(hMem.reduce((a, b) => a + Math.abs(b), 0).toFixed(4)),
      render_ms: r0.renderMs,
      raw_path: raw0,
    });

    for (let passIdx = 1; passIdx <= cfg.maxPasses; passIdx++) {
      const failureSig = curMacro.worst_facet_id;
      const candParams = proposeMutation(curParams, failureSig, hMem, passIdx, useMemory ? 1 : 0);
      const rcand = renderAndEval(sceneId, cfg.width, cfg.height, candParams, seedBase + passIdx * 17, styleName);
      const gate = paretoAcceptOrRollback(curFacets, rcand.facets, curParams, candParams, cfg.maxFacetRegression);
      const fKeys = [
        "f1_geom", "f2_pbr_entropy", "f3_anti_glare", "f4_thickness_optics",
        "f5_contact_style", "f6_photo_setpoint", "f7_macro_stability",
      ];
      const hasFacetViolation = fKeys.some(
        (k) => rcand.facets[k] < 86.0 && rcand.facets[k] < curFacets[k] - cfg.maxFacetRegression
      );
      const isConvergedHold = !gate.accepted && !hasFacetViolation && curFacets.composite >= 87.5 && rcand.facets.composite >= curFacets.composite - 0.15;

      const rewardDelta = gate.accepted
        ? rcand.facets.composite - curFacets.composite
        : isConvergedHold
          ? 0.0
          : Math.min(-3.5, rcand.facets.composite - curFacets.composite - 2.0);

      if (!isConvergedHold) {
        hMem = recurrentUpdate(hMem, failureSig, curParams, candParams, rewardDelta, cfg.alpha);
      }
      const rawPath = path.join(cfg.outDir, `${episodeId}_pass${passIdx}.rgba`);

      if (gate.accepted) {
        curParams = gate.params;
        curFacets = rcand.facets;
        curMacro = rcand.macroTarget;
        curRgba = rcand.rgba;
        await writeFile(rawPath, curRgba);
      } else {
        if (!isConvergedHold) {
          rollbackCount += 1;
          await writeFile(path.join(cfg.outDir, `${episodeId}_pass${passIdx}_rejected.rgba`), rcand.rgba);
        }
        await writeFile(rawPath, curRgba);
      }

      passes.push({
        pass: passIdx,
        action: gate.accepted ? "ACCEPT_PARETO" : (isConvergedHold ? "CONVERGED_PARETO_HOLD" : "ATOMIC_ROLLBACK_GOODHART_GUARD"),
        accepted: gate.accepted,
        rolled_back: !gate.accepted && !isConvergedHold,
        converged_hold: isConvergedHold,
        failure_sig_targeted: FACET_NAMES[failureSig] ?? "F1_GEOM_SILHOUETTE",
        candidate_params: candParams,
        candidate_facets: rcand.facets,
        candidate_guard_v3: rcand.g3,
        params: { ...curParams },
        facets: curFacets,
        guard_v3: gate.accepted ? rcand.g3 : passes[passes.length - 1].guard_v3,
        macro_target: curMacro,
        reward_delta: Number(rewardDelta.toFixed(3)),
        memory_l1_norm: Number(hMem.reduce((a, b) => a + Math.abs(b), 0).toFixed(4)),
        render_ms: rcand.renderMs,
        raw_path: rawPath,
      });
    }

    return {
      episode_id: episodeId,
      scene_id: sceneId,
      title,
      style: styleName,
      use_memory: Boolean(useMemory),
      rollback_count: rollbackCount,
      pass0_composite: passes[0].facets.composite,
      pass1_composite: passes[1].facets.composite,
      final_composite: passes[passes.length - 1].facets.composite,
      composite_gain: Number((passes[passes.length - 1].facets.composite - passes[0].facets.composite).toFixed(3)),
      final_guard_v3: passes[passes.length - 1].guard_v3.composite_v3_score,
      final_memory_l1_norm: Number(hMem.reduce((a, b) => a + Math.abs(b), 0).toFixed(4)),
      passes,
      final_h_mem: Array.from(hMem, (x) => Number(x.toFixed(5))),
    };
  }

  const h0 = new Float64Array(64);
  const tStart = performance.now();

  const ep1 = await runEpisode({
    episodeId: "flagship1_nordic_courtyard",
    sceneId: 0,
    title: "Flagship 1 · Overcast Nordic Brutalist Courtyard",
    styleName: "overcast_daylight",
    useMemory: true,
    initMemory: h0,
    seedBase: 101,
  });

  const ep2 = await runEpisode({
    episodeId: "flagship2_thick_glass_plaza",
    sceneId: 1,
    title: "Flagship 2 · Thick-Glass Optical Monolith & Wet Travertine Plaza",
    styleName: "tactile_editorial",
    useMemory: true,
    initMemory: Float64Array.from(ep1.final_h_mem),
    seedBase: 202,
  });

  const ep3Cold = await runEpisode({
    episodeId: "flagship3_titanium_dawn_cold",
    sceneId: 2,
    title: "Flagship 3 · Weathered Titanium Monolith in Dawn Mie Mist (Cold-Start h_0)",
    styleName: "golden_hour_exterior",
    useMemory: false,
    initMemory: h0,
    seedBase: 303,
  });

  const ep3Transfer = await runEpisode({
    episodeId: "flagship3_titanium_dawn_transfer",
    sceneId: 2,
    title: "Flagship 3 · Weathered Titanium Monolith in Dawn Mie Mist (Recurrent Transfer h_2)",
    styleName: "golden_hour_exterior",
    useMemory: true,
    initMemory: Float64Array.from(ep2.final_h_mem),
    seedBase: 303,
  });

  const result = {
    schema_version: "teleion.recursive_realism_engine_run.v1",
    width: cfg.width,
    height: cfg.height,
    max_passes: cfg.maxPasses,
    max_facet_regression: cfg.maxFacetRegression,
    recurrent_alpha: cfg.alpha,
    wall_ms: Number((performance.now() - tStart).toFixed(1)),
    wasm_modules: {
      blood_recursive_learner: { bytes: brlMod.bytes, imports: brlMod.imports },
      blood_guard_v3: { bytes: bg3Mod.bytes, imports: bg3Mod.imports },
      blood_optics_v2: { bytes: optMod.bytes, imports: optMod.imports },
    },
    episodes: [ep1, ep2, ep3Cold, ep3Transfer],
    transfer_ablation: {
      cold_pass1_composite: ep3Cold.pass1_composite,
      transfer_pass1_composite: ep3Transfer.pass1_composite,
      pass1_transfer_delta: Number((ep3Transfer.pass1_composite - ep3Cold.pass1_composite).toFixed(3)),
      cold_pass2_composite: ep3Cold.passes[2].facets.composite,
      transfer_pass2_composite: ep3Transfer.passes[2].facets.composite,
      pass2_transfer_delta: Number((ep3Transfer.passes[2].facets.composite - ep3Cold.passes[2].facets.composite).toFixed(3)),
      cold_final_composite: ep3Cold.final_composite,
      transfer_final_composite: ep3Transfer.final_composite,
      cold_rollbacks: ep3Cold.rollback_count,
      transfer_rollbacks: ep3Transfer.rollback_count,
      transfer_memory_l1_in: ep2.final_memory_l1_norm,
    },
  };

  await writeFile(cfg.jsonOut, JSON.stringify(result, null, 2) + "\n", "utf8");
  console.log(
    JSON.stringify(
      {
        ok: true,
        wall_ms: result.wall_ms,
        episodes: result.episodes.map((e) => ({
          id: e.episode_id,
          p0: e.pass0_composite,
          p1: e.pass1_composite,
          pFinal: e.final_composite,
          gv3: e.final_guard_v3,
          rollbacks: e.rollback_count,
        })),
        transfer_ablation: result.transfer_ablation,
      },
      null,
      2
    )
  );
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
