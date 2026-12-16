from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_session
from app.models import (
    ArmyList,
    DatasheetLoadout,
    Detachment,
    DetachmentRule,
    Faction,
    FactionUnit,
    ListDisposition,
    ListSubfaction,
    ListWarlord,
    Model,
    Unit,
    UnitModel,
    User,
)
from app.schemas import ArmyListIn, ArmyListOut, ListEligibleOut
from app.seeds.factions import SUBFACTION_DETACHMENTS, SUBFACTIONS
from app.services.list_building import allies as list_building
from app.services.list_building import enhancements as enhancement_rules
from app.services.list_building import warlord as warlord_rules

router = APIRouter(prefix="/lists", tags=["lists"])


def _to_out(army_list: ArmyList) -> ArmyListOut:
    return ArmyListOut(
        id=army_list.id,
        name=army_list.name,
        points_limit=army_list.points_limit,
        faction_id=army_list.faction_id,
        detachment_ids=[d.id for d in army_list.detachments],
        user_id=army_list.owner.id if army_list.owner else None,
        warlord_unit_id=army_list.warlord_unit_id,
        subfaction=army_list.subfaction,
        disposition_id=army_list.disposition_id
        if army_list.disposition_id is not None
        else _only_disposition(army_list.detachments),
    )


def _only_disposition(detachments) -> int | None:
    # The one disposition the list's detachments offer, if they offer just one
    # (e.g. Houndpack Lance: Reconnaissance) - it plays with that.
    offered = {d.id for detachment in detachments for d in detachment.dispositions}
    return next(iter(offered)) if len(offered) == 1 else None


async def _build_owner(session: AsyncSession, user_id: int | None) -> User | None:
    if user_id is None:
        return None
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=400, detail="invalid user_id")
    return user


async def _build_detachments(
    session: AsyncSession, detachment_ids: list[int], faction_id: int
) -> list[Detachment]:
    if not detachment_ids:
        return []
    result = await session.execute(
        select(Detachment)
        .options(selectinload(Detachment.dispositions))
        .where(Detachment.id.in_(detachment_ids))
    )
    detachments = list(result.scalars().all())
    if len(detachments) != len(set(detachment_ids)):
        raise HTTPException(status_code=400, detail="one or more detachment_ids not found")
    if any(d.faction_id != faction_id for d in detachments):
        raise HTTPException(
            status_code=400, detail="detachment does not belong to the selected faction"
        )
    # Detachments sharing a unique tag (e.g. two DYNASTY detachments) can't be
    # taken together.
    tags = [d.unique_tag for d in detachments if d.unique_tag]
    clashing = sorted({tag for tag in tags if tags.count(tag) > 1})
    if clashing:
        raise HTTPException(
            status_code=400,
            detail=f"only one {', '.join(clashing)} detachment can be taken",
        )
    return detachments


def _check_subfaction_detachments(detachments: list[Detachment], subfaction: str | None) -> None:
    # Detachments only a list of one Chapter (etc.) can take - e.g. Wrath of
    # the Rock: Dark Angels.
    for detachment in detachments:
        needed = SUBFACTION_DETACHMENTS.get(detachment.name)
        if needed is not None and subfaction != needed:
            raise HTTPException(
                status_code=400, detail=f"{detachment.name} can only be taken by a {needed} list"
            )


def _build_disposition(
    detachments: list[Detachment], disposition_id: int | None
) -> ListDisposition | None:
    # The list's disposition: one its detachments offer (the only one, if they
    # offer just one and none's given).
    if disposition_id is None:
        disposition_id = _only_disposition(detachments)
    if disposition_id is None:
        return None
    offered = {d.id for detachment in detachments for d in detachment.dispositions}
    if disposition_id not in offered:
        raise HTTPException(
            status_code=400, detail="the disposition must be one the list's detachments offer"
        )
    return ListDisposition(disposition_id=disposition_id)


async def _build_warlord(
    session: AsyncSession,
    list_id: int | None,
    unit_id: int | None,
    detachments: list[Detachment] = (),
) -> ListWarlord | None:
    # The list's Warlord: one of its units, a CHARACTER - its models' own
    # keyword, or one its list's detachment rules give it (e.g. Houndpack
    # Alphas: the WAR DOG units selected for it).
    if unit_id is None:
        return None
    unit = (
        await session.execute(
            select(Unit)
            .options(
                selectinload(Unit.unit_models)
                .selectinload(UnitModel.model)
                .selectinload(Model.keywords)
            )
            .where(Unit.id == unit_id)
        )
    ).scalar_one_or_none()
    if unit is None or list_id is None or unit.list_id != list_id:
        raise HTTPException(status_code=400, detail="the Warlord must be a unit in this list")
    keyword_sets = [{k.name for k in m.model.keywords} for m in unit.unit_models]
    rules = (
        (
            await session.execute(
                select(DetachmentRule).where(
                    DetachmentRule.detachment_id.in_([d.id for d in detachments])
                )
            )
        )
        .scalars()
        .all()
        if detachments
        else []
    )
    granted = enhancement_rules.rule_granted_keywords(rules, keyword_sets, unit.selected_rule_ids)
    if not any("CHARACTER" in own | extra for own, extra in zip(keyword_sets, granted)):
        raise HTTPException(status_code=400, detail="the Warlord must be a CHARACTER")
    return ListWarlord(unit_id=unit.id)


async def _build_subfaction(
    session: AsyncSession,
    faction_id: int,
    subfaction: str | None,
    list_id: int | None = None,
    detachments: set[str] = frozenset(),
) -> ListSubfaction | None:
    # The list's selection for its faction's list selection (e.g. a
    # Chapter): one of its options - and every unit already in the list must
    # still be allowed in it (e.g. Roboute Guilliman, only in an Ultramarines
    # list), given the list's detachments (by name - e.g. Deathwatch Support
    # lets DEATHWATCH units into any Chapter's list).
    faction = await session.get(Faction, faction_id)
    if faction is None:
        raise HTTPException(status_code=400, detail="invalid faction_id")
    config = SUBFACTIONS.get(faction.name)
    if subfaction is not None and (config is None or subfaction not in config["options"]):
        raise HTTPException(
            status_code=400,
            detail=f"{faction.name} lists have no {config['label'] if config else 'selection'} "
            f"{subfaction!r}",
        )
    if list_id is not None:
        models = (
            await session.execute(
                select(Model)
                .join(UnitModel, UnitModel.model_id == Model.id)
                .join(Unit, Unit.id == UnitModel.unit_id)
                .options(selectinload(Model.keywords))
                .where(Unit.list_id == list_id)
            )
        ).scalars().all()
        for model in models:
            reason = list_building.subfaction_reason(
                model, faction.name, subfaction, detachments
            )
            if reason:
                raise HTTPException(status_code=400, detail=reason)
    return ListSubfaction(name=subfaction) if subfaction is not None else None


@router.get("", response_model=list[ArmyListOut])
async def list_lists(session: AsyncSession = Depends(get_session)):
    result = await session.execute(
        select(ArmyList)
        .options(
                selectinload(ArmyList.detachments).selectinload(Detachment.dispositions),
                selectinload(ArmyList.owner),
            )
        .order_by(ArmyList.id)
    )
    return [_to_out(army_list) for army_list in result.scalars().all()]


@router.get("/{list_id}/eligible", response_model=ListEligibleOut)
async def eligible_for_list(list_id: int, session: AsyncSession = Depends(get_session)):
    # The faction units and models a unit in this list can use (see
    # app/list_rules.py for ally rules, e.g. Agents of the Imperium).
    context = await list_building.load_list_context(session, list_id, None)
    if context is None:
        raise HTTPException(status_code=404, detail="list not found")
    rules = list_building.active_rules(context.faction, context.detachments)
    faction_units = (await session.execute(select(FactionUnit))).scalars().all()
    models = (
        await session.execute(select(Model).options(selectinload(Model.keywords)))
    ).scalars().all()
    # Each model's datasheets' keywords (any of their models'): the ally rules
    # go by unit, so e.g. a Rogue Trader Entourage's Death Cult Assassin is
    # in as its CHARACTER unit is.
    unit_of = {fu.id: fu for fu in faction_units}
    by_name = {(m.faction_id, m.name): m for m in models}
    sheet_keywords: dict[int, set[str]] = {}
    for loadout in (await session.execute(select(DatasheetLoadout))).scalars().all():
        faction_unit = unit_of.get(loadout.faction_unit_id)
        if faction_unit is None:
            continue
        sheet = [
            by_name[(faction_unit.faction_id, name)]
            for name in loadout.models
            if (faction_unit.faction_id, name) in by_name
        ]
        keywords = list_building.unit_keywords(sheet)
        for model in sheet:
            sheet_keywords.setdefault(model.id, set()).update(keywords)
    return ListEligibleOut(
        faction_unit_ids=sorted(
            fu.id
            for fu in faction_units
            if list_building.faction_allowed(
                context.faction_names[fu.faction_id], context.faction, rules
            )
        ),
        model_ids=sorted(
            m.id
            for m in models
            if list_building.model_unavailable_reason(
                m, context.faction_names[m.faction_id], context.faction, rules,
                sheet_keywords.get(m.id),
            )
            is None
            and list_building.subfaction_reason(
                m, context.faction, context.army_list.subfaction, context.detachments
            )
            is None
        ),
    )


@router.post("", response_model=ArmyListOut, status_code=201)
async def create_list(payload: ArmyListIn, session: AsyncSession = Depends(get_session)):
    detachments = await _build_detachments(session, payload.detachment_ids, payload.faction_id)
    owner = await _build_owner(session, payload.user_id)
    # A new list has no units yet to be its Warlord.
    await _build_warlord(session, None, payload.warlord_unit_id)
    subfaction = await _build_subfaction(session, payload.faction_id, payload.subfaction)
    _check_subfaction_detachments(detachments, payload.subfaction)
    disposition = _build_disposition(detachments, payload.disposition_id)

    army_list = ArmyList(
        name=payload.name,
        points_limit=payload.points_limit,
        faction_id=payload.faction_id,
        detachments=detachments,
        owner=owner,
        warlord_link=None,
        subfaction_link=subfaction,
        disposition_link=disposition,
    )
    session.add(army_list)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail="invalid faction_id") from exc
    return _to_out(army_list)


@router.put("/{list_id}", response_model=ArmyListOut)
async def update_list(
    list_id: int, payload: ArmyListIn, session: AsyncSession = Depends(get_session)
):
    army_list = (
        await session.execute(
            select(ArmyList)
            .options(
                selectinload(ArmyList.detachments).selectinload(Detachment.dispositions),
                selectinload(ArmyList.owner),
            )
            .where(ArmyList.id == list_id)
        )
    ).scalar_one_or_none()
    if army_list is None:
        raise HTTPException(status_code=404, detail="list not found")

    detachments = await _build_detachments(session, payload.detachment_ids, payload.faction_id)

    army_list.name = payload.name
    army_list.points_limit = payload.points_limit
    army_list.faction_id = payload.faction_id
    army_list.detachments = detachments
    army_list.owner = await _build_owner(session, payload.user_id)
    warlord = await _build_warlord(session, list_id, payload.warlord_unit_id, detachments)
    reason = await warlord_rules.warlord_reason(
        session, list_id, payload.warlord_unit_id, chosen_only=True
    )
    if reason:
        raise HTTPException(status_code=400, detail=reason)
    if army_list.warlord_unit_id != payload.warlord_unit_id:
        army_list.warlord_link = None
        await session.flush()
        army_list.warlord_link = warlord
    detachment_names = {d.name for d in detachments}
    subfaction = await _build_subfaction(
        session, payload.faction_id, payload.subfaction, list_id, detachment_names
    )
    _check_subfaction_detachments(detachments, payload.subfaction)
    reason = await warlord_rules.ally_warlord_reason(
        session, payload.warlord_unit_id, payload.faction_id, payload.subfaction, detachment_names
    )
    if reason:
        raise HTTPException(status_code=400, detail=reason)
    if army_list.subfaction != payload.subfaction:
        army_list.subfaction_link = None
        await session.flush()
        army_list.subfaction_link = subfaction
    disposition = _build_disposition(detachments, payload.disposition_id)
    if army_list.disposition_id != (disposition.disposition_id if disposition else None):
        army_list.disposition_link = None
        await session.flush()
        army_list.disposition_link = disposition

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail="invalid faction_id") from exc
    return _to_out(army_list)


@router.delete("/{list_id}", status_code=204)
async def delete_list(list_id: int, session: AsyncSession = Depends(get_session)):
    army_list = (
        await session.execute(select(ArmyList).where(ArmyList.id == list_id))
    ).scalar_one_or_none()
    if army_list is None:
        raise HTTPException(status_code=404, detail="list not found")

    await session.execute(update(Unit).where(Unit.list_id == list_id).values(list_id=None))
    await session.delete(army_list)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=400, detail="cannot delete list: it has been used in a game"
        ) from exc
