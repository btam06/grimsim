from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Condition, Stratagem

# Focused Ferocity (World Eaters, Butchers of Khorne: +1 Attacks for melee
# attacks) was seeded with the melee_attack condition - checked at every
# attack's hit step, where add_attacks_1 queues an extra attack per attack.
# Attacks are added once per weapon: pre_weapon and melee_weapon. Seeding
# doesn't change an existing stratagem's conditions, so it's fixed here.
NAME = "Focused Ferocity"
OLD = {"melee_attack"}
NEW = ("melee_weapon", "pre_weapon")


async def run(session: AsyncSession) -> None:
    stratagem = (
        await session.execute(
            select(Stratagem)
            .where(Stratagem.name == NAME)
            .options(selectinload(Stratagem.conditions))
        )
    ).scalar_one_or_none()
    if stratagem is None or {c.keyword for c in stratagem.conditions} != OLD:
        return
    conditions = list(
        (await session.execute(select(Condition).where(Condition.keyword.in_(NEW)))).scalars()
    )
    if len(conditions) != len(NEW):
        return
    stratagem.conditions = conditions
    await session.flush()
