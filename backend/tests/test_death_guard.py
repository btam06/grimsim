import pytest
from httpx import AsyncClient

from app.seeds.factions.death_guard.info import ALLY_RULES
from app.seeds.factions.death_guard import contagion
from app.seeds.factions.death_guard.abilities import NURGLES_GIFT
from tests.test_combat import _attack, _create_faction_unit, _create_model, _create_weapon

# Death Guard's Nurgle's Gift: an Afflicted enemy unit is -1 Toughness and has
# the chosen Plague's effect.


async def _armies(client: AsyncClient, **target):
    # A Death Guard unit (with Nurgle's Gift) and an enemy unit, each with a
    # 1-attack gun and a 1-attack melee weapon.
    death_guard = (await client.post("/factions", json={"name": "Death Guard"})).json()["id"]
    enemy = (await client.post("/factions", json={"name": "Enemies"})).json()["id"]
    gift = (
        await client.post(
            "/faction-abilities", json={"name": NURGLES_GIFT, "faction_id": death_guard}
        )
    ).json()["id"]

    async def unit(faction_id, name, **model):
        model_id = await _create_model(client, faction_id, name=name, **model)
        gun = await _create_weapon(client, model_id, name=f"{name} Gun", weapon_type="ranged")
        blade = await _create_weapon(
            client, model_id, name=f"{name} Blade", weapon_type="melee", range=0
        )
        faction_unit = await _create_faction_unit(client, faction_id, name)
        response = await client.post(
            "/units",
            json={
                "faction_unit_id": faction_unit,
                "points": 100,
                "unit_models": [{"model_id": model_id, "weapon_ids": [gun, blade]}],
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"], gun, blade

    marines = await unit(death_guard, "Plague Marines", faction_ability_ids=[gift])
    targets = await unit(enemy, "Targets", wounds=20, **target)
    return marines, targets


def _roll(monkeypatch, *rolls):
    found = iter(rolls)
    monkeypatch.setattr("app.services.dice.randint", lambda a, b: next(found, 1))


@pytest.mark.parametrize("afflicted,damage", [(True, 1), (False, 0)])
async def test_an_afflicted_target_is_minus_one_toughness(
    client: AsyncClient, monkeypatch, afflicted, damage
):
    # S4 against T5: a wound roll of 4 fails, unless it's T4.
    (marines, gun, _), (targets, _, _) = await _armies(client, toughness=5, save=7)
    _roll(monkeypatch, 6, 4, 1)  # hit, wound, save
    body = await _attack(
        client,
        marines,
        targets,
        gun,
        attacker_rule_options=["Scabrous Soulrot"],
        attacker_positions=["target_afflicted"] if afflicted else [],
    )
    assert body["total_damage"] == damage


@pytest.mark.parametrize("plague,damage", [("Rattlejoint Ague", 1), ("Scabrous Soulrot", 0)])
async def test_rattlejoint_ague_worsens_an_afflicted_targets_save(
    client: AsyncClient, monkeypatch, plague, damage
):
    # Sv3+: a save roll of 3 passes, unless it's worsened to 4+.
    (marines, gun, _), (targets, _, _) = await _armies(client, toughness=1, save=3)
    _roll(monkeypatch, 6, 6, 3)
    body = await _attack(
        client,
        marines,
        targets,
        gun,
        attacker_rule_options=[plague],
        attacker_positions=["target_afflicted"],
    )
    assert body["total_damage"] == damage


@pytest.mark.parametrize("afflicted,damage", [(True, 0), (False, 1)])
async def test_skullsquirm_blight_is_minus_one_to_hit_for_an_afflicted_attackers_melee(
    client: AsyncClient, monkeypatch, afflicted, damage
):
    # WS3+: a hit roll of 3 hits, unless it's -1.
    (marines, _, _), (targets, _, blade) = await _armies(client, toughness=4)
    _roll(monkeypatch, 3, 6, 1)
    body = await _attack(
        client,
        targets,
        marines,
        blade,
        in_engagement_range=True,
        defender_rule_options=["Skullsquirm Blight"],
        defender_positions=["attacker_afflicted"] if afflicted else [],
    )
    assert body["total_damage"] == damage


def test_contagion_range_grows_each_battle_round():
    assert [contagion.contagion_range(r) for r in (1, 2, 3, 5)] == [3.0, 6.0, 9.0, 9.0]


def test_plague_legions_join_tallyband_summoners_but_never_as_warlord():
    [rule] = [
        r
        for r in ALLY_RULES
        if r.host_faction == "Death Guard" and "PLAGUE LEGIONS" in r.model_keywords
    ]
    assert rule.ally_faction == "Chaos Daemons"
    assert rule.detachment == "Tallyband Summoners"
    assert rule.warlord is False
    assert rule.points_limits[2000] == 1000


@pytest.mark.parametrize("wound_roll,damage", [(4, 0), (5, 1)])
async def test_afflicted_is_minus_one_toughness_only_once(
    client: AsyncClient, monkeypatch, wound_roll, damage
):
    # S4 against T6 - T5 Afflicted: a 5+ wounds, a 4 doesn't (it would at T4).
    (marines, gun, _), (targets, _, _) = await _armies(client, toughness=6, save=7)
    _roll(monkeypatch, 6, wound_roll, 1)
    body = await _attack(
        client, marines, targets, gun,
        attacker_rule_options=["Scabrous Soulrot"], attacker_positions=["target_afflicted"],
    )
    assert body["total_damage"] == damage
