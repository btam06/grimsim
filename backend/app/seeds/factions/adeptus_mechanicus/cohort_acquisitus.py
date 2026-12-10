from __future__ import annotations

from app.engine.state import Game
from app.models import Unit
from app.services.in_game import charging, deployment
from app.services.in_game.deployment import TOLERANCE
from app.services.list_building import enhancements as enhancement_rules

# Cohort Acquisitus, in a game - what its rules need measured:
#
# - Noospheric Recon: friendly PTERAXII/INFILTRATORS/RANGERS/SERBERYS
#   RAIDERS/SERBERYS SULPHURHOUNDS units have RECON AUGURY (the detachment
#   rule's granted keyword, in the data). Their Enhanced Augurs is in
#   app/seeds/factions/adepta_sororitas/condemnation.py, with Condemnatory
#   Psalms (the same rule: +3" detection range).
# - Defect Scrutiny: the shooting unit's ranged attacks have [IGNORES COVER]
#   against an enemy unit within 12" of a friendly RECON AUGURY unit (the
#   calculator's TARGET_NEAR_RECON_AUGURY position). The stratagem selects
#   one such unit; here, the one it's attacking.
# - Repolarised Augurs and Clandestine Reposition: stratagem game actions
#   (detection_change, strategic_reserves - see
#   app/services/in_game/stratagem_actions.py).

RECON_AUGURY = "RECON AUGURY"
SCRUTINY_RANGE = 12.0


def recon_augury_units(game: Game, seat: int) -> list[Unit]:
    # The player's RECON AUGURY units on the battlefield.
    player = next(p for p in game.players if p.seat == seat)
    return [
        u
        for u in deployment.deployable_units(player)
        if (models := deployment.models_on_battlefield(game, u))
        and all(RECON_AUGURY in enhancement_rules.model_keywords(u, m) for m in models)
    ]


def target_near_recon_augury(game: Game, seat: int, target: Unit) -> bool:
    # Whether the enemy unit is within 12" of one of the player's RECON
    # AUGURY units.
    return any(
        charging.distance(game, unit, target) <= SCRUTINY_RANGE + TOLERANCE
        for unit in recon_augury_units(game, seat)
    )
