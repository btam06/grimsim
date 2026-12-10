from app.seeds.factions.space_marines.conditions import TARGET_ON_VOWED

# In a game: what Space Marines detachment rules and enhancements (see
# app/data/factions/space_marines/) do beyond the combat abilities they grant.
# The factions package combines every faction's.

# How many more times than once a list that has taken a detachment can select
# an option of a once-per-battle army rule (abilities.py ONCE_PER_BATTLE):
# {detachment name: {option name: extra}} - Assault Mastery.
EXTRA_SELECTIONS = {"Assault Brethren": {"Assault Doctrine": 1}}

# What a detachment rule adds to the charge rolls of the units it reaches (see
# app/services/list_building/detachment_rules.py): {rule name: bonus} - Death
# Blow.
CHARGE_BONUSES = {"Death Blow": 1}

# Enhancements that change how the bearer's unit arrives from Strategic
# Reserves (see app/services/in_game/reinforcements.py), while the unit has a
# model with one of `keywords` (if given): it can arrive in its first movement
# phase (`first_round` - Corporeum Reliquary's ingress move), it has Deep
# Strike, and Rapid Ingress costs it `rapid_ingress_discount` CP less (Beacon
# Angelis).
ARRIVAL_ENHANCEMENTS = {
    "Corporeum Reliquary": {"first_round": True},
    # Dark Angels: Thundercowl Turbines (Darkflight Pursuit) and Deathwing
    # Assault (Wrath of the Rock) - an ingress move in its first Movement phase.
    "Thundercowl Turbines": {"first_round": True},
    "Deathwing Assault": {"first_round": True},
    "Beacon Angelis": {
        "keywords": ("KILL TEAM",),
        "deep_strike": True,
        "rapid_ingress_discount": 1,
    },
}

VOWED = "Vowed"

# Detachment rules that have their player select an objective marker in their
# Command phase (see app/services/in_game/selected_objectives.py) - Inner
# Circle Task Force's Vowed Target ("you can": it's `optional`): an attack's
# target within range of it has TARGET_ON_VOWED.
OBJECTIVE_SELECTIONS = {
    "Vowed Target": {"name": VOWED, "target_position": TARGET_ON_VOWED, "optional": True},
}
