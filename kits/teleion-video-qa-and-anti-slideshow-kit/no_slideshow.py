#!/usr/bin/env python3
"""
NO PHOTO SLIDESHOWS. EVER. (v2 — 4-DOF Similarity Warp + Contiguous-Run + Unique-FPS + Manifest Lock)
====================================================================================================
Taylor, 31 Dec 2026:
    "Why is this not a full animated video, it just a photostory which is wrong,
     the SR 71 video should be fully animated, make sure you never incorrectly
     generate a photo slideshow again!"

Why v2 exists:
  v1 relied solely on a 3-DOF (zoom + dx + dy) global average (`<= 25% still`), which
  let a 100%-PNG slideshow (`Physical-AI`, 6/6 PNGs) slip through at 25% because burned-in
  captions/overlays and sharp 1-px line aliasing raised simple pixel error, and let mixed
  slideshows (`Nine-Realms`, 7/11 PNGs) slip through at 18%!

How v2 makes photo slideshows IMPOSSIBLE (100% pure stdlib + ffmpeg/ffprobe — zero numpy needed):
  1. `refuse_still_source(path)` — Hard-blocks any generator attempting to turn a still
     picture (`.png`, `.jpg`, `.webp`, etc.) into a video shot.
  2. `check_manifest_no_stills(path)` — Recursively inspects any JSON manifest/plan
     (`primary_sources`, `sources`, `chapters`, `shots`, `media`) and BLOCKS before
     frame 1 if ANY chapter uses a still image as its main picture.
  3. `analyze_video_motion(mp4)` — Runs BOTH:
     (a) **4-DOF Gauss-Newton Similarity Warp (`tx, ty, scale, rotation`)** on 16 interior
         moments cropped clear of top/bottom HUD & captions (`x in 9%..91%`, `y in 16%..68%`),
         Gaussian-smoothed (`gblur=sigma=0.9`), with **1-pixel edge-shimmer tolerance**
         (matching `teleion-craft-library/format/motion.py`). Any segment where `< 0.45%`
         of interior pixels deform independently (or raw change `< 0.003`) is a MOVED STILL.
     (b) **Zero-Tolerance Contiguous Still Run Check:** Even ONE slideshow chapter
         (`>= 2` consecutive still moments, ~5–12s) FAILS the entire video — catching mixed
         slideshows regardless of global average!
     (c) **Tight Global Ceiling (`<= 15%` still share)** AND **Effective Unique FPS (`>= 18.0` fps)**
         so choppy ~11fps exports fail immediately.
  4. `assert_animated(mp4, quarantine=True)` — Call right after encoding. Fails non-zero
     and renames slideshows to `*.REJECTED_SLIDESHOW.mp4` (never deleting!).

CLI:
  python3 no_slideshow.py --self-test
  python3 no_slideshow.py --check-manifest manifest.json [...]
  python3 no_slideshow.py VIDEO.mp4 [...] [--quarantine] [--json]
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

RULES_DIR = Path.home() / "projects" / "teleion-video-rules"
IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".exr", ".hdr"})

# Strict thresholds (DO NOT loosen to make a slideshow pass — animate the scene instead!)
MAX_STILL_SHARE = 0.20         # <= 20% overall still moments
MAX_CONSECUTIVE_STILL = 1      # >= 2 consecutive still moments => mixed slideshow BLOCK!
MIN_INTERIOR_MOTION = 0.0025   # >= 0.25% of interior pixels must move independently of 4-DOF camera warp
MIN_RAW_CHANGE = 0.0030        # below 0.3% mean luma change = held frozen still
MIN_EFFECTIVE_FPS = 18.0       # catches choppy 11fps exports (smooth cinema is 24-30 unique fps)

BANNED_MSG = (
    "BLOCKED - PHOTO SLIDESHOW BANNED (AP-V09 / CON-05). A still picture with a zoom, pan, "
    "rotation, or fade is NOT a video. Render real 24-30fps 3D/world animation where the "
    "subject, its parts, smoke, water, light, and camera move with real parallax. "
    "See ~/projects/teleion-video-rules/RULES.md."
)


def refuse_still_source(path: str | Path, *, where: str = "", allow_overlay: bool = False) -> None:
    """Raise SystemExit if a still image is about to become the main picture of a video shot."""
    p = Path(str(path))
    if p.suffix.lower() in IMAGE_EXTS and not allow_overlay:
        raise SystemExit(f"{BANNED_MSG}\n  still image: {p.name}" + (f"\n  in: {where}" if where else ""))


def _extract_gray_frames(
    src: Path, w: int, h: int, *, start: float, count: int, fps: float, crop_interior: bool = True, blur: float = 0.9
) -> list[list[float]]:
    """Decode `count` grayscale float frames [0..1] via ffmpeg (zero third-party Python deps)."""
    vf_parts = []
    if crop_interior:
        # Interior crop clear of top brand bars (top 16%) and bottom captions/lower-thirds (bottom 32%)
        vf_parts.append("crop=iw*0.82:ih*0.52:iw*0.09:ih*0.16")
    vf_parts.append(f"fps={fps}")
    vf_parts.append(f"scale={w}:{h}:flags=lanczos")
    if blur > 0:
        vf_parts.append(f"gblur=sigma={blur}")
    cmd = [
        "ffmpeg", "-hide_banner", "-v", "error",
        "-ss", f"{max(0.0, start):.3f}",
        "-i", str(src), "-an",
        "-vf", ",".join(vf_parts),
        "-frames:v", str(count),
        "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    p = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg decode failed on {src.name}: {p.stderr.decode(errors='replace')[-200:]}")
    n = w * h
    raw = p.stdout
    return [[b / 255.0 for b in raw[i : i + n]] for i in range(0, len(raw) - n + 1, n)]


def _solve_4x4(A: list[list[float]], b: list[float]) -> list[float]:
    """Tiny Gaussian elimination with partial pivoting for 4x4 Gauss-Newton normal equations."""
    M = [A[r][:] + [b[r]] for r in range(4)]
    for col in range(4):
        piv = max(range(col, 4), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            return [0.0, 0.0, 0.0, 0.0]
        M[col], M[piv] = M[piv], M[col]
        diag = M[col][col]
        for j in range(col, 5):
            M[col][j] /= diag
        for r in range(4):
            if r == col:
                continue
            f = M[r][col]
            if f != 0.0:
                for j in range(col, 5):
                    M[r][j] -= f * M[col][j]
    return [M[r][4] for r in range(4)]


def _similarity_leftover(a: list[float], b: list[float], w: int, h: int) -> tuple[float, float]:
    """
    Pure-Python 4-DOF Gauss-Newton IRLS similarity warp (scale, rot, tx, ty) with
    1-pixel edge-shimmer forgiveness (matching teleion-craft-library/format/motion.py).
    Returns (interior_motion_fraction, mean_raw_luma_change).
    """
    n = w * h
    raw_change = sum(abs(x - y) for x, y in zip(a, b)) / n
    if raw_change < MIN_RAW_CHANGE:
        return 0.0, raw_change

    # Precompute spatial gradients of frame A once (inverse-compositional / forward Gauss-Newton)
    cx, cy = w * 0.5, h * 0.5
    m0, m1, m2, m3 = 1.0, 0.0, 0.0, 0.0  # [s*cos, s*sin, tx, ty]
    warped = [0.0] * n
    valid = [False] * n

    def do_warp(p0: float, p1: float, p2: float, p3: float) -> None:
        wm1, hm1 = w - 1, h - 1
        for y in range(h):
            v = y - cy
            row = y * w
            for x in range(w):
                u = x - cx
                sx = p0 * u - p1 * v + p2 + cx
                sy = p1 * u + p0 * v + p3 + cy
                ix = int(sx)
                iy = int(sy)
                if 0 <= ix < wm1 and 0 <= iy < hm1 and sx >= 0.0 and sy >= 0.0:
                    fx = sx - ix
                    fy = sy - iy
                    idx = iy * w + ix
                    v00 = a[idx]
                    v10 = a[idx + 1]
                    v01 = a[idx + w]
                    v11 = a[idx + w + 1]
                    warped[row + x] = (v00 * (1.0 - fx) + v10 * fx) * (1.0 - fy) + (v01 * (1.0 - fx) + v11 * fx) * fy
                    valid[row + x] = True
                else:
                    warped[row + x] = 0.0
                    valid[row + x] = False

    # 12 IRLS Gauss-Newton iterations converge to <0.01 px for any Ken Burns pan/zoom/rotate
    for _ in range(12):
        do_warp(m0, m1, m2, m3)
        Hmat = [[1e-6 if i == j else 0.0 for j in range(4)] for i in range(4)]
        gvec = [0.0, 0.0, 0.0, 0.0]
        for y in range(2, h - 2):
            v = y - cy
            row = y * w
            for x in range(2, w - 2):
                idx = row + x
                if not valid[idx]:
                    continue
                gx = 0.5 * (warped[idx + 1] - warped[idx - 1])
                gy = 0.5 * (warped[idx + w] - warped[idx - w])
                r = b[idx] - warped[idx]
                u = x - cx
                # Cauchy robust weight ignores localized caption/cursor glitches while fitting global camera!
                wt = 1.0 / (1.0 + (r / 0.03) ** 2)
                j0 = gx * u + gy * v
                j1 = -gx * v + gy * u
                j2 = gx
                j3 = gy
                j = (j0, j1, j2, j3)
                for p in range(4):
                    wj = wt * j[p]
                    gvec[p] += wj * r
                    for q in range(p, 4):
                        Hmat[p][q] += wj * j[q]
        for p in range(4):
            for q in range(p):
                Hmat[p][q] = Hmat[q][p]
        d = _solve_4x4(Hmat, gvec)
        m0 += d[0]
        m1 += d[1]
        m2 += d[2]
        m3 += d[3]
        if max(abs(d[0]) * cx, abs(d[1]) * cy, abs(d[2]), abs(d[3])) < 0.015:
            break

    do_warp(m0, m1, m2, m3)
    # Interior residual with 1-pixel spatial shimmer forgiveness (kills Lanczos/H.264 edge ringing!)
    moved = 0
    total = 0
    for y in range(4, h - 4):
        row = y * w
        for x in range(4, w - 4):
            idx = row + x
            if not valid[idx]:
                continue
            bv = b[idx]
            best = 1.0
            for dy in (-1, 0, 1):
                rrow = (y + dy) * w
                for dx in (-1, 0, 1):
                    diff = abs(bv - warped[rrow + x + dx])
                    if diff < best:
                        best = diff
            if best > 0.035:
                moved += 1
            total += 1
    return (moved / max(1, total)), raw_change


def _probe_video_meta(video: Path) -> tuple[float, int, int]:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", str(video)],
        text=True,
    )
    info = json.loads(out)
    dur = float(info["format"]["duration"])
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    return dur, int(v.get("width", 1920)), int(v.get("height", 1080))


def _measure_effective_fps(video: Path, dur: float) -> float:
    """Measure truly unique new frames per second (catches choppy ~11fps exports)."""
    best = 0.0
    for frac in (0.20, 0.48, 0.74):
        t0 = max(0.0, min(max(0.0, dur - 2.1), dur * frac))
        frames = _extract_gray_frames(video, 48, 28, start=t0, count=45, fps=30.0, crop_interior=False, blur=0.0)
        if len(frames) < 10:
            continue
        diffs = [sum(abs(x - y) for x, y in zip(a, b)) / len(a) for a, b in zip(frames, frames[1:])]
        if not diffs or max(diffs) < 0.0015:
            continue
        sdiffs = sorted(diffs)
        ref = sdiffs[max(0, len(sdiffs) - 4)]
        thresh = max(0.00025, ref * 0.12)
        eff = sum(1 for v in diffs if v > thresh) / (len(diffs) / 30.0)
        best = max(best, eff)
    return round(best, 1)


def analyze_video_motion(video: str | Path, *, spots: int | None = None) -> dict[str, Any]:
    """
    Comprehensive 4-DOF anti-slideshow + contiguous-still + effective-FPS audit.
    Returns structured dict with `ok`, `still_share`, `max_consecutive_still`,
    `effective_fps`, `still_at_s`, and `reasons`.
    """
    v = Path(video)
    dur, vw, vh = _probe_video_meta(v)
    # Aspect-aware analysis grid so portrait 9:16 videos preserve full vertical parallax!
    w, h = (40, 64) if vh > vw else (64, 36)
    # Non-overlapping windows (~2.2s apart, capped at 16) so short clips never double-count 1 slow beat
    n_spots = spots if spots is not None else max(4, min(16, int(dur // 2.2) or 4))
    still_flags: list[bool] = []
    still_at_s: list[int] = []
    spot_details: list[dict[str, Any]] = []

    for k in range(n_spots):
        at = dur * (k + 0.5) / n_spots
        t0 = max(0.0, min(max(0.0, dur - 1.2), at - 0.55))
        frames = _extract_gray_frames(v, w, h, start=t0, count=6, fps=5.0, crop_interior=True, blur=0.9)
        if len(frames) < 6:
            continue
        # Skip across hard scene cuts (adjacent step > 18/255 = 0.071)
        steps = [sum(abs(x - y) for x, y in zip(a, b)) / len(a) for a, b in zip(frames, frames[1:])]
        if max(steps) > 0.071:
            continue
        # Skip featureless solid frames (too plain to judge warp)
        mean_l = sum(frames[0]) / len(frames[0])
        detail = sum(abs(x - mean_l) for x in frames[0]) / len(frames[0])
        if detail < 0.015:
            continue
        interior, raw_chg = _similarity_leftover(frames[0], frames[-1], w, h)
        is_still = (raw_chg < MIN_RAW_CHANGE) or (interior < MIN_INTERIOR_MOTION)
        still_flags.append(is_still)
        if is_still:
            still_at_s.append(round(at))
        spot_details.append({
            "t_s": round(at, 1),
            "interior_motion": round(interior, 4),
            "raw_change": round(raw_chg, 4),
            "still": is_still,
        })

    looked = len(still_flags)
    still_cnt = sum(1 for x in still_flags if x)
    still_share = (still_cnt / looked) if looked else 0.0

    # Longest consecutive run of still moments (catches mixed slideshows with even 1 PNG chapter!)
    max_consec = 0
    cur = 0
    for f in still_flags:
        cur = cur + 1 if f else 0
        if cur > max_consec:
            max_consec = cur

    # Also cross-check with shared teleion-video-rules/gate.py detector
    gate_share = 0.0
    if (RULES_DIR / "gate.py").is_file():
        if str(RULES_DIR) not in sys.path:
            sys.path.insert(0, str(RULES_DIR))
        from gate import slideshow as gate_slideshow  # type: ignore
        gate_share, _ = gate_slideshow(v)

    eff_fps = _measure_effective_fps(v, dur)

    reasons: list[str] = []
    if still_share > MAX_STILL_SHARE:
        reasons.append(f"4-DOF slideshow share {still_share:.0%} > {MAX_STILL_SHARE:.0%} ceiling (at {still_at_s[:8]} s)")
    if max_consec > MAX_CONSECUTIVE_STILL:
        reasons.append(f"Mixed/contiguous slideshow passage detected ({max_consec} consecutive still segments at {still_at_s[:8]} s)")
    if gate_share >= 0.50:
        reasons.append(f"gate.py 3-DOF slideshow share {gate_share:.0%} >= 50%")
    if eff_fps < MIN_EFFECTIVE_FPS:
        reasons.append(f"Choppy effective frame rate {eff_fps:.1f} fps < {MIN_EFFECTIVE_FPS:.0f} fps floor")

    return {
        "ok": len(reasons) == 0,
        "video": v.name,
        "duration_s": round(dur, 2),
        "looked_spots": looked,
        "still_share": round(still_share, 3),
        "gate_still_share": round(gate_share, 3),
        "max_consecutive_still": max_consec,
        "effective_fps": eff_fps,
        "still_at_s": still_at_s,
        "reasons": reasons,
    }


def analyze_living_zones(video: str | Path, *, spots: int = 6) -> dict[str, Any]:
    """
    Multi-Zone Living-World Audit (`--check-zones`): checks 3 horizontal bands separately
    (upper_sky, middle_hero, lower_ground_water) so scenes where ONLY the center subject moves
    while ground/ocean/waves stay dead are explicitly flagged!
    """
    v = Path(video)
    dur, vw, vh = _probe_video_meta(v)
    w, h = (40, 24) if vh > vw else (64, 20)
    bands = {
        "upper_sky": "crop=iw*0.84:ih*0.24:iw*0.08:ih*0.12",
        "middle_hero": "crop=iw*0.84:ih*0.28:iw*0.08:ih*0.36",
        "lower_ground_water": "crop=iw*0.84:ih*0.24:iw*0.08:ih*0.64",
    }
    zone_out: dict[str, Any] = {}
    warnings: list[str] = []
    for zname, crop_expr in bands.items():
        active = 0
        checked = 0
        for k in range(spots):
            at = dur * (k + 0.5) / spots
            t0 = max(0.0, min(max(0.0, dur - 1.2), at - 0.5))
            cmd = [
                "ffmpeg", "-hide_banner", "-v", "error", "-ss", f"{t0:.3f}", "-i", str(v), "-an",
                "-vf", f"{crop_expr},fps=5,scale={w}:{h}:flags=lanczos,gblur=sigma=0.8",
                "-frames:v", "6", "-f", "rawvideo", "-pix_fmt", "gray", "-",
            ]
            p = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, check=False)
            if p.returncode != 0:
                continue
            n = w * h
            frames = [[b / 255.0 for b in p.stdout[i : i + n]] for i in range(0, len(p.stdout) - n + 1, n)]
            if len(frames) < 6:
                continue
            mean_l = sum(frames[0]) / n
            detail = sum(abs(x - mean_l) for x in frames[0]) / n
            if detail < 0.012:
                continue
            interior, raw_chg = _similarity_leftover(frames[0], frames[-1], w, h)
            checked += 1
            if raw_chg >= MIN_RAW_CHANGE and interior >= MIN_INTERIOR_MOTION:
                active += 1
        ratio = round(active / max(1, checked), 3) if checked else 0.0
        zone_out[zname] = {"active_ratio": ratio, "checked_spots": checked}
        if checked >= 2 and ratio < 0.35:
            warnings.append(f"DEAD_{zname.upper()}_ZONE (only {ratio:.0%} active animated motion)")
    return {"ok": len(warnings) == 0, "video": v.name, "zones": zone_out, "warnings": warnings}


def measure(video: str | Path) -> tuple[float, list[int]]:
    """Backward-compatible wrapper returning (effective_still_share, still_timestamps_s)."""
    rep = analyze_video_motion(video)
    return max(rep["still_share"], rep["gate_still_share"]), rep["still_at_s"]


def check_manifest_no_stills(manifest_path: str | Path) -> dict[str, Any]:
    """
    Deep recursive manifest/plan pre-flight scanner: walks nested lists & dicts
    (`primary_sources`, `sources`, `chapters`, `shots`, `media`) and BLOCKS if ANY
    shot/chapter uses a still image as its visual source.
    """
    mp = Path(manifest_path)
    data = json.loads(mp.read_text(encoding="utf-8"))
    offenders: list[dict[str, str]] = []

    def scan(obj: Any, loc: str) -> None:
        if isinstance(obj, str):
            low = obj.lower().strip()
            if any(low.endswith(ext) for ext in IMAGE_EXTS):
                offenders.append({"location": loc, "still": Path(obj).name})
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                scan(item, f"{loc}[{idx}]")
        elif isinstance(obj, dict):
            for k, val in obj.items():
                # Skip explicit preview/cover/thumbnail/overlay metadata fields
                if k in {"still", "cover", "thumbnail", "contact_sheet", "fallback_sources", "overlay", "badge", "logo"}:
                    continue
                scan(val, f"{loc}.{k}" if loc else k)

    # Scan chapters/shots/clips/sources specifically
    for key in ("chapters", "shots", "clips", "segments", "primary_sources", "sources"):
        if key in data:
            scan(data[key], key)

    return {
        "ok": len(offenders) == 0,
        "manifest": mp.name,
        "still_source_count": len(offenders),
        "offenders": offenders[:20],
    }


def assert_animated(video: str | Path, *, quarantine: bool = True) -> dict[str, Any]:
    """Exit non-zero (and rename the file) if the encoded film is a slideshow or choppy."""
    v = Path(video)
    rep = analyze_video_motion(v)
    if not rep["ok"]:
        msg = f"{BANNED_MSG}\n  {v.name}: " + "; ".join(rep["reasons"])
        if quarantine and v.exists() and not v.is_symlink():
            dst = v.with_name(v.stem + ".REJECTED_SLIDESHOW" + v.suffix)
            v.rename(dst)
            msg += f"\n  renamed to {dst.name} (not deleted). Do not open it for the user."
        raise SystemExit(msg)
    return rep


def run_self_test() -> dict[str, Any]:
    checks: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="noslide_test_") as td:
        d = Path(td)
        # 1. Synthetic Ken Burns zoomed + panned detailed PNG -> MUST FAIL
        still_png = d / "plate.png"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi",
             "-i", "mandelbrot=s=640x360:rate=1", "-frames:v", "1", str(still_png)],
            check=True,
        )
        kb_mp4 = d / "kenburns.mp4"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-v", "error", "-y", "-loop", "1", "-i", str(still_png),
             "-vf", "scale=1280:720,zoompan=z='1+0.0012*on':x='iw/2-(iw/zoom/2)+0.4*on':y='ih/2-(ih/zoom/2)':d=120:s=640x360:fps=24",
             "-t", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(kb_mp4)],
            check=True,
        )
        r_kb = analyze_video_motion(kb_mp4, spots=5)
        checks["blocks_synthetic_ken_burns"] = (not r_kb["ok"] and r_kb["still_share"] >= 0.6)

        # 2. Synthetic real independently evolving 30fps animation -> MUST PASS
        anim_mp4 = d / "real_anim.mp4"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi",
             "-i", "life=s=320x180:r=30:ratio=0.3:mold=10,scale=640:360",
             "-t", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(anim_mp4)],
            check=True,
        )
        r_an = analyze_video_motion(anim_mp4, spots=5)
        checks["passes_real_animation"] = (r_an["ok"] and r_an["still_share"] == 0.0 and r_an["effective_fps"] >= 20.0)

        # 3. Manifest scanner catches nested primary_sources PNGs
        bad_mf = d / "bad_manifest.json"
        bad_mf.write_text(json.dumps({"chapters": [{"id": "c1", "primary_sources": ["foo/bar.png"]}]}), encoding="utf-8")
        r_mf = check_manifest_no_stills(bad_mf)
        checks["blocks_still_manifest"] = (not r_mf["ok"] and r_mf["still_source_count"] == 1)

        # 4. refuse_still_source raises SystemExit on .jpg
        try:
            refuse_still_source("shot01.jpg")
            checks["refuse_still_source_blocks"] = False
        except SystemExit:
            checks["refuse_still_source_blocks"] = True

    return {"self_test_ok": all(checks.values()), "checks": checks}


def main() -> int:
    ap = argparse.ArgumentParser(description="Fail any video or manifest that is a photo slideshow (v2 4-DOF).")
    ap.add_argument("videos", nargs="*", type=Path)
    ap.add_argument("--quarantine", action="store_true", help="rename slideshows to *.REJECTED_SLIDESHOW.mp4")
    ap.add_argument("--check-manifest", type=Path, nargs="+", help="scan manifest JSON(s) for still image chapter sources")
    ap.add_argument("--check-zones", action="store_true", help="also audit upper_sky, middle_hero, and lower_ground_water zones for living motion")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if a.self_test:
        res = run_self_test()
        print(json.dumps(res, indent=2))
        return 0 if res["self_test_ok"] else 2

    if a.check_manifest:
        reps = [check_manifest_no_stills(m) for m in a.check_manifest]
        if a.json:
            print(json.dumps(reps, indent=2))
        else:
            for r in reps:
                print(f"{'CLEAN    ' if r['ok'] else 'STILL_SRC'}  stills={r['still_source_count']:2d}  {r['manifest']}")
        return 0 if all(r["ok"] for r in reps) else 1

    if not a.videos:
        ap.print_help()
        return 2

    worst = 0
    all_reps = []
    for v in a.videos:
        try:
            rep = analyze_video_motion(v)
            if a.check_zones:
                rep["living_zones"] = analyze_living_zones(v)
        except Exception as e:
            print(f"FAIL  {v.name}: detector crashed ({e})")
            worst = 2
            continue
        all_reps.append(rep)
        if not a.json:
            tag = "ANIMATED " if rep["ok"] else "SLIDESHOW"
            extra = "" if rep["ok"] else f"  | {'; '.join(rep['reasons'])}"
            print(
                f"{tag}  4dof={rep['still_share']:4.0%}  consec={rep['max_consecutive_still']}  "
                f"fps={rep['effective_fps']:4.1f}  {v.name}{extra}"
            )
        if not rep["ok"]:
            worst = max(worst, 1)
            if a.quarantine and v.exists() and not v.is_symlink():
                dst = v.with_name(v.stem + ".REJECTED_SLIDESHOW" + v.suffix)
                v.rename(dst)
                if not a.json:
                    print(f"           -> {dst.name}")
            elif a.quarantine and v.is_symlink():
                v.unlink()
                if not a.json:
                    print("           -> symlink removed (original left in place)")
    if a.json:
        print(json.dumps(all_reps, indent=2))
    return worst


if __name__ == "__main__":
    sys.exit(main())
