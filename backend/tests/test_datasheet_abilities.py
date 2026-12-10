from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Condition, Effect


async def _create_condition(session: AsyncSession, keyword: str = "always") -> int:
    condition = Condition(keyword=keyword, name=keyword, description=None)
    session.add(condition)
    await session.commit()
    return condition.id


async def _create_effect(session: AsyncSession, keyword: str = "reroll_failed_hits") -> int:
    effect = Effect(keyword=keyword, name=keyword, description=None)
    session.add(effect)
    await session.commit()
    return effect.id


async def test_create_and_list_datasheet_ability(client: AsyncClient):
    response = await client.post(
        "/datasheet-abilities",
        json={"name": "Deep Strike", "description": "May be set up in reserve"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Deep Strike"
    assert body["description"] == "May be set up in reserve"
    assert body["condition_ids"] == []
    assert body["effect_ids"] == []

    response = await client.get("/datasheet-abilities")
    assert response.status_code == 200
    assert len(response.json()) == 1


async def test_create_datasheet_ability_without_description(client: AsyncClient):
    response = await client.post("/datasheet-abilities", json={"name": "Stealth"})
    assert response.status_code == 201
    assert response.json()["description"] is None


async def test_create_datasheet_ability_with_conditions_and_effects(
    client: AsyncClient, session: AsyncSession
):
    condition_id = await _create_condition(session)
    effect_id = await _create_effect(session)

    response = await client.post(
        "/datasheet-abilities",
        json={
            "name": "Reroll Failed Hits",
            "condition_ids": [condition_id],
            "effect_ids": [effect_id],
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["condition_ids"] == [condition_id]
    assert body["effect_ids"] == [effect_id]

    response = await client.get("/datasheet-abilities")
    assert response.json()[0]["condition_ids"] == [condition_id]
    assert response.json()[0]["effect_ids"] == [effect_id]


async def test_create_datasheet_ability_with_invalid_condition_id_returns_400(
    client: AsyncClient,
):
    response = await client.post(
        "/datasheet-abilities", json={"name": "Bad", "condition_ids": [9999]}
    )
    assert response.status_code == 400


async def test_create_datasheet_ability_with_invalid_effect_id_returns_400(client: AsyncClient):
    response = await client.post(
        "/datasheet-abilities", json={"name": "Bad", "effect_ids": [9999]}
    )
    assert response.status_code == 400


async def test_update_datasheet_ability(client: AsyncClient, session: AsyncSession):
    condition_id = await _create_condition(session)
    effect_id = await _create_effect(session)
    ability_id = (await client.post("/datasheet-abilities", json={"name": "Old"})).json()["id"]

    response = await client.put(
        f"/datasheet-abilities/{ability_id}",
        json={
            "name": "New",
            "description": "Updated",
            "condition_ids": [condition_id],
            "effect_ids": [effect_id],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["description"]) == ("New", "Updated")
    assert body["condition_ids"] == [condition_id]
    assert body["effect_ids"] == [effect_id]

    response = await client.put(f"/datasheet-abilities/{ability_id}", json={"name": "New"})
    assert response.json()["condition_ids"] == []
    assert response.json()["effect_ids"] == []


async def test_update_nonexistent_datasheet_ability_returns_404(client: AsyncClient):
    response = await client.put("/datasheet-abilities/9999", json={"name": "X"})
    assert response.status_code == 404


async def test_update_datasheet_ability_with_invalid_effect_id_returns_400(client: AsyncClient):
    ability_id = (await client.post("/datasheet-abilities", json={"name": "A"})).json()["id"]
    response = await client.put(
        f"/datasheet-abilities/{ability_id}", json={"name": "A", "effect_ids": [9999]}
    )
    assert response.status_code == 400


async def test_datasheet_ability_lists_its_rule_options(client: AsyncClient):
    response = await client.post(
        "/datasheet-abilities", json={"name": "Canticles of the Omnissiah"}
    )
    assert response.json()["rule_options"] == [
        "Invocation of Machine Vengeance",
        "Mantra of Discipline",
        "Shroudpsalm",
    ]
    other = await client.post("/datasheet-abilities", json={"name": "Stealth"})
    assert other.json()["rule_options"] == []


async def test_datasheet_abilities_show_calculator_notes_and_option_descriptions(
    client: AsyncClient, session: AsyncSession
):
    from app.seeds import datasheet_abilities as seeds

    # Without conditions/effects seeded, only abilities needing none are
    # created - including these.
    await seeds.seed(session)
    abilities = {a["name"]: a for a in (await client.get("/datasheet-abilities")).json()}

    infiltrators = abilities["Infiltrators"]["calculator_notes"]
    assert infiltrators == ["Descriptive only: a deployment rule."]
    assert "in cover" in abilities["Stealth"]["calculator_notes"][0]
    canticles = abilities["Canticles of the Omnissiah"]
    assert set(canticles["rule_option_descriptions"]) == set(canticles["rule_options"])
    assert "BATTLELINE" in canticles["rule_option_descriptions"]["Mantra of Discipline"]



async def test_abilities_say_when_theyre_used(client: AsyncClient):
    # Each ability's timings (app/seeds/ability_timings.py): Canticles of the
    # Omnissiah (picked in the Command phase), Strategic Commander (+1CP at
    # the start of the battle round); none for one without a set time.
    for name in ("Canticles of the Omnissiah", "Strategic Commander", "Stealth"):
        response = await client.post("/datasheet-abilities", json={"name": name})
        assert response.status_code == 201, response.text
    by_name = {a["name"]: a for a in (await client.get("/datasheet-abilities")).json()}
    assert by_name["Canticles of the Omnissiah"]["timings"] == [{"phase": "command", "turn": "own"}]
    assert by_name["Strategic Commander"]["timings"] == [{"phase": "round_start", "turn": "any"}]
    assert by_name["Stealth"]["timings"] == []
