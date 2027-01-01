# Teleion Video QA, Anti-Slideshow & Pillow RGBA Caption Kit (MIT)

Pure-Python video quality gate and FFmpeg postprocessing kit built to stop fake photo slideshows, frozen sky/ground zones, choppy low-FPS captures, mispronounced neural narration, broken captions, and Homebrew FFmpeg `libass`/`-shortest` truncation traps.

## Included Modules
1. **`no_slideshow.py` (v2 — Pure Stdlib + NumPy):**
   - 4-DOF Gauss-Newton similarity-warp detector catching Ken Burns zoom/pan/translate slideshows over static PNGs.
   - Contiguous-still-run blocker (`>= 2` consecutive still intervals), unique-FPS check (`>= 18` unique fps), recursive `--check-manifest`, and 3-band `--check-zones` (`upper_sky`, `middle_hero`, `lower_ground_water`) so sky and ocean/ground must actually animate.
2. **`video_constraint_engine.py` (`CON-01..CON-07`):**
   - Deterministic duration (`>= 60.0s`), neural-TTS pronunciation normalization (`--normalize-tts`), sentence-break caption validation (`--check-captions`, preventing two-sentence joins), and plain-English public-copy checks.
3. **`postprocess_cinema.py` (Pillow RGBA Subtitle Engine):**
   - Solves Homebrew macOS FFmpeg builds missing `libass`/`drawtext` AND avoids `-shortest` silent truncation by rendering crisp borderless RGBA subtitle PNG overlays (`overlay=0:H-h:eof_action=pass:repeatlast=1`) with explicit `-t <duration>` mastering for both 16:9 and 9:16 cuts.

## Quick Verification
```bash
python3 -B no_slideshow.py --self-test
python3 -B video_constraint_engine.py --self-test
python3 -B postprocess_cinema.py --self-test
```
