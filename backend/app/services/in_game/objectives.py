from __future__ import annotations

from dataclasses import dataclass, field

from app.models import Unit, UnitModel
from app.engine.state import Game, GameObjectiveControl, GameSecuredObjective
from app.models.terrain import TerrainObjective
from app.services.in_game import battle_shock, deployment
from app.services.in_game.terrain import area_polygon, within

# Objective control. Objectives are terrain areas (see TerrainObjective): a
# model is on an objective if any part of its base is over one of its areas.
# Each player's Objective Control there is the sum of the OC of their models
# on it (see model_oc - rules can change a model's OC, and a Battle-shocked
# unit's models have 0); the player with more controls it, and in a tie
# neither does. Who controls it is determined at the end of each phase and
# turn (14.02), and stays so until the next: control(game) is that; with
# `live`, who would if it were determined now (a preview).
#
# An objective's kind is the layout's: a home objective (the attacker's or
# the defender's), an expansion objective, or a central one.
#
# Some rules secure an objective at a moment of their own (datasheet_abilities
# SECURES_OBJECTIVES - e.g. Raise the Banner: at the end of your Movement
# phase, objectives this unit is controlling; Objective Scouted: at the end of
# your Command phase). A secured objective remains under its player's control
# - even with none of their models there - until their opponent's OC on it is
# greater than theirs at the end of a phase; then it's no longer secured, and
# its control is worked out as usual.

HOME_KINDS = {"attacker": "attacker_home", "defender": "defender_home"}


def model_oc(game: Game, unit_model: UnitModel, shocked: set[int] | None = None) -> int:
    # A model's Objective Control characteristic in this game now: 0 if its
    # unit is Battle-shocked (`shocked`: those units' ids, if worked out
    # already), less on a Damaged profile. Other rules that change it go here.
    if shocked is None:
        shocked = battle_shock.battle_shocked_ids(game)
    if unit_model.unit_id in shocked:
        return 0
    # A Damaged profile takes some off (e.g. a Knight on 1-10 wounds: 5).
    from app.services.in_game.casualties import damaged_profile

    profile = damaged_profile(game, unit_model)
    oc = (unit_model.model.oc or 0) - (profile[1] if profile else 0)
    from app.seeds.factions.death_guard import unit_abilities as death_guard_units
    from app.services.in_game import unit_effects

    try:
        unit = deployment.find_unit(game, unit_model.unit_id)
    except Exception:
        unit = None

    oc = max(
        0,
        oc
        + _oc_bonus(game, unit_model)
        + _leading_oc(game, unit_model)
        + _aura_oc(game, unit_model)
        + (unit_effects.oc_change(game, unit) if unit is not None else 0)
        # (Death Guard abilities - e.g. Deluge of Nurgle, Extraction of Fresh
        # Disease.)
        + (death_guard_units.oc_change(game, unit, unit_model) if unit is not None else 0),
    )
    if unit is not None:
        # (Scabrous Soulrot: -1, to at least 1.)
        from app.seeds.factions.death_guard import contagion

        oc = contagion.worsen_oc(game, unit, oc)
    return _chittering(game, unit_model, oc)


def _bases_of(game: Game, unit: Unit) -> list:
    placed = deployment.positions(game)
    return [
        deployment.base_at(m, placed[m.id].x, placed[m.id].y, placed[m.id].rotation)
        for m in deployment.models_on_battlefield(game, unit)
        if m.id in placed
    ]


def _models_with(game: Game, seat: int, names) -> list:
    # (unit, unit model) on the battlefield for the player's models with one
    # of the abilities.
    player = next(p for p in game.players if p.seat == seat)
    return [
        (u, m)
        for u in deployment.deployable_units(player)
        for m in deployment.models_on_battlefield(game, u)
        if any(a.name in names for a in m.model.abilities)
    ]


def _aura_oc(game: Game, unit_model: UnitModel) -> int:
    # What friendly OC auras add (datasheet_abilities OC_AURAS - e.g. Carrier
    # Wave: +1 for NECRONS units within 6"), each ability once.
    from app.services.in_game.deployment import TOLERANCE, gap

    config = datasheet_abilities_seeds().OC_AURAS
    if not config:
        return 0
    unit = deployment.find_unit(game, unit_model.unit_id)
    seat = deployment.owner(game, unit).seat
    sources = _models_with(game, seat, config)
    if not sources:
        return 0
    keywords = {k.name for m in unit.unit_models for k in m.model.keywords}
    mine = _bases_of(game, unit)
    placed = deployment.positions(game)
    total = 0
    for name, how in config.items():
        if not set(how["keywords"]) <= keywords:
            continue
        for _, m in sources:
            if not any(a.name == name for a in m.model.abilities) or m.id not in placed:
                continue
            p = placed[m.id]
            base = deployment.base_at(m, p.x, p.y, p.rotation)
            if any(gap(base, b) <= how["range"] + TOLERANCE for b in mine):
                total += how["bonus"]
                break
    return total


CHITTERING_SWARM = "Chittering swarm"


def _chittering(game: Game, unit_model: UnitModel, oc: int) -> int:
    # Chittering swarm: an enemy unit engaged with a unit with it has -1 OC
    # (to at least 1); and a unit with it, within 6" of a friendly CRYPTEK
    # model, has OC 1.
    from app.services.in_game.deployment import TOLERANCE, gap
    from app.services.in_game.movement import ENGAGEMENT_RANGE

    unit = deployment.find_unit(game, unit_model.unit_id)
    seat = deployment.owner(game, unit).seat
    if any(a.name == CHITTERING_SWARM for a in unit_model.model.abilities):
        crypteks = [
            b
            for u in deployment.deployable_units(next(p for p in game.players if p.seat == seat))
            if u.id != unit.id and any(k.name == "CRYPTEK" for m in u.unit_models for k in m.model.keywords)
            for b in _bases_of(game, u)
        ]
        if any(gap(a, b) <= 6.0 + TOLERANCE for a in _bases_of(game, unit) for b in crypteks):
            return 1
        return oc
    if oc <= 1:
        return oc
    swarms = [
        u
        for p in game.players
        if p.seat != seat
        for u, _ in _models_with(game, p.seat, {CHITTERING_SWARM})
    ]
    mine = _bases_of(game, unit)
    for swarm in swarms:
        if any(gap(a, b) <= ENGAGEMENT_RANGE + TOLERANCE for a in mine for b in _bases_of(game, swarm)):
            return max(1, oc - 1)
    return oc


def datasheet_abilities_seeds():
    from app.seeds import datasheet_abilities

    return datasheet_abilities


def _leading_oc(game: Game, unit_model: UnitModel) -> int:
    # What a model on the battlefield leading its unit improves its OC by
    # (datasheet_abilities LEADING_OC - e.g. Unflinching Determination: +1).
    from app.seeds import datasheet_abilities
    from app.services.list_building import enhancements as enhancement_rules

    config = datasheet_abilities.LEADING_OC
    if not config:
        return 0
    unit = deployment.find_unit(game, unit_model.unit_id)
    # (Cheaply, first: nothing in the unit has one.)
    if not enhancement_rules.unit_ability_names(unit) & set(config):
        return 0
    names = {
        n
        for m in deployment.models_on_battlefield(game, unit)
        if enhancement_rules.is_leading(unit, m)
        for n in enhancement_rules.model_ability_names(unit, m)
        if n in config
    }
    # (Some only for models with keywords - e.g. Witherbone Pipes: leading
    # POXWALKERS.)
    return sum(
        _leading_amount(config[n], unit, unit_model) for n in names
    )


def _leading_amount(how, unit: Unit, unit_model: UnitModel) -> int:
    from app.services.list_building import enhancements as enhancement_rules

    if isinstance(how, int):
        return how
    keywords = enhancement_rules.model_keywords(unit, unit_model)
    return how["bonus"] if set(how.get("keywords", ())) <= keywords else 0


def _oc_bonus(game: Game, unit_model: UnitModel) -> int:
    # What its army's detachment rules improve its OC by (e.g. Tyrannical
    # Court: CHAOS KNIGHTS CHARACTER models, by 2).
    from app.seeds import factions as faction_seeds
    from app.services.list_building import enhancements as enhancement_rules

    configs = faction_seeds.OC_BONUSES
    rules = [
        (p, configs[r.name])
        for p in game.players
        for d in p.army_list.detachments
        for r in d.rules
        if r.name in configs
    ]
    if not rules:
        return 0
    unit = deployment.find_unit(game, unit_model.unit_id)
    seat = deployment.owner(game, unit).seat
    keywords = enhancement_rules.model_keywords(unit, unit_model)
    return sum(
        config["bonus"]
        for player, config in rules
        if player.seat == seat and set(config["keywords"]) <= keywords
    )


@dataclass
class ObjectiveControl:
    # One objective: its kind, its terrain areas, each player's total OC on
    # it (by seat), and who controls it (None: no one - a tie).
    objective: TerrainObjective
    oc: dict[int, int] = field(default_factory=dict)
    controller: int | None = None
    # The player who's secured it, if anyone has (and it still is).
    secured_by: int | None = None
    # Who would control it if it were determined now.
    live_controller: int | None = None


def objectives(game: Game) -> list[TerrainObjective]:
    return list(game.layout.objectives) if game.layout is not None else []


def _official(game: Game) -> dict[int, int | None]:
    return {c.objective_id: c.seat for c in game.objective_controls}


def determine(game: Game) -> None:
    # The end of a phase or turn: who controls each objective is determined
    # (14.02).
    live = {c.objective.id: c.controller for c in control(game, live=True)}
    records = {c.objective_id: c for c in game.objective_controls}
    for objective_id, seat in live.items():
        if objective_id in records:
            records[objective_id].seat = seat
        else:
            game.objective_controls.append(
                GameObjectiveControl(objective_id=objective_id, seat=seat)
            )


def control(game: Game, live: bool = False) -> list[ObjectiveControl]:
    # Each objective on the battlefield, each player's OC on it now, and who
    # controls it - as determined at the end of the last phase or turn, or
    # with `live`, as it would be now.
    placed = deployment.positions(game)
    models = [
        (player.seat, unit_model)
        for player in game.players
        for unit in deployment.deployable_units(player)
        for unit_model in unit.unit_models
        if unit_model.id in placed
    ]
    bases = {
        m.id: deployment.base_at(m, placed[m.id].x, placed[m.id].y, placed[m.id].rotation)
        for _, m in models
    }
    shocked = battle_shock.battle_shocked_ids(game)
    official = _official(game)
    found = []
    for objective in objectives(game):
        areas = [area_polygon(a) for a in objective.areas]
        oc = {p.seat: 0 for p in game.players}
        for seat, unit_model in models:
            if any(within(bases[unit_model.id], area) for area in areas):
                oc[seat] += model_oc(game, unit_model, shocked)
        best = max(oc.values(), default=0)
        leaders = [seat for seat, total in oc.items() if total == best]
        controller = leaders[0] if best > 0 and len(leaders) == 1 else None
        holder = secured_by(game, objective.id)
        now = holder if holder is not None else controller
        found.append(
            ObjectiveControl(
                objective=objective,
                oc=oc,
                controller=now if live else official.get(objective.id),
                secured_by=holder,
                live_controller=now,
            )
        )
    return found


def _opponent_oc(oc: dict[int, int], seat: int) -> int:
    return sum(total for s, total in oc.items() if s != seat)


def secured_by(game: Game, objective_id: int) -> int | None:
    # The player who's secured the objective, if anyone has.
    return next(
        (s.seat for s in game.secured_objectives if s.objective_id == objective_id), None
    )


def secure(game: Game, objective_id: int, seat: int, level: int | None = None) -> None:
    # The player secures the objective (in place of anyone else) - with a
    # Level of Control of at least `level`, if given (e.g. Claimed for the
    # Dark Gods: 5).
    for existing in [s for s in game.secured_objectives if s.objective_id == objective_id]:
        game.secured_objectives.remove(existing)
    game.secured_objectives.append(
        GameSecuredObjective(objective_id=objective_id, seat=seat, level=level)
    )


def refresh_secured(game: Game) -> None:
    # The end of a phase: secured objectives whose holder's opponent has more
    # OC on them than they do are no longer secured.
    if not game.secured_objectives:
        return
    by_id = {c.objective.id: c for c in control(game, live=True)}
    for record in list(game.secured_objectives):
        current = by_id.get(record.objective_id)
        if current is None or _opponent_oc(current.oc, record.seat) > max(
            current.oc.get(record.seat, 0), record.level or 0
        ):
            game.secured_objectives.remove(record)


def unit_controls(game: Game, unit: Unit, current: ObjectiveControl) -> bool:
    # Whether the unit is controlling the objective: its player controls it,
    # and one of its models is on it.
    seat = deployment.owner(game, unit).seat
    if current.controller != seat:
        return False
    placed = deployment.positions(game)
    areas = [area_polygon(a) for a in current.objective.areas]
    return any(
        any(
            within(deployment.base_at(m, placed[m.id].x, placed[m.id].y, placed[m.id].rotation), a)
            for a in areas
        )
        for m in unit.unit_models
        if m.id in placed
    )


def secure_at_end_of(game: Game, phase: str) -> None:
    # The end of the turn player's `phase`: their units with an ability that
    # secures objectives then (e.g. Raise the Banner, the Movement phase)
    # secure those they're controlling.
    from app.seeds import datasheet_abilities as datasheet_ability_seeds

    from app.services.list_building import enhancements as enhancement_rules

    timings = datasheet_ability_seeds.SECURES_OBJECTIVES
    # (Some only while their model's leading the unit - e.g. Ancient Collector.)
    leading_only = datasheet_ability_seeds.LEADING_ONLY
    player = next(p for p in game.players if p.seat == game.turn_seat)
    securing = [
        unit
        for unit in deployment.deployable_units(player)
        if any(
            timings.get(a.name) == phase
            and (a.name not in leading_only or enhancement_rules.is_leading(unit, m))
            for m in deployment.models_on_battlefield(game, unit)
            for a in m.model.abilities
        )
    ]
    if not securing:
        return
    # (Controlling at the end of the phase: as determined then.)
    current = control(game, live=True)
    for unit in securing:
        for objective in current:
            if unit_controls(game, unit, objective):
                secure(game, objective.objective.id, player.seat)


def controlled_by(game: Game, seat: int) -> list[ObjectiveControl]:
    return [c for c in control(game) if c.controller == seat]


def is_home(game: Game, objective: TerrainObjective, seat: int) -> bool:
    # Whether it's the player's own home objective.
    side = "attacker" if seat == game.attacker_seat else "defender"
    return objective.kind == HOME_KINDS[side]


def is_opponents_home(game: Game, objective: TerrainObjective, seat: int) -> bool:
    other = next(p.seat for p in game.players if p.seat != seat)
    return is_home(game, objective, other)


def is_central(objective: TerrainObjective) -> bool:
    return objective.kind == "centre"


def is_expansion(objective: TerrainObjective) -> bool:
    return objective.kind == "expansion"
