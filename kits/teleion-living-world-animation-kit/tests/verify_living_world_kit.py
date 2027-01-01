#!/usr/bin/env python3
"""Zero-GPU Verification Suite for Teleion Living-World Animation Kit."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home().resolve()
NODE_BIN = HOME / ".cache" / "teleion-tools" / "node-v24.22.3-darwin-arm64" / "bin" / "node"


def main() -> int:
    subprocess.run(["python3", "-m", "py_compile", str(ROOT / "blender_living_world.py")], check=True)
    res = subprocess.check_output(["python3", str(ROOT / "blender_living_world.py"), "--self-test"], text=True)
    data = json.loads(res)
    assert data["self_test_ok"] is True

    subprocess.run([str(NODE_BIN), "--check", str(ROOT / "three_living_world.js")], check=True)

    # Pure-Node math sanity check on three_living_world.js exports
    js_probe = (
        f"import {{ evalGerstnerHeight }} from 'file://{ROOT / 'three_living_world.js'}';"
        "const a = evalGerstnerHeight(10, 20, 0, 1.0);"
        "const b = evalGerstnerHeight(10, 20, 1.5, 1.0);"
        "if (Math.abs(a.y - b.y) < 0.05) process.exit(2);"
        "console.log(JSON.stringify({ok: true, dy: Number(Math.abs(a.y - b.y).toFixed(3))}));"
    )
    js_out = json.loads(subprocess.check_output([str(NODE_BIN), "--input-type=module", "-e", js_probe], text=True))
    assert js_out["ok"] is True

    print(json.dumps({"ok": True, "blender_math": data, "three_js_math": js_out}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
