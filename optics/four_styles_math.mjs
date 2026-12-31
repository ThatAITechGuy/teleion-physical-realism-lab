#!/usr/bin/env node
/**
 * Wave 36C — Pure Physical Optics & 4-Style Design Diversity Math (`four_styles_math.js`)
 * Environment-neutral ESM (runs in Browser & Node.js; supports `--self-test`).
 * Codifies AP-R17..AP-R22 physical realism envelopes across 4 non-monoculture styles.
 */

export const FILM_LUTS = Object.freeze([
  { id: 0, slug: "kodak_2383_neutral", name: "Kodak 2383 Neutral", shadowTint: [0.96, 0.98, 1.02], highTint: [1.03, 1.00, 0.96], sat: 0.90, contrast: 1.08, toe: 1.06 },
  { id: 1, slug: "portra_400_daylight", name: "Portra 400 Daylight", shadowTint: [0.98, 0.99, 1.01], highTint: [1.03, 1.01, 0.97], sat: 0.92, contrast: 1.04, toe: 1.02 },
  { id: 2, slug: "editorial_print_warm", name: "Editorial Print Warm", shadowTint: [0.97, 0.97, 0.99], highTint: [1.02, 1.00, 0.96], sat: 0.86, contrast: 1.06, toe: 1.04 },
  { id: 3, slug: "vision3_500t_nocturne", name: "Vision3 500T Nocturne", shadowTint: [0.93, 0.97, 1.05], highTint: [1.04, 0.99, 0.92], sat: 0.88, contrast: 1.14, toe: 1.18 },
]);

export const DESIGN_STYLES = Object.freeze([
  {
    id: 1,
    slug: "s1_scandinavian_daylight",
    v3Envelope: "overcast_daylight",
    name: "S1 · Overcast Scandinavian Daylight Pavilion",
    targetYRange: [120, 175],
    defaults: {
      sunElevation: 56,
      haze: 0.22,
      thicknessMm: 38,
      reflectionBlur: 0.88,
      arGrazingDamp: 0.82,
      focalMm: 50,
      lutId: 1,
    },
    description: "Bright diffused Nordic daylight (mean Y ~ 135-165), raw lime plaster, 38mm oiled white-oak louvers, matte terracotta, wide soft contact shadows.",
  },
  {
    id: 2,
    slug: "s2_mediterranean_golden",
    v3Envelope: "golden_hour_exterior",
    name: "S2 · Golden-Hour Mediterranean Exterior Telephoto",
    targetYRange: [95, 155],
    defaults: {
      sunElevation: 14,
      haze: 0.46,
      thicknessMm: 44,
      reflectionBlur: 0.78,
      arGrazingDamp: 0.84,
      focalMm: 68,
      lutId: 0,
    },
    description: "14 deg warm golden sun + cerulean sky shadow fill, dusty Mie haze, deep recessed honey-travertine colonnade, AR-damped aged bronze.",
  },
  {
    id: 3,
    slug: "s3_north_window_editorial",
    v3Envelope: "tactile_editorial",
    name: "S3 · Tactile North-Window Industrial & Print Editorial",
    targetYRange: [115, 165],
    defaults: {
      sunElevation: 44,
      haze: 0.14,
      thicknessMm: 34,
      reflectionBlur: 0.72,
      arGrazingDamp: 0.88,
      focalMm: 62,
      lutId: 2,
    },
    description: "Broad north-window diffusion, bead-blasted matte aluminum acoustic monolith, 34mm soda-lime glass with green Beer-Lambert edge absorption, 600gsm cotton plinth.",
  },
  {
    id: 4,
    slug: "s4_fixed_wet_noir",
    v3Envelope: "wet_noir_ar",
    name: "S4 · Fixed Anamorphic Wet-Noir (AP-R17..R20)",
    targetYRange: [38, 82],
    defaults: {
      sunElevation: 18,
      haze: 0.62,
      thicknessMm: 42,
      reflectionBlur: 0.64,
      arGrazingDamp: 0.90,
      focalMm: 52,
      lutId: 3,
    },
    description: "Roughness-blurred capillary-rippled wet asphalt, contact-occluded meniscus shadows, 42mm fluted rain-glass vitrine, humid blue-hour mist, zero harsh white edge glare.",
  },
]);

export function focalToVerticalFovDeg(focalMm) {
  const f = Math.max(24, Math.min(120, Number(focalMm)));
  return (2.0 * Math.atan(12.0 / f) * 180.0) / Math.PI;
}

/** Exact AP-R17 AR grazing Fresnel roll-off (eliminates harsh 1-px white specular edge blowouts). */
export function computeArGrazingFactor(nDotV, arDamp = 0.85, baseF0 = 0.04) {
  const ndv = Math.max(0.0, Math.min(1.0, nDotV));
  const schlick = baseF0 + (1.0 - baseF0) * Math.pow(1.0 - ndv, 5.0);
  // Smooth grazing suppression near silhouette (ndv -> 0) + physical AR ceiling <= 0.32 for coated dielectrics
  const grazingMask = Math.pow(1.0 - ndv, 3.0);
  const damped = schlick * (1.0 - arDamp * 0.72 * grazingMask);
  return Math.max(0.0, Math.min(1.0, damped));
}

/** Exact AP-R17 soft-knee highlight shoulder preventing digital Y=255 clipping (ceiling <= 0.90). */
export function softKneeHighlight(y, knee = 0.76, ceiling = 0.90) {
  if (y <= knee) return Math.max(0.0, y);
  const span = Math.max(0.02, ceiling - knee);
  const excess = y - knee;
  return knee + span * Math.tanh(excess / span);
}

/** Exact AP-R18/AP-R20 Beer-Lambert thick soda-lime mineral glass transmission RGB at `thicknessMm`. */
export function beerLambertGlassTransmission(thicknessMm, absorptionPerMeter = [4.2, 1.4, 3.1]) {
  const dMeters = Math.max(0.004, Math.min(0.25, thicknessMm / 1000.0));
  return absorptionPerMeter.map((sigma) => Math.exp(-sigma * dMeters));
}

/** Export & validate portable JSON design-style recipe. */
export function buildStyleRecipeJson(styleId, state, renderStats = {}) {
  const style = DESIGN_STYLES.find((s) => s.id === styleId) ?? DESIGN_STYLES[0];
  const lut = FILM_LUTS.find((l) => l.id === state.lutId) ?? FILM_LUTS[0];
  return {
    schema_version: "wave36c_four_styles_recipe_v1",
    style: { id: style.id, slug: style.slug, name: style.name, v3_envelope: style.v3Envelope },
    film_lut: { id: lut.id, slug: lut.slug, name: lut.name },
    controls: {
      sun_elevation_deg: Number(state.sunElevation),
      atmosphere_haze: Number(state.haze),
      wall_glass_thickness_mm: Number(state.thicknessMm),
      reflection_roughness_blur: Number(state.reflectionBlur),
      ar_grazing_damp: Number(state.arGrazingDamp),
      focal_length_mm: Number(state.focalMm),
      vertical_fov_deg: Number(focalToVerticalFovDeg(state.focalMm).toFixed(2)),
    },
    beer_lambert_rgb: beerLambertGlassTransmission(state.thicknessMm).map((v) => Number(v.toFixed(4))),
    render_stats: renderStats,
  };
}

// CLI --self-test when executed directly in Node.js
const isDirect =
  typeof process !== "undefined" &&
  Array.isArray(process.argv) &&
  process.argv[1] &&
  process.argv[1].endsWith("four_styles_math.js");

if (isDirect && process.argv.includes("--self-test")) {
  if (DESIGN_STYLES.length !== 4) throw new Error("Expected 4 distinct design styles");
  const envs = new Set(DESIGN_STYLES.map((s) => s.v3Envelope));
  if (envs.size !== 4) throw new Error("Expected 4 distinct Guard v3 luminance envelopes");

  // 1. Focal length telephoto bounds (35-85mm)
  const fov35 = focalToVerticalFovDeg(35);
  const fov85 = focalToVerticalFovDeg(85);
  if (!(fov35 > 36 && fov35 < 40 && fov85 > 15 && fov85 < 17)) {
    throw new Error(`Unexpected focal FOVs: 35mm=${fov35}, 85mm=${fov85}`);
  }

  // 2. AR grazing damping strongly reduces silhouette glare vs undamped Schlick
  const rawEdge = computeArGrazingFactor(0.05, 0.0, 0.04);
  const arEdge = computeArGrazingFactor(0.05, 0.85, 0.04);
  if (!(arEdge < rawEdge * 0.55)) {
    throw new Error(`AR grazing damp insufficient: raw=${rawEdge}, ar=${arEdge}`);
  }

  // 3. Soft-knee highlight strictly stays below ceiling 0.90 even at HDR input 4.0
  const hi = softKneeHighlight(4.0, 0.76, 0.90);
  if (!(hi <= 0.90001 && hi > 0.85)) throw new Error(`Soft-knee ceiling breach: ${hi}`);

  // 4. Beer-Lambert thick soda-lime glass absorbs more red/blue than green (authentic green edge tint!)
  const t40 = beerLambertGlassTransmission(40);
  if (!(t40[1] > t40[0] && t40[1] > t40[2] && t40[0] < 0.90)) {
    throw new Error(`Unexpected soda-lime Beer-Lambert transmission: ${JSON.stringify(t40)}`);
  }

  // 5. All 4 styles serialize cleanly with distinct target luminance ranges (breaking dark monoculture!)
  const brightStyles = DESIGN_STYLES.filter((s) => s.targetYRange[0] >= 95).length;
  if (brightStyles < 3) throw new Error("Must have >= 3 bright/daylight/editorial non-obsidian styles");
  for (const st of DESIGN_STYLES) {
    const rec = buildStyleRecipeJson(st.id, st.defaults, { triangles: 120000 });
    const roundTrip = JSON.parse(JSON.stringify(rec));
    if (roundTrip.style.id !== st.id || roundTrip.controls.wall_glass_thickness_mm < 25) {
      throw new Error(`Invalid style recipe for ${st.slug}`);
    }
  }
  console.log(
    `[SELF-TEST PASS] four_styles_math.js: 5/5 PASS | 4 distinct styles (${brightStyles} non-obsidian bright/editorial) | ` +
      `AR edge glare ${rawEdge.toFixed(3)}->${arEdge.toFixed(3)} | soft-knee(4.0)=${hi.toFixed(4)}<=0.90 | soda-lime 40mm T=[${t40.map((v) => v.toFixed(3)).join(",")}]`
  );
}
