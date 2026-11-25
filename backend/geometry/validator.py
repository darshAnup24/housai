"""Geometry validation for house specs."""

from __future__ import annotations

from typing import Any

from backend.validation.schemas import HouseSpec


class ValidationError(Exception):
    pass


def _polygon_area(poly: list[list[float]]) -> float:
    return abs(
        sum(
            poly[i][0] * poly[(i + 1) % len(poly)][1]
            - poly[(i + 1) % len(poly)][0] * poly[i][1]
            for i in range(len(poly))
        )
        / 2
    )


def _rects_overlap(a: list[float], b: list[float], eps: float = 1e-4) -> bool:
    return not (
        a[2] <= b[0] + eps
        or b[2] <= a[0] + eps
        or a[3] <= b[1] + eps
        or b[3] <= a[1] + eps
    )


def _wall_axis(rect: list[float]) -> str:
    """Classify a wall rectangle by its dominant direction."""
    return "h" if abs(rect[2] - rect[0]) >= abs(rect[3] - rect[1]) else "v"


def _point_in_rect(px: float, py: float, rect: list[float], eps: float = 1e-4) -> bool:
    return rect[0] - eps <= px <= rect[2] + eps and rect[1] - eps <= py <= rect[3] + eps


def validate_spec(spec: HouseSpec) -> list[str]:
    """Validate a HouseSpec. Returns a list of human-readable problem messages (empty = valid)."""

    problems: list[str] = []

    # Building footprint boundary
    footprint: list[list[float]] | None = None
    if spec.building and isinstance(spec.building.get("footprint"), list):
        footprint = spec.building["footprint"]

    # Room overlap checks
    room_polys = [(r.id, r.polygon) for r in spec.rooms]
    for i in range(len(room_polys)):
        for j in range(i + 1, len(room_polys)):
            id_a, poly_a = room_polys[i]
            id_b, poly_b = room_polys[j]
            # Simple bbox overlap as proxy; detailed polygon overlap would need a clipping lib
            if _bboxes_overlap(poly_a, poly_b):
                problems.append(
                    f"Rooms '{id_a}' and '{id_b}' may overlap (bounding boxes intersect)."
                )

    # Walls must not overlap each other unintentionally. Perpendicular walls
    # meeting at a T-junction are normal, so only compare parallel walls.
    wall_rects = [w.rect for w in spec.walls]
    for i in range(len(wall_rects)):
        for j in range(i + 1, len(wall_rects)):
            if _wall_axis(wall_rects[i]) != _wall_axis(wall_rects[j]):
                continue
            if _rects_overlap(wall_rects[i], wall_rects[j]):
                problems.append(
                    f"Walls {wall_rects[i]} and {wall_rects[j]} overlap. "
                    "Overlapping walls are allowed only at corners; verify intent."
                )

    # Doors/windows must sit on a wall
    for d in spec.doors:
        if not any(_opening_on_wall(d.opening, wr) for wr in wall_rects):
            problems.append(
                f"Door opening {d.opening} does not lie on any wall."
            )
    for w in spec.windows:
        if not any(_opening_on_wall(w.opening, wr) for wr in wall_rects):
            problems.append(
                f"Window opening {w.opening} does not lie on any wall."
            )

    # Rooms within building footprint
    if footprint:
        for r in spec.rooms:
            if not _polygon_in_polygon(r.polygon, footprint):
                problems.append(
                    f"Room '{r.id}' extends outside the building footprint."
                )

    return problems


def _bboxes_overlap(poly_a: list[list[float]], poly_b: list[list[float]], eps: float = 1e-4) -> bool:
    axs = [p[0] for p in poly_a]
    ays = [p[1] for p in poly_a]
    bxs = [p[0] for p in poly_b]
    bys = [p[1] for p in poly_b]
    # Rooms that share a wall/edge are valid. Only flag a positive-area overlap.
    return not (
        max(axs) <= min(bxs) + eps
        or max(bxs) <= min(axs) + eps
        or max(ays) <= min(bys) + eps
        or max(bys) <= min(ays) + eps
    )


def _opening_on_wall(opening: list[float], wall_rect: list[float], eps: float = 1e-4) -> bool:
    """An opening is on a wall if it overlaps the wall rect and covers its thickness."""
    o = opening
    w = wall_rect
    along_x = w[2] - w[0] >= w[3] - w[1]
    if along_x:
        # horizontal wall: opening should span the wall's thickness in y
        return (
            o[0] >= w[0] - eps
            and o[2] <= w[2] + eps
            and o[1] <= w[1] + eps
            and o[3] >= w[3] - eps
        )
    else:
        return (
            o[1] >= w[1] - eps
            and o[3] <= w[3] + eps
            and o[0] <= w[0] + eps
            and o[2] >= w[2] - eps
        )


def _polygon_in_polygon(inner: list[list[float]], outer: list[list[float]]) -> bool:
    """Check all inner vertices are inside or on the edge of the outer polygon."""
    eps = 1e-4

    def on_edge(px, py, xi, yi, xj, yj) -> bool:
        if not (min(xi, xj) - eps <= px <= max(xi, xj) + eps
                and min(yi, yj) - eps <= py <= max(yi, yj) + eps):
            return False
        scale = max(1.0, abs(xj - xi), abs(yj - yi))
        return abs((xj - xi) * (py - yi) - (yj - yi) * (px - xi)) <= eps * scale

    def point_in(px, py):
        inside = False
        n = len(outer)
        for i in range(n):
            xi, yi = outer[i]
            xj, yj = outer[(i + 1) % n]
            if on_edge(px, py, xi, yi, xj, yj):
                return True
            if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi) + xi):
                inside = not inside
        return inside

    return all(point_in(p[0], p[1]) for p in inner)
