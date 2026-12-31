/**
 * Wave 36A — Dual Browser+Node ESM Bridge for Zero-Import `build/blood_guard_v3.wasm` (Blood v0.0.28).
 */

export const REQUIRED_EXPORTS = Object.freeze([
  "bg3_eval_physical_realism",
  "bg3_style_envelope_score",
  "bg3_detect_style",
]);

export const STYLE_NAMES = Object.freeze([
  "overcast_daylight",
  "golden_hour_exterior",
  "tactile_editorial",
  "wet_noir_ar",
]);

export const STYLE_IDS = Object.freeze({
  overcast_daylight: 0,
  golden_hour_exterior: 1,
  tactile_editorial: 2,
  wet_noir_ar: 3,
  auto: 4,
});

export const VERDICT_NAMES = Object.freeze(["PASS_V3", "WARN_V3", "FAIL_V3"]);

export function decodeFlagMask(mask) {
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

async function resolveWasmBytes(source) {
  if (source instanceof Uint8Array) return source;
  if (source instanceof ArrayBuffer) return new Uint8Array(source);
  const str = String(source);
  const isBrowser = typeof window !== "undefined" && typeof document !== "undefined";
  if (typeof fetch === "function" && (str.startsWith("http://") || str.startsWith("https://") || (isBrowser && str.startsWith("/")))) {
    const r = await fetch(str);
    if (!r.ok) throw new Error(`HTTP ${r.status} fetching ${str}`);
    return new Uint8Array(await r.arrayBuffer());
  }
  const { readFile } = await import("node:fs/promises");
  return new Uint8Array(await readFile(source instanceof URL ? source : str));
}

export async function loadBloodGuardV3(source = new URL("./build/blood_guard_v3.wasm", import.meta.url)) {
  const bytes = await resolveWasmBytes(source);
  const mod = await WebAssembly.compile(bytes);
  const imports = WebAssembly.Module.imports(mod);
  if (imports.length !== 0) {
    throw new Error(`Expected zero-import Blood Wasm, found ${imports.length} imports`);
  }
  const inst = await WebAssembly.instantiate(mod, {});
  const ex = inst.exports;
  for (const name of REQUIRED_EXPORTS) {
    if (typeof ex[name] !== "function") throw new Error(`Missing export: ${name}`);
  }

  function alloc(n, align = 16) {
    const p = ex.blood_alloc(Math.max(16, n), align) >>> 0;
    if (!p) throw new Error(`blood_alloc(${n}) failed`);
    return p;
  }
  function free(p, n) { if (p) ex.blood_free(p >>> 0, Math.max(16, n)); }
  function u8(p, n) { return new Uint8Array(ex.memory.buffer, p, n); }
  function dv() { return new DataView(ex.memory.buffer); }

  function evalPhysicalRealism(rgbaBytes, w, h, style = "auto") {
    const styleId = typeof style === "number" ? style : (STYLE_IDS[style] ?? 4);
    const n = w * h;
    const rLen = n * 4;
    const scLen = n * 5;
    const rPtr = alloc(rLen);
    const scPtr = alloc(scLen * 8);
    const cPtr = alloc(64);
    const aPtr = alloc(64);
    try {
      u8(rPtr, rLen).set(rgbaBytes);
      const t0 = performance.now();
      const rc = ex.bg3_eval_physical_realism(rPtr, rLen, w | 0, h | 0, styleId | 0, scPtr, scLen, cPtr, aPtr);
      const elapsedMs = performance.now() - t0;
      if (rc !== 0) throw new Error(`bg3_eval_physical_realism failed (${rc})`);
      const view = dv();
      const detectedStyleId = view.getInt32(aPtr + 48, true);
      const flagMask = view.getInt32(aPtr + 52, true);
      const darkMono = view.getInt32(aPtr + 56, true) !== 0;
      const verdictCode = view.getInt32(aPtr + 60, true);
      return {
        edge_white_glare_ratio: view.getFloat64(cPtr + 0, true),
        edge_luma_p99: view.getFloat64(cPtr + 8, true),
        highlight_clip_ratio: view.getFloat64(cPtr + 16, true),
        mirror_reflection_unblurred_score: view.getFloat64(cPtr + 24, true),
        contact_grounding_score: view.getFloat64(cPtr + 32, true),
        optical_thickness_refraction_score: view.getFloat64(cPtr + 40, true),
        style_envelope_score: view.getFloat64(cPtr + 48, true),
        composite_v3_score: view.getFloat64(cPtr + 56, true),
        mean_y: view.getFloat64(aPtr + 0, true),
        luma_p05: view.getFloat64(aPtr + 8, true),
        luma_p50: view.getFloat64(aPtr + 16, true),
        luma_p95: view.getFloat64(aPtr + 24, true),
        oklab_p90: view.getFloat64(aPtr + 32, true),
        floor_spec_sharp: view.getFloat64(aPtr + 40, true),
        detected_style: STYLE_NAMES[detectedStyleId] ?? "wet_noir_ar",
        flag_mask: flagMask,
        flags: decodeFlagMask(flagMask),
        dark_monoculture_flag: darkMono,
        verdict: VERDICT_NAMES[verdictCode] ?? "FAIL_V3",
        blood_wasm_ms: elapsedMs,
      };
    } finally {
      free(rPtr, rLen);
      free(scPtr, scLen * 8);
      free(cPtr, 64);
      free(aPtr, 64);
    }
  }

  return {
    wasmBytes: bytes.byteLength,
    importCount: imports.length,
    exports: REQUIRED_EXPORTS.slice(),
    evalPhysicalRealism,
  };
}
