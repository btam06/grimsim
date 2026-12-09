from app.engine.state import Game, GamePlayer
from app.services.in_game import command_points

# Besides Core CP (1CP each Command phase), a player gains at most 1CP a
# battle round (Warhammer Event Companion, Generating Command Points).


def _game(battle_round=1):
    player = GamePlayer(seat=1, cp=3)
    return Game(battle_round=battle_round, players=[player]), player


def test_one_cp_a_battle_round_besides_core_cp():
    game, player = _game()
    assert command_points.room(game, player) == 1
    assert command_points.gain(game, player) == 1
    assert player.cp == 4
    # Over the cap: lost.
    assert command_points.gain(game, player) == 0
    assert command_points.gain(game, player, 2) == 0
    assert player.cp == 4 and command_points.room(game, player) == 0

    # A new battle round: room again.
    game.battle_round = 2
    assert command_points.room(game, player) == 1
    assert command_points.gain(game, player, 2) == 1
    assert player.cp == 5


def test_nothing_to_gain_uses_no_room():
    game, player = _game()
    assert command_points.gain(game, player, 0) == 0
    assert command_points.room(game, player) == 1
