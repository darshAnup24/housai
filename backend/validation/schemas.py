"""Pydantic schemas for house specifications.

Intermediate validated representation between AI output and the BigBangPlanner house.js format.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator


class Plot(BaseModel):
    width: float = Field(gt=0, description="Plot width in metres")
    depth: float = Field(gt=0, description="Plot depth in metres")
    units: str = Field(default="m")


class Floor(BaseModel):
    height: float = Field(gt=0, description="Floor-to-ceiling height in metres")
    rooms: list["Room"] = Field(default_factory=list)


class Room(BaseModel):
    id: str
    name: str
    polygon: list[list[float]] = Field(..., min_length=3, description="Interior vertices wall face to wall face")
    floor: str = Field(default="wood", pattern=r"^(wood|tile|carpet|concrete|terrazzo)$")
    floor_color: str | None = None
    text: str | None = None
    level: float = Field(default=0)
    outdoor: bool = Field(default=False)


class Wall(BaseModel):
    rect: list[float] = Field(..., min_length=4, max_length=4, description="[x1, y1, x2, y2] face to face")
    thickness: float = Field(default=0.25, gt=0)
    finish: str = Field(default="paint", pattern=r"^(paint|brick|tile)$")
    height: float | None = None


class Door(BaseModel):
    opening: list[float] = Field(..., min_length=4, max_length=4)
    type: str = Field(default="swing", pattern=r"^(swing|sliding|opening)$")
    opens_to: str | None = Field(default=None, pattern=r"^(north|south|east|west)$")
    hinges: str | None = Field(default=None, pattern=r"^(north|south|east|west)$")
    height: float | None = None


class Window(BaseModel):
    opening: list[float] = Field(..., min_length=4, max_length=4)
    sill: float = Field(default=0.9, ge=0)
    height: float = Field(default=1.25, gt=0)


class Roof(BaseModel):
    style: str = Field(default="flat")
    material: str = Field(default="tile")
    overhang: float = Field(default=0.45, ge=0)


class Materials(BaseModel):
    walls: str = Field(default="paint")
    floors: str = Field(default="wood")
    roof: str = Field(default="tile")
    pillars: str | None = None


class FurnitureItem(BaseModel):
    type: str
    x: float
    y: float
    facing: str | None = "south"
    width: float | None = None
    depth: float | None = None
    height: float | None = None
    elevation: float | None = None
    color: str | None = None
    finish: str | None = None


class Metadata(BaseModel):
    source: str = Field(default="text", pattern=r"^(text|plan)$")
    confidence: float = Field(default=1.0, ge=0, le=1)
    unresolved_dimensions: list[str] = Field(default_factory=list)
    needs_review: bool = False
    vision_evidence: dict[str, Any] | None = None


class HouseSpec(BaseModel):
    plot: Plot | None = None
    building: dict | None = None
    floors: list[Floor] = Field(default_factory=list)
    rooms: list[Room] = Field(default_factory=list)
    walls: list[Wall] = Field(default_factory=list)
    doors: list[Door] = Field(default_factory=list)
    windows: list[Window] = Field(default_factory=list)
    roof: Roof = Field(default_factory=Roof)
    materials: Materials = Field(default_factory=Materials)
    furniture: list[FurnitureItem] = Field(default_factory=list)
    architectural_style: str = Field(default="generic")
    metadata: Metadata = Field(default_factory=Metadata)

    @model_validator(mode="before")
    @classmethod
    def _ensure_rooms_from_floors(cls, data):
        # AI output sometimes nests rooms under floors instead of providing them
        # directly. Flatten them into `rooms` while keeping the floors intact so
        # the converter can still read the ceiling height from floors[0].
        if not isinstance(data, dict) or data.get("rooms"):
            return data
        rooms = []
        for level, floor in enumerate(data.get("floors") or []):
            if not isinstance(floor, dict):
                continue
            for room in floor.get("rooms") or []:
                if isinstance(room, dict):
                    room = dict(room)
                    room.setdefault("level", level)
                    rooms.append(room)
        return {**data, "rooms": rooms} if rooms else data
