import json
import os

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.migrations import blessings_of_khorne
from app.models import Faction, FactionAbility
from app.seeds.factions.world_eaters import datasheet_abilities, info


async def _world_eaters(session: AsyncSession) -> Faction:
    faction = (
        await session.execute(select(Faction).where(Faction.name == "World Eaters"))
    ).scalar_one_or_none()
    if faction is None:
        faction = Faction(name="World Eaters")
        session.add(faction)
        await session.flush()
    return faction


async def test_blood_tithe_is_renamed_blessings_of_khorne(session: AsyncSession):
    faction = await _world_eaters(session)
    session.add(FactionAbility(faction_id=faction.id, name="Blood Tithe", description="old"))
    await session.flush()
    await blessings_of_khorne.run(session)
    names = {
        a.name: a.description
        for a in (
            await session.execute(
                select(FactionAbility).where(FactionAbility.faction_id == faction.id)
            )
        ).scalars()
    }
    assert "Blood Tithe" not in names
    assert "roll eight D6" in names["Blessings of Khorne"]


def test_khorne_daemonkin_allows_blood_legions():
    rule = next(r for r in info.ALLY_RULES if r.model_keywords == ("BLOOD LEGIONS",))
    assert rule.detachment == "Khorne Daemonkin"
    assert rule.points_limits[2000] == 1000 and not rule.warlord


def test_enhancement_abilities_have_rules():
    for name in ("Helm of Brazen Ire", "Brazen Form", "Blood-forged Armour", "Frenzied Focus"):
        assert datasheet_abilities.RULES[name]


def test_datasheet_ability_rules():
    from app.combat_rules.conditions import TARGET_CAN_FLY, TARGET_IS_CLOSEST

    assert TARGET_CAN_FLY in datasheet_abilities.RULES["Airborne Predator"][0].conditions
    assert TARGET_IS_CLOSEST in datasheet_abilities.RULES["Bloody Fury"][0].conditions
    beacons = datasheet_abilities.OPTIONS["Beacons of Rage (Aura)"]["Beacons of Rage"]
    assert (beacons.aura_range, beacons.aura_keywords) == (6.0, ("WORLD EATERS",))
    assert datasheet_abilities.SURGE_WHEN_SHOT["Blood Surge"] == "D6+2"
    # Every ability with rules or in a registry is seeded with them.
    entries = {e[0] for e in datasheet_abilities.ENTRIES}
    for name in ("Airborne Predator", "Beacons of Rage (Aura)", "Blood Surge", "Lord of Murder"):
        assert name in entries


def test_target_can_fly():
    from app.combat_rules.conditions import CONDITIONS, TARGET_CAN_FLY

    assert CONDITIONS[TARGET_CAN_FLY]({"defender_keywords": {"FLY", "VEHICLE"}})
    assert not CONDITIONS[TARGET_CAN_FLY]({"defender_keywords": {"INFANTRY"}})


async def test_a_d6_plus_2_surge_move(client, session, tmp_path, monkeypatch):
    from tests.test_surge import _surge_game

    game_id, d = await _surge_game(client, session, tmp_path)
    monkeypatch.setattr("app.services.dice.randint", lambda a, b: 3)
    response = await client.post(
        f"/games/{game_id}/surge-moves/start", json={"unit_id": d["unit_id"], "distance": "D6+2"}
    )
    assert response.status_code == 200, response.text
    assert response.json()[0]["distance"] == 5


WE_DATA = "app/data/factions/world_eaters/datasheets.json"
CD_DATA = "app/data/factions/chaos_daemons/datasheets.json"
_no_local_datasheets = pytest.mark.skipif(
    not os.path.exists(WE_DATA), reason="no local World Eaters datasheets"
)


@_no_local_datasheets
def test_local_datasheets():
    with open(WE_DATA) as f:
        sheets = {d["name"]: d for d in json.load(f)["datasheets"]}
    for name in ("Angron", "Khorne Berzerkers", "Jakhals", "Chaos Rhino", "Maulerfiend"):
        assert name in sheets
    jakhals = {c["model"]: (c["min"], c["max"]) for c in sheets["Jakhals"]["composition"]}
    assert jakhals["Dishonoured"] == (1, 2) and jakhals["Jakhal"] == (8, 17)
    defiler = sheets["Defiler"]["models"][0]
    assert "Scuttling Walker (Death Guard)" in defiler["abilities"]
    assert defiler["faction_abilities"] == ["Blessings of Khorne"]
    # The Khorne daemons are Chaos Daemons datasheets, BLOOD LEGIONS.
    with open(CD_DATA) as f:
        daemons = {d["name"]: d for d in json.load(f)["datasheets"]}
    for name in ("Bloodthirster", "Bloodletters", "Plaguebearers"):
        assert name in daemons
    assert "BLOOD LEGIONS" in daemons["Bloodletters"]["models"][0]["keywords"]
