from types import SimpleNamespace

from httpx import AsyncClient

from app.models import DatasheetAbility
from app.seeds import datasheet_abilities as ability_seeds
from app.seeds.factions.adeptus_mechanicus.datasheet_abilities import (
    AUTOSERMON,
    BENEDICTIONS,
    CITATION_IN_SAVAGERY,
    PANEGYRIC_PROCESSION,
)
from app.services import combat
from app.services.in_game import activations, battle_shock, mission_state, stratagem_selections, unit_effects
from tests.test_combat import _keyword, _model, _scripted, _unit, _unit_model, _weapon
from tests.test_death_guard_games import _game, _give, _units

# The Data-Psalm Conclave detachment (Adeptus Mechanicus): Benedictions of the
# Omnissiah, its enhancements and its stratagems - in the calculator and in a
# game.


def _shoot(attacker_keywords, rules, half_range, target):
    weapon = _weapon(attacks="1", skill=3, strength=10, ap=0, damage="1", weapon_type="ranged")
    weapon.id = 1
    attacker = _unit([_unit_model(_model(keywords=[_keyword(k) for k in attacker_keywords]), [weapon])])
    defender = _unit([_unit_model(target, [])])
    return combat.resolve_combat(
        attacker, defender, {weapon.id},
        in_engagement_range=False, visible=True, in_range=True, in_cover=False,
        half_range=half_range, moved_less_than_3=False, advanced=False, attacker_rules=rules,
    )


def test_panegyric_procession_improves_ap_for_cult_mechanicus_within_half_range(monkeypatch):
    rules = list(ability_seeds.OPTIONS[BENEDICTIONS][PANEGYRIC_PROCESSION].rules)
    # Hit 6, wound 6, save 4: a 4+ save holds at AP0, fails at AP-1.
    for keywords, half_range, damage in (
        (["CULT MECHANICUS"], True, 1),
        (["CULT MECHANICUS"], False, 0),
        ([], True, 0),
    ):
        _scripted(monkeypatch, [6, 6, 4])
        target = _model(toughness=1, wounds=10, save=4)
        assert _shoot(keywords, rules, half_range, target).total_damage == damage


def test_mantle_of_the_gnosticarch_makes_attacks_on_its_bearer_damage_1(monkeypatch):
    rules = list(ability_seeds.RULES["Mantle of the Gnosticarch"])
    weapon = _weapon(attacks="1", skill=3, strength=10, ap=0, damage="3", weapon_type="ranged")
    weapon.id = 1
    for abilities, damage in (([DatasheetAbility(name="Mantle of the Gnosticarch")], 1), ([], 3)):
        _scripted(monkeypatch, [6, 6, 1])
        attacker = _unit([_unit_model(_model(), [weapon])])
        bearer = _model(toughness=1, wounds=10, save=7, abilities=abilities)
        defender = _unit([_unit_model(bearer, [])])
        result = combat.resolve_combat(
            attacker, defender, {weapon.id},
            in_engagement_range=False, visible=True, in_range=True, in_cover=False,
            half_range=False, moved_less_than_3=False, advanced=False, defender_rules=rules,
        )
        assert result.total_damage == damage


def test_citation_in_savagery_is_one_benediction_option():
    assert set(ability_seeds.OPTIONS[BENEDICTIONS]) >= {PANEGYRIC_PROCESSION, CITATION_IN_SAVAGERY}


async def test_a_benediction_lasts_the_battle_for_its_army(client: AsyncClient, session, tmp_path):
    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    mission_state.mark(game, 2, f"{activations.OPTION}{BENEDICTIONS}:{PANEGYRIC_PROCESSION}", unit_d.id)
    game.battle_round = 4
    assert activations.lasting_options(game, unit_d) == [PANEGYRIC_PROCESSION]
    assert activations.lasting_options(game, unit_a) == []


async def test_data_blessed_autosermon_adds_the_other_benediction_until_its_next_command_phase(
    client: AsyncClient, session, tmp_path
):
    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    await _give(session, d, AUTOSERMON)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    game.phase, game.turn_seat, game.first_seat = "command", 2, 2

    def autosermon():
        return next(
            x for x in activations.available(game, 2, steps=False)
            if x.ability == AUTOSERMON and x.unit.id == unit_d.id
        )

    # (Not before the army has selected one.)
    assert autosermon().reason is not None
    mission_state.mark(game, 2, f"{activations.OPTION}{BENEDICTIONS}:{PANEGYRIC_PROCESSION}", unit_d.id)
    found = autosermon()
    assert found.reason is None and found.options == [CITATION_IN_SAVAGERY]
    activations.EFFECTS["option"](game, found, None, CITATION_IN_SAVAGERY)
    assert CITATION_IN_SAVAGERY in activations.lasting_options(game, unit_d)
    # Through the opponent's next turn; gone at the start of its own next one.
    game.turn_seat = 1
    assert CITATION_IN_SAVAGERY in activations.lasting_options(game, unit_d)
    game.battle_round, game.turn_seat = game.battle_round + 1, 2
    assert CITATION_IN_SAVAGERY not in activations.lasting_options(game, unit_d)
    assert PANEGYRIC_PROCESSION in activations.lasting_options(game, unit_d)


async def test_mechanicus_locum_sets_leadership_6(client: AsyncClient, session, tmp_path):
    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    game, _, unit_d = await _units(session, game_id, a, d)
    before = battle_shock.leadership(unit_d)
    await _give(session, d, "Mechanicus Locum")
    game, _, unit_d = await _units(session, game_id, a, d)
    assert battle_shock.leadership(unit_d) == min(before, 6)


async def test_tribute_of_emphatic_veneration_failed_test_is_minus_one_to_hit(
    client: AsyncClient, session, tmp_path
):
    game_id, a, d, _ = await _game(client, session, tmp_path, gap=5)
    game, unit_a, _ = await _units(session, game_id, a, d)
    stratagem_selections.test_failed(game, unit_a, "Battle-shock step")
    assert not any(e.hit for e in unit_effects.active(game, unit_a))
    stratagem_selections.test_failed(game, unit_a, "Tribute of Emphatic Veneration")
    assert any(e.hit == -1 for e in unit_effects.active(game, unit_a))


async def test_verse_of_vengeance_lets_models_fight_on_a_4(
    client: AsyncClient, session, tmp_path, monkeypatch
):
    from app.services.in_game import stratagem_effects

    game_id, a, d, _ = await _game(client, session, tmp_path, gap=1)
    game, _, unit_d = await _units(session, game_id, a, d)
    assert stratagem_selections.fights_on_death(game, unit_d) is None
    use = SimpleNamespace(target_unit_id=unit_d.id, stratagem=SimpleNamespace(name="Verse of Vengeance"))
    monkeypatch.setattr(stratagem_effects, "uses_in_effect", lambda g, p: [use])
    assert stratagem_selections.fights_on_death(game, unit_d) == 4


async def test_litany_of_the_electromancer_wounds_enemy_units_nearby(
    client: AsyncClient, session, tmp_path, monkeypatch
):
    from app.services import dice
    from app.services.in_game import casualties
    from tests.test_death_guard_games import GAP
    from tests.test_shooting import _place

    how = {"range": 6.0, "keywords": (), "on": 5, "bonus_keywords": ("ELECTRO-PRIEST",), "wounds": 3}
    game_id, a, d, _ = await _game(client, session, tmp_path, gap=10)
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    # (Out of range: nothing.)
    assert stratagem_selections._near_mortals(game, unit_d, how) == ["no enemy unit was in range"]
    await _place(session, a, [(20, 20 + GAP + 3)])
    game, unit_a, unit_d = await _units(session, game_id, a, d)
    before = sum(casualties.wounds_remaining(game, unit_a).values())
    monkeypatch.setattr(dice, "randint", lambda lo, hi: hi)
    notes = stratagem_selections._near_mortals(game, unit_d, how)
    assert "mortal wounds" in notes[0]
    assert sum(casualties.wounds_remaining(game, unit_a).values()) < before
