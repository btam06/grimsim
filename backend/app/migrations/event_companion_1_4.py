from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PrimaryMission
from app.seeds import missions

# The Warhammer Event Companion v1.4 (9th December 2026) amends the
# Determined Acquisition primary mission (2VP once for newly controlled
# objectives, not each; the 3VP each excludes the home objective). It's scored
# in code (app/services/in_game/mission_cards.py); seeding leaves existing
# primaries' text alone, so the seeded card's description follows
# missions.json here - if the file's there and the card's text differs.
NAME = "Determined Acquisition"


async def run(session: AsyncSession) -> None:
    try:
        data = missions.load()
    except FileNotFoundError:
        return
    text = next((p.get("description") for p in data["primaries"] if p["name"] == NAME), None)
    if text is None:
        return
    for card in (
        await session.execute(select(PrimaryMission).where(PrimaryMission.name == NAME))
    ).scalars():
        if card.description != text:
            card.description = text
    await session.flush()
