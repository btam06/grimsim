from app.combat_rules import UnitEffect

# Adeptus Mechanicus stratagems' code-defined parts, by stratagem name (see
# app/seeds/stratagems.py, which combines every faction's).

# Rule options a stratagem makes active for the unit it's used on, as if they'd
# been picked under the calculator's Faction Rules (only for a unit with the
# ability they belong to): {stratagem name: (option name, ...)}.
GRANTED_OPTIONS = {
    # "The Conqueror Imperative and Protector Imperative are both active."
    "Transcendent Cogitation": ("Protector Imperative", "Conqueror Imperative"),
}

# How stratagems with a game action carry it out, where that depends on the
# stratagem (see app/services/in_game/stratagem_actions.py): {stratagem name:
# config}.
ACTIONS = {
    # Cohort Acquisitus: at the start of the opponent's Movement phase, an
    # unengaged RECON AUGURY unit has -3" detection range until the end of the
    # turn.
    "Repolarised Augurs": {"detection": -3.0, "start_of_phase": True, "unengaged": True},
    # Consolidation moves of up to 6", provided the unit ends within range of
    # its Acquisition objective marker - not for a unit within 3" of an enemy.
    "Priority Reclamation": {
        "distance": 6.0,
        "ending_within": "Acquisition",
        "enemy_clear": 3.0,
    },
    # An objective marker within 24" of the TECH-PRIEST model is also an
    # Acquisition one.
    "Infoslave Skull": {
        "selection": "Acquisition",
        "model_keywords": ("TECH-PRIEST",),
        "within": 24.0,
    },
    # The unit must be within range of its Acquisition objective marker, and
    # the transport ADEPTUS MECHANICUS.
    "Reactive Safeguard": {
        "within": "Acquisition",
        "transport_keywords": ("ADEPTUS MECHANICUS",),
    },
    # --- Data-Psalm Conclave ---
    # Just after an enemy unit selects the unit as a target (offered then).
    "Luminescent Blessing": {"on_targeted": True},
    # ...and each of its models destroyed that hasn't fought this phase
    # stays to fight on a 4+.
    "Verse of Vengeance": {"on_targeted": True, "fights_on_death": 4},
    # An enemy unit within 18" takes a Battle-shock test; failing it, -1 to
    # its Hit rolls until the start of its player's next Command phase.
    "Tribute of Emphatic Veneration": {
        "enemy": {"range": 18.0},
        "battle_shock": 0,
        "fail_effect": UnitEffect(hit=-1, lasts="my next turn"),
    },
    # A D6 for each enemy unit within 6" of its CULT MECHANICUS models (+1 if
    # one of those is an ELECTRO-PRIEST): on a 5+, D3 mortal wounds.
    "Litany of the Electromancer": {
        "near_mortals": {
            "range": 6.0, "keywords": ("CULT MECHANICUS",), "on": 5,
            "bonus_keywords": ("ELECTRO-PRIEST",), "wounds": 3,
        },
    },
    "Chant of the Remorseless Fist": {},
    "Incantation of the Iron Soul": {},
}
