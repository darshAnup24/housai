// ---------- Realistic interior assets (additive) ----------
// Reusable (p, g, c) pieces with PBR materials and construction detail. They are
// registered through house.pieces, so no engine code is rewritten. Placement is
// handled by engine/furniture-layout.js or explicit house.furniture entries.

import * as THREE from 'three';
import { pbrMaterial } from './materials-pbr.js';

const wood = () => pbrMaterial('teak-wood');
const stone = () => pbrMaterial('polished-granite');
const brass = () => pbrMaterial('brass', { color: '#c9a227' });

function rounded(g, c, x1, y1, z1, x2, y2, z2, r, m) { return c.rounded(g, x1, y1, z1, x2, y2, z2, r, m); }
function box(g, c, x1, y1, z1, x2, y2, z2, m, r = 0) {
  return r > 0 ? rounded(g, c, x1, y1, z1, x2, y2, z2, r, m) : c.box(g, x1, y1, z1, x2, y2, z2, m);
}

// ---------- Upholstered sofa with loose cushions and turned wooden legs ----------
export function vizuSofa(p, g, c) {
  const { width: W = 2.1, depth: Dp = 0.95, height: H = 0.85, seats = 3, color = '#8b7d6b', legColor = '#5d4037' } = p;
  const fabric = c.mat(color, 'fabric'), frame = p.legColor ? c.mat(legColor, 'wood') : wood();
  const seatH = 0.22, cushion = 0.13;
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    const leg = c.cylinder(g, 0.026, 0.018, 0.16, sx * (W / 2 - 0.12), 0.08, sz * (Dp / 2 - 0.12), frame, 12);
    leg.castShadow = true;
  }
  box(g, c, -W / 2, 0.16, -Dp / 2, W / 2, 0.16 + seatH, Dp / 2, fabric, 0.04);
  box(g, c, -W / 2, 0.16 + seatH, -Dp / 2, -W / 2 + 0.12, H, Dp / 2, fabric, 0.05);
  box(g, c, W / 2 - 0.12, 0.16 + seatH, -Dp / 2, W / 2, H, Dp / 2, fabric, 0.05);
  box(g, c, -W / 2, 0.16 + seatH, -Dp / 2, W / 2, H, -Dp / 2 + 0.16, fabric, 0.05);
  const sw = (W - 0.3) / seats;
  for (let i = 0; i < seats; i++) {
    const x = -W / 2 + 0.15 + (i + 0.5) * sw;
    box(g, c, x - sw / 2 + 0.012, 0.16 + seatH, -Dp / 2 + 0.17, x + sw / 2 - 0.012, 0.16 + seatH + cushion, Dp / 2 - 0.05, fabric, 0.055);
    box(g, c, x - sw / 2 + 0.02, 0.16 + seatH + cushion, -Dp / 2 + 0.13, x + sw / 2 - 0.02, H - 0.04, -Dp / 2 + 0.28, fabric, 0.06);
  }
  for (const s of [-1, 1]) box(g, c, s * (W / 2 - 0.02), 0.16 + seatH, -Dp / 2 + 0.15, s * (W / 2 + 0.03), 0.36, Dp / 2 - 0.05, fabric, 0.05);
}

// ---------- Bed with carved teak frame, upholstered headboard and bedding ----------
export function vizuBed(p, g, c) {
  const { width: W = 1.5, depth: Dp = 2.05, color = '#e5dfd2', headColor = '#6b4429' } = p;
  const linen = c.mat(color, 'fabric'), frame = p.headColor ? c.mat(headColor, 'wood') : wood();
  box(g, c, -W / 2, 0.12, -Dp / 2, W / 2, 0.34, Dp / 2, frame, 0.02);
  box(g, c, -W / 2 - 0.03, 0.34, -Dp / 2 - 0.03, W / 2 + 0.03, 1.02, -Dp / 2 + 0.05, frame, 0.05);
  box(g, c, -W / 2 + 0.05, 0.48, -Dp / 2 + 0.08, W / 2 - 0.05, 0.94, -Dp / 2 + 0.14, linen, 0.05);
  box(g, c, -W / 2 + 0.015, 0.34, -Dp / 2 + 0.06, W / 2 - 0.015, 0.56, Dp / 2 - 0.02, linen, 0.09);   // mattress
  box(g, c, -W / 2 + 0.015, 0.52, Dp / 2 - 0.62, W / 2 - 0.015, 0.60, Dp / 2 - 0.02, linen, 0.045);  // folded duvet
  for (const s of [-1, 1]) {
    box(g, c, s * (W / 4) - 0.26, 0.56, -Dp / 2 + 0.12, s * (W / 4) + 0.26, 0.68, -Dp / 2 + 0.42, c.mat('#faf7f0', 'fabric'), 0.07);
  }
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) c.cylinder(g, 0.035, 0.025, 0.12, sx * (W / 2 - 0.1), 0.06, sz * (Dp / 2 - 0.1), frame, 10);
}

// ---------- Dining table with planked top and turned legs ----------
export function diningTable(p, g, c) {
  const { width: W = 1.6, depth: Dp = 0.9, height: H = 0.76, seats = 4, color = '#6b4429' } = p;
  const m = p.color ? c.mat(color, 'wood') : wood();
  box(g, c, -W / 2, H - 0.05, -Dp / 2, W / 2, H, Dp / 2, m, 0.012);
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    c.cylinder(g, 0.045, 0.032, H - 0.05, sx * (W / 2 - 0.14), (H - 0.05) / 2, sz * (Dp / 2 - 0.12), m, 14);
  }
  box(g, c, -W / 2 + 0.1, 0.12, -Dp / 2 + 0.1, W / 2 - 0.1, 0.18, Dp / 2 - 0.1, m, 0.01);
  const chairs = Math.max(2, Math.round(seats));
  for (let i = 0; i < chairs; i++) {
    const x = -W / 2 + ((i + 0.5) * W) / chairs;
    const cg = new THREE.Group(); cg.position.set(x, 0, Dp / 2 + 0.34);
    box(cg, c, -0.21, 0.44, -0.21, 0.21, 0.49, 0.21, m, 0.02);
    box(cg, c, -0.21, 0.49, 0.16, 0.21, 0.86, 0.21, m, 0.025);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) c.cylinder(cg, 0.018, 0.014, 0.44, sx * 0.17, 0.22, sz * 0.16, m, 10);
    g.add(cg);
  }
}

// ---------- Teak cabinet with panelled doors ----------
export function woodenCabinet(p, g, c) {
  const { width: W = 1.4, depth: Dp = 0.42, height: H = 1.1, doors = 2, color } = p;
  const m = color ? c.mat(color, 'wood') : wood(), hw = brass();
  box(g, c, -W / 2, 0.08, -Dp / 2, W / 2, H, Dp / 2, m, 0.008);
  for (const sx of [-1, 1]) c.cylinder(g, 0.03, 0.02, 0.08, sx * (W / 2 - 0.09), 0.04, 0, m, 10);
  for (let i = 1; i < doors; i++) box(g, c, -W / 2 + (i * W) / doors - 0.005, 0.16, Dp / 2, -W / 2 + (i * W) / doors + 0.005, H - 0.06, Dp / 2 + 0.004, c.mat('#3a2a1c', 'matte'));
  for (let i = 0; i < doors; i++) {
    const x1 = -W / 2 + i * (W / doors), x2 = x1 + W / doors;
    box(g, c, x1 + 0.025, 0.17, Dp / 2 + 0.005, x2 - 0.025, H - 0.07, Dp / 2 + 0.016, m, 0.004);
    box(g, c, x1 + 0.07, 0.22, Dp / 2 + 0.018, x2 - 0.07, H - 0.12, Dp / 2 + 0.022, m, 0.003);
    const knob = new THREE.Mesh(new THREE.SphereGeometry(0.018, 12, 8), hw);
    knob.position.set((x1 + x2) / 2 + (i ? -0.12 : 0.12), H * 0.5, Dp / 2 + 0.035); g.add(knob);
  }
}

// ---------- Kitchen counter with granite worktop, sink and tap ----------
export function kitchenCounter(p, g, c) {
  const { width: W = 2.2, depth: Dp = 0.62, height: H = 0.9, color = '#e9e4da' } = p;
  const cabinet = c.mat(color, 'satin'), top = stone(), metal = c.mat('#c9cccd', 'steel');
  box(g, c, -W / 2, 0.09, -Dp / 2, W / 2, H - 0.04, Dp / 2, cabinet, 0.006);
  box(g, c, -W / 2 - 0.015, H - 0.04, -Dp / 2 - 0.015, W / 2 + 0.015, H, Dp / 2 + 0.015, top, 0.008);
  const sinkW = Math.min(0.55, W / 3);
  box(g, c, -sinkW / 2, H - 0.105, -0.19, sinkW / 2, H - 0.04, 0.19, metal, 0.012);
  c.cylinder(g, 0.012, 0.012, 0.28, 0, H + 0.14, -Dp / 2 + 0.09, metal, 10);
  box(g, c, -0.005, H + 0.26, -Dp / 2 + 0.09, 0.12, H + 0.28, -Dp / 2 + 0.11, metal, 0.008);
  for (let i = 0; i < Math.max(1, Math.round(W / 0.6)); i++) {
    const x = -W / 2 + 0.04 + i * 0.6;
    box(g, c, x, 0.14, Dp / 2 + 0.004, x + 0.55, H - 0.09, Dp / 2 + 0.012, cabinet, 0.004);
    box(g, c, x + 0.22, H * 0.55, Dp / 2 + 0.018, x + 0.34, H * 0.57, Dp / 2 + 0.028, brass(), 0.004);
  }
}

// ---------- Ceiling fan (existing behaviour, improved materials) ----------
export function ceilingFan(p, g, c) {
  const { width: W = 1.2, color = '#4a4a48', bladeColor = '#3a3a38', on = false } = p;
  const metal = c.mat(color, 'metal'), blade = p.bladeColor ? c.mat(bladeColor, 'satin') : wood();
  c.cylinder(g, 0.012, 0.012, 0.25, 0, 0.125, 0, metal);
  c.cylinder(g, 0.07, 0.07, 0.12, 0, 0.31, 0, metal);
  c.cylinder(g, 0.09, 0.09, 0.04, 0, 0.35, 0, metal);
  const geo = new THREE.BoxGeometry(W, 0.022, 0.16);
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * Math.PI * 2;
    const b = new THREE.Mesh(geo, blade);
    b.position.set(Math.cos(a) * (W / 2 - 0.13), 0.35, Math.sin(a) * (W / 2 - 0.13));
    b.rotation.y = a; b.rotation.z = 0.06; b.castShadow = true; g.add(b);
  }
  const light = c.light(g, 0, 0.42, 0, '#ffd4a0', on ? 6 : 0, 3);
  light.visible = !!on;
  if (on) {
    const globe = new THREE.Mesh(new THREE.SphereGeometry(0.06, 18, 12), c.mat('#ffe4b5', 'light'));
    globe.position.y = 0.44; g.add(globe);
  }
}

// ---------- Hanging brass lamp ----------
export function hangingLamp(p, g, c) {
  const { drop: Dp = 0.7, width: W = 0.26, on = true } = p;
  const m = brass(), glass = c.mat('#ffe4b5', 'light');
  c.cylinder(g, 0.006, 0.006, Dp, 0, Dp / 2, 0, m, 8);
  c.cylinder(g, W * 0.55, W * 0.35, 0.09, 0, Dp + 0.05, 0, m, 18);
  const globe = new THREE.Mesh(new THREE.SphereGeometry(W * 0.62, 18, 14), glass);
  globe.position.y = Dp + 0.18; globe.castShadow = false; g.add(globe);
  c.light(g, 0, Dp + 0.18, 0, '#ffd3a0', on ? 28 : 0, 4);
}

// ---------- Curtains with folds ----------
export function curtains(p, g, c) {
  const { width: W = 1.4, height: H = 2.1, color = '#d8c7b5', open = false } = p;
  const fabric = c.mat(color, 'fabric');
  const folds = 7;
  for (const side of [-1, 1]) {
    const panelW = open ? W * 0.22 : W * 0.5;
    const x0 = side < 0 ? -W / 2 : W / 2 - panelW;
    for (let i = 0; i < folds; i++) {
      const x = x0 + ((i + 0.5) * panelW) / folds;
      box(g, c, x - panelW / folds / 2, 0.02, -0.03 + (i % 2) * 0.012,
        x + panelW / folds / 2, H - 0.02, 0.03 + (i % 2) * 0.012, fabric, 0.008);
    }
  }
  c.cylinder(g, 0.012, 0.012, W + 0.16, 0, H + 0.04, 0, brass(), 10);
}

// ---------- Potted plant with varied foliage ----------
export function pottedPlant(p, g, c) {
  const { height: H = 0.9, potColor = '#8c5a3c', leafColor = '#4f7a3a', seed = 5 } = p;
  const pot = c.mat(potColor, 'matte');
  c.cylinder(g, 0.17, 0.12, 0.34, 0, 0.17, 0, pot, 18);
  c.cylinder(g, 0.18, 0.18, 0.045, 0, 0.35, 0, pot, 18);
  const leaf = c.mat(leafColor, 'matte');
  let s = Math.floor(seed * 7919) || 11;
  const random = () => (s = (s * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 12; i++) {
    const o = new THREE.Mesh(new THREE.IcosahedronGeometry(0.13 + random() * 0.09, 1), leaf);
    o.position.set((random() - 0.5) * 0.42, 0.42 + (H - 0.55) * random(), (random() - 0.5) * 0.42);
    o.rotation.set(random(), random(), random()); o.castShadow = true; g.add(o);
  }
}

// ---------- Verandah swing (jhula), typical of coastal homes ----------
export function verandahSwing(p, g, c) {
  const { width: W = 1.5, depth: Dp = 0.65, height: H = 2.25, color = '#6b4429' } = p;
  const m = color ? c.mat(color, 'wood') : wood(), chain = c.mat('#9a9a98', 'steel');
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) c.cylinder(g, 0.006, 0.006, 0.8, sx * (W / 2 - 0.08), H - 0.4, sz * (Dp / 2 - 0.06), chain, 6);
  box(g, c, -W / 2, H - 0.82, -Dp / 2, W / 2, H - 0.76, Dp / 2, m, 0.03);
  box(g, c, -W / 2, H - 0.7, Dp / 2 - 0.09, W / 2, H - 0.2, Dp / 2, m, 0.04);
}

export const INTERIOR_PIECES = {
  vizuSofa, sofa: vizuSofa,
  vizuBed, bed: vizuBed,
  diningTable, table: diningTable,
  woodenCabinet, cabinet: woodenCabinet,
  kitchenCounter, counter: kitchenCounter,
  ceilingFan, hangingLamp, curtains,
  plant: pottedPlant, pottedPlant,
  verandahSwing,
};
