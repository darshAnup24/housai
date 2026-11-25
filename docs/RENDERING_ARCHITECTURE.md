# VIZU Rendering Architecture

Implemented architecture for photorealistic, interactive architectural visualisation on top of the **unchanged BigBangPlanner engine contract**. The original engine (`engine/engine.js`, `engine/pieces.js`, `engine/walk.js`, `engine/floorplan.js`) still generates walls, openings, rooms, furniture, plan views and first-person navigation. Every improvement below is additive: houses without the new fields render exactly as before, and `window.__house` keeps all of its original keys.

## 1. Pipeline overview

```
houses/<id>/house.js
        │  (existing format + optional roof / verandahs / courtyards /
        │   ceilingBeams / pillars / architecturalFeatures / assetInstances / autoFurnish)
        ▼
engine/engine.js ── walls, openings, floors, doors, windows, furniture, walk, plan
        │
        ├── engine/materials.js ─────── engine/materials-pbr.js ── assets/textures/pbr/
        ├── engine/architecture.js ──── real roof/verandah/courtyard/trim geometry
        ├── engine/interiors.js ─────── realistic furniture pieces
        ├── engine/furniture-layout.js ─ dimension- and opening-aware placement
        ├── engine/karnataka-assets.js ─ optional GLB loader + procedural fallbacks
        │       └── engine/asset-placer.js ─ InstancedMesh + LOD placement
        ├── engine/lighting.js ──────── HDRI PMREM, sun, warm interior lights, modes
        ├── engine/postprocess.js ───── GTAO + restrained bloom + grading + OutputPass
        └── engine/webgpu-support.js ── capability probe only (WebGL stays primary)
        ▼
frontend/vizu-viewer.html ── quality/lighting/camera UI, HUD, validation hooks
```

`viewer.html` remains the original viewer. `frontend/vizu-viewer.html` is the enhanced viewer and mounts the same engine.

## 2. Materials and textures

- **`engine/materials-pbr.js`** defines twelve physically-based presets: teak wood, natural stone, laterite masonry, clay brick, Mangalore tiles, polished granite, traditional terrazzo flooring, lime plaster, concrete, brass, steel and architectural glass.
- Each preset carries a **real-world repeat size in metres**. Geometry from `metricBox()` and the room floors uses metre-based UVs, and every map sets `repeat = 1 / tileMetres`; textures therefore do not stretch when a wall or room changes size.
- Maps use the correct colour spaces: base colour is `SRGBColorSpace`; normal/roughness/AO/metalness/displacement are `NoColorSpace`. Anisotropy, mipmaps and `RepeatWrapping` are set centrally and cached.
- **`assets/textures/pbr/index.json`** indexes 512 px and 1024 px JPG map sets fetched by `tools/fetch_textures.py` from Poly Haven (CC0). Provenance is in `assets/TEXTURE_CREDITS.md`. Quality presets select the largest map at or below their texture-size budget.
- Materials are created immediately with physically plausible constants and upgraded **in place** when maps arrive; if the index or network is unavailable, the original procedural canvas materials remain. No rendering is faked with static images.
- `engine/materials.js` routes floors, walls and several finishes to the presets while keeping the original `mat()` API and cache.

## 3. Lighting, shadows and tone mapping

- `engine/lighting.js` loads a CC0 1k HDRI with `HDRLoader` (r186; `RGBELoader` is deprecated) and prefilters it with `PMREMGenerator` so rough and glossy materials receive correct environment lighting. The original `RoomEnvironment` remains until the HDRI arrives or if it fails.
- `THREE.PCFSoftShadowMap` was removed in r186 and produced a console warning; VIZU uses `PCFShadowMap` with preset-controlled radius/resolution. The sun shadow camera is fitted to the house bounds.
- Day / warm / night presets change sun colour and intensity, hemisphere fill, environment intensity, background and warm interior point lights. Interior lights are created from room polygons and are positioned at ceiling height; they do not cast shadows (performance).
- ACES filmic tone mapping is applied by the renderer, with preset-controlled exposure. `renderer.physicallyCorrectLights` is intentionally not used: r186 already uses physical light units.
- Post-processing is opt-in per quality preset. `engine/postprocess.js` uses `EffectComposer`, `RenderPass`, optional `GTAOPass`, restrained `UnrealBloomPass`, a subtle grading `ShaderPass`, and `OutputPass`. Every addon is dynamically imported and individually optional; failure falls back to the engine's direct render path. There is no claim of Lumen-style real-time global illumination.

## 4. Architecture and interiors

`engine/architecture.js` adds real, dimensioned geometry (metres):

- gabled Mangalore roofs with solid weatherproof slopes, ridge, fascia, gable boards, rafters and ~2,200 instanced curved tiles;
- carved teak pillars with flutes, stepped capitals and stone bases;
- exposed ceiling joists and battens;
- deep verandahs with plinth, step, posts and lean-to tile roof;
- open courtyards with laterite/stone parapets and a well;
- bevelled cornices/skirting, detailed door frames, window frames with mullions and sills, and stairs with rounded nosings.

`engine/interiors.js` adds upholstered sofas, carved teak beds, dining tables, cabinets, granite kitchen counters with sinks/taps, ceiling fans, brass hanging lamps, folded curtains, plants and a verandah swing. `engine/furniture-layout.js` classifies rooms from their names/size and places furniture against walls or centres, checking the polygon, other items, door clearance, and the vertical extent of windows. Low furniture may sit below a sill; tall pieces may not cover glazing. Walking lines from doors remain clear.

## 5. Quality presets

`frontend/lib/rendering/qualityPresets.ts` is the typed source of truth; `qualityPresets.js` is the hand-compiled browser mirror (the project has no build step).

| Key | UI label | Shadows | Texture | Pixel ratio | Post | Use |
|---|---|---:|---:|---:|---|---|
| `low` | Performance | 1024 px | 512 px | ≤1 | off | mobile / low-end |
| `medium` | Balanced | 2048 px | 1024 px | ≤1.5 | off | default |
| `high` | High | 2048 px | 1024 px | ≤2 | GTAO + bloom | desktop |
| `ultra` | Ultra | 4096 px | 2048 px | ≤2 | GTAO + bloom + SMAA | stills / powerful GPUs |

`performance` and `balanced` are accepted aliases. `detectQuality()` is available through the **Auto** option; it is never applied silently to an explicit URL or UI choice. Presets change renderer/light settings only, never architectural dimensions.

## 6. WebGPU investigation

`engine/webgpu-support.js` reports whether `navigator.gpu` and an adapter exist. WebGPU is **not enabled**: the existing engine, CSS2DRenderer, PMREM and post-processing addons are WebGL-based, and a second node-material path would risk regressing house generation. WebGL2 remains the supported production renderer; the fallback is not an unimplemented promise.

## 7. Optional GLB / Blender pipeline

- `tools/build_karnataka_glb.py` generates **14 real glTF 2.0 binary assets** (roof tiles, rafters, teak/carved pillars, doors, windows, stone tile, laterite brick, sofa, bed, dining table, cabinet, brass lamp, potted plant) with PBR materials and UVs. No Blender is required to generate or use them.
- `tools/compress_assets.sh` optionally applies Draco compression; `engine/karnataka-assets.js` configures the matching decoder and falls back to procedural geometry if a GLB cannot be fetched or decoded. The manifest fetch is retried once after a short delay because some browsers abort requests started while the initial module graph is still loading.
- `assets/architecture/karnataka/manifest.json` declares categories, instancing hints, fallbacks, preload flags and the four style presets: Traditional Coastal Karnataka, Malnad, North Karnataka and Contemporary Traditional Fusion.
- `engine/asset-placer.js` lazily places `house.assetInstances` with one `InstancedMesh` per source mesh and optional distance LOD. The standard test house places ten GLB instances (planters and courtyard pillars).
- `tools/blender_render.py` is **optional**: it imports the GLBs, attaches CC0 PBR maps, uses the HDRI + area lights and renders Cycles stills (`--mode stills`/`batch`) or exports a combined GLB (`--mode export`). It does not participate in browser walkthroughs.

## 8. Standard test house

`houses/karnataka-standard/house.js` is a dimensioned coastal Karnataka house: living room, kitchen, two bedrooms, bathroom, front verandah, open courtyard and a sloping Mangalore-tiled roof. It declares real door/window openings, ceiling beams, pillars, cornices, 21 auto-placed furniture items and optional GLB instances. Open `frontend/vizu-viewer.html?house=karnataka-standard`.

## 9. Validation

| Command | What it verifies | Last result |
|---|---|---|
| `python3 tools/validate_assets.py` | PBR map files, HDRIs, GLB binaries, manifest, standard house | 10/10 passed |
| `node tools/validate_vizu.mjs` | browser geometry, PBR/HDRI, GLB instancing, quality, lighting, all camera presets, walk + collision, original viewer API, console warnings | 12/12 passed |
| `node tools/check_viewer.mjs '<url>'` | quick smoke test + screenshot for any house/viewer | passed for both viewers |
| `python3 -m pytest tests` | backend schema, multi-provider vision cross-check, upload preprocessing, unit conversion, wall/opening derivation, geometry and end-to-end project creation | 35 passed |

`docs/validation-report.json` and `docs/asset-validation-report.json` contain the machine-readable results. Headless Chrome used SwiftShader, so the reported 1–2 fps is a **software-rendering** number and is not a GPU performance benchmark. Real-GPU FPS, memory on target devices, Safari/Firefox and ultra-resolution stability still need manual QA.

## 10. Compatibility and limitations

- Preserved: `start(house)` and the original `window.__house` keys (`scene`, `camera`, `controls`, `house`, `rooms`, `showSingle`, `exitSingle`, `openPlan`, `startWalk`, `interactives`, `setCamera`, `render`). New fields are additive.
- Preserved: `viewer.html`, `houses/apartment-4a/house.js`, existing furniture pieces, wall-height slider, room isolation, measure tool and 2D plan.
- Known limits: no real-time GI/cascaded shadows/Lumen equivalence; no physically simulated glass transmission beyond a dielectric material; displacement maps are defined but only used where meaningful; artificial lights are point lights, not area lights; day/night presets change intensities but do not move the sun; WebGPU is probe-only; Blender output was syntax-checked but not rendered because Blender is not installed in this environment; only Chromium was available for browser validation.
- Floor-plan ambiguity is handled before this renderer: local OCR/preprocessing and evidence-based provider selection are described in [`ARCHITECTURE.md`](ARCHITECTURE.md). Low-confidence plans offer a human review step; the renderer still consumes the same validated `house.js` contract and never receives an AI-generated still image in place of geometry.
