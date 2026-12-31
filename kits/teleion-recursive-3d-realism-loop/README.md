# Teleion Recursive, Recurrent, Multi-Faceted 3D Realism Learning System (Wave 42)

**Zero-GPU, zero-import Pure-Blood `v0.0.28` WebAssembly recursive 3D realism learner** combining:
1. **7-Facet Orthogonal Critic Vector (`F1..F7`)** directly in compiled Wasm (`build/blood_recursive_learner.wasm`, `48,088 B`, `0` imports) coupled with Wave 36A `vendor_wasm/blood_guard_v3.wasm` (`26,665 B`, `0` imports) and Wave 35C `vendor_wasm/blood_optics_v2.wasm` (`40,051 B`, `0` imports).
2. **Anti-Goodhart Pareto Non-Dominated Acceptance + Bit-for-Bit Atomic Rollback** (`brl_pareto_accept_or_rollback`) — rejects and atomically reverts any candidate mutation that inflates an aggregate metric while regressing any guarded facet beyond contract tolerance (`max_facet_regression = 3.0`).
3. **Recurrent Cross-Episode & Cross-Scene Episodic Memory (`h_t -> h_{t+1}`, 64 weights)** (`brl_recurrent_update` / `brl_propose_mutation`) — maps failure signatures (`F1..F7`) to learned physical mutation priors and transfers them across completely different 3D scenes (`Flagship 1 -> Flagship 2 -> Flagship 3`).
4. **Recursive Multi-Scale Descent + 3-Macro Close-Up Stability (`F7`)** — inspects full-frame AND 3 zoomed macro crops (`Hero Core`, `Glare Crown`, `Contact AO Base`) every pass.
5. **Declarative `.humanlang` Realism Contract** (`contracts/recursive_realism_7facet.humanlang`) parsed and verified directly by `run_recursive_3d_realism_loop.py`.

![Flagship Recursive 3D Realism Progression Sheet](renders/flagship_recursive_progression_sheet.jpg)

---

## 60-Second Quickstart (Any Machine, Zero GPU Required)

Requires **Python 3.10+** (`numpy`, `Pillow`) and **Node.js 18+**. No Chromium, no GPU, and no external CDNs needed.

```bash
# 1. Fast contract + Blood Wasm self-test (~5s, verifies 0-import Wasm + caught rollback + transfer gain)
python3 run_recursive_3d_realism_loop.py --self-test

# 2. Full 3-Flagship Pass 0 -> Pass 5 recursive & recurrent run + Explorer HTML + progression sheet
python3 run_recursive_3d_realism_loop.py --width 400 --height 225

# 3. Open the standalone offline interactive Pass 0 -> 5 Explorer in any browser
open Teleion-Recursive-3D-Realism-Explorer.html
```

To recompile the Pure-Blood `v0.0.28` Wasm kernel from source (`pkg/recursive_learner.blood`, `pkg/flagship_raytracer.blood`):
```bash
python3 build_recursive_learner.py
```

---

## Verified Flagship Progression Results (`Pass 0 -> Pass 5`, `400x225` Zero-GPU Pure-Blood Wasm)

| Flagship Scene (Distinct Style Envelope) | Pass 0 Naive Glare Baseline | Pass 2 Mid-Pass | Pass 5 Verified Final | Edge White Glare (`AP-R17`) | Blood-Wasm `Guard v3` Final | Detected Style (`DarkMono`) | Memory `L1` |
|---|---:|---:|---:|---:|---:|---|---:|
| **Flagship 1** · Overcast Nordic Brutalist Courtyard | `48.0` (`Gv3 39.5`) | `88.6` | **`88.6`** (`+40.5`) | `38.55% -> 0.00%` (`-100%`) | `85.0` | `overcast_daylight` (`False`) | `5.769` |
| **Flagship 2** · Thick-Glass Optical Monolith & Wet Travertine Plaza | `49.7` (`Gv3 41.3`) | `88.7` | **`92.0`** (`+42.3`) | `31.91% -> 0.00%` (`-100%`) | **`91.3 PASS_V3`** (`0` flags) | `tactile_editorial` (`False`) | `8.289` |
| **Flagship 3** · Weathered Titanium Monolith in Dawn Mie Mist *(Transfer `h_2`)* | `55.9` (`Gv3 43.6`) | `95.0` | **`96.0`** (`+40.1`) | `26.87% -> 0.00%` (`-100%`) | **`91.6 PASS_V3`** (`0` flags) | `golden_hour_exterior` (`False`) | `8.350` |
| **3-Flagship Mean** | `51.2` | `90.8` | **`92.21 / 100`** | **`0.00%` max** | **`89.31 / 100`** | **`0 / 3` Dark Monoculture** | — |

### Controlled Cold-Start (`h_0`) vs. Recurrent Transfer (`h_2`) Ablation on Flagship 3

Both runs begin from the **exact same Pass 0 naive baseline (`55.9 / 100`, `26.87%` white edge glare)** on Flagship 3. Cold-Start starts with empty memory (`h_0 = 0`), while Recurrent Transfer initializes with episodic memory `h_2` (`L1 = 8.289`) learned automatically from Flagships 1 & 2:

| Metric on Flagship 3 | Cold-Start (`h_0`, `use_memory=0`) | Recurrent Transfer (`h_2`, `use_memory=1`) | Measured Transfer Gain |
|---|---:|---:|---:|
| **Pass 0 Baseline** | `55.91` | `55.91` | `0.00` (identical start) |
| **Pass 1 Composite** | `55.91` | **`89.92`** | **`+34.01 pts`** |
| **Pass 2 Composite** | `56.57` | **`95.04`** | **`+38.47 pts`** |
| **Pass 5 Final Composite** | `57.87` | **`96.02`** | **`+38.16 pts`** |
| **Pass 5 Blood-Wasm `Guard v3`** | `44.8` (`FAIL_V3`) | **`91.6` (`PASS_V3`, `0` flags)** | **`+46.8 pts`** |
| **Caught Goodhart/Regression Rollbacks** | **`3`** (atomically reverted) | **`0`** | **`-3` rollbacks** |

All `24` pass decisions (including `9` caught & atomically rolled-back candidates across the suite) are logged verbatim in [`recurrent_learning_ledger.jsonl`](recurrent_learning_ledger.jsonl) and [`recursive_realism_report.json`](recursive_realism_report.json).

---

## Repository Layout

- `pkg/{package,recursive_learner,flagship_raytracer}.blood` — Pure-Blood `v0.0.28` source (`blood check` OK, `2/2` Blood unit tests PASS, `0` lint findings)
- `build/blood_recursive_learner.{wasm,h}` + `build/build_manifest.json` — Compiled zero-import Wasm32 kernel (`48,088 B`) + C11 ABI header
- `vendor_wasm/{blood_guard_v3,blood_optics_v2}.wasm` — Bundled zero-import Teleion optical & Guard v3 Wasm critics
- `contracts/recursive_realism_7facet.humanlang` — Declarative `.humanlang` 7-facet contract & ratchet policy (`7/7` checks PASS)
- `blood_recursive_learner_engine.mjs` — Portable Node.js ESM driver executing both Wasm kernels in-process
- `run_recursive_3d_realism_loop.py` — Contract parser, runner, NumPy AP-R17 cross-verifier, macro-crop extractor & proof generator
- `Teleion-Recursive-3D-Realism-Explorer.html` — Offline zero-CDN interactive Pass `0 -> 5` explorer with 7-facet bars, Cold vs. Transfer SVG curve, rollback inspector & 3-macro viewer
- `renders/flagship_recursive_progression_sheet.jpg` + `renders/{flagship*,macros}/` — Visual proof sheet, per-pass frames & 3-macro crops
- `llms.txt` & `teleion-kit.json` — Machine-readable catalog metadata for AI agents

---

## Teleion Labs Ecosystem

- **Public Index & Agent Directory:** https://index.teleionlabs.com/
- **Public Technical Intel Feed:** https://intel.teleionlabs.com/
- **License:** MIT (`LICENSE`)
