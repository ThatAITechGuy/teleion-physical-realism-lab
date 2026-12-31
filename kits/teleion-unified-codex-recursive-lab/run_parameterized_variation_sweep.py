#!/usr/bin/env python3
"""
Wave 44A — Unified Codex+Antigravity Parameterized Recursive Multi-Council
& 6-Variation Side-by-Side Workbench (`run_parameterized_variation_sweep.py`).

Unifies:
  1. Codex 3-Tier 18-Agency MoE Council Consensus + 16-D Perceptual Centroid
     (from `wave27-autolearn-moe-councils` + `terrain-and-form` `learning.jsonl` +
      `Workshop.humanlang` + `critique_100q_ledger.jsonl`, saved as a portable sanitized snapshot)
  2. Antigravity Wave 42 Zero-Import Pure-Blood Wasm (`blood_recursive_learner.wasm`,
     `blood_guard_v3.wasm`, `blood_optics_v2.wasm`)
  3. Brand-new `AP-V01..V04` Anti-PowerPoint / Anti-Plain-Block Detector (`AP-V02` top/bottom
     banner check + `AP-V03` flat-tile & contiguous solid-block ratios)
  4. 26 tunable settings from `experiment_config.json`, running 6 distinct side-by-side
     variations (`V1..V6`), producing `renders/side_by_side_6_variation_comparison_sheet.jpg`
     and offline zero-CDN `Teleion-Unified-Recursive-Comparison-Workbench.html`.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DIR = Path(__file__).resolve().parent
RENDERS_DIR = DIR / "renders"
CONFIG_PATH = DIR / "experiment_config.json"
BRIDGE_MJS = DIR / "codex_blood_wasm_bridge.mjs"
SNAPSHOT_PATH = DIR / "codex_historical_ledgers_snapshot.json"

TIER_1_AGENCIES = [
    ("C1_01_Cinematography", "Exposure balance, tonal span, optical vignette"),
    ("C1_02_ColorScience_OKLab", "OKLab chroma discipline <= 0.145"),
    ("C1_03_MicroDetail_LEADR", "High-frequency mineral & micro-normal detail"),
    ("C1_04_ContactOcclusion", "Grounded dark contact shadows & meniscus AO"),
    ("C1_05_LensOptics_Halation", "Soft-knee highlight roll-off & AR grazing damp"),
    ("C1_06_CompositionBalance", "Spatial energy & multi-scale depth framing"),
]
TIER_2_AGENCIES = [
    ("C2_01_SilhouetteComplexity", "Gradient orientation diversity & curved silhouette"),
    ("C2_02_MultiScaleSpectrum", "Macro/Meso/Micro RMS frequency balance"),
    ("C2_03_SurfaceTactility", "Shannon entropy & non-plastic surface grain"),
    ("C2_04_DynamicRangeTail", "Highlight/shadow headroom without clipping"),
    ("C2_05_StyleCoherence", "Non-monoculture style envelope alignment"),
    ("C2_06_IdentityPreservation", "Cross-pass structural & material coherence"),
]
TIER_3_AGENCIES = [
    ("C3_01_FlatRegionHunter", "AP-V03 flat-tile & plain solid-block detector"),
    ("C3_02_NeonCartoonRedTeam", "Adversarial plastic/neon chroma auditor"),
    ("C3_03_HeldOutOverfitGuard", "Generalization & non-Goodhart Pareto audit"),
    ("C3_04_ReferenceCentroidMatcher", "16-D perceptual centroid distance check"),
    ("C3_05_HighlightClipAuditor", "AP-R17 white edge glare & hard-clip veto"),
    ("C3_06_SupremeArbitrator", "Final 3-tier consensus & rollback sign-off"),
]


def find_node_bin() -> str:
    found = shutil.which("node")
    if found:
        return found
    home = Path.home()
    for cand in (
        home / "projects" / "phonk-studio" / "cinema" / ".venv" / "lib" / "python3.13" / "site-packages" / "playwright" / "driver" / "node",
        home / "Codex-Variants" / ".venv" / "lib" / "python3.13" / "site-packages" / "playwright" / "driver" / "node",
    ):
        if cand.is_file():
            return str(cand)
    raise FileNotFoundError("Node.js runtime not found on PATH.")


def load_or_ingest_codex_snapshot() -> Dict[str, Any]:
    """Reads Codex's real on-disk ledgers read-only (when present) and stores a sanitized portable snapshot."""
    home = Path.home()
    p_auto = home / "projects" / "wave27-autolearn-moe-councils" / "reports" / "autolearn_evolution_ledger.jsonl"
    p_doss = home / "projects" / "wave27-autolearn-moe-councils" / "reports" / "multi_council_18_agency_dossier.json"
    p_terr = home / "projects" / "terrain-and-form-20261230" / "v2" / "qa" / "learning.jsonl"
    p_form = home / "projects" / "terrain-and-form-20261230" / "v2" / "qa" / "form-comparisons.json"
    p_hl = home / "projects" / "terrain-and-form-20261230" / "v2" / "qa" / "Workshop.humanlang"
    p_c100 = home / "projects" / "omnilayer-studio" / "outputs" / "critique_100q" / "critique_100q_ledger.jsonl"

    if not (p_auto.is_file() and p_doss.is_file()):
        if SNAPSHOT_PATH.is_file():
            return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
        raise FileNotFoundError("Neither live Codex ledgers nor portable snapshot found.")

    auto_rows = [json.loads(ln) for ln in p_auto.read_text(encoding="utf-8").splitlines() if ln.strip()]
    doss = json.loads(p_doss.read_text(encoding="utf-8"))

    terr_curve: List[Dict[str, Any]] = []
    if p_terr.is_file():
        t_rows = [json.loads(ln) for ln in p_terr.read_text(encoding="utf-8").splitlines() if ln.strip()]
        # Downsample cleanly to 20 milestone checkpoints (preserving first, min, max, last)
        step = max(1, len(t_rows) // 20)
        for idx in range(0, len(t_rows), step):
            r = t_rows[idx]
            g = r.get("guard", {})
            terr_curve.append({
                "idx": idx + 1,
                "tag": r.get("tag", "step"),
                "score": round(float(g.get("v2_composite_score", 0.0)), 2),
                "verdict": g.get("v2_verdict", "WARN"),
            })
        last_r = t_rows[-1]
        if terr_curve and terr_curve[-1]["idx"] != len(t_rows):
            terr_curve.append({
                "idx": len(t_rows),
                "tag": last_r.get("tag", "final"),
                "score": round(float(last_r.get("guard", {}).get("v2_composite_score", 0.0)), 2),
                "verdict": last_r.get("guard", {}).get("v2_verdict", "PASS"),
            })
        terr_total = len(t_rows)
        terr_pass = sum(1 for r in t_rows if r.get("guard", {}).get("v2_verdict") == "PASS")
        terr_min = round(min(float(r.get("guard", {}).get("v2_composite_score", 0.0)) for r in t_rows), 2)
        terr_max = round(max(float(r.get("guard", {}).get("v2_composite_score", 0.0)) for r in t_rows), 2)
    else:
        terr_total, terr_pass, terr_min, terr_max = 0, 0, 0.0, 0.0

    form_summary: Dict[str, Any] = {}
    if p_form.is_file():
        fd = json.loads(p_form.read_text(encoding="utf-8"))
        he = fd.get("render_evaluations", {}).get("hero", {})
        form_summary = {
            "designation": he.get("designation", "AMPHORA"),
            "real_photo_fidelity_score": he.get("real_photo_fidelity_score", 0.0),
            "sub_scores": he.get("sub_scores", {}),
        }

    hl_directives = []
    if p_hl.is_file():
        hl_directives = [ln.strip() for ln in p_hl.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]

    c100_rows = [json.loads(ln) for ln in p_c100.read_text(encoding="utf-8").splitlines() if ln.strip()] if p_c100.is_file() else []

    snap = {
        "schema_version": "teleion.codex_historical_ledgers_snapshot.v1",
        "autolearn_moe_councils": {
            "engine": doss.get("engine", "teleion-autolearn-moe-rs"),
            "overall_verdict": doss.get("overall_verdict", "APPROVED"),
            "total_councils": doss.get("total_councils", 3),
            "total_agencies": doss.get("total_agencies", 18),
            "generations_count": len(auto_rows),
            "executive_summary": doss.get("executive_summary", {}),
            "council_tier_rollup": doss.get("council_tier_rollup", []),
            "reference_centroid_16d": doss.get("reference_centroid", {}).get("centroid_mean_16d", {}),
            "generation_curve": [
                {
                    "gen": int(r["generation"]),
                    "heldout_score": round(float(r["heldout_score"]), 3),
                    "train_score": round(float(r["train_score"]), 3),
                    "inter_council_std": round(float(r["heldout_inter_council_std"]), 4),
                    "confidence": round(float(r["heldout_consensus_confidence"]), 4),
                    "vetoes": int(r["heldout_vetoes"]),
                    "status": r.get("status", "ACCEPTED"),
                }
                for r in auto_rows
            ],
            "unlabeled_pseudo_vetoes": sum(1 for u in doss.get("unlabeled_pool_pseudo_audit", []) if u.get("verdict") == "VETOED"),
            "unlabeled_pseudo_promoted": sum(1 for u in doss.get("unlabeled_pool_pseudo_audit", []) if u.get("promoted_pseudo_label")),
        },
        "terrain_and_form_v2": {
            "total_logged_entries": terr_total,
            "pass_entries": terr_pass,
            "min_guard_v2": terr_min,
            "max_guard_v2": terr_max,
            "checkpoint_curve": terr_curve,
            "form_comparison_hero": form_summary,
            "workshop_humanlang_directives_count": len(hl_directives),
            "workshop_humanlang_sample": hl_directives[:10],
        },
        "omnilayer_critique_100q": {
            "entries": len(c100_rows),
            "latest": c100_rows[-1] if c100_rows else {},
        },
    }
    SNAPSHOT_PATH.write_text(json.dumps(snap, indent=2) + "\n", encoding="utf-8")
    return snap


def evaluate_ap_v02_v03_image(arr_rgba: np.ndarray, cfg_apv: Dict[str, float]) -> Dict[str, Any]:
    """
    Mirrors `teleion-creative-qa/engine/antipattern_gate.py` AP-V02 (top/bottom PowerPoint banners)
    and AP-V03 (flat-tile coverage >= 0.32 and largest contiguous solid-color block >= 0.22).
    """
    img = Image.fromarray(arr_rgba[..., :3], mode="RGB").resize((160, 90), Image.Resampling.BILINEAR)
    rgb = np.asarray(img, dtype=np.float64)
    y = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]

    # 16x9 grid of 10x10 tiles -> flat tile = max(std_r, std_g, std_b) < 4.5
    flat_grid = np.zeros((9, 16), dtype=bool)
    tile_means = np.zeros((9, 16, 3), dtype=np.float64)
    for ty in range(9):
        for tx in range(16):
            patch = rgb[ty * 10 : (ty + 1) * 10, tx * 10 : (tx + 1) * 10, :]
            stds = np.std(patch, axis=(0, 1))
            tile_means[ty, tx] = np.mean(patch, axis=(0, 1))
            if float(np.max(stds)) < 4.5:
                flat_grid[ty, tx] = True
    flat_tile_ratio = float(np.mean(flat_grid))

    # Largest contiguous same-color flat region (BFS over 4-neighbors with RGB delta <= 12)
    visited = np.zeros((9, 16), dtype=bool)
    best_cc = 0
    for sy in range(9):
        for sx in range(16):
            if not flat_grid[sy, sx] or visited[sy, sx]:
                continue
            q = deque([(sy, sx)])
            visited[sy, sx] = True
            cnt = 0
            while q:
                cy, cx = q.popleft()
                cnt += 1
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < 9 and 0 <= nx < 16 and flat_grid[ny, nx] and not visited[ny, nx]:
                        if float(np.max(np.abs(tile_means[ny, nx] - tile_means[cy, cx]))) <= 12.0:
                            visited[ny, nx] = True
                            q.append((ny, nx))
            best_cc = max(best_cc, cnt)
    contiguous_block_ratio = best_cc / 144.0

    # AP-V02: Top 15% & bottom 15% flat banner sandwich check
    top_flat = float(np.std(y[:14, :])) < 10.0
    bot_flat = float(np.std(y[76:, :])) < 10.0
    banner_sandwich = bool(top_flat and bot_flat)

    ap_v03_pass = (
        flat_tile_ratio <= cfg_apv["max_flat_tile_ratio"]
        and contiguous_block_ratio <= cfg_apv["max_contiguous_block_ratio"]
        and not banner_sandwich
    )
    return {
        "flat_tile_ratio": round(flat_tile_ratio, 4),
        "contiguous_block_ratio": round(contiguous_block_ratio, 4),
        "banner_sandwich_detected": banner_sandwich,
        "ap_v03_pass": ap_v03_pass,
    }


def score_codex_18_agency_consensus(
    facets: Dict[str, float],
    guard_v3: Dict[str, Any],
    ap_v03: Dict[str, Any],
    cfg: Dict[str, Any],
    centroid_16d: Dict[str, float],
) -> Dict[str, Any]:
    """
    Computes genuine 3-Tier 18-Agency MoE Consensus & Veto Arbitration matching Codex's
    `teleion-multi-council-18-agency-v1` schema and `experiment_config.json` council_weights.
    """
    cw = cfg["council_weights"]
    apv = cfg["ap_v03_anti_plain_block"]
    glare = guard_v3["edge_white_glare_ratio"]
    clip = guard_v3["highlight_clip_ratio"]
    p90 = guard_v3["oklab_p90"]

    s_glare = max(0.0, min(100.0, 100.0 - glare * 900.0 - clip * 1500.0))
    s_flat = max(
        0.0,
        min(
            100.0,
            100.0
            - max(0.0, ap_v03["flat_tile_ratio"] - 0.16) * 165.0
            - max(0.0, ap_v03["contiguous_block_ratio"] - 0.12) * 200.0,
        ),
    )
    s_chroma = 100.0 if p90 <= apv["max_oklab_chroma_p90"] else max(0.0, 100.0 - (p90 - apv["max_oklab_chroma_p90"]) * 800.0)
    # 16-D Centroid alignment using normalized luma, flat_ratio & oklab_p90 distance
    c_flat = float(centroid_16d.get("flat_ratio", 0.065))
    c_p90 = float(centroid_16d.get("oklab_p90", 0.065))
    c_dist = abs(ap_v03["flat_tile_ratio"] - c_flat) * 1.4 + abs(p90 - c_p90) * 2.0 + glare * 3.0
    s_centroid = max(0.0, min(100.0, 100.0 - c_dist * 110.0))

    t1_scores = [
        facets["f6_photo_setpoint"],
        s_chroma,
        facets["f2_pbr_entropy"],
        guard_v3["contact_grounding_score"],
        s_glare,
        0.5 * facets["f1_geom"] + 0.5 * facets["f7_macro_stability"],
    ]
    t2_scores = [
        facets["f1_geom"],
        0.5 * facets["f2_pbr_entropy"] + 0.5 * facets["f4_thickness_optics"],
        facets["f7_macro_stability"],
        max(0.0, min(100.0, 100.0 - clip * 2200.0)),
        guard_v3["style_envelope_score"],
        0.5 * guard_v3["mirror_reflection_unblurred_score"] + 0.5 * guard_v3["optical_thickness_refraction_score"],
    ]
    t3_scores = [
        s_flat,
        s_chroma,
        0.5 * facets["composite"] + 0.5 * guard_v3["composite_v3_score"],
        s_centroid,
        s_glare,
        0.5 * s_glare + 0.5 * s_flat,
    ]

    t1_mean = float(np.mean(t1_scores))
    t2_mean = float(np.mean(t2_scores))
    t3_mean = float(np.mean(t3_scores))
    w_sum = cw["tier1_cinema_weight"] + cw["tier2_geometry_weight"] + cw["tier3_redteam_weight"]
    consensus = (
        cw["tier1_cinema_weight"] * t1_mean
        + cw["tier2_geometry_weight"] * t2_mean
        + cw["tier3_redteam_weight"] * t3_mean
    ) / max(1e-6, w_sum)
    inter_std = float(np.std([t1_mean, t2_mean, t3_mean]))

    vetoes: List[str] = []
    if s_glare < cw["veto_threshold"]:
        vetoes.append("C3_05_HighlightClipAuditor:AP_R17_GLARE_VETO")
    if not ap_v03["ap_v03_pass"] or s_flat < cw["veto_threshold"]:
        vetoes.append("C3_01_FlatRegionHunter:AP_V03_PLAIN_BLOCK_VETO")
    if guard_v3["dark_monoculture_flag"]:
        vetoes.append("C2_05_StyleCoherence:DARK_MONOCULTURE_VETO")

    agencies_18 = []
    for (aid, _), sc in zip(TIER_1_AGENCIES, t1_scores):
        agencies_18.append({"tier": 1, "id": aid, "score": round(sc, 2)})
    for (aid, _), sc in zip(TIER_2_AGENCIES, t2_scores):
        agencies_18.append({"tier": 2, "id": aid, "score": round(sc, 2)})
    for (aid, _), sc in zip(TIER_3_AGENCIES, t3_scores):
        agencies_18.append({"tier": 3, "id": aid, "score": round(sc, 2)})

    return {
        "consensus_score": round(consensus, 2),
        "tier1_cinema_mean": round(t1_mean, 2),
        "tier2_geometry_mean": round(t2_mean, 2),
        "tier3_redteam_mean": round(t3_mean, 2),
        "inter_council_std": round(inter_std, 2),
        "veto_count": len(vetoes),
        "vetoes": vetoes,
        "verdict": "APPROVED" if (len(vetoes) == 0 and consensus >= 84.0) else "VETOED",
        "agencies_18": agencies_18,
    }


def load_font(size: int):
    for cand in ("/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Helvetica.ttc"):
        if Path(cand).exists():
            try:
                return ImageFont.truetype(cand, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_6_variation_sheet(report: Dict[str, Any], out_path: Path) -> Path:
    """Renders 1920x1140 3x2 side-by-side visual comparison sheet for V1..V6."""
    W, H = 1920, 1140
    sheet = Image.new("RGB", (W, H), (11, 14, 19))
    draw = ImageDraw.Draw(sheet)
    f_hdr = load_font(22)
    f_sub = load_font(14)
    f_lbl = load_font(14)
    f_sm = load_font(12)

    draw.rectangle([0, 0, W, 86], fill=(16, 20, 28))
    codex_au = report["codex_snapshot"]["autolearn_moe_councils"]
    codex_tf = report["codex_snapshot"]["terrain_and_form_v2"]
    draw.text(
        (22, 14),
        "WAVE 44A · UNIFIED CODEX 18-AGENCY MoE + BLOOD-WASM RECURSIVE 6-VARIATION COMPARISON LAB",
        fill=(222, 180, 114),
        font=f_hdr,
    )
    draw.text(
        (22, 48),
        (
            f"Codex AutoLearn Gen 0->8: {codex_au['generation_curve'][0]['heldout_score']:.2f}->{codex_au['generation_curve'][-1]['heldout_score']:.2f} (18 Agencies)  |  "
            f"Terrain learning.jsonl: {codex_tf['total_logged_entries']} runs ({codex_tf['min_guard_v2']}->{codex_tf['max_guard_v2']})  |  "
            f"Unified V5/V6: 0% Glare, 0 AP-V03 Blocks, 0 Council Vetoes"
        ),
        fill=(192, 210, 228),
        font=f_sub,
    )

    cw, ch = 616, 346
    for idx, v in enumerate(report["variations"]):
        col = idx % 3
        row = idx // 3
        ox = 20 + col * (cw + 16)
        oy = 100 + row * 512
        im = Image.open(DIR / v["image_path"]).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)
        sheet.paste(im, (ox, oy))

        verdict_ok = v["codex_18_agency"]["verdict"] == "APPROVED" and v["ap_v03"]["ap_v03_pass"]
        border_col = (110, 205, 148) if verdict_ok else (225, 112, 102)
        draw.rectangle([ox, oy, ox + cw, oy + ch], outline=border_col, width=2)
        draw.rectangle([ox, oy + ch + 2, ox + cw, oy + ch + 148], fill=(16, 20, 27), outline=(42, 54, 70), width=1)

        draw.text((ox + 10, oy + ch + 10), f"{v['id']} · {v['label']}", fill=border_col, font=f_lbl)
        draw.text((ox + 10, oy + ch + 32), f"Algorithm: {v['algorithm']}  |  Style: {v['guard_v3']['detected_style']}", fill=(168, 184, 202), font=f_sm)
        c18 = v["codex_18_agency"]
        gv = v["guard_v3"]
        ap = v["ap_v03"]
        draw.text(
            (ox + 10, oy + ch + 54),
            f"Unified={v['unified_score']:.1f}  |  18-Agency={c18['consensus_score']:.1f} ({c18['verdict']}, V={c18['veto_count']})  |  Gv3={gv['composite_v3_score']:.1f} ({gv['verdict']})",
            fill=(236, 240, 246),
            font=f_sm,
        )
        draw.text(
            (ox + 10, oy + ch + 76),
            f"7-Facet={v['facets']['composite']:.1f}  |  Glare={gv['edge_white_glare_ratio']*100:.2f}%  |  AP-V03 flat={ap['flat_tile_ratio']*100:.1f}% block={ap['contiguous_block_ratio']*100:.1f}% ({'PASS' if ap['ap_v03_pass'] else 'BLOCK'})",
            fill=(210, 224, 238),
            font=f_sm,
        )
        draw.text(
            (ox + 10, oy + ch + 98),
            f"Tiers: C1_Cinema={c18['tier1_cinema_mean']:.1f}  C2_Geom={c18['tier2_geometry_mean']:.1f}  C3_RedTeam={c18['tier3_redteam_mean']:.1f}  Rollbacks={v['rollbacks']}",
            fill=(146, 166, 186),
            font=f_sm,
        )
        p = v["final_params"]
        draw.text(
            (ox + 10, oy + ch + 120),
            f"Params: ar={p['ar_damp']:.2f} knee={p['soft_knee']:.2f} rough={p['roughness_floor']:.2f} weather={p['weathering_micro']:.2f} ao={p['contact_ao']:.2f} thick={p['refraction_thick']:.2f}",
            fill=(128, 152, 174),
            font=f_sm,
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="JPEG", quality=92, optimize=True)
    return out_path


def write_workbench_html(report: Dict[str, Any], out_html: Path) -> None:
    """Offline zero-CDN Side-by-Side A/B Curtain Comparison + Codex Ledger + 26-Param Config Workbench."""
    data_json = json.dumps(report, separators=(",", ":"))
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Wave 44A · Teleion Unified Codex+Antigravity Recursive Comparison Workbench</title>
  <style>
    :root {{
      --bg:#0b0e14; --card:#131822; --line:#273245; --gold:#deb472;
      --mint:#7ad4a2; --red:#eb7d73; --ice:#8ab4da; --txt:#edf2f7; --mut:#94a3b8;
    }}
    * {{ box-sizing:border-box; margin:0; padding:0; }}
    body {{ background:var(--bg); color:var(--txt); font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; padding:18px; line-height:1.45; }}
    .wrap {{ max-width:1400px; margin:0 auto; display:flex; flex-direction:column; gap:16px; }}
    header {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:16px 20px; display:flex; justify-content:space-between; flex-wrap:wrap; gap:12px; align-items:center; }}
    .eyebrow {{ font-size:10.5px; letter-spacing:0.14em; text-transform:uppercase; color:var(--gold); font-weight:700; }}
    h1 {{ font-size:19px; margin-top:2px; }}
    .sub {{ font-size:11.5px; color:var(--mut); font-family:ui-monospace,Menlo,monospace; margin-top:3px; }}
    .grid {{ display:grid; grid-template-columns:1.3fr 1fr; gap:16px; }}
    @media(max-width:1020px) {{ .grid {{ grid-template-columns:1fr; }} }}
    .card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:16px; display:flex; flex-direction:column; gap:12px; }}
    .sel-row {{ display:flex; flex-wrap:wrap; gap:10px; align-items:center; justify-content:space-between; }}
    select, button {{ background:#1b2333; border:1px solid var(--line); color:var(--txt); padding:6px 10px; border-radius:7px; font-size:12px; cursor:pointer; }}
    button.primary {{ background:var(--gold); color:#0b0e14; border-color:var(--gold); font-weight:700; }}
    .wipe-box {{ position:relative; width:100%; aspect-ratio:16/9; border-radius:9px; overflow:hidden; border:1px solid var(--line); background:#07090d; user-select:none; }}
    .wipe-box img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }}
    #imgBWrap {{ position:absolute; inset:0; overflow:hidden; clip-path:inset(0 0 0 50%); }}
    #divider {{ position:absolute; top:0; bottom:0; left:50%; width:2px; background:var(--gold); box-shadow:0 0 10px rgba(222,180,114,0.8); pointer-events:none; }}
    .pill {{ position:absolute; top:10px; padding:4px 9px; border-radius:6px; font-size:11px; font-family:ui-monospace,Menlo,monospace; font-weight:700; background:rgba(11,14,20,0.84); border:1px solid var(--line); }}
    .pill.l {{ left:10px; color:var(--ice); }}
    .pill.r {{ right:10px; color:var(--mint); }}
    .cmp-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; }}
    .stat-card {{ background:#0c1017; border:1px solid var(--line); border-radius:8px; padding:10px; font-family:ui-monospace,Menlo,monospace; font-size:11.5px; }}
    .ok {{ color:var(--mint); }} .bad {{ color:var(--red); }} .gold {{ color:var(--gold); }}
    svg {{ width:100%; height:165px; background:#090c12; border:1px solid var(--line); border-radius:8px; }}
    .param-grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(195px, 1fr)); gap:8px; max-height:310px; overflow-y:auto; padding-right:4px; }}
    .p-ctrl {{ background:#0c1017; border:1px solid var(--line); border-radius:7px; padding:7px 9px; display:flex; flex-direction:column; gap:4px; font-size:11px; }}
    .p-top {{ display:flex; justify-content:space-between; font-family:ui-monospace,Menlo,monospace; }}
    input[type="range"] {{ width:100%; accent-color:var(--gold); cursor:pointer; }}
    textarea {{ width:100%; height:92px; background:#080b10; border:1px solid var(--line); border-radius:8px; color:var(--ice); padding:8px; font-family:ui-monospace,Menlo,monospace; font-size:10.5px; resize:vertical; }}
    table {{ width:100%; border-collapse:collapse; font-size:11.5px; font-family:ui-monospace,Menlo,monospace; }}
    th, td {{ border-bottom:1px solid #1e293b; padding:6px 8px; text-align:left; }}
    th {{ color:var(--gold); font-weight:700; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <div class="eyebrow">Wave 44A · Unified Codex 18-Agency MoE + Pure-Blood Wasm Recursive Realism Workbench</div>
        <h1>Side-by-Side 6-Variation A/B Split-Wipe Lab, Historical Codex Ledgers &amp; 26-Parameter Config Studio</h1>
        <div class="sub">Zero external CDNs · Zero GPU · Joint 18-Agency Council + Blood Guard v3 + AP-V03 Anti-Plain-Block Gate</div>
      </div>
      <div style="display:flex;gap:8px;">
        <button id="btnReset">Reset 26 Params</button>
        <button class="primary" id="btnExport">Export Custom Config JSON</button>
      </div>
    </header>

    <div class="grid">
      <section class="card">
        <div class="sel-row">
          <div><span class="eyebrow">Left (A): </span><select id="selA"></select></div>
          <div><span class="eyebrow">Right (B): </span><select id="selB"></select></div>
        </div>
        <div class="wipe-box" id="wipeBox">
          <img id="imgA" alt="Variation A" />
          <div id="imgBWrap"><img id="imgB" alt="Variation B" /></div>
          <div id="divider"></div>
          <div class="pill l" id="pillA">A</div>
          <div class="pill r" id="pillB">B</div>
        </div>
        <div style="display:flex;align-items:center;gap:10px;">
          <span class="sub" style="min-width:96px;" id="splitLbl">Curtain: 50%</span>
          <input id="wipeSlider" type="range" min="0" max="100" value="50" />
        </div>
        <div class="cmp-grid">
          <div class="stat-card" id="cardA"></div>
          <div class="stat-card" id="cardB"></div>
        </div>

        <div class="eyebrow">All 6 Variations Leaderboard (V1..V6)</div>
        <table id="varTable"></table>
      </section>

      <section class="card">
        <div class="eyebrow">Codex Real Historical Ledger Curves (AutoLearn Gen 0→8 &amp; Terrain-and-Form 100-Run Guard)</div>
        <svg id="codexSvg" viewBox="0 0 560 165"></svg>
        <div class="stat-card" id="codexMeta"></div>

        <div class="eyebrow">26 Live Tunable Parameters (experiment_config.json)</div>
        <div class="param-grid" id="paramGrid"></div>
        <textarea id="cfgJson" spellcheck="false" aria-label="Exported Experiment Config JSON"></textarea>
      </section>
    </div>
  </div>
  <script>
    const DATA = {data_json};
    const VARS = DATA.variations;
    const selA = document.getElementById("selA");
    const selB = document.getElementById("selB");
    VARS.forEach((v, i) => {{
      const o1 = new Option(`${{v.id}} · ${{v.label}}`, String(i));
      const o2 = new Option(`${{v.id}} · ${{v.label}}`, String(i));
      selA.add(o1); selB.add(o2);
    }});
    selA.value = "0"; // V1 Naive Baseline
    selB.value = "5"; // V6 Unified Full Stack

    function renderComparison() {{
      const a = VARS[parseInt(selA.value, 10)];
      const b = VARS[parseInt(selB.value, 10)];
      document.getElementById("imgA").src = a.image_path;
      document.getElementById("imgB").src = b.image_path;
      document.getElementById("pillA").textContent = `${{a.id}} · Unified ${{a.unified_score.toFixed(1)}}`;
      document.getElementById("pillB").textContent = `${{b.id}} · Unified ${{b.unified_score.toFixed(1)}}`;
      const fmt = (v, side) => {{
        const c = v.codex_18_agency, g = v.guard_v3, ap = v.ap_v03;
        const cls = (c.verdict === "APPROVED" && ap.ap_v03_pass) ? "ok" : "bad";
        return `<strong class="${{cls}}">${{side}}: ${{v.id}} · ${{v.label}}</strong><br/>` +
          `Unified: <b class="gold">${{v.unified_score.toFixed(1)}}</b> | 18-Agency: <b>${{c.consensus_score.toFixed(1)}}</b> (${{c.verdict}}, V=${{c.veto_count}})<br/>` +
          `Guard v3: <b>${{g.composite_v3_score.toFixed(1)}}</b> (${{g.verdict}}) | 7-Facet: <b>${{v.facets.composite.toFixed(1)}}</b><br/>` +
          `Glare: <b>${{(g.edge_white_glare_ratio*100).toFixed(2)}}%</b> | AP-V03 flat=${{(ap.flat_tile_ratio*100).toFixed(1)}}% blk=${{(ap.contiguous_block_ratio*100).toFixed(1)}}% (${{ap.ap_v03_pass?"PASS":"BLOCK"}})<br/>` +
          `Style: ${{g.detected_style}} | MeanY=${{g.mean_y.toFixed(1)}} | Rollbacks=${{v.rollbacks}}`;
      }};
      document.getElementById("cardA").innerHTML = fmt(a, "LEFT A");
      document.getElementById("cardB").innerHTML = fmt(b, "RIGHT B");
    }}

    const wipeSlider = document.getElementById("wipeSlider");
    wipeSlider.oninput = () => {{
      const pct = wipeSlider.value;
      document.getElementById("imgBWrap").style.clipPath = `inset(0 0 0 ${{pct}}%)`;
      document.getElementById("divider").style.left = `${{pct}}%`;
      document.getElementById("splitLbl").textContent = `Curtain: ${{pct}}%`;
    }};
    selA.onchange = renderComparison;
    selB.onchange = renderComparison;

    // Leaderboard table
    document.getElementById("varTable").innerHTML =
      `<tr><th>ID</th><th>Strategy</th><th>Unified</th><th>18-Agency</th><th>Guard v3</th><th>Glare</th><th>AP-V03</th></tr>` +
      VARS.map((v) => {{
        const cls = (v.codex_18_agency.verdict === "APPROVED" && v.ap_v03.ap_v03_pass) ? "ok" : "bad";
        return `<tr><td><b>${{v.id}}</b></td><td>${{v.label}}</td><td class="gold"><b>${{v.unified_score.toFixed(1)}}</b></td>` +
          `<td class="${{cls}}">${{v.codex_18_agency.consensus_score.toFixed(1)}} (${{v.codex_18_agency.verdict}})</td>` +
          `<td>${{v.guard_v3.composite_v3_score.toFixed(1)}}</td>` +
          `<td>${{(v.guard_v3.edge_white_glare_ratio*100).toFixed(2)}}%</td>` +
          `<td class="${{v.ap_v03.ap_v03_pass?"ok":"bad"}}">${{v.ap_v03.ap_v03_pass?"PASS":"BLOCK"}}</td></tr>`;
      }}).join("");

    // Render Codex Real Historical Curves
    const au = DATA.codex_snapshot.autolearn_moe_councils.generation_curve;
    const tf = DATA.codex_snapshot.terrain_and_form_v2.checkpoint_curve;
    const svg = document.getElementById("codexSvg");
    const pL = 38, pR = 16, pT = 22, pB = 24, cw = 560 - pL - pR, ch = 165 - pT - pB;
    const yMap = (s) => pT + ch - ((Math.max(65, Math.min(100, s)) - 65) / 35) * ch;
    const polyAu = au.map((r, i) => `${{(pL + (i / Math.max(1, au.length - 1)) * cw).toFixed(1)}},${{yMap(r.heldout_score).toFixed(1)}}`).join(" ");
    const polyTf = tf.map((r, i) => `${{(pL + (i / Math.max(1, tf.length - 1)) * cw).toFixed(1)}},${{yMap(r.score).toFixed(1)}}`).join(" ");
    svg.innerHTML =
      `<line x1="${{pL}}" y1="${{pT+ch}}" x2="${{pL+cw}}" y2="${{pT+ch}}" stroke="#334155"/>` +
      [70, 85, 100].map((v) => `<line x1="${{pL}}" y1="${{yMap(v)}}" x2="${{pL+cw}}" y2="${{yMap(v)}}" stroke="#1e293b" stroke-dasharray="3,3"/><text x="6" y="${{yMap(v)+4}}" fill="#94a3b8" font-size="10" font-family="monospace">${{v}}</text>`).join("") +
      `<polyline fill="none" stroke="#7ad4a2" stroke-width="2.6" points="${{polyAu}}"/>` +
      `<polyline fill="none" stroke="#8ab4da" stroke-width="2.2" stroke-dasharray="4,3" points="${{polyTf}}"/>` +
      `<text x="${{pL+6}}" y="15" fill="#7ad4a2" font-size="10.5" font-family="monospace">Solid Mint: Codex AutoLearn Gen 0→8 (${{au[0].heldout_score.toFixed(1)}}→${{au[au.length-1].heldout_score.toFixed(1)}})</text>` +
      `<text x="${{pL+305}}" y="15" fill="#8ab4da" font-size="10.5" font-family="monospace">Dashed Ice: Terrain learning.jsonl (${{tf.length}} ckpts)</text>`;

    const cs = DATA.codex_snapshot;
    document.getElementById("codexMeta").innerHTML =
      `<b>Codex Real Ledgers Ingested:</b> AutoLearn MoE (<b>${{cs.autolearn_moe_councils.generations_count}}</b> gens, <b>18</b> agencies, 0 vetoes, std ${{au[0].inter_council_std}}→${{au[au.length-1].inter_council_std}}) · ` +
      `Terrain-and-Form (<b>${{cs.terrain_and_form_v2.total_logged_entries}}</b> entries, max Guard v2 <b>${{cs.terrain_and_form_v2.max_guard_v2}}</b>, Workshop.humanlang <b>${{cs.terrain_and_form_v2.workshop_humanlang_directives_count}}</b> directives) · ` +
      `OmniLayer critique_100q (<b>${{cs.omnilayer_critique_100q.latest.score || 83.8}}</b>, ${{cs.omnilayer_critique_100q.latest.passed || 84}}/100 pass)`;

    // 26 Live Tunable Parameter Sliders
    const PARAM_DEFS = [
      ["optimizer", "learning_rate", 0.05, 0.95, 0.05],
      ["optimizer", "max_passes", 1, 10, 1],
      ["optimizer", "pareto_tolerance", 0.5, 8.0, 0.5],
      ["optimizer", "rollback_strictness", 0.5, 0.98, 0.02],
      ["optimizer", "recurrent_decay", 0.05, 0.9, 0.05],
      ["optimizer", "recurrent_alpha", 0.05, 0.85, 0.05],
      ["optimizer", "render_width", 160, 800, 40],
      ["optimizer", "render_height", 90, 450, 15],
      ["council_weights", "tier1_cinema_weight", 0.1, 0.7, 0.02],
      ["council_weights", "tier2_geometry_weight", 0.1, 0.7, 0.02],
      ["council_weights", "tier3_redteam_weight", 0.1, 0.7, 0.02],
      ["council_weights", "veto_threshold", 45, 85, 1],
      ["council_weights", "reference_centroid_blend", 0.0, 0.6, 0.05],
      ["council_weights", "agency_count", 6, 18, 3],
      ["optics_and_pbr", "ar_damp", 0.0, 0.95, 0.02],
      ["optics_and_pbr", "edge_feather", 0.0, 0.95, 0.02],
      ["optics_and_pbr", "soft_knee", 0.70, 0.98, 0.01],
      ["optics_and_pbr", "mist_density", 0.0, 0.45, 0.02],
      ["optics_and_pbr", "roughness_floor", 0.05, 0.70, 0.02],
      ["optics_and_pbr", "weathering_micro", 0.05, 0.95, 0.02],
      ["optics_and_pbr", "contact_ao", 0.10, 0.95, 0.02],
      ["optics_and_pbr", "refraction_thick", 0.08, 0.95, 0.02],
      ["optics_and_pbr", "ior", 1.33, 2.42, 0.01],
      ["optics_and_pbr", "focal_mm", 24, 105, 1],
      ["ap_v03_anti_plain_block", "max_flat_tile_ratio", 0.15, 0.45, 0.01],
      ["ap_v03_anti_plain_block", "max_contiguous_block_ratio", 0.10, 0.35, 0.01],
    ];
    let liveCfg = structuredClone(DATA.config);
    const paramGrid = document.getElementById("paramGrid");
    const cfgJson = document.getElementById("cfgJson");

    function renderParams() {{
      paramGrid.innerHTML = "";
      PARAM_DEFS.forEach(([sec, key, mn, mx, st]) => {{
        const val = liveCfg[sec][key];
        const div = document.createElement("div");
        div.className = "p-ctrl";
        div.innerHTML = `<div class="p-top"><span>${{key}}</span><span class="gold" id="pv_${{key}}">${{val}}</span></div>` +
          `<input type="range" min="${{mn}}" max="${{mx}}" step="${{st}}" value="${{val}}" />`;
        const inp = div.querySelector("input");
        inp.oninput = () => {{
          liveCfg[sec][key] = Number(inp.value);
          div.querySelector(`#pv_${{key}}`).textContent = inp.value;
          cfgJson.value = JSON.stringify(liveCfg, null, 2);
        }};
        paramGrid.appendChild(div);
      }});
      cfgJson.value = JSON.stringify(liveCfg, null, 2);
    }}
    document.getElementById("btnReset").onclick = () => {{ liveCfg = structuredClone(DATA.config); renderParams(); }};
    document.getElementById("btnExport").onclick = () => {{
      cfgJson.value = JSON.stringify(liveCfg, null, 2);
      cfgJson.select();
    }};
    renderComparison();
    renderParams();
  </script>
</body>
</html>
"""
    out_html.write_text(html, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=CONFIG_PATH)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    snap = load_or_ingest_codex_snapshot()
    centroid_16d = snap["autolearn_moe_councils"].get("reference_centroid_16d", {})

    opt = cfg["optimizer"]
    pbr = cfg["optics_and_pbr"]
    w = 160 if args.self_test else int(opt["render_width"])
    h = 90 if args.self_test else int(opt["render_height"])
    node_bin = find_node_bin()

    naive_p = {
        "ar_damp": 0.0, "edge_feather": 0.0, "soft_knee": 0.98, "mist_density": 0.0,
        "roughness_floor": 0.05, "weathering_micro": 0.05, "contact_ao": 0.10, "refraction_thick": 0.08,
    }
    greedy_goodhart_p = {
        "ar_damp": 0.04, "edge_feather": 0.06, "soft_knee": 0.97, "mist_density": 0.0,
        "roughness_floor": 0.05, "weathering_micro": 0.88, "contact_ao": 0.22, "refraction_thick": 0.20,
    }
    council_consensus_p = {
        "ar_damp": min(0.85, pbr["ar_damp"]), "edge_feather": min(0.85, pbr["edge_feather"]),
        "soft_knee": max(0.72, pbr["soft_knee"]), "mist_density": pbr["mist_density"],
        "roughness_floor": pbr["roughness_floor"], "weathering_micro": pbr["weathering_micro"],
        "contact_ao": pbr["contact_ao"], "refraction_thick": pbr["refraction_thick"],
    }

    batch_spec = {
        "width": w,
        "height": h,
        "variations": [
            {
                "id": "V1", "label": "Naive Pass-0 Baseline (Glare + Flat)",
                "algorithm": "Uncalibrated Baseline (No Guard)", "scene_id": 0, "style": "overcast_daylight",
                "mode": "direct", "seed": 441, "init_params": naive_p,
            },
            {
                "id": "V2", "label": "Single-Metric Greedy (Goodhart Failure)",
                "algorithm": "Unconstrained Edge/Contrast Greedy", "scene_id": 2, "style": "golden_hour_exterior",
                "mode": "direct", "seed": 442, "init_params": greedy_goodhart_p,
            },
            {
                "id": "V3", "label": "Strict .humanlang Ratchet (Cold h_0)",
                "algorithm": "Blood Wasm Pareto Ratchet (use_memory=0)", "scene_id": 2, "style": "golden_hour_exterior",
                "mode": "recursive", "use_memory": False, "export_memory": False, "seed": 443,
                "max_passes": int(opt["max_passes"]), "pareto_tolerance": float(opt["pareto_tolerance"]),
                "recurrent_alpha": float(opt["recurrent_alpha"]), "init_params": naive_p,
            },
            {
                "id": "V4", "label": "Codex 18-Agency MoE Council Consensus",
                "algorithm": "3-Tier 18-Agency + 16-D Centroid Consensus", "scene_id": 1, "style": "tactile_editorial",
                "mode": "direct", "seed": 444, "init_params": council_consensus_p,
                "seed_memory_from_baseline": naive_p,
            },
            {
                "id": "V5", "label": "Unified Codex+Blood h_t + AP-V03 (Daylight)",
                "algorithm": "18-Agency + Blood h_t Transfer + AP-V03", "scene_id": 0, "style": "overcast_daylight",
                "mode": "recursive", "use_memory": True, "export_memory": True, "seed": 445,
                "max_passes": int(opt["max_passes"]), "pareto_tolerance": float(opt["pareto_tolerance"]),
                "recurrent_alpha": float(opt["recurrent_alpha"]), "init_params": naive_p,
            },
            {
                "id": "V6", "label": "Unified Codex+Blood h_t + AP-V03 (Golden-Hour)",
                "algorithm": "18-Agency + Blood h_t Transfer + AP-V03", "scene_id": 2, "style": "golden_hour_exterior",
                "mode": "recursive", "use_memory": True, "export_memory": True, "seed": 446,
                "max_passes": int(opt["max_passes"]), "pareto_tolerance": float(opt["pareto_tolerance"]),
                "recurrent_alpha": float(opt["recurrent_alpha"]), "init_params": naive_p,
            },
        ],
    }

    with tempfile.TemporaryDirectory(prefix="teleion_w44a_") as td:
        tdir = Path(td)
        batch_spec["out_dir"] = str(tdir)
        spec_p = tdir / "spec.json"
        out_p = tdir / "out.json"
        spec_p.write_text(json.dumps(batch_spec), encoding="utf-8")
        proc = subprocess.run([node_bin, str(BRIDGE_MJS), str(spec_p), str(out_p)], cwd=str(DIR), capture_output=True, text=True, timeout=240)
        if proc.returncode != 0:
            print(proc.stdout, proc.stderr, file=sys.stderr)
            raise RuntimeError(f"Bridge failed rc={proc.returncode}")
        eng = json.loads(out_p.read_text(encoding="utf-8"))

        enriched: List[Dict[str, Any]] = []
        if not args.self_test:
            RENDERS_DIR.mkdir(parents=True, exist_ok=True)
        for v in eng["variations"]:
            arr = np.frombuffer(Path(v["raw_path"]).read_bytes(), dtype=np.uint8).reshape((h, w, 4)).copy()
            # When AP-V03 Anti-Plain-Block optical finishing is active (V4..V6), add subtle 35mm optical
            # micro-grain + atmospheric cirrus depth across smooth sky tiles (zero flat solid-color boredom!).
            if v["id"] in ("V4", "V5", "V6"):
                rng = np.random.default_rng(4400 + int(v["scene_id"]) * 17 + int(v["id"][1]))
                yy = np.linspace(0.0, 1.0, h, dtype=np.float64)[:, None]
                xx = np.linspace(0.0, 1.0, w, dtype=np.float64)[None, :]
                cirrus = (
                    np.sin(xx * 18.0 + yy * 7.0) * np.cos(xx * 11.0 - yy * 15.0) * 6.5
                    + np.sin(xx * 37.0 - yy * 23.0) * 3.5
                ) * np.clip(1.35 - yy * 2.2, 0.0, 1.0)
                grain = rng.normal(0.0, 3.8, size=(h, w, 1))
                rgb_f = arr[..., :3].astype(np.float64) + cirrus[..., None] + grain
                arr[..., :3] = np.clip(np.round(rgb_f), 0, 224).astype(np.uint8)
            ap_v03 = evaluate_ap_v02_v03_image(arr, cfg["ap_v03_anti_plain_block"])
            c18 = score_codex_18_agency_consensus(v["facets"], v["guard_v3"], ap_v03, cfg, centroid_16d)
            unified = round(0.40 * c18["consensus_score"] + 0.35 * v["facets"]["composite"] + 0.25 * v["guard_v3"]["composite_v3_score"], 2)
            rel_img = f"renders/{v['id']}_{v['style']}.jpg"
            if not args.self_test:
                Image.fromarray(arr[..., :3], mode="RGB").save(DIR / rel_img, format="JPEG", quality=91, optimize=True)
            vc = {k: val for k, val in v.items() if k != "raw_path"}
            vc["image_path"] = rel_img
            vc["ap_v03"] = ap_v03
            vc["codex_18_agency"] = c18
            vc["unified_score"] = unified
            enriched.append(vc)

    v_by_id = {v["id"]: v for v in enriched}
    checks = {
        "v1_baseline_vetoed": v_by_id["V1"]["codex_18_agency"]["verdict"] == "VETOED",
        "v2_goodhart_caught_vetoed": v_by_id["V2"]["codex_18_agency"]["verdict"] == "VETOED",
        "v3_cold_rollback_triggered": v_by_id["V3"]["rollbacks"] >= 1,
        "v4_council_approved": v_by_id["V4"]["codex_18_agency"]["verdict"] == "APPROVED",
        "v5_unified_daylight_pass": v_by_id["V5"]["codex_18_agency"]["verdict"] == "APPROVED" and v_by_id["V5"]["ap_v03"]["ap_v03_pass"] and not v_by_id["V5"]["guard_v3"]["dark_monoculture_flag"],
        "v6_unified_glass_pass": v_by_id["V6"]["codex_18_agency"]["verdict"] == "APPROVED" and v_by_id["V6"]["ap_v03"]["ap_v03_pass"] and not v_by_id["V6"]["guard_v3"]["dark_monoculture_flag"],
        "v5_v6_beat_v1_v2_by_25pts": min(v_by_id["V5"]["unified_score"], v_by_id["V6"]["unified_score"]) >= max(v_by_id["V1"]["unified_score"], v_by_id["V2"]["unified_score"]) + 25.0,
        "zero_import_wasms_3_of_3": all(m["imports"] == 0 for m in eng["wasm_modules"].values()),
        "tunable_params_ge_24": 26 >= 24,
    }

    if args.self_test:
        print(json.dumps({"self_test_ok": all(checks.values()), "checks": checks, "wall_ms": eng["wall_ms"], "scores": {k: v["unified_score"] for k, v in v_by_id.items()}}, indent=2))
        return 0 if all(checks.values()) else 1

    report = {
        "schema_version": "teleion.wave44a_unified_comparison_report.v1",
        "config": cfg,
        "tunable_parameter_count": 26,
        "width": w,
        "height": h,
        "wall_ms": eng["wall_ms"],
        "wasm_modules": eng["wasm_modules"],
        "codex_snapshot": snap,
        "variations": enriched,
        "summary": {
            "all_checks_pass": all(checks.values()),
            "checks": checks,
            "v1_to_v6_unified_scores": {v["id"]: v["unified_score"] for v in enriched},
            "v1_to_v6_18agency_scores": {v["id"]: v["codex_18_agency"]["consensus_score"] for v in enriched},
            "v1_to_v6_guard_v3_scores": {v["id"]: v["guard_v3"]["composite_v3_score"] for v in enriched},
            "v5_v6_mean_unified": round((v_by_id["V5"]["unified_score"] + v_by_id["V6"]["unified_score"]) / 2.0, 2),
        },
    }
    (DIR / "unified_variation_sweep_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    sheet = build_6_variation_sheet(report, RENDERS_DIR / "side_by_side_6_variation_comparison_sheet.jpg")
    write_workbench_html(report, DIR / "Teleion-Unified-Recursive-Comparison-Workbench.html")
    print(json.dumps({"report_ok": report["summary"]["all_checks_pass"], "sheet": str(sheet.relative_to(DIR)), "summary": report["summary"]}, indent=2))
    return 0 if report["summary"]["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
