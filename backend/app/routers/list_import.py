# Makes an army list from one exported as text (POST /lists/import): the
# text is read by app/services/list_building/text_import.py, its names are
# matched to the data here, and the list and its units are made through the
# list and unit endpoints, so they're checked as if built by hand. What can't
# be matched or isn't allowed is left out, with a warning; units are priced
# from the stored points, whatever the text says.

import re
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_session
from app.models import (
    Detachment,
    DetachmentRule,
    Disposition,
    Enhancement,
    Faction,
    FactionUnit,
    Model,
)
from app.routers import lists as list_routes
from app.routers import units as unit_routes
from app.schemas import ArmyListIn, ListImportIn, ListImportOut, UnitIn, UnitModelIn
from app.seeds.factions import SUBFACTIONS
from app.services.list_building import loadouts
from app.services.list_building import text_import
from app.services.list_building.text_import import (
    ParsedUnit,
    close_name,
    contains_name,
    find_name,
    is_section,
    names_in,
)

router = APIRouter(prefix="/lists", tags=["lists"])


BATTLE_SIZES = {"incursion": 1000, "strike force": 2000, "onslaught": 3000}


def _points_limit(points: int | None) -> int:
    return 1000 if points is not None and points <= 1000 else 2000


def _faction_unit(
    name: str, units: list[FactionUnit], faction_id: int | None, subfaction: str | None,
    loose: bool = False,
) -> FactionUnit | None:
    # The datasheet a unit line names: the list's faction's first (a
    # Chapter's own version, "Impulsor (Black Templars)", for that Chapter's
    # list), then any faction's. `loose`: else the closest name (a typo).
    match = close_name if loose else find_name
    name = re.sub(r"\s*[(\[][^)\]]*[)\]]\s*$", "", name) or name

    def pick(pool):
        if not pool:
            return None
        if subfaction:
            chapter = find_name(f"{name} ({subfaction})", [u.name for u in pool])
            if chapter:
                return next(u for u in pool if u.name == chapter)
        found = match(name, [u.name for u in pool])
        return next((u for u in pool if u.name == found), None)

    own = [u for u in units if u.faction_id == faction_id]
    return pick(own) or pick(units)


def _read_blocks(
    blocks: list[ParsedUnit],
    factions: list[Faction],
    detachments: list[Detachment],
    dispositions: list[Disposition],
    faction_units: list[FactionUnit],
) -> dict:
    # What each block is: a unit (a datasheet's name), or a header line -
    # naming the faction, Chapter, detachments, disposition or battle size,
    # wherever it is - or the list's name (the first line that's none of
    # those, before any unit). Anything else is a unit if it's close to a
    # datasheet's name, else skipped (with a warning).
    out = {"faction": None, "subfaction": None, "detachments": [], "disposition": None,
           "points": None, "name": None, "warlord": None, "units": [], "warnings": []}
    exact = {
        id(b): _faction_unit(b.name, faction_units, None, None)
        for b in blocks
    }
    # The faction: one a header line names, else the one most of its units
    # are from.
    for block in blocks:
        if exact[id(block)] is None and (found := contains_name(block.raw, [f.name for f in factions])):
            out["faction"] = next(f for f in factions if f.name == found[0])
            break
    if out["faction"] is None:
        counts = Counter(u.faction_id for u in exact.values() if u is not None)
        if counts:
            top = counts.most_common(1)[0][0]
            out["faction"] = next(f for f in factions if f.id == top)
    faction = out["faction"]
    faction_id = faction.id if faction else None
    config = SUBFACTIONS.get(faction.name) if faction else None
    own = [d for d in detachments if d.faction_id == faction_id]

    for block in blocks:
        raw = block.raw
        if exact[id(block)] is not None and (block.detailed or not is_section(raw)):
            out["units"].append(block)
            continue
        understood = False
        if faction and contains_name(raw, [faction.name]):
            understood = True
        if config and out["subfaction"] is None and (found := contains_name(raw, config["options"])):
            out["subfaction"] = found[0]
            understood = True
        matched, rest = names_in(raw, [d.name for d in own])
        if matched:
            out["detachments"] += [d for d in own if d.name in matched and d not in out["detachments"]]
            understood = True
        if "detachment" in raw.lower():
            out["warnings"] += [
                f"Detachment not found: {r}" for r in rest
                if not re.fullmatch(r"(?i)detachments?|detachment points?|\d+", r)
            ]
            understood = True
        if found := contains_name(raw, [d.name for d in dispositions]):
            out["disposition"] = next(d for d in dispositions if d.name == found[0])
            understood = True
        size = next((v for k, v in BATTLE_SIZES.items() if contains_name(raw, [k])), None)
        if size is not None or (understood and block.points is not None):
            out["points"] = out["points"] or size or block.points
            understood = True
        if re.match(r"(?i)^warlord\s*:", raw):
            out["warlord"] = re.sub(r"(?i)^warlord\s*:\s*(?:char\s*\d+\s*:)?", "", raw).strip()
            understood = True
        if understood or is_section(raw):
            continue
        if out["name"] is None and not out["units"]:
            # (The list's name, and maybe its points: "Warcrimes wcw (2,000 Points)".)
            out["name"] = block.name
            out["points"] = out["points"] or block.points
            continue
        close = _faction_unit(block.name, faction_units, faction_id, None, loose=True)
        if close is not None:
            out["warnings"].append(f"Read {block.name!r} as {close.name}")
            block.name = close.name
            out["units"].append(block)
            continue
        out["warnings"].append(f"Skipped a line it didn't understand: {raw!r}")
    return out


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


def _sized(loadout: loadouts.Loadout, size: int) -> list[tuple[Model, int]] | None:
    # A unit of `size` models, as its composition allows: each part's least,
    # then the rest in the parts with room (its sergeant's first in the
    # composition, so the rest go to the others). None if it can't be.
    parts = loadout.sergeant_first()
    if not parts:
        return [(loadout.models[0], size)] if len(loadout.models) == 1 else None
    counts = [p.min for p in parts]
    left = size - sum(counts)
    for i, part in reversed(list(enumerate(parts))):
        add = max(0, min(left, part.max - counts[i]))
        counts[i] += add
        left -= add
    if left != 0:
        return None
    return [(p.model, n) for p, n in zip(parts, counts) if n]


def _unit_models(
    parsed: ParsedUnit, loadout: loadouts.Loadout, label: str, warnings: list[str]
) -> list[UnitModelIn] | None:
    # The unit's models and what each has, from its listed groups (or its
    # items, for a one-model unit; or its size, as equipped); None if it
    # lists models its datasheet hasn't got.
    model_names = {m.name: m for m in loadout.models}
    groups: list[tuple[Model, int, Counter]] = []
    loose = Counter(parsed.items)
    for group in parsed.groups:
        found = find_name(group.name, model_names)
        if found is None:
            warnings.append(f"{label}: no {group.name} model on its datasheet")
            return None
        groups.append((model_names[found], group.count, group.items))
    # A "4x Incursor" with nothing under it: a group as equipped.
    for name, count in list(loose.items()):
        found = find_name(name, model_names)
        if found is not None and (len(model_names) > 1 or not groups or count > 1):
            if not any(m.name == found for m, _, _ in groups):
                groups.append((model_names[found], count, Counter()))
                del loose[name]
    if not groups and not loose and parsed.size:
        sized = _sized(loadout, parsed.size)
        if sized is None:
            warnings.append(f"{label}: can't have {parsed.size} models; made as small as it can be")
            sized = _sized(loadout, sum(p.min for p in loadout.parts) or 1)
        if sized is not None:
            groups = [(model, n, Counter()) for model, n in sized]
    if not groups:
        model = loadout.parts[0].model if loadout.parts else (
            loadout.models[0] if len(loadout.models) == 1 else None
        )
        if model is None:
            warnings.append(f"{label}: can't tell which of its models it lists")
            return None
        if not loose and loadout.parts:
            groups = [(p.model, p.min, Counter()) for p in loadout.sergeant_first() if p.min]
        else:
            groups = [(model, parsed.size or 1, loose)]
    elif loose:
        warnings.append(f"{label}: left out {', '.join(loose)} (not under a model)")

    out: list[UnitModelIn] = []
    for model, count, listed in groups:
        part = loadout.part(model.id)
        if not listed:
            equipped = part.equipped if part else loadouts.default_items(model)
            shares = [equipped] * count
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


async def _save_unit(session: AsyncSession, payload: UnitIn, unit_id: int | None = None):
    # The unit made (or `unit_id` updated), or why it can't be.
    try:
        if unit_id is None:
            return await unit_routes.create_unit(payload, session), None
        return await unit_routes.update_unit(unit_id, payload, session), None
    except HTTPException as exc:
        # (Refused before anything was written: just drop what it made.)
        for obj in list(session.new):
            session.expunge(obj)
        return None, str(exc.detail)


def _sort_out_details(parsed: ParsedUnit, enhancements: list[Enhancement]) -> None:
    # Things listed for it without saying what they are: an enhancement's
    # name, or "Warlord".
    for name in list(parsed.items):
        if name.lower() == "warlord":
            parsed.warlord = True
            del parsed.items[name]
        elif find_name(name, [e.name for e in enhancements]):
            parsed.enhancements.append(name)
            del parsed.items[name]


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
    faction_units = list((await session.execute(select(FactionUnit))).scalars())
    read = _read_blocks(parsed.blocks, factions, detachments, dispositions, faction_units)
    faction = read["faction"]
    if faction is None:
        raise HTTPException(
            status_code=400, detail="couldn't tell the list's faction: name it, or its units"
        )
    warnings: list[str] = list(read["warnings"])
    repriced: list[str] = []

    chosen = read["detachments"]
    disposition = read["disposition"]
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
        name=(payload.name or "").strip() or read["name"] or "Imported list",
        points_limit=_points_limit(read["points"]),
        faction_id=faction.id,
        detachment_ids=[d.id for d in chosen],
        user_id=payload.user_id,
        subfaction=read["subfaction"],
        disposition_id=disposition_id,
    )
    created = await list_routes.create_list(list_payload, session)
    list_id = created.id

    enhancements = list(
        (
            await session.execute(
                select(Enhancement).where(Enhancement.detachment_id.in_([d.id for d in chosen]))
            )
        ).scalars()
    ) if chosen else []
    # The detachments' rules units are selected for (e.g. Houndpack Alphas).
    selectable = [
        rule
        for rule in (
            await session.execute(
                select(DetachmentRule)
                .options(selectinload(DetachmentRule.selection_limit_link))
                .where(DetachmentRule.detachment_id.in_([d.id for d in chosen]))
            )
        ).scalars()
        if rule.selection_limit is not None
    ]
    # Each unit made: (what it was read from, its datasheet, its payload, its id).
    made: list[tuple[ParsedUnit, FactionUnit, UnitIn, int]] = []
    warlord_unit_id = None
    for parsed_unit in read["units"]:
        label = parsed_unit.name
        _sort_out_details(parsed_unit, enhancements)
        faction_unit = _faction_unit(
            parsed_unit.name, faction_units, faction.id, read["subfaction"]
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
        selected_rule_ids: list[int] = []
        for name in parsed_unit.selected_rules:
            found = find_name(name, [r.name for r in selectable])
            if found is None:
                warnings.append(f"{label}: detachment rule {name} not found; left out")
                continue
            selected_rule_ids.append(next(r.id for r in selectable if r.name == found))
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
            selected_rule_ids=selected_rule_ids,
        )
        unit, reason = await _save_unit(session, unit_payload)
        if unit is None and reason and any(e.weapon_ids or e.wargear_ids for e in unit_models):
            # (Its wargear as listed isn't allowed: as its datasheet equips it.)
            retry = unit_payload.model_copy(
                update={"unit_models": _as_equipped(loadout, unit_models)}
            )
            unit, _ = await _save_unit(session, retry)
            if unit is not None:
                unit_payload = retry
                warnings.append(f"{label}: {reason}; imported with its default wargear")
        if unit is None and (enhancement_ids or upgrade_id):
            # (An enhancement it can't take: without it.)
            bare = UnitIn(
                faction_unit_id=faction_unit.id,
                list_id=list_id,
                unit_models=[
                    e.model_copy(update={"enhancement_id": None})
                    for e in unit_payload.unit_models
                ],
                selected_rule_ids=selected_rule_ids,
            )
            unit, _ = await _save_unit(session, bare)
            if unit is not None:
                unit_payload = bare
                warnings.append(f"{label}: {reason}; imported without its enhancement")
        if unit is None:
            warnings.append(f"{label}: {reason}; left out")
            continue
        made.append((parsed_unit, faction_unit, unit_payload, unit.id))
        # (The text's points include its enhancements and upgrade.)
        taken = {e.enhancement_id for e in unit_payload.unit_models} | {unit_payload.upgrade_id}
        total = unit.points + sum(e.points for e in enhancements if e.id in taken)
        if parsed_unit.points is not None and total != parsed_unit.points:
            repriced.append(f"{label}: {parsed_unit.points} in the text, {total} now")
        if parsed_unit.warlord:
            warlord_unit_id = unit.id
    if warlord_unit_id is None and read["warlord"]:
        # (Named in a header line: "WARLORD: Char1: Overlord".)
        found = next(
            (i for p, fu, _, i in made if find_name(read["warlord"], [fu.name, p.name])), None
        )
        warlord_unit_id = found

    warnings += await _attach_leaders(session, made)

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
        list=created, unit_count=len(made), warnings=warnings, repriced=repriced
    )


async def _attach_leaders(
    session: AsyncSession, made: list[tuple[ParsedUnit, FactionUnit, UnitIn, int]]
) -> list[str]:
    # Attaches each unit "Leading: X" to a unit of X - one that names it as
    # its leader ("Leader: Overlord") first - and each unit's named leaders
    # still unattached to it. Returns warnings for those that can't be.
    warnings: list[str] = []
    attached: dict[int, int] = {}  # leader unit id -> bodyguard unit id
    leaders_of: dict[int, list[str]] = {i: list(p.leaders) for p, _, _, i in made}

    def names(fu: FactionUnit, parsed: ParsedUnit) -> list[str]:
        return [fu.name, parsed.name]

    async def attach(leader, bodyguard) -> bool:
        parsed, fu, payload, unit_id = leader
        _, body_fu, _, body_id = bodyguard
        update = payload.model_copy(update={"attached_to_id": body_id})
        unit, reason = await _save_unit(session, update, unit_id)
        if unit is None:
            warnings.append(f"{parsed.name}: can't lead {body_fu.name} ({reason})")
            return False
        attached[unit_id] = body_id
        wanted = leaders_of[body_id]
        hit = next((n for n in wanted if find_name(n, names(fu, parsed))), None)
        if hit:
            wanted.remove(hit)
        return True

    for leader in made:
        parsed, fu, _, unit_id = leader
        if not parsed.leading:
            continue
        options = [
            b for b in made
            if b[3] != unit_id and find_name(parsed.leading, names(b[1], b[0]))
        ]
        # (One that names it as its leader, and isn't led by one of its kind yet.)
        options.sort(key=lambda b: (
            not any(find_name(n, names(fu, parsed)) for n in leaders_of[b[3]]),
            b[3] in attached.values(),
        ))
        for bodyguard in options:
            if await attach(leader, bodyguard):
                break
        else:
            if not options:
                warnings.append(f"{parsed.name}: no {parsed.leading} to lead")
    for bodyguard in made:
        for name in list(leaders_of[bodyguard[3]]):
            leader = next(
                (
                    m for m in made
                    if m[3] not in attached and m[3] != bodyguard[3]
                    and find_name(name, names(m[1], m[0]))
                ),
                None,
            )
            if leader is None:
                warnings.append(f"{bodyguard[0].name}: no {name} to lead it")
            else:
                await attach(leader, bodyguard)
    return warnings
