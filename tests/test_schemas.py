"""Basic automated tests for VIZU schemas and geometry validation."""

from backend.validation.schemas import HouseSpec, Room, Wall, Door, Window
from backend.geometry.validator import validate_spec


def test_valid_spec_passes():
    spec = HouseSpec(
        rooms=[
            Room(id="living", name="Living room", polygon=[[0.25, 0.25], [4, 0.25], [4, 4], [0.25, 4]], floor="wood"),
            Room(id="bed", name="Bedroom", polygon=[[4.3, 0.25], [8, 0.25], [8, 4], [4.3, 4]], floor="wood"),
        ],
        walls=[
            Wall(rect=[0, 0, 8, 0.25]),
            Wall(rect=[4.15, 0.25, 4.3, 4]),
        ],
    )
    problems = validate_spec(spec)
    assert problems == [], problems


def test_room_outside_footprint_flagged():
    spec = HouseSpec(
        building={"footprint": [[0, 0], [6, 0], [6, 6], [0, 6]]},
        rooms=[
            Room(id="out", name="Outside", polygon=[[7, 7], [9, 7], [9, 9], [7, 9]], floor="wood"),
        ],
    )
    problems = validate_spec(spec)
    assert any("footprint" in p.lower() for p in problems), problems


def test_rooms_flattened_from_floors_without_losing_floor_height():
    spec = HouseSpec(
        floors=[
            {
                "height": 3.1,
                "rooms": [
                    {"id": "living", "name": "Living", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]}
                ],
            }
        ]
    )
    assert spec.floors[0].height == 3.1
    assert len(spec.rooms) == 1
    assert spec.rooms[0].level == 0


def test_door_on_wall_required():
    spec = HouseSpec(
        rooms=[Room(id="r", name="Room", polygon=[[0.25, 0.25], [4, 0.25], [4, 4], [0.25, 4]], floor="wood")],
        walls=[Wall(rect=[0, 0, 8, 0.25])],
        doors=[Door(opening=[20, 0, 21, 0.25], type="swing")],
    )
    problems = validate_spec(spec)
    assert any("door" in p.lower() for p in problems), problems
