from __future__ import annotations

import math

from fastapi import HTTPException

from app.models import Unit, UnitModel
from app.engine import context
from app.engine.state import Game, GameUnitMove, GameUnitMoveStart
from app.services import dice
from app.services.in_game import (
    deployment,
    embarked,
    mission_state,
    pathing,
    regions,
    reinforcements,
    unit_effects,
)
from app.services.in_game.deployment import TOLERANCE, Placement

# Moving units in the movement phase. In their turn's movement phase a player
# can move each of their units - or leave it where it is (it remains
# stationary). Until the phase ends, a unit can be moved again (each move
# measured from where it started the phase) or put back where it started.
# Not every model in a unit has to move. A unit can:
#
# - make a Normal move: each model up to its Movement characteristic (M);
# - Advance: up to M plus a D6. The D6 is rolled when it's chosen (before the
#   unit moves, or after a Normal move), and from then on the unit Advances
#   this phase - it can't go back to a Normal move, and resetting it keeps the
#   roll;
# - Fall Back: up to M - only a unit that starts within Engagement Range of an
#   enemy model, which can't make a Normal move or Advance (so a unit can only
#   leave Engagement Range by Falling Back). Its mode (09.07) is chosen for
#   it: an Ordered Retreat, unless it's Battle-shocked - then a Desperate
#   Escape, moving through enemy models, but with a hazard roll for each model
#   first (once a phase, however often it's moved).
#
# Models go round enemy models - but MONSTER/VEHICLE units making a Normal
# move or Advance go through any but MONSTER/VEHICLE models (17.01). A FLYING
# unit can take to the skies (21.03): 2" less (none less with Hover), but
# through models and terrain.
#
# How far a model moved is how far its base's centre is from where it started
# (paths aren't checked). Where the unit ends up must be on the battlefield,
# not overlapping other models or terrain features, and in coherency (see
# app/services/in_game/deployment.py) - and no model within Engagement Range of an
# enemy model.

# Within 2" (base to base) of an enemy model.
ENGAGEMENT_RANGE = 2.0
# A Super-heavy Walker's roll after a move it made MOBILE for, this phase
# (kept as a marked unit - see app/services/in_game/mission_state.py).
SUPER_HEAVY_ROLL = "super_heavy_roll"
# (Marks that a unit has rolled for an enemy unit it moved over this phase.)
MOVED_OVER = "moved_over_mortals"
ADVANCE_REROLLED = "advance_rerolled"
KIND_NAMES = {"normal": "Normal move", "advance": "Advance", "fall_back": "Fall Back"}


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=400, detail=detail)


def _this_phase(game: Game, move: GameUnitMove) -> bool:
    return move.battle_round == game.battle_round and move.turn_seat == game.turn_seat


def unit_move(game: Game, unit: Unit) -> GameUnitMove | None:
    # The unit's move this movement phase (declared or made), if any.
    return next(
        (m for m in game.unit_moves if m.unit_id == unit.id and _this_phase(game, m)), None
    )


def is_movement_phase(game: Game) -> bool:
    return game.status == "in_progress" and game.phase == "movement"


def movable_units(game: Game) -> list[Unit]:
    # The units the player whose turn it is has on the battlefield.
    if game.turn_seat is None:
        return []
    player = next(p for p in game.players if p.seat == game.turn_seat)
    placed = deployment.positions(game)
    return [
        u for u in deployment.deployable_units(player) if deployment.is_deployed(u, placed)
    ]


def start_positions(game: Game, unit: Unit) -> dict[int, tuple[float, float, float]]:
    # Where the unit's models (those on the battlefield) were at the start of
    # this movement phase - where its move is measured from: as recorded when
    # it first moved, or where they are now if it hasn't.
    placed = deployment.positions(game)
    move = unit_move(game, unit)
    recorded = {s.unit_model_id: (s.x, s.y, s.rotation) for s in move.starts} if move else {}
    return {
        m.id: recorded.get(m.id, (placed[m.id].x, placed[m.id].y, placed[m.id].rotation))
        for m in unit.unit_models
        if m.id in placed
    }


def _start_bases(game: Game, unit: Unit) -> dict[int, deployment.Base]:
    models = {m.id: m for m in unit.unit_models}
    return {
        i: deployment.base_at(models[i], x, y, rotation)
        for i, (x, y, rotation) in start_positions(game, unit).items()
    }


def _enemy_bases(game: Game, unit: Unit) -> list[deployment.Base]:
    seat = deployment.owner(game, unit).seat
    return [b for p, _, b in deployment.placed_bases(game, unit) if p.seat != seat]


def in_engagement_range(game: Game, unit: Unit) -> bool:
    # Whether any of the unit's models is within Engagement Range of an enemy
    # model.
    return _engaged(
        tuple(_start_bases(game, unit).values()), tuple(_enemy_bases(game, unit))
    )


# The most engagement results kept per game.
ENGAGED_LIMIT = 20_000


def _engaged(bases: tuple, enemies: tuple) -> bool:
    # Whether any of the bases is within Engagement Range of any of the
    # enemies. (Remembered for the game being played - see
    # app/engine/context.py cache: the same units are asked about again and
    # again while nobody moves.)
    cache = context.cache("engaged")
    key = (bases, enemies)
    if cache is not None and key in cache:
        return cache[key]
    found = any(
        deployment.gap(base, enemy) <= ENGAGEMENT_RANGE + TOLERANCE
        for base in bases
        for enemy in enemies
    )
    if cache is not None:
        if len(cache) >= ENGAGED_LIMIT:
            cache.clear()
        cache[key] = found
    return found


AIRCRAFT = "AIRCRAFT"


def is_aircraft(unit: Unit) -> bool:
    return any(k.name == AIRCRAFT for m in unit.unit_models for k in m.model.keywords)


def _engaged_with_non_aircraft(game: Game, unit: Unit) -> bool:
    # Engaged with an enemy model that isn't an AIRCRAFT (being engaged only
    # with AIRCRAFT doesn't stop a Normal move or Advance - 23.02).
    seat = deployment.owner(game, unit).seat
    enemies = [
        b
        for p, m, b in deployment.placed_bases(game, unit)
        if p.seat != seat and not any(k.name == AIRCRAFT for k in m.model.keywords)
    ]
    return _engaged(tuple(_start_bases(game, unit).values()), tuple(enemies))


def allowed_kinds(game: Game, unit: Unit) -> list[str]:
    # The moves the unit can make: Fall Back if it started the phase within
    # Engagement Range (of anything but AIRCRAFT); only an Advance once it's
    # rolled to; otherwise a Normal move or Advance. (It can move again until
    # the phase ends.) AIRCRAFT only make ingress moves (23.02).
    if is_aircraft(unit):
        return []
    move = unit_move(game, unit)
    if move is not None and move.advance_roll is not None:
        return ["advance"]
    if _engaged_with_non_aircraft(game, unit):
        # (Unless a failed test means it Remains Stationary - Mireslick.)
        from app.seeds.factions.death_guard import unit_abilities as death_guard_units

        return [] if death_guard_units.held_in_place(game, unit) else ["fall_back"]
    # (Not starting an Advance near an enemy model that stops it - e.g.
    # Putrefying Stink: within 9".)
    from app.seeds.factions.death_guard import unit_abilities as death_guard_units

    if death_guard_units.advance_blockers(game, unit, list(_start_bases(game, unit).values())):
        return ["normal"]
    return ["normal", "advance"]


def allowance(
    model: UnitModel,
    kind: str,
    move: GameUnitMove | None,
    take_to_skies: bool = False,
    change: int = 0,
) -> float:
    # How far a model can move: its M (plus `change` - e.g. -2 shocked, see
    # app/services/in_game/unit_effects.py), plus the D6 if it's Advancing -
    # 2" less if it takes to the skies (but for Hover).
    extra = move.advance_roll if kind == "advance" and move and move.advance_roll else 0
    skies = 2 if take_to_skies and not _hovers(model) else 0
    return float(max(0, model.movement + change) + extra - skies)


def _move_change(game: Game, unit: Unit) -> int:
    # What's done to its Move characteristic now (e.g. -2 shocked), and what
    # an aura adds (The Fiery Heart: +2").
    from app.seeds.factions.adepta_sororitas import unit_abilities as sororitas

    from app.services.in_game import activations, auras

    change = unit_effects.move_change(game, unit)
    if sororitas.relic_on(game, unit, sororitas.FIERY_HEART):
        change += sororitas.FIERY_HEART_MOVE
    # (Auras that add to it - e.g. Relentless March: +2".)
    change += auras.move_bonus(game, unit)
    # Halved (Gravitic Pulse): rounding up.
    if activations.halved(game, unit) and unit.unit_models:
        change -= unit.unit_models[0].model.movement // 2
    return change


def move_characteristic(game: Game, unit: Unit, model: UnitModel) -> int:
    # The model's Move characteristic now - its effects' changes included.
    return max(0, model.movement + _move_change(game, unit))


FLY = "FLY"
HOVER = "Hover"
DESPERATE_ESCAPE = "desperate_escape"


def _hovers(model: UnitModel) -> bool:
    return any(a.name == HOVER for a in model.model.abilities)


def can_fly(unit: Unit) -> bool:
    # Whether the unit can FLY (a model in it has FLY).
    return any(k.name == FLY for m in unit.unit_models for k in m.model.keywords)


def _big_unit(unit: Unit) -> bool:
    return bool(unit.unit_models) and all(
        {k.name for k in m.model.keywords} & pathing.BIG for m in unit.unit_models
    )


def desperate(game: Game, unit: Unit, kind: str) -> bool:
    # Whether its Fall Back move is a Desperate Escape: it's Battle-shocked
    # (or an enemy ability makes it one - e.g. Enfeebling Miasma).
    from app.seeds.factions.death_guard import unit_abilities as death_guard_units
    from app.services.in_game import battle_shock

    if kind == "fall_back" and death_guard_units.enfeebled(game, unit):
        return True
    if kind != "fall_back" or not battle_shock.is_battle_shocked(game, unit):
        return False
    # (Not when it's within Engagement Range only of enemy FORTIFICATIONS -
    # Fortification.)
    from app.services.in_game import shooting

    engaged = [u for u in shooting.enemy_units(game, unit) if shooting.engaged_with(game, unit, u)]
    return not engaged or not all(
        any(k.name == "FORTIFICATION" for m in u.unit_models for k in m.model.keywords) for u in engaged
    )


# Translocation Shroud: Advancing, 6" more Move instead of an Advance roll;
# and its Normal, Advance and Fall Back moves go through models and terrain.
TRANSLOCATION_SHROUD = "Translocation Shroud"
SHROUD_ADVANCE = 6
# Its Normal, Advance and Fall Back moves go through models (not TITANIC
# ones) and terrain, within Engagement Range but not ending there - and a
# Desperate Escape test is passed (Scuttling Walker, Death Guard's).
SCUTTLING_WALKER = "Scuttling Walker (Death Guard)"
MOVES_THROUGH = (TRANSLOCATION_SHROUD, SCUTTLING_WALKER)
# Transdimensional Displacement: an Advance move with no maximum distance,
# through every model - ending more than 8" from every enemy unit.
TRANSDIMENSIONAL_DISPLACEMENT = "Transdimensional Displacement"
DISPLACEMENT_CLEARANCE = 8.0


def has_ability(unit: Unit, name: str) -> bool:
    return any(a.name == name for m in unit.unit_models for a in m.model.abilities)


def _moves_through(unit: Unit, kind: str) -> bool:
    return kind in ("normal", "advance", "fall_back") and any(
        has_ability(unit, name) for name in MOVES_THROUGH
    )


def through(game: Game, unit: Unit, kind: str, take_to_skies: bool = False) -> str:
    # What the unit's models can go through on this move (see pathing).
    if take_to_skies and can_fly(unit):
        return "all"
    if _moves_through(unit, kind):
        # (Scuttling Walker: not through TITANIC models.)
        return "non_titanic" if has_ability(unit, SCUTTLING_WALKER) else "all"
    if desperate(game, unit, kind):
        return "enemies"
    if pathing.is_super_heavy_walker(unit):
        return "non_titanic"
    if kind in ("normal", "advance") and _big_unit(unit):
        return "small"
    return "none"


def _check_unit(game: Game, unit: Unit) -> None:
    # That the unit can move now: it's the movement phase of its owner's turn,
    # and it's on the battlefield. (It can move again, from where it started
    # the phase, until the phase ends.)
    if not is_movement_phase(game):
        raise _bad_request("units can only move in the movement phase")
    if deployment.owner(game, unit).seat != game.turn_seat:
        raise _bad_request("only the player whose turn it is can move their units")
    if not deployment.is_deployed(unit, deployment.positions(game)):
        raise _bad_request("that unit isn't on the battlefield")
    if reinforcements.movement_ended(game):
        raise _bad_request("the movement phase is over")
    from app.services.in_game import phase_end, phase_start

    if (reason := phase_start.blocks(game) or phase_end.blocks(game)) is not None:
        raise _bad_request(reason)
    move = unit_move(game, unit)
    if move is not None and move.kind == reinforcements.ARRIVED:
        raise _bad_request("it arrived from Reserves this phase: it can't move again")
    if move is not None and move.kind == embarked.DISEMBARKED:
        raise _bad_request(
            "it disembarked from a transport that had moved this phase: it can't move again"
        )


def roll_bonus(game: Game, unit: Unit, roll: str) -> int:
    # What the unit's abilities add to its `roll` ("advance", "charge") now -
    # e.g. Optimised Gait: +1, or +2 within 6" of a friendly ADEPTUS
    # MECHANICUS BATTLELINE unit (the best one counts) - and what's being
    # done to it takes off (e.g. -2 shocked - see
    # app/services/in_game/unit_effects.py).
    from app.seeds import datasheet_abilities

    config = datasheet_abilities.ROLL_BONUSES
    names = {a.name for m in unit.unit_models for a in m.model.abilities}
    best = 0
    for name in names & set(config):
        bonus = config[name]
        if roll not in bonus["rolls"]:
            continue
        value = bonus["bonus"]
        if (near := bonus.get("near")) is not None:
            keywords, reach, instead = near
            if regions.near_friendly(game, unit, keywords, reach):
                value = instead
        best = max(best, value)
    # (The Fiery Heart: +1 to Advance and Charge rolls.)
    from app.seeds.factions.adepta_sororitas import unit_abilities as sororitas

    if sororitas.relic_on(game, unit, sororitas.FIERY_HEART):
        best += sororitas.FIERY_HEART_ROLLS
    return best + unit_effects.roll_change(game, unit, roll)


def roll_advance(game: Game, unit: Unit, miracle_die: int | None = None) -> GameUnitMove:
    # Rolls the unit's Advance D6, before it moves - once a phase: if it's
    # already rolled, that roll stands. (What its abilities add is added to
    # it then - see roll_bonus.) `miracle_die`: an Act of Faith - that
    # Miracle dice instead of the D6.
    from app.seeds.factions.adepta_sororitas import acts_of_faith

    _check_unit(game, unit)
    if "advance" not in allowed_kinds(game, unit):
        raise _bad_request("that unit can't Advance")
    move = unit_move(game, unit)
    if move is not None and move.advance_roll is not None:
        # Already rolled: that roll stands.
        if miracle_die is not None:
            raise _bad_request("that unit has already rolled its Advance roll")
        return move

    def roll() -> int:
        # (Translocation Shroud: no roll - 6" more Move instead.)
        if has_ability(unit, TRANSLOCATION_SHROUD):
            return SHROUD_ADVANCE
        if miracle_die is not None:
            die = acts_of_faith.perform(game, unit, acts_of_faith.ADVANCE, miracle_die)
        else:
            die = dice.randint(1, 6)
        total = max(0, die + roll_bonus(game, unit, "advance"))
        # (Halved - Gravitic Pulse - rounding up.)
        from app.services.in_game import activations

        return (total + 1) // 2 if activations.halved(game, unit) else total

    if move is not None:
        # Already moved (normally) this phase: roll now.
        move.advance_roll = roll()
        return move
    move = GameUnitMove(
        unit_id=unit.id,
        battle_round=game.battle_round,
        turn_seat=game.turn_seat,
        kind="advance",
        advance_roll=roll(),
        completed=False,
    )
    game.unit_moves.append(move)
    return move


def can_reroll_advance(game: Game, unit: Unit) -> bool:
    # Whether the unit can re-roll its Advance roll now: an ability lets it
    # (e.g. Karnivore), it's rolled but hasn't Advanced, and it hasn't
    # re-rolled already this phase.
    from app.seeds import datasheet_abilities

    move = unit_move(game, unit)
    # (Its models' abilities, and their wargear's - e.g. a sacred banner.)
    names = {a.name for m in unit.unit_models for a in m.model.abilities} | {
        a.name for m in unit.unit_models for g in m.wargear for a in g.abilities
    }
    return (
        move is not None
        and move.advance_roll is not None
        and not (move.completed and move.kind == "advance")
        and bool(names & datasheet_abilities.ADVANCE_REROLLS)
        and not miracle_rolled(game, unit, "advance")
        and not any(
            m.unit_id == unit.id
            and m.battle_round == game.battle_round
            and m.turn_seat == game.turn_seat
            for m in mission_state.marked(game, ADVANCE_REROLLED)
        )
    )


def miracle_rolled(game: Game, unit: Unit, roll: str) -> bool:
    # Whether a Miracle dice substituted the unit's `roll` this phase (an
    # Act of Faith): it can't be re-rolled.
    from app.seeds.factions.adepta_sororitas import acts_of_faith

    return acts_of_faith.substituted(game, unit, roll)


def reroll_advance(game: Game, unit: Unit) -> GameUnitMove:
    _check_unit(game, unit)
    if not can_reroll_advance(game, unit):
        raise _bad_request("that unit can't re-roll its Advance roll")
    move = unit_move(game, unit)
    move.advance_roll = max(0, dice.randint(1, 6) + roll_bonus(game, unit, "advance"))
    mission_state.mark(game, deployment.owner(game, unit).seat, ADVANCE_REROLLED, unit.id)
    return move


def check_move(
    game: Game,
    unit: Unit,
    kind: str,
    placement: dict[int, tuple[float, float, float]],
    take_to_skies: bool = False,
    mobile: bool = False,
) -> Placement:
    # Whether the unit could make a `kind` move to `placement` ((x, y,
    # rotation) by unit model id - every model in it, moved or not), taking
    # to the skies if it says so (and can FLY) - or, for a Super-heavy
    # Walker, `mobile` (through terrain).
    _check_unit(game, unit)
    take_to_skies = take_to_skies and can_fly(unit)
    kinds = allowed_kinds(game, unit)
    if kind not in kinds:
        if kinds == ["fall_back"]:
            raise _bad_request("that unit is within Engagement Range: it can only Fall Back")
        if kinds == ["advance"]:
            raise _bad_request("that unit has rolled to Advance: it Advances this phase")
        if not kinds:
            raise _bad_request("AIRCRAFT units only make ingress moves")
        raise _bad_request("only a unit within Engagement Range can Fall Back")
    move = unit_move(game, unit)
    if kind == "advance" and (move is None or move.advance_roll is None):
        raise _bad_request("roll for the Advance before moving")
    # Every model it has left (destroyed ones are off the battlefield).
    models, bases = deployment.unit_bases(
        unit, placement, deployment.models_on_battlefield(game, unit)
    )
    start = _start_bases(game, unit)
    problems = deployment.physical_problems(
        game, models, bases, deployment.placed_bases(game, unit)
    )
    enemies = _enemy_bases(game, unit)
    from app.seeds.factions.death_guard import unit_abilities as death_guard_units

    # How far each model moves: round dense terrain and enemy models, unless
    # it can go through them (see app/services/in_game/pathing.py).
    change = _move_change(game, unit)
    pather = pathing.for_unit(
        game, unit, start,
        max((allowance(m, kind, move, take_to_skies, change) for m in models), default=0),
        through(game, unit, kind, take_to_skies),
        (mobile and pathing.is_super_heavy_walker(unit))
        or _moves_through(unit, kind),
    )
    # Transdimensional Displacement: an Advance move anywhere, as long as it
    # ends more than 8" from every enemy model.
    displaced = kind == "advance" and has_ability(unit, TRANSDIMENSIONAL_DISPLACEMENT) and all(
        deployment.gap(b, e) > DISPLACEMENT_CLEARANCE + TOLERANCE for b in bases.values() for e in enemies
    )
    for model in models:
        found = []
        limit = allowance(model, kind, move, take_to_skies, change)
        if not displaced and (problem := pathing.too_far(pather, start[model.id], bases[model.id], limit)):
            found.append(problem)
        if any(
            deployment.gap(bases[model.id], enemy) <= ENGAGEMENT_RANGE + TOLERANCE
            for enemy in enemies
        ):
            found.append("would end within Engagement Range of an enemy model")
        if kind == "advance" and (
            blocker := death_guard_units.advance_blockers(game, unit, [bases[model.id]])
        ):
            found.append(f"would end an Advance within {blocker}")
        problems[model.id] = found + problems[model.id]
    result = deployment.summarise(models, problems)
    result.paths = pather.bends(start, bases)
    return result


def check_free_move(
    game: Game,
    unit: Unit,
    placement: dict[int, tuple[float, float, float]],
    start: dict[int, tuple[float, float, float]],
    reach: float,
) -> Placement:
    # Whether the unit could make a Normal move of up to `reach` from `start`
    # to `placement`, outside the movement phase (e.g. a Scouts move, or Ride
    # the Thermals): on the battlefield, not overlapping, in coherency, each
    # model within reach (round dense terrain), and none ending within
    # Engagement Range of an enemy model.
    models, bases = deployment.unit_bases(
        unit, placement, deployment.models_on_battlefield(game, unit)
    )
    every = {m.id: m for m in unit.unit_models}
    starts = {
        i: deployment.base_at(every[i], x, y, rotation) for i, (x, y, rotation) in start.items()
    }
    problems = deployment.physical_problems(
        game, models, bases, deployment.placed_bases(game, unit)
    )
    enemies = _enemy_bases(game, unit)
    pather = pathing.for_unit(game, unit, starts, reach)
    for model in models:
        found = []
        if problem := pathing.too_far(pather, starts[model.id], bases[model.id], reach):
            found.append(problem)
        if any(
            deployment.gap(bases[model.id], e) <= ENGAGEMENT_RANGE + TOLERANCE for e in enemies
        ):
            found.append("would end within Engagement Range of an enemy model")
        problems[model.id] = found + problems[model.id]
    result = deployment.summarise(models, problems)
    result.paths = pather.bends(starts, bases)
    return result


def check_reach_or_further(
    game: Game,
    unit: Unit,
    placement: dict[int, tuple[float, float, float]],
    reach: float,
    further: tuple[float, tuple[str, ...], float] | None,
    name: str,
) -> Placement:
    # As check_free_move from where the unit is now, up to `reach` - or, with
    # `further` (inches, keywords, inches), up to further than that, if every
    # model ends wholly within the last inches of a friendly unit with those
    # keywords (e.g. Ride the Thermals, Tactica Obliqua).
    limit = max(reach, further[0]) if further else reach
    start = current_positions(game, unit)
    result = check_free_move(game, unit, placement, start, limit)
    if not further or further[0] <= reach:
        return result
    _, keywords, within = further
    every = {m.id: m for m in unit.unit_models}
    starts = {i: deployment.base_at(every[i], *xyr) for i, xyr in start.items()}
    ends = {i: deployment.base_at(every[i], *placement[i]) for i in start if i in placement}
    pather = pathing.for_unit(game, unit, starts, limit)
    if any(pathing.too_far(pather, starts[i], ends[i], reach) for i in ends):
        near = any(
            all(
                regions.base_wholly_within_of(b, regions.unit_bases(game, other), within)
                for b in ends.values()
            )
            for other in regions.friendly_units_with(game, unit, keywords)
        )
        if not near:
            result.problems.append(
                f'{name}: moving more than {reach:g}", every model must end wholly within '
                f'{within:g}" of a friendly {" ".join(keywords)} unit'
            )
    return result


def current_positions(game: Game, unit: Unit) -> dict[int, tuple[float, float, float]]:
    # Where the unit's models (on the battlefield) are now.
    placed = deployment.positions(game)
    return {
        m.id: (placed[m.id].x, placed[m.id].y, placed[m.id].rotation)
        for m in unit.unit_models
        if m.id in placed
    }


def place(game: Game, placement: dict[int, tuple[float, float, float]]) -> None:
    # Puts the models where `placement` says (they're on the battlefield).
    placed = deployment.positions(game)
    for unit_model_id, (x, y, rotation) in placement.items():
        position = placed[unit_model_id]
        position.x, position.y, position.rotation = x, y, rotation


def move_unit(
    game: Game,
    unit: Unit,
    kind: str,
    placement: dict[int, tuple[float, float, float]],
    take_to_skies: bool = False,
    mobile: bool = False,
) -> None:
    # Moves the unit, if it can make that move.
    result = check_move(game, unit, kind, placement, take_to_skies, mobile)
    if not result.valid:
        raise _bad_request("can't move it there: " + "; ".join(result.problems))
    # Selected to Fall Back: enemy rules that happen then (e.g. Soulrot Flux's
    # mortal wounds, Mireslick's Leadership test - failed, it stays put).
    if kind == "fall_back":
        from app.seeds.factions.death_guard import unit_abilities as death_guard_units

        if not death_guard_units.selected_to_fall_back(game, unit):
            return
    # A Desperate Escape: a hazard roll for each model first (once a phase).
    if desperate(game, unit, kind):
        _desperate_escape(game, unit)
        placed = deployment.positions(game)
        placement = {i: xyr for i, xyr in placement.items() if i in placed}
        if not placement:
            return
    placed = deployment.positions(game)
    start = start_positions(game, unit)
    # How far its furthest-moved model is from where it started the phase
    # (e.g. for shooting: whether it moved less than 3", or not at all).
    bases = _start_bases(game, unit)
    pather = pathing.for_unit(game, unit, bases, 100)
    models = {m.id: m for m in unit.unit_models}

    def moved(i: int, x: float, y: float, rotation: float) -> float:
        end = deployment.base_at(models[i], x, y, rotation)
        return pather.distance(bases[i], end, cap=1000) or math.hypot(
            x - start[i][0], y - start[i][1]
        )

    distance = max(moved(i, *xyr) for i, xyr in placement.items())
    move = unit_move(game, unit)
    if move is None:
        move = GameUnitMove(
            unit_id=unit.id,
            battle_round=game.battle_round,
            turn_seat=game.turn_seat,
            kind=kind,
        )
        game.unit_moves.append(move)
    if not move.starts:
        move.starts = [
            GameUnitMoveStart(unit_model_id=i, x=x, y=y, rotation=rotation)
            for i, (x, y, rotation) in start.items()
        ]
    for unit_model_id, (x, y, rotation) in placement.items():
        position = placed[unit_model_id]
        position.x, position.y, position.rotation = x, y, rotation
    # It may have rolled to Advance and then moved normally.
    move.kind = kind
    move.distance = round(distance, 3)
    move.completed = True
    mission_state.after_move(game, unit)
    _moved_over_mortals(game, unit, kind, start, placement)
    if mobile:
        _super_heavy_walker(game, unit)
    # Enemy units it ended its move near that can react (e.g. Tactica
    # Obliqua). (Imported here: reactive_move imports this module.)
    from app.services.in_game import reactive_move

    reactive_move.after_enemy_move(game, unit)


def moved_over(
    game: Game,
    unit: Unit,
    start: dict[int, tuple[float, float, float]],
    placement: dict[int, tuple[float, float, float]],
) -> dict[int, int]:
    # The enemy units the unit's models moved over, going straight from
    # `start` to `placement`: {unit id: how many of its models did}.
    models = {m.id: m for m in unit.unit_models}
    found: dict[int, int] = {}
    for enemy in _enemy_units(game, unit):
        bases = list(_unit_bases(game, enemy).values())
        count = 0
        for i, (x, y, rotation) in placement.items():
            if i not in start or i not in models:
                continue
            reach = max(deployment.base_at(models[i], x, y, rotation).semi_axes)
            a, b = start[i][:2], (x, y)
            if any(
                _segment_distance((e.x, e.y), a, b) <= max(e.semi_axes) + reach
                for e in bases
            ):
                count += 1
        if count:
            found[enemy.id] = count
    return found


def _segment_distance(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2)) if length2 else 0.0
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def _enemy_units(game: Game, unit: Unit) -> list[Unit]:
    seat = deployment.owner(game, unit).seat
    placed = deployment.positions(game)
    return [
        u
        for p in game.players
        if p.seat != seat
        for u in deployment.deployable_units(p)
        if deployment.is_deployed(u, placed)
    ]


def _unit_bases(game: Game, unit: Unit) -> dict[int, deployment.Base]:
    placed = deployment.positions(game)
    return {
        m.id: deployment.base_at(m, placed[m.id].x, placed[m.id].y, placed[m.id].rotation)
        for m in unit.unit_models
        if m.id in placed
    }


def _moved_over_mortals(
    game: Game,
    unit: Unit,
    kind: str,
    start: dict[int, tuple[float, float, float]],
    placement: dict[int, tuple[float, float, float]],
) -> None:
    # Abilities that, as the unit ends a move of some kinds, roll a D6 for
    # each of its models against an enemy unit it moved over (e.g. Wraith
    # Form: each 4+, a mortal wound) - once a phase, however often it's
    # moved again. The enemy unit is the one most of its models moved over.
    from app.seeds import datasheet_abilities
    from app.services.in_game import casualties

    config = datasheet_abilities.MOVED_OVER_MORTALS
    names = {a.name for m in deployment.models_on_battlefield(game, unit) for a in m.model.abilities}
    rules = [config[n] for n in sorted(names & set(config)) if kind in config[n]["kinds"]]
    if not rules:
        return
    seat = deployment.owner(game, unit).seat
    if any(
        m.unit_id == unit.id and m.battle_round == game.battle_round
        and m.turn_seat == game.turn_seat
        for m in mission_state.marked(game, MOVED_OVER, seat)
    ):
        return
    over = moved_over(game, unit, start, placement)
    if not over:
        return
    mission_state.mark(game, seat, MOVED_OVER, unit.id)
    target = deployment.find_unit(game, min(over, key=lambda i: (-over[i], i)))
    rolls = [dice.randint(1, 6) for _ in deployment.models_on_battlefield(game, unit)]
    wounds = sum(r >= rules[0]["roll"] for r in rolls)
    if wounds:
        casualties.mortal_wounds(game, target, wounds, destroyed_by=unit)


def _desperate_escape(game: Game, unit: Unit) -> None:
    # A hazard roll for each model in the unit (06.03): each failed one, 1
    # mortal wound - 3 if every model is a MONSTER/VEHICLE. Once a phase.
    from app.services.combat import hazard_failed, hazard_wounds
    from app.services.in_game import casualties

    seat = deployment.owner(game, unit).seat
    if any(
        m.unit_id == unit.id and m.battle_round == game.battle_round
        and m.turn_seat == game.turn_seat
        for m in mission_state.marked(game, DESPERATE_ESCAPE, seat)
    ):
        return
    mission_state.mark(game, seat, DESPERATE_ESCAPE, unit.id)
    # (Scuttling Walker: passed automatically.)
    if has_ability(unit, SCUTTLING_WALKER):
        return
    from app.seeds import datasheet_abilities
    from app.seeds.factions.death_guard import unit_abilities as death_guard_units

    # (Worsened - e.g. Enfeebling Miasma: -1 while Battle-shocked.)
    penalty = death_guard_units.desperate_penalty(game, unit)

    models = deployment.models_on_battlefield(game, unit)
    per = hazard_wounds([{k.name for k in m.model.keywords} for m in models])
    rolls = [dice.randint(1, 6) for _ in models]
    # (Failed tests re-rolled, if an ability lets it - e.g. Dynamic Efficiency.)
    if {a.name for m in models for a in m.model.abilities} & (
        datasheet_abilities.DESPERATE_ESCAPE_REROLLS
    ):
        rolls = [dice.randint(1, 6) if hazard_failed(r - penalty) else r for r in rolls]
    failed = sum(hazard_failed(r - penalty) for r in rolls)
    if failed:
        casualties.mortal_wounds(game, unit, failed * per)


def _super_heavy_walker(game: Game, unit: Unit) -> None:
    # A Super-heavy Walker that was MOBILE for its move rolls a D6 when it
    # ends: on a 1, it's Battle-shocked (24.35). Once a phase (moving it
    # again doesn't roll again).
    # (Imported here: battle_shock imports this module's users.)
    from app.services.in_game import battle_shock

    if not pathing.is_super_heavy_walker(unit):
        return
    seat = deployment.owner(game, unit).seat
    if any(
        m.unit_id == unit.id
        and m.battle_round == game.battle_round
        and m.turn_seat == game.turn_seat
        for m in mission_state.marked(game, SUPER_HEAVY_ROLL, seat)
    ):
        return
    mission_state.mark(game, seat, SUPER_HEAVY_ROLL, unit.id)
    roll = dice.randint(1, 6)
    if roll == 1:
        battle_shock.battle_shock_outright(game, unit, pathing.SUPER_HEAVY_WALKER, roll)


def reset_move(game: Game, unit: Unit) -> None:
    # Puts the unit's models back where they started the phase, as if it
    # hadn't moved (an Advance roll stands).
    _check_unit(game, unit)
    move = unit_move(game, unit)
    if move is None or not move.completed:
        return
    placed = deployment.positions(game)
    for unit_model_id, (x, y, rotation) in start_positions(game, unit).items():
        position = placed[unit_model_id]
        position.x, position.y, position.rotation = x, y, rotation
    if move.advance_roll:
        move.kind = "advance"
        move.completed = False
        move.distance = None
        move.starts = []
    else:
        game.unit_moves.remove(move)
