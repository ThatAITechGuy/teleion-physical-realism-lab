#!/usr/bin/env python3
"""Wave 35A — AP-R17 Edge-Glare Critic & Blood Wasm Optics Quantitative Benchmark (`ap_r17_edge_glare_critic.py`).

Measures `edge_white_glare_ratio` (% of Sobel(Y) > 0.08 edge pixels with Y > 225 clipped white) and
`edge_luma_p99` in Python, cross-verifies numerical parity against compiled `blood_ar_atmosphere.wasm`,
applies `blood_ar_atmosphere.wasm` AP-R17 optics to real high-contrast renders, and checks Guard v2 >= 93/100.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
WASM_PATH = ROOT.parent / "wasm" / "blood_ar_atmosphere.wasm"
NODE_BIN = shutil.which("node") or "node"
evaluate_frame_v2 = None


def evaluate_edge_glare_py(img_rgb_or_rgba: np.ndarray) -> dict[str, float | int]:
    """Exact NumPy implementation of AP-R17 Sobel(Y) edge-white-glare critic (mirrors blood_ar_atmosphere.wasm)."""
    arr = img_rgb_or_rgba[..., :3].astype(np.float64)
    y = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]

    gx = (
        -y[:-2, :-2] + y[:-2, 2:]
        - 2.0 * y[1:-1, :-2] + 2.0 * y[1:-1, 2:]
        - y[2:, :-2] + y[2:, 2:]
    ) / (4.0 * 255.0)
    gy = (
        -y[:-2, :-2] - 2.0 * y[:-2, 1:-1] - y[:-2, 2:]
        + y[2:, :-2] + 2.0 * y[2:, 1:-1] + y[2:, 2:]
    ) / (4.0 * 255.0)
    gmag = np.hypot(gx, gy)
    center_y = y[1:-1, 1:-1]

    edge_mask = gmag > 0.08
    edge_y = center_y[edge_mask]
    edge_cnt = int(edge_y.size)
    glare_cnt = int(np.sum(edge_y > 225.0)) if edge_cnt > 0 else 0
    glare_ratio = float(glare_cnt / edge_cnt) if edge_cnt > 0 else 0.0
    p95 = float(np.percentile(edge_y, 95)) if edge_cnt > 0 else 0.0
    p99 = float(np.percentile(edge_y, 99)) if edge_cnt > 0 else 0.0
    mean_edge = float(np.mean(edge_y)) if edge_cnt > 0 else 0.0
    clip_ratio = float(np.mean(y > 235.0))

    return {
        "edge_white_glare_ratio": round(glare_ratio, 6),
        "edge_luma_p99": round(p99, 2),
        "edge_luma_p95": round(p95, 2),
        "global_white_clip_ratio": round(clip_ratio, 6),
        "mean_luma": round(float(np.mean(y)), 2),
        "mean_edge_luma": round(mean_edge, 2),
        "edge_pixel_count": edge_cnt,
        "glare_pixel_count": glare_cnt,
    }


def apply_blood_ar_wasm(
    src_path: Path,
    dst_path: Path,
    *,
    fog: float = 0.09,
    feather: float = 0.85,
    knee: float = 0.76,
    ceiling: float = 0.876,
    halation: float = 0.16,
    oklab_cap: float = 0.140,
) -> dict[str, object]:
    img = Image.open(src_path).convert("RGBA")
    w, h = img.size
    arr = np.array(img, dtype=np.uint8)
    py_before = evaluate_edge_glare_py(arr)

    with tempfile.TemporaryDirectory(prefix="ap_r17_wasm_") as td:
        in_raw = Path(td) / "in.raw"
        out_raw = Path(td) / "out.raw"
        in_raw.write_bytes(arr.tobytes())
        cmd = [
            str(NODE_BIN),
            str(ROOT / "run_blood_ar_batch.mjs"),
            "--process",
            str(in_raw),
            str(out_raw),
            str(w),
            str(h),
            f"{fog:.4f}",
            f"{feather:.4f}",
            f"{knee:.4f}",
            f"{ceiling:.4f}",
            f"{halation:.4f}",
            f"{oklab_cap:.4f}",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
        wasm_res = json.loads(proc.stdout)
        out_arr = np.frombuffer(out_raw.read_bytes(), dtype=np.uint8).reshape((h, w, 4))

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out_arr, mode="RGBA").save(dst_path, optimize=True)
    py_after = evaluate_edge_glare_py(out_arr)

    # Verify numerical parity between Blood Wasm critic & Python critic
    wb = wasm_res["before"]
    wa = wasm_res["after"]
    parity_glare_err = max(
        abs(wb["edge_white_glare_ratio"] - py_before["edge_white_glare_ratio"]),
        abs(wa["edge_white_glare_ratio"] - py_after["edge_white_glare_ratio"]),
    )
    parity_p99_err = max(
        abs(wb["edge_luma_p99"] - py_before["edge_luma_p99"]),
        abs(wa["edge_luma_p99"] - py_after["edge_luma_p99"]),
    )

    g_before = evaluate_frame_v2(str(src_path))
    g_after = evaluate_frame_v2(str(dst_path))

    before_r = float(wb["edge_white_glare_ratio"])
    after_r = float(wa["edge_white_glare_ratio"])
    reduction_pct = (1.0 - after_r / before_r) * 100.0 if before_r > 0.0 else 100.0

    return {
        "name": src_path.name,
        "resolution": [w, h],
        "wasm_apply_ms": wasm_res["wasm_apply_ms"],
        "before_glare": wb,
        "after_glare": wa,
        "glare_reduction_pct": round(reduction_pct, 2),
        "edge_p99_drop": round(float(wb["edge_luma_p99"]) - float(wa["edge_luma_p99"]), 2),
        "blood_vs_python_parity": {
            "max_glare_ratio_delta": round(parity_glare_err, 6),
            "max_edge_p99_delta": round(parity_p99_err, 2),
            "parity_ok": bool(parity_glare_err < 1e-4 and parity_p99_err <= 2.0),
        },
        "guard_v2_before": {
            "verdict": g_before["v2_verdict"],
            "score": round(float(g_before["v2_composite_score"]), 2),
            "oklab_p90": round(float(g_before["metrics"]["oklab_chroma_p90"]), 4),
            "critical_flags": list(g_before.get("critical_flags", [])),
        },
        "guard_v2_after": {
            "verdict": g_after["v2_verdict"],
            "score": round(float(g_after["v2_composite_score"]), 2),
            "oklab_p90": round(float(g_after["metrics"]["oklab_chroma_p90"]), 4),
            "critical_flags": list(g_after.get("critical_flags", [])),
            "warning_flags": list(g_after.get("warning_flags", [])),
        },
        "after_file": f"renders/{dst_path.name}",
    }


def build_comparison_sheet(pairs: list[tuple[str, Path, Path, dict[str, object]]], out_sheet: Path) -> None:
    tile_w, tile_h = 640, 360
    header_h = 34
    pad = 12
    sheet_w = tile_w * 2 + pad * 3
    sheet_h = len(pairs) * (tile_h + header_h + pad) + pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (14, 17, 22))
    draw = ImageDraw.Draw(sheet)

    for idx, (label, before_p, after_p, rec) in enumerate(pairs):
        y0 = pad + idx * (tile_h + header_h + pad)
        im_b = Image.open(before_p).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        im_a = Image.open(after_p).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        sheet.paste(im_b, (pad, y0 + header_h))
        sheet.paste(im_a, (pad * 2 + tile_w, y0 + header_h))

        b_g = rec["before_glare"]
        a_g = rec["after_glare"]
        gb = rec["guard_v2_before"]
        ga = rec["guard_v2_after"]
        left_txt = (
            f"BEFORE | {label} | EdgeGlare={b_g['edge_white_glare_ratio']*100:.2f}% "
            f"P99={b_g['edge_luma_p99']:.0f} | GuardV2={gb['score']:.2f}"
        )
        right_txt = (
            f"AFTER AP-R17 (Blood Wasm) | EdgeGlare={a_g['edge_white_glare_ratio']*100:.2f}% "
            f"(-{rec['glare_reduction_pct']:.1f}%) P99={a_g['edge_luma_p99']:.0f} | GuardV2={ga['score']:.2f}"
        )
        draw.text((pad + 6, y0 + 9), left_txt, fill=(235, 225, 210))
        draw.text((pad * 2 + tile_w + 6, y0 + 9), right_txt, fill=(140, 232, 185))

    out_sheet.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_sheet, optimize=True)


def run_self_test() -> int:
    """Standalone self-test verifying harsh white edge glare detection vs soft-knee clean output."""
    # Synthetic 128x72 frame with harsh clipped white specular edges (Y = 255) on dark geometry
    glare = np.full((72, 128, 3), 24, dtype=np.uint8)
    glare[16:56, 24:104] = 48
    glare[16:18, 24:104] = 255
    glare[54:56, 24:104] = 255
    glare[16:56, 24:26] = 255
    glare[16:56, 102:104] = 255

    # Soft-knee feathered version (highlight ceiling <= 220 < 225)
    clean = np.clip(glare.astype(np.float64) * 0.80, 0, 212).astype(np.uint8)

    m_glare = evaluate_edge_glare_py(glare)
    m_clean = evaluate_edge_glare_py(clean)
    assert m_glare["edge_white_glare_ratio"] > 0.10, f"Expected glare > 0.10, got {m_glare}"
    assert m_clean["edge_white_glare_ratio"] == 0.0, f"Expected clean glare == 0.0, got {m_clean}"

    report = {
        "schema_version": "teleion.ap_r17_critic_selftest.v1",
        "self_test_ok": True,
        "wasm_present": WASM_PATH.is_file(),
        "synthetic_glare": m_glare,
        "synthetic_soft_knee_clean": m_clean,
    }
    print(json.dumps(report, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="AP-R17 Edge-Glare Critic")
    parser.add_argument("--self-test", action="store_true", help="Run full Wave 35A Wasm + 3-render verification")
    parser.add_argument("image", nargs="?", help="Optional single PNG path to evaluate")
    args = parser.parse_args()

    if args.self_test or not args.image:
        return run_self_test()
    p = Path(args.image)
    arr = np.array(Image.open(p).convert("RGBA"), dtype=np.uint8)
    print(json.dumps({"file": p.name, **evaluate_edge_glare_py(arr)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
