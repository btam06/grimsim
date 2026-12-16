from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Faction, FactionAbility
from app.seeds.factions.imperial_agents import abilities

# Imperial Agents' army rule was seeded as "Agents of the Imperium", one line
# of summary; it's "Assigned Agents", with its rules text. Renamed (with its
# text) before seeding, so seeding doesn't add a second one.
OLD, NEW = "Agents of the Imperium", "Assigned Agents"


async def run(session: AsyncSession) -> None:
    faction = (
        await session.execute(select(Faction).where(Faction.name == "Imperial Agents"))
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
