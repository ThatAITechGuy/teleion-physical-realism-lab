/**
 * Teleion AP-R17 Atmospheric, Anti-Reflection Grazing & Specular Edge-Feathering Optics (`cinema_core_v3_optics.js`)
 * ================================================================================================================
 * Wave 35A drop-in Three.js r188 optical extension wrapping/extending cinema_core_v2 without breaking legacy scenes:
 *  1. `applyAntiReflectionGrazingPatch(material, opts)` — Kaplanyan-Tokuyoshi screen-space normal-variance
 *     specular AA + grazing-angle MgF2/SiO2 anti-reflection Fresnel dampening so bevels, chrome trims, and
 *     metallic fenders NEVER burn into harsh 1-px clipped white streaks.
 *  2. `VolumetricAtmospherePass` — Shared-DepthTexture exponential height mist + Henyey-Greenstein Mie
 *     forward-scattering light shafts + depth-based atmospheric specular softening.
 *  3. `AntiGlareEdgeFeatherPass` — Luminance-guided bright-edge detector (Sobel(Y) && Y > 0.70) applying
 *     0.8–1.6 px optical MTF edge feathering, C1 soft-knee highlight compression (knee 0.76, soft ceiling <= 0.90),
 *     warm 35mm tungsten emulsion halation, and optional live Before/After split-wipe comparison!
 *  4. `createAtmosphereArPostProcessing(...)` — One-call r188 EffectComposer assembly (Render -> GTAO ->
 *     VolumetricAtmosphere -> Restrained Bloom -> Output -> AntiGlareEdgeFeather + Kodak Finish) with live
 *     split-wipe and uniform controls.
 */

import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { Pass, FullScreenQuad } from 'three/addons/postprocessing/Pass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

/**
 * 1. Material-Level Anti-Reflection Grazing Dampening & Kaplanyan-Tokuyoshi Specular AA Patch.
 * Chains cleanly onto any THREE.MeshStandardMaterial / MeshPhysicalMaterial (including ones already
 * enhanced with `attachWinningPbrStack`) and exposes live uniforms at `material.userData.apR17Uniforms`.
 */
export function applyAntiReflectionGrazingPatch(material, {
  arGrazingDamp = 0.64,
  specularAaStrength = 0.78,
  maxGrazingF0 = 0.36,
  edgeRoughnessFloor = 0.24,
  specularSoftCap = 1.65,
  splitWipeX = 0.0,
  viewportWidth = 1280.0,
  cacheTag = 'apr17',
} = {}) {
  if (!material) return material;

  const apUniforms = {
    uArGrazingDamp: { value: arGrazingDamp },
    uSpecAaStrength: { value: specularAaStrength },
    uMaxGrazingF0: { value: maxGrazingF0 },
    uEdgeRoughFloor: { value: edgeRoughnessFloor },
    uSpecSoftCap: { value: specularSoftCap },
    uApSplitWipeX: { value: splitWipeX },
    uApViewportWidth: { value: viewportWidth },
  };
  material.userData = material.userData || {};
  material.userData.apR17Uniforms = apUniforms;

  const prevCompile = material.onBeforeCompile;
  const prevCacheKey = typeof material.customProgramCacheKey === 'function'
    ? material.customProgramCacheKey.bind(material)
    : null;

  material.onBeforeCompile = (shader, renderer) => {
    if (prevCompile) prevCompile(shader, renderer);
    Object.assign(shader.uniforms, apUniforms);

    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <common>',
      `#include <common>
      uniform float uArGrazingDamp;
      uniform float uSpecAaStrength;
      uniform float uMaxGrazingF0;
      uniform float uEdgeRoughFloor;
      uniform float uSpecSoftCap;
      uniform float uApSplitWipeX;
      uniform float uApViewportWidth;
      float _apR17TokVar = 0.0;`
    );

    // Kaplanyan-Tokuyoshi (2015) normal-variance roughness clamping + grazing silhouette edge AA
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <normal_fragment_maps>',
      `#include <normal_fragment_maps>
      {
        float _apSide = step(uApSplitWipeX, gl_FragCoord.x / max(uApViewportWidth, 1.0));
        vec3 _ktDu = dFdx(normal);
        vec3 _ktDv = dFdy(normal);
        _apR17TokVar = max(dot(_ktDu, _ktDu), dot(_ktDv, _ktDv));
        float _ktKernel2 = min(2.0 * _apR17TokVar * uSpecAaStrength, 0.34);
        // NOTE: geometryViewDir is only declared later in <lights_fragment_begin> (r188), so derive view dir locally.
        vec3 _apV = isOrthographic ? vec3(0.0, 0.0, 1.0) : normalize(vViewPosition);
        float _ndvG = clamp(dot(normal, _apV), 0.0, 1.0);
        float _grazMask = pow(1.0 - _ndvG, 2.6);
        float _edgeCurv = smoothstep(0.015, 0.24, _apR17TokVar);
        float _targetRough = sqrt(clamp(roughnessFactor * roughnessFactor + _ktKernel2, 0.008, 0.98));
        _targetRough = max(_targetRough, uEdgeRoughFloor * _grazMask * (0.45 + 0.55 * _edgeCurv));
        roughnessFactor = mix(roughnessFactor, _targetRough, _apSide);
      }`
    );

    // Anti-reflection grazing Fresnel roll-off + soft specular ceiling preventing 1-px white edge blowout
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <lights_fragment_end>',
      `#include <lights_fragment_end>
      {
        float _apSide = step(uApSplitWipeX, gl_FragCoord.x / max(uApViewportWidth, 1.0));
        float _ndvAR = clamp(dot(normal, geometryViewDir), 0.0, 1.0);
        float _fresnel5 = pow(1.0 - _ndvAR, 3.4);
        float _edgeK = smoothstep(0.012, 0.22, _apR17TokVar);
        float _arFactor = max(uMaxGrazingF0, 1.0 - uArGrazingDamp * (0.68 * _fresnel5 + 0.32 * _edgeK));
        vec3 _dSpec = reflectedLight.directSpecular * _arFactor;
        vec3 _iSpec = reflectedLight.indirectSpecular * _arFactor;
        // Soft-knee specular energy ceiling preserving chromatic tint while stopping chalk-white edge spikes
        float _dLum = dot(_dSpec, vec3(0.2126, 0.7152, 0.0722));
        if (_dLum > uSpecSoftCap * 0.65) {
          float _k = uSpecSoftCap * 0.65;
          float _c = _k + (uSpecSoftCap - _k) * tanh((_dLum - _k) / max(0.05, uSpecSoftCap - _k));
          _dSpec *= (_c / max(_dLum, 1e-5));
        }
        float _iLum = dot(_iSpec, vec3(0.2126, 0.7152, 0.0722));
        if (_iLum > uSpecSoftCap * 0.58) {
          float _k2 = uSpecSoftCap * 0.58;
          float _c2 = _k2 + (uSpecSoftCap * 0.90 - _k2) * tanh((_iLum - _k2) / max(0.05, uSpecSoftCap * 0.90 - _k2));
          _iSpec *= (_c2 / max(_iLum, 1e-5));
        }
        reflectedLight.directSpecular = mix(reflectedLight.directSpecular, _dSpec, _apSide);
        reflectedLight.indirectSpecular = mix(reflectedLight.indirectSpecular, _iSpec, _apSide);
      }`
    );
  };

  material.customProgramCacheKey = () => `${prevCacheKey ? prevCacheKey() + '_' : ''}apr17_${cacheTag}`;
  material.needsUpdate = true;
  return material;
}

/**
 * 2. Shared-DepthTexture Volumetric Exponential Height Fog + Mie Forward-Scattering Light Shafts Pass.
 * Shares depthTexture with HardwareGTAOPass (or creates an internal depth pass if omitted).
 */
export class VolumetricAtmospherePass extends Pass {
  constructor(scene, camera, depthTexture, {
    fogDensity = 0.022,
    heightFalloff = 0.16,
    fogBaseY = 0.0,
    fogColor = 0x162230,
    mieStrength = 0.34,
    mieG = 0.68,
    mieColor = 0xffcf96,
    lightDirection = new THREE.Vector3(0.35, 0.55, -0.76).normalize(),
    shaftOrigin = new THREE.Vector3(0.0, 9.5, -18.0),
    shaftStrength = 0.28,
    distanceSpecSoften = 0.30,
    splitWipeX = 0.0,
    width = 1280,
    height = 720,
  } = {}) {
    super();
    this.scene = scene;
    this.camera = camera;
    this.ownsDepth = !depthTexture;

    if (this.ownsDepth) {
      this.depthTarget = new THREE.WebGLRenderTarget(width, height, {
        minFilter: THREE.NearestFilter,
        magFilter: THREE.NearestFilter,
        type: THREE.UnsignedByteType,
        depthBuffer: true,
        stencilBuffer: false,
      });
      this.depthTarget.depthTexture = new THREE.DepthTexture(width, height);
      this.depthTarget.depthTexture.type = THREE.UnsignedIntType;
      this.depthTarget.depthTexture.format = THREE.DepthFormat;
      this.depthOnlyMat = new THREE.MeshBasicMaterial({
        colorWrite: false,
        depthWrite: true,
        depthTest: true,
        side: THREE.DoubleSide,
      });
    } else {
      this.depthTarget = null;
      this.depthOnlyMat = null;
    }

    this.uniforms = {
      tDiffuse: { value: null },
      tDepth: { value: depthTexture || this.depthTarget.depthTexture },
      uProjInv: { value: new THREE.Matrix4() },
      uCameraWorld: { value: new THREE.Matrix4() },
      uCameraPos: { value: new THREE.Vector3() },
      uFogDensity: { value: fogDensity },
      uHeightFalloff: { value: heightFalloff },
      uFogBaseY: { value: fogBaseY },
      uFogColor: { value: new THREE.Color(fogColor) },
      uMieStrength: { value: mieStrength },
      uMieG: { value: mieG },
      uMieColor: { value: new THREE.Color(mieColor) },
      uLightDir: { value: lightDirection.clone().normalize() },
      uShaftOrigin: { value: shaftOrigin.clone() },
      uShaftStrength: { value: shaftStrength },
      uDistSpecSoften: { value: distanceSpecSoften },
      uSplitWipeX: { value: splitWipeX },
      uTime: { value: 0.0 },
    };

    this.material = new THREE.ShaderMaterial({
      uniforms: this.uniforms,
      depthTest: false,
      depthWrite: false,
      vertexShader: `varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
      fragmentShader: `
        precision highp float;
        uniform sampler2D tDiffuse, tDepth;
        uniform mat4 uProjInv, uCameraWorld;
        uniform vec3 uCameraPos, uFogColor, uMieColor, uLightDir, uShaftOrigin;
        uniform float uFogDensity, uHeightFalloff, uFogBaseY, uMieStrength, uMieG, uShaftStrength;
        uniform float uDistSpecSoften, uSplitWipeX, uTime;
        varying vec2 vUv;

        float ign(vec2 px) { return fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715)))); }
        float hash13(vec3 p3) {
          p3 = fract(p3 * 0.1031);
          p3 += dot(p3, p3.zyx + 31.32);
          return fract((p3.x + p3.y) * p3.z);
        }
        float noise3(vec3 p) {
          vec3 i = floor(p), f = fract(p);
          f = f * f * (3.0 - 2.0 * f);
          return mix(
            mix(mix(hash13(i), hash13(i + vec3(1,0,0)), f.x), mix(hash13(i + vec3(0,1,0)), hash13(i + vec3(1,1,0)), f.x), f.y),
            mix(mix(hash13(i + vec3(0,0,1)), hash13(i + vec3(1,0,1)), f.x), mix(hash13(i + vec3(0,1,1)), hash13(i + vec3(1,1,1)), f.x), f.y),
            f.z
          );
        }
        // Henyey-Greenstein anisotropic Mie forward-scattering phase function
        float hgPhase(float cosTheta, float g) {
          float g2 = g * g;
          return (1.0 - g2) / max(0.08, 12.5663706 * pow(1.0 + g2 - 2.0 * g * cosTheta, 1.5));
        }

        void main() {
          vec4 col = texture2D(tDiffuse, vUv);
          if (vUv.x < uSplitWipeX || (uFogDensity <= 0.0001 && uMieStrength <= 0.0001 && uShaftStrength <= 0.0001)) {
            gl_FragColor = col;
            return;
          }

          float rawD = texture2D(tDepth, vUv).r;
          vec4 vp = uProjInv * vec4(vUv * 2.0 - 1.0, rawD * 2.0 - 1.0, 1.0);
          vec3 viewPos = vp.xyz / max(vp.w, 1e-5);
          bool isSky = rawD >= 0.99985;
          vec3 worldPos = (uCameraWorld * vec4(viewPos, 1.0)).xyz;
          vec3 rayVec = worldPos - uCameraPos;
          float maxDist = isSky ? 95.0 : min(length(rayVec), 95.0);
          vec3 rayDir = normalize(rayVec);

          // 12-step IGN-jittered volumetric raymarch integrating exponential height mist + Mie god-rays
          float jitter = ign(gl_FragCoord.xy);
          float dt = maxDist / 12.0;
          float opticalDepth = 0.0;
          vec3 inScatter = vec3(0.0);
          float cosL = dot(rayDir, normalize(uLightDir));
          float phase = clamp(hgPhase(cosL, clamp(uMieG, 0.05, 0.88)) * 3.8, 0.08, 2.6);

          for (int i = 0; i < 12; i++) {
            float t = (float(i) + jitter) * dt;
            if (t < 1.2) continue; // Keep camera lens foreground crisp
            vec3 p = uCameraPos + rayDir * t;
            float h = max(p.y - uFogBaseY, 0.0);
            float hDens = exp(-h * uHeightFalloff);
            float turb = 0.72 + 0.28 * noise3(p * 0.14 + vec3(uTime * 0.04, -uTime * 0.02, uTime * 0.03));
            float localSigma = uFogDensity * hDens * turb;
            float stepTau = localSigma * dt;
            float tr = exp(-opticalDepth);

            // Distance-attenuated volumetric light shaft cone from overhead/horizon key source
            vec3 toShaft = p - uShaftOrigin;
            float shaftDist = length(toShaft);
            float shaftBeam = exp(-shaftDist * 0.055) * (0.45 + 0.55 * smoothstep(-0.2, 0.85, -toShaft.y / max(shaftDist, 0.5)));
            float sunScatter = phase * (0.35 + 0.65 * exp(-h * 0.08));

            vec3 stepLight = uFogColor * 0.85 + uMieColor * (uMieStrength * sunScatter * 0.32 + uShaftStrength * shaftBeam * 0.72);
            inScatter += tr * stepLight * (1.0 - exp(-stepTau));
            opticalDepth += stepTau;
          }

          float transmittance = clamp(exp(-opticalDepth), 0.18, 1.0);
          // Atmospheric distance specular softening: melts distant metallic/white edge glints smoothly into haze
          float lum = dot(col.rgb, vec3(0.2126, 0.7152, 0.0722));
          float distFactor = smoothstep(4.5, 42.0, maxDist);
          vec3 softenedRgb = col.rgb;
          if (lum > 0.75 && distFactor > 0.01) {
            float damp = 1.0 - uDistSpecSoften * distFactor * smoothstep(0.75, 2.4, lum);
            softenedRgb *= clamp(damp, 0.52, 1.0);
          }

          vec3 outRgb = softenedRgb * transmittance + inScatter;
          gl_FragColor = vec4(outRgb, col.a);
        }
      `,
    });
    this.fsQuad = new FullScreenQuad(this.material);
  }

  setDepthTexture(depthTex) {
    this.uniforms.tDepth.value = depthTex;
  }

  setSize(w, h) {
    if (this.ownsDepth && this.depthTarget) {
      this.depthTarget.setSize(w, h);
    }
  }

  render(renderer, wb, rb) {
    if (this.ownsDepth && this.depthTarget) {
      const prevOv = this.scene.overrideMaterial;
      const prevBg = this.scene.background;
      const prevAC = renderer.autoClear;
      this.scene.overrideMaterial = this.depthOnlyMat;
      this.scene.background = null;
      renderer.autoClear = true;
      renderer.setRenderTarget(this.depthTarget);
      renderer.clear(false, true, false);
      renderer.render(this.scene, this.camera);
      this.scene.overrideMaterial = prevOv;
      this.scene.background = prevBg;
      renderer.autoClear = prevAC;
      this.uniforms.tDepth.value = this.depthTarget.depthTexture;
    }

    this.uniforms.tDiffuse.value = rb.texture;
    this.uniforms.uProjInv.value.copy(this.camera.projectionMatrixInverse);
    this.uniforms.uCameraWorld.value.copy(this.camera.matrixWorld);
    this.camera.getWorldPosition(this.uniforms.uCameraPos.value);

    renderer.setRenderTarget(this.renderToScreen ? null : wb);
    if (this.clear && !this.renderToScreen) renderer.clear();
    this.fsQuad.render(renderer);
  }

  dispose() {
    if (this.depthTarget) this.depthTarget.dispose();
    if (this.depthOnlyMat) this.depthOnlyMat.dispose();
    this.material.dispose();
    this.fsQuad.dispose();
  }
}

/**
 * 3. AP-R17 Luminance-Guided Anti-Glare Optical Edge-Feathering, Soft-Knee Shoulder & Warm Halation Pass.
 * Runs in post-tonemap display space (right after OutputPass). Supports live split-wipe (`uSplitWipeX`).
 */
export class AntiGlareEdgeFeatherPass extends Pass {
  constructor(width = 1280, height = 720, {
    edgeThreshold = 0.70,
    featherStrength = 0.82,
    featherRadius = 1.25,
    highlightKnee = 0.76,
    highlightCeiling = 0.88,
    halationStrength = 0.16,
    grainStrength = 0.022,
    vignetteStrength = 0.14,
    oklabChromaCap = 0.142,
    splitWipeX = 0.0,
    showSplitDivider = false,
  } = {}) {
    super();
    this.uniforms = {
      tDiffuse: { value: null },
      uResolution: { value: new THREE.Vector2(width, height) },
      uEdgeThreshold: { value: edgeThreshold },
      uFeatherStrength: { value: featherStrength },
      uFeatherRadius: { value: featherRadius },
      uHighlightKnee: { value: highlightKnee },
      uHighlightCeiling: { value: highlightCeiling },
      uHalationStrength: { value: halationStrength },
      uGrain: { value: grainStrength },
      uVignette: { value: vignetteStrength },
      uOklabCap: { value: oklabChromaCap },
      uSplitWipeX: { value: splitWipeX },
      uShowDivider: { value: showSplitDivider ? 1.0 : 0.0 },
      uFrame: { value: 1.0 },
    };

    this.material = new THREE.ShaderMaterial({
      uniforms: this.uniforms,
      depthTest: false,
      depthWrite: false,
      vertexShader: `varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
      fragmentShader: `
        precision highp float;
        uniform sampler2D tDiffuse;
        uniform vec2 uResolution;
        uniform float uEdgeThreshold, uFeatherStrength, uFeatherRadius;
        uniform float uHighlightKnee, uHighlightCeiling, uHalationStrength;
        uniform float uGrain, uVignette, uOklabCap, uSplitWipeX, uShowDivider, uFrame;
        varying vec2 vUv;

        float luma(vec3 c) { return dot(c, vec3(0.2126, 0.7152, 0.0722)); }
        float hash13(vec3 p3) {
          p3 = fract(p3 * 0.1031);
          p3 += dot(p3, p3.zyx + 31.32);
          return fract((p3.x + p3.y) * p3.z);
        }
        vec3 srgbToLin(vec3 c) {
          return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(vec3(0.04045), c));
        }
        vec3 linToSrgb(vec3 c) {
          vec3 x = clamp(c, 0.0, 1.0);
          return mix(x * 12.92, 1.055 * pow(x, vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), x));
        }
        float softKnee(float y, float knee, float ceilV) {
          if (y <= knee) return y;
          float span = max(0.02, ceilV - knee);
          float t = (y - knee) / span;
          return min(ceilV, knee + span * (t / (1.0 + t * 1.18)));
        }

        void main() {
          vec3 raw = texture2D(tDiffuse, vUv).rgb;

          // Optional crisp 1.5px hairline divider in live Split-Wipe comparison mode
          if (uShowDivider > 0.5 && uSplitWipeX > 0.005 && uSplitWipeX < 0.995) {
            float dxPx = abs(vUv.x - uSplitWipeX) * uResolution.x;
            if (dxPx < 1.25) {
              gl_FragColor = vec4(vec3(0.90, 0.78, 0.52), 1.0);
              return;
            }
          }

          if (vUv.x < uSplitWipeX) {
            gl_FragColor = vec4(raw, 1.0);
            return;
          }

          vec2 tx = 1.0 / max(uResolution, vec2(1.0));
          vec2 stepR = tx * clamp(uFeatherRadius, 0.75, 2.0);

          // 3x3 luminance-guided bright-edge Sobel + optical MTF Gaussian kernel
          vec3 c00 = texture2D(tDiffuse, vUv + vec2(-stepR.x, -stepR.y)).rgb;
          vec3 c10 = texture2D(tDiffuse, vUv + vec2(     0.0, -stepR.y)).rgb;
          vec3 c20 = texture2D(tDiffuse, vUv + vec2( stepR.x, -stepR.y)).rgb;
          vec3 c01 = texture2D(tDiffuse, vUv + vec2(-stepR.x,      0.0)).rgb;
          vec3 c21 = texture2D(tDiffuse, vUv + vec2( stepR.x,      0.0)).rgb;
          vec3 c02 = texture2D(tDiffuse, vUv + vec2(-stepR.x,  stepR.y)).rgb;
          vec3 c12 = texture2D(tDiffuse, vUv + vec2(     0.0,  stepR.y)).rgb;
          vec3 c22 = texture2D(tDiffuse, vUv + vec2( stepR.x,  stepR.y)).rgb;

          float y00 = luma(c00), y10 = luma(c10), y20 = luma(c20);
          float y01 = luma(c01), y11 = luma(raw), y21 = luma(c21);
          float y02 = luma(c02), y12 = luma(c12), y22 = luma(c22);

          float gx = (-y00 + y20 - 2.0 * y01 + 2.0 * y21 - y02 + y22) * 0.25;
          float gy = (-y00 - 2.0 * y10 - y20 + y02 + 2.0 * y12 + y22) * 0.25;
          float gmag = length(vec2(gx, gy));
          float maxY = max(max(max(y00, y10), max(y20, y01)), max(max(y11, y21), max(max(y02, y12), y22)));
          float minY = min(min(min(y00, y10), min(y20, y01)), min(min(y11, y21), min(min(y02, y12), y22)));

          vec3 mtfBlur = (raw * 4.0 + (c10 + c01 + c21 + c12) * 2.0 + (c00 + c20 + c02 + c22)) / 16.0;
          float edgeMask = smoothstep(0.055, 0.22, gmag) * smoothstep(uEdgeThreshold - 0.10, uEdgeThreshold + 0.12, maxY);
          float spikeMask = smoothstep(0.20, 0.55, maxY - minY);
          float featherAmt = clamp(edgeMask * (0.62 + 0.38 * spikeMask) * uFeatherStrength, 0.0, 0.88);

          vec3 col = mix(raw, mtfBlur, featherAmt);
          // Subtle anti-reflection trim on razor bright rim pixels
          col *= 1.0 - 0.18 * edgeMask * smoothstep(0.68, 0.96, y11) * uFeatherStrength;

          // 8-tap warm 35mm emulsion halation around intense highlights
          vec3 hal = vec3(0.0);
          vec2 hOff[8];
          hOff[0] = vec2( 2.5,  1.2); hOff[1] = vec2(-2.5, -1.2);
          hOff[2] = vec2( 1.2, -2.5); hOff[3] = vec2(-1.2,  2.5);
          hOff[4] = vec2( 4.2,  2.2); hOff[5] = vec2(-4.2, -2.2);
          hOff[6] = vec2( 2.2, -4.2); hOff[7] = vec2(-2.2,  4.2);
          for (int i = 0; i < 8; i++) {
            vec3 s = texture2D(tDiffuse, clamp(vUv + hOff[i] * tx, 0.001, 0.999)).rgb;
            float sy = luma(s);
            float ex = max(0.0, sy - uEdgeThreshold);
            float w = (i < 4) ? 0.16 : 0.09;
            hal += vec3(1.0, 0.48, 0.20) * ex * w;
          }
          col += hal * uHalationStrength;

          // C1 Soft-knee filmic highlight shoulder compression (eliminates chalk-white edge clipping <= ceiling!)
          float y = luma(col);
          float ceilV = clamp(uHighlightCeiling, uHighlightKnee + 0.04, 0.90);
          if (y > uHighlightKnee) {
            float cy = softKnee(y, uHighlightKnee, ceilV);
            float sc = cy / max(y, 1e-5);
            float rt = clamp((y - uHighlightKnee) / max(0.05, 1.0 - uHighlightKnee), 0.0, 1.0);
            col = vec3(
              min(ceilV + 0.012, col.r * sc * (1.0 + 0.020 * rt)),
              min(ceilV + 0.006, col.g * sc * (1.0 + 0.004 * rt)),
              min(ceilV,         col.b * sc * (1.0 - 0.025 * rt))
            );
          }

          // AP-R14 OKLab chroma safety ceiling (<= 0.142)
          vec3 lin = srgbToLin(clamp(col, 0.0, 1.0));
          float l_ = pow(max(0.0, 0.4122214708 * lin.r + 0.5363325363 * lin.g + 0.0514459929 * lin.b), 1.0 / 3.0);
          float m_ = pow(max(0.0, 0.2119034982 * lin.r + 0.6806995451 * lin.g + 0.1073969566 * lin.b), 1.0 / 3.0);
          float s_ = pow(max(0.0, 0.0883024619 * lin.r + 0.2817188376 * lin.g + 0.6299787005 * lin.b), 1.0 / 3.0);
          float okL = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_;
          float okA = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_;
          float okB = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_;
          float chroma = length(vec2(okA, okB));
          if (chroma > uOklabCap && chroma > 1e-6) {
            float sc = uOklabCap / chroma;
            float ca = okA * sc, cb = okB * sc;
            float l2 = okL + 0.3963377774 * ca + 0.2158037573 * cb;
            float m2 = okL - 0.1055613458 * ca - 0.0638541728 * cb;
            float s2 = okL - 0.0894841775 * ca - 1.2914855480 * cb;
            float l3 = l2 * l2 * l2, m3 = m2 * m2 * m2, s3 = s2 * s2 * s2;
            col = linToSrgb(vec3(
              4.0767416621 * l3 - 3.3077115913 * m3 + 0.2309699292 * s3,
             -1.2684380046 * l3 + 2.6097574011 * m3 - 0.3413193965 * s3,
             -0.0041960863 * l3 - 0.7034186147 * m3 + 1.7076147010 * s3
            ));
          }

          // Subtle organic optical vignette & 35mm fine grain
          vec2 c = vUv - 0.5;
          col *= 1.0 - smoothstep(0.30, 0.96, length(c) * 1.25) * uVignette;
          vec2 px = floor(gl_FragCoord.xy);
          float g = hash13(vec3(px, mod(uFrame, 1024.0) + 1.0)) - 0.5;
          col += vec3(g) * uGrain * (0.45 + 0.55 * smoothstep(0.02, 0.18, y));

          gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
        }
      `,
    });
    this.fsQuad = new FullScreenQuad(this.material);
  }

  setSize(w, h) {
    this.uniforms.uResolution.value.set(w, h);
  }

  render(renderer, wb, rb) {
    this.uniforms.tDiffuse.value = rb.texture;
    renderer.setRenderTarget(this.renderToScreen ? null : wb);
    if (this.clear && !this.renderToScreen) renderer.clear();
    this.fsQuad.render(renderer);
  }

  dispose() {
    this.material.dispose();
    this.fsQuad.dispose();
  }
}

/**
 * 4. One-Call AP-R17 Post-Processing Stack Assembly (Render -> Optional GTAO -> VolumetricAtmosphere ->
 *    Restrained Bloom -> OutputPass -> AntiGlareEdgeFeatherPass) with unified Split-Wipe & live setters.
 */
export function createAtmosphereArPostProcessing(renderer, scene, camera, width, height, {
  gtaoPass = null,
  atmosphere = {},
  edgeFeather = {},
  bloomStrength = 0.14,
  bloomRadius = 0.28,
  bloomThreshold = 1.45,
  patchedMaterials = [],
} = {}) {
  const renderTarget = new THREE.WebGLRenderTarget(width, height, {
    type: THREE.HalfFloatType,
    samples: 4,
  });
  const composer = new EffectComposer(renderer, renderTarget);
  composer.setPixelRatio(1);
  composer.setSize(width, height);

  const renderPass = new RenderPass(scene, camera);
  composer.addPass(renderPass);

  let sharedDepthTex = null;
  if (gtaoPass) {
    composer.addPass(gtaoPass);
    sharedDepthTex = gtaoPass.depthTarget?.depthTexture || null;
  }

  const atmospherePass = new VolumetricAtmospherePass(scene, camera, sharedDepthTex, {
    ...atmosphere,
    width,
    height,
  });
  composer.addPass(atmospherePass);

  const bloomPass = new UnrealBloomPass(
    new THREE.Vector2(width, height),
    bloomStrength,
    bloomRadius,
    bloomThreshold
  );
  composer.addPass(bloomPass);
  composer.addPass(new OutputPass());

  const edgeFeatherPass = new AntiGlareEdgeFeatherPass(width, height, edgeFeather);
  composer.addPass(edgeFeatherPass);

  function setSplitWipe(x01, showDivider = true) {
    const x = Math.max(0.0, Math.min(1.0, x01));
    atmospherePass.uniforms.uSplitWipeX.value = x;
    edgeFeatherPass.uniforms.uSplitWipeX.value = x;
    edgeFeatherPass.uniforms.uShowDivider.value = showDivider ? 1.0 : 0.0;
    for (const m of patchedMaterials) {
      if (m?.userData?.apR17Uniforms) {
        m.userData.apR17Uniforms.uApSplitWipeX.value = x;
      }
    }
  }

  function setSize(w, h) {
    composer.setSize(w, h);
    if (gtaoPass?.setSize) gtaoPass.setSize(w, h);
    atmospherePass.setSize(w, h);
    bloomPass.setSize(w, h);
    edgeFeatherPass.setSize(w, h);
    for (const m of patchedMaterials) {
      if (m?.userData?.apR17Uniforms) {
        m.userData.apR17Uniforms.uApViewportWidth.value = w;
      }
    }
  }

  return {
    composer,
    renderPass,
    gtaoPass,
    atmospherePass,
    bloomPass,
    edgeFeatherPass,
    patchedMaterials,
    setSplitWipe,
    setSize,
  };
}
