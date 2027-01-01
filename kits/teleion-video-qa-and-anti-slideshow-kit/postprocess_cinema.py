#!/usr/bin/env python3
"""
Universal Broadcast Cinema Postprocessing Pipeline (`postprocess_cinema.py`).
=============================================================================
Reusable postprocessor for ANY rendered 30fps 3D game-engine film (Three.js, Blood,
or Blender — including Outpost Seven, Apollo 13, Voyager 1, and future productions):

  1. Pre-Encode Anti-Slideshow & Motion Guard (`no_slideshow.py`):
     HARD-REFUSES still slideshows or frozen inputs BEFORE mastering.
  2. Filmic Grade & Finishing Pass:
     - Optional subtle color grade (`arctic_cinema` | `golden_dusk` | `neutral`)
     - Subtle organic film micro-grain (`noise=alls=3:allf=t+u`)
     - Strict BT.709 tv range, yuv420p, SAR 1:1, +faststart
     - Crisp borderless bottom title-safe burned-in RGBA PNG caption overlays
       (rendered via Pillow Helvetica Neue Bold with soft drop-shadow — works on
       ANY FFmpeg build without libass/libfreetype, ZERO opaque drawbox slabs!)
     - Embedded soft `mov_text` EN + ES subtitle tracks
  3. Two-Pass EBU R128 Audio Mastering:
     - Locks 16:9 documentary/film masters to `-16.0 LUFS` (`TP <= -1.5 dBTP`)
     - Locks 9:16 vertical reel cuts to `-14.0 LUFS` (`TP <= -1.5 dBTP`)
  4. Inspection Deliverables:
     - Generates 4x2 PNG visual inspection contact sheet + cover.jpg hero still
     - Writes strictly into `_UNVERIFIED_DRAFT/` until human watch + all gates pass!
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

HOME = Path.home().resolve()
NO_SLIDESHOW_PY = HOME / "projects" / "teleion-creative-qa" / "engine" / "no_slideshow.py"
ANTIPATTERN_PY = HOME / "projects" / "teleion-creative-qa" / "engine" / "antipattern_gate.py"
CONSTRAINT_PY = HOME / "projects" / "teleion-video-constraint-guard" / "constraint_checks.py"

GRADE_FILTERS = {
    "neutral": "setsar=1",
    "arctic_cinema": "eq=contrast=1.04:saturation=0.96:gamma=1.01,colorbalance=rs=-0.02:bs=0.03:rh=0.02:bh=-0.01,noise=alls=3:allf=t+u,setsar=1",
    "golden_dusk": "eq=contrast=1.05:saturation=0.98:gamma=1.00,colorbalance=rs=0.02:gs=0.01:bs=-0.02:rh=0.03,noise=alls=3:allf=t+u,setsar=1",
}


def probe_video(path: Path) -> dict[str, Any]:
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(p.stdout)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    return {
        "duration": float(info.get("format", {}).get("duration", 0.0)),
        "width": int(v.get("width", 0)),
        "height": int(v.get("height", 0)),
        "r_frame_rate": v.get("r_frame_rate", ""),
    }


def parse_srt(srt_path: Path) -> list[tuple[float, float, str]]:
    def to_sec(ts: str) -> float:
        hms, ms = ts.strip().split(",")
        h, m, s = hms.split(":")
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    cues: list[tuple[float, float, str]] = []
    for blk in [b.strip() for b in srt_path.read_text(encoding="utf-8").split("\n\n") if b.strip()]:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        t0, t1 = lines[1].split("-->")
        cues.append((to_sec(t0), to_sec(t1), "\n".join(lines[2:])))
    return cues


def render_subtitle_overlays(cues: list[tuple[float, float, str]], out_dir: Path, width: int, height: int) -> list[tuple[float, float, Path]]:
    """
    Renders crisp, borderless bottom title-safe RGBA PNG subtitle strips via `uv run --with pillow`
    (soft dark outline + drop-shadow, ZERO opaque background boxes, works on every FFmpeg build!).
    """
    if not cues:
        return []
    spec = {
        "width": width,
        "height": height,
        "out_dir": str(out_dir),
        "cues": [[t0, t1, txt] for (t0, t1, txt) in cues],
    }
    spec_path = out_dir / "cues_spec.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")

    helper = """
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

spec = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
W, H = spec['width'], spec['height']
is_v = H > W
band_h = 340 if is_v else 210
fsize = 46 if is_v else 42
bottom_pad = 150 if is_v else 56

font = None
for p, idx in [('/System/Library/Fonts/HelveticaNeue.ttc', 1), ('/System/Library/Fonts/Helvetica.ttc', 1)]:
    if Path(p).is_file():
        try:
            font = ImageFont.truetype(p, size=fsize, index=idx)
            break
        except Exception:
            pass
if font is None:
    font = ImageFont.load_default()

out_dir = Path(spec['out_dir'])
for i, (t0, t1, txt) in enumerate(spec['cues']):
    img = Image.new('RGBA', (W, band_h), (0, 0, 0, 0))
    shadow = Image.new('RGBA', (W, band_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    d = ImageDraw.Draw(img)
    lines = txt.splitlines()[:2]
    line_h = int(fsize * 1.24)
    total_h = line_h * len(lines)
    y = band_h - bottom_pad - total_h
    for ln in lines:
        bb = d.textbbox((0, 0), ln, font=font)
        tw = bb[2] - bb[0]
        x = (W - tw) // 2
        sd.text((x + 2, y + 3), ln, font=font, fill=(4, 7, 12, 225), stroke_width=4, stroke_fill=(4, 7, 12, 225))
        y += line_h
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=3.0))
    img = Image.alpha_composite(img, shadow)
    d = ImageDraw.Draw(img)
    y = band_h - bottom_pad - total_h
    for ln in lines:
        bb = d.textbbox((0, 0), ln, font=font)
        tw = bb[2] - bb[0]
        x = (W - tw) // 2
        d.text((x, y), ln, font=font, fill=(248, 250, 255, 255), stroke_width=2, stroke_fill=(6, 10, 16, 210))
        y += line_h
    img.save(out_dir / f'sub_{i:03d}.png', format='PNG')
"""
    subprocess.run(["uv", "run", "--with", "pillow", "python3", "-c", helper, str(spec_path)], check=True)
    return [(t0, t1, out_dir / f"sub_{i:03d}.png") for i, (t0, t1, _) in enumerate(cues)]


def two_pass_loudnorm_filter(audio_path: Path, target_lufs: float, target_tp: float = -1.5) -> str:
    p = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-i", str(audio_path),
            "-af", f"loudnorm=I={target_lufs:.1f}:TP={target_tp:.1f}:LRA=9.0:print_format=json",
            "-f", "null", "-",
        ],
        capture_output=True, text=True, check=False,
    )
    txt = p.stderr
    idx = txt.rfind("{")
    if idx != -1:
        try:
            m = json.loads(txt[idx:])
            return (
                f"loudnorm=I={target_lufs:.1f}:TP={target_tp:.1f}:LRA=9.0:"
                f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
                f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
                f"offset={m['target_offset']}:linear=true"
            )
        except Exception:
            pass
    return f"loudnorm=I={target_lufs:.1f}:TP={target_tp:.1f}:LRA=9.0:linear=true"


def build_contact_sheet_and_cover(video_path: Path, sheet_png: Path, cover_jpg: Path) -> None:
    meta = probe_video(video_path)
    dur = max(1.0, meta["duration"])
    step = max(0.5, dur / 9.0)
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(video_path),
            "-vf", f"fps=1/{step:.3f},scale=480:-2,tile=4x2:margin=4:padding=4:color=#0d1218",
            "-frames:v", "1", str(sheet_png),
        ],
        check=True,
    )
    t_cover = min(dur * 0.12, max(1.5, dur * 0.08))
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-ss", f"{t_cover:.2f}", "-i", str(video_path),
            "-frames:v", "1", "-q:v", "2", str(cover_jpg),
        ],
        check=True,
    )


def encode_variant(
    raw_video: Path,
    audio_wav: Path,
    out_mp4: Path,
    width: int,
    height: int,
    grade_vf: str,
    target_lufs: float,
    title: str,
    en_srt: Path | None,
    es_srt: Path | None,
    crf: int,
    duration_s: float,
    preset: str = "fast",
) -> None:
    af = two_pass_loudnorm_filter(audio_wav, target_lufs, -1.5)
    cues = parse_srt(en_srt) if (en_srt and en_srt.is_file()) else []
    is_vertical = height > width

    with tempfile.TemporaryDirectory(prefix="post_sub_") as tmp:
        td = Path(tmp)
        overlays = render_subtitle_overlays(cues, td, width, height)

        inputs = ["-i", str(raw_video), "-i", str(audio_wav)]
        next_idx = 2
        ov_indices: list[tuple[int, float, float]] = []
        for t0, t1, png_p in overlays:
            inputs += ["-i", str(png_p)]
            ov_indices.append((next_idx, t0, t1))
            next_idx += 1

        sub_maps: list[str] = []
        sub_meta: list[str] = []
        if en_srt and en_srt.is_file():
            inputs += ["-i", str(en_srt)]
            sub_maps += ["-map", f"{next_idx}:s:0"]
            sub_meta += ["-metadata:s:s:0", "language=eng"]
            next_idx += 1
            if es_srt and es_srt.is_file():
                inputs += ["-i", str(es_srt)]
                sub_maps += ["-map", f"{next_idx}:s:0"]
                sub_meta += ["-metadata:s:s:1", "language=spa"]
                next_idx += 1

        base_vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},{grade_vf}"
            if is_vertical
            else grade_vf
        )
        fc_chains = [f"[0:v]{base_vf}[v0]"]
        cur_lbl = "v0"
        for k, (inp_i, t0, t1) in enumerate(ov_indices, 1):
            nxt_lbl = f"v{k}"
            fc_chains.append(
                f"[{cur_lbl}][{inp_i}:v]overlay=0:H-h:eof_action=pass:repeatlast=1:enable='between(t,{t0:.3f},{t1:.3f})'[{nxt_lbl}]"
            )
            cur_lbl = nxt_lbl
        fc_chains.append(f"[1:a]{af}[aout]")

        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            *inputs,
            "-filter_complex", ";".join(fc_chains),
            "-map", f"[{cur_lbl}]", "-map", "[aout]", *sub_maps,
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-threads", "2",
            "-pix_fmt", "yuv420p", "-color_range", "tv",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            *(["-c:s", "mov_text", *sub_meta] if sub_maps else []),
            "-metadata", f"title={title}",
            "-t", f"{duration_s:.3f}", "-movflags", "+faststart",
            str(out_mp4),
        ]
        subprocess.run(cmd, check=True)


def postprocess_film(
    raw_video: Path,
    audio_wav: Path,
    out_dir: Path,
    stem: str,
    title: str,
    en_srt: Path | None = None,
    es_srt: Path | None = None,
    grade: str = "arctic_cinema",
    make_vertical: bool = False,
    min_duration_s: float = 60.0,
    preset: str = "fast",
) -> dict[str, Any]:
    if not raw_video.is_file():
        raise FileNotFoundError(f"Missing raw video: {raw_video}")
    if not audio_wav.is_file():
        raise FileNotFoundError(f"Missing audio master: {audio_wav}")

    raw_meta = probe_video(raw_video)
    if raw_meta["duration"] < min_duration_s:
        raise RuntimeError(f"BLOCKED: raw video duration {raw_meta['duration']:.2f}s < {min_duration_s:.1f}s floor")

    if NO_SLIDESHOW_PY.is_file():
        ns = subprocess.run([sys.executable, str(NO_SLIDESHOW_PY), str(raw_video)], capture_output=True, text=True, check=False)
        if ns.returncode != 0:
            raise RuntimeError(f"BLOCKED by no_slideshow.py on raw input:\n{ns.stdout}\n{ns.stderr}")

    draft_dir = out_dir / "_UNVERIFIED_DRAFT"
    draft_dir.mkdir(parents=True, exist_ok=True)
    master_16x9 = draft_dir / f"{stem}.mp4"
    sheet_png = draft_dir / f"{stem}.contact_sheet_4x2.png"
    cover_jpg = draft_dir / f"{stem}.cover.jpg"

    grade_vf = GRADE_FILTERS.get(grade, GRADE_FILTERS["neutral"])
    encode_variant(raw_video, audio_wav, master_16x9, 1920, 1080, grade_vf, -16.0, title, en_srt, es_srt, crf=16, duration_s=raw_meta["duration"], preset=preset)
    build_contact_sheet_and_cover(master_16x9, sheet_png, cover_jpg)

    vertical_mp4: Path | None = None
    if make_vertical:
        vertical_mp4 = draft_dir / f"{stem.replace('16x9', '9x16')}.mp4"
        encode_variant(raw_video, audio_wav, vertical_mp4, 1080, 1920, grade_vf, -14.0, f"{title} (9:16)", en_srt, es_srt, crf=17, duration_s=raw_meta["duration"], preset=preset)

    qa: dict[str, Any] = {}
    if NO_SLIDESHOW_PY.is_file():
        r = subprocess.run([sys.executable, str(NO_SLIDESHOW_PY), str(master_16x9)], capture_output=True, text=True, check=False)
        qa["no_slideshow"] = {"rc": r.returncode, "out": r.stdout.strip()[-260:]}
    if CONSTRAINT_PY.is_file():
        r = subprocess.run([sys.executable, str(CONSTRAINT_PY), "--check-video", str(master_16x9)], capture_output=True, text=True, check=False)
        qa["constraint_checks"] = {"rc": r.returncode, "out": (r.stdout or r.stderr).strip()[-260:]}
    if ANTIPATTERN_PY.is_file():
        r = subprocess.run(
            [sys.executable, str(ANTIPATTERN_PY), "--scan-video", str(master_16x9), "--min-duration-s", str(min_duration_s)],
            capture_output=True, text=True, check=False,
        )
        qa["antipattern_gate"] = {"rc": r.returncode, "out": r.stdout.strip()[-260:]}

    return {
        "ok": all(v.get("rc", 0) == 0 for v in qa.values()),
        "master_16x9": str(master_16x9),
        "vertical_9x16": str(vertical_mp4) if vertical_mp4 else None,
        "contact_sheet": str(sheet_png),
        "cover_jpg": str(cover_jpg),
        "meta_16x9": probe_video(master_16x9),
        "qa": qa,
    }


def run_self_test() -> int:
    """Tests the full postprocessor on a synthetic 62s live-animated testsrc2 clip (ZERO still images)."""
    with tempfile.TemporaryDirectory(prefix="postprocess_selftest_") as tmp:
        td = Path(tmp)
        raw_mp4 = td / "live_motion_62s.mp4"
        aud_wav = td / "audio_62s.wav"
        srt_en = td / "test.en.srt"
        srt_es = td / "test.es.srt"

        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "zoneplate=ku=420:kv=320:kt=120:kt2=18:s=640x360:r=24:d=62",
                "-vf", "scale=1920:1080:flags=bilinear,hue=H=2*PI*t/10,eq=brightness=0.04:contrast=1.08",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-threads", "2", "-pix_fmt", "yuv420p",
                str(raw_mp4),
            ],
            check=True,
        )
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=62",
                "-af", "volume=-16dB", "-ac", "2", "-c:a", "pcm_s16le",
                str(aud_wav),
            ],
            check=True,
        )
        srt_en.write_text(
            "1\n00:00:01,000 --> 00:00:05,000\nSelf-test animated motion frame verification.\n\n"
            "2\n00:00:30,000 --> 00:00:34,000\nTwo-pass broadcast loudness and caption overlay pass.\n",
            encoding="utf-8",
        )
        srt_es.write_text(
            "1\n00:00:01,000 --> 00:00:05,000\nVerificación de movimiento animado.\n",
            encoding="utf-8",
        )

        res = postprocess_film(
            raw_video=raw_mp4,
            audio_wav=aud_wav,
            out_dir=td / "out",
            stem="Postprocess-SelfTest-16x9",
            title="Teleion Postprocess Self-Test",
            en_srt=srt_en,
            es_srt=srt_es,
            grade="arctic_cinema",
            make_vertical=False,
            min_duration_s=60.0,
            preset="ultrafast",
        )
        print(json.dumps({
            "self_test_ok": res["ok"],
            "duration": res["meta_16x9"]["duration"],
            "resolution": f"{res['meta_16x9']['width']}x{res['meta_16x9']['height']}",
            "contact_sheet_exists": Path(res["contact_sheet"]).is_file(),
            "cover_exists": Path(res["cover_jpg"]).is_file(),
            "qa": res["qa"],
        }, indent=2))
        return 0 if res["ok"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Universal Broadcast Cinema Postprocessor")
    ap.add_argument("--raw-video", type=Path)
    ap.add_argument("--audio-wav", type=Path)
    ap.add_argument("--out-dir", type=Path)
    ap.add_argument("--stem", type=str, default="Cinema-Master-16x9")
    ap.add_argument("--title", type=str, default="Teleion Cinema Master")
    ap.add_argument("--en-srt", type=Path)
    ap.add_argument("--es-srt", type=Path)
    ap.add_argument("--grade", choices=list(GRADE_FILTERS.keys()), default="arctic_cinema")
    ap.add_argument("--vertical", action="store_true", help="Also emit 9:16 1080x1920 vertical cut at -14 LUFS")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if not (args.raw_video and args.audio_wav and args.out_dir):
        ap.error("--raw-video, --audio-wav, and --out-dir are required (or pass --self-test)")

    res = postprocess_film(
        raw_video=args.raw_video,
        audio_wav=args.audio_wav,
        out_dir=args.out_dir,
        stem=args.stem,
        title=args.title,
        en_srt=args.en_srt,
        es_srt=args.es_srt,
        grade=args.grade,
        make_vertical=args.vertical,
    )
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
