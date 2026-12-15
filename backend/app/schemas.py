from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

DICE_PATTERN = r"^([0-9]+|[0-9]*D[36](\+[0-9]+)?)$"


class FactionIn(BaseModel):
    name: str


class FactionOut(FactionIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    # What its lists select, if anything (e.g. the Space Marines' "Chapter"),
    # and the options.
    subfaction_label: str | None = None
    subfactions: list[str] = []


class FactionUnitIn(BaseModel):
    name: str
    faction_id: int
    # For a leader or support datasheet: the bodyguard datasheets it can lead
    # (Core Rules 19.01).
    bodyguard_ids: list[int] = []


class FactionUnitOut(FactionUnitIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class LoadoutItemsOut(BaseModel):
    weapon_ids: list[int] = []
    wargear_ids: list[int] = []


class LoadoutPartOut(LoadoutItemsOut):
    # How many of a model a unit has, and what each starts with.
    model_id: int
    min: int
    max: int


class LoadoutChoiceOut(LoadoutItemsOut):
    name: str


class LoadoutOptionOut(BaseModel):
    # A wargear option (see app/services/list_building/loadouts.py): the
    # model's `replace` items are swapped for one of the `choices` (no
    # `replace`: added); at most `limit` models in a unit of `limit_per`
    # models can take it (limit None: any); `requires` must stay.
    index: int
    model_id: int
    label: str
    replace: LoadoutItemsOut
    requires: LoadoutItemsOut
    choices: list[LoadoutChoiceOut]
    max: int | None
    per: int | None
    max_size: int | None = None


class LoadoutVariantOut(LoadoutItemsOut):
    # One way a model can be equipped (its options taken: `options`).
    model_id: int
    name: str
    options: list[int]
    # Which choice of each of its model's groups (in order) it is.
    picks: list[int] = []


class LoadoutGroupOut(BaseModel):
    # A model's options that are picked between together (each choice
    # named); its groups are picked independently.
    model_id: int
    name: str
    options: list[int]
    choices: list[str]


class LoadoutOut(BaseModel):
    # What a datasheet's units can be made of. model_ids: its models (empty:
    # not known - any of its faction's). composition empty: any number of
    # them, any of their weapons. auto: nothing to decide - the unit is its
    # one model, as composed.
    model_ids: list[int]
    composition: list[LoadoutPartOut]
    options: list[LoadoutOptionOut]
    # Every way each composed model can be equipped, its sergeant's first
    # (the composition's models with at most 1 a unit, then in order).
    variants: list[LoadoutVariantOut] = []
    groups: list[LoadoutGroupOut] = []
    auto: bool


class FactionAbilityIn(BaseModel):
    name: str
    description: str | None = None
    faction_id: int


class FactionAbilityOut(FactionAbilityIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    # Names of the selectable rule options this ability grants in combat
    # (e.g. Doctrina Imperatives' Protector/Conqueror Imperatives), defined in
    # the faction's app/seeds/factions/<faction>/abilities.py. Read-only.
    rule_options: list[str] = []
    # What each option does in the calculator: {option name: description}.
    rule_option_descriptions: dict[str, str] = {}
    # How the calculator handles the ability, where that needs saying.
    calculator_notes: list[str] = []
    # Required: one of its options is always chosen (there's no "none").
    required: bool = False


class KeywordIn(BaseModel):
    name: str


class KeywordOut(KeywordIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class BaseSizeIn(BaseModel):
    # As written on datasheets, e.g. "32mm", "105 x 70mm" or "Use model".
    name: str = Field(min_length=1, max_length=64)


class BaseSizeOut(BaseSizeIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class ModelIn(BaseModel):
    name: str
    faction_id: int
    save: int
    toughness: int
    oc: int
    movement: int
    wounds: int
    leadership: int
    invulnerable: int | None = None
    feel_no_pain: int | None = None
    is_support: bool = False
    is_leader: bool = False
    # Feel No Pain against mortal wounds only (e.g. 5+), on top of any
    # feel_no_pain.
    feel_no_pain_mortal: int | None = None
    # The invulnerable save only applies against ranged attacks.
    invulnerable_ranged_only: bool = False
    # One of the base sizes (GET /base-sizes); None if not entered.
    base_size_id: int | None = None
    ability_ids: list[int] = []
    wargear_ids: list[int] = []
    keyword_ids: list[int] = []
    faction_ability_ids: list[int] = []


class ModelOut(BaseModel):
    id: int
    name: str
    faction_id: int
    save: int
    toughness: int
    oc: int
    movement: int
    wounds: int
    leadership: int
    invulnerable: int | None
    feel_no_pain: int | None
    is_support: bool
    is_leader: bool
    feel_no_pain_mortal: int | None
    invulnerable_ranged_only: bool
    base_size_id: int | None
    ability_ids: list[int]
    wargear_ids: list[int]
    keyword_ids: list[int]
    faction_ability_ids: list[int]


class WeaponIn(BaseModel):
    name: str
    model_id: int
    damage: str = Field(pattern=DICE_PATTERN)
    range: int | None = None
    strength: int
    ap: int = Field(le=0)
    attacks: str = Field(pattern=DICE_PATTERN)
    skill: int
    weapon_type: Literal["melee", "ranged"] | None = None
    ability_ids: list[int] = []
    # Equipped by default: pre-selected when the model is added to a unit.
    is_default: bool = False

    @model_validator(mode="after")
    def check_range_required_unless_melee(self):
        if self.weapon_type != "melee" and self.range is None:
            raise ValueError("range is required unless the weapon is melee")
        return self


class WeaponOut(BaseModel):
    id: int
    name: str
    model_id: int
    damage: str
    range: int | None
    strength: int
    ap: int
    attacks: str
    skill: int
    weapon_type: Literal["melee", "ranged"] | None
    ability_ids: list[int]
    is_default: bool = False


class WargearIn(BaseModel):
    name: str
    model_id: int
    description: str | None = None
    ability_ids: list[int] = []
    # Who its abilities reach: the bearer's weapons, or every model's in the
    # bearer's unit.
    scope: Literal["bearer", "bearers_unit"] = "bearer"


class WargearOut(BaseModel):
    id: int
    name: str
    model_id: int
    description: str | None
    ability_ids: list[int]
    scope: str


class UnitModelIn(BaseModel):
    model_id: int
    weapon_ids: list[int] = []
    wargear_ids: list[int] = []
    # An enhancement this model carries (a CHARACTER from a list that has
    # taken the enhancement's detachment).
    enhancement_id: int | None = None


class UnitPriceOut(BaseModel):
    # A unit's points as it would be saved (POST /units/price).
    points: int


class UnitModelOut(BaseModel):
    id: int
    model_id: int
    weapon_ids: list[int]
    wargear_ids: list[int]
    enhancement_id: int | None


class UnitIn(BaseModel):
    faction_unit_id: int
    # Worked out from the Munitorum Field Manual (see app/services/
    # unit_points.py), whatever's given; only used for a datasheet it hasn't
    # got (list building doesn't send it).
    points: int | None = None
    list_id: int | None = None
    unit_models: list[UnitModelIn] = []
    # An upgrade the whole unit takes (from a detachment its list has taken).
    upgrade_id: int | None = None
    # Detachment rules with a selection limit this unit is selected for.
    selected_rule_ids: list[int] = []
    # For a leader or support unit: the bodyguard unit in its list it leads.
    attached_to_id: int | None = None


class SelectableRuleOut(BaseModel):
    # A detachment rule a unit can be selected for in list building (e.g.
    # Houndpack Alphas), and how many other units in the list already are.
    id: int
    name: str
    description: str | None
    selection_limit: int
    selected_elsewhere: int


class UnitOut(BaseModel):
    id: int
    faction_unit_id: int
    points: int
    list_id: int | None
    unit_models: list[UnitModelOut]
    upgrade_id: int | None
    selected_rule_ids: list[int] = []
    attached_to_id: int | None = None


EnhancementScope = Literal["bearer", "led_unit", "bearers_unit", "unit"]


class EnhancementWeaponAbilitySchema(BaseModel):
    # A weapon ability an enhancement/upgrade grants - to every weapon, or only
    # "ranged" or "melee" ones - and who it reaches (see ENHANCEMENT_SCOPES).
    weapon_ability_id: int
    weapon_type: Literal["ranged", "melee"] | None = None
    scope: EnhancementScope


class EnhancementDatasheetAbilitySchema(BaseModel):
    datasheet_ability_id: int
    scope: EnhancementScope


class DetachmentRuleWeaponAbilitySchema(BaseModel):
    weapon_ability_id: int
    weapon_type: Literal["ranged", "melee"] | None = None


class DetachmentRuleIn(BaseModel):
    detachment_id: int
    name: str
    description: str | None = None
    # Alternative keyword sets; a unit is reached if every model in it has all
    # of one of them. Empty means every unit.
    keyword_option_ids: list[list[int]] = []
    weapon_abilities: list[DetachmentRuleWeaponAbilitySchema] = []
    datasheet_ability_ids: list[int] = []
    # Keywords it gives the models it reaches (e.g. BATTLELINE).
    granted_keyword_ids: list[int] = []
    # False: reaches units whose every model matches an option. True: reaches
    # each matching model on its own, in any unit.
    per_model: bool = False
    # Only reaches units selected for it in list building, up to this many per
    # list (e.g. 3 WAR DOG units have CHARACTER). None: every matching unit.
    selection_limit: int | None = Field(default=None, ge=1)


class DetachmentRuleOut(BaseModel):
    id: int
    detachment_id: int
    name: str
    description: str | None
    keyword_option_ids: list[list[int]]
    weapon_abilities: list[DetachmentRuleWeaponAbilitySchema]
    datasheet_ability_ids: list[int]
    granted_keyword_ids: list[int] = []
    selection_limit: int | None = None
    per_model: bool


class EnhancementKeywordSchema(BaseModel):
    # A keyword an enhancement/upgrade gives models, and who it reaches.
    keyword_id: int
    scope: EnhancementScope


class EnhancementWeaponSchema(BaseModel):
    # A weapon an enhancement gives its bearer: a full profile, and weapon
    # abilities by id.
    name: str
    weapon_type: Literal["melee", "ranged"]
    range: int | None = None
    attacks: str = Field(pattern=DICE_PATTERN)
    skill: int
    strength: int
    ap: int = Field(le=0)
    damage: str = Field(pattern=DICE_PATTERN)
    ability_ids: list[int] = []


class EnhancementWeaponOut(EnhancementWeaponSchema):
    id: int


class EnhancementIn(BaseModel):
    name: str
    description: str | None = None
    points: int = Field(ge=0)
    kind: Literal["enhancement", "upgrade"]
    detachment_id: int
    # Keywords needed (all of them) on the model carrying an enhancement, or
    # on every model in a unit taking an upgrade; empty means none.
    keyword_ids: list[int] = []
    # Keywords that rule it out (any one of them); empty means none.
    excluded_keyword_ids: list[int] = []
    # Abilities it grants in combat. An enhancement's reach the bearer or the
    # unit it leads; an upgrade's, the unit.
    weapon_abilities: list[EnhancementWeaponAbilitySchema] = []
    datasheet_abilities: list[EnhancementDatasheetAbilitySchema] = []
    # Keywords it gives models (e.g. SKITARII for the bearer's unit).
    granted_keywords: list[EnhancementKeywordSchema] = []
    # Weapons the bearer has (enhancements only).
    weapons: list[EnhancementWeaponSchema] = []

    @model_validator(mode="after")
    def check_scopes(self):
        allowed = {
            "enhancement": ("bearer", "led_unit", "bearers_unit"),
            "upgrade": ("unit",),
        }[self.kind]
        if self.weapons and self.kind != "enhancement":
            raise ValueError("only an enhancement (carried by a model) can give a weapon")
        for grant in [*self.weapon_abilities, *self.datasheet_abilities, *self.granted_keywords]:
            if grant.scope not in allowed:
                raise ValueError(
                    f"an {self.kind}'s abilities must have scope {' or '.join(allowed)}"
                )
        return self


class EnhancementOut(BaseModel):
    id: int
    name: str
    description: str | None
    points: int
    kind: str
    detachment_id: int
    keyword_ids: list[int]
    excluded_keyword_ids: list[int]
    # At least one of these, if any.
    any_keyword_ids: list[int] = []
    weapon_abilities: list[EnhancementWeaponAbilitySchema]
    datasheet_abilities: list[EnhancementDatasheetAbilitySchema]
    granted_keywords: list[EnhancementKeywordSchema]
    weapons: list[EnhancementWeaponOut]


class ConditionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    keyword: str
    name: str
    description: str | None


class EffectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    keyword: str
    name: str
    description: str | None


class WeaponAbilityIn(BaseModel):
    name: str
    description: str | None = None
    condition_ids: list[int] = []
    effect_ids: list[int] = []


class WeaponAbilityOut(BaseModel):
    id: int
    name: str
    description: str | None
    condition_ids: list[int]
    effect_ids: list[int]


class WargearAbilityIn(BaseModel):
    name: str
    description: str | None = None
    condition_ids: list[int] = []
    effect_ids: list[int] = []


class WargearAbilityOut(BaseModel):
    id: int
    name: str
    description: str | None
    condition_ids: list[int]
    effect_ids: list[int]


class DatasheetAbilityIn(BaseModel):
    name: str
    description: str | None = None
    condition_ids: list[int] = []
    effect_ids: list[int] = []


class AbilityTimingOut(BaseModel):
    # A phase (or "pre_battle", "round_start", "turn_end", "any") and whose
    # turn: "own", "opponent" or "any".
    phase: str
    turn: str


class DatasheetAbilityOut(BaseModel):
    id: int
    name: str
    description: str | None
    condition_ids: list[int]
    effect_ids: list[int]
    # Names of the selectable rule options this ability grants in combat
    # (e.g. Canticles of the Omnissiah), defined in
    # app/seeds/datasheet_abilities.py. Read-only.
    rule_options: list[str] = []
    # What each option does in the calculator: {option name: description}.
    rule_option_descriptions: dict[str, str] = {}
    # How the calculator handles the ability, where that needs saying.
    calculator_notes: list[str] = []
    # When it happens, if at a set time - each phase and whose turn (see
    # app/seeds/ability_timings.py). Read-only.
    timings: list[AbilityTimingOut] = []


class DispositionIn(BaseModel):
    name: str
    description: str | None = None


class DispositionOut(DispositionIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class DetachmentIn(BaseModel):
    name: str
    faction_id: int
    dp: int
    disposition_ids: list[int] = []
    # e.g. "DYNASTY" - a list can't take two detachments with the same tag.
    unique_tag: str | None = Field(default=None, max_length=50)


class DetachmentOut(BaseModel):
    id: int
    name: str
    faction_id: int
    dp: int
    disposition_ids: list[int]
    unique_tag: str | None = None
    # The only option of its faction's list selection whose lists can take it
    # (e.g. Wrath of the Rock: "Dark Angels"). Read-only.
    subfaction: str | None = None


PhaseName = Literal["command", "movement", "shooting", "charge", "fight"]


class StratagemTimingSchema(BaseModel):
    # A phase a stratagem can be used in, and whose turn (from the using
    # player's point of view).
    phase: PhaseName
    turn: Literal["your_turn", "opponent_turn", "either"]


class StratagemIn(BaseModel):
    name: str
    description: str | None = None
    cp: int = Field(ge=0)
    is_core: bool = False
    detachment_ids: list[int] = []
    condition_ids: list[int] = []
    effect_ids: list[int] = []
    # Keywords a model must have (all of them) for the stratagem to apply to
    # it; empty means any model.
    keyword_ids: list[int] = []
    # Keywords that stop it applying to a model (any one of them); empty
    # means nothing is excluded.
    excluded_keyword_ids: list[int] = []
    # Alternative keyword sets, one of which a model must have all of (e.g.
    # [[SICARIAN], [SKITARII, MOUNTED]]); empty means no alternatives.
    keyword_option_ids: list[list[int]] = []
    # When it can be used in a game; empty means any time.
    timings: list[StratagemTimingSchema] = []
    # What the game tracker does when it's used, besides spending CP.
    game_action: Literal["replace_secondary"] | None = None
    # Which unit in a combat it's used on; None means either.
    combat_side: Literal["attacker", "defender"] | None = None
    # How long its effect lasts beyond the phase it's used in; None: just that
    # phase.
    duration: Literal["until_end_of_turn", "until_next_command_phase"] | None = None

    @model_validator(mode="after")
    def check_core_xor_detachments(self):
        # Core stratagems are usable by any detachment, so they're attached to
        # none; every other stratagem must belong to at least one detachment.
        if self.is_core and self.detachment_ids:
            raise ValueError("core stratagems cannot be attached to detachments")
        if not self.is_core and not self.detachment_ids:
            raise ValueError("non-core stratagems must be attached to at least one detachment")
        return self


class StratagemOut(BaseModel):
    id: int
    name: str
    description: str | None
    cp: int
    is_core: bool
    detachment_ids: list[int]
    condition_ids: list[int]
    effect_ids: list[int]
    keyword_ids: list[int]
    excluded_keyword_ids: list[int]
    keyword_option_ids: list[list[int]]
    timings: list[StratagemTimingSchema]
    game_action: str | None
    combat_side: str | None
    duration: str | None


class PositionOut(BaseModel):
    id: str
    label: str


class CombatIn(BaseModel):
    game_id: int | None = None
    attacking_unit_id: int
    defending_unit_id: int
    selected_weapon_ids: list[int] = []
    # Weapons the attacking unit's enhancements give it (EnhancementWeapon
    # ids, e.g. TL-4Ø9) to attack with as well.
    selected_enhancement_weapon_ids: list[int] = []
    # Stratagems used on the attacking unit, and on the defending unit, for this
    # attack - each must be usable on that unit, by that side, in this phase
    # (see GET /combat/stratagems).
    stratagem_ids: list[int] = []
    defender_stratagem_ids: list[int] = []
    # Where each unit is, for rules the calculator can't measure (see GET
    # /combat/positions), e.g. ["near_admech_battleline"].
    attacker_positions: list[str] = []
    defender_positions: list[str] = []
    # The attacking unit made a Charge move this turn (e.g. for [LANCE]).
    charged: bool = False
    # The defending unit is Battle-shocked (e.g. for the Chaos Knights' Doom).
    defender_battle_shocked: bool = False
    # The attacking model is on its Damaged profile (e.g. a War Dog with 1-5
    # wounds remaining: -1 to hit).
    attacker_damaged: bool = False
    # Whether attacks from weapons with [PRECISION] go to the target's
    # CHARACTER allocation group (24.28) rather than in allocation order.
    apply_precision: bool = False
    # The defender's order for its allocation groups (by group id - see GET
    # /games/{id}/allocation-groups), where the rules leave it to them (05.03).
    allocation_order: list[int] = []
    # Indirect shooting (10.07): the target isn't visible, so only [INDIRECT
    # FIRE] weapons shoot - `indirect_spotted`: the unit remained stationary
    # and a friendly unit can see the target.
    indirect: bool = False
    indirect_spotted: bool = False
    # Active rule options from faction abilities (e.g. "Protector Imperative"
    # for Doctrina Imperatives), per side. A unit only gains an option if one
    # of its models has the faction ability that grants it.
    attacker_rule_options: list[str] = []
    defender_rule_options: list[str] = []
    in_engagement_range: bool = False
    in_cover: bool = False
    half_range: bool = False
    moved_less_than_3: bool = False
    advanced: bool = False
    defender_visible: bool = True
    defender_in_range: bool = True
    # Snap shooting (e.g. Fire Overwatch): hits only on an unmodified 6, with
    # no re-rolls and no Hit roll abilities (Sustained Hits, Lethal Hits).
    snap_shots: bool = False


class WeaponCombatResultOut(BaseModel):
    name: str
    # How many hits it scored.
    hits: int = 0
    damage: str
    attack_rolls: list[int]
    attack_rerolls: list[int]
    wound_rolls: list[int]
    wound_rerolls: list[int]
    save_rolls: list[int]
    fnp_rolls: list[int]
    damage_rolls: list[int]
    total_damage: int
    models_destroyed: int
    hazardous_rolls: list[int]
    hazardous_wounds: int


class SimulationIn(CombatIn):
    # The attack, resolved `runs` times (a Monte Carlo simulation).
    runs: int = Field(default=1000, ge=1, le=5000)


class StatOut(BaseModel):
    # A measure over the runs: its average and (population) standard
    # deviation.
    mean: float
    sd: float


class SimulationOut(BaseModel):
    # Over the runs: the hits, wounds and damage the attack does (damage:
    # wounds the defending unit actually lost - after saves and Feel No Pain,
    # no more than it had), and models destroyed. Points: each unit's, and the
    # defender's points removed per run - its points times the share of its
    # wounds lost. `efficiency`: those points per attacking point (None if the
    # attacker's points are 0).
    runs: int
    hits: StatOut
    wounds: StatOut
    damage: StatOut
    models_destroyed: StatOut
    attacker_points: int
    defender_points: int
    defender_wounds: int
    points_removed: StatOut
    efficiency: float | None = None


class CombatOut(BaseModel):
    # (hits: how many were scored - rolled, automatic and extra; and how many
    # with [INDIRECT FIRE] weapons.)
    hits: int = 0
    indirect_hits: int = 0
    # How many wounds were scored (each an attack allocated to a model).
    wounds: int = 0
    visible: bool
    in_range: bool
    in_engagement_range: bool
    in_cover: bool
    half_range: bool
    moved_less_than_3: bool
    advanced: bool
    attack_rolls: list[int]
    attack_rerolls: list[int]
    wound_rolls: list[int]
    wound_rerolls: list[int]
    save_rolls: list[int]
    fnp_rolls: list[int]
    total_damage: int
    models_destroyed: int
    defending_models_remaining: int
    hazardous_rolls: list[int]
    hazardous_wounds: int
    hazardous_models_destroyed: int
    deadly_demise_rolls: list[int]
    deadly_demise_explosions: int
    # The Miracle dice used in place of rolled dice (Acts of Faith), described.
    acts_of_faith: list[str] = []
    # What players chose or re-rolled as it was made (e.g. Artisan, a
    # re-rolled Attacks roll), described.
    choices: list[str] = []
    weapon_results: list[WeaponCombatResultOut]
    # Each defending model's wounds left afterwards (0: destroyed), and the
    # hazardous wounds each attacking model took - by unit model id.
    defender_wounds_remaining: dict[int, int] = {}
    attacker_damage: dict[int, int] = {}


class ArmyListIn(BaseModel):
    name: str
    points_limit: Literal[1000, 2000]
    faction_id: int
    detachment_ids: list[int] = []
    # The user who owns the list, if any.
    user_id: int | None = None
    # The unit containing its WARLORD (one of its CHARACTER units), if any.
    warlord_unit_id: int | None = None
    # Its selection for its faction's list selection, if any (e.g. a Space
    # Marines list's Chapter - see FactionOut).
    subfaction: str | None = None
    # The disposition it plays with: one its detachments offer (needed for a
    # game if they offer more than one).
    disposition_id: int | None = None


class ListEligibleOut(BaseModel):
    # What a unit in this list can be made of: faction units and models from
    # the list's faction, plus any its ally rules let in.
    faction_unit_ids: list[int]
    model_ids: list[int]


class ArmyListOut(BaseModel):
    id: int
    name: str
    points_limit: int
    faction_id: int
    detachment_ids: list[int]
    user_id: int | None
    warlord_unit_id: int | None = None
    subfaction: str | None = None
    disposition_id: int | None = None



class ListImportIn(BaseModel):
    # An army list exported as text (see app/services/list_building/
    # text_import.py), to make a list of - named `name`, if given, rather
    # than as the text names it.
    text: str
    name: str | None = None
    user_id: int | None = None


class ListImportOut(BaseModel):
    # The list made, and what couldn't be imported as written (or was
    # priced differently from the text).
    list: ArmyListOut
    unit_count: int
    warnings: list[str]
    repriced: list[str]


class UserIn(BaseModel):
    name: str


class UserOut(UserIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class SecondaryMissionIn(BaseModel):
    name: str
    description: str | None = None
    completes_on: Literal["your_turn", "opponent_turn", "either"]
    # (Base) VP for completing it in each mode; None means it can't be used in
    # that mode. Many cards score more or less depending on the outcome, so
    # the VP can be adjusted when it's achieved in a game.
    fixed_points: int | None = Field(default=None, ge=0)
    tactical_points: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def check_usable_in_a_mode(self):
        if self.fixed_points is None and self.tactical_points is None:
            raise ValueError("a secondary mission needs points for at least one mode")
        return self


class SecondaryMissionOut(SecondaryMissionIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class PrimaryMissionIn(BaseModel):
    name: str
    description: str | None = None
    player_disposition_id: int
    opponent_disposition_id: int


class PrimaryMissionOut(PrimaryMissionIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class GamePlayerIn(BaseModel):
    # (Their disposition is their list's - see ArmyListIn.disposition_id.)
    user_id: int
    list_id: int
    secondary_mode: Literal["fixed", "tactical"]
    # Fixed mode: the 2 secondary missions kept all game.
    fixed_secondary_ids: list[int] = []


class GameIn(BaseModel):
    players: list[GamePlayerIn] = Field(min_length=2, max_length=2)
    # Seats are 1 and 2, in the order of `players`.
    attacker_seat: Literal[1, 2]
    # Who goes first, if already decided; otherwise (left out) the players
    # roll off once everything is set up.
    first_seat: Literal[1, 2] | None = None
    # Its dice's seed (see app/services/dice.py): the same seed and the same
    # actions give the same rolls. Left out, one's picked at random.
    seed: int | None = Field(default=None, ge=0, lt=2**63)
    # Made for machine learning (e.g. by scripts/spread_games.py).
    ml: bool = False


class GameMlIn(BaseModel):
    ml: bool


class GameAiIn(BaseModel):
    # The seat the app plays, and the policy playing it (see
    # app/engine/opponents.py) - seat None: people play both seats.
    seat: Literal[1, 2] | None = None
    policy: str | None = None


class GameSecondaryOut(BaseModel):
    id: int
    secondary_mission_id: int
    name: str
    description: str | None
    completes_on: str
    points: int  # for the player's mode
    status: str
    fixed: bool
    drawn_round: int
    # Scored automatically (see app/services/in_game/scoring.py) - a tactical
    # one by claiming it when it's completed; `manual`: what's scored by hand
    # instead, if anything.
    automatic: bool = False
    manual: str | None = None


class ScoreReasonOut(BaseModel):
    text: str
    points: int


class GameScoreOut(BaseModel):
    id: int
    battle_round: int
    turn_seat: int
    kind: str
    points: int
    game_secondary_id: int | None
    # For VP scored automatically: the mission lines met.
    reasons: list[ScoreReasonOut] = []


class GameStratagemUseOut(BaseModel):
    id: int
    stratagem_id: int
    name: str
    battle_round: int
    turn_seat: int
    phase: str
    cp: int
    # The unit it was used on, for one whose game action targets one.
    target_unit_id: int | None = None
    # What it did, if its game action rolls dice or picks something (e.g.
    # Explosives: its D6 and the mortal wounds).
    outcome: str | None = None


class GamePlayerOut(BaseModel):
    id: int
    seat: int
    user_id: int
    user_name: str
    list_id: int
    list_name: str
    secondary_mode: str
    disposition_id: int | None
    disposition_name: str | None
    primary_mission_id: int | None
    primary_mission_name: str | None
    primary_mission_description: str | None
    # Whether the primary mission is scored automatically, and what of it is
    # scored by hand (if anything).
    primary_automatic: bool = False
    primary_manual: str | None = None
    cp: int
    # How much more CP it can gain this battle round, besides Core CP (see
    # app/services/in_game/command_points.py).
    cp_room: int = 1
    vp: int
    # Acts of Faith (an ADEPTA SORORITAS army): whether the player has the
    # army rule, their Miracle dice pool (each dice's value), and their units
    # that can perform an Act of Faith now (with the ability, not yet this
    # phase, and a dice in the pool).
    acts_of_faith: bool = False
    miracle_dice: list[int] = []
    act_of_faith_unit_ids: list[int] = []
    secondaries: list[GameSecondaryOut]
    scores: list[GameScoreOut]
    stratagem_uses: list[GameStratagemUseOut]


class FirstTurnRollOut(BaseModel):
    # One player's D6 in the roll-off for who goes first (`attempt` 2 and on:
    # after a tie).
    attempt: int
    seat: int
    roll: int


class DecisionOptionOut(BaseModel):
    id: str
    label: str


class AttackDecisionOut(BaseModel):
    # An attack waiting on a player's decision as it's made (see
    # app/services/in_game/attack_decisions.py): the attack ("shoot",
    # "overwatch" or "fight") and its units, whose decision it is, what it's
    # about and the options (answer with one's id - see AttackDecisionIn).
    kind: str
    attacking_unit_id: int
    target_unit_id: int
    seat: int
    type: str
    unit_id: int
    prompt: str
    options: list[DecisionOptionOut]
    # A weapon's Hit, Wound or saving throws rolled together, for a choice
    # to re-roll or change one ("reroll_dice" - its options' ids are
    # "<source>:<the dice's index>"): which ("hit", "wound", "save") and the
    # dice.
    roll: str | None = None
    dice: list["DecisionDieOut"] = []


class DecisionDieOut(BaseModel):
    value: int
    passed: bool
    # (Re-rolled already - so it can't be again - or never re-rollable, e.g.
    # a Miracle dice.)
    rerolled: bool
    rerollable: bool


AttackDecisionOut.model_rebuild()


class GameOut(BaseModel):
    id: int
    status: str
    attacker_seat: int
    # Who goes first: None until the roll-off (see first_turn_rolls).
    first_seat: int | None
    battle_round: int
    turn_seat: int | None
    phase: str | None
    # Its dice's seed - for playing the game again with the same rolls.
    seed: int
    # Made for machine learning, not to be played by people.
    ml: bool = False
    # The seat the app plays, and with what (see app/engine/opponents.py).
    ai_seat: int | None = None
    ai_policy: str | None = None
    players: list[GamePlayerOut]
    # Its terrain (see GET /terrain-layouts/{id}), if one fits the players'
    # dispositions.
    terrain_layout_id: int | None = None
    terrain_layout_name: str | None = None
    # Where deployment is ("formations": declaring battle formations, then
    # "deploying", then "first_turn": the roll-off for who goes first), whose
    # turn it is to deploy a unit, and - at the start of the first battle
    # round - whose to make Scouts moves.
    deployment_step: str | None = None
    deploying_seat: int | None = None
    scouting_seat: int | None = None
    first_turn_rolls: list[FirstTurnRollOut] = []
    # Whose turn it is to pile in, at the start of the fight phase.
    piling_in_seat: int | None = None
    # An attack waiting on a player's decision (nothing else can happen
    # until they make it - see POST /games/{id}/attack-decision).
    pending_decision: AttackDecisionOut | None = None


class GameStratagemIn(BaseModel):
    seat: Literal[1, 2]
    stratagem_id: int
    # For a stratagem whose game action needs one, e.g. New Orders: the
    # player's Secondary Mission card (game secondary id) it targets - or,
    # e.g. Gunship Extraction, one of their units.
    target_secondary_id: int | None = None
    target_unit_id: int | None = None
    # For one that also targets an objective or a transport (e.g. Cached
    # Acquisition), which - one of the unit's `choices`.
    target_choice_id: int | None = None


class IdNameOut(BaseModel):
    id: int
    name: str


class StratagemTargetOut(BaseModel):
    # A unit a stratagem could be used on (one whose game action targets one
    # needs it; any other can be given its target too) - what it costs on it
    # (an ability can change that - e.g. Shock Charge), and for one that also
    # targets an objective or a transport, those it could.
    unit_id: int
    name: str
    cp: int = 0
    choices: list[IdNameOut] = []


class GameAchieveIn(BaseModel):
    # VP to score; defaults to the card's VP for the player's mode.
    points: int | None = Field(default=None, ge=0)


class GameScoreIn(BaseModel):
    seat: Literal[1, 2]
    points: int = Field(ge=0)


class TerrainPointOut(BaseModel):
    x: float
    y: float


class TerrainAreaOut(BaseModel):
    # A terrain area: a kit baseplate (shape) placed at (x, y) and turned
    # `rotation` degrees clockwise about it - a width x height rectangle
    # centred there, or the convex polygon its points make, relative to (x, y)
    # (already flipped if it's mirrored; see app/models/terrain.py).
    id: int
    shape_id: int
    shape_name: str
    x: float
    y: float
    width: float
    height: float
    rotation: float
    mirrored: bool
    points: list[TerrainPointOut] = []


class TerrainFeaturePartOut(BaseModel):
    # One rectangle of a terrain feature: its top-left corner relative to the
    # feature's position (before the feature's rotation), and its size.
    x: float
    y: float
    width: float
    height: float


class TerrainFeatureOut(BaseModel):
    # A terrain feature: a kit ruin wall or obstacle (shape) placed at (x, y)
    # and turned about it; its parts are relative to (x, y) (already flipped if
    # it's mirrored).
    id: int
    shape_id: int
    shape_name: str
    kind: Literal["ruin_wall", "obstacle"]
    x: float
    y: float
    rotation: float
    mirrored: bool
    parts: list[TerrainFeaturePartOut]


class TerrainDeploymentOut(BaseModel):
    # A deployment's zones, each a polygon on the board (corners in order).
    name: str
    attacker_zone: list[TerrainPointOut]
    defender_zone: list[TerrainPointOut]


class TerrainObjectiveOut(BaseModel):
    # An objective: its kind ("attacker_home", "defender_home", "expansion"
    # or "centre"), where its marker goes, and the terrain areas it is.
    id: int
    kind: str
    x: float
    y: float
    area_ids: list[int]


class TerrainLayoutOut(BaseModel):
    id: int
    name: str
    attacker_disposition_id: int
    defender_disposition_id: int
    deployment: TerrainDeploymentOut | None = None
    areas: list[TerrainAreaOut]
    features: list[TerrainFeatureOut]
    objectives: list[TerrainObjectiveOut] = []


class BasePositionIn(BaseModel):
    # A model's base on the board: centred on (x, y) inches, turned `rotation`
    # degrees clockwise. Its size is a base size (by id, e.g. "32mm" or
    # "105 x 70mm"), or given in mm (height_mm defaults to width_mm: round).
    x: float
    y: float
    rotation: float = 0
    base_size_id: int | None = None
    width_mm: float | None = Field(default=None, gt=0)
    height_mm: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def check_size(self):
        if (self.base_size_id is None) == (self.width_mm is None):
            raise ValueError("give either base_size_id or width_mm")
        if self.height_mm is not None and self.width_mm is None:
            raise ValueError("height_mm needs width_mm")
        return self


class TerrainPositionOut(BaseModel):
    # Whether any of the base (within) or all of it (wholly within) is over a
    # terrain area or feature.
    id: int
    within: bool
    wholly_within: bool


class BasePositionOut(BaseModel):
    areas: list[TerrainPositionOut]
    features: list[TerrainPositionOut]


class ModelPositionIn(BaseModel):
    # A model's base on the board (see GameModelPosition).
    unit_model_id: int
    x: float
    y: float
    rotation: float = 0


class ModelPositionOut(ModelPositionIn):
    pass


class DeploymentFormationIn(BaseModel):
    # Where to set a unit down: its formation is centred on (x, y) inches.
    unit_id: int
    x: float
    y: float


class DeployUnitIn(BaseModel):
    # A unit's models, each placed on the board - arriving by Rapid Ingress
    # at its Teleport Homer token, if `teleport_homer`.
    unit_id: int
    positions: list[ModelPositionIn]
    teleport_homer: bool = False
    # Disembarking: a combat disembark move (6", hazard rolls, then
    # Battle-shocked) - when the unit can't be set up within 3" of its
    # transport.
    combat_disembark: bool = False


class DeploymentModelOut(BaseModel):
    unit_model_id: int
    name: str
    # Its base: the base size's name (None if not entered), and its width and
    # height in inches - a placeholder size if it has no measurements
    # (measured False, e.g. "Use model").
    base_size: str | None
    width: float
    height: float
    measured: bool
    # A rectangular base (a hull measured as a box), rather than round or oval.
    box: bool = False
    # Where it is, once deployed (None again once it's destroyed).
    position: ModelPositionOut | None = None
    # Its Wounds characteristic, how many it has left in this game, and
    # whether it's been destroyed.
    wounds: int = 0
    wounds_remaining: int = 0
    destroyed: bool = False


class AuraOut(BaseModel):
    # An aura (or similar reach) from one of a unit's models: the option or
    # ability's name, and its range in inches (base to base).
    unit_model_id: int
    name: str
    range: float


class DeploymentUnitOut(BaseModel):
    unit_id: int
    seat: int
    name: str
    # Every model has Infiltrators: it can be set up outside its deployment
    # zone, more than 9" from the enemy's and from enemy models.
    infiltrators: bool
    deployed: bool
    # Where it starts if not on the battlefield ("reserves" or "embarked"),
    # and the transport it's embarked in.
    formation: str | None = None
    transport_unit_id: int | None = None
    # Every model in it has been destroyed in this game.
    destroyed: bool = False
    models: list[DeploymentModelOut]
    # It's Battle-shocked (its models have 0 OC).
    battle_shocked: bool = False
    # In a battle: what reaches out from its models - auras, and how far a
    # Command phase ability can pick a unit (see app/services/in_game/auras.py).
    auras: list[AuraOut] = []


class ObjectiveControlOut(BaseModel):
    # An objective (see the layout's objectives) now: each player's total OC
    # on it (by seat), and who controls it (None: no one - a tie, or nobody's
    # there).
    objective_id: int
    kind: str
    area_ids: list[int]
    oc: dict[int, int]
    controller: int | None = None
    # The player who's secured it (it stays theirs until their opponent has
    # OC on it), if anyone has.
    secured_by: int | None = None
    # `controller` is as determined at the end of the last phase or turn;
    # this is who would control it if it were determined now.
    live_controller: int | None = None


class TerritoryOut(BaseModel):
    # Which line halves the battlefield into the players' territories
    # ("vertical", "horizontal", "diagonal" or "slanted"), its ends, and each player's
    # half (by seat).
    split: str
    line: list[TerrainPointOut]
    territories: dict[int, list[TerrainPointOut]]


class DeploymentOut(BaseModel):
    deploying_seat: int | None
    units: list[DeploymentUnitOut]
    # Who controls each objective now (see app/services/in_game/objectives.py),
    # and the players' territories.
    objectives: list[ObjectiveControlOut] = []
    territory: TerritoryOut | None = None


class ModelProblemsOut(BaseModel):
    unit_model_id: int
    problems: list[str]


class ModelPathOut(BaseModel):
    # The way a model goes from where it started to where it is, where it
    # bends round a wall: the points it goes through.
    unit_model_id: int
    points: list[TerrainPointOut]


class DeploymentCheckOut(BaseModel):
    # Whether a unit could be deployed (or moved) as placed, and if not why:
    # for the unit as a whole, and for each model with a problem - and, for a
    # move, the way each model goes where it bends round a wall.
    valid: bool
    problems: list[str]
    models: list[ModelProblemsOut]
    paths: list[ModelPathOut] = []


class UnitMoveIn(BaseModel):
    # A unit's move: what kind, and where each of its models ends up (every
    # model, moved or not).
    unit_id: int
    kind: Literal["normal", "advance", "fall_back"]
    positions: list[ModelPositionIn]
    # A FLYING unit takes to the skies (21.03): 2" less, through models and
    # terrain.
    take_to_skies: bool = False
    # A Super-heavy Walker is MOBILE for the move (24.35): through terrain,
    # then a D6 - on a 1, it's Battle-shocked.
    mobile: bool = False


class UnitIdIn(BaseModel):
    unit_id: int


class UnitRollIn(UnitIdIn):
    # An Act of Faith for the roll: the value of the Miracle dice from the
    # owner's pool that substitutes one of its dice (None: all rolled).
    miracle_die: int | None = None


class MiracleIn(BaseModel):
    # An Act of Faith in an attack: the roll a Miracle dice substitutes the
    # first die of - "hit", "wound" or "damage" for the attacking unit,
    # "save" for the defending one - the value of that dice in the pool, and
    # optionally the weapon whose roll it is (by weapon id; otherwise the
    # first such roll of any weapon).
    roll: str
    value: int
    weapon_id: int | None = None


class MovementModelOut(BaseModel):
    unit_model_id: int
    # Its Movement characteristic, in inches.
    movement: int
    # Where it was at the start of the phase (its moves are measured from
    # there, and resetting puts it back) - None if it's off the battlefield.
    start: ModelPositionOut | None = None


class MovementUnitOut(BaseModel):
    unit_id: int
    name: str
    # The moves it can make this phase: Fall Back if it started within
    # Engagement Range, otherwise a Normal move or Advance. (It can be moved
    # again until the phase ends.)
    allowed_kinds: list[str]
    in_engagement_range: bool
    # The move it made this phase, once it has; and its Advance roll, if it's
    # rolled one (kept for the phase, whether or not it Advances).
    kind: str | None = None
    advance_roll: int | None = None
    # It can re-roll that Advance roll now (e.g. Karnivore).
    can_reroll_advance: bool = False
    moved: bool = False
    # It arrived from Reserves this phase (it can't move again).
    arrived: bool = False
    # What's being done to it now (e.g. 'Electro-shock: -2" Move, -2 to
    # Advance and Charge rolls' - its models' movement already allows for it).
    effects: list[str] = []
    # It disembarked from a transport that had moved this phase (it can't
    # move again).
    disembarked: bool = False
    # It can take to the skies (FLY), or be MOBILE (a Super-heavy Walker).
    can_fly: bool = False
    super_heavy_walker: bool = False
    models: list[MovementModelOut]


class MovementOut(BaseModel):
    # The units the player whose turn it is can move, in their movement phase
    # (empty otherwise).
    units: list[MovementUnitOut]


class ShotOut(BaseModel):
    target_unit_id: int
    target_name: str
    total_damage: int
    models_destroyed: int


class ShootingUnitOut(BaseModel):
    # A unit of the player whose turn it is, in their shooting phase: whether
    # it can shoot (and if not, why), how it moved this turn, and what it
    # shot, once it has.
    unit_id: int
    name: str
    can_shoot: bool
    reason: str | None = None
    advanced: bool
    remained_stationary: bool
    moved_less_than_3: bool
    # How far its furthest-moved model went this turn, if known.
    distance: float | None = None
    shot: ShotOut | None = None
    # The ability it can move after shooting with now (e.g. Ride the
    # Thermals), if any, and how far at most.
    shoot_scoot: str | None = None
    shoot_scoot_reach: float | None = None


class ShootingOut(BaseModel):
    units: list[ShootingUnitOut]


class OverwatchOut(BaseModel):
    # At the end of the movement phase (see GET /games/{id}/overwatch): who
    # can Fire Overwatch (`seat`, None if no one can now), whether they can
    # use the stratagem (and if not, why), its CP, and their units on the
    # battlefield.
    seat: int | None
    available: bool
    reason: str | None = None
    cp: int
    units: list[ShootingUnitOut]


class ShootingWeaponOut(BaseModel):
    # A ranged weapon the unit has (an enhancement's if `enhancement`): how
    # many of its models carry it, how many could fire it at the target (a
    # visible target model within range), and whether any at half range.
    id: int
    enhancement: bool
    name: str
    range: int
    carried_by: int
    # One of the transport's embarked models' weapons, fired with its Firing
    # Deck (`carried_by`: how many embarked models have it).
    firing_deck: bool = False
    in_range: int
    half_range: bool
    # Whether it has Assault; and whether it can't be fired at all this phase
    # (the unit Advanced and it isn't Assault).
    assault: bool = False
    # A melee weapon's Attacks characteristic, and whether it's an [EXTRA
    # ATTACKS] one (used as well as one other melee weapon).
    attacks: str = ""
    extra_attacks: bool = False
    unusable: bool = False
    # Chosen to start with (for melee: each model's first weapon).
    default: bool = False


class AllocationGroupOut(BaseModel):
    # One of a unit's allocation groups (05.03): the models in it, and whether
    # the rules fix where it goes - a wounded non-CHARACTER group first,
    # CHARACTER groups last (wounded ones first among them).
    id: int
    model_names: list[str]
    unit_model_ids: list[int]
    character: bool
    wounded: bool


class ShootingTargetOut(BaseModel):
    unit_id: int
    name: str
    # Whether any of the unit's models can see it (dense terrain blocks
    # sight), and whether it's in cover - and if none can, whether its
    # [INDIRECT FIRE] weapons can shoot it anyway (indirect shooting).
    visible: bool
    in_cover: bool
    weapons: list[ShootingWeaponOut]
    indirect: bool = False


class ShootIn(BaseModel):
    unit_id: int
    target_unit_id: int
    weapon_ids: list[int] = []
    enhancement_weapon_ids: list[int] = []
    # The defending player's order for the target's allocation groups (by
    # group id - see GET /games/{id}/allocation-groups); otherwise the least
    # protected first.
    allocation_order: list[int] = []
    # A transport's Firing Deck weapons (embarked models' weapons, by weapon
    # id): each fired by the embarked models carrying it, up to its limit.
    firing_deck_weapon_ids: list[int] = []
    # The attacking unit's Act of Faith (a Hit, Wound or Damage roll) - see
    # MiracleIn. (The target's, for a Saving throw, is its player's decision
    # as the attack's made - see AttackDecisionOut.)
    miracle: MiracleIn | None = None
    # Miracle dice discarded as the unit's selected to shoot or fight, for
    # its abilities: {ability name: the dice's value} (e.g. Righteous
    # Repugnance - see MiracleDicePlayerOut.selection_discards).
    miracle_discards: dict[str, int] = {}


class ReactiveShotIn(ShootIn):
    # A reactive shot (e.g. Hyperspace Hunters): the ability it's for.
    ability: str


class AttackDecisionIn(BaseModel):
    seat: int
    choice: str


class ShootOut(BaseModel):
    # What the battlefield gave the calculator, and its result - and the
    # models it destroyed (the target's, or the shooters' own, e.g. to
    # Hazardous), by unit model id: taken off the battlefield.
    # Or, if the attack's waiting on the defender's decision, `pending` (and
    # no result yet - the game's as it was before the attack).
    in_cover: bool = False
    advanced: bool = False
    remained_stationary: bool = False
    moved_less_than_3: bool = False
    combat: CombatOut | None = None
    destroyed_unit_model_ids: list[int] = []
    pending: AttackDecisionOut | None = None


class SightBubbleOut(BaseModel):
    # Where a unit's guns reach (see GET /games/{id}/shooting/bubble): its
    # longest range it can fire this phase, and the regions it can see within
    # it - drawn together, one shape.
    range: int | None
    regions: list[list[TerrainPointOut]]


class ChargeUnitOut(BaseModel):
    # A unit of the player whose turn it is, in their charge phase: its charge
    # roll (once rolled - the two dice, what its rules add, and their total),
    # whether the charge failed (nothing in reach), and its target once it's
    # charged.
    unit_id: int
    name: str
    dice: list[int] = []
    bonus: int = 0
    roll: int | None = None
    # An ability lets it re-roll its charge roll now (once).
    can_reroll: bool = False
    failed: bool = False
    charged: bool = False
    target_unit_id: int | None = None
    # Every charge target, once it's charged.
    target_unit_ids: list[int] = []
    target_names: list[str] = []
    # It can FLY: it can take to the skies (21.03).
    can_fly: bool = False
    target_name: str | None = None
    # Why it can't charge this turn (it Advanced or Fell Back), if it can't.
    reason: str | None = None
    # One of the opponent's, charging with Heroic Intervention.
    heroic: bool = False


class ChargeOut(BaseModel):
    units: list[ChargeUnitOut]
    # The player whose turn it is has finished charging: it's the end of the
    # phase, when their opponent can use Heroic Intervention.
    charges_ended: bool = False


class ChargeTargetOut(BaseModel):
    # An enemy unit: how close the charging unit is to it (base to base), and
    # whether its roll reaches.
    unit_id: int
    name: str
    distance: float
    in_reach: bool


class ChargeIn(BaseModel):
    # A charge: its targets (one or more - `target_unit_ids`, or just
    # `target_unit_id`), and where each of the unit's models ends up (every
    # one it has left, moved or not) - taking to the skies, for a FLYING unit.
    unit_id: int
    target_unit_id: int | None = None
    target_unit_ids: list[int] = []
    positions: list[ModelPositionIn]
    take_to_skies: bool = False

    @property
    def targets(self) -> list[int]:
        return self.target_unit_ids or (
            [self.target_unit_id] if self.target_unit_id is not None else []
        )


class PileInUnitOut(BaseModel):
    # A unit of the player piling in: whether it can (and if not, why),
    # whether it has, and its models in base contact with an enemy model
    # (they can't move).
    unit_id: int
    name: str
    engaged: bool
    can_pile_in: bool
    reason: str | None = None
    piled_in: bool
    locked_unit_model_ids: list[int] = []


class PileInOut(BaseModel):
    # At the start of the fight phase: whose turn it is to pile in (None once
    # both players are done), and their units.
    seat: int | None
    units: list[PileInUnitOut]


class UnitPlacementIn(BaseModel):
    # Where each of a unit's models ends up (every one it has left).
    unit_id: int
    positions: list[ModelPositionIn]


class ConsolidateIn(UnitPlacementIn):
    # For an engaging consolidation, the enemy units picked to move towards;
    # for an objective one, the objective (by default, the first offered).
    pick_ids: list[int] = []


class SeatIn(BaseModel):
    seat: Literal[1, 2]


class RoundStartRuleOut(BaseModel):
    # A rule that happens at the start of the battle round: its kind
    # ("ability", "army rule", "enhancement" or "detachment rule"), name and
    # text, and the units it's from. An army rule with options (e.g. Doctrina
    # Imperatives) also has which one it is, its options (with what each does
    # in combat), and the one chosen this round (None: none).
    kind: str
    name: str
    description: str
    units: list[str]
    faction_ability_id: int | None = None
    options: list[str] = []
    option_descriptions: dict[str, str] = {}
    # Required: one of its options must be chosen (there's no "none").
    required: bool = False
    chosen: str | None = None
    # It needs the player to decide something (it has options, or its text
    # gives them a choice).
    decision: bool = False
    # A detachment rule giving an army rule (faction_ability_id) one more
    # choice (e.g. Paragons of Terror): its name - see RuleChoiceIn.rule.
    choice_rule: str | None = None


class RuleChoiceIn(BaseModel):
    # A player's option for one of their army rules this battle round (None:
    # none) - or, with `rule`, a detachment rule's extra option for it (e.g.
    # Paragons of Terror - see RoundStartRuleOut.choice_rule).
    seat: Literal[1, 2]
    faction_ability_id: int
    option: str | None = None
    rule: str | None = None


class RoundStartPlayerOut(BaseModel):
    seat: int
    user_name: str
    rules: list[RoundStartRuleOut]


class RoundStartOut(BaseModel):
    # The rules each player has at the start of this battle round.
    battle_round: int
    players: list[RoundStartPlayerOut]


class FightUnitOut(BaseModel):
    # A unit on the battlefield, in the fight phase: whether it has Fights
    # First (and whether that's from charging), whether it's fought, and
    # whether it can fight now (and if not, why).
    unit_id: int
    seat: int
    name: str
    fights_first: bool
    charged: bool
    fought: bool
    can_fight: bool
    reason: str | None = None
    # Abilities it can use when it fights (e.g. Banner of Macragge - see
    # FightIn.abilities).
    abilities: list[str] = []
    # Eligible to fight but not engaged: it makes an overrun fight's pile-in
    # move first (12.06).
    overrun: bool = False


class FightLogOut(BaseModel):
    # A unit that's fought this phase, in order.
    unit_id: int
    unit_name: str
    seat: int
    target_name: str
    fights_first: bool
    total_damage: int
    models_destroyed: int


class ConsolidatingOut(BaseModel):
    # A unit that's fought, which can consolidate now: the unit it fought,
    # and whether that's been destroyed; its consolidation mode ("ongoing",
    # "engaging" or "objective" - see app/services/in_game/fighting.py) and
    # the enemy units (or objectives) it can pick from to move towards (an
    # ongoing consolidation's are all of them).
    unit_id: int
    unit_name: str
    target_name: str
    target_destroyed: bool
    mode: str | None = None
    options: list[IdNameOut] = []


class FightOut(BaseModel):
    # The fight phase's step ("pile_in", "fights_first", "remaining",
    # "consolidate" or "done"), who's to act (pick the next unit to fight, or
    # consolidate), both players' units in the fight (within Engagement Range
    # of an enemy, or that have fought), and what's fought so far. In the
    # Consolidate step, the units that can consolidate now (`consolidations`
    # - the first of them `consolidating`).
    step: str | None
    seat: int | None
    units: list[FightUnitOut]
    fights: list[FightLogOut]
    consolidating: ConsolidatingOut | None = None
    consolidations: list[ConsolidatingOut] = []
    # Whether the player picking can pass instead (every unit of theirs
    # eligible to fight is more than 5" from every enemy unit).
    can_pass: bool = False


class FightTargetOut(BaseModel):
    # An enemy unit within Engagement Range, and the unit's melee weapons
    # against it (in_range: how many of its models can fight with each).
    unit_id: int
    name: str
    weapons: list[ShootingWeaponOut]


class FightSplitIn(BaseModel):
    # How many of a melee weapon's attacks are made against one of the units
    # it targets (04.02: splitting melee attacks). `enhancement`: it's a
    # weapon an enhancement gives (an enhancement weapon id).
    weapon_id: int
    enhancement: bool = False
    target_unit_id: int
    attacks: int


class FightIn(ShootIn):
    # As shooting: every chosen weapon attacks the target - except those in
    # `splits`, whose attacks are split as declared. `allocation_orders`:
    # the defending player's allocation order for each other target unit (by
    # unit id - see ShootIn.allocation_order).
    splits: list[FightSplitIn] = []
    allocation_orders: dict[int, list[int]] = {}
    # Abilities the unit uses as it fights (e.g. Banner of Macragge's +1 A
    # and S - see FightUnitOut.abilities).
    abilities: list[str] = []
    # Righteous Rage: the values of the Miracle dice discarded as it's
    # selected to fight (up to 3 - see GET /games/{id}/miracle-dice).
    righteous_rage: list[int] = []


class SplitCombatOut(BaseModel):
    # The attacks against another of a unit's targets.
    unit_id: int
    name: str
    combat: CombatOut


class FightResultOut(BaseModel):
    # The calculator's result, and the models it destroyed (taken off the
    # battlefield) - against the target, and any other targets it split its
    # attacks between (`split_combats`).
    # (Or, as ShootOut, `pending`.)
    charged: bool = False
    fights_first: bool = False
    combat: CombatOut | None = None
    split_combats: list[SplitCombatOut] = []
    destroyed_unit_model_ids: list[int] = []
    pending: AttackDecisionOut | None = None


class AttackDecisionResultOut(BaseModel):
    # The attack, made with the decision: its result (`shot` - shooting or
    # Fire Overwatch - or `fight`), or the next decision it waits on (their
    # `pending`).
    kind: str
    shot: ShootOut | None = None
    fight: FightResultOut | None = None


class ReachModelIn(BaseModel):
    # A model setting off from (x, y), able to move `distance`.
    unit_model_id: int
    x: float
    y: float
    distance: float


class ReachIn(BaseModel):
    unit_id: int
    models: list[ReachModelIn]


class ReachModelOut(BaseModel):
    # Where the model's base centre can get within its distance, going round
    # what it has to: polygons, together the area. `clearance` is how far its
    # base reaches beyond its centre (to show where the base can get).
    unit_model_id: int
    clearance: float
    regions: list[list[TerrainPointOut]]


class ReachOut(BaseModel):
    models: list[ReachModelOut]


class FormationUnitOut(BaseModel):
    # One of a player's units, as declared: on the battlefield (place None),
    # in Strategic Reserves, or embarked in `transport_unit_id`.
    unit_id: int
    name: str
    points: int
    transport: bool
    place: str | None = None
    transport_unit_id: int | None = None


class FormationGrantOut(BaseModel):
    # A unit's ability that gives another of its player's units an ability
    # as they declare their battle formations (e.g. Thunderhawk Insertion:
    # Deep Strike): the units it can, and the one it does (if any).
    source_unit_id: int
    source_name: str
    ability: str
    grants: str
    unit_id: int | None = None
    targets: list["UnitIdNameOut"] = []


class FormationSplitOut(BaseModel):
    # A transport that can split one of its player's units in two (e.g. an
    # Immolator - see app/services/in_game/unit_splits.py): the units it
    # could, or the one it did (`unit_id`: the original half, `new_unit_id`:
    # the new one - one of which must start embarked in it), and which can
    # use its Cherub ability (if it has one).
    transport_unit_id: int
    transport_name: str
    unit_id: int | None = None
    new_unit_id: int | None = None
    cherub_unit_id: int | None = None
    candidates: list["SplitCandidateOut"] = []


class SplitModelOut(BaseModel):
    unit_model_id: int
    name: str
    weapons: list[str] = []


class SplitCandidateOut(BaseModel):
    # A unit a transport could split: its models that can be picked for the
    # new unit (not its CHARACTER models), and how many to pick.
    unit_id: int
    name: str
    models: list[SplitModelOut] = []
    sizes: list[int] = []


class FormationPlayerOut(BaseModel):
    seat: int
    user_name: str
    done: bool
    army_points: int
    reserves_points: int
    reserves_limit: int
    units: list[FormationUnitOut]
    grants: list[FormationGrantOut] = []
    splits: list[FormationSplitOut] = []


class FormationGrantIn(BaseModel):
    seat: Literal[1, 2]
    source_unit_id: int
    ability: str
    # The unit given the ability - None: none.
    unit_id: int | None = None


class FormationSplitIn(BaseModel):
    # The transport splits the unit (`cherub_to_new`: the new half, not the
    # original, can use its Cherub ability).
    seat: Literal[1, 2]
    transport_unit_id: int
    unit_id: int
    cherub_to_new: bool = False
    # The models that form the new unit (by default, the second half), and
    # whether it starts embarked in the transport.
    unit_model_ids: list[int] | None = None
    embark: bool = False


class FormationUnsplitIn(BaseModel):
    seat: Literal[1, 2]
    unit_id: int


class FormationsOut(BaseModel):
    # Declaring battle formations (at the start of deployment): each player's
    # units and where they start.
    step: str | None
    players: list[FormationPlayerOut]


class FormationIn(BaseModel):
    seat: Literal[1, 2]
    unit_id: int
    # "reserves", "embarked" (in transport_unit_id), or None: the battlefield.
    place: str | None = None
    transport_unit_id: int | None = None


class ReserveUnitOut(BaseModel):
    unit_id: int
    name: str
    # Every model has Deep Strike: it can arrive anywhere (8" from enemies).
    deep_strike: bool
    # Its Teleport Homer token on the battlefield, if it has one (usable with
    # Rapid Ingress, for 1CP less).
    teleport_homer: dict | None = None


class TeleportHomerUnitOut(BaseModel):
    # A unit with a Teleport Homer, and its token (None: not set up).
    unit_id: int
    name: str
    seat: int
    token: dict | None = None


class ResurrectionUnitOut(BaseModel):
    # A unit with a Resurrection Orb that could resurrect at the end of this
    # phase - or is declared to.
    unit_id: int
    name: str
    seat: int
    declared: bool = False


class ResurrectionOut(BaseModel):
    units: list[ResurrectionUnitOut]


class ResurrectionIn(BaseModel):
    seat: Literal[1, 2]
    unit_id: int
    # Taking the declaration back.
    cancel: bool = False


class PhaseStartAbilityOut(BaseModel):
    # An ability its player can use now, at the start of their opponent's
    # phase: the unit, the ability and what it does.
    unit_id: int
    unit_name: str
    ability: str
    description: str | None = None


class PhaseStartOut(BaseModel):
    # The start of the phase: the player the game's waiting on to use their
    # abilities for it (e.g. Defend the Divine Work) - or say they're done -
    # and those abilities; and the abilities used this phase.
    seat: int | None
    phase: str | None
    abilities: list[PhaseStartAbilityOut]
    used: list[PhaseStartAbilityOut] = []
    # Activated abilities for the start of the phase its players could use
    # (see app/services/in_game/activations.py "when").
    activations: list["ActivationOut"] = []


class PhaseStartIn(BaseModel):
    seat: Literal[1, 2]
    unit_id: int
    ability: str


class TeleportHomersOut(BaseModel):
    # At the start of the battle, the players still setting up their tokens;
    # their units with Teleport Homers; and every token on the battlefield.
    waiting_seats: list[int]
    units: list[TeleportHomerUnitOut]
    tokens: list[dict]


class UnitAbilityTargetsOut(BaseModel):
    # A unit's ability that can be used now on one of these units - e.g. at
    # the start of the Shooting phase (Secutor of Olympus), or to rally a
    # Battle-shocked unit (Servo-skull Uplink).
    unit_id: int
    unit_name: str
    ability: str
    description: str | None = None
    targets: list[UnitIdNameOut]


class UnitAbilityTargetIn(BaseModel):
    unit_id: int
    ability: str
    target_unit_id: int


class RepairTargetOut(BaseModel):
    unit_model_id: int
    name: str
    unit_name: str


class RepairOut(BaseModel):
    # A unit's ability that can repair one of these models now (in its
    # player's Command phase - e.g. Omnissiah's Blessing).
    unit_id: int
    unit_name: str
    ability: str
    targets: list[RepairTargetOut]


class RepairIn(BaseModel):
    unit_id: int
    ability: str
    unit_model_id: int


class StartOfShootingResultOut(BaseModel):
    # The D6 rolled, the mortal wounds it inflicted (0 if it failed), and the
    # models they destroyed.
    roll: int
    wounds: int
    destroyed_unit_model_ids: list[int]


class SurgeStartIn(BaseModel):
    # A rule's let the unit make a surge move (21.02) of up to `distance`:
    # "D6" (rolled) or a number of inches.
    unit_id: int
    distance: str


class SurgeMoveOut(BaseModel):
    # A surge move waiting to be made this phase: how far, and towards what.
    unit_id: int
    name: str
    seat: int
    distance: int
    target_unit_id: int
    target_name: str


class ReactiveMoveOut(BaseModel):
    # A unit that can make a reactive move now (e.g. Tactica Obliqua): its
    # ability, the enemy unit that set it off, its roll for how far (once
    # rolled), and how far it can go further near a friendly unit (if it can).
    unit_id: int
    name: str
    seat: int
    ability: str
    trigger_name: str
    roll: int | None = None
    further: float | None = None


class ScoutsUnitOut(BaseModel):
    # A unit that can make a Scouts move, and how far - set up from Strategic
    # Reserves, if `in_reserves` (see app/services/in_game/scouts.py).
    unit_id: int
    name: str
    distance: int
    moved: bool
    in_reserves: bool = False


class ScoutsOut(BaseModel):
    # Whose turn it is to make Scouts moves (None: no one's), and their units
    # that can.
    seat: int | None
    units: list[ScoutsUnitOut]


class TeleportHomerIn(BaseModel):
    seat: Literal[1, 2]
    unit_id: int | None = None
    x: float | None = None
    y: float | None = None


class PsychicAbilityOut(BaseModel):
    # One of a PSYKER unit's psychic abilities: its level, whether it can be
    # used now (and if not, why), and - for Soul Sight - the units it could
    # pick.
    name: str
    level: int
    usable: bool
    reason: str | None = None
    targets: list[UnitIdNameOut] = []


class PsychicUnitOut(BaseModel):
    unit_id: int
    name: str
    seat: int
    psyker_level: int
    used_this_round: int
    abilities: list[PsychicAbilityOut]


class PsychicUseOut(BaseModel):
    unit_name: str
    ability: str
    roll: int
    target_name: str | None = None


class PsychicOut(BaseModel):
    # Every PSYKER unit on the battlefield and its psychic abilities, and the
    # uses this battle round.
    units: list[PsychicUnitOut]
    uses: list[PsychicUseOut]


class PsychicIn(BaseModel):
    unit_id: int
    ability: str
    target_unit_id: int | None = None


class ReservesOut(BaseModel):
    # Bringing units in from Strategic Reserves, in the movement phase: whose
    # turn it is to (`seat`) - the player whose turn it is, or at the end of
    # the phase ("rapid_ingress") their opponent, with the stratagem - and
    # their units in Reserves. `seat` is None when none can arrive (the first
    # battle round, or outside the movement phase).
    step: str | None
    seat: int | None
    battle_round: int
    units: list[ReserveUnitOut]


class ReanimationUnitOut(BaseModel):
    # A unit's Reanimation Protocols this turn: its D3 roll, the wounds that
    # restored to wounded models and the destroyed models it returned - and
    # where to start those still to be set up (none once they are).
    unit_id: int
    name: str
    # (None: returned by another rule - e.g. Sacred Healing.)
    roll: int | None
    healed: int
    returned: int
    to_place: list[ModelPositionOut] = []


class ReanimationOut(BaseModel):
    # At the end of the command phase (see GET /games/{id}/reanimation): the
    # player whose turn it is's Reanimation Protocols, and whether the game
    # is waiting for them to set up returned models.
    placing: bool
    seat: int | None
    units: list[ReanimationUnitOut]


class UnitIdNameOut(BaseModel):
    unit_id: int
    name: str


class CommandAbilityOut(BaseModel):
    # One of the player whose turn it is's units' abilities whose option is
    # selected in their Command phase (see GET /games/{id}/command): its
    # options (with what each does), whether one must be selected, whether it
    # stays until another is (`persistent`), the option active now and
    # whether it was selected this phase - and, for one that applies to
    # another unit, the units it could (`targets`) and the one it does. An
    # army rule (e.g. Combat Doctrines) has its faction ability's id instead
    # of a unit's, the units with it, and the options already used up this
    # battle (`used_options`).
    unit_id: int | None = None
    unit_name: str
    faction_ability_id: int | None = None
    used_options: list[str] = []
    ability: str
    description: str
    options: list[str]
    option_descriptions: dict[str, str] = {}
    required: bool
    persistent: bool
    active: str | None = None
    chosen: bool = False
    targets: list[UnitIdNameOut] = []
    target_unit_id: int | None = None
    needs_target: bool = False
    # Options that target an enemy unit (e.g. Invocation of Machine
    # Vengeance), and the enemy units each could.
    option_targets: dict[str, list[UnitIdNameOut]] = {}
    # The model with it, and how far away a unit it applies to can be (e.g.
    # Rod of the War Forge's 6") - for drawing that range.
    unit_model_id: int | None = None
    target_range: float | None = None


class CommandHealOut(BaseModel):
    # A model that healed at the start of the Command phase: its roll and the
    # wounds it regained.
    unit_name: str
    model_name: str
    ability: str
    roll: int
    healed: int


class ObjectiveSelectionOut(BaseModel):
    # An objective a rule of the player's has them select in their Command
    # phase (e.g. Acquisition At Any Cost's Acquisition objective marker): the
    # one selected (None: not yet), any a stratagem added (e.g. Infoslave
    # Skull), and the objectives to pick from.
    name: str
    rule: str
    objective_id: int | None = None
    extra_objective_ids: list[int] = []
    options: list[IdNameOut] = []


class CommandOut(BaseModel):
    # The player whose turn it is's Command phase abilities (None: it isn't a
    # Command phase), and objectives their rules have them select.
    seat: int | None
    abilities: list[CommandAbilityOut]
    heals: list[CommandHealOut]
    objective_selections: list[ObjectiveSelectionOut] = []
    # The phase it is ("command", or another some abilities are selected in).
    phase: str | None = None


class ObjectiveSelectionIn(BaseModel):
    seat: Literal[1, 2]
    name: str
    objective_id: int


class CommandChoiceIn(BaseModel):
    # A unit's ability's option - or, with `faction_ability_id` (and no
    # unit), an army rule's.
    seat: Literal[1, 2]
    unit_id: int | None = None
    faction_ability_id: int | None = None
    ability: str = ""
    # None: none (only for one that needn't have one).
    option: str | None = None
    target_unit_id: int | None = None


class BattleShockTestOut(BaseModel):
    # A Battle-shock test a unit takes (or must): why, any modifier, the
    # Leadership it needs, its strength - and once taken, its dice (none for
    # Insane Bravery) and whether it passed.
    id: int
    unit_id: int
    unit_name: str
    seat: int
    reason: str
    modifier: int
    leadership: int
    starting_strength: int
    current_strength: int
    dice: list[int] = []
    insane_bravery: bool = False
    passed: bool | None = None
    # Mortal wounds it suffered for failing (e.g. "Delirium: D3 rolled 2").
    mortal_wounds: str | None = None
    # The dice it first rolled, if it re-rolled them (e.g. Wretched Thralls).
    rerolled: list[int] = []


class BattleShockUnitOut(BaseModel):
    unit_id: int
    name: str
    seat: int


class BattleShockOut(BaseModel):
    # Battle-shock now (see GET /games/{id}/battle-shock): the tests waiting
    # to be taken, those taken this phase, the Battle-shocked units, and
    # whether each player (by seat) can use Insane Bravery (None) or why not.
    pending: list[BattleShockTestOut]
    taken: list[BattleShockTestOut]
    battle_shocked: list[BattleShockUnitOut]
    insane_bravery_cp: int | None = None
    insane_bravery: dict[int, str | None] = {}


class HagiomnifexUnitOut(BaseModel):
    # A unit with Hagiomnifex: its ability in play this phase (if one was
    # selected), whether it can select one now (or why not), and its options.
    unit_id: int
    name: str
    seat: int
    active: str | None = None
    reason: str | None = None
    abilities: list[str] = []


class SacredHealingIn(BaseModel):
    # The unit (led by a Hospitaller), and the value of the Miracle dice to
    # discard to return up to D3+1 models instead of 1 (None: don't). Or
    # another ability that returns models (`ability` - e.g. Salvationist
    # Medikit, Healing Tears: no discard).
    unit_id: int
    discard: int | None = None
    ability: str = "Sacred Healing"


class HagiomnifexIn(BaseModel):
    unit_id: int
    ability: str


class CondemnationUnitOut(BaseModel):
    # A unit with Condemnatory Psalms (Chorus of Condemnation) or Enhanced
    # Augurs (Cohort Acquisitus) - `ability`: the enemy units it could condemn
    # or analyse now (or why none).
    unit_id: int
    name: str
    reason: str | None = None
    targets: list[UnitIdNameOut] = []
    ability: str | None = None


class JudgementOut(BaseModel):
    # Judged for Execution: the units with it (the enemy units each could
    # judge now, or why none), and the enemy units judged now.
    units: list[CondemnationUnitOut] = []
    judged: list[UnitIdNameOut] = []


class QuarryUnitOut(BaseModel):
    # A unit with an ability that selects a quarry (e.g. Virtue of
    # Intolerance, Focused Hunters): its quarry (if it has one), and the
    # enemy units it could select now (or why none).
    unit_id: int
    name: str
    ability: str
    hint: str = ""
    quarry: UnitIdNameOut | None = None
    reason: str | None = None
    targets: list[UnitIdNameOut] = []


class QuarryOut(BaseModel):
    units: list[QuarryUnitOut] = []


class ActivationOut(BaseModel):
    # A unit's activated ability (see app/services/in_game/activations.py):
    # what it could target now, its options (if it's a choice), or why it
    # can't be used now.
    unit_id: int
    name: str
    seat: int
    ability: str
    description: str = ""
    reason: str | None = None
    targets: list[UnitIdNameOut] = []
    options: list[str] = []
    # "start" / "end": used in the phase's start or end step (see
    # PhaseStartOut, PhaseEndOut); "round_start": at the start of the round.
    when: str | None = None


class PhaseEndOut(BaseModel):
    # The end step of the phase (see app/services/in_game/phase_end.py): the
    # player it's waiting on (None: it isn't open, or they're all done), and
    # the activated abilities for the end of the phase its players can use.
    seat: int | None
    phase: str | None
    open: bool
    activations: list[ActivationOut] = []


PhaseStartOut.model_rebuild()


class ReactiveShotOut(BaseModel):
    # A reactive shot a unit could take now (see
    # app/services/in_game/reactive_shots.py) - and at which enemy units.
    unit_id: int
    name: str
    seat: int
    ability: str
    targets: list[UnitIdNameOut] = []


class ActivationIn(BaseModel):
    unit_id: int
    ability: str
    target_unit_id: int | None = None
    option: str | None = None


class ActivationResultOut(BaseModel):
    note: str = ""
    activations: list[ActivationOut] = []


class RelicsUnitOut(BaseModel):
    # A unit with Relics of the Matriarchs: the relics it chose this battle
    # round, how many it can choose (two - one while Damaged), whether it can
    # now (or why not), and every relic.
    unit_id: int
    name: str
    chosen: list[str] = []
    allowed: int
    reason: str | None = None
    options: list[str] = []
    descriptions: dict[str, str] = {}


class RelicsIn(BaseModel):
    unit_id: int
    options: list[str] = []


class CondemnationOut(BaseModel):
    units: list[CondemnationUnitOut] = []
    # The enemy units condemned or analysed now (+3" detection range each).
    condemned: list[UnitIdNameOut] = []


class CondemnIn(BaseModel):
    unit_id: int
    target_unit_id: int


class ScentingFearOut(BaseModel):
    # Scenting Fear (see app/seeds/factions/chaos_knights/scenting_fear.py):
    # the player who can use it now (None: no one), why not if they have it
    # and can't, the enemy units they could select, and the units selected
    # with it now (+6" detection range).
    seat: int | None = None
    reason: str | None = None
    targets: list[UnitIdNameOut] = []
    scented: list[UnitIdNameOut] = []


class ScentingFearIn(BaseModel):
    seat: int
    target_unit_id: int


class FieryConvictionIn(BaseModel):
    # The unit (with Junith Eruita), and the value of the Miracle dice to
    # discard for 1CP (None: a Leadership test instead).
    unit_id: int
    discard: int | None = None


class SacredHealingUnitOut(BaseModel):
    # A unit that can use Sacred Healing (or another `ability` that returns
    # models) now, how many of its models are destroyed (that it could
    # return), how many it returns (`count` - a dice expression), and how
    # many discarding a Miracle dice (`discard_count`, if it can).
    unit_id: int
    name: str
    destroyed: int
    ability: str = "Sacred Healing"
    count: str = "1"
    discard_count: str | None = "D3+1"


class MiracleOfferOut(BaseModel):
    # A rule the player can use now if they choose (e.g. Psalm of Righteous
    # Judgement, for the enemy unit just destroyed).
    id: int
    rule: str
    unit_name: str | None = None


class MiracleUseOut(BaseModel):
    # A rule that discarded or re-rolled Miracle dice this phase.
    rule: str
    removed: list[int]
    added: list[int]


class MiracleDicePlayerOut(BaseModel):
    # An Adepta Sororitas player's Miracle dice now: the pool, and the rules
    # that discard or re-roll them they can use now - the Manual of Saint
    # Griselda (or why not, if they have it), the Chaplet of Sacrifice (how
    # many it can re-roll, or why none), open offers, and the units that can
    # discard dice for Righteous Rage as they fight (by unit id: at most how
    # many).
    seat: int
    pool: list[int]
    manual: bool = False
    manual_reason: str | None = None
    chaplet: int = 0
    chaplet_reason: str | None = None
    offers: list[MiracleOfferOut] = []
    righteous_rage: dict[int, int] = {}
    # Its units' abilities that can discard a Miracle dice as they're
    # selected to shoot or fight now (by unit id), and its units that can use
    # Sacred Healing now (by unit id: how many destroyed models it could
    # return).
    selection_discards: dict[int, list[str]] = {}
    sacred_healing: list[SacredHealingUnitOut] = []
    # Units that can use Fiery Conviction now (by id: their names).
    fiery_conviction: dict[int, str] = {}
    used: list[MiracleUseOut] = []


class MiracleDiceIn(BaseModel):
    # The values of the Miracle dice to discard (the Manual of Saint Griselda)
    # or re-roll (the Chaplet of Sacrifice).
    seat: int
    values: list[int]


class MiracleOfferIn(BaseModel):
    # Takes an offer, discarding the Miracle dice of `value` - or declines it
    # (`value` None).
    seat: int
    offer_id: int
    value: int | None = None


class BattleShockTakeIn(BaseModel):
    # Take the test with Insane Bravery (passed automatically, for its CP)?
    insane_bravery: bool = False
    # An Act of Faith: the value of the Miracle dice that's its first die.
    miracle_die: int | None = None


class BattleShockRequireIn(BaseModel):
    # A rule or stratagem makes the unit take a Battle-shock test.
    unit_id: int
    reason: str
    modifier: int = 0


class DestroyedModelOut(BaseModel):
    # A model destroyed in a turn: when (phase), whose, its unit, the unit
    # whose attacks destroyed it (None: none), and whether its unit was
    # destroyed with it.
    phase: str | None = None
    seat: int
    unit_id: int
    unit_name: str
    model_name: str
    destroyed_by_unit_id: int | None = None
    destroyed_by: str | None = None
    unit_destroyed: bool


class TurnStartObjectiveOut(BaseModel):
    # An objective at the start of the turn: who controlled it (None: no
    # one), and the units within range of it.
    objective_id: int
    kind: str
    controller: int | None = None
    unit_ids: list[int] = []


class TurnRecordOut(BaseModel):
    # What happened in a turn (see GET /games/{id}/turn-record): the models
    # destroyed, and how the objectives stood at its start (none recorded:
    # an empty list).
    battle_round: int
    turn_seat: int
    destroyed: list[DestroyedModelOut]
    start: list[TurnStartObjectiveOut]


class ClaimOfferOut(BaseModel):
    # A tactical secondary completed at a scoring moment, waiting for its
    # holder to claim or hold it: its VP and why.
    id: int
    seat: int
    game_secondary_id: int
    name: str
    timing: str
    points: int
    reasons: list[ScoreReasonOut]


class ScoringOut(BaseModel):
    # Automatic scoring now (see GET /games/{id}/scoring): the tactical
    # secondaries to claim or hold, and what was scored this turn (by seat).
    offers: list[ClaimOfferOut]
    scored: dict[int, list[GameScoreOut]]


class ActionTargetOut(BaseModel):
    kind: str  # "objective" or "area"
    id: int
    label: str


class ActionOptionOut(BaseModel):
    # An action the unit's player has (from a mission card): what the unit
    # could do it on now, or why it can't.
    action: str
    card: str
    completes: str
    targets: list[ActionTargetOut]
    reason: str | None = None


class UnitActionOut(BaseModel):
    # An action a unit started this turn, and how it's gone ("started",
    # "completed" or "failed").
    unit_id: int
    unit_name: str
    action: str
    target: str
    status: str


class ActionsOut(BaseModel):
    # In the Shooting phase (see GET /games/{id}/actions): each of the
    # player whose turn it is's units' actions (by unit id), and the actions
    # started this turn.
    options: dict[int, list[ActionOptionOut]]
    started: list[UnitActionOut]


class ActionIn(BaseModel):
    unit_id: int
    action: str
    target_id: int


class OperationMarkerOut(BaseModel):
    # An operation marker on the battlefield: whose, what placed it, and
    # where - an objective's marker point or a terrain area's middle (x, y).
    id: int
    seat: int
    source: str
    objective_id: int | None = None
    area_id: int | None = None
    x: float
    y: float
    label: str


class MarkedUnitOut(BaseModel):
    unit_id: int
    unit_name: str
    seat: int
    kind: str


class PromptOptionOut(BaseModel):
    # Something a prompt's player can pick: a terrain area, an objective, an
    # enemy unit or an operation marker (for consecration: which of their
    # units it's for).
    id: int
    label: str
    unit_id: int | None = None


class MissionPromptOut(BaseModel):
    # A choice a mission needs from a player (see GET /games/{id}/mission):
    # what kind, why, its options, and how many to pick (at least, at most).
    id: int
    seat: int
    kind: str
    mission: str
    text: str
    options: list[PromptOptionOut]
    pick_min: int
    pick_max: int
    # For guarding objectives (Burden of Trust): the units that can guard
    # them (`options` are the objectives).
    units: list[PromptOptionOut] = []


class MissionStateOut(BaseModel):
    prompts: list[MissionPromptOut]
    markers: list[OperationMarkerOut]
    marked: list[MarkedUnitOut]


class MissionAnswerIn(BaseModel):
    # The answer to a prompt: the ids picked (terrain areas, enemy units or
    # an operation marker) - or, for consecration, {unit id: objective id}.
    ids: list[int] = []
    consecrations: dict[int, int] = {}
    # Guarding objectives: {objective id: unit id}.
    guards: dict[int, int] = {}


class EmbarkedUnitOut(BaseModel):
    # A unit embarked in a transport that's on the battlefield.
    unit_id: int
    name: str
    transport_unit_id: int
    transport_name: str
    # Its disembark mode now ("rapid" or "tactical" - the player can make a
    # "tactical" one a combat disembark instead): see
    # app/services/in_game/embarked.py.
    mode: str = "tactical"


class EmbarkableUnitOut(BaseModel):
    # A unit that's moved and can embark now, and the transports it can
    # embark in.
    unit_id: int
    name: str
    transports: list[UnitIdNameOut]


class EmbarkedOut(BaseModel):
    # In the movement phase (see GET /games/{id}/embarked): the units the
    # player whose turn it is can disembark, and those it can embark (None:
    # no one can now).
    seat: int | None
    units: list[EmbarkedUnitOut]
    embarkable: list[EmbarkableUnitOut] = []


class EmergencyRollOut(BaseModel):
    # A roll after an emergency disembark (see GameEmergencyRoll): its kind
    # ("hazard", "deadly_demise" or "deadly_demise_wounds"), the model or unit
    # it's for, the roll and the wounds it caused.
    kind: str
    name: str | None = None
    roll: int
    wounds: int


class EmergencyUnitOut(BaseModel):
    # A unit that must emergency disembark from a destroyed transport: where
    # to start its models (only those that fit within 3"), and the
    # transport's wreck (each of its models' bases, as positions with their
    # base sizes in inches).
    unit_id: int
    name: str
    seat: int
    transport_unit_id: int
    transport_name: str
    suggested: list[ModelPositionOut]
    wreck: list[dict]
    # Its models that aren't destroyed ({unit_model_id, name}).
    models: list[dict] = []


class EmergencyOut(BaseModel):
    # Units still to emergency disembark, and the rolls made after those
    # that have (this game, latest last).
    units: list[EmergencyUnitOut]
    rolls: list[EmergencyRollOut] = []


class EmbarkIn(BaseModel):
    unit_id: int
    transport_unit_id: int


FormationGrantOut.model_rebuild()
