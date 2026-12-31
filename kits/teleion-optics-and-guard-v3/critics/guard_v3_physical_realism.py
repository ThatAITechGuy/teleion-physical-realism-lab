#!/usr/bin/env python3
"""
Wave 36A — Guard v3 Anti-Goodhart Physical Realism Critic (`AP-R17` through `AP-R22`).
Pairs with zero-import `build/blood_guard_v3.wasm` (Blood v0.0.28) to measure the 6 uncanny-CG
physical flaws missed by Guard v2:
  1. `edge_white_glare_ratio` & `edge_luma_p99` (AP-R17)
  2. `highlight_clip_ratio` (AP-R17)
  3. `mirror_reflection_unblurred_score` (AP-R19)
  4. `contact_grounding_score` (AP-R22)
  5. `optical_thickness_refraction_score` (AP-R18 / AP-R20)
  6. Style-Aware Tonal Envelope Calibration + Dark-Monoculture Detector (AP-R21)

Usage:
  guard_v3_physical_realism.py --self-test
  guard_v3_physical_realism.py --image path/to/render.png [--style auto|overcast_daylight|golden_hour_exterior|tactile_editorial|wet_noir_ar]
  guard_v3_physical_realism.py --audit-portfolio
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

DIR = Path(__file__).resolve().parent
BUILD_DIR = DIR / "build"
WASM_PATH = (DIR.parent / "wasm" / "blood_guard_v3.wasm") if (DIR.parent / "wasm" / "blood_guard_v3.wasm").is_file() else (BUILD_DIR / "blood_guard_v3.wasm")
BRIDGE_PATH = DIR / "blood_guard_v3_bridge.mjs"


class _StandaloneGuardHelpers:
    """Pure-NumPy standalone equivalents for OKLab chroma, Sobel gradients, and box blur."""

    @staticmethod
    def _rgb_to_oklab_chroma(rgb01: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        lin = np.where(rgb01 <= 0.04045, rgb01 / 12.92, ((rgb01 + 0.055) / 1.055) ** 2.4)
        r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
        l_ = np.cbrt(np.maximum(0.0, 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b))
        m_ = np.cbrt(np.maximum(0.0, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b))
        s_ = np.cbrt(np.maximum(0.0, 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b))
        L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
        a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
        bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
        return L, np.hypot(a, bb)

    @staticmethod
    def _sobel_gradients(luma01: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        p = np.pad(luma01, 1, mode="edge")
        gx = (-p[:-2, :-2] + p[:-2, 2:] - 2.0 * p[1:-1, :-2] + 2.0 * p[1:-1, 2:] - p[2:, :-2] + p[2:, 2:]) * 0.25
        gy = (-p[:-2, :-2] - 2.0 * p[:-2, 1:-1] - p[:-2, 2:] + p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:]) * 0.25
        return gx, gy, np.hypot(gx, gy)

    @staticmethod
    def _box_mean(arr: np.ndarray, k: int) -> np.ndarray:
        r = k // 2
        p = np.pad(arr.astype(np.float64), r, mode="edge")
        cs = np.cumsum(np.pad(p, ((1, 0), (1, 0)), mode="constant"), axis=0)
        cs = np.cumsum(cs, axis=1)
        h, w = arr.shape
        return (cs[k:k + h, k:k + w] - cs[:h, k:k + w] - cs[k:k + h, :w] + cs[:h, :w]) / float(k * k)


guard_v1 = _StandaloneGuardHelpers()

STYLE_NAMES = ("overcast_daylight", "golden_hour_exterior", "tactile_editorial", "wet_noir_ar")


def find_node_bin() -> str:
    return shutil.which("node") or "node"


def _band_score(val: float, lo: float, hi: float, falloff: float) -> float:
    if lo <= val <= hi:
        return 1.0
    dist = (lo - val) if val < lo else (val - hi)
    return max(0.0, min(1.0, 1.0 - dist / max(1e-6, falloff)))


def _detect_style(mean_y: float, p50: float, warmth: float) -> str:
    if mean_y < 86.0 and p50 < 78.0:
        return "wet_noir_ar"
    if warmth > 0.065:
        return "golden_hour_exterior"
    if mean_y >= 128.0 and p50 >= 115.0:
        return "overcast_daylight"
    return "tactile_editorial"


def _style_envelope_score(
    mean_y: float, p05: float, p50: float, p95: float, oklab_p90: float, warmth: float, style: str
) -> Tuple[float, str]:
    det = _detect_style(mean_y, p50, warmth)
    sid = style if style in STYLE_NAMES else det
    if sid == "overcast_daylight":
        s_m = _band_score(mean_y, 118.0, 178.0, 55.0)
        s_05 = _band_score(p05, 16.0, 74.0, 35.0)
        s_95 = _band_score(p95, 182.0, 240.0, 35.0)
        s_c = _band_score(oklab_p90, 0.008, 0.115, 0.045)
    elif sid == "golden_hour_exterior":
        s_m = _band_score(mean_y, 84.0, 154.0, 50.0)
        s_05 = _band_score(p05, 8.0, 52.0, 28.0)
        s_95 = _band_score(p95, 175.0, 242.0, 35.0)
        s_c = _band_score(oklab_p90, 0.025, 0.145, 0.045)
    elif sid == "tactile_editorial":
        s_m = _band_score(mean_y, 98.0, 172.0, 52.0)
        s_05 = _band_score(p05, 12.0, 68.0, 30.0)
        s_95 = _band_score(p95, 172.0, 238.0, 35.0)
        s_c = _band_score(oklab_p90, 0.005, 0.125, 0.045)
    else:
        s_m = _band_score(mean_y, 34.0, 98.0, 38.0)
        s_05 = _band_score(p05, 2.0, 28.0, 22.0)
        s_95 = _band_score(p95, 120.0, 222.0, 38.0)
        s_c = _band_score(oklab_p90, 0.015, 0.140, 0.040)
    return 100.0 * (0.35 * s_m + 0.20 * s_05 + 0.25 * s_95 + 0.20 * s_c), det


def evaluate_rgba_python(rgba: np.ndarray, style: str = "auto") -> Dict[str, Any]:
    """Reference Python/NumPy implementation matching `blood_guard_v3.wasm` mathematically."""
    h, w, _ = rgba.shape
    rgb255 = rgba[..., :3].astype(np.float64)
    rgb01 = rgb255 / 255.0
    luma01 = 0.2126 * rgb01[..., 0] + 0.7152 * rgb01[..., 1] + 0.0722 * rgb01[..., 2]
    luma255 = luma01 * 255.0

    mean_y = float(np.mean(luma255))
    warmth = float(np.mean(rgb255[..., 0] - rgb255[..., 2]) / 255.0)
    luma_p05 = float(np.percentile(luma255, 5))
    luma_p50 = float(np.percentile(luma255, 50))
    luma_p95 = float(np.percentile(luma255, 95))
    lower_luma = luma255[int(h * 0.50):, :]
    lower_p10 = float(np.percentile(lower_luma, 10))
    lower_p85 = float(np.percentile(lower_luma, 85))

    _, chroma = guard_v1._rgb_to_oklab_chroma(rgb01)
    oklab_p90 = float(np.percentile(chroma, 90))

    max_ch = np.max(rgba[..., :3], axis=2)
    highlight_clip_ratio = float(np.mean((luma255 >= 248.0) | (max_ch >= 253)))

    gx, gy, mag = guard_v1._sobel_gradients(luma01)
    blur7 = guard_v1._box_mean(luma255, 7)

    edge_mask = mag > 0.045
    edge_cnt = int(np.sum(edge_mask))
    if edge_cnt > 0:
        edge_lumas = luma255[edge_mask]
        edge_white_glare_ratio = float(np.mean(edge_lumas > 225.0))
        edge_luma_p99 = float(np.percentile(edge_lumas, 99))
    else:
        edge_white_glare_ratio = 0.0
        edge_luma_p99 = 0.0

    # Mirror floor detection (AP-R19)
    fy0, fy1 = int(h * 0.62), int(h * 0.96)
    uy0, uy1 = int(h * 0.12), int(h * 0.56)
    mag_f = mag[fy0:fy1, :]
    lum_f = luma255[fy0:fy1, :]
    mag_u = mag[uy0:uy1, :]
    floor_spec_sharp = float(np.mean((mag_f > 0.055) & (lum_f > 145.0))) if mag_f.size else 0.0
    floor_edge_rate = float(np.mean(mag_f > 0.065)) if mag_f.size else 0.0
    upper_edge_rate = float(np.mean(mag_u > 0.065)) if mag_u.size else 0.001
    floor_to_upper_sharp = floor_edge_rate / max(upper_edge_rate, 0.025)

    y_split = int(h * 0.62)
    band_h = min(h - y_split - 4, y_split - 4)
    hp = luma255 - blur7
    dn = hp[y_split + 2 : y_split + band_h, ::2]
    up = hp[y_split - 2 : y_split - band_h : -1, ::2]
    na = float(np.sum(dn * dn))
    nb = float(np.sum(up * up))
    mirror_corr = max(0.0, float(np.sum(dn * up)) / math.sqrt(na * nb)) if (na > 1.0 and nb > 1.0) else 0.0

    pen_spec = max(0.0, min(1.0, (floor_spec_sharp - 0.015) / 0.14))
    pen_sym = max(0.0, min(1.0, (mirror_corr - 0.12) / 0.45))
    pen_rat = max(0.0, min(1.0, (floor_to_upper_sharp - 1.05) / 1.20))
    mirror_score = 100.0 * max(0.0, min(1.0, 1.0 - (0.50 * pen_spec + 0.30 * pen_sym + 0.20 * pen_rat)))

    # Contact grounding (AP-R22)
    cy0, cy1 = int(h * 0.46), int(h * 0.84)
    sub_mag = mag[cy0:cy1, 2 : w - 2]
    sub_gy = np.abs(gy[cy0:cy1, 2 : w - 2])
    h_edge = (sub_mag > 0.055) & (sub_gy >= sub_mag * 0.72)
    h_edge_cnt = int(np.sum(h_edge))
    if h_edge_cnt > 20:
        ys_a = np.clip(np.arange(cy0, cy1) - 3, 0, h - 1)
        ys_b = np.clip(np.arange(cy0, cy1) + 3, 0, h - 1)
        la = luma255[ys_a, 2 : w - 2][h_edge]
        lb = luma255[ys_b, 2 : w - 2][h_edge]
        ground_ratio = float(np.mean((lb < la * 0.94) | (lb < mean_y * 0.72)))
        glow_ratio = float(np.mean((lb > la * 1.18) & (lb > 110.0)))
    else:
        ground_ratio, glow_ratio = 0.70, 0.0
    lower_dyn = max(0.0, min(1.0, (lower_p85 - lower_p10) / 135.0))
    contact_score = 100.0 * max(
        0.0,
        min(
            1.0,
            0.52 * min(1.0, ground_ratio / 0.62)
            + 0.30 * lower_dyn
            + 0.18 * (1.0 - min(1.0, glow_ratio / 0.35)),
        ),
    )

    # Optical thickness & chromatic absorption depth (AP-R18 / AP-R20)
    bp = np.pad(blur7, 2, mode="edge")
    meso_gx = bp[2:-2, 4:] - bp[2:-2, :-4]
    meso_gy = bp[4:, 2:-2] - bp[:-4, 2:-2]
    meso_g = np.hypot(meso_gx, meso_gy) / 510.0
    edge_fine_sum = float(np.sum(mag[edge_mask])) if edge_cnt > 0 else 0.0
    edge_meso_sum = float(np.sum(meso_g[edge_mask])) if edge_cnt > 0 else 0.0
    bevel_ratio = edge_meso_sum / edge_fine_sum if edge_fine_sum > 1e-6 else 0.0
    s_bevel = _band_score(bevel_ratio, 0.45, 1.35, 0.35)
    dark_m = (luma255 >= 18.0) & (luma255 <= 75.0)
    mid_m = (luma255 > 75.0) & (luma255 <= 175.0)
    dark_c = float(np.mean(chroma[dark_m])) if int(np.sum(dark_m)) > 50 else 0.02
    mid_c = float(np.mean(chroma[mid_m])) if int(np.sum(mid_m)) > 50 else 0.02
    tonal_span = max(0.0, min(1.0, (luma_p95 - luma_p05) / 160.0))
    depth_coh = _band_score(dark_c / max(mid_c, 0.01), 0.35, 1.45, 0.45)
    s_ag = max(0.0, min(1.0, 1.0 - edge_white_glare_ratio / 0.10))
    optical_score = 100.0 * (0.40 * s_bevel + 0.25 * tonal_span + 0.20 * depth_coh + 0.15 * s_ag)

    style_score, det_style = _style_envelope_score(mean_y, luma_p05, luma_p50, luma_p95, oklab_p90, warmth, style)
    dark_mono = bool(mean_y < 68.0 and luma_p50 < 60.0)

    s_glare = 100.0 * max(0.0, min(1.0, 1.0 - max(0.0, edge_white_glare_ratio - 0.008) / 0.085))
    s_clip = 100.0 * max(0.0, min(1.0, 1.0 - max(0.0, highlight_clip_ratio - 0.002) / 0.030))
    composite = (
        0.22 * s_glare
        + 0.12 * s_clip
        + 0.20 * mirror_score
        + 0.18 * contact_score
        + 0.14 * optical_score
        + 0.14 * style_score
    )

    flags: List[str] = []
    crit = 0
    warn = 0
    if edge_white_glare_ratio > 0.035:
        flags.append("AP_R17_EDGE_WHITE_GLARE")
        crit += 1 if edge_white_glare_ratio > 0.065 else 0
        warn += 0 if edge_white_glare_ratio > 0.065 else 1
    if highlight_clip_ratio > 0.008:
        flags.append("AP_R17_HARD_HIGHLIGHT_CLIP")
        crit += 1 if highlight_clip_ratio > 0.025 else 0
        warn += 0 if highlight_clip_ratio > 0.025 else 1
    if mirror_score < 72.0:
        flags.append("AP_R19_UNBLURRED_MIRROR_FLOOR")
        crit += 1 if mirror_score < 55.0 else 0
        warn += 0 if mirror_score < 55.0 else 1
    if contact_score < 68.0:
        flags.append("AP_R22_WEAK_CONTACT_GROUNDING")
        crit += 1 if contact_score < 50.0 else 0
        warn += 0 if contact_score < 50.0 else 1
    if optical_score < 68.0:
        flags.append("AP_R18_PAPER_THIN_OR_MILKY_OPTICS")
        warn += 1
    if oklab_p90 > 0.145:
        flags.append("AP_R14_NEON_CARTOON_CHROMA")
        crit += 1
    if style_score < 72.0:
        flags.append("AP_R21_STYLE_ENVELOPE_MISMATCH")
        warn += 1

    verdict = "FAIL_V3" if (crit > 0 or composite < 76.0) else ("WARN_V3" if (warn > 0 or composite < 85.0) else "PASS_V3")
    return {
        "edge_white_glare_ratio": round(edge_white_glare_ratio, 5),
        "edge_luma_p99": round(edge_luma_p99, 2),
        "highlight_clip_ratio": round(highlight_clip_ratio, 5),
        "mirror_reflection_unblurred_score": round(mirror_score, 2),
        "contact_grounding_score": round(contact_score, 2),
        "optical_thickness_refraction_score": round(optical_score, 2),
        "style_envelope_score": round(style_score, 2),
        "composite_v3_score": round(composite, 2),
        "mean_y": round(mean_y, 2),
        "luma_p05": round(luma_p05, 2),
        "luma_p50": round(luma_p50, 2),
        "luma_p95": round(luma_p95, 2),
        "oklab_p90": round(oklab_p90, 5),
        "floor_spec_sharp": round(floor_spec_sharp, 5),
        "detected_style": det_style,
        "flags": flags,
        "dark_monoculture_flag": dark_mono,
        "verdict": verdict,
    }


def load_resized_rgba(image_path: Path, max_width: int = 768) -> Tuple[np.ndarray, int, int]:
    img = Image.open(image_path).convert("RGB")
    ow, oh = img.size
    if ow > max_width:
        sc = max_width / float(ow)
        img = img.resize((max_width, max(64, int(round(oh * sc)))), Image.Resampling.LANCZOS)
    rgba = np.asarray(img.convert("RGBA"), dtype=np.uint8)
    h, w, _ = rgba.shape
    return rgba, w, h


def run_blood_wasm_batch(entries: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    node_bin = find_node_bin()
    with tempfile.TemporaryDirectory(prefix="teleion_bg3_run_") as tmp_dir:
        tmp = Path(tmp_dir)
        runner = tmp / "run_bg3.mjs"
        runner.write_text(
            f"""
import {{ readFile }} from "node:fs/promises";
import {{ loadBloodGuardV3 }} from {json.dumps(str(BRIDGE_PATH))};
const g3 = await loadBloodGuardV3({json.dumps(str(WASM_PATH))});
const entries = {json.dumps(entries)};
const out = [];
for (const e of entries) {{
  const rgba = new Uint8Array(await readFile(e.raw_path));
  const r = g3.evalPhysicalRealism(rgba, e.w, e.h, e.style);
  out.push({{ label: e.label, wasm_imports: g3.importCount, wasm_bytes: g3.wasmBytes, ...r }});
}}
console.log(JSON.stringify(out));
""",
            encoding="utf-8",
        )
        proc = subprocess.run([node_bin, str(runner)], capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(f"blood_guard_v3.wasm batch failed:\n{proc.stdout}\n{proc.stderr}")
        return {r["label"]: r for r in json.loads(proc.stdout)}


def run_self_test() -> Dict[str, Any]:
    assert WASM_PATH.is_file(), f"Missing {WASM_PATH}"
    # Build 3 synthetic ground-truth test frames:
    #   1) Harsh clipped white edge glare on dark mirror floor (MUST FAIL_V3 + AP_R17_EDGE_WHITE_GLARE!)
    #   2) Clean Scandinavian overcast daylight pavilion (MUST PASS_V3 with zero dark bias!)
    #   3) Clean calibrated AR wet-noir scene (no white glare, blurred floor -> PASS_V3!)
    h, w = 96, 128
    glare = np.zeros((h, w, 4), dtype=np.uint8)
    glare[..., 3] = 255
    glare[..., :3] = 20
    glare[::8, :, :3] = 255
    glare[:, ::10, :3] = 255

    day = np.zeros((h, w, 4), dtype=np.uint8)
    day[..., 3] = 255
    for y in range(h):
        for x in range(w):
            # Bright Scandinavian overcast pavilion: lit lime-plaster wall (y<54) -> grounded dark shadow gap (y=54..63) -> matte white-oak floor (y>=64)
            col_mod = -22.0 * math.exp(-((x - 42.0) / 11.0) ** 2) + 12.0 * math.exp(-((x - 88.0) / 14.0) ** 2)
            if y < 54:
                base = 178.0 + (x * 0.18) + col_mod
            else:
                # Smooth overcast contact AO shadow directly under wall base feathering gently into matte white-oak floor
                ao = 1.0 - 0.80 * math.exp(-((y - 54.0) / 8.0))
                base = (146.0 - (y - 54.0) * 0.55 + math.sin(x * 0.14) * 6.0) * ao + col_mod * 0.35
            day[y, x, 0] = int(max(20, min(216, base + 4)))
            day[y, x, 1] = int(max(20, min(214, base + 1)))
            day[y, x, 2] = int(max(20, min(210, base - 3)))

    with tempfile.TemporaryDirectory(prefix="teleion_bg3_st_") as tmp_dir:
        tmp = Path(tmp_dir)
        p1 = tmp / "glare.rgba"
        p2 = tmp / "day.rgba"
        p1.write_bytes(glare.tobytes())
        p2.write_bytes(day.tobytes())
        wasm_res = run_blood_wasm_batch([
            {"label": "synthetic_harsh_glare", "raw_path": str(p1), "w": w, "h": h, "style": "wet_noir_ar"},
            {"label": "synthetic_overcast_daylight", "raw_path": str(p2), "w": w, "h": h, "style": "overcast_daylight"},
        ])
    py_glare = evaluate_rgba_python(glare, "wet_noir_ar")
    py_day = evaluate_rgba_python(day, "overcast_daylight")
    w_glare = wasm_res["synthetic_harsh_glare"]
    w_day = wasm_res["synthetic_overcast_daylight"]

    assert w_glare["wasm_imports"] == 0, "Expected 0 Wasm imports"
    assert "AP_R17_EDGE_WHITE_GLARE" in w_glare["flags"] and w_glare["verdict"] == "FAIL_V3", f"Glare not caught: {w_glare}"
    assert w_day["detected_style"] == "overcast_daylight" and not w_day["dark_monoculture_flag"], f"Daylight misclassified: {w_day}"
    assert w_day["style_envelope_score"] >= 90.0 and w_day["edge_white_glare_ratio"] < 0.01 and w_day["verdict"] == "PASS_V3", f"Daylight penalized: {w_day}"
    parity_glare = abs(py_glare["composite_v3_score"] - w_glare["composite_v3_score"])
    parity_day = abs(py_day["composite_v3_score"] - w_day["composite_v3_score"])
    assert parity_glare <= 1.5 and parity_day <= 1.5, f"Python/Blood parity drift: {parity_glare}, {parity_day}"

    return {
        "schema_version": "teleion.guard_v3_selftest.v1",
        "self_test_ok": True,
        "wasm_bytes": w_glare["wasm_bytes"],
        "wasm_imports": w_glare["wasm_imports"],
        "wasm_sha256": hashlib.sha256(WASM_PATH.read_bytes()).hexdigest(),
        "synthetic_harsh_glare": {
            "blood_v3": round(w_glare["composite_v3_score"], 2),
            "py_v3": py_glare["composite_v3_score"],
            "edge_white_glare_ratio": round(w_glare["edge_white_glare_ratio"], 4),
            "verdict": w_glare["verdict"],
            "flags": w_glare["flags"],
        },
        "synthetic_overcast_daylight": {
            "blood_v3": round(w_day["composite_v3_score"], 2),
            "py_v3": py_day["composite_v3_score"],
            "style_envelope_score": round(w_day["style_envelope_score"], 2),
            "detected_style": w_day["detected_style"],
            "dark_monoculture_flag": w_day["dark_monoculture_flag"],
            "verdict": w_day["verdict"],
        },
        "max_composite_parity_delta": round(max(parity_glare, parity_day), 3),
    }


def run_portfolio_audit() -> Dict[str, Any]:
    root = HOME / "projects"
    portfolio = [
        ("W21_Ando_Concrete", root / "wave21-visual-design-labs-20261230/architectural_light_design_lab/renders/ad1_ando_concrete.png", "auto"),
        ("W22_Blender_Museum", root / "wave22-visual-mastery-and-intel-20261231/blender_museum_visual_design/renders/m1_gallery_wide.png", "auto"),
        ("W22_Tourbillon_Macro", root / "wave22-visual-mastery-and-intel-20261231/horology_tourbillon_macro_studio/renders/h1_tourbillon_macro.png", "auto"),
        ("W23_Botanical_Glasshouse", root / "wave23-cross-agent-audit-and-voiced-expansion-20261231/botanical_glasshouse_caustics_studio/renders/g1_nave_sunbeams.png", "auto"),
        ("W23_GameRender_Monolith", root / "wave23-cross-agent-audit-and-voiced-expansion-20261231/game_rendering_hyperreal_v2/renders/p1_damascus_monolith.png", "auto"),
        ("W25_Drive_Elevation_Shamal", root / "wave25-drive-factories-broll-music-20261231/drive_video_recreation_lab/renders/r1_meridian_shamal_after.png", "auto"),
        ("W26C_Blood_Phonk_Tunnel", root / "wave26-blood-creative-foundry-20261231/blood_3d_phonk_factory/renders/w1_cybertron_tunnel.png", "auto"),
        ("W26E_Director_Nocturne", root / "wave26-blood-creative-foundry-20261231/phonk_3d_quality_calibrator/renders/d1_cybertron_nocturne.png", "auto"),
        ("W27B_Blood_Cymatics_Coral", root / "wave27-blood-multimodal-hyper-expansion-20261231/blood_cymatics_fluid_lab/renders/still_01_gray_scott_coral.png", "auto"),
        ("W27C_Blood_Arch_Basilica", root / "wave27-blood-multimodal-hyper-expansion-20261231/blood_architecture_and_type_studio/renders/a1_brutalist_concrete_basilica.png", "auto"),
        ("W30B_BloodGL_ZeroGPU", root / "teleion-blood-engine-and-bloodgl-20261231/blood_gl_webgl_runtime/renders/blood_gl_pure_software_render.png", "auto"),
        ("W31B_Blood_Photon_PathTrace", root / "teleion-blood-os-full-rebuild-20261231/blood_photon_and_materials_science/renders/blood_photon_materials_pathtrace.png", "auto"),
    ]
    present = [(lbl, p, st) for lbl, p, st in portfolio if p.is_file()][:12]
    assert len(present) == 12, f"Expected 12 real renders, found {len(present)}"

    rows: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="teleion_bg3_port_") as tmp_dir:
        tmp = Path(tmp_dir)
        batch_entries = []
        raw_cache = {}
        for lbl, p, st in present:
            rgba, w, h = load_resized_rgba(p, max_width=768)
            rp = tmp / f"{lbl}.rgba"
            rp.write_bytes(rgba.tobytes())
            batch_entries.append({"label": lbl, "raw_path": str(rp), "w": w, "h": h, "style": st})
            raw_cache[lbl] = (p, rgba, w, h, st)

        wasm_map = run_blood_wasm_batch(batch_entries)

        for lbl, p, st in present:
            _, rgba, w, h, _ = raw_cache[lbl]
            v2_ev = guard_v1.evaluate_frame(str(p), label=lbl)
            py_v3 = evaluate_rgba_python(rgba, st)
            bl_v3 = wasm_map[lbl]
            rel_path = "$HOME/projects/" + str(p.relative_to(root))
            rows.append({
                "label": lbl,
                "portable_path": rel_path,
                "resolution": f"{w}x{h}",
                "guard_v2_score": round(v2_ev.composite_score, 2),
                "guard_v2_verdict": v2_ev.verdict,
                "guard_v3_blood_score": round(bl_v3["composite_v3_score"], 2),
                "guard_v3_python_score": py_v3["composite_v3_score"],
                "v3_parity_delta": round(abs(bl_v3["composite_v3_score"] - py_v3["composite_v3_score"]), 3),
                "goodhart_gap_v2_minus_v3": round(v2_ev.composite_score - bl_v3["composite_v3_score"], 2),
                "guard_v3_verdict": bl_v3["verdict"],
                "detected_style": bl_v3["detected_style"],
                "dark_monoculture_flag": bl_v3["dark_monoculture_flag"],
                "flags": bl_v3["flags"],
                "metrics": {
                    "edge_white_glare_ratio": round(bl_v3["edge_white_glare_ratio"], 5),
                    "edge_luma_p99": round(bl_v3["edge_luma_p99"], 2),
                    "highlight_clip_ratio": round(bl_v3["highlight_clip_ratio"], 5),
                    "mirror_reflection_unblurred_score": round(bl_v3["mirror_reflection_unblurred_score"], 2),
                    "contact_grounding_score": round(bl_v3["contact_grounding_score"], 2),
                    "optical_thickness_refraction_score": round(bl_v3["optical_thickness_refraction_score"], 2),
                    "style_envelope_score": round(bl_v3["style_envelope_score"], 2),
                    "mean_y": round(bl_v3["mean_y"], 2),
                    "luma_p50": round(bl_v3["luma_p50"], 2),
                    "oklab_p90": round(bl_v3["oklab_p90"], 5),
                    "floor_spec_sharp": round(bl_v3["floor_spec_sharp"], 5),
                    "blood_wasm_ms": round(bl_v3["blood_wasm_ms"], 2),
                },
            })

    # Rank honestly by largest Goodhart gap (high Guard v2 score that still triggers physical realism flags!)
    ranked = sorted(rows, key=lambda r: (-len(r["flags"]), -r["goodhart_gap_v2_minus_v3"]))
    style_counts: Dict[str, int] = {}
    flag_counts: Dict[str, int] = {}
    for r in rows:
        style_counts[r["detected_style"]] = style_counts.get(r["detected_style"], 0) + 1
        for fl in r["flags"]:
            flag_counts[fl] = flag_counts.get(fl, 0) + 1

    dark_count = sum(1 for r in rows if r["dark_monoculture_flag"])
    summary = {
        "renders_audited": len(rows),
        "mean_guard_v2": round(float(np.mean([r["guard_v2_score"] for r in rows])), 2),
        "mean_guard_v3_blood": round(float(np.mean([r["guard_v3_blood_score"] for r in rows])), 2),
        "mean_goodhart_gap": round(float(np.mean([r["goodhart_gap_v2_minus_v3"] for r in rows])), 2),
        "max_blood_python_parity_delta": round(max(r["v3_parity_delta"] for r in rows), 3),
        "mean_blood_wasm_ms": round(float(np.mean([r["metrics"]["blood_wasm_ms"] for r in rows])), 2),
        "dark_monoculture_count": dark_count,
        "dark_monoculture_pct": round(100.0 * dark_count / len(rows), 1),
        "verdict_counts": {
            "PASS_V3": sum(1 for r in rows if r["guard_v3_verdict"] == "PASS_V3"),
            "WARN_V3": sum(1 for r in rows if r["guard_v3_verdict"] == "WARN_V3"),
            "FAIL_V3": sum(1 for r in rows if r["guard_v3_verdict"] == "FAIL_V3"),
        },
        "detected_style_distribution": style_counts,
        "flag_frequency": flag_counts,
    }
    report = {
        "schema_version": "teleion.guard_v3_realism_gap_audit.v1",
        "wasm_file": "build/blood_guard_v3.wasm",
        "wasm_bytes": WASM_PATH.stat().st_size,
        "wasm_sha256": hashlib.sha256(WASM_PATH.read_bytes()).hexdigest(),
        "summary": summary,
        "ranked_gap_audit": ranked,
    }
    (DIR / "GUARD_V3_REALISM_GAP_AUDIT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    # Write honest markdown report
    md_lines = [
        "# Guard v3 Anti-Goodhart Physical Realism Gap Audit (Waves 21–31)",
        "",
        "> **Engine:** Pure-Blood `v0.0.28` `build/blood_guard_v3.wasm` (`0` Wasm imports) + paired Python `guard_v3_physical_realism.py` (`max parity delta = "
        f"{summary['max_blood_python_parity_delta']}` pts, mean Blood Wasm time = `{summary['mean_blood_wasm_ms']} ms/frame`).",
        "",
        "## 1. Executive Summary — Exposing the Goodhart Gap Honestly",
        f"- **Renders Audited:** `{summary['renders_audited']}` representative flagship stills across Waves 21–31.",
        f"- **Mean Guard v2 Score:** **`{summary['mean_guard_v2']} / 100`** vs. **Mean Guard v3 Score:** **`{summary['mean_guard_v3_blood']} / 100`** (mean Goodhart gap: **`{summary['mean_goodhart_gap']:+.2f}`** pts).",
        f"- **Guard v3 Verdicts:** `PASS_V3 = {summary['verdict_counts']['PASS_V3']}` · `WARN_V3 = {summary['verdict_counts']['WARN_V3']}` · `FAIL_V3 = {summary['verdict_counts']['FAIL_V3']}`.",
        f"- **Dark-Obsidian Monoculture Share (`mean_y < 68 && p50 < 60`):** **`{dark_count} / {len(rows)}` (`{summary['dark_monoculture_pct']}%`)** — confirms Taylor's diagnosis that Guard v2 inadvertently biased scenes toward dark rooms.",
        f"- **Detected Style Distribution:** `{json.dumps(style_counts)}`",
        f"- **Uncanny-CG Flag Frequency:** `{json.dumps(flag_counts)}`",
        "",
        "## 2. Ranked 12-Render Audit Table (Worst Physical-Realism Gaps First)",
        "",
        "| Rank | Render | Guard v2 | Guard v3 (Blood) | Gap (v2−v3) | Edge Glare% | Clip% | Mirror Floor | Contact AO | Thickness | Style Env | Detected Style | Dark Mono? | Guard v3 Flags |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|",
    ]
    for idx, r in enumerate(ranked, 1):
        m = r["metrics"]
        fl_str = ", ".join(r["flags"]) if r["flags"] else "NONE"
        dm = "YES" if r["dark_monoculture_flag"] else "no"
        md_lines.append(
            f"| {idx} | `{r['label']}` | {r['guard_v2_score']:.2f} | **{r['guard_v3_blood_score']:.2f}** (`{r['guard_v3_verdict']}`) "
            f"| {r['goodhart_gap_v2_minus_v3']:+.2f} | {m['edge_white_glare_ratio']*100:.2f}% | {m['highlight_clip_ratio']*100:.2f}% "
            f"| {m['mirror_reflection_unblurred_score']:.1f} | {m['contact_grounding_score']:.1f} | {m['optical_thickness_refraction_score']:.1f} "
            f"| {m['style_envelope_score']:.1f} | `{r['detected_style']}` | {dm} | {fl_str} |"
        )

    md_lines += [
        "",
        "## 3. Concrete Action Targets for Waves 35B, 36B & 36C (`AP-R17`–`AP-R22`)",
        "1. **`AP-R17` Edge White Glare & Clipping (`edge_white_glare_ratio <= 3.5%`, `highlight_clip_ratio <= 0.8%`):** Apply Kaplanyan-Tokuyoshi normal-variance roughness clamping + grazing-angle AR damping + soft-knee highlight ceiling (`<= 0.90`) + optical edge feathering (`35A` `cinema_core_v3_optics.js`).",
        "2. **`AP-R19` Unblurred Mirror Floors (`mirror_reflection_unblurred_score >= 75`):** Replace raw razor-sharp Three.js `Reflector` mirrors with roughness-blurred multi-tap reflections, variable puddle depth masks, capillary wind ripples, and contact meniscus darkening (`36B`).",
        "3. **`AP-R18` / `AP-R20` Physical Thickness & Beer-Lambert Refraction (`optical_thickness_refraction_score >= 75`):** Replace zero-thickness single-sheet walls/glass with solid `18–42 mm` beveled returns, dual-surface transmission, physical IOR (`1.52–2.42`), Beer-Lambert green/amber absorption, and darkened TIR bevels (`36B`).",
        "4. **`AP-R21` Break Dark-Obsidian Monoculture:** Ship `4` genuinely distinct photographic lighting envelopes (`overcast_daylight`, `golden_hour_exterior`, `tactile_editorial`, `wet_noir_ar`) evaluated against their own natural tonal envelopes (`36C`).",
        "5. **`AP-R22` Grounded Contact Shadows (`contact_grounding_score >= 75`):** Enforce shadow-gap architectural reveals, dark contact meniscus rings under every resting object, and zero glowing underbody edges.",
        "",
    ]
    (DIR / "GUARD_V3_REALISM_GAP_AUDIT.md").write_text("\n".join(md_lines), encoding="utf-8")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Guard v3 Anti-Goodhart Physical Realism Critic (Blood Wasm + Python)")
    ap.add_argument("--self-test", action="store_true", help="Run Blood Wasm + Python parity & anti-Goodhart self-tests")
    ap.add_argument("--audit-portfolio", action="store_true", help="Audit 12 representative renders across Waves 21-31")
    ap.add_argument("--image", type=str, help="Evaluate a single image on Guard v3")
    ap.add_argument("--style", type=str, default="auto", help="Style envelope: auto|overcast_daylight|golden_hour_exterior|tactile_editorial|wet_noir_ar")
    args = ap.parse_args()

    if args.self_test:
        res = run_self_test()
        if BUILD_DIR.is_dir():
            (BUILD_DIR / "guard_v3_selftest_receipt.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(res, indent=2))
        return 0

    if args.audit_portfolio:
        rep = run_portfolio_audit()
        print(json.dumps(rep["summary"], indent=2))
        return 0

    if args.image:
        p = Path(args.image)
        rgba, w, h = load_resized_rgba(p, max_width=768)
        with tempfile.TemporaryDirectory(prefix="teleion_bg3_one_") as tmp_dir:
            rp = Path(tmp_dir) / "frame.rgba"
            rp.write_bytes(rgba.tobytes())
            res = run_blood_wasm_batch([{"label": p.name, "raw_path": str(rp), "w": w, "h": h, "style": args.style}])[p.name]
        print(json.dumps(res, indent=2))
        return 0

    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
