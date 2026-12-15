from __future__ import annotations

from app.engine.state import Game
from app.seeds.factions.death_guard import contagion
from app.services.in_game import deployment

# Death Guard detachment rules that happen at the start of a Command phase,
# in a game (see game.py _begin_command_phase):
#
# - Numberless Horde (Shamblerot Vectorium): in its player's Command phase in
#   the second, third and fourth battle rounds (a Strike Force battle - games
#   here have no battle size), a new POXWALKERS unit of 10 models joins their
#   army in Strategic Reserves (see app/services/in_game/spawned_units.py) -
#   a copy of a POXWALKERS unit already in their army.
# - Deadly Vectors (Death Lord's Chosen): in their opponent's Command phase,
#   2D6 for each Afflicted enemy unit (-1 if it's Below Half-strength): on 6
#   or less, D3 mortal wounds.

NUMBERLESS_HORDE = "Numberless Horde"
HORDE_ROUNDS = (2, 3, 4)
HORDE_SIZE = 10
POXWALKERS = "POXWALKERS"
DEADLY_VECTORS = "Deadly Vectors"
_DONE = "command_start:"


def _once(game: Game, seat: int, name: str) -> bool:
    # Whether it's already happened this turn (marking it if not).
    from app.services.in_game import mission_state

    kind = f"{_DONE}{name}"
    if any(
        (m.battle_round, m.turn_seat) == (game.battle_round, game.turn_seat)
        for m in mission_state.marked(game, kind, seat)
    ):
        return True
    mission_state.mark(game, seat, kind, 0)
    return False


def _poxwalker_template(game: Game, player):
    from app.services.list_building import enhancements as enhancement_rules

    for unit in sorted(player.army_list.units, key=lambda u: u.id):
        for m in sorted(unit.unit_models, key=lambda m: m.id):
            keywords = enhancement_rules.model_keywords(unit, m)
            if POXWALKERS in keywords and "CHARACTER" not in keywords:
                return unit, m
    return None, None


def numberless_horde(game: Game) -> None:
    from app.services.in_game import spawned_units

    player = next(p for p in game.players if p.seat == game.turn_seat)
    if NUMBERLESS_HORDE not in contagion.detachment_rules(player):
        return
    if game.battle_round not in HORDE_ROUNDS or _once(game, player.seat, NUMBERLESS_HORDE):
        return
    unit, model = _poxwalker_template(game, player)
    if unit is None:
        return
    spawned_units.spawn(game, player.seat, unit, model.id, HORDE_SIZE, NUMBERLESS_HORDE)


def deadly_vectors(game: Game) -> None:
    from app.services import dice
    from app.services.combat import roll_dice
    from app.services.in_game import battle_shock, casualties

    for player in game.players:
        if player.seat == game.turn_seat:
            continue
        if DEADLY_VECTORS not in contagion.detachment_rules(player):
            continue
        if _once(game, player.seat, DEADLY_VECTORS):
            continue
        enemy = next(p for p in game.players if p.seat == game.turn_seat)
        for unit in deployment.deployable_units(enemy):
            if not contagion.afflicted_by(game, unit, player.seat):
                continue
            roll = dice.randint(1, 6) + dice.randint(1, 6)
            if battle_shock.below_half_strength_strict(game, unit):
                roll -= 1
            if roll <= 6:
                casualties.mortal_wounds(game, unit, roll_dice("D3"))


def command_phase_start(game: Game) -> None:
    numberless_horde(game)
    deadly_vectors(game)
