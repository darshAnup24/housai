// ---------- Standard VIZU test house: coastal Karnataka home ----------
// Measurements in metres; x grows east, y grows south (as on a drawing).
// Contains: living room, kitchen, two bedrooms, bathroom, front verandah,
// open courtyard and a sloping Mangalore-tiled roof. Furniture is placed from
// room dimensions by engine/furniture-layout.js, leaving doors/windows clear.
//
//  y=0    ┌── living room ────┬── kitchen ───────────┐   verandah (north)
//         │  (terrazzo)      │  (tile)              │
//  y=5    ├── bedroom 1 ─────┼── bedroom 2 ─┬─ bath ┤
//  y=9    └──────────────────┴──────────────┴───────┘
//                              courtyard (south-east, open to sky)

export default {
  name: { en: 'Karnataka Standard House', es: 'Casa Estándar de Karnataka' },
  description: {
    en: 'Standard test house: coastal Karnataka home with verandah, courtyard and Mangalore tiled roof.',
    es: 'Casa de prueba estándar: hogar costero de Karnataka con verandah, patio y tejado de teja Mangalore.',
  },
  credits: { en: 'CC0 PBR textures and HDRI from Poly Haven. All geometry is real 3D.', es: 'Texturas PBR y HDRI CC0 de Poly Haven. Toda la geometría es 3D real.' },
  ceilingHeight: 2.6,
  doorHeight: 2.05,
  architecturalStyle: 'coastal_karnataka',
  autoFurnish: true,
  sun: [-0.65, 0.75],
  walk: { start: [3.05, -0.8], lookAt: [3.05, 3.0] },

  // Exterior walls 23 cm; partitions 10 cm. Openings cut the walls they overlap.
  walls: [
    [0, 0, 12, 0.23], [0, 8.77, 12, 9], [0, 0.23, 0.23, 8.77], [11.77, 0.23, 12, 8.77],
    [5.5, 0.23, 5.6, 5.0], [0.23, 5.0, 5.5, 5.1],
    [5.6, 5.0, 11.77, 5.1], [9.0, 5.1, 9.1, 8.77],
  ],
  doors: [
    { opening: [2.6, 0, 3.5, 0.23], type: 'swing', opensTo: 'north', hinges: 'east', color: '#6b4429', label: 'Main door' },
    { opening: [5.5, 2.4, 5.6, 3.2], type: 'swing', opensTo: 'west', hinges: 'north' },
    { opening: [1.3, 5.0, 2.1, 5.1], type: 'swing', opensTo: 'north', hinges: 'east' },
    { opening: [7.0, 5.0, 7.8, 5.1], type: 'swing', opensTo: 'north', hinges: 'east' },
    { opening: [10.1, 5.0, 10.9, 5.1], type: 'swing', opensTo: 'north', hinges: 'east' },
    { opening: [6.8, 8.77, 7.6, 9], type: 'swing', opensTo: 'south', hinges: 'west' },
  ],
  windows: [
    { opening: [1.0, 0, 2.4, 0.23], sill: 0.9, height: 1.3 },
    { opening: [3.7, 0, 5.1, 0.23], sill: 0.9, height: 1.3 },
    { opening: [0, 2.2, 0.23, 3.6], sill: 0.9, height: 1.3 },
    { opening: [7.0, 0, 8.4, 0.23], sill: 1.0, height: 1.2 },
    { opening: [11.77, 2.0, 12, 3.2], sill: 1.1, height: 1.0 },
    { opening: [2.5, 8.77, 3.9, 9], sill: 0.9, height: 1.3 },
    { opening: [6.0, 8.77, 7.4, 9], sill: 0.9, height: 1.3 },
    { opening: [11.77, 6.2, 12, 7.3], sill: 1.5, height: 0.7 },
  ],
  rooms: [
    { id: 'living', name: { en: 'Living room', es: 'Salón' }, polygon: [[0.23, 0.23], [5.5, 0.23], [5.5, 5.0], [0.23, 5.0]], floor: 'terrazzo',
      text: { en: 'Shaded living room with lime-plastered walls, a teak ceiling and a stone floor.', es: 'Salón sombreado con paredes de cal, techo de teca y suelo de piedra.' } },
    { id: 'kitchen', name: { en: 'Kitchen', es: 'Cocina' }, polygon: [[5.6, 0.23], [11.77, 0.23], [11.77, 5.0], [5.6, 5.0]], floor: 'tile',
      text: { en: 'Working kitchen with a granite counter and a window above the sink.', es: 'Cocina con encimera de granito y ventana sobre el fregadero.' } },
    { id: 'bedroom1', name: { en: 'Bedroom 1', es: 'Dormitorio 1' }, polygon: [[0.23, 5.1], [5.5, 5.1], [5.5, 8.77], [0.23, 8.77]], floor: 'wood',
      text: { en: 'Main bedroom with a carved teak bed and a wardrobe.', es: 'Dormitorio principal con cama de teca tallada y armario.' } },
    { id: 'bedroom2', name: { en: 'Bedroom 2', es: 'Dormitorio 2' }, polygon: [[5.6, 5.1], [9.0, 5.1], [9.0, 8.77], [5.6, 8.77]], floor: 'wood',
      text: { en: 'Second bedroom opening onto the courtyard.', es: 'Segundo dormitorio con acceso al patio.' } },
    { id: 'bathroom', name: { en: 'Bathroom', es: 'Baño' }, polygon: [[9.1, 5.1], [11.77, 5.1], [11.77, 8.77], [9.1, 8.77]], floor: 'tile',
      text: { en: 'Bathroom with a high window for ventilation.', es: 'Baño con ventana alta para ventilación.' } },
    { id: 'verandah', name: { en: 'Verandah', es: 'Veranda' }, polygon: [[0.23, -1.8], [8.0, -1.8], [8.0, 0], [0.23, 0]], floor: 'concrete', outdoor: true,
      text: { en: 'Deep front verandah with carved teak pillars under a tiled lean-to roof.', es: 'Amplia veranda delantera con pilares de teca tallada bajo tejado de teja.' } },
    { id: 'courtyard', name: { en: 'Courtyard', es: 'Patio' }, polygon: [[5.6, 9.0], [9.0, 9.0], [9.0, 11.4], [5.6, 11.4]], floor: 'concrete', outdoor: true,
      text: { en: 'Open-to-sky courtyard with a low laterite parapet and a well.', es: 'Patio abierto al cielo con murete de laterita y un pozo.' } },
  ],

  // Detailed architecture built additively by engine.js (no rebuild of the core engine).
  roof: { width: 12, depth: 9, x: 6, y: 4.5, baseHeight: 2.6, rise: 1.25, overhang: 0.6 },
  verandahs: [{ x: 4.115, y: -0.9, facing: 'north', width: 7.77, depth: 1.8, platform: 0.16, pillarCount: 4, postHeight: 2.3, roofRise: 0.38, seed: 12 }],
  courtyards: [{ x: 7.3, y: 10.2, width: 3.4, depth: 2.4, parapet: 0.42, well: true, seed: 13 }],
  ceilingBeams: [
    { x: 2.86, y: 2.6, width: 5.27, depth: 4.77, count: 6 },
    { x: 8.68, y: 2.6, width: 6.17, depth: 4.77, count: 7 },
    { x: 2.86, y: 6.94, width: 5.27, depth: 3.67, count: 5 },
  ],
  pillars: [
    { x: 0.55, y: 8.95, height: 2.6, width: 0.26, carved: false },
    { x: 11.45, y: 8.95, height: 2.6, width: 0.26, carved: false },
  ],
  architecturalFeatures: { cornices: '#eee8da' },

  // Optional reusable GLB assets, drawn with InstancedMesh + distance LOD.
  // They load lazily; procedural fallbacks are used when GLBs are unavailable.
  assetInstances: [
    { asset: 'decorations/potted_plant', lod: 22, name: 'verandah planters',
      transforms: [[0.85, 0.16, -1.45, 0, 1], [3.1, 0.16, -1.45, 0, 0.9], [5.4, 0.16, -1.45, 0, 1], [7.6, 0.16, -1.45, 0, 0.95]] },
    { asset: 'decorations/potted_plant', lod: 20, name: 'courtyard plants',
      transforms: [[5.95, 0, 9.45, 0, 1], [8.65, 0, 11.05, 0, 0.85]] },
    { asset: 'pillars/carved_pillar', lod: 26, name: 'courtyard pillars',
      transforms: [[5.78, 0, 9.22, 0, 0.95], [8.82, 0, 9.22, 0, 0.95], [5.78, 0, 11.18, 0, 0.95], [8.82, 0, 11.18, 0, 0.95]] },
  ],
};
