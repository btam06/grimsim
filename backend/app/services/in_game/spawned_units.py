from __future__ import annotations

from app.engine.state import Game, GameBattleFormation, GameSpawnedUnit
from app.models import Unit
from app.services.in_game import deployment

# Units added to an army during the battle - e.g. Numberless Horde: in its
# player's Command phase in the second to fourth battle rounds, a new
# POXWALKERS unit of 10 models joins their army in Strategic Reserves.
#
# A game's units are its catalog's (see app/engine/catalog.py): the new one's
# made there as a copy of a unit already in the army (the template), with
# `count` copies of one of its models - ids of their own (SPAWN_ID_OFFSET
# up), no enhancement, no upgrade, attached to nothing, and no points. The
# game's state records each (Game.spawned_units) and the catalog's made to
# match whenever it could have drifted (see sync, with unit_splits.sync).

SPAWN_ID_OFFSET = 2_000_000
# Room for each one's models' ids after its own.
SPAN = 1_000


def _next_id(game: Game) -> int:
    return SPAWN_ID_OFFSET + SPAN * (len(game.spawned_units) + 1)


def spawn(
    game: Game, seat: int, template: Unit, template_model_id: int, count: int, source: str
) -> Unit:
    # The new unit, in its player's Strategic Reserves.
    from app.engine import context

    record = GameSpawnedUnit(
        seat=seat,
        unit_id=_next_id(game),
        template_unit_id=template.id,
        template_model_id=template_model_id,
        count=count,
        source=source,
        battle_round=game.battle_round,
    )
    game.spawned_units.append(record)
    _apply(context.catalog(), record)
    game.battle_formations.append(GameBattleFormation(unit_id=record.unit_id, place="reserves"))
    return deployment.find_unit(game, record.unit_id)


def _apply(catalog, record: GameSpawnedUnit) -> None:
    if catalog.get("Unit", record.unit_id) is not None:
        return
    template = catalog.get("Unit", record.template_unit_id)
    if template is None:
        return
    model = next((m for m in template.unit_models if m.id == record.template_model_id), None)
    if model is None:
        return
    new = type(template).__new__(type(template))
    new.__dict__.update(template.__dict__)
    new.__dict__["id"] = record.unit_id
    new.__dict__["points"] = 0
    for name in ("upgrade", "upgrade_id", "attached_to_id"):
        if name in new.__dict__:
            new.__dict__[name] = None
    if "rule_selection_links" in new.__dict__:
        new.__dict__["rule_selection_links"] = []
    models = []
    for i in range(record.count):
        copy = type(model).__new__(type(model))
        copy.__dict__.update(model.__dict__)
        copy.__dict__["id"] = record.unit_id + 1 + i
        copy.__dict__["unit_id"] = new.id
        if "unit" in copy.__dict__:
            copy.__dict__["unit"] = new
        for name in ("enhancement", "enhancement_id"):
            if name in copy.__dict__:
                copy.__dict__[name] = None
        catalog.rows.setdefault("UnitModel", {})[(copy.id,)] = copy
        models.append(copy)
    new.__dict__["unit_models"] = models
    catalog.rows.setdefault("Unit", {})[(new.id,)] = new
    army_list = template.__dict__.get("army_list")
    if army_list is not None and "units" in army_list.__dict__:
        army_list.__dict__["units"] = list(army_list.units) + [new]


def _undo(catalog, unit_id: int) -> None:
    unit = catalog.get("Unit", unit_id)
    if unit is None:
        return
    for m in unit.unit_models:
        catalog.rows.get("UnitModel", {}).pop((m.id,), None)
    del catalog.rows["Unit"][(unit_id,)]
    army_list = unit.__dict__.get("army_list")
    if army_list is not None and "units" in army_list.__dict__:
        army_list.__dict__["units"] = [u for u in army_list.units if u.id != unit_id]


def sync(game: Game, catalog) -> None:
    # The catalog's spawned units made to match the game's records.
    recorded = {s.unit_id for s in game.spawned_units}
    for (unit_id,), _ in list(catalog.rows.get("Unit", {}).items()):
        if unit_id >= SPAWN_ID_OFFSET and unit_id not in recorded:
            _undo(catalog, unit_id)
    for record in game.spawned_units:
        _apply(catalog, record)
