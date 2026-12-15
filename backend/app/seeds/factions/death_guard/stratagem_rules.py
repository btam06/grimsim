from app.combat_rules import Rule
from app.combat_rules.conditions import (
    HALF_RANGE_ATTACK,
    MELEE_WEAPON,
    PRE_WEAPON,
    RANGED_MOVED_LESS_THAN_3,
)
from app.combat_rules import UnitEffect
from app.combat_rules.conditions import RANGED_ATTACK
from app.combat_rules.effects import ADD_ATTACKS_1, HEAVY, REROLL_ATTACKS, REROLL_WOUND_ONES

# Code-defined rules for Death Guard stratagems, by stratagem name - for the
# parts a stratagem's own conditions/effects (in stratagems.json) can't say -
# a second tier with conditions of its own. See app/seeds/stratagems.py, which
# combines every faction's.
RULES = {
    # Shamblerot Vectorium: its +1 Strength is in stratagems.json.
    "Gnawing Hunger": [
        Rule(
            conditions=(PRE_WEAPON, MELEE_WEAPON),
            effects=(ADD_ATTACKS_1,),
            description="+1 Attacks for melee weapons.",
        ),
    ],
    # Death Lord's Chosen: its [ASSAULT] is in stratagems.json.
    "Mortarion's Teachings": [
        Rule(
            conditions=(RANGED_MOVED_LESS_THAN_3,),
            effects=(HEAVY,),
            description="[HEAVY]: +1 to hit if the unit moved less than 3\".",
        ),
    ],
    # Flyblown Host: its re-roll of hit rolls of 1 is in stratagems.json.
    "Droning Horror": [
        Rule(
            conditions=(HALF_RANGE_ATTACK,),
            effects=(REROLL_WOUND_ONES,),
            description="Re-roll wound rolls of 1 against a target within half range.",
        ),
    ],
}


# What Death Guard stratagems' game actions select and do (see
# app/services/in_game/stratagem_selections.py). Those that only change
# Contagion Range or Afflict (Plaguesurge, Blooming Pestilence, Signal Pox,
# Blighted Land, Avatars of Decay, Death's Heads) are read in contagion.py
# while they're in effect; Aggravus Spasms in unit_abilities.py.
ACTIONS = {
    # --- select an enemy unit ---
    "Death's Heads": {"enemy": {"range": 8.0, "visible": True, "excluding": ("VEHICLE",)}, "unengaged": True},
    # (Its re-roll is for every DEATH GUARD unit shooting the chosen unit -
    # not the CHARACTER unit's own attacks.)
    "Overwhelming Generosity": {
        "enemy": {"visible": True},
        "unit_effect": UnitEffect(
            rules=(Rule(conditions=(RANGED_ATTACK,), effects=(REROLL_ATTACKS,)),),
            by_keyword="DEATH GUARD", lasts="this phase",
        ),
        "game_only": True,
    },
    "Stinking Mire": {
        "enemy": {"range": 12.0, "visible": True}, "unengaged": True,
        "unit_effect": UnitEffect(charge=-1, lasts="this turn"),
    },
    "Smeared with Filth": {
        "enemy": {"attacked": True}, "destroyed": True,
        "unit_effect": UnitEffect(afflicted=True, lasts="battle"),
    },
    # (Afflicted, rather than its calculator effect's -1 Toughness.)
    "Bloodrust Deluge": {
        "enemy": {"visible": True},
        "unit_effect": UnitEffect(afflicted=True, lasts="this phase"),
        "game_only": True,
    },
    "Aggravus Spasms": {"enemy": {"visible": True, "in_contagion": True}},
    "Nauseating Paroxysms": {"enemy": {"engaged": True}, "battle_shock": -1},
    "Leechspore Eruption": {"enemy": {"range": 3.0}, "leechspore": True},
    "Sickening Impact": {"enemy": {"engaged": True}, "per_model_mortals": {"on": 2, "max": 6}},
    # --- select an objective marker or terrain feature ---
    "Signal Pox": {"objective": {"range": 30.0}},
    "Eyestinger Storm": {"objective": {}, "afflicted_battle_shock": True},
    "Blighted Land": {"terrain": {"range": 24.0}},
    # --- the unit itself ---
    "Gnawing Hunger": {"own_effect": UnitEffect(move=1, lasts="this turn")},
    "Territorial Infection": {"own_effect": UnitEffect(oc=1, lasts="this turn")},
    "Rabid Infusion": {"fights_first": True, "characters": 2},
    "Shock and Horror": {"engaged_battle_shock": -1},
    "Persistent Pests": {"respawn": True, "destroyed": True},
    "Hidden Amongst the Dead": {"deep_strike": True, "in_reserves": True},
    "Relentless Grind": {"through_terrain": True},
    "Fleshy Avalanche": {"through_terrain": True},
    "Avatars of Decay": {},
    "Plaguesurge": {},
    "Blooming Pestilence": {},
    # (Read where the engine asks - see unit_abilities.py: their re-rolls
    # only against the right targets, rather than their calculator
    # effects' every attack.)
    "Drawn to Despair": {"game_only": True},
    "Clutching Corruption": {"game_only": True},
    "Eye of the Swarm": {},
    "Simultaneous Contamination": {"acting": True},
    "All Is Rot": {"engaged": True},
    "Mireslick": {"engaged": True},
    "Soulrot Flux": {"engaged": True},
    # --- used just after an enemy unit selects the unit as a target ---
    "Grip of the Walking Pox": {"on_targeted": True},
    "Shambling Wall": {"on_targeted": True, "poxwalkers_near": True},
    "Undying Spite": {"on_targeted": True},
    # --- used as its model's destroyed (offered then) ---
    "Putrid Detonation": {"on_destroyed": True},
    # --- select a friendly unit: attach to it ---
    "Mobile Vector": {"friendly": {"attach": True, "keywords": ("DEATH GUARD",)}},
}
