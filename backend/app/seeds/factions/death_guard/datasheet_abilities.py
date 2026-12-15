from app.combat_rules import Rule, RuleOption
from app.combat_rules.conditions import (
    ALWAYS,
    ATTACKER_LED_BY_CHARACTER,
    CHARGED,
    CRITICAL_HIT,
    MELEE_ATTACK,
    MELEE_WEAPON,
    RANGED_ATTACK,
    RANGED_WEAPON,
    STRENGTH_EXCEEDS_TOUGHNESS,
    TARGET_LED_BY_CHARACTER,
    TARGET_MODEL_CHARACTER,
    TARGET_MONSTER_OR_VEHICLE,
)
from app.combat_rules.effects import (
    ADD_EXTRA_HIT,
    AUTO_PASS_WOUND,
    BENEFIT_OF_COVER,
    CRITICAL_HIT_5,
    FEEL_NO_PAIN_4,
    FEEL_NO_PAIN_5,
    IGNORE_COVER,
    IGNORE_HIT_PENALTIES,
    IMPROVE_AP,
    MINUS_ONE_TO_HIT,
    MINUS_ONE_TO_WOUND,
    PLUS_ONE_STRENGTH,
    PLUS_ONE_TO_HIT,
    PLUS_ONE_TO_WOUND,
    PLUS_ONE_TOUGHNESS,
    REROLL_FAILED_WOUNDS,
    REROLL_HIT_ONES,
    REROLL_WOUND_ONES,
)
from app.seeds.factions.death_guard.conditions import (
    ATTACKER_CONTROLLING_OBJECTIVE,
    ATTACKER_WITH_POXWALKERS,
    PLAGUE_WIND_WEAPON,
    TARGET_IS_AFFLICTED,
    TARGET_MODEL_POXWALKER,
)
from app.combat_rules.effects import PLUS_ONE_DAMAGE as _PLUS_ONE_DAMAGE

# Death Guard datasheet abilities' rules in the calculator, by ability name.
# Their names and rules text are in app/data/factions/death_guard/ (and
# chaos_daemons/, for the Plague Legions) datasheet_abilities.json - including
# those its enhancements grant. Auras reach only the unit with the ability
# (range isn't modelled). See app/seeds/datasheet_abilities.py, which combines
# every faction's.

# [SUSTAINED HITS 1]: a critical hit scores one extra hit.
_SUSTAINED = (CRITICAL_HIT,)

RULES = {
    # --- granted by enhancements ---
    "Daemon Weapon of Nurgle": [
        Rule(
            conditions=(MELEE_ATTACK,),
            effects=(CRITICAL_HIT_5,),
            description="Melee attacks score Critical Hits on a 5+.",
        ),
    ],
    "Revolting Regeneration (Enhancement)": [
        Rule(
            conditions=(TARGET_MODEL_CHARACTER,),
            effects=(FEEL_NO_PAIN_5,),
            side="defender",
            description="Feel No Pain 5+ for the bearer (its unit's CHARACTER models).",
        ),
    ],
    "Eye of Affliction": [
        Rule(
            conditions=(TARGET_IS_AFFLICTED, RANGED_ATTACK),
            effects=(IGNORE_COVER,),
            description="[IGNORES COVER] for ranged attacks against an Afflicted target.",
        ),
    ],
    "Insectile Murmuration": [
        Rule(
            conditions=(TARGET_IS_AFFLICTED,),
            effects=(REROLL_WOUND_ONES,),
            description=(
                "Re-roll wound rolls of 1 against a target ticked as Afflicted (within "
                "Contagion Range of a friendly unit)."
            ),
        ),
    ],
    "Rejuvenating Swarm": [
        Rule(
            conditions=(STRENGTH_EXCEEDS_TOUGHNESS,),
            effects=(MINUS_ONE_TO_WOUND,),
            side="defender",
            description="-1 to wound for attacks whose Strength is greater than its Toughness.",
        ),
    ],
    "Arch Contaminator": [
        Rule(
            conditions=(ATTACKER_CONTROLLING_OBJECTIVE,),
            effects=(REROLL_FAILED_WOUNDS,),
            description="Re-roll the Wound roll while its unit is controlling an objective.",
        ),
    ],
    "Talisman of Burgeoning": [
        Rule(
            conditions=(TARGET_LED_BY_CHARACTER, TARGET_MODEL_POXWALKER),
            effects=(PLUS_ONE_TOUGHNESS,),
            side="defender",
            description="+1 Toughness for the POXWALKERS models in the unit it's leading.",
        ),
    ],
    # --- leaders ---
    "The Destroyer Hive": [
        Rule(
            conditions=(TARGET_LED_BY_CHARACTER, MELEE_ATTACK),
            effects=(MINUS_ONE_TO_HIT,),
            side="defender",
            description="-1 to hit for melee attacks against the unit it's leading.",
        ),
    ],
    "Foul Infusion": [
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER, CRITICAL_HIT),
            effects=(AUTO_PASS_WOUND,),
            description="[LETHAL HITS] while it's leading a unit.",
        ),
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER,),
            effects=(CRITICAL_HIT_5,),
            description="Critical Hits on a 5+ while it's leading a unit.",
        ),
    ],
    "Vector of Disease": [
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER, MELEE_WEAPON) + _SUSTAINED,
            effects=(ADD_EXTRA_HIT,),
            description="Melee [SUSTAINED HITS 1] while it's leading a unit.",
        ),
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER, MELEE_WEAPON, CHARGED),
            effects=(PLUS_ONE_TO_WOUND,),
            description="Melee [LANCE]: +1 to wound if the unit charged, while it's leading it.",
        ),
    ],
    "Virulent Aura": [
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER, RANGED_WEAPON),
            effects=(REROLL_FAILED_WOUNDS,),
            description="Ranged attacks re-roll the Wound roll while it's leading a unit.",
        ),
    ],
    "Gift of Contagion (Psychic)": [
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER, TARGET_IS_AFFLICTED) + _SUSTAINED,
            effects=(ADD_EXTRA_HIT,),
            description="[SUSTAINED HITS 1] against an Afflicted target while it's leading a unit.",
        ),
    ],
    "Malicious Calculations": [
        Rule(
            conditions=(ATTACKER_LED_BY_CHARACTER,),
            effects=(IGNORE_HIT_PENALTIES,),
            description="Ignores modifiers to the Hit roll while it's leading a unit.",
        ),
    ],
    # --- bodyguards and others ---
    "Silent Bodyguard": [
        Rule(
            conditions=(TARGET_MODEL_CHARACTER,),
            effects=(FEEL_NO_PAIN_4,),
            side="defender",
            description="Feel No Pain 4+ for the CHARACTER leading it.",
        ),
    ],
    "Blistering Fusillade": [
        Rule(
            conditions=(TARGET_IS_AFFLICTED, RANGED_WEAPON),
            effects=(PLUS_ONE_STRENGTH, IMPROVE_AP),
            description=(
                "+1 Strength and AP for ranged attacks against an Afflicted target (if its "
                "Starting Strength is 5+ or a CHARACTER leads it)."
            ),
        ),
    ],
    "Diseased Malice": [
        Rule(
            conditions=(TARGET_IS_AFFLICTED,),
            effects=(PLUS_ONE_TO_WOUND,),
            description="+1 to wound against an Afflicted target.",
        ),
    ],
    # Sorrowsyphon: +1 Damage for the bearer's Plague Wind while it's leading
    # POXWALKERS (in a game, its D3 Bodyguard models destroyed after: see
    # unit_abilities.py).
    "Sorrowsyphon": [
        Rule(
            conditions=(PLAGUE_WIND_WEAPON, ATTACKER_WITH_POXWALKERS),
            effects=(_PLUS_ONE_DAMAGE,),
            description="+1 Damage for its Plague Wind while leading POXWALKERS.",
        ),
    ],
    "Tank Hunters": [
        Rule(
            conditions=(TARGET_MONSTER_OR_VEHICLE, RANGED_WEAPON),
            effects=(PLUS_ONE_TO_HIT, PLUS_ONE_TO_WOUND),
            description="+1 to hit and wound for ranged attacks against a MONSTER or VEHICLE.",
        ),
    ],
}

# Auras: in the calculator, every unit of the army with the keywords; in a
# game, those within range of the model (see app/services/in_game/auras.py).
OPTIONS = {
    "Miasma of Pestilence (Aura)": {
        "Miasma of Pestilence": RuleOption(
            rules=(
                Rule(conditions=(RANGED_ATTACK,), effects=(BENEFIT_OF_COVER,), side="defender"),
            ),
            army_wide=True, aura_range=6.0, aura_keywords=("DEATH GUARD",),
            description="A friendly DEATH GUARD unit within 6\": the Benefit of Cover against ranged attacks.",
        ),
    },
    "Daemon Lord of Nurgle (Aura)": {
        "Daemon Lord of Nurgle": RuleOption(
            rules=(Rule(conditions=(ALWAYS,), effects=(PLUS_ONE_TOUGHNESS,), side="defender"),),
            army_wide=True, aura_range=6.0, aura_keywords=("PLAGUE LEGIONS",),
            description="A friendly PLAGUE LEGIONS unit within 6\": +1 Toughness.",
        ),
    },
}

# How the calculator handles abilities above, where that needs saying.
CALCULATOR_NOTES = {
    "Insectile Murmuration": (
        "Tick the target as Afflicted under Positioning when it's within Contagion Range of a "
        "friendly unit."
    ),
}




# --- In a game ---
# What the abilities do on the battlefield, in the engine's registries (see
# app/seeds/datasheet_abilities.py). The rest are in unit_abilities.py,
# contagion.py and detachment_actions.py.

from app.combat_rules import UnitEffect  # noqa: E402
from app.combat_rules.effects import CRITICAL_HIT_4, PLUS_ONE_DAMAGE  # noqa: E402
from app.combat_rules.conditions import DEFENDER_BELOW_HALF_STRENGTH  # noqa: E402

_PLAGUES = ["Skullsquirm Blight", "Rattlejoint Ague", "Scabrous Soulrot"]

# Abilities used by their player, in a window (see
# app/services/in_game/activations.py).
ACTIVATIONS = {
    # Mortarion's Hammer: at the start of each battle round, up to two enemy
    # units more than 12" from every model of the army are Afflicted until its
    # end (a Strike Force battle - games here have no battle size).
    "Miasmic Bombardment": {
        "detachment": True, "phases": "round_start", "turn": "any", "once": "round", "uses": 2,
        "target": "enemy", "beyond": 12.0, "effect": "unit_effect",
        "unit_effect": UnitEffect(afflicted=True, lasts="this round"),
    },
    # In its Shooting phase: D6 - 1, D3 mortal wounds to its own unit; 2-5, D6
    # to the target; 6, D3+3.
    "Eater Plague (Psychic)": {
        "phases": ("shooting",), "turn": "own", "once": "phase", "target": "enemy",
        "range": 18.0, "visible": True, "effect": "mortals_table",
        "table": ((1, 1, "self", "D3"), (2, 5, "target", "D6"), (6, 6, "target", "D3+3")),
    },
    # Once per battle per model, in the Fight phase: Fights First this phase.
    "Blinding Spray": {"phases": ("fight",), "turn": "any", "once": "battle", "effect": "fights_first"},
    # The start of its Shooting phase: one enemy unit within 30" - friendly
    # DEATH GUARD models' ranged attacks against it re-roll a Hit roll of 1.
    "Blight Bombardment": {
        "phases": ("shooting",), "turn": "own", "when": "start", "once": "phase",
        "target": "enemy", "range": 30.0, "visible": True, "effect": "unit_effect",
        "unit_effect": UnitEffect(
            rules=(Rule(conditions=(RANGED_ATTACK,), effects=(REROLL_HIT_ONES,)),),
            by_keyword="DEATH GUARD", lasts="this phase",
        ),
    },
    # The start of the Fight phase: one enemy unit engaged with it - its
    # attacks against it score Critical Hits on 5+ (4+ if it's Below
    # Half-strength).
    "Inflamed Infections": {
        "phases": ("fight",), "turn": "any", "when": "start", "once": "phase",
        "target": "enemy", "engaged": True, "effect": "unit_effect",
        "unit_effect": UnitEffect(
            rules=(
                Rule(conditions=(ALWAYS,), effects=(CRITICAL_HIT_5,)),
                Rule(conditions=(DEFENDER_BELOW_HALF_STRENGTH,), effects=(CRITICAL_HIT_4,)),
            ),
            only_source=True, lasts="this phase",
        ),
    },
    # The end of its Movement phase: an enemy unit within 12" is rotted (-1
    # Toughness) until the start of its next Movement phase.
    "Nurgle's Rot (Psychic)": {
        "phases": ("movement",), "turn": "own", "when": "end", "once": "phase",
        "target": "enemy", "range": 12.0, "effect": "unit_effect",
        "unit_effect": UnitEffect(toughness=-1, lasts="my next turn"),
    },
    # The start of the Fight phase: an enemy unit within 24" - PLAGUE LEGIONS
    # attacks against it +1 Damage.
    "Virulent Blessing (Psychic)": {
        "phases": ("fight",), "turn": "any", "when": "start", "once": "phase",
        "target": "enemy", "range": 24.0, "visible": True, "effect": "unit_effect",
        "unit_effect": UnitEffect(
            rules=(Rule(conditions=(ALWAYS,), effects=(PLUS_ONE_DAMAGE,)),),
            by_keyword="PLAGUE LEGIONS", lasts="this phase",
        ),
    },
    # Final Ingredient: once per battle, after its unit has fought and
    # destroyed a CHARACTER model - one more Plague for Afflicted enemy units.
    "Final Ingredient": {
        "phases": ("fight",), "turn": "any", "once": "battle", "target": "option",
        "options": _PLAGUES, "effect": "plague", "killed_keyword": "CHARACTER",
    },
    # Cornucophagus: a Plague chosen at the start of the battle, for enemy
    # units within Contagion Range of the bearer.
    "Cornucophagus": {
        "phases": "round_start", "turn": "any", "once": "battle", "required": True,
        "target": "option", "options": _PLAGUES, "effect": "plague", "near": True,
    },
    # Host of the Hybridised Pox: once per battle, in its Command phase - a
    # Plague for enemy units within Contagion Range of its unit.
    "Host of the Hybridised Pox": {
        "phases": ("command",), "turn": "own", "once": "battle", "target": "option",
        "options": _PLAGUES, "effect": "plague", "near": True,
    },
}

# After it shoots, what it does to the unit it hit (see
# app/services/in_game/unit_effects.py after_shooting).
AFTER_SHOOTING_EFFECTS = {
    # Enfeebled (an INFANTRY unit hit by its Plague Wind): -2" Move until the
    # end of the opponent's next turn.
    "Pestilent Fallout (Psychic)": UnitEffect(
        move=-2, required_keywords=("INFANTRY",), weapon="Plague Wind", lasts="their next turn"
    ),
    # Not a MONSTER or VEHICLE: +1 AP for friendly DEATH GUARD ranged attacks
    # against it this phase.
    "Hail of Corrosive Disease": UnitEffect(
        ranged_ap=1, by_keyword="DEATH GUARD", excluded_keywords=("MONSTER", "VEHICLE"),
        lasts="this phase",
    ),
    "Barrage of Filth": UnitEffect(no_cover=True, lasts="this phase"),
    # Afflicted until the start of its player's next turn.
    "Infused with the Blessings of Nurgle": UnitEffect(afflicted=True, lasts="my next turn"),
    # Friendly PLAGUE LEGIONS attacks against it re-roll the Wound roll, this
    # turn.
    "Death's Heads": UnitEffect(
        rules=(Rule(conditions=(ALWAYS,), effects=(REROLL_FAILED_WOUNDS,)),),
        by_keyword="PLAGUE LEGIONS", lasts="this turn",
    ),
}

# Lone Operative while near friendly units (distance, their keywords).
CONDITIONAL_LONE_OPERATIVE = {
    "Death Guard Defenders": (3.0, ("DEATH GUARD", "INFANTRY")),
    "Tendrilous Emissions": (3.0, ("DEATH GUARD", "VEHICLE")),
}
# +OC while leading (only for models with `keywords`).
LEADING_OC = {
    "Unclean Icon": 1,
    "Witherbone Pipes": {"bonus": 1, "keywords": ("POXWALKERS",)},
}
RALLIES = {"Blessed Icon of Disease": {"keywords": ("DEATH GUARD",), "range": 12.0, "once_per_battle": True}}
ELIGIBLE_AFTER = {"Hovering Death": {"fell_back": ("shoot", "charge")}}
CHARGE_REROLLS = {"Sickening Vitality"}
ADVANCE_REROLLS = {"Sickening Vitality", "Vile Vigour"}
REINFORCEMENT_DENIAL = {"Putrescent Fog (Aura)": 12.0}
SECURES_OBJECTIVES = {"Infected Outbreak": "command"}
AFTER_CHARGE_BATTLE_SHOCK = {"Horrifying Visage": (-1, ())}
FIGHT_START_BATTLE_SHOCK = {"Face of Death"}
ENEMY_AURAS = {
    "Mischief Makers": {
        "range": 2.0,
        "excluded": ("TITANIC",),
        "rules": (Rule(conditions=(MELEE_ATTACK,), effects=(MINUS_ONE_TO_HIT,)),),
    },
}
# Tactical Leader: a core Stratagem on its unit is 1CP less, once per battle
# round for the army.
STRATAGEM_DISCOUNTS = {"Tactical Leader (Once per battle round, per army)": {"cp": 1, "core": True}}
# Shriekworm Familiar: Fire Overwatch on its unit for 0CP, once per battle
# round.
STRATAGEM_COSTS = {"Shriekworm Familiar": {"Fire Overwatch": (0, False, "round")}}
# Lord of the Walking Pox: it sets up from Reserves as if a battle round
# later (the third, from the second).
RESERVE_ROUND_BONUS = {"Lord of the Walking Pox": 1}
# Warprot Talisman: once per battle, at the end of the opponent's turn,
# unengaged, it can go into Strategic Reserves.
TURN_END_RESERVES = {"Warprot Talisman": {"must_arrive": False, "once": "battle"}}
# Lord of the Death Guard (Mortarion): once a turn, one of -
# - Diseased Influence: an enemy unit ends a Normal, Advance or Fall Back move
#   within 8" of a friendly DEATH GUARD unit within 6" of it, not engaged:
#   that unit can make a Normal move of up to 5";
# - Inflamed Reprisal: in the opponent's Shooting phase, a friendly DEATH
#   GUARD unit within 6" of it that was shot can shoot back at the unit that
#   shot it, its Ballistic Skill worse by 1;
# - Boon of Death: in the Fight phase, a friendly DEATH GUARD unit within 6"
#   of it: each model destroyed by a melee attack before fighting stays to
#   fight on a 2+ (see unit_abilities.fights_on_death).
REACTIVE_MOVES = {
    "Lord of the Death Guard": {
        "trigger_range": 8.0, "reach": 5, "aura": 6.0, "keywords": ("DEATH GUARD",),
        "kinds": ("normal", "advance", "fall_back"), "shares": "Lord of the Death Guard",
    },
}
REACTIVE_SHOTS = {
    "Lord of the Death Guard": {
        "trigger": "shot_friend", "friend_shoots": True, "range": 6.0,
        "keywords": ("DEATH GUARD",), "worsen_bs": 1, "shares": "Lord of the Death Guard",
    },
}


# --- ENTRIES (generated) ---
# (name, description, [], []) - the abilities above, so they're seeded with
# their rules; their text is the datasheets'. Regenerated by a script from the
# local datasheet_abilities.json files.
ENTRIES = [
    ("Arch Contaminator", "While the bearer's unit is within range of an objective marker you control, each time a model in the bearer's unit makes an attack, you can re-roll the Wound roll.", [], []),
    ("Barrage of Filth", "In your Shooting phase, after this model has shot, select one enemy unit hit by one or more of those attacks. Until the end of the phase, that unit cannot have the Benefit of Cover.", [], []),
    ("Beckoning Blight", "Each time a PLAGUE LEGIONS unit from your army is set up on the battlefield using the Deep Strike ability, if it is set up wholly within 12\" of the bearer, it can be set up anywhere that is more than 6\" horizontally away from all enemy models, instead of more than 8\".", [], []),
    ("Bilemaw Blight", "At the start of your Shooting phase, until the end of the phase, add 12\" to the Range characteristics of the bearer's Plague Wind weapon.", [], []),
    ("Blessed Icon of Disease", "Once per battle, at the start of any phase, you can select one friendly DEATH GUARD unit that is Battle-shocked and within 12\" of this model. That unit is no longer Battle-shocked.", [], []),
    ("Blight Bombardment", "At the start of your Shooting phase, select one enemy unit within 30\" of and visible to this model. Until the end of the phase, each time a friendly DEATH GUARD model makes a ranged attack that targets that unit, re-roll a Hit roll of 1 (if that attack is made with a Blast weapon, you can re-roll the Hit roll instead).", [], []),
    ("Blinding Spray", "In the Fight phase, you can select one model from your army with this ability to use this ability. If you do, until the end of the phase, that model's unit has the Fights First ability. Each model can only be selected for this ability once per battle.", [], []),
    ("Blistering Fusillade", "If this unit has a Starting Strength of 5 or more, or if a CHARACTER is leading this unit, then each time a model in this unit makes a ranged attack that targets an Afflicted unit, improve the Strength and Armour Penetration characteristics of that attack by 1.", [], []),
    ("Cornucophagus", "In the Declare Battle Formations step select one Plague. Until the end of the battle, while an enemy unit is within Contagion Range of the bearer, that enemy unit has the effect of that Plague in addition to any other.", [], []),
    ("Daemon Lord of Nurgle (Aura)", "While a friendly PLAGUE LEGIONS unit is within 6\" of this model, add 1 to the Toughness characteristic of models in that unit.", [], []),
    ("Daemon Weapon of Nurgle", "Each time the bearer makes a melee attack, an unmodified Hit roll of 5+ scores a Critical Hit.", [], []),
    ("Death Guard Defenders", "While this model is within 3\" of one or more friendly DEATH GUARD INFANTRY units, this model has the Lone Operative ability.", [], []),
    ("Death's Heads", "In your Shooting phase, after this unit has shot, select one enemy unit hit by one or more of those attacks. Until the end of the turn, each time a friendly PLAGUE LEGIONS unit makes an attack that targets that unit, you can re-roll the Wound roll.", [], []),
    ("Diseased Malice", "Each time this model makes an attack that targets an Afflicted unit, add 1 to the Wound roll.", [], []),
    ("Eater Plague (Psychic)", "In your Shooting phase, you can select one enemy unit within 18\" of and visible to this PSYKER (excluding units with the Lone Operative ability that are not part of an Attached unit and are not within 12\" of this PSYKER) and roll one D6: on a 1, this PSYKER 's unit suffers D3 mortal wounds; on a 2-5, that enemy unit suffers D6 mortal wounds; on a 6, that enemy unit suffers D3+3 mortal wounds.", [], []),
    ("Entropic Knell", "In the Battle-shock step of your opponent's Command phase, each enemy unit within 6\" of the bearer that is below its Starting Strength must take a Battle-shock test, subtracting 1 from that test.", [], []),
    ("Eye of Affliction", "Ranged weapons equipped by models in the bearer's unit have the [IGNORES COVER] ability while targeting an Afflicted enemy unit.", [], []),
    ("Face of Death", "At the start of the Fight phase, each enemy unit within Engagement Range of the bearer's unit must take a Battle-shock test.", [], []),
    ("Final Ingredient", "Once per battle, after the bearer's unit has fought, if one or more CHARACTER models were destroyed as a result of those attacks, select one Plague. Until the end of the battle, while an enemy unit is Afflicted, that unit has the effect of the selected Plague in addition to any other.", [], []),
    ("Foul Infusion", "While this model is leading a unit, weapons equipped by models in that unit have the [LETHAL HITS] ability. In addition, each time a model in that unit makes an attack, a Critical Hit is scored on an unmodified Hit roll of 5+, instead of only a 6.", [], []),
    ("Gift of Contagion (Psychic)", "While this model is leading a unit, each time a model in that unit makes an attack that targets a unit that is Afflicted, that attack has the [SUSTAINED HITS 1] ability.", [], []),
    ("Hail of Corrosive Disease", "In your Shooting phase, after this model has shot, select one enemy unit (excluding MONSTERS and VEHICLES) hit by one or more of those attacks. Until the end of the phase, each time a friendly DEATH GUARD unit makes a ranged attack that targets that enemy unit, improve the Armour Penetration characteristic of that attack by 1. The same enemy unit can only be affected by this ability once per phase.", [], []),
    ("Helm of the Fly King", "While the bearer is leading a unit, models in that unit cannot be targeted by ranged attacks unless the attacking model is within 18\".", [], []),
    ("Horrifying Visage", "Each time this model ends a Charge move, select one enemy unit within Engagement Range of it. That unit must take a Battle-shock test, subtracting 1 from that test.", [], []),
    ("Host of the Hybridised Pox", "(Once per battle, per army) In your Command phase, you can use this ability. If you do, select one of the Plagues listed in Nurgle's Gift. Enemy units within Contagion Range of this unit also have the effect of that Plague in addition to your army's chosen Plague until the end of the battle.", [], []),
    ("Hovering Death", "This model is eligible to shoot and declare a charge in a turn in which it Fell Back.", [], []),
    ("Infected Outbreak", "At the end of your Command phase, if this unit is within range of an objective marker you control, that objective marker remains under your control until your opponent's Level of Control over that objective marker is greater than yours at the end of a phase.", [], []),
    ("Inflamed Infections", "At the start of the Fight phase, select one enemy unit within Engagement Range of this model. Until the end of the phase, each time this model makes an attack that targets that unit, an unmodified Hit roll of 5+ scores a Critical Hit. If that unit is Below Half-strength, an unmodified Hit roll of 4+ scores a Critical Hit instead.", [], []),
    ("Infused with the Blessings of Nurgle", "In your Shooting phase, each time this unit is selected to shoot, after this unit has shot, select one enemy unit hit by one or more of those attacks. Until the start of your next turn, that enemy unit is Afflicted.", [], []),
    ("Insectile Murmuration", "When this unit's attacks target a unit within Contagion Range of a friendly unit, those attacks can re-roll wound rolls of 1.", [], []),
    ("Lord of the Death Guard", "Once per turn, this model can use one of the following abilities. Diseased Influence: Just after an enemy unit ends a Normal, Advance or Fall Back move within 8\" of a friendly DEATH GUARD unit that is within 6\" of this model, if that DEATH GUARD unit is not within Engagement Range of one or more enemy units, it can make a Normal move of up to 5\". Boon of Death: In the Fight phase, when a friendly DEATH GUARD unit within 6\" of this model is selected as the target of an attack, this model can use this ability. If it does, until the end of the phase, each time a model in that DEATH GUARD unit is destroyed by a melee attack, if that model has not fought this phase, roll one D6. On a 2+, do not remove it from play; that destroyed model can fight after the attacking unit has finished making its attacks, and it is then removed from play. Inflamed Reprisal: In your opponent's Shooting phase, when a friendly DEATH GUARD unit within 6\" of this model is selected as the target of an attack, this model can use this ability. If it does, after the attacking unit has finished making its attacks, that DEATH GUARD unit can shoot as if it were your Shooting phase, but when resolving those attacks, worsen the BS characteristic of that attack by 1 and it can only target that enemy unit (and only if it is an eligible target).", [], []),
    ("Lord of the Walking Pox", "If the bearer is leading a POXWALKER unit, and is in Strategic Reserves, for the purposes of setting up that unit on the battlefield, treat the current battle round as the third battle round.", [], []),
    ("Malicious Calculations", "While this model is leading a unit, each time a model in that unit makes an attack, you can ignore any or all modifiers to that attack's Ballistic Skill or Weapon Skill characteristics and/or any or all modifiers to the Hit roll.", [], []),
    ("Miasma of Pestilence (Aura)", "While a friendly DEATH GUARD unit is within 6\" of this model, each time a ranged attack targets that unit, models in that unit have the Benefit of Cover against that attack.", [], []),
    ("Mischief Makers", "Each time an enemy unit (excluding TITANIC units) within Engagement Range of one or more units with this ability is selected to fight, until the end of the phase, each time a model in that enemy unit makes a melee attack, subtract 1 from the Hit roll.", [], []),
    ("Nurgle's Rot (Psychic)", "At the end of your Movement phase, you can select one enemy unit within 12\" of this model. Until the start of your next Movement phase, that unit is rotted. While a unit is rotted, subtract 1 from the Toughness characteristic of models in that unit.", [], []),
    ("Parasitic Woe-Reaper", "When this unit has fought, one model in this unit heals D3 wounds.", [], []),
    ("Pestilent Fallout (Psychic)", "In your Shooting phase, after this model has shot, select one enemy INFANTRY unit hit by one or more of those attacks made with its Plague Wind. Until the end of your opponent's next turn, that unit is enfeebled. While a unit is enfeebled, subtract 2\" from the Move characteristic of models in that unit.", [], []),
    ("Plagueveil", "This unit has -3\" detection range.", [], []),
    ("Putrescent Fog (Aura)", "Enemy units that are set up on the battlefield as Reinforcements cannot be set up within 12\" of this model.", [], []),
    ("Rejuvenating Swarm", "Attacks that target this unit with a S greater than this unit's T have -1 to wound rolls.", [], []),
    ("Revolting Regeneration (Enhancement)", "The bearer has the Feel No Pain 5+ ability.", [], []),
    ("Shriekworm Familiar", "Once per battle round, you can target the bearer's unit with the Fire Overwatch Stratagem for 0CP.", [], []),
    ("Sickening Vitality", "While this model is leading a unit, add 1\" to the Move characteristic of models in that unit and you can re-roll Advance and Charge rolls made for that unit.", [], []),
    ("Silent Bodyguard", "While a CHARACTER model is leading this unit, that CHARACTER model has the Feel No Pain 4+ ability.", [], []),
    ("Sorrowsyphon", "While the bearer is leading a POXWALKERS unit, add 1 to the Damage characteristic of the bearer's Plague Wind weapon. Each time the bearer makes one or more attacks with a Plague Wind weapon, after the bearer's unit has resolved its attacks, D3 Bodyguard models from the bearer's unit are destroyed.", [], []),
    ("Tactical Leader (Once per battle round, per army)", "When you target this unit with a core stratagem, that use is -1 CP.", [], []),
    ("Talisman of Burgeoning", "While the bearer is leading a unit, add 1 to the Toughness characteristic of POXWALKERS models in that unit.", [], []),
    ("Tank Hunters", "In your Shooting phase, each time a model in this unit makes an attack that targets a MONSTER or VEHICLE unit, add 1 to the Hit roll and add 1 to the Wound roll.", [], []),
    ("Tendrilous Emissions", "While the bearer is within 3\" of one or more friendly DEATH GUARD VEHICLE units, the bearer has the Lone Operative ability, and each time one of those VEHICLE units makes a ranged attack that targets an enemy unit visible to the bearer, re-roll a Wound roll of 1.", [], []),
    ("The Destroyer Hive", "While this model is leading a unit, each time a melee attack targets that unit, subtract 1 from the Hit roll.", [], []),
    ("Tome of Bounteous Blessings", "Each time a PLAGUE LEGIONS unit within 12\" of the bearer takes a Battle-shock test, add 1 to that test and, if that test is passed, one model in that unit regains up to D3 lost wounds (if that unit is a BATTLELINE unit and that test is passed, up to D3 destroyed models can be returned to that unit instead).", [], []),
    ("Unclean Icon", "While this model is leading a unit, add 1 to the Objective Control characteristic of models in that unit.", [], []),
    ("Vector of Disease", "While this model is leading a unit, melee weapons equipped by models in that unit have the [SUSTAINED HITS 1] and [LANCE] abilities.", [], []),
    ("Vile Vigour", "While the bearer is leading a unit, add 1\" to the Movement characteristic of models in that unit and you can re-roll Advance rolls made for that unit.", [], []),
    ("Virulent Aura", "While this model is leading a unit, each time a model in that unit makes a ranged attack, you can re-roll the Wound roll.", [], []),
    ("Virulent Blessing (Psychic)", "At the start of the Fight phase, you can select one enemy unit within 24\" and visible to this model. Until the end of the phase, each time an attack made by a PLAGUE LEGIONS model is allocated to a model in that unit, add 1 to the Damage characteristic of that attack.", [], []),
    ("Warprot Talisman", "Once per battle, at the end of your opponent's turn, if the bearer's unit is not within Engagement Range of one or more enemy units, you can remove it from the battlefield and place it into Strategic Reserves.", [], []),
    ("Witherbone Pipes", "While the bearer is leading a POXWALKERS unit, add 1 to the Objective Control characteristic of models in that unit, and each time that unit takes a Battle-shock or Leadership test, add 1 to that test.", [], []),
]
# --- end ENTRIES ---
