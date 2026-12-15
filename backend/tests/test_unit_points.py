import importlib
import json

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PointsSource, UnitPointCost, UnitWargearCost
from app.services import unit_points as pricing

# (`import` is a keyword: the package can't be named in an import statement.)
munitorum = importlib.import_module("app.services.import.munitorum")
unit_points = importlib.import_module("app.services.import.unit_points")
FactionPage, UnitCost, UnitEntry, WargearCost = (
    munitorum.FactionPage, munitorum.UnitCost, munitorum.UnitEntry, munitorum.WargearCost
)


# --- parsing a page ------------------------------------------------------------


def _el(tag, children, cls="", key=None):
    return ["$", tag, key, {"className": cls, "children": children}]


def _section(heading, lines):
    return _el("div", [
        _el("div", heading, "bg-slate-200 px-1"),
        _el("ul", [_el("li", [_el("span", label), points]) for label, points in lines], "leaders"),
    ], "space-y-1")


def _page(rows: dict) -> str:
    # A page whose RSC payload is these rows (as the site sends them: one
    # push of "<id>:<json>" lines).
    stream = "".join(f"{k}:{json.dumps(v)}\n" for k, v in rows.items())
    return f"<html><script>self.__next_f.push({json.dumps([1, stream])})</script></html>"


def test_parses_units_from_the_rsc_payload():
    card = "flex flex-col space-y-1 m-1 print:break-inside-avoid-page"
    rows = {
        "0": _el("main", [
            _el("h1", "CHAOS KNIGHTS"),
            _el("div", "v1.6"),
            _el("div", [
                "$L1",
                _section("YOUR 1ST UNIT COSTS", [("1 model", "$L2")]),
                _section("YOUR 2ND + UNIT COSTS", [("1 model", _el("span", "390 pts"))]),
                _el("div", [
                    _el("div", [_el("span", "WARGEAR OPTIONS")], "flex justify-between px-1"),
                    _el("ul", [_el("li", [_el("span", "per Despoiler gatling cannon"),
                                          _el("span", "25 pts")])], "leaders"),
                ], "space-y-1"),
            ], card, key="a"),
            _el("div", [
                _el("div", "WOLF GUARD HEADTAKERS", "bg-slate-500 text-xl"),
                _section("YOUR UNIT COSTS", [
                    ("3 Wolf Guard Headtakers, 3 Hunting Wolves", _el("span", "115 pts")),
                    ("1 model", _el("span", "2,100 pts")),
                    ("+ 1 Tidewall Defence Platform", _el("span", "20 pts")),
                ]),
                _section("LEADER", [("Some unit", "")]),
            ], card, key="b"),
        ]),
        "1": _el("div", "KNIGHT DESPOILER", "bg-slate-500 text-xl"),
        "2": _el("span", "360 pts"),
    }
    page = munitorum.parse_faction("chaos-knights", _page(rows))

    assert page.title == "CHAOS KNIGHTS" and page.version == "v1.6"
    despoiler, headtakers = page.units
    assert despoiler.name == "KNIGHT DESPOILER"
    assert despoiler.costs == [UnitCost(1, 1, 360), UnitCost(2, 1, 390)]
    assert despoiler.wargear == [WargearCost("Despoiler gatling cannon", 25)]
    assert headtakers.costs == [
        UnitCost(1, 6, 115, [(3, "Wolf Guard Headtakers"), (3, "Hunting Wolves")]),
        UnitCost(1, 1, 2100),
    ]
    assert headtakers.wargear == [WargearCost("Tidewall Defence Platform", 20)]
    assert page.unparsed == []


def test_parses_changed_units_and_pages_of_several_payloads():
    # (40k-rules.warhammer-community.com: a unit whose points changed has a
    # ▲/▼ after its name and its points; and a page can hold two payloads,
    # each with its own row ids.)
    card = "m-1 flex flex-col space-y-1 print:break-inside-avoid-page"

    def payload(name, points_row):
        rows = {
            "0": _el("main", [
                _el("div", [
                    _el("div", [
                        _el("span", name, "keep-all text-xl"),
                        _el("span", "\u25b2", "self-end pl-2 text-sm"),
                    ], "flex justify-between bg-red-500 font-bold text-white"),
                    _section("YOUR UNIT COSTS", [("1 model", "$La")]),
                    _section("WARGEAR OPTIONS", [("per Ferrumite cannon", "$Lb")]),
                ], card, key=name),
            ]),
            "a": points_row,
            "b": _el("span", "\u25bc (-5) 10 pts"),
        }
        return "".join(f"{k}:{json.dumps(v)}\n" for k, v in rows.items())

    pushes = [
        payload("TECH-PRIEST ENGINSEER", _el("span", "\u25b2 (+10) 65 pts")),
        payload("ONAGER DUNECRAWLER", _el("span", "160 pts")),
    ]
    page = "<html>" + "".join(
        f"<script>self.__next_f.push({json.dumps([1, p])})</script>" for p in pushes
    ) + "</html>"
    parsed = munitorum.parse_faction("adeptus-mechanicus", page)

    assert parsed.unparsed == []
    units = {u.name: u for u in parsed.units}
    assert units["TECH-PRIEST ENGINSEER"].costs == [UnitCost(1, 1, 65)]
    assert units["TECH-PRIEST ENGINSEER"].change == "\u25b2"
    # (Its own payload's row "a", not the first's.)
    assert units["ONAGER DUNECRAWLER"].costs == [UnitCost(1, 1, 160)]
    assert units["ONAGER DUNECRAWLER"].wargear == [WargearCost("Ferrumite cannon", 10)]


def test_requisition_threshold_from_heading():
    assert munitorum.from_copy("YOUR UNIT COSTS") == 1
    assert munitorum.from_copy("YOUR 1ST TO 2ND UNITS COST") == 1
    assert munitorum.from_copy("YOUR 3RD + UNIT COSTS") == 3
    assert munitorum.from_copy("YOUR 4TH + UNIT COSTS") == 4


def test_faction_slugs_from_the_index():
    index = '<a href="/en/orks">x</a><a href="/en/necrons"></a><a href="/en/orks"></a><a href="/de/x">'
    assert munitorum.faction_slugs(index) == ["orks", "necrons"]


# --- pricing ---------------------------------------------------------------------


def _cost(from_copy, models, points, composition=None):
    return UnitPointCost(from_copy=from_copy, models=models, points=points, composition=composition)


def test_unit_cost_by_size_and_requisition_threshold():
    costs = [_cost(1, 5, 95), _cost(1, 10, 190), _cost(3, 5, 105), _cost(3, 10, 200)]
    five, seven = ["Marine"] * 5, ["Marine"] * 7
    assert pricing.unit_cost(costs, 1, five) == 95
    # Between two sizes: the larger one's.
    assert pricing.unit_cost(costs, 2, seven) == 190
    assert pricing.unit_cost(costs, 3, five) == 105
    assert pricing.unit_cost(costs, 5, seven) == 200
    assert pricing.unit_cost([], 1, five) is None


def test_unit_cost_by_named_composition():
    costs = [
        _cost(1, 3, 85, [[3, "Wolf Guard Headtakers"]]),
        _cost(1, 6, 115, [[3, "Wolf Guard Headtakers"], [3, "Hunting Wolves"]]),
        _cost(1, 6, 170, [[6, "Wolf Guard Headtakers"]]),
    ]
    with_wolves = ["Wolf Guard Headtaker"] * 3 + ["Hunting Wolf"] * 3
    assert pricing.unit_cost(costs, 1, with_wolves) == 115
    assert pricing.unit_cost(costs, 1, ["Wolf Guard Headtaker"] * 6) == 170
    assert pricing.unit_cost(costs, 1, ["Wolf Guard Headtaker"] * 4) == 170


def test_wargear_cost_per_item():
    wargear = [UnitWargearCost(name="Despoiler gatling cannon", points=25)]
    items = ["Knight Despoiler", "Despoiler gatling cannon", "Despoiler gatling cannon", "Meltagun"]
    assert pricing.wargear_cost(wargear, items) == 50


def test_a_weapons_profiles_are_priced_once_per_model():
    from types import SimpleNamespace as NS

    costs = [_cost(1, 5, 200)]
    wargear = [UnitWargearCost(name="Cyclone Missile Launcher", points=10)]
    cyclone = [NS(name="Cyclone Missile Launcher - Frag"), NS(name="Cyclone Missile Launcher - Krak")]
    models = [NS(name="Terminator", is_leader=False, is_support=False)] * 5
    unit_models = [NS(weapons=cyclone if i < 1 else [], wargear=[]) for i in range(5)]
    assert pricing.price(costs, wargear, 1, unit_models, models) == 210


# --- importing and the API ----------------------------------------------------------


def _manual(*units: UnitEntry, title="TEST FACTION", slug="test-faction") -> FactionPage:
    return FactionPage(slug=slug, title=title, version="v1.6", units=list(units))


def test_matching_own_page_then_other_pages_then_near():
    own = _manual(UnitEntry("SICARIAN RUSTSTALKERS", [UnitCost(1, 5, 75)]))
    other = _manual(
        UnitEntry("DEATHWATCH TERMINATOR SQUAD", [UnitCost(1, 5, 200)]),
        title="DEATHWATCH", slug="deathwatch",
    )
    ours = [
        ("Test Faction", "Sicarial Ruststalkers"),
        ("Test Faction", "Deathwatch Terminator Squad"),
        ("Test Faction", "Exorcist"),
    ]
    found, report = unit_points.match_entries([own, other], ours)
    assert found[ours[0]].how.startswith("near")
    assert found[ours[1]].page.slug == "deathwatch"
    assert report.unmatched == [("Test Faction", "Exorcist")]


def test_a_chapters_version_is_priced_from_its_chapters_page():
    # Our "Impulsor (Black Templars)" is the Black Templars page's IMPULSOR,
    # not the Space Marines page's.
    own = _manual(UnitEntry("IMPULSOR", [UnitCost(1, 1, 95)]), title="SPACE MARINES",
                  slug="space-marines")
    templars = _manual(UnitEntry("IMPULSOR", [UnitCost(1, 1, 100)]), title="BLACK TEMPLARS",
                       slug="black-templars")
    ours = [("Space Marines", "Impulsor"), ("Space Marines", "Impulsor (Black Templars)")]
    found, report = unit_points.match_entries([own, templars], ours)
    assert found[ours[0]].page.slug == "space-marines"
    assert found[ours[1]].page.slug == "black-templars"
    assert found[ours[1]].entry.costs[0].points == 100
    assert report.unmatched == []


async def _setup(client: AsyncClient, faction_id: int) -> tuple[int, int, int, int]:
    model = {
        "faction_id": faction_id, "save": 3, "toughness": 4, "oc": 2,
        "movement": 6, "wounds": 2, "leadership": 7,
    }
    model_id = (await client.post("/models", json={**model, "name": "Marine"})).json()["id"]
    weapon_id = (
        await client.post("/weapons", json={
            "name": "Meltagun", "model_id": model_id, "damage": "1", "range": 12,
            "strength": 9, "ap": -4, "attacks": "1", "skill": 3,
        })
    ).json()["id"]
    unit_id = (
        await client.post("/faction-units", json={"name": "Tactical Squad", "faction_id": faction_id})
    ).json()["id"]
    detachment_id = (
        await client.post("/detachments", json={"name": "D", "faction_id": faction_id, "dp": 2})
    ).json()["id"]
    list_id = (
        await client.post("/lists", json={
            "name": "L", "points_limit": 2000, "faction_id": faction_id,
            "detachment_ids": [detachment_id],
        })
    ).json()["id"]
    return model_id, weapon_id, unit_id, list_id


async def test_units_are_priced_from_imported_costs(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    model_id, weapon_id, faction_unit_id, list_id = await _setup(client, faction_id)
    entry = UnitEntry(
        "TACTICAL SQUAD",
        [UnitCost(1, 5, 80), UnitCost(1, 10, 160), UnitCost(2, 5, 90), UnitCost(2, 10, 180)],
        [WargearCost("Meltagun", 5)],
    )
    report = await unit_points.import_pages(session, [_manual(entry)])
    assert report.updated == [("Test Faction", "Tactical Squad", "exact")]
    source = await session.get(PointsSource, faction_unit_id)
    assert source.page == "test-faction" and source.version == "v1.6"

    def payload(n, melta=0, **extra):
        models = [{"model_id": model_id, "weapon_ids": [weapon_id] if i < melta else []} for i in range(n)]
        return {"faction_unit_id": faction_unit_id, "list_id": list_id, "unit_models": models, **extra}

    # (Given points are ignored for a datasheet with costs.)
    first = await client.post("/units", json=payload(5, melta=1, points=1))
    assert first.status_code == 201, first.text
    assert first.json()["points"] == 85
    second = (await client.post("/units", json=payload(7))).json()
    assert second["points"] == 180  # the 2nd+ tier, 10-model size

    # Deleting the first makes the second the first copy.
    assert (await client.delete(f"/units/{first.json()['id']}")).status_code == 204
    units = {u["id"]: u for u in (await client.get("/units")).json()}
    assert units[second["id"]]["points"] == 160

    # Importing again replaces the costs, not adds to them.
    await unit_points.import_pages(session, [_manual(entry)])
    rows = (
        await session.execute(
            select(UnitPointCost).where(UnitPointCost.faction_unit_id == faction_unit_id)
        )
    ).scalars().all()
    assert len(rows) == 4


async def test_datasheet_without_costs_keeps_its_points(client: AsyncClient, faction_id: int):
    _, _, faction_unit_id, list_id = await _setup(client, faction_id)
    body = {"faction_unit_id": faction_unit_id, "list_id": list_id, "unit_models": []}
    # (Not given: 0 - and kept as it is when the unit's edited.)
    first = await client.post("/units", json=body)
    assert first.status_code == 201 and first.json()["points"] == 0
    response = await client.post("/units", json={**body, "points": 120})
    assert response.status_code == 201
    assert response.json()["points"] == 120
    edited = await client.put(f"/units/{response.json()['id']}", json=body)
    assert edited.json()["points"] == 120


async def test_attached_leaders_are_priced_from_their_own_datasheets(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    marine_id, _, faction_unit_id, list_id = await _setup(client, faction_id)
    leader = {
        "name": "Captain", "faction_id": faction_id, "save": 3, "toughness": 4, "oc": 1,
        "movement": 6, "wounds": 5, "leadership": 6, "is_leader": True,
    }
    captain_id = (await client.post("/models", json=leader)).json()["id"]
    await client.post("/faction-units", json={"name": "Captain", "faction_id": faction_id})
    squad = UnitEntry("TACTICAL SQUAD", [UnitCost(1, 5, 80), UnitCost(1, 10, 160)])
    await unit_points.import_pages(session, [_manual(squad)])

    body = {
        "faction_unit_id": faction_unit_id, "list_id": list_id,
        "unit_models": [{"model_id": marine_id}] * 5 + [{"model_id": captain_id}],
    }
    # The Captain's datasheet has no costs yet: the unit can't be priced.
    assert (await client.post("/units", json=body)).json()["points"] == 0

    captain = UnitEntry("CAPTAIN", [UnitCost(1, 1, 75)])
    await unit_points.import_pages(session, [_manual(squad, captain)])
    response = await client.post("/units", json=body)
    assert response.status_code == 201, response.text
    # 5 Marines (not 6: the 10-model size) and the Captain.
    assert response.json()["points"] == 80 + 75



async def test_import_reports_priced_wargear_no_model_has(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    model_id, weapon_id, faction_unit_id, list_id = await _setup(client, faction_id)
    entry = UnitEntry(
        "TACTICAL SQUAD", [UnitCost(1, 5, 80)],
        [WargearCost("Meltaguns", 5), WargearCost("Melta-gun (twin)", 10)],
    )
    report = await unit_points.import_pages(session, [_manual(entry)])
    unfound = [u for u in report.unfound_wargear if u[1] == "Tactical Squad"]
    assert unfound == [("Test Faction", "Tactical Squad", "Melta-gun (twin)", "Meltagun")]
    assert any("Melta-gun (twin)" in line for line in report.lines())


async def test_price_preview_prices_the_unit_as_saving_would(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    model_id, weapon_id, faction_unit_id, list_id = await _setup(client, faction_id)
    entry = UnitEntry("TACTICAL SQUAD", [UnitCost(1, 5, 80), UnitCost(1, 10, 160)],
                      [WargearCost("Meltagun", 5)])
    await unit_points.import_pages(session, [_manual(entry)])

    def payload(n, melta=0):
        models = [{"model_id": model_id, "weapon_ids": [weapon_id] if i < melta else []} for i in range(n)]
        return {"faction_unit_id": faction_unit_id, "list_id": list_id, "unit_models": models}

    async def price(body):
        response = await client.post("/units/price", json=body)
        assert response.status_code == 200, response.text
        return response.json()["points"]

    assert await price(payload(0)) == 0
    assert await price(payload(5, melta=2)) == 90
    assert await price(payload(6)) == 160
    # (Nothing saved.)
    assert (await client.get("/units")).json() == []


# --- allied costs ("EVERY MODEL HAS THE IMPERIUM KEYWORD") ----------------------


def test_parses_a_pages_allied_costs_from_their_own_section():
    # The Imperial Agents page: every unit under UNITS, then again under
    # EVERY MODEL HAS THE IMPERIUM KEYWORD at its cost allied into another
    # army - and stray copies of the cards, outside either heading, with
    # either cost (ignored).
    card = "flex flex-col space-y-1 m-1 print:break-inside-avoid-page"

    def draxus(points):
        return _el("div", [
            _el("div", "INQUISITOR DRAXUS", "bg-slate-500 text-xl"),
            _section("YOUR UNIT COSTS", [("1 model", _el("span", f"{points} pts"))]),
        ], card, key="draxus")

    rows = {
        "0": _el("main", [
            _el("h1", "IMPERIAL AGENTS"),
            _el("h3", "UNITS"),
            _el("div", [draxus(75)]),
            _el("h3", ["EVERY MODEL HAS THE ", _el("span", "IMPERIUM"), " KEYWORD"]),
            _el("div", [draxus(110)]),
        ]),
        "1": draxus(110),
    }
    page = munitorum.parse_faction("imperial-agents", _page(rows))
    (unit,) = page.units
    assert unit.costs == [UnitCost(1, 1, 75)]
    assert unit.ally_costs == [UnitCost(1, 1, 110)] and unit.ally_keyword == "IMPERIUM"


async def test_an_allied_unit_is_priced_at_its_allied_costs(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    from types import SimpleNamespace

    from app.models import Faction, UnitAllyPointCost

    model_id, weapon_id, faction_unit_id, list_id = await _setup(client, faction_id)
    entry = UnitEntry("TACTICAL SQUAD", [UnitCost(1, 5, 80)],
                      ally_costs=[UnitCost(1, 5, 100)], ally_keyword="IMPERIUM")
    await unit_points.import_pages(session, [_manual(entry)])
    allied = (
        await session.execute(
            select(UnitAllyPointCost).where(UnitAllyPointCost.faction_unit_id == faction_unit_id)
        )
    ).scalars().all()
    assert [(a.points, a.keyword) for a in allied] == [(100, "IMPERIUM")]

    other = Faction(name="Host Faction")
    session.add(other)
    await session.commit()
    models = [SimpleNamespace(name="Marine", is_leader=False, is_support=False)] * 5
    unit_models = [SimpleNamespace(weapons=[], wargear=[])] * 5

    async def price(list_faction_id):
        return await pricing.price_unit(
            session, faction_unit_id, 1, unit_models, models, list_faction_id
        )

    assert await price(faction_id) == 80  # its own faction's list
    assert await price(None) == 80  # not in a list
    assert await price(other.id) == 100  # allied into another

    # A unit whose cost is the same either way has no allied costs.
    same = UnitEntry("TACTICAL SQUAD", [UnitCost(1, 5, 80)],
                     ally_costs=[UnitCost(1, 5, 80)], ally_keyword="IMPERIUM")
    await unit_points.import_pages(session, [_manual(same)])
    assert await price(other.id) == 80


async def test_a_unit_under_another_factions_heading_for_it_is_priced_from_there_allied(
    client: AsyncClient, session: AsyncSession, faction_id: int
):
    # Death Guard's page lists the Plague Legions daemons it can include under
    # "PLAGUE LEGIONS", at its own prices: those are the unit's allied costs.
    from app.models import UnitAllyPointCost

    _, _, faction_unit_id, _ = await _setup(client, faction_id)
    own = _manual(UnitEntry("TACTICAL SQUAD", [UnitCost(1, 5, 80)], section="UNITS"))
    host = _manual(
        UnitEntry("TACTICAL SQUAD", [UnitCost(1, 5, 70)], section="PLAGUE LEGIONS"),
        UnitEntry("OTHER", [UnitCost(1, 1, 10)], section="UNITS"),
        title="HOST", slug="host",
    )
    found, _ = unit_points.match_entries([own, host], [("Test Faction", "Tactical Squad")])
    assert found[("Test Faction", "Tactical Squad")].ally.costs == [UnitCost(1, 5, 70)]

    await unit_points.import_pages(session, [own, host])
    allied = (
        await session.execute(
            select(UnitAllyPointCost).where(UnitAllyPointCost.faction_unit_id == faction_unit_id)
        )
    ).scalars().all()
    assert [(a.points, a.keyword) for a in allied] == [(70, "PLAGUE LEGIONS")]
    costs = (
        await session.execute(
            select(UnitPointCost).where(UnitPointCost.faction_unit_id == faction_unit_id)
        )
    ).scalars().all()
    assert [c.points for c in costs] == [80]

    # (Its own page's other headings aren't another faction's.)
    plain = _manual(UnitEntry("TACTICAL SQUAD", [UnitCost(1, 5, 70)], section="UNITS"),
                    title="ELSEWHERE", slug="elsewhere")
    found, _ = unit_points.match_entries([own, plain], [("Test Faction", "Tactical Squad")])
    assert found[("Test Faction", "Tactical Squad")].ally is None
