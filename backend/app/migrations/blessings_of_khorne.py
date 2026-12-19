from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Faction, FactionAbility
from app.seeds.factions.world_eaters import abilities

# World Eaters' army rule was seeded as "Blood Tithe", one line of summary
# (Blood Tithe is the Khorne Daemonkin detachment's rule); it's "Blessings of
# Khorne", with its rules text. Renamed (with its text) before seeding, so
# seeding doesn't add a second one.
OLD, NEW = "Blood Tithe", "Blessings of Khorne"


async def run(session: AsyncSession) -> None:
    faction = (
        await session.execute(select(Faction).where(Faction.name == "World Eaters"))
    ).scalar_one_or_none()
    if faction is None:
        return
    rows = {
        row.name: row
        for row in (
            await session.execute(
                select(FactionAbility).where(
                    FactionAbility.faction_id == faction.id, FactionAbility.name.in_((OLD, NEW))
                )
            )
        ).scalars()
    }
    if OLD not in rows or NEW in rows:
        return
    rows[OLD].name = NEW
    rows[OLD].description = dict(abilities.ENTRIES)[NEW]
    await session.flush()
