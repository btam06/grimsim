from __future__ import annotations

from fastapi import HTTPException

from app.models import Unit
from app.engine.state import (
    Game,
    GameModelDamage,
    GameModelPosition,
    GameMovementEnded,
    GameUnitMove,
)
from app.engine.state import GameBattleFormation
from app.engine.state import RESERVES_DESTROYED
from app.seeds import factions as faction_seeds
from app.services.in_game import deployment
from app.services.in_game.deployment import TOLERANCE, Base, Placement, gap

# Bringing units in from Strategic Reserves (see
# app/services/in_game/battle_formations.py). In their movement phase, from
# the second battle round, a player can set up their units from Reserves -
# each counts as having made a Normal move (it can't move again that phase):
#
# - every model at least 8" from every enemy model;
# - in the second battle round, wholly within 6" of a battlefield edge, and
#   not in the opponent's deployment zone; from the third, wholly within 6"
#   of a battlefield edge;
# - a unit whose every model has Deep Strike can be set up anywhere (still 8"
#   from enemy models);
# - on the battlefield, not overlapping other models or terrain features, and
#   in coherency, as when deploying (see app/services/in_game/deployment.py).
#
# At the end of their opponent's movement phase (once they've finished
# moving), a player can use the Rapid Ingress stratagem to set up a unit
# from Reserves the same way - or, using its Teleport Homer token (see
# app/seeds/factions/space_marines/teleport_homer.py), within 3" of that
# instead. A Strategic Reserves unit that hasn't arrived by the end of the
# third battle round is destroyed.
#
# Some enhancements change how the bearer's unit arrives
# (faction_seeds.ARRIVAL_ENHANCEMENTS): it can make an ingress move - arrive
# in its own movement phase of the first battle round, as in the second
# (Corporeum Reliquary) - or it has Deep Strike, and Rapid Ingress costs it
# less (Beacon Angelis, for a KILL TEAM unit).
#
# Some stratagems place a unit back in Strategic Reserves (game action
# "strategic_reserves" - e.g. Gunship Extraction): at the end of the
# opponent's fight phase, one of the player's units on the battlefield, not
# within Engagement Range of an enemy unit, is taken off it.

FIRST_ROUND = 2
LAST_ROUND = 3
ENEMY_DISTANCE = 8.0
# Eternity Gate: arriving wholly within this of the Monolith, unengaged.
GATE_RANGE = 6.0
GATE_ENGAGEMENT = 2.0
EDGE_DISTANCE = 6.0
DEEP_STRIKE = "Deep Strike"
RAPID_INGRESS = "Rapid Ingress"
# The kind of move (see GameUnitMove) a unit's arrival counts as.
ARRIVED = "reinforcements"
BOARD_WIDTH, BOARD_HEIGHT = 60.0, 44.0


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=400, detail=detail)


def in_reserves(game: Game, unit: Unit) -> bool:
    f = deployment.battle_formation(game, unit)
    return f is not None and f.place == "reserves"


def reserve_units(game: Game, seat: int) -> list[Unit]:
    # The player's units still in Strategic Reserves.
    player = next(p for p in game.players if p.seat == seat)
    return [u for u in deployment.deployable_units(player) if in_reserves(game, u)]


def _arrivals(unit: Unit) -> list[dict]:
    # How the enhancements in the unit change its arrival - those whose
    # keywords (if any) one of its models has.
    keywords = {k.name for m in unit.unit_models for k in m.model.keywords}
    found = []
    for unit_model in unit.unit_models:
        enhancement = unit_model.enhancement
        arrival = faction_seeds.ARRIVAL_ENHANCEMENTS.get(enhancement.name) if enhancement else None
        if arrival and (not arrival.get("keywords") or set(arrival["keywords"]) & keywords):
            found.append(arrival)
    return found


def has_deep_strike(unit: Unit, game: Game | None = None) -> bool:
    # Every model has Deep Strike, or an enhancement gives the unit it - or,
    # in `game`, a rule did at Declare Battle Formations (e.g. Thunderhawk
    # Insertion).
    from app.services.in_game import battle_formations

    return (
        all(any(a.name == DEEP_STRIKE for a in m.model.abilities) for m in unit.unit_models)
        or any(a.get("deep_strike") for a in _arrivals(unit))
        or (game is not None and battle_formations.granted(game, unit, DEEP_STRIKE))
        # (Or a stratagem this phase - e.g. Hidden Amongst the Dead.)
        or (game is not None and _stratagem_deep_strike(game, unit))
    )


def _stratagem_deep_strike(game: Game, unit: Unit) -> bool:
    from app.services.in_game import stratagem_selections

    return stratagem_selections.deep_strike(game, unit)


def rapid_ingress_discount(unit: Unit) -> int:
    # What an enhancement takes off Rapid Ingress's cost for the unit.
    return sum(a.get("rapid_ingress_discount", 0) for a in _arrivals(unit))


def ingress_move(unit: Unit) -> bool:
    # Whether an enhancement - or an ability (e.g. Aerial Deployment) - lets
    # the unit arrive in the first battle round.
    from app.seeds import datasheet_abilities

    config = datasheet_abilities.FIRST_ROUND_INGRESS
    return any(a.get("first_round") for a in _arrivals(unit)) or any(
        a.name in config for m in unit.unit_models for a in m.model.abilities
    )


def _denial(game: Game, unit: Unit, how) -> float:
    # A REINFORCEMENT_DENIAL entry's reach now: inches, or {"range", and
    # "on_controlled_objective": only while its unit's within range of an
    # objective its player controls - e.g. Obelisk Node Control} (0: none).
    if not isinstance(how, dict):
        return how
    if how.get("on_controlled_objective"):
        from app.services.in_game import objectives

        if not any(objectives.unit_controls(game, unit, c) for c in objectives.control(game)):
            return 0
    return how["range"]


def round_bonus(unit: Unit) -> int:
    # How many battle rounds later than it is the unit sets up from Reserves
    # as (datasheet_abilities RESERVE_ROUND_BONUS - e.g. Bestial Raiders: 1).
    from app.seeds import datasheet_abilities

    config = datasheet_abilities.RESERVE_ROUND_BONUS
    from app.services.list_building import enhancements as enhancement_rules

    # (Its own, or an enhancement's - e.g. Lord of the Walking Pox.)
    return max((config[n] for n in enhancement_rules.unit_ability_names(unit) if n in config), default=0)


def _denied(game: Game, seat: int) -> list[tuple[Base, float]]:
    # The enemy models (on the battlefield) that reinforcements can't be set
    # up near, and how near: those with an ability in REINFORCEMENT_DENIAL
    # (e.g. Cogitative Instincts: 12", horizontally).
    from app.seeds import datasheet_abilities

    config = datasheet_abilities.REINFORCEMENT_DENIAL
    if not config:
        return []
    placed = deployment.positions(game)
    found = []
    for player in game.players:
        if player.seat == seat:
            continue
        for unit in deployment.deployable_units(player):
            for m in unit.unit_models:
                reach = max(
                    (_denial(game, unit, config[a.name]) for a in m.model.abilities if a.name in config),
                    default=0,
                )
                if reach and m.id in placed:
                    p = placed[m.id]
                    found.append((deployment.base_at(m, p.x, p.y, p.rotation), reach))
    return found


def movement_ended(game: Game) -> bool:
    # Whether the player whose turn it is has finished moving this movement
    # phase (it's the end of the phase: Rapid Ingress time).
    return any(
        m.battle_round == game.battle_round and m.turn_seat == game.turn_seat
        for m in game.movements_ended
    )


def end_movement(game: Game) -> None:
    game.movements_ended.append(
        GameMovementEnded(battle_round=game.battle_round, turn_seat=game.turn_seat)
    )


def ingressed(game: Game, unit: Unit) -> bool:
    # Whether the unit made an ingress move and hasn't reached a Charge phase
    # since: until then it can't make any other kind of move (20.04).
    return game.phase in ("movement", "shooting") and any(
        m.unit_id == unit.id
        and m.kind == ARRIVED
        and m.battle_round == game.battle_round
        and m.turn_seat == game.turn_seat
        for m in game.unit_moves
    )


def arrival_round(game: Game, unit: Unit | None = None, rapid_ingress: bool = False) -> bool:
    # Whether units can arrive from Reserves this battle round - or, given
    # one, whether that unit can (one that can make an ingress move can in
    # the first, but not by Rapid Ingress - nor can one that must arrive,
    # e.g. Tunnelling Horrors).
    if game.battle_round >= FIRST_ROUND:
        return True
    return unit is not None and not rapid_ingress and (
        ingress_move(unit) or must_arrive(game, unit)
    )


# --- going into Strategic Reserves at the end of the opponent's turn (e.g.
# Tunnelling Horrors: declared during it, if the unit's unengaged then - and
# it must make an ingress move in its player's next Movement phase, even
# their first) - see datasheet_abilities TURN_END_RESERVES ---


def _turn_end_config() -> dict:
    from app.seeds import datasheet_abilities

    return datasheet_abilities.TURN_END_RESERVES


def _turn_end_ability(game: Game, unit: Unit) -> str | None:
    from app.services.list_building import enhancements as enhancement_rules

    if not deployment.models_on_battlefield(game, unit):
        return None
    names = enhancement_rules.unit_ability_names(unit)
    return next(iter(sorted(names & set(_turn_end_config()))), None)


def turn_end_reason(game: Game, seat: int, unit: Unit) -> str | None:
    # Why the player can't declare the unit going into Strategic Reserves at
    # the end of this turn, or None.
    from app.services.in_game import fighting

    if game.status != "in_progress" or game.turn_seat in (None, seat):
        return "it's declared in the opponent's turn"
    if deployment.owner(game, unit).seat != seat:
        return "it isn't one of their units"
    if (ability := _turn_end_ability(game, unit)) is None:
        return "it has no ability to"
    if _turn_end_config()[ability].get("once") == "battle" and any(
        r.unit_id == unit.id and r.ability == ability
        and (r.battle_round, r.turn_seat) != (game.battle_round, game.turn_seat)
        for r in game.turn_end_reserves
    ):
        return f"{ability} can only be used once per battle"
    if any(
        r.unit_id == unit.id and (r.battle_round, r.turn_seat) == (game.battle_round, game.turn_seat)
        for r in game.turn_end_reserves
    ):
        return "it's already going into Strategic Reserves at the end of this turn"
    if fighting.engaged(game, unit):
        return "it's within Engagement Range of an enemy unit"
    return None


def turn_end_units(game: Game) -> list[tuple[Unit, bool]]:
    # Units that could go into Strategic Reserves at the end of this turn,
    # and those declared to: (unit, declared).
    found = []
    for player in game.players:
        for unit in deployment.deployable_units(player):
            declared = any(
                r.unit_id == unit.id and not r.resolved
                and (r.battle_round, r.turn_seat) == (game.battle_round, game.turn_seat)
                for r in game.turn_end_reserves
            )
            if declared or (
                deployment.models_on_battlefield(game, unit)
                and turn_end_reason(game, player.seat, unit) is None
            ):
                found.append((unit, declared))
    return found


def declare_turn_end(game: Game, seat: int, unit: Unit, cancel: bool = False) -> None:
    current = [
        r for r in game.turn_end_reserves
        if r.unit_id == unit.id and not r.resolved
        and (r.battle_round, r.turn_seat) == (game.battle_round, game.turn_seat)
    ]
    if cancel:
        if not current or current[0].seat != seat:
            raise _bad_request("that unit isn't going into Strategic Reserves this turn")
        game.turn_end_reserves.remove(current[0])
        return
    if (reason := turn_end_reason(game, seat, unit)) is not None:
        raise _bad_request(f"it can't: {reason}")
    from app.engine.state import GameTurnEndReserves

    game.turn_end_reserves.append(
        GameTurnEndReserves(
            seat=seat, unit_id=unit.id, ability=_turn_end_ability(game, unit),
            battle_round=game.battle_round, turn_seat=game.turn_seat,
        )
    )


def resolve_turn_end(game: Game) -> None:
    # The end of the turn: units declared go into Strategic Reserves - if
    # they're still on the battlefield and unengaged.
    from app.services.in_game import fighting, mission_state

    for record in game.turn_end_reserves:
        if record.resolved or (record.battle_round, record.turn_seat) != (
            game.battle_round, game.turn_seat
        ):
            continue
        unit = deployment.find_unit(game, record.unit_id)
        if not deployment.models_on_battlefield(game, unit) or fighting.engaged(game, unit):
            game.turn_end_reserves.remove(record)
            continue
        models = {m.id for m in unit.unit_models}
        for position in [p for p in game.model_positions if p.unit_model_id in models]:
            game.model_positions.remove(position)
        game.battle_formations.append(GameBattleFormation(unit_id=unit.id, place="reserves"))
        mission_state.mark(game, record.seat, REPOSITIONED, unit.id)
        record.resolved = True


def must_arrive(game: Game, unit: Unit) -> bool:
    # Whether the unit went into Strategic Reserves at the end of its
    # opponent's turn and must arrive in its player's next Movement phase.
    return in_reserves(game, unit) and any(
        r.unit_id == unit.id and r.resolved for r in game.turn_end_reserves
    )


def still_to_arrive(game: Game) -> list[Unit]:
    # The player whose turn it is's units that must arrive this Movement
    # phase and haven't.
    if game.phase != "movement":
        return []
    return [u for u in reserve_units(game, game.turn_seat) if must_arrive(game, u)]


def _extent(base: Base) -> tuple[float, float, float, float]:
    points = deployment.outline(base)
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def near_an_edge(base: Base) -> bool:
    # Wholly within 6" of a battlefield edge.
    x0, y0, x1, y1 = _extent(base)
    d = EDGE_DISTANCE + TOLERANCE
    return x1 <= d or x0 >= BOARD_WIDTH - d or y1 <= d or y0 >= BOARD_HEIGHT - d


def check_turn(game: Game, unit: Unit, rapid_ingress: bool = False) -> None:
    # That the unit can arrive now: it's in Strategic Reserves, it's the
    # movement phase of a battle round units can arrive in, and it's its
    # owner's turn to move (and they haven't finished) - or, with Rapid
    # Ingress, it's the end of their opponent's.
    if game.status != "in_progress" or game.phase != "movement":
        raise _bad_request("units arrive from Reserves in the movement phase")
    if not in_reserves(game, unit):
        raise _bad_request("that unit isn't in Strategic Reserves")
    if not arrival_round(game, unit, rapid_ingress):
        raise _bad_request("units can't arrive from Reserves in the first battle round")
    seat = deployment.owner(game, unit).seat
    if rapid_ingress:
        if seat == game.turn_seat:
            raise _bad_request("Rapid Ingress is used in the opponent's movement phase")
        if not movement_ended(game):
            raise _bad_request("Rapid Ingress is used at the end of the movement phase")
    else:
        if seat != game.turn_seat:
            raise _bad_request("only the player whose turn it is can bring units in")
        if movement_ended(game):
            raise _bad_request("the movement phase is over")


def check_arrival(
    game: Game,
    unit: Unit,
    placement: dict[int, tuple[float, float, float]],
    homer: bool = False,
) -> Placement:
    # Whether the unit could arrive with its models at `placement` - with
    # `homer`, at its Teleport Homer token (within 3" of it, anywhere else).
    from app.seeds.factions.space_marines import teleport_homer

    models, bases = deployment.unit_bases(unit, placement)
    others = deployment.placed_bases(game, unit)
    seat = deployment.owner(game, unit).seat
    enemies = [b for p, _, b in others if p.seat != seat]
    problems = deployment.physical_problems(game, models, bases, others)
    deep_strike = has_deep_strike(unit, game)
    layout = game.layout
    side = "attacker" if seat == game.attacker_seat else "defender"
    enemy_side = "defender" if side == "attacker" else "attacker"
    enemy_zone = layout.deployment.zone(enemy_side) if layout and layout.deployment else None
    denied = _denied(game, seat)
    # Through an Eternity Gate: wholly within 6" of the Monolith, unengaged
    # (instead of 8" away and by an edge) - even in the enemy deployment zone.
    from app.services.in_game import activations
    from app.services.in_game.regions import base_wholly_within_of

    gate = activations.gate_traveller(game, unit)
    gate_bases = (
        [
            deployment.base_at(m, p.x, p.y, p.rotation)
            for m in deployment.models_on_battlefield(game, gate)
            if (p := deployment.positions(game).get(m.id)) is not None
        ]
        if gate is not None
        else []
    )
    if gate is not None:
        for model in models:
            base = bases[model.id]
            found = []
            if not base_wholly_within_of(base, gate_bases, GATE_RANGE):
                found.append(f'isn\'t wholly within {GATE_RANGE:g}" of the Eternity Gate')
            if any(gap(base, e) <= GATE_ENGAGEMENT + TOLERANCE for e in enemies):
                found.append("would be within Engagement Range of an enemy model")
            if any(gap(base, b) < reach - TOLERANCE for b, reach in denied):
                found.append("is within range of an enemy model that stops reinforcements")
            problems[model.id] = found + problems[model.id]
        return deployment.summarise(models, problems)
    # (Closer to some enemy units, with some rules - e.g. Death Approaches:
    # 6" from Afflicted ones.)
    from app.seeds.factions.death_guard import unit_abilities as death_guard_units

    closer: dict[int, float] = {}
    if deep_strike:
        arriving = list(bases.values())
        for p, enemy_model, _ in others:
            if p.seat == seat or enemy_model.unit_id in closer:
                continue
            enemy_unit = deployment.find_unit(game, enemy_model.unit_id)
            reach = death_guard_units.arrival_distance(game, unit, enemy_unit, arriving)
            closer[enemy_model.unit_id] = ENEMY_DISTANCE if reach is None else reach
    enemy_reach = [
        (b, closer.get(m.unit_id, ENEMY_DISTANCE)) for p, m, b in others if p.seat != seat
    ]
    for model in models:
        base = bases[model.id]
        found = []
        if any(gap(base, e) < reach - TOLERANCE for e, reach in enemy_reach):
            reach = min(r for e, r in enemy_reach if gap(base, e) < r - TOLERANCE)
            found.append(f'is within {reach:g}" of an enemy model')
        if any(gap(base, b) < reach - TOLERANCE for b, reach in denied):
            reach = max(r for b, r in denied if gap(base, b) < r - TOLERANCE)
            found.append(f'is within {reach:g}" of an enemy model that stops reinforcements')
        if homer:
            found += teleport_homer.homer_problems(game, unit, base)
        elif not deep_strike:
            if not near_an_edge(base):
                found.append('isn\'t wholly within 6" of a battlefield edge')
            elif (
                # (Or earlier, by an ingress move - and a unit that sets up as
                # if it were a battle round later, e.g. Bestial Raiders.)
                game.battle_round + round_bonus(unit) <= FIRST_ROUND
                and enemy_zone
                and deployment.distance_to_polygon(base, enemy_zone) <= TOLERANCE
            ):
                found.append("is in the enemy deployment zone")
        problems[model.id] = found + problems[model.id]
    return deployment.summarise(models, problems)


def bring_in(
    game: Game,
    unit: Unit,
    placement: dict[int, tuple[float, float, float]],
    rapid_ingress: bool = False,
    homer: bool = False,
) -> None:
    # Sets the unit up from Reserves, if it can arrive like that. Brought in in
    # its own movement phase, it counts as having made a Normal move. With
    # `homer` (only by Rapid Ingress), at its Teleport Homer token - which is
    # then removed.
    from app.seeds.factions.space_marines import teleport_homer

    check_turn(game, unit, rapid_ingress)
    if homer and not rapid_ingress:
        raise _bad_request("a Teleport Homer token is used with Rapid Ingress")
    result = check_arrival(game, unit, placement, homer)
    if not result.valid:
        raise _bad_request("can't bring it in there: " + "; ".join(result.problems))
    for unit_model_id, (x, y, rotation) in placement.items():
        game.model_positions.append(
            GameModelPosition(unit_model_id=unit_model_id, x=x, y=y, rotation=rotation)
        )
    game.battle_formations.remove(deployment.battle_formation(game, unit))
    if homer:
        teleport_homer.use(game, unit)
    if not rapid_ingress:
        game.unit_moves.append(
            GameUnitMove(
                unit_id=unit.id,
                battle_round=game.battle_round,
                turn_seat=game.turn_seat,
                kind=ARRIVED,
                completed=True,
            )
        )


# Units placed in Strategic Reserves during the battle (repositioned units -
# 20.02), kept as marked units (see app/services/in_game/mission_state.py).
REPOSITIONED = "repositioned"


def destroy_unarrived(game: Game) -> None:
    # At the end of the third battle round (20.04): every unit still in
    # Strategic Reserves is destroyed - and those embarked in its transports -
    # except repositioned units.
    from app.services.in_game import embarked, mission_state

    repositioned = {m.unit_id for m in mission_state.marked(game, REPOSITIONED)}
    for player in game.players:
        doomed = [u for u in reserve_units(game, player.seat) if u.id not in repositioned]
        doomed += [
            u
            for u in deployment.deployable_units(player)
            if (carrier := embarked.transport(game, u)) is not None
            and carrier.id in {d.id for d in doomed}
        ]
        for unit in doomed:
            deployment.battle_formation(game, unit).place = RESERVES_DESTROYED
            # Destroyed off the battlefield: not a kill for missions (it isn't
            # in the turn record - see app/services/in_game/turn_record.py).
            for unit_model in unit.unit_models:
                game.model_damage.append(
                    GameModelDamage(
                        unit_model_id=unit_model.id,
                        wounds_lost=unit_model.wounds,
                        destroyed=True,
                    )
                )
            # (Still a unit destroyed, for Acts of Faith's Miracle dice.)
            from app.seeds.factions.adepta_sororitas import acts_of_faith

            for unit_model in unit.unit_models:
                acts_of_faith.model_destroyed(game, unit, unit_model)


def aircraft_to_reserves(game: Game) -> None:
    # The end of a turn: the AIRCRAFT units on the battlefield of the player
    # whose turn it isn't go into Strategic Reserves (23.02) - repositioned
    # units, so the end of the third battle round doesn't destroy them.
    from app.services.in_game import mission_state
    from app.services.in_game.movement import is_aircraft

    player = next(p for p in game.players if p.seat != game.turn_seat)
    placed = deployment.positions(game)
    for unit in deployment.deployable_units(player):
        if not is_aircraft(unit) or not deployment.is_deployed(unit, placed):
            continue
        models = {m.id for m in unit.unit_models}
        for position in [p for p in game.model_positions if p.unit_model_id in models]:
            game.model_positions.remove(position)
        game.battle_formations.append(GameBattleFormation(unit_id=unit.id, place="reserves"))
        mission_state.mark(game, player.seat, REPOSITIONED, unit.id)


def extraction_reason(game: Game, seat: int, unit: Unit) -> str | None:
    # Why the player can't place the unit in Strategic Reserves now (a
    # "strategic_reserves" stratagem), or None if they can: it's the end of
    # their opponent's fight phase, and it's one of their units on the
    # battlefield, not within Engagement Range of an enemy unit.
    # (Imported here: fighting imports the game service, which imports this.)
    from app.services.in_game import fighting

    if game.phase != "fight" or game.turn_seat == seat:
        return "units are extracted in the opponent's fight phase"
    if deployment.owner(game, unit).seat != seat:
        return "it isn't one of their units"
    if not deployment.models_on_battlefield(game, unit):
        return "it isn't on the battlefield"
    if fighting.engaged(game, unit):
        return "it's within Engagement Range of an enemy unit"
    if fighting.fight_step(game) != "done":
        return "units are extracted at the end of the fight phase"
    return None


def place_in_reserves(game: Game, seat: int, unit: Unit) -> None:
    # Takes the unit off the battlefield, into Strategic Reserves.
    if (reason := extraction_reason(game, seat, unit)) is not None:
        raise _bad_request(f"it can't be placed in Strategic Reserves: {reason}")
    models = {m.id for m in unit.unit_models}
    for position in [p for p in game.model_positions if p.unit_model_id in models]:
        game.model_positions.remove(position)
    game.battle_formations.append(GameBattleFormation(unit_id=unit.id, place="reserves"))
    from app.services.in_game import mission_state

    mission_state.mark(game, seat, REPOSITIONED, unit.id)
