"""Sensible, dimensioned fallback house for sparse AI specs.

When an AI response contains only a style (no rooms or walls), the generated
house used to be empty — the 3D viewer showed nothing. This module supplies a
complete coastal-Karnataka plan as a starting point and derives architectural
details (roof, verandah, courtyard, beams, pillars) from it, so every generated
house has real geometry and correct proportions.
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

from backend.geometry.units import to_metres
from backend.validation.schemas import HouseSpec

# Metres. x east, y south. Exterior walls 23 cm, partitions 10 cm.
DEFAULT_SPEC: dict[str, Any] = {
    "metadata": {"source": "text", "confidence": 0.0, "unresolved_dimensions": []},
    "architectural_style": "coastal_karnataka",
    "floors": [{"height": 2.6, "rooms": []}],
    "walls": [
        {"rect": [0, 0, 12, 0.23]}, {"rect": [0, 8.77, 12, 9]},
        {"rect": [0, 0.23, 0.23, 8.77]}, {"rect": [11.77, 0.23, 12, 8.77]},
        {"rect": [5.5, 0.23, 5.6, 5.0]}, {"rect": [0.23, 5.0, 5.5, 5.1]},
        {"rect": [5.6, 5.0, 11.77, 5.1]}, {"rect": [9.0, 5.1, 9.1, 8.77]},
    ],
    "doors": [
        {"opening": [2.6, 0, 3.5, 0.23], "opens_to": "north", "hinges": "east"},
        {"opening": [5.5, 2.4, 5.6, 3.2], "opens_to": "west", "hinges": "north"},
        {"opening": [1.3, 5.0, 2.1, 5.1], "opens_to": "north", "hinges": "east"},
        {"opening": [7.0, 5.0, 7.8, 5.1], "opens_to": "north", "hinges": "east"},
        {"opening": [10.1, 5.0, 10.9, 5.1], "opens_to": "north", "hinges": "east"},
        {"opening": [6.8, 8.77, 7.6, 9], "opens_to": "south", "hinges": "west"},
    ],
    "windows": [
        {"opening": [1.0, 0, 2.4, 0.23], "sill": 0.9, "height": 1.3},
        {"opening": [3.7, 0, 5.1, 0.23], "sill": 0.9, "height": 1.3},
        {"opening": [0, 2.2, 0.23, 3.6], "sill": 0.9, "height": 1.3},
        {"opening": [7.0, 0, 8.4, 0.23], "sill": 1.0, "height": 1.2},
        {"opening": [11.77, 2.0, 12, 3.2], "sill": 1.1, "height": 1.0},
        {"opening": [2.5, 8.77, 3.9, 9], "sill": 0.9, "height": 1.3},
        {"opening": [6.0, 8.77, 7.4, 9], "sill": 0.9, "height": 1.3},
        {"opening": [11.77, 6.2, 12, 7.3], "sill": 1.5, "height": 0.7},
    ],
    "rooms": [
        {"id": "living", "name": "Living room", "polygon": [[0.23, 0.23], [5.5, 0.23], [5.5, 5.0], [0.23, 5.0]], "floor": "terrazzo"},
        {"id": "kitchen", "name": "Kitchen", "polygon": [[5.6, 0.23], [11.77, 0.23], [11.77, 5.0], [5.6, 5.0]], "floor": "tile"},
        {"id": "bedroom1", "name": "Bedroom 1", "polygon": [[0.23, 5.1], [5.5, 5.1], [5.5, 8.77], [0.23, 8.77]], "floor": "wood"},
        {"id": "bedroom2", "name": "Bedroom 2", "polygon": [[5.6, 5.1], [9.0, 5.1], [9.0, 8.77], [5.6, 8.77]], "floor": "wood"},
        {"id": "bathroom", "name": "Bathroom", "polygon": [[9.1, 5.1], [11.77, 5.1], [11.77, 8.77], [9.1, 8.77]], "floor": "tile"},
        {"id": "verandah", "name": "Verandah", "polygon": [[0.23, -1.8], [8.0, -1.8], [8.0, 0], [0.23, 0]], "floor": "concrete", "outdoor": True},
        {"id": "courtyard", "name": "Courtyard", "polygon": [[5.6, 9.0], [9.0, 9.0], [9.0, 11.4], [5.6, 11.4]], "floor": "concrete", "outdoor": True},
    ],
}

# Steeper eaves in the high-rainfall Malnad belt, shallower in the dry north.
ROOF_BY_STYLE = {
    "malnad": {"rise": 1.55, "overhang": 0.75},
    "coastal_karnataka": {"rise": 1.25, "overhang": 0.6},
    "north_karnataka": {"rise": 0.95, "overhang": 0.5},
    "contemporary_karnataka": {"rise": 0.75, "overhang": 0.45},
}


def apply_defaults(spec: HouseSpec) -> HouseSpec:
    """Fill an empty spec with a complete, valid house; leave real specs untouched.

    When the user supplied plot dimensions, the fallback plan is scaled to that
    footprint so the generated model matches the requested size instead of a
    fixed 12 x 9 m template.
    """
    if spec.rooms or spec.walls:
        return spec
    data = deepcopy(DEFAULT_SPEC)
    data["architectural_style"] = spec.architectural_style or "coastal_karnataka"
    data["metadata"] = spec.metadata.model_dump()
    if spec.plot:
        sx, sy = spec.plot.width / 12.0, spec.plot.depth / 9.0
        for key in ("walls", "doors", "windows", "rooms"):
            for item in data[key]:
                if "rect" in item:
                    item["rect"] = [round(item["rect"][0] * sx, 3), round(item["rect"][1] * sy, 3),
                                    round(item["rect"][2] * sx, 3), round(item["rect"][3] * sy, 3)]
                if "opening" in item:
                    item["opening"] = [round(item["opening"][0] * sx, 3), round(item["opening"][1] * sy, 3),
                                       round(item["opening"][2] * sx, 3), round(item["opening"][3] * sy, 3)]
                if "polygon" in item:
                    item["polygon"] = [[round(p[0] * sx, 3), round(p[1] * sy, 3)] for p in item["polygon"]]
        data["plot"] = spec.plot.model_dump()
    return HouseSpec.model_validate(data)


def _wall_rect(x1: float, y1: float, x2: float, y2: float, cx: float, cy: float,
               thickness: float) -> list[float]:
    """Return the wall rectangle just outside a room edge (rooms are interior faces)."""
    if abs(x1 - x2) < 1e-6:  # vertical edge: wall west or east of the edge
        x = round(x1 - thickness if x1 < cx else x1, 3)
        return [round(x, 3), round(min(y1, y2), 3), round(x + thickness, 3), round(max(y1, y2), 3)]
    y = round(y1 - thickness if y1 < cy else y1, 3)  # north or south of the edge
    return [round(min(x1, x2), 3), round(y, 3), round(max(x1, x2), 3), round(y + thickness, 3)]


def _room_edges(room: Any) -> list[tuple[list[float], list[float], float, float]]:
    poly = room.polygon
    if len(poly) < 3:
        return []
    cx = (min(p[0] for p in poly) + max(p[0] for p in poly)) / 2
    cy = (min(p[1] for p in poly) + max(p[1] for p in poly)) / 2
    edges = []
    for index, start in enumerate(poly):
        end = poly[(index + 1) % len(poly)]
        if abs(start[0] - end[0]) < 1e-6 or abs(start[1] - end[1]) < 1e-6:
            edges.append((start, end, cx, cy))
    return edges


def _edge_is_shared(edge: tuple[list[float], list[float], float, float],
                    all_edges: list[tuple[list[float], list[float], float, float]]) -> bool:
    start, end, cx, cy = edge
    vertical = abs(start[0] - end[0]) < 1e-6
    value = start[0] if vertical else start[1]
    outward = -1 if value < (cx if vertical else cy) else 1
    lo, hi = ((min(start[1], end[1]), max(start[1], end[1])) if vertical
              else (min(start[0], end[0]), max(start[0], end[0])))
    for other_start, other_end, _, _ in all_edges:
        if (abs(other_start[0] - other_end[0]) < 1e-6) != vertical:
            continue
        if other_start is start:
            continue
        other_value = other_start[0] if vertical else other_start[1]
        gap = (other_value - value) * outward
        other_lo, other_hi = (
            (min(other_start[1], other_end[1]), max(other_start[1], other_end[1])) if vertical
            else (min(other_start[0], other_end[0]), max(other_start[0], other_end[0]))
        )
        if 0 <= gap <= 0.4 and min(hi, other_hi) - max(lo, other_lo) > 0.05:
            return True
    return False


def _merge_walls(rects: list[list[float]]) -> list[list[float]]:
    """Merge collinear overlapping walls so partitions are not doubled."""
    horizontal: list[list[float]] = []
    vertical: list[list[float]] = []
    for rect in rects:
        if rect[2] - rect[0] >= rect[3] - rect[1]:
            horizontal.append(rect)
        else:
            vertical.append(rect)

    def merge(group: list[list[float]], axis: str) -> list[list[float]]:
        result: list[list[float]] = []
        for rect in sorted(group, key=lambda r: (round((r[1] + r[3]) / 2 if axis == "h" else (r[0] + r[2]) / 2, 2), r[0] if axis == "h" else r[1])):
            fixed = (rect[1] + rect[3]) / 2 if axis == "h" else (rect[0] + rect[2]) / 2
            start, end = (rect[0], rect[2]) if axis == "h" else (rect[1], rect[3])
            placed = False
            for item in result:
                item_fixed = (item[1] + item[3]) / 2 if axis == "h" else (item[0] + item[2]) / 2
                if abs(item_fixed - fixed) > 0.15:
                    continue
                item_start, item_end = (item[0], item[2]) if axis == "h" else (item[1], item[3])
                if start <= item_end + 0.03 and end >= item_start - 0.03:
                    if axis == "h":
                        item[0], item[2] = round(min(item[0], rect[0]), 3), round(max(item[2], rect[2]), 3)
                        item[1], item[3] = round(min(item[1], rect[1]), 3), round(max(item[3], rect[3]), 3)
                    else:
                        item[1], item[3] = round(min(item[1], rect[1]), 3), round(max(item[3], rect[3]), 3)
                        item[0], item[2] = round(min(item[0], rect[0]), 3), round(max(item[2], rect[2]), 3)
                    placed = True
                    break
            if not placed:
                result.append(list(rect))
        return result

    return merge(horizontal, "h") + merge(vertical, "v")


def _rect_covers(existing: list[float], derived: list[float]) -> bool:
    """True when an existing wall already represents a derived room edge."""
    if _wall_axis(existing) != _wall_axis(derived):
        return False
    axis = _wall_axis(derived)
    if axis == "h":
        along_existing, along_derived = (existing[0], existing[2]), (derived[0], derived[2])
        thick_existing, thick_derived = (existing[1], existing[3]), (derived[1], derived[3])
    else:
        along_existing, along_derived = (existing[1], existing[3]), (derived[1], derived[3])
        thick_existing, thick_derived = (existing[0], existing[2]), (derived[0], derived[2])
    thickness = max(0.001, thick_derived[1] - thick_derived[0])
    # Adjacent parallel partitions share a face but are not the same wall; only
    # a real overlap of the wall body means the edge is already represented.
    if max(0.0, min(thick_existing[1], thick_derived[1])
           - max(thick_existing[0], thick_derived[0])) < 0.7 * thickness:
        return False
    overlap = max(0.0, min(along_existing[1], along_derived[1])
                  - max(along_existing[0], along_derived[0]))
    return overlap >= 0.75 * max(0.001, along_derived[1] - along_derived[0])


def ensure_walls(spec: HouseSpec) -> HouseSpec:
    """Derive only the walls missing from room polygons.

    A single stray AI wall used to suppress all room-derived partitions, which
    left most rooms open. Each room edge is checked against walls that already
    exist, so a complete spec stays untouched while incomplete specs gain their
    shared partitions and exterior shell.
    """
    if not spec.rooms:
        return spec
    existing = [list(w.rect) for w in spec.walls]
    all_edges = [edge for room in spec.rooms for edge in _room_edges(room)]
    derived: list[list[float]] = []
    for room in spec.rooms:
        for edge in _room_edges(room):
            rect = _wall_rect(*edge[0], *edge[1], edge[2], edge[3],
                              0.12 if _edge_is_shared(edge, all_edges) else 0.23)
            if any(_rect_covers(wall, rect) for wall in existing + derived):
                continue
            derived.append(rect)
    if not derived:
        return spec
    merged = _merge_walls(existing + derived)
    data = spec.model_dump()
    data["walls"] = [{"rect": rect, "thickness": 0.23, "finish": "paint"} for rect in merged]
    return HouseSpec.model_validate(data)


def _point_in_polygon(polygon: list[list[float]], x: float, y: float) -> bool:
    inside = False
    count = len(polygon)
    for index in range(count):
        x1, y1 = polygon[index]
        x2, y2 = polygon[(index + 1) % count]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _wall_axis(rect: list[float]) -> str:
    return "h" if rect[2] - rect[0] >= rect[3] - rect[1] else "v"


def _snap_opening(opening: list[float], walls: list[list[float]]) -> list[float] | None:
    """Place an opening on the wall it was meant to cut, never floating in space."""
    axis = _wall_axis(opening)
    candidates = [wall for wall in walls if _wall_axis(wall) == axis]
    if not candidates:
        return None
    fixed = (opening[1] + opening[3]) / 2 if axis == "h" else (opening[0] + opening[2]) / 2
    start, end = ((opening[0], opening[2]) if axis == "h" else (opening[1], opening[3]))
    width = max(0.7, min(1.8, end - start))

    def distance(wall: list[float]) -> float:
        wall_fixed = (wall[1] + wall[3]) / 2 if axis == "h" else (wall[0] + wall[2]) / 2
        return abs(wall_fixed - fixed)

    wall = min(candidates, key=distance)
    if distance(wall) > 0.6:
        return None
    w_start, w_end = ((wall[0], wall[2]) if axis == "h" else (wall[1], wall[3]))
    if w_end - w_start < width + 0.2:
        return None
    centre = min(max((start + end) / 2, w_start + width / 2 + 0.1), w_end - width / 2 - 0.1)
    if axis == "h":
        return [round(centre - width / 2, 3), wall[1], round(centre + width / 2, 3), wall[3]]
    return [wall[0], round(centre - width / 2, 3), wall[2], round(centre + width / 2, 3)]


def _exterior_walls(walls: list[list[float]]) -> list[list[float]]:
    if not walls:
        return []
    xs = [v for rect in walls for v in (rect[0], rect[2])]
    ys = [v for rect in walls for v in (rect[1], rect[3])]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    result = []
    for rect in walls:
        axis = _wall_axis(rect)
        fixed = (rect[1] + rect[3]) / 2 if axis == "h" else (rect[0] + rect[2]) / 2
        low, high = (min_y, max_y) if axis == "h" else (min_x, max_x)
        if min(abs(fixed - low), abs(fixed - high)) <= 0.3:
            result.append(rect)
    return result


def _separates_rooms(wall: list[float], rooms: list[Any]) -> bool:
    axis = _wall_axis(wall)
    if axis == "h":
        fixed, start, end = (wall[1] + wall[3]) / 2, wall[0], wall[2]
        points = [((start + end) / 2, fixed - 0.25), ((start + end) / 2, fixed + 0.25)]
    else:
        fixed, start, end = (wall[0] + wall[2]) / 2, wall[1], wall[3]
        points = [(fixed - 0.25, (start + end) / 2), (fixed + 0.25, (start + end) / 2)]
    hits = [any(_point_in_polygon(room.polygon, x, y) for room in rooms if not room.outdoor)
            for x, y in points]
    return all(hits)


def derive_openings(spec: HouseSpec) -> HouseSpec:
    """Cut doors and windows into real walls, generating them when the AI omits them."""
    if not spec.walls:
        return spec
    walls = [list(w.rect) for w in spec.walls]
    doors: list[dict[str, Any]] = []
    windows: list[dict[str, Any]] = []
    for door in spec.doors:
        opening = _snap_opening(door.opening, walls)
        if opening:
            doors.append({**door.model_dump(), "opening": opening})
    for window in spec.windows:
        opening = _snap_opening(window.opening, walls)
        if opening:
            windows.append({**window.model_dump(), "opening": opening})

    if not doors:
        exterior = sorted(_exterior_walls(walls), key=lambda r: r[2] - r[0] if _wall_axis(r) == "h" else r[3] - r[1], reverse=True)
        if exterior:
            wall = exterior[0]
            axis = _wall_axis(wall)
            start, end = (wall[0], wall[2]) if axis == "h" else (wall[1], wall[3])
            centre = start + (end - start) * 0.45
            width = min(0.95, (end - start) * 0.4)
            if axis == "h":
                opening = [round(centre - width / 2, 3), wall[1], round(centre + width / 2, 3), wall[3]]
                facing = "north" if abs(wall[1] - min(r[1] for r in exterior)) < 0.1 else "south"
            else:
                opening = [wall[0], round(centre - width / 2, 3), wall[2], round(centre + width / 2, 3)]
                facing = "west" if abs(wall[0] - min(r[0] for r in exterior)) < 0.1 else "east"
            doors.append({"opening": opening, "type": "swing", "opens_to": facing, "hinges": facing})
        for wall in walls:
            if len(doors) >= 14:
                break
            if wall in exterior or not _separates_rooms(wall, spec.rooms):
                continue
            axis = _wall_axis(wall)
            start, end = (wall[0], wall[2]) if axis == "h" else (wall[1], wall[3])
            if end - start < 1.1:
                continue
            centre = (start + end) / 2
            width = min(0.85, (end - start) * 0.5)
            if axis == "h":
                doors.append({"opening": [round(centre - width / 2, 3), wall[1], round(centre + width / 2, 3), wall[3]],
                              "type": "swing", "opens_to": "north", "hinges": "east"})
            else:
                doors.append({"opening": [wall[0], round(centre - width / 2, 3), wall[2], round(centre + width / 2, 3)],
                              "type": "swing", "opens_to": "west", "hinges": "north"})

    if not windows:
        for wall in _exterior_walls(walls):
            axis = _wall_axis(wall)
            start, end = (wall[0], wall[2]) if axis == "h" else (wall[1], wall[3])
            if end - start < 1.8:
                continue
            centre = (start + end) / 2
            width = min(1.25, (end - start) * 0.45)
            if axis == "h":
                opening = [round(centre - width / 2, 3), wall[1], round(centre + width / 2, 3), wall[3]]
            else:
                opening = [wall[0], round(centre - width / 2, 3), wall[2], round(centre + width / 2, 3)]
            too_close = any(abs((d["opening"][0] + d["opening"][2]) / 2 - (opening[0] + opening[2]) / 2) < 1.0
                            and abs((d["opening"][1] + d["opening"][3]) / 2 - (opening[1] + opening[3]) / 2) < 1.0
                            for d in doors)
            if not too_close:
                windows.append({"opening": opening, "sill": 0.9, "height": 1.2})

    if doors == spec.doors and windows == spec.windows:
        return spec
    data = spec.model_dump()
    data["doors"] = doors
    data["windows"] = windows
    return HouseSpec.model_validate(data)


def normalize_walls(spec: HouseSpec) -> HouseSpec:
    """Give zero-thickness AI wall centre lines a real, renderable thickness."""
    if not spec.walls:
        return spec
    walls = []
    for wall in spec.walls:
        x1, y1, x2, y2 = wall.rect
        thickness = wall.thickness or 0.23
        if abs(x2 - x1) < 0.02 and abs(y2 - y1) >= 0.02:  # vertical centre line
            x1, x2 = x1 - thickness / 2, x2 + thickness / 2
        elif abs(y2 - y1) < 0.02 and abs(x2 - x1) >= 0.02:  # horizontal centre line
            y1, y2 = y1 - thickness / 2, y2 + thickness / 2
        elif abs(x2 - x1) < 0.02 and abs(y2 - y1) < 0.02:
            continue  # degenerate point, not a wall
        # Rectangles are stored axis-ordered; reversed AI coordinates break the
        # wall merger and the geometry validator, even though the engine sorts
        # them at render time.
        rect = [round(min(x1, x2), 3), round(min(y1, y2), 3),
                round(max(x1, x2), 3), round(max(y1, y2), 3)]
        walls.append({**wall.model_dump(), "rect": rect})
    data = spec.model_dump()
    data["walls"] = walls
    return HouseSpec.model_validate(data)


def _number(value: Any, default: float | None = None) -> float | None:
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_") or "room"


def _points(value: Any) -> list[list[float]]:
    """Read a list of [x, y] pairs, ignoring malformed entries."""
    result: list[list[float]] = []
    if not isinstance(value, list):
        return result
    for point in value:
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            continue
        try:
            pair = [float(point[0]), float(point[1])]
        except (TypeError, ValueError):
            continue
        if pair not in result:
            result.append(pair)
    return result


def _flat_numbers(value: Any, count: int) -> list[float] | None:
    """Read a flat list of numbers such as a wall rect or door opening."""
    if not isinstance(value, list) or len(value) < count:
        return None
    try:
        return [float(v) for v in value[:count]]
    except (TypeError, ValueError):
        return None


def _vision_room_polygon(room: dict[str, Any]) -> list[list[float]]:
    """Read a room polygon, or derive one from pixel wall segments.

    Every supplied vertex is preserved: L-shaped rooms must not be silently
    reduced to a rectangle. Only genuinely pixel-only wall segments fall back
    to a bounding rectangle.
    """
    polygon = _points(room.get("polygon"))
    if len(polygon) >= 3:
        return polygon

    points: list[list[float]] = []
    for wall in room.get("walls") or []:
        if not isinstance(wall, dict):
            continue
        for key in ("start", "end"):
            points.extend(_points([wall.get(key)]))
    if len(points) >= 3:
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
        if x2 - x1 > 1 and y2 - y1 > 1:
            return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]
    return []


def normalize_vision_spec(raw: dict[str, Any], context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Turn flexible vision output into the shared HouseSpec shape.

    Vision models often return `{"house": {...}}` with rooms described by pixel
    wall segments instead of metre polygons. Pydantic silently ignores the extra
    `house` key, so an unnormalised response looks valid but has no rooms; the
    fallback plan then replaces every uploaded floor plan with the same house.
    """
    if not isinstance(raw, dict):
        raise ValueError("Vision provider did not return a JSON object")

    data = raw
    for _ in range(3):
        nested = data.get("house")
        if isinstance(nested, dict) and not (data.get("rooms") or data.get("walls")):
            data = nested
        else:
            break

    ctx = context or {}
    plot_in = data.get("plot") if isinstance(data.get("plot"), dict) else {}
    ctx_width, ctx_depth = _number(ctx.get("plot_width")), _number(ctx.get("plot_depth"))
    if ctx_width and ctx_depth:
        # A unit suffix with no dimensions must not rescale the model's metres.
        width, depth = ctx_width, ctx_depth
        units = str(ctx.get("plot_units") or plot_in.get("units") or "m").lower()
    else:
        width = _number(plot_in.get("width")) or 12.0
        depth = _number(plot_in.get("depth")) or 9.0
        units = str(plot_in.get("units") or "m").lower()
    if units in ("ft", "feet", "foot"):
        width, depth = width * 0.3048, depth * 0.3048

    rooms_raw = data.get("rooms")
    if not isinstance(rooms_raw, list) or not rooms_raw:
        raise ValueError("Floor plan returned no rooms")
    rooms: list[tuple[dict[str, Any], list[list[float]]]] = []
    for room in rooms_raw:
        if isinstance(room, dict):
            polygon = _vision_room_polygon(room)
            if polygon:
                rooms.append((room, polygon))
    if not rooms:
        raise ValueError("Floor plan returned no readable room shapes")

    points = [point for _, polygon in rooms for point in polygon]
    min_x, max_x = min(p[0] for p in points), max(p[0] for p in points)
    min_y, max_y = min(p[1] for p in points), max(p[1] for p in points)
    span_x, span_y = (max_x - min_x) or 1.0, (max_y - min_y) or 1.0
    pixel_like = max_x > 100 or max_y > 100 or span_x > width * 1.6 or span_y > depth * 1.6
    if pixel_like:
        # One uniform factor preserves the drawing's proportions; centre the
        # result in the plot instead of stretching each axis independently.
        scale = min(width / span_x, depth / span_y)
        offset_x = (width - span_x * scale) / 2 - min_x * scale
        offset_y = (depth - span_y * scale) / 2 - min_y * scale
    else:
        scale, offset_x, offset_y = 1.0, 0.0, 0.0
        if max_x > width * 1.05 or max_y > depth * 1.05:
            scale = min(width / max_x, depth / max_y)

    def transform_point(point: list[float]) -> list[float]:
        return [round(point[0] * scale + offset_x, 3), round(point[1] * scale + offset_y, 3)]

    def transform_rect(value: Any) -> list[float] | None:
        rect = _flat_numbers(value, 4)
        if rect is None:
            return None
        a, b = transform_point(rect[:2]), transform_point(rect[2:4])
        return [a[0], a[1], b[0], b[1]]

    normalised_rooms = []
    for index, (room, polygon) in enumerate(rooms):
        name = str(room.get("name") or room.get("type") or f"Room {index + 1}").strip()
        lowered = name.lower()
        outdoor = bool(room.get("outdoor")) or any(
            word in lowered for word in ("verandah", "veranda", "courtyard", "terrace", "balcony", "porch", "garden")
        )
        floor = "concrete" if outdoor else (
            "tile" if any(word in lowered for word in ("kitchen", "bath", "toilet", "utility", "wash")) else "wood"
        )
        normalised_rooms.append({
            "id": f"{_slug(str(room.get('id') or name))}_{index + 1}",
            "name": name,
            "polygon": [transform_point(point) for point in polygon],
            "floor": floor,
            "level": int(room.get("level") or 0),
            "outdoor": outdoor,
        })

    metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    unresolved = list(metadata.get("unresolved_dimensions") or ["dimensions estimated from the uploaded plan"])
    result: dict[str, Any] = {
        "plot": {"width": round(width, 3), "depth": round(depth, 3), "units": "m"},
        "rooms": normalised_rooms,
        "metadata": {
            "source": "plan",
            "confidence": _number(metadata.get("confidence"), 0.7),
            "unresolved_dimensions": unresolved,
        },
        "architectural_style": data.get("architectural_style") or ctx.get("architectural_style") or "generic",
    }

    # Keep any geometry the vision model did return; dropping it produced blank
    # walls and no door/window openings in the rendered house.
    walls: list[dict[str, Any]] = []
    for wall in data.get("walls") or []:
        if not isinstance(wall, dict):
            continue
        rect = transform_rect(wall.get("rect"))
        if rect is None:
            start, end = _flat_numbers(wall.get("start"), 2), _flat_numbers(wall.get("end"), 2)
            if start and end:
                rect = transform_rect(start + end)
        if rect:
            walls.append({"rect": rect, "thickness": wall.get("thickness") or 0.23})
    if walls:
        result["walls"] = walls
    for key in ("doors", "windows"):
        features: list[dict[str, Any]] = []
        for item in data.get(key) or []:
            if not isinstance(item, dict):
                continue
            opening = transform_rect(item.get("opening"))
            if opening:
                features.append({**item, "opening": opening})
        if features:
            result[key] = features

    if isinstance(data.get("roof"), dict):
        result["roof"] = data["roof"]
    if isinstance(data.get("materials"), dict):
        result["materials"] = data["materials"]
    return result


def prepare_spec(raw: dict[str, Any]) -> HouseSpec:
    """Validate and normalise raw AI output into a render-ready HouseSpec."""
    spec = normalize_walls(to_metres(HouseSpec.model_validate(raw)))
    spec = apply_defaults(spec)
    spec = ensure_walls(spec)
    return derive_openings(spec)


def _poly_bounds(poly: list[list[float]]) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def architecture_for(spec: HouseSpec) -> dict[str, Any]:
    """Derive dimensioned architectural details from the actual room polygons."""
    if not spec.rooms:
        return {}
    indoors = [r for r in spec.rooms if not r.outdoor] or spec.rooms
    bounds = [_poly_bounds(r.polygon) for r in indoors]
    min_x, min_y = min(b[0] for b in bounds), min(b[1] for b in bounds)
    max_x, max_y = max(b[2] for b in bounds), max(b[3] for b in bounds)
    width, depth, cx, cy = max_x - min_x, max_y - min_y, (min_x + max_x) / 2, (min_y + max_y) / 2
    ceiling = spec.floors[0].height if spec.floors else 2.6
    roof_style = ROOF_BY_STYLE.get(spec.architectural_style, ROOF_BY_STYLE["coastal_karnataka"])

    beams = []
    for r in indoors:
        if len(r.polygon) != 4:
            continue
        x0, y0, x1, y1 = _poly_bounds(r.polygon)
        bw, bd = x1 - x0, y1 - y0
        if bw < 1.2 or bd < 1.2:
            continue
        beams.append({
            "x": round((x0 + x1) / 2, 3), "y": round((y0 + y1) / 2, 3),
            "width": round(bw - 0.35, 3), "depth": round(bd - 0.35, 3),
            "count": max(3, min(8, int(bd / 0.85))),
        })

    verandahs, courtyards, pillars = [], [], []
    for r in spec.rooms:
        if not r.outdoor or len(r.polygon) != 4:
            continue
        x0, y0, x1, y1 = _poly_bounds(r.polygon)
        name = r.name.lower()
        if "verandah" in name or "porch" in name:
            facing = "north" if (y0 + y1) / 2 < min_y + depth * 0.4 else "south"
            verandahs.append({
                "x": round((x0 + x1) / 2, 3), "y": round((y0 + y1) / 2, 3),
                "facing": facing, "width": round(x1 - x0, 3), "depth": round(y1 - y0, 3),
                "platform": 0.16, "pillarCount": 4, "postHeight": round(ceiling - 0.3, 3),
                "roofRise": 0.38,
            })
            pillars.extend([
                {"x": round(x0 + 0.2, 3), "y": round(y1 - 0.12, 3), "height": ceiling, "width": 0.26, "carved": True},
                {"x": round(x1 - 0.2, 3), "y": round(y1 - 0.12, 3), "height": ceiling, "width": 0.26, "carved": True},
            ])
        elif "courtyard" in name or "patio" in name:
            courtyards.append({
                "x": round((x0 + x1) / 2, 3), "y": round((y0 + y1) / 2, 3),
                "width": round(x1 - x0, 3), "depth": round(y1 - y0, 3),
                "parapet": 0.42, "well": True,
            })

    return {
        "autoFurnish": True,
        "sun": [-0.65, 0.75],
        "walk": {"start": [round(cx - width * 0.28, 3), round(min_y - 0.8, 3)],
                 "lookAt": [round(cx - width * 0.28, 3), round(min_y + depth * 0.35, 3)]},
        "roof": {"width": round(width, 3), "depth": round(depth, 3),
                 "x": round(cx, 3), "y": round(cy, 3),
                 "baseHeight": ceiling, **roof_style},
        "verandahs": verandahs,
        "courtyards": courtyards,
        "ceilingBeams": beams,
        "pillars": pillars,
        "architecturalFeatures": {"cornices": "#eee8da"},
    }
