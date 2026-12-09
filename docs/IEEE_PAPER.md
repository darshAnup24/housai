# VIZU: Evidence-Weighted Generation of Interactive 3D Traditional Houses from Text and Floor Plans

**Manuscript draft for an IEEE conference submission.**

> **Scope and honesty note.** This document describes the implementation in this
> repository and reports measurements taken from it. It is not a claim of a completed
> user study or of state-of-the-art floor-plan recognition accuracy. Quantitative results
> are reproduced from the test suite, the asset validator and the recorded browser
> validation run; the limitations of that evidence are stated explicitly in Section VII.

**Authors.** *[Author names, affiliations and e-mails to be completed.]*

**Index Terms**—architectural visualization, floor-plan understanding, large language
models, procedural geometry, physically based rendering, WebGL, human-in-the-loop review.

---

## Abstract

Communicating a house design to a client still depends on drawings that are difficult to
read and on 3D models that are expensive to author. This paper presents VIZU, an
end-to-end system that converts a natural-language description or a raster floor plan
into a validated, dimensioned, interactive 3D house in a web browser. VIZU combines a
zero-build Three.js engine, a FastAPI service, a multi-key large-language-model (LLM)
provider chain, local image preprocessing and OCR, deterministic metric canonicalisation,
geometric validation and a physically based rendering pipeline. The central design
decision is to treat stochastic model output as untrusted data: every candidate is
normalised, scored against deterministic evidence, validated and repaired before it can
reach the renderer. Uploaded plans are interpreted independently by two provider families;
a weighted score combines validator problems, wall alignment, plot coverage, OCR
agreement and reported confidence, and a third opinion is requested when the top two
candidates are within 12 points or OCR evidence is weak. The shipped system passes 50/50
backend, geometry, provider and project tests in 3.60 s, 10/10 asset checks and 12/12
browser checks. The
standard reference house renders as 704 meshes, 373 PBR meshes, 2,230 instanced meshes,
2,204 roof tiles and 1,233 draw calls with zero console warnings. The original
BigBangPlanner engine contract and viewer remain functional. We report the architecture,
the scoring and refitting equations, measured scene and interaction characteristics, and
the threats to validity of the current evaluation.

---

## I. Introduction

A floor plan is a compact contract between an architect and a client, but it is a poor
communication medium for non-experts. Clients struggle to infer volume, circulation,
daylight and material character from orthographic line work. Interactive 3D resolves this
ambiguity, yet authoring a dimensioned, furnished model remains specialist work. At the
same time, traditional regional architecture—sloping Mangalore-tiled roofs, deep
verandahs, carved teak pillars, laterite walls and open courtyards—is rarely represented
in generic residential visualisers.

Recent progress in multimodal LLMs suggests a different pipeline: a model reads the plan
or the description, emits a structured specification, and a deterministic engine turns
that specification into geometry. This is attractive, but naive use fails in predictable
ways. Models invent rooms, return pixel coordinates where metres are expected, emit
zero-thickness wall centre-lines, hallucinate openings, or return schemas that pass JSON
parsing but fail geometrically. A rendering improvement cannot repair an invalid house,
and substituting a generated image for geometry would defeat the purpose of an
interactive visualiser.

VIZU is designed around that failure mode. Its contribution is not a new floor-plan
recognition network. It is an integration architecture in which a stochastic interpreter
is surrounded by deterministic evidence, canonicalisation and repair:

1. **End-to-end data path.** Text or a PNG/JPG/PDF plan becomes a validated `HouseSpec`,
   then a `house.js` module consumed by the existing browser engine, then an interactive
   scene. The intermediate representation is explicit and inspectable.
2. **Evidence-weighted provider selection.** One provider per configured key is tried in
   a Groq-first, Gemini-fallback chain. Uploaded plans are cross-checked by two families;
   candidates are ranked by a documented score rather than by room count alone.
3. **Metric canonicalisation and repair.** Units are converted exactly once, AI
   centre-lines become wall rectangles, missing partitions and openings are derived from
   room polygons, and low-confidence plans can be refitted from corrected labels and plot
   dimensions with a single uniform scale.
4. **Additive rendering that preserves the contract.** PBR/HDRI lighting, regional
   architecture, interiors, quality presets and optional GLB instancing are added without
   changing `start(house)`, the original `window.__house` API, `viewer.html` or the
   original example house.
5. **Reproducible evaluation.** The repository contains the tests, asset validators,
   browser checks, machine-readable reports and screenshots used in Section VI.

The remainder of the paper is organised as follows. Section II positions the work against
floor-plan reconstruction, generative layout and web rendering. Section III describes the
system architecture. Section IV presents the methodology and equations. Section V reports
implementation size and interfaces. Section VI reports measured results and threats to
validity, Section VII discusses the system's limits, and Section VIII concludes.

---

## II. Related Work

**Floor-plan reconstruction.** Raster-to-Vector formulates plan vectorisation as a
learning problem over junction and room candidates [1]. FloorNet reconstructs floor plans
from 3D scans [2], and multi-task recognition with room-boundary-guided attention improves
room and boundary segmentation from raster images [3]. These systems target recognition
accuracy on curated datasets. VIZU does not replace them; it consumes a plan image and an
LLM interpretation, then relies on deterministic geometry checks to reject implausible
output. A recognition model could be inserted upstream without changing the contract.

**Generative layout.** House-GAN and House-GAN++ generate room graphs and refine layouts
with relational adversarial networks [4], [5]. They demonstrate that plausible layouts can
be sampled, but the output is a layout, not a metric building specification with openings,
materials and a renderable scene. VIZU focuses on the path from an ambiguous request to a
house that can be walked through, including the human correction step.

**LLMs and structured output.** Transformer language models provide the interpretive
capacity used here [6]. Provider APIs expose JSON mode or schema-constrained output
[7], [8], which makes machine-readable extraction practical. The remaining problem is
semantic and geometric validity, not syntax. VIZU therefore validates with Pydantic [9],
normalises the result, and scores competing candidates against local evidence.

**Web-based architectural visualization.** Three.js [10] and WebGL2 make interactive 3D
available without installation. Physically based shading [11]–[13], image-based lighting,
ambient occlusion [14] and filmic tone mapping [15] are well established. VIZU uses these
techniques but keeps the original engine and house format intact, so rendering quality is
an additive layer rather than a rewrite.

The gap addressed here is the integration layer: a reproducible, inspectable pipeline that
turns noisy multimodal output into metric geometry, quantifies uncertainty, and preserves
a legacy rendering contract.

---

## III. System Architecture

### A. Overview

VIZU has six cooperating parts:

1. **Workspace** (`frontend/index.html`, `frontend/js/dashboard.js`): a single page with a
   creation form and a projects rail; it also polls `/health` every 5 s and refreshes the
   project list every 8 s.
2. **API** (`backend/main.py`, `backend/api/`): FastAPI routes for creation, listing,
   retrieval, deletion, text regeneration, model regeneration, modification and review.
3. **Interpretation** (`backend/ai/`): provider interface, Groq and Gemini implementations,
   a key-per-provider chain, prompts, JSON repair and evidence scoring.
4. **Preprocessing** (`backend/floorplan/`): upload validation, image diagnostics, deskew,
   contrast enhancement, cropping, resizing, PDF page selection and optional OCR.
5. **Canonicalisation and validation** (`backend/geometry/`, `backend/validation/`):
   Pydantic schemas, unit conversion, wall/opening derivation, geometry checks and
   conversion to the engine's `house.js` format.
6. **Renderer** (`engine/`, `frontend/vizu-viewer.html`): the original engine plus additive
   PBR, HDRI, architecture, interiors, furniture layout and GLB modules.

```text
                 ┌──────────────────────────────────────────────┐
 text / plan ───▶│ workspace (form, upload, projects rail)      │
                 └──────────────────┬───────────────────────────┘
                                    │ POST /api/projects
                                    ▼
                 ┌──────────────────────────────────────────────┐
                 │ preprocessing: EXIF, deskew, CLAHE, crop,    │
                 │ resize, PDF raster, OCR hints                │
                 └──────────────────┬───────────────────────────┘
                                    ▼
                 ┌──────────────────────────────────────────────┐
                 │ provider chain: groq, groq-2 … gemini …      │
                 │ normalise → validate → score → select        │
                 └──────────────────┬───────────────────────────┘
                                    ▼
                 ┌──────────────────────────────────────────────┐
                 │ HouseSpec (Pydantic) → prepare_spec()        │
                 │ units, walls, openings, review reasons       │
                 └──────────────────┬───────────────────────────┘
                                    ▼
                 ┌──────────────────────────────────────────────┐
                 │ houses/<id>/spec.json + house.js             │
                 └──────────────────┬───────────────────────────┘
                                    ▼
                 ┌──────────────────────────────────────────────┐
                 │ engine + PBR/HDRI + architecture + GLB       │
                 │ frontend/vizu-viewer.html?house=<id>         │
                 └──────────────────────────────────────────────┘
```

**Fig. 1.** End-to-end pipeline. Stochastic interpretation is bounded by deterministic
preprocessing, canonicalisation, validation and repair.

### B. Data contracts

The intermediate `HouseSpec` contains:

- `plot`: width, depth, units;
- `building`: footprint, floors, architecture;
- `rooms`: id, name, polygon, dimensions, floor, level, outdoor;
- `walls`, `doors`, `windows`: metric rectangles and openings;
- `roof`, `materials`, `furniture`, `architectural_style`;
- `metadata`: source, confidence, unresolved dimensions, review flag and vision evidence.

The engine contract remains the original `house.js` object: name, description, credits,
ceiling height, door height, sun, walk path, walls, doors, windows, rooms, furniture and
optional pieces. VIZU adds optional fields (`architecturalStyle`, `roof`, `verandahs`,
`courtyards`, `ceilingBeams`, `pillars`, `architecturalFeatures`, `assetInstances`,
`autoFurnish`). Houses without those fields render exactly as before.

### C. Deployment and isolation

A single FastAPI [16] process can serve the API, workspace, engine, assets and houses on one
port. Routers are registered before static mounts so `/api` and `/health` take precedence.
Only public directories are mounted; `backend/.env` is never served. `GET /health` reports
provider labels and status only, never key values. The legacy split deployment—static
server on 8000 and API on 8001—remains supported, and the frontend selects the API base
from an explicit override, the current origin on port 3005, or the legacy 8001 default.

---

## IV. Methodology

### A. Local preprocessing and OCR hints

Uploads are limited to 25 MB and to PNG, JPEG or PDF. Preprocessing is deterministic and
degrades gracefully when optional libraries are absent. Table I lists the parameters used
by the implementation.

**TABLE I. Preprocessing and inference parameters**

| Parameter | Value |
|---|---:|
| Maximum upload | 25 MB |
| Accepted formats | PNG, JPG, JPEG, PDF |
| PDF pages inspected | up to 8 |
| PDF rasterisation | 180 DPI |
| Model image edge | 800–2048 px |
| CLAHE | clip limit 2.2, 8 × 8 tiles |
| Adaptive threshold | if contrast < 35, 31 px window, constant 9 |
| OCR image edge | up to 1800 px |
| OCR room-label hints | up to 14 |
| OCR dimension hints | up to 10 |
| Vision output budget | 1800 tokens |
| Provider tie threshold | 12 score points |
| Unit conversion | 1 ft = 0.3048 m |

The preprocessing sequence is: EXIF rotation, dominant-run deskew, contrast enhancement
(CLAHE and, for faint drawings, adaptive thresholding), whitespace cropping, stable
resizing, and—for PDFs—page rasterisation with selection of the most plan-like page by
dark-pixel ratio, contrast and sharpness. Tesseract OCR, when installed, extracts room
labels and dimension strings in feet/inches, metres, millimetres or centimetres. These are
passed to both vision prompts as **unverified hints**; the prompt instructs the model to
trust conflicting pixels and to record the conflict. OCR never overrides geometry.

### B. Evidence-weighted multi-provider inference

The provider layer builds one provider per configured key. Groq keys are tried first
(`groq`, `groq-2`, …), then Gemini keys (`gemini`, `gemini-2`, …). Duplicate keys are
removed; a key is skipped when it is unavailable, rate-limited or schema-invalid. With no
keys configured, the chain raises a setup error that creation converts into a dimensioned
fallback plan.

For uploaded plans, one Groq-family and one Gemini-family key interpret the same image
independently. A third key is consulted when the top two candidates are within 12 points,
or when OCR evidence is weak (no labels or a review flag). This limits cost while
preserving a second opinion on ambiguous drawings.

Each normalised candidate is scored by

```text
S = −12·min(P, 8)
    + 4·min(R, 20)
    + 6·1[W > 0] + 1.5·min(A, 8)
    + 2·1[D > 0] + 2·1[N > 0]
    + B(r)
    − 4·min(O, 10)
    + 6·min(U, 8) − 4·min(T − U, 4) − 10·1[over-segmented]
    + 3·C                                                           (1)
```

where `P` is the number of validator problems, `R` the room count, `W` the wall count,
`A` the number of walls aligned with room edges, `D` and `N` the door and window counts,
`O` the number of out-of-bounds vertices, `U` and `T` the OCR labels supported and total,
and `C` the model's reported confidence. The coverage term is

```text
B(r) = +10,  if 0.25 ≤ r ≤ 1.15
       −7,   if 0.12 ≤ r < 0.25 or 1.15 < r ≤ 1.5
       −18,  otherwise                                                (2)
```

with `r = Σ area(room) / (plot width × plot depth)`. The over-segmentation penalty applies
when OCR confidence is at least 50, at least two labels exist, and the model returns more
than `T + 3` rooms. The candidate with maximum `S` wins. The selected result records
`metadata.vision_evidence` (provider names, OCR diagnostics, selection score and review
reasons) and `metadata.unresolved_dimensions`.

Agreement between candidates is measured with Jaccard similarity over room-name sets:

```text
J(R₁, R₂) = |R₁ ∩ R₂| / |R₁ ∪ R₂|.                                    (3)
```

Agreement is reported as evidence; it does not by itself override the geometric score.

### C. Metric canonicalisation

The model output is first validated with Pydantic, then converted to metres exactly once:

```text
p_m = 0.3048 · p_ft,   W_m = 0.3048 · W_ft,   D_m = 0.3048 · D_ft        (4)
```

The plot units are then set to metres so repeated preparation cannot convert twice.

Wall normalisation gives zero-thickness AI centre-lines real thickness: 0.12 m for
partitions shared between rooms and 0.23 m for exterior walls. Reversed rectangles are
canonicalised. If rooms exist and walls are empty, walls are derived from room edges and
collinear runs are merged. Supplied openings are snapped onto real walls; when doors or
windows are omitted, sensible openings are generated from adjacency and room geometry. The
fallback plan—used only when rooms and walls are both empty—is a dimensioned 12 × 9 m
coastal-Karnataka template scaled to the requested plot.

### D. Human-in-the-loop refit

When `metadata.needs_review` is true, the workspace opens a review dialog for corrected
room names and plot dimensions. The server refits the existing geometry with one uniform
scale and a centring translation:

```text
s   = min(W_new / W_old, D_new / D_old)
t_x = (W_new − W_old·s) / 2
t_y = (D_new − D_old·s) / 2
p′  = s·p + t                                                          (5)
```

A single scale preserves proportions; the translation centres the plan. Doors, windows,
walls, furniture and architecture are transformed with the rooms. Corrected names are
applied to rooms and floor room lists, the evidence is marked reviewed, and the spec is
revalidated and converted again. High-confidence plans keep the one-click path.

### E. Validation

The geometry validator checks bounding-box room overlap (shared edges are allowed),
parallel wall overlap (T-junctions are allowed), doors and windows lying on real walls, and
rooms contained in the building footprint with an on-edge tolerance. Problems are warnings
during creation—so a model is still written—and hard rejections during explicit
`generate-model`.

### F. Rendering

Materials use twelve PBR presets, ten of which are backed by CC0 map sets from Poly Haven
[17] and ambientCG [18]. Metre-based UVs set the repeat from the physical tile size:

```text
repeat = 1 / t_m.                                                       (6)
```

Base colour maps use sRGB; normal, roughness, AO, metalness and displacement maps use no
colour space. Materials are created immediately with plausible constants and upgraded in
place when maps arrive; if assets are unavailable, the original procedural materials
remain. Lighting loads a CC0 HDRI with `HDRLoader`, prefilters it with `PMREMGenerator`,
fits the sun shadow camera to the house bounds and applies ACES tone mapping. Day, warm
and night modes change sun, hemisphere and environment intensities and add warm interior
point lights placed from room polygons at ceiling height; they do not move the sun.

Post-processing is optional and dynamically imported: GTAO, restrained bloom, a grading
pass, SMAA and still depth-of-field. Any addon failure falls back to the engine's direct
render path. Quality presets change renderer settings only, never architectural
dimensions.

GLB assets are loaded lazily through `GLTFLoader`/`DRACOLoader`, placed as one
`InstancedMesh` per source mesh with optional distance LOD, and fall back to procedural
geometry on failure. WebGPU is probed for capability reporting only; WebGL2 remains the
production renderer.

---

## V. Implementation

### A. Codebase size

**TABLE II. First-party implementation size**

| Component | Files | Lines |
|---|---:|---:|
| Backend Python (`backend/`) | 29 | 3,520 |
| Engine JavaScript (`engine/`) | 15 | 3,607 |
| Frontend HTML/CSS/JS/TS (`frontend/`) | 6 | 1,394 |
| Tools (`tools/`) | 8 | 1,460 |
| Tests (`tests/`) | 8 | 906 |
| **Total** | **66** | **10,887** |

The engine and frontend are plain ES modules with no build step. The backend depends on
FastAPI, uvicorn, `google-genai`, Pydantic, `python-multipart`, Pillow and `groq`.
OpenCV, Tesseract and `pdfinfo`/`pdftoppm` are optional; the code degrades when they are
missing. Blender is not used by any backend route.

### B. API surface

**TABLE III. Project API**

| Method | Endpoint | Behaviour |
|---|---|---|
| POST | `/api/projects` | Create from text or plan; writes spec and model |
| GET | `/api/projects` | List projects with model status and warnings |
| GET | `/api/projects/{id}` | Read stored spec and status |
| DELETE | `/api/projects/{id}` | Remove project directory |
| POST | `/api/projects/{id}/generate-text` | Reinterpret text; spec only |
| POST | `/api/projects/{id}/generate-model` | Revalidate and regenerate model |
| POST | `/api/projects/{id}/modify` | Apply natural-language change; spec only |
| POST | `/api/projects/{id}/review` | Apply corrected labels/plot and refit |
| GET | `/api/projects/{id}/model` | Return model URL |

`/health`, `/`, `/viewer.html` and static mounts complete the single-port deployment.
Projects are 8-character UUID directories under `houses/`.

### C. Generated model example

The standard reference house is a dimensioned coastal-Karnataka dwelling: 7 rooms, 8
walls, 6 doors, 8 windows, 21 furniture items, a 12 × 11.4 m plot, 2.6 m ceiling and
2.05 m doors. Its `house.js` is 93 lines / 6.6 KB; its `spec.json` is 7.4 KB.

![The standard Karnataka house rendered by the enhanced viewer](screenshots/karnataka-final.png)

**Fig. 2.** Standard test house. Mangalore-tiled roof, laterite/plaster walls, carved
pillars, verandah, courtyard and PBR/HDRI lighting are real geometry and materials, not a
static image.

---

## VI. Evaluation

### A. Protocol

All results below are produced by the repository's own validators. The functional suite
was run on 9 December 2026 on Linux x86_64 with Python 3.14. The browser suite was recorded
on 25 November 2026 with headless Chromium 146 using SwiftShader on the same development
machine; it was not re-run for this draft. The server was the single-port FastAPI process
on `127.0.0.1:3005`.

Commands:

```bash
python3 tools/validate_assets.py
python3 -m pytest tests
node tools/validate_vizu.mjs
node tools/check_viewer.mjs 'http://127.0.0.1:3005/frontend/vizu-viewer.html?house=karnataka-standard'
```

### B. Functional validation

**TABLE IV. Functional results**

| Check | Result |
|---|---|
| Backend, geometry, provider and project tests | **50/50 passed**, 3.60 s |
| Asset validation | **10/10 passed** |
| Browser end-to-end checks | **12/12 passed** (recorded 25 Nov 2026) |
| Enhanced viewer console errors/warnings | **0** |
| Original viewer console errors/warnings | **0** |
| Original viewer scene | 745 meshes, 5 lights, "Apartment 4A" |
| Original house in enhanced viewer | 745 meshes, medium quality, "Apartment 4A" |
| GLB placement | 10 placed, 0 failed, 3 groups, 16 declared instances |

The asset suite verifies 108 decodable PBR map files across 10 presets, 2 CC0 HDRIs,
14 valid glTF 2.0 binaries (~2,164 triangles), coverage of 9 asset categories, all four
Karnataka style presets, and the standard house's room inventory, auto-furnish flag and
architecture declaration. The browser suite verifies geometry, PBR/HDRI, GLB instancing,
quality and lighting changes, every camera preset, walk and collision, original-viewer
compatibility, and the absence of console warnings.

### C. Scene complexity

**TABLE V. Standard house scene composition**

| Metric | Value |
|---|---:|
| Meshes | 704 |
| PBR meshes | 373 |
| Texture maps in use | 289 |
| Normal-mapped meshes | 266 |
| Instanced meshes | 2,230 |
| Roof tiles | 2,204 |
| Furniture items | 21 |
| Lights | 14 |
| Environment map active | yes |
| Draw calls | 1,233 |

These numbers measure implementation density, not visual fidelity. They show that the
enhanced pipeline adds substantial real geometry—especially instanced roof tiles—without
changing the house contract.

### D. Quality presets

**TABLE VI. Quality presets and observed renderer state**

| Preset | Shadows | Textures | Pixel ratio | Post | Observed |
|---|---:|---:|---:|---|---|
| Performance (`low`) | 1024 px | 512 px | ≤ 1 | off | 1024 px shadow map |
| Balanced (`medium`) | 2048 px | 1024 px | ≤ 1.5 | off | 2048 px shadow map |
| High | 2048 px | 1024 px | ≤ 2 | GTAO + bloom | supported |
| Ultra | 4096 px | 2048 px | ≤ 2 | GTAO + bloom + SMAA | 4096 px, post enabled |

`performance` and `balanced` are accepted aliases. Auto-detection is opt-in: it is never
applied silently over an explicit URL or UI choice.

### E. Camera and walkthrough behaviour

**TABLE VII. Camera-preset displacement and walkthrough checks**

| Check | Result |
|---|---|
| Camera displacement: full / front / side / top / isometric | 7.26 / 0.40 / 18.92 / 26.78 / 21.01 |
| Camera displacement: exterior orbit / interior orbit | 0.00 / 20.40 |
| Scene children before/after preset changes | 57 / 57 (house not remounted) |
| Walkthrough enters and exits | yes |
| Eye height | 1.60 m |
| Forward movement observed | 0.24 m |
| Wall collision distance | 0.66 m |
| Active after exit | no |

Camera presets are owned by the original engine (`window.__house.cameraPresets`), so the
enhanced viewer moves the camera without replacing the mounted house. The walk test uses
the original engine's 1.6 m eye height, 0.25 m body radius and 0.3 m step-up.

### F. Generated specifications

**TABLE VIII. Stored project specifications on the development instance**

| Project | Source | Plot (m) | Rooms | Walls | Confidence |
|---|---|---|---:|---:|---:|
| `7ee35ae0` | text | 12.192 × 18.288 | 13 | 21 | 0.88 |
| `857a5424` | text | 12.192 × 18.288 | 13 | 25 | 0.90 |
| `940f14fc` | plan | 12.192 × 18.288 | 13 | 20 | 0.90 |
| `f3cae54c` | plan | 15.24 × 18.29 | 12 | 0* | 0.70 |
| `karnataka-standard` | reference | 12.00 × 11.40 | 7 | 8 | 1.00 |
| `apartment-4a` | reference | 10.25 × 11.50 | 7 | 14 | 1.00 |

\* The stored intermediate spec predates wall derivation; `generate-model` derives
missing walls from room polygons before conversion.

The four AI-generated projects show the intended behaviour: a 40 × 60 ft request is
stored as 12.192 × 18.288 m, and plan-sourced and text-sourced projects produce distinct
room and wall sets rather than collapsing to the fallback template.

### G. Runtime characteristics

The browser reported WebGL2 (`WebGL 2.0 (OpenGL ES 3.0 Chromium)`), 23.2 MB of renderer
memory and 0.8 fps in the recorded headless run. The frame rate is a **SwiftShader software
rendering** result, not a GPU benchmark. No latency, cost or real-device memory
measurements are claimed in this draft.

### H. Threats to validity

- **No user study.** No architects, clients or usability participants were recruited.
  Claims about communication value are architectural, not empirically validated.
- **No ground-truth recognition benchmark.** The project does not report room-boundary
  IoU, room-detection F1 or dimension error against a labelled plan corpus. The four
  generated projects are demonstrations, not a statistically meaningful sample.
- **One browser.** Only Chromium was exercised. Safari, Firefox, mobile GPUs and
  ultra-resolution stability remain manual QA items.
- **Software rendering.** The reported frame rate comes from SwiftShader; it cannot be
  compared with hardware-accelerated results.
- **Recorded browser suite.** The 12/12 browser result is a stored snapshot from
  25 November 2026; the 50 tests and 10/10 asset checks were re-run for this draft.

---

## VII. Discussion and Limitations

**Strengths.** The system keeps a clean separation between interpretation, validation and
rendering. A model can be swapped without touching geometry code; a renderer can be
improved without changing the house format; and every accepted spec is inspectable on
disk. The review path converts uncertainty into a small, bounded human correction rather
than an opaque failure.

**Rendering limits.** There is no real-time global illumination or cascaded/Lumen-style
shadowing. Glass uses a dielectric material rather than physically simulated transmission.
Artificial lights are point lights, not area lights. Day/night presets change intensities
but do not move the sun. WebGPU is probe-only. SMAA depends on antialias and pixel-ratio
conditions. Displacement maps are defined but used only where meaningful.

**Input limits.** Unreadable handwriting, severely faded media and non-orthogonal sketches
remain ambiguous. The review step depends on a human confirming those cases. Unreadable
openings are derived from adjacency rather than guaranteed exact positions. Only the first
eight PDF pages are inspected, and PDF rasterisation requires external tools.

**Evaluation limits.** The current evidence establishes functional correctness and
implementation density. It does not establish dimensional accuracy against real plans,
cost per generation, latency under load, or user preference. Those are the next
measurements, not claims.

---

## VIII. Conclusion and Future Work

VIZU demonstrates that an LLM can be used as a practical front end to a metric
architectural pipeline when its output is bounded by deterministic preprocessing,
canonicalisation, evidence-based selection, validation and a human review step. The system
preserves a legacy browser engine and house contract while adding a complete path from
text or raster plan to an interactive, physically based 3D house. The implementation is
compact—about 10.9k first-party lines across 66 code files—and is validated by 50 automated
tests, 10 asset checks and 12 browser checks.

Future work has four directions. First, a labelled floor-plan benchmark should report
room-boundary IoU, room-detection F1 and dimensional error, so the evidence score can be
calibrated against ground truth rather than only against internal consistency. Second, a
controlled study with architects and clients should measure comprehension, correction time
and preference against conventional drawings. Third, real-GPU profiling across desktop and
mobile devices should replace the SwiftShader snapshot and guide adaptive quality.
Fourth, the renderer can add cascaded shadows, area lights, physically transmissive glass
and a WebGPU path, while the pipeline can add multi-floor support, richer vernacular style
packs, per-request cost/latency tracking and an interactive furniture editor.

---

## Data and Code Availability

The implementation, tests, validators, machine-readable reports and screenshots are in
this repository. BigBangPlanner and the VIZU additions are released under the MIT licence,
with the original copyright and attribution notice preserved. Texture maps and HDRIs are
CC0 from Poly Haven and ambientCG; provenance is recorded in
`assets/TEXTURE_CREDITS.md`.

## References

[1] C. Liu, J. Wu, P. Kohli, and Y. Furukawa, "Raster-to-Vector: Revisiting Floorplan Transformation," in *Proc. IEEE Int. Conf. Comput. Vis. (ICCV)*, 2017, pp. 2195–2203.

[2] C. Liu, J. Wu, and Y. Furukawa, "FloorNet: A Unified Framework for Floorplan Reconstruction from 3D Scans," in *Proc. Eur. Conf. Comput. Vis. (ECCV)*, 2018, pp. 203–219.

[3] Z. Zeng, X. Li, Y. K. Yu, and C.-W. Fu, "Deep Floor Plan Recognition Using a Multi-Task Network with Room-Boundary-Guided Attention," in *Proc. IEEE/CVF Int. Conf. Comput. Vis. (ICCV)*, 2019, pp. 9096–9104.

[4] N. Nauata, K.-H. Chang, C.-Y. Lin, G. Hu, and R. Zhang, "House-GAN: Relational Generative Adversarial Networks for Graph-Constrained House Layout Generation," in *Proc. Eur. Conf. Comput. Vis. (ECCV)*, 2020, pp. 162–177.

[5] N. Nauata, S. Hosseini, K.-H. Chang, H. Chu, C.-Y. Lin, and R. Zhang, "House-GAN++: Generative Adversarial Layout Refinement Network towards Intelligent Computational Agent for Professional Architects," in *Proc. IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR)*, 2021, pp. 13632–13641.

[6] A. Vaswani et al., "Attention Is All You Need," in *Proc. Adv. Neural Inf. Process. Syst. (NeurIPS)*, 2017, pp. 5998–6008.

[7] Google, "Gemini API: Structured Output," 2025. [Online]. Available: https://ai.google.dev/gemini-api/docs/structured-output

[8] Groq, "GroqCloud API Documentation," 2025. [Online]. Available: https://console.groq.com/docs

[9] S. Colvin, "Pydantic," 2017. [Online]. Available: https://docs.pydantic.dev

[10] R. Cabello, "Three.js — JavaScript 3D Library." [Online]. Available: https://threejs.org

[11] M. Pharr, W. Jakob, and G. Humphreys, *Physically Based Rendering: From Theory to Implementation*, 3rd ed. San Francisco, CA, USA: Morgan Kaufmann, 2016.

[12] T. Akenine-Möller, E. Haines, N. Hoffman, A. Pesce, M. Iwanicki, and S. Hillaire, *Real-Time Rendering*, 4th ed. Boca Raton, FL, USA: CRC Press, 2018.

[13] B. Burley, "Physically Based Shading at Disney," in *Proc. ACM SIGGRAPH Practical Physically Based Shading in Film and Game Production*, 2012.

[14] J. Jimenez, X. Wu, K. von der Pahlen, and A. L. D. Sousa, "Practical Realtime Strategies for Accurate Indirect Occlusion," in *Proc. ACM SIGGRAPH Courses*, 2016.

[15] K. Narkowicz, "ACES Filmic Tone Mapping Curve," 2017. [Online]. Available: https://knarkowicz.wordpress.com/2016/01/06/aces-filmic-tone-mapping-curve/

[16] S. Ramírez, "FastAPI," 2018. [Online]. Available: https://fastapi.tiangolo.com

[17] Poly Haven, "CC0 HDRIs and PBR textures." [Online]. Available: https://polyhaven.com

[18] ambientCG, "CC0 PBR materials." [Online]. Available: https://ambientcg.com
