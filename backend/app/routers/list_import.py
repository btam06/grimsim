# Makes an army list from one exported as text (POST /lists/import): the
# text is read by app/services/list_building/text_import.py, its names are
# matched to the data here, and the list and its units are made through the
# list and unit endpoints, so they're checked as if built by hand. What can't
# be matched or isn't allowed is left out, with a warning; units are priced
# from the stored points, whatever the text says.

from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_session
from app.models import Detachment, Disposition, Enhancement, Faction, FactionUnit, Model
from app.routers import lists as list_routes
from app.routers import units as unit_routes
from app.schemas import ArmyListIn, ListImportIn, ListImportOut, UnitIn, UnitModelIn
from app.seeds.factions import SUBFACTIONS
from app.services.list_building import loadouts
from app.services.list_building import text_import
from app.services.list_building.text_import import ParsedUnit, find_name, names_in

router = APIRouter(prefix="/lists", tags=["lists"])


def _points_limit(points: int | None) -> int:
    return 1000 if points is not None and points <= 1000 else 2000


def _read_header(
    header: list[str],
    factions: list[Faction],
    detachments: list[Detachment],
    dispositions: list[Disposition],
) -> dict:
    # The faction, Chapter, detachments, disposition and battle size the
    # header lines name.
    out = {"faction": None, "subfaction": None, "detachments": [], "disposition": None,
           "points": None, "warnings": []}
    faction_names = [f.name for f in factions]
    for line in header:
        name, points = text_import.split_points(line)
        if out["faction"] is None and (found := find_name(line, faction_names)):
            out["faction"] = next(f for f in factions if f.name == found)
            continue
        faction = out["faction"]
        config = SUBFACTIONS.get(faction.name) if faction else None
        if config and out["subfaction"] is None and (found := find_name(line, config["options"])):
            out["subfaction"] = found
            continue
        if found := find_name(line, [d.name for d in dispositions]):
            out["disposition"] = next(d for d in dispositions if d.name == found)
            continue
        own = [d for d in detachments if faction is None or d.faction_id == faction.id]
        matched, rest = names_in(line, [d.name for d in own])
        if "detachment point" in line.lower():
            out["detachments"] += [d for d in own if d.name in matched]
            out["warnings"] += [f"Detachment not found: {r}" for r in rest]
        elif matched and not rest:
            out["detachments"] += [d for d in own if d.name in matched]
        elif points is not None:
            # (The battle size: "Strike Force (2,000 Points)".)
            out["points"] = points
    return out


def _faction_unit(name: str, units: list[FactionUnit], faction_id: int, subfaction: str | None):
    # The datasheet a unit line names: the list's faction's first (a
    # Chapter's own version, "Impulsor (Black Templars)", for that Chapter's
    # list), then any faction's.
    def pick(pool):
        if subfaction:
            chapter = find_name(f"{name} ({subfaction})", [u.name for u in pool])
            if chapter:
                return next(u for u in pool if u.name == chapter)
        found = find_name(name, [u.name for u in pool])
        return next((u for u in pool if u.name == found), None)

    return pick([u for u in units if u.faction_id == faction_id]) or pick(units)


def _distribute(items: Counter, count: int) -> list[Counter]:
    # A group's items (its totals) shared out between its `count` models:
    # each gets its share of what they all have, and the rest go one each to
    # the next models along (a 1x Multi-melta goes to a different model from
    # the group's 1x Melta Rifle).
    shares = [Counter() for _ in range(count)]
    cursor = 0
    for item, total in items.items():
        for share in shares:
            share[item] += total // count
        for _ in range(total % count):
            shares[cursor % count][item] += 1
            cursor += 1
    return [+s for s in shares]


def _variant_split(items: Counter, count: int, variants) -> list[Counter] | None:
    # The group's items as `count` of the model's ways to be equipped
    # (loadouts.variants), if some mix of them adds up to the totals.
    options = [v.items for v in variants]
    chosen: list[Counter] = []

    def search(start: int, left: Counter) -> bool:
        if len(chosen) == count:
            return not +left
        for i in range(start, len(options)):
            if all(left[k] >= n for k, n in options[i].items()):
                chosen.append(options[i])
                if search(i, left - options[i]):
                    return True
                chosen.pop()
        return False

    return list(chosen) if search(0, Counter(items)) else None


def _item_keys(model: Model, listed: Counter, label: str, warnings: list[str]) -> Counter:
    # The listed items as the model's own item keys (loadouts.key); ones it
    # hasn't got are left out, with a warning.
    names = {loadouts.key(w.name): w.name for w in model.weapons}
    names.update({loadouts.key(g.name): g.name for g in model.wargear})
    out: Counter = Counter()
    for name, count in listed.items():
        found = find_name(name, names)
        if found is None:
            warnings.append(f"{label}: {model.name} has no {name}; left out")
            continue
        out[found] += count
    return out


def _unit_models(
    parsed: ParsedUnit, loadout: loadouts.Loadout, label: str, warnings: list[str]
) -> list[UnitModelIn] | None:
    # The unit's models and what each has, from its listed groups (or its
    # items, for a one-model unit); None if it lists models its datasheet
    # hasn't got.
    model_names = {m.name: m for m in loadout.models}
    groups: list[tuple[Model, int, Counter]] = []
    loose = Counter(parsed.items)
    for group in parsed.groups:
        found = find_name(group.name, model_names)
        if found is None:
            warnings.append(f"{label}: no {group.name} model on its datasheet")
            return None
        groups.append((model_names[found], group.count, group.items))
    # A top-level "4x Incursor" with nothing under it: a group as equipped.
    for name, count in list(loose.items()):
        found = find_name(name, model_names)
        if found is not None and (len(model_names) > 1 or not groups):
            if not any(m.name == found for m, _, _ in groups):
                groups.append((model_names[found], count, Counter()))
                del loose[name]
    if not groups:
        model = loadout.parts[0].model if loadout.parts else (
            loadout.models[0] if len(loadout.models) == 1 else None
        )
        if model is None:
            warnings.append(f"{label}: can't tell which of its models it lists")
            return None
        groups = [(model, 1, loose)]
    elif loose:
        warnings.append(f"{label}: left out {', '.join(loose)} (not under a model)")

    out: list[UnitModelIn] = []
    for model, count, listed in groups:
        part = loadout.part(model.id)
        if not listed and part is not None:
            shares = [part.equipped] * count
        else:
            keys = _item_keys(model, listed, label, warnings)
            mine = [o for o in loadout.options if o.model.id == model.id]
            shares = (
                _variant_split(keys, count, loadouts.variants(part, mine)) if part else None
            ) or _distribute(keys, count)
        for share in shares:
            weapon_ids, wargear_ids = loadouts.ids_for(model, share)
            out.append(UnitModelIn(model_id=model.id, weapon_ids=weapon_ids, wargear_ids=wargear_ids))
    return out


def _as_equipped(loadout: loadouts.Loadout, unit_models: list[UnitModelIn]) -> list[UnitModelIn]:
    # The same models, each with what its datasheet starts it with.
    out = []
    for entry in unit_models:
        part = loadout.part(entry.model_id)
        model = next(m for m in loadout.models if m.id == entry.model_id)
        equipped = part.equipped if part else loadouts.default_items(model)
        weapon_ids, wargear_ids = loadouts.ids_for(model, equipped)
        out.append(entry.model_copy(update={"weapon_ids": weapon_ids, "wargear_ids": wargear_ids}))
    return out


async def _create_unit(session: AsyncSession, payload: UnitIn):
    try:
        return await unit_routes.create_unit(payload, session), None
    except HTTPException as exc:
        # (Refused before anything was written: just drop what it made.)
        for obj in list(session.new):
            session.expunge(obj)
        return None, str(exc.detail)


@router.post("/import", response_model=ListImportOut, status_code=201)
async def import_list(payload: ListImportIn, session: AsyncSession = Depends(get_session)):
    try:
        parsed = text_import.parse(payload.text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    factions = list((await session.execute(select(Faction))).scalars())
    detachments = list(
        (
            await session.execute(
                select(Detachment).options(selectinload(Detachment.dispositions))
            )
        ).scalars()
    )
    dispositions = list((await session.execute(select(Disposition))).scalars())
    header = _read_header(parsed.header, factions, detachments, dispositions)
    faction = header["faction"]
    if faction is None:
        raise HTTPException(
            status_code=400, detail="couldn't find the list's faction in its header lines"
        )
    warnings: list[str] = list(header["warnings"])
    repriced: list[str] = []

    chosen = header["detachments"]
    disposition = header["disposition"]
    offered = {d.id for detachment in chosen for d in detachment.dispositions}
    disposition_id = None
    if disposition is not None:
        if disposition.id in offered:
            disposition_id = disposition.id
        else:
            warnings.append(
                f"Disposition {disposition.name} isn't one the list's detachments offer; left out"
            )
    list_payload = ArmyListIn(
        name=(payload.name or "").strip() or parsed.name or "Imported list",
        points_limit=_points_limit(parsed.points or header["points"]),
        faction_id=faction.id,
        detachment_ids=[d.id for d in chosen],
        user_id=payload.user_id,
        subfaction=header["subfaction"],
        disposition_id=disposition_id,
    )
    created = await list_routes.create_list(list_payload, session)
    list_id = created.id

    faction_units = list((await session.execute(select(FactionUnit))).scalars())
    enhancements = list(
        (
            await session.execute(
                select(Enhancement).where(Enhancement.detachment_id.in_([d.id for d in chosen]))
            )
        ).scalars()
    ) if chosen else []
    warlord_unit_id = None
    unit_count = 0
    for parsed_unit in parsed.units:
        label = parsed_unit.name
        faction_unit = _faction_unit(
            parsed_unit.name, faction_units, faction.id, header["subfaction"]
        )
        if faction_unit is None:
            warnings.append(f"{label}: no such datasheet; left out")
            continue
        loadout = await loadouts.loadout_for(session, faction_unit.id)
        if loadout is None or not loadout.models:
            warnings.append(f"{label}: no models in its data; left out")
            continue
        unit_models = _unit_models(parsed_unit, loadout, label, warnings)
        if unit_models is None:
            continue

        upgrade_id = None
        enhancement_ids: list[int] = []
        for name in parsed_unit.enhancements:
            found = find_name(name, [e.name for e in enhancements])
            if found is None:
                warnings.append(f"{label}: enhancement {name} not found; left out")
                continue
            enhancement = next(e for e in enhancements if e.name == found)
            if enhancement.kind == "upgrade":
                upgrade_id = enhancement.id
            else:
                enhancement_ids.append(enhancement.id)
        if enhancement_ids:
            keyworded = {
                m.id: {k.name for k in m.keywords}
                for m in (
                    await session.execute(
                        select(Model)
                        .options(selectinload(Model.keywords))
                        .where(Model.id.in_([e.model_id for e in unit_models]))
                    )
                ).scalars()
            }
            bearers = [e for e in unit_models if "CHARACTER" in keyworded[e.model_id]]
            for entry, enhancement_id in zip(bearers or unit_models, enhancement_ids):
                entry.enhancement_id = enhancement_id

        unit_payload = UnitIn(
            faction_unit_id=faction_unit.id,
            list_id=list_id,
            unit_models=unit_models,
            upgrade_id=upgrade_id,
        )
        unit, reason = await _create_unit(session, unit_payload)
        if unit is None and reason and any(e.weapon_ids or e.wargear_ids for e in unit_models):
            # (Its wargear as listed isn't allowed: as its datasheet equips it.)
            retry = unit_payload.model_copy(
                update={"unit_models": _as_equipped(loadout, unit_models)}
            )
            unit, _ = await _create_unit(session, retry)
            if unit is not None:
                warnings.append(f"{label}: {reason}; imported with its default wargear")
        if unit is None and (enhancement_ids or upgrade_id):
            # (An enhancement it can't take: without it.)
            bare = UnitIn(
                faction_unit_id=faction_unit.id,
                list_id=list_id,
                unit_models=[e.model_copy(update={"enhancement_id": None}) for e in unit_models],
            )
            unit, _ = await _create_unit(session, bare)
            if unit is not None:
                warnings.append(f"{label}: {reason}; imported without its enhancement")
        if unit is None:
            warnings.append(f"{label}: {reason}; left out")
            continue
        unit_count += 1
        if parsed_unit.points is not None and unit.points != parsed_unit.points:
            repriced.append(f"{label}: {parsed_unit.points} in the text, {unit.points} now")
        if parsed_unit.warlord:
            warlord_unit_id = unit.id

    if warlord_unit_id is not None:
        try:
            created = await list_routes.update_list(
                list_id, list_payload.model_copy(update={"warlord_unit_id": warlord_unit_id}),
                session,
            )
        except HTTPException as exc:
            await session.rollback()
            warnings.append(f"Warlord not set: {exc.detail}")

    return ListImportOut(
        list=created, unit_count=unit_count, warnings=warnings, repriced=repriced
    )
