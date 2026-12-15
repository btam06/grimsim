from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DatasheetAbility
from app.seeds import datasheet_abilities

# Faction datasheet abilities whose text was rewritten after they were first
# seeded: seeding only fills in missing rows, so existing ones keep the old
# wording. Bring these descriptions in line with the seed data's.
# - Rod of the War Forge: each Icon of War option on its own bulleted line.
# - Lord of the Death Guard: its abilities written out (it said "see left").
NAMES = ("Rod of the War Forge", "Lord of the Death Guard")


async def run(session: AsyncSession) -> None:
    texts = {
        name: description
        for name, description, *_ in datasheet_abilities._combine()["ENTRIES"]
        if name in NAMES
    }
    rows = (
        await session.execute(select(DatasheetAbility).where(DatasheetAbility.name.in_(texts)))
    ).scalars()
    for row in rows:
        if row.description != texts[row.name]:
            row.description = texts[row.name]
    await session.flush()
