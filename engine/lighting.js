// ---------- Environment lighting & photorealistic lights (additive) ----------
// Enhances the lighting built by engine.js without rebuilding the engine:
//   - sun-sky HDRI (CC0) prefiltered through PMREM for correct roughness response
//   - directional sun with soft, correctly fitted shadow maps
//   - hemisphere skylight/ground bounce
//   - physically-based warm interior point lights (candela units in Three.js r155+)
//   - day / warm / night presets that can be switched without reloading the house
//
// Three.js r186 has physically-correct light units by default. The obsolete
// `renderer.physicallyCorrectLights` switch is intentionally NOT used.

import * as THREE from 'three';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { getQualityPreset } from '../frontend/lib/rendering/qualityPresets.js';

const HDRI_URL = new URL('../assets/environment/hdri/noon_grass_1k.hdr', import.meta.url).href;
const MODES = {
  day: { sun: '#fff3e0', sunIntensity: 2.6, hemi: 0.55, interior: 0.0, env: 1.0, background: true },
  warm: { sun: '#ffd7a0', sunIntensity: 1.9, hemi: 0.38, interior: 1.0, env: 0.75, background: true },
  night: { sun: '#a9c3e8', sunIntensity: 0.25, hemi: 0.18, interior: 1.6, env: 0.3, background: false },
};

const controllers = new WeakMap();

function labelPoint(poly) {
  const ys = [...new Set(poly.map(p => p[1]))].sort((a, b) => a - b);
  let best = null;
  for (let i = 0; i + 1 < ys.length; i++) {
    const y = (ys[i] + ys[i + 1]) / 2, xs = [];
    poly.forEach((p, k) => {
      const q = poly[(k + 1) % poly.length];
      if ((p[1] <= y && q[1] > y) || (q[1] <= y && p[1] > y))
        xs.push(p[0] + (y - p[1]) * (q[0] - p[0]) / (q[1] - p[1]));
    });
    xs.sort((a, b) => a - b);
    for (let k = 0; k + 1 < xs.length; k += 2) {
      const s = (xs[k + 1] - xs[k]) * (ys[i + 1] - ys[i]);
      if (!best || s > best.s) best = { s, x: (xs[k] + xs[k + 1]) / 2, y };
    }
  }
  return best ? [best.x, best.y] : poly[0];
}

function removeEngineLights(scene) {
  const toRemove = [];
  scene.traverse(o => { if (o.isLight && o.userData.engineLight) toRemove.push(o); });
  for (const l of toRemove) {
    if (l.target?.parent) scene.remove(l.target);
    scene.remove(l);
    l.dispose?.();
  }
}

export async function loadHDRIEnvironment(url, renderer) {
  try {
    const hdr = await new Promise((resolve, reject) => {
      new HDRLoader().load(url || HDRI_URL, resolve, undefined, reject);
    });
    hdr.mapping = THREE.EquirectangularReflectionMapping;
    // PMREM prefilters the environment for every roughness level: this is what
    // makes glossy granite and brass respond plausibly to the sky.
    if (renderer) {
      const pmrem = new THREE.PMREMGenerator(renderer);
      pmrem.compileEquirectangularShader();
      const env = pmrem.fromEquirectangular(hdr).texture;
      pmrem.dispose();
      hdr.dispose();
      return env;
    }
    return hdr;
  } catch (e) {
    console.info('[VIZU] HDRI unavailable; keeping the procedural RoomEnvironment.', e.message);
    return null;
  }
}

/**
 * Enhance lighting. Returns a controller { setMode, setQuality, dispose, lights }.
 * Safe to call once after engine.start(); repeated calls remove prior VIZU lights.
 */
export async function enhanceLighting({
  scene, renderer, house = {}, boundsCenter, boundsRadius = 10,
  hdriUrl = HDRI_URL, quality = 'medium', mode = 'day', interiorLights = true,
} = {}) {
  if (!scene) return null;
  removeEngineLights(scene);
  controllers.get(scene)?.dispose();

  const preset = getQualityPreset(quality);
  const center = boundsCenter?.clone?.() || new THREE.Vector3();
  const radius = Math.max(boundsRadius || 10, 4);
  const config = MODES[mode] || MODES.day;

  const sun = new THREE.DirectionalLight(config.sun, config.sunIntensity);
  const [sx, sz] = house.sun || [-0.6, 0.8];
  sun.position.set(center.x + sx * radius, radius * 1.35, center.z + sz * radius);
  sun.target.position.copy(center);
  sun.castShadow = preset.shadows;
  sun.shadow.mapSize.set(preset.shadowMapSize, preset.shadowMapSize);
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.022;
  sun.shadow.radius = preset.shadowRadius;
  Object.assign(sun.shadow.camera, {
    left: -radius * 1.15, right: radius * 1.15,
    top: radius * 1.15, bottom: -radius * 1.15,
    near: 0.5, far: radius * 4,
  });
  sun.shadow.camera.updateProjectionMatrix();
  sun.userData.engineLight = true;
  sun.userData.vizuLight = true;
  sun.userData.vizuSun = true;
  scene.add(sun, sun.target);

  const hemi = new THREE.HemisphereLight('#e8f2ff', '#a99a82', config.hemi);
  hemi.userData.engineLight = true;
  hemi.userData.vizuLight = true;
  scene.add(hemi);

  // Interior fixtures. PointLight intensity is candela; 35-60 cd per room gives a
  // plausible 2700 K ceiling light without blowing out nearby surfaces.
  const interior = [];
  const ceiling = house.ceilingHeight || 2.6;
  const rooms = (house.rooms || []).filter(r => !r.outdoor && r.polygon?.length);
  for (const r of rooms.slice(0, preset.maxLights - 2)) {
    const [lx, ly] = labelPoint(r.polygon);
    const light = new THREE.PointLight('#ffce94', 45 * config.interior, 7, 2);
    light.position.set(lx, (r.level || 0) + ceiling - 0.35, ly);
    light.castShadow = false;
    light.userData.engineLight = true;
    light.userData.vizuLight = true;
    light.userData.vizuInterior = true;
    scene.add(light);
    interior.push(light);
  }

  const envs = [];
  const controller = {
    sun, hemi, interior, mode,
    async setMode(next) {
      const c = MODES[next] || MODES.day;
      controller.mode = next;
      sun.color.set(c.sun);
      sun.intensity = c.sunIntensity;
      hemi.intensity = c.hemi;
      for (const l of interior) l.intensity = 45 * c.interior;
      scene.environmentIntensity = preset.environmentIntensity * c.env;
      if (c.background && envs.length) {
        scene.background = envs[0];
        scene.backgroundIntensity = 0.85;
        scene.backgroundBlurriness = 0.02;
      } else {
        scene.background = new THREE.Color(next === 'night' ? '#12161c' : '#e9ebe6');
      }
    },
    setQuality(next) {
      const q = getQualityPreset(next);
      sun.castShadow = q.shadows;
      sun.shadow.mapSize.set(q.shadowMapSize, q.shadowMapSize);
      sun.shadow.map?.dispose();
      sun.shadow.map = null;
      sun.shadow.needsUpdate = true;
      sun.shadow.radius = q.shadowRadius;
      scene.environmentIntensity = q.environmentIntensity * (MODES[controller.mode]?.env ?? 1);
    },
    dispose() {
      removeEngineLights(scene);
    },
  };
  controllers.set(scene, controller);

  // Renderer colour management is handled by engine.js / applyPresetToRenderer.
  // HDRI loads asynchronously; the existing RoomEnvironment stays visible until then.
  const env = await loadHDRIEnvironment(hdriUrl, renderer);
  if (env && controllers.get(scene) === controller) {
    envs.push(env);
    scene.environment = env;
    scene.environmentIntensity = preset.environmentIntensity * config.env;
    if (config.background) {
      scene.background = env;
      scene.backgroundIntensity = 0.85;
      scene.backgroundBlurriness = 0.02;
    }
  }
  return controller;
}

export function getLightingController(scene) { return controllers.get(scene) || null; }
