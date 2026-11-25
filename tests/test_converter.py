"""Generated house.js must contain real geometry, not an empty model."""

from backend.geometry.converter import spec_to_house_js
from backend.geometry.defaults import apply_defaults
from backend.geometry.validator import validate_spec
from backend.validation.schemas import HouseSpec


def test_sparse_spec_becomes_a_complete_house():
    spec = apply_defaults(HouseSpec.model_validate({"architectural_style": "malnad"}))
    assert validate_spec(spec) == []
    assert len(spec.rooms) >= 5
    assert len(spec.walls) >= 4

    source = spec_to_house_js(spec)
    for field in ("roof:", "verandahs:", "courtyards:", "ceilingBeams:", "pillars:", "autoFurnish: true"):
        assert field in source, f"generated house.js is missing {field}"
    assert "Malnad House" in source
    assert "walls: []," not in source
    assert "rooms: []," not in source


def test_non_touching_walls_are_not_reported_as_overlapping():
    spec = HouseSpec.model_validate({
        "walls": [{"rect": [0, 8.77, 12, 9]}, {"rect": [0, 0.23, 0.23, 8.77]}],
    })
    assert validate_spec(spec) == []


def test_rooms_sharing_an_edge_are_not_reported_as_overlapping():
    spec = HouseSpec.model_validate({
        "rooms": [
            {"id": "living", "name": "Living", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]},
            {"id": "kitchen", "name": "Kitchen", "polygon": [[4, 0], [8, 0], [8, 4], [4, 4]]},
        ],
    })
    assert validate_spec(spec) == []


def test_perpendicular_wall_t_junction_is_not_reported_as_overlapping():
    spec = HouseSpec.model_validate({
        "walls": [{"rect": [10, 0, 10.12, 6]}, {"rect": [8, 5.88, 16, 6]}],
    })
    assert validate_spec(spec) == []
