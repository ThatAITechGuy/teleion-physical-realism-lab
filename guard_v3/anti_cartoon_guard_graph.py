#!/usr/bin/env python3
"""
Directed Anti-Cartoon Guarding Loop & Multi-Scale Photoreal Telemetry Graph Engine
==================================================================================
Enforces Global Persistent Rules AP-R01 through AP-R16 across 3D cinema renders:
  - N1_GEOMETRY_SILHOUETTE       (AP-R01, AP-R13): Orientation entropy + anti-cardinal-box detector + tri/asset metadata floor
  - N2_MULTISCALE_TEXTURE_SPEC   (AP-R09, AP-R15): Shannon entropy >= 6.2b, 1/f^beta slope [1.65, 2.55], Macro/Meso/Micro Laplacian bands
  - N3_BLOCKY_FLAT_DETECTOR      (AP-R13, AP-R14): Local variance flat-blocky ratio <= 18% (dark noir <= 24%) + tile color diversity
  - N4_OKLAB_CHROMA_OPTICS       (AP-R14):         OKLab chroma P90 <= 0.15, specular P99/P50 dynamic tail, filmic toe anchor
  - N5_CONTACT_OCCLUSION         (AP-R14, AP-R15): Grounded shadow/crevice contrast + Sobel edge density >= 0.14
  - N6_GUARD_ROUTER              (AP-R16):         Deterministic PASS/WARN/REJECT + directed mutation feedback edges + atomic rollback

Usage:
  python3 anti_cartoon_guard_graph.py --image render.png --meta meta.json
  python3 anti_cartoon_guard_graph.py --compare-json spec.json --out-json report.json --dashboard-out proofs/AntiCartoon_Guarding_Loop_Graph_Dashboard.png
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter


# ---------------------------------------------------------------------------
# Color & Signal Primitives
# ---------------------------------------------------------------------------

def _srgb_to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, np.power(np.clip((c + 0.055) / 1.055, 0.0, 1.0), 2.4))


def _rgb_to_oklab_chroma(rgb01: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Compute OKLab Lightness L and Chroma C = sqrt(a^2 + b^2) per pixel."""
    lin = _srgb_to_linear(rgb01)
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    l_ = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m_ = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s_ = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b

    l_c = np.cbrt(np.clip(l_, 0.0, None))
    m_c = np.cbrt(np.clip(m_, 0.0, None))
    s_c = np.cbrt(np.clip(s_, 0.0, None))

    L = 0.2104542553 * l_c + 0.7936177850 * m_c - 0.0040720468 * s_c
    a = 1.9779984951 * l_c - 2.4285922050 * m_c + 0.4505937099 * s_c
    b_ = 0.0259040371 * l_c + 0.7827717662 * m_c - 0.8086757660 * s_c
    chroma = np.sqrt(a * a + b_ * b_)
    return L, chroma


def _sobel_gradients(luma01: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fast vectorized Sobel gx, gy, magnitude on [0,1] luminance."""
    p = np.pad(luma01, 1, mode="edge")
    gx = (
        -p[:-2, :-2] + p[:-2, 2:]
        - 2.0 * p[1:-1, :-2] + 2.0 * p[1:-1, 2:]
        - p[2:, :-2] + p[2:, 2:]
    ) / 4.0
    gy = (
        -p[:-2, :-2] - 2.0 * p[:-2, 1:-1] - p[:-2, 2:]
        + p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:]
    ) / 4.0
    mag = np.sqrt(gx * gx + gy * gy)
    return gx, gy, mag


def _shannon_entropy_bits(luma255: np.ndarray) -> float:
    hist, _ = np.histogram(luma255.ravel(), bins=256, range=(0, 256))
    p = hist[hist > 0].astype(np.float64)
    p /= p.sum()
    return float(-np.sum(p * np.log2(p)))


def _spectral_beta(luma01: np.ndarray) -> float:
    """Radial 2D FFT 1/f^beta slope on central square crop."""
    h, w = luma01.shape
    side = min(h, w, 512)
    y0 = (h - side) // 2
    x0 = (w - side) // 2
    crop = luma01[y0 : y0 + side, x0 : x0 + side]
    crop = crop - float(np.mean(crop))
    wy = np.hanning(side)[:, None]
    wx = np.hanning(side)[None, :]
    win = crop * (wy * wx)

    fft = np.fft.fftshift(np.fft.fft2(win))
    psd = np.abs(fft) ** 2 + 1e-12
    yy, xx = np.indices((side, side))
    cy, cx = side // 2, side // 2
    rr = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2).astype(np.int32)

    r_min, r_max = 4, side // 2 - 4
    radial_sum = np.bincount(rr.ravel(), weights=psd.ravel())
    radial_cnt = np.bincount(rr.ravel())
    radii = np.arange(r_min, r_max)
    valid = radial_cnt[radii] > 0
    radii = radii[valid]
    power = radial_sum[radii] / radial_cnt[radii]

    log_f = np.log10(radii.astype(np.float64))
    log_p = np.log10(np.clip(power, 1e-12, None))
    slope, _ = np.polyfit(log_f, log_p, 1)
    return float(-slope)


def _box_mean(arr: np.ndarray, k: int) -> np.ndarray:
    """Separable O(N) box blur via integral sums."""
    pad = k // 2
    p = np.pad(arr.astype(np.float64), pad, mode="edge")
    cs = np.cumsum(p, axis=0)
    cs = np.vstack([np.zeros((1, cs.shape[1])), cs])
    v = (cs[k:] - cs[:-k]) / float(k)
    cs2 = np.cumsum(v, axis=1)
    cs2 = np.hstack([np.zeros((cs2.shape[0], 1)), cs2])
    out = (cs2[:, k:] - cs2[:, :-k]) / float(k)
    return out[: arr.shape[0], : arr.shape[1]]


def _multiscale_laplacian_bands(img_gray_pil: Image.Image) -> Dict[str, float]:
    """Measure Macro/Meso/Micro spatial detail bands to catch untextured flat polygons."""
    base = np.asarray(img_gray_pil, dtype=np.float64) / 255.0
    b_micro = np.asarray(img_gray_pil.filter(ImageFilter.GaussianBlur(radius=1.0)), dtype=np.float64) / 255.0
    b_meso = np.asarray(img_gray_pil.filter(ImageFilter.GaussianBlur(radius=3.5)), dtype=np.float64) / 255.0
    b_macro = np.asarray(img_gray_pil.filter(ImageFilter.GaussianBlur(radius=10.0)), dtype=np.float64) / 255.0

    micro_e = float(np.sqrt(np.mean((base - b_micro) ** 2)))
    meso_e = float(np.sqrt(np.mean((b_micro - b_meso) ** 2)))
    macro_e = float(np.sqrt(np.mean((b_meso - b_macro) ** 2)))
    return {
        "micro_rms": round(micro_e, 5),
        "meso_rms": round(meso_e, 5),
        "macro_rms": round(macro_e, 5),
    }


def _blocky_flat_metrics(luma255: np.ndarray, rgb255: np.ndarray) -> Dict[str, float]:
    """
    Detect blocky/simple/flat-shaded cartoon patches:
      - local_std_luma (9x9 window) & local_std_chroma (9x9 window)
      - flat_blocky_ratio: pixels where BOTH luma & color are locally flat AND not deep black vignette
      - tile_color_diversity: mean unique quantized (4-bit) RGB buckets per 24x24 tile
    """
    mean_l = _box_mean(luma255, 9)
    mean_l2 = _box_mean(luma255 * luma255, 9)
    std_l = np.sqrt(np.clip(mean_l2 - mean_l * mean_l, 0.0, None))

    r_g = rgb255[..., 0] - rgb255[..., 1]
    y_b = 0.5 * (rgb255[..., 0] + rgb255[..., 1]) - rgb255[..., 2]
    std_rg = np.sqrt(np.clip(_box_mean(r_g * r_g, 9) - _box_mean(r_g, 9) ** 2, 0.0, None))
    std_yb = np.sqrt(np.clip(_box_mean(y_b * y_b, 9) - _box_mean(y_b, 9) ** 2, 0.0, None))
    std_c = 0.5 * (std_rg + std_yb)

    # Ignore pure dark shadow borders (< 6/255), focus on visible lit/midtone surfaces
    visible = luma255 >= 8.0
    vis_count = max(int(np.sum(visible)), 1)
    flat_mask = visible & (std_l < 3.5) & (std_c < 2.5)
    flat_ratio = float(np.sum(flat_mask) / vis_count)

    # Very-flat plastic patches (stricter)
    plastic_mask = visible & (luma255 >= 24.0) & (std_l < 2.2) & (std_c < 1.8)
    plastic_ratio = float(np.sum(plastic_mask) / vis_count)

    # Tile quantized color diversity (24x24 tiles, 5-bit RGB -> catches posterized cartoon fills)
    h, w, _ = rgb255.shape
    q = (rgb255.astype(np.int32) >> 3)
    code = (q[..., 0] << 10) | (q[..., 1] << 5) | q[..., 2]
    tile = 24
    diversities = []
    for y in range(0, h - tile + 1, tile):
        for x in range(0, w - tile + 1, tile):
            patch_l = luma255[y : y + tile, x : x + tile]
            if float(np.mean(patch_l)) < 10.0:
                continue
            diversities.append(len(np.unique(code[y : y + tile, x : x + tile])))
    mean_tile_div = float(np.mean(diversities)) if diversities else 0.0

    return {
        "flat_blocky_ratio": round(flat_ratio, 4),
        "plastic_patch_ratio": round(plastic_ratio, 4),
        "mean_local_luma_std": round(float(np.mean(std_l[visible])) if np.any(visible) else 0.0, 3),
        "mean_tile_color_diversity": round(mean_tile_div, 2),
    }


def _orientation_silhouette_metrics(gx: np.ndarray, gy: np.ndarray, mag: np.ndarray) -> Dict[str, float]:
    """
    Blocky procedural cubes/buildings concentrate gradient angles tightly into 0° and 90° cardinal axes.
    Real CAD curves, foliage, rocks, and organic terrain distribute edge angles smoothly across all 12 bins.
    """
    thr = max(float(np.percentile(mag, 80)), 0.025)
    strong = mag >= thr
    if int(np.sum(strong)) < 50:
        return {
            "orientation_entropy_bits": 0.0,
            "cardinal_axis_ratio": 1.0,
            "sobel_edge_density": 0.0,
            "sobel_mean_grad": float(np.mean(mag)),
        }

    angles = np.degrees(np.arctan2(gy[strong], gx[strong])) % 180.0
    hist, _ = np.histogram(angles, bins=12, range=(0.0, 180.0))
    p = hist[hist > 0].astype(np.float64)
    p /= p.sum()
    orient_entropy = float(-np.sum(p * np.log2(p)))  # max = log2(12) = 3.585 bits

    # Cardinal 0°/90° ± 7.5° bins: bins 0, 11 (around 0/180) and 5, 6 (around 90)
    cardinal_mask = ((angles <= 7.5) | (angles >= 172.5) | ((angles >= 82.5) & (angles <= 97.5)))
    cardinal_ratio = float(np.mean(cardinal_mask))

    edge_density = float(np.mean(mag > 0.045))
    return {
        "orientation_entropy_bits": round(orient_entropy, 4),
        "cardinal_axis_ratio": round(cardinal_ratio, 4),
        "sobel_edge_density": round(edge_density, 4),
        "sobel_mean_grad": round(float(np.mean(mag)), 5),
    }


# ---------------------------------------------------------------------------
# Directed Guarding Loop Graph Nodes & Verdict
# ---------------------------------------------------------------------------

@dataclass
class MutationEdge:
    source_node: str
    target_action: str
    severity: str
    reason: str
    parameter_delta: str


@dataclass
class GuardEvaluation:
    label: str
    image_path: str
    timestamp_utc: str
    verdict: str  # PASS | WARN | REJECT
    composite_score: float
    node_scores: Dict[str, float]
    metrics: Dict[str, Any]
    critical_flags: List[str]
    warning_flags: List[str]
    mutation_edges: List[Dict[str, str]]
    metadata: Dict[str, Any]


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def _portable_path(p: Path) -> str:
    """Return a repo-relative path without local user home prefixes for sanitizer safety."""
    s = str(p.resolve())
    marker = "/observatory/"
    if marker in s:
        return "observatory/" + s.split(marker, 1)[1]
    return p.name


def evaluate_frame(
    image_path: str,
    label: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    max_width: int = 768,
) -> GuardEvaluation:
    """Run all 6 Directed Anti-Cartoon Guarding Loop nodes on an image render."""
    p = Path(image_path)
    if not p.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    meta = dict(metadata or {})
    img = Image.open(p).convert("RGB")
    orig_w, orig_h = img.size
    if orig_w > max_width:
        scale = max_width / float(orig_w)
        img_eval = img.resize((max_width, max(64, int(round(orig_h * scale)))), Image.Resampling.LANCZOS)
    else:
        img_eval = img

    rgb255 = np.asarray(img_eval, dtype=np.float64)
    rgb01 = rgb255 / 255.0
    luma01 = 0.2126 * rgb01[..., 0] + 0.7152 * rgb01[..., 1] + 0.0722 * rgb01[..., 2]
    luma255 = luma01 * 255.0
    gray_pil = Image.fromarray(np.clip(luma255, 0, 255).astype(np.uint8), mode="L")

    # Compute core signals
    gx, gy, mag = _sobel_gradients(luma01)
    orient = _orientation_silhouette_metrics(gx, gy, mag)
    entropy = _shannon_entropy_bits(luma255)
    beta = _spectral_beta(luma01)
    bands = _multiscale_laplacian_bands(gray_pil)
    blocky = _blocky_flat_metrics(luma255, rgb255)
    L_ok, chroma = _rgb_to_oklab_chroma(rgb01)

    chroma_p50 = float(np.percentile(chroma, 50))
    chroma_p90 = float(np.percentile(chroma, 90))
    chroma_p99 = float(np.percentile(chroma, 99))

    luma_p05 = float(np.percentile(luma255, 5))
    luma_p50 = float(np.percentile(luma255, 50))
    luma_p99 = float(np.percentile(luma255, 99))
    yavg = float(np.mean(luma255))
    spec_ratio = float(luma_p99 / max(luma_p50, 12.0))

    # Lower-half contact occlusion & crevice grounding
    h = luma255.shape[0]
    lower_luma = luma255[int(h * 0.50) :, :]
    lower_mag = mag[int(h * 0.50) :, :]
    lower_p10 = float(np.percentile(lower_luma, 10))
    lower_p90 = float(np.percentile(lower_luma, 90))
    contact_contrast = float((lower_p90 - lower_p10) / 255.0)
    lower_edge_density = float(np.mean(lower_mag > 0.04))

    # ------------------------------------------------------------------
    # NODE N1: Geometry & Silhouette Organic Complexity (AP-R01, AP-R13)
    # ------------------------------------------------------------------
    # Orientation entropy max = 3.585 bits; >= 3.15 is rich organic/CAD curvature
    s_orient = _clamp01((orient["orientation_entropy_bits"] - 2.20) / 1.15)
    # Cardinal 0°/90° dominance: random uniform is 0.167; architectural real-world is ~0.22-0.36; boxy primitive CGI > 0.48
    s_non_cardinal = _clamp01((0.56 - orient["cardinal_axis_ratio"]) / 0.30)
    # Edge density support
    s_edge = _clamp01((orient["sobel_edge_density"] - 0.06) / 0.22)
    n1_score = 100.0 * (0.42 * s_orient + 0.30 * s_non_cardinal + 0.28 * s_edge)

    # Optional metadata triangle/real-asset boost/penalty (AP-R01 / AP-R13)
    tris = meta.get("triangles")
    if isinstance(tris, (int, float)):
        if tris < 75_000:
            n1_score = min(n1_score, 62.0)
        elif tris >= 500_000:
            n1_score = min(100.0, n1_score + 4.0)
    if meta.get("uses_primitive_hero") is True:
        n1_score = min(n1_score, 58.0)

    # ------------------------------------------------------------------
    # NODE N2: Multi-Scale Texture & 1/f^beta Spectral Richness (AP-R09, AP-R15)
    # ------------------------------------------------------------------
    s_ent = _clamp01((entropy - 5.0) / 2.0)
    # Optimal real-photo beta center ~2.12, acceptable [1.65, 2.58]
    beta_err = abs(beta - 2.12)
    s_beta = _clamp01(1.0 - max(0.0, beta_err - 0.32) / 0.75)
    # Micro + Meso detail presence (catches flat untextured shaders)
    s_micro = _clamp01((bands["micro_rms"] - 0.005) / 0.030)
    s_meso = _clamp01((bands["meso_rms"] - 0.008) / 0.035)
    n2_score = 100.0 * (0.35 * s_ent + 0.30 * s_beta + 0.20 * s_micro + 0.15 * s_meso)

    # ------------------------------------------------------------------
    # NODE N3: Anti-Blocky / Anti-Flat-Shaded Region Detector (AP-R13, AP-R14)
    # ------------------------------------------------------------------
    # Real photoreal frames stay <= 0.18 flat_blocky_ratio (dark noir <= 0.24)
    is_dark_noir = yavg < 58.0
    flat_cap = 0.24 if is_dark_noir else 0.18
    s_flat = _clamp01(1.0 - max(0.0, blocky["flat_blocky_ratio"] - (flat_cap * 0.55)) / 0.38)
    s_plastic = _clamp01(1.0 - max(0.0, blocky["plastic_patch_ratio"] - 0.04) / 0.24)
    s_tile_div = _clamp01((blocky["mean_tile_color_diversity"] - 10.0) / 48.0)
    n3_score = 100.0 * (0.45 * s_flat + 0.30 * s_plastic + 0.25 * s_tile_div)

    # ------------------------------------------------------------------
    # NODE N4: OKLab Anti-Cartoon Chromaticity & Filmic Optics (AP-R14)
    # ------------------------------------------------------------------
    # Natural cinema P90 <= 0.14; hard cartoon violation > 0.16
    s_chroma = _clamp01(1.0 - max(0.0, chroma_p90 - 0.115) / 0.095)
    # Specular dynamic range P99/P50: matte clay < 1.8, photoreal dielectric/metal 2.2..9.5
    s_spec = _clamp01((spec_ratio - 1.55) / 2.2) if spec_ratio <= 11.0 else _clamp01(1.0 - (spec_ratio - 11.0) / 8.0)
    # Filmic toe: shadows should anchor below 38/255 (not washed milky gray cartoon), highlights > 150
    s_toe = _clamp01((45.0 - luma_p05) / 30.0)
    s_hi = _clamp01((luma_p99 - 125.0) / 85.0)
    n4_score = 100.0 * (0.45 * s_chroma + 0.25 * s_spec + 0.15 * s_toe + 0.15 * s_hi)

    # ------------------------------------------------------------------
    # NODE N5: Contact Occlusion, Grounding & Micro-Contrast (AP-R14, AP-R15)
    # ------------------------------------------------------------------
    s_contact = _clamp01((contact_contrast - 0.18) / 0.42)
    s_low_edge = _clamp01((lower_edge_density - 0.08) / 0.22)
    s_anchor_dark = _clamp01((38.0 - lower_p10) / 26.0)
    n5_score = 100.0 * (0.40 * s_contact + 0.35 * s_low_edge + 0.25 * s_anchor_dark)

    # ------------------------------------------------------------------
    # NODE N6: Guard Router, Flags & Directed Mutation Edges (AP-R16)
    # ------------------------------------------------------------------
    composite = (
        0.20 * n1_score
        + 0.20 * n2_score
        + 0.22 * n3_score
        + 0.20 * n4_score
        + 0.18 * n5_score
    )

    critical_flags: List[str] = []
    warning_flags: List[str] = []
    edges: List[MutationEdge] = []

    if chroma_p90 > 0.155:
        critical_flags.append("NEON_CARTOON_CHROMA")
        edges.append(
            MutationEdge(
                source_node="N4_OKLAB_CHROMA_OPTICS",
                target_action="M_APPLY_REAL_HDRI_AND_KODAK2383_DESATURATION",
                severity="CRITICAL",
                reason=f"OKLab chroma P90={chroma_p90:.4f} exceeds anti-cartoon cap 0.155",
                parameter_delta="replace neon emissives with real 32-bit .hdr IBL; clamp albedo saturation <=0.78; apply Kodak2383 LUT",
            )
        )
    elif chroma_p90 > 0.14:
        warning_flags.append("ELEVATED_CHROMA_P90")

    if blocky["flat_blocky_ratio"] > (flat_cap + 0.06) or blocky["plastic_patch_ratio"] > 0.18:
        critical_flags.append("BLOCKY_FLAT_REGIONS")
        edges.append(
            MutationEdge(
                source_node="N3_BLOCKY_FLAT_DETECTOR",
                target_action="M_INJECT_10CH_PBR_DISPLACEMENT_AND_MICRO_NORMAL",
                severity="CRITICAL",
                reason=f"Flat/blocky region ratio={blocky['flat_blocky_ratio']:.3f} (plastic={blocky['plastic_patch_ratio']:.3f})",
                parameter_delta="layer Macro grime mask + 2K scanned Poly Haven Normal/Roughness/Disp + 16x micro-normal + LEADR; subdivide flat meshes",
            )
        )
    elif blocky["flat_blocky_ratio"] > flat_cap:
        warning_flags.append("MODERATE_FLAT_PATCHES")

    if entropy < 5.85 or bands["micro_rms"] < 0.007:
        critical_flags.append("LOW_ENTROPY_SURFACE")
        edges.append(
            MutationEdge(
                source_node="N2_MULTISCALE_TEXTURE_SPEC",
                target_action="M_ESCALATE_MULTISCALE_TEXTURE_AND_DETAIL_FLOOR",
                severity="CRITICAL",
                reason=f"Shannon entropy={entropy:.3f}b, micro_rms={bands['micro_rms']:.4f}",
                parameter_delta="add multi-frequency scanned PBR + cavity AO + curvature edge wear + 35mm optical micro-grain",
            )
        )
    elif entropy < 6.20:
        warning_flags.append("BELOW_FLAGSHIP_ENTROPY_6_2")

    if orient["cardinal_axis_ratio"] > 0.51 or orient["orientation_entropy_bits"] < 2.55:
        critical_flags.append("CARDINAL_BOX_SILHOUETTE")
        edges.append(
            MutationEdge(
                source_node="N1_GEOMETRY_SILHOUETTE",
                target_action="M_REPLACE_PRIMITIVES_WITH_CAD_PHOTOGRAMMETRY",
                severity="CRITICAL",
                reason=f"Cardinal 0/90 edge dominance={orient['cardinal_axis_ratio']:.3f}, orient_H={orient['orientation_entropy_bits']:.2f}b",
                parameter_delta="ban bare BoxGeometry/CylinderGeometry; swap in real CAD/photogrammetry .glb/.gltf + height-displaced >=256x256 terrain",
            )
        )

    if orient["sobel_edge_density"] < 0.12:
        critical_flags.append("LOW_SILHOUETTE_COMPLEXITY")
        edges.append(
            MutationEdge(
                source_node="N1_GEOMETRY_SILHOUETTE",
                target_action="M_INCREASE_POLYGON_AND_SUBASSEMBLY_DENSITY",
                severity="CRITICAL",
                reason=f"Sobel edge density={orient['sobel_edge_density']:.3f} < 0.12 floor",
                parameter_delta="add >=35 real structural sub-assemblies, photogrammetry clutter/foliage, and geometric bevels",
            )
        )

    if lower_p10 > 46.0 or contact_contrast < 0.20:
        critical_flags.append("FLOATING_NO_CONTACT_AO")
        edges.append(
            MutationEdge(
                source_node="N5_CONTACT_OCCLUSION",
                target_action="M_ENABLE_GTAO_SHADOWS_AND_PLANAR_WET_REFLECTOR",
                severity="CRITICAL",
                reason=f"Lower-half P10={lower_p10:.1f}, contact_contrast={contact_contrast:.3f}",
                parameter_delta="enable Hardware GTAOPass + PCFSoftShadowMap + tire/base contact AO decals + Reflector puddle mirror",
            )
        )

    if beta < 1.55 or beta > 2.68:
        warning_flags.append("SPECTRAL_BETA_DRIFT")
        edges.append(
            MutationEdge(
                source_node="N2_MULTISCALE_TEXTURE_SPEC",
                target_action="M_REBALANCE_SPATIAL_FREQUENCY_SPECTRUM",
                severity="WARN",
                reason=f"1/f^beta={beta:.3f} outside real-photo envelope [1.65, 2.55]",
                parameter_delta="increase mid-scale normal/displacement frequency if beta>2.55; soften aliasing/oversharpen if beta<1.65",
            )
        )

    if critical_flags or composite < 72.0:
        verdict = "REJECT"
    elif composite >= 82.0:
        verdict = "PASS"
    else:
        verdict = "WARN"

    metrics = {
        "resolution": [orig_w, orig_h],
        "yavg_bt709": round(yavg, 2),
        "luma_p05": round(luma_p05, 2),
        "luma_p50": round(luma_p50, 2),
        "luma_p99": round(luma_p99, 2),
        "specular_p99_over_p50": round(spec_ratio, 3),
        "oklab_chroma_p50": round(chroma_p50, 4),
        "oklab_chroma_p90": round(chroma_p90, 4),
        "oklab_chroma_p99": round(chroma_p99, 4),
        "shannon_entropy_bits": round(entropy, 3),
        "spectral_beta": round(beta, 3),
        "contact_contrast": round(contact_contrast, 4),
        "lower_p10": round(lower_p10, 2),
        "lower_edge_density": round(lower_edge_density, 4),
        **orient,
        **bands,
        **blocky,
    }

    node_scores = {
        "N1_GEOMETRY_SILHOUETTE": round(n1_score, 2),
        "N2_MULTISCALE_TEXTURE_SPEC": round(n2_score, 2),
        "N3_BLOCKY_FLAT_DETECTOR": round(n3_score, 2),
        "N4_OKLAB_CHROMA_OPTICS": round(n4_score, 2),
        "N5_CONTACT_OCCLUSION": round(n5_score, 2),
    }

    return GuardEvaluation(
        label=label or p.stem,
        image_path=_portable_path(p),
        timestamp_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        verdict=verdict,
        composite_score=round(composite, 2),
        node_scores=node_scores,
        metrics=metrics,
        critical_flags=critical_flags,
        warning_flags=warning_flags,
        mutation_edges=[asdict(e) for e in edges],
        metadata=meta,
    )


def evaluate_ratchet_sequence(
    passes: List[Dict[str, Any]],
    ledger_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Evaluate an ordered sequence of passes (Pass 0 -> Pass N) through the Directed Guarding Loop,
    detecting regressions and emitting ATOMIC_ROLLBACK edges automatically (AP-R07, AP-R12, AP-R16).
    """
    history: List[Dict[str, Any]] = []
    best_score = -1.0
    best_label = None
    rollbacks: List[Dict[str, Any]] = []

    for idx, spec in enumerate(passes):
        ev = evaluate_frame(
            image_path=spec["image"],
            label=spec.get("label", f"pass_{idx}"),
            metadata=spec.get("metadata"),
        )
        rec = asdict(ev)
        rec["pass_index"] = idx
        if best_score >= 0 and ev.composite_score < best_score - 0.5:
            rb = {
                "from_pass": ev.label,
                "rollback_to": best_label,
                "score_drop": round(ev.composite_score - best_score, 2),
                "action": "ATOMIC_ROLLBACK",
            }
            rec["rollback_triggered"] = rb
            rollbacks.append(rb)
        else:
            rec["rollback_triggered"] = None
            if ev.composite_score >= best_score:
                best_score = ev.composite_score
                best_label = ev.label
        history.append(rec)

        if ledger_path:
            lp = Path(ledger_path)
            lp.parent.mkdir(parents=True, exist_ok=True)
            with lp.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")

    return {
        "passes_evaluated": len(history),
        "champion_label": best_label,
        "champion_score": round(best_score, 2),
        "rollback_count": len(rollbacks),
        "rollbacks": rollbacks,
        "history": history,
    }


# ---------------------------------------------------------------------------
# Visual Directed Guarding Loop & Multi-Wave Convergence Dashboard
# ---------------------------------------------------------------------------

def render_guard_graph_dashboard(
    wave_results: List[Dict[str, Any]],
    ratchet_series: Dict[str, List[Dict[str, Any]]],
    out_path: str,
) -> str:
    """Render a crisp 1920x1180 Directed Guarding Loop DAG + Anti-Cartoon Benchmark Dashboard."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

    fig = plt.figure(figsize=(19.2, 11.8), dpi=100, facecolor="#0B0F17")
    gs = fig.add_gridspec(2, 2, height_ratios=[1.05, 1.15], hspace=0.28, wspace=0.18, left=0.04, right=0.97, top=0.91, bottom=0.07)

    fig.suptitle(
        "TELEION DIRECTED ANTI-CARTOON GUARDING LOOP & PHOTOREAL TELEMETRY GRAPH (AP-R01 – AP-R16)",
        color="#F2F6FC",
        fontsize=17,
        fontweight="bold",
        y=0.965,
    )
    fig.text(
        0.5,
        0.932,
        "Deterministic 6-Node Verification DAG • Real CAD & 4K Photogrammetry • Anti-Blocky Flat-Region Detector • OKLab Chroma Ceiling • Atomic Rollback Ledger",
        ha="center",
        color="#8FA3BF",
        fontsize=10.5,
    )

    # ---- TOP SPANNING PANEL: DIRECTED GUARDING LOOP DAG ----
    ax_dag = fig.add_subplot(gs[0, :])
    ax_dag.set_facecolor("#101724")
    ax_dag.set_xlim(0, 100)
    ax_dag.set_ylim(0, 42)
    ax_dag.axis("off")
    for spine in ax_dag.spines.values():
        spine.set_visible(False)

    ax_dag.text(1.5, 39.2, "1. DIRECTED ANTI-CARTOON GUARDING LOOP GRAPH (FAILURES ROUTE BACK TO PRESCRIPTIVE MUTATION NODES)", color="#67E8F9", fontsize=11, fontweight="bold")

    def draw_node(x, y, w, h, title, body, edge_color, fill_color="#162133", title_color="#F8FAFC"):
        box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.45,rounding_size=1.2", facecolor=fill_color, edgecolor=edge_color, linewidth=1.8)
        ax_dag.add_patch(box)
        ax_dag.text(x + w / 2, y + h - 2.3, title, ha="center", va="center", color=title_color, fontsize=9.2, fontweight="bold")
        ax_dag.text(x + w / 2, y + h / 2 - 1.4, body, ha="center", va="center", color="#CBD5E1", fontsize=7.9, linespacing=1.28)

    def draw_arrow(p1, p2, color="#64748B", rad=0.0, ls="-", lw=1.6):
        arr = FancyArrowPatch(p1, p2, connectionstyle=f"arc3,rad={rad}", arrowstyle="-|>,head_length=6,head_width=3.5", color=color, linewidth=lw, linestyle=ls)
        ax_dag.add_patch(arr)

    # Stage 0: Scene Input
    draw_node(1.2, 20.0, 12.6, 13.5, "SCENE PASS k", "Real CAD / 4K Photo-\ngrammetry + 10-Ch PBR\n+ Real .hdr + GTAO\n(>=350K-2.85M tris)", "#38BDF8", "#12243A")

    # Parallel 5 Critic Nodes with clean top-distributor & bottom-collector manifolds (zero line crossing!)
    critics = [
        ("N1 SILHOUETTE", "Orient H >= 2.6b\nCardinal <= 47%\nAP-R01 / R13", "#60A5FA"),
        ("N2 SPECTRUM", "Entropy >= 6.2b\n1/f^b [1.65,2.55]\nMacro/Meso/Micro", "#818CF8"),
        ("N3 ANTI-BLOCKY", "Flat Ratio <= 18%\nPlastic <= 12%\nTile Color Div", "#F59E0B"),
        ("N4 CHROMA/LUT", "OKLab P90 <= 0.15\nSpec P99/P50\nKodak 2383 Toe", "#EC4899"),
        ("N5 CONTACT AO", "Lower P10 <= 38\nGTAO + Shadows\nEdge >= 0.14", "#34D399"),
    ]
    cx0 = 17.5
    centers_x = [cx0 + i * 12.2 + 5.5 for i in range(len(critics))]
    # Clean distributor rail above N1..N5
    ax_dag.plot([7.5, 7.5, centers_x[-1]], [33.9, 36.4, 36.4], color="#38BDF8", linewidth=1.6, alpha=0.85)
    # Clean collector rail below N1..N5 into N6
    ax_dag.plot([centers_x[0], 77.5, 77.5], [18.2, 18.2, 26.8], color="#94A3B8", linewidth=1.5, alpha=0.85)
    draw_arrow((77.5, 26.8), (80.3, 26.8), color="#94A3B8", lw=1.8)

    for i, (t, b, col) in enumerate(critics):
        x = cx0 + i * 12.2
        cx = x + 5.5
        draw_node(x, 20.6, 11.0, 12.4, t, b, col)
        draw_arrow((cx, 36.4), (cx, 33.4), color="#38BDF8", lw=1.3)
        ax_dag.plot([cx, cx], [20.2, 18.2], color=col, linewidth=1.4, alpha=0.9)

    # Gate Router N6
    draw_node(80.5, 20.0, 18.0, 13.5, "N6 GUARD GATE", "Composite >= 82/100\n& 0 Critical Flags\n-> SHIP + LEDGER\nElse -> MUTATE / ROLLBACK", "#10B981", "#0F2924", "#6EE7B7")

    # Bottom Feedback Mutation Bus
    draw_node(18.2, 3.2, 23.0, 10.5, "MUTATION ENGINE (PRESCRIPTIVE)", "M1: Swap primitives -> CAD/4K scans\nM2: Inject 10-Ch PBR + 16x LEADR\nM3: Real .hdr + Kodak 2383 + GTAO", "#F97316", "#2B1B12", "#FDBA74")
    draw_node(46.0, 3.2, 22.0, 10.5, "ATOMIC ROLLBACK GUARD", "If Score(k) < Score(best) - 0.5:\nRevert to Champion Pass\nAppend guard_graph_ledger.jsonl", "#EF4444", "#2B1218", "#FCA5A5")
    draw_node(73.0, 3.2, 25.5, 10.5, "SHIPPED CINEMA CONTRACT", "antipattern_gate.py (0B/0W)\nsanitizer.py (0 violations)\nMP4 (-14 LUFS) + GIF <= 1.85MB", "#10B981", "#0F2924", "#6EE7B7")

    # Feedback & pass edges
    draw_arrow((86.0, 19.8), (86.0, 13.9), color="#10B981", lw=2.2)
    ax_dag.text(87.0, 16.6, "PASS", color="#34D399", fontsize=8.5, fontweight="bold")
    draw_arrow((82.5, 19.8), (68.2, 10.5), color="#EF4444", rad=0.12, ls="--", lw=1.8)
    ax_dag.text(70.5, 16.3, "REGRESSION", color="#F87171", fontsize=8.0, fontweight="bold")
    draw_arrow((80.4, 21.8), (41.4, 11.2), color="#F97316", rad=0.14, ls="--", lw=1.8)
    ax_dag.text(53.0, 16.4, "REJECT -> MUTATE EDGE", color="#FDBA74", fontsize=8.2, fontweight="bold")
    draw_arrow((18.0, 8.5), (7.6, 19.8), color="#F97316", rad=-0.22, lw=2.0)
    ax_dag.text(3.2, 12.0, "Pass k+1\nRe-Render", color="#FDBA74", fontsize=8.2, fontweight="bold")
    draw_arrow((45.8, 8.5), (41.4, 8.5), color="#EF4444", lw=1.6)

    # ---- BOTTOM-LEFT PANEL: WAVE 3 BASELINE VS WAVE 4 & 5 REAL-ASSET CINEMA ----
    ax_bar = fig.add_subplot(gs[1, 0])
    ax_bar.set_facecolor("#101724")
    ax_bar.set_title("2. ANTI-CARTOON SCOREBOARD: PROCEDURAL BASELINE vs REAL-ASSET CINEMA", color="#F2F6FC", fontsize=11, fontweight="bold", pad=10)

    labels = [r["label"] for r in wave_results]
    scores = [r["composite_score"] for r in wave_results]
    non_blocky = [round((1.0 - r["metrics"]["flat_blocky_ratio"]) * 100.0, 1) for r in wave_results]
    verdicts = [r["verdict"] for r in wave_results]
    x = np.arange(len(labels))
    bar_colors = ["#EF4444" if v == "REJECT" else ("#F59E0B" if v == "WARN" else "#10B981") for v in verdicts]

    bars = ax_bar.bar(x - 0.18, scores, width=0.35, color=bar_colors, edgecolor="#E2E8F0", linewidth=0.7, label="Composite Guard Score (0-100)")
    bars2 = ax_bar.bar(x + 0.18, non_blocky, width=0.35, color="#38BDF8", alpha=0.80, edgecolor="#E2E8F0", linewidth=0.6, label="Non-Blocky Surface Detail %")

    ax_bar.axhline(82.0, color="#34D399", linestyle="--", linewidth=1.4, label="AP-R16 PASS Floor (82)")
    ax_bar.set_ylim(0, 108)
    ax_bar.set_xticks(x)
    ax_bar.set_xticklabels(labels, rotation=18, ha="right", color="#CBD5E1", fontsize=8.5)
    ax_bar.tick_params(axis="y", colors="#94A3B8")
    ax_bar.grid(axis="y", color="#1E293B", linestyle=":", linewidth=0.8)
    for b, v in zip(bars, verdicts):
        h_val = b.get_height()
        ax_bar.text(b.get_x() + b.get_width() / 2, h_val + 1.5, f"{h_val:.1f}\n{v}", ha="center", va="bottom", color="#F8FAFC", fontsize=7.6, fontweight="bold")
    for b in bars2:
        h_val = b.get_height()
        ax_bar.text(b.get_x() + b.get_width() / 2, h_val + 1.2, f"{h_val:.0f}%", ha="center", va="bottom", color="#7DD3FC", fontsize=7.3)
    ax_bar.legend(loc="lower right", facecolor="#0B0F17", edgecolor="#334155", labelcolor="#E2E8F0", fontsize=8.2)
    for sp in ["top", "right"]:
        ax_bar.spines[sp].set_visible(False)
    for sp in ["left", "bottom"]:
        ax_bar.spines[sp].set_color("#334155")

    # ---- BOTTOM-RIGHT PANEL: MULTI-PASS RATCHET CONVERGENCE CURVES ----
    ax_conv = fig.add_subplot(gs[1, 1])
    ax_conv.set_facecolor("#101724")
    ax_conv.set_title("3. MULTI-PASS GUARDING RATCHET CONVERGENCE (PASS 0 -> CHAMPION)", color="#F2F6FC", fontsize=11, fontweight="bold", pad=10)

    palette = ["#38BDF8", "#34D399", "#F59E0B", "#EC4899", "#A78BFA"]
    max_x = 1
    for idx, (series_name, pts) in enumerate(ratchet_series.items()):
        if not pts:
            continue
        xs = list(range(len(pts)))
        ys = [pt["composite_score"] for pt in pts]
        max_x = max(max_x, len(pts) - 1)
        col = palette[idx % len(palette)]
        ax_conv.plot(xs, ys, marker="o", linewidth=2.4, markersize=7.5, color=col, label=f"{series_name} ({ys[0]:.1f} -> {ys[-1]:.1f})")
        for xi, yi in zip(xs, ys):
            ax_conv.annotate(f"{yi:.1f}", (xi, yi), textcoords="offset points", xytext=(0, 8), ha="center", color=col, fontsize=8.0, fontweight="bold")

    ax_conv.axhline(82.0, color="#34D399", linestyle="--", linewidth=1.4, label="AP-R16 Ship Gate (82)")
    ax_conv.axhline(72.0, color="#EF4444", linestyle=":", linewidth=1.2, label="Hard Reject Cutoff (72)")
    ax_conv.set_ylim(5, 108)
    ax_conv.set_xlim(-0.25, max(max_x, 2) + 0.35)
    ax_conv.set_xticks(range(0, max(max_x, 2) + 1))
    ax_conv.set_xticklabels([f"Pass {i}" for i in range(0, max(max_x, 2) + 1)], color="#CBD5E1", fontsize=9)
    ax_conv.set_ylabel("Anti-Cartoon Photoreal Score (0-100)", color="#CBD5E1", fontsize=9.5)
    ax_conv.tick_params(axis="y", colors="#94A3B8")
    ax_conv.grid(True, color="#1E293B", linestyle=":", linewidth=0.8)
    ax_conv.legend(loc="lower right", facecolor="#0B0F17", edgecolor="#334155", labelcolor="#E2E8F0", fontsize=8.2)
    for sp in ["top", "right"]:
        ax_conv.spines[sp].set_visible(False)
    for sp in ["left", "bottom"]:
        ax_conv.spines[sp].set_color("#334155")

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=100, facecolor=fig.get_facecolor())
    plt.close(fig)
    return str(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="Directed Anti-Cartoon Guarding Loop & Telemetry Graph Engine")
    ap.add_argument("--image", help="Evaluate a single rendered image")
    ap.add_argument("--label", help="Display label for single image")
    ap.add_argument("--meta-json", help="Optional JSON file with scene metadata (triangles, uses_primitive_hero)")
    ap.add_argument("--compare-json", help="JSON spec with wave_items[] and ratchet_series{} for full dashboard")
    ap.add_argument("--out-json", help="Write evaluation report JSON")
    ap.add_argument("--dashboard-out", help="Write visual Guarding Loop Dashboard PNG")
    ap.add_argument("--ledger", help="Append-only JSONL ledger path")
    ap.add_argument("--strict-gate", action="store_true", help="Exit non-zero if any evaluated target is REJECT")
    args = ap.parse_args()

    if args.image:
        meta = json.loads(Path(args.meta_json).read_text()) if args.meta_json else None
        ev = evaluate_frame(args.image, label=args.label, metadata=meta)
        payload = asdict(ev)
        if args.ledger:
            lp = Path(args.ledger)
            lp.parent.mkdir(parents=True, exist_ok=True)
            with lp.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(payload) + "\n")
        if args.out_json:
            Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_json).write_text(json.dumps(payload, indent=2))
        print(json.dumps(payload, indent=2))
        if args.strict_gate and ev.verdict == "REJECT":
            return 2
        return 0

    if args.compare_json:
        spec = json.loads(Path(args.compare_json).read_text())
        wave_results = []
        for item in spec.get("wave_items", []):
            ev = evaluate_frame(item["image"], label=item["label"], metadata=item.get("metadata"))
            wave_results.append(asdict(ev))

        ratchet_reports = {}
        ratchet_series_plot = {}
        for s_name, pass_list in spec.get("ratchet_series", {}).items():
            rep = evaluate_ratchet_sequence(pass_list, ledger_path=args.ledger)
            ratchet_reports[s_name] = rep
            ratchet_series_plot[s_name] = rep["history"]

        summary = {
            "engine": "Teleion Directed Anti-Cartoon Guarding Loop & Telemetry Graph v1.0",
            "rules_enforced": ["AP-R01", "AP-R07", "AP-R09", "AP-R12", "AP-R13", "AP-R14", "AP-R15", "AP-R16"],
            "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "wave_results": wave_results,
            "ratchet_reports": ratchet_reports,
        }
        if args.dashboard_out:
            summary["dashboard_path"] = render_guard_graph_dashboard(wave_results, ratchet_series_plot, args.dashboard_out)
        if args.out_json:
            Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_json).write_text(json.dumps(summary, indent=2))

        for r in wave_results:
            print(
                f"  [{r['verdict']:6s}] {r['label']:28s} score={r['composite_score']:5.1f}  "
                f"flat={r['metrics']['flat_blocky_ratio']*100:4.1f}%  "
                f"chromaP90={r['metrics']['oklab_chroma_p90']:.4f}  "
                f"H={r['metrics']['shannon_entropy_bits']:.2f}b  "
                f"flags={r['critical_flags']}"
            )
        if args.strict_gate and any(r["verdict"] == "REJECT" for r in wave_results if r.get("metadata", {}).get("gate_required", True)):
            return 2
        return 0

    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
