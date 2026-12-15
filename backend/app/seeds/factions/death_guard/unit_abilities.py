from __future__ import annotations

from app.engine.state import Game
from app.models import Unit, UnitModel
from app.seeds.factions.death_guard import contagion
from app.services.in_game import deployment
from app.services.in_game.deployment import TOLERANCE, gap
from app.services.list_building import enhancements as enhancement_rules

# Death Guard (and Plague Legions) abilities and enhancements in a game, where
# the engine asks - the rest are in datasheet_abilities.py's registries
# (activations, after-shooting effects, auras and so on):
#
# - Move: Sickening Vitality and Vile Vigour (+1" while leading), Deluge of
#   Nurgle (-2" for enemy units within 6").
# - OC: Deluge of Nurgle (-1), Extraction of Fresh Disease (+6 once its unit
#   has destroyed an enemy unit in melee).
# - Battle-shock and Leadership tests: Witherbone Pipes (+1 while leading
#   POXWALKERS), Tome of Bounteous Blessings (+1 for PLAGUE LEGIONS units
#   within 12").
# - Detection range: Plagueveil (-3").
# - Shooting it: Shroud of Disease and Helm of the Fly King (only from within
#   18").
# - Arriving by Deep Strike: Death Approaches (6" from Afflicted enemy units),
#   Beckoning Blight (6", PLAGUE LEGIONS wholly within 12" of the bearer).
# - After shooting: Metalophagic Infection, Spore-laced Shock Waves,
#   Explosive Blight, Curse of the Walking Pox.
# - After fighting: Lethal Ichor, Parasitic Woe-Reaper, Curse of the Walking
#   Pox.
# - End of a phase: Grotesque Regeneration, Unholy Resilience.
# - The Command phase: Sevenfold Chant, Tainted Narthecium (Needle of
#   Nurgle).

POXWALKERS = "POXWALKERS"
PLAGUE_LEGIONS = "PLAGUE LEGIONS"
DEATH_GUARD = "DEATH GUARD"

LEADING_MOVE = {"Sickening Vitality": 1, "Vile Vigour": 1}
ENEMY_AURA_MOVE = {"Deluge of Nurgle (Aura)": (6.0, -2)}
ENEMY_AURA_OC = {"Deluge of Nurgle (Aura)": (6.0, -1)}
EXTRACTION = "Extraction of Fresh Disease"
EXTRACTION_OC = 6
WITHERBONE_PIPES = "Witherbone Pipes"
TOME = "Tome of Bounteous Blessings"
TOME_RANGE = 12.0
PLAGUEVEIL = "Plagueveil"
TARGETING_RANGE = {"Shroud of Disease": 18.0, "Helm of the Fly King": 18.0}
DEATH_APPROACHES = "Death Approaches"
BECKONING_BLIGHT = "Beckoning Blight"
CLOSER_ARRIVAL = 6.0
METALOPHAGIC = "Metalophagic Infection"
SPORE_LACED = "Spore-laced Shock Waves"
PLAGUEBURST_MORTAR = "Plagueburst mortar"
EXPLOSIVE_BLIGHT = "Explosive Blight"
WALKING_POX = "Curse of the Walking Pox"
LETHAL_ICHOR = "Lethal Ichor"
WOE_REAPER = "Parasitic Woe-Reaper"
GROTESQUE_REGENERATION = "Grotesque Regeneration"
UNHOLY_RESILIENCE = "Unholy Resilience (Once per battle, per unit)"
SEVENFOLD_CHANT = "Sevenfold Chant"
TAINTED_NARTHECIUM = "Tainted Narthecium"
NEEDLE_OF_NURGLE = "Needle of Nurgle"

_DONE = "dg_done:"


def _keywords(unit: Unit) -> set[str]:
    return {k for m in unit.unit_models for k in enhancement_rules.model_keywords(unit, m)}


def _bases(game: Game, unit: Unit) -> list:
    placed = deployment.positions(game)
    return [
        deployment.base_at(m, placed[m.id].x, placed[m.id].y, placed[m.id].rotation)
        for m in deployment.models_on_battlefield(game, unit)
        if m.id in placed
    ]


def _base(game: Game, unit_model: UnitModel):
    p = deployment.positions(game).get(unit_model.id)
    return None if p is None else deployment.base_at(unit_model, p.x, p.y, p.rotation)


def _with(game: Game, unit: Unit, name: str) -> list[UnitModel]:
    # Its models on the battlefield with the ability (their own, or an
    # enhancement's).
    return [
        m
        for m in deployment.models_on_battlefield(game, unit)
        if name in enhancement_rules.model_ability_names(unit, m)
    ]


def _enemy_units(game: Game, unit: Unit) -> list[Unit]:
    seat = deployment.owner(game, unit).seat
    return [u for p in game.players if p.seat != seat for u in deployment.deployable_units(p)]


def _friendly_units(game: Game, unit: Unit) -> list[Unit]:
    return deployment.deployable_units(deployment.owner(game, unit))


def _once(game: Game, seat: int, key: str, unit_id: int = 0) -> bool:
    # Whether `key` has happened this phase (marking it if not).
    from app.services.in_game import mission_state

    kind = f"{_DONE}{key}@{game.phase}"
    if any(
        m.unit_id == unit_id and (m.battle_round, m.turn_seat) == (game.battle_round, game.turn_seat)
        for m in mission_state.marked(game, kind, seat)
    ):
        return True
    mission_state.mark(game, seat, kind, unit_id)
    return False


def _enemy_aura(game: Game, unit: Unit, config: dict) -> int:
    # What enemy auras reaching the unit add (each ability once).
    if game.status != "in_progress" or not config:
        return 0
    mine = _bases(game, unit)
    if not mine:
        return 0
    total = 0
    for name, (reach, amount) in config.items():
        if any(
            gap(_base(game, m), b) <= reach + TOLERANCE
            for enemy in _enemy_units(game, unit)
            for m in _with(game, enemy, name)
            for b in mine
        ):
            total += amount
    return total


# Enemy models can't start or end an Advance within this of the model.
ADVANCE_DENIAL = {"Putrefying Stink": 9.0}


def advance_blockers(game: Game, unit: Unit, bases: list) -> str | None:
    # What an Advance by the unit, its models at `bases`, would start or end
    # too close to (e.g. '9" of a model with Putrefying Stink'), if anything.
    if game.status != "in_progress" or not bases:
        return None
    for enemy in _enemy_units(game, unit):
        for name, reach in ADVANCE_DENIAL.items():
            for m in _with(game, enemy, name):
                source = _base(game, m)
                if source is not None and any(gap(source, b) <= reach + TOLERANCE for b in bases):
                    return f'{reach:g}" of a model with {name}'
    return None


# --- characteristics ---


def move_change(game: Game, unit: Unit) -> int:
    leading = sum(
        amount
        for name, amount in LEADING_MOVE.items()
        if any(enhancement_rules.is_leading(unit, m) for m in _with(game, unit, name))
    )
    return leading + _enemy_aura(game, unit, ENEMY_AURA_MOVE)


def oc_change(game: Game, unit: Unit, unit_model: UnitModel) -> int:
    total = _enemy_aura(game, unit, ENEMY_AURA_OC)
    if EXTRACTION in enhancement_rules.model_ability_names(unit, unit_model) and _destroyed_in_melee(
        game, unit
    ):
        total += EXTRACTION_OC
    return total


def _destroyed_in_melee(game: Game, unit: Unit) -> bool:
    return any(
        r.unit_destroyed and r.destroyed_by_unit_id == unit.id and r.phase == "fight"
        for r in game.models_destroyed
    )


def battle_shock_bonus(game: Game, unit: Unit) -> int:
    # What's added to its Battle-shock (and Leadership) tests.
    if game.status != "in_progress":
        return 0
    total = 0
    if POXWALKERS in _keywords(unit) and any(
        enhancement_rules.is_leading(unit, m) for m in _with(game, unit, WITHERBONE_PIPES)
    ):
        total += 1
    if PLAGUE_LEGIONS in _keywords(unit):
        mine = _bases(game, unit)
        if any(
            gap(_base(game, m), b) <= TOME_RANGE + TOLERANCE
            for other in _friendly_units(game, unit)
            for m in _with(game, other, TOME)
            for b in mine
        ):
            total += 1
    return total


AGGRAVUS_SPASMS = "Aggravus Spasms"


def detection_change(game: Game, unit: Unit) -> float:
    # Plagueveil: -3"; Aggravus Spasms (an enemy stratagem picked it): +6".
    from app.services.in_game import stratagem_effects

    change = -3.0 if PLAGUEVEIL in enhancement_rules.unit_ability_names(unit) else 0.0
    seat = deployment.owner(game, unit).seat
    for p in game.players:
        if p.seat != seat and any(
            u.stratagem.name == AGGRAVUS_SPASMS and u.choice_id == unit.id
            for u in stratagem_effects.uses_in_effect(game, p)
        ):
            change += 6.0
    return change


def targeting_range(unit: Unit) -> float | None:
    # How close an attacking model must be to shoot it, if an ability limits
    # it (Shroud of Disease, Helm of the Fly King: 18").
    names = enhancement_rules.unit_ability_names(unit) & set(TARGETING_RANGE)
    return min((TARGETING_RANGE[n] for n in names), default=None)


def arrival_distance(game: Game, unit: Unit, enemy: Unit, bases: list) -> float | None:
    # How far from the enemy unit's models the arriving unit (set up with
    # Deep Strike) must be, if one of its rules makes it closer than 8": Death
    # Approaches (from an Afflicted enemy unit), Beckoning Blight (a PLAGUE
    # LEGIONS unit wholly within 12" of the bearer).
    from app.services.in_game.regions import base_wholly_within_of

    names = enhancement_rules.unit_ability_names(unit)
    seat = deployment.owner(game, unit).seat
    if DEATH_APPROACHES in names and game.phase == "movement" and contagion.afflicted_by(game, enemy, seat):
        return CLOSER_ARRIVAL
    if PLAGUE_LEGIONS in _keywords(unit):
        bearers = [
            _base(game, m)
            for other in _friendly_units(game, unit)
            for m in _with(game, other, BECKONING_BLIGHT)
        ]
        if bearers and bases and all(base_wholly_within_of(b, bearers, 12.0) for b in bases):
            return CLOSER_ARRIVAL
    return None


# --- after attacks ---


def _roll(sides: int = 6) -> int:
    from app.services import dice

    return dice.randint(1, sides)


def _d3() -> int:
    from app.services.combat import roll_dice

    return roll_dice("D3")


def _return_models(game: Game, unit: Unit, count: int, keyword: str | None = None) -> int:
    # Up to `count` of the unit's destroyed models (with `keyword`) return,
    # each with its full wounds - set up by their player (see heal.py).
    from app.services.in_game import casualties

    records = casualties.damage(game)
    returned = 0
    for m in deployment.unit_models(unit):
        if returned >= count:
            break
        record = records.get(m.id)
        if record is None or not record.destroyed:
            continue
        if keyword is not None and keyword not in enhancement_rules.model_keywords(unit, m):
            continue
        if "CHARACTER" in enhancement_rules.model_keywords(unit, m):
            continue
        record.destroyed = False
        record.wounds_lost = 0
        returned += 1
    return returned


def _heal_one(game: Game, unit: Unit, wounds: int) -> None:
    # Its most hurt model on the battlefield regains up to `wounds`.
    from app.services.in_game import casualties

    records = casualties.damage(game)
    hurt = [
        records[m.id]
        for m in deployment.models_on_battlefield(game, unit)
        if m.id in records and not records[m.id].destroyed and records[m.id].wounds_lost > 0
    ]
    if hurt:
        worst = max(hurt, key=lambda r: r.wounds_lost)
        worst.wounds_lost = max(0, worst.wounds_lost - wounds)


def after_shooting(
    game: Game, unit: Unit, target: Unit, weapon_hits: dict[str, int], models_destroyed: int,
    target_destroyed: bool, last_bases: list,
) -> None:
    from app.services.in_game import casualties, unit_effects

    seat = deployment.owner(game, unit).seat
    names = enhancement_rules.unit_ability_names(unit)
    target_keywords = _keywords(target)
    afflicted = contagion.afflicted_by(game, target, seat)
    hit = sum(weapon_hits.values()) > 0
    if METALOPHAGIC in names and hit and target_keywords & {"MONSTER", "VEHICLE"}:
        if _roll() + (1 if afflicted else 0) >= 5 and deployment.models_on_battlefield(game, target):
            casualties.mortal_wounds(game, target, _d3(), destroyed_by=unit)
    if SPORE_LACED in names and any(
        n.lower().startswith(PLAGUEBURST_MORTAR.lower()) for n in weapon_hits
    ):
        struck = []
        near = [
            e
            for e in _enemy_units(game, unit)
            if e.id == target.id
            or any(gap(a, b) <= 3.0 + TOLERANCE for a in _bases(game, e) for b in _bases(game, target))
        ]
        for e in near:
            if not deployment.models_on_battlefield(game, e):
                continue
            if _roll() + (1 if contagion.afflicted_by(game, e, seat) else 0) >= 6:
                struck.append(e)
        for e in struck:
            casualties.mortal_wounds(game, e, _d3(), destroyed_by=unit)
    if EXPLOSIVE_BLIGHT in names and target_destroyed and last_bases:
        if _roll() + (1 if afflicted else 0) >= 5:
            from app.combat_rules.rules import UnitEffect

            for e in _enemy_units(game, unit):
                if any(gap(a, b) <= 6.0 + TOLERANCE for a in _bases(game, e) for b in last_bases):
                    unit_effects.apply_effect(
                        game, e, EXPLOSIVE_BLIGHT, UnitEffect(afflicted=True, lasts="my next turn"),
                        source_unit=unit,
                    )
    walking_pox(game, unit, target, models_destroyed)


def walking_pox(game: Game, unit: Unit, target: Unit, models_destroyed: int) -> None:
    # Curse of the Walking Pox: a destroyed POXWALKER model returns for each
    # enemy model (not a MONSTER or VEHICLE) its attacks destroyed.
    if models_destroyed <= 0 or WALKING_POX not in enhancement_rules.unit_ability_names(unit):
        return
    if _keywords(target) & {"MONSTER", "VEHICLE"}:
        return
    _return_models(game, unit, models_destroyed, POXWALKERS)


def after_fighting(game: Game, unit: Unit, results: list) -> None:
    # The unit fought: each (defender, combat result).
    from app.services.in_game import casualties

    for defender, combat in results:
        walking_pox(game, unit, defender, combat.models_destroyed)
        if LETHAL_ICHOR in enhancement_rules.unit_ability_names(defender):
            # (Each attack allocated to one of its models: each wound scored.)
            allocated = min(6, combat.wounds)
            wounds = sum(1 for _ in range(allocated) if _roll() >= 4)
            if wounds and deployment.models_on_battlefield(game, unit):
                casualties.mortal_wounds(game, unit, wounds, destroyed_by=defender)
    if WOE_REAPER in enhancement_rules.unit_ability_names(unit) and deployment.models_on_battlefield(game, unit):
        _heal_one(game, unit, _d3())


# --- the end of a phase ---


def phase_end(game: Game) -> None:
    from app.services.in_game import casualties

    if game.status != "in_progress":
        return
    records = casualties.damage(game)
    for player in game.players:
        if _once(game, player.seat, "phase_end"):
            continue
        for unit in deployment.deployable_units(player):
            # Grotesque Regeneration: Beasts of Nurgle that lost wounds regain
            # them all.
            if GROTESQUE_REGENERATION in enhancement_rules.unit_ability_names(unit):
                for m in deployment.models_on_battlefield(game, unit):
                    record = records.get(m.id)
                    if record is not None and not record.destroyed:
                        record.wounds_lost = 0
            _unholy_resilience(game, player.seat, unit, records)


def _unholy_resilience(game: Game, seat: int, unit: Unit, records) -> None:
    # Once per battle per unit: a model with it destroyed this phase - on a
    # 2+, it's set back up with 3 wounds left.
    from app.services.in_game import mission_state

    kind = f"{_DONE}{UNHOLY_RESILIENCE}"
    if any(m.unit_id == unit.id for m in mission_state.marked(game, kind, seat)):
        return
    for r in game.models_destroyed:
        if r.unit_id != unit.id or (r.battle_round, r.turn_seat, r.phase) != (
            game.battle_round, game.turn_seat, game.phase
        ):
            continue
        model = next((m for m in unit.unit_models if m.id == r.unit_model_id), None)
        if model is None or UNHOLY_RESILIENCE not in {a.name for a in model.model.abilities}:
            continue
        record = records.get(model.id)
        if record is None or not record.destroyed:
            continue
        mission_state.mark(game, seat, kind, unit.id)
        if _roll() >= 2:
            record.destroyed = False
            record.wounds_lost = max(0, model.wounds - 3)
        return


# --- the Command phase ---


def command_phase_start(game: Game) -> None:
    from app.services.in_game import command_points

    player = next(p for p in game.players if p.seat == game.turn_seat)
    if _once(game, player.seat, "command_start"):
        return
    for unit in deployment.deployable_units(player):
        if _with(game, unit, SEVENFOLD_CHANT) and _roll() + _roll() >= 7:
            command_points.gain(game, player)
        narthecium = [
            m for m in _with(game, unit, TAINTED_NARTHECIUM) if enhancement_rules.is_leading(unit, m)
        ]
        if narthecium:
            needle = any(
                m.enhancement is not None and m.enhancement.name == NEEDLE_OF_NURGLE
                for m in narthecium
            )
            _return_models(game, unit, _d3() if needle else 1)


# --- moving: Falling Back ---

ENFEEBLING_MIASMA = "Enfeebling Miasma (Aura)"
ENFEEBLING_RANGE = 6.0
SOULROT_FLUX = "Soulrot Flux"
MIRESLICK = "Mireslick"
HELD = "dg_held_in_place"
BIG = {"MONSTER", "VEHICLE"}


def enfeebled(game: Game, unit: Unit) -> bool:
    # Enfeebling Miasma: the unit (not a MONSTER or VEHICLE) is within 6" of
    # an enemy model with it - Falling Back, its models take Desperate Escape
    # tests.
    if game.status != "in_progress" or _keywords(unit) & BIG:
        return False
    mine = _bases(game, unit)
    return any(
        gap(_base(game, m), b) <= ENFEEBLING_RANGE + TOLERANCE
        for enemy in _enemy_units(game, unit)
        for m in _with(game, enemy, ENFEEBLING_MIASMA)
        for b in mine
    )


def desperate_penalty(game: Game, unit: Unit) -> int:
    # What's subtracted from its Desperate Escape tests (Enfeebling Miasma:
    # 1, while it's Battle-shocked).
    from app.services.in_game import battle_shock

    return 1 if enfeebled(game, unit) and battle_shock.is_battle_shocked(game, unit) else 0


def _engaged_with(game: Game, unit: Unit, other: Unit) -> bool:
    return any(
        gap(a, b) <= 2.0 + TOLERANCE for a in _bases(game, unit) for b in _bases(game, other)
    )


def _stratagem_on(game: Game, unit: Unit, name: str) -> bool:
    from app.services.in_game import stratagem_selections

    return stratagem_selections.in_effect(game, unit, name)


def held_in_place(game: Game, unit: Unit) -> bool:
    # Whether a failed test means it Remains Stationary this phase
    # (Mireslick).
    from app.services.in_game import mission_state

    return any(
        m.unit_id == unit.id
        and (m.battle_round, m.turn_seat) == (game.battle_round, game.turn_seat)
        for m in mission_state.marked(game, f"{HELD}@{game.phase}", deployment.owner(game, unit).seat)
    )


def selected_to_fall_back(game: Game, unit: Unit) -> bool:
    # The unit's selected to Fall Back (the first time this phase): enemy
    # CONTAGION ENGINE units with Soulrot Flux it's engaged with inflict mortal
    # wounds (a D6: 1 - 1, 2-5 - D3, 6 - 3); enemy units with Mireslick make it
    # take a Leadership test, and if it fails it Remains Stationary instead.
    # Whether it can still make the move.
    from app.services.in_game import battle_shock, casualties, mission_state

    seat = deployment.owner(game, unit).seat
    if _once(game, seat, "fall_back_selected", unit.id):
        return not held_in_place(game, unit)
    engaged = [e for e in _enemy_units(game, unit) if _engaged_with(game, unit, e)]
    for enemy in engaged:
        if _stratagem_on(game, enemy, SOULROT_FLUX) and deployment.models_on_battlefield(game, unit):
            roll = _roll()
            wounds = 1 if roll == 1 else 3 if roll == 6 else _d3()
            casualties.mortal_wounds(game, unit, wounds, destroyed_by=enemy)
    if not deployment.models_on_battlefield(game, unit):
        return False
    if not _keywords(unit) & BIG and any(_stratagem_on(game, e, MIRESLICK) for e in engaged):
        if _roll() + _roll() < battle_shock.needed(game, unit):
            mission_state.mark(game, seat, f"{HELD}@{game.phase}", unit.id)
            return False
    return True


# --- shooting ---

PLAGUE_WIND = "plague wind"
BILEMAW_BLIGHT = "Bilemaw Blight"
BILEMAW_RANGE = 12.0
SORROWSYPHON = "Sorrowsyphon"
TENDRILOUS = "Tendrilous Emissions"
TENDRILOUS_RANGE = 3.0
EYE_OF_THE_SWARM = "Eye of the Swarm"
ALL_IS_ROT = "All Is Rot"
SIMULTANEOUS_CONTAMINATION = "Simultaneous Contamination"
DRAWN_TO_DESPAIR = "Drawn to Despair"
CLUTCHING_CORRUPTION = "Clutching Corruption"


def range_bonus(game: Game, unit: Unit, unit_model: UnitModel, weapon) -> float:
    # What's added to the weapon's Range for the model now (Bilemaw Blight:
    # 12" for its Plague Wind, in its player's Shooting phase).
    if game.status != "in_progress" or game.phase != "shooting":
        return 0.0
    if game.turn_seat != deployment.owner(game, unit).seat:
        return 0.0
    if not str(getattr(weapon, "name", "")).lower().startswith(PLAGUE_WIND):
        return 0.0
    if BILEMAW_BLIGHT in enhancement_rules.model_ability_names(unit, unit_model):
        return BILEMAW_RANGE
    return 0.0


def close_quarters_unit(game: Game, unit: Unit) -> bool:
    # Whether every ranged weapon of the unit has [CLOSE-QUARTERS] now (Eye
    # of the Swarm).
    return game.status == "in_progress" and _stratagem_on(game, unit, EYE_OF_THE_SWARM)


def ignores_engagement(game: Game, unit: Unit) -> bool:
    # Whether enemy units aren't within Engagement Range of it for selecting
    # targets of ranged weapons now (All Is Rot).
    return game.status == "in_progress" and _stratagem_on(game, unit, ALL_IS_ROT)


def shoots_after_action(game: Game, unit: Unit) -> bool:
    # Whether an action it started doesn't stop it shooting (Simultaneous
    # Contamination).
    return game.status == "in_progress" and _stratagem_on(game, unit, SIMULTANEOUS_CONTAMINATION)


def _in_their_deployment_zone(game: Game, target: Unit) -> bool:
    from app.services.in_game import regions

    zone = regions.deployment_zone(game, deployment.owner(game, target).seat)
    return zone is not None and regions.unit_within(game, target, zone)


def attack_rules(game: Game, attacker: Unit, target: Unit) -> list:
    # Rules for the attacker's attacks on the target from Death Guard
    # abilities and stratagems the calculator can't judge alone:
    # Tendrilous Emissions (a friendly DEATH GUARD VEHICLE within 3" of the
    # bearer, at a target the bearer can see: re-roll a Wound roll of 1),
    # Drawn to Despair (re-roll the Hit roll against a target, not AIRCRAFT,
    # in its player's deployment zone), Clutching Corruption (re-roll the Hit
    # roll against a target engaged with a friendly PLAGUE LEGIONS unit), Eye
    # of the Swarm (ranged weapons with [CLOSE-QUARTERS]), Inflamed Reprisal
    # (a worse Ballistic Skill).
    from app.combat_rules import Rule
    from app.combat_rules.conditions import ALWAYS, RANGED_ATTACK, RANGED_WEAPON
    from app.combat_rules.effects import (
        PISTOL, REROLL_FAILED_HITS, REROLL_WOUND_ONES, WORSE_RANGED_SKILL,
    )
    from app.services.in_game import reactive_shots

    if game.status != "in_progress":
        return []
    rules = []
    keywords = _keywords(attacker)
    if {DEATH_GUARD, "VEHICLE"} <= keywords and game.phase == "shooting":
        from app.seeds.factions.adepta_sororitas.unit_abilities import visible_enemies

        mine = _bases(game, attacker)
        for friend in _friendly_units(game, attacker):
            bearers = [_base(game, m) for m in _with(game, friend, TENDRILOUS)]
            if not any(gap(b, o) <= TENDRILOUS_RANGE + TOLERANCE for b in bearers for o in mine):
                continue
            if target.id in {u.id for u in visible_enemies(game, friend, 1000.0)}:
                rules.append(Rule(conditions=(RANGED_ATTACK,), effects=(REROLL_WOUND_ONES,)))
                break
    if _stratagem_on(game, attacker, DRAWN_TO_DESPAIR) and "AIRCRAFT" not in _keywords(target):
        if _in_their_deployment_zone(game, target):
            rules.append(Rule(conditions=(ALWAYS,), effects=(REROLL_FAILED_HITS,)))
    if _stratagem_on(game, attacker, CLUTCHING_CORRUPTION) and any(
        PLAGUE_LEGIONS in _keywords(f) and _engaged_with(game, f, target)
        for f in _friendly_units(game, attacker)
    ):
        rules.append(Rule(conditions=(ALWAYS,), effects=(REROLL_FAILED_HITS,)))
    if close_quarters_unit(game, attacker):
        rules.append(Rule(conditions=(RANGED_WEAPON,), effects=(PISTOL,)))
    if reactive_shots.worsened_bs(game, attacker):
        rules.append(Rule(conditions=(RANGED_ATTACK,), effects=(WORSE_RANGED_SKILL,)))
    return rules


def after_attack(game: Game, unit: Unit, target: Unit, combat, weapons: set[str]) -> None:
    # After the unit's attacks on the target (shooting or fighting):
    # Sorrowsyphon (its Plague Wind fired: D3 Bodyguard models of its unit
    # destroyed); All Is Rot (each wound the target's models lost while it's
    # engaged with an enemy unit under it: on a 5+, that unit suffers 1
    # mortal wound).
    from app.services.in_game import casualties

    if any(w.lower().startswith(PLAGUE_WIND) for w in weapons) and _with(game, unit, SORROWSYPHON):
        bodyguard = [
            m
            for m in deployment.models_on_battlefield(game, unit)
            if "CHARACTER" not in enhancement_rules.model_keywords(unit, m)
        ]
        left = casualties.wounds_remaining(game, unit)
        for m in sorted(bodyguard, key=lambda m: m.id)[: _d3()]:
            casualties._lose(game, m, left.get(m.id, m.wounds))
    lost = getattr(combat, "total_damage", 0) or 0
    if lost <= 0:
        return
    for rotting in _enemy_units(game, target):
        if not _stratagem_on(game, rotting, ALL_IS_ROT) or not _engaged_with(game, rotting, target):
            continue
        wounds = sum(1 for _ in range(lost) if _roll() >= 5)
        if wounds and deployment.models_on_battlefield(game, rotting):
            casualties.mortal_wounds(game, rotting, wounds)


# --- fighting ---

GRIP_OF_THE_WALKING_POX = "Grip of the Walking Pox"
UNDYING_SPITE = "Undying Spite"
UNDYING_SPITE_ON = 4
LORD_OF_THE_DEATH_GUARD = "Lord of the Death Guard"
BOON_OF_DEATH_RANGE = 6.0
BOON_OF_DEATH_ON = 2
BOON = "dg_boon_of_death"


def after_attacked(game: Game, attacker: Unit, defender: Unit, models_destroyed: int) -> None:
    # The attacking unit has fought the defender: Grip of the Walking Pox
    # (on it): a D6 for each of its models destroyed, each 6 a mortal wound
    # to the attacker - and if it's still on the battlefield, the models
    # that destroys count for its Curse of the Walking Pox.
    from app.services.in_game import casualties

    if models_destroyed <= 0 or not _stratagem_on(game, defender, GRIP_OF_THE_WALKING_POX):
        return
    wounds = sum(1 for _ in range(models_destroyed) if _roll() == 6)
    if not wounds or not deployment.models_on_battlefield(game, attacker):
        return
    before = len(deployment.models_on_battlefield(game, attacker))
    casualties.mortal_wounds(game, attacker, wounds, destroyed_by=defender)
    killed = before - len(deployment.models_on_battlefield(game, attacker))
    if killed and deployment.models_on_battlefield(game, defender):
        walking_pox(game, defender, attacker, killed)


def fights_on_death(game: Game, unit: Unit, destroyed_by: Unit | None) -> int | None:
    # What a destroyed model of the unit (that hasn't fought this phase)
    # needs on a D6 to stay and fight, if anything does: Undying Spite (4+,
    # on it) or Boon of Death (Lord of the Death Guard: a DEATH GUARD unit
    # within 6" of Mortarion, a model destroyed by a melee attack - 2+;
    # Mortarion's player uses it as it happens, once a turn for one of its
    # Lord of the Death Guard abilities).
    from app.services.in_game import mission_state

    if game.phase != "fight":
        return None
    needed = []
    if _stratagem_on(game, unit, UNDYING_SPITE):
        needed.append(UNDYING_SPITE_ON)
    seat = deployment.owner(game, unit).seat
    boon_kind = f"{BOON}@{game.phase}"
    boon = any(
        m.unit_id == unit.id and (m.battle_round, m.turn_seat) == (game.battle_round, game.turn_seat)
        for m in mission_state.marked(game, boon_kind, seat)
    )
    if not boon and destroyed_by is not None and DEATH_GUARD in _keywords(unit):
        if not mission_state.shared_used(game, seat, LORD_OF_THE_DEATH_GUARD):
            mine = _bases(game, unit)
            if any(
                gap(_base(game, m), b) <= BOON_OF_DEATH_RANGE + TOLERANCE
                for friend in _friendly_units(game, unit)
                for m in _with(game, friend, LORD_OF_THE_DEATH_GUARD)
                for b in mine
            ):
                mission_state.use_shared(game, seat, LORD_OF_THE_DEATH_GUARD, unit.id)
                mission_state.mark(game, seat, boon_kind, unit.id)
                boon = True
    if boon and destroyed_by is not None:
        needed.append(BOON_OF_DEATH_ON)
    return min(needed) if needed else None


# --- Shambling Wall ---

SHAMBLING_WALL = "Shambling Wall"


def shambling_wall(game: Game, attacker: Unit, target: Unit):
    # Shambling Wall on the target: at the end of the Wound Rolls step, each
    # wound (the attacking player's choice - here, in order) ends its attack
    # sequence and destroys as many models of the friendly POXWALKERS unit
    # within 3" (visible to the attacker) as its Damage - until that unit's
    # destroyed. A function taking the wounds [(attack, fired)] and giving
    # back those left - or None.
    from app.seeds.factions.adepta_sororitas.unit_abilities import visible_enemies
    from app.services.combat import roll_dice
    from app.services.in_game import casualties, stratagem_selections

    if game.phase != "shooting" or not _stratagem_on(game, target, SHAMBLING_WALL):
        return None
    seen = {u.id for u in visible_enemies(game, attacker, 1000.0)}
    walls = [u for u in stratagem_selections.poxwalker_wall(game, target) if u.id in seen]
    if not walls:
        return None
    wall = walls[0]

    def sink(wounds: list) -> list:
        left = []
        for attack, fired in wounds:
            models = deployment.models_on_battlefield(game, wall)
            if not models:
                left.append((attack, fired))
                continue
            damage = attack.get("fixed_damage") or roll_dice(str(fired["weapon"].damage or 1))
            remaining = casualties.wounds_remaining(game, wall)
            for m in sorted(models, key=lambda m: m.id)[: max(1, damage)]:
                casualties._lose(game, m, remaining.get(m.id, m.wounds), attacker)
        return left

    return sink


# --- Battle-shock tests ---


def test_passed(game: Game, unit: Unit) -> None:
    # The unit passed a Battle-shock test: Tome of Bounteous Blessings (a
    # PLAGUE LEGIONS unit within 12" of the bearer) - one of its models
    # regains up to D3 lost wounds, or a BATTLELINE unit gets up to D3
    # destroyed models back.
    if PLAGUE_LEGIONS not in _keywords(unit):
        return
    mine = _bases(game, unit)
    if not any(
        gap(_base(game, m), b) <= TOME_RANGE + TOLERANCE
        for friend in _friendly_units(game, unit)
        for m in _with(game, friend, TOME)
        for b in mine
    ):
        return
    if "BATTLELINE" in _keywords(unit):
        _return_models(game, unit, _d3())
    else:
        _heal_one(game, unit, _d3())


# --- Deadly Demise: Putrid Detonation ---

PUTRID_DETONATION = "Putrid Detonation"


def putrid_detonation(game: Game, unit: Unit, unit_model: UnitModel) -> bool:
    # A model with Deadly Demise is destroyed: its player can use Putrid
    # Detonation (a DEATH GUARD VEHICLE or MONSTER model) - its mortal wounds
    # inflicted without the roll. Asked during an attack (see
    # attack_decisions.offer_stratagem). Whether they did.
    from app.engine import context
    from app.services.in_game import attack_decisions
    from app.services.in_game import game as game_service

    decisions = attack_decisions.current()
    if decisions is None:
        return False
    keywords = enhancement_rules.model_keywords(unit, unit_model)
    if DEATH_GUARD not in keywords or not keywords & BIG:
        return False
    stratagem = next(
        (s for s in context.catalog().all("Stratagem") if s.name == PUTRID_DETONATION), None
    )
    if stratagem is None:
        return False
    player = deployment.owner(game, unit)
    if game_service._unavailable(game, player, stratagem, 0, unit, in_attack=True) is not None:
        return False
    return decisions.offer_stratagem(
        unit, stratagem, f"{unit_model.model.name} is destroyed: use Putrid Detonation?"
    )


def detonation_struck(game: Game, unit: Unit, struck: Unit) -> None:
    # An enemy unit suffered Putrid Detonation's mortal wounds: Afflicted
    # until the start of its player's next turn.
    from app.combat_rules.rules import UnitEffect
    from app.services.in_game import unit_effects

    seat = deployment.owner(game, unit).seat
    if deployment.owner(game, struck).seat == seat:
        return
    lasts = "my next turn" if game.turn_seat == seat else "this turn"
    unit_effects.apply_effect(
        game, struck, PUTRID_DETONATION, UnitEffect(afflicted=True, lasts=lasts), source_unit=unit
    )
