// Hand-compiled mirror of qualityPresets.ts — the browser loads this file directly
// (the project has no build step). Keep both files in sync.
import * as THREE from 'three';

const ACES = THREE.ACESFilmicToneMapping;

export const QUALITY_PRESETS = {
  low: {
    label: 'Low',
    shadowMapSize: 1024,
    shadowType: THREE.PCFShadowMap,
    shadowRadius: 1,
    shadows: true,
    pixelRatioCap: 1,
    antialias: true,
    anisotropy: 4,
    textureSize: 512,
    postProcessing: false,
    bloom: false,
    ssao: false,
    dof: false,
    toneMapping: ACES,
    toneMappingExposure: 1.0,
    environmentIntensity: 0.45,
    maxLights: 4,
    instancing: true,
    lod: true,
  },
  medium: {
    label: 'Medium',
    shadowMapSize: 2048,
    shadowType: THREE.PCFShadowMap,
    shadowRadius: 2,
    shadows: true,
    pixelRatioCap: 1.5,
    antialias: true,
    anisotropy: 8,
    textureSize: 1024,
    postProcessing: false,
    bloom: false,
    ssao: false,
    dof: false,
    toneMapping: ACES,
    toneMappingExposure: 1.0,
    environmentIntensity: 0.6,
    maxLights: 8,
    instancing: true,
    lod: true,
  },
  high: {
    label: 'High',
    shadowMapSize: 2048,
    shadowType: THREE.PCFShadowMap,
    shadowRadius: 3,
    shadows: true,
    pixelRatioCap: 2,
    antialias: true,
    anisotropy: 16,
    textureSize: 1024,
    postProcessing: true,
    bloom: true,
    ssao: true,
    dof: false,
    toneMapping: ACES,
    toneMappingExposure: 1.05,
    environmentIntensity: 0.75,
    maxLights: 12,
    instancing: true,
    lod: true,
  },
  ultra: {
    label: 'Ultra',
    shadowMapSize: 4096,
    shadowType: THREE.PCFShadowMap,
    shadowRadius: 4,
    shadows: true,
    pixelRatioCap: 2,
    antialias: true,
    anisotropy: 16,
    textureSize: 2048,
    postProcessing: true,
    bloom: true,
    ssao: true,
    dof: false,
    toneMapping: ACES,
    toneMappingExposure: 1.05,
    environmentIntensity: 0.9,
    maxLights: 16,
    instancing: true,
    lod: true,
  },
};

export const QUALITY_KEYS = ['low', 'medium', 'high', 'ultra'];
export const DEFAULT_QUALITY = 'medium';

/** Conservative device capability check used only when the user selects Auto. */
export function detectQuality() {
  if (typeof navigator === 'undefined') return DEFAULT_QUALITY;
  const mobile = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || '');
  const cores = navigator.hardwareConcurrency || 4;
  const memory = navigator.deviceMemory || 4;
  if (mobile || cores <= 4 || memory <= 4) return 'low';
  if (cores >= 8 && memory >= 8) return 'high';
  return DEFAULT_QUALITY;
}

const ALIASES = { performance: 'low', balanced: 'medium' };

export function resolveQualityKey(key) {
  if (!key) return DEFAULT_QUALITY;
  if (Object.prototype.hasOwnProperty.call(ALIASES, key)) return ALIASES[key];
  return Object.prototype.hasOwnProperty.call(QUALITY_PRESETS, key) ? key : DEFAULT_QUALITY;
}

export function getQualityPreset(key) {
  return QUALITY_PRESETS[resolveQualityKey(key)];
}

export function applyPresetToRenderer(renderer, key) {
  const preset = getQualityPreset(key);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, preset.pixelRatioCap));
  renderer.shadowMap.enabled = preset.shadows;
  renderer.shadowMap.type = preset.shadowType;
  renderer.toneMapping = preset.toneMapping;
  renderer.toneMappingExposure = preset.toneMappingExposure;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  return preset;
}

export function applyPresetToLights(scene, key) {
  const preset = getQualityPreset(key);
  scene.traverse((object) => {
    const light = object;
    if (!light.isLight || !light.shadow) return;
    light.castShadow = preset.shadows && !!light.userData?.vizuSun;
    if (light.shadow.mapSize.x !== preset.shadowMapSize) {
      light.shadow.mapSize.set(preset.shadowMapSize, preset.shadowMapSize);
      light.shadow.map?.dispose();
      light.shadow.map = null;
      light.shadow.needsUpdate = true;
    }
    light.shadow.radius = preset.shadowRadius;
  });
  return preset;
}
