from __future__ import annotations

from dataclasses import dataclass, field

# Army-building rules that let a list include units from a faction other than
# its own. Each is defined in the info.py of the faction whose lists it applies
# to (ALLY_RULES) - e.g. Drukhari's Corsairs and Travelling Players, or an
# Imperium faction's Imperial Agents and Imperial Knights - and applied by
# app/services/list_building/allies.py.


@dataclass(frozen=True)
class AllyRule:
    # The faction whose lists can include them.
    host_faction: str
    # The faction whose units can be included.
    ally_faction: str
    # A model from it needs one of these keywords.
    model_keywords: tuple[str, ...]
    # Most points of these units a list can include, by its points limit (no
    # entry: no cap) - e.g. Drukhari: up to 500 pts of HARLEQUINS/ANHRATHE
    # units at 2000 points.
    points_limits: dict[int, int] = field(default_factory=dict)
    # Whether models included this way can be given Enhancements.
    enhancements: bool = True
    # Most models a list can include this way (None: no cap) - e.g.
    # Dreadblades: 1 TITANIC CHAOS KNIGHTS model.
    model_limit: int | None = None
    # Rules sharing a group are alternatives: a list can include models under
    # only one of them (e.g. Dreadblades: either 1 TITANIC model or up to 3
    # WAR DOG models).
    choice_group: str | None = None
    # Only for a list that has taken this detachment (None: any list) - e.g.
    # Iconoclast Fiefdom's DAMNED units.
    detachment: str | None = None
    # Most units a list can include this way, by its points limit (no entry:
    # no cap) - e.g. Assigned Agents: 2 RETINUE units at Strike Force. A unit
    # is included under the first of its faction's rules whose keywords any
    # of its models has (so an Imperial Agents unit with a CHARACTER and a
    # RETINUE model is a CHARACTER unit).
    unit_limits: dict[int, int] = field(default_factory=dict)
    # Units that don't count towards `unit_limits`: one per unit in the list
    # (of any faction) with all the keywords of the paired tuple - e.g.
    # Inquisitorial Henchmen: an INQUISITORIAL AGENTS unit per INQUISITOR unit.
    free_units: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # Whether a model included this way can be the list's WARLORD (e.g.
    # Tallyband Summoners: "No PLAGUE LEGIONS models from your army can be
    # your WARLORD").
    warlord: bool = True


def imperial_allies(host_faction: str) -> list[AllyRule]:
    # The ally rules of an Imperium faction (Adepta Sororitas, Adeptus
    # Custodes, Adeptus Mechanicus, Adeptus Titanicus, Astra Militarum, Grey
    # Knights, Imperial Agents, Imperial Knights, Space Marines): its lists can
    # include Imperial Agents' units (Assigned Agents) - up to 1/2/3 CHARACTER
    # units, 1/1/2 REQUISITIONED units and 1/2/3 RETINUE units at Incursion/
    # Strike Force/Onslaught, and their DEDICATED TRANSPORTS as normal - and
    # Imperial Knights' Freeblades - either 1 TITANIC model or up to 3 ARMIGER
    # models (as Chaos Knights' Dreadblades, below) - other than its own
    # faction's. Models included this way can't be given Enhancements.
    rules = [
        AllyRule(
            host_faction=host_faction,
            ally_faction="Imperial Agents",
            model_keywords=("CHARACTER",),
            enhancements=False,
            unit_limits={1000: 1, 2000: 2, 3000: 3},
        ),
        AllyRule(
            host_faction=host_faction,
            ally_faction="Imperial Agents",
            model_keywords=("REQUISITIONED",),
            enhancements=False,
            unit_limits={1000: 1, 2000: 1, 3000: 2},
        ),
        AllyRule(
            host_faction=host_faction,
            ally_faction="Imperial Agents",
            model_keywords=("RETINUE",),
            enhancements=False,
            unit_limits={1000: 1, 2000: 2, 3000: 3},
            # Inquisitorial Henchmen and Navy Bodyguard (their datasheets).
            free_units=(
                ("INQUISITORIAL AGENTS", ("INQUISITOR",)),
                ("VOIDSMEN-AT-ARMS", ("VOIDFARERS", "CHARACTER")),
            ),
        ),
        AllyRule(
            host_faction=host_faction,
            ally_faction="Imperial Agents",
            model_keywords=("DEDICATED TRANSPORT",),
            enhancements=False,
        ),
        AllyRule(
            host_faction=host_faction,
            ally_faction="Imperial Knights",
            model_keywords=("TITANIC",),
            enhancements=False,
            model_limit=1,
            choice_group="Freeblades",
        ),
        AllyRule(
            host_faction=host_faction,
            ally_faction="Imperial Knights",
            model_keywords=("ARMIGER",),
            enhancements=False,
            model_limit=3,
            choice_group="Freeblades",
        ),
    ]
    return [rule for rule in rules if rule.ally_faction != host_faction]


def chaos_allies(host_faction: str) -> list[AllyRule]:
    # The Chaos Knights' Dreadblades rule, for a Chaos faction's lists (Chaos
    # Daemons, Chaos Space Marines, Death Guard, Emperor's Children, Thousand
    # Sons, World Eaters): either 1 TITANIC CHAOS KNIGHTS model or up to 3 WAR
    # DOG models, which can't be given Enhancements. (It also needs every model
    # in the army to be CHAOS, which every model of these factions is.)
    return [
        AllyRule(
            host_faction=host_faction,
            ally_faction="Chaos Knights",
            model_keywords=("TITANIC",),
            enhancements=False,
            model_limit=1,
            choice_group="Dreadblades",
        ),
        AllyRule(
            host_faction=host_faction,
            ally_faction="Chaos Knights",
            model_keywords=("WAR DOG",),
            enhancements=False,
            model_limit=3,
            choice_group="Dreadblades",
        ),
    ]
