/**
 * Teleion Cinema Atmosphere, Anti-Reflection (AR) & Edge-Feathering Optical Module v3
 * ====================================================================================
 * Drop-in Three.js r180+ / WebGL2 optical upgrade engineered to eliminate harsh
 * bright-white reflections & clipping along 3D polygon and grazing silhouette edges
 * while layering physically motivated volumetric atmosphere, Mie forward scatter,
 * optical edge feathering, and warm filmic highlight shoulder roll-off.
 *
 * Zero external CDNs. Zero hardcoded filesystem paths. Compatible with cinema_core_v2.js.
 */

import * as THREE from 'three';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';

export const MODULE_VERSION = '3.0.0';

/**
 * Curated optical presets shared across WebGL2 shaders, Three.js passes, and offline plates.
 */
export const AR_OPTICAL_PRESETS = Object.freeze({
  cinema_velvet: Object.freeze({
    label: 'Cinema Velvet AR',
    // AR Grazing Fresnel Clamp: F90 = clamp(0.18 + 0.72 * pow(1.0 - roughness, 1.4), 0.18, 0.88)
    f90Floor: 0.18,
    f90Span: 0.72,
    f90Power: 1.4,
    f90Min: 0.18,
    f90Max: 0.88,
    // Kaplanyan/Tokuyoshi geometric specular AA
    specAAVariance: 0.36,
    specAAThreshold: 0.22,
    // Silhouette grazing edge feathering
    featherEdge: 0.28,
    rimSpecRetention: 0.22,
    ambientBounceColor: [0.16, 0.20, 0.26],
    ambientBounceStrength: 0.28,
    specularCeiling: 0.93,
    // Volumetric depth atmosphere
    fogDensity: 0.016,
    fogHeightFalloff: 0.075,
    fogBaseHeight: 0.0,
    fogMaxOpacity: 0.62,
    fogColor: [0.15, 0.18, 0.23],
    mieColor: [0.96, 0.74, 0.48],
    mieStrength: 0.24,
    mieAnisotropy: 0.68,
    shadowFloorLift: 0.042,
    shadowLiftTint: [0.88, 0.94, 1.08],
    // Filmic highlight shoulder + warm halation + edge feathering
    highlightKnee: 0.82,
    highlightCeiling: 0.93,
    highlightSlope: 2.6,
    halationThreshold: 0.74,
    halationStrength: 0.16,
    halationRadius: 2.4,
    halationTint: [1.0, 0.50, 0.22],
    edgeFeatherStrength: 0.64,
    edgeLumaLow: 0.76,
    edgeLumaHigh: 0.93,
    ditherStrength: 0.0045,
  }),
  golden_mie_haze: Object.freeze({
    label: 'Golden Mie Atmosphere',
    f90Floor: 0.18,
    f90Span: 0.68,
    f90Power: 1.45,
    f90Min: 0.18,
    f90Max: 0.84,
    specAAVariance: 0.40,
    specAAThreshold: 0.24,
    featherEdge: 0.30,
    rimSpecRetention: 0.18,
    ambientBounceColor: [0.24, 0.20, 0.16],
    ambientBounceStrength: 0.32,
    specularCeiling: 0.91,
    fogDensity: 0.022,
    fogHeightFalloff: 0.062,
    fogBaseHeight: 0.0,
    fogMaxOpacity: 0.68,
    fogColor: [0.22, 0.19, 0.16],
    mieColor: [1.0, 0.76, 0.42],
    mieStrength: 0.34,
    mieAnisotropy: 0.74,
    shadowFloorLift: 0.048,
    shadowLiftTint: [0.90, 0.95, 1.06],
    highlightKnee: 0.80,
    highlightCeiling: 0.92,
    highlightSlope: 2.8,
    halationThreshold: 0.70,
    halationStrength: 0.22,
    halationRadius: 2.8,
    halationTint: [1.0, 0.52, 0.20],
    edgeFeatherStrength: 0.70,
    edgeLumaLow: 0.74,
    edgeLumaHigh: 0.91,
    ditherStrength: 0.005,
  }),
  noir_stealth_ar: Object.freeze({
    label: 'Noir Stealth AR',
    f90Floor: 0.18,
    f90Span: 0.62,
    f90Power: 1.55,
    f90Min: 0.18,
    f90Max: 0.80,
    specAAVariance: 0.44,
    specAAThreshold: 0.26,
    featherEdge: 0.32,
    rimSpecRetention: 0.15,
    ambientBounceColor: [0.11, 0.15, 0.21],
    ambientBounceStrength: 0.24,
    specularCeiling: 0.90,
    fogDensity: 0.019,
    fogHeightFalloff: 0.088,
    fogBaseHeight: 0.0,
    fogMaxOpacity: 0.58,
    fogColor: [0.09, 0.12, 0.16],
    mieColor: [0.78, 0.84, 0.94],
    mieStrength: 0.18,
    mieAnisotropy: 0.64,
    shadowFloorLift: 0.036,
    shadowLiftTint: [0.85, 0.92, 1.10],
    highlightKnee: 0.81,
    highlightCeiling: 0.91,
    highlightSlope: 2.9,
    halationThreshold: 0.76,
    halationStrength: 0.13,
    halationRadius: 2.1,
    halationTint: [0.98, 0.58, 0.32],
    edgeFeatherStrength: 0.74,
    edgeLumaLow: 0.74,
    edgeLumaHigh: 0.90,
    ditherStrength: 0.004,
  }),
});

/**
 * Reusable GLSL chunk library for PBR anti-reflection, geometric specular AA,
 * grazing silhouette feathering, volumetric Mie fog, and filmic highlight roll-off.
 */
export const GLSL_AR_FRESNEL_CHUNKS = /* glsl */ `
// Roughness-coupled Anti-Reflection grazing Fresnel ceiling (replaces default F90 = 1.0 blowout)
float arComputeF90( float roughnessVal, float f90Floor, float f90Span, float f90Power, float f90Min, float f90Max ) {
  float smoothness = clamp( 1.0 - roughnessVal, 0.0, 1.0 );
  return clamp( f90Floor + f90Span * pow( smoothness, f90Power ), f90Min, f90Max );
}

// Kaplanyan & Tokuyoshi geometric specular anti-aliasing via screen-space normal curvature
float arGeometricSpecularAARoughness( float perceptualRoughness, vec3 shadeNormal, float varianceScale, float maxKernelVariance ) {
  vec3 dndu = dFdx( shadeNormal );
  vec3 dndv = dFdy( shadeNormal );
  float variance = varianceScale * ( dot( dndu, dndu ) + dot( dndv, dndv ) );
  float kernelRoughness2 = min( 2.0 * variance, maxKernelVariance );
  float a2 = perceptualRoughness * perceptualRoughness;
  return sqrt( clamp( a2 + kernelRoughness2, 0.002025, 1.0 ) );
}

// Silhouette grazing edge feather factor: 0.0 at grazing silhouette -> 1.0 interior face
float arSilhouetteEdgeFeather( vec3 shadeNormal, vec3 viewDir, float edgeWidth ) {
  float ndotv = clamp( dot( normalize( shadeNormal ), normalize( viewDir ) ), 0.0, 1.0 );
  return smoothstep( 0.0, max( edgeWidth, 0.02 ), ndotv );
}

// Soft-knee non-emissive specular ceiling (prevents 1px bevel & rim white clipping)
vec3 arSoftClampSpecular( vec3 spec, float ceiling ) {
  float lum = dot( spec, vec3( 0.2126, 0.7152, 0.0722 ) );
  float knee = ceiling * 0.72;
  if ( lum <= knee ) return spec;
  float excess = lum - knee;
  float span = max( ceiling - knee, 0.05 );
  float compressedLum = knee + span * ( excess / ( excess + span ) );
  return spec * ( compressedLum / max( lum, 1e-5 ) );
}
`;

export const GLSL_VOLUMETRIC_FOG_CHUNKS = /* glsl */ `
// Dual-lobe Henyey-Greenstein Mie forward-scatter phase function
float arHenyeyGreenstein( float cosTheta, float g ) {
  float g2 = g * g;
  float denom = max( 1.0 + g2 - 2.0 * g * cosTheta, 0.001 );
  return ( 1.0 - g2 ) / ( 12.5663706 * pow( denom, 1.5 ) );
}

float arDualLobeMie( float cosTheta, float gForward ) {
  float forward = arHenyeyGreenstein( cosTheta, clamp( gForward, 0.05, 0.92 ) );
  float back = arHenyeyGreenstein( cosTheta, -0.22 );
  return mix( back, forward, 0.78 );
}

// Analytical optical depth integral for height-exponential volumetric atmosphere
float arHeightExpFogFactor( vec3 camPos, vec3 worldPos, float baseHeight, float falloff, float density ) {
  vec3 ray = worldPos - camPos;
  float dist = length( ray );
  float y0 = max( camPos.y - baseHeight, -40.0 );
  float dy = ray.y;
  float expStart = exp( -clamp( y0 * falloff, -12.0, 12.0 ) );
  float opticalDepth;
  if ( abs( dy * falloff ) < 0.001 ) {
    opticalDepth = density * dist * expStart;
  } else {
    float k = dy * falloff;
    opticalDepth = density * dist * expStart * ( 1.0 - exp( -clamp( k, -12.0, 12.0 ) ) ) / k;
  }
  return 1.0 - exp( -max( opticalDepth, 0.0 ) );
}

// Breathable cinema shadow-floor lift (replaces crushed airless black void with atmospheric floor)
vec3 arApplyShadowFloorLift( vec3 color, float liftAmount, vec3 liftTint ) {
  float lum = dot( color, vec3( 0.2126, 0.7152, 0.0722 ) );
  float shadowMask = pow( clamp( 1.0 - lum * 2.4, 0.0, 1.0 ), 1.7 );
  vec3 lifted = color + liftTint * liftAmount * shadowMask;
  return max( lifted, liftTint * ( liftAmount * 0.42 ) );
}
`;

export const GLSL_FILMIC_ROLLOFF_CHUNKS = /* glsl */ `
float arLuma( vec3 c ) {
  return dot( c, vec3( 0.2126, 0.7152, 0.0722 ) );
}

float arHash13( vec3 p3 ) {
  p3 = fract( p3 * 0.1031 );
  p3 += dot( p3, p3.zyx + 31.32 );
  return fract( ( p3.x + p3.y ) * p3.z );
}

// C1-smooth exponential highlight shoulder: rolls > 0.82 spikes smoothly into <= 0.93 creamy roll-off
vec3 arFilmicHighlightShoulder( vec3 col, float knee, float ceiling, float slope ) {
  float lum = arLuma( col );
  if ( lum <= knee ) return col;
  float span = max( ceiling - knee, 0.02 );
  float t = ( lum - knee ) / max( 1.0 - knee, 0.05 );
  float norm = 1.0 - exp( -max( slope, 0.25 ) );
  float shaped = ( 1.0 - exp( -t * max( slope, 0.25 ) ) ) / max( norm, 1e-4 );
  float targetLum = knee + span * clamp( shaped, 0.0, 1.0 );
  vec3 scaled = col * ( targetLum / max( lum, 1e-5 ) );
  // Subtle filmic highlight warmth + gentle desaturation at top of shoulder
  float rollFactor = smoothstep( knee, ceiling, targetLum );
  vec3 warmIvory = vec3( targetLum * 1.015, targetLum * 0.998, targetLum * 0.968 );
  return mix( scaled, warmIvory, rollFactor * 0.22 );
}
`;

function _resolvePreset(preset) {
  if (typeof preset === 'string' && AR_OPTICAL_PRESETS[preset]) {
    return AR_OPTICAL_PRESETS[preset];
  }
  return AR_OPTICAL_PRESETS.cinema_velvet;
}

function _toVec3(arrOrColor, fallback = [0.16, 0.20, 0.26]) {
  if (arrOrColor && arrOrColor.isColor) {
    return new THREE.Vector3(arrOrColor.r, arrOrColor.g, arrOrColor.b);
  }
  if (arrOrColor && arrOrColor.isVector3) {
    return arrOrColor.clone();
  }
  const src = Array.isArray(arrOrColor) && arrOrColor.length >= 3 ? arrOrColor : fallback;
  return new THREE.Vector3(src[0], src[1], src[2]);
}

/**
 * Drop-in Three.js r180+ `onBeforeCompile` PBR patch implementing:
 *  1. Roughness-coupled AR Grazing Fresnel Clamp:
 *       F90 = clamp(0.18 + 0.72 * pow(1.0 - roughness, 1.4), 0.18, 0.88)
 *  2. Kaplanyan/Tokuyoshi geometric specular AA (`dFdx(N)` / `dFdy(N)` variance broadening)
 *  3. Silhouette Grazing Edge Feathering (`smoothstep(0.0, 0.28, NdotV)`) blending extreme
 *     grazing rims into local ambient/atmospheric bounce so 1px edges never glow harsh CG white.
 *
 * Chains safely with existing `onBeforeCompile` hooks (including `cinema_core_v2.js`).
 */
export function patchAntiReflectionPBR(material, options = {}) {
  if (!material || typeof material !== 'object') {
    throw new TypeError('patchAntiReflectionPBR requires a valid Three.js Material instance.');
  }

  const p = { ..._resolvePreset(options.preset), ...options };
  const uniforms = {
    uArF90Floor: { value: p.f90Floor },
    uArF90Span: { value: p.f90Span },
    uArF90Power: { value: p.f90Power },
    uArF90Min: { value: p.f90Min },
    uArF90Max: { value: p.f90Max },
    uArSpecAAVariance: { value: p.specAAVariance },
    uArSpecAAThreshold: { value: p.specAAThreshold },
    uArFeatherEdge: { value: p.featherEdge },
    uArRimSpecRetention: { value: p.rimSpecRetention },
    uArAmbientBounceColor: { value: _toVec3(p.ambientBounceColor) },
    uArAmbientBounceStrength: { value: p.ambientBounceStrength },
    uArSpecularCeiling: { value: p.specularCeiling },
  };

  const prevOnBeforeCompile = material.onBeforeCompile;
  const prevCacheKey = material.customProgramCacheKey;

  material.onBeforeCompile = (shader, renderer) => {
    if (typeof prevOnBeforeCompile === 'function') {
      prevOnBeforeCompile.call(material, shader, renderer);
    }

    for (const [k, v] of Object.entries(uniforms)) {
      shader.uniforms[k] = v;
    }

    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <common>',
      `#include <common>
      uniform float uArF90Floor, uArF90Span, uArF90Power, uArF90Min, uArF90Max;
      uniform float uArSpecAAVariance, uArSpecAAThreshold;
      uniform float uArFeatherEdge, uArRimSpecRetention, uArAmbientBounceStrength, uArSpecularCeiling;
      uniform vec3 uArAmbientBounceColor;
      ${GLSL_AR_FRESNEL_CHUNKS}`
    );

    // Stage 1 + 2: Roughness-coupled AR F90 clamp + Kaplanyan/Tokuyoshi geometric specular AA
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <lights_physical_fragment>',
      `#include <lights_physical_fragment>
      {
        material.roughness = arGeometricSpecularAARoughness(
          material.roughness,
          normal,
          uArSpecAAVariance,
          uArSpecAAThreshold
        );
        float _arF90 = arComputeF90(
          material.roughness,
          uArF90Floor,
          uArF90Span,
          uArF90Power,
          uArF90Min,
          uArF90Max
        );
        material.specularF90 = min( material.specularF90, _arF90 );
        #ifdef USE_CLEARCOAT
          material.clearcoatRoughness = arGeometricSpecularAARoughness(
            material.clearcoatRoughness,
            clearcoatNormal,
            uArSpecAAVariance * 0.85,
            uArSpecAAThreshold
          );
          float _arCcF90 = arComputeF90(
            material.clearcoatRoughness,
            uArF90Floor,
            uArF90Span,
            uArF90Power,
            uArF90Min,
            uArF90Max
          );
          material.clearcoatF90 = min( material.clearcoatF90, _arCcF90 );
        #endif
      }`
    );

    // Stage 3: Silhouette Grazing Edge Feathering + Ambient/Atmospheric Bounce + Soft Specular Ceiling
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <lights_fragment_end>',
      `#include <lights_fragment_end>
      {
        float _arFeather = arSilhouetteEdgeFeather( geometryNormal, geometryViewDir, uArFeatherEdge );
        float _arRimAtten = mix( uArRimSpecRetention, 1.0, _arFeather );
        vec3 _arShedSpec = ( reflectedLight.directSpecular + reflectedLight.indirectSpecular ) * ( 1.0 - _arRimAtten );

        reflectedLight.directSpecular *= _arRimAtten;
        reflectedLight.indirectSpecular *= _arRimAtten;

        // Soft-knee specular limiter prevents harsh 1px white clipping on sharp polygon bevels
        reflectedLight.directSpecular = arSoftClampSpecular( reflectedLight.directSpecular, uArSpecularCeiling );
        reflectedLight.indirectSpecular = arSoftClampSpecular( reflectedLight.indirectSpecular, uArSpecularCeiling * 0.92 );

        // Blend attenuated grazing rim energy gently into local ambient/atmospheric bounce
        float _arRimMask = 1.0 - _arFeather;
        vec3 _arLocalBounce = mix( uArAmbientBounceColor, reflectedLight.indirectDiffuse + uArAmbientBounceColor * 0.45, 0.55 );
        float _arShedEnergy = clamp( dot( _arShedSpec, vec3( 0.2126, 0.7152, 0.0722 ) ), 0.0, 0.55 );
        reflectedLight.indirectDiffuse += _arLocalBounce * _arRimMask * ( uArAmbientBounceStrength * ( 0.35 + 0.65 * _arShedEnergy ) );

        #ifdef USE_CLEARCOAT
          clearcoatSpecularDirect *= _arRimAtten;
          clearcoatSpecularIndirect *= _arRimAtten;
        #endif
      }`
    );
  };

  material.customProgramCacheKey = () => {
    const base = typeof prevCacheKey === 'function' ? prevCacheKey.call(material) : '';
    return `${base}|ar_v3_${options.cacheTag || p.label}`;
  };

  material.userData = material.userData || {};
  material.userData.arAtmosphereV3Uniforms = uniforms;
  material.needsUpdate = true;
  return { material, uniforms };
}

/**
 * Traverses a Three.js Scene or Group and patches all MeshStandardMaterial / MeshPhysicalMaterial
 * instances with Anti-Reflection Fresnel Clamping + Specular AA + Silhouette Grazing Feathering.
 */
export function patchSceneAntiReflection(rootObject, options = {}) {
  const patched = [];
  const seen = new Set();
  if (!rootObject || typeof rootObject.traverse !== 'function') return patched;

  rootObject.traverse((node) => {
    if (!node || !node.material) return;
    const mats = Array.isArray(node.material) ? node.material : [node.material];
    for (const mat of mats) {
      if (!mat || seen.has(mat)) continue;
      if (mat.isMeshStandardMaterial || mat.isMeshPhysicalMaterial) {
        if (!options.includeEmissiveOnly && mat.emissiveIntensity > 2.5 && mat.roughness > 0.92) {
          continue;
        }
        seen.add(mat);
        patched.push(patchAntiReflectionPBR(mat, options));
      }
    }
  });
  return patched;
}

/**
 * Creates a Volumetric Depth Atmosphere shader definition compatible with Three.js ShaderPass
 * or standalone WebGL2 fullscreen quads:
 *  - Analytical height-exponential volumetric fog
 *  - Dual-lobe Henyey-Greenstein Mie forward-scatter light shafts
 *  - Subtle shadow-floor atmospheric lift (prevents crushed airless black shadows)
 */
export function createAtmosphereFogShader(options = {}) {
  const p = { ..._resolvePreset(options.preset), ...options };
  const sunDir = options.sunDirection
    ? _toVec3(options.sunDirection).normalize()
    : new THREE.Vector3(0.45, 0.38, -0.80).normalize();

  return {
    name: 'CinemaAtmosphereFogV3',
    uniforms: {
      tDiffuse: { value: null },
      tDepth: { value: options.depthTexture || null },
      uHasDepth: { value: options.depthTexture ? 1.0 : 0.0 },
      uProjectionInverse: { value: new THREE.Matrix4() },
      uCameraMatrixWorld: { value: new THREE.Matrix4() },
      uCameraPos: { value: new THREE.Vector3() },
      uSunDir: { value: sunDir },
      uFogColor: { value: _toVec3(p.fogColor) },
      uMieColor: { value: _toVec3(p.mieColor) },
      uFogDensity: { value: p.fogDensity },
      uFogHeightFalloff: { value: p.fogHeightFalloff },
      uFogBaseHeight: { value: p.fogBaseHeight },
      uFogMaxOpacity: { value: p.fogMaxOpacity },
      uMieStrength: { value: p.mieStrength },
      uMieAnisotropy: { value: p.mieAnisotropy },
      uShadowFloorLift: { value: p.shadowFloorLift },
      uShadowLiftTint: { value: _toVec3(p.shadowLiftTint, [0.88, 0.94, 1.08]) },
      uTime: { value: 0.0 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
      }
    `,
    fragmentShader: /* glsl */ `
      precision highp float;

      uniform sampler2D tDiffuse;
      uniform sampler2D tDepth;
      uniform float uHasDepth;
      uniform mat4 uProjectionInverse;
      uniform mat4 uCameraMatrixWorld;
      uniform vec3 uCameraPos;
      uniform vec3 uSunDir;
      uniform vec3 uFogColor;
      uniform vec3 uMieColor;
      uniform float uFogDensity;
      uniform float uFogHeightFalloff;
      uniform float uFogBaseHeight;
      uniform float uFogMaxOpacity;
      uniform float uMieStrength;
      uniform float uMieAnisotropy;
      uniform float uShadowFloorLift;
      uniform vec3 uShadowLiftTint;
      uniform float uTime;

      varying vec2 vUv;

      ${GLSL_VOLUMETRIC_FOG_CHUNKS}

      vec3 reconstructWorldPos( vec2 uv, float rawDepth ) {
        vec4 clipPos = vec4( uv * 2.0 - 1.0, rawDepth * 2.0 - 1.0, 1.0 );
        vec4 viewPos = uProjectionInverse * clipPos;
        viewPos.xyz /= max( abs( viewPos.w ), 1e-5 );
        return ( uCameraMatrixWorld * vec4( viewPos.xyz, 1.0 ) ).xyz;
      }

      void main() {
        vec4 base = texture2D( tDiffuse, vUv );
        vec3 col = base.rgb;

        float fogFactor = 0.0;
        float miePhase = 0.0;

        if ( uHasDepth > 0.5 ) {
          float rawDepth = texture2D( tDepth, vUv ).r;
          float isSky = step( 0.99985, rawDepth );
          vec3 worldPos = reconstructWorldPos( vUv, min( rawDepth, 0.9996 ) );
          vec3 viewDir = normalize( worldPos - uCameraPos );

          float geomFog = arHeightExpFogFactor(
            uCameraPos,
            worldPos,
            uFogBaseHeight,
            uFogHeightFalloff,
            uFogDensity
          );
          float skyHorizonFog = exp( -max( viewDir.y, 0.0 ) * 6.0 ) * 0.45;
          fogFactor = mix( geomFog, skyHorizonFog, isSky );
          fogFactor = clamp( fogFactor, 0.0, uFogMaxOpacity );

          float cosTheta = clamp( dot( viewDir, normalize( uSunDir ) ), -1.0, 1.0 );
          miePhase = arDualLobeMie( cosTheta, uMieAnisotropy );
        } else {
          // Screen-space atmospheric proxy when no depth buffer is attached
          float horizonBand = exp( -pow( ( vUv.y - 0.62 ) * 2.4, 2.0 ) );
          float radialSun = exp( -dot( vUv - vec2( 0.72, 0.76 ), vUv - vec2( 0.72, 0.76 ) ) * 2.6 );
          fogFactor = clamp( ( horizonBand * 0.48 + 0.14 ) * uFogDensity * 28.0, 0.0, uFogMaxOpacity * 0.65 );
          miePhase = radialSun * 0.85;
        }

        // Subtle atmospheric volumetric shafts modulated softly by screen angle
        float shaftAngle = atan( vUv.y - 0.82, vUv.x - 0.70 );
        float shafts = 0.82 + 0.18 * sin( shaftAngle * 9.0 + uTime * 0.15 );

        vec3 inScatter = uFogColor + uMieColor * ( miePhase * uMieStrength * shafts );
        vec3 atmosphered = mix( col, inScatter, fogFactor );

        // Subtle shadow-floor atmospheric depth lift (breathable shadows, zero crushed void)
        atmosphered = arApplyShadowFloorLift( atmosphered, uShadowFloorLift, uShadowLiftTint );

        gl_FragColor = vec4( max( atmosphered, vec3( 0.0 ) ), base.a );
      }
    `,
  };
}

/**
 * Wraps `createAtmosphereFogShader` in a Three.js `ShaderPass` with live camera sync helpers.
 */
export function createAtmosphereFogPass(options = {}) {
  const shaderDef = createAtmosphereFogShader(options);
  const pass = new ShaderPass(shaderDef);
  pass.syncCamera = (camera) => {
    if (!camera) return;
    pass.uniforms.uProjectionInverse.value.copy(camera.projectionMatrixInverse);
    pass.uniforms.uCameraMatrixWorld.value.copy(camera.matrixWorld);
    camera.getWorldPosition(pass.uniforms.uCameraPos.value);
  };
  pass.setDepthTexture = (depthTexture) => {
    pass.uniforms.tDepth.value = depthTexture || null;
    pass.uniforms.uHasDepth.value = depthTexture ? 1.0 : 0.0;
  };
  return pass;
}

/**
 * Creates the Filmic Highlight Shoulder + Warm Amber-Red Halation + Edge-Aware Micro-Feathering
 * shader definition:
 *  - Soft-knee highlight compression rolling harsh > 0.82 white specular spikes smoothly into
 *    creamy filmic roll-off (<= 0.93 non-emissive ceiling)
 *  - Edge-aware micro-feathering targeting ONLY hot high-luminance grazing rims so midtone
 *    textures remain crisp
 *  - Warm amber-red 35mm optical halation bleed around specular crests
 */
export function createARHighlightRollOffShader(options = {}) {
  const p = { ..._resolvePreset(options.preset), ...options };
  const width = options.width || 1280;
  const height = options.height || 720;

  return {
    name: 'CinemaARHighlightRollOffV3',
    uniforms: {
      tDiffuse: { value: null },
      uResolution: { value: new THREE.Vector2(width, height) },
      uFrame: { value: 1.0 },
      uHighlightKnee: { value: p.highlightKnee },
      uHighlightCeiling: { value: p.highlightCeiling },
      uHighlightSlope: { value: p.highlightSlope },
      uHalationThreshold: { value: p.halationThreshold },
      uHalationStrength: { value: p.halationStrength },
      uHalationRadius: { value: p.halationRadius },
      uHalationTint: { value: _toVec3(p.halationTint, [1.0, 0.50, 0.22]) },
      uEdgeFeatherStrength: { value: p.edgeFeatherStrength },
      uEdgeLumaLow: { value: p.edgeLumaLow },
      uEdgeLumaHigh: { value: p.edgeLumaHigh },
      uDitherStrength: { value: p.ditherStrength },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
      }
    `,
    fragmentShader: /* glsl */ `
      precision highp float;

      uniform sampler2D tDiffuse;
      uniform vec2 uResolution;
      uniform float uFrame;
      uniform float uHighlightKnee;
      uniform float uHighlightCeiling;
      uniform float uHighlightSlope;
      uniform float uHalationThreshold;
      uniform float uHalationStrength;
      uniform float uHalationRadius;
      uniform vec3 uHalationTint;
      uniform float uEdgeFeatherStrength;
      uniform float uEdgeLumaLow;
      uniform float uEdgeLumaHigh;
      uniform float uDitherStrength;

      varying vec2 vUv;

      ${GLSL_FILMIC_ROLLOFF_CHUNKS}

      void main() {
        vec2 tx = 1.0 / max( uResolution, vec2( 1.0 ) );
        vec4 centerSample = texture2D( tDiffuse, vUv );
        vec3 cC = centerSample.rgb;

        // 3x3 Sobel luminance gradient to isolate sharp hot white silhouette edges
        vec3 cTL = texture2D( tDiffuse, clamp( vUv + tx * vec2( -1.0,  1.0 ), 0.001, 0.999 ) ).rgb;
        vec3 cTC = texture2D( tDiffuse, clamp( vUv + tx * vec2(  0.0,  1.0 ), 0.001, 0.999 ) ).rgb;
        vec3 cTR = texture2D( tDiffuse, clamp( vUv + tx * vec2(  1.0,  1.0 ), 0.001, 0.999 ) ).rgb;
        vec3 cML = texture2D( tDiffuse, clamp( vUv + tx * vec2( -1.0,  0.0 ), 0.001, 0.999 ) ).rgb;
        vec3 cMR = texture2D( tDiffuse, clamp( vUv + tx * vec2(  1.0,  0.0 ), 0.001, 0.999 ) ).rgb;
        vec3 cBL = texture2D( tDiffuse, clamp( vUv + tx * vec2( -1.0, -1.0 ), 0.001, 0.999 ) ).rgb;
        vec3 cBC = texture2D( tDiffuse, clamp( vUv + tx * vec2(  0.0, -1.0 ), 0.001, 0.999 ) ).rgb;
        vec3 cBR = texture2D( tDiffuse, clamp( vUv + tx * vec2(  1.0, -1.0 ), 0.001, 0.999 ) ).rgb;

        float yTL = arLuma( cTL ), yTC = arLuma( cTC ), yTR = arLuma( cTR );
        float yML = arLuma( cML ), yC  = arLuma( cC  ), yMR = arLuma( cMR );
        float yBL = arLuma( cBL ), yBC = arLuma( cBC ), yBR = arLuma( cBR );

        float gx = -yTL + yTR - 2.0 * yML + 2.0 * yMR - yBL + yBR;
        float gy = -yTL - 2.0 * yTC - yTR + yBL + 2.0 * yBC + yBR;
        float edgeMag = sqrt( gx * gx + gy * gy ) * 0.25;

        float maxLocalY = max( yC, max( max( yTC, yBC ), max( yML, yMR ) ) );
        float chroma = max( cC.r, max( cC.g, cC.b ) ) - min( cC.r, min( cC.g, cC.b ) );

        // Hot grazing rim mask: active ONLY on bright low-chroma strong edges
        float hotEdgeMask = smoothstep( 0.08, 0.34, edgeMag )
          * smoothstep( uEdgeLumaLow, uEdgeLumaHigh, maxLocalY )
          * ( 1.0 - 0.50 * smoothstep( 0.16, 0.48, chroma ) );

        // Anisotropic edge micro-feathering: biases slightly toward softer local average
        vec3 softAvg = ( cC * 2.0 + cTC + cBC + cML + cMR + 0.5 * ( cTL + cTR + cBL + cBR ) ) / 8.0;
        vec3 col = mix( cC, softAvg, hotEdgeMask * uEdgeFeatherStrength );

        // AR grazing specular attenuation directly along hot white rims
        float rimDamp = 1.0 - hotEdgeMask * 0.14 * smoothstep( uEdgeLumaLow, 1.0, yC );
        col *= rimDamp;

        // Soft-knee filmic highlight shoulder roll-off (> 0.82 -> <= 0.93 creamy roll-off)
        col = arFilmicHighlightShoulder( col, uHighlightKnee, uHighlightCeiling, uHighlightSlope );

        // 8-tap warm amber-red halation ring around specular highlights
        vec3 halo = vec3( 0.0 );
        float r1 = uHalationRadius;
        float r2 = uHalationRadius * 2.1;
        vec2 offsets[8];
        offsets[0] = vec2(  r1,  0.0 );
        offsets[1] = vec2( -r1,  0.0 );
        offsets[2] = vec2(  0.0,  r1 );
        offsets[3] = vec2(  0.0, -r1 );
        offsets[4] = vec2(  r2 * 0.707,  r2 * 0.707 );
        offsets[5] = vec2( -r2 * 0.707,  r2 * 0.707 );
        offsets[6] = vec2(  r2 * 0.707, -r2 * 0.707 );
        offsets[7] = vec2( -r2 * 0.707, -r2 * 0.707 );

        for ( int i = 0; i < 8; i++ ) {
          vec3 s = texture2D( tDiffuse, clamp( vUv + tx * offsets[i], 0.001, 0.999 ) ).rgb;
          float sy = arLuma( s );
          float excess = max( sy - uHalationThreshold, 0.0 ) / max( 1.0 - uHalationThreshold, 0.05 );
          halo += s * ( excess * excess );
        }
        halo *= 0.125;
        vec3 warmHalo = halo * uHalationTint * uHalationStrength;

        // Screen-like additive blend capped cleanly inside highlight ceiling
        col = col + warmHalo * ( 1.0 - col * 0.65 );
        col = arFilmicHighlightShoulder( col, uHighlightKnee + 0.03, uHighlightCeiling + 0.015, uHighlightSlope * 0.9 );

        // Sine-free optical micro-dither (eliminates 8-bit fog/shoulder banding)
        float n = arHash13( vec3( floor( gl_FragCoord.xy ), mod( uFrame, 1024.0 ) + 1.0 ) ) - 0.5;
        col += vec3( n * uDitherStrength );

        gl_FragColor = vec4( clamp( col, 0.0, 1.0 ), centerSample.a );
      }
    `,
  };
}

/**
 * Instantiates a ready-to-add Three.js `ShaderPass` for Filmic Highlight Shoulder +
 * Warm Halation + Edge-Aware Micro-Feathering.
 */
export function createARHighlightRollOffPass(width = 1280, height = 720, options = {}) {
  const shaderDef = createARHighlightRollOffShader({ ...options, width, height });
  const pass = new ShaderPass(shaderDef);
  pass.setSize = (w, h) => {
    pass.uniforms.uResolution.value.set(w, h);
  };
  pass.setPreset = (presetName) => {
    const p = _resolvePreset(presetName);
    pass.uniforms.uHighlightKnee.value = p.highlightKnee;
    pass.uniforms.uHighlightCeiling.value = p.highlightCeiling;
    pass.uniforms.uHighlightSlope.value = p.highlightSlope;
    pass.uniforms.uHalationThreshold.value = p.halationThreshold;
    pass.uniforms.uHalationStrength.value = p.halationStrength;
    pass.uniforms.uHalationRadius.value = p.halationRadius;
    pass.uniforms.uHalationTint.value.set(p.halationTint[0], p.halationTint[1], p.halationTint[2]);
    pass.uniforms.uEdgeFeatherStrength.value = p.edgeFeatherStrength;
    pass.uniforms.uEdgeLumaLow.value = p.edgeLumaLow;
    pass.uniforms.uEdgeLumaHigh.value = p.edgeLumaHigh;
    pass.uniforms.uDitherStrength.value = p.ditherStrength;
  };
  return pass;
}

/**
 * One-line drop-in integrator: patches scene PBR materials and appends Volumetric Atmosphere +
 * Filmic AR Highlight Roll-Off passes to an existing Three.js EffectComposer.
 */
export function attachCinemaAtmosphereARv3({
  scene,
  camera,
  composer,
  width = 1280,
  height = 720,
  depthTexture = null,
  preset = 'cinema_velvet',
  sunDirection = null,
} = {}) {
  const patchedMaterials = scene ? patchSceneAntiReflection(scene, { preset }) : [];
  const fogPass = createAtmosphereFogPass({ preset, depthTexture, sunDirection });
  const rollOffPass = createARHighlightRollOffPass(width, height, { preset });

  if (composer && typeof composer.addPass === 'function') {
    composer.addPass(fogPass);
    composer.addPass(rollOffPass);
  }

  return {
    patchedMaterials,
    fogPass,
    rollOffPass,
    syncCamera(cam = camera) {
      fogPass.syncCamera(cam);
    },
    setSize(w, h) {
      rollOffPass.setSize(w, h);
    },
    setPreset(presetName) {
      const p = _resolvePreset(presetName);
      rollOffPass.setPreset(presetName);
      fogPass.uniforms.uFogDensity.value = p.fogDensity;
      fogPass.uniforms.uFogHeightFalloff.value = p.fogHeightFalloff;
      fogPass.uniforms.uFogMaxOpacity.value = p.fogMaxOpacity;
      fogPass.uniforms.uFogColor.value.set(p.fogColor[0], p.fogColor[1], p.fogColor[2]);
      fogPass.uniforms.uMieColor.value.set(p.mieColor[0], p.mieColor[1], p.mieColor[2]);
      fogPass.uniforms.uMieStrength.value = p.mieStrength;
      fogPass.uniforms.uMieAnisotropy.value = p.mieAnisotropy;
      fogPass.uniforms.uShadowFloorLift.value = p.shadowFloorLift;
      for (const { uniforms } of patchedMaterials) {
        uniforms.uArF90Floor.value = p.f90Floor;
        uniforms.uArF90Span.value = p.f90Span;
        uniforms.uArF90Power.value = p.f90Power;
        uniforms.uArF90Min.value = p.f90Min;
        uniforms.uArF90Max.value = p.f90Max;
        uniforms.uArFeatherEdge.value = p.featherEdge;
        uniforms.uArRimSpecRetention.value = p.rimSpecRetention;
        uniforms.uArSpecularCeiling.value = p.specularCeiling;
      }
    },
  };
}
