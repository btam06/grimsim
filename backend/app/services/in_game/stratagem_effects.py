from __future__ import annotations

from app.engine.state import Game, GamePlayer, GameStratagemUse
from app.models import Stratagem, Unit
from app.seeds import stratagems as stratagem_seeds
from app.services.in_game import deployment, unit_effects

# Stratagems used on units in a game, in their attacks: a stratagem a player
# used on one of their units is in effect for that unit until it ends - the
# end of the phase it was used in, unless it lasts longer (its duration: until
# the end of the turn, or until its player's next Command phase). While it is,
# the calculator applies it as the unit attacks - or as it's attacked, for one
# used on the unit being attacked (DEFENDER).
#
# Which side a stratagem is for: its combat side, if it has one; otherwise one
# used "just after an enemy unit has selected its targets" (or when the unit's
# "selected as the target" of an attack) is the defender's, and any other the
# attacker's. A defender's one can also be used as its unit's attacked: the
# attack stops to offer it (see attack_decisions.py targeted_stratagem).

ATTACKER = "attacker"
DEFENDER = "defender"
# What a stratagem's "When:" says when it's used on a unit being attacked.
_TARGETED = ("selected its targets", "selected as the target")


def _when(stratagem: Stratagem) -> str:
    text = stratagem.description or ""
    start = text.find("When:")
    if start < 0:
        return ""
    end = text.find("Target:", start)
    return text[start : end if end >= 0 else len(text)]


def side_of(stratagem: Stratagem) -> str:
    if stratagem.combat_side is not None:
        return stratagem.combat_side
    return DEFENDER if any(p in _when(stratagem) for p in _TARGETED) else ATTACKER


def lasting(game: Game, seat: int, use: GameStratagemUse) -> bool:
    # Whether the stratagem the player (`seat`) used is still in effect.
    duration = use.stratagem.duration if use.stratagem is not None else None
    same_turn = (use.battle_round, use.turn_seat) == (game.battle_round, game.turn_seat)
    if duration is None:
        return same_turn and use.phase == game.phase
    if duration == "until_end_of_turn":
        return same_turn
    if duration == "until_next_command_phase":
        used = unit_effects.turn_index(game, use.battle_round, use.turn_seat)
        now = unit_effects.turn_index(game)
        # (The rest of that turn, and the turn after it unless that's theirs:
        # their next Command phase begins it.)
        return now == used or (now == used + 1 and game.turn_seat != seat)
    return False


def uses_in_effect(game: Game, player: GamePlayer) -> list[GameStratagemUse]:
    if game.status != "in_progress" or game.turn_seat is None:
        return []
    return [
        use
        for use in player.stratagem_uses
        if use.stratagem is not None and lasting(game, player.seat, use)
    ]


def in_effect(game: Game, unit: Unit) -> list[Stratagem]:
    # The stratagems its player used on the unit that are still in effect.
    player = deployment.owner(game, unit)
    return [u.stratagem for u in uses_in_effect(game, player) if u.target_unit_id == unit.id]


def has_combat_effect(stratagem: Stratagem) -> bool:
    # Whether the calculator does anything with it.
    return bool(
        stratagem.effects
        or stratagem_seeds.rules(stratagem.name)
        or stratagem_seeds.granted_options(stratagem.name)
    )


def attack_stratagems(game: Game, attacker: Unit, defender: Unit) -> tuple[list, list]:
    # The stratagems in effect for an attack: those used on the attacking unit
    # for its attacks, and those used on the defending one against them.
    from app.services.in_game import stratagem_selections

    # (Not those whose game action does what their effects say - e.g.
    # Bloodrust Deluge makes its chosen unit Afflicted.)
    return (
        [
            s
            for s in in_effect(game, attacker)
            if side_of(s) == ATTACKER and not stratagem_selections.game_only(s)
        ],
        [
            s
            for s in in_effect(game, defender)
            if side_of(s) == DEFENDER and not stratagem_selections.game_only(s)
        ],
    )
