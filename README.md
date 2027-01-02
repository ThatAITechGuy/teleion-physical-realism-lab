# Teleion Physical Realism Lab

Tools and rules for making real-time 3D look less like computer graphics.

![Fluted glass test](renders/p1_fluted_glass_pavilion.png)

| Part | What it is |
|---|---|
| `guard_v3` | Scores a render from 0 to 100 and names what looks wrong: white edge glare, clipped highlights, mirror-like floors, paper-thin glass, objects that float |
| `optics` | JavaScript helpers for thick glass, glare, lens angles and highlight roll-off |
| `three` | Drop-in Three.js r188 modules: contact shadows, film finish, softer edge highlights and height fog |
| `rating` | Scoring dimensions with an evidence label for every number, and a script that measures how a jump changes with frame rate |
| `PLAYBOOK.md` | Six rules behind the checks, with thresholds and shader code |

## Try it

[Open the before and after demo](https://thataitechguy.github.io/teleion-physical-realism-lab/demo.html). To run everything yourself:

```bash
pip install numpy pillow
npm test
python3 guard_v3/guard_v3_physical_realism.py --image your-render.png
python3 rating/jump.py
```

To add the optics to your own scene:

```js
import { createWinningPostProcessing } from './three/cinema.js';
import { attachCinemaAtmosphereARv3 } from './three/atmosphere.js';

const post = createWinningPostProcessing(renderer, scene, camera, width, height);
const air = attachCinemaAtmosphereARv3({
  scene, camera, composer: post.composer, width, height,
  depthTexture: post.gtaoPass.depthTarget.depthTexture,
});
// each frame
air.syncCamera(camera);
post.composer.render();
```

You need Node 20 or newer and Python 3.10 or newer.

## Findings

[FINDINGS.md](FINDINGS.md) has each result with its numbers and how to repeat it:

- Scaling by elapsed time is not enough: jump height still changes 7% between 30 and 144 Hz.
- Three.js white edge glare: cap grazing reflectivity (F90 between 0.18 and 0.88) and widen roughness from screen-space normals. In clear-coated materials use `clearcoatNormal`, because `geometryClearcoatNormal` is not declared in `lights_physical_fragment` and the shader will not compile.
- A pixel checker gave 89.1 of 100 to a dog-sized ant.
- A git push can fail with HTTP 401 and still print "Everything up-to-date".

## What the score can't see

The checker reads pixel statistics. It does not know what is in the picture. On our own concept art it gave 89 to an image where a one-inch ant looked as big as a dog, and it marked down a matte stone floor as a mirror. Use it to catch lighting faults, then have a person check scale, anatomy and composition.

The scenes in `renders` came from a separate Three.js project that is not included here.

MIT licence.
## Added Kit

- [`kits/teleion-optics-and-guard-v3/`](kits/teleion-optics-and-guard-v3/README.md) — Standalone MIT-licensed AP-R17..AP-R22 anti-glare optical core (`cinema_core_v3_optics.js`, `optical_thickness_math.js`), style-aware Guard v3 physical realism critic (`guard_v3_physical_realism.py`), zero-import Blood `v0.0.28` `.wasm` kernels (`blood_ar_atmosphere`, `blood_optics_v2`, `blood_guard_v3`), playbook, and self-test suite.

### Added Kit · Wave 42 Recursive, Recurrent, Multi-Faceted 3D Realism Learning System
- **[`kits/teleion-recursive-3d-realism-loop/`](kits/teleion-recursive-3d-realism-loop/)** — Zero-import Pure-Blood `v0.0.28` Wasm 7-facet 3D realism learner (`build/blood_recursive_learner.wasm`, `48,088 B`, `0` imports), Anti-Goodhart Pareto atomic rollback (`9` caught), cross-scene recurrent episodic memory transfer (`+34.01 pts` Pass-1 gain, `3 -> 0` rollbacks on Flagship 3), declarative `.humanlang` contract (`7/7` PASS), 3 non-monoculture Flagship Pass `0 -> 5` progressions (`92.21` mean 7-facet / `89.31` mean Guard v3 / `0.00%` edge white glare), and standalone offline [`Teleion-Recursive-3D-Realism-Explorer.html`](kits/teleion-recursive-3d-realism-loop/Teleion-Recursive-3D-Realism-Explorer.html).

### Added Kit · Wave 44A Unified Codex 18-Agency MoE + Pure-Blood Wasm 6-Variation Lab
- **[`kits/teleion-unified-codex-recursive-lab/`](kits/teleion-unified-codex-recursive-lab/)** — Deeply parameterized (`26` tunable settings in `experiment_config.json`) 6-variation (`V1..V6`) side-by-side comparison workbench unifying Codex's 3-tier 18-Agency MoE Council & historical ledgers (`autolearn_evolution_ledger.jsonl` Gen 0->8 `94.79->96.71`, `terrain-and-form` `100`-run `learning.jsonl`, `critique_100q`) with Pure-Blood zero-import Wasm (`blood_recursive_learner`, `blood_guard_v3`, `blood_optics_v2`) and `AP-V01..V04` Anti-Plain-Block gating (`0` blocks/warns on V4–V6, `0.00%` glare, interactive A/B curtain [`Teleion-Unified-Recursive-Comparison-Workbench.html`](kits/teleion-unified-codex-recursive-lab/Teleion-Unified-Recursive-Comparison-Workbench.html)).

---

## Part of Teleion Labs Open Ecosystem
- **Browse the Live Index:** [index.teleionlabs.com](https://index.teleionlabs.com/)
- **Search & Verify Technical Intel (0-Key MCP):** [intel.teleionlabs.com](https://intel.teleionlabs.com/) (`https://intel.teleionlabs.com/mcp`)
- **Remix Verified Facts into Prompts:** [Teleion Bit Remixer](https://thataitechguy.github.io/teleion-bit-remixer/)
- **Shared Company Memory for Teams & AI Agents (10-Day Free Trial):** [teleionlabs.com](https://teleionlabs.com/)
