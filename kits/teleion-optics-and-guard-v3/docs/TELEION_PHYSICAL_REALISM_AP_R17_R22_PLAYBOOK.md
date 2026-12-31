# Teleion Physical Realism & Design Diversity Playbook (`AP-R17` – `AP-R22`)

**Canonical Engineering Standard:** Phases 35–36+ · **Effective:** `2026-12-31`  
**Scope:** Canonical extension of `AP-R01`–`AP-R16` and `QV-01`–`QV-12` across **Three.js r188 / GLSL ES 3.00**, **Blender 5.3.1 Cycles Metal**, **Blood `v0.0.28` Zero-Import Wasm**, and **Anti-Goodhart `Guard v3`**.  
**Non-Destructive Notice:** Standalone canonical specification for physical realism optics and anti-Goodhart verification.

> **Core Anti-Goodhart Art-Direction Principle:** A high `Guard v2` score (`85–97/100`) is necessary, NOT sufficient, for photographic realism. Human eyes immediately detect six subtle CG giveaways that single-envelope heuristics miss: **(1)** harsh white grazing edge streaks, **(2)** paper-thin zero-thickness shells, **(3)** razor-sharp "video-game chrome mirror" wet floors, **(4)** milky flat fake glass lacking Beer-Lambert absorption & refraction, **(5)** dark-obsidian/tungsten studio monoculture, and **(6)** sterile floating bases lacking shadow-gap contact grounding. **`AP-R17` through `AP-R22` eliminate all six at the physics, shader, geometry, and verification root.**

---

## 1. Master Threshold & Anti-Goodhart Verification Matrix (`AP-R17` – `AP-R22`)

| Rule | Physical Realism Domain | CG Tell Eliminated | Hard `Guard v3` Pass Threshold | Flagship Target | Verification Stack |
|---|---|---|---|---|---|
| **`AP-R17`** | **Volumetric Atmosphere, AR Grazing Dampening & Specular Edge Feathering** | 1-px clipped white Fresnel bevel streaks & harsh unfeathered highlight shoulders | `edge_white_glare_ratio <= 3.5%` · `highlight_clip_ratio <= 0.8%` | `<= 2.5%` glare · `<= 0.4%` clip · `>= 75%` drop vs raw | `ap_r17_edge_glare_critic.py` + `blood_ar_atmosphere.wasm` + `guard_v3_physical_realism.py` |
| **`AP-R18`** | **Solid Physical Thickness & Beveled Wall Returns** | Paper-thin `DoubleSide` planes posing as walls, panels, glass, or frames | `0` naked edges on hero solids · `>= 18 mm` glass / `>= 25 mm` returns / `>= 150 mm` reveals | Closed manifold solids (`χ` verified) + `2–5 mm` shadow-gap reveals | Half-edge topology audit (`naked_edges == 0`) + macro bevel crop inspection |
| **`AP-R19`** | **Roughness-Blurred, Anisotropic & Contact-Occluded Reflections** | Razor-sharp pinhole "chrome-mirror" wet floors ignoring surface roughness | `mirror_reflection_unblurred_score` PASS (zero raw mirror-clone floors) | Distance-scaled anisotropic blur + puddle mask + capillary ripples + contact meniscus | `guard_v3_physical_realism.py` (`MIRROR_FLOOR` = 0) + floor grazing crop |
| **`AP-R20`** | **Thick-Glass Beer-Lambert Absorption, Physical IOR, TIR & Dispersion** | Milky alpha-blended `opacity: 0.3` sheets with zero refraction or edge tint | `optical_thickness_refraction_score` PASS · real `IOR` (`1.45–2.42`) + Beer-Lambert $e^{-\sigma_a d}$ | Darkened internal TIR bevels + chromatic dispersion + clear background parallax | `guard_v3_physical_realism.py` + `blood_photon_materials.wasm` Sellmeier parity |
| **`AP-R21`** | **Non-Monoculture 4-Style Design Diversity & Style-Aware Envelopes** | Dark-obsidian + tungsten monoculture overfit to dark-scene metrics | Passes **style-specific** `Guard v3` tonal envelope (`overcast_daylight`, `golden_hour_exterior`, `tactile_editorial`, `wet_noir_ar`) | `>= 3` distinct non-obsidian styles verified across studio portfolio | Style-calibrated `guard_v3_physical_realism.py --style <id>` (`DARK_MONOCULTURE` = 0) |
| **`AP-R22`** | **Shadow-Gap Contact Grounding & 3-Scale Micro-Imperfection Breakup** | Floating/glowing object bases & uniform sterile plastic shaders | `contact_grounding_score` PASS · roughness variance `Δr >= 0.08` across hero surfaces | `GTAO` + analytical base meniscus darkening (`d < 40 mm`) + 3-scale dust/wear/grain | `guard_v3_physical_realism.py` + mandatory 3-macro `read_file` human-eye review |

---

## 2. `AP-R17` — Volumetric Atmosphere, AR Grazing Dampening & Specular Edge Feathering

### Optical Root Cause
Standard Schlick Fresnel $F(\theta) = F_0 + (1 - F_0)(1 - \mathbf{N}\cdot\mathbf{V})^5$ drives reflectivity to `1.0` at grazing angles. On curved car fenders, beveled metallic trim, or thin architectural arrises under bright PMREM IBLs, subpixel normal curvature creates narrow `1–2 px` streaks that blow out to digital `Y = 255` white.

### Mandatory 3-Part Physical Fix
1. **Kaplanyan-Tokuyoshi Screen-Space Specular AA + AR Grazing Dampening:** Broaden perceptual roughness from screen-space normal derivatives (`dFdx(N)`, `dFdy(N)`) and apply anti-reflection grazing attenuation (`arGrazingDamp ∈ [0.35, 0.72]`, `maxGrazingF0 <= 0.65` on coated/matte alloys) so thin edges scatter softly instead of aliasing to white.
2. **Multi-Layer Volumetric Exponential Height Fog + Mie Forward Scattering:** Layer altitude-attenuated fog $\rho(y) = \rho_0 e^{-k_y \max(0, y - y_0)}$ with Henyey-Greenstein Mie forward phase $p_{\text{HG}}(\cos\theta, g)$ (`g ∈ [0.62, 0.84]`) and distance-coupled specular dampening so distant highlights dissolve into atmospheric depth.
3. **Luminance-Guided Optical Edge Feathering + Soft-Knee Highlight Shoulder + Warm Halation:** Detect high-luminance edges (`Sobel(Y) > 0.14 && Y > 0.70`), apply subtle `0.8–1.6 px` optical MTF feathering, compress highlights smoothly above `knee = 0.76` toward a soft film ceiling `<= 0.90` (`0` hard `Y=255` digital clipping), and add restrained warm emulsion halation.

### Concrete Code Patterns

#### Three.js r188 / GLSL ES 3.00 (`cinema_core_v3_optics.js` Pattern)
```glsl
// 1) Material Fragment Hook (Kaplanyan-Tokuyoshi Specular AA + AR Grazing Dampening)
vec3 dndx = dFdx(vNormal);
vec3 dndy = dFdy(vNormal);
float normalVar = clamp(dot(dndx, dndx) + dot(dndy, dndy), 0.0, 1.0);
float ktRough2 = clamp(roughnessFactor * roughnessFactor + uSpecularAaStrength * normalVar, 0.015, 0.98);
roughnessFactor = sqrt(ktRough2);

float ndotv = clamp(abs(dot(normalize(normal), normalize(geometryViewDir))), 0.0, 1.0);
float grazing = pow(1.0 - ndotv, 4.0);
// Dampen grazing specular blowout on edges & add subtle roughness lift at silhouette
float arDamp = mix(1.0, 1.0 - uArGrazingDamp, grazing);
reflectedLight.indirectSpecular *= arDamp;
reflectedLight.directSpecular   *= mix(1.0, arDamp, 0.65);

// 2) Post-Process Soft-Knee Highlight Shoulder + Optical Edge Feathering (AntiGlareEdgeFeatherPass)
float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
float softLuma = (luma > uKnee)
  ? uKnee + (uCeiling - uKnee) * tanh((luma - uKnee) / max(0.001, uCeiling - uKnee))
  : luma;
col *= softLuma / max(luma, 1e-4);
float edgeMask = smoothstep(0.12, 0.34, sobelMag) * smoothstep(0.68, 0.92, luma);
col = mix(col, mtfBlur3x3, edgeMask * uEdgeFeatherStrength);
```

#### Blender 5.3.1 Cycles Metal (`bpy`)
- Enable **Cycles AgX** (`scene.view_settings.view_transform = 'AgX'`, `look = 'AgX - Punchy'` or `'AgX - Medium High Contrast'`), keep `Specular IOR Level` realistic (`0.35–0.50` on dielectrics, `Coat Roughness >= 0.12` for non-mirror clearcoats), attach a **World Volume Scatter** (`Density 0.002–0.012`, `Anisotropy 0.65–0.80`) or depth-clamped volume box, and add subtle Compositor **Glare (Fog Glow, Threshold `1.4`, Mix `-0.82`)** for filmic halation without clipping edges to `255`.

#### Blood `v0.0.28` Zero-Import Wasm (`blood_ar_atmosphere.wasm` / `blood_optics_v2.wasm`)
```text
// Pure-Blood CPU/Wasm soft-knee + AR grazing roll-off + 3x3 luminance-guided edge feathering
let grazing = pow_f64(1.0 - clamp_f64(ndotv, 0.0, 1.0), 4.0);
let ar_mult = 1.0 - ar_grazing_damp * grazing;
let soft_y  = if y > 0.76 { 0.76 + 0.14 * tanh_f64((y - 0.76) / 0.14) } else { y };
// Blend pixel with 3x3 Gaussian-MTF neighbor average weighted by Sobel(Y) * smoothstep(0.70, 0.92, Y)
```

---

## 3. `AP-R18` — Solid Physical Thickness, Beveled Wall Returns & Architectural Mass

### Optical Root Cause
Single-sided zero-thickness meshes (`PlaneGeometry` / open shells with `side: THREE.DoubleSide`) cast razor-thin impossible shadows, leak light at corners, show zero edge-return specular roll, and fail physical slicing/refraction immediately.

### Mandatory Thickness & Reveal Standards
- **Solid Architectural Glass & Lenses:** Closed watertight manifolds with **`>= 18 mm` to `42 mm`** physical wall thickness (dual outer + inner surfaces with chamfered rim bevels).
- **Wood Louvers, Plaster Walls, Metal Housings & Plinths:** Minimum **`>= 25 mm`** extruded thickness with **`>= 2–6 mm`** beveled edge returns (`>= 3` bevel segments on curved/hero corners).
- **Window & Door Apertures (`AP-R08` Reinforcement):** Physically recessed reveals **`>= 150 mm`** deep with interior room/backstop geometry and **`2–5 mm`** shadow-gap joints between dissimilar materials (e.g. timber meeting concrete or glass channel meeting stone).

### Concrete Code Patterns
- **Three.js r188:** Never use `DoubleSide` planes for solid walls or glass; construct closed extruded profiles (`ExtrudeGeometry` with `bevelEnabled: true, bevelSegments: 4, bevelSize: 0.008, bevelThickness: 0.008`) or watertight indexed buffers emitted by Blood (`blood_arch_mesh.wasm` / `blood_stl_sfx_forge.wasm` / `blood_polygon_pixel.wasm` Catmull-Clark Level-2 SubD).
- **Blender 5.3.1 `bpy`:** Stack `Solidify` (`thickness >= 0.025`, `use_rim = True`) -> `Bevel` (`width = 0.004..0.012`, `segments = 3`, `harden_normals = True`) -> `WeightedNormal` (`keep_sharp = True`) on every architectural shell before `asset_mark()` and dual `.GLB`/`.STL` export.
- **Blood `v0.0.28`:** Generate closed double-walled manifolds (outer shell + reversed-winding inner shell + stitched chamfer rim) and verify `naked_edges == 0`, `non_manifold_edges == 0`, and `signed_volume_cm3 > 0`.

---

## 4. `AP-R19` — Roughness-Blurred, Anisotropic & Contact-Occluded Wet Reflections

### Optical Root Cause
A default `THREE.Reflector` renders an infinitely sharp planar mirror across the entire floor regardless of puddle depth, asphalt porosity, surface roughness, or contact shadows underneath vehicles/columns — producing an instant "2010 video-game wet mirror" artifact.

### Mandatory Physical Reflection Rules
1. **Distance-Scaled Anisotropic Reflection Blur:** Sample the planar reflection buffer with a vertically elongated multi-tap Poisson/box-Gaussian kernel whose radius scales with **`surfaceRoughness * (0.35 + 1.65 * heightAboveFloor)`** — sharp near the contact line, progressively diffused higher up!
2. **Variable Puddle Mask & Capillary Ripples:** Modulate wet reflectivity with low-frequency world-space puddle masks (dry porous stone/asphalt patches breaking up continuous sheets!) plus subtle high-frequency capillary ripple normal perturbation.
3. **Contact Meniscus Occlusion:** Darken reflection energy exponentially (`exp(-contactProximity)`) and deepen diffuse albedo (`0.42–0.65×` wet-porosity darkening) right underneath resting tires, plinths, and walls so reflections never glow underneath solid objects.

### Concrete Code Patterns

#### Three.js r188 Custom `Reflector` Shader (`onBeforeCompile` / Custom `ShaderMaterial`)
```glsl
// Anisotropic roughness-blurred, ripple-perturbed, contact-occluded planar reflection
vec2 puddleUv = vWorldPos.xz * 0.18;
float puddleMask = smoothstep(0.32, 0.74, fbm2(puddleUv));
float effRough = mix(0.68, uWetRoughness, puddleMask);
vec2 ripple = vec2(sin(vWorldPos.x * 38.0 + uTime * 1.4), cos(vWorldPos.z * 41.0 - uTime * 1.1)) * uCapillaryAmp * puddleMask;

vec2 baseUv = vProjUv.xy / vProjUv.w + ripple;
float blurPx = (0.6 + effRough * 14.0) * uReflectionBlurScale;
vec3 refl = vec3(0.0);
float wSum = 0.0;
// 9-tap anisotropic vertical streak kernel (wet surfaces stretch highlights vertically)
for (int i = -4; i <= 4; i++) {
  float fi = float(i);
  float w = exp(-0.18 * fi * fi);
  vec2 tap = baseUv + vec2(fi * 0.25, fi * 1.35) * blurPx * uInvResolution;
  refl += texture2D(tDiffuse, clamp(tap, 0.002, 0.998)).rgb * w;
  wSum += w;
}
refl /= wSum;
// Contact meniscus darkening + Fresnel Schlick grazing roll-off (no chrome mirror!)
float contactAo = mix(1.0, smoothstep(0.0, 0.22, vContactDist), uContactMeniscus);
float fresnel = mix(0.04, 0.62, pow(1.0 - ndotv, 4.0)) * (1.0 - uArGrazingDamp * 0.45 * pow(1.0 - ndotv, 5.0));
vec3 wetFloor = mix(dryBase * mix(1.0, 0.52, puddleMask), refl, fresnel * puddleMask) * contactAo;
```

#### Blender 5.3.1 Cycles Metal
- Drive `Principled BSDF` `Roughness` with a multi-scale Noise/Musgrave puddle mask (`0.06` in puddles blended to `0.58` on damp asphalt, NEVER uniform `0.00`!), feed a subtle `0.002` Bump ripple into `Coat Normal`, and let Cycles path-traced GGX multiple-scattering naturally blur distant reflections and darken contact crevices.

---

## 5. `AP-R20` — Thick-Glass Beer-Lambert Absorption, Physical IOR, TIR & Dispersion

### Optical Root Cause
Setting `transparent: true, opacity: 0.35` skips Snell's law refraction, skips internal light travel distance, and looks like pale frosted plastic film rather than solid optical glass or crystal.

### Exact Optical Physics
- **Beer-Lambert Volumetric Absorption:** Light traveling distance $d$ through a solid medium attenuates exponentially by wavelength:
  $$T(\lambda, d) = \exp(-\sigma_a(\lambda) \cdot d)$$
  Real thick architectural soda-lime glass (`n = 1.52`) appears nearly clear face-on (`d = 15 mm`) but turns rich emerald/bottle-green along thick edges and internal reflections (`d = 80–250 mm`) due to iron-oxide absorption.
- **Sellmeier Chromatic Dispersion:** Refractive index varies with wavelength $n(\lambda)$ (`N-BK7 = 1.5168`, `Quartz = 1.4585`, `Synthetic Ruby = 1.7682`, `CVD Diamond = 2.4175` at `587.6 nm`), splitting grazing refractions and caustics subtly without cartoonish neon rainbows.
- **Internal Total Internal Reflection (TIR):** When $\sin\theta_t = \frac{n_1}{n_2}\sin\theta_i > 1$, internal bevel edges reflect darkly/sharply, defining the tactile weight of real thick glass!

### Concrete Code Patterns

#### Three.js r188 `MeshPhysicalMaterial` (Thick Fluted/Architectural Glass)
```js
const thickSodaLimeGlass = new THREE.MeshPhysicalMaterial({
  color: new THREE.Color(0xf6faf7),
  transmission: 1.0,              // Real screen-space refraction (NOT alpha opacity!)
  opacity: 1.0,
  transparent: false,             // Let transmission pass handle solid refraction
  ior: 1.52,                      // Physical soda-lime glass IOR
  thickness: 0.036,               // 36 mm solid optical path thickness
  attenuationColor: new THREE.Color(0x6e9e86), // Realistic iron-oxide green absorption
  attenuationDistance: 0.14,      // Beer-Lambert e^-1 distance in meters
  roughness: 0.05,                // Subtle optical polish (micro-etched 0.12 for fluted)
  dispersion: 0.22,               // Subtle Three.js r188 physical chromatic dispersion
  specularIntensity: 0.85,
  envMapIntensity: 0.90,
});
```

#### Blender 5.3.1 Cycles Metal (`bpy`)
- Use `Principled BSDF` (`Transmission Weight = 1.0`, `IOR = 1.52`, `Roughness = 0.02..0.08`, `Coat Weight = 0.2`) paired with a **ShaderNodeVolumeAbsorption** connected to `Material Output -> Volume` (`Color = (0.76, 0.93, 0.84)`, `Density = 3.5..8.0`) with `Cycles Max Bounces -> Transmission >= 12` and `Glossy >= 8`.

#### Blood `v0.0.28` Zero-Import Wasm (`blood_photon_materials.wasm`)
- Evaluate exact Sellmeier $n(\lambda)$ across `8` hero wavelengths ($\lambda \in [420, 680]\text{ nm}$), apply Beer-Lambert $\exp(-\sigma_a(\lambda) \cdot d)$ inside refracted ray segments, trace internal TIR bounces up to depth `6`, and integrate through CIE 1931 $\bar{x},\bar{y},\bar{z} \to \text{sRGB} \to \text{ACES} \to \text{OKLab} \le 0.145$.

---

## 6. `AP-R21` — Non-Monoculture 4-Style Photoreal Design Diversity & Style-Aware Envelopes

### Diagnosing the Dark-Obsidian Monoculture Trap
When every 3D scene defaults to a black basalt floor, wet planar mirror, and dark nocturnal tungsten key, automated heuristics can accidentally be Goodharted into treating *dark high-contrast gloss* as synonymous with *photorealism* — while real photography spans bright overcast daylight, warm golden exteriors, and airy north-window product editorial!

### The 4 Canonical Teleion Non-Monoculture Design Styles

| Style ID | Design Language | Target Mean Luma (`Y`) | Target `OKLab P90` | Key / Fill Lighting Ratio & Kelvin | Signature Materials & Atmosphere | Forbidden Crutches |
|---|---|---:|---:|---|---|---|
| **`overcast_daylight`** (`S1`) | **Overcast Scandinavian Daylight Pavilion** | `125 – 175` | `0.025 – 0.085` | `1.4 : 1` soft zenith sky dome (`6200K–6800K`), wide ambient occlusion shadows | Raw lime plaster (`r=0.78`), oiled white oak louvers (`>= 28mm`), matte unglazed terracotta, linen | ZERO dark-room backdrop, ZERO mirror floor, ZERO neon accents |
| **`golden_hour_exterior`** (`S2`) | **Golden-Hour Mediterranean Exterior Telephoto** | `95 – 145` | `0.055 – 0.125` | `4.5 : 1` low `14°` sun (`3600K`) + cool cerulean sky fill (`8200K`) | Thick carved porous travertine (`r=0.65`), AR-damped brushed bronze (`arGrazingDamp=0.55`), dusty Mie haze (`g=0.76`) | ZERO harsh clipped white stone edges (`edge_white_glare <= 2.5%`) |
| **`tactile_editorial`** (`S3`) | **North-Window Industrial & Print Editorial** (Rams / Leica / Kinfolk) | `115 – 168` | `0.020 – 0.090` | `2.6 : 1` large soft north window softbox (`5600K`) + negative-fill bounce cards | Bead-blasted matte aluminum (`r=0.42`), thick `32 mm` soda-lime glass w/ green Beer-Lambert edge, 600gsm cotton plinth, micro-dust roughness breakup | ZERO glowing under-lit bases, ZERO uniform 0-variance metal |
| **`wet_noir_ar`** (`S4`) | **Fixed Anamorphic Wet-Noir (`AP-R17`–`AP-R20`)** | `42 – 82` | `0.045 – 0.120` | `5.5 : 1` motivated practicals + humid Mie rain mist | Roughness-blurred rain-rippled asphalt (`AP-R19`), contact-occluded dark tire/wall bases, thick rain-streaked glass, soft-knee `<= 0.90` highlights | ZERO pinhole chrome-mirror floor, ZERO 1-px white edge streaks |

### Style-Aware `Guard v3` Calibration Rule
Every studio MUST declare its active `style_id` (`overcast_daylight | golden_hour_exterior | tactile_editorial | wet_noir_ar`) in its JSON recipe and pass `guard_v3_physical_realism.py --style <style_id>` so bright Scandinavian daylight (`mean Y = 152`) is evaluated against real daylight photography envelopes rather than penalized for not being dark obsidian!

---

## 7. `AP-R22` — Shadow-Gap Contact Grounding & 3-Scale Micro-Imperfection Breakup

### Optical Root Cause
Two subtle cues betray even high-poly renders: **(a)** objects meeting a floor with a bright reflection or missing crevice shadow (making heavy stone/vehicles look weightless/floating), and **(b)** uniform roughness across an entire surface (making aluminum, plaster, or wood read like procedural CG).

### Mandatory Grounding & Micro-Breakup Standards
1. **Shadow-Gap Reveals (`2–5 mm`):** Separate adjoining architectural planes (wall-to-floor skirting, glass-to-stone channel, cabinet-to-plinth) with true recessed `2–5 mm` shadow gaps so real ambient occlusion draws razor-clean physical seams.
2. **Dual-Layer Contact Occlusion:** Combine **Hardware DepthTexture `GTAOPass`** (short-radius crevice AO) with **analytical contact-meniscus darkening** (`smoothstep(0.0, 0.045, yAboveContact)`) on floor materials directly beneath resting objects so every base sits with tangible physical weight (`contact_grounding_score` PASS).
3. **3-Scale Roughness & Surface Breakup (`Δr >= 0.08`):**
   - **Macro (`1–8 m`):** World-space moisture gradients, sun-bleach variation, foot-traffic polish, or dust accumulation near corners.
   - **Meso (`5–40 cm`):** Scanned CC0 PBR porosity, travertine pitting, lime plaster trowel strokes, wood cathedral grain, or faint handling oil (`Δr >= 0.08` across the roughness map).
   - **Micro (`< 5 mm`):** High-frequency tiled detail normal (`12×–24×`) + GPU `dFdx/dFdy` LEADR slope-variance broadening + subtle anisotropic brushing or bead-blast grain.

---

## 8. Anti-Goodhart Verification Workflow (Mandatory Pre-Ship Checklist)

Never optimize any single scalar metric blindly. Ship every 3D scene, look-dev studio, or Blood renderer ONLY after passing ALL **5 orthogonal verification layers**:

```bash
# 1. Anti-Goodhart Guard v3 + AP-R17 Edge-Glare Critic (Style-Aware Physical Realism)
python3 -B optics/ap_r17_edge_glare_critic.py <render.png>
python3 -B critics/guard_v3_physical_realism.py --style <style_id> --image <render.png>

# 2. Standalone Kit Verification (Zero-Import Wasm, JS syntax, Python critics, zero leaks)
python3 -B examples/verify_optics_kit.py --self-test

# 3. Mandatory Human-Eye Visual Audit (NEVER SKIP!)
# Inspect Hero 3/4 + 3 Macro Close-Ups (Grazing Edge/Bevel, Thick Glass/Refraction, Floor Contact Base).
```

> **Permanent Anti-Goodhart Stop-Rule:** If a render scores `>= 94/100` on `Guard v2` yet shows ANY harsh white edge streak (`edge_white_glare_ratio > 3.5%`), pinhole mirror floor (`MIRROR_FLOOR`), floating base (`FLOATING_BASE`), or milky fake glass on human-eye macro inspection, **it is NOT shipped** — fix the underlying optical shader or geometry and re-verify before signing off.
