from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Rule:
    # A code-defined counterpart to an ability row (WeaponAbility etc.): if
    # *all* of its conditions match the current step, *all* of its effects
    # apply - the same keywords, looked up in CONDITIONS/EFFECTS. Combine
    # existing conditions (e.g. Terminatus Assault: a critical hit, if the
    # unit charged, with a Lightning Claws weapon, against a unit with no
    # MONSTER or VEHICLE model) rather than writing one for each combination.
    #
    # `side` says whose attacks the rule modifies: an "attacker" rule applies
    # when the unit that has it makes attacks; a "defender" rule applies to
    # attacks made *against* the unit that has it (e.g. -1 to be hit).
    conditions: tuple[str, ...]
    effects: tuple[str, ...]
    side: Literal["attacker", "defender"] = "attacker"
    # How the calculator applies it, in plain words - shown with the ability.
    description: str | None = None


@dataclass(frozen=True)
class RuleOption:
    # One selectable option of a datasheet ability (e.g. one of Belisarius
    # Cawl's Canticles of the Omnissiah): the rules it grants, any keywords the
    # model with the ability gains, and how far it reaches.
    rules: tuple[Rule, ...] = ()
    keywords: tuple[str, ...] = ()
    # False: only the unit containing the model with the ability. True: also
    # every other unit of the same faction in that model's army list (an aura
    # or army-wide effect - range isn't modelled).
    army_wide: bool = False
    # What picking it does in the calculator - shown with the option.
    description: str | None = None
    # Other rule options picking it makes active too, for a unit with the
    # ability they belong to (e.g. The Fires of Mars: both Doctrina
    # Imperatives).
    grants_options: tuple[str, ...] = ()
    # In a game: what the unit it applies to can still shoot and declare a
    # charge after doing in its turn - "advanced", "fell_back" (e.g.
    # Fanatical Devotion, Adaptive Tactics) - or just do what `eligible_for`
    # says ("shoot", "charge" - e.g. Lancer's Duty: only charge).
    eligible_after: tuple[str, ...] = ()
    eligible_for: tuple[str, ...] = ("shoot", "charge")
    # In a game: an aura's range (inches) - the option applies to friendly
    # units with a model within it of the model with the ability, rather than
    # to every unit it reaches in the list (see app/services/in_game/auras.py).
    aura_range: float | None = None
    # In a game: an aura reaches only friendly units with every one of
    # `aura_keywords` (e.g. BATTLELINE - Mechanical Augmentation), and none of
    # `aura_excluded` (e.g. MONSTER - Phaeron of the Stars).
    aura_keywords: tuple[str, ...] = ()
    aura_excluded: tuple[str, ...] = ()
    # In a game: what it adds to the Move characteristic of the units it
    # applies to (e.g. Relentless March: 2), and whether they can re-roll
    # Charge rolls (Phaeron of the Blades).
    move: int = 0
    charge_rerolls: bool = False
    # In a game: the aura reaches only models wholly within its range - each
    # such model gets it, not the whole unit (e.g. Emanatus Force Field).
    wholly_within: bool = False
    # In a game: picking it means selecting one enemy unit on the battlefield
    # (anywhere, seen or not), and it only applies to attacks against that
    # unit (e.g. Invocation of Machine Vengeance).
    targets_enemy: bool = False


@dataclass(frozen=True)
class CommandChoice:
    # In a game, a datasheet ability whose option (see RuleOption) its owner
    # selects in their Command phase (see app/services/in_game/command_phase.py).
    # Normally until the start of their next Command phase, and one must be
    # selected (`required`); a `persistent` one stays until another is
    # selected, starting as `default`. With `target_keywords`, the option
    # applies to one friendly unit with one of those keywords within
    # `target_range` of the model with the ability (e.g. Rod of the War
    # Forge), selected with it - and that it can see, if `target_visible`.
    # Some are selected in another of their owner's phases instead (`phase` -
    # e.g. Author of the Codex, the Movement phase), until the start of their
    # next Command phase all the same. With `faction_options` ((faction name,
    # faction ability name)), its options are that army rule's (e.g. Author of
    # the Codex: Combat Doctrines' doctrines) rather than its own.
    required: bool = True
    persistent: bool = False
    default: str | None = None
    target_keywords: tuple[str, ...] = ()
    target_range: float | None = None
    target_visible: bool = False
    phase: str = "command"
    faction_options: tuple[str, str] | None = None


@dataclass(frozen=True)
class PhaseStartAbility:
    # In a game, a datasheet ability its owner can use at the start of one of
    # their opponent's `phases` (see app/services/in_game/phase_start.py) -
    # only once a battle, if `once_per_battle` - giving its unit `rules` (for
    # attacks against it) until the end of the phase. E.g. Defend the Divine
    # Work: a 4+ invulnerable save.
    phases: tuple[str, ...]
    rules: tuple[Rule, ...]
    once_per_battle: bool = True
    # Usable at the start of its owner's own phases too (e.g. The Emperor's
    # Grace: "at the start of any phase"), not only their opponent's.
    either_player: bool = False
    # Its rules are for the model with the ability only, not its whole unit
    # (e.g. The Emperor's Grace: "this model has a 2+ invulnerable save").
    model_only: bool = False


@dataclass(frozen=True)
class UnitEffect:
    # In a game, what an ability does to an enemy unit for a while (see
    # app/services/in_game/unit_effects.py): what it adds to its Move
    # characteristic and its Advance and Charge rolls (e.g. Electro-shock:
    # -2 each) - not to units with any of `excluded_keywords`.
    move: int = 0
    advance: int = 0
    charge: int = 0
    excluded_keywords: tuple[str, ...] = ()
    # Only a unit with one of these (e.g. Shattered Defences: a MONSTER or
    # VEHICLE).
    required_keywords: tuple[str, ...] = ()
    # Ranged attacks that target it, by units with `by_keyword` (e.g.
    # ADEPTUS ASTARTES), have this much better AP.
    ranged_ap: int = 0
    by_keyword: str | None = None
    # It can't have the Benefit of Cover (e.g. Purge and Cleanse).
    no_cover: bool = False
    # What's added to its own models' Hit rolls (e.g. Storm of Bolts'
    # suppressed: -1).
    hit: int = 0
    # Only while the unit it's from has a model on the battlefield (e.g.
    # Storm of Bolts: "while this model is on the battlefield").
    while_source: bool = False
    # Only if an attack with this weapon hit it (e.g. Searing Flames: an
    # Acheron flame cannon) - by name, any of its profiles.
    weapon: str | None = None
    # It's Afflicted (Death Guard's Nurgle's Gift - e.g. Bloodrust Deluge):
    # by the army of the unit it's from.
    afflicted: bool = False
    # Added to its Battle-shock and Leadership tests (e.g. -1).
    battle_shock: int = 0
    # Added to its models' Objective Control characteristic (to at least 1
    # if it's below 0... see objectives.model_oc).
    oc: int = 0
    # Added to its models' Toughness (e.g. Nurgle's Rot: -1, rotted).
    toughness: int = 0
    # Rules for attacks that target it - by units with `by_keyword` from the
    # army of the unit it's from (or, with `only_source`, by that unit only):
    # e.g. Blight Bombardment, friendly DEATH GUARD models' ranged attacks
    # re-roll a Hit roll of 1. (Looked up by the ability's name in a game -
    # see app/services/in_game/unit_effects.py.)
    rules: tuple = ()
    only_source: bool = False
    # How long: until the end of the affected unit's next turn ("their next
    # turn"), of this one ("this turn"), of this phase ("this phase"), or
    # until the start of its player's next turn ("my next turn").
    lasts: str = "their next turn"


@dataclass(frozen=True)
class FormationGrant:
    # In a game, an ability that, in the Declare Battle Formations step, lets
    # its player select one of their units with any of `keywords` to have the
    # ability `grants` (see app/services/in_game/battle_formations.py) - e.g.
    # Thunderhawk Insertion: a GRAVIS, PHOBOS or TACTICUS unit has Deep Strike.
    keywords: tuple[str, ...]
    grants: str


@dataclass(frozen=True)
class FightAbility:
    # In a game, an ability its unit can use when it's selected to fight (see
    # app/services/in_game/fight_abilities.py), giving its attacks `rules` for
    # that fight - once a battle (for its unit, or `per_army`: for its whole
    # army). E.g. Banner of Macragge: +1 A and S.
    rules: tuple[Rule, ...]
    once_per_battle: bool = True
    per_army: bool = False
    # Once a battle for each model in the unit with this wargear (e.g.
    # Plasmacyte) - none: it can't be used.
    uses_wargear: str | None = None
    # The datasheet ability it's one option of, if it isn't one itself (e.g.
    # Embodied Prophecy: Sustained Hits, of Embodied Prophecy) - and the
    # options only one of which can be used as the unit fights.
    ability: str | None = None
    group: str | None = None
