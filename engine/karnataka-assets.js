// ---------- Karnataka traditional architecture asset loader (additive) ----------
// Loads GLB assets from assets/architecture/karnataka/ with graceful fallback to the
// procedural geometry in engine/architecture.js and engine/interiors.js. The engine
// is not rebuilt; GLB loading is optional and works alongside the existing pipeline.
// Paths are resolved relative to this module (import.meta.url) so the loader works
// from both /viewer.html and /frontend/vizu-viewer.html.

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { ARCHITECTURE_PIECES } from './architecture.js';
import { INTERIOR_PIECES } from './interiors.js';
import { mat } from './materials.js';

const BASE = new URL('../assets/architecture/karnataka/', import.meta.url).href;
const MANIFEST = new URL('manifest.json', BASE).href;
const DRACO_DECODER = 'https://cdn.jsdelivr.net/npm/three@0.186.0/examples/jsm/libs/draco/';

let loader = null;
let manifestPromise = null;
const glbCache = new Map();   // file -> Promise<Object3D>
const instanceCache = new Map(); // file -> cached source scene

function getLoader() {
  if (loader) return loader;
  loader = new GLTFLoader();
  try {
    const draco = new DRACOLoader().setDecoderPath(DRACO_DECODER);
    loader.setDRACOLoader(draco);
  } catch (e) {
    console.info('[VIZU] Draco decoder unavailable; loading uncompressed GLBs.', e.message);
  }
  return loader;
}

/** Fetch and cache the asset manifest. Returns {} when unavailable (offline safe). */
export async function loadManifest() {
  if (!manifestPromise) {
    manifestPromise = (async () => {
      // Some browsers abort fetches started while the initial module graph is
      // still loading. Retry once off the critical path before falling back.
      for (let attempt = 0; attempt < 2; attempt++) {
        try {
          const response = await fetch(MANIFEST);
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          return await response.json();
        } catch (e) {
          if (attempt) {
            console.info('[VIZU] Karnataka asset manifest unavailable; using procedural pieces.', e.message);
            return {};
          }
          await new Promise(resolve => setTimeout(resolve, 250));
        }
      }
      return {};
    })();
  }
  return manifestPromise;
}

async function manifestEntry(category, key) {
  const manifest = await loadManifest();
  return manifest?.categories?.[category]?.[key] || null;
}

// A minimal drawing context that produces real geometry for procedural fallbacks.
// It mirrors the context supplied by engine.js without importing the engine itself.
function fallbackContext() {
  const boxGeometry = (w, h, d) => {
    const g = new THREE.BoxGeometry(Math.max(w, 0.001), Math.max(h, 0.001), Math.max(d, 0.001));
    const uv = g.attributes.uv;
    const faces = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];
    for (let f = 0; f < 6; f++) for (let i = 0; i < 4; i++) {
      const k = f * 4 + i; uv.setXY(k, uv.getX(k) * faces[f][0], uv.getY(k) * faces[f][1]);
    }
    return g;
  };
  const add = (g, geometry, material, x, y, z) => {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(x, y, z); mesh.castShadow = mesh.receiveShadow = true; g.add(mesh); return mesh;
  };
  return {
    THREE,
    mat,
    wall: (type, color) => mat(color || '#f3f1ea', 'satin'),
    drawnTexture: () => ({ texture: null, canvas: null }),
    interactive: () => {}, animate: () => {},
    tr: v => v, t: k => k, lang: 'en', waterSound: () => ({ start() {}, stop() {} }),
    box(g, x1, y1, z1, x2, y2, z2, m) {
      return add(g, boxGeometry(x2 - x1, y2 - y1, z2 - z1), m, (x1 + x2) / 2, (y1 + y2) / 2, (z1 + z2) / 2);
    },
    rounded(g, x1, y1, z1, x2, y2, z2, r, m) { return this.box(g, x1, y1, z1, x2, y2, z2, m); },
    cylinder(g, rTop, rBottom, h, x, y, z, m, segments = 16) {
      return add(g, new THREE.CylinderGeometry(rTop, rBottom, h, segments), m, x, y, z);
    },
    light(g, x, y, z, color, intensity, range) {
      const l = new THREE.PointLight(color, intensity, range, 2); l.position.set(x, y, z); g.add(l); return l;
    },
  };
}

/** Load a GLB by manifest category/key. Returns a clone ready to place in the scene. */
export async function loadKarnatakaAsset(category, key, { useCache = true } = {}) {
  const entry = await manifestEntry(category, key);
  if (!entry?.file) return null;
  const file = entry.file;

  try {
    if (!glbCache.has(file)) {
      glbCache.set(file, getLoader().loadAsync(new URL(file, BASE).href).then(gltf => gltf.scene));
    }
    const source = await glbCache.get(file);
    if (!source) throw new Error('empty GLB scene');
    const scene = source.clone(true);
    scene.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; o.frustumCulled = true; } });
    if (useCache && entry.instanced) instanceCache.set(file, source);
    return scene;
  } catch (e) {
    console.info(`[VIZU] GLB ${file} unavailable (${e.message}); using ${entry.fallback || 'no'} fallback.`);
    glbCache.delete(file);
  }

  const draw = ARCHITECTURE_PIECES[entry.fallback] || INTERIOR_PIECES[entry.fallback];
  if (!draw) return null;
  const group = new THREE.Group();
  try { draw(entry.params || {}, group, fallbackContext()); }
  catch (e) { console.warn(`[VIZU] fallback for ${key} failed:`, e.message); }
  return group;
}

/** Build an InstancedMesh from a repeated GLB part, for verandah posts etc. */
export function instancedFromGLB(source, count) {
  const mesh = [];
  source.traverse(o => { if (o.isMesh) mesh.push(o); });
  if (!mesh.length) return null;
  const group = new THREE.Group();
  for (const part of mesh) {
    const inst = new THREE.InstancedMesh(part.geometry, part.material, count);
    inst.name = `${source.name || 'asset'}:${part.name || 'mesh'}`;
    inst.castShadow = inst.receiveShadow = true;
    inst.userData.isInstancedAsset = true;
    group.add(inst);
  }
  return group;
}

/** Preload all assets in the manifest that are marked `preload`, in parallel. */
export function preloadKarnatakaAssets(limit = 12) {
  return loadManifest().then(async manifest => {
    const jobs = [];
    for (const cat of Object.values(manifest?.categories || {})) {
      for (const [key, entry] of Object.entries(cat)) {
        if (entry.preload && jobs.length < limit) jobs.push(loadKarnatakaAsset(Object.keys(manifest.categories).find(c => manifest.categories[c][key] === entry), key));
      }
    }
    await Promise.allSettled(jobs);
    return glbCache.size;
  });
}

// ---------- Karnataka style presets ----------
export const KARNATAKA_STYLES = {
  coastal_karnataka: {
    label: 'Traditional Coastal Karnataka',
    walls: 'lime-plaster', roof: 'mangalore-tiles', pillars: 'carved teak',
    flooring: 'traditional-flooring', doors: 'carved teak', ironwork: 'brass',
    description: 'White limewashed walls, deep tiled eaves, carved teak columns and a shaded verandah.',
  },
  malnad: {
    label: 'Malnad',
    walls: 'lime-plaster', roof: 'mangalore-tiles', pillars: 'teak',
    flooring: 'natural-stone', doors: 'teak', ironwork: 'brass',
    description: 'Heavy sloped roofs and teak structures for heavy monsoon rain and forest humidity.',
  },
  north_karnataka: {
    label: 'North Karnataka',
    walls: 'laterite-masonry', roof: 'mangalore-tiles', pillars: 'stone',
    flooring: 'polished-granite', doors: 'teak', ironwork: 'steel',
    description: 'Laterite masonry and granite floors, compact shaded verandahs and deep recesses.',
  },
  contemporary_karnataka: {
    label: 'Contemporary traditional fusion',
    walls: 'lime-plaster', roof: 'mangalore-tiles', pillars: 'teak',
    flooring: 'polished-granite', doors: 'teak', ironwork: 'steel',
    description: 'Traditional materials in a simplified modern layout with larger glazing.',
  },
};

export function karnatakaStylePreset(styleKey) {
  const key = styleKey in KARNATAKA_STYLES ? styleKey : 'coastal_karnataka';
  return { key, ...KARNATAKA_STYLES[key] };
}

export function assetCacheStats() { return { glb: glbCache.size, manifest: !!manifestPromise }; }
