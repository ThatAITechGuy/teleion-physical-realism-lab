#!/usr/bin/env python3
"""
Wave 42 — Reproducible Blood v0.0.28 Compiler for `blood_recursive_learner.wasm`
and portable bundler of zero-import Teleion `blood_optics_v2.wasm` + `blood_guard_v3.wasm`.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List

HOME = Path.home()
DIR = Path(__file__).resolve().parent
PKG_DIR = DIR / "pkg"
BUILD_DIR = DIR / "build"
VENDOR_DIR = DIR / "vendor_wasm"
BLOOD_ROOT = HOME / ".cache" / "understory-blood"
BLOOD_BIN = BLOOD_ROOT / "0.0.28" / "blood"
WASM_LD = BLOOD_ROOT / "bin" / "wasm-ld"


def build_env() -> Dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join([str(BLOOD_ROOT / "0.0.28"), str(BLOOD_ROOT / "bin"), env.get("PATH", "")])
    env["BLOOD_WASM_LD"] = str(WASM_LD)
    env["BLOOD_CACHE_DIR"] = str(BLOOD_ROOT / "cache")
    env["BLOOD_JOBS"] = "2"
    env["NO_COLOR"] = "1"
    env["LC_ALL"] = "C"
    clang = Path("/opt/homebrew/opt/llvm/bin/clang")
    if clang.is_file():
        env.setdefault("BLOOD_CC", str(clang))
    return env


def run_cmd(cmd: List[str], cwd: Path, env: Dict[str, str]) -> str:
    proc = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stdout}\n{proc.stderr}")
    return (proc.stdout + proc.stderr).strip()


def bundle_vendor_wasms() -> Dict[str, Any]:
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    sources = {
        "blood_optics_v2.wasm": HOME / "projects" / "phase35-atmosphere-ar-edge-optics-20261231" / "blood_optics_v2_showcase" / "build" / "blood_optics_v2.wasm",
        "blood_guard_v3.wasm": HOME / "projects" / "phase36-physical-realism-thickness-refraction-styles-20261231" / "guard_v3_physical_realism" / "build" / "blood_guard_v3.wasm",
    }
    bundled: Dict[str, Any] = {}
    for fname, src in sources.items():
        dst = VENDOR_DIR / fname
        if src.is_file():
            shutil.copy2(src, dst)
        if not dst.is_file():
            raise FileNotFoundError(f"Required vendor Wasm missing: {dst}")
        raw = dst.read_bytes()
        bundled[fname] = {
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    return bundled


def main() -> int:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    env = build_env()
    version_out = run_cmd([str(BLOOD_BIN), "--version"], PKG_DIR, env)
    wasm_out = BUILD_DIR / "blood_recursive_learner.wasm"
    hdr_out = BUILD_DIR / "blood_recursive_learner.h"

    with tempfile.TemporaryDirectory(prefix="teleion_brl_db_") as tmp_db:
        check_out = run_cmd([str(BLOOD_BIN), "--db", tmp_db, "check"], PKG_DIR, env)
        test_out = run_cmd([str(BLOOD_BIN), "--db", tmp_db, "test"], PKG_DIR, env)
        lint_out = run_cmd([str(BLOOD_BIN), "--db", tmp_db, "lint"], PKG_DIR, env)
        run_cmd(
            [
                str(BLOOD_BIN),
                "--db", tmp_db,
                "build", "blood_recursive_learner",
                "--emit", "cdylib",
                "--target", "wasm32-unknown-unknown",
                "--opt", "2",
                "--emit-header", str(hdr_out),
                "-o", str(wasm_out),
            ],
            PKG_DIR,
            env,
        )

    vendor_info = bundle_vendor_wasms()
    wasm_bytes = wasm_out.read_bytes()
    manifest: Dict[str, Any] = {
        "schema_version": "teleion.blood_recursive_learner_build.v1",
        "license": "MIT",
        "compiler": version_out.splitlines()[0],
        "target": "wasm32-unknown-unknown",
        "modules": sorted(p.name for p in PKG_DIR.glob("*.blood") if p.name != "package.blood"),
        "wasm_file": "build/blood_recursive_learner.wasm",
        "header_file": "build/blood_recursive_learner.h",
        "wasm_bytes": len(wasm_bytes),
        "wasm_sha256": hashlib.sha256(wasm_bytes).hexdigest(),
        "check_summary": check_out,
        "test_summary": test_out,
        "lint_summary": lint_out,
        "vendor_wasms": vendor_info,
    }
    (BUILD_DIR / "build_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
