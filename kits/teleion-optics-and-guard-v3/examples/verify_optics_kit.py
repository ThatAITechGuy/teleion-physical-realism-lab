#!/usr/bin/env python3
"""
Standalone Verification Harness (`examples/verify_optics_kit.py`)
=================================================================
Verifies the complete `teleion-optics-and-guard-v3` kit with strictly relative paths
on any developer workstation:
  1. Pure-Python WebAssembly binary parser confirming `\x00asm` magic & 0 imports on all 3 Blood `.wasm` modules.
  2. C11 ABI header (`wasm/*.h`) and `.blood` source package presence.
  3. Node.js syntax check on `optics/cinema_core_v3_optics.js` & `optics/optical_thickness_math.js` (plus math self-test).
  4. Python `AP-R17` Edge-Glare Critic & `Guard v3` Physical Realism Critic checks on synthetic glare vs. daylight frames.
  5. Strict zero local home-path leak verification across every text file in the repository.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
WASM_FILES = [
    "wasm/blood_ar_atmosphere.wasm",
    "wasm/blood_optics_v2.wasm",
    "wasm/blood_guard_v3.wasm",
]
HEADER_FILES = [
    "wasm/blood_ar_atmosphere.h",
    "wasm/blood_optics_v2.h",
    "wasm/blood_guard_v3.h",
]


def read_uleb128(data: bytes, offset: int) -> tuple[int, int]:
    val = 0
    shift = 0
    while True:
        b = data[offset]
        offset += 1
        val |= (b & 0x7F) << shift
        if (b & 0x80) == 0:
            return val, offset
        shift += 7


def inspect_wasm_binary(path: Path) -> dict:
    raw = path.read_bytes()
    assert raw[:8] == b"\x00asm\x01\x00\x00\x00", f"Invalid Wasm header in {path.name}"
    pos = 8
    import_count = 0
    export_names: list[str] = []
    while pos < len(raw):
        sec_id = raw[pos]
        pos += 1
        sec_len, pos = read_uleb128(raw, pos)
        sec_end = pos + sec_len
        if sec_id == 2:
            import_count, _ = read_uleb128(raw, pos)
        elif sec_id == 7:
            cnt, cur = read_uleb128(raw, pos)
            for _ in range(cnt):
                nlen, cur = read_uleb128(raw, cur)
                name = raw[cur : cur + nlen].decode("utf-8", errors="replace")
                cur += nlen
                _kind = raw[cur]
                cur += 1
                _idx, cur = read_uleb128(raw, cur)
                export_names.append(name)
        pos = sec_end
    return {
        "file": path.relative_to(REPO_ROOT).as_posix(),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "import_count": import_count,
        "export_count": len(export_names),
        "domain_exports": [e for e in export_names if e.startswith(("baa_", "bov2_", "bg3_"))],
    }


def run_self_test() -> dict:
    # 1. Verify all 3 compiled zero-import Blood v0.0.28 Wasm binaries + C11 headers
    wasm_reports = []
    for rel in WASM_FILES:
        p = REPO_ROOT / rel
        assert p.is_file(), f"Missing {rel}"
        info = inspect_wasm_binary(p)
        assert info["import_count"] == 0, f"Expected 0 Wasm imports in {rel}, got {info['import_count']}"
        assert len(info["domain_exports"]) >= 2, f"Expected >=2 domain exports in {rel}"
        wasm_reports.append(info)

    for rel in HEADER_FILES:
        p = REPO_ROOT / rel
        assert p.is_file() and "extern " in p.read_text(encoding="utf-8"), f"Invalid header {rel}"

    # 2. Verify JS syntax + optical_thickness_math.js unit tests (if Node is available)
    node_bin = shutil.which("node")
    js_checked = False
    thickness_math_ok = False
    if node_bin:
        subprocess.run([node_bin, "--check", str(REPO_ROOT / "optics" / "cinema_core_v3_optics.js")], check=True)
        subprocess.run([node_bin, "--check", str(REPO_ROOT / "optics" / "optical_thickness_math.js")], check=True)
        js_checked = True
        proc = subprocess.run(
            [node_bin, str(REPO_ROOT / "optics" / "optical_thickness_math.js"), "--self-test"],
            capture_output=True,
            text=True,
            check=True,
        )
        thickness_math_ok = proc.returncode == 0

    # 3. Verify Python AP-R17 Edge-Glare Critic
    sys.path.insert(0, str(REPO_ROOT / "optics"))
    import ap_r17_edge_glare_critic as ap17  # noqa: E402

    glare_img = np.full((72, 128, 3), 24, dtype=np.uint8)
    glare_img[16:56, 24:104] = 48
    glare_img[16:18, 24:104] = 255
    glare_img[54:56, 24:104] = 255
    glare_res = ap17.evaluate_edge_glare_py(glare_img)
    clean_res = ap17.evaluate_edge_glare_py(np.clip(glare_img * 0.78, 0, 210).astype(np.uint8))
    assert glare_res["edge_white_glare_ratio"] > 0.10
    assert clean_res["edge_white_glare_ratio"] == 0.0

    # 4. Verify Python Guard v3 Physical Realism Critic (Anti-Goodhart synthetic test)
    sys.path.insert(0, str(REPO_ROOT / "critics"))
    import guard_v3_physical_realism as gv3  # noqa: E402

    glare_rgba = np.concatenate([glare_img, np.full((72, 128, 1), 255, dtype=np.uint8)], axis=-1)
    bad_eval = gv3.evaluate_rgba_python(glare_rgba, style="wet_noir_ar")
    rng = np.random.default_rng(7)
    day_rgb = np.clip(148 + rng.normal(0, 24, (96, 160, 3)), 28, 214).astype(np.uint8)
    day_rgb[70:, :, :] = np.clip(day_rgb[70:, :, :] * 0.72, 18, 195).astype(np.uint8)
    day_rgba = np.concatenate([day_rgb, np.full((96, 160, 1), 255, dtype=np.uint8)], axis=-1)
    day_eval = gv3.evaluate_rgba_python(day_rgba, style="overcast_daylight")
    assert bad_eval["edge_white_glare_ratio"] > 0.10
    assert day_eval["edge_white_glare_ratio"] == 0.0
    assert day_eval["dark_monoculture_flag"] is False

    # 5. Zero hardcoded macOS home path leaks
    needle = "/" + "Users/"
    leaks = []
    for p in REPO_ROOT.rglob("*"):
        if p.is_file() and p.suffix.lower() in {".js", ".mjs", ".py", ".md", ".txt", ".json", ".h", ".blood"}:
            if needle in p.read_text(encoding="utf-8", errors="ignore"):
                leaks.append(p.relative_to(REPO_ROOT).as_posix())
    assert not leaks, f"Home path leaks found: {leaks}"

    return {
        "schema": "teleion.optics_kit_selftest.v1",
        "self_test_ok": True,
        "wasm_modules": wasm_reports,
        "headers_verified": len(HEADER_FILES),
        "js_syntax_checked": js_checked,
        "optical_thickness_math_ok": thickness_math_ok,
        "ap_r17_glare_ratio_before": glare_res["edge_white_glare_ratio"],
        "ap_r17_glare_ratio_after": clean_res["edge_white_glare_ratio"],
        "guard_v3_daylight_score": day_eval["composite_v3_score"],
        "guard_v3_daylight_verdict": day_eval["verdict"],
        "home_path_leaks": leaks,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify Teleion Optics & Guard v3 Kit")
    ap.add_argument("--self-test", action="store_true", help="Run full standalone kit verification")
    args = ap.parse_args()
    res = run_self_test()
    print(json.dumps(res, indent=2))
    return 0 if res["self_test_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
