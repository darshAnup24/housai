// ---------- WebGPU investigation (informational, no experimental default) ----------
// Three.js r186 ships `three/webgpu` (WebGPURenderer) and the TSL node materials.
// It is NOT enabled by default in VIZU because:
//   1. the existing engine, CSS2DRenderer, PMREM and the post-processing addons
//      (EffectComposer/GTAOPass/UnrealBloomPass) are WebGL-specific;
//   2. WebGPU requires a secure context and a browser with navigator.gpu enabled;
//   3. mixing node materials with the engine's MeshStandardMaterial pipeline would
//      mean maintaining two material paths — a regression risk for house generation.
//
// This module lets the viewer report capability honestly and can be used by a
// future isolated renderer experiment. WebGL remains the production path.

import * as THREE from 'three';

export function webGPUTier() {
  if (typeof navigator === 'undefined') return 'unavailable';
  if (!window.isSecureContext) return 'insecure-context';
  if (!navigator.gpu) return 'unsupported';
  return 'available';
}

export async function probeWebGPU() {
  if (webGPUTier() !== 'available') return { tier: webGPUTier(), adapter: null };
  try {
    const adapter = await navigator.gpu.requestAdapter({ powerPreference: 'high-performance' });
    return { tier: adapter ? 'available' : 'no-adapter', adapter: Boolean(adapter) };
  } catch (e) {
    return { tier: 'error', adapter: null, error: e.message };
  }
}

export function rendererInfo(renderer) {
  const gl = renderer?.getContext?.();
  return {
    api: 'WebGL2',
    version: gl?.getParameter?.(gl.VERSION) || null,
    maxTextureSize: gl?.getParameter?.(gl.MAX_TEXTURE_SIZE) || null,
    threeRevision: THREE.REVISION,
  };
}
