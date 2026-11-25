"""Canonicalise all house geometry to metres.

AI providers sometimes echo the user's feet into room polygons while the engine
reads every coordinate as metres. Converting the whole spec once, at the
boundary, keeps plots, rooms, walls and openings in the same unit system.
"""

from __future__ import annotations

from typing import Any

from backend.validation.schemas import HouseSpec

FT_TO_M = 0.3048
_FEET_LABELS = {"ft", "feet", "foot", "fts"}


def _scale_point(point: list[Any], factor: float) -> list[float]:
    return [round(float(value) * factor, 4) for value in point[:2]]


def _scale_rect(rect: list[Any], factor: float) -> list[float]:
    return [round(float(value) * factor, 4) for value in rect[:4]]


def spec_units(spec: HouseSpec) -> str:
    """Return the unit label attached to the spec, if any."""
    if spec.plot and spec.plot.units:
        return str(spec.plot.units).lower()
    building = spec.building or {}
    return str(building.get("units") or "").lower()


def to_metres(spec: HouseSpec) -> HouseSpec:
    """Convert a feet-based spec (coordinates included) to metres, once.

    Specs already in metres are returned unchanged. `plot.units` is set to "m"
    afterwards so repeated preparation cannot convert twice.
    """
    units = spec_units(spec)
    if units not in _FEET_LABELS:
        return spec

    data = spec.model_dump()
    factor = FT_TO_M

    if data.get("plot"):
        data["plot"]["width"] = round(data["plot"]["width"] * factor, 4)
        data["plot"]["depth"] = round(data["plot"]["depth"] * factor, 4)
        data["plot"]["units"] = "m"
    if isinstance(data.get("building"), dict):
        data["building"]["units"] = "m"
        footprint = data["building"].get("footprint")
        if isinstance(footprint, list):
            data["building"]["footprint"] = [_scale_point(p, factor) for p in footprint if isinstance(p, (list, tuple))]
        architecture = data["building"].get("architecture")
        if isinstance(architecture, dict):
            data["building"]["architecture"] = _scale_architecture(architecture, factor)

    for floor in data.get("floors") or []:
        if isinstance(floor, dict) and floor.get("height") is not None:
            floor["height"] = round(floor["height"] * factor, 4)
        for room in floor.get("rooms") or []:
            if isinstance(room, dict) and isinstance(room.get("polygon"), list):
                room["polygon"] = [_scale_point(p, factor) for p in room["polygon"]]

    for room in data.get("rooms") or []:
        if isinstance(room.get("polygon"), list):
            room["polygon"] = [_scale_point(p, factor) for p in room["polygon"]]

    for wall in data.get("walls") or []:
        if isinstance(wall.get("rect"), list):
            wall["rect"] = _scale_rect(wall["rect"], factor)
        if wall.get("height") is not None:
            wall["height"] = round(wall["height"] * factor, 4)

    for key in ("doors", "windows"):
        for item in data.get(key) or []:
            if isinstance(item.get("opening"), list):
                item["opening"] = _scale_rect(item["opening"], factor)
            for size_key in ("height", "sill"):
                if item.get(size_key) is not None:
                    item[size_key] = round(item[size_key] * factor, 4)

    for item in data.get("furniture") or []:
        for key in ("x", "y", "width", "depth", "height", "elevation"):
            if item.get(key) is not None:
                item[key] = round(item[key] * factor, 4)

    roof = data.get("roof")
    if isinstance(roof, dict) and roof.get("overhang") is not None:
        roof["overhang"] = round(roof["overhang"] * factor, 4)

    notes = list((data.get("metadata") or {}).get("unresolved_dimensions") or [])
    note = "converted feet to metres"
    if note not in notes:
        notes.append(note)
        data.setdefault("metadata", {})["unresolved_dimensions"] = notes
    return HouseSpec.model_validate(data)


def _scale_architecture(architecture: dict[str, Any], factor: float) -> dict[str, Any]:
    """Scale dimension-bearing architecture fields when a provider supplies them."""
    scaled: dict[str, Any] = {}
    for key, value in architecture.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            scaled[key] = round(value * factor, 4)
        elif isinstance(value, dict):
            scaled[key] = _scale_architecture(value, factor)
        elif isinstance(value, list) and all(isinstance(item, dict) for item in value):
            scaled[key] = [_scale_architecture(item, factor) for item in value]
        else:
            scaled[key] = value
    return scaled
