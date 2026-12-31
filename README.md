# Teleion Physical Realism Lab

Tools and rules for making real-time 3D look less like computer graphics.

![Fluted glass test](renders/p1_fluted_glass_pavilion.png)

| Part | What it is |
|---|---|
| `guard_v3` | Scores a render from 0 to 100 and names what looks wrong: white edge glare, clipped highlights, mirror-like floors, paper-thin glass, objects that float |
| `optics` | JavaScript helpers for thick glass, glare, lens angles and highlight roll-off |
| `PLAYBOOK.md` | Six rules behind the checks, with thresholds and shader code |

## Try it

```bash
pip install numpy pillow
npm test
python3 guard_v3/guard_v3_physical_realism.py --image your-render.png
```

You need Node 20 or newer and Python 3.10 or newer.

## What the score can't see

The checker reads pixel statistics. It does not know what is in the picture. On our own concept art it gave 89 to an image where a one-inch ant looked as big as a dog, and it marked down a matte stone floor as a mirror. Use it to catch lighting faults, then have a person check scale, anatomy and composition.

The scenes in `renders` came from a separate Three.js project that is not included here.

MIT licence.
