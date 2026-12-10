from httpx import AsyncClient

from app.routers.games import _load_game
from app.services.in_game import deployment, shooting
from tests.test_deployment import R32, _unit_named
from tests.test_movement import _battle
from tests.test_shooting import _place, _shoot, _targets, _to_shooting

# The Core Rules' shooting: engaged targets (17.03), close-quarters shooting
# (10.06) and indirect shooting (10.07). Games on the test layout, the
# defender (seat 2) shooting first; each gun is 1 attack that hits on a 2+.

PISTOL = ("Pistol", "pistol")
INDIRECT = ("Indirect Fire", None)
BLAST = ("Blast", "blast")


async def _game(
    client, session, tmp_path, d_kwargs=None, a_kwargs=None, e_kwargs=None, f_kwargs=None
):
    units = {
        1: [("A", 1, {"weapon_range": 24, **(a_kwargs or {})}),
            ("E", 1, {"weapon_range": 24, **(e_kwargs or {})})],
        2: [("D", 1, {"weapon_range": 24, **(d_kwargs or {})}), ("F", 1, {"weapon_range": 24, **(f_kwargs or {})})],
    }
    spots = {"A": (20, 38), "E": (40, 38), "D": (20, 4), "F": (40, 4)}
    game, deployment_ = await _battle(client, session, tmp_path, units=units, spots=spots)
    await _to_shooting(client, game["id"])
    return game["id"], {u["name"]: u for u in deployment_["units"]}


def _target(targets, unit):
    return next(t for t in targets if t["unit_id"] == unit["unit_id"])


async def test_engaged_units_cant_be_shot_unless_monsters_or_vehicles(
    client: AsyncClient, session, tmp_path
):
    game_id, u = await _game(client, session, tmp_path, e_kwargs={"keywords": ("VEHICLE",)})
    # A engaged with F; E (a VEHICLE) engaged with F too, away from D.
    await _place(session, u["A"], [(40 - 2 * R32 - 1, 4)])
    await _place(session, u["E"], [(40 + 2 * R32 + 1, 4)])
    targets = await _targets(client, game_id, u["D"])
    assert not any(w["in_range"] for w in _target(targets, u["A"])["weapons"])
    assert any(w["in_range"] for w in _target(targets, u["E"])["weapons"])


async def test_close_quarters_shooting_with_a_pistol(client: AsyncClient, session, tmp_path):
    game_id, u = await _game(client, session, tmp_path, d_kwargs={"gun_abilities": (PISTOL,)})
    # D engaged with A: it can shoot A with its pistol - but not E, away.
    await _place(session, u["A"], [(20, 4 + 2 * R32 + 1)])
    targets = await _targets(client, game_id, u["D"])
    assert any(w["in_range"] for w in _target(targets, u["A"])["weapons"])
    assert not any(w["in_range"] for w in _target(targets, u["E"])["weapons"])
    response = await _shoot(client, game_id, u["D"], u["A"])
    assert response.status_code == 200, response.text


async def test_indirect_fire_at_an_unseen_target(client: AsyncClient, session, tmp_path):
    # The test layout's ruin wall is an L at (7, 8): x 7-11 along y 8-8.5. D
    # below it, A right behind it - out of sight.
    game_id, u = await _game(client, session, tmp_path, d_kwargs={"gun_abilities": (INDIRECT,)})
    await _place(session, u["D"], [(9, 4)])
    await _place(session, u["A"], [(9, 9.4)])
    await _place(session, u["E"], [(40, 30)])
    game = await _load_game(session, game_id)
    d_, a_ = (deployment.find_unit(game, u[n]["unit_id"]) for n in "DA")
    reach = shooting.reach(game, d_, a_)
    assert not reach.visible and reach.indirect
    target = _target(await _targets(client, game_id, u["D"]), u["A"])
    assert target["indirect"] and not target["visible"]
    response = await _shoot(client, game_id, u["D"], u["A"])
    assert response.status_code == 200, response.text


async def test_hidden_infantry_are_only_seen_within_15(client: AsyncClient, session, tmp_path):
    # The test layout's Medium ruin area (x 7-13, y 8-12) has a ruin wall in
    # it. A (INFANTRY) in it, below the wall; D shooting from 20" away, then
    # from within 15".
    game_id, u = await _game(client, session, tmp_path, a_kwargs={"keywords": ("INFANTRY",)})
    await _place(session, u["A"], [(11.5, 10.5)])
    await _place(session, u["E"], [(40, 30)])
    await _place(session, u["D"], [(11.5, 31)])
    game = await _load_game(session, game_id)
    d_, a_ = (deployment.find_unit(game, u[n]["unit_id"]) for n in "DA")
    assert not shooting.reach(game, d_, a_).visible
    await _place(session, u["D"], [(11.5, 24)])
    session.expire_all()
    game = await _load_game(session, game_id)
    d_, a_ = (deployment.find_unit(game, u[n]["unit_id"]) for n in "DA")
    reach = shooting.reach(game, d_, a_)
    # Seen - and it has the benefit of cover (INFANTRY within a terrain area).
    assert reach.visible and reach.in_cover


def test_terrain_areas_without_features_dont_obscure():
    from app.services.in_game.deployment import Base

    area = [(10, 10), (14, 10), (14, 14), (10, 14)]
    sight = object.__new__(shooting.Sight)
    sight.terrain = shooting._Terrain([], [area], [False], [])
    viewer, target = Base(12, 4, 32, 32), Base(12, 20, 32, 32)
    assert sight.sees(viewer, target)
    sight.terrain = shooting._Terrain([], [area], [True], [])
    assert not sight.sees(viewer, target)
    # Not from within it.
    assert sight.sees(Base(12, 12, 32, 32), target)


async def test_the_agent_offers_close_quarters_or_other_guns_not_both(
    client: AsyncClient, session, tmp_path
):
    # D has a pistol and an assault gun: each model fires one or the other
    # (24.07), so the agent offers each - and both shots are allowed.
    from app.routers import agent
    from app.schemas import ShootingWeaponOut

    game_id, u = await _game(
        client, session, tmp_path, d_kwargs={"gun_abilities": (PISTOL,), "assault_range": 24}
    )
    await _place(session, u["A"], [(20, 20)])
    target = _target(await _targets(client, game_id, u["D"]), u["A"])
    game = await _load_game(session, game_id)
    d_ = deployment.find_unit(game, u["D"]["unit_id"])
    weapons = [ShootingWeaponOut(**w) for w in target["weapons"]]
    choices = agent._weapon_choices(game, d_, weapons)
    names = {w.id: w.name for w in weapons}
    assert sorted([names[i] for i in c["weapon_ids"]] for c in choices) == [
        ["D assault gun"], ["D gun"]
    ]
    # Both together are refused; each alone is fine.
    both = [i for c in choices for i in c["weapon_ids"]]
    assert (await _shoot(client, game_id, u["D"], u["A"], both)).status_code == 400
    response = await _shoot(client, game_id, u["D"], u["A"], choices[0]["weapon_ids"])
    assert response.status_code == 200, response.text


def test_hidden_in_an_area_with_any_terrain_feature():
    # 13.09 (as an FAQ has it): a terrain area with a light (obstacle) or
    # dense (ruin wall) terrain feature - both obscuring - hides; one with
    # none doesn't.
    from app.services.in_game.deployment import Base

    area = [(10, 10), (14, 10), (14, 14), (10, 14)]
    sight = object.__new__(shooting.Sight)
    inside = Base(12, 12, 32, 32)
    sight.terrain = shooting._Terrain([], [area], [True], [])
    assert sight.in_area(inside, featured_only=True)
    sight.terrain = shooting._Terrain([], [area], [False], [])
    assert not sight.in_area(inside, featured_only=True)
    assert sight.in_area(inside)


def _gone_to_ground_sight(walls):
    sight = object.__new__(shooting.Sight)
    sight.terrain = shooting._Terrain(walls, [], [], [])
    return sight


def test_gone_to_ground_behind_dense_terrain_is_detected_3_closer():
    # 13.11.01: a hidden model not fully visible to the attacking model
    # because of an intervening dense terrain feature has gone to ground -
    # its detection range is 3" less. Bases 16" apart centre to centre:
    # about 14.7" apart, within 15" but not 12".
    from app.services.in_game.deployment import Base

    viewer, target = Base(12, 4, 32, 32), Base(12, 20, 32, 32)
    # A ruin wall hiding most of the target - its left edge still seen.
    half = [(11.5, 11), (14, 11), (14, 11.5), (11.5, 11.5)]
    sight = _gone_to_ground_sight([half])
    assert not sight.fully_sees_past_dense(viewer, target)
    assert sight.sees(viewer, target)
    assert not shooting.detected(sight, viewer, target, shooting.DETECTION_RANGE)
    # Within 12": detected all the same.
    closer = Base(12, 16, 32, 32)
    assert shooting.detected(sight, viewer, closer, shooting.DETECTION_RANGE)
    # A longer detection range (e.g. condemned: 18") reaches it again.
    assert shooting.detected(sight, viewer, target, 18.0)


def test_not_gone_to_ground_when_fully_visible():
    from app.services.in_game.deployment import Base

    viewer, target = Base(12, 4, 32, 32), Base(12, 20, 32, 32)
    # No wall, or one off to the side, or one behind the target: within 15".
    for walls in ([], [[(20, 11), (22, 11), (22, 11.5), (20, 11.5)]],
                  [[(10, 22), (14, 22), (14, 22.5), (10, 22.5)]]):
        sight = _gone_to_ground_sight(walls)
        assert sight.fully_sees_past_dense(viewer, target)
        assert shooting.detected(sight, viewer, target, shooting.DETECTION_RANGE)
    # Out of 15": not, either way.
    far = Base(12, 22, 32, 32)
    assert not shooting.detected(_gone_to_ground_sight([]), viewer, far, shooting.DETECTION_RANGE)


def test_gone_to_ground_never_below_0():
    from app.services.in_game.deployment import Base

    viewer = Base(12, 4, 32, 32)
    touching = Base(12, 4 + 32 / 25.4, 32, 32)
    half = [(12, 4.9), (14, 4.9), (14, 5.0), (12, 5.0)]
    assert shooting.detected(_gone_to_ground_sight([half]), viewer, touching, 2.0)


async def test_condemned_units_hidden_models_are_seen_from_further(
    client: AsyncClient, session, tmp_path
):
    # A (INFANTRY) hidden in the Medium ruin area, as above; D 16.5" away
    # (centre to centre: further than 15" base to base, nearer than 18").
    # F (ADEPTA SORORITAS INFANTRY FLY, Chorus of Condemnation) condemns it
    # from within 12".
    from tests.test_acts_of_faith import _list_detachment

    flying = {"keywords": ("ADEPTA SORORITAS", "INFANTRY", "FLY")}
    game_id, u = await _game(
        client, session, tmp_path, a_kwargs={"keywords": ("INFANTRY",)}, f_kwargs=flying
    )
    await _list_detachment(session, game_id, "Chorus of Condemnation")
    await _place(session, u["A"], [(11.5, 10.5)])
    await _place(session, u["E"], [(40, 30)])
    await _place(session, u["D"], [(11.5, 27)])
    await _place(session, u["F"], [(11.5, 21)])
    game = await _load_game(session, game_id)
    d_, a_ = (deployment.find_unit(game, u[n]["unit_id"]) for n in "DA")
    assert not shooting.reach(game, d_, a_).visible
    state = (await client.get(f"/games/{game_id}/condemnation")).json()
    [f] = state["units"]
    assert [t["name"] for t in f["targets"]] == ["A"]
    response = await client.post(
        f"/games/{game_id}/condemnation",
        json={"unit_id": u["F"]["unit_id"], "target_unit_id": u["A"]["unit_id"]},
    )
    assert response.status_code == 200, response.text
    assert [c["name"] for c in response.json()["condemned"]] == ["A"]
    assert shooting.detection_range(game, a_) == 18
    assert shooting.reach(game, d_, a_).visible
    # Once a phase.
    response = await client.post(
        f"/games/{game_id}/condemnation",
        json={"unit_id": u["F"]["unit_id"], "target_unit_id": u["A"]["unit_id"]},
    )
    assert response.status_code == 400
