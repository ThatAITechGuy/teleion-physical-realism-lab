/**
 * Unified Best-of-A+B+C Winning Stack Core (`cinema_core_v2.js`)
 * ==============================================================
 * Zero-search-latency fusion of proven winning primitives from the 3-Arm Ablation Benchmark:
 *  - Arm A: Sweeping curved coastal spline highway (zero abrupt cutoff) + dual-landmark mirror
 *           composition & authentic ALVIN-style tapered bathyscaphe aerodynamics.
 *  - Arm B: Real CAD (m4.glb + occlusion.bin), 2K Poly Haven PBR, CC0 photogrammetry assets,
 *           full landmark completeness (recessed overpass + recessed headland lighthouse),
 *           strict spatial clearance guards, and Kodak 2383 film finishing.
 *  - Arm C: 3-tap stochastic Hex-Tile UV anti-tiling (16x anisotropy), Whiteout world-space
 *           triplanar mapping, THREE.AgXToneMapping, GPU dFdx/dFdy LEADR + Lagarde Specular AO,
 *           sine-free fract hashes, Fresnel volumetric light cones, shared-DepthTexture r188
 *           HardwareGTAOPass + Dual-Depth Spectral Beer-Lambert underwater scattering, and
 *           InstancedMesh lean draw-call batching (< 110 draws).
 */

import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { Pass, FullScreenQuad } from 'three/addons/postprocessing/Pass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

export const TWO_PI = Math.PI * 2.0;

/** CPU phase wrapper to [0, 2*PI) preventing GLSL float drift. */
export function wrapPhase(timeSec, speed = 1.0) {
  const raw = timeSec * speed;
  return ((raw % TWO_PI) + TWO_PI) % TWO_PI;
}

export function smoothstep(e0, e1, x) {
  const t = Math.max(0.0, Math.min(1.0, (x - e0) / (e1 - e0)));
  return t * t * (3.0 - 2.0 * t);
}

/** Sine-free fract-multiply hash (identical precision family to GLSL hash12/hash13). */
export function hash2SineFree(x, y) {
  let px = (x * 0.1031) % 1;
  let py = (y * 0.1031) % 1;
  let pz = (x * 0.1031) % 1;
  if (px < 0) px += 1;
  if (py < 0) py += 1;
  if (pz < 0) pz += 1;
  const d = px * (py + 33.33) + py * (pz + 33.33) + pz * (px + 33.33);
  px += d; py += d; pz += d;
  const res = (px + py) * pz;
  return res - Math.floor(res);
}

export function tileableValueNoise(u, v, freq) {
  const x = u * freq, y = v * freq;
  const x0 = Math.floor(x), y0 = Math.floor(y);
  const fx = x - x0, fy = y - y0;
  const sx = fx * fx * (3.0 - 2.0 * fx);
  const sy = fy * fy * (3.0 - 2.0 * fy);
  const mod = (a) => ((a % freq) + freq) % freq;
  const p00 = hash2SineFree(mod(x0), mod(y0));
  const p10 = hash2SineFree(mod(x0 + 1), mod(y0));
  const p01 = hash2SineFree(mod(x0), mod(y0 + 1));
  const p11 = hash2SineFree(mod(x0 + 1), mod(y0 + 1));
  return (p00 + (p10 - p00) * sx) * (1.0 - sy) + (p01 + (p11 - p01) * sx) * sy;
}

export function fbmTileable(u, v, baseFreq, octaves) {
  let sum = 0.0, amp = 0.5, freq = baseFreq, norm = 0.0;
  for (let i = 0; i < octaves; i++) {
    sum += amp * tileableValueNoise(u, v, freq);
    norm += amp;
    amp *= 0.5;
    freq *= 2;
  }
  return sum / norm;
}

/** Anti-Perlin Worley (F2 - F1) cellular pillow-basalt height evaluator on CPU. */
export function worleyF2MinusF1(x, z) {
  const ix = Math.floor(x), iz = Math.floor(z);
  const fx = x - ix, fz = z - iz;
  let d1 = 9.0, d2 = 9.0;
  for (let dz = -1; dz <= 1; dz++) {
    for (let dx = -1; dx <= 1; dx++) {
      const cx = ix + dx, cz = iz + dz;
      const rx = hash2SineFree(cx * 1.13 + 7.1, cz * 1.71 + 3.7);
      const rz = hash2SineFree(cx * 2.17 + 19.3, cz * 0.89 + 11.9);
      const vx = dx + rx - fx;
      const vz = dz + rz - fz;
      const d = Math.hypot(vx, vz);
      if (d < d1) { d2 = d1; d1 = d; }
      else if (d < d2) { d2 = d; }
    }
  }
  return Math.max(0.0, Math.min(1.0, d2 - d1));
}

/** Strict Linear vs sRGB PBR texture configurator with 16x anisotropic mipmaps. */
export function configureTexture(tex, {
  isColor = false,
  repeatX = 1,
  repeatY = 1,
  anisotropy = 16,
} = {}) {
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeatX, repeatY);
  tex.colorSpace = isColor ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  tex.generateMipmaps = true;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.anisotropy = anisotropy;
  tex.needsUpdate = true;
  return tex;
}

/** Bilinear CPU height sampler from loaded Poly Haven 2K/1K displacement images. */
export function buildBilinearHeightSampler(image, sampleSize = 512) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = sampleSize;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(image, 0, 0, sampleSize, sampleSize);
  const data = ctx.getImageData(0, 0, sampleSize, sampleSize).data;
  return (u, v) => {
    const fu = ((u % 1) + 1) % 1;
    const fv = ((v % 1) + 1) % 1;
    const x = fu * sampleSize, y = fv * sampleSize;
    const x0 = Math.floor(x) % sampleSize, y0 = Math.floor(y) % sampleSize;
    const x1 = (x0 + 1) % sampleSize, y1 = (y0 + 1) % sampleSize;
    const tx = x - Math.floor(x), ty = y - Math.floor(y);
    const h00 = data[(y0 * sampleSize + x0) * 4] / 255;
    const h10 = data[(y0 * sampleSize + x1) * 4] / 255;
    const h01 = data[(y1 * sampleSize + x0) * 4] / 255;
    const h11 = data[(y1 * sampleSize + x1) * 4] / 255;
    return (h00 * (1 - tx) + h10 * tx) * (1 - ty) + (h01 * (1 - tx) + h11 * tx) * ty;
  };
}

/** Linear tangent-space micro-detail normal map generator (flake, brushed, basalt, concrete). */
export function createMicroNormalTexture(size = 512, repeat = 18, mode = 'flake') {
  const data = new Uint8Array(size * size * 4);
  const heights = new Float32Array(size * size);
  for (let y = 0; y < size; y++) {
    const v = y / size;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      let h;
      if (mode === 'brushed') {
        h = fbmTileable(u, v, 6, 3) * 0.35 + tileableValueNoise(u * 0.25, v * 3.5, 32) * 0.45 + hash2SineFree(x * 0.7, y * 2.3) * 0.20;
      } else if (mode === 'basalt') {
        h = fbmTileable(u, v, 10, 4) * 0.62 + tileableValueNoise(u + 0.13, v + 0.27, 48) * 0.38;
      } else if (mode === 'concrete') {
        h = fbmTileable(u, v, 12, 4) * 0.56 + hash2SineFree(x * 1.13, y * 1.71) * 0.44;
      } else {
        h = fbmTileable(u, v, 8, 3) * 0.52 + hash2SineFree(x * 1.37, y * 1.91) * 0.48;
      }
      heights[y * size + x] = h;
    }
  }
  const strength = mode === 'basalt' ? 1.55 : mode === 'concrete' ? 1.25 : mode === 'brushed' ? 0.95 : 0.68;
  for (let y = 0; y < size; y++) {
    const yp = (y + 1) % size;
    for (let x = 0; x < size; x++) {
      const xp = (x + 1) % size;
      const hC = heights[y * size + x];
      const dx = (hC - heights[y * size + xp]) * strength;
      const dy = (hC - heights[yp * size + x]) * strength;
      const nz = Math.sqrt(Math.max(0.05, 1.0 - dx * dx - dy * dy));
      const idx = (y * size + x) * 4;
      data[idx + 0] = Math.round((dx * 0.5 + 0.5) * 255);
      data[idx + 1] = Math.round((dy * 0.5 + 0.5) * 255);
      data[idx + 2] = Math.round((nz * 0.5 + 0.5) * 255);
      data[idx + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeat, repeat);
  tex.colorSpace = THREE.NoColorSpace;
  tex.generateMipmaps = true;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.needsUpdate = true;
  return tex;
}

/** 3-Tap Stochastic Hex-Tile UV Anti-Tiling GLSL Helpers (Arm C winning anti-flatness engine). */
export const GLSL_HEX_TILING_HELPERS = /* glsl */ `
vec2 hexHash22(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.xx + p3.yz) * p3.zy);
}
void computeHexTileWeights(vec2 uv, out vec2 uv1, out vec2 uv2, out vec2 uv3, out vec3 w) {
  const mat2 gridToSkewed = mat2(1.0, -0.57735027, 0.0, 1.15470054);
  vec2 skewed = gridToSkewed * (uv * 3.4641016);
  vec2 baseId = floor(skewed);
  vec3 temp = vec3(fract(skewed), 0.0);
  temp.z = 1.0 - temp.x - temp.y;
  vec2 v1, v2, v3;
  if (temp.z > 0.0) {
    w = vec3(temp.z, temp.y, temp.x);
    v1 = baseId; v2 = baseId + vec2(0.0, 1.0); v3 = baseId + vec2(1.0, 0.0);
  } else {
    w = vec3(-temp.z, 1.0 - temp.y, 1.0 - temp.x);
    v1 = baseId + vec2(1.0, 1.0); v2 = baseId + vec2(1.0, 0.0); v3 = baseId + vec2(0.0, 1.0);
  }
  w = pow(max(w, vec3(0.0001)), vec3(4.5));
  w /= (w.x + w.y + w.z);
  uv1 = uv + hexHash22(v1);
  uv2 = uv + hexHash22(v2);
  uv3 = uv + hexHash22(v3);
}
vec4 sampleHexTex(sampler2D tex, vec2 uv) {
  vec2 uv1, uv2, uv3; vec3 w;
  computeHexTileWeights(uv, uv1, uv2, uv3, w);
  vec2 ddx = dFdx(uv), ddy = dFdy(uv);
  return textureGrad(tex, uv1, ddx, ddy) * w.x
       + textureGrad(tex, uv2, ddx, ddy) * w.y
       + textureGrad(tex, uv3, ddx, ddy) * w.z;
}
`;

/** Whiteout World-Space Triplanar Sampler GLSL Helpers (eliminates UV stretch on cliffs & chimneys). */
export const GLSL_TRIPLANAR_HELPERS = /* glsl */ `
vec3 triplanarBlendWeights(vec3 nW) {
  vec3 w = pow(abs(normalize(nW)), vec3(6.0));
  return w / max(w.x + w.y + w.z, 1e-4);
}
vec4 sampleTriplanar(sampler2D tex, vec3 wp, vec3 w, float scale) {
  return texture2D(tex, wp.zy * scale) * w.x
       + texture2D(tex, wp.xz * scale) * w.y
       + texture2D(tex, wp.xy * scale) * w.z;
}
vec3 sampleTriplanarNormalPerturb(sampler2D norTex, vec3 wp, vec3 nW, vec3 w, float scale, float strength) {
  vec3 tx = texture2D(norTex, wp.zy * scale).xyz * 2.0 - 1.0;
  vec3 ty = texture2D(norTex, wp.xz * scale).xyz * 2.0 - 1.0;
  vec3 tz = texture2D(norTex, wp.xy * scale).xyz * 2.0 - 1.0;
  // Whiteout swizzle blend
  vec3 nx = vec3(nW.x, tx.y + nW.y, tx.x + nW.z);
  vec3 ny = vec3(ty.x + nW.x, nW.y, ty.y + nW.z);
  vec3 nz = vec3(tz.x + nW.x, tz.y + nW.y, nW.z);
  vec3 blended = normalize(nx * w.x + ny * w.y + nz * w.z);
  return normalize(mix(nW, blended, clamp(strength, 0.0, 1.0)));
}
`;

/**
 * Unified PBR Enhancement Injector:
 *  - Optional 3-tap Hex-Tile replacement for diffuse/roughness/normal maps
 *  - Optional world-space micro-detail normal perturbation
 *  - GPU dFdx/dFdy LEADR specular roughness broadening
 *  - Lagarde Specular Ambient Occlusion (prevents grazing specular leak in crevices)
 *  - Optional custom GLSL color/roughness/dither snippets
 */
export function attachWinningPbrStack(material, {
  leadrStrength = 0.52,
  specAoBias = 0.90,
  hexTileScale = 0.0,
  triplanarScale = 0.0,
  microNormal = null,
  microScale = 0.24,
  microRepeat = 16.0,
  extraUniforms = null,
  extraHeader = '',
  extraColorCode = '',
  extraRoughnessCode = '',
  extraDitherCode = '',
  cacheTag = 'win',
} = {}) {
  const prevCompile = material.onBeforeCompile;
  material.onBeforeCompile = (shader, renderer) => {
    if (prevCompile) prevCompile(shader, renderer);
    if (extraUniforms) {
      for (const [k, v] of Object.entries(extraUniforms)) shader.uniforms[k] = v;
    }
    if (microNormal) {
      shader.uniforms.uMicroNorV2 = { value: microNormal };
      shader.uniforms.uMicroScaleV2 = { value: microScale };
      shader.uniforms.uMicroRepeatV2 = { value: microRepeat };
    }

    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `#include <common>\nvarying vec3 vWinWPos;\nvarying vec3 vWinWNorm;`)
      .replace(
        '#include <worldpos_vertex>',
        `#include <worldpos_vertex>
        vWinWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
        vWinWNorm = normalize(mat3(modelMatrix) * objectNormal);`
      );

    let hdr = `
      varying vec3 vWinWPos;
      varying vec3 vWinWNorm;
      ${hexTileScale > 0 ? GLSL_HEX_TILING_HELPERS : ''}
      ${triplanarScale > 0 ? GLSL_TRIPLANAR_HELPERS : ''}
      ${microNormal ? 'uniform sampler2D uMicroNorV2; uniform float uMicroScaleV2, uMicroRepeatV2;' : ''}
      ${extraHeader}
    `;
    shader.fragmentShader = shader.fragmentShader.replace('#include <common>', `#include <common>\n${hdr}`);

    if (hexTileScale > 0) {
      shader.fragmentShader = shader.fragmentShader
        .replace(
          '#include <map_fragment>',
          `#ifdef USE_MAP
            vec2 _hexUv = vWinWPos.xz * ${hexTileScale.toFixed(4)};
            vec4 sampledDiffuseColor = sampleHexTex( map, _hexUv );
            diffuseColor *= sampledDiffuseColor;
          #endif`
        )
        .replace(
          '#include <roughnessmap_fragment>',
          `float roughnessFactor = roughness;
          #ifdef USE_ROUGHNESSMAP
            vec4 texelRoughness = sampleHexTex( roughnessMap, vWinWPos.xz * ${hexTileScale.toFixed(4)} );
            roughnessFactor *= texelRoughness.g;
          #endif`
        );
    } else if (triplanarScale > 0) {
      shader.fragmentShader = shader.fragmentShader
        .replace(
          '#include <map_fragment>',
          `#ifdef USE_MAP
            vec3 _tw = triplanarBlendWeights(vWinWNorm);
            vec4 sampledDiffuseColor = sampleTriplanar( map, vWinWPos, _tw, ${triplanarScale.toFixed(4)} );
            diffuseColor *= sampledDiffuseColor;
          #endif`
        )
        .replace(
          '#include <roughnessmap_fragment>',
          `float roughnessFactor = roughness;
          #ifdef USE_ROUGHNESSMAP
            vec3 _twR = triplanarBlendWeights(vWinWNorm);
            vec4 texelRoughness = sampleTriplanar( roughnessMap, vWinWPos, _twR, ${triplanarScale.toFixed(4)} );
            roughnessFactor *= texelRoughness.g;
          #endif`
        );
    }

    if (extraColorCode) {
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <color_fragment>',
        `#include <color_fragment>\n${extraColorCode}`
      );
    }
    if (extraRoughnessCode) {
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <roughnessmap_fragment>',
        `#include <roughnessmap_fragment>\n${extraRoughnessCode}`
      );
    }

    const microSnip = microNormal ? `
      {
        vec2 _muv = vWinWPos.xz * (uMicroRepeatV2 * 0.16) + vWinWPos.xy * (uMicroRepeatV2 * 0.10);
        vec3 _mn = texture2D(uMicroNorV2, _muv).xyz * 2.0 - 1.0;
        normal = normalize(normal + vec3(_mn.x, _mn.y, 0.0) * uMicroScaleV2);
      }
    ` : '';

    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <normal_fragment_maps>',
        `#include <normal_fragment_maps>
        ${microSnip}
        {
          vec3 _dndu = dFdx( normal );
          vec3 _dndv = dFdy( normal );
          float _leadrVar = clamp( dot( _dndu, _dndu ) + dot( _dndv, _dndv ), 0.0, 0.30 );
          roughnessFactor = sqrt( clamp( roughnessFactor * roughnessFactor + _leadrVar * ${leadrStrength.toFixed(3)}, 0.004, 0.98 ) );
        }`
      )
      .replace(
        '#include <aomap_fragment>',
        `#include <aomap_fragment>
        {
          float _ndv = max( dot( normal, geometryViewDir ), 0.001 );
          float _aoEst = 1.0;
          #ifdef USE_AOMAP
            _aoEst = ( texture2D( aoMap, vAoMapUv ).r - 1.0 ) * aoMapIntensity + 1.0;
          #endif
          #ifdef USE_COLOR
            _aoEst *= clamp( vColor.r, 0.14, 1.0 );
          #endif
          float _specAO = clamp( pow( _ndv + _aoEst, exp2( -16.0 * roughnessFactor - 1.0 ) ) - 1.0 + _aoEst, 0.06, 1.0 );
          reflectedLight.indirectSpecular *= mix( 1.0, _specAO, ${specAoBias.toFixed(3)} );
        }`
      );

    if (extraDitherCode) {
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <dithering_fragment>',
        `${extraDitherCode}\n#include <dithering_fragment>`
      );
    }
  };
  material.customProgramCacheKey = () => `winv2_${cacheTag}_${leadrStrength}_${hexTileScale}_${triplanarScale}_${microNormal ? 1 : 0}`;
  return material;
}

/** Smooth double-sided Fresnel Volumetric Light Cone (zero hard cone edges). */
export function createVolumetricBeamCone({
  topRadius = 0.09,
  bottomRadius = 2.5,
  length = 12.0,
  color = 0xffe4be,
  opacity = 0.18,
  fresnelPower = 2.1,
  noiseScale = 1.5,
} = {}) {
  const geo = new THREE.CylinderGeometry(topRadius, bottomRadius, length, 32, 12, true);
  geo.translate(0, -length * 0.5, 0);
  geo.rotateX(Math.PI * 0.5);
  const uniforms = {
    uColor: { value: new THREE.Color(color) },
    uOpacity: { value: opacity },
    uTime: { value: 0.0 },
    uLength: { value: length },
    uFresnelPower: { value: fresnelPower },
    uNoiseScale: { value: noiseScale },
  };
  const mat = new THREE.ShaderMaterial({
    uniforms, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
    vertexShader: `
      varying vec3 vNormalW, vWorldPos; varying float vAxial;
      uniform float uLength;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vNormalW = normalize(mat3(modelMatrix) * normal);
        vAxial = clamp(-position.z / max(uLength, 0.001), 0.0, 1.0);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      precision highp float;
      uniform vec3 uColor; uniform float uOpacity, uTime, uFresnelPower, uNoiseScale;
      varying vec3 vNormalW, vWorldPos; varying float vAxial;
      float hash13(vec3 p3) { p3 = fract(p3 * 0.1031); p3 += dot(p3, p3.zyx + 31.32); return fract((p3.x + p3.y) * p3.z); }
      float vn3(vec3 p) {
        vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(mix(hash13(i), hash13(i+vec3(1,0,0)), f.x), mix(hash13(i+vec3(0,1,0)), hash13(i+vec3(1,1,0)), f.x), f.y),
          mix(mix(hash13(i+vec3(0,0,1)), hash13(i+vec3(1,0,1)), f.x), mix(hash13(i+vec3(0,1,1)), hash13(i+vec3(1,1,1)), f.x), f.y),
          f.z
        );
      }
      void main() {
        vec3 V = normalize(cameraPosition - vWorldPos);
        float edge = pow(max(abs(dot(normalize(vNormalW), V)), 0.0001), uFresnelPower);
        float nearFade = smoothstep(0.0, 0.10, vAxial);
        float farFade = pow(max(1.0 - vAxial, 0.0001), 2.2) * smoothstep(0.98, 0.78, vAxial);
        float axial = nearFade * farFade;
        vec3 p = vWorldPos * uNoiseScale + vec3(0.0, -uTime * 0.30, uTime * 0.16);
        float dust = 0.68 + 0.32 * (vn3(p) * 0.65 + vn3(p * 2.2 + 3.7) * 0.35);
        float a = edge * axial * dust * uOpacity;
        if (a < 0.002) discard;
        gl_FragColor = vec4(uColor * (1.15 + 0.35 * (1.0 - vAxial)), a);
      }
    `,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.renderOrder = 10;
  mesh.frustumCulled = false;
  return { mesh, uniforms };
}

/** Sweeping Curved Coastal Highway Spine (Arm A framing continuity — zero abrupt horizon cutoff!). */
export function evalCurvedRoadCenter(z) {
  // Straight through hero M4 foreground (z in [-4, +12]), then sweeps gracefully left into coastal headland
  const curveT = smoothstep(-5.0, -110.0, z);
  const backT = smoothstep(10.0, 40.0, z);
  return -24.5 * Math.pow(curveT, 1.65) + 4.2 * Math.pow(backT, 1.5);
}

export function evalCurvedRoadTangentX(z) {
  const dz = 0.25;
  return (evalCurvedRoadCenter(z - dz) - evalCurvedRoadCenter(z + dz)) / (2.0 * dz);
}

/** Spatial clearance verifier ensuring ZERO roadside boulders clip guardrail/roadway. */
export function verifyBoulderGuardrailClearance(boulders, roadHalfWidth = 5.45, minClearance = 0.45) {
  const collisions = [];
  let minObserved = 999.0;
  for (const b of boulders) {
    const cx = evalCurvedRoadCenter(b.z);
    const distFromCenter = Math.abs(b.x - cx);
    const clearance = distFromCenter - roadHalfWidth - (b.radius || 0.8);
    minObserved = Math.min(minObserved, clearance);
    if (clearance < minClearance) {
      collisions.push({ name: b.name || 'boulder', x: b.x, z: b.z, clearance_m: Number(clearance.toFixed(3)) });
    }
  }
  return {
    collision_count: collisions.length,
    collisions,
    min_guardrail_boulder_clearance_m: Number((minObserved === 999.0 ? 2.0 : minObserved).toFixed(3)),
  };
}

/** WebGL2 r188 Shared-DepthTexture Horizon GTAO Pass with Jimenez Multi-Bounce. */
export class HardwareGTAOPass extends Pass {
  constructor(scene, camera, width, height, {
    excludeDuringDepthPass = [],
    radius = 0.74,
    intensity = 1.28,
    fadeEnd = 52.0,
  } = {}) {
    super();
    this.scene = scene;
    this.camera = camera;
    this.excludeDuringDepthPass = excludeDuringDepthPass;
    this.depthTarget = new THREE.WebGLRenderTarget(width, height, {
      minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter,
      type: THREE.UnsignedByteType, depthBuffer: true, stencilBuffer: false,
    });
    this.depthTarget.depthTexture = new THREE.DepthTexture(width, height);
    this.depthTarget.depthTexture.type = THREE.UnsignedIntType;
    this.depthTarget.depthTexture.format = THREE.DepthFormat;
    this.depthOnlyMat = new THREE.MeshBasicMaterial({ colorWrite: false, depthWrite: true, depthTest: true, side: THREE.DoubleSide });

    this.uniforms = {
      tDiffuse: { value: null },
      tDepth: { value: this.depthTarget.depthTexture },
      uResolution: { value: new THREE.Vector2(width, height) },
      uProjInv: { value: new THREE.Matrix4() },
      uProj: { value: new THREE.Matrix4() },
      uRadius: { value: radius },
      uIntensity: { value: intensity },
      uBias: { value: 0.024 },
      uFadeEnd: { value: fadeEnd },
    };
    this.material = new THREE.ShaderMaterial({
      uniforms: this.uniforms, depthTest: false, depthWrite: false,
      vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
      fragmentShader: `
        precision highp float;
        uniform sampler2D tDiffuse, tDepth;
        uniform vec2 uResolution;
        uniform mat4 uProjInv, uProj;
        uniform float uRadius, uIntensity, uBias, uFadeEnd;
        varying vec2 vUv;
        vec3 viewPos(vec2 uv){ float d = texture2D(tDepth, uv).r; vec4 v = uProjInv * vec4(uv*2.0-1.0, d*2.0-1.0, 1.0); return v.xyz / max(v.w, 1e-5); }
        vec3 viewNormal(vec2 uv, vec3 pC, vec2 tx){
          vec3 pR = viewPos(uv+vec2(tx.x,0.0)), pL = viewPos(uv-vec2(tx.x,0.0));
          vec3 pU = viewPos(uv+vec2(0.0,tx.y)), pD = viewPos(uv-vec2(0.0,tx.y));
          vec3 dx = abs(pR.z-pC.z)<abs(pL.z-pC.z)?(pR-pC):(pC-pL);
          vec3 dy = abs(pU.z-pC.z)<abs(pD.z-pC.z)?(pU-pC):(pC-pD);
          return normalize(cross(dx, dy));
        }
        float ign(vec2 px){ return fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715)))); }
        vec3 multiBounce(float vis, vec3 alb){
          vec3 a = 2.0404*alb-0.3324, b = -4.7951*alb+0.6417, c = 2.7552*alb+0.6903;
          return max(vec3(vis), ((vis*a+b)*vis+c)*vis);
        }
        void main(){
          vec4 col = texture2D(tDiffuse, vUv);
          if (texture2D(tDepth, vUv).r >= 0.99985) { gl_FragColor = col; return; }
          vec3 pC = viewPos(vUv); float dist = -pC.z;
          if (dist > uFadeEnd) { gl_FragColor = col; return; }
          vec2 tx = 1.0 / uResolution; vec3 nC = viewNormal(vUv, pC, tx);
          float n = ign(gl_FragCoord.xy), baseA = n * 6.2831853;
          vec2 radUv = clamp((uRadius * uProj[1][1] * 0.5 * uResolution.y) / max(dist, 0.45), 4.0, 48.0) * tx;
          float occ = 0.0, invR2 = 1.0 / (uRadius * uRadius);
          for (int d = 0; d < 4; d++) {
            float a = baseA + float(d) * 1.5707963; vec2 dir = vec2(cos(a), sin(a)); float mS = 0.0;
            for (int s = 1; s <= 4; s++) {
              float f = (float(s) - 0.35 + 0.35 * fract(n*7.13 + float(d)*0.37)) * 0.25;
              vec2 suv = vUv + dir * radUv * f;
              if (suv.x<0.002||suv.x>0.998||suv.y<0.002||suv.y>0.998) continue;
              if (texture2D(tDepth, suv).r >= 0.99985) continue;
              vec3 v = viewPos(suv) - pC; float d2 = dot(v, v);
              if (d2 < 1e-5 || d2 > uRadius*uRadius*1.45) continue;
              mS = max(mS, max(0.0, dot(nC, v*inversesqrt(d2)) - uBias) * clamp(1.0 - d2*invR2, 0.0, 1.0));
            }
            occ += mS;
          }
          float vis = clamp(1.0 - clamp(occ*0.25*uIntensity, 0.0, 0.86) * (1.0 - smoothstep(uFadeEnd*0.65, uFadeEnd, dist)), 0.16, 1.0);
          float lum = dot(col.rgb, vec3(0.2126, 0.7152, 0.0722));
          vec3 alb = clamp(col.rgb / max(lum + 0.15, 0.25), 0.04, 0.85);
          gl_FragColor = vec4(col.rgb * mix(multiBounce(vis, alb), vec3(1.0), smoothstep(1.05, 2.2, lum)), col.a);
        }
      `,
    });
    this.fsQuad = new FullScreenQuad(this.material);
  }
  setSize(w, h) { this.depthTarget.setSize(w, h); this.uniforms.uResolution.value.set(w, h); }
  render(renderer, wb, rb) {
    const saved = [];
    for (const obj of this.excludeDuringDepthPass) {
      if (obj) { saved.push([obj, obj.visible]); obj.visible = false; }
    }
    const prevOv = this.scene.overrideMaterial, prevBg = this.scene.background, prevAC = renderer.autoClear;
    this.scene.overrideMaterial = this.depthOnlyMat; this.scene.background = null;
    renderer.autoClear = true; renderer.setRenderTarget(this.depthTarget);
    renderer.clear(false, true, false); renderer.render(this.scene, this.camera);
    this.scene.overrideMaterial = prevOv; this.scene.background = prevBg; renderer.autoClear = prevAC;
    for (const [obj, vis] of saved) obj.visible = vis;
    this.uniforms.tDiffuse.value = rb.texture;
    this.uniforms.tDepth.value = this.depthTarget.depthTexture;
    this.uniforms.uProj.value.copy(this.camera.projectionMatrix);
    this.uniforms.uProjInv.value.copy(this.camera.projectionMatrixInverse);
    renderer.setRenderTarget(this.renderToScreen ? null : wb);
    if (this.clear && !this.renderToScreen) renderer.clear();
    this.fsQuad.render(renderer);
  }
  dispose() { this.depthTarget.dispose(); this.depthOnlyMat.dispose(); this.material.dispose(); this.fsQuad.dispose(); }
}

/** Shared-DepthTexture Dual-Depth Spectral Beer-Lambert Underwater Scattering Pass. */
export class UnderwaterBeerLambertPass extends Pass {
  constructor(camera, depthTexture) {
    super();
    this.camera = camera;
    this.uniforms = {
      tDiffuse: { value: null },
      tDepth: { value: depthTexture },
      uProjInv: { value: new THREE.Matrix4() },
      uCameraWorld: { value: new THREE.Matrix4() },
      uSigmaT: { value: new THREE.Vector3(0.056, 0.021, 0.014) },
      uScatterColor: { value: new THREE.Color(0x020a12) },
      uVentOrigin: { value: new THREE.Vector3(2.4, 2.2, -2.0) },
      uVentScatterColor: { value: new THREE.Color(0x281006) },
      uMode: { value: 0 },
      uTime: { value: 0.0 },
      uStrength: { value: 0.72 },
    };
    this.material = new THREE.ShaderMaterial({
      uniforms: this.uniforms, depthTest: false, depthWrite: false,
      vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
      fragmentShader: `
        precision highp float;
        uniform sampler2D tDiffuse, tDepth;
        uniform mat4 uProjInv, uCameraWorld;
        uniform vec3 uSigmaT, uScatterColor, uVentOrigin, uVentScatterColor;
        uniform int uMode; uniform float uTime, uStrength;
        varying vec2 vUv;
        void main() {
          vec4 col = texture2D(tDiffuse, vUv);
          float rawDepth = texture2D(tDepth, vUv).r;
          vec4 vp = uProjInv * vec4(vUv * 2.0 - 1.0, rawDepth * 2.0 - 1.0, 1.0);
          vec3 viewPos = vp.xyz / max(vp.w, 1e-5);
          float dView = (rawDepth >= 0.99985) ? 55.0 : length(viewPos);
          vec3 worldPos = (uCameraWorld * vec4(viewPos, 1.0)).xyz;
          vec3 trans = exp(-uSigmaT * max(dView - 3.2, 0.0) * uStrength);
          vec3 bg = uScatterColor + vec3(0.004, 0.014, 0.024) * smoothstep(-1.5, 14.0, worldPos.y);
          float dVent = length(worldPos - uVentOrigin);
          float halo = exp(-dVent * 0.17) * (1.0 - trans.r) * 0.52;
          if (uMode == 1) { bg = vec3(0.007, 0.020, 0.036); halo *= 0.25; }
          else if (uMode == 2) { bg = vec3(0.006, 0.018, 0.024); halo *= 0.12; }
          float lum = dot(col.rgb, vec3(0.2126, 0.7152, 0.0722));
          vec3 effT = mix(trans, max(trans, vec3(0.58)), smoothstep(1.2, 3.6, lum) * 0.58);
          vec3 outRgb = col.rgb * effT + bg * (1.0 - effT) + uVentScatterColor * halo;
          if (uMode == 2 && rawDepth < 0.9998) {
            float pingD = length(worldPos - vec3(-2.3, 2.7, 1.8));
            float wave = mod(uTime * 5.4 + 6.5, 22.0);
            float ring = exp(-pow((pingD - wave) * 1.8, 2.0));
            float isobath = smoothstep(0.92, 0.99, abs(sin(worldPos.y * 6.2831853)));
            vec3 c = mix(vec3(0.14, 0.76, 0.72), vec3(0.90, 0.54, 0.18), exp(-dVent * 0.24) * 0.8);
            outRgb += c * (ring * 0.52 + isobath * 0.12) * exp(-dView * 0.03);
          }
          gl_FragColor = vec4(outRgb, col.a);
        }
      `,
    });
    this.fsQuad = new FullScreenQuad(this.material);
  }
  render(renderer, wb, rb) {
    this.uniforms.tDiffuse.value = rb.texture;
    this.uniforms.uProjInv.value.copy(this.camera.projectionMatrixInverse);
    this.uniforms.uCameraWorld.value.copy(this.camera.matrixWorld);
    renderer.setRenderTarget(this.renderToScreen ? null : wb);
    if (this.clear && !this.renderToScreen) renderer.clear();
    this.fsQuad.render(renderer);
  }
  dispose() { this.material.dispose(); this.fsQuad.dispose(); }
}

/** Post-AgX Kodak 2383 Film Print + Sine-Free 35mm Grain + Meso Micro-Contrast Finishing Shader. */
export const Kodak2383AgXFinishShader = {
  uniforms: {
    tDiffuse: { value: null },
    uResolution: { value: new THREE.Vector2(1280, 720) },
    uFrame: { value: 1.0 },
    uGrain: { value: 0.048 },
    uMicroContrast: { value: 0.32 },
    uVignette: { value: 0.17 },
    uChromatic: { value: 0.0009 },
    uHalation: { value: 0.068 },
    uSaturation: { value: 0.86 },
    uContrast: { value: 1.18 },
    uShadowToePower: { value: 1.24 },
    uHighlightGain: { value: 1.16 },
    uShadowTint: { value: new THREE.Vector3(0.93, 0.97, 1.05) },
    uHighTint: { value: new THREE.Vector3(1.04, 1.00, 0.94) },
  },
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `
    precision highp float;
    uniform sampler2D tDiffuse;
    uniform vec2 uResolution;
    uniform float uFrame, uGrain, uMicroContrast, uVignette, uChromatic, uHalation, uSaturation, uContrast, uShadowToePower, uHighlightGain;
    uniform vec3 uShadowTint, uHighTint;
    varying vec2 vUv;
    float hash13(vec3 p3) { p3 = fract(p3 * 0.1031); p3 += dot(p3, p3.zyx + 31.32); return fract((p3.x + p3.y) * p3.z); }
    float luma(vec3 c) { return dot(c, vec3(0.2126, 0.7152, 0.0722)); }
    void main() {
      vec2 c = vUv - 0.5; float r2 = dot(c, c);
      vec2 ca = c * (uChromatic * r2 * 4.0);
      vec3 col = vec3(
        texture2D(tDiffuse, clamp(vUv + ca, 0.001, 0.999)).r,
        texture2D(tDiffuse, vUv).g,
        texture2D(tDiffuse, clamp(vUv - ca, 0.001, 0.999)).b
      );
      // Multi-tap meso micro-contrast clarity (crisp surface detail without halo artifacts)
      vec2 tx = 1.0 / uResolution;
      vec3 blur = (
        texture2D(tDiffuse, vUv + tx * vec2( 2.0,  0.0)).rgb +
        texture2D(tDiffuse, vUv + tx * vec2(-2.0,  0.0)).rgb +
        texture2D(tDiffuse, vUv + tx * vec2( 0.0,  2.0)).rgb +
        texture2D(tDiffuse, vUv + tx * vec2( 0.0, -2.0)).rgb
      ) * 0.25;
      col = clamp(col + (col - blur) * uMicroContrast, 0.0, 1.0);

      vec3 halo = vec3(0.0);
      halo += max(texture2D(tDiffuse, vUv + tx * vec2( 3.0,  1.5)).rgb - 0.74, 0.0);
      halo += max(texture2D(tDiffuse, vUv + tx * vec2(-3.0, -1.5)).rgb - 0.74, 0.0);
      halo += max(texture2D(tDiffuse, vUv + tx * vec2( 1.5, -3.0)).rgb - 0.74, 0.0);
      halo += max(texture2D(tDiffuse, vUv + tx * vec2(-1.5,  3.0)).rgb - 0.74, 0.0);
      col += halo * 0.22 * vec3(1.0, 0.45, 0.18) * uHalation;

      // AgX Punchy -> Kodak 2383 Print Curve: anchors dark filmic blacks (fixes AgX Base lifted toe!) & opens highlight DR!
      col = max(col - 0.022, 0.0) / 0.978;
      col = pow(max(col, vec3(0.0001)), vec3(uShadowToePower));
      col *= uHighlightGain;

      float y = luma(col);
      col = mix(vec3(y), col, uSaturation);
      col = clamp((col - 0.42) * uContrast + 0.42, 0.0, 1.0);
      col *= mix(vec3(1.0), uShadowTint, smoothstep(0.46, 0.04, y) * 0.28);
      col *= mix(vec3(1.0), uHighTint, smoothstep(0.48, 0.95, y) * 0.24);
      col = col / (1.0 + max(col - 0.90, 0.0) * 0.22);
      col *= 1.0 - smoothstep(0.28, 0.95, sqrt(r2) * 1.24) * uVignette;

      vec2 px = floor(gl_FragCoord.xy);
      float g1 = hash13(vec3(px, mod(uFrame, 1024.0) + 1.0)) + hash13(vec3(px + 19.0, mod(uFrame, 1024.0) + 41.0)) - 1.0;
      float g2 = hash13(vec3(floor(px * 0.5), mod(uFrame, 1024.0) + 79.0)) - 0.5;
      float gm = smoothstep(0.014, 0.15, y) * (1.0 - smoothstep(0.76, 0.99, y) * 0.42);
      col += vec3(g1 * 0.72 + g2 * 0.52) * uGrain * (0.48 + 0.52 * gm);
      gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
    }
  `,
};

/** Builds the unified winning post-processing composer with AgX + Shared-Depth GTAO + optional Beer-Lambert. */
export function createWinningPostProcessing(renderer, scene, camera, width, height, options = {}) {
  const renderTarget = new THREE.WebGLRenderTarget(width, height, {
    type: THREE.HalfFloatType,
    samples: 4,
  });
  const composer = new EffectComposer(renderer, renderTarget);
  composer.setPixelRatio(1);
  composer.setSize(width, height);

  const renderPass = new RenderPass(scene, camera);
  const lastRenderStats = { triangles: 0, calls: 0 };
  const origRender = renderPass.render.bind(renderPass);
  renderPass.render = (r, wb, rb, dt, ma) => {
    const prevAuto = r.info.autoReset;
    r.info.autoReset = false;
    r.info.reset();
    origRender(r, wb, rb, dt, ma);
    lastRenderStats.triangles = r.info.render.triangles;
    lastRenderStats.calls = r.info.render.calls;
    r.info.autoReset = prevAuto;
  };
  composer.addPass(renderPass);

  const gtaoPass = new HardwareGTAOPass(scene, camera, width, height, {
    excludeDuringDepthPass: options.excludeDuringDepthPass || [],
    radius: options.gtaoRadius ?? 0.74,
    intensity: options.gtaoIntensity ?? 1.28,
    fadeEnd: options.gtaoFadeEnd ?? 52.0,
  });
  composer.addPass(gtaoPass);

  let underwaterPass = null;
  if (options.enableUnderwaterPass) {
    underwaterPass = new UnderwaterBeerLambertPass(camera, gtaoPass.depthTarget.depthTexture);
    composer.addPass(underwaterPass);
  }

  const bloomPass = new UnrealBloomPass(
    new THREE.Vector2(width, height),
    options.bloomStrength ?? 0.15,
    options.bloomRadius ?? 0.26,
    options.bloomThreshold ?? 1.55
  );
  composer.addPass(bloomPass);
  composer.addPass(new OutputPass());

  const kodakPass = new ShaderPass(Kodak2383AgXFinishShader);
  kodakPass.uniforms.uResolution.value.set(width, height);
  composer.addPass(kodakPass);

  return {
    composer, renderPass, gtaoPass, underwaterPass, bloomPass, kodakPass, lastRenderStats,
    setSize(w, h) {
      composer.setSize(w, h);
      gtaoPass.setSize(w, h);
      bloomPass.setSize(w, h);
      kodakPass.uniforms.uResolution.value.set(w, h);
    },
  };
}
