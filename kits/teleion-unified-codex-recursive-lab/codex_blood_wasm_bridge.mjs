#!/usr/bin/env node
/**
 * Wave 44A — Portable Zero-Import Blood Wasm Bridge (`codex_blood_wasm_bridge.mjs`).
 * Loads `vendor_wasm/blood_recursive_learner.wasm`, `vendor_wasm/blood_guard_v3.wasm`,
 * and validates `vendor_wasm/blood_optics_v2.wasm` (all 0 imports).
 * Accepts a JSON batch spec of parameterized variations (direct render OR multi-pass
 * recursive/recurrent Blood Wasm loop) and outputs raw RGBA frames + exact metrics.
 */

import { readFile, writeFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const STYLE_IDS = { overcast_daylight: 0, golden_hour_exterior: 1, tactile_editorial: 2, wet_noir_ar: 3, auto: 4 };
const STYLE_NAMES = ["overcast_daylight", "golden_hour_exterior", "tactile_editorial", "wet_noir_ar"];
const VERDICT_NAMES = ["PASS_V3", "WARN_V3", "FAIL_V3"];

function decodeFlagMask(mask) {
  const f = [];
  if (mask & 1) f.push("AP_R17_EDGE_WHITE_GLARE");
  if (mask & 2) f.push("AP_R17_HARD_HIGHLIGHT_CLIP");
  if (mask & 4) f.push("AP_R19_UNBLURRED_MIRROR_FLOOR");
  if (mask & 8) f.push("AP_R22_WEAK_CONTACT_GROUNDING");
  if (mask & 16) f.push("AP_R18_PAPER_THIN_OR_MILKY_OPTICS");
  if (mask & 32) f.push("AP_R14_NEON_CARTOON_CHROMA");
  if (mask & 64) f.push("AP_R21_STYLE_ENVELOPE_MISMATCH");
  return f;
}

async function loadZeroImport(wasmPath) {
  const bytes = new Uint8Array(await readFile(wasmPath));
  const mod = await WebAssembly.compile(bytes);
  const imports = WebAssembly.Module.imports(mod);
  if (imports.length !== 0) throw new Error(`${path.basename(wasmPath)} has ${imports.length} imports (expected 0)`);
  const inst = await WebAssembly.instantiate(mod, {});
  return { bytes: bytes.byteLength, imports: 0, ex: inst.exports };
}

function helpers(ex) {
  return {
    alloc: (n) => {
      const p = ex.blood_alloc(Math.max(16, n), 16) >>> 0;
      if (!p) throw new Error(`blood_alloc(${n}) failed`);
      return p;
    },
    free: (p, n) => { if (p) ex.blood_free(p >>> 0, Math.max(16, n)); },
    u8: (p, n) => new Uint8Array(ex.memory.buffer, p, n),
    dv: () => new DataView(ex.memory.buffer),
  };
}

function writeParams(dv, ptr, p) {
  dv.setFloat64(ptr + 0, p.ar_damp, true);
  dv.setFloat64(ptr + 8, p.edge_feather, true);
  dv.setFloat64(ptr + 16, p.soft_knee, true);
  dv.setFloat64(ptr + 24, p.mist_density, true);
  dv.setFloat64(ptr + 32, p.roughness_floor, true);
  dv.setFloat64(ptr + 40, p.weathering_micro, true);
  dv.setFloat64(ptr + 48, p.contact_ao, true);
  dv.setFloat64(ptr + 56, p.refraction_thick, true);
}

function readParams(dv, ptr) {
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

function writeFacets(dv, ptr, f) {
  dv.setFloat64(ptr + 0, f.f1_geom, true);
  dv.setFloat64(ptr + 8, f.f2_pbr_entropy, true);
  dv.setFloat64(ptr + 16, f.f3_anti_glare, true);
  dv.setFloat64(ptr + 24, f.f4_thickness_optics, true);
  dv.setFloat64(ptr + 32, f.f5_contact_style, true);
  dv.setFloat64(ptr + 40, f.f6_photo_setpoint, true);
  dv.setFloat64(ptr + 48, f.f7_macro_stability, true);
  dv.setFloat64(ptr + 56, f.composite, true);
}

function readFacets(dv, ptr) {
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

async function main() {
  const specPath = process.argv[2];
  const outJsonPath = process.argv[3];
  const spec = JSON.parse(await readFile(specPath, "utf8"));
  await mkdir(spec.out_dir, { recursive: true });

  const brlMod = await loadZeroImport(path.join(__dirname, "vendor_wasm", "blood_recursive_learner.wasm"));
  const bg3Mod = await loadZeroImport(path.join(__dirname, "vendor_wasm", "blood_guard_v3.wasm"));
  const optMod = await loadZeroImport(path.join(__dirname, "vendor_wasm", "blood_optics_v2.wasm"));
  const brl = helpers(brlMod.ex);
  const bg3 = helpers(bg3Mod.ex);

  function evalG3(rgba, w, h, style) {
    const n = w * h;
    const rLen = n * 4;
    const scLen = n * 5;
    const rPtr = bg3.alloc(rLen), scPtr = bg3.alloc(scLen * 8), cPtr = bg3.alloc(64), aPtr = bg3.alloc(64);
    try {
      bg3.u8(rPtr, rLen).set(rgba);
      const rc = bg3Mod.ex.bg3_eval_physical_realism(rPtr, rLen, w | 0, h | 0, (STYLE_IDS[style] ?? 4) | 0, scPtr, scLen, cPtr, aPtr);
      if (rc !== 0) throw new Error(`bg3 rc=${rc}`);
      const dv = bg3.dv();
      const fm = dv.getInt32(aPtr + 52, true);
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
        flags: decodeFlagMask(fm),
        dark_monoculture_flag: dv.getInt32(aPtr + 56, true) !== 0,
        verdict: VERDICT_NAMES[dv.getInt32(aPtr + 60, true)] ?? "FAIL_V3",
      };
    } finally {
      bg3.free(rPtr, rLen); bg3.free(scPtr, scLen * 8); bg3.free(cPtr, 64); bg3.free(aPtr, 64);
    }
  }

  function renderAndEval(sceneId, w, h, params, seed, style) {
    const rLen = w * h * 4;
    const pPtr = brl.alloc(64), rPtr = brl.alloc(rLen), extPtr = brl.alloc(64), fvPtr = brl.alloc(64), mtPtr = brl.alloc(32);
    try {
      writeParams(brl.dv(), pPtr, params);
      const rc1 = brlMod.ex.brl_render_flagship_scene(sceneId | 0, w | 0, h | 0, pPtr, seed >>> 0, rPtr, rLen);
      if (rc1 !== 0) throw new Error(`render rc=${rc1}`);
      const rgba = new Uint8Array(rLen);
      rgba.set(brl.u8(rPtr, rLen));
      const g3 = evalG3(rgba, w, h, style);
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
      if (rc2 !== 0) throw new Error(`eval7 rc=${rc2}`);
      const dv2 = brl.dv();
      return {
        rgba,
        guard_v3: g3,
        facets: readFacets(dv2, fvPtr),
        worst_facet_id: dv2.getInt32(mtPtr + 16, true),
      };
    } finally {
      brl.free(pPtr, 64); brl.free(rPtr, rLen); brl.free(extPtr, 64); brl.free(fvPtr, 64); brl.free(mtPtr, 32);
    }
  }

  function propose(curP, worstF, hMem, passIdx, useMem) {
    const cPtr = brl.alloc(64), hPtr = brl.alloc(64 * 8), oPtr = brl.alloc(64);
    try {
      const dv = brl.dv();
      writeParams(dv, cPtr, curP);
      for (let i = 0; i < 64; i++) dv.setFloat64(hPtr + i * 8, hMem[i], true);
      brlMod.ex.brl_propose_mutation(cPtr, worstF | 0, hPtr, 64, passIdx | 0, useMem | 0, oPtr);
      return readParams(brl.dv(), oPtr);
    } finally {
      brl.free(cPtr, 64); brl.free(hPtr, 64 * 8); brl.free(oPtr, 64);
    }
  }

  function pareto(prevF, candF, prevP, candP, tol) {
    const pf = brl.alloc(64), cf = brl.alloc(64), pp = brl.alloc(64), cp = brl.alloc(64), op = brl.alloc(64);
    try {
      const dv = brl.dv();
      writeFacets(dv, pf, prevF); writeFacets(dv, cf, candF);
      writeParams(dv, pp, prevP); writeParams(dv, cp, candP);
      const acc = brlMod.ex.brl_pareto_accept_or_rollback(pf, cf, pp, cp, tol, op);
      return { accepted: acc === 1, params: readParams(brl.dv(), op) };
    } finally {
      brl.free(pf, 64); brl.free(cf, 64); brl.free(pp, 64); brl.free(cp, 64); brl.free(op, 64);
    }
  }

  function updateMem(hMem, sig, prevP, candP, reward, alpha) {
    const hPtr = brl.alloc(64 * 8), pp = brl.alloc(64), cp = brl.alloc(64);
    try {
      const dv = brl.dv();
      for (let i = 0; i < 64; i++) dv.setFloat64(hPtr + i * 8, hMem[i], true);
      writeParams(dv, pp, prevP); writeParams(dv, cp, candP);
      brlMod.ex.brl_recurrent_update(hPtr, 64, sig | 0, pp, cp, reward, alpha);
      const dv2 = brl.dv();
      const out = new Float64Array(64);
      for (let i = 0; i < 64; i++) out[i] = dv2.getFloat64(hPtr + i * 8, true);
      return out;
    } finally {
      brl.free(hPtr, 64 * 8); brl.free(pp, 64); brl.free(cp, 64);
    }
  }

  const w = spec.width, h = spec.height;
  let sharedH = new Float64Array(64);
  const results = [];
  const t0 = performance.now();

  for (const job of spec.variations) {
    let curP = { ...job.init_params };
    let r = renderAndEval(job.scene_id, w, h, curP, job.seed, job.style);
    const trace = [{ pass: 0, composite: r.facets.composite, guard_v3: r.guard_v3.composite_v3_score, action: "INIT" }];
    let rollbacks = 0;

    if (job.mode === "direct" && job.seed_memory_from_baseline) {
      for (let sig = 0; sig < 7; sig++) {
        sharedH = updateMem(sharedH, sig, job.seed_memory_from_baseline, curP, 12.0, 0.55);
      }
    }

    if (job.mode === "recursive") {
      let localH = job.use_memory ? new Float64Array(sharedH) : new Float64Array(64);
      const maxP = job.max_passes ?? 5;
      const tol = job.pareto_tolerance ?? 3.0;
      const alpha = job.recurrent_alpha ?? 0.45;
      for (let pi = 1; pi <= maxP; pi++) {
        const sig = r.worst_facet_id;
        const candP = propose(curP, sig, localH, pi, job.use_memory ? 1 : 0);
        const rc = renderAndEval(job.scene_id, w, h, candP, job.seed + pi * 17, job.style);
        const gt = pareto(r.facets, rc.facets, curP, candP, tol);
        const isHold = !gt.accepted && r.facets.composite >= 87.5 && rc.facets.composite >= r.facets.composite - 0.15;
        const rew = gt.accepted ? (rc.facets.composite - r.facets.composite) : (isHold ? 0.0 : -4.0);
        if (!isHold) localH = updateMem(localH, sig, curP, candP, rew, alpha);
        if (gt.accepted) { curP = gt.params; r = rc; }
        else if (!isHold) rollbacks += 1;
        trace.push({
          pass: pi,
          composite: r.facets.composite,
          guard_v3: r.guard_v3.composite_v3_score,
          action: gt.accepted ? "ACCEPT" : (isHold ? "CONVERGED_HOLD" : "ROLLBACK"),
        });
      }
      if (job.export_memory) sharedH = localH;
    }

    const rawPath = path.join(spec.out_dir, `${job.id}.rgba`);
    await writeFile(rawPath, r.rgba);
    results.push({
      id: job.id,
      label: job.label,
      algorithm: job.algorithm,
      scene_id: job.scene_id,
      style: job.style,
      rollbacks,
      memory_l1: Number(sharedH.reduce((a, b) => a + Math.abs(b), 0).toFixed(4)),
      final_params: curP,
      facets: r.facets,
      guard_v3: r.guard_v3,
      trace,
      raw_path: rawPath,
    });
  }

  const out = {
    schema_version: "teleion.wave44_wasm_batch.v1",
    width: w,
    height: h,
    wall_ms: Number((performance.now() - t0).toFixed(1)),
    wasm_modules: {
      blood_recursive_learner: { bytes: brlMod.bytes, imports: 0 },
      blood_guard_v3: { bytes: bg3Mod.bytes, imports: 0 },
      blood_optics_v2: { bytes: optMod.bytes, imports: 0 },
    },
    variations: results,
  };
  await writeFile(outJsonPath, JSON.stringify(out, null, 2) + "\n", "utf8");
  console.log(JSON.stringify({ ok: true, wall_ms: out.wall_ms, count: results.length }));
}

main().catch((e) => { console.error(e); process.exit(1); });
