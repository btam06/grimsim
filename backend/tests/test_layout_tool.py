import json

import pytest

from app.services.layouts import Footprint, LayoutError, LayoutFile, MapFrame, Part, Terrain
from app.services.layouts.builder import to_board

# The layout-making tool for import scripts (app/services/layouts/).

KIT = {
    "area_shapes": [
        {"name": "Medium ruin", "count": 2, "width": 6, "height": 4},
        {"name": "Triangle", "count": 1, "points": [[0, 0], [6, 0], [0, 4]]},
    ],
    "feature_shapes": [
        {"name": "Wall", "kind": "ruin_wall", "count": 2,
         "parts": [{"x": 0, "y": 0, "width": 4, "height": 0.5}]},
    ],
    "deployments": [
        {"name": "Strips", "attacker_zone": [[0, 32], [60, 32], [60, 44], [0, 44]],
         "defender_zone": [[0, 0], [60, 0], [60, 12], [0, 12]]},
    ],
    "layouts": [],
}


@pytest.fixture
def store(tmp_path):
    path = tmp_path / "terrain_layouts.json"
    path.write_text(json.dumps(KIT))
    return LayoutFile(path)


def _layout(store, name="Test A", attacker="Take and Hold", defender="Purge the Foe", **kw):
    b = store.builder(name, attacker, defender, deployment="Strips")
    home = b.footprint("Medium ruin", 10, 10)
    away = b.footprint("Medium ruin", 50, 34, rotation=kw.get("rotation", 0))
    b.terrain("Wall", -2, -1.5, on=home)
    b.objective("attacker_home", home)
    b.objective("defender_home", away)
    return b


# --- MapFrame ---


def test_portrait_map_corners_are_board_corners():
    frame = MapFrame(100, 50, 100 + 44 * 30, 50 + 60 * 30)
    assert frame.board(100, 50) == (0, 44)  # the map's top left: the board's bottom left
    assert frame.board(100 + 44 * 30, 50) == pytest.approx((0, 0))
    assert frame.board(100 + 44 * 30, 50 + 60 * 30) == pytest.approx((60, 0))
    assert frame.pixel(*frame.board(400, 700)) == pytest.approx((400, 700))


def test_each_axis_has_its_own_scale():
    frame = MapFrame(0, 0, 440, 660)  # 10 px/in across, 11 down
    assert frame.pixels_per_inch == (10, 11)
    assert frame.board(220, 330) == pytest.approx((30, 22))


def test_portrait_map_rotations_turn_a_quarter_anticlockwise():
    frame = MapFrame(0, 0, 44, 60)
    assert frame.rotation(0) == -90  # across the map is up the board
    assert frame.rotation(90) == 0  # down the map is along the board
    assert frame.rotation(-90) == 180
    assert MapFrame(0, 0, 60, 44, portrait=False).rotation(30) == 30


# --- LayoutBuilder ---


def test_build_makes_a_data_file_entry(store):
    entry = _layout(store).build()
    assert entry["areas"][1] == {"shape": "Medium ruin", "x": 50, "y": 34, "rotation": 0}
    assert entry["features"] == [{"shape": "Wall", "x": 8, "y": 8.5, "rotation": 0}]
    # Objectives on footprints, markers in their middles by default.
    assert entry["objectives"][0] == {"kind": "attacker_home", "x": 10, "y": 10, "areas": [0]}


def test_terrain_on_a_turned_and_mirrored_footprint():
    from app.services.layouts import Placed

    turned = Placed("Medium ruin", 10, 10, rotation=90)
    assert to_board(turned, 2, 0, 0) == pytest.approx((10, 12, 90, False))
    flipped = Placed("Medium ruin", 10, 10, rotation=0, mirrored=True)
    x, y, rotation, mirrored = to_board(flipped, 2, 1, 30)
    assert (x, y, rotation, mirrored) == pytest.approx((8, 11, -30, True))


@pytest.mark.parametrize(
    "change,problem",
    [
        (lambda b: b.footprint("Triangle", 30, 22) and b.footprint("Triangle", 40, 22), "kit has 1"),
        (lambda b: b.footprint("Triangle", 58, 22), "off the board"),
        (lambda b: b.footprint("Triangle", 9, 9), "overlap"),
        (lambda b: b.terrain("Wall", 30, 20), "isn't on a footprint"),
    ],
)
def test_check_finds_problems(store, change, problem):
    b = _layout(store)
    change(b)
    assert any(problem in p for p in b.check())
    with pytest.raises(LayoutError, match=problem):
        b.build()


def test_unknown_shapes_and_dispositions(store):
    b = store.builder("X", "Take and Hold", "Nope", deployment="Nowhere")
    with pytest.raises(KeyError):
        b.footprint("Large ruin", 10, 10)
    problems = b.check()
    assert any("unknown defender disposition" in p for p in problems)
    assert any("unknown deployment" in p for p in problems)


def test_each_side_needs_a_home(store):
    b = store.builder("X", "Take and Hold", "Take and Hold", deployment="Strips")
    b.objective("centre", b.footprint("Medium ruin", 30, 22))
    assert {"no attacker_home objective", "no defender_home objective"} <= set(b.check())


def test_footprints_may_touch(store):
    b = _layout(store)
    b.footprint("Triangle", 13, 8)  # its corner on the medium ruin's edge
    assert b.check() == []


# --- LayoutFile ---


def test_put_replace_and_save(store):
    store.put(_layout(store, "Test A").build())
    store.put(_layout(store, "Test B").build())
    store.put(_layout(store, "Test A", rotation=90).build())  # replaces it
    assert [l["name"] for l in store.data["layouts"]] == ["Test A", "Test B"]
    assert store.layout("Test A")["areas"][1]["rotation"] == 90
    store.save()
    assert [l["name"] for l in LayoutFile(store.path).data["layouts"]] == ["Test A", "Test B"]


def test_replace_matchup_either_way_round(store):
    store.put(_layout(store, "Old 1").build())
    store.put(_layout(store, "Old 2", attacker="Purge the Foe", defender="Take and Hold").build())
    store.put(_layout(store, "Other", attacker="Disruption", defender="Disruption").build())
    store.replace_matchup("Take and Hold", "Purge the Foe", [_layout(store, "New A").build()])
    assert sorted(l["name"] for l in store.data["layouts"]) == ["New A", "Other"]
    with pytest.raises(ValueError, match="isn't for"):
        store.replace_matchup("Disruption", "Disruption", [_layout(store, "Wrong").build()])


def test_put_checks_a_hand_made_layout(store):
    entry = _layout(store).build()
    entry["features"].append({"shape": "Wall", "x": 30, "y": 20, "rotation": 0})
    entry["features"].append({"shape": "Wall", "x": 9, "y": 9, "rotation": 0})
    with pytest.raises(LayoutError):
        store.put(entry)


def test_kit_pieces_are_added_and_replaced(store):
    store.put_footprint(Footprint("Small ruin", 4, width=6, height=2))
    store.put_terrain(Terrain("Wall", "ruin_wall", 3, [Part(0, 0, 4, 0.5)]))
    kit = store.kit
    assert kit.footprint("Small ruin").count == 4 and kit.piece("Wall").count == 3
    with pytest.raises(ValueError, match="convex"):
        store.put_footprint(Footprint("Bad", 1, points=[(0, 0), (4, 0), (1, 1), (0, 4)]))


def test_a_placed_piece_cant_leave_the_kit(store):
    store.put(_layout(store).build())
    with pytest.raises(ValueError, match="still placed"):
        store.remove_terrain("Wall")
