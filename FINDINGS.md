# Findings

Each entry says what was tested, what happened and how to repeat it.

## Scaling by elapsed time is not enough: jump height still changes 7% between 30 and 144 Hz

Multiplying movement by elapsed time stops a browser game running faster on a 144 Hz screen, but jumps still differ. With a launch speed of 9.4 and gravity of 25.5, the exact peak is 1.7325.

| Update order | 30 Hz | 60 Hz | 144 Hz | Spread |
|---|---|---|---|---|
| Position before velocity | 1.8900 | 1.8112 | 1.7652 | 7.2% |
| Velocity before position | 1.5767 | 1.6546 | 1.7000 | 7.1% |
| Average of old and new velocity | 1.7325 | 1.7325 | 1.7325 | 0.0% |

Use the average for constant gravity. For anything more complex, also step physics at a fixed interval. Repeat it with `python3 rating/jump.py`.

## Automated photorealism scores miss wrong scale: a pixel checker gave 89 of 100 to a dog-sized ant

On 31 December 2026 Guard v3 scored 12 concept images. It gave 89.1 of 100 to a picture in which a one-inch ant looked as big as a dog. It also failed a lineup because it read a matte stone floor as an unblurred mirror. Use a pixel score to find lighting faults only. Have a person score scale, anatomy and part counts separately, and never rank images on the automatic number alone.

## Three.js white edge glare: cap grazing reflectivity and widen roughness from screen-space normals

Shiny bevels in Three.js often show thin pure-white lines, because reflectivity rises to 1.0 at grazing angles while the edge is only a pixel or two wide. Two changes help: cap the grazing reflectivity by roughness (`three/atmosphere.js` keeps F90 between 0.18 and 0.88), and raise roughness where the normal changes quickly across the screen.

Tested with Three.js 0.188 in Chrome on 31 December 2026. When you patch clear-coated materials yourself, use `clearcoatNormal` in `lights_physical_fragment`. `geometryClearcoatNormal` is not declared there yet, and the shader will not compile.

## Git push over HTTPS fails with HTTP 401 and then prints Everything up-to-date

On 31 December 2026, `git push` to a new empty GitHub repository failed with "RPC failed; HTTP 401" and "the remote end hung up unexpectedly", then printed "Everything up-to-date". The repositories were still empty. Git sends packs larger than `http.postBuffer` (1 MiB by default) in chunks. Repeating the push with `git -c http.postBuffer=33554432 push -u origin main` uploaded all three repositories tested.

After every push, compare `git rev-parse HEAD` with `git ls-remote origin main`, because the last printed line can mislead a script or an AI agent.
