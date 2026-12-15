# Death Guard conditions - checks for its own rules (Nurgle's Gift's Afflicted
# enemy units), shaped like the core ones in app/combat_rules/conditions.py,
# which combines them.

TARGET_IS_AFFLICTED = "target_is_afflicted"
ATTACKER_IS_AFFLICTED = "attacker_is_afflicted"
# A defending POXWALKERS model (checked per model) - Talisman of Burgeoning.
TARGET_MODEL_POXWALKER = "target_model_poxwalker"
# The attacking unit is controlling an objective (its player controls one it's
# within range of) - Arch Contaminator. Read from the attacker's positions.
ATTACKER_CONTROLLING_OBJECTIVE = "attacker_controlling_objective"
# The attack's made with a Plague Wind weapon (either profile) - Sorrowsyphon.
PLAGUE_WIND_WEAPON = "plague_wind_weapon"
# The attacking unit has POXWALKERS models (a CHARACTER in it is leading
# them) - Sorrowsyphon.
ATTACKER_WITH_POXWALKERS = "attacker_with_poxwalkers"

# Positions (see app/combat_rules/positions.py): the target is Afflicted (asked
# of the attacking side, whose rules it changes) - or the attacking unit is
# (asked of the defending side).
TARGET_AFFLICTED = "target_afflicted"
ATTACKER_AFFLICTED = "attacker_afflicted"


def target_is_afflicted(context: dict) -> bool:
    # True at every step while the defending unit is Afflicted - e.g. within
    # Contagion Range of the attacking army's DEATH GUARD models (ticked under
    # Positioning; in a game, measured).
    return TARGET_AFFLICTED in context.get("attacker_positions", set())


def attacker_is_afflicted(context: dict) -> bool:
    # True at every step while the attacking unit is Afflicted by the
    # defending army - e.g. Skullsquirm Blight.
    return ATTACKER_AFFLICTED in context.get("defender_positions", set())


def target_model_poxwalker(context: dict) -> bool:
    return "POXWALKERS" in context.get("target_model_keywords", set())


def attacker_controlling_objective(context: dict) -> bool:
    from app.combat_rules.conditions import CONTROLLING_OBJECTIVE

    return CONTROLLING_OBJECTIVE in context.get("attacker_positions", set())


def plague_wind_weapon(context: dict) -> bool:
    return str(context.get("weapon_name", "")).lower().startswith("plague wind")


def attacker_with_poxwalkers(context: dict) -> bool:
    return "POXWALKERS" in context.get("attacker_keywords", set())


CONDITIONS = {
    TARGET_IS_AFFLICTED: target_is_afflicted,
    ATTACKER_IS_AFFLICTED: attacker_is_afflicted,
    TARGET_MODEL_POXWALKER: target_model_poxwalker,
    ATTACKER_CONTROLLING_OBJECTIVE: attacker_controlling_objective,
    PLAGUE_WIND_WEAPON: plague_wind_weapon,
    ATTACKER_WITH_POXWALKERS: attacker_with_poxwalkers,
}

# Seeded Condition rows: (keyword, name, description).
ENTRIES = [
    (
        TARGET_IS_AFFLICTED,
        "Target Is Afflicted",
        "The defending unit is Afflicted (e.g. within Contagion Range of the attacking army's "
        "DEATH GUARD models). Applies at every step.",
    ),
    (
        ATTACKER_IS_AFFLICTED,
        "Attacker Is Afflicted",
        "The attacking unit is Afflicted by the defending army. Applies at every step.",
    ),
    (
        TARGET_MODEL_POXWALKER,
        "Target Model Is a Poxwalker",
        "The defending model is a POXWALKERS model (checked per model).",
    ),
    (
        ATTACKER_CONTROLLING_OBJECTIVE,
        "Attacker Controlling an Objective",
        "The attacking unit is within range of an objective marker its player controls "
        "(ticked under Positioning; in a game, measured). Applies at every step.",
    ),
    (
        PLAGUE_WIND_WEAPON,
        "Plague Wind Weapon",
        "The attack is made with a Plague Wind weapon. Applies at every step.",
    ),
    (
        ATTACKER_WITH_POXWALKERS,
        "Attacker Has Poxwalkers",
        "The attacking unit has POXWALKERS models (a CHARACTER in it is leading them). "
        "Applies at every step.",
    ),
]
