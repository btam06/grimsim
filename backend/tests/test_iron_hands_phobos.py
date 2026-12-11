"""Code-side pieces of the Phobos Shadow Force and Medusa's Wrath detachments
(their data is local - see app/data/README.md): the attacker-is-VEHICLE
condition, The Flesh is Weak and Armoured Wrath's abilities, and the second
tiers of Strike from the Shadows and Methodical Brutality."""

from app.combat_rules.conditions import (
    ATTACKER_IS_VEHICLE,
    CONDITIONS,
    CRITICAL_HIT,
    TARGET_MODEL_CHARACTER,
)
from app.combat_rules.effects import (
    AUTO_PASS_WOUND,
    FEEL_NO_PAIN_5,
    PLUS_ONE_TO_WOUND,
    PLUS_ONE_TOUGHNESS,
    REROLL_ONE_HIT_OR_WOUND,
)
from app.seeds import conditions as condition_seeds
from app.seeds import stratagems
from app.seeds.factions.space_marines import datasheet_abilities


def test_attacker_is_vehicle():
    check = CONDITIONS[ATTACKER_IS_VEHICLE]
    assert check({"attacker_keywords": {"VEHICLE", "ADEPTUS ASTARTES"}})
    assert not check({"attacker_keywords": {"INFANTRY"}})
    assert not check({})
    assert ATTACKER_IS_VEHICLE in {row[0] for row in condition_seeds.ENTRIES}


def _entry(name):
    return next(e for e in datasheet_abilities.ENTRIES if e[0] == name)


def test_the_flesh_is_weak():
    _, _, conditions, effects = _entry("The Flesh is Weak")
    assert FEEL_NO_PAIN_5 in effects
    (rule,) = datasheet_abilities.RULES["The Flesh is Weak"]
    assert rule.side == "defender" and rule.effects == (PLUS_ONE_TOUGHNESS,)
    assert rule.conditions == (TARGET_MODEL_CHARACTER,)


def test_armoured_wrath():
    assert REROLL_ONE_HIT_OR_WOUND in _entry("Armoured Wrath")[3]


def test_stratagem_second_tiers():
    (lethal,) = stratagems.rules("Strike from the Shadows")
    assert (lethal.conditions, lethal.effects) == ((CRITICAL_HIT,), (AUTO_PASS_WOUND,))
    (vehicle,) = stratagems.rules("Methodical Brutality")
    assert (vehicle.conditions, vehicle.effects) == ((ATTACKER_IS_VEHICLE,), (PLUS_ONE_TO_WOUND,))
