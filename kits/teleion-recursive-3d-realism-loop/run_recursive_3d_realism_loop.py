#!/usr/bin/env python3
"""
Wave 42 — Recursive, Recurrent, Multi-Faceted 3D Realism Learning Runner
(`run_recursive_3d_realism_loop.py`).

1. Parses `contracts/recursive_realism_7facet.humanlang` directly.
2. Executes zero-GPU Pure-Blood Wasm (`build/blood_recursive_learner.wasm` +
   `vendor_wasm/blood_guard_v3.wasm`) via `blood_recursive_learner_engine.mjs`
   across 3 non-monoculture Flagship 3D scenes (`Pass 0 -> Pass 5`), including
   BOTH Cold-Start (`h_0`, proving caught Anti-Goodhart Atomic Rollback) AND
   Recurrent Transfer (`h_2` carried from Flagships 1 & 2) on Flagship 3.
3. Cross-verifies AP-R17 `edge_white_glare_ratio` in NumPy, writes
   `recurrent_learning_ledger.jsonl` + `recursive_realism_report.json`,
   saves crisp JPG frames + 3 macro close-up crops per flagship, builds
   `renders/flagship_recursive_progression_sheet.jpg`, and generates the
   standalone offline `Teleion-Recursive-3D-Realism-Explorer.html`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DIR = Path(__file__).resolve().parent
RENDERS_DIR = DIR / "renders"
CONTRACT_PATH = DIR / "contracts" / "recursive_realism_7facet.humanlang"
ENGINE_MJS = DIR / "blood_recursive_learner_engine.mjs"


def find_node_bin() -> str:
    found = shutil.which("node")
    if found:
        return found
    home = Path.home()
    candidates = [
        home / "projects" / "phonk-studio" / "cinema" / ".venv" / "lib" / "python3.13" / "site-packages" / "playwright" / "driver" / "node",
        home / "Codex-Variants" / ".venv" / "lib" / "python3.13" / "site-packages" / "playwright" / "driver" / "node",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    raise FileNotFoundError("Node.js runtime not found on PATH.")


def parse_humanlang_contract(path: Path) -> Dict[str, Any]:
    """Direct parser for Teleion `.humanlang` realism contracts."""
    text = path.read_text(encoding="utf-8")
    name = "Unnamed Contract"
    requires: Dict[str, Any] = {}
    bans: List[str] = []
    ratchet: Dict[str, Any] = {
        "max_passes": 5,
        "max_facet_regression": 3.0,
        "rollback_on_regression": True,
        "recurrent_alpha": 0.45,
        "ledger": "recurrent_learning_ledger.jsonl",
    }
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m_c = re.match(r'^CONTRACT\s+"([^"]+)"', line)
        if m_c:
            name = m_c.group(1)
            continue
        m_r = re.match(r"^REQUIRE\s+([a-zA-Z0-9_]+)\s*(>=|<=|==)\s*([a-zA-Z0-9_.\-]+)$", line)
        if m_r:
            key, op, raw_v = m_r.groups()
            val: Any = raw_v == "true" if raw_v in ("true", "false") else float(raw_v)
            requires[key] = {"op": op, "value": val}
            continue
        m_b = re.match(r"^BAN\s+([a-zA-Z0-9_]+)$", line)
        if m_b:
            bans.append(m_b.group(1))
            continue
        if line.startswith("RATCHET "):
            m_mp = re.search(r"max_passes\s+(\d+)", line)
            m_mr = re.search(r"max_facet_regression\s+([0-9.]+)", line)
            m_rb = re.search(r"rollback_on_regression\s+(true|false)", line)
            m_al = re.search(r"recurrent_alpha\s+([0-9.]+)", line)
            m_ld = re.search(r'ledger\s+"([^"]+)"', line)
            if m_mp:
                ratchet["max_passes"] = int(m_mp.group(1))
            if m_mr:
                ratchet["max_facet_regression"] = float(m_mr.group(1))
            if m_rb:
                ratchet["rollback_on_regression"] = m_rb.group(1) == "true"
            if m_al:
                ratchet["recurrent_alpha"] = float(m_al.group(1))
            if m_ld:
                ratchet["ledger"] = m_ld.group(1)
    return {
        "contract_name": name,
        "contract_file": str(path.relative_to(DIR)),
        "requires": requires,
        "bans": bans,
        "ratchet": ratchet,
    }


def evaluate_ap_r17_numpy(rgba: np.ndarray) -> Dict[str, float]:
    """Independent NumPy AP-R17 Sobel(Y) white-edge-glare cross-check."""
    rgb = rgba[..., :3].astype(np.float64)
    y = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    gx = (-y[:-2, :-2] + y[:-2, 2:] - 2.0 * y[1:-1, :-2] + 2.0 * y[1:-1, 2:] - y[2:, :-2] + y[2:, 2:]) / (4.0 * 255.0)
    gy = (-y[:-2, :-2] - 2.0 * y[:-2, 1:-1] - y[:-2, 2:] + y[2:, :-2] + 2.0 * y[2:, 1:-1] + y[2:, 2:]) / (4.0 * 255.0)
    gmag = np.hypot(gx, gy)
    cy = y[1:-1, 1:-1]
    emask = gmag > 0.08
    ecnt = int(np.sum(emask))
    glare = float(np.sum(cy[emask] > 225.0) / ecnt) if ecnt > 0 else 0.0
    clip = float(np.mean(y >= 248.0))
    p99 = float(np.percentile(cy[emask], 99)) if ecnt > 10 else 0.0
    return {
        "edge_white_glare_ratio": round(glare, 6),
        "highlight_clip_ratio": round(clip, 6),
        "edge_luma_p99": round(p99, 2),
    }


def load_font(size: int):
    for cand in ("/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Helvetica.ttc"):
        if Path(cand).exists():
            try:
                return ImageFont.truetype(cand, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def save_rgba_as_jpg(raw_path: Path, w: int, h: int, dst_jpg: Path, quality: int = 90) -> np.ndarray:
    arr = np.frombuffer(raw_path.read_bytes(), dtype=np.uint8).reshape((h, w, 4))
    Image.fromarray(arr[..., :3], mode="RGB").save(dst_jpg, format="JPEG", quality=quality, optimize=True)
    return arr


def save_3_macro_crops(arr: np.ndarray, ep_id: str, out_dir: Path) -> List[Dict[str, Any]]:
    """Extracts and saves 3 zoomed macro crops (Hero Core, Silhouette/Glare Crown, Ground Contact Base)."""
    h, w, _ = arr.shape
    mw, mh = w // 3, h // 2
    specs = [
        ("m1_hero_core", "Hero Core", w // 3, h // 5),
        ("m2_glare_crown", "Glare Crown", w // 3, h // 12),
        ("m3_contact_base", "Contact AO Base", w // 4, h // 2),
    ]
    out: List[Dict[str, Any]] = []
    img = Image.fromarray(arr[..., :3], mode="RGB")
    for cid, label, x0, y0 in specs:
        crop = img.crop((x0, y0, min(w, x0 + mw), min(h, y0 + mh))).resize((280, 180), Image.Resampling.LANCZOS)
        rel = f"renders/macros/{ep_id}_{cid}.jpg"
        dst = DIR / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        crop.save(dst, format="JPEG", quality=88, optimize=True)
        sub = arr[y0 : min(h, y0 + mh), x0 : min(w, x0 + mw), :]
        ap17 = evaluate_ap_r17_numpy(sub)
        out.append({"id": cid, "label": label, "path": rel, "ap_r17": ap17})
    return out


def build_progression_sheet(report: Dict[str, Any], out_path: Path) -> Path:
    """Renders 1920x1260 visual proof sheet: 3 Flagships x (Pass 0 -> Pass 2 -> Pass 5 + 3 Macro Crops) + Transfer Banner."""
    W, H = 1920, 1260
    sheet = Image.new("RGB", (W, H), (11, 14, 19))
    draw = ImageDraw.Draw(sheet)
    f_hdr = load_font(22)
    f_row = load_font(15)
    f_lbl = load_font(13)
    f_sm = load_font(12)

    # Top Header Banner
    draw.rectangle([0, 0, W, 88], fill=(16, 20, 28))
    ab = report["transfer_ablation"]
    draw.text(
        (20, 14),
        "WAVE 42 · TELEION RECURSIVE, RECURRENT, MULTI-FACETED 3D REALISM LEARNING SYSTEM (PURE-BLOOD WASM)",
        fill=(222, 180, 114),
        font=f_hdr,
    )
    draw.text(
        (20, 48),
        (
            f"7-Facet Critic + Anti-Goodhart Pareto Atomic Rollback ({report['summary']['total_rollbacks_caught']} caught)  |  "
            f"Flagship 3 Recurrent Transfer (h_2 vs Cold h_0): Pass-1 {ab['cold_pass1_composite']:.1f} -> {ab['transfer_pass1_composite']:.1f} "
            f"(+{ab['pass1_transfer_delta']:.1f} pts), Rollbacks {ab['cold_rollbacks']} -> {ab['transfer_rollbacks']}  |  0 Dark Monoculture"
        ),
        fill=(196, 212, 228),
        font=f_row,
    )

    # 3 Flagship Rows (Flagship 1, Flagship 2, Flagship 3 Transfer + Cold-Start Pass 2 Rollback badge)
    rows = [
        report["episodes"][0],
        report["episodes"][1],
        report["episodes"][3],
    ]
    cold_ep = report["episodes"][2]
    row_h = 374
    for ridx, ep in enumerate(rows):
        ry = 98 + ridx * row_h
        draw.rectangle([14, ry, W - 14, ry + row_h - 12], fill=(16, 20, 27), outline=(44, 56, 72), width=1)
        p0 = ep["passes"][0]
        p2 = ep["passes"][2]
        p5 = ep["passes"][-1]
        extra = ""
        if ridx == 2:
            extra = f"  |  Cold Rollback@P2 (h0={cold_ep['passes'][2]['facets']['composite']:.1f} vs h2={p2['facets']['composite']:.1f})"
        draw.text(
            (26, ry + 10),
            f"{ep['title']}   ·   Pass 0 ({p0['facets']['composite']:.1f}) -> Pass 5 ({p5['facets']['composite']:.1f}, +{ep['composite_gain']:.1f})  |  Guard v3={p5['guard_v3']['composite_v3_score']:.1f} ({p5['guard_v3']['verdict']}){extra}",
            fill=(236, 240, 246),
            font=f_row,
        )

        # 3 Progression Tiles (Pass 0, Pass 2, Pass 5)
        tiles = [
            (p0, "PASS 0 · NAIVE GLARE/FLAT BASELINE", (236, 130, 118)),
            (p2, "PASS 2 · RECURSIVE DESCENT MID-PASS", (222, 180, 114)),
            (p5, "PASS 5 · PARETO VERIFIED FINAL", (126, 214, 158)),
        ]
        tw, th = 420, 236
        for tidx, (pdata, tlabel, tcol) in enumerate(tiles):
            tx = 26 + tidx * (tw + 14)
            ty = ry + 38
            im = Image.open(DIR / pdata["image_path"]).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            sheet.paste(im, (tx, ty))
            draw.rectangle([tx, ty + th, tx + tw, ty + th + 68], fill=(12, 15, 20), outline=(36, 46, 60), width=1)
            draw.text((tx + 8, ty + th + 6), tlabel, fill=tcol, font=f_lbl)
            fv = pdata["facets"]
            gv = pdata["guard_v3"]
            draw.text(
                (tx + 8, ty + th + 25),
                f"7-Facet={fv['composite']:.1f}  Gv3={gv['composite_v3_score']:.1f}  Glare={pdata['ap_r17_numpy']['edge_white_glare_ratio']*100:.2f}%",
                fill=(224, 230, 238),
                font=f_sm,
            )
            draw.text(
                (tx + 8, ty + th + 44),
                f"F1={fv['f1_geom']:.0f} F2={fv['f2_pbr_entropy']:.0f} F3={fv['f3_anti_glare']:.0f} F4={fv['f4_thickness_optics']:.0f} F5={fv['f5_contact_style']:.0f} F6={fv['f6_photo_setpoint']:.0f} F7={fv['f7_macro_stability']:.0f}",
                fill=(152, 168, 186),
                font=f_sm,
            )

        # 3 Macro Crops Stacked Right
        mx = 26 + 3 * (tw + 14) + 8
        draw.text((mx, ry + 38), "3-MACRO CLOSE-UP VERIFICATION (PASS 5)", fill=(138, 180, 218), font=f_lbl)
        mw_t, mh_t = 186, 118
        for midx, mc in enumerate(ep["macros"][:3]):
            cx = mx + (midx % 3) * (mw_t + 10)
            cy = ry + 62
            mim = Image.open(DIR / mc["path"]).convert("RGB").resize((mw_t, mh_t), Image.Resampling.LANCZOS)
            sheet.paste(mim, (cx, cy))
            draw.rectangle([cx, cy + mh_t, cx + mw_t, cy + mh_t + 36], fill=(12, 15, 20), outline=(36, 46, 60), width=1)
            draw.text((cx + 6, cy + mh_t + 4), mc["label"], fill=(224, 232, 240), font=f_sm)
            draw.text((cx + 6, cy + mh_t + 19), f"Glare {mc['ap_r17']['edge_white_glare_ratio']*100:.2f}% · P99={mc['ap_r17']['edge_luma_p99']:.0f}", fill=(126, 214, 158), font=f_sm)

        # Summary telemetry strip under macros
        by = ry + 224
        draw.rectangle([mx, by, W - 26, ry + row_h - 24], fill=(12, 15, 20), outline=(40, 52, 68), width=1)
        params5 = p5["params"]
        draw.text((mx + 10, by + 10), f"LEARNED PHYSICAL PARAMS (PASS 5) · mem L1={ep['final_memory_l1_norm']:.3f}", fill=(222, 180, 114), font=f_lbl)
        draw.text(
            (mx + 10, by + 32),
            f"ar_damp={params5['ar_damp']:.2f} · edge_feather={params5['edge_feather']:.2f} · soft_knee={params5['soft_knee']:.2f} · mist={params5['mist_density']:.2f}",
            fill=(210, 220, 232),
            font=f_sm,
        )
        draw.text(
            (mx + 10, by + 52),
            f"rough_floor={params5['roughness_floor']:.2f} · weather={params5['weathering_micro']:.2f} · contact_ao={params5['contact_ao']:.2f} · thick={params5['refraction_thick']:.2f}",
            fill=(210, 220, 232),
            font=f_sm,
        )
        draw.text(
            (mx + 10, by + 76),
            f"Style={p5['guard_v3']['detected_style']} · MeanY={p5['guard_v3']['mean_y']:.1f} · OKLab P90={p5['guard_v3']['oklab_p90']:.3f} · DarkMono={p5['guard_v3']['dark_monoculture_flag']}",
            fill=(126, 214, 158),
            font=f_sm,
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="JPEG", quality=92, optimize=True)
    return out_path


def write_explorer_html(report: Dict[str, Any], out_html: Path) -> None:
    """Writes standalone offline zero-CDN interactive Pass 0->5 Recursive Realism Explorer."""
    embedded = json.dumps(report, separators=(",", ":"))
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Wave 42 · Teleion Recursive, Recurrent, Multi-Faceted 3D Realism Explorer</title>
  <style>
    :root {{
      --bg: #0c0f15; --card: #131822; --line: #273244; --gold: #deb472;
      --mint: #7ad4a2; --red: #eb7d73; --ice: #8ab4da; --txt: #edf2f7; --mut: #94a3b8;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ background: var(--bg); color: var(--txt); font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; padding: 20px; line-height: 1.45; }}
    .wrap {{ max-width: 1360px; margin: 0 auto; display: flex; flex-direction: column; gap: 16px; }}
    header {{ background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px 20px; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; }}
    .eyebrow {{ font-size: 10.5px; letter-spacing: 0.14em; text-transform: uppercase; color: var(--gold); font-weight: 700; }}
    h1 {{ font-size: 19px; font-weight: 650; margin-top: 2px; }}
    .sub {{ font-size: 12px; color: var(--mut); font-family: ui-monospace, Menlo, monospace; margin-top: 3px; }}
    .tabs {{ display: flex; flex-wrap: wrap; gap: 6px; }}
    .tab {{ background: #1a2130; border: 1px solid var(--line); color: var(--mut); padding: 7px 12px; border-radius: 8px; font-size: 12px; cursor: pointer; font-weight: 600; }}
    .tab.active {{ background: var(--gold); color: #0c0f15; border-color: var(--gold); }}
    .grid {{ display: grid; grid-template-columns: 1.35fr 1fr; gap: 16px; }}
    @media (max-width: 980px) {{ .grid {{ grid-template-columns: 1fr; }} }}
    .card {{ background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px; display: flex; flex-direction: column; gap: 12px; }}
    .stage-img {{ width: 100%; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 8px; border: 1px solid var(--line); background: #07090d; }}
    .scrub-row {{ display: flex; align-items: center; gap: 12px; }}
    input[type="range"] {{ flex: 1; accent-color: var(--gold); cursor: pointer; }}
    .badge {{ display: inline-block; padding: 3px 8px; border-radius: 6px; font-size: 11px; font-weight: 700; font-family: ui-monospace, Menlo, monospace; }}
    .ok {{ background: rgba(122,212,162,0.16); color: var(--mint); border: 1px solid rgba(122,212,162,0.4); }}
    .rb {{ background: rgba(235,125,115,0.18); color: var(--red); border: 1px solid rgba(235,125,115,0.45); }}
    .bars {{ display: flex; flex-direction: column; gap: 7px; }}
    .bar-row {{ display: grid; grid-template-columns: 168px 1fr 48px; align-items: center; gap: 8px; font-size: 11.5px; font-family: ui-monospace, Menlo, monospace; }}
    .track {{ height: 9px; border-radius: 5px; background: #0a0d13; border: 1px solid #222c3c; overflow: hidden; }}
    .fill {{ height: 100%; background: linear-gradient(90deg, var(--ice), var(--mint)); transition: width 0.18s ease; }}
    .macros {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }}
    .macro-card {{ background: #0c1017; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; }}
    .macro-card img {{ width: 100%; display: block; aspect-ratio: 14 / 9; object-fit: cover; }}
    .macro-cap {{ padding: 6px 8px; font-size: 11px; font-family: ui-monospace, Menlo, monospace; color: var(--mut); }}
    .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }}
    .kpi {{ background: #0c1017; border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; }}
    .kpi-k {{ font-size: 10px; text-transform: uppercase; letter-spacing: 0.08em; color: var(--mut); }}
    .kpi-v {{ font-size: 15px; font-weight: 700; font-family: ui-monospace, Menlo, monospace; color: var(--gold); margin-top: 2px; }}
    svg {{ width: 100%; height: 190px; background: #0a0d13; border: 1px solid var(--line); border-radius: 8px; }}
    pre {{ background: #090c11; border: 1px solid var(--line); border-radius: 8px; padding: 10px; font-size: 11px; color: var(--ice); overflow-x: auto; font-family: ui-monospace, Menlo, monospace; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <div class="eyebrow">Wave 42 · Pure-Blood v0.0.28 Zero-Import Wasm Recursive &amp; Recurrent 3D Realism Learner</div>
        <h1>7-Facet Orthogonal Critic · Anti-Goodhart Pareto Atomic Rollback · Cross-Scene Recurrent Transfer</h1>
        <div class="sub">Zero external CDNs · Zero GPU required · Verified on blood_recursive_learner.wasm + blood_guard_v3.wasm</div>
      </div>
      <div class="tabs" id="epTabs"></div>
    </header>

    <div class="grid">
      <section class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
          <strong id="epTitle">—</strong>
          <span id="actionBadge" class="badge ok">—</span>
        </div>
        <img id="stageImg" class="stage-img" alt="Recursive realism pass render" />
        <div class="scrub-row">
          <span style="font-size:12px;font-family:ui-monospace,Menlo,monospace;color:var(--gold);min-width:70px;" id="passLbl">PASS 0 / 5</span>
          <input id="passSlider" type="range" min="0" max="5" step="1" value="5" />
          <button class="tab" id="btnPlay">Play 0→5</button>
        </div>
        <div class="kpis" id="kpiRow"></div>
        <div class="eyebrow">3-Macro Close-Up Verification (Final Pass)</div>
        <div class="macros" id="macroGrid"></div>
      </section>

      <section class="card">
        <div class="eyebrow">7-Facet Orthogonal Critic Vector (Live Pass Scrub)</div>
        <div class="bars" id="facetBars"></div>

        <div class="eyebrow" style="margin-top:4px;">Cold-Start (h_0) vs. Recurrent Transfer (h_2) Convergence on Flagship 3</div>
        <svg id="curveSvg" viewBox="0 0 560 190" aria-label="Cold start vs recurrent transfer learning curve"></svg>

        <div class="eyebrow">Atomic Rollback &amp; Parameter State Inspector</div>
        <pre id="stateJson"></pre>
      </section>
    </div>
  </div>
  <script>
    const DATA = {embedded};
    let activeEp = 0;
    let activePass = DATA.max_passes;
    let playTimer = null;

    const epTabs = document.getElementById("epTabs");
    const passSlider = document.getElementById("passSlider");
    passSlider.max = String(DATA.max_passes);

    function renderTabs() {{
      epTabs.innerHTML = "";
      DATA.episodes.forEach((ep, idx) => {{
        const b = document.createElement("button");
        b.className = "tab" + (idx === activeEp ? " active" : "");
        b.textContent = ep.episode_id.replace("flagship", "F").replaceAll("_", " ");
        b.onclick = () => {{ activeEp = idx; renderAll(); }};
        epTabs.appendChild(b);
      }});
    }}

    function renderCurve() {{
      const svg = document.getElementById("curveSvg");
      const cold = DATA.episodes[2].passes.map((p) => p.facets.composite);
      const trans = DATA.episodes[3].passes.map((p) => p.facets.composite);
      const padL = 42, padR = 18, padT = 18, padB = 28;
      const w = 560 - padL - padR, h = 190 - padT - padB;
      const minY = Math.floor(Math.min(...cold, ...trans, 60) - 3);
      const maxY = Math.ceil(Math.max(...cold, ...trans, 96) + 2);
      const xOf = (i) => padL + (i / Math.max(1, cold.length - 1)) * w;
      const yOf = (v) => padT + h - ((v - minY) / Math.max(1, maxY - minY)) * h;
      const poly = (arr) => arr.map((v, i) => `${{xOf(i).toFixed(1)}},${{yOf(v).toFixed(1)}}`).join(" ");
      let g = `<line x1="${{padL}}" y1="${{padT+h}}" x2="${{padL+w}}" y2="${{padT+h}}" stroke="#334155"/>`;
      [minY, Math.round((minY + maxY) / 2), maxY].forEach((yv) => {{
        const yy = yOf(yv);
        g += `<line x1="${{padL}}" y1="${{yy}}" x2="${{padL+w}}" y2="${{yy}}" stroke="#1e293b" stroke-dasharray="3,3"/>`;
        g += `<text x="6" y="${{yy+4}}" fill="#94a3b8" font-size="10" font-family="monospace">${{yv}}</text>`;
      }});
      cold.forEach((_, i) => {{
        g += `<text x="${{xOf(i)-8}}" y="${{190-8}}" fill="#94a3b8" font-size="10" font-family="monospace">P${{i}}</text>`;
      }});
      g += `<polyline fill="none" stroke="#eb7d73" stroke-width="2.5" stroke-dasharray="5,4" points="${{poly(cold)}}"/>`;
      g += `<polyline fill="none" stroke="#7ad4a2" stroke-width="3" points="${{poly(trans)}}"/>`;
      cold.forEach((v, i) => {{ g += `<circle cx="${{xOf(i)}}" cy="${{yOf(v)}}" r="3.5" fill="#eb7d73"/>`; }});
      trans.forEach((v, i) => {{ g += `<circle cx="${{xOf(i)}}" cy="${{yOf(v)}}" r="4" fill="#7ad4a2"/>`; }});
      g += `<text x="${{padL+8}}" y="14" fill="#7ad4a2" font-size="11" font-family="monospace">Solid Mint: Recurrent Transfer (h_2)</text>`;
      g += `<text x="${{padL+275}}" y="14" fill="#eb7d73" font-size="11" font-family="monospace">Dashed Red: Cold-Start (h_0 + Rollback)</text>`;
      svg.innerHTML = g;
    }}

    function renderAll() {{
      renderTabs();
      const ep = DATA.episodes[activeEp];
      const p = ep.passes[Math.min(activePass, ep.passes.length - 1)];
      document.getElementById("epTitle").textContent = ep.title;
      document.getElementById("stageImg").src = p.image_path;
      document.getElementById("passLbl").textContent = `PASS ${{p.pass}} / ${{DATA.max_passes}}`;
      passSlider.value = String(p.pass);

      const badge = document.getElementById("actionBadge");
      badge.textContent = p.action;
      badge.className = "badge " + (p.rolled_back ? "rb" : "ok");

      const fv = p.facets, gv = p.guard_v3;
      document.getElementById("kpiRow").innerHTML = [
        ["7-Facet Score", fv.composite.toFixed(1)],
        ["Guard v3", `${{gv.composite_v3_score.toFixed(1)}} (${{gv.verdict}})`],
        ["AP-R17 Glare", `${{(p.ap_r17_numpy.edge_white_glare_ratio * 100).toFixed(2)}}%`],
        ["Mem L1 / Rollbacks", `${{p.memory_l1_norm.toFixed(2)}} / ${{ep.rollback_count}}`],
      ].map(([k, v]) => `<div class="kpi"><div class="kpi-k">${{k}}</div><div class="kpi-v">${{v}}</div></div>`).join("");

      const facetsList = [
        ["F1 Geom/Silhouette", fv.f1_geom],
        ["F2 PBR/Entropy", fv.f2_pbr_entropy],
        ["F3 AP-R17 Anti-Glare", fv.f3_anti_glare],
        ["F4 Thickness/Optics", fv.f4_thickness_optics],
        ["F5 Contact/Style", fv.f5_contact_style],
        ["F6 Photo Setpoint", fv.f6_photo_setpoint],
        ["F7 3-Macro Stability", fv.f7_macro_stability],
      ];
      document.getElementById("facetBars").innerHTML = facetsList.map(([lbl, val]) =>
        `<div class="bar-row"><span>${{lbl}}</span><div class="track"><div class="fill" style="width:${{Math.min(100, Math.max(0, val))}}%"></div></div><span>${{val.toFixed(1)}}</span></div>`
      ).join("");

      document.getElementById("macroGrid").innerHTML = ep.macros.map((m) =>
        `<div class="macro-card"><img src="${{m.path}}" alt="${{m.label}}"/><div class="macro-cap">${{m.label}} · Glare ${{(m.ap_r17.edge_white_glare_ratio*100).toFixed(2)}}%</div></div>`
      ).join("");

      document.getElementById("stateJson").textContent = JSON.stringify({{
        pass: p.pass,
        action: p.action,
        rolled_back: p.rolled_back,
        failure_sig_targeted: p.failure_sig_targeted || "BASELINE",
        active_params: p.params,
        rejected_candidate_facets: p.rolled_back ? p.candidate_facets : null,
        guard_v3_flags: gv.flags,
        dark_monoculture_flag: gv.dark_monoculture_flag,
      }}, null, 2);
      renderCurve();
    }}

    passSlider.oninput = () => {{ activePass = parseInt(passSlider.value, 10); renderAll(); }};
    document.getElementById("btnPlay").onclick = () => {{
      if (playTimer) {{ clearInterval(playTimer); playTimer = null; return; }}
      activePass = 0; renderAll();
      playTimer = setInterval(() => {{
        activePass = (activePass + 1) % (DATA.max_passes + 1);
        renderAll();
      }}, 700);
    }};
    renderAll();
  </script>
</body>
</html>
"""
    out_html.write_text(html, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--width", type=int, default=320)
    ap.add_argument("--height", type=int, default=180)
    ap.add_argument("--self-test", action="store_true", help="Fast contract + Blood Wasm loop self-test (96x54)")
    args = ap.parse_args()

    contract = parse_humanlang_contract(CONTRACT_PATH)
    ratchet = contract["ratchet"]
    w = 96 if args.self_test else args.width
    h = 54 if args.self_test else args.height
    node_bin = find_node_bin()

    with tempfile.TemporaryDirectory(prefix="teleion_w42_raw_") as td:
        tmp_dir = Path(td)
        json_out = tmp_dir / "engine_out.json"
        cmd = [
            node_bin,
            str(ENGINE_MJS),
            "--width", str(w),
            "--height", str(h),
            "--max-passes", str(ratchet["max_passes"]),
            "--max-facet-regression", str(ratchet["max_facet_regression"]),
            "--alpha", str(ratchet["recurrent_alpha"]),
            "--out-dir", str(tmp_dir),
            "--json-out", str(json_out),
        ]
        proc = subprocess.run(cmd, cwd=str(DIR), capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            print(proc.stdout, proc.stderr, file=sys.stderr)
            raise RuntimeError(f"Engine failed rc={proc.returncode}")

        eng = json.loads(json_out.read_text(encoding="utf-8"))

        if args.self_test:
            ab = eng["transfer_ablation"]
            ok = (
                eng["wasm_modules"]["blood_recursive_learner"]["imports"] == 0
                and eng["wasm_modules"]["blood_guard_v3"]["imports"] == 0
                and eng["wasm_modules"]["blood_optics_v2"]["imports"] == 0
                and ab["cold_rollbacks"] >= 1
                and ab["transfer_pass1_composite"] > ab["cold_pass1_composite"]
            )
            print(json.dumps({"self_test_ok": ok, "contract": contract["contract_name"], "transfer_ablation": ab, "wall_ms": eng["wall_ms"]}, indent=2))
            return 0 if ok else 1

        # Full production run: persist JPGs, 3 macros per flagship, JSONL ledger, report, sheet, Explorer HTML
        RENDERS_DIR.mkdir(parents=True, exist_ok=True)
        ledger_lines: List[str] = []
        episodes_clean: List[Dict[str, Any]] = []

        for ep in eng["episodes"]:
            ep_id = ep["episode_id"]
            ep_dir = RENDERS_DIR / ep_id
            ep_dir.mkdir(parents=True, exist_ok=True)
            last_arr = None
            clean_passes = []
            for p in ep["passes"]:
                raw_p = Path(p["raw_path"])
                rel_jpg = f"renders/{ep_id}/pass{p['pass']}.jpg"
                arr = save_rgba_as_jpg(raw_p, w, h, DIR / rel_jpg, quality=90)
                last_arr = arr
                ap17_np = evaluate_ap_r17_numpy(arr)
                p_clean = {k: v for k, v in p.items() if k != "raw_path"}
                p_clean["image_path"] = rel_jpg
                p_clean["ap_r17_numpy"] = ap17_np
                clean_passes.append(p_clean)
                ledger_lines.append(
                    json.dumps(
                        {
                            "episode_id": ep_id,
                            "scene_id": ep["scene_id"],
                            "use_memory": ep["use_memory"],
                            "pass": p["pass"],
                            "action": p["action"],
                            "accepted": p["accepted"],
                            "rolled_back": p["rolled_back"],
                            "composite": p["facets"]["composite"],
                            "guard_v3": p["guard_v3"]["composite_v3_score"],
                            "glare_ratio": ap17_np["edge_white_glare_ratio"],
                            "memory_l1_norm": p["memory_l1_norm"],
                            "params": p["params"],
                        }
                    )
                )
            assert last_arr is not None
            macros = save_3_macro_crops(last_arr, ep_id, RENDERS_DIR)
            ep_clean = {k: v for k, v in ep.items() if k not in ("passes", "final_h_mem")}
            ep_clean["passes"] = clean_passes
            ep_clean["macros"] = macros
            episodes_clean.append(ep_clean)

    ledger_path = DIR / ratchet["ledger"]
    ledger_path.write_text("\n".join(ledger_lines) + "\n", encoding="utf-8")

    # Verify contract compliance across the 3 primary final episodes (F1, F2, F3 Transfer)
    primaries = [episodes_clean[0], episodes_clean[1], episodes_clean[3]]
    total_rollbacks = sum(e["rollback_count"] for e in episodes_clean)
    ab = eng["transfer_ablation"]
    dark_mono_cnt = sum(1 for e in primaries if e["passes"][-1]["guard_v3"]["dark_monoculture_flag"])
    min_final_comp = min(e["final_composite"] for e in primaries)
    max_final_glare = max(e["passes"][-1]["ap_r17_numpy"]["edge_white_glare_ratio"] for e in primaries)
    max_final_p90 = max(e["passes"][-1]["guard_v3"]["oklab_p90"] for e in primaries)

    contract_checks = {
        "min_composite_pass": min_final_comp >= contract["requires"]["min_composite_score"]["value"],
        "max_glare_pass": max_final_glare <= contract["requires"]["max_edge_white_glare_ratio"]["value"],
        "max_oklab_p90_pass": max_final_p90 <= contract["requires"]["max_oklab_chroma_p90"]["value"],
        "min_caught_rollbacks_pass": total_rollbacks >= int(contract["requires"]["min_caught_rollbacks"]["value"]),
        "recurrent_transfer_gain_pass": ab["pass1_transfer_delta"] > 0.0 and ab["transfer_final_composite"] >= ab["cold_final_composite"] and ab["transfer_rollbacks"] <= ab["cold_rollbacks"],
        "zero_dark_monoculture_pass": dark_mono_cnt == 0,
        "three_macros_each_pass": all(len(e["macros"]) >= 3 for e in primaries),
    }

    report = {
        "schema_version": "teleion.recursive_realism_report.v1",
        "contract": contract,
        "width": w,
        "height": h,
        "max_passes": ratchet["max_passes"],
        "wall_ms": eng["wall_ms"],
        "wasm_modules": eng["wasm_modules"],
        "transfer_ablation": ab,
        "episodes": episodes_clean,
        "summary": {
            "all_contract_checks_pass": all(contract_checks.values()),
            "contract_checks": contract_checks,
            "flagship_final_composites": {e["episode_id"]: e["final_composite"] for e in primaries},
            "flagship_final_guard_v3": {e["episode_id"]: e["final_guard_v3"] for e in primaries},
            "mean_final_composite": round(sum(e["final_composite"] for e in primaries) / 3.0, 2),
            "mean_final_guard_v3": round(sum(e["final_guard_v3"] for e in primaries) / 3.0, 2),
            "total_rollbacks_caught": total_rollbacks,
            "dark_monoculture_count": dark_mono_cnt,
            "max_final_glare_ratio": round(max_final_glare, 6),
            "max_final_oklab_p90": round(max_final_p90, 5),
            "ledger_entries": len(ledger_lines),
        },
    }

    (DIR / "recursive_realism_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    sheet_path = build_progression_sheet(report, RENDERS_DIR / "flagship_recursive_progression_sheet.jpg")
    write_explorer_html(report, DIR / "Teleion-Recursive-3D-Realism-Explorer.html")

    print(json.dumps({"report_ok": report["summary"]["all_contract_checks_pass"], "sheet": str(sheet_path.relative_to(DIR)), "summary": report["summary"], "transfer_ablation": ab}, indent=2))
    return 0 if report["summary"]["all_contract_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
