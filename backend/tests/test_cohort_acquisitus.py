from httpx import AsyncClient

from app.models import (
    DatasheetAbility,
    Detachment,
    Enhancement,
    EnhancementDatasheetAbility,
    Model,
    Unit,
    UnitModel,
)
from app.routers.games import _load_game
from app.services.in_game import deployment, shooting
from tests.test_deployment import _deploy, _deployment, _game, _row, _unit_named
from tests.test_space_marines import _space_marines_game

# Cohort Acquisitus: Stealth-Screened Cybercanids (upgrade: Lone Operative
# 15") and Explorator Dispensation (enhancement: the bearer's unit has
# Infiltrators) - abilities an upgrade or enhancement grants, in a game.


async def _detachment(session, unit_model_id) -> Detachment:
    unit_model = await session.get(UnitModel, unit_model_id)
    model = await session.get(Model, unit_model.model_id)
    detachment = Detachment(name="Cohort Acquisitus", faction_id=model.faction_id, dp=1)
    session.add(detachment)
    await session.flush()
    return detachment


def _granting(name, kind, scope, detachment) -> Enhancement:
    return Enhancement(
        name=f"Test {kind}", detachment_id=detachment.id, kind=kind, points=15,
        datasheet_ability_grants=[
            EnhancementDatasheetAbility(
                datasheet_ability=DatasheetAbility(name=name, description=name), scope=scope
            )
        ],
    )


async def test_upgrade_lone_operative_15_only_shot_from_within_15(
    client: AsyncClient, session, tmp_path
):
    game_id, _, named = await _space_marines_game(client, session, tmp_path)
    detachment = await _detachment(session, named["D"]["models"][0]["unit_model_id"])
    unit = await session.get(Unit, named["D"]["unit_id"])
    await session.refresh(unit, ["upgrade"])
    unit.upgrade = _granting('Lone Operative 15"', "upgrade", "unit", detachment)
    await session.commit()
    for name, (x, y) in (("A", (20, 38)), ("D", (20, 4)), ("X", (40, 38))):
        response = await _deploy(client, game_id, named[name], _row(named[name], x, y))
        assert response.status_code == 200, response.text
    game = await _load_game(session, game_id)
    a, d = (deployment.find_unit(game, named[n]["unit_id"]) for n in "AD")
    assert shooting.lone_operative(game, d)
    assert shooting.lone_operative_range(game, d) == 15.0
    positions = deployment.positions(game)
    # About 16.7" apart, with a 24" gun: out of range of it...
    for m in d.unit_models:
        positions[m.id].y = 20
    assert all(w.in_range == 0 for w in shooting.reach(game, a, d).weapons)
    # ...about 12.7" apart: in range (it'd be out of a plain Lone
    # Operative's 12").
    for m in d.unit_models:
        positions[m.id].y = 24
    assert any(w.in_range for w in shooting.reach(game, a, d).weapons)


async def test_lone_operative_without_a_range_is_12(client: AsyncClient, session, tmp_path):
    game_id, _, named = await _space_marines_game(client, session, tmp_path)
    game = await _load_game(session, game_id)
    d = deployment.find_unit(game, named["D"]["unit_id"])
    assert shooting.lone_operative_range(game, d) is None
    detachment = await _detachment(session, named["D"]["models"][0]["unit_model_id"])
    unit = await session.get(Unit, named["D"]["unit_id"])
    await session.refresh(unit, ["upgrade"])
    unit.upgrade = _granting(shooting.LONE_OPERATIVE, "upgrade", "unit", detachment)
    await session.commit()
    game = await _load_game(session, game_id)
    d = deployment.find_unit(game, named["D"]["unit_id"])
    assert shooting.lone_operative_range(game, d) == shooting.LONE_OPERATIVE_RANGE


async def test_enhancement_gives_the_bearers_unit_infiltrators(
    client: AsyncClient, session, tmp_path
):
    game = await _game(
        client, session, tmp_path, units={1: [("Grunts", 3, {})], 2: [("D", 3, {})]}
    )
    grunts = _unit_named(await _deployment(client, game["id"]), "Grunts")
    assert not grunts["infiltrators"]
    unit_model = await session.get(UnitModel, grunts["models"][0]["unit_model_id"])
    detachment = await _detachment(session, unit_model.id)
    await session.refresh(unit_model, ["enhancement"])
    # Only the bearer's: the rest of the unit hasn't, so it can't infiltrate.
    unit_model.enhancement = _granting(deployment.INFILTRATORS, "enhancement", "bearer", detachment)
    await session.commit()
    grunts = _unit_named(await _deployment(client, game["id"]), "Grunts")
    assert not grunts["infiltrators"]
    # The bearer's unit's (Explorator Dispensation): it can.
    unit_model.enhancement = _granting(
        deployment.INFILTRATORS, "enhancement", "bearers_unit", detachment
    )
    await session.commit()
    grunts = _unit_named(await _deployment(client, game["id"]), "Grunts")
    assert grunts["infiltrators"]


# --- Noospheric Recon: Enhanced Augurs ---


async def test_enhanced_augurs_analyses_a_unit_for_3_more_detection_range(
    client: AsyncClient, session, tmp_path
):
    # As Condemnatory Psalms (test_core_shooting): A (INFANTRY) hidden in the
    # Medium ruin area; D 16.5" away. F (RECON AUGURY, Cohort Acquisitus)
    # analyses it from within 12".
    from tests.test_acts_of_faith import _list_detachment
    from tests.test_core_shooting import _game as _shooting_game
    from tests.test_shooting import _place

    game_id, u = await _shooting_game(
        client, session, tmp_path,
        a_kwargs={"keywords": ("INFANTRY",)}, f_kwargs={"keywords": ("RECON AUGURY",)},
    )
    await _list_detachment(session, game_id, "Cohort Acquisitus")
    await _place(session, u["A"], [(11.5, 10.5)])
    await _place(session, u["E"], [(40, 30)])
    await _place(session, u["D"], [(11.5, 27)])
    await _place(session, u["F"], [(11.5, 21)])
    game = await _load_game(session, game_id)
    d_, a_ = (deployment.find_unit(game, u[n]["unit_id"]) for n in "DA")
    assert not shooting.reach(game, d_, a_).visible
    [f] = (await client.get(f"/games/{game_id}/condemnation")).json()["units"]
    assert f["ability"] == "Enhanced Augurs"
    assert [t["name"] for t in f["targets"]] == ["A"]
    response = await client.post(
        f"/games/{game_id}/condemnation",
        json={"unit_id": u["F"]["unit_id"], "target_unit_id": u["A"]["unit_id"]},
    )
    assert response.status_code == 200, response.text
    assert shooting.detection_range(game, a_) == 18
    assert shooting.reach(game, d_, a_).visible
    # Once a phase.
    response = await client.post(
        f"/games/{game_id}/condemnation",
        json={"unit_id": u["F"]["unit_id"], "target_unit_id": u["A"]["unit_id"]},
    )
    assert response.status_code == 400


# --- Repolarised Augurs ---


async def test_repolarised_augurs_3_less_detection_range_this_turn(
    client: AsyncClient, session, tmp_path
):
    # Seat 1's R (RECON AUGURY) and A; seat 2 goes first: the start of their
    # Movement phase is seat 1's chance.
    from app.engine.state import GameUnitMove
    from tests import live_games
    from tests.test_reinforcements import _advance_to
    from tests.test_space_marine_detachments import _keyword, _stratagem, _take

    units = {1: [("R", 1, {"keywords": ("RECON AUGURY",)}), ("A", 1, {})], 2: [("D", 1, {})]}
    game = await _game(client, session, tmp_path, units=units)
    game_id = game["id"]
    deployment_ = await _deployment(client, game_id)
    r, a, d = (_unit_named(deployment_, n) for n in "RAD")
    model = await session.get(Model, (await session.get(UnitModel, r["models"][0]["unit_model_id"])).model_id)
    detachment = await _take(session, game_id, "Cohort Acquisitus", model.faction_id)
    stratagem = _stratagem(
        "Repolarised Augurs", detachment, "movement", "opponent_turn", "detection_change",
        [await _keyword(session, "RECON AUGURY")],
    )
    session.add(stratagem)
    await session.commit()
    for unit, (x, y) in ((r, (20, 34)), (d, (20, 10)), (a, (30, 34))):
        response = await _deploy(client, game_id, unit, _row(unit, x, y))
        assert response.status_code == 200, response.text
    await _advance_to(client, game_id, 1, 2, "movement")

    def use(unit):
        return client.post(
            f"/games/{game_id}/stratagems",
            json={"seat": 1, "stratagem_id": stratagem.id, "target_unit_id": unit["unit_id"]},
        )

    # Only a RECON AUGURY unit; only before any unit has moved.
    response = await use(a)
    assert response.status_code == 400
    moved = GameUnitMove(game_id=game_id, unit_id=d["unit_id"], battle_round=1, turn_seat=2,
                         kind="normal")
    live_games.game(game_id).unit_moves.append(moved)
    response = await use(r)
    assert response.status_code == 400
    from app.services.in_game import stratagem_actions

    game_ = await _load_game(session, game_id)
    player = next(p for p in game_.players if p.seat == 1)
    reason = stratagem_actions.target_reason(
        game_, player, stratagem, deployment.find_unit(game_, r["unit_id"])
    )
    assert reason == "it's used at the start of the movement phase"
    live = live_games.game(game_id)
    live.unit_moves = [m for m in live.unit_moves if m.unit_id != d["unit_id"]]
    response = await use(r)
    assert response.status_code == 200, response.text
    game_ = await _load_game(session, game_id)
    r_ = deployment.find_unit(game_, r["unit_id"])
    assert shooting.detection_range(game_, r_) == 12
    # Until the end of the turn: in seat 2's Shooting phase too, not seat 1's turn.
    await _advance_to(client, game_id, 1, 2, "shooting")
    assert shooting.detection_range(await _load_game(session, game_id), r_) == 12
    await _advance_to(client, game_id, 1, 1, "command")
    assert shooting.detection_range(await _load_game(session, game_id), r_) == 15


# --- Defect Scrutiny ---


async def test_defect_scrutiny_target_within_12_of_a_friendly_recon_augury_unit(
    client: AsyncClient, session, tmp_path
):
    from app.combat_rules import CONDITIONS
    from app.routers.games import _attacker_positions
    from app.seeds.factions.adeptus_mechanicus.conditions import (
        TARGET_NEAR_RECON_AUGURY,
        TARGET_SPOTTED_BY_RECON_AUGURY,
    )
    from tests.test_space_marine_detachments import _keyword

    # Seat 1's A shoots seat 2's D; X is seat 1's RECON AUGURY unit.
    game_id, _, named = await _space_marines_game(client, session, tmp_path)
    x_model = await session.get(
        Model, (await session.get(UnitModel, named["X"]["models"][0]["unit_model_id"])).model_id
    )
    await session.refresh(x_model, ["keywords"])
    x_model.keywords.append(await _keyword(session, "RECON AUGURY"))
    await session.commit()
    for name, (x, y) in (("A", (20, 38)), ("D", (20, 4)), ("X", (40, 38))):
        response = await _deploy(client, game_id, named[name], _row(named[name], x, y))
        assert response.status_code == 200, response.text
    game = await _load_game(session, game_id)
    a, d, x = (deployment.find_unit(game, named[n]["unit_id"]) for n in "ADX")
    positions = deployment.positions(game)
    # X far from D: not spotted.
    assert TARGET_NEAR_RECON_AUGURY not in _attacker_positions(game, a, d)
    # X within 12" of D (about 8"): spotted - A's attacks ignore cover.
    for m in x.unit_models:
        positions[m.id].x, positions[m.id].y = 20, 14
    found = _attacker_positions(game, a, d)
    assert TARGET_NEAR_RECON_AUGURY in found
    assert CONDITIONS[TARGET_SPOTTED_BY_RECON_AUGURY]({"attacker_positions": set(found)})
    assert not CONDITIONS[TARGET_SPOTTED_BY_RECON_AUGURY]({"attacker_positions": set()})
