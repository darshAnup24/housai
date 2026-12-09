# VIZU — AI-Powered Traditional House Visualizer

*[Documentación original en español (BigBangPlanner)](README.es.md)*

VIZU turns a text description or an uploaded floor plan into a validated, dimensioned,
interactive 3D house in the browser. It extends the original
[BigBangPlanner](https://github.com/darkspock/bigbangplanner) engine without replacing it:
the house format, `start(house)` API, original `viewer.html` and every original
`window.__house` key are preserved.

The project is a **zero-build** application. The browser imports Three.js and the engine
as ES modules; the backend is FastAPI; the database is the filesystem. There is no
`package.json`, bundler or migration step.

![The standard Karnataka test house in the enhanced viewer](docs/screenshots/karnataka-final.png)

## What it does

- **Text or floor plan in, real 3D house out.** Describe the house or upload a
  PNG/JPG/PDF plan, choose a plot size and an architectural style.
- **AI with deterministic guardrails.** Groq and Gemini interpret the request; every
  result is normalised, Pydantic-validated, geometrically checked and repaired before
  it can reach the viewer. Model output is treated as data, never as executable code.
- **Evidence-weighted selection.** Uploaded plans are read independently by a Groq-family
  and a Gemini-family key. Candidate specs are scored against validator results, wall
  alignment, plot coverage, OCR agreement and reported confidence; disagreements are
  surfaced instead of silently averaged.
- **Metric geometry.** Feet are converted once (0.3048), AI centre-lines become real wall
  rectangles, missing partitions and openings are derived from room polygons, and
  low-confidence plans can be refitted from corrected room names and plot dimensions.
- **Real rendering, not a static image.** CC0 PBR maps, HDRI environment lighting, fitted
  shadows, Mangalore roofs, carved pillars, verandahs, courtyards and dimension-aware
  furniture are rendered as geometry. Optional GLB assets have procedural fallbacks.
- **Graceful failure.** If every provider key fails, a dimensioned 12 × 9 m default plan is
  stored so the viewer still opens a real model.
- **Original project preserved.** `viewer.html`, `houses/apartment-4a/house.js`, the wall
  height slider, room isolation, measure tool, 2D plan and English/Spanish UI still work.

## Quick start

```bash
cd bigbangplanner
cp .env.example backend/.env        # add GROQ_API_KEYS and/or GEMINI_API_KEYS
python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 3005
```

| URL | What it is |
|---|---|
| `http://127.0.0.1:3005/frontend/index.html` | Workspace: create a house and browse projects |
| `http://127.0.0.1:3005/frontend/vizu-viewer.html?house=karnataka-standard` | Enhanced 3D viewer |
| `http://127.0.0.1:3005/viewer.html?house=apartment-4a` | Original BigBangPlanner viewer |
| `http://127.0.0.1:3005/` | Original landing page |
| `http://127.0.0.1:3005/health` | Provider status (labels only, never keys) |

The FastAPI process serves the UI, API, engine, assets and houses from one port. Only
public directories are mounted, so `backend/.env` is never served. A legacy split setup
also works: serve the repo root on port 8000 and run the API on 8001. The dashboard uses
`window.VIZU_API_BASE` if set, same-origin on port 3005, and `http://127.0.0.1:8001`
otherwise.

### Environment

| Variable | Purpose |
|---|---|
| `GROQ_API_KEYS` | Comma- or newline-separated Groq keys, tried in order |
| `GROQ_API_KEY` | Legacy single Groq key, used when the list is empty |
| `GROQ_MODEL` | Groq text model (default `openai/gpt-oss-120b`) |
| `GROQ_VISION_MODEL` | Groq multimodal model for plans (default `qwen/qwen3.8-27b`) |
| `GEMINI_API_KEYS` | Comma- or newline-separated Gemini keys, tried after every Groq key |
| `GEMINI_API_KEY` | Legacy single Gemini key |
| `GEMINI_MODEL` | Gemini model; provider default is `gemini-2.5-pro`, `.env.example` uses `gemini-3.6-flash` |

The chain builds one provider per key: `groq`, `groq-2`, … then `gemini`, `gemini-2`, …
Duplicate keys are removed. A key is skipped when it is unavailable, rate-limited or
returns a schema-invalid spec. `GET /health` reports labels only. Keys pasted into chat
during setup should be rotated before deployment.

## End-to-end pipeline

```text
text / PNG / JPG / PDF
        │
        ▼
local preprocessing ── EXIF rotation, deskew, CLAHE, crop, resize, PDF rasterisation
        │              Tesseract OCR → unverified room/dimension hints
        ▼
provider chain ─────── one provider per key, Groq-first, Gemini fallback
        │              independent family cross-check + evidence scoring
        ▼
HouseSpec (Pydantic) ─ units, walls, openings, rooms, roof, materials, metadata
        │
        ▼
prepare_spec() ─────── validate → feet-to-metres → wall derivation → opening snapping
        │
        ▼
geometry validator ─── overlap, containment, wall/opening consistency, review reasons
        │
        ▼
houses/<id>/spec.json + house.js
        │
        ▼
frontend/vizu-viewer.html?house=<id> ── engine + PBR/HDRI + architecture + GLB
```

1. **Input.** The workspace accepts a description or a plan up to 25 MB
   (`.png`, `.jpg`, `.jpeg`, `.pdf`), plus plot width/depth/units and a style.
2. **Preprocess.** Uploads are EXIF-rotated, deskewed, contrast-lifted when faint,
   cropped and resized to a stable 800–2048 px. PDFs are rasterised at 180 DPI (up to
   eight pages) and the most plan-like page is selected. Tesseract is optional and
   contributes unverified labels and dimension hints.
3. **Infer.** The provider chain produces a `HouseSpec`. Uploads are interpreted by both
   families; extra keys are consulted when scores are close or OCR evidence is weak.
4. **Canonicalise.** Units are converted once, zero-thickness centre-lines get real
   thickness, missing walls and openings are derived from rooms, and supplied openings
   are snapped onto real walls.
5. **Validate and store.** Geometry warnings are returned to the client. The converter
   writes `houses/<id>/spec.json` and `house.js`.
6. **Review.** Low-confidence plans open a dialog for corrected room names or plot size;
   `POST /api/projects/{id}/review` refits with one uniform scale, revalidates and
   regenerates the model. High-confidence plans keep the one-click path.
7. **Render.** The viewer loads the same `house.js` through `?house=<id>`.

`POST /api/projects/{id}/modify` and `/generate-text` update `spec.json` only; the
workspace then calls `/generate-model` to regenerate `house.js`.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/projects` | Create a project from text or a plan |
| `GET` | `/api/projects` | List projects with `has_model` and warnings |
| `GET` | `/api/projects/{id}` | Read the stored spec and model status |
| `DELETE` | `/api/projects/{id}` | Delete the project directory |
| `POST` | `/api/projects/{id}/generate-text` | Reinterpret a description; saves `spec.json` only |
| `POST` | `/api/projects/{id}/generate-model` | Revalidate and regenerate `house.js` |
| `POST` | `/api/projects/{id}/modify` | Apply a natural-language change; saves `spec.json` only |
| `POST` | `/api/projects/{id}/review` | Apply confirmed names/plot and refit |
| `GET` | `/api/projects/{id}/model` | Return the `house.js` URL |
| `GET` | `/health` | Provider labels and status |

During creation, geometry problems are warnings and a model is still written. During
`generate-model`, the same problems reject the request with HTTP 400.

## Rendering

| Mode | Shadows | Textures | Pixel ratio | Post-processing |
|---|---:|---:|---:|---|
| Performance (`low`) | 1024 px | 512 px | ≤ 1 | off |
| Balanced (`medium`, default) | 2048 px | 1024 px | ≤ 1.5 | off |
| High | 2048 px | 1024 px | ≤ 2 | GTAO + bloom |
| Ultra | 4096 px | up to 2048 px | ≤ 2 | GTAO + bloom + SMAA |

- Twelve PBR presets (teak wood, natural stone, laterite masonry, clay brick, Mangalore
  tiles, polished granite, traditional flooring, lime plaster, concrete, brass, steel,
  glass) with metre-based UV repeats; ten ship with CC0 map sets.
- CC0 HDRIs are prefiltered with `PMREMGenerator`; sun shadows are fitted to house bounds.
- Day, warm and night presets change sun/hemisphere/environment intensities and warm
  interior point lights; they do not move the sun.
- GTAO, bloom, grading, SMAA and still depth-of-field are optional and dynamically
  imported. Any addon failure falls back to the engine's direct render path.
- Fourteen manifest GLBs are loaded lazily with `GLTFLoader`/`DRACOLoader` and placed as
  `InstancedMesh` with optional distance LOD; procedural geometry is the fallback.
- WebGPU is probed for reporting only. **WebGL2 is the production renderer.**
- There is no claim of Lumen-style real-time global illumination.

## Project layout

| Path | Contents |
|---|---|
| `index.html`, `viewer.html` | Original landing page and viewer (unchanged contract) |
| `engine/` | Original engine plus additive PBR, lighting, post-processing, architecture, interiors, furniture layout and asset modules |
| `houses/` | One directory per house: `spec.json` and `house.js`; includes `apartment-4a` and `karnataka-standard` |
| `backend/` | FastAPI app, providers, preprocessing, OCR, validation, geometry, storage |
| `frontend/` | Single-page workspace, enhanced viewer and rendering presets |
| `assets/` | CC0 PBR maps, HDRIs, Karnataka GLB library and credits |
| `tools/` | Asset generation/fetch, GLB build, optional Blender renderer, validators |
| `tests/` | Schema, provider chain, preprocessing, OCR, units, geometry and project tests |
| `docs/` | Format, architecture, rendering, validation and IEEE-style paper |

## Validation

```bash
python3 tools/validate_assets.py       # PBR maps, HDRIs, GLBs, manifest, test house
python3 -m pytest tests                # backend, geometry, provider and project tests
node tools/validate_vizu.mjs           # end-to-end browser checks (needs Chrome/server)
node tools/check_viewer.mjs '<url>'    # smoke test + screenshot for any viewer
```

Current recorded results:

- **50/50 pytest tests pass** in 3.60 s.
- **10/10 asset checks pass**: 108 map files across 10 presets, 2 HDRIs, 14 manifest GLBs
  (~2,164 triangles), 9 asset categories and 4 Karnataka style presets.
- **12/12 browser checks pass** (recorded 25 Nov 2026): PBR/HDRI geometry, GLB instancing,
  quality and lighting presets, all camera presets, walk and collision, original viewer
  compatibility, and zero console warnings or errors.
- Standard house: 704 meshes, 373 PBR meshes, 2,230 instanced meshes, 2,204 roof tiles,
  21 furniture items, 14 lights and 1,233 draw calls.

Machine-readable results are in `docs/asset-validation-report.json` and
`docs/validation-report.json`; before/after screenshots are in `docs/screenshots/`.
Headless Chrome used SwiftShader, so its 0.8–2 fps figures are software-rendering numbers,
not GPU benchmarks.

For a full research-style write-up with the methodology, equations, tables and threats to
validity, see [`docs/IEEE_PAPER.md`](docs/IEEE_PAPER.md).

## Original BigBangPlanner workflow

The original project remains usable as a Claude skill and as a static site:

1. Install the folder as a Claude skill, for example in `~/.claude/skills/bigbangplanner/`
   (`SKILL.md` is at the repository root).
2. Ask Claude with the plan attached: *"Use bigbangplanner to build my flat from this
   plan. The living room wall is 4.20 m long."*
3. Claude builds walls, doors, windows and rooms, checks the plan dimensions with you and
   furnishes the house room by room.
4. Publish the result as a private claude.ai Artifact if you want to share it.

To view the original static site:

```bash
python3 -m http.server 8000
# http://localhost:8000/
# http://localhost:8000/viewer.html?house=apartment-4a
```

## Compatibility and limitations

Preserved: `start(house)`, every original `window.__house` key, `viewer.html`, the landing
page, `houses/apartment-4a/house.js`, original furniture pieces, the wall-height slider,
room isolation, the measure tool, the 2D plan and the English/Spanish viewer UI. New house
fields are optional, so older houses render exactly as before.

Known limits: no real-time global illumination or cascaded shadows; glass uses a dielectric
material rather than physical transmission; artificial lights are point lights; day/night
presets do not move the sun; WebGPU is probe-only; SMAA depends on antialias and pixel
ratio; Blender output is optional and was syntax-checked but not rendered here; only
Chromium was available for browser validation. Unreadable handwriting, severely faded
plans or non-orthogonal sketches can still be ambiguous and rely on human review. Only the
first eight PDF pages are inspected, and PDF rasterisation needs `pdfinfo`/`pdftoppm`.

## Licence and attribution

BigBangPlanner is MIT licensed, copyright darkspock 2026; the LICENSE text is in the
[upstream repository](https://github.com/darkspock/bigbangplanner). VIZU additions
are contributed under the same MIT licence. The MIT copyright and attribution notice are
preserved. three.js is MIT licensed. Texture maps and HDRIs are CC0 from Poly Haven and
ambientCG; provenance is in `assets/TEXTURE_CREDITS.md`.

## Disclaimer

VIZU and BigBangPlanner are independent projects, not affiliated with, sponsored or
endorsed by the creators, producers or rights holders of *The Big Bang Theory*. The
software is provided "as is", without warranty. Models and measurements are a visual aid:
check them on site or with a professional before building, renovating or buying furniture.

## Contact

Original BigBangPlanner questions: [@juanmacias on X](https://x.com/juanmacias).
