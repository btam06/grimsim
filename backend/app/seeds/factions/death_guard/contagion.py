from __future__ import annotations

from app.engine.state import Game, GamePlayer
from app.models import Unit
from app.services.in_game import deployment
from app.services.in_game.deployment import TOLERANCE, gap
from app.services.list_building import enhancements as enhancement_rules

# Nurgle's Gift, in a game. An enemy unit is Afflicted (by a Death Guard army)
# while it's within Contagion Range of one of that army's DEATH GUARD models
# (or, under Reverberant Rancidity, PLAGUE LEGIONS models near them) - or
# while another rule says so: an effect on it (e.g. Bloodrust Deluge, Infused
# with the Blessings of Nurgle - unit_effects' `afflicted`), an objective
# secured by Worldblight or picked by a stratagem, a terrain feature picked by
# Blighted Land, a PLAGUE LEGIONS unit's Avatars of Decay, Miasmic
# Bombardment's selection, or Visions of Virulence.
#
# Contagion Range: 3" in the first battle round, 6" in the second, 9" after;
# +3" each from Gift of Poxes (that model), Hypervirulent Strains (CHARACTER
# units), Reverberant Rancidity (near PLAGUE LEGIONS), Plaguesurge (the army,
# until its next Command phase) and Blooming Pestilence (one unit, this
# phase) - 12" at most.
#
# While Afflicted, its models are -1 Toughness, and it has the effect of the
# army's chosen Plague (chosen at the start of the first battle round;
# Manifold Maladies changes it at the start of a later one), of any Plague
# Final Ingredient added, and of those Cornucophagus and Host of the
# Hybridised Pox give within Contagion Range of their unit. Death's Heads
# gives one unit every Plague for a while, Afflicted or not.

DEATH_GUARD = "DEATH GUARD"
PLAGUE_LEGIONS = "PLAGUE LEGIONS"
CHARACTER = "CHARACTER"
NURGLES_GIFT = "Nurgle's Gift (Aura)"

SKULLSQUIRM = "Skullsquirm Blight"
RATTLEJOINT = "Rattlejoint Ague"
SCABROUS = "Scabrous Soulrot"
PLAGUES = (SKULLSQUIRM, RATTLEJOINT, SCABROUS)

MAX_RANGE = 12.0
BONUS = 3.0

# Detachment rules.
WORLDBLIGHT = "Worldblight"
REVERBERANT_RANCIDITY = "Reverberant Rancidity"
HYPERVIRULENT_STRAINS = "Hypervirulent Strains"
MIASMIC_BOMBARDMENT = "Miasmic Bombardment"
RANCIDITY_RANGE = 7.0

# Abilities, enhancements and stratagems.
GIFT_OF_POXES = "Gift of Poxes"
PLAGUESURGE = "Plaguesurge"
BLOOMING_PESTILENCE = "Blooming Pestilence"
DEATHS_HEADS = "Death's Heads"
PESTILENT_FALLOUT = "Pestilent Fallout (Psychic)"
VISIONS_OF_VIRULENCE = "Visions of Virulence"
FINAL_INGREDIENT = "Final Ingredient"

# Stratagems that Afflict enemy units near what they picked, while in effect:
# {name: (what - "objective" | "terrain" | "unit", inches beyond it)}. An
# objective's range is its own (the inches are ignored).
AFFLICTING_STRATAGEMS = {
    "Blighted Land": ("terrain", 3.0),
    "Signal Pox": ("objective", 0.0),
    "Avatars of Decay": ("unit", 6.0),
}


def contagion_range(battle_round: int) -> float:
    # 3" in the first battle round, 6" in the second, 9" from the third.
    return {1: 3.0, 2: 6.0}.get(battle_round, 9.0)


def _player(game: Game, seat: int) -> GamePlayer:
    return next(p for p in game.players if p.seat == seat)


def has_gift(player: GamePlayer) -> bool:
    return any(
        a.name == NURGLES_GIFT
        for u in player.army_list.units
        for m in u.unit_models
        for a in m.model.faction_abilities
    )


def detachment_rules(player: GamePlayer) -> set[str]:
    return {r.name for d in player.army_list.detachments for r in d.rules}


def _keywords(unit: Unit) -> set[str]:
    return {k for m in unit.unit_models for k in enhancement_rules.model_keywords(unit, m)}


def _bases(game: Game, unit: Unit) -> list:
    placed = deployment.positions(game)
    return [
        deployment.base_at(m, placed[m.id].x, placed[m.id].y, placed[m.id].rotation)
        for m in deployment.models_on_battlefield(game, unit)
        if m.id in placed
    ]


def _find(game: Game, unit_id: int | None) -> Unit | None:
    if unit_id is None:
        return None
    try:
        return deployment.find_unit(game, unit_id)
    except Exception:
        return None


def _within(game: Game, first: Unit, second: Unit, reach: float) -> bool:
    return any(
        gap(a, b) <= reach + TOLERANCE for a in _bases(game, first) for b in _bases(game, second)
    )


def _model_abilities(unit: Unit, unit_model) -> set[str]:
    return {a.name for a in unit_model.model.abilities} | {
        a.name for a in enhancement_rules.model_granted_datasheet_abilities(unit, unit_model)
    }


def _stratagem_uses(game: Game, seat: int, name: str) -> list:
    from app.services.in_game import stratagem_effects

    return [
        u
        for u in stratagem_effects.uses_in_effect(game, _player(game, seat))
        if u.stratagem.name == name
    ]


# --- Contagion Range ---


def _near_plague_legions(game: Game, player: GamePlayer, unit: Unit) -> bool:
    return any(
        other.id != unit.id
        and PLAGUE_LEGIONS in _keywords(other)
        and _within(game, unit, other, RANCIDITY_RANGE)
        for other in deployment.deployable_units(player)
    )


def _near_death_guard(game: Game, player: GamePlayer, unit: Unit) -> bool:
    return any(
        other.id != unit.id
        and DEATH_GUARD in _keywords(other)
        and _within(game, unit, other, RANCIDITY_RANGE)
        for other in deployment.deployable_units(player)
    )


def model_range(game: Game, unit: Unit, unit_model) -> float:
    # The model's Contagion Range now.
    seat = deployment.owner(game, unit).seat
    player = _player(game, seat)
    rules = detachment_rules(player)
    keywords = _keywords(unit)
    reach = contagion_range(game.battle_round or 1)
    if GIFT_OF_POXES in _model_abilities(unit, unit_model):
        reach += BONUS
    if HYPERVIRULENT_STRAINS in rules and DEATH_GUARD in keywords and CHARACTER in keywords:
        reach += BONUS
    if (
        REVERBERANT_RANCIDITY in rules
        and DEATH_GUARD in keywords
        and _near_plague_legions(game, player, unit)
    ):
        reach += BONUS
    if _stratagem_uses(game, seat, PLAGUESURGE):
        reach += BONUS
    if any(u.target_unit_id == unit.id for u in _stratagem_uses(game, seat, BLOOMING_PESTILENCE)):
        reach += BONUS
    return min(reach, MAX_RANGE)


def carriers(game: Game, seat: int) -> list[Unit]:
    # The player's units whose models have a Contagion Range: their DEATH
    # GUARD units, if their army has Nurgle's Gift - and, under Reverberant
    # Rancidity, their PLAGUE LEGIONS units within 7" of a DEATH GUARD one.
    player = _player(game, seat)
    if not has_gift(player):
        return []
    rancidity = REVERBERANT_RANCIDITY in detachment_rules(player)
    found = []
    for unit in deployment.deployable_units(player):
        if not deployment.models_on_battlefield(game, unit):
            continue
        keywords = _keywords(unit)
        if DEATH_GUARD in keywords:
            found.append(unit)
        elif rancidity and PLAGUE_LEGIONS in keywords and _near_death_guard(game, player, unit):
            found.append(unit)
    return found


def within_range_of(game: Game, carrier: Unit, unit: Unit) -> bool:
    # Whether the unit is within Contagion Range of one of the carrier's
    # models.
    theirs = _bases(game, unit)
    placed = deployment.positions(game)
    for m in deployment.models_on_battlefield(game, carrier):
        if m.id not in placed:
            continue
        base = deployment.base_at(m, placed[m.id].x, placed[m.id].y, placed[m.id].rotation)
        reach = model_range(game, carrier, m) + TOLERANCE
        if any(gap(base, b) <= reach for b in theirs):
            return True
    return False


def in_contagion_range(game: Game, unit: Unit, seat: int) -> bool:
    # Whether the unit is within Contagion Range of the player's models.
    return any(within_range_of(game, c, unit) for c in carriers(game, seat))


# --- Afflicted ---


def _by_objective(game: Game, unit: Unit, objective_ids: set[int]) -> bool:
    if not objective_ids:
        return False
    from app.services.in_game import mission_state

    return any(o.id in objective_ids for o in mission_state.unit_objectives(game, unit))


def _worldblight(game: Game, unit: Unit, seat: int) -> bool:
    # Within range of an objective the army secured with Worldblight, while
    # it still holds it.
    from app.services.in_game import mission_state

    ids = {
        m.unit_id
        for m in mission_state.marked(game, WORLDBLIGHT_MARK, seat)
    }
    held = {s.objective_id for s in game.secured_objectives if s.seat == seat}
    return _by_objective(game, unit, ids & held)


def _by_stratagems(game: Game, unit: Unit, seat: int) -> bool:
    for name, (kind, reach) in AFFLICTING_STRATAGEMS.items():
        for use in _stratagem_uses(game, seat, name):
            if kind == "objective" and _by_objective(game, unit, {use.choice_id}):
                return True
            if kind == "unit":
                source = _find(game, use.target_unit_id)
                if source is not None and _within(game, unit, source, reach):
                    return True
            if kind == "terrain" and _near_feature(game, unit, use.choice_id, reach):
                return True
    return False


def _near_feature(game: Game, unit: Unit, feature_id: int | None, reach: float) -> bool:
    from app.services.in_game.terrain import feature_polygons

    layout = game.layout
    feature = next((f for f in (layout.features if layout else []) if f.id == feature_id), None)
    if feature is None:
        return False
    return any(
        deployment.distance_to_polygon(b, polygon) <= reach + TOLERANCE
        for b in _bases(game, unit)
        for polygon in feature_polygons(feature)
    )


def _visions(game: Game, unit: Unit, seat: int) -> bool:
    # Enfeebled by the Pestilent Fallout of a bearer of Visions of Virulence.
    from app.services.in_game import unit_effects

    for e in unit_effects.active(game, unit):
        if e.source != PESTILENT_FALLOUT or e.source_unit_id is None:
            continue
        source = _find(game, e.source_unit_id)
        if source is None or deployment.owner(game, source).seat != seat:
            continue
        if any(
            m.enhancement is not None and m.enhancement.name == VISIONS_OF_VIRULENCE
            for m in source.unit_models
        ):
            return True
    return False


def afflicted_by(game: Game, unit: Unit, seat: int) -> bool:
    # Whether the unit (of the other player's) is Afflicted by the player's
    # army now.
    from app.services.in_game import unit_effects

    if game.status != "in_progress" or not deployment.models_on_battlefield(game, unit):
        return False
    if deployment.owner(game, unit).seat == seat:
        return False
    player = _player(game, seat)
    if not has_gift(player):
        return False
    return (
        in_contagion_range(game, unit, seat)
        or unit_effects.afflicted_by(game, unit, seat)
        or _worldblight(game, unit, seat)
        or _by_stratagems(game, unit, seat)
        or _visions(game, unit, seat)
    )


def afflicted(game: Game, unit: Unit) -> bool:
    # Whether the unit is Afflicted by any opposing army.
    seat = deployment.owner(game, unit).seat
    return any(afflicted_by(game, unit, p.seat) for p in game.players if p.seat != seat)


# --- Plagues ---


def army_plague(game: Game, seat: int) -> str | None:
    # The army's chosen Plague now: the latest chosen (a Manifold Maladies
    # choice over the round's own).
    from app.services.in_game import battle_round

    chosen = [
        c
        for c in game.rule_choices
        if c.seat == seat
        and c.option in PLAGUES
        and getattr(battle_round._ability(game, c.faction_ability_id), "name", None) == NURGLES_GIFT
    ]
    if not chosen:
        return None
    return max(chosen, key=lambda c: (c.battle_round, c.rule is not None)).option


def _marked_plagues(game: Game, seat: int):
    # (plague, unit id, near) for the player's chosen extra Plagues.
    from app.services.in_game import activations, mission_state

    for m in game.marked_units:
        if m.ended or m.seat != seat or not m.kind.startswith(activations.PLAGUE):
            continue
        rest = m.kind[len(activations.PLAGUE):]
        near = rest.startswith(activations.NEAR)
        plague = rest[len(activations.NEAR):] if near else rest
        if plague in PLAGUES:
            yield plague, m.unit_id, near


def plagues(game: Game, unit: Unit, seat: int) -> set[str]:
    # The Plagues whose effect the unit has from the player's army now.
    found: set[str] = set()
    if any(u.choice_id == unit.id for u in _stratagem_uses(game, seat, DEATHS_HEADS)):
        found |= set(PLAGUES)
    if not afflicted_by(game, unit, seat):
        return found
    plague = army_plague(game, seat)
    if plague is not None:
        found.add(plague)
    for extra, unit_id, near in _marked_plagues(game, seat):
        if not near:
            found.add(extra)
            continue
        source = _find(game, unit_id)
        if source is not None and deployment.models_on_battlefield(game, source) and within_range_of(
            game, source, unit
        ):
            found.add(extra)
    return found


def _opponents(game: Game, unit: Unit) -> list[int]:
    seat = deployment.owner(game, unit).seat
    return [p.seat for p in game.players if p.seat != seat]


def _could_give(game: Game, seat: int, plague: str) -> bool:
    # Whether the player's army could give anything the Plague now (a quick
    # check before measuring).
    player = _player(game, seat)
    if not has_gift(player):
        return False
    return (
        army_plague(game, seat) == plague
        or any(p == plague for p, _, _ in _marked_plagues(game, seat))
        or bool(_stratagem_uses(game, seat, DEATHS_HEADS))
    )


def has_plague(game: Game, unit: Unit, plague: str) -> bool:
    if game.status != "in_progress":
        return False
    return any(
        _could_give(game, s, plague) and plague in plagues(game, unit, s)
        for s in _opponents(game, unit)
    )


# --- what Afflicted units suffer ---


def attack_rules(game: Game, attacker: Unit, target: Unit) -> list:
    # Rules for the attacker's attacks against an enemy unit its army
    # Afflicts: -1 Toughness, and its Rattlejoint Ague's worse Save.
    from app.combat_rules import Rule
    from app.combat_rules.conditions import ALWAYS
    from app.combat_rules.effects import MINUS_ONE_TOUGHNESS, WORSEN_SAVE

    seat = deployment.owner(game, attacker).seat
    found = []
    if afflicted_by(game, target, seat):
        found.append(Rule(conditions=(ALWAYS,), effects=(MINUS_ONE_TOUGHNESS,), description="Afflicted: -1 Toughness."))
    if RATTLEJOINT in plagues(game, target, seat):
        found.append(Rule(conditions=(ALWAYS,), effects=(WORSEN_SAVE,), description="Rattlejoint Ague: Save worsened by 1."))
    return found


def defence_rules(game: Game, defender: Unit, attacker: Unit) -> list:
    # Rules for attacks against the defender by a unit its army gave
    # Skullsquirm Blight: cover against its ranged attacks, -1 to hit in
    # melee.
    from app.combat_rules import Rule
    from app.combat_rules.conditions import MELEE_ATTACK, RANGED_ATTACK
    from app.combat_rules.effects import BENEFIT_OF_COVER, MINUS_ONE_TO_HIT

    seat = deployment.owner(game, defender).seat
    if SKULLSQUIRM not in plagues(game, attacker, seat):
        return []
    return [
        Rule(conditions=(RANGED_ATTACK,), effects=(BENEFIT_OF_COVER,), side="defender",
             description="Skullsquirm Blight: cover against its ranged attacks."),
        Rule(conditions=(MELEE_ATTACK,), effects=(MINUS_ONE_TO_HIT,), side="defender",
             description="Skullsquirm Blight: -1 to hit in melee."),
    ]


def scabrous(game: Game, unit: Unit) -> bool:
    # Whether the unit has Scabrous Soulrot's effect now: -1 Move, Leadership
    # and OC (to at least 1).
    return has_plague(game, unit, SCABROUS)


def move_change(game: Game, unit: Unit) -> int:
    return -1 if scabrous(game, unit) else 0


def leadership_worsened(game: Game, unit: Unit) -> int:
    return 1 if scabrous(game, unit) else 0


def worsen_oc(game: Game, unit: Unit, oc: int) -> int:
    # (Only down to 1.)
    if oc > 1 and scabrous(game, unit):
        return oc - 1
    return oc


# --- Worldblight ---

WORLDBLIGHT_MARK = "worldblight"


def worldblight(game: Game) -> None:
    # The end of a player's Command phase: under Worldblight, each objective
    # one of their DEATH GUARD units controls is secured - and enemy units in
    # range of it are Afflicted, until they lose it.
    from app.services.in_game import mission_state, objectives

    seat = game.turn_seat
    player = _player(game, seat)
    if WORLDBLIGHT not in detachment_rules(player):
        return
    for current in objectives.control(game, live=True):
        if not any(
            DEATH_GUARD in _keywords(u) and objectives.unit_controls(game, u, current)
            for u in deployment.deployable_units(player)
        ):
            continue
        objectives.secure(game, current.objective.id, seat)
        if not any(m.unit_id == current.objective.id for m in mission_state.marked(game, WORLDBLIGHT_MARK, seat)):
            mission_state.mark(game, seat, WORLDBLIGHT_MARK, current.objective.id)
