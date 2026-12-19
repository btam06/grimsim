import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.combat_rules import Rule
from app.combat_rules.conditions import (
    ALWAYS,
    ATTACKER_DAMAGED,
    RANGED_ATTACK,
)
from app.combat_rules.effects import (
    BENEFIT_OF_COVER,
    DEADLY_DEMISE,
    MINUS_ONE_TO_HIT,
    REROLL_FAILED_HITS,
)
from app.models import Condition, DatasheetAbility, Effect
from app.seeds import data_files

# Core datasheet abilities, shared by every faction (each faction's own are in
# app/seeds/factions/<faction>/datasheet_abilities.py, in the same shape).
# (name, description, [condition keywords], [effect keywords])
CORE_ENTRIES = [
    (
        "Lone Operative",
        "This unit can only be selected as the target of a ranged attack if the attacking model "
        "is within 12\".",
        [],
        [],
    ),
    (
        # (A longer range - e.g. Stealth-Screened Cybercanids, Cohort
        # Acquisitus: "Lone Operative 15\"" - see app/services/in_game/
        # shooting.py lone_operative_range.)
        "Lone Operative 15\"",
        "This unit can only be selected as the target of a ranged attack if the attacking model "
        "is within 15\".",
        [],
        [],
    ),
    (
        "Reroll Failed Hits",
        "This unit may always re-roll failed hit rolls.",
        [ALWAYS],
        [REROLL_FAILED_HITS],
    ),
    (
        "Deadly Demise D3",
        "Each time a model in this unit is destroyed, after the units embarked within it (if "
        "any) have made their emergency disembark moves, roll one D6. On a 6, that model "
        "suffers a deadly demise; each unit within 6\" of that model suffers D3 mortal wounds.",
        [ALWAYS],
        [DEADLY_DEMISE],
    ),
    (
        "Deadly Demise D6",
        "Each time a model in this unit is destroyed, after the units embarked within it (if "
        "any) have made their emergency disembark moves, roll one D6. On a 6, that model "
        "suffers a deadly demise; each unit within 6\" of that model suffers D6 mortal wounds.",
        [ALWAYS],
        [DEADLY_DEMISE],
    ),
    (
        "Deadly Demise D6+2",
        "Each time a model in this unit is destroyed, after the units embarked within it (if "
        "any) have made their emergency disembark moves, roll one D6. On a 6, that model "
        "suffers a deadly demise; each unit within 6\" of that model suffers D6+2 mortal "
        "wounds.",
        [ALWAYS],
        [DEADLY_DEMISE],
    ),
    (
        "Deadly Demise 1",
        "Each time a model in this unit is destroyed, after the units embarked within it (if "
        "any) have made their emergency disembark moves, roll one D6. On a 6, that model "
        "suffers a deadly demise; each unit within 6\" of that model suffers 1 mortal wound.",
        [ALWAYS],
        [DEADLY_DEMISE],
    ),
    (
        "Stealth",
        "If every model in a unit has this ability, each time a ranged attack targets that "
        "unit, that unit has the benefit of cover against that attack.",
        [],
        [],
    ),
    (
        "Infiltrators",
        "During deployment, if every model in a unit has this ability, it can be set up "
        "anywhere on the battlefield that is more than 8\" horizontally from your opponent's "
        "deployment zone and all enemy units.",
        [],
        [],
    ),
    (
        "Damaged: 1-4 Wounds Remaining",
        "While this model has 1-4 wounds remaining, each time this model makes an attack, "
        "subtract 1 from the Hit roll.",
        [],
        [],
    ),
    (
        "Damaged: 1-3 Wounds Remaining",
        "While this model has 1-3 wounds remaining, each time this model makes an attack, "
        "subtract 1 from the Hit roll.",
        [],
        [],
    ),
    (
        # The core rule at 6 (Space Marine vehicles' "Damaged 6"); the plain
        # "Damaged: 1-6 Wounds Remaining" is the Triumph of Saint Katherine's,
        # which halves Attacks instead.
        "Damaged: 1-6 Wounds Remaining (-1 to Hit)",
        "While this model has 1-6 wounds remaining, each time this model makes an attack, "
        "subtract 1 from the Hit roll.",
        [],
        [],
    ),
    (
        "Damaged: 1-5 Wounds Remaining",
        "While this model has 1-5 wounds remaining, subtract 3 from this model's Objective "
        "Control characteristic and each time this model makes an attack, subtract 1 from the "
        "Hit roll.",
        [],
        [],
    ),
    (
        # 11th-edition datasheets' 1-5 profile: -1 to hit only (the plain
        # "Damaged: 1-5 Wounds Remaining" also takes 3 off its OC) - e.g. the
        # Chaos Land Raider.
        "Damaged: 1-5 Wounds Remaining (-1 to Hit)",
        "While this model has 1-5 wounds remaining, each time this model makes an attack, "
        "subtract 1 from the Hit roll.",
        [],
        [],
    ),
    (
        # As above, at 7 - e.g. Rotigus, the Great Unclean One.
        "Damaged: 1-7 Wounds Remaining (-1 to Hit)",
        "While this model has 1-7 wounds remaining, each time this model makes an attack, "
        "subtract 1 from the Hit roll.",
        [],
        [],
    ),
    (
        "Damaged: 1-7 Wounds Remaining",
        "While this model has 1-7 wounds remaining, subtract 4 from this model's Objective "
        "Control characteristic and each time this model makes an attack, subtract 1 from the "
        "Hit roll.",
        [],
        [],
    ),
    (
        "Damaged: 1-8 Wounds Remaining",
        "While this model has 1-8 wounds remaining, subtract 4 from this model's Objective "
        "Control characteristic and each time this model makes an attack, subtract 1 from the "
        "Hit roll.",
        [],
        [],
    ),
    (
        "Damaged: 1-9 Wounds Remaining",
        "While this model has 1-9 wounds remaining, subtract 5 from this model's Objective "
        "Control characteristic and each time this model makes an attack, subtract 1 from the "
        "Hit roll.",
        [],
        [],
    ),
    (
        "Deadly Demise 2D6",
        "Each time a model in this unit is destroyed, after the units embarked within it (if "
        "any) have made their emergency disembark moves, roll one D6. On a 6, that model "
        "suffers a deadly demise; each unit within 6\" of that model suffers 2D6 mortal "
        "wounds.",
        [ALWAYS],
        [DEADLY_DEMISE],
    ),
    (
        "Deadly Demise D6+3",
        "Each time a model in this unit is destroyed, after the units embarked within it (if "
        "any) have made their emergency disembark moves, roll one D6. On a 6, that model "
        "suffers a deadly demise; each unit within 6\" of that model suffers D6+3 mortal "
        "wounds.",
        [ALWAYS],
        [DEADLY_DEMISE],
    ),
    (
        "Scouts 8\"",
        "In the Resolve Pre-battle Abilities step, if every model in a unit has this ability: "
        "if it's in strategic reserves, you can set it up anywhere wholly within your "
        "deployment zone; if it's wholly within your deployment zone, it can make a scout move "
        "of up to 8\", ending more than 8\" horizontally from all enemy units; if it's "
        "embarked within a DEDICATED TRANSPORT wholly within your deployment zone, and every "
        "model embarked within it has Scouts, that DEDICATED TRANSPORT can make a scout move.",
        [],
        [],
    ),
    (
        "Hover",
        "Each time this unit takes to the skies (21.03), do not subtract 2\" from the maximum "
        "distance.",
        [],
        [],
    ),
    (
        "Super-heavy Walker",
        "Each time a unit with this ability makes a normal, advance or fall-back move: models "
        "in that unit can move through models (including MONSTER/VEHICLE models, but excluding "
        "TITANIC models) and can move horizontally through sections of terrain features that "
        "are 4\" or less in height; before moving that unit, you can select for all models in "
        "that unit to have the MOBILE keyword until that move ends. If you do, when that move "
        "ends, roll one D6: on a 1, that unit is battle-shocked.",
        [],
        [],
    ),
    (
        "Damaged: 1-10 Wounds Remaining",
        "While this model has 1-10 wounds remaining, subtract 5 from this model's Objective "
        "Control characteristic and each time this model makes an attack, subtract 1 from the "
        "Hit roll.",
        [],
        [],
    ),
    (
        "Firing Deck 2",
        "In your Shooting phase, each time this TRANSPORT is selected to shoot, if one or more "
        "units are embarked within it: select up to 2 models embarked within it (excluding "
        "models whose units have already been selected to shoot this phase); for each, select "
        "one of its ranged weapons (excluding [ONE SHOT] weapons). Until this TRANSPORT has "
        "resolved all of its attacks, it has those weapons in addition to its others. Until "
        "the end of the turn, units embarked within it are not eligible to shoot.",
        [],
        [],
    ),
    (
        "Firing Deck 7",
        "In your Shooting phase, each time this TRANSPORT is selected to shoot, if one or more "
        "units are embarked within it: select up to 7 models embarked within it (excluding "
        "models whose units have already been selected to shoot this phase); for each, select "
        "one of its ranged weapons (excluding [ONE SHOT] weapons). Until this TRANSPORT has "
        "resolved all of its attacks, it has those weapons in addition to its others. Until "
        "the end of the turn, units embarked within it are not eligible to shoot.",
        [],
        [],
    ),
    (
        "Scouts 9\"",
        "In the Resolve Pre-battle Abilities step, if every model in a unit has this ability: "
        "if it's in strategic reserves, you can set it up anywhere wholly within your "
        "deployment zone; if it's wholly within your deployment zone, it can make a scout move "
        "of up to 9\", ending more than 8\" horizontally from all enemy units; if it's "
        "embarked within a DEDICATED TRANSPORT wholly within your deployment zone, and every "
        "model embarked within it has Scouts, that DEDICATED TRANSPORT can make a scout move.",
        [],
        [],
    ),
    (
        "Scouts 6\"",
        "In the Resolve Pre-battle Abilities step, if every model in a unit has this ability: "
        "if it's in strategic reserves, you can set it up anywhere wholly within your "
        "deployment zone; if it's wholly within your deployment zone, it can make a scout move "
        "of up to 6\", ending more than 8\" horizontally from all enemy units; if it's "
        "embarked within a DEDICATED TRANSPORT wholly within your deployment zone, and every "
        "model embarked within it has Scouts, that DEDICATED TRANSPORT can make a scout move.",
        [],
        [],
    ),
    (
        "Fights First",
        "While every model in a unit has this ability, that unit is a Fights First unit (see "
        "the Resolve Fights First Combats step of the Fight phase).",
        [],
        [],
    ),
    (
        "Deep Strike",
        "Each time this unit makes an ingress move, if every model in this unit has this "
        "ability, it can be set up anywhere on the battlefield that is more than 8\" "
        "horizontally from all enemy units, even if that is within your opponent's deployment "
        "zone.",
        [],
        [],
    ),
]

# How the calculator handles core abilities where that isn't obvious from
# their conditions/effects (or RULES/OPTIONS descriptions): {ability name:
# note}. Shown with the ability.
CORE_CALCULATOR_NOTES = {
    "Deadly Demise D3": "Only whether it explodes is resolved, not the D3 mortal wounds.",
    "Deadly Demise 1": "Only whether it explodes is resolved, not the mortal wound.",
    "Deadly Demise D6": "Only whether it explodes is resolved, not the D6 mortal wounds.",
    "Deadly Demise D6+2": "Only whether it explodes is resolved, not the D6+2 mortal wounds.",
    "Infiltrators": "Descriptive only: a deployment rule.",
    "Deep Strike": "Descriptive only: a deployment rule.",
    "Fights First": "Descriptive only here: in a game, it decides the fight order.",
    'Scouts 6"': (
        "Descriptive only in the calculator; in a game, a Normal move of up to 6\" before the "
        "first turn (see app/services/in_game/scouts.py)."
    ),
    "Firing Deck 2": (
        "Descriptive only in the calculator; in a game, the transport can fire the ranged "
        "weapons of up to 2 embarked models (see app/services/in_game/shooting.py)."
    ),
    "Firing Deck 7": (
        "Descriptive only in the calculator; in a game, the transport can fire the ranged "
        "weapons of up to 7 embarked models (see app/services/in_game/shooting.py)."
    ),
    "Lone Operative": (
        "Descriptive only in the calculator; in a game, models more than 12\" away can't shoot "
        "it."
    ),
    "Lone Operative 15\"": (
        "Descriptive only in the calculator; in a game, models more than 15\" away can't shoot "
        "it."
    ),
}

# Code-defined rules for core abilities, by name - for rules the
# conditions/effects stored on the row can't express, chiefly defensive ones
# ("each time an attack targets this unit"): a stored ability only ever
# modifies its own unit's attacks, while a Rule with side="defender" modifies
# attacks made against its unit. Applied to a unit if any of its models has the
# ability. Rows listed here are seeded with no conditions/effects of their own.
_DAMAGED_RULE = Rule(
    conditions=(ATTACKER_DAMAGED,),
    effects=(MINUS_ONE_TO_HIT,),
    description=(
        "-1 to hit when \"Attacking model is Damaged\" is ticked under Modifiers (in a game, "
        "when it's on that many wounds; the OC change is outside the calculator)."
    ),
)

# Damaged profiles: {ability name: (the most wounds remaining it applies at,
# what it takes off the model's OC)}. In a game, a model on that few wounds
# is Damaged (see app/services/in_game/casualties.py): -1 to its Hit rolls,
# and less OC.
DAMAGED_PROFILES = {
    "Damaged: 1-3 Wounds Remaining": (3, 0),
    "Damaged: 1-4 Wounds Remaining": (4, 0),
    "Damaged: 1-5 Wounds Remaining": (5, 3),
    "Damaged: 1-5 Wounds Remaining (-1 to Hit)": (5, 0),
    "Damaged: 1-6 Wounds Remaining (-1 to Hit)": (6, 0),
    "Damaged: 1-10 Wounds Remaining": (10, 5),
    "Damaged: 1-7 Wounds Remaining": (7, 4),
    "Damaged: 1-7 Wounds Remaining (-1 to Hit)": (7, 0),
    "Damaged: 1-8 Wounds Remaining": (8, 4),
    "Damaged: 1-9 Wounds Remaining": (9, 5),
    # (Szarekh's: its weapons' Attacks halved too; the Tesseract Vault's: one
    # C'tan Power instead of -1 to hit - see the Necron RULES.)
    "Damaged: 1-6 Wounds Remaining (Szarekh)": (6, 0),
    # (Skarbrand's: +2 Attacks for its melee weapons instead of -1 to hit - see
    # the World Eaters RULES.)
    "Damaged: 1-7 Wounds Remaining (Skarbrand)": (7, 0),
    "Damaged: 1-8 Wounds Remaining (Tesseract Vault)": (8, 4),
    # (The Triumph of Saint Katherine's: its weapons' Attacks halved instead
    # of -1 to hit - see the Adepta Sororitas RULES.)
    "Damaged: 1-6 Wounds Remaining": (6, 0),
}

CORE_RULES = {
    "Damaged: 1-3 Wounds Remaining": [_DAMAGED_RULE],
    "Damaged: 1-4 Wounds Remaining": [_DAMAGED_RULE],
    "Damaged: 1-6 Wounds Remaining (-1 to Hit)": [_DAMAGED_RULE],
    "Damaged: 1-5 Wounds Remaining": [_DAMAGED_RULE],
    "Damaged: 1-5 Wounds Remaining (-1 to Hit)": [_DAMAGED_RULE],
    "Damaged: 1-10 Wounds Remaining": [_DAMAGED_RULE],
    "Damaged: 1-7 Wounds Remaining": [_DAMAGED_RULE],
    "Damaged: 1-7 Wounds Remaining (-1 to Hit)": [_DAMAGED_RULE],
    "Damaged: 1-8 Wounds Remaining": [_DAMAGED_RULE],
    "Damaged: 1-9 Wounds Remaining": [_DAMAGED_RULE],
    "Stealth": [
        Rule(
            conditions=(RANGED_ATTACK,),
            effects=(BENEFIT_OF_COVER,),
            side="defender",
            description=(
                "Ranged attacks against this unit treat it as in cover (doesn't stack with "
                "being in cover)."
            ),
        ),
    ],
}


def calculator_notes(name: str) -> list[str]:
    # How the calculator handles an ability (core or any faction's): its note,
    # and its rules' descriptions.
    combined = _combine()
    note = combined["CALCULATOR_NOTES"].get(name)
    rules = combined["RULES"].get(name, []) + combined["ARMY_RULES"].get(name, [])
    return ([note] if note else []) + [rule.description for rule in rules if rule.description]


async def seed(session: AsyncSession) -> None:
    # Adds the core and every faction's datasheet abilities that aren't there
    # yet, by name.
    for name, description, condition_keywords, effect_keywords in _combine()["ENTRIES"]:
        existing = (
            await session.execute(
                select(DatasheetAbility.id).where(DatasheetAbility.name == name)
            )
        ).scalar_one_or_none()
        if existing is not None:
            continue

        conditions = (
            await session.execute(select(Condition).where(Condition.keyword.in_(condition_keywords)))
        ).scalars().all()
        effects = (
            await session.execute(select(Effect).where(Effect.keyword.in_(effect_keywords)))
        ).scalars().all()
        if len(conditions) != len(condition_keywords) or len(effects) != len(effect_keywords):
            continue  # conditions/effects haven't been seeded yet

        session.add(
            DatasheetAbility(
                name=name,
                description=description,
                conditions=list(conditions),
                effects=list(effects),
            )
        )
    await session.flush()
    # Then the rules-text-only ones in the local data (each faction's
    # datasheet_abilities.json), for abilities the code doesn't model yet.
    for name, description in data_entries():
        existing = (
            await session.execute(
                select(DatasheetAbility.id).where(DatasheetAbility.name == name)
            )
        ).scalar_one_or_none()
        if existing is None:
            session.add(DatasheetAbility(name=name, description=description))
            await session.flush()
    await session.commit()


def data_entries() -> list[tuple[str, str]]:
    # (name, description) of every faction's rules-text-only datasheet
    # abilities, from app/data/factions/<faction>/datasheet_abilities.json
    # (see app/data/README.md) - none for a faction without the file. A name
    # the code already defines keeps the code's.
    entries = []
    folder = data_files.data_dir() / "factions"
    for path in sorted(folder.glob("*/datasheet_abilities.json")) if folder.exists() else ():
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in data.get("abilities", []):
            entries.append((entry["name"], entry.get("description") or ""))
    return entries


# Selectable options for core abilities: {ability name: {option name:
# RuleOption}}. Like faction ability options (e.g. Doctrina Imperatives), the
# active one is chosen per combat. Aura ranges ("within 6\"") aren't modelled:
# an army-wide option reaches every unit of the same faction in the army list.
CORE_OPTIONS: dict = {}


# --- every faction's, together ---
#
# ENTRIES, CALCULATOR_NOTES, RULES and OPTIONS combine the core ones above with
# each faction's (its datasheet_abilities.py, where it has one), and
# OPTION_OWNERS maps each option to its ability. They're built on first use
# rather than at import, since faction files import this one (e.g. for
# CORE_RULES["Stealth"]).

COMBINED = (
    "ENTRIES",
    "CALCULATOR_NOTES",
    "RULES",
    "ARMY_RULES",
    "OPTIONS",
    "OPTION_OWNERS",
    "COMMAND_CHOICES",
    "COMMAND_HEALS",
    "ROUND_START_CP",
    "ALWAYS_ACTIVE_OPTIONS",
    "CONDITIONAL_LONE_OPERATIVE",
    "WARGEAR_WOUNDS",
    "WARGEAR_CHARACTERISTICS",
    "FIGHTS_ON_DEATH",
    "SECURES_OBJECTIVES",
    "PSYKER_LEVELS",
    "PSYCHIC_ABILITIES",
    "SHOCK_DISEMBARK_AFTER",
    "CHARGE_REROLLS",
    "AFTER_CHARGE_BATTLE_SHOCK",
    "ACTION_AFTER",
    "ROLL_BONUSES",
    "SHOOT_SCOOT",
    "STRATAGEM_TARGET_CP",
    "STRATAGEM_COSTS",
    "START_OF_SHOOTING",
    "PHASE_START_ABILITIES",
    "AFTER_SHOOTING_EFFECTS",
    "SURGE_WHEN_SHOT",
    "FORMATION_GRANTS",
    "FIGHT_ABILITIES",
    "STRATAGEM_DISCOUNTS",
    "MOVED_OVER_MORTALS",
    "CHARGE_MORTALS",
    "TURN_END_RESERVES",
    "BATTLE_SHOCK_AURAS",
    "AFTER_SHOOTING_BATTLE_SHOCK",
    "AFTER_SHOOTING_INDIRECT_ONLY",
    "ELIGIBLE_AFTER",
    "CANNOT_BE_WARLORD",
    "DESPERATE_ESCAPE_REROLLS",
    "ADVANCE_REROLLS",
    "REACTIVE_MOVES",
    "RALLIES",
    "REPAIRS",
    "PSYCHIC_ROLLS",
    "TRANSPORT_AS_BODYGUARD",
    "LEADING_OC",
    "FIRST_ROUND_INGRESS",
    "SNAP_SHOTS_ON",
    "UNIT_REQUIRES",
    "ACTION_SHOOTS",
    "REINFORCEMENT_DENIAL",
    "END_OF_PHASE_MORTALS",
    "CHARGE_MODEL_MORTALS",
    "QUARRIES",
    "AURA_RANGE_GROWTH",
    "COMMAND_START_CP",
    "FIGHT_START_BATTLE_SHOCK",
    "LEADING_ONLY",
    "AFTER_SHOOTING_TARGET_KEYWORDS",
    "OC_AURAS",
    "LEADERSHIP_AURAS",
    "LEADERSHIP_CHARACTERISTICS",
    "END_OF_PHASE_EACH_ENEMY",
    "RESERVE_ROUND_BONUS",
    "LEADING_BATTLE_SHOCK_REROLLS",
    "ENEMY_AURAS",
    "FIGHT_START_BATTLE_SHOCK_AURAS",
    "ACTIVATIONS",
    "REACTIVE_SHOTS",
    "COMMAND_END_HEALS",
)
_combined: dict | None = None


def _combine() -> dict:
    global _combined
    if _combined is None:
        from app.seeds.factions import FACTIONS

        sources = [
            {
                "ENTRIES": CORE_ENTRIES,
                "CALCULATOR_NOTES": CORE_CALCULATOR_NOTES,
                "RULES": CORE_RULES,
                "OPTIONS": CORE_OPTIONS,
                "ARMY_RULES": {},
                "COMMAND_CHOICES": {},
                "COMMAND_HEALS": {},
                "ROUND_START_CP": {},
                "ALWAYS_ACTIVE_OPTIONS": {},
                "CONDITIONAL_LONE_OPERATIVE": {},
                "WARGEAR_WOUNDS": {},
                "WARGEAR_CHARACTERISTICS": {},
                "FIGHTS_ON_DEATH": {},
                "SECURES_OBJECTIVES": {},
                "PSYKER_LEVELS": {},
                "PSYCHIC_ABILITIES": {},
                "SHOCK_DISEMBARK_AFTER": {},
                "CHARGE_REROLLS": set(),
                "AFTER_CHARGE_BATTLE_SHOCK": {},
                "ACTION_AFTER": {},
                "ROLL_BONUSES": {},
                "SHOOT_SCOOT": {},
                "STRATAGEM_TARGET_CP": {},
                "STRATAGEM_COSTS": {},
                "START_OF_SHOOTING": {},
                "PHASE_START_ABILITIES": {},
                "AFTER_SHOOTING_EFFECTS": {},
                "SURGE_WHEN_SHOT": {},
                "FORMATION_GRANTS": {},
                "FIGHT_ABILITIES": {},
                "STRATAGEM_DISCOUNTS": {},
                "MOVED_OVER_MORTALS": {},
                "CHARGE_MORTALS": {},
                "TURN_END_RESERVES": {},
                "BATTLE_SHOCK_AURAS": {},
                "AFTER_SHOOTING_BATTLE_SHOCK": {},
                "AFTER_SHOOTING_INDIRECT_ONLY": set(),
                "ELIGIBLE_AFTER": {},
                "CANNOT_BE_WARLORD": set(),
                "DESPERATE_ESCAPE_REROLLS": set(),
                "ADVANCE_REROLLS": set(),
                "REACTIVE_MOVES": {},
                "RALLIES": {},
                "REPAIRS": {},
                "PSYCHIC_ROLLS": {},
                "TRANSPORT_AS_BODYGUARD": set(),
                "LEADING_OC": {},
                "FIRST_ROUND_INGRESS": set(),
                "SNAP_SHOTS_ON": {},
                "UNIT_REQUIRES": {},
                "ACTION_SHOOTS": set(),
                "REINFORCEMENT_DENIAL": {},
                "END_OF_PHASE_MORTALS": {},
                "CHARGE_MODEL_MORTALS": {},
                "QUARRIES": {},
                "COMMAND_END_HEALS": set(),
                "REACTIVE_SHOTS": {},
                "ACTIVATIONS": {},
                "FIGHT_START_BATTLE_SHOCK_AURAS": {},
                "ENEMY_AURAS": {},
                "LEADING_BATTLE_SHOCK_REROLLS": set(),
                "AFTER_SHOOTING_TARGET_KEYWORDS": {},
                "OC_AURAS": {},
                "LEADERSHIP_AURAS": {},
                "LEADERSHIP_CHARACTERISTICS": {},
                "END_OF_PHASE_EACH_ENEMY": {},
                "RESERVE_ROUND_BONUS": {},
                "AURA_RANGE_GROWTH": {},
                "COMMAND_START_CP": {},
                "FIGHT_START_BATTLE_SHOCK": set(),
                "LEADING_ONLY": set(),
            }
        ] + [
            {
                name: getattr(faction.datasheet_abilities, name, default)
                for name, default in (
                    ("ENTRIES", []),
                    ("CALCULATOR_NOTES", {}),
                    ("RULES", {}),
                    ("OPTIONS", {}),
                    ("ARMY_RULES", {}),
                    ("COMMAND_CHOICES", {}),
                    ("COMMAND_HEALS", {}),
                    ("ROUND_START_CP", {}),
                    ("ALWAYS_ACTIVE_OPTIONS", {}),
                    ("CONDITIONAL_LONE_OPERATIVE", {}),
                    ("WARGEAR_WOUNDS", {}),
                    ("WARGEAR_CHARACTERISTICS", {}),
                    ("FIGHTS_ON_DEATH", {}),
                    ("SECURES_OBJECTIVES", {}),
                    ("PSYKER_LEVELS", {}),
                    ("PSYCHIC_ABILITIES", {}),
                    ("SHOCK_DISEMBARK_AFTER", {}),
                    ("CHARGE_REROLLS", set()),
                    ("AFTER_CHARGE_BATTLE_SHOCK", {}),
                    ("ACTION_AFTER", {}),
                    ("ROLL_BONUSES", {}),
                    ("SHOOT_SCOOT", {}),
                    ("STRATAGEM_TARGET_CP", {}),
                    ("STRATAGEM_COSTS", {}),
                    ("START_OF_SHOOTING", {}),
                    ("PHASE_START_ABILITIES", {}),
                    ("AFTER_SHOOTING_EFFECTS", {}),
                    ("SURGE_WHEN_SHOT", {}),
                    ("FORMATION_GRANTS", {}),
                    ("FIGHT_ABILITIES", {}),
                    ("STRATAGEM_DISCOUNTS", {}),
                    ("MOVED_OVER_MORTALS", {}),
                    ("CHARGE_MORTALS", {}),
                    ("TURN_END_RESERVES", {}),
                    ("BATTLE_SHOCK_AURAS", {}),
                    ("AFTER_SHOOTING_BATTLE_SHOCK", {}),
                    ("AFTER_SHOOTING_INDIRECT_ONLY", set()),
                    ("ELIGIBLE_AFTER", {}),
                    ("CANNOT_BE_WARLORD", set()),
                    ("DESPERATE_ESCAPE_REROLLS", set()),
                    ("ADVANCE_REROLLS", set()),
                    ("REACTIVE_MOVES", {}),
                    ("RALLIES", {}),
                    ("REPAIRS", {}),
                    ("PSYCHIC_ROLLS", {}),
                    ("TRANSPORT_AS_BODYGUARD", set()),
                    ("LEADING_OC", {}),
                    ("FIRST_ROUND_INGRESS", set()),
                    ("SNAP_SHOTS_ON", {}),
                    ("UNIT_REQUIRES", {}),
                    ("ACTION_SHOOTS", set()),
                    ("REINFORCEMENT_DENIAL", {}),
                    ("END_OF_PHASE_MORTALS", {}),
                    ("CHARGE_MODEL_MORTALS", {}),
                    ("QUARRIES", {}),
                    ("COMMAND_END_HEALS", set()),
                    ("REACTIVE_SHOTS", {}),
                    ("ACTIVATIONS", {}),
                    ("FIGHT_START_BATTLE_SHOCK_AURAS", {}),
                    ("ENEMY_AURAS", {}),
                    ("LEADING_BATTLE_SHOCK_REROLLS", set()),
                    ("AFTER_SHOOTING_TARGET_KEYWORDS", {}),
                    ("OC_AURAS", {}),
                    ("LEADERSHIP_AURAS", {}),
                    ("LEADERSHIP_CHARACTERISTICS", {}),
                    ("END_OF_PHASE_EACH_ENEMY", {}),
                    ("RESERVE_ROUND_BONUS", {}),
                    ("AURA_RANGE_GROWTH", {}),
                    ("COMMAND_START_CP", {}),
                    ("FIGHT_START_BATTLE_SHOCK", set()),
                    ("LEADING_ONLY", set()),
                )
            }
            for faction in FACTIONS
            if hasattr(faction, "datasheet_abilities")
        ]
        entries = [entry for source in sources for entry in source["ENTRIES"]]
        names = [entry[0] for entry in entries]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            raise ValueError(f"datasheet abilities defined more than once: {duplicates}")
        options = {k: v for source in sources for k, v in source["OPTIONS"].items()}
        _combined = {
            "ENTRIES": entries,
            "CALCULATOR_NOTES": {
                k: v for source in sources for k, v in source["CALCULATOR_NOTES"].items()
            },
            "RULES": {k: v for source in sources for k, v in source["RULES"].items()},
            "OPTIONS": options,
            # Rules an ability gives the *other* units of its faction in the
            # same army list (e.g. Prophet of Destruction), by ability name.
            "ARMY_RULES": {k: v for source in sources for k, v in source["ARMY_RULES"].items()},
            # In a game: abilities whose option is selected in the Command
            # phase, and abilities that heal then (see each faction's file).
            "COMMAND_CHOICES": {
                k: v for source in sources for k, v in source["COMMAND_CHOICES"].items()
            },
            "COMMAND_HEALS": {
                k: v for source in sources for k, v in source["COMMAND_HEALS"].items()
            },
            # Abilities that gain CP at the start of the battle round while a
            # model with one is its player's WARLORD.
            "ROUND_START_CP": {
                k: v for source in sources for k, v in source["ROUND_START_CP"].items()
            },
            # Abilities that make army rule options active for their own unit
            # all the time (e.g. Codex Adept: every Combat Doctrine).
            "ALWAYS_ACTIVE_OPTIONS": {
                k: v for source in sources for k, v in source["ALWAYS_ACTIVE_OPTIONS"].items()
            },
            # Abilities that give their unit Lone Operative while it's within
            # a distance of a friendly unit with some keywords (e.g. Leader of
            # Astartes): {ability name: (distance, keywords)}.
            "CONDITIONAL_LONE_OPERATIVE": {
                k: v
                for source in sources
                for k, v in source["CONDITIONAL_LONE_OPERATIVE"].items()
            },
            # Wargear that adds to its bearer's Wounds characteristic (e.g.
            # Storm Shield: +1), by wargear name.
            "WARGEAR_WOUNDS": {
                k: v for source in sources for k, v in source["WARGEAR_WOUNDS"].items()
            },
            "WARGEAR_CHARACTERISTICS": {
                k: v for source in sources for k, v in source["WARGEAR_CHARACTERISTICS"].items()
            },
            "FIGHTS_ON_DEATH": {
                k: v for source in sources for k, v in source["FIGHTS_ON_DEATH"].items()
            },
            # Abilities that secure the objectives their unit is controlling
            # at the end of one of their player's phases: {name: phase}.
            "SECURES_OBJECTIVES": {
                k: v for source in sources for k, v in source["SECURES_OBJECTIVES"].items()
            },
            # A PSYKER's psyker level, by the ability that gives it, and each
            # psychic ability's psychic level (see app/services/in_game/psychic.py).
            "PSYKER_LEVELS": {
                k: v for source in sources for k, v in source["PSYKER_LEVELS"].items()
            },
            "PSYCHIC_ABILITIES": {
                k: v for source in sources for k, v in source["PSYCHIC_ABILITIES"].items()
            },
            # Transport abilities that let the units embarked in it make a shock
            # disembark move after it made one of these moves this phase (e.g.
            # Rapid Disembarkation: "advance") - see
            # app/services/in_game/embarked.py: {ability name: (move kind, ...)}.
            "SHOCK_DISEMBARK_AFTER": {
                k: v for source in sources for k, v in source["SHOCK_DISEMBARK_AFTER"].items()
            },
            # In a game (see app/services/in_game/charging.py): abilities that
            # let their unit re-roll its charge roll, and those that make each
            # enemy unit engaged with it after its charge move take a
            # Battle-shock test - {name: (modifier, keywords that spare an
            # enemy unit the modifier)}.
            "CHARGE_REROLLS": {n for source in sources for n in source["CHARGE_REROLLS"]},
            "AFTER_CHARGE_BATTLE_SHOCK": {
                k: v
                for source in sources
                for k, v in source["AFTER_CHARGE_BATTLE_SHOCK"].items()
            },
            # Abilities whose moves don't stop their unit starting an action
            # (see app/services/in_game/actions.py): {name: (move, ...)} -
            # "advanced", "fell_back".
            "ACTION_AFTER": {k: v for source in sources for k, v in source["ACTION_AFTER"].items()},
            # Abilities that add to their unit's Advance and charge rolls (see
            # app/services/in_game/movement.py roll_bonus): {name: {"rolls":
            # ("advance", "charge"), "bonus": n, "near": (keywords, inches,
            # bonus instead while within that of a friendly unit with them)}}.
            "ROLL_BONUSES": {k: v for source in sources for k, v in source["ROLL_BONUSES"].items()},
            # Abilities that let their unit move after shooting (see
            # app/services/in_game/shoot_scoot.py) - and how.
            "SHOOT_SCOOT": {k: v for source in sources for k, v in source["SHOOT_SCOOT"].items()},
            # Abilities that gain their player 1CP on a D6 roll of at least
            # this, each time a Stratagem targets their unit (see
            # app/services/in_game/game.py use_stratagem).
            "STRATAGEM_TARGET_CP": {
                k: v for source in sources for k, v in source["STRATAGEM_TARGET_CP"].items()
            },
            # Abilities that change what a Stratagem costs when it targets
            # their unit (see app/services/in_game/game.py stratagem_cost):
            # {ability name: {stratagem name: (CP, whether it can be used on
            # it even if already used this phase)}} - e.g. Shock Charge.
            "STRATAGEM_COSTS": {
                k: v for source in sources for k, v in source["STRATAGEM_COSTS"].items()
            },
            # Abilities used at the start of their player's Shooting phase on
            # an enemy unit (see app/services/in_game/shooting_start.py).
            "START_OF_SHOOTING": {
                k: v for source in sources for k, v in source["START_OF_SHOOTING"].items()
            },
            "PHASE_START_ABILITIES": {
                k: v for source in sources for k, v in source["PHASE_START_ABILITIES"].items()
            },
            "AFTER_SHOOTING_EFFECTS": {
                k: v for source in sources for k, v in source["AFTER_SHOOTING_EFFECTS"].items()
            },
            "SURGE_WHEN_SHOT": {
                k: v for source in sources for k, v in source["SURGE_WHEN_SHOT"].items()
            },
            "FORMATION_GRANTS": {
                k: v for source in sources for k, v in source["FORMATION_GRANTS"].items()
            },
            "FIGHT_ABILITIES": {
                k: v for source in sources for k, v in source["FIGHT_ABILITIES"].items()
            },
            "STRATAGEM_DISCOUNTS": {
                k: v for source in sources for k, v in source["STRATAGEM_DISCOUNTS"].items()
            },
            "MOVED_OVER_MORTALS": {
                k: v for source in sources for k, v in source["MOVED_OVER_MORTALS"].items()
            },
            "CHARGE_MORTALS": {
                k: v for source in sources for k, v in source["CHARGE_MORTALS"].items()
            },
            "TURN_END_RESERVES": {
                k: v for source in sources for k, v in source["TURN_END_RESERVES"].items()
            },
            "BATTLE_SHOCK_AURAS": {
                k: v for source in sources for k, v in source["BATTLE_SHOCK_AURAS"].items()
            },
            "AFTER_SHOOTING_BATTLE_SHOCK": {
                k: v for source in sources for k, v in source["AFTER_SHOOTING_BATTLE_SHOCK"].items()
            },
            "AFTER_SHOOTING_INDIRECT_ONLY": {
                n for source in sources for n in source["AFTER_SHOOTING_INDIRECT_ONLY"]
            },
            "ELIGIBLE_AFTER": {
                k: v for source in sources for k, v in source["ELIGIBLE_AFTER"].items()
            },
            "CANNOT_BE_WARLORD": {n for source in sources for n in source["CANNOT_BE_WARLORD"]},
            "DESPERATE_ESCAPE_REROLLS": {n for source in sources for n in source["DESPERATE_ESCAPE_REROLLS"]},
            "ADVANCE_REROLLS": {n for source in sources for n in source["ADVANCE_REROLLS"]},
            # Abilities that let their unit move in its opponent's Movement
            # phase when an enemy unit ends a move near it (see
            # app/services/in_game/reactive_move.py).
            "REACTIVE_MOVES": {
                k: v for source in sources for k, v in source["REACTIVE_MOVES"].items()
            },
            # Abilities that rally a friendly Battle-shocked unit (see
            # app/services/in_game/rally.py), and that repair a friendly model
            # in their player's Command phase (repair.py).
            "RALLIES": {k: v for source in sources for k, v in source["RALLIES"].items()},
            "REPAIRS": {k: v for source in sources for k, v in source["REPAIRS"].items()},
            # Psychic abilities without a psychic level, and what their
            # psychic roll does (see app/services/in_game/psychic.py).
            "PSYCHIC_ROLLS": {
                k: v for source in sources for k, v in source["PSYCHIC_ROLLS"].items()
            },
            # Abilities that let their model, while it's leading a unit, embark
            # in any TRANSPORT its Bodyguard unit can (see
            # app/services/in_game/embarked.py).
            "TRANSPORT_AS_BODYGUARD": {
                n for source in sources for n in source["TRANSPORT_AS_BODYGUARD"]
            },
            # Abilities that add to the OC of the models in the unit their
            # model's leading (see app/services/in_game/objectives.py):
            # {ability name: n} - e.g. Unflinching Determination: +1.
            "LEADING_OC": {k: v for source in sources for k, v in source["LEADING_OC"].items()},
            # Abilities that let their unit make an ingress move in its first
            # Movement phase (see app/services/in_game/reinforcements.py).
            "FIRST_ROUND_INGRESS": {n for source in sources for n in source["FIRST_ROUND_INGRESS"]},
            # What a unit Firing Overwatch hits on, unmodified (see
            # app/services/combat.py): {ability name: n} - Sentinel Directives: 5.
            "SNAP_SHOTS_ON": {
                k: v for source in sources for k, v in source["SNAP_SHOTS_ON"].items()
            },
            # Abilities that only work while their unit contains a model with a
            # keyword: {ability name: keyword} - Network Override, TECH-PRIEST.
            "UNIT_REQUIRES": {
                k: v for source in sources for k, v in source["UNIT_REQUIRES"].items()
            },
            # Abilities that let their unit shoot in a turn it started an
            # action (see app/services/in_game/actions.py).
            "ACTION_SHOOTS": {n for source in sources for n in source["ACTION_SHOOTS"]},
            # Enemy units set up as Reinforcements can't be within this of the
            # model, horizontally (see reinforcements.py): {ability name: inches}.
            "REINFORCEMENT_DENIAL": {
                k: v for source in sources for k, v in source["REINFORCEMENT_DENIAL"].items()
            },
            # Mortal wounds rolled for at the end of a phase (see
            # app/services/in_game/phase_end.py) - e.g. Bomb Rack.
            "END_OF_PHASE_MORTALS": {
                k: v for source in sources for k, v in source["END_OF_PHASE_MORTALS"].items()
            },
            # A D6 per charging model engaged with an enemy unit, for mortal
            # wounds (see charging.py) - e.g. Line-breakers.
            "CHARGE_MODEL_MORTALS": {
                k: v for source in sources for k, v in source["CHARGE_MODEL_MORTALS"].items()
            },
            # Abilities whose unit selects an enemy unit as its quarry (see
            # app/services/in_game/quarry.py) - e.g. Focused Hunters.
            "QUARRIES": {k: v for source in sources for k, v in source["QUARRIES"].items()},
            # Abilities that grow an aura's range (see app/services/in_game/auras.py).
            "AURA_RANGE_GROWTH": {
                k: v for source in sources for k, v in source["AURA_RANGE_GROWTH"].items()
            },
            # CP gained at the start of their player's Command phase (see battle_round.py).
            "COMMAND_START_CP": {
                k: v for source in sources for k, v in source["COMMAND_START_CP"].items()
            },
            # Enemy units engaged with it take a Battle-shock test at the start of the Fight phase.
            "FIGHT_START_BATTLE_SHOCK": {n for source in sources for n in source["FIGHT_START_BATTLE_SHOCK"]},
            # Abilities that work only while their model is leading a unit.
            "LEADING_ONLY": {n for source in sources for n in source["LEADING_ONLY"]},
            # The keywords the unit an AFTER_SHOOTING_BATTLE_SHOCK ability makes test must have.
            "AFTER_SHOOTING_TARGET_KEYWORDS": {
                k: v for source in sources for k, v in source["AFTER_SHOOTING_TARGET_KEYWORDS"].items()
            },
            # Auras that change friendly units' OC (see objectives.py): {ability: {range, keywords, bonus}}.
            "OC_AURAS": {
                k: v for source in sources for k, v in source["OC_AURAS"].items()
            },
            # Auras that improve friendly units' Leadership (see battle_shock.py): {ability: {range, keywords, bonus}}.
            # The Leadership characteristic an ability sets its model's to (Mechanicus Locum: 6+).
            "LEADERSHIP_CHARACTERISTICS": {
                k: v for source in sources for k, v in source["LEADERSHIP_CHARACTERISTICS"].items()
            },
            "LEADERSHIP_AURAS": {
                k: v for source in sources for k, v in source["LEADERSHIP_AURAS"].items()
            },
            # Mortal wounds for each enemy unit near the model at the end of a phase (see phase_end.py).
            "END_OF_PHASE_EACH_ENEMY": {
                k: v for source in sources for k, v in source["END_OF_PHASE_EACH_ENEMY"].items()
            },
            # Reserves set up as if the battle round were this much later (see reinforcements.py).
            "RESERVE_ROUND_BONUS": {
                k: v for source in sources for k, v in source["RESERVE_ROUND_BONUS"].items()
            },
            # Abilities whose model, while leading, lets its unit re-roll Leadership tests (see battle_shock.py).
            "LEADING_BATTLE_SHOCK_REROLLS": {n for source in sources for n in source["LEADING_BATTLE_SHOCK_REROLLS"]},
            # Auras that change enemy units' attacks (see app/services/in_game/auras.py enemy_rules).
            "ENEMY_AURAS": {
                k: v for source in sources for k, v in source["ENEMY_AURAS"].items()
            },
            # Auras whose friendly units in range make enemies engaged with them take a Battle-shock test at the start of the Fight phase.
            "FIGHT_START_BATTLE_SHOCK_AURAS": {
                k: v for source in sources for k, v in source["FIGHT_START_BATTLE_SHOCK_AURAS"].items()
            },
            # Abilities their player activates (see app/services/in_game/activations.py).
            "ACTIVATIONS": {
                k: v for source in sources for k, v in source["ACTIVATIONS"].items()
            },
            # Shots taken in the opponent's turn (see app/services/in_game/reactive_shots.py).
            "REACTIVE_SHOTS": {
                k: v for source in sources for k, v in source["REACTIVE_SHOTS"].items()
            },
            # Of the COMMAND_HEALS, those healed at the end of the Command phase, not its start (e.g. Repair Auto-simulacra).
            "COMMAND_END_HEALS": {n for source in sources for n in source["COMMAND_END_HEALS"]},
            # {option name: ability name}. Option names are unique across every
            # ability (and every faction ability's options).
            "OPTION_OWNERS": {
                option_name: ability_name
                for ability_name, ability_options in options.items()
                for option_name in ability_options
            },
        }
    return _combined


def __getattr__(name: str):
    # ENTRIES, RULES, etc. (see above), looked up like ordinary module values.
    if name in COMBINED:
        return _combine()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
