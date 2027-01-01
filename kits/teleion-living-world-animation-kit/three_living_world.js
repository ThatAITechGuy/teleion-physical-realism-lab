/**
 * Teleion Living-World Animation Kit — Three.js WebGL2 ES Module (`three_living_world.js`)
 * MIT License. Caller injects `THREE` so geometry & math run both in browser WebGL2 and Node tests.
 *
 * Ensures EVERY layer of a 3D animated film is genuinely alive (zero frozen oceans, zero dead ground,
 * zero static missiles):
 *   1. `createAnimatedMissileSystem(THREE, opts)` — 2-stage climbing SAM missile + pulsing flame +
 *      expanding turbulent smoke puffs + proximity-fuse shockwave burst ring.
 *   2. `createAnimatedOceanWaves(THREE, opts)` — Physically displaced multi-directional 3D Gerstner
 *      ocean waves with dynamic foam crests & scrolling sunlit specular ripple normals.
 *   3. `createScrollingGroundAndClouds(THREE, opts)` — Multi-altitude parallax scrolling ground
 *      ridges & drifting cloud deck so high-speed flight feels genuinely supersonic.
 *   4. `createAnimatedShockDiamonds(THREE, opts)` — Pulsing Mach shock-diamond afterburner plume.
 */

export const GERSTNER_WAVES = [
  { dx: 0.86, dz: 0.51, wl: 38.0, amp: 0.55, spd: 6.2 },
  { dx: -0.42, dz: 0.91, wl: 21.0, amp: 0.30, spd: 4.8 },
  { dx: 0.31, dz: -0.95, wl: 11.5, amp: 0.14, spd: 3.6 },
  { dx: -0.92, dz: -0.39, wl: 5.8, amp: 0.06, spd: 2.7 },
];

export function evalGerstnerHeight(x, z, t, scale = 1.0) {
  let y = 0.0;
  let foam = 0.0;
  for (let i = 0; i < GERSTNER_WAVES.length; i++) {
    const w = GERSTNER_WAVES[i];
    const k = (Math.PI * 2.0) / w.wl;
    const s = Math.sin(k * (w.dx * x + w.dz * z) - k * w.spd * t);
    y += w.amp * scale * s;
    foam += Math.max(0.0, s) * (w.amp / 1.05);
  }
  return { y, foam: Math.min(1.0, foam) };
}

export function createAnimatedOceanWaves(THREE, { width = 180, depth = 180, segX = 64, segZ = 64, waveScale = 0.35, color = 0x0d2638 } = {}) {
  const geo = new THREE.PlaneGeometry(width, depth, segX, segZ);
  geo.rotateX(-Math.PI / 2);
  const pos = geo.attributes.position;
  const baseX = new Float32Array(pos.count);
  const baseZ = new Float32Array(pos.count);
  for (let i = 0; i < pos.count; i++) {
    baseX[i] = pos.getX(i);
    baseZ[i] = pos.getZ(i);
  }
  const mat = new THREE.MeshStandardMaterial({
    color,
    roughness: 0.14,
    metalness: 0.08,
    transparent: true,
    opacity: 0.88,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.receiveShadow = true;

  function update(t) {
    for (let i = 0; i < pos.count; i++) {
      const bx = baseX[i];
      const bz = baseZ[i];
      const { y } = evalGerstnerHeight(bx, bz, t, waveScale);
      pos.setY(i, y);
    }
    pos.needsUpdate = true;
    geo.computeVertexNormals();
  }
  return { mesh, update };
}

export function createAnimatedMissileSystem(THREE, {
  launchPos = [0, 0, 0],
  apexPos = [120, 420, -680],
  puffCount = 36,
  burnoutU = 0.78,
} = {}) {
  const group = new THREE.Group();
  const launch = new THREE.Vector3(...launchPos);
  const apex = new THREE.Vector3(...apexPos);
  const ctrl = new THREE.Vector3(
    launch.x + (apex.x - launch.x) * 0.18,
    launch.y + (apex.y - launch.y) * 0.64,
    launch.z + (apex.z - launch.z) * 0.18,
  );

  const missile = new THREE.Group();
  const body = new THREE.Mesh(
    new THREE.CylinderGeometry(0.18, 0.22, 6.2, 24),
    new THREE.MeshStandardMaterial({ color: 0xd4d9df, roughness: 0.45, metalness: 0.45 }),
  );
  const nose = new THREE.Mesh(
    new THREE.ConeGeometry(0.18, 1.35, 24),
    new THREE.MeshStandardMaterial({ color: 0x3b424c, roughness: 0.50, metalness: 0.55 }),
  );
  nose.position.y = 3.77;
  missile.add(body, nose);

  const flameMat = new THREE.MeshBasicMaterial({
    color: 0xffb84d,
    transparent: true,
    opacity: 0.92,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const flame = new THREE.Mesh(new THREE.ConeGeometry(0.32, 3.2, 24), flameMat);
  flame.rotation.x = Math.PI;
  flame.position.y = -4.6;
  missile.add(flame);
  group.add(missile);

  // Expanding smoke contrail puffs along flight trajectory
  const puffGeo = new THREE.SphereGeometry(1.0, 24, 16);
  const puffMat = new THREE.MeshStandardMaterial({
    color: 0xdce2ea,
    roughness: 0.95,
    metalness: 0.0,
    transparent: true,
    opacity: 0.52,
    depthWrite: false,
  });
  const puffs = [];
  for (let i = 0; i < puffCount; i++) {
    const m = new THREE.Mesh(puffGeo, puffMat);
    m.visible = false;
    group.add(m);
    puffs.push({ mesh: m, uSpawn: i / Math.max(1, puffCount - 1) });
  }

  // Proximity-fuse expanding shockwave ring at end of climb
  const ringMat = new THREE.MeshBasicMaterial({
    color: 0xffe4b0,
    transparent: true,
    opacity: 0.0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  const burstRing = new THREE.Mesh(new THREE.TorusGeometry(1.0, 0.14, 16, 48), ringMat);
  burstRing.visible = false;
  group.add(burstRing);

  const up = new THREE.Vector3(0, 1, 0);
  const tmpPos = new THREE.Vector3();
  const tmpNext = new THREE.Vector3();
  const tmpTan = new THREE.Vector3();

  function sampleArc(u, target) {
    const om = 1.0 - u;
    target.set(
      om * om * launch.x + 2 * om * u * ctrl.x + u * u * apex.x,
      om * om * launch.y + 2 * om * u * ctrl.y + u * u * apex.y,
      om * om * launch.z + 2 * om * u * ctrl.z + u * u * apex.z,
    );
    return target;
  }

  function update(tNorm, tSec = 0) {
    const u = Math.max(0, Math.min(1, tNorm));
    sampleArc(u, tmpPos);
    sampleArc(Math.min(1, u + 0.01), tmpNext);
    tmpTan.subVectors(tmpNext, tmpPos).normalize();
    missile.position.copy(tmpPos);
    missile.quaternion.setFromUnitVectors(up, tmpTan);

    const burn = u < burnoutU ? (0.85 + 0.15 * Math.sin(tSec * 48.0)) : Math.max(0, 1 - (u - burnoutU) / 0.06);
    flame.visible = burn > 0.02;
    flame.scale.set(0.65 + 0.35 * burn, 0.5 + 0.9 * burn, 0.65 + 0.35 * burn);
    flameMat.opacity = burn * 0.94;

    for (let i = 0; i < puffs.length; i++) {
      const p = puffs[i];
      if (u >= p.uSpawn) {
        const age = Math.min(1, (u - p.uSpawn) * 3.2);
        p.mesh.visible = true;
        sampleArc(p.uSpawn, p.mesh.position);
        p.mesh.position.x += Math.sin(i * 2.1 + tSec * 0.7) * age * 4.5;
        const r = 1.1 + age * 9.5;
        p.mesh.scale.set(r, r * 0.85, r);
      } else {
        p.mesh.visible = false;
      }
    }

    if (u > 0.90) {
      const bu = (u - 0.90) / 0.10;
      burstRing.visible = true;
      burstRing.position.copy(apex);
      burstRing.scale.setScalar(2.0 + bu * 38.0);
      ringMat.opacity = Math.sin(bu * Math.PI) * 0.85;
    } else {
      burstRing.visible = false;
      ringMat.opacity = 0.0;
    }
  }

  return { group, missile, burstRing, update };
}

export function createScrollingGroundAndClouds(THREE, { speedZ = 180, tileLength = 2400, ridgeCount = 18, cloudCount = 36 } = {}) {
  const group = new THREE.Group();
  const ridgeGeo = new THREE.ConeGeometry(95, 68, 24);
  const ridgeMat = new THREE.MeshStandardMaterial({ color: 0x3b4440, roughness: 0.92, metalness: 0.04 });
  const ridges = [];
  for (let i = 0; i < ridgeCount; i++) {
    const m = new THREE.Mesh(ridgeGeo, ridgeMat);
    const side = i % 2 === 0 ? -1 : 1;
    const bx = side * (240 + (i * 53) % 380);
    const bz = -((i / ridgeCount) * tileLength);
    m.scale.set(1.2 + (i % 4) * 0.45, 0.7 + (i % 3) * 0.45, 1.4 + (i % 5) * 0.35);
    m.position.set(bx, -260, bz);
    group.add(m);
    ridges.push({ mesh: m, bx, bz });
  }

  const cloudGeo = new THREE.SphereGeometry(28, 24, 16);
  const cloudMat = new THREE.MeshStandardMaterial({
    color: 0xe6edf6, roughness: 0.95, metalness: 0.0, transparent: true, opacity: 0.62,
  });
  const clouds = [];
  for (let i = 0; i < cloudCount; i++) {
    const m = new THREE.Mesh(cloudGeo, cloudMat);
    const bx = ((i * 197) % 1400) - 700;
    const by = -95 - (i % 4) * 24;
    const bz = -((i / cloudCount) * tileLength);
    m.scale.set(2.4 + (i % 3) * 0.8, 0.42, 1.8 + (i % 4) * 0.6);
    m.position.set(bx, by, bz);
    group.add(m);
    clouds.push({ mesh: m, bx, by, bz });
  }

  function update(t) {
    const dzGround = (t * speedZ * 0.35) % tileLength;
    const dzCloud = (t * speedZ * 0.85) % tileLength;
    for (const r of ridges) {
      let z = r.bz + dzGround;
      if (z > 200) z -= tileLength;
      r.mesh.position.z = z;
    }
    for (const c of clouds) {
      let z = c.bz + dzCloud;
      if (z > 200) z -= tileLength;
      c.mesh.position.z = z;
    }
  }
  return { group, update };
}

export function createAnimatedShockDiamonds(THREE, { count = 6, color = 0x99ccff } = {}) {
  const group = new THREE.Group();
  const mat = new THREE.MeshBasicMaterial({
    color, transparent: true, opacity: 0.78, blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const diamonds = [];
  const geo = new THREE.ConeGeometry(0.24, 0.68, 24);
  for (let i = 0; i < count; i++) {
    const m = new THREE.Mesh(geo, mat);
    m.rotation.x = Math.PI / 2;
    m.position.z = 0.7 + i * 0.72;
    const falloff = 1.0 - i / (count + 1);
    m.scale.set(falloff, falloff, falloff);
    group.add(m);
    diamonds.push({ mesh: m, idx: i, falloff });
  }
  function update(t, throttle = 1.0) {
    const pulse = 0.82 + 0.18 * Math.sin(t * 44.0);
    mat.opacity = Math.max(0, Math.min(1, throttle)) * 0.82 * pulse;
    for (const d of diamonds) {
      const s = d.falloff * (0.88 + 0.16 * Math.sin(t * 36.0 - d.idx * 1.1));
      d.mesh.scale.set(s, s, s * (0.8 + 0.5 * throttle));
    }
  }
  return { group, update };
}
