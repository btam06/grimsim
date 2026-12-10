from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_session
from app.models import Detachment, DetachmentRule, Disposition, Enhancement
from app.schemas import DetachmentIn, DetachmentOut
from app.seeds.factions import SUBFACTION_DETACHMENTS
from app.services.list_building.detachment_rules import delete_rules
from app.services.list_building.enhancements import delete_enhancements

router = APIRouter(prefix="/detachments", tags=["detachments"])


def _to_out(detachment: Detachment, disposition_ids: list[int]) -> DetachmentOut:
    return DetachmentOut(
        id=detachment.id,
        name=detachment.name,
        faction_id=detachment.faction_id,
        dp=detachment.dp,
        disposition_ids=disposition_ids,
        unique_tag=detachment.unique_tag,
        subfaction=SUBFACTION_DETACHMENTS.get(detachment.name),
    )


@router.get("", response_model=list[DetachmentOut])
async def list_detachments(session: AsyncSession = Depends(get_session)):
    result = await session.execute(
        select(Detachment).options(selectinload(Detachment.dispositions)).order_by(Detachment.id)
    )
    return [
        _to_out(detachment, [d.id for d in detachment.dispositions])
        for detachment in result.scalars().all()
    ]


@router.post("", response_model=DetachmentOut, status_code=201)
async def create_detachment(payload: DetachmentIn, session: AsyncSession = Depends(get_session)):
    dispositions: list[Disposition] = []
    if payload.disposition_ids:
        result = await session.execute(
            select(Disposition).where(Disposition.id.in_(payload.disposition_ids))
        )
        dispositions = list(result.scalars().all())
        if len(dispositions) != len(set(payload.disposition_ids)):
            raise HTTPException(status_code=400, detail="one or more disposition_ids not found")

    detachment = Detachment(
        name=payload.name,
        faction_id=payload.faction_id,
        dp=payload.dp,
        dispositions=dispositions,
    )
    detachment.unique_tag = payload.unique_tag or None
    session.add(detachment)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail="invalid faction_id") from exc
    return _to_out(detachment, [d.id for d in dispositions])


@router.delete("/{detachment_id}", status_code=204)
async def delete_detachment(detachment_id: int, session: AsyncSession = Depends(get_session)):
    detachment = (
        await session.execute(select(Detachment).where(Detachment.id == detachment_id))
    ).scalar_one_or_none()
    if detachment is None:
        raise HTTPException(status_code=404, detail="detachment not found")

    # Its enhancements and rules go with it (rolled back too if the delete is
    # refused).
    enhancement_ids = (
        await session.execute(
            select(Enhancement.id).where(Enhancement.detachment_id == detachment_id)
        )
    ).scalars().all()
    await delete_enhancements(session, list(enhancement_ids))
    rule_ids = (
        await session.execute(
            select(DetachmentRule.id).where(DetachmentRule.detachment_id == detachment_id)
        )
    ).scalars().all()
    await delete_rules(session, list(rule_ids))
    await session.delete(detachment)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=400,
            detail="cannot delete detachment: it is still referenced by one or more lists",
        ) from exc
