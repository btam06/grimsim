from __future__ import annotations

from app.engine.state import Game, GamePlayer

# Gaining CP. Besides the 1CP each player gains at the start of each Command
# phase (Core CP), a player can gain at most MAX_PER_ROUND CP each battle
# round - from abilities, enhancements, discarding a Secondary Mission card
# and so on (Warhammer Event Companion, Generating Command Points). Anything
# over that is lost.

MAX_PER_ROUND = 1


def room(game: Game, player: GamePlayer) -> int:
    # How much more CP the player can gain this battle round.
    gained = player.cp_gained if player.cp_gained_round == game.battle_round else 0
    return max(0, MAX_PER_ROUND - gained)


def gain(game: Game, player: GamePlayer, amount: int = 1) -> int:
    # Gains the player up to `amount` CP (not Core CP), as far as this battle
    # round's cap allows: how much it gained.
    if amount <= 0:
        return 0
    if player.cp_gained_round != game.battle_round:
        player.cp_gained_round, player.cp_gained = game.battle_round, 0
    gained = min(amount, room(game, player))
    player.cp += gained
    player.cp_gained += gained
    return gained
