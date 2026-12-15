import functools
import random
import statistics

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_session
from app.engine import context, loader
from app.engine.catalog import Catalog
from app.combat_rules import Rule, RuleOption
from app.combat_rules.conditions import WITHIN_12_OF_TARGET
from app.combat_rules.positions import ALWAYS_ASKED, POSITION_CONDITIONS, POSITIONS
from app.seeds.factions.adeptus_mechanicus import fire_support
from app.seeds.factions.adeptus_mechanicus.conditions import FIRE_SUPPORT_TARGET
from app.models import (
    ArmyList,
    DatasheetAbility,
    DetachmentRule,
    DetachmentRuleDatasheetAbility,
    DetachmentRuleWeaponAbility,
    Enhancement,
    EnhancementDatasheetAbility,
    EnhancementWeapon,
    EnhancementWeaponAbility,
    FactionAbility,
    Model,
    Stratagem,
    Unit,
    UnitModel,
    Wargear,
    WargearAbility,
    Weapon,
    WeaponAbility,
)
from app.schemas import (
    CombatIn,
    CombatOut,
    PositionOut,
    SimulationIn,
    SimulationOut,
    StatOut,
    StratagemOut,
    WeaponCombatResultOut,
)
from app.seeds import datasheet_abilities as datasheet_ability_seeds
from app.seeds import factions as faction_seeds
from app.seeds import stratagems as stratagem_seeds
from app.routers.stratagems import _to_out as stratagem_to_out
from app.services import combat as combat_service
from app.services import dice
from app.services import weapon_profiles
from app.services import stratagem_availability
from app.services.list_building import detachment_rules as detachment_rule_service
from app.services.list_building import enhancements as enhancement_rules

router = APIRouter(prefix="/combat", tags=["combat"])


async def _load_unit(session: AsyncSession, unit_id: int) -> Unit | None:
    # From the game's catalog, while a game's played (see
    # app/engine/context.py); otherwise (the calculator) from the database,
    # with the leader and support units attached to it, as one unit - as a
    # game plays it (a copy: see app/engine/loader.py merge).
    if context.current() is not None:
        return context.catalog().get("Unit", unit_id)
    # (An attached leader or support unit is its bodyguard's unit: the two
    # are one unit - Core Rules 19.04.)
    bodyguard = (
        await session.execute(select(Unit.attached_to_id).where(Unit.id == unit_id))
    ).scalar_one_or_none()
    if bodyguard is not None:
        unit_id = bodyguard
    weapons_loader = selectinload(Unit.unit_models).selectinload(UnitModel.weapons)
    wargear_loader = selectinload(Unit.unit_models).selectinload(UnitModel.wargear)
    model_loader = selectinload(Unit.unit_models).selectinload(UnitModel.model)
    list_units_loader = selectinload(Unit.army_list).selectinload(ArmyList.units)
    # Enhancements (on models) and upgrades (on the unit), with the abilities
    # they grant and those abilities' conditions/effects.
    enhancement_loaders = [
        loader
        for enhancements in (
            selectinload(Unit.unit_models).selectinload(UnitModel.enhancement),
            selectinload(Unit.upgrade),
        )
        for loader in (
            enhancements.selectinload(Enhancement.weapon_ability_grants)
            .selectinload(EnhancementWeaponAbility.weapon_ability)
            .selectinload(WeaponAbility.conditions),
            enhancements.selectinload(Enhancement.weapon_ability_grants)
            .selectinload(EnhancementWeaponAbility.weapon_ability)
            .selectinload(WeaponAbility.effects),
            enhancements.selectinload(Enhancement.datasheet_ability_grants)
            .selectinload(EnhancementDatasheetAbility.datasheet_ability)
            .selectinload(DatasheetAbility.conditions),
            enhancements.selectinload(Enhancement.datasheet_ability_grants)
            .selectinload(EnhancementDatasheetAbility.datasheet_ability)
            .selectinload(DatasheetAbility.effects),
            enhancements.selectinload(Enhancement.weapons)
            .selectinload(EnhancementWeapon.abilities)
            .selectinload(WeaponAbility.conditions),
            enhancements.selectinload(Enhancement.weapons)
            .selectinload(EnhancementWeapon.abilities)
            .selectinload(WeaponAbility.effects),
        )
    ]
    result = await session.execute(
        select(Unit)
        .options(
            weapons_loader,
            weapons_loader.selectinload(Weapon.abilities).selectinload(
                WeaponAbility.conditions
            ),
            weapons_loader.selectinload(Weapon.abilities).selectinload(WeaponAbility.effects),
            wargear_loader,
            wargear_loader.selectinload(Wargear.abilities).selectinload(
                WargearAbility.conditions
            ),
            wargear_loader.selectinload(Wargear.abilities).selectinload(
                WargearAbility.effects
            ),
            model_loader,
            model_loader.selectinload(Model.keywords),
            model_loader.selectinload(Model.abilities).selectinload(
                DatasheetAbility.conditions
            ),
            model_loader.selectinload(Model.abilities).selectinload(DatasheetAbility.effects),
            model_loader.selectinload(Model.faction_abilities).selectinload(
                FactionAbility.faction
            ),
            selectinload(Unit.faction_unit),
            selectinload(Unit.army_list).selectinload(ArmyList.detachments),
            # The rest of the army list, for army-wide rule options (e.g. a
            # Canticle from Belisarius Cawl elsewhere in the list).
            list_units_loader.selectinload(Unit.faction_unit),
            list_units_loader.selectinload(Unit.unit_models)
            .selectinload(UnitModel.model)
            .selectinload(Model.abilities),
            # ...and their models' keywords, to tell whether a model carrying
            # an enhancement there is leading its unit.
            list_units_loader.selectinload(Unit.unit_models)
            .selectinload(UnitModel.model)
            .selectinload(Model.keywords),
            *enhancement_loaders,
        )
        .where(or_(Unit.id == unit_id, Unit.attached_to_id == unit_id))
        .order_by(Unit.id)
    )
    units = result.scalars().all()
    unit = next((u for u in units if u.id == unit_id), None)
    if unit is None:
        return None
    catalog = Catalog()
    mirrors = [catalog.add(u) for u in units]
    target = next(m for m in mirrors if m.id == unit_id)
    loader.mark_own(target)
    army_list = target.__dict__.get("army_list")
    attached = [m for m in mirrors if m is not target]
    for mirror in attached:
        loader.merge(target, mirror, army_list)
    if army_list is not None and attached:
        army_list.__dict__["units"] = [
            u for u in army_list.units if not any(u is m for m in attached)
        ]
    return target


def _option_owner(option_name: str):
    # The ability an option belongs to - a faction ability's (faction name,
    # ability name), or a datasheet ability's name - or None if unknown.
    return faction_seeds.OPTION_OWNERS.get(
        option_name
    ) or datasheet_ability_seeds.OPTION_OWNERS.get(option_name)


@functools.cache
def _stacking_owners() -> frozenset:
    # The abilities more than one of whose options can be active at once:
    # those whose options an ability makes active in addition to any others
    # (Codex Adept's always, Author of the Codex's selected one).
    owners = {
        _option_owner(option)
        for options in datasheet_ability_seeds.ALWAYS_ACTIVE_OPTIONS.values()
        for option in options
    }
    owners |= {
        tuple(choice.faction_options)
        for choice in datasheet_ability_seeds.COMMAND_CHOICES.values()
        if choice.faction_options
    }
    return frozenset(owners - {None})


def _validate_rule_options(option_names: list[str], field: str) -> None:
    unknown = [name for name in option_names if _option_owner(name) is None]
    if unknown:
        raise HTTPException(
            status_code=400, detail=f"unknown {field}: {', '.join(unknown)}"
        )
    # Only one option per ability can be active at a time (e.g. not both the
    # Protector and Conqueror Imperatives) - unless another ability makes its
    # options active as well (e.g. Codex Adept: every Combat Doctrine).
    owners = [
        owner
        for owner in map(_option_owner, set(option_names))
        if owner not in _stacking_owners()
    ]
    if len(owners) != len(set(owners)):
        raise HTTPException(
            status_code=400,
            detail=f"{field} has more than one option for the same ability",
        )


def _datasheet_ability_names(unit: Unit) -> set[str]:
    # The unit's models' datasheet abilities, and any its enhancements or
    # upgrade grant it.
    return {
        ability.name for unit_model in unit.unit_models for ability in unit_model.model.abilities
    } | {ability.name for ability in enhancement_rules.granted_datasheet_abilities(unit)}


def _active_options(
    unit: Unit, option_names: list[str], detachment_rules: list[DetachmentRule] = ()
) -> tuple[set[str], list[Rule], set[str]]:
    # The selected options this unit actually gains, as (option names, their
    # rules, keywords they grant). Options for abilities it doesn't have
    # access to are ignored:
    # - a faction ability's options, if any of the unit's models has it;
    # - a datasheet ability's options, if any of the unit's models has it, or
    #   its enhancements or detachment rules grant it (e.g. Malefic Surge);
    # - a datasheet ability's army-wide options, if a model with it is in
    #   another unit of the same faction in this unit's army list - and, for
    #   an ability whose option is chosen for one friendly unit with some
    #   keywords (e.g. Rod of the War Forge: a SKITARII or THULIA GHULD unit
    #   within 6"), only if this unit has one of them: picking the option
    #   means this unit is the one chosen.
    active: set[str] = set()
    rules: list[Rule] = []
    keywords: set[str] = set()

    held_faction_abilities = {
        (faction_ability.faction.name, faction_ability.name)
        for unit_model in unit.unit_models
        for faction_ability in unit_model.model.faction_abilities
    }
    for faction_name, ability_name in held_faction_abilities:
        for option_name, option_rules in faction_seeds.rule_options(
            faction_name, ability_name
        ).items():
            if option_name in option_names:
                active.add(option_name)
                rules.extend(option_rules)

    def take(ability_names: set[str], army_wide_only: bool) -> None:
        for ability_name in ability_names:
            for option_name, option in datasheet_ability_seeds.OPTIONS.get(
                ability_name, {}
            ).items():
                if option_name not in option_names or option_name in active:
                    continue
                if army_wide_only and not option.army_wide:
                    continue
                if army_wide_only and not _can_be_chosen(unit, ability_name):
                    continue
                active.add(option_name)
                rules.extend(option.rules)
                if not army_wide_only:
                    keywords.update(option.keywords)

    take(
        _datasheet_ability_names(unit)
        | {
            ability.name
            for ability in detachment_rule_service.granted_datasheet_abilities(
                list(detachment_rules), unit
            )
        },
        army_wide_only=False,
    )
    if unit.army_list is not None:
        for other in unit.army_list.units:
            if other.id == unit.id:
                continue
            if other.faction_unit.faction_id != unit.faction_unit.faction_id:
                continue
            take(_datasheet_ability_names(other), army_wide_only=True)

    # Options that active ones make active too (e.g. The Fires of Mars: both
    # Doctrina Imperatives), applied as if they'd been picked.
    granted = [
        name
        for option_name in active
        for name in _datasheet_option(option_name).grants_options
        if name not in option_names
    ]
    if granted:
        return _active_options(unit, option_names + granted, detachment_rules)
    return active, rules, keywords


def _can_be_chosen(unit: Unit, ability_name: str) -> bool:
    # Whether the unit could be the one an ability's option is chosen for
    # (its CommandChoice's target keywords - none: any unit).
    config = datasheet_ability_seeds.COMMAND_CHOICES.get(ability_name)
    if config is None or not config.target_keywords:
        return True
    keywords = {
        name
        for unit_model in unit.unit_models
        for name in enhancement_rules.model_keywords(unit, unit_model)
    }
    return bool(keywords & set(config.target_keywords))


def _datasheet_option(option_name: str) -> RuleOption:
    # A datasheet ability's option by name (an empty one for a faction
    # ability's option, which grants no other options).
    ability = datasheet_ability_seeds.OPTION_OWNERS.get(option_name)
    if ability is None:
        return RuleOption()
    return datasheet_ability_seeds.OPTIONS[ability][option_name]


def _datasheet_rules(unit: Unit, detachment_rules: list[DetachmentRule]) -> list[Rule]:
    # Code-defined rules for the datasheet abilities any of the unit's models
    # has, or its detachment rules grant it (see app/seeds/datasheet_abilities.py
    # RULES), once per ability.
    names = _datasheet_ability_names(unit) | {
        ability.name
        for ability in detachment_rule_service.granted_datasheet_abilities(detachment_rules, unit)
    }
    return [
        rule for name in names for rule in datasheet_ability_seeds.RULES.get(name, [])
    ] + _army_rules(unit)


def _army_rules(unit: Unit) -> list[Rule]:
    # Rules the other units of the same faction in the unit's army list give it
    # through their datasheet abilities (see ARMY_RULES in
    # app/seeds/datasheet_abilities.py - e.g. Prophet of Destruction), once per
    # ability.
    if unit.army_list is None:
        return []
    names = {
        ability.name
        for other in unit.army_list.units
        if other.id != unit.id
        and other.faction_unit.faction_id == unit.faction_unit.faction_id
        for unit_model in other.unit_models
        for ability in unit_model.model.abilities
    }
    return [rule for name in names for rule in datasheet_ability_seeds.ARMY_RULES.get(name, [])]


async def _detachment_rules(session: AsyncSession, unit: Unit) -> list[DetachmentRule]:
    # The rules of the detachments the unit's army list has taken, with the
    # abilities they grant and those abilities' conditions/effects.
    if unit.army_list is None:
        return []
    detachment_ids = [d.id for d in unit.army_list.detachments]
    if context.current() is not None:
        return sorted(
            (
                r
                for r in context.catalog().all("DetachmentRule")
                if r.detachment_id in detachment_ids
            ),
            key=lambda r: r.id,
        )
    weapon = selectinload(DetachmentRule.weapon_ability_grants).selectinload(
        DetachmentRuleWeaponAbility.weapon_ability
    )
    datasheet = selectinload(DetachmentRule.datasheet_ability_grants).selectinload(
        DetachmentRuleDatasheetAbility.datasheet_ability
    )
    result = await session.execute(
        select(DetachmentRule)
        .options(
            weapon.selectinload(WeaponAbility.conditions),
            weapon.selectinload(WeaponAbility.effects),
            datasheet.selectinload(DatasheetAbility.conditions),
            datasheet.selectinload(DatasheetAbility.effects),
        )
        .where(DetachmentRule.detachment_id.in_(detachment_ids))
        .order_by(DetachmentRule.id)
    )
    return list(result.scalars().all())


async def _load_stratagems(session: AsyncSession, ids: list[int] | None = None) -> list[Stratagem]:
    if context.current() is not None:
        return sorted(
            (s for s in context.catalog().all("Stratagem") if ids is None or s.id in ids),
            key=lambda s: s.id,
        )
    query = select(Stratagem).options(
        selectinload(Stratagem.detachments),
        selectinload(Stratagem.conditions),
        selectinload(Stratagem.effects),
        selectinload(Stratagem.keywords),
        selectinload(Stratagem.timings),
        selectinload(Stratagem.game_action_link),
    )
    if ids is not None:
        query = query.where(Stratagem.id.in_(ids))
    return list((await session.execute(query.order_by(Stratagem.id))).scalars().all())


async def _usable_stratagems(
    session: AsyncSession,
    ids: list[int],
    unit: Unit,
    side: stratagem_availability.Side,
    phase: str,
) -> list[Stratagem]:
    # The requested stratagems for one side, each checked as usable on that
    # side's unit in this phase.
    if not ids:
        return []
    stratagems = await _load_stratagems(session, ids)
    if len(stratagems) != len(set(ids)):
        raise HTTPException(status_code=400, detail=f"one or more {side} stratagems not found")
    for stratagem in stratagems:
        reason = stratagem_availability.unavailable_reason(stratagem, unit, side, phase)
        if reason is not None:
            raise HTTPException(status_code=400, detail=f"stratagem '{stratagem.name}' {reason}")
    return stratagems


@router.get("/stratagems", response_model=list[StratagemOut])
async def available_stratagems(
    unit_id: int,
    side: stratagem_availability.Side,
    in_engagement_range: bool = False,
    session: AsyncSession = Depends(get_session),
):
    # The stratagems usable on a unit as the attacker or the defender, in the
    # shooting phase (ranged) or the fight phase (in engagement range).
    unit = await _load_unit(session, unit_id)
    if unit is None:
        raise HTTPException(status_code=400, detail="invalid unit_id")
    phase = stratagem_availability.calculator_phase(in_engagement_range)
    return [
        stratagem_to_out(stratagem)
        for stratagem in await _load_stratagems(session)
        if stratagem_availability.unavailable_reason(stratagem, unit, side, phase) is None
    ]


def _stratagem_rules(stratagems: list[Stratagem], side: str) -> list[Rule]:
    # The code-defined rules of the stratagems used on one side's unit (e.g. a
    # Necrons stratagem's "if a CHARACTER is leading your unit" tier) that
    # apply to that side.
    return [
        rule
        for stratagem in stratagems
        for rule in stratagem_seeds.rules(stratagem.name)
        if rule.side == side
    ]


def _granted_options(stratagems: list[Stratagem]) -> list[str]:
    # The rule options the stratagems used on one side's unit make active.
    return [option for s in stratagems for option in stratagem_seeds.granted_options(s.name)]


def _possible_rules(unit: Unit, detachment_rules: list[DetachmentRule]) -> list[Rule]:
    # Every code-defined rule the unit could have in play: its datasheet
    # abilities' rules (including those its enhancements and detachment rules
    # grant), and all the options of its faction and datasheet abilities
    # (whichever is picked) - plus those datasheet abilities' own conditions,
    # as attacker rules.
    all_options = list(faction_seeds.OPTION_OWNERS) + [
        name for options in datasheet_ability_seeds.OPTIONS.values() for name in options
    ]
    _, option_rules, _ = _active_options(unit, all_options, detachment_rules)
    abilities = (
        [ability for unit_model in unit.unit_models for ability in unit_model.model.abilities]
        + enhancement_rules.granted_datasheet_abilities(unit)
        + detachment_rule_service.granted_datasheet_abilities(detachment_rules, unit)
    )
    ability_rules = [
        Rule(conditions=tuple(c.keyword for c in ability.conditions), effects=())
        for ability in abilities
    ]
    return option_rules + _datasheet_rules(unit, detachment_rules) + ability_rules


@router.get("/granted-abilities", response_model=list[int])
async def granted_abilities(unit_id: int, session: AsyncSession = Depends(get_session)):
    # The ids of the datasheet abilities a unit gains from its enhancements and
    # the detachment rules of its army list (beyond its models' own) - so the
    # calculator can offer their options (e.g. Malefic Surge's).
    unit = await _load_unit(session, unit_id)
    if unit is None:
        raise HTTPException(status_code=400, detail="invalid unit_id")
    abilities = enhancement_rules.granted_datasheet_abilities(
        unit
    ) + detachment_rule_service.granted_datasheet_abilities(
        await _detachment_rules(session, unit), unit
    )
    return sorted({ability.id for ability in abilities})


@router.get("/positions", response_model=list[PositionOut])
async def relevant_positions(
    unit_id: int,
    side: stratagem_availability.Side,
    session: AsyncSession = Depends(get_session),
):
    # The positions worth asking about for a unit as the attacker or the
    # defender: those read by a rule it could have in play on that side (e.g.
    # Doctrina Imperatives or Breaching Command: within 6" of a friendly
    # ADEPTUS MECHANICUS BATTLELINE unit).
    unit = await _load_unit(session, unit_id)
    if unit is None:
        raise HTTPException(status_code=400, detail="invalid unit_id")
    conditions = {
        condition
        for rule in _possible_rules(unit, await _detachment_rules(session, unit))
        if rule.side == side
        for condition in rule.conditions
    }
    # (Plunging Fire, for a TOWERING attacker.)
    towering = side == "attacker" and any(
        k.name == "TOWERING" for m in unit.unit_models for k in m.model.keywords
    )
    # (Fire Support: another of its list's units' ability - a transport with
    # it that could carry this unit.)
    supported = side == "attacker" and await _fire_support_transport(session, unit)
    return [
        PositionOut(id=position, label=label)
        for position, label in POSITIONS.items()
        if side in ALWAYS_ASKED.get(position, set())
        or POSITION_CONDITIONS[position][side] & conditions
        or (towering and position == WITHIN_12_OF_TARGET)
        or (supported and position == FIRE_SUPPORT_TARGET)
    ]


async def _fire_support_transport(session: AsyncSession, unit: Unit) -> bool:
    # Whether the unit's army list has a transport with Fire Support that
    # could carry it.
    if unit.list_id is None:
        return False
    model = selectinload(Unit.unit_models).selectinload(UnitModel.model)
    others = (
        await session.execute(
            select(Unit)
            .options(model.selectinload(Model.abilities), model.selectinload(Model.keywords))
            .where(Unit.list_id == unit.list_id, Unit.id != unit.id)
        )
    ).scalars()
    return any(
        fire_support.has_it(other) and fire_support.could_carry(other, unit) for other in others
    )


async def _deck_weapon_rows(
    session: AsyncSession, firing_deck: list[tuple[int, int, int]]
) -> dict[int, Weapon]:
    return {
        w.id: w
        for w in (
            await session.execute(
                select(Weapon)
                .options(
                    selectinload(Weapon.abilities).selectinload(WeaponAbility.conditions),
                    selectinload(Weapon.abilities).selectinload(WeaponAbility.effects),
                )
                .where(Weapon.id.in_({w for _, _, w in firing_deck}))
            )
        ).scalars()
    }


async def _deck_weapons(
    session: AsyncSession, firing_deck: list[tuple[int, int, int]]
) -> tuple[dict[int, list], set]:
    # The Firing Deck weapons, shaped like weapons for the combat engine, on
    # the transport's model that fires them ({unit model id: [weapon]}), and
    # their ids.
    if not firing_deck:
        return {}, set()
    if context.current() is not None:
        catalog = context.catalog()
        weapons = {w: catalog.get("Weapon", w) for _, _, w in firing_deck}
    else:
        weapons = await _deck_weapon_rows(session, firing_deck)
    extra: dict[int, list] = {}
    ids = set()
    for carrier_id, embarked_id, weapon_id in firing_deck:
        weapon = weapons[weapon_id]
        deck_id = ("deck", embarked_id, weapon_id)
        extra.setdefault(carrier_id, []).append(
            enhancement_rules.GrantedWeapon(
                id=deck_id,
                name=weapon.name,
                weapon_type=weapon.weapon_type,
                range=weapon.range,
                attacks=weapon.attacks,
                skill=weapon.skill,
                strength=weapon.strength,
                ap=weapon.ap,
                damage=weapon.damage,
                abilities=list(weapon.abilities),
            )
        )
        ids.add(deck_id)
    return extra, ids


@router.post("", response_model=CombatOut)
async def run_combat(payload: CombatIn, session: AsyncSession = Depends(get_session)):
    # (The calculator's dice are its own, not the game's - see
    # app/services/dice.py.)
    with dice.using(random.Random()):
        return await calculate(session, payload)


@router.post("/simulate", response_model=SimulationOut)
async def simulate(payload: SimulationIn, session: AsyncSession = Depends(get_session)):
    # A Monte Carlo simulation: the attack resolved `runs` times, fresh dice
    # each time - each measure's average and standard deviation, and what
    # the defender's points removed come to per attacking point.
    with dice.using(random.Random()):
        return await _simulate(session, payload)


async def _simulate(session: AsyncSession, payload: SimulationIn) -> SimulationOut:
    resolve, _, _ = await _prepared(session, payload)
    attacker = await _load_unit(session, payload.attacking_unit_id)
    defender = await _load_unit(session, payload.defending_unit_id)
    starting = {m.id: m.wounds for m in defender.unit_models}
    total_wounds = sum(starting.values())
    hits, wounds, damage, destroyed, removed = [], [], [], [], []
    # (Nothing changes the models' keywords between runs.)
    with enhancement_rules.cached_keywords():
        results = [resolve() for _ in range(payload.runs)]
    for result in results:
        lost = total_wounds - sum(
            result.defender_wounds_remaining.get(i, w) for i, w in starting.items()
        )
        hits.append(result.hits)
        wounds.append(result.wounds)
        damage.append(lost)
        destroyed.append(result.models_destroyed)
        removed.append(defender.points * lost / total_wounds if total_wounds else 0)

    def stat(values: list[float]) -> StatOut:
        return StatOut(mean=statistics.fmean(values), sd=statistics.pstdev(values))

    points_removed = stat(removed)
    return SimulationOut(
        runs=payload.runs,
        hits=stat(hits),
        wounds=stat(wounds),
        damage=stat(damage),
        models_destroyed=stat(destroyed),
        attacker_points=attacker.points,
        defender_points=defender.points,
        defender_wounds=total_wounds,
        points_removed=points_removed,
        efficiency=points_removed.mean / attacker.points if attacker.points else None,
    )


async def _prepared(
    session: AsyncSession,
    payload: CombatIn,
    firing: dict[int, dict] | None = None,
    defender_wounds: dict[int, int] | None = None,
    attacker_wounds: dict[int, int] | None = None,
    firing_deck: list[tuple[int, int, int]] | None = None,
    attacker_extra_rules: list[Rule] | None = None,
    defender_extra_rules: list[Rule] | None = None,
    defender_model_rules: dict[int, list[Rule]] | None = None,
    attack_limits: dict | None = None,
    hazards_rolled: set | None = None,
    precision_models: set | None = None,
    attacker_miracle=None,
    defender_miracle=None,
    weapon_bonuses=None,
    decisions=None,
    game_stratagems: tuple[list[Stratagem], list[Stratagem]] | None = None,
    wound_sink=None,
) -> tuple:
    # Everything an attack needs to be resolved, once: a function that
    # resolves it (rolling its dice afresh each time), and whether the target
    # was visible and in range. (See calculate.)
    # Resolves an attack (see app/services/combat.py). `firing` is which
    # weapons each attacking model can fire and at half range or not, when
    # that's known from the battlefield (see app/services/in_game/shooting.py); the
    # wounds are each model's left in a game (see app/services/in_game/casualties.py).
    # `firing_deck`: weapons of models embarked in the attacking transport it
    # fires as if it had them (Firing Deck), as (its model's unit model id,
    # the embarked unit model's id, weapon id) - all of them fired.
    attacker = await _load_unit(session, payload.attacking_unit_id)
    if attacker is None:
        raise HTTPException(status_code=400, detail="invalid attacking_unit_id")

    defender = await _load_unit(session, payload.defending_unit_id)
    if defender is None:
        raise HTTPException(status_code=400, detail="invalid defending_unit_id")

    attacker_weapon_ids = {
        weapon.id for unit_model in attacker.unit_models for weapon in unit_model.weapons
    }
    if not set(payload.selected_weapon_ids) <= attacker_weapon_ids:
        raise HTTPException(
            status_code=400,
            detail="one or more selected_weapon_ids are not equipped by the attacking unit",
        )
    # Only one profile of a weapon with several (e.g. standard or supercharge).
    conflict = weapon_profiles.unit_conflict(attacker, set(payload.selected_weapon_ids))
    if conflict is not None:
        raise HTTPException(status_code=400, detail=conflict)
    attacker_enhancement_weapon_ids = {
        weapon.id
        for unit_model in attacker.unit_models
        if unit_model.enhancement is not None
        for weapon in unit_model.enhancement.weapons
    }
    if not set(payload.selected_enhancement_weapon_ids) <= attacker_enhancement_weapon_ids:
        raise HTTPException(
            status_code=400,
            detail="one or more selected_enhancement_weapon_ids aren't the attacking unit's",
        )

    phase = stratagem_availability.calculator_phase(payload.in_engagement_range)
    if game_stratagems is not None:
        # (In a game: those in effect on each unit - see
        # app/services/in_game/stratagem_effects.py.)
        stratagems, defender_stratagems = (list(g) for g in game_stratagems)
    else:
        stratagems = await _usable_stratagems(
            session, payload.stratagem_ids, attacker, "attacker", phase
        )
        defender_stratagems = await _usable_stratagems(
            session, payload.defender_stratagem_ids, defender, "defender", phase
        )

    _validate_rule_options(payload.attacker_rule_options, "attacker_rule_options")
    _validate_rule_options(payload.defender_rule_options, "defender_rule_options")
    for field in ("attacker_positions", "defender_positions"):
        unknown = sorted(set(getattr(payload, field)) - set(POSITIONS))
        if unknown:
            raise HTTPException(status_code=400, detail=f"unknown {field}: {', '.join(unknown)}")

    attacker_detachment_rules = await _detachment_rules(session, attacker)
    defender_detachment_rules = await _detachment_rules(session, defender)

    # Options picked under Faction Rules, plus any a stratagem used on that
    # side makes active (e.g. Transcendent Cogitation: both Imperatives).
    attacker_options, attacker_option_rules, attacker_extra_keywords = _active_options(
        attacker,
        payload.attacker_rule_options + _granted_options(stratagems),
        attacker_detachment_rules,
    )
    defender_options, defender_option_rules, defender_extra_keywords = _active_options(
        defender,
        payload.defender_rule_options + _granted_options(defender_stratagems),
        defender_detachment_rules,
    )

    extra_weapons, deck_ids = await _deck_weapons(session, firing_deck or [])

    visible = True if payload.game_id is None else payload.defender_visible
    in_range = True if payload.game_id is None else payload.defender_in_range

    resolve = functools.partial(
        combat_service.resolve_combat,
        attacker=attacker,
        defender=defender,
        selected_weapon_ids=set(payload.selected_weapon_ids)
        | {("enhancement", i) for i in payload.selected_enhancement_weapon_ids}
        | deck_ids,
        extra_weapons=extra_weapons,
        defender_model_rules=defender_model_rules,
        in_engagement_range=payload.in_engagement_range,
        visible=visible,
        in_range=in_range,
        in_cover=payload.in_cover,
        half_range=payload.half_range,
        moved_less_than_3=payload.moved_less_than_3,
        advanced=payload.advanced,
        stratagems=stratagems,
        defender_stratagems=defender_stratagems,
        apply_precision=payload.apply_precision,
        attacker_rules=attacker_option_rules
        + _datasheet_rules(attacker, attacker_detachment_rules)
        + _stratagem_rules(stratagems, "attacker")
        # (Rules only a game knows apply - e.g. Fire Support's re-roll; in the
        # calculator, it's ticked under Positioning.)
        + list(attacker_extra_rules or [])
        + ([fire_support.CALCULATOR_RULE] if payload.game_id is None else []),
        defender_rules=defender_option_rules
        + _datasheet_rules(defender, defender_detachment_rules)
        + _stratagem_rules(defender_stratagems, "defender")
        # (Rules only a game knows apply - e.g. Hagiomnifex's.)
        + list(defender_extra_rules or []),
        attacker_options=attacker_options,
        attacker_extra_keywords=attacker_extra_keywords,
        defender_extra_keywords=defender_extra_keywords,
        attacker_detachment_rules=attacker_detachment_rules,
        defender_detachment_rules=defender_detachment_rules,
        ability_rules=datasheet_ability_seeds.RULES,
        attacker_positions=set(payload.attacker_positions),
        defender_positions=set(payload.defender_positions),
        charged=payload.charged,
        defender_battle_shocked=payload.defender_battle_shocked,
        attacker_damaged=payload.attacker_damaged,
        firing=firing,
        defender_wounds=defender_wounds,
        attacker_wounds=attacker_wounds,
        snap_shots=payload.snap_shots,
        allocation_order=list(payload.allocation_order),
        indirect=payload.indirect,
        indirect_spotted=payload.indirect_spotted,
        attack_limits=attack_limits,
        hazards_rolled=hazards_rolled,
        precision_models=precision_models,
        attacker_miracle=attacker_miracle,
        defender_miracle=defender_miracle,
        weapon_bonuses=weapon_bonuses,
        decisions=decisions,
        wound_sink=wound_sink,
    )
    return resolve, visible, in_range


async def calculate(
    session: AsyncSession,
    payload: CombatIn,
    firing: dict[int, dict] | None = None,
    defender_wounds: dict[int, int] | None = None,
    attacker_wounds: dict[int, int] | None = None,
    firing_deck: list[tuple[int, int, int]] | None = None,
    attacker_extra_rules: list[Rule] | None = None,
    defender_extra_rules: list[Rule] | None = None,
    defender_model_rules: dict[int, list[Rule]] | None = None,
    attack_limits: dict | None = None,
    hazards_rolled: set | None = None,
    precision_models: set | None = None,
    attacker_miracle=None,
    defender_miracle=None,
    weapon_bonuses=None,
    decisions=None,
    game_stratagems: tuple[list[Stratagem], list[Stratagem]] | None = None,
    wound_sink=None,
) -> CombatOut:
    # Resolves an attack (see app/services/combat.py). See _prepared for
    # what the arguments are.
    resolve, visible, in_range = await _prepared(
        session,
        payload,
        firing=firing,
        defender_wounds=defender_wounds,
        attacker_wounds=attacker_wounds,
        firing_deck=firing_deck,
        attacker_extra_rules=attacker_extra_rules,
        defender_extra_rules=defender_extra_rules,
        defender_model_rules=defender_model_rules,
        attack_limits=attack_limits,
        hazards_rolled=hazards_rolled,
        precision_models=precision_models,
        attacker_miracle=attacker_miracle,
        defender_miracle=defender_miracle,
        weapon_bonuses=weapon_bonuses,
        decisions=decisions,
        game_stratagems=game_stratagems,
        wound_sink=wound_sink,
    )
    result = resolve()
    return CombatOut(
        wounds=result.wounds,
        visible=visible,
        in_range=in_range,
        in_engagement_range=payload.in_engagement_range,
        in_cover=payload.in_cover,
        half_range=payload.half_range,
        moved_less_than_3=payload.moved_less_than_3,
        advanced=payload.advanced,
        attack_rolls=result.attack_rolls,
        attack_rerolls=result.attack_rerolls,
        wound_rolls=result.wound_rolls,
        wound_rerolls=result.wound_rerolls,
        save_rolls=result.save_rolls,
        fnp_rolls=result.fnp_rolls,
        total_damage=result.total_damage,
        models_destroyed=result.models_destroyed,
        hits=result.hits,
        indirect_hits=result.indirect_hits,
        defending_models_remaining=result.defending_models_remaining,
        hazardous_rolls=result.hazardous_rolls,
        hazardous_wounds=result.hazardous_wounds,
        hazardous_models_destroyed=result.hazardous_models_destroyed,
        deadly_demise_rolls=result.deadly_demise_rolls,
        deadly_demise_explosions=result.deadly_demise_explosions,
        acts_of_faith=result.acts_of_faith,
        choices=result.choices,
        weapon_results=[
            WeaponCombatResultOut(
                name=wr.name,
                hits=wr.hits,
                damage=wr.damage,
                attack_rolls=wr.attack_rolls,
                attack_rerolls=wr.attack_rerolls,
                wound_rolls=wr.wound_rolls,
                wound_rerolls=wr.wound_rerolls,
                save_rolls=wr.save_rolls,
                fnp_rolls=wr.fnp_rolls,
                damage_rolls=wr.damage_rolls,
                total_damage=wr.total_damage,
                models_destroyed=wr.models_destroyed,
                hazardous_rolls=wr.hazardous_rolls,
                hazardous_wounds=wr.hazardous_wounds,
            )
            for wr in result.weapon_results
        ],
        defender_wounds_remaining=result.defender_wounds_remaining,
        attacker_damage=result.attacker_damage,
    )
