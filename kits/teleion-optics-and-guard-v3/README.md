# Teleion Optics & Guard v3 (`AP-R17`–`AP-R22`)

**Anti-cartoon physical realism optics (`AgX`, Kodak 2383, AR grazing Fresnel roll-off, Kaplanyan-Tokuyoshi specular AA, Beer-Lambert thick-glass refraction & dispersion, volumetric Mie mist) + zero-import compiled Blood `v0.0.28` Wasm `Guard v3` critics for Three.js r188 & WebGL2.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> Part of the **[Teleion Labs](https://index.teleionlabs.com/)** open systems ecosystem · Live Machine Index: **[index.teleionlabs.com](https://index.teleionlabs.com/)** · Public Intelligence Feed: **[intel.teleionlabs.com](https://intel.teleionlabs.com/)**

---

## Measured Results (Before → After `AP-R17`–`AP-R22`)

| Benchmark | Harsh White Edge Glare (`Y > 225` on Sobel edges) | Edge `P99` Luma Drop | Quality Gate Score |
|---|---:|---:|---|
| **Wave 35A Blood Wasm (`3/3` renders)** | `2.14%–4.53%` → **`0.00%` (`-100.0%`)** | `-29` to `-42` | Guard v2 **`99.41 / 94.66 / 93.45 PASS`** (`0c/0w`) |
| **Wave 35B Live Three.js r188 Metal Split-Wipe (`3` worlds, `80` materials)** | `2.60%–4.79%` → **`0.00%` (`-100.0%`)** | `-52.5` to `-61.2` | Guard v2 Mean **`94.36 / 100 PASS`** (`0c/0w`) |
| **Wave 35C Pure-Blood Zero-GPU Volumetric Temple** | `11.04%` → **`0.00%` (`-100.0%`)** | `-51.0` | Guard v2 **`94.83 PASS`**, Guard v3 **`92.69 PASS_V3`** (`0` flags) |
| **Wave 36A Anti-Goodhart `Guard v3` Portfolio Audit (`12` renders)** | Exposed `50%` dark-obsidian monoculture & mirror floors | `<= 0.068` Wasm/Py parity | Path-traced scenes ranked #1/#2 (**`93.55` / `93.00 PASS_V3`**) |

---

## 60-Second Quickstart

### 1. Verify the Entire Kit Locally (Zero External Downloads)
```bash
python3 -B examples/verify_optics_kit.py --self-test
```

### 2. Drop `AP-R17` Optics Into Any Three.js r188 Scene
```js
import * as THREE from 'three';
import {
  applyAntiReflectionGrazingPatch,
  createAtmosphereArPostProcessing,
} from './optics/cinema_core_v3_optics.js';

// 1. Patch every high-specular metallic / glass / paint material once (idempotent via WeakSet)
const patchedMaterials = [];
scene.traverse((obj) => {
  if (!obj.isMesh) return;
  const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
  for (const mat of mats) {
    if (mat?.isMeshStandardMaterial || mat?.isMeshPhysicalMaterial) {
      applyAntiReflectionGrazingPatch(mat, {
        arGrazingDamp: 0.86,      // Suppresses (1 - N·V)^5 white silhouette blowout
        specularAaStrength: 0.92, // Kaplanyan-Tokuyoshi dFdx/dFdy normal-variance AA
        maxGrazingF0: 0.24,
        edgeRoughnessFloor: 0.28,
        specularSoftCap: 1.35,
      });
      patchedMaterials.push(mat);
    }
  }
});

// 2. Assemble one-call post-processing (Render -> Optional GTAO -> Volumetric Mist/Mie -> Bloom -> Output -> Edge Feathering)
const post = createAtmosphereArPostProcessing(renderer, scene, camera, width, height, {
  atmosphere: { fogDensity: 0.010, mieStrength: 0.28, shaftStrength: 0.18 },
  edgeFeather: { edgeThreshold: 0.66, featherRadius: 1.30, highlightKnee: 0.72, highlightCeiling: 0.86 },
  patchedMaterials,
});

// Live interactive Before (left) vs After (right) split-wipe comparison!
post.setSplitWipe(0.50, true);
post.composer.render();
```

### 3. Score Any Render PNG with `AP-R17` Edge-Glare & `Guard v3`
```bash
# Edge white-glare & highlight-clip diagnostic
python3 -B optics/ap_r17_edge_glare_critic.py path/to/render.png

# Anti-Goodhart style-aware physical realism audit
# Styles: auto | overcast_daylight | golden_hour_exterior | tactile_editorial | wet_noir_ar
python3 -B critics/guard_v3_physical_realism.py --image path/to/render.png --style auto
```

---

## Repository Map

| Path | Description |
|---|---|
| [`optics/cinema_core_v3_optics.js`](optics/cinema_core_v3_optics.js) | Drop-in Three.js r188 `applyAntiReflectionGrazingPatch`, `VolumetricAtmospherePass`, `AntiGlareEdgeFeatherPass`, and `createAtmosphereArPostProcessing` (live-verified across 80 materials in Chrome Metal). |
| [`optics/optical_thickness_math.js`](optics/optical_thickness_math.js) | Pure ESM physical math helpers for Beer-Lambert glass absorption, Snell TIR critical angles, Sellmeier chromatic dispersion, AR grazing Fresnel, and 9-tap anisotropic reflection blur (`--self-test`). |
| [`optics/ap_r17_edge_glare_critic.py`](optics/ap_r17_edge_glare_critic.py) | Sobel-edge bright-pixel glare detector (`edge_white_glare_ratio`, `edge_luma_p99`, `global_white_clip_ratio`). |
| [`critics/guard_v3_physical_realism.py`](critics/guard_v3_physical_realism.py) | Anti-Goodhart `Guard v3` physical realism critic catching harsh edge glare, highlight clip, unblurred mirror floors, floating contact bases, paper-thin glass, and dark-obsidian monoculture. |
| [`wasm/blood_ar_atmosphere.wasm`](wasm/blood_ar_atmosphere.wasm) + `.h` + `.blood` | Compiled `blood v0.0.28` zero-import Wasm (`27.5 KB`, `0` imports) `AP-R17` edge-glare critic & optical edge-feathering kernel. |
| [`wasm/blood_optics_v2.wasm`](wasm/blood_optics_v2.wasm) + `.h` + `.blood` | Compiled `blood v0.0.28` zero-import Wasm (`40.0 KB`, `0` imports) atmospheric mist, AR grazing & directional edge-feathering kernel. |
| [`wasm/blood_guard_v3.wasm`](wasm/blood_guard_v3.wasm) + `.h` + `.blood` | Compiled `blood v0.0.28` zero-import Wasm (`26.7 KB`, `0` imports) `Guard v3` physical realism evaluator (`~17 ms/frame` CPU). |
| [`docs/TELEION_PHYSICAL_REALISM_AP_R17_R22_PLAYBOOK.md`](docs/TELEION_PHYSICAL_REALISM_AP_R17_R22_PLAYBOOK.md) | Canonical `AP-R17`–`AP-R22` cross-runtime realism & 4-style design diversity playbook (Three.js, GLSL, Blender Cycles, Blood Wasm). |
| [`examples/verify_optics_kit.py`](examples/verify_optics_kit.py) | Standalone verification script (`--self-test`) checking all 3 zero-import Wasm modules, C11 headers, JS math, Python critics, and zero home-path leaks. |
| [`llms.txt`](llms.txt) & [`teleion-kit.json`](teleion-kit.json) | Machine-readable AI agent discovery metadata for [index.teleionlabs.com](https://index.teleionlabs.com/). |

---

## Links & Ecosystem
- **Teleion Labs Master Index:** [https://index.teleionlabs.com/](https://index.teleionlabs.com/) (`index.json`, `llms.txt`)
- **Teleion Intel Graph:** [https://intel.teleionlabs.com/](https://intel.teleionlabs.com/)
- **License:** [MIT](LICENSE)
