from app.combat_rules import Rule
from app.combat_rules.conditions import (
    ALWAYS,
    ANTI_PSYKER_4,
    ATTACKER_LED_BY_CHARACTER,
    CRITICAL_HIT,
    DEFENDER_BELOW_HALF_STRENGTH,
    DEFENDER_IN_RANGE_OF_OBJECTIVE,
    MELEE_WEAPON,
    RANGED_ATTACK,
    TARGET_IS_CLOSEST,
    TARGET_NOT_IMPERIUM_OR_CHAOS,
)
from app.combat_rules.effects import (
    AUTO_PASS_WOUND,
    FORCE_CRITICAL_WOUND,
    PLUS_ONE_TO_HIT,
    PLUS_ONE_TO_WOUND,
    REROLL_FAILED_WOUNDS,
    REROLL_WOUND_ONES,
)
from app.seeds.factions.adepta_sororitas.conditions import ATTACKER_HAS_MINISTORUM_PRIEST

# The rest of the faction's datasheet abilities are rules text only, in
# app/data/factions/imperial_agents/datasheet_abilities.json. Those named as
# another faction's with different rules have " (Imperial Agents)" on.
SHADOW_ASSIGNMENT = "Shadow Assignment"
MINISTORUM_SERMON = "Ministorum Sermon (Imperial Agents)"

# Imperial Agents datasheet abilities - see app/seeds/datasheet_abilities.py
# for what each of these holds.

# (name, description, [condition keywords], [effect keywords])
ENTRIES = [
    (
        # In a game, see TRANSPORT_AS_BODYGUARD below.
        "Authority of the Inquisition",
        "While this model is leading a unit, it can embark within any TRANSPORT that its "
        "Bodyguard unit can embark within.",
        [],
        [],
    ),
    (
        "Xenos Hunter",
        "While this model is leading a unit, each time a model in that unit makes an attack "
        "that targets an enemy unit that does not have the IMPERIUM or CHAOS keywords, add 1 "
        "to the Hit roll.",
        [],
        [],
    ),
    (
        # In a game, see PSYCHIC_ROLLS below.
        "Psychic Veil (Psychic)",
        "In your Command phase, this PSYKER can use this ability. If it does, roll one D6: on "
        "a 1, this PSYKER's unit suffers D3 mortal wounds; on a 2+, until the start of your "
        "next Command phase, this PSYKER's unit can only be selected as the target of a "
        "ranged attack if the attacking model is within 18\".",
        [],
        [],
    ),
]

ENTRIES += [
    (
        # In list building, see CANNOT_BE_WARLORD below.
        SHADOW_ASSIGNMENT,
        "This model cannot be selected to be your WARLORD.\n"
        "If your army faction is AGENTS OF THE IMPERIUM, then during the Declare Battle "
        "Formations step, you can replace this model with a different OFFICIO ASSASSINORUM "
        "model, provided the total points value of the new model does not exceed the points "
        "value of the model it replaced. Your army cannot include duplicates of the same model "
        "(i.e. after replacing a model with this rule, your army cannot have more than 1 "
        "VINDICARE ASSASSIN, it cannot have more than 1 CULEXUS ASSASSIN, it cannot have more "
        "than 1 EVERSOR ASSASSIN and it cannot have more than 1 CALLIDUS ASSASSIN).",
        [],
        [],
    ),
    (
        MINISTORUM_SERMON,
        "While this unit contains a MINISTORUM PRIEST, each time a model in this unit makes a "
        "melee attack, add 1 to the Wound roll.",
        [],
        [],
    ),
    (
        "No Mercy",
        "While this model is leading a unit, each time a model in that unit makes an attack that "
        "targets a unit that is Below Half-strength, add 1 to the Hit roll.",
        [],
        [],
    ),
    (
        "Psyoculum",
        "While this model is leading a unit, ranged weapons equipped by models in that unit have "
        "the [ANTI-PSYKER 4+] ability.",
        [],
        [],
    ),
    (
        "Merciless Judgement",
        "Each time a model in this unit makes a ranged attack that targets a unit that is Below "
        "Half-strength, add 1 to the Wound roll.",
        [],
        [],
    ),
    (
        "Breaching Team",
        "Each time a model in this unit makes an attack, re-roll a Wound roll of 1. If the target "
        "is within range of an objective marker, you can re-roll the Wound roll instead.",
        [],
        [],
    ),
    (
        "Masters of Close Confines",
        "Each time a model in this unit makes a ranged attack that targets the closest eligible "
        "target, that attack has the [LETHAL HITS] ability.",
        [],
        [],
    ),
]

# Code-defined rules for abilities above: {ability name: [Rule, ...]}.
RULES = {
    "Xenos Hunter": [
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER, TARGET_NOT_IMPERIUM_OR_CHAOS),
            effects=(PLUS_ONE_TO_HIT,),
            description=(
                "+1 to hit against a unit with no IMPERIUM or CHAOS model, while a CHARACTER is "
                "leading the unit."
            ),
        ),
    ],
}

RULES.update({
    "No Mercy": [
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER, DEFENDER_BELOW_HALF_STRENGTH),
            effects=(PLUS_ONE_TO_HIT,),
            description="+1 to hit against a Below Half-strength unit, while it's leading the unit.",
        ),
    ],
    "Psyoculum": [
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER, RANGED_ATTACK, ANTI_PSYKER_4),
            effects=(FORCE_CRITICAL_WOUND,),
            description="Ranged attacks have [ANTI-PSYKER 4+], while it's leading the unit.",
        ),
    ],
    "Merciless Judgement": [
        Rule(
            conditions=(RANGED_ATTACK, DEFENDER_BELOW_HALF_STRENGTH),
            effects=(PLUS_ONE_TO_WOUND,),
            description="+1 to wound with ranged attacks against a Below Half-strength unit.",
        ),
    ],
    "Breaching Team": [
        Rule(conditions=(ALWAYS,), effects=(REROLL_WOUND_ONES,), description="Re-roll Wound rolls of 1."),
        Rule(
            conditions=(DEFENDER_IN_RANGE_OF_OBJECTIVE,),
            effects=(REROLL_FAILED_WOUNDS,),
            description="Re-roll the Wound roll against a unit within range of an objective marker.",
        ),
    ],
    "Masters of Close Confines": [
        Rule(
            conditions=(RANGED_ATTACK, TARGET_IS_CLOSEST, CRITICAL_HIT),
            effects=(AUTO_PASS_WOUND,),
            description="[LETHAL HITS] on ranged attacks against the closest eligible target.",
        ),
    ],
    MINISTORUM_SERMON: [
        Rule(
            conditions=(ATTACKER_HAS_MINISTORUM_PRIEST, MELEE_WEAPON),
            effects=(PLUS_ONE_TO_WOUND,),
            description="+1 to wound with melee attacks while a Ministorum Priest is in it.",
        ),
    ],
})

# Abilities whose model can't be its list's Warlord (see
# app/services/list_building/warlord.py).
CANNOT_BE_WARLORD = {SHADOW_ASSIGNMENT}

# How the calculator handles abilities above, where that needs saying.
CALCULATOR_NOTES = {
    "Authority of the Inquisition": (
        "Descriptive only in the calculator; in a game, while leading a unit, its own keywords "
        "don't stop it embarking with that unit."
    ),
    "Psychic Veil (Psychic)": (
        "Descriptive only in the calculator; in a game, used in your Command phase (see "
        "app/services/in_game/psychic.py)."
    ),
}

# In a game: psychic abilities without a psychic level, and what their
# psychic roll does (see app/services/in_game/psychic.py) - Psychic Veil: a 1
# is D3 mortal wounds to its unit; otherwise it can only be targeted by ranged
# attacks from within 18" until its player's next Command phase.
PSYCHIC_ROLLS = {
    "Psychic Veil (Psychic)": {
        "when": "own_command",
        "fails_on": 1,
        "mortal_wounds": "D3",
        "targeted_within": 18.0,
    },
}

# In a game: abilities that let their model, while it's leading a unit, embark
# in any TRANSPORT its Bodyguard unit can (see app/services/in_game/embarked.py).
TRANSPORT_AS_BODYGUARD = {"Authority of the Inquisition"}
