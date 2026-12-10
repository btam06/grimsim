"""Pieces added for the Space Marine datasheet import: the weapon abilities its
11th-edition profiles use, the Damaged profiles at 3 and 6 wounds, its
Chapters, base sizes, and rules-text-only datasheet abilities from the local
data (factions/<faction>/datasheet_abilities.json)."""

import json
from collections import deque

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.combat_rules.conditions import (
    ANTI_CHARACTER_5,
    ANTI_FLY_3,
    ANTI_MONSTER_OR_VEHICLE_3,
    ANTI_MONSTER_OR_VEHICLE_4,
    ANTI_NON_MONSTER_OR_VEHICLE_2,
    CONDITIONS,
    CRITICAL_WOUND,
    TARGET_INFANTRY,
    TARGET_NOT_MONSTER_OR_VEHICLE,
    WITHIN_HALF_RANGE,
)
from app.combat_rules.effects import (
    ADD_ATTACKS_12,
    ADD_D3_ATTACKS,
    EFFECTS,
    MELTA_1,
    NO_SAVE,
)
from app.models import DatasheetAbility
from app.seeds import base_sizes, data_files
from app.seeds import conditions as condition_seeds
from app.seeds import datasheet_abilities
from app.seeds import effects as effect_seeds
from app.seeds import weapon_abilities
from app.seeds.factions.space_marines import info


def _wound(roll: int, *keywords: str) -> dict:
    return {"step": "wound", "roll": roll, "defender_keywords": set(keywords)}


def test_anti_monster_or_vehicle():
    check = CONDITIONS[ANTI_MONSTER_OR_VEHICLE_3]
    assert check(_wound(3, "VEHICLE"))
    assert check(_wound(3, "MONSTER"))
    assert not check(_wound(2, "VEHICLE"))
    assert not check(_wound(6, "INFANTRY"))
    assert not check({"step": "hit", "roll": 6, "defender_keywords": {"VEHICLE"}})
    assert CONDITIONS[ANTI_MONSTER_OR_VEHICLE_4](_wound(4, "MONSTER"))
    assert not CONDITIONS[ANTI_MONSTER_OR_VEHICLE_4](_wound(3, "MONSTER"))


def test_anti_non_monster_or_vehicle():
    check = CONDITIONS[ANTI_NON_MONSTER_OR_VEHICLE_2]
    assert check(_wound(2, "INFANTRY"))
    assert not check(_wound(1, "INFANTRY"))
    assert not check(_wound(6, "VEHICLE"))
    assert not check(_wound(6, "MONSTER", "CHARACTER"))


def test_anti_fly_3_and_anti_character_5():
    assert CONDITIONS[ANTI_FLY_3](_wound(3, "FLY"))
    assert not CONDITIONS[ANTI_FLY_3](_wound(2, "FLY"))
    assert CONDITIONS[ANTI_CHARACTER_5](_wound(5, "CHARACTER"))
    assert not CONDITIONS[ANTI_CHARACTER_5](_wound(4, "CHARACTER"))
    assert not CONDITIONS[ANTI_CHARACTER_5](_wound(6, "INFANTRY"))


def test_melta_1_and_extra_attacks():
    state, pending = {}, deque()
    EFFECTS[MELTA_1](state, pending)
    assert state["melta"] == 1
    # (A bigger Melta from elsewhere isn't lowered.)
    state["melta"] = 3
    EFFECTS[MELTA_1](state, pending)
    assert state["melta"] == 3

    EFFECTS[ADD_ATTACKS_12](state, pending)
    assert len(pending) == 12 and all(not a["auto_hit"] for a in pending)

    for _ in range(30):
        pending = deque()
        EFFECTS[ADD_D3_ATTACKS](state, pending)
        assert 1 <= len(pending) <= 3


def test_new_weapon_abilities():
    entries = {name: (conditions, effects) for name, _, conditions, effects in weapon_abilities.ENTRIES}
    assert entries["Anti-Monster/Vehicle 3+"] == ([ANTI_MONSTER_OR_VEHICLE_3], ["force_critical_wound"])
    assert entries["Anti-non-Monster/Vehicle 2+"][0] == [ANTI_NON_MONSTER_OR_VEHICLE_2]
    assert entries["Melta 1"] == ([WITHIN_HALF_RANGE], [MELTA_1])
    assert entries["Rapid Fire 12"] == ([WITHIN_HALF_RANGE], [ADD_ATTACKS_12])
    assert entries["Rapid Fire D3"] == ([WITHIN_HALF_RANGE], [ADD_D3_ATTACKS])
    assert entries["Devastating Wounds: Infantry"] == ([CRITICAL_WOUND, TARGET_INFANTRY], [NO_SAVE])
    assert entries["Devastating Wounds: non-Monster/Vehicle"] == (
        [CRITICAL_WOUND, TARGET_NOT_MONSTER_OR_VEHICLE],
        [NO_SAVE],
    )
    for name in ("Cleave 1", "Sustained 2: non-Monster/Vehicle", "Anti-Fly 3+", "Anti-Character 5+"):
        assert name in entries


def test_new_conditions_and_effects_are_seeded():
    seeded_conditions = {keyword for keyword, _, _ in condition_seeds.ENTRIES}
    for keyword in (ANTI_FLY_3, ANTI_CHARACTER_5, ANTI_MONSTER_OR_VEHICLE_3,
                    ANTI_MONSTER_OR_VEHICLE_4, ANTI_NON_MONSTER_OR_VEHICLE_2):
        assert keyword in seeded_conditions
    seeded_effects = {keyword for keyword, _, _ in effect_seeds.ENTRIES}
    for keyword in (MELTA_1, ADD_ATTACKS_12, ADD_D3_ATTACKS):
        assert keyword in seeded_effects


def test_damaged_profiles_at_3_and_6():
    profiles = datasheet_abilities.DAMAGED_PROFILES
    assert profiles["Damaged: 1-3 Wounds Remaining"] == (3, 0)
    assert profiles["Damaged: 1-6 Wounds Remaining (-1 to Hit)"] == (6, 0)
    for name in ("Damaged: 1-3 Wounds Remaining", "Damaged: 1-6 Wounds Remaining (-1 to Hit)"):
        assert name in datasheet_abilities.CORE_RULES
    # The Triumph of Saint Katherine's own 1-6 profile is a different rule.
    assert "Damaged: 1-6 Wounds Remaining" not in datasheet_abilities.CORE_RULES


def test_every_chapter_is_a_list_option():
    options = info.SUBFACTION["options"]
    for chapter, keyword in (
        ("Black Templars", "BLACK TEMPLARS"),
        ("Blood Angels", "BLOOD ANGELS"),
        ("Space Wolves", "SPACE WOLVES"),
        ("Salamanders", "SALAMANDERS"),
        ("Dark Angels", "DARK ANGELS"),
    ):
        assert options[chapter] == keyword


def test_scout_base_sizes():
    assert "60 x 35.5mm" in base_sizes.NAMES
    assert "75 x 25mm" in base_sizes.NAMES


async def test_rules_text_abilities_from_local_data(
    session: AsyncSession, tmp_path, monkeypatch
):
    folder = tmp_path / "factions" / "space_marines"
    folder.mkdir(parents=True)
    (folder / "datasheet_abilities.json").write_text(
        json.dumps(
            {
                "faction": "Space Marines",
                "abilities": [
                    {"name": "Strategic Acumen", "description": "Select a combat doctrine."},
                    {"name": "Curse of the Wulfen", "description": ""},
                    # Defined in code already: the code's description stays.
                    {"name": "Stealth", "description": "Something else."},
                ],
            }
        )
    )
    monkeypatch.setattr(data_files, "DATA_DIR", tmp_path)
    await condition_seeds.seed(session)
    await effect_seeds.seed(session)
    await datasheet_abilities.seed(session)
    await datasheet_abilities.seed(session)  # (again: nothing doubled)

    rows = {
        a.name: a
        for a in (await session.execute(select(DatasheetAbility))).scalars().all()
    }
    assert rows["Strategic Acumen"].description == "Select a combat doctrine."
    assert rows["Curse of the Wulfen"].description == ""
    assert rows["Stealth"].description != "Something else."
    names = (await session.execute(select(DatasheetAbility.name))).scalars().all()
    assert names.count("Strategic Acumen") == 1


def test_no_local_abilities_without_the_file():
    # (The test fixture points the data at an empty folder.)
    assert datasheet_abilities.data_entries() == []
