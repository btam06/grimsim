from httpx import AsyncClient
from sqlalchemy import select

from app.combat_rules.effects import MINUS_ONE_TOUGHNESS, WORSEN_SAVE
from app.engine.state import GameRuleChoice
from app.models import Faction, FactionAbility, Keyword
from app.routers.games import _load_game
from app.seeds.factions.death_guard import contagion
from app.seeds.factions.death_guard.abilities import ENTRIES, NURGLES_GIFT
from app.services.in_game import battle_shock, deployment, objectives, unit_effects
from tests import live_games
from tests.test_deployment import _unit_named
from tests.test_dread import _model
from tests.test_movement import _battle
from tests.test_shooting import _place

# Nurgle's Gift in a game (see app/seeds/factions/death_guard/contagion.py):
# seat 2's D is a DEATH GUARD unit with the army rule; seat 1's A is the
# enemy unit it Afflicts. Bases are 32mm (0.63" radius): centres 1.26" + the
# gap apart.

GAP = 1.26


async def _death_guard(session, unit) -> int:
    faction = (
        await session.execute(select(Faction).where(Faction.name == "Death Guard"))
    ).scalar_one_or_none() or Faction(name="Death Guard")
    text = next(e[1] for e in ENTRIES if e[0] == NURGLES_GIFT)
    ability = FactionAbility(name=NURGLES_GIFT, description=text, faction=faction)
    model = await _model(session, unit)
    model.faction_abilities.append(ability)
    keyword = (
        await session.execute(select(Keyword).where(Keyword.name == "DEATH GUARD"))
    ).scalar_one_or_none() or Keyword(name="DEATH GUARD")
    await session.refresh(model, ["keywords"])
    model.keywords.append(keyword)
    await session.commit()
    return ability.id


async def _game(client, session, tmp_path, gap):
    units = {1: [("A", 1, {})], 2: [("D", 1, {})]}
    game, deployment_ = await _battle(client, session, tmp_path, units=units)
    game_id = game["id"]
    a, d = _unit_named(deployment_, "A"), _unit_named(deployment_, "D")
    ability_id = await _death_guard(session, d)
    await _place(session, d, [(20, 20)])
    await _place(session, a, [(20, 20 + GAP + gap)])
    return game_id, a, d, ability_id


def _plague(game_id, ability_id, option, battle_round=1, rule=None):
    live_games.game(game_id).rule_choices.append(
        GameRuleChoice(
            game_id=game_id, battle_round=battle_round, seat=2, faction_ability_id=ability_id,
            option=option, rule=rule,
        )
    )


async def _units(session, game_id, a, d):
    game = await _load_game(session, game_id)
    return game, deployment.find_unit(game, a["unit_id"]), deployment.find_unit(game, d["unit_id"])


async def test_an_enemy_unit_within_contagion_range_is_afflicted(
    client: AsyncClient, session, tmp_path
):
    game_id, a, d, _ = await _game(client, session, tmp_path, gap=2.5)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    # 3" in the first battle round.
    assert contagion.afflicted_by(game, unit_a, 2)
    assert not contagion.afflicted_by(game, unit_d, 1)
    await _place(session, a, [(20, 20 + GAP + 4)])
    game, unit_a, _ = await _units(session, game_id, a, d)
    assert not contagion.afflicted_by(game, unit_a, 2)


async def test_an_afflicting_effect_afflicts_out_of_range(client: AsyncClient, session, tmp_path):
    from app.combat_rules.rules import UnitEffect

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=10)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    assert not contagion.afflicted_by(game, unit_a, 2)
    unit_effects.apply_effect(
        game, unit_a, "Bloodrust Deluge", UnitEffect(afflicted=True, lasts="this turn"), source_unit=unit_d
    )
    assert contagion.afflicted_by(game, unit_a, 2)


async def test_an_afflicted_targets_toughness_and_plague_in_attacks(
    client: AsyncClient, session, tmp_path
):
    game_id, a, d, ability_id = await _game(client, session, tmp_path, gap=1)
    _plague(game_id, ability_id, contagion.RATTLEJOINT)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    effects = [e for r in contagion.attack_rules(game, unit_d, unit_a) for e in r.effects]
    assert MINUS_ONE_TOUGHNESS in effects and WORSEN_SAVE in effects
    # (None for attacks the other way.)
    assert contagion.attack_rules(game, unit_a, unit_d) == []


async def test_skullsquirm_blight_defends_against_an_afflicted_attacker(
    client: AsyncClient, session, tmp_path
):
    game_id, a, d, ability_id = await _game(client, session, tmp_path, gap=1)
    _plague(game_id, ability_id, contagion.SKULLSQUIRM)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    rules = contagion.defence_rules(game, unit_d, unit_a)
    assert rules and all(r.side == "defender" for r in rules)


async def test_scabrous_soulrot_worsens_move_leadership_and_oc(
    client: AsyncClient, session, tmp_path
):
    game_id, a, d, ability_id = await _game(client, session, tmp_path, gap=1)
    game, unit_a, _ = await _units(session, game_id, a, d)
    needed = battle_shock.needed(game, unit_a)
    oc = objectives.model_oc(game, unit_a.unit_models[0], set())
    _plague(game_id, ability_id, contagion.SCABROUS)
    game, unit_a, _ = await _units(session, game_id, a, d)
    assert unit_effects.move_change(game, unit_a) == -1
    assert battle_shock.needed(game, unit_a) == needed + 1
    # (Only down to 1.)
    assert objectives.model_oc(game, unit_a.unit_models[0], set()) == (oc - 1 if oc > 1 else oc)


async def test_manifold_maladies_changes_the_chosen_plague(client: AsyncClient, session, tmp_path):
    game_id, a, d, ability_id = await _game(client, session, tmp_path, gap=1)
    _plague(game_id, ability_id, contagion.SKULLSQUIRM)
    _plague(game_id, ability_id, contagion.RATTLEJOINT, battle_round=2, rule="Manifold Maladies")
    game, unit_a, _ = await _units(session, game_id, a, d)
    assert contagion.army_plague(game, 2) == contagion.RATTLEJOINT
    assert contagion.plagues(game, unit_a, 2) == {contagion.RATTLEJOINT}


async def test_an_extra_plague_near_its_bearer(client: AsyncClient, session, tmp_path):
    from app.services.in_game import activations, mission_state

    game_id, a, d, ability_id = await _game(client, session, tmp_path, gap=1)
    _plague(game_id, ability_id, contagion.SKULLSQUIRM)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    mission_state.mark(game, 2, f"{activations.PLAGUE}{activations.NEAR}{contagion.SCABROUS}", unit_d.id)
    assert contagion.plagues(game, unit_a, 2) == {contagion.SKULLSQUIRM, contagion.SCABROUS}


# --- abilities, detachment rules and stratagems ---


async def _rule(session, game_id, seat, name):
    from app.models import DetachmentRule
    from tests.test_acts_of_faith import _list_detachment

    detachment = await _list_detachment(session, game_id, f"Detachment {seat}", seat=seat)
    session.add(DetachmentRule(detachment_id=detachment.id, name=name, description=name))
    await session.commit()
    return detachment


async def _keyword(session, unit, name):
    model = await _model(session, unit)
    keyword = (
        await session.execute(select(Keyword).where(Keyword.name == name))
    ).scalar_one_or_none() or Keyword(name=name)
    await session.refresh(model, ["keywords"])
    model.keywords.append(keyword)
    await session.commit()


async def test_an_effects_own_rules_apply_to_attacks_by_its_keyword(
    client: AsyncClient, session, tmp_path
):
    from app.combat_rules.effects import REROLL_HIT_ONES

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=10)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    # Blight Bombardment, from D (a DEATH GUARD unit) on A.
    from app.seeds import datasheet_abilities

    effect = datasheet_abilities.ACTIVATIONS["Blight Bombardment"]["unit_effect"]
    unit_effects.apply_effect(game, unit_a, "Blight Bombardment", effect, source_unit=unit_d)
    effects = [e for r in unit_effects.attack_rules(game, unit_d, unit_a) for e in r.effects]
    assert REROLL_HIT_ONES in effects


async def test_a_rotted_unit_is_minus_one_toughness(client: AsyncClient, session, tmp_path):
    from app.combat_rules.effects import MINUS_ONE_MODEL_TOUGHNESS
    from app.combat_rules.rules import UnitEffect

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=10)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    assert unit_effects.defence_rules(game, unit_a) == []
    unit_effects.apply_effect(
        game, unit_a, "Nurgle's Rot (Psychic)", UnitEffect(toughness=-1, lasts="my next turn"),
        source_unit=unit_d,
    )
    [rule] = unit_effects.defence_rules(game, unit_a)
    assert rule.side == "defender" and MINUS_ONE_MODEL_TOUGHNESS in rule.effects


async def test_numberless_horde_adds_poxwalkers_in_reserves(client: AsyncClient, session, tmp_path):
    from app.seeds.factions.death_guard import detachment_actions
    from app.services.in_game import spawned_units

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=10)
    await _keyword(session, d, "POXWALKERS")
    await _rule(session, game_id, 2, detachment_actions.NUMBERLESS_HORDE)
    game, _, unit_d = await _units(session, game_id, a, d)
    game.battle_round, game.turn_seat = 2, 2
    detachment_actions.numberless_horde(game)
    # (Once a turn.)
    detachment_actions.numberless_horde(game)
    [record] = game.spawned_units
    new = deployment.find_unit(game, record.unit_id)
    assert len(new.unit_models) == detachment_actions.HORDE_SIZE
    assert record.unit_id >= spawned_units.SPAWN_ID_OFFSET
    assert deployment.battle_formation(game, new).place == "reserves"
    assert new.unit_models[0].model.id == unit_d.unit_models[0].model.id


async def test_death_approaches_arrives_closer_to_afflicted_units(
    client: AsyncClient, session, tmp_path
):
    from app.seeds.factions.death_guard import unit_abilities

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=1)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    assert unit_abilities.arrival_distance(game, unit_d, unit_a, []) is None
    from app.models import DatasheetAbility

    model = await _model(session, d)
    model.abilities.append(DatasheetAbility(name="Death Approaches", description="x"))
    await session.commit()
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    game.phase = "movement"
    assert unit_abilities.arrival_distance(game, unit_d, unit_a, []) == 6.0


async def test_a_stratagem_selecting_an_enemy_unit_gives_it_an_effect(
    client: AsyncClient, session, tmp_path, monkeypatch
):
    from types import SimpleNamespace

    from app.combat_rules.rules import UnitEffect
    from app.seeds import stratagems as stratagem_seeds
    from app.services.in_game import stratagem_selections

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    config = {"enemy": {"range": 12.0}, "unit_effect": UnitEffect(afflicted=True, lasts="this turn")}
    monkeypatch.setattr(stratagem_seeds, "action_config", lambda name: config)
    stratagem = SimpleNamespace(name="Test Deluge", game_action=stratagem_selections.SELECT_ENEMY)
    player = next(p for p in game.players if p.seat == 2)
    choices = stratagem_selections.choices(game, player, stratagem, unit_d)
    assert [c.id for c in choices] == [unit_a.id]
    assert stratagem_selections.target_reason(game, player, stratagem, unit_d) is None
    use = SimpleNamespace(outcome_link=None)
    stratagem_selections.carry_out(game, player, stratagem, unit_d, unit_a.id, use)
    assert use.outcome_link.choice_id == unit_a.id
    assert unit_effects.afflicted_by(game, unit_a, 2)


async def test_putrefying_stink_stops_advances_nearby(client: AsyncClient, session, tmp_path):
    from app.models import DatasheetAbility
    from app.seeds.factions.death_guard import unit_abilities
    from app.services.in_game import movement

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    bases = list(movement._start_bases(game, unit_a).values())
    assert unit_abilities.advance_blockers(game, unit_a, bases) is None
    model = await _model(session, d)
    model.abilities.append(DatasheetAbility(name="Putrefying Stink", description="x"))
    await session.commit()
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    assert "Putrefying Stink" in unit_abilities.advance_blockers(game, unit_a, bases)
    if not movement._engaged_with_non_aircraft(game, unit_a):
        assert "advance" not in movement.allowed_kinds(game, unit_a)


async def _give(session, unit, name: str) -> None:
    from app.models import DatasheetAbility

    model = await _model(session, unit)
    model.abilities.append(DatasheetAbility(name=name, description="x"))
    await session.commit()


async def test_tactical_leader_discounts_only_core_stratagems(client: AsyncClient, session, tmp_path):
    from types import SimpleNamespace

    from app.services.in_game import game as game_service

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    await _give(session, d, "Tactical Leader (Once per battle round, per army)")
    game, _, unit_d = await _units(session, game_id, a, d)
    player = next(p for p in game.players if p.seat == 2)
    core, other = SimpleNamespace(is_core=True), SimpleNamespace(is_core=False)
    assert game_service.ability_discount(game, player, unit_d, core)[0] == 1
    assert game_service.ability_discount(game, player, unit_d, other) == (0, None)


def test_a_stratagem_its_text_limits_is_once_per_battle():
    from types import SimpleNamespace

    from app.services.in_game import game as game_service

    assert game_service._once_per_battle(
        SimpleNamespace(description="Effect: ... You can only use this Stratagem once per battle.")
    )
    assert not game_service._once_per_battle(SimpleNamespace(description="Effect: ..."))


async def test_shriekworm_familiar_is_free_once_per_battle_round(client: AsyncClient, session, tmp_path):
    from types import SimpleNamespace

    from app.engine.state import GameAbilityUse
    from app.services.in_game import game as game_service

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    await _give(session, d, "Shriekworm Familiar")
    game, _, unit_d = await _units(session, game_id, a, d)
    overwatch = SimpleNamespace(name="Fire Overwatch", cp=1)
    assert game_service.stratagem_cost(overwatch, unit_d, game) == (0, False)
    game.ability_uses.append(
        GameAbilityUse(
            seat=2, unit_id=unit_d.id, ability="Shriekworm Familiar",
            battle_round=game.battle_round, turn_seat=game.turn_seat,
        )
    )
    assert game_service.stratagem_cost(overwatch, unit_d, game) == (1, False)


async def test_enfeebling_miasma_makes_falling_back_a_desperate_escape(
    client: AsyncClient, session, tmp_path
):
    from app.services.in_game import movement
    from app.seeds.factions.death_guard import unit_abilities

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    game, unit_a, _ = await _units(session, game_id, a, d)
    assert not movement.desperate(game, unit_a, "fall_back")
    await _give(session, d, "Enfeebling Miasma (Aura)")
    game, unit_a, _ = await _units(session, game_id, a, d)
    assert unit_abilities.enfeebled(game, unit_a)
    assert movement.desperate(game, unit_a, "fall_back")
    assert not movement.desperate(game, unit_a, "normal")


async def test_bilemaw_blight_adds_range_to_plague_wind_in_its_shooting_phase(
    client: AsyncClient, session, tmp_path
):
    from types import SimpleNamespace

    from app.seeds.factions.death_guard import unit_abilities

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    await _give(session, d, "Bilemaw Blight")
    game, _, unit_d = await _units(session, game_id, a, d)
    wind, gun = SimpleNamespace(name="Plague Wind – witchfire"), SimpleNamespace(name="Boltgun")
    game.phase, game.turn_seat = "shooting", 2
    model = unit_d.unit_models[0]
    assert unit_abilities.range_bonus(game, unit_d, model, wind) == 12.0
    assert unit_abilities.range_bonus(game, unit_d, model, gun) == 0.0
    game.turn_seat = 1
    assert unit_abilities.range_bonus(game, unit_d, model, wind) == 0.0


async def test_stratagem_rules_eye_of_the_swarm_and_drawn_to_despair(
    client: AsyncClient, session, tmp_path, monkeypatch
):
    from app.combat_rules.effects import PISTOL, REROLL_FAILED_HITS
    from app.seeds.factions.death_guard import unit_abilities

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    assert unit_abilities.attack_rules(game, unit_d, unit_a) == []
    monkeypatch.setattr(unit_abilities, "_stratagem_on", lambda g, u, name: name == "Eye of the Swarm")
    effects = [e for r in unit_abilities.attack_rules(game, unit_d, unit_a) for e in r.effects]
    assert PISTOL in effects
    monkeypatch.setattr(unit_abilities, "_stratagem_on", lambda g, u, name: name == "Drawn to Despair")
    monkeypatch.setattr(unit_abilities, "_in_their_deployment_zone", lambda g, t: True)
    effects = [e for r in unit_abilities.attack_rules(game, unit_d, unit_a) for e in r.effects]
    assert REROLL_FAILED_HITS in effects


async def test_mireslick_failed_leadership_test_holds_a_unit_falling_back(
    client: AsyncClient, session, tmp_path, monkeypatch
):
    from app.seeds.factions.death_guard import unit_abilities
    from app.services.in_game import movement

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=0.5)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    monkeypatch.setattr(unit_abilities, "_stratagem_on", lambda g, u, name: name == "Mireslick" and u.id == unit_d.id)
    monkeypatch.setattr(unit_abilities, "_roll", lambda sides=6: 1)
    game.phase, game.turn_seat = "movement", 1
    assert not unit_abilities.selected_to_fall_back(game, unit_a)
    assert unit_abilities.held_in_place(game, unit_a)
    assert movement.allowed_kinds(game, unit_a) == []
    # (Asked again this phase: still held.)
    assert not unit_abilities.selected_to_fall_back(game, unit_a)


async def test_soulrot_flux_wounds_a_unit_falling_back(
    client: AsyncClient, session, tmp_path, monkeypatch
):
    from app.seeds.factions.death_guard import unit_abilities
    from app.services.in_game import casualties

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=0.5)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    monkeypatch.setattr(unit_abilities, "_stratagem_on", lambda g, u, name: name == "Soulrot Flux" and u.id == unit_d.id)
    monkeypatch.setattr(unit_abilities, "_roll", lambda sides=6: 1)
    game.phase, game.turn_seat = "movement", 1
    before = sum(casualties.wounds_remaining(game, unit_a).values())
    unit_abilities.selected_to_fall_back(game, unit_a)
    assert sum(casualties.wounds_remaining(game, unit_a).values()) == before - 1


async def test_undying_spite_and_boon_of_death_let_models_fight_on(
    client: AsyncClient, session, tmp_path, monkeypatch
):
    from app.seeds.factions.death_guard import unit_abilities
    from app.services.in_game import mission_state

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=1)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    game.phase = "fight"
    assert unit_abilities.fights_on_death(game, unit_d, unit_a) is None
    monkeypatch.setattr(unit_abilities, "_stratagem_on", lambda g, u, name: name == "Undying Spite")
    assert unit_abilities.fights_on_death(game, unit_d, unit_a) == 4
    monkeypatch.setattr(unit_abilities, "_stratagem_on", lambda g, u, name: False)
    await _give(session, d, "Lord of the Death Guard")
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    game.phase = "fight"
    assert unit_abilities.fights_on_death(game, unit_d, unit_a) == 2
    assert mission_state.shared_used(game, 2, "Lord of the Death Guard")


async def test_deadly_demise_in_a_game(client: AsyncClient, session, tmp_path, monkeypatch):
    from app.services import dice
    from app.services.in_game import casualties

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=2)
    await _give(session, d, "Deadly Demise 1")
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    monkeypatch.setattr(dice, "randint", lambda lo, hi: hi)
    before = sum(casualties.wounds_remaining(game, unit_a).values())
    model = unit_d.unit_models[0]
    casualties._lose(game, model, model.wounds)
    assert sum(casualties.wounds_remaining(game, unit_a).values()) == before - 1


async def test_a_leader_attached_during_the_battle_and_put_back(
    client: AsyncClient, session, tmp_path
):
    from app.engine import context, store
    from app.services.in_game import attachments

    units = {1: [("A", 1, {}), ("B", 1, {})], 2: [("D", 1, {})]}
    spots = {"A": (20, 38), "B": (30, 38), "D": (20, 4)}
    game, deployment_ = await _battle(client, session, tmp_path, units=units, spots=spots)
    a, b = _unit_named(deployment_, "A"), _unit_named(deployment_, "B")
    live = live_games.game(game["id"])
    leader = deployment.find_unit(live, a["unit_id"])
    bodyguard = deployment.find_unit(live, b["unit_id"])
    count = len(bodyguard.unit_models)
    with context.bound(store.get(game["id"])):
        attachments.attach(live, leader, bodyguard, "Mobile Vector")
        assert len(bodyguard.unit_models) == count + len(leader.unit_models)
        assert attachments.leading(bodyguard)
        live.attachments.clear()
        attachments.sync(live, context.catalog())
    assert len(bodyguard.unit_models) == count
    assert deployment.find_unit(live, a["unit_id"]) is leader


async def test_inflamed_reprisal_shoots_back_once_a_turn(client: AsyncClient, session, tmp_path):
    from app.engine.state import GameUnitShot
    from app.services.in_game import reactive_shots

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    await _give(session, d, "Lord of the Death Guard")
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    game.phase, game.turn_seat = "shooting", 1
    assert not [s for s in reactive_shots.available(game) if s.unit.id == unit_d.id]
    game.unit_shots.append(
        GameUnitShot(unit_id=unit_a.id, target_unit_id=unit_d.id, battle_round=game.battle_round, turn_seat=1)
    )
    shots = [s for s in reactive_shots.available(game) if s.unit.id == unit_d.id]
    assert [t.id for t in shots[0].targets] == [unit_a.id]
    reactive_shots.record(game, unit_d, shots[0].ability)
    assert reactive_shots.worsened_bs(game, unit_d) == 1
    assert not [s for s in reactive_shots.available(game) if s.unit.id == unit_d.id]


async def test_diseased_influence_offers_a_friendly_unit_a_move(client: AsyncClient, session, tmp_path):
    from app.engine.state import GameUnitMove
    from app.services.in_game import reactive_move

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    await _give(session, d, "Lord of the Death Guard")
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    game.phase, game.turn_seat = "movement", 1
    game.unit_moves.append(
        GameUnitMove(unit_id=unit_a.id, battle_round=game.battle_round, turn_seat=1, kind="normal", completed=True)
    )
    reactive_move.after_enemy_move(game, unit_a)
    record = reactive_move.offer(game, unit_d)
    assert record is not None and record.ability == "Lord of the Death Guard"
    assert reactive_move.reason(game, unit_d) is None
    assert reactive_move.roll(game, unit_d).roll == 5
