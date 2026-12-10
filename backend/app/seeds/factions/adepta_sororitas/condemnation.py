from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException

from app.models import Unit
from app.engine.state import Game, GameCondemnation
from app.services.in_game import deployment
from app.services.in_game.deployment import TOLERANCE, gap
from app.services.list_building import enhancements as enhancement_rules

# Abilities that mark an enemy unit for +3" detection range (13.09: its
# hidden models can be seen from that much further away) - in their player's
# Shooting phase, a unit with one can select one visible enemy unit within
# 12":
#
# - Condemnatory Psalms (Angelic Judgement, the Chorus of Condemnation
#   detachment): its army's ADEPTA SORORITAS INFANTRY FLY units - that unit is
#   condemned.
# - Enhanced Augurs (Noospheric Recon, the Cohort Acquisitus detachment): its
#   army's RECON AUGURY units (PTERAXII, INFILTRATORS, RANGERS, SERBERYS
#   RAIDERS and SERBERYS SULPHURHOUNDS units have that keyword - see the
#   detachment's data) - that unit is analysed.
#
# The rules don't say how long either lasts: here, until the end of that
# Shooting phase - the phase the selecting unit's army shoots in. (Each is
# recorded as a GameCondemnation with its ability.)


@dataclass(frozen=True)
class Marking:
    detachment: str
    keywords: frozenset[str]
    # What the marked unit is ("condemned", "analysed").
    state: str


PSALMS = "Condemnatory Psalms"
ENHANCED_AUGURS = "Enhanced Augurs"
ABILITIES = {
    PSALMS: Marking(
        "Chorus of Condemnation", frozenset({"ADEPTA SORORITAS", "INFANTRY", "FLY"}), "condemned"
    ),
    ENHANCED_AUGURS: Marking("Cohort Acquisitus", frozenset({"RECON AUGURY"}), "analysed"),
}
DETACHMENT = ABILITIES[PSALMS].detachment
KEYWORDS = set(ABILITIES[PSALMS].keywords)
RANGE = 12.0
DETECTION_BONUS = 3.0


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=400, detail=detail)


def _now(game: Game, record) -> bool:
    return (record.battle_round, record.turn_seat, record.phase) == (
        game.battle_round, game.turn_seat, game.phase
    )


def _ability_of(record) -> str:
    # (A record from before Enhanced Augurs: Condemnatory Psalms.)
    return getattr(record, "ability", None) or PSALMS


def marked_by(game: Game, unit: Unit) -> set[str]:
    # The abilities the unit is marked by now (e.g. condemned, analysed).
    return {
        _ability_of(c) for c in game.condemnations if c.target_unit_id == unit.id and _now(game, c)
    }


def condemned(game: Game, unit: Unit) -> bool:
    # Whether it's marked by any of them now.
    return bool(marked_by(game, unit))


def detection_bonus(game: Game, unit: Unit) -> float:
    # What's added to the unit's models' detection range now: +3" for each
    # (condemned and analysed: +6").
    return DETECTION_BONUS * len(marked_by(game, unit))


def ability(game: Game, unit: Unit) -> str | None:
    # The marking ability the unit has (None: none): its army has the
    # detachment, and its models have the keywords.
    army_list = deployment.owner(game, unit).army_list
    names = {d.name for d in army_list.detachments}
    models = deployment.models_on_battlefield(game, unit)
    if not models:
        return None
    for name, marking in ABILITIES.items():
        if marking.detachment in names and all(
            marking.keywords <= enhancement_rules.model_keywords(unit, m) for m in models
        ):
            return name
    return None


def has_psalms(game: Game, unit: Unit) -> bool:
    # Whether the unit has a marking ability (Condemnatory Psalms or Enhanced
    # Augurs).
    return ability(game, unit) is not None


def cant_reason(game: Game, unit: Unit) -> str | None:
    name = ability(game, unit)
    if name is None:
        return "it doesn't have Condemnatory Psalms or Enhanced Augurs"
    if game.phase != "shooting" or game.turn_seat != deployment.owner(game, unit).seat:
        return "it's used in its player's Shooting phase"
    if any(c.unit_id == unit.id and _now(game, c) for c in game.condemnations):
        return "it has already used it this phase"
    return None


def targets(game: Game, unit: Unit) -> list[Unit]:
    # The enemy units the unit could condemn: visible to one of its models
    # (hidden models only within their detection range), within 12".
    from app.services.in_game import shooting

    if cant_reason(game, unit) is not None:
        return []
    sight = shooting.Sight(game)
    own = list(shooting._bases(game, unit).values())
    found = []
    for enemy in shooting.enemy_units(game, unit):
        hidden = shooting.hidden_models(game, enemy, sight)
        detection = shooting.detection_range(game, enemy)
        for model_id, base in shooting._bases(game, enemy).items():
            if any(
                gap(b, base) <= RANGE + TOLERANCE
                and sight.sees(b, base)
                and (model_id not in hidden or shooting.detected(sight, b, base, detection))
                for b in own
            ):
                found.append(enemy)
                break
    return found


def condemn(game: Game, unit: Unit, target: Unit) -> None:
    if (reason := cant_reason(game, unit)) is not None:
        raise _bad_request(f"{unit.label} can't use {ability(game, unit) or PSALMS}: {reason}")
    if target.id not in {t.id for t in targets(game, unit)}:
        raise _bad_request(f'{target.label} isn\'t a visible enemy unit within 12" of it')
    game.condemnations.append(
        GameCondemnation(
            seat=deployment.owner(game, unit).seat,
            unit_id=unit.id,
            target_unit_id=target.id,
            ability=ability(game, unit),
            battle_round=game.battle_round,
            turn_seat=game.turn_seat,
            phase=game.phase,
        )
    )
