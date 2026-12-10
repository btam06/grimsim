from httpx import AsyncClient

from app.models import Detachment, DetachmentRule
from app.routers.games import _attacker_positions, _load_game
from app.seeds import ability_timings
from app.seeds.factions import SUBFACTION_DETACHMENTS
from app.seeds.factions.space_marines import datasheet_abilities as sm_datasheets
from app.seeds.factions.space_marines import detachment_rules as sm_detachment_rules
from app.seeds.factions.space_marines.conditions import (
    TARGET_ON_VOWED,
    TARGET_WITHIN_VOWED,
    target_within_vowed,
)
from app.services import combat
from app.services.in_game import deployment, selected_objectives
from tests.test_combat import _ability, _condition, _effect, _keyword, _model, _unit, _unit_model
from tests.test_combat import _weapon
from tests.test_deployment import _deploy, _deployment, _game, _row, _unit_named
from tests.test_explorator_maniple import _ruin_id
from tests.test_objectives import ON_THE_RUIN
from tests.test_reinforcements import _advance_to
from tests.test_shooting import _place
from tests.test_space_marine_detachments import _space_marines, _take
from tests.test_space_marines import _applies, _put_list, _space_marines_game

# The Dark Angels' detachments (Space Marines): Darkflight Pursuit, Inner
# Circle Task Force and Wrath of the Rock - only for a Dark Angels list.

VOWED = sm_detachment_rules.VOWED


async def test_dark_angels_detachments_need_a_dark_angels_list(
    client: AsyncClient, session, tmp_path
):
    _, list_id, named = await _space_marines_game(client, session, tmp_path)
    faction_id = await _space_marines(session, named["A"])
    detachment = Detachment(name="Wrath of the Rock", faction_id=faction_id, dp=2)
    session.add(detachment)
    await session.commit()
    # No Chapter, or another one: refused.
    for chapter in (None, "Ultramarines"):
        response = await _put_list(
            client, list_id, detachment_ids=[detachment.id], subfaction=chapter
        )
        assert response.status_code == 400
        assert "only be taken by a Dark Angels list" in response.json()["detail"]
    response = await _put_list(
        client, list_id, detachment_ids=[detachment.id], subfaction="Dark Angels"
    )
    assert response.status_code == 200, response.text
    # And it says so.
    [out] = [d for d in (await client.get("/detachments")).json() if d["id"] == detachment.id]
    assert out["subfaction"] == "Dark Angels"


def test_every_dark_angels_detachment_is_dark_angels_only():
    for name in ("Darkflight Pursuit", "Inner Circle Task Force", "Wrath of the Rock"):
        assert SUBFACTION_DETACHMENTS[name] == "Dark Angels"


# --- Inner Circle Task Force: Vowed Target ---


async def test_vowed_target_is_selected_if_they_like_and_marks_targets_on_it(
    client: AsyncClient, session, tmp_path
):
    units = {1: [("A", 2, {})], 2: [("D", 2, {})]}
    game = await _game(client, session, tmp_path, units=units)
    game_id = game["id"]
    deployment_ = await _deployment(client, game_id)
    faction_id = await _space_marines(session, _unit_named(deployment_, "A"))
    detachment = await _take(session, game_id, "Inner Circle Task Force", faction_id)
    rule = DetachmentRule(detachment_id=detachment.id, name="Vowed Target")
    rule.keyword_options = []
    rule.weapon_ability_grants = []
    rule.datasheet_ability_grants = []
    session.add(rule)
    await session.commit()
    for name, spot in (("A", (20, 34)), ("D", (20, 4))):
        unit = _unit_named(deployment_, name)
        response = await _deploy(client, game_id, unit, _row(unit, *spot))
        assert response.status_code == 200, response.text
    deployment_ = await _deployment(client, game_id)
    a, d = (_unit_named(deployment_, n) for n in "AD")
    ruin = await _ruin_id(session, game_id)

    await _advance_to(client, game_id, 1, 1, "command")
    [selection] = (await client.get(f"/games/{game_id}/command")).json()["objective_selections"]
    assert (selection["name"], selection["rule"], selection["objective_id"]) == (
        VOWED, "Vowed Target", None
    )
    # "You can": the phase can end without one.
    game_ = await _load_game(session, game_id)
    assert selected_objectives.missing(game_) == []
    response = await client.post(
        f"/games/{game_id}/command/objective",
        json={"seat": 1, "name": VOWED, "objective_id": ruin},
    )
    assert response.status_code == 200, response.text
    # D on it: A's attacks target a unit within range of its vowed objective
    # - and not the other way round.
    await _place(session, d, ON_THE_RUIN)
    session.expire_all()
    game_ = await _load_game(session, game_id)
    a_, d_ = (deployment.find_unit(game_, u["unit_id"]) for u in (a, d))
    assert TARGET_ON_VOWED in _attacker_positions(game_, a_, d_)
    assert TARGET_ON_VOWED not in _attacker_positions(game_, d_, a_)


def test_vowed_target_and_champion_of_the_deathwing():
    entries = {e[0]: e for e in sm_datasheets.ENTRIES}
    on_vowed = {"attacker_positions": {TARGET_ON_VOWED}}
    assert target_within_vowed(on_vowed)
    assert not target_within_vowed({"attacker_positions": set()})
    # Vowed Target: +1 to wound against it.
    _, _, conditions, effects = entries["Vowed Target"]
    assert (conditions, effects) == ([TARGET_WITHIN_VOWED], ["plus_one_to_wound"])
    # Champion of the Deathwing: [SUSTAINED HITS 1] against it.
    _, _, conditions, effects = entries["Champion of the Deathwing"]
    assert set(conditions) == {"critical_hit", TARGET_WITHIN_VOWED}
    assert effects == ["add_extra_hit"]


# --- Wrath of the Rock ---


def test_dutiful_tenacity_minus_one_to_wound_when_strength_beats_toughness():
    rules = sm_datasheets.RULES["Dutiful Tenacity"]
    assert all(r.side == "defender" for r in rules)
    wound = {"step": "wound", "strength": 5, "toughness": 4}
    assert _applies(rules, wound)
    assert not _applies(rules, {**wound, "strength": 4})
    assert not _applies(rules, {**wound, "strength": 8, "step": "hit"})


def test_ancient_weapons_and_lord_of_the_ravenwing():
    entries = {e[0]: e for e in sm_datasheets.ENTRIES}
    _, _, conditions, effects = entries["Ancient Weapons"]
    assert (conditions, effects) == (["melee_attack"], ["plus_two_strength", "improve_ap"])
    assert "Lord of the Ravenwing" in sm_datasheets.CHARGE_REROLLS


def test_first_turn_ingress_enhancements():
    arrival = sm_detachment_rules.ARRIVAL_ENHANCEMENTS
    assert arrival["Thundercowl Turbines"]["first_round"]
    assert arrival["Deathwing Assault"]["first_round"]


def test_timings_for_the_codex():
    assert ability_timings.timings("Lord of the Ravenwing") == [("charge", "own")]


# --- Darkflight Pursuit: Nightforged Battery ---


def _hazardous_shot(monkeypatch, rolls, reroll):
    # One [HAZARDOUS] weapon fired, with Nightforged Battery's hazard re-roll
    # or not; the dice come up `rolls` in turn.
    rolls = iter(rolls)
    monkeypatch.setattr("app.services.dice.randint", lambda a, b: next(rolls))
    abilities = [_ability([_condition("always")], [_effect("hazardous")])]
    if reroll:
        abilities.append(_ability([_condition("pre_weapon")], [_effect("reroll_hazard")]))
    weapon = _weapon(attacks="0", skill=2)
    weapon.id = 1
    weapon.abilities = abilities
    shooter = _model(keywords=[_keyword("VEHICLE")], feel_no_pain=None, wounds=10)
    attacker = _unit([_unit_model(shooter, [weapon])])
    defender = _unit([_unit_model(_model(wounds=5), [])])
    return combat.resolve_combat(
        attacker, defender, {weapon.id}, in_engagement_range=False, visible=True,
        in_range=True, in_cover=False, half_range=False, moved_less_than_3=False,
        advanced=False,
    )


def test_nightforged_battery_rerolls_a_failed_hazard_roll(monkeypatch):
    # Failed (1), re-rolled: a 5 passes.
    result = _hazardous_shot(monkeypatch, [1, 5], reroll=True)
    assert result.hazardous_rolls == [5]
    assert result.hazardous_wounds == 0
    assert any("hazard roll of 1 re-rolled: 5" in c for c in result.choices)
    # Without it, the 1 stands.
    result = _hazardous_shot(monkeypatch, [1, 5], reroll=False)
    assert result.hazardous_rolls == [1]
    assert result.hazardous_wounds == 3
    # A passed roll isn't re-rolled.
    result = _hazardous_shot(monkeypatch, [4, 1], reroll=True)
    assert result.hazardous_rolls == [4]
