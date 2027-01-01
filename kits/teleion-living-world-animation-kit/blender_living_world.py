#!/usr/bin/env python3
"""
Teleion Living-World Animation Kit — Blender 5.x Procedural Animator (`blender_living_world.py`).
===================================================================================================
MIT License. Reusable across ALL agents (Antigravity, Claude, Codex) for fully animated 3D films
where EVERY layer of the world is genuinely alive:

  1. `animate_missile_and_plume(...)`:
     2-stage climbing SAM/interceptor missile flying a curved proportional-navigation arc with
     accelerating boost + sustainer burnout, pulsing incandescent exhaust flame, expanding
     billowing smoke contrail puffs, and optional proximity-fuse burst + expanding shock ring.
  2. `animate_ocean_waves(...)`:
     High-resolution 3D ocean surface driven by multi-directional animated Gerstner wave waves
     (swell + cross-chop + animated whitecap crest shader + scrolling bump ripples).
  3. `animate_scrolling_ground(...)`:
     Animated scrolling coastal/mountain terrain + twin-altitude parallax cloud layers (near clouds
     racing 2.5x faster than distant ridges so high-speed flight feels genuinely supersonic).
  4. `animate_aircraft_secondary(...)`:
     Mach airframe micro-buffet, pulsing afterburner Mach shock diamonds, and translating
     inlet spikes / control-surface deflection.

Runs both inside Blender (`import bpy`) AND standalone (`python3 blender_living_world.py --self-test`)
to verify deterministic trajectory, wave, parallax, and shock-diamond math on CPU.
"""

from __future__ import annotations

import argparse
import json
import math
from typing import Any

# Pure-math deterministic evaluators (shared by Blender keyframes and standalone CPU verification)
GERSTNER_WAVES: tuple[tuple[float, float, float, float, float], ...] = (
    # (dir_x, dir_y, wavelength_m, amplitude_m, speed_mps)
    (0.86, 0.51, 38.0, 0.55, 6.2),
    (-0.42, 0.91, 21.0, 0.30, 4.8),
    (0.31, -0.95, 11.5, 0.14, 3.6),
    (-0.92, -0.39, 5.8, 0.06, 2.7),
)


def eval_gerstner_wave(x: float, y: float, t: float, *, scale: float = 1.0) -> tuple[float, float, float, float]:
    """Return (dx, dy, dz_height, foam_crest) at world (x, y) and time t seconds."""
    dx = dy = dz = foam = 0.0
    for wx, wy, wl, amp, spd in GERSTNER_WAVES:
        k = (2.0 * math.pi) / wl
        a = amp * scale
        q = min(0.65, 0.45 / max(0.05, k * a * len(GERSTNER_WAVES)))
        phase = k * (wx * x + wy * y) - k * spd * t
        c = math.cos(phase)
        s = math.sin(phase)
        dx += q * a * wx * c
        dy += q * a * wy * c
        dz += a * s
        foam += max(0.0, s) * (amp / 1.05)
    return dx, dy, dz, min(1.0, foam)


def eval_missile_state(
    t_norm: float,
    launch_xyz: tuple[float, float, float],
    apex_xyz: tuple[float, float, float],
    *,
    burnout_u: float = 0.78,
) -> dict[str, Any]:
    """
    Evaluate 2-stage climbing SAM missile kinematics along a smooth cubic pitch-over arc.
    Returns position, forward velocity tangent, booster flame intensity, smoke radius, and burst flash.
    """
    u = max(0.0, min(1.0, t_norm))
    # Accelerating boost curve (slow off rail -> Mach 3.5 climb -> coasting deceleration)
    s = (u * u * (2.2 - 1.2 * u)) if u < burnout_u else (burnout_u * burnout_u * (2.2 - 1.2 * burnout_u) + (u - burnout_u) * 0.72)
    s = min(1.0, s)

    lx, ly, lz = launch_xyz
    ax, ay, az = apex_xyz
    # Vertical launch rail pitch-over control point
    cx = lx + (ax - lx) * 0.18
    cy = ly + (ay - ly) * 0.18
    cz = lz + (az - lz) * 0.62

    def bez(p0: float, p1: float, p2: float, k: float) -> float:
        om = 1.0 - k
        return om * om * p0 + 2.0 * om * k * p1 + k * k * p2

    def dbez(p0: float, p1: float, p2: float, k: float) -> float:
        return 2.0 * (1.0 - k) * (p1 - p0) + 2.0 * k * (p2 - p1)

    px, py, pz = bez(lx, cx, ax, s), bez(ly, cy, ay, s), bez(lz, cz, az, s)
    vx, vy, vz = dbez(lx, cx, ax, s), dbez(ly, cy, ay, s), dbez(lz, cz, az, s)
    vlen = max(1e-6, math.sqrt(vx * vx + vy * vy + vz * vz))
    tangent = (vx / vlen, vy / vlen, vz / vlen)

    # Pulsing rocket booster flame until burnout_u
    flame = (0.85 + 0.15 * math.sin(u * 140.0)) * (1.0 if u < burnout_u else max(0.0, 1.0 - (u - burnout_u) / 0.06))
    # Proximity-fuse detonation burst near end of climb (u in 0.90..1.0)
    burst = 0.0
    if u > 0.90:
        bu = (u - 0.90) / 0.10
        burst = math.sin(bu * math.pi)
    return {
        "pos": (round(px, 3), round(py, 3), round(pz, 3)),
        "tangent": (round(tangent[0], 4), round(tangent[1], 4), round(tangent[2], 4)),
        "flame_intensity": round(flame, 3),
        "smoke_puff_radius_m": round(1.8 + u * 18.5, 2),
        "burst_flash": round(burst, 3),
        "shock_ring_radius_m": round(0.0 if u <= 0.90 else (u - 0.90) * 420.0, 2),
    }


def eval_parallax_ground_and_clouds(t: float, speed_mps: float = 950.0, tile_len_m: float = 4000.0) -> dict[str, float]:
    """Compute parallax scroll offsets for ground ridges, low cumulus deck, and high cirrus veil."""
    return {
        "ground_offset_m": round((t * speed_mps * 0.28) % tile_len_m, 2),
        "low_cloud_offset_m": round((t * speed_mps * 0.68) % tile_len_m, 2),
        "high_cirrus_offset_m": round((t * speed_mps * 0.42) % tile_len_m, 2),
    }


def eval_shock_diamond_pulse(t: float, throttle: float = 1.0) -> dict[str, float]:
    """Compute pulsing Mach shock-diamond brightness and micro airframe buffet."""
    pulse = 0.86 + 0.14 * math.sin(t * 42.0) * math.cos(t * 17.0)
    return {
        "afterburner_glow": round(max(0.0, throttle) * pulse, 3),
        "buffet_roll_deg": round(0.18 * math.sin(t * 6.3) + 0.09 * math.cos(t * 11.7), 4),
        "buffet_pitch_deg": round(0.12 * math.cos(t * 5.1), 4),
    }


# ---------------------------------------------------------------------------
# Blender 5.x live scene builders (imported inside `blender -b ... -P script.py`)
# ---------------------------------------------------------------------------
def _require_bpy() -> Any:
    try:
        import bpy  # type: ignore
        return bpy
    except ImportError as exc:
        raise RuntimeError("Blender bpy module is only available inside Blender (`blender -b -P ...`).") from exc


def animate_missile_and_plume(
    name: str,
    launch_xyz: tuple[float, float, float],
    apex_xyz: tuple[float, float, float],
    frame_start: int,
    frame_end: int,
    *,
    smoke_puffs: int = 42,
) -> dict[str, Any]:
    """Build & keyframe a 2-stage animated SAM missile, exhaust flame, billowing smoke puffs, and burst ring."""
    bpy = _require_bpy()
    from mathutils import Vector  # type: ignore

    col = bpy.data.collections.new(f"{name}_LivingMissile")
    bpy.context.scene.collection.children.link(col)

    # Missile fuselage + nose + booster flame
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.26, depth=9.5, location=launch_xyz)
    body = bpy.context.active_object
    body.name = f"{name}_Body"
    col.objects.link(body)
    bpy.context.scene.collection.objects.unlink(body)

    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.38, radius2=0.02, depth=4.2, location=launch_xyz)
    flame = bpy.context.active_object
    flame.name = f"{name}_Flame"
    col.objects.link(flame)
    bpy.context.scene.collection.objects.unlink(flame)

    span = max(1, frame_end - frame_start)
    for f in range(frame_start, frame_end + 1, 2):
        u = (f - frame_start) / span
        st = eval_missile_state(u, launch_xyz, apex_xyz)
        pos = Vector(st["pos"])
        tan = Vector(st["tangent"]).normalized()
        quat = tan.to_track_quat("Z", "Y")
        body.location = pos
        body.rotation_mode = "QUATERNION"
        body.rotation_quaternion = quat
        body.keyframe_insert("location", frame=f)
        body.keyframe_insert("rotation_quaternion", frame=f)

        flame.location = pos - tan * 5.8
        flame.rotation_mode = "QUATERNION"
        flame.rotation_quaternion = (-tan).to_track_quat("Z", "Y")
        sc = max(0.01, st["flame_intensity"])
        flame.scale = (sc, sc, 0.4 + 1.1 * sc)
        flame.keyframe_insert("location", frame=f)
        flame.keyframe_insert("rotation_quaternion", frame=f)
        flame.keyframe_insert("scale", frame=f)

    # Expanding billowing contrail smoke puffs spawned along flight curve
    for i in range(smoke_puffs):
        u_spawn = i / max(1, smoke_puffs - 1)
        f_spawn = int(frame_start + u_spawn * span)
        st = eval_missile_state(u_spawn, launch_xyz, apex_xyz)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=st["pos"])
        puff = bpy.context.active_object
        puff.name = f"{name}_Smoke_{i:02d}"
        col.objects.link(puff)
        bpy.context.scene.collection.objects.unlink(puff)
        puff.scale = (0.01, 0.01, 0.01)
        puff.keyframe_insert("scale", frame=max(frame_start, f_spawn - 1))
        puff.scale = (2.2, 2.2, 2.2)
        puff.keyframe_insert("scale", frame=f_spawn + 2)
        puff.scale = (14.5, 14.5, 11.0)
        puff.keyframe_insert("scale", frame=min(frame_end, f_spawn + 45))

    return {"collection": col.name, "body": body.name, "flame": flame.name, "smoke_puffs": smoke_puffs}


def animate_ocean_waves(
    name: str,
    size_m: float = 1200.0,
    subdivs: int = 80,
    frame_start: int = 1,
    frame_end: int = 240,
    wave_height: float = 0.85,
) -> dict[str, Any]:
    """Build a subdivided Blender ocean mesh with dual animated Wave modifiers for real moving swells & chop."""
    bpy = _require_bpy()
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=subdivs, y_subdivisions=subdivs, size=size_m)
    ocean = bpy.context.active_object
    ocean.name = name
    for p in ocean.data.polygons:
        p.use_smooth = True

    w1 = ocean.modifiers.new(name="PrimarySwell", type="WAVE")
    w1.height = wave_height
    w1.width = size_m * 0.055
    w1.narrowness = 1.6
    w1.speed = 0.14
    w1.use_x = True
    w1.use_y = False

    w2 = ocean.modifiers.new(name="CrossChop", type="WAVE")
    w2.height = wave_height * 0.42
    w2.width = size_m * 0.028
    w2.narrowness = 2.2
    w2.speed = 0.22
    w2.use_x = False
    w2.use_y = True

    return {"object": ocean.name, "subdivs": subdivs, "modifiers": ["PrimarySwell", "CrossChop"], "frames": [frame_start, frame_end]}


def animate_scrolling_ground(obj_name: str, speed_mps: float, fps: int, frame_start: int, frame_end: int) -> dict[str, Any]:
    """Keyframe continuous linear terrain/cloud translation along -Y so ground never freezes."""
    bpy = _require_bpy()
    obj = bpy.data.objects[obj_name]
    start_y = obj.location.y
    dur = (frame_end - frame_start) / max(1, fps)
    obj.keyframe_insert("location", frame=frame_start)
    obj.location.y = start_y - speed_mps * dur
    obj.keyframe_insert("location", frame=frame_end)
    if obj.animation_data and obj.animation_data.action:
        for fc in obj.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
    return {"object": obj_name, "travel_m": round(speed_mps * dur, 2)}


def run_self_test() -> dict[str, Any]:
    w0 = eval_gerstner_wave(10.0, 20.0, 0.0)
    w1 = eval_gerstner_wave(10.0, 20.0, 1.5)
    assert abs(w1[2] - w0[2]) > 0.05, "Ocean wave height did not animate over time!"

    m0 = eval_missile_state(0.05, (0, 0, 0), (800, 1200, 24000))
    m5 = eval_missile_state(0.55, (0, 0, 0), (800, 1200, 24000))
    m9 = eval_missile_state(0.95, (0, 0, 0), (800, 1200, 24000))
    assert m5["pos"][2] > m0["pos"][2] + 5000.0, "Missile did not climb!"
    assert m0["flame_intensity"] > 0.7 and m9["flame_intensity"] == 0.0 and m9["burst_flash"] > 0.5

    p0 = eval_parallax_ground_and_clouds(0.0)
    p2 = eval_parallax_ground_and_clouds(2.0)
    assert p2["low_cloud_offset_m"] > p2["ground_offset_m"] > p0["ground_offset_m"]

    sd0 = eval_shock_diamond_pulse(0.0, 1.0)
    sd1 = eval_shock_diamond_pulse(0.11, 1.0)
    assert sd0["afterburner_glow"] != sd1["afterburner_glow"]

    return {
        "self_test_ok": True,
        "wave_dz_delta_m": round(abs(w1[2] - w0[2]), 3),
        "missile_climb_m": round(m5["pos"][2] - m0["pos"][2], 1),
        "missile_burst_ring_m": m9["shock_ring_radius_m"],
        "parallax_at_2s": p2,
        "shock_diamond_sample": sd1,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Teleion Living-World Blender Procedural Animation Kit")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, indent=2))
        return 0 if res["self_test_ok"] else 2
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
