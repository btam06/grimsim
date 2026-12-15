from __future__ import annotations

from app.engine.state import Game, GameAttachment
from app.models import Unit
from app.services.in_game import deployment
from app.services.in_game.deployment import TOLERANCE, gap

# Leader units attached to bodyguard units during the battle - e.g. Mobile
# Vector: a DEATH GUARD CHARACTER unit that isn't leading a unit attaches to
# another friendly DEATH GUARD unit it can lead (its datasheet's Leader
# section) within 2" of it, that isn't Battle-shocked and isn't already led
# by a CHARACTER unit. Its Starting Strength changes with it (it's counted
# from its models).
#
# A game's units are its catalog's (see app/engine/catalog.py): the leader's
# merged into the bodyguard unit there, as the game does with units attached
# in its list (app/engine/loader.py merge) - the leader unit kept aside
# (catalog rows "AttachedUnit") so it can be put back. The game's state
# records each (Game.attachments) and the catalog's made to match whenever it
# could have drifted (see sync, with unit_splits.sync).

REACH = 2.0
ASIDE = "AttachedUnit"


def _bases(game: Game, unit: Unit) -> list:
    placed = deployment.positions(game)
    return [
        deployment.base_at(m, placed[m.id].x, placed[m.id].y, placed[m.id].rotation)
        for m in deployment.models_on_battlefield(game, unit)
        if m.id in placed
    ]


def leading(unit: Unit) -> bool:
    # Whether it's an attached unit led by a leader (one of its models came
    # from another unit).
    return any(m.__dict__.get("led_from") is not None for m in unit.unit_models)


def can_lead(leader: Unit, bodyguard: Unit) -> bool:
    return bodyguard.faction_unit_id in set(leader.faction_unit.bodyguard_ids)


def bodyguards(game: Game, leader: Unit, keywords: tuple[str, ...] = ()) -> list[Unit]:
    # The friendly units the leader could attach to now.
    from app.services.in_game import battle_shock
    from app.services.list_building import enhancements as enhancement_rules

    if leading(leader) or not deployment.models_on_battlefield(game, leader):
        return []
    own = _bases(game, leader)
    found = []
    for unit in deployment.deployable_units(deployment.owner(game, leader)):
        if unit.id == leader.id or not deployment.models_on_battlefield(game, unit):
            continue
        if leading(unit) or battle_shock.is_battle_shocked(game, unit):
            continue
        names = {k for m in unit.unit_models for k in enhancement_rules.model_keywords(unit, m)}
        if not set(keywords) <= names or not can_lead(leader, unit):
            continue
        if any(gap(a, b) <= REACH + TOLERANCE for a in own for b in _bases(game, unit)):
            found.append(unit)
    return found


def attach(game: Game, leader: Unit, bodyguard: Unit, source: str | None = None) -> None:
    from app.engine import context

    record = GameAttachment(
        seat=deployment.owner(game, leader).seat,
        leader_unit_id=leader.id,
        bodyguard_unit_id=bodyguard.id,
        battle_round=game.battle_round,
        source=source,
    )
    game.attachments.append(record)
    _apply(context.catalog(), record)


def _apply(catalog, record: GameAttachment) -> None:
    from app.engine.loader import merge

    leader = catalog.get("Unit", record.leader_unit_id)
    bodyguard = catalog.get("Unit", record.bodyguard_unit_id)
    if leader is None or bodyguard is None:
        return
    army_list = bodyguard.__dict__.get("army_list")
    merge(bodyguard, leader, army_list)
    del catalog.rows["Unit"][(leader.id,)]
    catalog.rows.setdefault(ASIDE, {})[(leader.id,)] = (leader, bodyguard.id)
    if army_list is not None and "units" in army_list.__dict__:
        army_list.__dict__["units"] = [u for u in army_list.units if u.id != leader.id]


def _undo(catalog, leader_id: int) -> None:
    leader, bodyguard_id = catalog.rows[ASIDE].pop((leader_id,))
    bodyguard = catalog.get("Unit", bodyguard_id)
    if bodyguard is not None:
        own = [m for m in bodyguard.unit_models if m.__dict__.get("led_from") == leader_id]
        bodyguard.__dict__["unit_models"] = [m for m in bodyguard.unit_models if m not in own]
        bodyguard.__dict__["points"] = bodyguard.points - leader.points
        upgrades = bodyguard.__dict__.get("attached_upgrade_units", [])
        if leader_id in upgrades:
            i = upgrades.index(leader_id)
            bodyguard.__dict__["attached_upgrade_units"] = upgrades[:i] + upgrades[i + 1:]
            ups = bodyguard.__dict__.get("attached_upgrades", [])
            bodyguard.__dict__["attached_upgrades"] = ups[:i] + ups[i + 1:]
        for m in own:
            m.__dict__["unit_id"] = leader.id
            m.__dict__["led_from"] = None
            if "unit" in m.__dict__:
                m.__dict__["unit"] = leader
        army_list = bodyguard.__dict__.get("army_list")
        if army_list is not None and "units" in army_list.__dict__:
            army_list.__dict__["units"] = list(army_list.units) + [leader]
    catalog.rows.setdefault("Unit", {})[(leader.id,)] = leader


def sync(game: Game, catalog) -> None:
    # The catalog's attachments made to match the game's records.
    recorded = {a.leader_unit_id for a in game.attachments}
    for (leader_id,) in list(catalog.rows.get(ASIDE, {})):
        if leader_id not in recorded:
            _undo(catalog, leader_id)
    for record in game.attachments:
        _apply(catalog, record)
