from collections import Counter

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DatasheetLoadout
from app.routers.list_import import _distribute
from app.services.list_building.text_import import contains_name, names_in, parse

STATS = {"save": 4, "toughness": 3, "oc": 2, "movement": 6, "wounds": 1, "leadership": 7}

TEXT = """Strike Team (2,000 Points)
Test Faction
Gladius and Made Up Force (3 Detachment Points)
Strike Force (2,000 Points)
CHARACTERS
Ranger Boss45 Points
• Warlord
• 1x Galvanic rifle
• Enhancements: Lucky Charm
OTHER DATASHEETS
Skitarii Rangers85 Points
• 1x Skitarii Ranger Alpha
◦ 1x Galvanic rifle
◦ 1x Close combat weapon
• 9x Skitarii Ranger
◦ 9x Close combat weapon
◦ 8x Galvanic rifle
◦ 1x Arc rifle
Not A Datasheet50 Points
• 1x Thing
"""


def _blocks(text):
    return {b.name: b for b in parse(text).blocks}


def test_parse_reads_lines_units_groups_and_bullets():
    blocks = parse(TEXT).blocks
    assert [b.name for b in blocks[:5]] == [
        "Strike Team", "Test Faction", "Gladius and Made Up Force (3 Detachment Points)",
        "Strike Force", "CHARACTERS",
    ]
    assert blocks[0].points == 2000
    boss, rangers, other = (b for b in blocks if b.name in ("Ranger Boss", "Skitarii Rangers", "Not A Datasheet"))
    assert (boss.name, boss.points, boss.warlord) == ("Ranger Boss", 45, True)
    assert boss.enhancements == ["Lucky Charm"] and boss.items == {"Galvanic rifle": 1}
    assert [(g.name, g.count) for g in rangers.groups] == [
        ("Skitarii Ranger Alpha", 1), ("Skitarii Ranger", 9),
    ]
    assert rangers.groups[1].items["Arc rifle"] == 1
    assert other.name == "Not A Datasheet"


def test_a_name_run_into_its_points_is_split():
    unit = _blocks("L (1,000 Points)\nF\nCHARACTERS\nCaanok Var100 Points\n• 1x Axiom\n")["Caanok Var"]
    assert unit.points == 100 and unit.items == {"Axiom": 1}


def test_the_short_export_sizes_and_leaders():
    blocks = _blocks(
        "Necrons\nCHARACTERS\nOverlord (110 Points)\n  • Leading: Lychguard\n"
        "  • Enhancements: Destroyer Ankh\nOTHER DATASHEETS\nLychguard x10 (160 Points)\n"
        "  • Leader: Overlord\n"
    )
    overlord, lychguard = blocks["Overlord"], blocks["Lychguard"]
    assert overlord.leading == "Lychguard" and overlord.enhancements == ["Destroyer Ankh"]
    assert (lychguard.size, lychguard.points, lychguard.leaders) == (10, 160, ["Overlord"])
    # (Two-space bullets are the unit's own, not a model group's.)
    assert not overlord.items and not overlord.groups


def test_a_roster_with_each_unit_on_one_line():
    blocks = _blocks(
        "++ Army Roster (Necrons) [2,000pts] ++\n+ DETACHMENT: Awakened Dynasty\n+ HQ +\n"
        "Char1: 1x Overlord (110 pts): Warlord, Tachyon arrow, Enhancement: Phylactery (+15 pts)\n"
        "Lychguard [160pts]: 10x Lychguard (Warscythe)\n"
        "- Necron Warriors (90)\n  - 10x Necron Warrior (Gauss flayer)\n"
    )
    assert blocks["Army Roster (Necrons)"].points == 2000
    assert "DETACHMENT: Awakened Dynasty" in blocks and "HQ" in blocks
    overlord = blocks["Overlord"]
    assert (overlord.size, overlord.points, overlord.warlord) == (1, 110, True)
    assert overlord.enhancements == ["Phylactery"] and overlord.items == {"Tachyon arrow": 1}
    (guard,) = blocks["Lychguard"].groups
    assert (guard.name, guard.count, guard.items) == ("Lychguard", 10, {"Warscythe": 10})
    warriors = blocks["Necron Warriors"]
    assert warriors.points == 90 and warriors.groups[0].items == {"Gauss flayer": 10}


def test_a_markdown_list():
    blocks = _blocks(
        "# My Necrons\n**Detachment:** Cursed Legion\n* Overlord - 85pts (Warlord)\n"
        "  * leads Lychguard\n* 10 Lychguard - 160pts\n"
    )
    assert "Detachment: Cursed Legion" in blocks
    overlord, lychguard = blocks["Overlord"], blocks["Lychguard"]
    assert (overlord.points, overlord.warlord, overlord.leading) == (85, True, "Lychguard")
    assert (lychguard.size, lychguard.points) == (10, 160)


def test_repeats_and_details_on_the_units_own_line():
    blocks = parse(
        "Ophydian Destroyers x3 (80 Points) (x2)\n"
        "Skorpekh Destroyers x3 (85 Points) • Leader: Skorpekh Lord (x2)\n"
        "Necron Warriors 90pts x2\n"
    ).blocks
    assert [(b.name, b.size, b.points) for b in blocks] == (
        [("Ophydian Destroyers", 3, 80)] * 2 + [("Skorpekh Destroyers", 3, 85)] * 2
        + [("Necron Warriors", None, 90)] * 2
    )
    assert blocks[2].leaders == ["Skorpekh Lord"] and blocks[2] is not blocks[3]


def test_contains_name_finds_whole_words():
    assert contains_name("FACTION KEYWORD: Xenos - Necrons", ["Necrons", "Orks"]) == ["Necrons"]
    assert contains_name("Necron Warriors", ["Necrons"]) == []


def test_names_in_finds_known_names_and_whats_left():
    found, rest = names_in(
        "Medusa’s Wrath and Phobos Shadow Force (3 Detachment Points)", ["Medusa's Wrath"]
    )
    assert found == ["Medusa's Wrath"] and rest == ["Phobos Shadow Force"]


def test_a_groups_odd_items_go_to_different_models():
    shares = _distribute(Counter({"bolt pistol": 2, "melta rifle": 1, "multi-melta": 1}), 2)
    assert shares == [
        Counter({"bolt pistol": 1, "melta rifle": 1}),
        Counter({"bolt pistol": 1, "multi-melta": 1}),
    ]


async def _model(client, faction_id, name, weapons, keywords=(), **extra):
    known = {k["name"]: k["id"] for k in (await client.get("/keywords")).json()}
    keyword_ids = [
        known.get(k) or (await client.post("/keywords", json={"name": k})).json()["id"]
        for k in keywords
    ]
    model = (
        await client.post("/models", json={
            **STATS, "name": name, "faction_id": faction_id, "keyword_ids": keyword_ids, **extra,
        })
    ).json()
    ids = {}
    for weapon, melee in weapons:
        made = await client.post("/weapons", json={
            "name": weapon, "model_id": model["id"], "damage": "1", "attacks": "1", "skill": 4,
            "strength": 4, "ap": 0, "weapon_type": "melee" if melee else "ranged",
            "range": None if melee else 24, "is_default": True,
        })
        assert made.status_code == 201, made.text
        ids[weapon] = made.json()["id"]
    return model["id"], ids


async def _setup(client: AsyncClient, session: AsyncSession, faction_id: int):
    gladius = (
        await client.post("/detachments", json={"name": "Gladius", "faction_id": faction_id, "dp": 2})
    ).json()["id"]
    await _model(client, faction_id, "Skitarii Ranger Alpha",
                 [("Galvanic rifle", False), ("Close combat weapon", True)])
    _, ranger_weapons = await _model(client, faction_id, "Skitarii Ranger",
                                     [("Galvanic rifle", False), ("Close combat weapon", True),
                                      ("Arc rifle", False)])
    rangers = (
        await client.post("/faction-units", json={"name": "Skitarii Rangers", "faction_id": faction_id})
    ).json()["id"]
    loadout = ["Galvanic rifle", "Close combat weapon"]
    session.add(DatasheetLoadout(
        faction_unit_id=rangers, models=["Skitarii Ranger Alpha", "Skitarii Ranger"],
        composition=[
            {"model": "Skitarii Ranger Alpha", "min": 1, "max": 1, "equipped": loadout},
            {"model": "Skitarii Ranger", "min": 9, "max": 9, "equipped": loadout},
        ],
        options=[{"model": "Skitarii Ranger", "replace": ["Galvanic rifle"],
                  "with": [["Arc rifle"]], "max": 1}],
    ))
    await _model(client, faction_id, "Ranger Boss", [("Galvanic rifle", False)], ["CHARACTER"])
    boss = (
        await client.post("/faction-units", json={"name": "Ranger Boss", "faction_id": faction_id})
    ).json()["id"]
    session.add(DatasheetLoadout(
        faction_unit_id=boss, models=["Ranger Boss"],
        composition=[{"model": "Ranger Boss", "min": 1, "max": 1, "equipped": ["Galvanic rifle"]}],
        options=[],
    ))
    await session.commit()
    return gladius, rangers, boss, ranger_weapons


async def test_import_makes_the_list_and_its_units(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    gladius, rangers, boss, ranger_weapons = await _setup(client, session, faction_id)
    response = await client.post("/lists/import", json={"text": TEXT})
    assert response.status_code == 201, response.text
    body = response.json()
    made = body["list"]
    assert made["name"] == "Strike Team" and made["points_limit"] == 2000
    assert made["faction_id"] == faction_id and made["detachment_ids"] == [gladius]
    assert body["unit_count"] == 2
    warnings = body["warnings"]
    assert "Detachment not found: Made Up Force" in warnings
    assert any("Lucky Charm" in w for w in warnings)
    assert any("Not A Datasheet" in w for w in warnings)

    units = [u for u in (await client.get("/units")).json() if u["list_id"] == made["id"]]
    boss_unit = next(u for u in units if u["faction_unit_id"] == boss)
    assert made["warlord_unit_id"] == boss_unit["id"]
    squad = next(u for u in units if u["faction_unit_id"] == rangers)
    assert len(squad["unit_models"]) == 10
    arc = ranger_weapons["Arc rifle"]
    assert sum(arc in m["weapon_ids"] for m in squad["unit_models"]) == 1
    # (The arc rifle replaced that one Ranger's galvanic rifle.)
    armed = next(m for m in squad["unit_models"] if arc in m["weapon_ids"])
    assert ranger_weapons["Galvanic rifle"] not in armed["weapon_ids"]


async def test_wargear_the_datasheet_doesnt_allow_falls_back_to_as_equipped(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    _, rangers, _, ranger_weapons = await _setup(client, session, faction_id)
    text = TEXT.replace("◦ 8x Galvanic rifle\n◦ 1x Arc rifle", "◦ 7x Galvanic rifle\n◦ 2x Arc rifle")
    body = (await client.post("/lists/import", json={"text": text})).json()
    assert any("default wargear" in w for w in body["warnings"])
    squad = next(
        u for u in (await client.get("/units")).json()
        if u["list_id"] == body["list"]["id"] and u["faction_unit_id"] == rangers
    )
    assert not any(ranger_weapons["Arc rifle"] in m["weapon_ids"] for m in squad["unit_models"])


async def test_import_needs_a_faction_it_knows(client: AsyncClient, faction_id: int):
    response = await client.post(
        "/lists/import", json={"text": "L (1,000 Points)\nNobody\nCHARACTERS\nX10 Points\n"}
    )
    assert response.status_code == 400


async def test_import_takes_a_name_and_owner(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    await _setup(client, session, faction_id)
    user_id = (await client.post("/users", json={"name": "Player"})).json()["id"]
    body = (
        await client.post("/lists/import", json={"text": TEXT, "name": "Mine", "user_id": user_id})
    ).json()
    assert body["list"]["name"] == "Mine" and body["list"]["user_id"] == user_id


async def test_import_sizes_units_and_attaches_leaders(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    # The short export: no name line, units by size, who leads whom - and
    # the faction named anywhere (or not at all: from its units).
    await _setup(client, session, faction_id)
    rangers = next(
        u["id"] for u in (await client.get("/faction-units")).json() if u["name"] == "Skitarii Rangers"
    )
    await _model(client, faction_id, "Ranger Captain", [("Galvanic rifle", False)],
                 ["CHARACTER"], is_leader=True)
    captain = (
        await client.post("/faction-units", json={
            "name": "Ranger Captain", "faction_id": faction_id, "bodyguard_ids": [rangers],
        })
    ).json()["id"]
    session.add(DatasheetLoadout(
        faction_unit_id=captain, models=["Ranger Captain"],
        composition=[{"model": "Ranger Captain", "min": 1, "max": 1, "equipped": ["Galvanic rifle"]}],
        options=[],
    ))
    await session.commit()
    text = (
        "Gladius\nCHARACTERS\nRanger Captain (60 Points)\n  • Leading: Skitarii Rangers\n"
        "  • Warlord\nOTHER DATASHEETS\nSkitarii Rangers x10 (85 Points)\n"
        "  • Leader: Ranger Captain\n"
    )
    body = (await client.post("/lists/import", json={"text": text, "name": "Short"})).json()
    made = body["list"]
    assert made["faction_id"] == faction_id and made["name"] == "Short"
    assert body["unit_count"] == 2 and body["warnings"] == []
    units = {u["faction_unit_id"]: u for u in (await client.get("/units")).json()
             if u["list_id"] == made["id"]}
    assert len(units[rangers]["unit_models"]) == 10
    assert units[captain]["attached_to_id"] == units[rangers]["id"]
    assert made["warlord_unit_id"] == units[captain]["id"]


def test_a_selected_detachment_rule_is_read():
    unit = _blocks("L\nF\nCHARACTERS\nWar Dog Brigand (135 Points)\n• Selected: Houndpack Alphas\n")[
        "War Dog Brigand"
    ]
    assert unit.selected_rules == ["Houndpack Alphas"]


async def test_import_selects_units_for_detachment_rules(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    gladius, _, boss, _ = await _setup(client, session, faction_id)
    character = next(
        k["id"] for k in (await client.get("/keywords")).json() if k["name"] == "CHARACTER"
    )
    response = await client.post("/detachment-rules", json={
        "detachment_id": gladius, "name": "Chosen Bosses",
        "keyword_option_ids": [[character]], "selection_limit": 1,
    })
    assert response.status_code == 201, response.text
    rule = response.json()["id"]
    text = TEXT.replace("• Warlord\n", "• Warlord\n• Selected: Chosen Bosses\n• Selected: Nope\n")
    body = (await client.post("/lists/import", json={"text": text})).json()
    assert "Ranger Boss: detachment rule Nope not found; left out" in body["warnings"]
    boss_unit = next(
        u for u in (await client.get("/units")).json()
        if u["list_id"] == body["list"]["id"] and u["faction_unit_id"] == boss
    )
    assert boss_unit["selected_rule_ids"] == [rule]
