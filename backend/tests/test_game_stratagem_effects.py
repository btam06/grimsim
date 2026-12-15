from types import SimpleNamespace

from httpx import AsyncClient

from app.combat_rules import Rule
from app.combat_rules.conditions import ALWAYS, PRE_WEAPON
from app.combat_rules.effects import ADD_ATTACKS_1, FEEL_NO_PAIN_4
from app.models import Stratagem, StratagemTiming
from app.seeds import stratagems as stratagem_seeds
from app.services.in_game import stratagem_effects
from tests.test_acts_of_faith import _list_detachment
from tests.test_deployment import _unit_named
from tests.test_movement import _battle
from tests.test_reinforcements import _advance_to
from tests.test_shooting import _place

# Stratagems used on units in a game apply to their attacks (see
# app/services/in_game/stratagem_effects.py): one used on the attacking unit
# to its attacks; a defender's to attacks against its unit - which it can
# also use as its unit's targeted, the attack stopping to offer it.

VOLLEY = "Test Volley"
SHIELD = "Test Shield"
_RULES = {
    VOLLEY: [Rule(conditions=(PRE_WEAPON,), effects=(ADD_ATTACKS_1,))],
    SHIELD: [Rule(conditions=(ALWAYS,), effects=(FEEL_NO_PAIN_4,), side="defender")],
}


def _use(when, side=None, duration=None, battle_round=1, turn_seat=1, phase="shooting"):
    stratagem = SimpleNamespace(
        duration=duration, combat_side=side, description=f"When: {when} Target: x. Effect: y."
    )
    return SimpleNamespace(
        stratagem=stratagem, battle_round=battle_round, turn_seat=turn_seat, phase=phase
    )


def test_which_side_a_stratagem_is_for():
    side_of = lambda use: stratagem_effects.side_of(use.stratagem)  # noqa: E731
    assert side_of(_use("Your Shooting phase.")) == "attacker"
    assert side_of(_use("Your opponent's Shooting phase, just after an enemy unit has selected its targets.")) == "defender"
    assert side_of(_use("Fight phase, when one of your units is selected as the target of an attack.")) == "defender"
    assert side_of(_use("Your Shooting phase.", side="defender")) == "defender"


def test_how_long_a_stratagem_lasts():
    game = SimpleNamespace(battle_round=1, turn_seat=1, phase="shooting", first_seat=1)
    lasting = stratagem_effects.lasting
    assert lasting(game, 1, _use("x"))
    assert not lasting(game, 1, _use("x", phase="movement"))
    assert lasting(game, 1, _use("x", duration="until_end_of_turn", phase="command"))
    # Until its player's next Command phase: through the opponent's turn.
    later = SimpleNamespace(battle_round=1, turn_seat=2, phase="fight", first_seat=1)
    assert lasting(later, 1, _use("x", duration="until_next_command_phase", phase="command"))
    assert not lasting(later, 1, _use("x", duration="until_end_of_turn"))
    theirs = SimpleNamespace(battle_round=2, turn_seat=1, phase="command", first_seat=1)
    assert not lasting(theirs, 1, _use("x", duration="until_next_command_phase", phase="command"))


async def _game(client, session, tmp_path, monkeypatch):
    # Seat 1's A (1 model) shoots seat 2's D (1 model, 2 wounds) in seat 1's
    # first Shooting phase. Each seat's list has a stratagem: seat 1 Test
    # Volley (+1 attack), seat 2 Test Shield (Feel No Pain 4+, used as its
    # unit's targeted).
    monkeypatch.setattr(
        stratagem_seeds, "rules", lambda name, _orig=stratagem_seeds.rules: _RULES.get(name) or _orig(name)
    )
    units = {1: [("A", 1, {"weapon_range": 24})], 2: [("D", 1, {"weapon_range": 24})]}
    game, deployment_ = await _battle(client, session, tmp_path, units=units)
    game_id = game["id"]
    a, d = _unit_named(deployment_, "A"), _unit_named(deployment_, "D")
    ids = {}
    for seat, name, turn, when in (
        (1, VOLLEY, "your_turn", "Your Shooting phase."),
        (2, SHIELD, "opponent_turn", "Your opponent's Shooting phase, just after an enemy unit has selected its targets."),
    ):
        detachment = await _list_detachment(session, game_id, f"Detachment {seat}", seat=seat)
        stratagem = Stratagem(
            name=name, cp=1, is_core=False, detachments=[detachment],
            description=f"When: {when} Target: One unit from your army. Effect: ...",
        )
        stratagem.timings = [StratagemTiming(phase="shooting", turn=turn)]
        session.add(stratagem)
        await session.commit()
        ids[name] = stratagem.id
    await _place(session, a, [(20, 20)])
    await _advance_to(client, game_id, 1, 1, "shooting")
    return game_id, a, d, ids


async def _shoot(client, game_id, a, d):
    targets = (await client.get(f"/games/{game_id}/shooting/targets?unit_id={a['unit_id']}")).json()
    weapon_ids = [w["id"] for t in targets if t["unit_id"] == d["unit_id"] for w in t["weapons"]]
    return await client.post(
        f"/games/{game_id}/shooting",
        json={"unit_id": a["unit_id"], "target_unit_id": d["unit_id"], "weapon_ids": weapon_ids},
    )


async def test_a_stratagem_used_on_the_attacking_unit_applies_to_its_attacks(
    client: AsyncClient, session, tmp_path, monkeypatch
):
    game_id, a, d, ids = await _game(client, session, tmp_path, monkeypatch)
    response = await client.post(
        f"/games/{game_id}/stratagems",
        json={"seat": 1, "stratagem_id": ids[VOLLEY], "target_unit_id": a["unit_id"]},
    )
    assert response.status_code == 200, response.text
    response = await _shoot(client, game_id, a, d)
    assert response.status_code == 200, response.text
    pending = response.json()["pending"]
    # (Seat 2 is offered Test Shield as D's targeted - declined.)
    assert pending["type"] == "targeted_stratagem" and pending["seat"] == 2
    assert [o["id"] for o in pending["options"]] == [f"stratagem:{ids[SHIELD]}", "decline"]
    response = await client.post(
        f"/games/{game_id}/attack-decision", json={"seat": 2, "choice": "decline"}
    )
    assert response.status_code == 200, response.text
    shot = response.json()["shot"]
    assert shot["pending"] is None
    # One model with one attack - two, with Test Volley.
    assert len(shot["combat"]["attack_rolls"]) == 2


async def test_a_defender_uses_a_stratagem_on_its_unit_as_its_targeted(
    client: AsyncClient, session, tmp_path, monkeypatch
):
    game_id, a, d, ids = await _game(client, session, tmp_path, monkeypatch)
    cp = next(p["cp"] for p in (await client.get(f"/games/{game_id}")).json()["players"] if p["seat"] == 2)
    # A hit, a wound, a failed save - and a 6 for Feel No Pain, if it has it
    # (the same dice each time the attack's made).
    rolls: list[int] = []
    monkeypatch.setattr("app.services.dice.randint", lambda lo, hi: rolls.pop(0) if rolls else 1)
    rolls[:] = [6, 6, 1, 6]
    response = await _shoot(client, game_id, a, d)
    assert response.json()["pending"]["type"] == "targeted_stratagem"
    rolls[:] = [6, 6, 1, 6]
    response = await client.post(
        f"/games/{game_id}/attack-decision", json={"seat": 2, "choice": f"stratagem:{ids[SHIELD]}"}
    )
    assert response.status_code == 200, response.text
    shot = response.json()["shot"]
    assert shot["pending"] is None
    # Its Feel No Pain 4+ saved the wound.
    assert shot["combat"]["fnp_rolls"] == [6]
    assert shot["combat"]["total_damage"] == 0
    game = await client.get(f"/games/{game_id}")
    player = next(p for p in game.json()["players"] if p["seat"] == 2)
    assert player["cp"] == cp - 1
    assert player["stratagem_uses"][-1]["target_unit_id"] == d["unit_id"]
