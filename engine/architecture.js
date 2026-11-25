// ---------- Detailed architectural geometry (additive to BigBangPlanner) ----------
// Pieces follow the engine/pieces.js convention: (p, g, c), centred on the origin,
// standing on y = 0, front facing +z. They can be registered in house.pieces and
// placed with house.furniture, or instantiated by a viewer. Dimensions are metres.
//
// Real construction details (wall plates, rafters, tile courses, mouldings) are
// modelled explicitly. Repeated tiles/pillars use InstancedMesh so a full roof
// costs a handful of draw calls rather than hundreds.

import * as THREE from 'three';
import { pbrMaterial } from './materials-pbr.js';

const wood = () => pbrMaterial('teak-wood');
const tile = () => pbrMaterial('mangalore-tiles');
const stone = () => pbrMaterial('natural-stone');
const plaster = () => pbrMaterial('lime-plaster');
const brass = () => pbrMaterial('brass', { color: '#c9a227' });

function rng(seed = 11) {
  let s = Math.abs(Math.floor(seed * 1000)) || 11;
  return () => (s = (s * 16807) % 2147483647) / 2147483647;
}

function box(g, c, x1, y1, z1, x2, y2, z2, m, radius = 0) {
  if (x2 - x1 < 0.001 || y2 - y1 < 0.001 || z2 - z1 < 0.001) return null;
  const o = radius > 0
    ? c.rounded(g, x1, y1, z1, x2, y2, z2, Math.min(radius, (x2 - x1) / 2.05, (y2 - y1) / 2.05, (z2 - z1) / 2.05), m)
    : c.box(g, x1, y1, z1, x2, y2, z2, m);
  return o;
}

// ---------- Bevelled cornice / skirting trim ----------
export function wallTrim(p, g, c) {
  const { width: W = 3, height: H = 2.6, thickness: T = 0.25, color = '#ede7d9' } = p;
  const m = c.mat(color, 'satin');
  // Multi-step profile: a shadow reveal, a torus-like bead and the projecting crown.
  box(g, c, -W / 2, H - 0.06, -T / 2 - 0.02, W / 2, H, T / 2 + 0.02, m, 0.008);
  box(g, c, -W / 2 - 0.025, H - 0.025, -T / 2 - 0.045, W / 2 + 0.025, H + 0.01, T / 2 + 0.045, m, 0.006);
  box(g, c, -W / 2, 0, -T / 2 - 0.018, W / 2, 0.09, T / 2 + 0.018, m, 0.006);
}

// ---------- Teak / carved pillar ----------
// `carved: true` adds flutes and a stepped capital typical of coastal Karnataka verandahs.
export function pillar(p, g, c) {
  const {
    width: W = 0.32, depth: D = 0.32, height: H = 2.4,
    carved = true, color, seed = 1,
  } = p;
  // Keep the scanned PBR teak unless the house explicitly asks for a tint.
  const woodMat = color ? c.mat(color, 'wood') : wood();
  const r = rng(seed);
  const lean = (r() - 0.5) * 0.006;                        // hand-made, not mathematically perfect

  box(g, c, -W / 2 - 0.05, 0, -D / 2 - 0.05, W / 2 + 0.05, 0.12, D / 2 + 0.05, stone(), 0.012);
  const shaft = box(g, c, -W / 2, 0.12 + lean, -D / 2, W / 2, H - 0.22, D / 2, woodMat, 0.014);
  shaft && (shaft.castShadow = shaft.receiveShadow = true);
  if (carved) {
    const flute = 0.012;
    for (let i = 1; i <= 3; i++) {
      const x = -W / 2 + (i * W) / 4;
      box(g, c, x - flute / 2, 0.16, -D / 2 - 0.002, x + flute / 2, H - 0.26, -D / 2 + 0.004, woodMat, 0.004);
      box(g, c, x - flute / 2, 0.16, D / 2 - 0.004, x + flute / 2, H - 0.26, D / 2 + 0.002, woodMat, 0.004);
    }
  }
  // Capital: two projecting steps and an abacus carrying the beam.
  box(g, c, -W / 2 - 0.035, H - 0.22, -D / 2 - 0.035, W / 2 + 0.035, H - 0.10, D / 2 + 0.035, woodMat, 0.01);
  box(g, c, -W / 2 - 0.07, H - 0.10, -D / 2 - 0.07, W / 2 + 0.07, H, D / 2 + 0.07, woodMat, 0.012);
}

// ---------- Exposed ceiling joists ----------
export function ceilingBeams(p, g, c) {
  const { width: W = 4, depth: D = 3, beamW = 0.11, beamH = 0.16, count = 5, color, seed = 2 } = p;
  const m = color ? c.mat(color, 'wood') : wood();
  const r = rng(seed);
  const n = Math.max(1, Math.round(count));
  // Main joists run along the shorter span; secondary battens across them.
  for (let i = 0; i < n; i++) {
    const z = -D / 2 + (D * (i + 0.5)) / n;
    const o = box(g, c, -W / 2, 0, z - beamW / 2, W / 2, beamH, z + beamW / 2, m, 0.008);
    if (o) o.position.y += (r() - 0.5) * 0.004;
  }
  for (const x of [-W / 2 + beamW, W / 2 - beamW]) {
    box(g, c, x - beamW / 2, -0.03, -D / 2, x + beamW / 2, beamH + 0.03, D / 2, m, 0.008);
  }
}

// ---------- Sloping Mangalore tiled roof ----------
// Gabled roof over a rectangular footprint. Eaves at local y = 0; ridge at y = rise.
// Two solid slabs carry the load; instanced curved tiles give the corrugated profile.
export function roofStructure(p, g, c) {
  const {
    width: W = 8, depth: D = 7, overhang: O = 0.55, rise: H = 1.0,
    thickness: T = 0.09, tileDetail = true, color, seed = 3,
  } = p;
  const T3 = c.THREE || THREE;
  // Tint the scanned clay only when a colour is supplied; white keeps the PBR maps.
  const roofMat = color ? pbrMaterial('mangalore-tiles', { color }) : tile();
  const halfW = W / 2 + O, halfD = D / 2 + O;

  // Custom quads so ridge/eave edges are exactly aligned with the wall plates.
  function slope(sign) {
    const ridgeX = 0, eaveX = sign * halfW;
    const top = [
      new T3.Vector3(ridgeX, H, -halfD), new T3.Vector3(eaveX, 0, -halfD),
      new T3.Vector3(eaveX, 0, halfD), new T3.Vector3(ridgeX, H, halfD),
    ];
    const bottom = top.map(v => new T3.Vector3(v.x, v.y - T, v.z));
    const positions = [], uvs = [];
    const tri = (a, b, d, ua, ub, ud) => {
      positions.push(a.x, a.y, a.z, b.x, b.y, b.z, d.x, d.y, d.z);
      uvs.push(ua[0], ua[1], ub[0], ub[1], ud[0], ud[1]);
    };
    const quad = (a, b, d, e, uvQuad) => {
      tri(a, b, d, uvQuad[0], uvQuad[1], uvQuad[2]);
      tri(a, d, e, uvQuad[0], uvQuad[2], uvQuad[3]);
    };
    const len = Math.hypot(halfW, H);
    const uvTop = [[0, 0], [len, 0], [len, D + 2 * O], [0, D + 2 * O]];
    quad(top[0], top[1], top[2], top[3], uvTop);
    quad(bottom[3], bottom[2], bottom[1], bottom[0], uvTop);
    quad(top[1], bottom[1], bottom[2], top[2], [[0, 0], [0, T], [D + 2 * O, T], [D + 2 * O, 0]]);
    quad(top[0], top[3], bottom[3], bottom[0], [[0, 0], [D + 2 * O, 0], [D + 2 * O, T], [0, T]]);
    quad(top[0], bottom[0], bottom[1], top[1], [[0, H], [0, H - T], [len, -T], [len, 0]]);
    quad(top[3], top[2], bottom[2], bottom[3], [[0, H], [len, 0], [len, -T], [0, H - T]]);
    const geo = new T3.BufferGeometry();
    geo.setAttribute('position', new T3.Float32BufferAttribute(positions, 3));
    geo.setAttribute('uv', new T3.Float32BufferAttribute(uvs, 2));
    geo.computeVertexNormals();
    const mesh = new T3.Mesh(geo, roofMat);
    mesh.castShadow = mesh.receiveShadow = true;
    g.add(mesh);
    return { len, angle: Math.atan2(H, halfW) };
  }

  const right = slope(1), left = slope(-1);

  // Ridge cap and fascia boards (the visible timber edge of a Mangalore roof).
  const ridge = new T3.Mesh(new T3.CylinderGeometry(0.11, 0.11, D + 2 * O, 12, 1), tile());
  ridge.rotation.x = Math.PI / 2; ridge.position.set(0, H + 0.01, 0);
  ridge.castShadow = true; g.add(ridge);
  for (const side of [-1, 1]) {
    const board = new T3.Mesh(new T3.BoxGeometry(0.035, 0.22, D + 2 * O + 0.02), wood());
    board.position.set(side * (halfW - 0.02), -0.09, 0);
    board.castShadow = board.receiveShadow = true; g.add(board);
  }
  // Gable fascia follows the slope on both ends.
  for (const end of [-1, 1]) {
    for (const s of [-1, 1]) {
      const beam = new T3.Mesh(new T3.BoxGeometry(Math.hypot(halfW, H), 0.14, 0.05), wood());
      beam.position.set(s * halfW / 2, H / 2 - 0.02, end * (halfD - 0.025));
      beam.rotation.z = -s * Math.atan2(H, halfW);
      beam.castShadow = true; g.add(beam);
    }
  }

  // Rafters under each slope: visible from the verandah and inside the attic.
  const rafterCount = Math.max(2, Math.round(D / 1.1));
  for (let i = 0; i <= rafterCount; i++) {
    const z = -D / 2 + (i * D) / rafterCount;
    for (const s of [-1, 1]) {
      const r = new T3.Mesh(new T3.BoxGeometry(Math.hypot(halfW, H) - 0.1, 0.07, 0.07), wood());
      r.position.set(s * halfW / 2, H / 2 - T - 0.05, z);
      r.rotation.z = -s * Math.atan2(H, halfW);
      r.castShadow = true; g.add(r);
    }
  }

  if (tileDetail) {
    // One InstancedMesh for both slopes: ~300 tiles, one draw call.
    const rows = Math.max(2, Math.round(right.len / 0.23));
    const cols = Math.max(2, Math.round((D + 2 * O) / 0.27));
    const geo = new T3.CylinderGeometry(0.105, 0.105, 0.28, 10, 1, true, 0, Math.PI);
    geo.rotateZ(Math.PI / 2);                              // tile length along local x
    const mesh = new T3.InstancedMesh(geo, roofMat, rows * cols * 2);
    const m4 = new T3.Matrix4(), q = new T3.Quaternion(), pos = new T3.Vector3(), scale = new T3.Vector3(1, 1, 1);
    const r = rng(seed);
    let n = 0;
    for (const s of [-1, 1]) {
      const angle = Math.atan2(H, halfW);
      const slopeDir = new T3.Vector3(s * halfW, -H, 0).normalize();
      q.setFromUnitVectors(new T3.Vector3(1, 0, 0), slopeDir);
      for (let i = 0; i < rows; i++) {
        const t = ((i + 0.5) / rows) * right.len;
        const frac = t / right.len;
        for (let j = 0; j < cols; j++) {
          pos.set(
            s * halfW * frac + s * Math.sin(angle) * 0.012,
            H * (1 - frac) + 0.035 + (r() - 0.5) * 0.004,
            -halfD + ((j + 0.5) / cols) * (D + 2 * O),
          );
          m4.compose(pos, q, scale);
          mesh.setMatrixAt(n++, m4);
        }
      }
    }
    mesh.count = n; mesh.castShadow = true; mesh.receiveShadow = true;
    mesh.instanceMatrix.needsUpdate = true;
    mesh.userData.isRoofTiles = true;
    g.add(mesh);
  }
}

// ---------- Verandah: plinth, steps, pillars, sloped lean-to roof ----------
export function verandah(p, g, c) {
  const {
    width: W = 5, depth: Dp = 1.8, platform: PL = 0.18,
    pillarCount = 4, postHeight = 2.35, roofRise = 0.35, seed = 4,
  } = p;
  const stoneMat = stone(), woodMat = wood();
  box(g, c, -W / 2, 0, -Dp / 2, W / 2, PL, Dp / 2, stoneMat, 0.01);
  box(g, c, -W / 2, PL, -Dp / 2, W / 2, PL + 0.025, Dp / 2, pbrMaterial('polished-granite'), 0.008);
  // Step on the outer edge.
  box(g, c, -W / 2 + 0.3, 0, Dp / 2, W / 2 - 0.3, PL / 2, Dp / 2 + 0.3, stoneMat, 0.008);
  const n = Math.max(2, pillarCount);
  for (let i = 0; i < n; i++) {
    const x = -W / 2 + 0.28 + (i * (W - 0.56)) / (n - 1);
    const sub = new THREE.Group();
    sub.position.set(x, PL, Dp / 2 - 0.28);
    pillar({ width: 0.26, depth: 0.26, height: postHeight, carved: true, seed: seed + i }, sub, c);
    g.add(sub);
  }
  // Lean-to tiles sloping away from the wall (front eave lower).
  const roof = new THREE.Group();
  roof.position.set(0, PL + postHeight, 0);
  roofStructure({ width: W, depth: Dp, overhang: 0.25, rise: roofRise, tileDetail: false, seed: seed + 9 }, roof, c);
  roof.position.y -= roofRise;
  g.add(roof);
}

// ---------- Courtyard parapet and central well/planter ----------
export function courtyard(p, g, c) {
  const { width: W = 3, depth: Dp = 2.5, parapet = 0.42, well = true, seed = 6 } = p;
  const m = stone();
  box(g, c, -W / 2, 0, -Dp / 2, W / 2, parapet, -Dp / 2 + 0.14, m, 0.008);
  box(g, c, -W / 2, 0, Dp / 2 - 0.14, W / 2, parapet, Dp / 2, m, 0.008);
  box(g, c, -W / 2, 0, -Dp / 2, -W / 2 + 0.14, parapet, Dp / 2, m, 0.008);
  box(g, c, W / 2 - 0.14, 0, -Dp / 2, W / 2, parapet, Dp / 2, m, 0.008);
  if (well) {
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.11, 10, 24), m);
    ring.rotation.x = Math.PI / 2; ring.position.y = 0.16; ring.castShadow = true; g.add(ring);
    box(g, c, -0.45, 0, -0.45, 0.45, 0.14, 0.45, m, 0.02);
  }
}

// ---------- Detailed door frame with bevels and brass hardware ----------
export function doorFrame(p, g, c) {
  const { width: W = 0.95, height: H = 2.03, thickness: T = 0.16, color, seed = 7 } = p;
  const m = color ? c.mat(color, 'wood') : wood();
  const hw = brass();
  const j = 0.075;                                          // jamb width
  for (const s of [-1, 1]) {
    const x = s * (W / 2 + j / 2);
    box(g, c, x - j / 2, 0, -T / 2, x + j / 2, H, T / 2, m, 0.008);
    box(g, c, x - j / 2 - 0.012, 0.02, -T / 2 - 0.018, x + j / 2 + 0.012, 0.14, T / 2 + 0.018, m, 0.005);
    const knob = new THREE.Mesh(new THREE.SphereGeometry(0.028, 16, 12), hw);
    knob.position.set(s * (W / 2 - 0.09), 1.02, T / 2 + 0.02); g.add(knob);
  }
  box(g, c, -W / 2 - j, H, -T / 2, W / 2 + j, H + j, T / 2, m, 0.008);
  box(g, c, -W / 2 - j - 0.02, H + j, -T / 2 - 0.02, W / 2 + j + 0.02, H + j + 0.035, T / 2 + 0.02, m, 0.006);
  box(g, c, -W / 2 - j, 0, -T / 2, W / 2 + j, 0.035, T / 2, stone(), 0.004);
}

// ---------- Window frame with mullions and a projecting stone sill ----------
export function windowFrame(p, g, c) {
  const { width: W = 1.3, height: H = 1.3, sill: S = 0.9, thickness: T = 0.14, color, mullions = 2, seed = 8 } = p;
  const m = color ? c.mat(color, 'wood') : wood();
  const j = 0.055;
  for (const s of [-1, 1]) box(g, c, s * (W / 2 + j / 2) - j / 2, S, -T / 2, s * (W / 2 + j / 2) + j / 2, S + H, T / 2, m, 0.006);
  box(g, c, -W / 2 - j, S + H, -T / 2, W / 2 + j, S + H + j, T / 2, m, 0.006);
  for (let i = 1; i <= Math.max(0, mullions); i++) {
    const x = -W / 2 + (i * W) / (mullions + 1);
    box(g, c, x - 0.022, S, -T / 2 + 0.01, x + 0.022, S + H, T / 2 - 0.01, m, 0.004);
  }
  box(g, c, -W / 2 - j - 0.08, S - 0.05, -T / 2 - 0.06, W / 2 + j + 0.08, S, T / 2 + 0.06, stone(), 0.008);
  const glass = c.mat('#dcecff', 'glass');
  const pane = box(g, c, -W / 2, S + 0.02, -0.006, W / 2, S + H - 0.02, 0.006, glass);
  if (pane) { pane.castShadow = false; pane.userData.isWall = false; }
}

// ---------- Stairs with rounded nosings and closed stringers ----------
export function detailedStairs(p, g, c) {
  const { width: W = 1.0, depth: Dp = 2.4, height: H = 1.5, steps: n = 9, color, seed = 9 } = p;
  const m = color ? c.mat(color, 'wood') : stone();
  const rise = H / n, run = Dp / n;
  for (let i = 0; i < n; i++) {
    const z0 = Dp / 2 - (i + 1) * run, z1 = Dp / 2 - i * run;
    box(g, c, -W / 2, i * rise, z0, W / 2, (i + 1) * rise, z1, m, 0.006);
    box(g, c, -W / 2 - 0.004, (i + 1) * rise - 0.025, z0, W / 2 + 0.004, (i + 1) * rise + 0.008, z0 + 0.035, m, 0.012);
  }
  for (const s of [-1, 1]) {
    const x = s * (W / 2 + 0.02);
    box(g, c, x - 0.03, 0, -Dp / 2, x + 0.03, H, Dp / 2, m, 0.008);
  }
}

// Optional: build a slab of a pillar group at two LOD levels (near: carved, far: plain).
export function pillarLOD(p, c) {
  const THREE_ = c.THREE || THREE;
  const lod = new THREE_.LOD();
  const near = new THREE_.Group(); pillar({ ...p, carved: true }, near, c);
  const far = new THREE_.Group(); pillar({ ...p, carved: false }, far, c);
  lod.addLevel(near, 0);
  lod.addLevel(far, 12);
  return lod;
}

export const ARCHITECTURE_PIECES = {
  wallTrim, pillar, carvedPillar: pillar, teakPillar: pillar,
  ceilingBeams, roofStructure, mangaloreRoof: roofStructure,
  verandah, courtyard, cornice: wallTrim,
  doorFrame, windowFrame, stairs: detailedStairs, detailedStairs,
};
