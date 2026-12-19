from app.combat_rules import Rule, RuleOption, UnitEffect
from app.combat_rules.conditions import (
    ALWAYS,
    ATTACKER_LED_BY_CHARACTER,
    CHARGED,
    CRITICAL_WOUND,
    DAMAGED_7,
    DEFENDER_BELOW_HALF_STRENGTH,
    DEFENDER_BELOW_STARTING_STRENGTH,
    MELEE_ATTACK,
    MELEE_WEAPON,
    PRE_WEAPON,
    RANGED_ATTACK,
    TARGET_CAN_FLY,
    TARGET_IS_CLOSEST,
    TARGET_MODEL_CHARACTER,
    TARGET_MONSTER_OR_VEHICLE,
    TARGET_NOT_MONSTER_OR_VEHICLE,
)
from app.combat_rules.effects import (
    ADD_ATTACKS_1,
    ADD_ATTACKS_2,
    CRITICAL_HIT_5,
    FEEL_NO_PAIN_5,
    MINUS_ONE_DAMAGE,
    NO_SAVE,
    PLUS_ONE_DAMAGE,
    PLUS_ONE_SKILL_MELEE,
    PLUS_ONE_STRENGTH,
    PLUS_ONE_TO_HIT,
    PLUS_ONE_TO_WOUND,
    PLUS_ONE_TOUGHNESS,
    REROLL_DAMAGE,
    REROLL_FAILED_HITS,
    REROLL_FAILED_WOUNDS,
    REROLL_HIT_ONES,
    REROLL_WOUND_ONES,
    SAVE_2,
)

# World Eaters datasheet abilities' rules in the calculator and in a game, by
# ability name. The datasheets' abilities' names and rules text are in
# app/data/factions/world_eaters/ (and chaos_daemons/, for the Blood Legions)
# datasheet_abilities.json; those with rules here are in ENTRIES too (at the
# end). See app/seeds/datasheet_abilities.py, which combines every faction's.

# Granted by enhancements and upgrades: (name, description, [], []).
_GRANTED_ENTRIES = [
    (
        "Helm of Brazen Ire",
        "Each time an attack is allocated to the bearer, subtract 1 from the Damage characteristic of that attack.",
        [],
        [],
    ),
    (
        "Brazen Form",
        "Add 1 to the bearer's Toughness characteristic and the bearer has the Feel No Pain 5+ ability.",
        [],
        [],
    ),
    (
        "Blood-forged Armour",
        "The bearer has a Save characteristic of 2+. If the bearer is destroyed, you gain 1 Blood Tithe point.",
        [],
        [],
    ),
    (
        "Frenzied Focus",
        "Each time a model in the bearer's unit makes an attack, a Critical Hit is scored on an unmodified Hit roll of 5+, instead of only a 6.",
        [],
        [],
    ),
    (
        "Gore-Stained Veterans",
        "This unit's melee attacks have +1 WS.",
        [],
        [],
    ),
]

RULES = {
    "Helm of Brazen Ire": [
        Rule(
            conditions=(TARGET_MODEL_CHARACTER,),
            effects=(MINUS_ONE_DAMAGE,),
            side="defender",
            description="-1 Damage to attacks allocated to the bearer (its unit's CHARACTER "
            "models).",
        ),
    ],
    "Brazen Form": [
        Rule(
            conditions=(TARGET_MODEL_CHARACTER,),
            effects=(PLUS_ONE_TOUGHNESS, FEEL_NO_PAIN_5),
            side="defender",
            description="+1 Toughness and Feel No Pain 5+ for the bearer.",
        ),
    ],
    "Blood-forged Armour": [
        Rule(
            conditions=(TARGET_MODEL_CHARACTER,),
            effects=(SAVE_2,),
            side="defender",
            description="A Save characteristic of 2+ for the bearer.",
        ),
    ],
    "Frenzied Focus": [
        Rule(
            conditions=(ALWAYS,),
            effects=(CRITICAL_HIT_5,),
            description="The bearer's unit's attacks score Critical Hits on a 5+.",
        ),
    ],
    "Gore-Stained Veterans": [
        Rule(
            conditions=(MELEE_ATTACK,),
            effects=(PLUS_ONE_SKILL_MELEE,),
            description="Melee attacks have +1 WS.",
        ),
    ],
    # --- datasheets ---
    "Legendary Killer": [
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER, MELEE_ATTACK),
            effects=(REROLL_HIT_ONES, REROLL_WOUND_ONES),
            description="While leading: melee attacks re-roll Hit and Wound rolls of 1.",
        ),
    ],
    "Damaged: 1-7 Wounds Remaining (Skarbrand)": [
        Rule(
            conditions=(PRE_WEAPON, MELEE_WEAPON, DAMAGED_7),
            effects=(ADD_ATTACKS_2,),
            description="+2 Attacks for its melee weapons while it has 1-7 wounds left (in the "
            "calculator, when \"Attacking model is Damaged\" is ticked).",
        ),
    ],
    "Devastating Assault": [
        Rule(
            conditions=(CHARGED, MELEE_WEAPON, CRITICAL_WOUND),
            effects=(NO_SAVE,),
            description="Having charged this turn, its melee weapons have [DEVASTATING WOUNDS].",
        ),
    ],
    "Murderous Charge": [
        Rule(
            conditions=(CHARGED, MELEE_ATTACK),
            effects=(PLUS_ONE_STRENGTH,),
            description="Having charged this turn, melee attacks have +1 Strength.",
        ),
    ],
    "Bloody Fury": [
        Rule(
            conditions=(RANGED_ATTACK, TARGET_IS_CLOSEST),
            effects=(REROLL_FAILED_HITS,),
            description="Ranged attacks against the closest eligible target re-roll the Hit "
            "roll. (The charge re-roll isn't modelled.)",
        ),
    ],
    "Rend and Tear": [
        Rule(
            conditions=(MELEE_ATTACK, TARGET_MONSTER_OR_VEHICLE),
            effects=(PLUS_ONE_DAMAGE,),
            description="+1 Damage for melee attacks against a MONSTER or VEHICLE.",
        ),
    ],
    "Blood-hungry Annihilator": [
        Rule(
            conditions=(RANGED_ATTACK, TARGET_IS_CLOSEST, TARGET_MONSTER_OR_VEHICLE),
            effects=(REROLL_FAILED_WOUNDS, REROLL_DAMAGE),
            description="Ranged attacks against the closest eligible MONSTER or VEHICLE "
            "re-roll the Wound and Damage rolls. (Its 18\" isn't checked.)",
        ),
    ],
    "Furious Onslaught": [
        Rule(
            conditions=(RANGED_ATTACK, TARGET_IS_CLOSEST),
            effects=(REROLL_FAILED_HITS,),
            description="Ranged attacks against the closest eligible target re-roll the Hit "
            "roll. (Its 18\" isn't checked.)",
        ),
    ],
    "Airborne Predator": [
        Rule(
            conditions=(TARGET_CAN_FLY,),
            effects=(PLUS_ONE_TO_HIT,),
            description="+1 to hit against a unit that can FLY.",
        ),
    ],
    "Savage Exaltation": [
        Rule(
            conditions=(MELEE_ATTACK, DEFENDER_BELOW_STARTING_STRENGTH),
            effects=(PLUS_ONE_TO_HIT,),
            description="+1 to hit in melee against a unit below its Starting Strength...",
        ),
        Rule(
            conditions=(MELEE_ATTACK, DEFENDER_BELOW_HALF_STRENGTH),
            effects=(PLUS_ONE_TO_WOUND,),
            description="...and +1 to wound if it's Below Half-strength.",
        ),
    ],
}

# Auras: in the calculator, every unit of the army with the keywords; in a
# game, those within range of the model (see app/services/in_game/auras.py).
OPTIONS = {
    "Beacons of Rage (Aura)": {
        "Beacons of Rage": RuleOption(
            rules=(
                Rule(
                    conditions=(MELEE_ATTACK, TARGET_NOT_MONSTER_OR_VEHICLE),
                    effects=(PLUS_ONE_TO_HIT,),
                ),
                Rule(
                    conditions=(
                        MELEE_ATTACK, TARGET_NOT_MONSTER_OR_VEHICLE, DEFENDER_BELOW_HALF_STRENGTH,
                    ),
                    effects=(PLUS_ONE_TO_WOUND,),
                ),
            ),
            army_wide=True, aura_range=6.0, aura_keywords=("WORLD EATERS",),
            description="A friendly WORLD EATERS unit within 6\": +1 to hit in melee against a "
            "unit that isn't a MONSTER or VEHICLE, and +1 to wound too if it's Below "
            "Half-strength.",
        ),
    },
    "Rage Embodied (Aura)": {
        "Rage Embodied": RuleOption(
            rules=(Rule(conditions=(PRE_WEAPON, MELEE_WEAPON), effects=(ADD_ATTACKS_1,)),),
            army_wide=True, aura_range=6.0, aura_keywords=("BLOOD LEGIONS",),
            description="A friendly BLOOD LEGIONS unit within 6\": +1 Attacks for its melee "
            "weapons.",
        ),
    },
    "Daemon Lord of Khorne (Aura)": {
        "Daemon Lord of Khorne": RuleOption(
            rules=(Rule(conditions=(MELEE_ATTACK,), effects=(PLUS_ONE_TO_HIT,)),),
            army_wide=True, aura_range=6.0, aura_keywords=("BLOOD LEGIONS",),
            description="A friendly BLOOD LEGIONS unit within 6\": +1 to hit in melee.",
        ),
    },
}


# --- In a game ---
# What the abilities do on the battlefield, in the engine's registries (see
# app/seeds/datasheet_abilities.py). Those not here are rules text only.

# Lord of Murder: Lone Operative within 3" of a friendly WORLD EATERS
# INFANTRY unit.
CONDITIONAL_LONE_OPERATIVE = {"Lord of Murder": (3.0, ("WORLD EATERS", "INFANTRY"))}
# To Slake its Rage, Murderlust: it can declare a charge after Advancing.
ELIGIBLE_AFTER = {
    "To Slake its Rage": {"advanced": ("charge",)},
    "Murderlust": {"advanced": ("charge",)},
}
# Forwards, for Blood!: re-roll its unit's Advance rolls. (Re-rolling Blood
# Surge's D6 isn't modelled.)
ADVANCE_REROLLS = {"Forwards, for Blood!"}
# Blood Surge: a surge move of up to D6+2" when enemy shooting destroys one of
# its models.
SURGE_WHEN_SHOT = {"Blood Surge": "D6+2"}
# Loping Speed: a Normal move of up to D6" when an enemy unit ends a move
# within 8" of it, in its opponent's Movement phase.
REACTIVE_MOVES = {"Loping Speed": {"trigger_range": 8.0, "reach": "D6"}}
# Objective Ravaged: at the end of its Command phase, an objective marker it's
# in range of stays its player's.
SECURES_OBJECTIVES = {"Objective Ravaged": "command"}
# Bloodied Terror: at the start of the Fight phase, the enemy units engaged
# with it take a Battle-shock test. (The -1 for Below Half-strength isn't
# modelled.)
FIGHT_START_BATTLE_SHOCK = {"Bloodied Terror"}
# Bloody Stampede: ending a Charge move, a D6 against an enemy unit engaged
# with it - 6: D3+3 mortal wounds; 4-5: D3; 2-3: 1.
CHARGE_MORTALS = {"Bloody Stampede": ((6, "D3+3"), (4, "D3"), (2, "1"))}
# Hunters from the Warp: at the end of the opponent's turn, unengaged, it can
# go into Strategic Reserves.
TURN_END_RESERVES = {"Hunters from the Warp": {"must_arrive": False}}
# Punishing Suppression: after it shoots in its Shooting phase, an enemy unit
# it hit (not a MONSTER or VEHICLE) is suppressed until the start of its
# player's next turn: -1 to its models' Hit rolls.
AFTER_SHOOTING_EFFECTS = {
    "Punishing Suppression": UnitEffect(
        hit=-1, excluded_keywords=("MONSTER", "VEHICLE"), lasts="my next turn"
    ),
}

# How the calculator handles abilities above, where that needs saying.
CALCULATOR_NOTES = {
    "Lord of Murder": "In a game: Lone Operative while within 3\" of a friendly WORLD EATERS "
    "INFANTRY unit.",
}


# --- ENTRIES (generated) ---
# (name, description, [], []) - the datasheet abilities above, so they're
# seeded with their rules; their text is the datasheets'. Regenerated by a
# script from the local datasheet_abilities.json files.
ENTRIES = _GRANTED_ENTRIES + [
    ("Airborne Predator", "Each time this model makes an attack that targets a unit that can FLY, add 1 to the Hit roll.", [], []),
    ("Beacons of Rage (Aura)", "While a friendly WORLD EATERS unit is within 6\" of this unit, each time a model in that unit makes a melee attack that targets a unit (excluding MONSTERS and VEHICLES), add 1 to the Hit roll. If that attack targets a unit (excluding MONSTERS and VEHICLES) that is Below Half-strength, add 1 to the Wound roll as well.", [], []),
    ("Blood Surge", "In your opponent's Shooting phase, when an enemy unit has shot, if a model in this unit was destroyed as a result of those attacks, this unit can make a surge move of up to D6+2\".", [], []),
    ("Blood-hungry Annihilator", "Each time this model makes a ranged attack that targets the closest eligible MONSTER or VEHICLE target within 18\", you can re-roll the Wound roll and you can re-roll the Damage roll.", [], []),
    ("Bloodied Terror", "At the start of the Fight phase, each enemy unit within Engagement Range of this model must take a Battle-shock test, subtracting 1 from that test if that enemy unit is Below Half-strength.", [], []),
    ("Bloody Fury", "This unit's ranged attacks that target the closest eligible target can re-roll hit rolls. When this unit declares a charge, you can use this part of this ability. If you do: This unit can re-roll that charge roll. This unit must end that charge move engaged with the closest charge target.", [], []),
    ("Bloody Stampede", "Each time this model's unit ends a Charge move, select one enemy unit within Engagement Range of this model, then roll one D6: on a 2-3, that enemy unit suffers 1 mortal wound; on a 4-5, that enemy unit suffers D3 mortal wounds; on a 6, that enemy unit suffers D3+3 mortal wounds.", [], []),
    ("Daemon Lord of Khorne (Aura)", "While a friendly BLOOD LEGIONS unit is within 6\" of this model, each time a model in that unit makes a melee attack, add 1 to the Hit roll.", [], []),
    ("Damaged: 1-7 Wounds Remaining (Skarbrand)", "While this model has 1-7 wounds remaining, add 2 to the Attacks characteristic of this model's melee weapons.", [], []),
    ("Devastating Assault", "Each time this model makes a Charge move, until the end of the turn, its melee weapons have the [DEVASTATING WOUNDS] ability.", [], []),
    ("Forwards, for Blood!", "While this model is leading a unit, you can re-roll Advance rolls made for that unit and each time that unit makes a Blood Surge move, you can re-roll the D6 used to determine how far models in that unit move.", [], []),
    ("Furious Onslaught", "Each time this model makes a ranged attack that targets the closest eligible target within 18\", you can re-roll the Hit roll.", [], []),
    ("Hunters from the Warp", "At the end of your opponent's turn, if this unit is not within Engagement Range of one or more enemy units, you can remove it from the battlefield and place it into Strategic Reserves.", [], []),
    ("Legendary Killer", "While this model is leading a unit, each time a model in that unit makes a melee attack, re-roll a Hit roll of 1 and re-roll a Wound roll of 1.", [], []),
    ("Loping Speed", "In your opponent's Movement phase, if an enemy unit ends a move within 8\" of this unit, if this unit is not within Engagement Range of one or more enemy units, this unit can make a Normal move of up to D6\".", [], []),
    ("Lord of Murder", "While this model is within 3\" of one or more friendly WORLD EATERS INFANTRY units, this model has the Lone Operative ability.", [], []),
    ("Murderlust", "This unit is eligible to declare a charge in a turn in which it Advanced.", [], []),
    ("Murderous Charge", "If this unit made a charge move this turn, this unit's melee attacks have +1 S.", [], []),
    ("Objective Ravaged", "At the end of your Command phase, if this unit is within range of an objective marker you control, that objective marker remains under your control until your opponent's Level of Control over that objective marker is greater than yours at the end of a phase.", [], []),
    ("Punishing Suppression", "In your Shooting phase, after this model has shot, select one enemy unit hit by one or more of those attacks (excluding MONSTERS and VEHICLES). Until the start of your next turn, that enemy unit is suppressed. While a unit is suppressed, each time a model in that unit makes an attack, subtract 1 from the Hit roll.", [], []),
    ("Rage Embodied (Aura)", "While a friendly BLOOD LEGIONS unit is within 6\" of this model, add 1 to the Attacks characteristic of melee weapons equipped by models in that unit.", [], []),
    ("Rend and Tear", "Each time a model in this unit makes a melee attack that targets a MONSTER or VEHICLE unit, until the end of the phase, improve the Damage characteristic of that attack by 1.", [], []),
    ("Savage Exaltation", "Each time this model makes a melee attack that targets an enemy unit that is below its Starting Strength, add 1 to the Hit roll and, if that attack targets an enemy unit that is Below Half-strength, add 1 to the Wound roll as well.", [], []),
    ("To Slake its Rage", "This unit is eligible to declare a charge in a turn in which it Advanced.", [], []),
]
# --- end ENTRIES ---
