from sqlalchemy.ext.asyncio import AsyncSession

from app.migrations import (
    admech_faction_pack_1_5,
    assigned_agents,
    attached_leaders,
    blessings_of_khorne,
    core_rule_texts,
    core_stratagems,
    event_companion_1_4,
    focused_ferocity_attacks,
    hellfire_rounds_conditions,
    hull_boxes,
    kit_counts,
    reconnaissance_spelling,
    rewritten_ability_texts,
    skitarii_marshal_spelling,
)

# Changes to databases made before something changed - a rename, different
# conditions for a seeded row, a column that can now be empty - that seeding
# and creating missing tables alone wouldn't make, since they only add what's
# missing (see app/seeds/__init__.py). They run at
# startup, before seeding, in this order. Each one checks whether it's needed
# and does nothing if not, so running them again (or on a new database) is
# harmless. Once every database is clean (e.g. in production), they can go.
#
# To add one: a module here with an async def run(session) function, added
# to MIGRATIONS below.
MIGRATIONS = [
    reconnaissance_spelling,
    hellfire_rounds_conditions,
    skitarii_marshal_spelling,
    hull_boxes,
    kit_counts,
    core_rule_texts,
    core_stratagems,
    attached_leaders,
    admech_faction_pack_1_5,
    assigned_agents,
    event_companion_1_4,
    rewritten_ability_texts,
    blessings_of_khorne,
    focused_ferocity_attacks,
]


async def run_all(session: AsyncSession) -> None:
    for migration in MIGRATIONS:
        await migration.run(session)
    await session.commit()
