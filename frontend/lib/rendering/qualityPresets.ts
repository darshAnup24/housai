/**
 * Rendering quality presets for VIZU.
 *
 * This is the typed source of truth. The project is intentionally zero-build and
 * the browser loads `qualityPresets.js` (the hand-compiled mirror of this file).
 * Keep both files in sync when changing values.
 *
 * Four tiers are exposed: Low / Medium / High / Ultra. The viewer also accepts the
 * friendly aliases `performance` (Low) and `balanced` (Medium).
 */
import * as THREE from 'three';

export type QualityKey = 'low' | 'medium' | 'high' | 'ultra';
export type QualityAlias = 'performance' | 'balanced';
export type ResolvedQuality = QualityKey | QualityAlias;

export interface QualityPreset {
  label: string;
  /** Sun shadow map resolution. Architectural dimensions are never changed by quality. */
  shadowMapSize: number;
  shadowType: number;
  shadowRadius: number;
  shadows: boolean;
  /** Cap applied to window.devicePixelRatio. */
  pixelRatioCap: number;
  antialias: boolean;
  anisotropy: number;
  /** Longest edge of a loaded PBR texture, in pixels. */
  textureSize: 512 | 1024 | 2048;
  postProcessing: boolean;
  bloom: boolean;
  ssao: boolean;
  dof: boolean;
  toneMapping: number;
  toneMappingExposure: number;
  environmentIntensity: number;
  maxLights: number;
  instancing: boolean;
  lod: boolean;
}

const ACES = THREE.ACESFilmicToneMapping;

export const QUALITY_PRESETS: Record<QualityKey, QualityPreset> = {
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

export const QUALITY_KEYS: QualityKey[] = ['low', 'medium', 'high', 'ultra'];
export const DEFAULT_QUALITY: QualityKey = 'medium';

/** Conservative device capability check used only when no explicit preset was chosen. */
export function detectQuality(): QualityKey {
  if (typeof navigator === 'undefined') return DEFAULT_QUALITY;
  const mobile = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || '');
  const cores = navigator.hardwareConcurrency || 4;
  const memory = (navigator as Navigator & { deviceMemory?: number }).deviceMemory || 4;
  if (mobile || cores <= 4 || memory <= 4) return 'low';
  if (cores >= 8 && memory >= 8) return 'high';
  return DEFAULT_QUALITY;
}

const ALIASES: Record<QualityAlias, QualityKey> = {
  performance: 'low',
  balanced: 'medium',
};

export function resolveQualityKey(key: ResolvedQuality | string | null | undefined): QualityKey {
  if (!key) return DEFAULT_QUALITY;
  if (key in ALIASES) return ALIASES[key as QualityAlias];
  return (key in QUALITY_PRESETS ? key : DEFAULT_QUALITY) as QualityKey;
}

export function getQualityPreset(key: ResolvedQuality | string | null | undefined): QualityPreset {
  return QUALITY_PRESETS[resolveQualityKey(key)];
}

/** Apply a preset to a WebGLRenderer without touching scene geometry or dimensions. */
export function applyPresetToRenderer(renderer: THREE.WebGLRenderer, key: ResolvedQuality | string | null | undefined): QualityPreset {
  const preset = getQualityPreset(key);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, preset.pixelRatioCap));
  renderer.shadowMap.enabled = preset.shadows;
  renderer.shadowMap.type = preset.shadowType;
  renderer.toneMapping = preset.toneMapping;
  renderer.toneMappingExposure = preset.toneMappingExposure;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  return preset;
}

/** Apply shadow settings to every shadow-casting light (sun and artificial lights). */
export function applyPresetToLights(scene: THREE.Scene, key: ResolvedQuality | string | null | undefined): QualityPreset {
  const preset = getQualityPreset(key);
  scene.traverse((object) => {
    const light = object as THREE.Light & { shadow?: THREE.LightShadow };
    if (!light.isLight || !light.shadow) return;
    light.castShadow = preset.shadows && !!light.userData?.vizuSun;
    if (light.shadow.mapSize.x !== preset.shadowMapSize) {
      light.shadow.mapSize.set(preset.shadowMapSize, preset.shadowMapSize);
      light.shadow.map?.dispose();
      light.shadow.map = null as unknown as THREE.WebGLRenderTarget;
      light.shadow.needsUpdate = true;
    }
    light.shadow.radius = preset.shadowRadius;
  });
  return preset;
}
