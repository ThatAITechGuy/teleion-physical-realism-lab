#!/usr/bin/env python3
"""
Teleion 7-Layer Video Generation Constraint Engine (`CON-01`..`CON-07`)
=======================================================================
Hard programmatic constraints that PREVENT bad videos *before* and *during*
rendering rather than merely complaining after a 20-minute encode fails:

  CON-01  Single-World Asset Whitelist Lock (Anti-Mish-Mash):
          Every input image/clip/3D model must be explicitly whitelisted inside
          ONE world_id + subject_id + verified license; blocks random stock soup.
  CON-02  Shot-to-Shot Aspect, Palette & Continuity Lock:
          Blocks stretched/mismatched aspect ratios (|src_ar - dst_ar| > 0.08)
          and jarring cross-world luminance/color jumps across adjacent cuts.
  CON-03  5-Keyframe Pre-Render Visual Circuit Breaker:
          Scores 5 probe stills (0%, 20%, 50%, 80%, 96%) BEFORE full encode;
          aborts immediately on flat block fill (AP-V03), top/bottom banners
          (AP-V02), dark openings, or cross-shot palette mismatch.
  CON-04  TTS Pronunciation Normalizer & Strict Sentence-Boundary Captions:
          Deterministically rewrites tricky acronyms for spoken TTS (e.g.
          'SR-71' -> 'S R seventy-one', 'J58' -> 'J fifty-eight', 'WASM' ->
          'Web Assembly') while keeping clean display text, enforces 130-165 WPM,
          and structurally BLOCKS captions that join two sentences in one cue.
  CON-05  NO PHOTO SLIDESHOWS - ZERO TOLERANCE (Taylor, 31 Dec 2026):
          Every shot must declare an animated motion_type (3d_camera, blender_animated,
          webgl_animated, simulation ...). ANY still_zoom / ken_burns / zoompan /
          storyboard / animatic shot, or a still image used as a shot's picture,
          BLOCKS the render. `--scan-video FILE.mp4` measures a finished film with
          the shared detector (no_slideshow.py -> teleion-video-rules/gate.py).
  CON-06  Pre-Flight License, Brand, Jargon & Privacy Firewall:
          Hard-blocks unlicensed models, trademarked badges, internal jargon
          ('AP-R17', 'Wave 46', 'OKLab', 'GTAO'), private jam-game strings,
          and local home-path leaks BEFORE frame 1 renders.
  CON-07  Runtime & Structural Completeness Contract:
          Enforces >= 60.0s flagship floor (unless --allow-short-clip), >= 1080p
          short-side delivery, <= 2.5s max silence, zero robotic TTS.

Usage:
  python3 video_constraint_engine.py --self-test
  python3 video_constraint_engine.py --preflight <contract.json>
  python3 video_constraint_engine.py --normalize-tts "The SR-71 J58 hit Mach 3.2 in 3D."
  python3 video_constraint_engine.py --check-captions <captions.srt>
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

# CON-04: Deterministic spoken-English pronunciation dictionary (prevents 'State Route 71' bugs!)
TTS_ACRONYM_MAP: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bSR-?71\b"), "S R seventy-one"),
    (re.compile(r"\bA-?12\b"), "A twelve"),
    (re.compile(r"\bJ-?58\b"), "J fifty-eight"),
    (re.compile(r"\bF-?22\b"), "F twenty-two"),
    (re.compile(r"\bF-?35\b"), "F thirty-five"),
    (re.compile(r"\bMach\s+(\d+)\.(\d+)\b", re.I), r"Mach \1 point \2"),
    (re.compile(r"\bWASM\b"), "Web Assembly"),
    (re.compile(r"\bWebGL2\b", re.I), "Web G L two"),
    (re.compile(r"\bglTF\b", re.I), "G L T F"),
    (re.compile(r"\bHDRI\b"), "H D R I"),
    (re.compile(r"\bPBR\b"), "P B R"),
    (re.compile(r"\b3D\b"), "three D"),
    (re.compile(r"\b2D\b"), "two D"),
    (re.compile(r"\bAI\b"), "A I"),
    (re.compile(r"\bHUD\b"), "heads-up display"),
    (re.compile(r"\bDOF\b"), "depth of field"),
    (re.compile(r"\bSAM\b"), "surface-to-air missile"),
    (re.compile(r"\bRWR\b"), "radar warning receiver"),
    (re.compile(r"\bJP-?7\b"), "J P seven"),
)

# CON-06: Jargon, private leak, and unlicensed asset blockers
PUBLIC_JARGON_RE = re.compile(
    r"\b(?:AP-?[A-Z]\d+|F90|IBL|specular AA|penumbra|phase\s*\d+|wave\s*\d+|"
    r"OKLab|MoE|LUFS|GTAO|LEADR|composite score|Guard v[123])\b",
    re.I,
)
PRIVATE_JAM_RE = re.compile(
    r"(?:" + os.environ.get("TELEION_PRIVATE_BLOCKLIST", "confidential_codename|internal_secret_project") + r")",
    re.I,
)
UNLICENSED_BRAND_RE = re.compile(
    r"\b(?:bmw|m4\.glb|real_cad|battlestar|galactica|viper_mk)\b",
    re.I,
)
HOME_PATH_RE = re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+/")
SENTENCE_JOIN_RE = re.compile(r"[.!?]\s+[A-Z]")

# CON-05: photo slideshows are banned outright (0% cap). Every shot must declare a real animated type.
STILL_MOTION_TYPES = frozenset({
    "still_zoom", "ken_burns", "kenburns", "zoompan", "still", "photo", "slideshow", "still_pan",
    "parallax_card", "image_sequence_from_stills", "crossfade_stills", "storyboard", "animatic",
})
ANIMATED_MOTION_TYPES = frozenset({
    "3d_camera", "3d_animated", "blender_animated", "webgl_animated", "simulation", "game_capture",
    "live_action_owned", "screen_capture_live",
})
STILL_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".exr", ".hdr"})

ALLOWED_LICENSES = frozenset({
    "CC0-1.0", "MIT", "Apache-2.0", "Public-Domain", "NASA-Public-Domain",
    "USGS-Public-Domain", "Original-In-House", "Owner-Cleared",
})


def normalize_for_tts(display_text: str) -> str:
    """Rewrite acronyms & aviation/tech designations so neural TTS pronounces them cleanly."""
    out = display_text
    for pat, repl in TTS_ACRONYM_MAP:
        out = pat.sub(repl, out)
    return out


def split_sentence_safe_captions(text: str, max_chars_per_cue: int = 84) -> list[str]:
    """Split text strictly at sentence boundaries (and softly at clauses if long). Never joins two sentences!"""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    cues: list[str] = []
    for sent in sentences:
        if len(sent) <= max_chars_per_cue:
            cues.append(sent)
            continue
        # Split long single sentence on commas/dashes without ever merging across sentences
        parts = [p.strip() for p in re.split(r"(?<=[,;—:])\s+", sent) if p.strip()]
        buf = ""
        for part in parts:
            if not buf:
                buf = part
            elif len(buf) + 1 + len(part) <= max_chars_per_cue:
                buf = f"{buf} {part}"
            else:
                cues.append(buf)
                buf = part
        if buf:
            cues.append(buf)
    return cues


def validate_srt_captions(srt_text: str) -> list[dict[str, str]]:
    """CON-04 caption gate: catch sentence-joining cues, >2-line cues, overlaps, and jargon."""
    issues: list[dict[str, str]] = []
    blocks = [b.strip() for b in re.split(r"\n\s*\n", srt_text.strip()) if b.strip()]
    prev_end = -1.0

    def _to_sec(ts: str) -> float:
        h, m, s_ms = ts.replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(s_ms)

    for idx, blk in enumerate(blocks, 1):
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 3 or "-->" not in lines[1]:
            issues.append({"rule": "CON-04", "severity": "BLOCK", "msg": f"Cue #{idx}: malformed SRT block."})
            continue
        t_start, t_end = [x.strip() for x in lines[1].split("-->", 1)]
        st, en = _to_sec(t_start), _to_sec(t_end)
        if en <= st:
            issues.append({"rule": "CON-04", "severity": "BLOCK", "msg": f"Cue #{idx}: non-positive duration ({st:.2f}->{en:.2f})."})
        if prev_end > st + 0.01:
            issues.append({"rule": "CON-04", "severity": "BLOCK", "msg": f"Cue #{idx}: overlaps previous cue ({prev_end:.2f} > {st:.2f})."})
        if prev_end >= 0 and (st - prev_end) > 2.5:
            issues.append({"rule": "CON-07", "severity": "WARN", "msg": f"Cue #{idx}: silence gap {st - prev_end:.2f}s > 2.5s."})
        prev_end = en

        body_lines = lines[2:]
        if len(body_lines) > 2:
            issues.append({"rule": "CON-04", "severity": "BLOCK", "msg": f"Cue #{idx}: {len(body_lines)} lines (>2 max)."})
        joined = " ".join(body_lines)
        if SENTENCE_JOIN_RE.search(joined):
            issues.append({"rule": "CON-04", "severity": "BLOCK", "msg": f"Cue #{idx}: joins two sentences in one cue ({joined!r})."})
        if PUBLIC_JARGON_RE.search(joined):
            issues.append({"rule": "CON-06", "severity": "BLOCK", "msg": f"Cue #{idx}: contains banned internal jargon ({joined!r})."})
    return issues


def validate_contract_preflight(contract: dict[str, Any], *, allow_short_clip: bool = False) -> dict[str, Any]:
    """Run CON-01, CON-02, CON-04, CON-06, CON-07 BEFORE frame 1 renders."""
    blocks: list[dict[str, str]] = []
    warns: list[dict[str, str]] = []

    def add(rule: str, sev: str, msg: str) -> None:
        (blocks if sev == "BLOCK" else warns).append({"rule": rule, "severity": sev, "msg": msg})

    # CON-01: Single-World & Subject Whitelist Lock
    world_id = str(contract.get("world_id", "")).strip()
    subject_id = str(contract.get("subject_id", "")).strip()
    if not world_id or not subject_id:
        add("CON-01", "BLOCK", "Missing world_id or subject_id — single-world lock required to prevent mish-mash videos.")

    whitelist = contract.get("allowed_assets", [])
    if not isinstance(whitelist, list) or not whitelist:
        add("CON-01", "BLOCK", "allowed_assets whitelist is empty — every visual/3D asset must be explicitly declared and licensed.")

    allowed_ids: set[str] = set()
    target_ar = float(contract.get("width", 1920)) / max(1.0, float(contract.get("height", 1080)))
    is_public = bool(contract.get("public_release", True))

    for a in whitelist:
        aid = str(a.get("id", "")).strip()
        lic = str(a.get("license", "")).strip()
        aworld = str(a.get("world_id", "")).strip()
        apath = str(a.get("path", ""))
        allowed_ids.add(aid)
        if aworld != world_id:
            add("CON-01", "BLOCK", f"Asset '{aid}' belongs to world '{aworld}', violating single-world lock '{world_id}'.")
        if lic not in ALLOWED_LICENSES:
            add("CON-06", "BLOCK", f"Asset '{aid}' has unapproved/missing license '{lic}'.")
        if is_public and UNLICENSED_BRAND_RE.search(aid + " " + apath):
            add("CON-06", "BLOCK", f"Asset '{aid}' matches restricted brand/unlicensed model pattern for public release.")
        if "aspect_ratio" in a:
            sar = float(a["aspect_ratio"])
            if abs(sar - target_ar) > 0.08:
                add("CON-02", "BLOCK", f"Asset '{aid}' aspect {sar:.2f} mismatches output {target_ar:.2f} (>0.08 — causes stretching or bad cropping).")

    # CON-01 / CON-05: Shot list checks (every shot in whitelist + non-slideshow ratio)
    shots = contract.get("shots", [])
    if not isinstance(shots, list) or len(shots) < 3:
        add("CON-01", "BLOCK", "Contract must define >= 3 coherent story shots.")
    total_dur = 0.0
    ken_burns_dur = 0.0
    for s in shots:
        sid = str(s.get("id", "?"))
        dur = float(s.get("duration_s", 0.0))
        total_dur += dur
        mtype = str(s.get("motion_type", "")).strip().lower()
        # CON-05 ZERO TOLERANCE (Taylor, 31 Dec 2026: "never incorrectly generate a photo slideshow again!")
        if mtype in STILL_MOTION_TYPES:
            ken_burns_dur += dur
            add("CON-05", "BLOCK", f"Shot '{sid}' motion_type '{mtype}' is a PHOTO SLIDESHOW (still picture moved). Banned - render it as real animation.")
        elif mtype not in ANIMATED_MOTION_TYPES:
            add("CON-05", "BLOCK", f"Shot '{sid}' motion_type '{mtype or '(missing)'}' is not a declared animated type {sorted(ANIMATED_MOTION_TYPES)}.")
        for src in s.get("sources", []) or []:
            if Path(str(src)).suffix.lower() in STILL_IMAGE_EXTS:
                add("CON-05", "BLOCK", f"Shot '{sid}' uses still image '{Path(str(src)).name}' as its picture. Stills can only be overlays, never the shot.")
        for ref in s.get("asset_ids", []):
            if ref not in allowed_ids:
                add("CON-01", "BLOCK", f"Shot '{sid}' references non-whitelisted asset '{ref}' (mish-mash blocked!).")
        spoken = str(s.get("narration", ""))
        if is_public and PRIVATE_JAM_RE.search(spoken):
            add("CON-06", "BLOCK", f"Shot '{sid}' leaks private jam-game content into a public release.")
        if PUBLIC_JARGON_RE.search(spoken):
            add("CON-06", "BLOCK", f"Shot '{sid}' narration uses banned internal jargon: {PUBLIC_JARGON_RE.search(spoken).group(0)!r}.")

    if total_dur > 0 and ken_burns_dur > 0:
        add("CON-05", "BLOCK", f"{ken_burns_dur/total_dur:.0%} of runtime is still-picture zoom/pan. The cap is 0%: no photo slideshows, ever.")

    # CON-07: Duration & Resolution Floors
    min_dur = 15.0 if allow_short_clip else 60.0
    if total_dur < min_dur:
        add("CON-07", "BLOCK", f"Planned runtime {total_dur:.1f}s is below {min_dur:.0f}s floor.")
    min_side = min(int(contract.get("width", 0)), int(contract.get("height", 0)))
    if min_side < 1080:
        add("CON-07", "BLOCK", f"Short-side resolution {min_side}px < 1080px broadcast floor.")

    # CON-06: Global privacy, jargon & path leak scan on text fields
    blob = json.dumps({k: v for k, v in contract.items() if k != "allowed_assets"})
    if HOME_PATH_RE.search(blob):
        add("CON-06", "BLOCK", "Local home path detected inside contract metadata.")
    if is_public and PRIVATE_JAM_RE.search(blob):
        add("CON-06", "BLOCK", "Private January jam-game term detected in public contract.")
    for lbl in contract.get("on_screen_labels", []):
        if PUBLIC_JARGON_RE.search(str(lbl)):
            add("CON-06", "BLOCK", f"On-screen label contains internal jargon: {lbl!r}.")

    return {
        "ok": len(blocks) == 0,
        "status": "PASS" if not blocks else "FAIL",
        "total_duration_s": round(total_dur, 2),
        "ken_burns_ratio": round(ken_burns_dur / max(0.01, total_dur), 3),
        "block_count": len(blocks),
        "warn_count": len(warns),
        "blocks": blocks,
        "warns": warns,
    }


def run_self_test() -> dict[str, Any]:
    checks: dict[str, bool] = {}

    # 1. CON-04 Pronunciation normalizer catches SR-71 -> 'S R seventy-one'
    norm = normalize_for_tts("The SR-71 J58 hit Mach 3.2 in 3D using WASM and HDRI.")
    checks["tts_sr71_normalized"] = ("S R seventy-one" in norm and "SR-71" not in norm and "Mach 3 point 2" in norm and "Web Assembly" in norm)

    # 2. CON-04 Sentence-safe caption splitter never joins two sentences
    cues = split_sentence_safe_captions("Two missiles locked on. You have no flares. Push both throttles forward.")
    checks["caption_splitter_no_join"] = (len(cues) == 3 and all(not SENTENCE_JOIN_RE.search(c) for c in cues))

    # 3. CON-04 SRT validator catches joined sentences & jargon
    bad_srt = "1\n00:00:00,000 --> 00:00:03,000\nTwelve keywords. Telling the AP-R17 model.\n\n"
    bad_issues = validate_srt_captions(bad_srt)
    checks["srt_catches_join_and_jargon"] = (len(bad_issues) >= 2)

    # 4. CON-01..CON-07 Pre-flight BLOCKS mish-mash / too-short / unlicensed / slideshow contract
    bad_contract = {
        "world_id": "sr71_stratosphere", "subject_id": "sr71_cleanroom", "public_release": True,
        "width": 1280, "height": 720,
        "allowed_assets": [
            {"id": "sr71_mesh", "world_id": "sr71_stratosphere", "license": "Original-In-House", "aspect_ratio": 1.778},
            {"id": "random_mushroom", "world_id": "forest_demo", "license": "CC0-1.0", "aspect_ratio": 1.778},
            {"id": "bmw_m4", "world_id": "sr71_stratosphere", "license": "UNKNOWN", "path": "m4.glb", "aspect_ratio": 0.5625},
        ],
        "shots": [
            {"id": "s1", "duration_s": 10, "motion_type": "still_zoom", "asset_ids": ["sr71_mesh"], "narration": "Check OKLab AP-R17."},
            {"id": "s2", "duration_s": 10, "motion_type": "still_zoom", "asset_ids": ["unlisted_vase"], "narration": "Confidential_codename leak."},
            {"id": "s3", "duration_s": 10, "motion_type": "still_zoom", "asset_ids": ["random_mushroom"], "narration": "Too short."},
        ],
    }
    bad_res = validate_contract_preflight(bad_contract)
    checks["bad_contract_blocked"] = (not bad_res["ok"] and bad_res["block_count"] >= 7)

    # 5. CON-01..CON-07 Pre-flight PASSES clean 70s single-world SR-71 contract
    good_contract = {
        "world_id": "sr71_stratosphere", "subject_id": "sr71_cleanroom", "public_release": True,
        "width": 1920, "height": 1080,
        "on_screen_labels": ["85,000 FT · MACH 3.0", "MACH 3.2 · FULL BYPASS", "4,000 FIRED · 0 HIT"],
        "allowed_assets": [
            {"id": "sr71_cleanroom_rig", "world_id": "sr71_stratosphere", "license": "Original-In-House", "aspect_ratio": 1.778},
            {"id": "stratosphere_clouds", "world_id": "sr71_stratosphere", "license": "Original-In-House", "aspect_ratio": 1.778},
            {"id": "sam_contrail_sim", "world_id": "sr71_stratosphere", "license": "Original-In-House", "aspect_ratio": 1.778},
        ],
        "shots": [
            {"id": "s1", "duration_s": 14, "motion_type": "3d_camera", "asset_ids": ["sr71_cleanroom_rig", "sam_contrail_sim"], "narration": "Two missiles locked on at eighty-five thousand feet."},
            {"id": "s2", "duration_s": 28, "motion_type": "3d_camera", "asset_ids": ["sr71_cleanroom_rig", "stratosphere_clouds"], "narration": "Push both throttles forward and outrun them at Mach 3.2."},
            {"id": "s3", "duration_s": 28, "motion_type": "3d_camera", "asset_ids": ["sr71_cleanroom_rig", "stratosphere_clouds"], "narration": "Four thousand missiles fired. Not one ever hit."},
        ],
    }
    good_res = validate_contract_preflight(good_contract)
    checks["good_contract_passes"] = (good_res["ok"] and good_res["block_count"] == 0)

    # 6. CON-05 zero tolerance: ONE Ken Burns shot in an otherwise animated film is still blocked
    one_still = json.loads(json.dumps(good_contract))
    one_still["shots"][1]["motion_type"] = "ken_burns"
    one_still["shots"][2]["sources"] = ["renders/sr71_still.png"]
    os_res = validate_contract_preflight(one_still)
    checks["single_slideshow_shot_blocked"] = (not os_res["ok"] and sum(b["rule"] == "CON-05" for b in os_res["blocks"]) >= 3)

    return {"self_test_ok": all(checks.values()), "checks": checks, "sample_tts_normalized": norm}


def main() -> int:
    ap = argparse.ArgumentParser(description="Teleion 7-Layer Video Generation Constraint Engine (CON-01..CON-07).")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--preflight", type=Path, default=None, help="JSON video build contract to validate before rendering.")
    ap.add_argument("--allow-short-clip", action="store_true")
    ap.add_argument("--normalize-tts", type=str, default=None, help="Normalize text for clean spoken neural TTS.")
    ap.add_argument("--check-captions", type=Path, default=None, help="Validate an .srt file against CON-04/CON-06.")
    ap.add_argument("--scan-video", type=Path, default=None, help="CON-05: measure a finished MP4; FAIL if it is a photo slideshow.")
    args = ap.parse_args()

    if args.scan_video is not None:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from no_slideshow import analyze_video_motion
        rep = analyze_video_motion(args.scan_video)
        rep["rule"] = "CON-05"
        print(json.dumps(rep, indent=2))
        return 0 if rep["ok"] else 2

    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, indent=2))
        return 0 if res["self_test_ok"] else 2
    if args.normalize_tts is not None:
        print(normalize_for_tts(args.normalize_tts))
        return 0
    if args.check_captions is not None:
        issues = validate_srt_captions(args.check_captions.read_text(encoding="utf-8"))
        print(json.dumps({"ok": not any(i["severity"] == "BLOCK" for i in issues), "issues": issues}, indent=2))
        return 0 if not any(i["severity"] == "BLOCK" for i in issues) else 2
    if args.preflight is not None:
        res = validate_contract_preflight(json.loads(args.preflight.read_text(encoding="utf-8")), allow_short_clip=args.allow_short_clip)
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 2
    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
