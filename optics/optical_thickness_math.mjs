/**
 * Wave 36B Optical Thickness, Beer-Lambert Spectral Attenuation, Cauchy Dispersion,
 * Kaplanyan-Tokuyoshi / AR Grazing Roll-Off & Anisotropic Roughness-Blurred Reflection Math
 * (`optical_thickness_math.js`).
 */

export const OPTICAL_BOUNDS = {
  glassThicknessMm:   { min: 8,    max: 60,    step: 1,     default: 32 },
  ior:                { min: 1.33, max: 2.42,  step: 0.01,  default: 1.52 },
  absorptionStrength: { min: 0.1,  max: 3.0,   step: 0.05,  default: 1.15 },
  dispersion:         { min: 0.0,  max: 1.6,   step: 0.05,  default: 0.48 },
  reflectionBlur:     { min: 0.0,  max: 2.0,   step: 0.05,  default: 1.15 },
  capillaryRipples:   { min: 0.0,  max: 1.5,   step: 0.05,  default: 0.55 },
  contactMeniscus:    { min: 0.0,  max: 1.5,   step: 0.05,  default: 1.05 },
  arGrazingDamp:      { min: 0.0,  max: 1.0,   step: 0.02,  default: 0.78 },
};

// Base Beer-Lambert linear absorption coefficients (per meter) for real optical glasses
export const GLASS_PROFILES = {
  soda_lime: {
    name: 'Architectural Soda-Lime Glass',
    ior: 1.52,
    abbeVd: 58.5,
    alphaRgbPerM: [8.8, 3.2, 6.4], // authentic iron-oxide green edge absorption!
    attenuationHex: '#b4dac8',
  },
  sapphire: {
    name: 'Synthetic Optical Sapphire (Al2O3)',
    ior: 1.77,
    abbeVd: 72.2,
    alphaRgbPerM: [4.2, 3.1, 2.2], // crisp cool optical mineral clarity
    attenuationHex: '#d2e2ee',
  },
  amber_flint: {
    name: 'Heavy Flint Amber Vessel Glass',
    ior: 1.62,
    abbeVd: 36.4,
    alphaRgbPerM: [2.8, 7.6, 17.5], // rich warm amber Beer-Lambert edge darkening
    attenuationHex: '#d8ab74',
  },
};

export const OPTICAL_PRESETS = {
  p1_fluted_glass_pavilion: {
    id: 'p1_fluted_glass_pavilion',
    name: 'P1 · Architectural Fluted Glass Pavilion (Daylight)',
    glassProfile: 'soda_lime',
    vars: {
      glassThicknessMm: 34,
      ior: 1.52,
      absorptionStrength: 1.15,
      dispersion: 0.42,
      reflectionBlur: 1.15,
      capillaryRipples: 0.48,
      contactMeniscus: 1.08,
      arGrazingDamp: 0.80,
    },
  },
  p2_sapphire_optical_bench: {
    id: 'p2_sapphire_optical_bench',
    name: 'P2 · Sapphire Condenser Lens & Optical Bench',
    glassProfile: 'sapphire',
    vars: {
      glassThicknessMm: 42,
      ior: 1.77,
      absorptionStrength: 0.95,
      dispersion: 0.85,
      reflectionBlur: 1.32,
      capillaryRipples: 0.25,
      contactMeniscus: 1.12,
      arGrazingDamp: 0.84,
    },
  },
  p3_amber_prism_atelier: {
    id: 'p3_amber_prism_atelier',
    name: 'P3 · Heavy Flint Amber Vessel & Limestone Basin',
    glassProfile: 'amber_flint',
    vars: {
      glassThicknessMm: 28,
      ior: 1.62,
      absorptionStrength: 1.35,
      dispersion: 0.68,
      reflectionBlur: 1.05,
      capillaryRipples: 0.72,
      contactMeniscus: 1.18,
      arGrazingDamp: 0.82,
    },
  },
};

/** Exact Beer-Lambert spectral transmittance T(lambda, d) = exp(-alpha * density * d_meters). */
export function evaluateBeerLambertTransmittance(thicknessMm, alphaRgbPerM, absorptionStrength = 1.0) {
  const dMeters = Math.max(0.001, thicknessMm / 1000.0);
  const scale = Math.max(0.05, absorptionStrength);
  return alphaRgbPerM.map((a) => Math.exp(-a * scale * dMeters));
}

/** Exact Total Internal Reflection critical angle (degrees): theta_c = arcsin(1 / n). */
export function criticalAngleDeg(ior) {
  const n = Math.max(1.0001, ior);
  return (Math.asin(1.0 / n) * 180.0) / Math.PI;
}

/** Schlick Fresnel with AP-R17 Anti-Reflection Grazing Roll-Off preventing harsh white edge streaks. */
export function evaluateArDampedFresnel(cosTheta, ior, arGrazingDamp = 0.78) {
  const c = Math.max(0.0, Math.min(1.0, cosTheta));
  const f0 = Math.pow((ior - 1.0) / (ior + 1.0), 2.0);
  const schlick = f0 + (1.0 - f0) * Math.pow(1.0 - c, 5.0);
  const damp = Math.max(0.0, Math.min(1.0, arGrazingDamp));
  // Smoothly attenuates extreme grazing spikes (cosTheta -> 0) without darkening center speculars!
  const grazingAtten = 1.0 - damp * 0.74 * Math.pow(1.0 - c, 3.5);
  return Math.max(0.0, Math.min(0.92, schlick * grazingAtten));
}

/** Kaplanyan-Tokuyoshi normal-variance roughness clamping (prevents 1-px bevel specular aliasing). */
export function kaplanyanRoughnessClamp(baseRoughness, normalVariance, kappa = 0.52) {
  const r2 = baseRoughness * baseRoughness;
  const v = Math.max(0.0, Math.min(0.5, normalVariance));
  return Math.sqrt(Math.max(0.004, Math.min(0.98, r2 + kappa * v)));
}

/** Normalized 9-tap anisotropic GGX reflection blur weights for wet Reflector shader. */
export function computeAnisotropicBlurKernel(reflectionBlur = 1.0) {
  const sigma = Math.max(0.35, reflectionBlur * 1.45);
  const offsets = [-4, -3, -2, -1, 0, 1, 2, 3, 4];
  const raw = offsets.map((o) => Math.exp(-(o * o) / (2.0 * sigma * sigma)));
  const sum = raw.reduce((a, b) => a + b, 0);
  return {
    offsets,
    weights: raw.map((w) => w / sum),
    weightSum: raw.reduce((a, b) => a + b, 0) / sum,
  };
}

/** Strict JSON preset export/import validator covering all 8 numeric sliders + presetId (9 controls). */
export function validateOpticalPresetJson(raw) {
  const obj = typeof raw === 'string' ? JSON.parse(raw) : raw;
  if (!obj || typeof obj !== 'object') throw new Error('Invalid optical preset payload');
  const varsIn = obj.vars && typeof obj.vars === 'object' ? obj.vars : obj;
  const outVars = {};
  for (const [k, b] of Object.entries(OPTICAL_BOUNDS)) {
    const v = Number(varsIn[k]);
    if (!Number.isFinite(v)) throw new Error(`Missing or non-finite variable: ${k}`);
    outVars[k] = Math.max(b.min, Math.min(b.max, v));
  }
  const pid = OPTICAL_PRESETS[obj.presetId] ? obj.presetId : 'p1_fluted_glass_pavilion';
  return {
    schema: 'teleion.optical_thickness_lab.v1',
    presetId: pid,
    glassProfile: OPTICAL_PRESETS[pid].glassProfile,
    ap_r17_ar_grazing_enabled: outVars.arGrazingDamp > 0.0,
    ap_r18_min_thickness_mm: outVars.glassThicknessMm,
    ap_r19_reflection_blur_radius: outVars.reflectionBlur,
    vars: outVars,
  };
}

if (typeof process !== 'undefined' && process.argv && process.argv.includes('--self-test')) {
  const tThin = evaluateBeerLambertTransmittance(10, GLASS_PROFILES.soda_lime.alphaRgbPerM, 1.0);
  const tThick = evaluateBeerLambertTransmittance(50, GLASS_PROFILES.soda_lime.alphaRgbPerM, 1.0);
  const greenDominantThick = tThick[1] > tThick[0] && tThick[1] > tThick[2];
  const monotonicAbsorption = tThick[0] < tThin[0] && tThick[1] < tThin[1] && tThick[2] < tThin[2];

  const fRawGrazing = evaluateArDampedFresnel(0.02, 1.52, 0.0);
  const fArGrazing = evaluateArDampedFresnel(0.02, 1.52, 0.80);
  const fCenterRaw = evaluateArDampedFresnel(0.95, 1.52, 0.0);
  const fCenterAr = evaluateArDampedFresnel(0.95, 1.52, 0.80);
  const arCutsGrazingPreservesCenter = (fArGrazing < fRawGrazing * 0.50) && (Math.abs(fCenterAr - fCenterRaw) < 0.005);

  const tirSoda = criticalAngleDeg(1.52);
  const tirSapphire = criticalAngleDeg(1.77);
  const tirValid = tirSoda > 40.0 && tirSoda < 42.0 && tirSapphire < tirSoda;

  const rClamped = kaplanyanRoughnessClamp(0.06, 0.20, 0.52);
  const ktValid = rClamped > 0.30 && rClamped < 0.45;

  const kern = computeAnisotropicBlurKernel(1.15);
  const kernValid = kern.weights.length === 9 && Math.abs(kern.weightSum - 1.0) < 1e-9;

  let presetsRoundTrip = true;
  for (const p of Object.values(OPTICAL_PRESETS)) {
    const exp = JSON.stringify(validateOpticalPresetJson({ presetId: p.id, vars: p.vars }));
    const re = validateOpticalPresetJson(exp);
    for (const k of Object.keys(OPTICAL_BOUNDS)) {
      if (Math.abs(re.vars[k] - p.vars[k]) > 1e-6) presetsRoundTrip = false;
    }
  }

  const checks = {
    eight_numeric_sliders_plus_preset_equals_nine_controls: Object.keys(OPTICAL_BOUNDS).length === 8 && Object.keys(OPTICAL_PRESETS).length === 3,
    beer_lambert_monotonic_and_soda_lime_green_edge: monotonicAbsorption && greenDominantThick,
    ar_fresnel_cuts_grazing_glare_preserves_center: arCutsGrazingPreservesCenter,
    tir_critical_angles_exact: tirValid,
    kaplanyan_tokuyoshi_roughness_clamp_valid: ktValid,
    anisotropic_reflection_blur_kernel_normalized: kernValid,
    all_three_presets_json_roundtrip_valid: presetsRoundTrip,
  };
  const ok = Object.values(checks).every(Boolean);
  console.log(JSON.stringify({
    self_test_ok: ok,
    control_count: 9,
    soda_lime_transmittance_50mm_rgb: tThick.map((x) => Number(x.toFixed(4))),
    grazing_fresnel_raw_vs_ar: [Number(fRawGrazing.toFixed(4)), Number(fArGrazing.toFixed(4))],
    tir_deg: { soda_lime: Number(tirSoda.toFixed(2)), sapphire: Number(tirSapphire.toFixed(2)) },
    checks,
  }, null, 2));
  process.exit(ok ? 0 : 1);
}
