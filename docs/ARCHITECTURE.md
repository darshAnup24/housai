# VIZU Architecture

Extends BigBangPlanner (https://github.com/darkspock/bigbangplanner) into VIZU — an AI-powered traditional house visualizer.

> **Implementation status:** this document records the original design and the current
> application layout. For the **implemented** rendering pipeline — PBR/HDRI lighting,
> architectural geometry, quality presets, GLB pipeline, validation results and known
> limitations — see [`RENDERING_ARCHITECTURE.md`](RENDERING_ARCHITECTURE.md). That file is
> the source of truth where this proposal and the shipped code differ.

## License and attribution

BigBangPlanner is MIT licensed, copyright darkspock 2026. The LICENSE file and its copyright/attribution notice are preserved in full at the repository root. All reused engine code carries the same MIT terms. VIZU additions are contributed under the same MIT licence.

## 1. Existing architecture (BigBangPlanner)

BigBangPlanner is a zero-build, client-side static site. Three.js loads from jsDelivr CDN via an importmap in `viewer.html`. There is no package.json, no backend, and no AI integration. Claude is mentioned only in documentation as the external author that writes `house.js` data files.

### Repository layout

```
bigbangplanner/
├── index.html              # Landing page with embedded example viewer
├── viewer.html             # 3D viewer: loads house via ?house=<name>
├── README.md / README.es.md
├── LICENSE                 # MIT (darkspock, 2026)
├── SKILL.md                # Claude skill instructions
├── engine/                 # The 3D engine (reused as-is)
│   ├── engine.js           # Scene build: walls, doors, windows, floors, rooms, furniture,
│   │                       # lighting, views (full/top/walk/measure/plan), measurements,
│   │                       # first-person walk, 2D plan SVG, animation loop
│   ├── pieces.js           # 29+ procedural furniture pieces (sofa, bed, counter, stairs…)
│   ├── materials.js        # Procedural textures (no external image downloads)
│   ├── floorplan.js        # Scaled 2D plan SVG generation with dimensions
│   ├── walk.js             # First-person walk (PointerLockControls)
│   ├── i18n.js             # English/Spanish localization
│   └── styles.css          # Viewer panel and overlay styles
├── houses/                 # One folder per house, each with house.js
│   └── apartment-4a/       # Example house data file
│       └── house.js
└── docs/
    └── FORMAT.md           # House specification format
```

### House specification (house.js) — the input/output contract

`houses/<name>/house.js` exports a default object. This is the exact contract the engine consumes:

| Field | Type | Description |
|---|---|---|
| `name` | string \| {en, es} | House name (panel title) |
| `description` | string \| {en, es} | Panel subtitle |
| `credits` | string \| {en, es} | Footer credit line |
| `ceilingHeight` | number | Default wall height in metres |
| `doorHeight` | number | Default door height (default 2.03) |
| `sun` | [x, y] | Sun direction in plan |
| `walk` | {start: [x,y], lookAt: [x,y]} | Walk start position and look target |
| `walls` | [[x1,y1,x2,y2], ...] | Face-to-face wall rectangles in metres |
| `doors` | [{opening, type, opensTo, hinges, height, color, label, open}] | Door openings |
| `windows` | [{opening, sill, height}] | Window openings |
| `rooms` | [{id, name, polygon, floor, floorColor, text, level, outdoor}] | Rooms with interior polygons |
| `furniture` | [{type, x, y, facing, width, depth, height, elevation, color, finish, name, text, label}] | Furnished items |
| `pieces` | {name: (p, g, c) => void} | Optional custom piece definitions |

Coordinates: metres, x east, y south (north at top of drawing). Heights in metres from each room's floor.

### Engine responsibilities (reused, not rewritten)

- `engine.js` (`start(house)`): builds the Three.js scene, parses walls/doors/windows/rooms/furniture, generates shadows, lighting (hemisphere + directional sun), camera/view controllers, measurement tool, 2D plan SVG, first-person walk.
- `pieces.js` (`PIECES`, `DEFAULTS`): procedural geometry library. Each piece is a function `(p, g, c)` drawing centred on origin, front facing +z.
- `materials.js` (`floorMaterial`, `wallMaterial`, `mat`, `metricBox`, `drawnTexture`): procedural materials/textures.
- `floorplan.js` (`planSVG`, `panZoom`, `K`): scaled 2D floor plan SVG with interior dimensions.
- `walk.js` (`createWalk`): first-person navigation with collision against walls/furniture.
- `i18n.js` (`LANG`, `tr`, `t`, `num`, `translatePage`): en/es localization.

### Reusable components (kept intact)

1. **3D rendering pipeline** — Three.js scene, PBR materials, shadows, ACES tone mapping, RoomEnvironment, sun light, camera controls (OrbitControls).
2. **House format** — the `house.js` data contract is preserved verbatim.
3. **Geometry generation** — walls cut by openings, skirting boards, window sills, door architraves, furniture pieces.
4. **Navigation** — full/top/perspective views, first-person walk, room isolation, measurement, 2D plan.
5. **Localization** — en/i18n infrastructure (extended to support additional languages).

## 2. VIZU architecture (original proposal, now largely implemented)

### New directory layout

```
bigbangplanner/                          # existing repo root (preserved)
├── index.html                           # unchanged landing page
├── viewer.html                          # unchanged viewer (loads house.js via ?house=)
├── LICENSE                              # unchanged MIT licence
├── README.md                            # updated for VIZU
├── SKILL.md                             # unchanged
├── engine/                              # original engine preserved, extended additively
│   ├── engine.js / pieces.js / materials.js / floorplan.js / walk.js / i18n.js / styles.css
│   ├── architecture.js / interiors.js / furniture-layout.js   # Karnataka geometry + furnishing
│   ├── materials-pbr.js / lighting.js / postprocess.js         # PBR, HDRI, GTAO/bloom
│   ├── karnataka-assets.js / asset-placer.js / webgpu-support.js
├── houses/                              # existing example + generated houses
│   └── apartment-4a/
├── docs/
│   ├── FORMAT.md                        # unchanged house format spec
│   └── ARCHITECTURE.md                  # this document
├── backend/                             # FastAPI backend
│   ├── main.py                          # FastAPI app, health and router registration
│   ├── config.py                        # .env loading without extra dependencies
│   ├── api/                             # projects.py / generate.py / modify.py / model.py
│   ├── ai/                              # base_provider.py / provider.py / groq.py / gemini.py / prompts.py
│   ├── floorplan/parser.py              # uploaded image/PDF validation
│   ├── floorplan/analysis.py            # skew/contrast/whitespace diagnostics
│   ├── floorplan/preprocess.py          # deskew, enhance, crop, PDF page selection
│   ├── floorplan/ocr.py                 # local Tesseract label/dimension hints
│   ├── geometry/                        # defaults.py / validator.py / converter.py
│   ├── validation/schemas.py            # HouseSpec, Room, Wall, Door, Window, Furniture
│   ├── storage/store.py                 # JSON spec + house.js on disk
│   └── requirements.txt
├── frontend/                            # client-facing VIZU UI
│   ├── index.html                       # single-page workspace: create form + projects rail
│   ├── vizu-viewer.html                 # enhanced viewer (original viewer.html remains at root)
│   ├── css/styles.css                   # single-page design tokens and responsive layout
│   ├── js/dashboard.js                  # tabs, generate, project list, open, delete
│   └── lib/rendering/                   # qualityPresets.ts (source) + .js (browser mirror)
├── assets/                              # real CC0 assets and generated GLBs
│   ├── architecture/karnataka/          # manifest.json + GLB library (optional)
│   ├── textures/pbr/index.json          # resolution-aware PBR texture manifest
│   ├── environment/hdri/                # daylight HDRIs for PMREM lighting
│   └── TEXTURE_CREDITS.md
├── tests/                               # automated backend/geometry tests
│   ├── test_ai_provider.py              # multi-key Groq → Gemini chain, validation
│   ├── test_converter.py                # spec → house.js conversion
│   ├── test_project_creation.py         # end-to-end model, fallback, delete
│   └── test_schemas.py                  # nested-room validation
└── .env.example                         # environment variable template
```

### Backend — API endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/projects` | POST | Create a project: AI text/plan → validated spec → `house.js` in one response |
| `/api/projects` | GET | List projects with `has_model` and warnings |
| `/api/projects/{id}` | GET | Get a project spec and model status |
| `/api/projects/{id}` | DELETE | Remove a project directory |
| `/api/projects/{id}/generate-text` | POST | Reinterpret a text description into a spec |
| `/api/projects/{id}/generate-model` | POST | Revalidate/normalise the stored spec and regenerate `house.js` |
| `/api/projects/{id}/modify` | POST | Apply a natural-language modification |
| `/api/projects/{id}/review` | POST | Apply confirmed room names/plot dimensions and regenerate |
| `/api/projects/{id}/model` | GET | Serve the generated `house.js` |

Project creation is synchronous. The response includes `has_model` and `warnings`; geometry problems are reported rather than leaving a viewer pointing at a missing model. If every configured key fails, a dimensioned default plan is stored so the 3D viewer still works. Floor-plan responses are normalised before validation, so different drawings produce different room sets instead of collapsing to that fallback. Every accepted spec is canonicalised to metres exactly once — plots, polygons, walls, openings, furniture and heights — so a 40 × 60 ft request becomes 12.192 × 18.288 m instead of a 40 × 60 m building.

### AI provider layer (`backend/ai/`)

`base_provider.py` defines the abstract interface:
- `generate_spec(text: str, context: dict) -> HouseSpec`
- `interpret_plan(image_bytes: bytes, mime: str, context: dict) -> HouseSpec`
- `modify_spec(spec: HouseSpec, instruction: str) -> HouseSpec`

`provider.py` builds a `ProviderChain` with **one provider per configured key**: every Groq key first (`groq`, `groq-2`, …), then every Gemini key (`gemini`, `gemini-2`, …). It tries the next key on errors or schema-invalid output, validates every result with Pydantic, rejects specs with no rooms or walls, and exposes `provider_status()` on `/health` (labels only, never key values). `normalize_vision_spec()` unwraps vision-model envelopes, derives metre polygons from pixel wall segments when needed, preserves every polygon vertex (including L-shapes), fits the drawing with one uniform scale so proportions do not change, and applies the requested plot size. Walls and openings returned by the model are transformed with the rooms instead of being discarded. For uploads it asks a second provider family to interpret the same image and keeps the geometrically sounder result rather than blindly trusting the first response. `backend/floorplan/preprocess.py` rotates, enhances, resizes and rasterises the drawing before either call. `config.py` loads `backend/.env` and the repo-root `.env` without extra dependencies; `GROQ_API_KEYS` / `GEMINI_API_KEYS` are comma- or newline-separated and take priority over the legacy single-key variables, with duplicates removed.

`groq.py` is the primary provider: Chat Completions with JSON mode, `openai/gpt-oss-120b` for text and `qwen/qwen3.8-27b` for uploaded floor plans, both overridable with `GROQ_MODEL` / `GROQ_VISION_MODEL`. The vision prompt demands a compact top-level spec in metres and passes the user's plot bounds into the request. Vision output skips raw `HouseSpec` validation (it is normalised first), allows 1800 output tokens, and a truncated JSON prefix is repaired before parsing instead of falling back to the default house.

`gemini.py` is the fallback provider, implementing the same interface using the Google Gemini API:
- Reads `GEMINI_API_KEYS` / `GEMINI_API_KEY` and `GEMINI_MODEL` from environment (never hardcoded, never sent to frontend).
- Uses `gemini-3.6-flash` by default: a currently supported model with image understanding and structured JSON output.
- Implements retries with exponential backoff and request timeouts.
- Requests structured JSON output; validates with Pydantic before returning.
- Never executes AI-generated JavaScript; only data is accepted.
- Returns meaningful validation errors when the spec is invalid.

`prompts.py` contains system prompts for:
- Text-to-spec: plot, every named room, requested dimensions, doors, windows, roof and Karnataka style presets; never substitute a generic template.
- Vision-to-spec: exact room labels, all polygon vertices, top-level wall runs and visible openings; missing geometry is derived deterministically on the server.
- Modification: convert instruction into a structured spec delta.

### Intermediate specification (Pydantic)

A validated intermediate `HouseSpec` sits between AI output and the engine's `house.js` format:

```
HouseSpec
├── plot: {width, depth, units}
├── building: {footprint: polygon, floors: [{height, rooms: [...]}]}
├── rooms: [{id, name, polygon, dimensions, floor, level, outdoor}]
├── walls: [{rect, thickness, finish, height}]
├── doors: [{opening, type, opensTo, hinges}]
├── windows: [{opening, sill, height}]
├── roof: {style, material, overhang}
├── materials: {walls, floors, roof, pillars}
├── furniture: [{type, x, y, facing, ...}]
├── architectural_style: enum (coastal_karnataka, malnad, north_karnataka, contemporary)
└── metadata: {source: text|plan, confidence, unresolved_dimensions: [...], needs_review, vision_evidence: {...}}
```

The converter writes `house.js` from `HouseSpec`. The validator checks:
- No unintended overlapping rooms
- Connected walls (openings sit on walls)
- Valid door/window placement (within wall bounds)
- Boundary-safe building containment (a room flush with its footprint is valid)
- Axis-ordered wall rectangles and axis-compatible wall overlap warnings

### Frontend

The original `viewer.html` remains unchanged — it loads `houses/<name>/house.js` via `?house=` and runs the BigBangPlanner engine. The VIZU dashboard and enhanced viewer are additive:

- **Single-page workspace** (`frontend/index.html`): one screen with the creation form in the main column and a sticky projects rail on the right (below the form on narrow screens). There is no separate Dashboard/Create-house page switch; the top bar links simply scroll within the page. Tokens in `frontend/css/styles.css` keep type, spacing, radii and colour consistent.
- **Creation form**: text description or floor-plan upload in tabs, plot dimensions, units and architectural style, always visible. Generation shows progress, warnings and a single **Open in 3D** action for ready projects, then refreshes the rail automatically.
- **Enhanced viewer** (`frontend/vizu-viewer.html`): preserves the original panel and `window.__house` contract, and adds quality/lighting controls, camera presets, GLB stats and a render HUD.
- **Design editor**: natural-language modification input → spec update → regenerate → reload viewer.

### Data flow

1. User enters a description or uploads a plan on the single page. Uploads are rotated, deskewed when needed, contrast-lifted if faint, cropped, resized and PDF-rasterised locally, then sent with the form → `POST /api/projects`.
2. Tesseract OCR extracts unverified room-label and dimension hints from the normalised drawing. These hints, image diagnostics and the most plan-like PDF page are passed into both vision prompts; providers must still confirm them against pixels.
3. Provider chain calls one Groq-family and one Gemini-family key for independent cross-checking; further keys in a family are used only if an earlier key fails, and a third key is consulted only for close scores or weak OCR evidence. Each result is normalised and Pydantic-validated; the candidate with the best evidence score wins, and disagreements are recorded in `metadata.unresolved_dimensions`.
4. `prepare_spec()` converts feet to metres once, scales the fallback plan to the requested plot, derives only the partitions/exterior walls missing from room polygons, snaps supplied openings onto real walls, generates sensible doors/windows when omitted, and gives zero-thickness AI centre-lines real thickness.
5. Geometry validator reports review warnings; converter writes `houses/<project-id>/house.js`. Low-confidence plans carry `metadata.needs_review` plus a compact reason list.
6. Dashboard opens `frontend/vizu-viewer.html?house=<project-id>`; for low-confidence plans it first offers a review dialog that edits room labels and plot scale via `POST /api/projects/{id}/review`, refitting geometry uniformly and regenerating the model.
7. Enhancement modules add PBR/HDRI lighting, Karnataka details, quality presets and optional GLB instances; procedural fallbacks are always available.
8. Modification → `POST /api/projects/{id}/modify` → spec update → regenerate `house.js` → viewer reload.

### What is NOT changed

- The original engine contract: `start(house)` and all original `window.__house` keys still work; additions are additive modules plus optional fields in `engine.js`.
- `houses/apartment-4a/house.js`: the example is preserved.
- `viewer.html`: unchanged; it already accepts any `house.js` via `?house=`.
- `docs/FORMAT.md`: unchanged house format reference; new house fields are optional extensions.
- MIT licence and darkspock attribution: preserved.

### Extension points (implementation updated; see `RENDERING_ARCHITECTURE.md`)

- Camera presets are owned by `engine.js` (`window.__house.cameraPresets`); the enhanced viewer delegates to them so the mounted house is never replaced.
- Karnataka architecture is delivered through `engine/architecture.js` and `engine/interiors.js`, enabled by optional house fields (`roof`, `verandahs`, `courtyards`, `ceilingBeams`, `pillars`, `architecturalFeatures`, `autoFurnish`).
- GLB/glTF assets are real generated binaries in `assets/architecture/karnataka/`, loaded lazily by `engine/karnataka-assets.js` with procedural fallbacks. Blender is optional and never required for browser walkthroughs.

### Reducing vision uncertainty

Uploads are normalised locally before inference: EXIF rotation, dominant-run deskew, CLAHE/adaptive contrast for faint drawings, whitespace trimming, stable resizing and optional Tesseract OCR. Multi-page PDFs are rasterised at 180 DPI (up to 8 pages) and the page with the strongest line work is used. OCR labels and dimension strings are passed to both vision families as **unverified hints**; the prompt explicitly tells the model to trust conflicting pixels and record the conflict.

Provider selection no longer rewards room count alone. It combines validator warnings, plot coverage, in-bounds geometry, walls aligned with real room edges, OCR label agreement and reported confidence. When two families are close or OCR is weak, one additional key is consulted. The chosen result records `metadata.vision_evidence` with OCR diagnostics, provider names, selection score and `review_reasons`.

When those reasons indicate genuine ambiguity, the dashboard opens a review dialog before the viewer. Room names and plot dimensions can be corrected; the review endpoint refits geometry with one uniform scale, revalidates, and regenerates `house.js`. High-confidence plans keep the original one-click path.

Residual limits: OCR and vision can still fail on unreadable handwriting, severely faded media or non-orthogonal sketches; the review step depends on a human confirming those cases. Unreadable openings are derived from adjacency rather than guaranteed exact positions, and only the first eight PDF pages are inspected.
