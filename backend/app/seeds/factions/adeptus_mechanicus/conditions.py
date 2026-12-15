from app.combat_rules.conditions import attacker_is_battleline, target_led_by_character

# Adeptus Mechanicus conditions - checks for its own rules (e.g. Doctrina
# Imperatives, Breaching Command, Murderous Imperative), shaped like the core
# ones in app/combat_rules/conditions.py, which combines them.

MELEE_ATTACK_AGAINST_BATTLELINE = "melee_attack_against_battleline"
TARGET_MODEL_BATTLELINE = "target_model_battleline"
RADIUM_JEZZAIL_VS_INFANTRY = "radium_jezzail_vs_infantry"
ARQUEBUS_VS_MONSTER_OR_VEHICLE = "arquebus_vs_monster_or_vehicle"
ATTACKER_NEAR_ADMECH_BATTLELINE = "attacker_near_admech_battleline"
ATTACKER_BATTLELINE_OR_NEAR_ADMECH_BATTLELINE = "attacker_battleline_or_near_admech_battleline"
MELEE_VS_BATTLELINE_OR_NEAR_ADMECH_BATTLELINE = "melee_vs_battleline_or_near_admech_battleline"
PROTECTOR_IMPERATIVE_ACTIVE = "protector_imperative_active"
CONQUEROR_IMPERATIVE_ACTIVE = "conqueror_imperative_active"
TARGET_ELECTRO_PRIESTS_LED_BY_CHARACTER = "target_electro_priests_led_by_character"
KASTELAN_RANGED_WEAPON = "kastelan_ranged_weapon"
KASTELAN_MELEE_WEAPON = "kastelan_melee_weapon"
TARGET_MODEL_KASTELAN = "target_model_kastelan"
TARGET_MODEL_DATASMITH_LEADING_KASTELANS = "target_model_datasmith_leading_kastelans"
NEUTRON_FUSIL_WEAPON = "neutron_fusil_weapon"
OMNISSIAN_AXE_WEAPON = "omnissian_axe_weapon"
ERADICATION_CASTER_WEAPON = "eradication_caster_weapon"
PHOSPHOR_TORCH_WEAPON = "phosphor_torch_weapon"
# The calculator's Positioning (see app/combat_rules/positions.py): a
# friendly ADEPTUS MECHANICUS VEHICLE model was destroyed within 12" of the
# attacking model this battle (Vengeance for the Omnissiah - in a game,
# app/seeds/factions/adeptus_mechanicus/vengeance.py).
VENGEANCE = "vengeance_for_the_omnissiah"
VENGEANCE_ACTIVE = "vengeance_active"

# The calculator's Positioning: the attacking unit disembarked this turn from
# a transport whose Fire Support picked out the target (in a game, see
# app/seeds/factions/adeptus_mechanicus/fire_support.py).
FIRE_SUPPORT_TARGET = "fire_support_target"
FIRE_SUPPORTED_RANGED_ATTACK = "fire_supported_ranged_attack"

# The calculator's Positioning: "within 6\" of a friendly ADEPTUS MECHANICUS
# BATTLELINE unit" (see app/combat_rules/positions.py).
NEAR_ADMECH_BATTLELINE = "near_admech_battleline"

# The calculator's Positioning: within range of the unit's army's Acquisition
# objective marker (Acquisition At Any Cost); and the attack's target within
# range of the attacking army's. In a game, see
# app/services/in_game/selected_objectives.py.
ON_ACQUISITION = "on_acquisition_objective"
TARGET_ON_ACQUISITION = "target_on_acquisition_objective"
ATTACKER_OR_TARGET_ON_ACQUISITION = "attacker_or_target_on_acquisition"
TARGET_WITHIN_ACQUISITION = "target_within_acquisition"
DEFENDER_ON_ACQUISITION = "defender_on_acquisition"

# The calculator's Positioning: the attack's target is within 12" of a
# friendly RECON AUGURY unit (Cohort Acquisitus - e.g. Defect Scrutiny). In a
# game, measured: see app/seeds/factions/adeptus_mechanicus/cohort_acquisitus.py.
TARGET_NEAR_RECON_AUGURY = "target_near_recon_augury"
TARGET_SPOTTED_BY_RECON_AUGURY = "target_spotted_by_recon_augury"

# Data-Psalm Conclave: the attacking / defending model is CULT MECHANICUS
# (e.g. Benedictions of the Omnissiah, Luminescent Blessing); the defending
# model bears the Mantle of the Gnosticarch.
ATTACKER_MODEL_CULT_MECHANICUS = "attacker_model_cult_mechanicus"
TARGET_MODEL_CULT_MECHANICUS = "target_model_cult_mechanicus"
TARGET_MODEL_GNOSTICARCH = "target_model_gnosticarch"
GNOSTICARCH = "Mantle of the Gnosticarch"


def melee_attack_against_battleline(context: dict) -> bool:
    # True at the pre-hit check of a melee attack against a defending unit
    # that contains a BATTLELINE model (e.g. Protector Imperative's -1 to hit).
    return (
        context.get("step") == "pre_hit"
        and not context.get("is_ranged", True)
        and "BATTLELINE" in context.get("defender_keywords", set())
    )


def radium_jezzail_vs_infantry(context: dict) -> bool:
    # True at every step for a radium jezzail's attack against a unit with an
    # INFANTRY model - Achillan Eye.
    return "radium jezzail" in context.get("weapon_name", "").lower() and "INFANTRY" in context.get(
        "defender_keywords", set()
    )


def arquebus_vs_monster_or_vehicle(context: dict) -> bool:
    # True at every step for a transuranic arquebus's attack against a unit
    # with a MONSTER or VEHICLE model - Achillan Eye.
    keywords = context.get("defender_keywords", set())
    return "transuranic arquebus" in context.get("weapon_name", "").lower() and bool(
        keywords & {"MONSTER", "VEHICLE"}
    )


def target_model_battleline(context: dict) -> bool:
    # A defending BATTLELINE model (checked per model, as each model's profile
    # is worked out) - e.g. Emanatus Force Field's 4+ invulnerable save
    # against ranged attacks.
    return context.get("step") == "target_model" and "BATTLELINE" in context.get(
        "target_model_keywords", set()
    )


def attacker_near_admech_battleline(context: dict) -> bool:
    # True at every step while the attacking unit is within 6" of a friendly
    # ADEPTUS MECHANICUS BATTLELINE unit (e.g. Breaching Command's re-rolls).
    return NEAR_ADMECH_BATTLELINE in context.get("attacker_positions", set())


def attacker_battleline_or_near_admech_battleline(context: dict) -> bool:
    # As attacker_is_battleline, or while the attacking unit is within 6" of a
    # friendly ADEPTUS MECHANICUS BATTLELINE unit (Conqueror Imperative).
    return attacker_is_battleline(context) or attacker_near_admech_battleline(context)


def melee_vs_battleline_or_near_admech_battleline(context: dict) -> bool:
    # As melee_attack_against_battleline, or against a defending unit within
    # 6" of a friendly ADEPTUS MECHANICUS BATTLELINE unit (Protector Imperative).
    return (
        context.get("step") == "pre_hit"
        and not context.get("is_ranged", True)
        and (
            "BATTLELINE" in context.get("defender_keywords", set())
            or NEAR_ADMECH_BATTLELINE in context.get("defender_positions", set())
        )
    )


def protector_imperative_active(context: dict) -> bool:
    # The attacking unit has the Protector Imperative active (picked under the
    # calculator's Faction Rules) - e.g. Murderous Imperative.
    return "Protector Imperative" in context.get("attacker_options", set())


def conqueror_imperative_active(context: dict) -> bool:
    # As protector_imperative_active, for the Conqueror Imperative.
    return "Conqueror Imperative" in context.get("attacker_options", set())


def target_electro_priests_led_by_character(context: dict) -> bool:
    # As target_led_by_character, for a led unit with the ELECTRO-PRIESTS keyword.
    return target_led_by_character(context) and "ELECTRO-PRIESTS" in context.get(
        "defender_keywords", set()
    )


def kastelan_ranged_weapon(context: dict) -> bool:
    # Checked once per weapon: a ranged weapon fired by a KASTELAN ROBOTS model
    # (e.g. the Protector Protocol's +2 Attacks).
    return (
        context.get("step") == "pre_weapon"
        and context.get("is_ranged", False)
        and "KASTELAN ROBOTS" in context.get("attacker_model_keywords", set())
    )


def kastelan_melee_weapon(context: dict) -> bool:
    # As kastelan_ranged_weapon, for melee weapons (the Conqueror Protocol).
    return (
        context.get("step") == "pre_weapon"
        and not context.get("is_ranged", True)
        and "KASTELAN ROBOTS" in context.get("attacker_model_keywords", set())
    )


def target_model_kastelan(context: dict) -> bool:
    # A defending KASTELAN ROBOTS model (checked per model - e.g. the Aegis
    # Protocol's +1 Toughness).
    return "KASTELAN ROBOTS" in context.get("target_model_keywords", set())


def target_model_datasmith_leading_kastelans(context: dict) -> bool:
    # A defending CYBERNETICA DATASMITH model in a unit with KASTELAN ROBOTS -
    # i.e. leading them (Robotic Bodyguard's Feel No Pain 4+).
    return "CYBERNETICA DATASMITH" in context.get(
        "target_model_keywords", set()
    ) and "KASTELAN ROBOTS" in context.get("defender_keywords", set())


def eradication_caster_weapon(context: dict) -> bool:
    # The attack is made with an eradication caster (either profile) - e.g.
    # Broad-spectrum Targeting Augurs.
    return context.get("weapon_name", "").lower().startswith("eradication caster")


def phosphor_torch_weapon(context: dict) -> bool:
    # The attack is made with a phosphor torch - e.g. Searing Conflagration.
    return context.get("weapon_name", "").lower() == "phosphor torch"


def neutron_fusil_weapon(context: dict) -> bool:
    # The attack is made with a neutron fusil - e.g. Monocular Targeting Helms.
    return "neutron fusil" in context.get("weapon_name", "").lower()


def omnissian_axe_weapon(context: dict) -> bool:
    # The attack is made with an Omnissian axe - e.g. Vengeance for the
    # Omnissiah.
    return "omnissian axe" in context.get("weapon_name", "").lower()


def fire_supported_ranged_attack(context: dict) -> bool:
    # A ranged attack against the unit a transport the attacking unit
    # disembarked from this turn picked out with Fire Support (ticked under
    # Positioning).
    return context.get("is_ranged", False) and FIRE_SUPPORT_TARGET in context.get(
        "attacker_positions", set()
    )


def vengeance_active(context: dict) -> bool:
    # True at every step while the attacking unit has Vengeance for the
    # Omnissiah's vengeance (ticked under Positioning, or set in a game).
    return VENGEANCE in context.get("attacker_positions", set())



def target_within_acquisition(context: dict) -> bool:
    # True at every step while the attack's target is within range of the
    # attacking army's Acquisition objective marker (e.g. Logis).
    return TARGET_ON_ACQUISITION in context.get("attacker_positions", set())


def attacker_or_target_on_acquisition(context: dict) -> bool:
    # As target_within_acquisition, or while the attacking unit is within
    # range of it (Acquisition At Any Cost).
    return target_within_acquisition(context) or ON_ACQUISITION in context.get(
        "attacker_positions", set()
    )


def target_spotted_by_recon_augury(context: dict) -> bool:
    # True at every step while the attack's target is within 12" of a friendly
    # RECON AUGURY unit (e.g. Defect Scrutiny's [IGNORES COVER]).
    return TARGET_NEAR_RECON_AUGURY in context.get("attacker_positions", set())


def defender_on_acquisition(context: dict) -> bool:
    # True at every step while the defending unit is within range of its own
    # army's Acquisition objective marker (e.g. Genetor).
    return ON_ACQUISITION in context.get("defender_positions", set())

def attacker_model_cult_mechanicus(context: dict) -> bool:
    # At every step: the attacking model is CULT MECHANICUS.
    return "CULT MECHANICUS" in context.get("attacker_model_keywords", set())


def target_model_cult_mechanicus(context: dict) -> bool:
    # The defending model is CULT MECHANICUS (checked per model).
    return "CULT MECHANICUS" in context.get("target_model_keywords", set())


def target_model_gnosticarch(context: dict) -> bool:
    # The defending model bears the Mantle of the Gnosticarch (checked per
    # model).
    return GNOSTICARCH in context.get("target_model_abilities", set())


# {keyword: check}
CONDITIONS = {
    MELEE_ATTACK_AGAINST_BATTLELINE: melee_attack_against_battleline,
    TARGET_MODEL_BATTLELINE: target_model_battleline,
    RADIUM_JEZZAIL_VS_INFANTRY: radium_jezzail_vs_infantry,
    ARQUEBUS_VS_MONSTER_OR_VEHICLE: arquebus_vs_monster_or_vehicle,
    ATTACKER_NEAR_ADMECH_BATTLELINE: attacker_near_admech_battleline,
    ATTACKER_BATTLELINE_OR_NEAR_ADMECH_BATTLELINE: attacker_battleline_or_near_admech_battleline,
    MELEE_VS_BATTLELINE_OR_NEAR_ADMECH_BATTLELINE: melee_vs_battleline_or_near_admech_battleline,
    PROTECTOR_IMPERATIVE_ACTIVE: protector_imperative_active,
    CONQUEROR_IMPERATIVE_ACTIVE: conqueror_imperative_active,
    TARGET_ELECTRO_PRIESTS_LED_BY_CHARACTER: target_electro_priests_led_by_character,
    KASTELAN_RANGED_WEAPON: kastelan_ranged_weapon,
    KASTELAN_MELEE_WEAPON: kastelan_melee_weapon,
    TARGET_MODEL_KASTELAN: target_model_kastelan,
    TARGET_MODEL_DATASMITH_LEADING_KASTELANS: target_model_datasmith_leading_kastelans,
    NEUTRON_FUSIL_WEAPON: neutron_fusil_weapon,
    ERADICATION_CASTER_WEAPON: eradication_caster_weapon,
    PHOSPHOR_TORCH_WEAPON: phosphor_torch_weapon,
    OMNISSIAN_AXE_WEAPON: omnissian_axe_weapon,
    VENGEANCE_ACTIVE: vengeance_active,
    FIRE_SUPPORTED_RANGED_ATTACK: fire_supported_ranged_attack,
    TARGET_WITHIN_ACQUISITION: target_within_acquisition,
    ATTACKER_OR_TARGET_ON_ACQUISITION: attacker_or_target_on_acquisition,
    DEFENDER_ON_ACQUISITION: defender_on_acquisition,
    TARGET_SPOTTED_BY_RECON_AUGURY: target_spotted_by_recon_augury,
    ATTACKER_MODEL_CULT_MECHANICUS: attacker_model_cult_mechanicus,
    TARGET_MODEL_CULT_MECHANICUS: target_model_cult_mechanicus,
    TARGET_MODEL_GNOSTICARCH: target_model_gnosticarch,
}

# Seeded Condition rows: (keyword, name, description).
ENTRIES = [
    (
        FIRE_SUPPORTED_RANGED_ATTACK,
        "Fire Supported Ranged Attack",
        "A ranged attack against the unit picked out by Fire Support from a transport the "
        "attacking unit disembarked from this turn.",
    ),
    (
        MELEE_ATTACK_AGAINST_BATTLELINE,
        "Melee Attack Against Battleline",
        "A melee attack against a defending unit that contains a BATTLELINE model.",
    ),
    (
        TARGET_MODEL_BATTLELINE,
        "Target Model is Battleline",
        "The defending model is a BATTLELINE model (checked per model).",
    ),
    (
        RADIUM_JEZZAIL_VS_INFANTRY,
        "Radium Jezzail vs Infantry",
        "A radium jezzail's attack against a unit with an INFANTRY model.",
    ),
    (
        ARQUEBUS_VS_MONSTER_OR_VEHICLE,
        "Transuranic Arquebus vs Monster/Vehicle",
        "A transuranic arquebus's attack against a unit with a MONSTER or VEHICLE model.",
    ),
    (
        ATTACKER_NEAR_ADMECH_BATTLELINE,
        "Attacker Near AdMech Battleline",
        "The attacking unit is within 6\" of a friendly ADEPTUS MECHANICUS BATTLELINE unit.",
    ),
    (
        ATTACKER_BATTLELINE_OR_NEAR_ADMECH_BATTLELINE,
        "Attacker Battleline or Near AdMech Battleline",
        "The attacking unit is BATTLELINE, or within 6\" of a friendly ADEPTUS MECHANICUS "
        "BATTLELINE unit.",
    ),
    (
        MELEE_VS_BATTLELINE_OR_NEAR_ADMECH_BATTLELINE,
        "Melee Attack vs Battleline or Near AdMech Battleline",
        "A melee attack against a unit that is BATTLELINE, or within 6\" of a friendly "
        "ADEPTUS MECHANICUS BATTLELINE unit.",
    ),
    (
        PROTECTOR_IMPERATIVE_ACTIVE,
        "Protector Imperative Active",
        "The attacking unit has the Protector Imperative active.",
    ),
    (
        CONQUEROR_IMPERATIVE_ACTIVE,
        "Conqueror Imperative Active",
        "The attacking unit has the Conqueror Imperative active.",
    ),
    (
        TARGET_ELECTRO_PRIESTS_LED_BY_CHARACTER,
        "Target is Electro-priests Led by Character",
        "The defending unit is ELECTRO-PRIESTS led by a CHARACTER. Applies at every step.",
    ),
    (
        KASTELAN_RANGED_WEAPON,
        "Kastelan Ranged Weapon",
        "A ranged weapon fired by a KASTELAN ROBOTS model (checked once per weapon).",
    ),
    (
        KASTELAN_MELEE_WEAPON,
        "Kastelan Melee Weapon",
        "A melee weapon used by a KASTELAN ROBOTS model (checked once per weapon).",
    ),
    (
        TARGET_MODEL_KASTELAN,
        "Target Model is a Kastelan",
        "The defending model is a KASTELAN ROBOTS model.",
    ),
    (
        TARGET_MODEL_DATASMITH_LEADING_KASTELANS,
        "Target Model is a Datasmith Leading Kastelans",
        "The defending model is a CYBERNETICA DATASMITH in a unit with KASTELAN ROBOTS.",
    ),
    (
        NEUTRON_FUSIL_WEAPON,
        "Neutron Fusil Weapon",
        "The attack is made with a neutron fusil (checked by its name).",
    ),
    (
        OMNISSIAN_AXE_WEAPON,
        "Omnissian Axe Weapon",
        "The attack is made with an Omnissian axe (checked by its name).",
    ),
    (
        VENGEANCE_ACTIVE,
        "Vengeance for the Omnissiah",
        "A friendly ADEPTUS MECHANICUS VEHICLE model was destroyed within 12\" of the attacking "
        "model this battle. Applies at every step.",
    ),
    (
        TARGET_WITHIN_ACQUISITION,
        "Target Within Acquisition Objective",
        "The attack's target is within range of the attacking army's Acquisition objective "
        "marker. Applies at every step.",
    ),
    (
        ATTACKER_OR_TARGET_ON_ACQUISITION,
        "Attacker or Target Within Acquisition Objective",
        "The attacking unit, or the attack's target, is within range of the attacking army's "
        "Acquisition objective marker. Applies at every step.",
    ),
    (
        TARGET_SPOTTED_BY_RECON_AUGURY,
        "Target Near Recon Augury",
        "The attack's target is within 12\" of a friendly RECON AUGURY unit. Applies at every "
        "step.",
    ),
    (
        DEFENDER_ON_ACQUISITION,
        "Defender Within Acquisition Objective",
        "The defending unit is within range of its own army's Acquisition objective marker. "
        "Applies at every step.",
    ),
    (
        ERADICATION_CASTER_WEAPON,
        "Eradication Caster Weapon",
        "The attack is made with an eradication caster (checked by its name).",
    ),
    (
        PHOSPHOR_TORCH_WEAPON,
        "Phosphor Torch Weapon",
        "The attack is made with a phosphor torch (checked by its name).",
    ),
    (
        ATTACKER_MODEL_CULT_MECHANICUS,
        "Attacker Model is Cult Mechanicus",
        "The attacking model is a CULT MECHANICUS model.",
    ),
    (
        TARGET_MODEL_CULT_MECHANICUS,
        "Target Model is Cult Mechanicus",
        "The defending model is a CULT MECHANICUS model (checked per model).",
    ),
    (
        TARGET_MODEL_GNOSTICARCH,
        "Target Model Bears the Mantle of the Gnosticarch",
        "The defending model bears the Mantle of the Gnosticarch (checked per model).",
    ),
]
