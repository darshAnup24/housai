// ---------- Dimension-aware furniture placement ----------
// Places furniture inside room polygons without blocking doors, windows or the
// walking line from a door to the middle of the room. Used when a house sets
// `autoFurnish: true`; hand-authored `house.furniture` always takes priority.
// All coordinates and sizes are metres.

import { DEFAULTS } from './pieces.js';

const F = (n, d = 2) => Number(n.toFixed(d));
const bbox = poly => ({
  x1: Math.min(...poly.map(p => p[0])), x2: Math.max(...poly.map(p => p[0])),
  y1: Math.min(...poly.map(p => p[1])), y2: Math.max(...poly.map(p => p[1])),
});
const area = poly => Math.abs(poly.reduce((s, [x, y], i) => {
  const [u, v] = poly[(i + 1) % poly.length];
  return s + x * v - u * y;
}, 0)) / 2;

function inPoly(x, y, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function classify(room) {
  const name = `${room.id || ''} ${room.name || ''}`.toLowerCase();
  if (/kitchen|pantry/.test(name)) return 'kitchen';
  if (/bed|master|guest/.test(name)) return 'bedroom';
  if (/bath|toilet|wash/.test(name)) return 'bath';
  if (/dining|lobby|passage|hall/.test(name)) return 'dining';
  return 'living';
}

function catalogue(room, style = 'coastal_karnataka') {
  const kind = classify(room);
  const traditional = style.includes('contemporary') ? false : true;
  const base = {
    living: [
      { type: traditional ? 'vizuSofa' : 'sofa', width: 2.0, depth: 0.92, height: 0.85, wall: 'north', count: 1 },
      { type: 'coffeeTable', width: 1.05, depth: 0.55, height: 0.42, wall: 'center', count: 1 },
      { type: traditional ? 'diningTable' : 'table', width: 1.4, depth: 0.85, height: 0.75, wall: 'south', count: 1 },
      { type: 'vizuCabinet' in DEFAULTS ? 'vizuCabinet' : 'bookshelf', width: 0.9, depth: 0.32, height: 1.9, wall: 'west', count: 1 },
      { type: 'plant', width: 0.45, depth: 0.45, height: 0.9, wall: 'corner', count: 2 },
      { type: 'ceilingFan', width: 1.15, depth: 1.15, height: 0.4, elevation: 2.42, wall: 'center', count: 1 },
    ],
    bedroom: [
      { type: 'vizuBed', width: 1.5, depth: 2.0, height: 0.95, wall: 'north', count: 1 },
      { type: 'nightstand', width: 0.45, depth: 0.4, height: 0.52, wall: 'north', count: 2 },
      { type: traditional ? 'woodenCabinet' : 'wardrobe', width: 1.4, depth: 0.45, height: 1.6, wall: 'east', count: 1 },
      { type: 'ceilingFan', width: 1.1, depth: 1.1, height: 0.4, elevation: 2.42, wall: 'center', count: 1 },
    ],
    kitchen: [
      { type: 'kitchenCounter', width: Math.min(2.2, 0.7 * bbox(room.polygon).x2 - 0.7 * bbox(room.polygon).x1), depth: 0.62, height: 0.9, wall: 'north', count: 1 },
      { type: 'fridge', width: 0.7, depth: 0.68, height: 1.85, wall: 'east', count: 1 },
    ],
    bath: [
      { type: 'washbasin', width: 0.6, depth: 0.46, height: 0.85, wall: 'east', count: 1 },
      { type: 'shower', width: 0.9, depth: 0.9, height: 2.0, wall: 'north', count: 1 },
    ],
    dining: [
      { type: 'diningTable', width: 1.4, depth: 0.9, height: 0.76, wall: 'center', count: 1 },
      { type: 'woodenCabinet', width: 1.2, depth: 0.42, height: 1.0, wall: 'south', count: 1 },
    ],
  };
  return base[kind];
}

// 'north'/'south' (or 0°/180°) keep the width along x; 'east'/'west' (90°/270°) swap it.
function spansX(facing) {
  if (typeof facing === 'number') return Math.abs(((facing % 180) + 180) % 180) < 1;
  return facing === 'north' || facing === 'south';
}
function aabb(item) {
  const alongX = spansX(item.facing);
  const w = alongX ? item.width : item.depth;
  const d = alongX ? item.depth : item.width;
  return { x1: item.x - w / 2, x2: item.x + w / 2, y1: item.y - d / 2, y2: item.y + d / 2 };
}
const overlaps = (a, b, margin = 0) =>
  a.x1 < b.x2 + margin && a.x2 > b.x1 - margin && a.y1 < b.y2 + margin && a.y2 > b.y1 - margin;

/** True when `item` fits the room and leaves doorways / the walking line clear. */
export function canPlace(item, room, placed, openings = [], margin = 0.08) {
  const poly = room.polygon, b = bbox(poly);
  const box = aabb(item);
  if (box.x1 < b.x1 + margin || box.x2 > b.x2 - margin || box.y1 < b.y1 + margin || box.y2 > b.y2 - margin) return false;
  for (const [x, y] of [[box.x1, box.y1], [box.x2, box.y1], [box.x1, box.y2], [box.x2, box.y2], [item.x, item.y]]) {
    if (!inPoly(x, y, poly)) return false;
  }
  // Doors need a generous clearance. A low item below a window sill is normal,
  // but anything rising into the glazing must not cover the window.
  for (const o of openings) {
    const bottom = o.bottom ?? 0, top = o.top ?? Infinity;
    const itemBottom = item.elevation || 0, itemTop = itemBottom + (item.height || 0);
    if (itemTop <= bottom + 0.05 || itemBottom >= top - 0.05) continue;
    if (overlaps(box, bbox(o.opening || o), o.isDoor ? 0.18 : 0.06)) return false;
  }
  for (const p of placed) if (p.elevation === item.elevation && overlaps(box, aabb(p), 0.06)) return false;

  // Keep a 0.85 m clear path for the first 1.5 m from each door. Beyond that,
  // furniture may sit against a wall without blocking the route into the room.
  const cx = (b.x1 + b.x2) / 2, cy = (b.y1 + b.y2) / 2;
  for (const d of (room.doors || [])) {
    const dx = (d[0] + d[2]) / 2, dy = (d[1] + d[3]) / 2;
    const vx = cx - dx, vy = cy - dy, len = Math.min(Math.hypot(vx, vy) || 1, 1.5);
    const ux = vx / Math.hypot(vx, vy), uy = vy / Math.hypot(vx, vy);
    const steps = Math.ceil(len / 0.25);
    for (let i = 0; i <= steps; i++) {
      const t = i / steps, px = dx + ux * t * len, py = dy + uy * t * len;
      if (box.x1 < px + 0.42 && box.x2 > px - 0.42 && box.y1 < py + 0.42 && box.y2 > py - 0.42) return false;
    }
  }
  return true;
}

function candidatePositions(room, item, openings) {
  const b = bbox(room.polygon), positions = [];
  const inset = Math.max((spansX(item.facing || item.wall) ? item.depth : item.width) / 2 + 0.13, 0.25);
  const n = 8;
  const sides = item.wall === 'center' ? ['center'] : item.wall === 'corner' ? ['north', 'east', 'west'] :
    [item.wall, 'north', 'south', 'east', 'west'];
  for (const side of sides) {
    for (let i = 0; i <= n; i++) {
      const t = (i + 0.5) / (n + 1);
      if (side === 'north') positions.push({ x: b.x1 + t * (b.x2 - b.x1), y: b.y1 + inset, facing: 'north' });
      if (side === 'south') positions.push({ x: b.x1 + t * (b.x2 - b.x1), y: b.y2 - inset, facing: 'south' });
      if (side === 'east') positions.push({ x: b.x2 - inset, y: b.y1 + t * (b.y2 - b.y1), facing: 'east' });
      if (side === 'west') positions.push({ x: b.x1 + inset, y: b.y1 + t * (b.y2 - b.y1), facing: 'west' });
      if (side === 'center') positions.push({ x: (b.x1 + b.x2) / 2, y: (b.y1 + b.y2) / 2, facing: 'south' });
    }
  }
  return positions;
}

/**
 * Produce a furniture array. Doors of a room are inferred from their opening
 * rectangles lying on/near the room polygon bounding box.
 */
export function autoFurnish(house, { style, maxItems = 80 } = {}) {
  const styleKey = style || house.architecturalStyle || 'coastal_karnataka';
  const openings = [
    ...(house.doors || []).map(d => d.opening).filter(Boolean).map(o => ({ opening: o, isDoor: true, bottom: 0, top: house.doorHeight || 2.03 })),
    ...(house.windows || []).filter(w => w.opening).map(w => ({
      opening: w.opening, isDoor: false,
      bottom: w.sill ?? 0.9, top: (w.sill ?? 0.9) + (w.height ?? 1.25),
    })),
  ];
  const result = [];
  for (const room of house.rooms || []) {
    if (room.outdoor || !room.polygon || area(room.polygon) < 2) continue;
    const b = bbox(room.polygon);
    const doors = (house.doors || []).map(d => d.opening).filter(o => {
      const q = bbox(o), cx = (q.x1 + q.x2) / 2, cy = (q.y1 + q.y2) / 2;
      return cx >= b.x1 - 0.2 && cx <= b.x2 + 0.2 && cy >= b.y1 - 0.2 && cy <= b.y2 + 0.2;
    });
    const r = { ...room, doors };
    for (const item of catalogue(room, styleKey)) {
      for (let k = 0; k < item.count && result.length < maxItems; k++) {
        const candidate = {
          type: item.type, x: 0, y: 0, facing: item.facing || item.wall || 'south',
          width: item.width, depth: item.depth, height: item.height,
          ...(item.elevation ? { elevation: item.elevation } : {}),
        };
        let placed = false;
        for (const pos of candidatePositions(room, item, openings)) {
          const test = { ...candidate, ...pos };
          if (!canPlace(test, r, result, openings)) continue;
          Object.assign(candidate, test, { x: F(test.x, 3), y: F(test.y, 3) });
          result.push(candidate); placed = true; break;
        }
        if (!placed) continue;
      }
    }
  }
  return result;
}
