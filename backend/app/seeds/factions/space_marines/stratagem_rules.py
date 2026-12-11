from app.combat_rules import Rule
from app.combat_rules.conditions import ATTACKER_IS_VEHICLE, CRITICAL_HIT
from app.combat_rules.effects import AUTO_PASS_WOUND, IMPROVE_AP, PLUS_ONE_TO_WOUND
from app.seeds.factions.space_marines.conditions import ASSAULT_DOCTRINE_ACTIVE

# Code-defined rules for Space Marines stratagems, by stratagem name - for the
# parts a stratagem's own conditions/effects (in stratagems.json) can't say -
# a second tier with conditions of its own. See
# app/seeds/stratagems.py, which combines every faction's.
RULES = {
    "Gene-Wrought Might": [
        Rule(
            conditions=(ASSAULT_DOCTRINE_ACTIVE,),
            effects=(IMPROVE_AP,),
            description="Melee attacks also get +1 AP while the Assault Doctrine is active.",
        ),
    ],
    # Phobos Shadow Force: its +1 S is in stratagems.json.
    "Strike from the Shadows": [
        Rule(
            conditions=(CRITICAL_HIT,),
            effects=(AUTO_PASS_WOUND,),
            description="[LETHAL HITS]: a critical hit automatically wounds.",
        ),
    ],
    # Medusa's Wrath: its [SUSTAINED HITS 1] is in stratagems.json.
    "Methodical Brutality": [
        Rule(
            conditions=(ATTACKER_IS_VEHICLE,),
            effects=(PLUS_ONE_TO_WOUND,),
            description="+1 to wound rolls if the unit is a VEHICLE unit.",
        ),
    ],
}
