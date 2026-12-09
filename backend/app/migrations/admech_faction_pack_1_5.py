from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Detachment, DetachmentRule, Enhancement
from app.models.unit import UnitRuleSelection

# The Adeptus Mechanicus faction pack v1.5 and points v1.7 (9th December
# 2026), for databases seeded before them - seeding only adds what's missing:
#
# - Stealth Optimisation (Skitarii Hunter Cohort) now gives Stealth only in
#   the opponent's Shooting phase, against units more than 12" away. It was
#   seeded granting Stealth outright; the rule is removed, and the detachment
#   rule seed adds it again from detachments.json (granting the Stealth
#   Optimisation ability). It has no selection limit, so no unit has selected
#   it - any such link goes with it all the same.
# - Necromechanic (Cohort Cybernetica) went from 20 to 40 points.
DETACHMENT, RULE = "Skitarii Hunter Cohort", "Stealth Optimisation"
ENHANCEMENT, OLD_POINTS, NEW_POINTS = "Necromechanic", 20, 40


async def run(session: AsyncSession) -> None:
    rules = (
        await session.execute(
            select(DetachmentRule)
            .join(Detachment, Detachment.id == DetachmentRule.detachment_id)
            .where(Detachment.name == DETACHMENT, DetachmentRule.name == RULE)
        )
    ).scalars().all()
    for rule in rules:
        if any(g.datasheet_ability.name == "Stealth" for g in rule.datasheet_ability_grants):
            await session.execute(
                delete(UnitRuleSelection).where(UnitRuleSelection.rule_id == rule.id)
            )
            await session.delete(rule)
    for enhancement in (
        await session.execute(
            select(Enhancement).where(
                Enhancement.name == ENHANCEMENT, Enhancement.points == OLD_POINTS
            )
        )
    ).scalars():
        enhancement.points = NEW_POINTS
    await session.flush()
