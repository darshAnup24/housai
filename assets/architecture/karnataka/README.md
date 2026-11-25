# Karnataka traditional architecture assets

Reusable procedural architectural assets and materials for VIZU's Karnataka traditional house styles.

Directory layout:

```
assets/architecture/karnataka/
├── roofs/          # Mangalore tiled roof definitions (procedural)
├── pillars/        # Wooden pillar pieces
├── doors/          # Carved wooden door pieces
├── courtyards/     # Central courtyard (Mane) layouts
├── walls/          # Laterite & stone wall materials
├── floors/         # Traditional flooring materials
├── ceilings/       # Wooden ceiling beams
├── windows/        # Traditional windows
└── tiles/          # Clay tile textures
```

Architectural style presets (referenced by `architectural_style` in a project spec):

1. `coastal_karnataka` — Traditional Coastal Karnataka
2. `malnad` — Malnad house
3. `north_karnataka` — North Karnataka traditional house
4. `contemporary_karnataka` — Contemporary Karnataka-inspired

These assets are consumed as custom pieces in a house's `house.js` under the `pieces` field (the BigBangPlanner engine already supports custom pieces — no engine change needed). Each piece is a function `(p, g, c)` per `docs/FORMAT.md` "Custom pieces".

Add asset definitions here as they are designed; the engine renders them procedurally (no external image downloads, no licensing issues).
