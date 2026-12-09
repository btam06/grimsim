from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Condition


async def test_list_conditions(client: AsyncClient, session: AsyncSession):
    session.add(Condition(keyword="critical_hit", name="Critical Hit", description="A 6 to hit"))
    await session.commit()

    response = await client.get("/conditions")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["keyword"] == "critical_hit"
    assert body[0]["name"] == "Critical Hit"
    assert body[0]["description"] == "A 6 to hit"


async def test_list_conditions_empty(client: AsyncClient):
    response = await client.get("/conditions")
    assert response.status_code == 200
    assert response.json() == []


def test_target_beyond_12_is_not_within_12():
    from app.combat_rules.conditions import (
        CORE_CONDITIONS, TARGET_BEYOND_12, WITHIN_12_OF_TARGET,
    )

    beyond = CORE_CONDITIONS[TARGET_BEYOND_12]
    assert beyond({"attacker_positions": set()})
    assert not beyond({"attacker_positions": {WITHIN_12_OF_TARGET}})


def test_admech_faction_pack_1_5_abilities():
    # Strategic Commander gains 1CP a battle round for its Warlord, like
    # Transhuman Strategist; Stealth Optimisation is Stealth against ranged
    # attacks from more than 12" away.
    from app.combat_rules.conditions import RANGED_ATTACK, TARGET_BEYOND_12
    from app.combat_rules.effects import BENEFIT_OF_COVER
    from app.seeds import datasheet_abilities as seeds

    assert seeds.ROUND_START_CP["Strategic Commander"] == 1
    assert seeds.ROUND_START_CP["Transhuman Strategist"] == 1
    (rule,) = seeds.RULES["Stealth Optimisation"]
    assert set(rule.conditions) == {RANGED_ATTACK, TARGET_BEYOND_12}
    assert rule.effects == (BENEFIT_OF_COVER,) and rule.side == "defender"
