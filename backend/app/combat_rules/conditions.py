from __future__ import annotations

from collections.abc import Mapping

# Each condition is a hardcoded keyword + a function that inspects the current
# combat-resolution step and reports whether that condition is met. The keyword
# is what gets stored on a Condition row (app/models/condition.py) and seeded
# (app/seeds/conditions.py) so it can be attached to a WeaponAbility; the engine
# (app/services/combat.py) looks the function back up by that same keyword.
#
# To add another condition: write a `context -> bool` function below, register
# its keyword in CONDITIONS, then add a matching row in app/seeds/conditions.py.

# BELOW_HALF_STRENGTH, BELOW_STARTING_STRENGTH, DEFENDER_IN_RANGE_OF_OBJECTIVE,
# IN_RANGE_OF_OBJECTIVE and REMAINED_STATIONARY are positions a unit can be in
# that the calculator can't work out for itself, so the user says (see
# app/combat_rules/positions.py); conditions read them from the context's
# attacker_positions/defender_positions.

ALWAYS = "always"
ANTI_CHAOS_2 = "anti_chaos_2"
ANTI_CHARACTER_4 = "anti_character_4"
ANTI_CHARACTER_5 = "anti_character_5"
ANTI_DAEMON_4 = "anti_daemon_4"
ANTI_FLY_2 = "anti_fly_2"
ANTI_FLY_3 = "anti_fly_3"
ANTI_FLY_4 = "anti_fly_4"
ANTI_INFANTRY_2 = "anti_infantry_2"
ANTI_INFANTRY_3 = "anti_infantry_3"
ANTI_INFANTRY_4 = "anti_infantry_4"
ANTI_INFANTRY_5 = "anti_infantry_5"
ANTI_MONSTER_2 = "anti_monster_2"
ANTI_MONSTER_4 = "anti_monster_4"
ANTI_MONSTER_OR_VEHICLE_3 = "anti_monster_or_vehicle_3"
ANTI_MONSTER_OR_VEHICLE_4 = "anti_monster_or_vehicle_4"
ANTI_NON_MONSTER_OR_VEHICLE_2 = "anti_non_monster_or_vehicle_2"
ANTI_NON_VEHICLE_4 = "anti_non_vehicle_4"
ANTI_PSYKER_2 = "anti_psyker_2"
ANTI_PSYKER_4 = "anti_psyker_4"
ANTI_TITANIC_4 = "anti_titanic_4"
ANTI_VEHICLE_2 = "anti_vehicle_2"
ANTI_VEHICLE_3 = "anti_vehicle_3"
ANTI_VEHICLE_4 = "anti_vehicle_4"
ANTI_WALKER_2 = "anti_walker_2"
ATTACKER_DAMAGED = "attacker_damaged"
ATTACKER_IS_BATTLELINE = "attacker_is_battleline"
ATTACKER_IS_VEHICLE = "attacker_is_vehicle"
ATTACKER_LED_BY_CHARACTER = "attacker_led_by_character"
ATTACKER_STATIONARY = "attacker_stationary"
BELOW_HALF_STRENGTH = "below_half_strength"
BELOW_STARTING_STRENGTH = "below_starting_strength"
BEYOND_HALF_RANGE_ATTACK = "beyond_half_range_attack"
CHARGED = "charged"
# "While this unit is controlling an objective" (e.g. Unyielding in the Face
# of the Foe): its player controls an objective one of its models is on.
CONTROLLING_OBJECTIVE = "controlling_objective"
CRITICAL_HIT = "critical_hit"
CRITICAL_HIT_NOT_MONSTER_OR_VEHICLE = "critical_hit_not_monster_or_vehicle"
CRITICAL_WOUND = "critical_wound"
# The attacking model is on its Damaged: 1-N Wounds Remaining profile
# (DAMAGED_4 ... DAMAGED_10 - the brackets datasheets use).
DAMAGED_BRACKETS = (4, 5, 6, 7, 8, 9, 10)
DAMAGED_4, DAMAGED_5, DAMAGED_6, DAMAGED_7, DAMAGED_8, DAMAGED_9, DAMAGED_10 = (
    f"damaged_{n}" for n in DAMAGED_BRACKETS
)
DEFENDER_BATTLE_SHOCKED = "defender_battle_shocked"
DEFENDER_BELOW_HALF_STRENGTH = "defender_below_half_strength"
DEFENDER_BELOW_STARTING_STRENGTH = "defender_below_starting_strength"
DEFENDER_CONTROLLING_OBJECTIVE = "defender_controlling_objective"
DEFENDER_IN_RANGE_OF_OBJECTIVE = "defender_in_range_of_objective"
HALF_RANGE_ATTACK = "half_range_attack"
IN_RANGE_OF_OBJECTIVE = "in_range_of_objective"
# "There are no other units from your opponent's army within 6\" of the target".
ISOLATED_TARGET = "isolated_target"
MELEE_ATTACK = "melee_attack"
MELEE_WEAPON = "melee_weapon"
MOVED_LESS_THAN_3 = "moved_less_than_3"
NOT_PISTOL = "not_pistol"
PRE_WEAPON = "pre_weapon"
PRE_WEAPON_NOT_MONSTER_OR_VEHICLE = "pre_weapon_not_monster_or_vehicle"
RANGED_ATTACK = "ranged_attack"
RANGED_CRITICAL_HIT = "ranged_critical_hit"
RANGED_MOVED_LESS_THAN_3 = "ranged_moved_less_than_3"
RANGED_VS_OBJECTIVE_TARGET = "ranged_vs_objective_target"
RANGED_WEAPON = "ranged_weapon"
REMAINED_STATIONARY = "remained_stationary"
# Name of the Orks Waaagh! rule option that riles a unit up (see
# app/seeds/factions/orks/abilities.py), for "if this unit is riled up".
RILED_UP = "Riled Up"
RILED_UP_RANGED_CRITICAL_HIT = "riled_up_ranged_critical_hit"
# The calculator's Positioning: the attacking unit was set up on the
# battlefield this turn (e.g. it arrived from Reserves, or disembarked) - in a
# game, worked out (see app/routers/games.py).
SET_UP_THIS_TURN = "set_up_this_turn"
STATIONARY_RANGED_CRITICAL_HIT = "stationary_ranged_critical_hit"
STRENGTH_EXCEEDS_TOUGHNESS = "strength_exceeds_toughness"
TARGET_BEYOND_12 = "target_beyond_12"
TARGET_CAN_FLY = "target_can_fly"
TARGET_CANT_FLY = "target_cant_fly"
# The calculator's Positioning: the defending unit is engaged (with units of
# the attacking army). Only a MONSTER/VEHICLE unit can then be shot - at -1
# to hit, and not with [BLAST] weapons (17.03).
TARGET_ENGAGED = "target_engaged"
TARGET_FORTIFICATION = "target_fortification"
TARGET_HAS_CHARACTER = "target_has_character"
TARGET_INFANTRY = "target_infantry"
TARGET_IS_CLOSEST = "target_is_closest"
TARGET_ISOLATED = "target_isolated"
TARGET_LED_BY_CHARACTER = "target_led_by_character"
TARGET_MODEL_CHARACTER = "target_model_character"
TARGET_MODEL_VEHICLE = "target_model_vehicle"
TARGET_MONSTER_OR_VEHICLE = "target_monster_or_vehicle"
# "An enemy unit that does not have the IMPERIUM or CHAOS keywords" (e.g.
# Xenos Hunter).
TARGET_NOT_IMPERIUM_OR_CHAOS = "target_not_imperium_or_chaos"
TARGET_NOT_MONSTER_OR_VEHICLE = "target_not_monster_or_vehicle"
TARGET_TITANIC = "target_titanic"
TARGET_TITANIC_OR_TOWERING = "target_titanic_or_towering"
TARGET_VEHICLE = "target_vehicle"
TARGET_WITHIN_12 = "target_within_12"
TARGET_WITHIN_9 = "target_within_9"
# The calculator's Positioning (and, in a game, measured): the target is the
# closest eligible target.
TARGETING_CLOSEST_ELIGIBLE = "targeting_closest_eligible"
# The calculator's Positioning: the target is within 12" of the attacking
# unit - for Plunging Fire (22.05): a TOWERING model's ranged attacks then have
# +1 BS (not by or at AIRCRAFT).
WITHIN_12_OF_TARGET = "within_12_of_target"
# "An enemy unit within 9\" of this unit" (e.g. Purgatus Tactics).
WITHIN_9_OF_TARGET = "within_9_of_target"
WITHIN_HALF_RANGE = "within_half_range"
WITHOUT_DEVASTATING_WOUNDS = "without_devastating_wounds"


def always(context: dict) -> bool:
    # Unconditional - an ability using this "condition" simply always applies
    # its effects, regardless of step or roll (e.g. a static weapon/wargear trait).
    return True


def _anti(keyword: str, roll: int):
    # True at the wound step if the wound roll was `roll`+ against a
    # defending unit that contains a `keyword` model (e.g. "Anti-Titanic 4+").
    def check(context: dict) -> bool:
        return (
            context.get("step") == "wound"
            and context.get("roll", 0) >= roll
            and keyword in context.get("defender_keywords", set())
        )

    return check


def anti_chaos_2(context: dict) -> bool:
    # As anti_psyker_2, against a unit that contains a CHAOS model (e.g.
    # "Anti-Chaos 2+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 2
        and "CHAOS" in context.get("defender_keywords", set())
    )


def anti_character_4(context: dict) -> bool:
    # True at the wound step if the wound roll was a 4+ against a defending
    # unit that contains a CHARACTER model (e.g. for "Anti-Character 4+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 4
        and "CHARACTER" in context.get("defender_keywords", set())
    )


def anti_daemon_4(context: dict) -> bool:
    # As anti_psyker_2, for a wound roll of 4+ against a unit that contains a
    # DAEMON model (e.g. "Anti-Daemon 4+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 4
        and "DAEMON" in context.get("defender_keywords", set())
    )


def anti_fly_2(context: dict) -> bool:
    # True at the wound step if the wound roll was a 2+ against a defending
    # unit that contains a FLY model (e.g. for "Anti-Fly 2+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 2
        and "FLY" in context.get("defender_keywords", set())
    )


def anti_fly_4(context: dict) -> bool:
    # As anti_fly_2, on a 4+ (e.g. for "Anti-Fly 4+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 4
        and "FLY" in context.get("defender_keywords", set())
    )


def anti_infantry_2(context: dict) -> bool:
    # True at the wound step if the wound roll was a 2+ against a defending
    # unit that contains an INFANTRY model (e.g. for "Anti-Infantry 2+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 2
        and "INFANTRY" in context.get("defender_keywords", set())
    )


def anti_infantry_3(context: dict) -> bool:
    # True at the wound step if the wound roll was a 3+ against a defending
    # unit that contains an INFANTRY model (e.g. for "Anti-Infantry 3+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 3
        and "INFANTRY" in context.get("defender_keywords", set())
    )


def anti_infantry_4(context: dict) -> bool:
    # True at the wound step if the wound roll was a 4+ against a defending
    # unit that contains an INFANTRY model (e.g. for "Anti-Infantry 4+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 4
        and "INFANTRY" in context.get("defender_keywords", set())
    )


def anti_infantry_5(context: dict) -> bool:
    # As anti_infantry_4, for a wound roll of 5+ (e.g. "Anti-Infantry 5+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 5
        and "INFANTRY" in context.get("defender_keywords", set())
    )


def anti_monster_4(context: dict) -> bool:
    # True at the wound step if the wound roll was a 4+ against a defending
    # unit that contains a MONSTER model (e.g. for "Anti-Monster 4+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 4
        and "MONSTER" in context.get("defender_keywords", set())
    )


def _anti_monster_or_vehicle(roll: int, against: bool = True):
    # True at the wound step if the wound roll was `roll`+ against a defending
    # unit that contains a MONSTER or VEHICLE model ("ANTI-MONSTER/VEHICLE
    # 3+") - or, with against=False, one with neither ("ANTI-non-
    # MONSTER/VEHICLE 2+").
    def check(context: dict) -> bool:
        return (
            context.get("step") == "wound"
            and context.get("roll", 0) >= roll
            and target_monster_or_vehicle(context) == against
        )

    return check


def anti_non_vehicle_4(context: dict) -> bool:
    # True at the wound step if the wound roll was a 4+ against a defending
    # unit with no VEHICLE model (e.g. for "ANTI-non-VEHICLE 4+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 4
        and "VEHICLE" not in context.get("defender_keywords", set())
    )


def anti_psyker_2(context: dict) -> bool:
    # As anti_infantry_2, against a unit that contains a PSYKER model (e.g.
    # for "Anti-Psyker 2+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 2
        and "PSYKER" in context.get("defender_keywords", set())
    )


def anti_psyker_4(context: dict) -> bool:
    # As anti_psyker_2, for a wound roll of 4+ (e.g. "Anti-Psyker 4+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 4
        and "PSYKER" in context.get("defender_keywords", set())
    )


def anti_vehicle_2(context: dict) -> bool:
    # True at the wound step if the wound roll was a 2+ against a defending
    # unit that contains a VEHICLE model (e.g. for "Anti-Vehicle 2+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 2
        and "VEHICLE" in context.get("defender_keywords", set())
    )


def anti_vehicle_3(context: dict) -> bool:
    # True at the wound step if the wound roll was a 3+ against a defending
    # unit that contains a VEHICLE model (e.g. for "Anti-Vehicle 3+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 3
        and "VEHICLE" in context.get("defender_keywords", set())
    )


def anti_vehicle_4(context: dict) -> bool:
    # True at the wound step if the wound roll was a 4+ against a defending
    # unit that contains a VEHICLE model (e.g. for "Anti-Vehicle 4+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 4
        and "VEHICLE" in context.get("defender_keywords", set())
    )


def anti_walker_2(context: dict) -> bool:
    # True at the wound step if the wound roll was a 2+ against a defending
    # unit that contains a WALKER model (e.g. for "Anti-Walker 2+").
    return (
        context.get("step") == "wound"
        and context.get("roll", 0) >= 2
        and "WALKER" in context.get("defender_keywords", set())
    )


def attacker_damaged(context: dict) -> bool:
    # True at the pre-hit check while the attacking model is on its Damaged
    # profile (the calculator's "attacking model is Damaged" modifier) - e.g.
    # "Damaged: 1-5 wounds remaining ... subtract 1 from the Hit roll".
    return context.get("step") == "pre_hit" and bool(context.get("attacker_damaged"))


def attacker_is_battleline(context: dict) -> bool:
    # True at every step (like `always`) when the attacking unit contains a
    # BATTLELINE model (e.g. Conqueror Imperative's improved AP).
    return "BATTLELINE" in context.get("attacker_keywords", set())


def attacker_is_vehicle(context: dict) -> bool:
    # True at every step (like `always`) when the attacking unit contains a
    # VEHICLE model (e.g. Methodical Brutality's +1 to wound).
    return "VEHICLE" in context.get("attacker_keywords", set())


def attacker_led_by_character(context: dict) -> bool:
    # As target_led_by_character, for the attacking unit - e.g. "while a
    # CHARACTER model is leading this unit, add 1 to the Hit roll".
    per_model = context.get("attacker_unit_model_keywords", [])
    return any("CHARACTER" in keywords for keywords in per_model) and any(
        "CHARACTER" not in keywords for keywords in per_model
    )


def attacker_stationary(context: dict) -> bool:
    # At every step: the attacking unit Remained Stationary this turn.
    return REMAINED_STATIONARY in context.get("attacker_positions", set())


def beyond_half_range_attack(context: dict) -> bool:
    # The opposite of half_range_attack: an attack whose target isn't within
    # half range, at its pre-hit check - e.g. [CONVERSION] ("not within 12\""
    # on a 24\" weapon).
    return context.get("step") == "pre_hit" and not context.get("half_range", False)


def charged(context: dict) -> bool:
    # True at every step when the attacking unit made a Charge move this turn
    # (the calculator's "charged this turn" modifier) - e.g. [LANCE].
    return bool(context.get("charged"))


def critical_hit(context: dict) -> bool:
    # True when the roll just made was a hit roll, and it came up a natural 6
    # (or 5+, for an attack that scores Critical Hits on a 5+ - see
    # critical_hit_5 in effects.py).
    return context.get("step") == "hit" and context.get("roll", 0) >= context.get(
        "critical_hit_on", 6
    )


def critical_hit_not_monster_or_vehicle(context: dict) -> bool:
    # A critical hit against a defending unit with no MONSTER or VEHICLE model
    # (e.g. for "LETHAL HITS: non-MONSTER/VEHICLE").
    return critical_hit(context) and target_not_monster_or_vehicle(context)


def critical_wound(context: dict) -> bool:
    # True when the roll just made was a wound roll, and it came up a natural 6.
    return context.get("step") == "wound" and context.get("roll") == 6


def _damaged(bracket: int):
    # At every step: the attacking model is on its Damaged: 1-`bracket`
    # Wounds Remaining profile (see combat._damaged_bracket - a model without
    # one never is).
    def check(context: dict) -> bool:
        return context.get("attacker_damaged_bracket") == bracket

    return check


def defender_battle_shocked(context: dict) -> bool:
    # True at every step while the defending unit is Battle-shocked (the
    # calculator's "defender is Battle-shocked" modifier) - e.g. the Chaos
    # Knights' Doom.
    return bool(context.get("defender_battle_shocked"))


def defender_below_half_strength(context: dict) -> bool:
    # As defender_below_starting_strength, for Below Half-strength.
    return BELOW_HALF_STRENGTH in context.get("defender_positions", set())


def defender_below_starting_strength(context: dict) -> bool:
    # True at every step while the defending unit is below its Starting
    # Strength (ticked under the calculator's Positioning) - Below
    # Half-strength counts too.
    positions = context.get("defender_positions", set())
    return BELOW_STARTING_STRENGTH in positions or BELOW_HALF_STRENGTH in positions


def defender_controlling_objective(context: dict) -> bool:
    # True at every step while the defending unit is controlling an objective
    # (ticked under Positioning, or worked out in a game).
    return CONTROLLING_OBJECTIVE in context.get("defender_positions", set())


def defender_in_range_of_objective(context: dict) -> bool:
    # True at every step while the defending unit is within range of an
    # objective marker (ticked under the calculator's Positioning) - e.g.
    # Scriptural Prognosis.
    return IN_RANGE_OF_OBJECTIVE in context.get("defender_positions", set())


def half_range_attack(context: dict) -> bool:
    # True at the pre-hit check of an attack whose target is within half range
    # - e.g. "each time a model makes an attack that targets a unit within half
    # range, re-roll a Hit roll of 1". (within_half_range is the once-per-weapon
    # check, for abilities that add attacks.)
    return context.get("step") == "pre_hit" and context.get("half_range", False)


def melee_attack(context: dict) -> bool:
    # As ranged_attack, for a melee attack - e.g. "each time a melee attack
    # targets this unit, subtract 1 from the Hit roll".
    return context.get("step") == "pre_hit" and not context.get("is_ranged", True)


def melee_weapon(context: dict) -> bool:
    # At every step: the attack is made with a melee weapon (MELEE_ATTACK is
    # only its pre-hit check) - e.g. with CRITICAL_HIT, a melee [SUSTAINED
    # HITS].
    return not context.get("is_ranged", True)


def moved_less_than_3(context: dict) -> bool:
    # True at the pre-hit check if the attacking unit is unengaged, wasn't set
    # up on the battlefield this turn and no model in it moved more than 3"
    # this turn ([HEAVY], 24.16).
    return (
        context.get("step") == "pre_hit"
        and context.get("moved_less_than_3", False)
        and not context.get("in_engagement_range", False)
        and SET_UP_THIS_TURN not in context.get("attacker_positions", set())
    )


def not_pistol(context: dict) -> bool:
    # At every step: the attack isn't made with a [PISTOL] weapon.
    return "Pistol" not in context.get("weapon_ability_names", set())


def pre_weapon(context: dict) -> bool:
    # Checked once per weapon (not per attack) - for effects that add attacks
    # to the weapon (e.g. "+2 Attacks"), which would otherwise be added again
    # at every step of every attack.
    return context.get("step") == "pre_weapon"


def pre_weapon_not_monster_or_vehicle(context: dict) -> bool:
    # Checked once per weapon (not per attack): the defending unit has no
    # MONSTER or VEHICLE model - e.g. for Blitz Dem Gitz!'s extra attacks.
    return context.get("step") == "pre_weapon" and target_not_monster_or_vehicle(context)


def ranged_attack(context: dict) -> bool:
    # True at the pre-hit check of a ranged attack - e.g. Stealth's -1 to hit
    # for ranged attacks targeting the unit.
    return context.get("step") == "pre_hit" and context.get("is_ranged", False)


def ranged_critical_hit(context: dict) -> bool:
    # A critical hit with a ranged weapon (e.g. "ranged weapons have
    # [SUSTAINED HITS 1]").
    return critical_hit(context) and context.get("is_ranged", False)


def ranged_moved_less_than_3(context: dict) -> bool:
    # Like moved_less_than_3, but only for a ranged weapon - e.g. for granting
    # Heavy to a unit's ranged weapons without affecting its melee weapons.
    return moved_less_than_3(context) and context.get("is_ranged", False)


def ranged_vs_objective_target(context: dict) -> bool:
    # A ranged attack against a unit within range of an objective marker
    # (ticked under Positioning) - e.g. the War Dog Brigand's [IGNORES COVER].
    return context.get("is_ranged", False) and defender_in_range_of_objective(context)


def ranged_weapon(context: dict) -> bool:
    # At every step: the attack is made with a ranged weapon (RANGED_ATTACK is
    # only its pre-hit check).
    return bool(context.get("is_ranged", False))


def riled_up_ranged_critical_hit(context: dict) -> bool:
    # A critical hit with a ranged weapon while the attacking unit is riled up
    # (e.g. Even More Dakka's [SUSTAINED HITS 1]).
    return (
        critical_hit(context)
        and context.get("is_ranged", False)
        and RILED_UP in context.get("attacker_options", set())
    )


def stationary_ranged_critical_hit(context: dict) -> bool:
    # As ranged_critical_hit, while the attacking unit Remained Stationary
    # (ticked under the calculator's Positioning) - e.g. Punishing Salvoes.
    return ranged_critical_hit(context) and REMAINED_STATIONARY in context.get(
        "attacker_positions", set()
    )


def strength_exceeds_toughness(context: dict) -> bool:
    # True at the wound step when the attack's Strength is greater than the
    # Toughness of the model it's against - e.g. Unyielding Forms' -1 to wound.
    return (
        context.get("step") == "wound"
        and context.get("strength", 0) > context.get("toughness", 0)
    )


def target_beyond_12(context: dict) -> bool:
    # At every step: the target is more than 12" from the attacking unit.
    return not target_within_12(context)


def target_can_fly(context: dict) -> bool:
    # At every step: the defending unit has a FLY model - e.g. Airborne
    # Predator ("a unit that can FLY").
    return "FLY" in context.get("defender_keywords", set())


def target_cant_fly(context: dict) -> bool:
    # At every step: the defending unit has no FLY model - e.g. Strafing Run.
    return "FLY" not in context.get("defender_keywords", set())


def target_fortification(context: dict) -> bool:
    # At every step: the defending unit has a FORTIFICATION model.
    return "FORTIFICATION" in context.get("defender_keywords", set())


def target_has_character(context: dict) -> bool:
    # True at every step when the defending unit contains a CHARACTER model -
    # e.g. "while a CHARACTER model is leading this unit" on a defensive rule.
    return "CHARACTER" in context.get("defender_keywords", set())


def target_infantry(context: dict) -> bool:
    # True at every step when the defending unit contains an INFANTRY model -
    # e.g. "each time this model makes an attack ... that targets an INFANTRY
    # unit, add 1 to the Hit roll".
    return "INFANTRY" in context.get("defender_keywords", set())


def target_is_closest(context: dict) -> bool:
    # At every step: the target is the closest eligible target.
    return TARGETING_CLOSEST_ELIGIBLE in context.get("attacker_positions", set())


def target_isolated(context: dict) -> bool:
    # True at every step while no other units from the defender's army are
    # within 6\" of it (ticked under Positioning) - e.g. the War Dog Stalker.
    return ISOLATED_TARGET in context.get("attacker_positions", set())


def target_led_by_character(context: dict) -> bool:
    # True at every step when the defending unit is a CHARACTER leading a unit:
    # it has at least one CHARACTER model and at least one other model. (A lone
    # CHARACTER isn't leading anything.)
    per_model = context.get("defender_model_keywords", [])
    return any("CHARACTER" in keywords for keywords in per_model) and any(
        "CHARACTER" not in keywords for keywords in per_model
    )


def target_model_character(context: dict) -> bool:
    # A defending CHARACTER model (checked per model) - e.g. an enhancement's
    # Feel No Pain for its bearer alone, rather than the unit it's leading.
    return "CHARACTER" in context.get("target_model_keywords", set())


def target_model_vehicle(context: dict) -> bool:
    # A defending VEHICLE model (checked per model) - e.g. Omnissiah's
    # Blessing's Feel No Pain for a VEHICLE model it repaired.
    return "VEHICLE" in context.get("target_model_keywords", set())


def target_monster_or_vehicle(context: dict) -> bool:
    # True at every step (like `always`) when the defending unit contains a
    # MONSTER or VEHICLE model - e.g. for a +1 to hit against big targets.
    defender_keywords = context.get("defender_keywords", set())
    return "MONSTER" in defender_keywords or "VEHICLE" in defender_keywords


def target_not_imperium_or_chaos(context: dict) -> bool:
    # True at every step when the defending unit has no IMPERIUM or CHAOS
    # model - e.g. Xenos Hunter's +1 to hit.
    keywords = context.get("defender_keywords", set())
    return "IMPERIUM" not in keywords and "CHAOS" not in keywords


def target_not_monster_or_vehicle(context: dict) -> bool:
    # The opposite of target_monster_or_vehicle, at every step - e.g. for a
    # HUNTER: MONSTER/VEHICLE profile that can't attack anything else.
    return not target_monster_or_vehicle(context)


def target_titanic(context: dict) -> bool:
    # True at every step when the defending unit has a TITANIC model - e.g.
    # Titanic Duel's full re-rolls.
    return "TITANIC" in context.get("defender_keywords", set())


def target_titanic_or_towering(context: dict) -> bool:
    # At every step: the defending unit has a TITANIC or TOWERING model.
    return bool({"TITANIC", "TOWERING"} & context.get("defender_keywords", set()))


def target_vehicle(context: dict) -> bool:
    # At every step: the defending unit has a VEHICLE model.
    return "VEHICLE" in context.get("defender_keywords", set())


def target_within_12(context: dict) -> bool:
    # At every step: the target is within 12" of the attacking unit.
    return WITHIN_12_OF_TARGET in context.get("attacker_positions", set())


def target_within_9(context: dict) -> bool:
    # True at every step while the target is within 9" of the attacking unit
    # (ticked under Positioning, or measured in a game) - e.g. Purgatus
    # Tactics.
    return WITHIN_9_OF_TARGET in context.get("attacker_positions", set())


def within_half_range(context: dict) -> bool:
    # True at the once-per-weapon pre-weapon check if the shooting model is
    # within half the weapon's range (e.g. for a Rapid Fire weapon ability).
    return context.get("step") == "pre_weapon" and context.get("half_range", False)


def without_devastating_wounds(context: dict) -> bool:
    # The attack's weapon doesn't have [DEVASTATING WOUNDS] of its own - e.g.
    # "(excluding [DEVASTATING WOUNDS] attacks)".
    return "Devastating Wounds" not in context.get("weapon_ability_names", set())


CORE_CONDITIONS = {
    ALWAYS: always,
    ANTI_CHAOS_2: anti_chaos_2,
    ANTI_CHARACTER_4: anti_character_4,
    ANTI_CHARACTER_5: _anti("CHARACTER", 5),
    ANTI_DAEMON_4: anti_daemon_4,
    ANTI_FLY_2: anti_fly_2,
    ANTI_FLY_3: _anti("FLY", 3),
    ANTI_FLY_4: anti_fly_4,
    ANTI_INFANTRY_2: anti_infantry_2,
    ANTI_INFANTRY_3: anti_infantry_3,
    ANTI_INFANTRY_4: anti_infantry_4,
    ANTI_INFANTRY_5: anti_infantry_5,
    ANTI_MONSTER_2: _anti("MONSTER", 2),
    ANTI_MONSTER_4: anti_monster_4,
    ANTI_MONSTER_OR_VEHICLE_3: _anti_monster_or_vehicle(3),
    ANTI_MONSTER_OR_VEHICLE_4: _anti_monster_or_vehicle(4),
    ANTI_NON_MONSTER_OR_VEHICLE_2: _anti_monster_or_vehicle(2, against=False),
    ANTI_NON_VEHICLE_4: anti_non_vehicle_4,
    ANTI_PSYKER_2: anti_psyker_2,
    ANTI_PSYKER_4: anti_psyker_4,
    ANTI_TITANIC_4: _anti("TITANIC", 4),
    ANTI_VEHICLE_2: anti_vehicle_2,
    ANTI_VEHICLE_3: anti_vehicle_3,
    ANTI_VEHICLE_4: anti_vehicle_4,
    ANTI_WALKER_2: anti_walker_2,
    ATTACKER_DAMAGED: attacker_damaged,
    ATTACKER_IS_BATTLELINE: attacker_is_battleline,
    ATTACKER_IS_VEHICLE: attacker_is_vehicle,
    ATTACKER_LED_BY_CHARACTER: attacker_led_by_character,
    ATTACKER_STATIONARY: attacker_stationary,
    BEYOND_HALF_RANGE_ATTACK: beyond_half_range_attack,
    CHARGED: charged,
    CRITICAL_HIT: critical_hit,
    CRITICAL_HIT_NOT_MONSTER_OR_VEHICLE: critical_hit_not_monster_or_vehicle,
    CRITICAL_WOUND: critical_wound,
    **{f"damaged_{n}": _damaged(n) for n in DAMAGED_BRACKETS},
    DEFENDER_BATTLE_SHOCKED: defender_battle_shocked,
    DEFENDER_BELOW_HALF_STRENGTH: defender_below_half_strength,
    DEFENDER_BELOW_STARTING_STRENGTH: defender_below_starting_strength,
    DEFENDER_CONTROLLING_OBJECTIVE: defender_controlling_objective,
    DEFENDER_IN_RANGE_OF_OBJECTIVE: defender_in_range_of_objective,
    HALF_RANGE_ATTACK: half_range_attack,
    MELEE_ATTACK: melee_attack,
    MELEE_WEAPON: melee_weapon,
    MOVED_LESS_THAN_3: moved_less_than_3,
    NOT_PISTOL: not_pistol,
    PRE_WEAPON: pre_weapon,
    PRE_WEAPON_NOT_MONSTER_OR_VEHICLE: pre_weapon_not_monster_or_vehicle,
    RANGED_ATTACK: ranged_attack,
    RANGED_CRITICAL_HIT: ranged_critical_hit,
    RANGED_MOVED_LESS_THAN_3: ranged_moved_less_than_3,
    RANGED_VS_OBJECTIVE_TARGET: ranged_vs_objective_target,
    RANGED_WEAPON: ranged_weapon,
    RILED_UP_RANGED_CRITICAL_HIT: riled_up_ranged_critical_hit,
    STATIONARY_RANGED_CRITICAL_HIT: stationary_ranged_critical_hit,
    STRENGTH_EXCEEDS_TOUGHNESS: strength_exceeds_toughness,
    TARGET_BEYOND_12: target_beyond_12,
    TARGET_CANT_FLY: target_cant_fly,
    TARGET_CAN_FLY: target_can_fly,
    TARGET_FORTIFICATION: target_fortification,
    TARGET_HAS_CHARACTER: target_has_character,
    TARGET_INFANTRY: target_infantry,
    TARGET_ISOLATED: target_isolated,
    TARGET_IS_CLOSEST: target_is_closest,
    TARGET_LED_BY_CHARACTER: target_led_by_character,
    TARGET_MODEL_CHARACTER: target_model_character,
    TARGET_MODEL_VEHICLE: target_model_vehicle,
    TARGET_MONSTER_OR_VEHICLE: target_monster_or_vehicle,
    TARGET_NOT_IMPERIUM_OR_CHAOS: target_not_imperium_or_chaos,
    TARGET_NOT_MONSTER_OR_VEHICLE: target_not_monster_or_vehicle,
    TARGET_TITANIC: target_titanic,
    TARGET_TITANIC_OR_TOWERING: target_titanic_or_towering,
    TARGET_VEHICLE: target_vehicle,
    TARGET_WITHIN_12: target_within_12,
    TARGET_WITHIN_9: target_within_9,
    WITHIN_HALF_RANGE: within_half_range,
    WITHOUT_DEVASTATING_WOUNDS: without_devastating_wounds,
}


class _Conditions(Mapping):
    # CORE_CONDITIONS plus each faction's own (its conditions.py CONDITIONS,
    # where it has one), looked up like a dict. Built on first use rather than
    # at import, since faction files import this one.
    _combined: dict | None = None

    def __getitem__(self, keyword: str):
        return self._all()[keyword]

    def __iter__(self):
        return iter(self._all())

    def __len__(self) -> int:
        return len(self._all())

    def _all(self) -> dict:
        if self._combined is None:
            from app.seeds.factions import FACTIONS

            combined = dict(CORE_CONDITIONS)
            for faction in FACTIONS:
                for keyword, check in getattr(
                    getattr(faction, "conditions", None), "CONDITIONS", {}
                ).items():
                    if keyword in combined:
                        raise ValueError(f"condition {keyword!r} is defined more than once")
                    combined[keyword] = check
            self._combined = combined
        return self._combined


# Every condition, core and faction: {keyword: check}.
CONDITIONS = _Conditions()
