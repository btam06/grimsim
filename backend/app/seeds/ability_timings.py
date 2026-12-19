from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

# When datasheet abilities happen - for reference, and for the list builder's
# codex (an icon per phase). Every table in datasheet_abilities COMBINED is
# here: under the phase its abilities trigger in (whether the player chooses
# to use them or they just happen), or in UNTIMED with why it isn't timed.
# Abilities in no timed table - core ones, ones with code of their own, or
# descriptive only - are in NAMED (and PATTERNS, for "Scouts 6\"" etc.).
# tests/test_ability_timings.py checks no table is missed, and that every
# ability whose text names a phase is timed (or in UNTIMED_NAMES).
#
# A timing is (phase, turn):
#   phase: "pre_battle", "round_start", "command", "movement", "shooting",
#     "charge", "fight", "turn_end", or "any" (any phase);
#   turn: "own" (its player's), "opponent" or "any".
# A table is timed the same for all its abilities - a tuple of timings - or
# per ability, by a function of its entry (where the entry says when).

Timing = tuple[str, str]
PHASES = (
    "pre_battle", "round_start", "command", "movement", "shooting", "charge", "fight",
    "turn_end", "any",
)
TURNS = ("own", "opponent", "any")


def _get(how: Any, key: str, default: Any = None) -> Any:
    return how.get(key, default) if isinstance(how, dict) else getattr(how, key, default)


def _phases(phases: str | tuple, turn: str) -> tuple[Timing, ...]:
    return tuple((p, turn) for p in ((phases,) if isinstance(phases, str) else phases))


def _psychic(how: dict) -> tuple[Timing, ...]:
    # "when": "own_command" etc. - whose turn, then the phase.
    turn, _, phase = how["when"].partition("_")
    return ((phase, turn),)


TIMED: dict[str, tuple[Timing, ...] | Callable[[Any], tuple[Timing, ...]]] = {
    # --- Before the battle ---
    "QUARRIES": (("pre_battle", "own"),),  # selects its quarry
    "FORMATION_GRANTS": (("pre_battle", "own"),),  # e.g. Thunderhawk Insertion: Deep Strike
    # --- Start of the battle round ---
    "ROUND_START_CP": (("round_start", "any"),),  # e.g. Strategic Commander: +1CP
    # --- Command phase ---
    # Options picked in it (e.g. Canticles of the Omnissiah) - or another
    # phase, where the entry says.
    "COMMAND_CHOICES": lambda how: ((_get(how, "phase", "command"), "own"),),
    "COMMAND_HEALS": (("command", "own"),),  # e.g. Self-repair Mechanisms
    "COMMAND_END_HEALS": (("command", "own"),),  # e.g. Repair Auto-simulacra
    "COMMAND_START_CP": (("command", "own"),),  # e.g. Grand Strategist
    # Repair a friendly model (e.g. Omnissiah's Blessing) - Technomancer's in
    # the Movement phase.
    "REPAIRS": lambda how: ((how.get("phase", "command"), "own"),),
    # Secure the objectives it's controlling at the end of the phase.
    "SECURES_OBJECTIVES": lambda phase: ((phase, "own"),),
    "PSYCHIC_ROLLS": _psychic,  # e.g. Psychic Veil: own_command
    # --- Movement phase ---
    "FIRST_ROUND_INGRESS": (("movement", "own"),),  # e.g. Aerial Deployment
    "SHOCK_DISEMBARK_AFTER": (("movement", "own"),),  # e.g. Rapid Disembarkation
    "MOVED_OVER_MORTALS": (("movement", "own"),),  # e.g. Wraith Form
    "ADVANCE_REROLLS": (("movement", "own"),),  # e.g. Sacred Banner
    "DESPERATE_ESCAPE_REROLLS": (("movement", "own"),),  # e.g. Dynamic Efficiency
    "REACTIVE_MOVES": (("movement", "opponent"),),  # e.g. Righteous Awareness
    # Advance (Movement) and/or charge rolls (e.g. Optimised Gait).
    "ROLL_BONUSES": lambda how: tuple(
        ("movement" if roll == "advance" else "charge", "own") for roll in how["rolls"]
    ),
    # --- Shooting phase ---
    "START_OF_SHOOTING": (("shooting", "own"),),  # e.g. Holy Judgement
    "SHOOT_SCOOT": (("shooting", "own"),),  # e.g. Angelic Ascent
    "AFTER_SHOOTING_EFFECTS": (("shooting", "own"),),  # e.g. Rites of Castigation
    "AFTER_SHOOTING_BATTLE_SHOCK": (("shooting", "own"),),  # e.g. Dread Snipers
    "SURGE_WHEN_SHOT": (("shooting", "opponent"),),  # e.g. Howling Horde
    # Shoots when an enemy unit arrives (Movement) or shoots a friend (Shooting).
    "REACTIVE_SHOTS": lambda how: (
        ("movement" if how["trigger"] == "arrived" else "shooting", "opponent"),
    ),
    # --- Charge phase ---
    "CHARGE_REROLLS": (("charge", "own"),),  # e.g. Relentless Combatants
    "AFTER_CHARGE_BATTLE_SHOCK": (("charge", "own"),),  # e.g. Terminatus Assault
    "CHARGE_MORTALS": (("charge", "own"),),  # e.g. Crimson Harvest
    "CHARGE_MODEL_MORTALS": (("charge", "own"),),  # e.g. Line-breakers
    # --- Fight phase ---
    "FIGHT_ABILITIES": (("fight", "any"),),  # e.g. Extremis Trigger Word
    "FIGHTS_ON_DEATH": (("fight", "any"),),  # e.g. Anguish of the Unredeemed
    "FIGHT_START_BATTLE_SHOCK": (("fight", "any"),),  # e.g. Terrifying Monstrosity
    "FIGHT_START_BATTLE_SHOCK_AURAS": (("fight", "any"),),  # e.g. Unrestrained Terror
    # --- End of a turn ---
    "TURN_END_RESERVES": (("turn_end", "opponent"),),  # e.g. Tunnelling Horrors
    # --- Whichever phase the entry says ---
    "ACTIVATIONS": lambda how: _phases(how.get("phases", "any"), how.get("turn", "any")),
    "PHASE_START_ABILITIES": lambda how: _phases(
        how.phases, "any" if how.either_player else "own"
    ),  # e.g. The Emperor's Grace: Shooting and Fight
    "END_OF_PHASE_MORTALS": lambda how: ((how["phase"], how.get("turn", "own")),),
    "END_OF_PHASE_EACH_ENEMY": lambda how: ((how["phase"], how.get("turn", "own")),),
    # At the start of any phase (e.g. Servo-skull Uplink).
    "RALLIES": (("any", "any"),),
}

# Abilities by name, in no timed table above.
NAMED: dict[str, tuple[Timing, ...]] = {
    # --- Before the battle ---
    "Infiltrators": (("pre_battle", "own"),),
    "Holy Mission": (("pre_battle", "own"),),  # Declare Battle Formations
    "Holy Vanguard": (("pre_battle", "own"),),
    "Vanguard Protocols": (("pre_battle", "own"),),
    "Canoptek Retinue": (("pre_battle", "own"),),
    "Cryptek Retinue": (("pre_battle", "own"),),
    # --- Start of the battle round ---
    "Relics of the Matriarchs": (("round_start", "any"),),
    # --- Command phase ---
    "Sacred Healing": (("command", "own"),),
    "Healing Tears": (("command", "own"),),
    "Fiery Conviction": (("command", "own"),),
    "Simulacrum Imperialis": (("command", "own"),),  # end of it
    "Canoptek Swarm": (("command", "own"),),
    "Nightmare Shroud (Aura)": (("command", "opponent"),),  # Battle-shock step
    "Entropic Knell": (("command", "opponent"),),  # Battle-shock step
    # --- Movement phase ---
    "Deep Strike": (("movement", "own"),),
    "Transdimensional Displacement": (("movement", "own"),),
    "Judged for Execution": (("movement", "own"),),  # end of it
    "Punishing Salvoes": (("movement", "own"),),  # Remains Stationary
    "Overwhelming Obliteration": (("movement", "own"),),
    "Bastion of Firepower": (("movement", "own"),),
    # --- Shooting phase ---
    "Baffling Data Screed": (("shooting", "own"),),
    "Fire Support": (("shooting", "own"),),
    "Soul Sight": (("shooting", "own"),),
    "Powers of the C'tan": (("shooting", "own"),),
    "Malevolent Arcing": (("shooting", "own"),),
    "Stealth Optimisation": (("shooting", "opponent"),),
    "Tank Hunters": (("shooting", "own"),),
    "Bilemaw Blight": (("shooting", "own"),),  # start of it
    # --- Charge phase ---
    "Bloodlust": (("charge", "own"),),  # after a Charge move
    "Devastating Assault": (("charge", "own"),),  # after a Charge move
    "Murderous Charge": (("charge", "own"),),  # having charged
    "Bloody Fury": (("shooting", "own"), ("charge", "own")),
    # --- Fight phase ---
    "Fights First": (("fight", "any"),),
    "Righteous Denunciation": (("fight", "any"),),  # start of it
    "The Stars Are Right": (("fight", "any"),),
    "Atomic Energy Manipulator": (("fight", "any"),),  # end of it
    "Embodied Prophecy": (("fight", "any"),),  # when selected to fight
    "Whirling Onslaught": (("fight", "any"),),  # melee re-rolls, more after charging
    "Terminatus Assault": (("fight", "own"),),  # melee, after charging
}
PATTERNS: tuple[tuple[re.Pattern, tuple[Timing, ...]], ...] = (
    (re.compile(r'^Scouts \d+"$'), (("pre_battle", "own"),)),
    (re.compile(r"^Firing Deck \d+$"), (("shooting", "own"),)),
)

# Abilities whose text names a phase, but that aren't used at a set time.
UNTIMED_NAMES = {
    "Shadow Assignment": "list building (it can be swapped at Declare Battle Formations)",
    "Damaged: 1-8 Wounds Remaining (Tesseract Vault)": "characteristics",
    "Atavistic Instigation": "whenever its heavy death ray targets a unit",
    "Cold Fervour (Spread)": "whenever its unit destroys a unit",
}

# Tables whose abilities aren't used at a time: always on, part of building
# the list, or changing how something else works whenever it happens.
UNTIMED = {
    "ENTRIES": "every ability's name and text",
    "CALCULATOR_NOTES": "notes for the calculator",
    "RULES": "combat rules - always on",
    "OPTIONS": "the rule options an ability offers (picked by another table's)",
    "OPTION_OWNERS": "which ability each option is from",
    "ARMY_RULES": "combat rules for the army's other units - always on",
    "ALWAYS_ACTIVE_OPTIONS": "options always on",
    "CONDITIONAL_LONE_OPERATIVE": "Lone Operative while near friends - always on",
    "WARGEAR_WOUNDS": "characteristics",
    "WARGEAR_CHARACTERISTICS": "characteristics",
    "PSYKER_LEVELS": "psyker level",
    "PSYCHIC_ABILITIES": "psychic level",
    "ACTION_AFTER": "eligibility to start actions",
    "ELIGIBLE_AFTER": "eligibility to charge or shoot",
    "ACTION_SHOOTS": "eligibility to shoot",
    "STRATAGEM_TARGET_CP": "whenever a Stratagem targets it",
    "STRATAGEM_COSTS": "whenever a Stratagem targets it",
    "STRATAGEM_DISCOUNTS": "whenever a Stratagem is used",
    "BATTLE_SHOCK_AURAS": "aura - always on",
    "LEADING_BATTLE_SHOCK_REROLLS": "whenever it takes a Battle-shock test",
    "AFTER_SHOOTING_INDIRECT_ONLY": "detail of AFTER_SHOOTING_BATTLE_SHOCK",
    "AFTER_SHOOTING_TARGET_KEYWORDS": "detail of AFTER_SHOOTING_BATTLE_SHOCK",
    "CANNOT_BE_WARLORD": "list building",
    "LEADING_ONLY": "list building",
    "UNIT_REQUIRES": "detail of another ability",
    "TRANSPORT_AS_BODYGUARD": "embarking - always on",
    "LEADING_OC": "OC - always on",
    "SNAP_SHOTS_ON": "whenever it fires Overwatch",
    "REINFORCEMENT_DENIAL": "aura - always on",
    "RESERVE_ROUND_BONUS": "when its reserves can arrive",
    "AURA_RANGE_GROWTH": "aura range - always on",
    "OC_AURAS": "aura - always on",
    "LEADERSHIP_AURAS": "aura - always on",
    "LEADERSHIP_CHARACTERISTICS": "characteristics",
    "ENEMY_AURAS": "aura - always on",
}


def timings(name: str) -> list[Timing]:
    # When the ability happens: each (phase, turn) any table gives it, once,
    # in PHASES order.
    from app.seeds import datasheet_abilities

    found: list[Timing] = []
    for table, timing in TIMED.items():
        entries = getattr(datasheet_abilities, table)
        if name not in entries:
            continue
        if callable(timing):
            timing = timing(entries[name] if isinstance(entries, dict) else None)
        found += [t for t in timing if t not in found]
    named = NAMED.get(name, ()) + tuple(
        t for pattern, timing in PATTERNS if pattern.match(name) for t in timing
    )
    found += [t for t in named if t not in found]
    return sorted(found, key=lambda t: PHASES.index(t[0]))
