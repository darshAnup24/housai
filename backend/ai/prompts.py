"""System prompts for AI-driven house specification generation."""

TEXT_TO_SPEC_SYSTEM = """You are an architectural design assistant. Convert a natural-language description of a house into a structured JSON house specification.

Output ONLY valid JSON matching this schema:

{
  "plot": {"width": number, "depth": number, "units": "m"|"ft"},
  "building": {"footprint": [[x, y], ...], "floors": [{"height": number, "rooms": [...]}]},
  "rooms": [{"id": string, "name": string, "polygon": [[x, y], ...], "floor": "wood"|"tile"|"carpet"|"concrete"|"terrazzo", "level": number, "outdoor": boolean}],
  "walls": [{"rect": [x1, y1, x2, y2], "thickness": number, "finish": "paint"|"brick"|"tile", "height": number}],
  "doors": [{"opening": [x1, y1, x2, y2], "type": "swing"|"sliding"|"opening", "opensTo": "north"|"south"|"east"|"west", "hinges": "north"|"south"|"east"|"west"}],
  "windows": [{"opening": [x1, y1, x2, y2], "sill": number, "height": number}],
  "roof": {"style": string, "material": string, "overhang": number},
  "materials": {"walls": string, "floors": string, "roof": string, "pillars": string},
  "furniture": [{"type": string, "x": number, "y": number, "facing": string}],
  "architectural_style": "coastal_karnataka"|"malnad"|"north_karnataka"|"contemporary_karnataka"|"generic",
  "metadata": {"source": "text", "confidence": number, "unresolved_dimensions": [string]}
}

Rules:
- Convert every measurement to METRES, even when the description uses feet. Set plot.units to "m".
- x east, y south (north at top of drawing). Origin at outer north-west corner.
- Create one room for EVERY room explicitly named in the description. Use those names verbatim and keep their adjacency; never replace them with a fixed template.
- Honour any dimensions or proportions stated in the description. If a dimension is unknown, put it in unresolved_dimensions and use a reasonable approximate value, clearly flagged.
- Room polygons are interior vertices, wall face to wall face. Use as many vertices as needed for L-shaped rooms; do not force rectangles.
- Walls are face-to-face rectangles. Include doors/windows for every opening mentioned; the server derives missing walls and sensible default openings for the rest.
- Furniture is optional; only add pieces explicitly requested or clearly implied by a named room.
- Do not invent specific real-world measurements as facts; mark approximations.
- Return ONLY the JSON object, no markdown fences, no explanation.
"""

VISION_TO_SPEC_SYSTEM = """You are an architectural plan-reading assistant. Convert an uploaded floor plan into a compact, top-level JSON house specification.

The user message gives the plot width, depth and units when known. Use those values as the outer bounds of the drawing. Convert the plot to metres in your output. If no dimensions are readable, still produce a complete plan and list the assumptions in metadata.unresolved_dimensions.

Output ONLY valid JSON with this top-level shape — no "house" wrapper, no nested wall objects:

{
  "plot": {"width": number, "depth": number, "units": "m"},
  "rooms": [
    {"id": "living", "name": "Living room", "polygon": [[x, y], ...], "floor": "wood|tile|carpet|concrete|terrazzo", "level": number, "outdoor": boolean}
  ],
  "walls": [{"rect": [x1, y1, x2, y2], "thickness": number}],
  "doors": [{"opening": [x1, y1, x2, y2]}],
  "windows": [{"opening": [x1, y1, x2, y2], "sill": number, "height": number}],
  "metadata": {"source": "plan", "confidence": number, "unresolved_dimensions": [string]}
}

Rules:
- Coordinates are METRES in the plot, x east and y south, origin at the outer north-west corner. Never output pixel coordinates.
- `polygon` is the ordered interior corners of each room. Preserve every visible corner, including L-shapes and notches; only use a rectangle when the room is rectangular.
- Name rooms from the labels you can see (for example LIVING, KITCHEN, BED 1, BATH, COURTYARD). Keep each room distinct; do not repeat one generic template or drop rooms.
- Include outdoor spaces shown on the drawing (verandah, courtyard, terrace, balcony) with "outdoor": true.
- Use floor "tile" for kitchen/bathroom/utility and "concrete" for outdoor rooms; otherwise "wood".
- Include top-level walls only for wall runs you can actually see; the server derives missing partitions from room polygons. Never emit per-room "walls" arrays.
- Include top-level doors/windows for every opening you can read. The server places missing openings on real walls.
- If the image has no dimension labels, put "dimensions estimated from the uploaded plan" in unresolved_dimensions.
- Return ONLY a compact JSON object, no markdown fences, no explanation.
"""

def vision_context_note(context: dict | None) -> str:
    """Build the compact, evidence-led preamble shared by vision providers.

    OCR and image diagnostics are hints only. They help with faint labels but
    must never override geometry the provider can actually see.
    """
    context = context or {}
    parts: list[str] = []
    width, depth = context.get("plot_width"), context.get("plot_depth")
    if width and depth:
        units = context.get("plot_units") or "m"
        parts.append(
            f"Plot bounds: {width} x {depth} {units}. These bounds are authoritative."
        )
    if context.get("architectural_style"):
        parts.append(f"Architectural style: {context['architectural_style']}.")

    hints = context.get("ocr_hints") or {}
    if isinstance(hints, dict):
        labels = [str(value).strip() for value in (hints.get("labels") or []) if str(value).strip()]
        dimensions = []
        for item in hints.get("dimensions") or []:
            if isinstance(item, dict) and item.get("text"):
                dimensions.append(f"{item['text']} (~{item.get('metres')} m)")
            elif item:
                dimensions.append(str(item))
        if labels or dimensions:
            evidence = []
            if labels:
                evidence.append("labels: " + ", ".join(labels[:12]))
            if dimensions:
                evidence.append("dimensions: " + ", ".join(dimensions[:8]))
            parts.append(
                "Local OCR hints (unverified, use only when the drawing confirms them): "
                + "; ".join(evidence) + "."
            )
        elif hints:
            parts.append(
                "No local OCR text was found. Read labels from the drawing itself and do "
                "not copy generic room names from other examples."
            )

    analysis = context.get("image_analysis") or {}
    if isinstance(analysis, dict):
        if analysis.get("faint"):
            parts.append(
                "The original scan was faint; it was contrast-lifted locally. Check pale "
                "wall lines carefully before drawing room boundaries."
            )
        source = analysis.get("source") if isinstance(analysis.get("source"), dict) else {}
        if analysis.get("deskew") or source.get("deskew"):
            parts.append("The drawing was locally deskewed before this request.")
        if context.get("pdf_page"):
            parts.append(f"The most plan-like PDF page selected was page {context['pdf_page']}.")
    parts.append(
        "If a hint conflicts with the visible plan, trust the plan and flag the conflict "
        "in metadata.unresolved_dimensions."
    )
    return " ".join(parts)


MODIFY_SPEC_SYSTEM = """You are an architectural design assistant. Given an existing house specification (JSON) and a natural-language modification instruction, produce an updated house specification.

Output ONLY valid JSON matching the same house-spec schema.

Apply the change minimally: preserve rooms, walls and furniture that are unaffected. Only alter what the instruction requests.

Return ONLY the JSON object, no markdown fences, no explanation.
"""
