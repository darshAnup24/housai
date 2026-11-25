// ---------- GLB asset placement with instancing + LOD ----------
// Optional layer on top of the existing engine: a house may declare
// `assetInstances: [{ asset: 'pillars/carved_pillar', transforms: [[x,y,z,ry,scale], ...] }]`.
// Assets are loaded lazily, cached, and drawn with one InstancedMesh per source mesh.
// If a GLB cannot be fetched/decoded, karnataka-assets.js supplies the procedural
// fallback, so the viewer never depends on the asset pipeline being online.

import * as THREE from 'three';
import { loadKarnatakaAsset, loadManifest } from './karnataka-assets.js';

function matrixFrom(t) {
  const [x = 0, y = 0, z = 0, ry = 0, sx = 1, sy = sx, sz = sx] = t;
  return new THREE.Matrix4().compose(
    new THREE.Vector3(x, y, z),
    new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), ry),
    new THREE.Vector3(sx, sy, sz),
  );
}

/** Build a cheap far LOD proxy from the source bounding box. */
function proxyInstances(source, transforms) {
  const box = new THREE.Box3().setFromObject(source);
  const size = new THREE.Vector3(); box.getSize(size);
  if (size.lengthSq() < 1e-6) size.set(0.3, 2, 0.3);
  const mat = new THREE.MeshStandardMaterial({ color: '#9a7a5a', roughness: 0.85 });
  const geo = new THREE.BoxGeometry(size.x, size.y, size.z);
  geo.translate(0, size.y / 2, 0);
  const inst = new THREE.InstancedMesh(geo, mat, transforms.length);
  transforms.forEach((t, i) => inst.setMatrixAt(i, matrixFrom(t)));
  inst.instanceMatrix.needsUpdate = true;
  inst.castShadow = false; inst.receiveShadow = true;
  return inst;
}

/**
 * Place GLB instances. Returns { placed, failed, groups }.
 * `placements` is an array of { asset, transforms, lod?, name? }.
 */
export async function placeAssetInstances(scene, placements, { onProgress } = {}) {
  if (!scene || !Array.isArray(placements) || !placements.length) return { placed: 0, failed: 0, groups: 0 };
  const manifest = await loadManifest();
  const container = new THREE.Group(); container.name = 'VIZU asset instances'; scene.add(container);
  let placed = 0, failed = 0, groups = 0;

  // Resolve each asset string to a manifest category/key.
  for (const spec of placements) {
    const [category, key] = String(spec.asset || '').split('/');
    if (!category || !key || !manifest?.categories?.[category]?.[key]) { failed++; continue; }
    const transforms = (spec.transforms || []).filter(Array.isArray);
    if (!transforms.length) continue;
    try {
      const source = await loadKarnatakaAsset(category, key);
      if (!source) { failed++; continue; }
      source.updateMatrixWorld(true);
      const node = new THREE.Group(); node.name = spec.name || spec.asset;
      const meshes = [];
      source.traverse(o => { if (o.isMesh) meshes.push(o); });
      for (const part of meshes) {
        const inst = new THREE.InstancedMesh(part.geometry, part.material, transforms.length);
        inst.name = `${key}:${part.name || 'mesh'}`;
        transforms.forEach((t, i) => inst.setMatrixAt(i, matrixFrom(t)));
        inst.instanceMatrix.needsUpdate = true;
        inst.castShadow = true; inst.receiveShadow = true;
        inst.frustumCulled = true;
        inst.userData.isInstancedAsset = true;
        node.add(inst);
      }
      if (spec.lod && meshes.length) {
        const lod = new THREE.LOD();
        lod.addLevel(node, 0);
        lod.addLevel(proxyInstances(source, transforms), Number(spec.lod) || 18);
        container.add(lod);
      } else container.add(node);
      placed += transforms.length; groups++;
      onProgress?.({ asset: spec.asset, count: transforms.length });
    } catch (e) {
      console.warn(`[VIZU] could not place ${spec.asset}:`, e.message);
      failed++;
    }
  }
  return { placed, failed, groups, container };
}

/** Convenience: spread an asset evenly along a line (used forverandah posts / planters). */
export function lineTransforms(from, to, count, { y = 0, ry = 0, scale = 1 } = {}) {
  const out = [];
  for (let i = 0; i < count; i++) {
    const t = count === 1 ? 0.5 : i / (count - 1);
    out.push([
      from[0] + (to[0] - from[0]) * t, y,
      from[1] + (to[1] - from[1]) * t, ry, scale,
    ]);
  }
  return out;
}
