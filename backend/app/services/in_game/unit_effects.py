from __future__ import annotations

from app.engine.state import Game, GameUnitEffect
from app.models import Unit
from app.services.in_game import deployment

# What abilities do to units for a while, in a game - e.g. Electro-shock: the
# enemy unit it shoots is shocked until the end of its next turn, -2" Move
# and -2 to its Advance and Charge rolls; Shattered Defences: friendly
# ADEPTUS ASTARTES units' ranged attacks against the MONSTER or VEHICLE it hit
# have +1 AP (see datasheet_abilities AFTER_SHOOTING_EFFECTS). An effect lasts until the end of a turn - turns
# counted one after another through the battle (see turn_index); the same
# ability's effect again on a unit replaces it, different abilities' add up.


def turn_index(game: Game, battle_round: int | None = None, turn_seat: int | None = None) -> int:
    # The turns in order: each battle round's first player's, then the
    # other's. (Now, by default.)
    battle_round = game.battle_round if battle_round is None else battle_round
    turn_seat = game.turn_seat if turn_seat is None else turn_seat
    return battle_round * 2 + (0 if turn_seat == game.first_seat else 1)


def until_their_next_turn(game: Game) -> int:
    # The end of the next turn of the player whose turn it isn't - the next
    # turn (turns alternate).
    return turn_index(game) + 1


def apply(
    game: Game,
    unit: Unit,
    source: str,
    until_turn: int,
    move: int = 0,
    advance: int = 0,
    charge: int = 0,
    source_unit: Unit | None = None,
    ranged_ap: int = 0,
    by_keyword: str | None = None,
    melee_skill: int = 0,
    no_cover: bool = False,
    phase: str | None = None,
    hit: int = 0,
    while_source: bool = False,
    crit_5_against: bool = False,
    afflicted: bool = False,
    battle_shock: int = 0,
    oc: int = 0,
    toughness: int = 0,
) -> GameUnitEffect:
    for old in [e for e in game.unit_effects if e.unit_id == unit.id and e.source == source]:
        game.unit_effects.remove(old)
    effect = GameUnitEffect(
        unit_id=unit.id,
        source=source,
        source_unit_id=source_unit.id if source_unit is not None else None,
        move=move,
        advance=advance,
        charge=charge,
        ranged_ap=ranged_ap,
        by_keyword=by_keyword,
        melee_skill=melee_skill,
        no_cover=no_cover,
        hit=hit,
        while_source=while_source,
        crit_5_against=crit_5_against,
        afflicted=afflicted,
        battle_shock=battle_shock,
        oc=oc,
        toughness=toughness,
        phase=phase,
        battle_round=game.battle_round,
        turn_seat=game.turn_seat,
        until_turn=until_turn,
    )
    game.unit_effects.append(effect)
    return effect


def active(game: Game, unit: Unit) -> list[GameUnitEffect]:
    if game.status != "in_progress" or game.turn_seat is None:
        return []
    now = turn_index(game)
    return [
        e
        for e in game.unit_effects
        if e.unit_id == unit.id
        and now <= e.until_turn
        and (e.phase is None or (now == e.until_turn and game.phase == e.phase))
        and (not e.while_source or _source_present(game, e))
    ]


def _source_present(game: Game, effect: GameUnitEffect) -> bool:
    if effect.source_unit_id is None:
        return True
    source = deployment.find_unit(game, effect.source_unit_id)
    return bool(deployment.models_on_battlefield(game, source))


def no_cover(game: Game, unit: Unit) -> bool:
    # Whether it can't have the Benefit of Cover now (e.g. Purge and Cleanse).
    return any(e.no_cover for e in active(game, unit))


def move_change(game: Game, unit: Unit) -> int:
    # What its effects add to its models' Move characteristic now (and
    # Hagiomnifex's Catechism of Raging Fervour).
    from app.seeds.factions.adepta_sororitas import hagiomnifex
    from app.seeds.factions.death_guard import contagion
    from app.seeds.factions.death_guard import unit_abilities as death_guard_units

    return (
        sum(e.move for e in active(game, unit))
        + hagiomnifex.move_bonus(game, unit)
        # (Scabrous Soulrot: -1".)
        + contagion.move_change(game, unit)
        # (Death Guard abilities - e.g. Sickening Vitality, Deluge of Nurgle.)
        + death_guard_units.move_change(game, unit)
    )


def roll_change(game: Game, unit: Unit, roll: str) -> int:
    # What its effects add to its `roll` ("advance", "charge") now.
    return sum(getattr(e, roll) for e in active(game, unit))


def attack_rules(game: Game, attacker: Unit, target: Unit) -> list:
    # Rules for the attacker's attacks against the target from the target's
    # effects - e.g. +1 AP for ranged attacks by ADEPTUS ASTARTES units
    # (Shattered Defences).
    from app.combat_rules import Rule
    from app.combat_rules.conditions import RANGED_ATTACK
    from app.combat_rules.effects import CRITICAL_HIT_5, IGNORE_COVER, IMPROVE_AP

    keywords = {k.name for m in attacker.unit_models for k in m.model.keywords}
    seat = deployment.owner(game, attacker).seat

    def friendly(effect: GameUnitEffect) -> bool:
        # (The attacker is on the side of the unit it's from.)
        if effect.source_unit_id is None:
            return True
        source = deployment.find_unit(game, effect.source_unit_id)
        return deployment.owner(game, source).seat == seat

    effects = active(game, target)
    # (Its effects' own rules - e.g. Blight Bombardment's - for attacks by
    # units with their keyword, or by the unit they're from.)
    configured = []
    for e in effects:
        config = effect_config(e.source)
        if config is None or not config.rules or not friendly(e):
            continue
        if config.only_source and e.source_unit_id != attacker.id:
            continue
        if config.by_keyword is not None and config.by_keyword not in keywords:
            continue
        configured += list(config.rules)
    return configured + [
        Rule(conditions=(RANGED_ATTACK,), effects=(IMPROVE_AP,))
        for e in effects
        if e.ranged_ap and (e.by_keyword is None or e.by_keyword in keywords) and friendly(e)
    ] + [
        # (It can't have the Benefit of Cover - e.g. Purge and Cleanse.)
        Rule(conditions=(RANGED_ATTACK,), effects=(IGNORE_COVER,))
        for e in effects
        if e.no_cover
    ][:1] + [
        # (Critical Hits on 5+ against it - it stood firm.)
        Rule(conditions=(RANGED_ATTACK,), effects=(CRITICAL_HIT_5,))
        for e in effects
        if getattr(e, "crit_5_against", False)
    ][:1]


def effect_config(source: str):
    # The UnitEffect an ability (or stratagem) of this name gives, wherever
    # it's configured: activations, after-shooting effects, stratagem actions.
    from app.seeds import datasheet_abilities
    from app.seeds import stratagems as stratagem_seeds

    found = datasheet_abilities.AFTER_SHOOTING_EFFECTS.get(source)
    if found is not None:
        return found
    how = datasheet_abilities.ACTIVATIONS.get(source)
    if how is not None and how.get("unit_effect") is not None:
        return how["unit_effect"]
    action = stratagem_seeds.action_config(source) or {}
    return action.get("unit_effect")


def defence_rules(game: Game, unit: Unit) -> list:
    # Rules for attacks against the unit from its effects: its models'
    # Toughness lowered (e.g. Nurgle's Rot) - adding up with an Afflicted
    # target's -1.
    from app.combat_rules import Rule
    from app.combat_rules.conditions import ALWAYS
    from app.combat_rules.effects import MINUS_ONE_MODEL_TOUGHNESS

    if any(getattr(e, "toughness", 0) < 0 for e in active(game, unit)):
        return [Rule(conditions=(ALWAYS,), effects=(MINUS_ONE_MODEL_TOUGHNESS,), side="defender")]
    return []


def own_attack_rules(game: Game, unit: Unit) -> list:
    # Rules for the unit's own attacks from its effects - e.g. its melee
    # weapons' Weapon Skill worsened (Data-spike).
    from app.combat_rules import Rule
    from app.combat_rules.conditions import ALWAYS, MELEE_ATTACK
    from app.combat_rules.effects import MINUS_ONE_TO_HIT, WORSE_MELEE_SKILL

    effects = active(game, unit)
    return [
        Rule(conditions=(MELEE_ATTACK,), effects=(WORSE_MELEE_SKILL,))
        for e in effects
        if e.melee_skill
    ][:1] + [
        # (-1 to its Hit rolls - e.g. suppressed; it doesn't stack.)
        Rule(conditions=(ALWAYS,), effects=(MINUS_ONE_TO_HIT,))
        for e in effects
        if e.hit < 0
    ][:1]


def _until(game: Game, lasts: str) -> int:
    if lasts == "their next turn":
        return until_their_next_turn(game)
    if lasts == "my next turn":
        # (Until the start of its player's next turn: the end of the turn
        # before - the next one, turns alternating.)
        return turn_index(game) + 1
    if lasts == "this round":
        # (The battle round's second turn.)
        return game.battle_round * 2 + 1
    if lasts == "battle":
        return 10**6
    return turn_index(game)


def after_shooting(
    game: Game, unit: Unit, target: Unit, hits: int, weapon_hits: dict[str, int] | None = None
) -> list[GameUnitEffect]:
    # The unit has shot `target` in its Shooting phase, scoring `hits`: its
    # abilities that do something to an enemy unit it hit (e.g. Electro-shock)
    # do - until the end of that unit's next turn (or this one).
    from app.seeds import datasheet_abilities

    if game.phase != "shooting" or deployment.owner(game, unit).seat != game.turn_seat:
        return []
    if hits <= 0 or not deployment.models_on_battlefield(game, target):
        return []
    config = datasheet_abilities.AFTER_SHOOTING_EFFECTS
    names = {
        a.name for m in deployment.models_on_battlefield(game, unit) for a in m.model.abilities
    }
    keywords = {k.name for m in target.unit_models for k in m.model.keywords}
    found = []
    for name in sorted(names & set(config)):
        effect = config[name]
        if keywords & set(effect.excluded_keywords):
            continue
        if effect.required_keywords and not keywords & set(effect.required_keywords):
            continue
        # (Only if that weapon hit it - e.g. Searing Flames.)
        if effect.weapon is not None and not any(
            n.lower().startswith(effect.weapon.lower()) and h > 0 for n, h in (weapon_hits or {}).items()
        ):
            continue
        found.append(apply_effect(game, target, name, effect, source_unit=unit))
    return found


def apply_effect(game: Game, unit: Unit, source: str, effect, source_unit: Unit | None = None) -> GameUnitEffect:
    # A UnitEffect (app/combat_rules/rules.py), from `source_unit`'s ability
    # `source`, on the unit - for as long as it says.
    return apply(
        game, unit, source, _until(game, effect.lasts),
        move=effect.move, advance=effect.advance, charge=effect.charge,
        source_unit=source_unit, ranged_ap=effect.ranged_ap, by_keyword=effect.by_keyword,
        no_cover=effect.no_cover,
        phase=game.phase if effect.lasts == "this phase" else None,
        hit=effect.hit,
        while_source=effect.while_source,
        afflicted=effect.afflicted,
        battle_shock=effect.battle_shock,
        oc=effect.oc,
        toughness=effect.toughness,
    )


def afflicted_by(game: Game, unit: Unit, seat: int) -> bool:
    # Whether an effect on the unit, from a unit of `seat`'s, Afflicts it.
    for e in active(game, unit):
        if not e.afflicted:
            continue
        if e.source_unit_id is None:
            return True
        source = deployment.find_unit(game, e.source_unit_id)
        if source is not None and deployment.owner(game, source).seat == seat:
            return True
    return False


def battle_shock_change(game: Game, unit: Unit) -> int:
    # What its effects add to its Battle-shock and Leadership tests now.
    return sum(getattr(e, "battle_shock", 0) for e in active(game, unit))


def oc_change(game: Game, unit: Unit) -> int:
    # What its effects add to its models' Objective Control now.
    return sum(getattr(e, "oc", 0) for e in active(game, unit))


def describe(effect: GameUnitEffect) -> str:
    # E.g. 'Electro-shock: -2" Move, -2 to Advance and Charge rolls'.
    parts = []
    if effect.move:
        parts.append(f'{effect.move:+d}" Move')
    rolls = [r for r in ("advance", "charge") if getattr(effect, r)]
    if rolls and len({getattr(effect, r) for r in rolls}) == 1:
        parts.append(
            f"{getattr(effect, rolls[0]):+d} to "
            + " and ".join(r.capitalize() for r in rolls)
            + " rolls"
        )
    else:
        parts += [f"{getattr(effect, r):+d} to {r.capitalize()} rolls" for r in rolls]
    if effect.melee_skill:
        parts.append(f"melee Weapon Skill worsened by {effect.melee_skill}")
    if effect.no_cover:
        parts.append("it can't have the Benefit of Cover")
    if effect.hit:
        parts.append(f"{effect.hit:+d} to its Hit rolls")
    if getattr(effect, "afflicted", False):
        parts.append("it's Afflicted")
    if getattr(effect, "toughness", 0):
        parts.append(f"{effect.toughness:+d} Toughness")
    if getattr(effect, "battle_shock", 0):
        parts.append(f"{effect.battle_shock:+d} to its Battle-shock and Leadership tests")
    if getattr(effect, "oc", 0):
        parts.append(f"{effect.oc:+d} OC")
    if effect.ranged_ap:
        parts.append(
            f"+{effect.ranged_ap} AP for ranged attacks against it"
            + (f" by {effect.by_keyword} units" if effect.by_keyword else "")
        )
    return f"{effect.source}: " + ", ".join(parts)
