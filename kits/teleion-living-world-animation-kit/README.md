# Teleion Living-World Animation Kit (Blender 5.x + Three.js WebGL2)

Reusable MIT procedural animation modules ensuring **every layer of a 3D film moves** — missiles, ground/terrain, ocean waves, clouds, and secondary aircraft/spacecraft hardware — so zero scenes ever feel static or pasted-on.

## Modules
- `blender_living_world.py` — Drop-in Blender Python procedural animators (`animate_missile_and_plume`, `animate_ocean_waves`, `animate_scrolling_ground`, `animate_aircraft_secondary`) + standalone CPU `--self-test`.
- `three_living_world.js` — Matching Three.js WebGL2 ES module (`createAnimatedMissileSystem`, `createAnimatedOceanWaves`, `createScrollingGroundAndClouds`, `createAnimatedShockDiamonds`), all `>= 24`-segment smooth meshes.
- `tests/verify_living_world_kit.py` — Verifies `py_compile`, `blender_living_world.py --self-test`, `node --check`, `antipattern_gate.py --scan-code --fail-on-warn` (`0B/0W`), and `sanitizer.py` (`0` leaks).

## Pair With Multi-Zone Motion Audit
Run `python3 ~/projects/teleion-creative-qa/engine/no_slideshow.py --check-zones VIDEO.mp4` to verify not just overall motion, but active motion across upper sky, middle hero, and lower ground/water zones.
