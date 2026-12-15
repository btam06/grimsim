from app.combat_rules import Rule
from app.combat_rules.conditions import MELEE_ATTACK, RANGED_ATTACK
from app.combat_rules.effects import (
    BENEFIT_OF_COVER,
    MINUS_ONE_TO_HIT,
    MINUS_ONE_TOUGHNESS,
    WORSEN_SAVE,
)
from app.seeds.factions.death_guard.conditions import ATTACKER_IS_AFFLICTED, TARGET_IS_AFFLICTED

NURGLES_GIFT = "Nurgle's Gift (Aura)"

# (ability name, description)
ENTRIES = [
    (
        # Its Plagues are in OPTIONS below; in a game, the Plague is chosen at
        # the start of the first battle round (ROUND_START_ROUNDS) and lasts
        # the battle (LASTING_CHOICES), and whether a unit is Afflicted is
        # measured (see contagion.py).
        NURGLES_GIFT,
        "If your Army Faction is DEATH GUARD, while an enemy unit is within Contagion Range of "
        "one or more DEATH GUARD models from your army, it is Afflicted.\n"
        'Contagion Range: 3" in the first battle round, 6" in the second, 9" from the third '
        'onwards. Contagion Range cannot be greater than 12" after modifiers.\n'
        "Afflicted: During the Declare Battle Formations step, select one of the Plagues "
        "below. Until the end of the battle, while an enemy unit is Afflicted, subtract 1 from "
        "the Toughness characteristic of models in that unit, and that unit has the effect of "
        "your chosen Plague.\n"
        "Skullsquirm Blight: Each time a model in this unit makes a ranged attack, enemy units "
        "have the benefit of cover against that attack. Each time a model in this unit makes a "
        "melee attack, subtract 1 from the Hit roll.\n"
        "Rattlejoint Ague: Worsen the Save characteristic of models in this unit by 1.\n"
        "Scabrous Soulrot: Worsen the Move, Leadership, and Objective Control characteristics "
        "of models in this unit by 1 (this rule can only worsen a model's Objective Control "
        "characteristic to a minimum of 1).",
    ),
]

# Every Plague's: an Afflicted target's -1 Toughness.
_AFFLICTED = Rule(
    conditions=(TARGET_IS_AFFLICTED,),
    effects=(MINUS_ONE_TOUGHNESS,),
    description="-1 Toughness for a target ticked as Afflicted under Positioning.",
)

# Rule options for abilities above: {ability name: {option name: [Rule, ...]}}
# - the chosen Plague. Each has the Afflicted target's -1 Toughness, and its
# own effect: on an Afflicted target (Rattlejoint Ague), or on the attacks of
# an Afflicted unit against this army (Skullsquirm Blight).
OPTIONS = {
    NURGLES_GIFT: {
        "Skullsquirm Blight": [
            _AFFLICTED,
            Rule(
                conditions=(ATTACKER_IS_AFFLICTED, RANGED_ATTACK),
                effects=(BENEFIT_OF_COVER,),
                side="defender",
                description="Cover against an Afflicted attacker's ranged attacks.",
            ),
            Rule(
                conditions=(ATTACKER_IS_AFFLICTED, MELEE_ATTACK),
                effects=(MINUS_ONE_TO_HIT,),
                side="defender",
                description="-1 to hit for an Afflicted attacker's melee attacks.",
            ),
        ],
        "Rattlejoint Ague": [
            _AFFLICTED,
            Rule(
                conditions=(TARGET_IS_AFFLICTED,),
                effects=(WORSEN_SAVE,),
                description="An Afflicted target's Save is worsened by 1.",
            ),
        ],
        # (Its Move, Leadership and OC: outside the calculator.)
        "Scabrous Soulrot": [_AFFLICTED],
    },
}

# One Plague is always chosen.
REQUIRED_OPTIONS = {NURGLES_GIFT}

# How the calculator handles abilities above, where that needs saying.
CALCULATOR_NOTES = {
    NURGLES_GIFT: (
        "Pick the Plague under Faction Rules, and tick whether the target (or, for a defending "
        "unit, the attacker) is Afflicted under Positioning. Scabrous Soulrot's Move, "
        "Leadership and OC are outside the calculator. In a game, the Plague is chosen at the "
        "start of the first battle round, and whether a unit is Afflicted is measured - its "
        "Contagion Range with every modifier, and every rule that Afflicts - and its Plagues' "
        "effects (Move, Leadership and OC too) are applied."
    ),
}

# In a game: the Plague is chosen once, at the start of the first battle
# round (as near as a game comes to the Declare Battle Formations step), and
# lasts the battle.
ROUND_START_ROUNDS = {NURGLES_GIFT: {1}}
LASTING_CHOICES = {NURGLES_GIFT}
# Its Plagues, as round-start choices (also Manifold Maladies' - see
# detachment_rules.py).
ROUND_START_CHOICES = {
    NURGLES_GIFT: ["Skullsquirm Blight", "Rattlejoint Ague", "Scabrous Soulrot"],
}
