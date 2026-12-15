from __future__ import annotations

from app.engine.state import Game, GamePlayer, GameStratagemOutcome
from app.models import Stratagem, Unit
from app.seeds import stratagems as stratagem_seeds
from app.services.in_game import deployment
from app.services.in_game.deployment import TOLERANCE, gap

# Stratagems that select something on the battlefield - an enemy unit, an
# objective marker or a terrain feature - or do something to the unit they're
# used on, configured in their faction's stratagem_rules.py ACTIONS (see
# stratagem_seeds.action_config). Their game actions:
#
# - "select_enemy": the use picks an enemy unit - within `range` of the unit
#   (inches; any, if none), `visible` to it, `engaged` with it, `in_contagion`
#   (within its Contagion Range - Death Guard), one that `attacked` it this
#   phase, and none with `excluding` keywords ({"enemy": {...}}). Then it gets
#   `unit_effect` (a UnitEffect - e.g. Bloodrust Deluge: Afflicted), takes a
#   Battle-shock test (`battle_shock`: its modifier), suffers mortal wounds
#   (`per_model_mortals`: {"on", "max"} - a D6 per model of the unit engaged
#   with it; `leechspore`: a D6 per wound its most hurt model has lost, each
#   5+ a mortal wound and a wound regained) - or rules read what was picked
#   (e.g. Death's Heads: every Plague - see contagion.py).
# - "select_objective": an objective marker within `range` of it and
#   `visible` ({"objective": {...}}) - and with `afflicted_battle_shock`,
#   each Afflicted enemy unit within range of it takes a Battle-shock test
#   (Eyestinger Storm). Rules read it (e.g. Signal Pox).
# - "select_terrain": a terrain feature within `range` of it
#   ({"terrain": {...}}) - rules read it (Blighted Land).
# - "select_friendly": another friendly unit ({"friendly": {...}}) - with
#   `attach`, one the unit can lead, that it's then attached to (Mobile
#   Vector - see attachments.py).
# - "unit_rule": the unit itself - `own_effect` (a UnitEffect - e.g. Gnawing
#   Hunger: +1" Move), `fights_first` this phase, `engaged_battle_shock` (each
#   enemy unit engaged with it takes a test, with that modifier), `respawn`
#   (a new copy of it, at its Starting Strength, in Strategic Reserves -
#   Persistent Pests), `deep_strike` this phase (Hidden Amongst the Dead),
#   `through_terrain` this phase (Relentless Grind).
#
# Unit requirements, for any of them: `engaged` (it's within Engagement Range
# of an enemy unit), `acting` (it started an action this turn), `on_targeted` (it's used just after an enemy unit
# selects the unit as a target - offered then: see attack_decisions.py),
# `poxwalkers_near` (a friendly POXWALKERS unit's within 3" of it - Shambling
# Wall), `on_destroyed` (used as its model's destroyed - offered then: see
# unit_abilities.py's Putrid Detonation), `destroyed` (it was just destroyed),
# `in_reserves` (it's in Strategic Reserves), `unengaged`, `characters` (it
# has at least that many CHARACTER models). With `game_only`, the
# stratagem's own conditions/effects are for the calculator only - its game
# action does what they say (see stratagem_effects.attack_stratagems).

SELECT_ENEMY = "select_enemy"
SELECT_OBJECTIVE = "select_objective"
SELECT_TERRAIN = "select_terrain"
SELECT_FRIENDLY = "select_friendly"
UNIT_RULE = "unit_rule"
ACTIONS = (SELECT_ENEMY, SELECT_OBJECTIVE, SELECT_TERRAIN, SELECT_FRIENDLY, UNIT_RULE)
CHOICE_ACTIONS = (SELECT_ENEMY, SELECT_OBJECTIVE, SELECT_TERRAIN, SELECT_FRIENDLY)
ENGAGEMENT_RANGE = 2.0


def _bases(game: Game, unit: Unit) -> list:
    placed = deployment.positions(game)
    return [
        deployment.base_at(m, placed[m.id].x, placed[m.id].y, placed[m.id].rotation)
        for m in deployment.models_on_battlefield(game, unit)
        if m.id in placed
    ]


def _within(game: Game, unit: Unit, other: Unit, reach: float) -> bool:
    return any(gap(a, b) <= reach + TOLERANCE for a in _bases(game, unit) for b in _bases(game, other))


def _keywords(unit: Unit) -> set[str]:
    from app.services.list_building import enhancements as enhancement_rules

    return {k for m in unit.unit_models for k in enhancement_rules.model_keywords(unit, m)}


def _this_phase(game: Game, record) -> bool:
    return (record.battle_round, record.turn_seat, record.phase) == (
        game.battle_round, game.turn_seat, game.phase
    )


def _just_destroyed(game: Game, unit: Unit) -> bool:
    return any(r.unit_id == unit.id and r.unit_destroyed and _this_phase(game, r) for r in game.models_destroyed)


def _attacked(game: Game, enemy: Unit, unit: Unit) -> bool:
    # Whether the enemy unit attacked the unit this phase.
    shots = any(
        s.unit_id == enemy.id and s.target_unit_id == unit.id
        and (s.battle_round, s.turn_seat) == (game.battle_round, game.turn_seat)
        for s in game.unit_shots
    )
    fights = any(
        f.unit_id == enemy.id and getattr(f, "target_unit_id", None) == unit.id
        and (f.battle_round, f.turn_seat) == (game.battle_round, game.turn_seat)
        for f in game.unit_fights
    )
    # (Or it destroyed one of its models this phase.)
    killed = any(
        r.unit_id == unit.id and r.destroyed_by_unit_id == enemy.id and _this_phase(game, r)
        for r in game.models_destroyed
    )
    return shots or fights or killed


def _enemies(game: Game, unit: Unit) -> list[Unit]:
    seat = deployment.owner(game, unit).seat
    return [
        u
        for p in game.players
        if p.seat != seat
        for u in deployment.deployable_units(p)
        if deployment.models_on_battlefield(game, u)
    ]


def enemy_choices(game: Game, unit: Unit, how: dict) -> list[Unit]:
    from app.seeds.factions.adepta_sororitas.unit_abilities import visible_enemies

    reach = how.get("range")
    pool = _enemies(game, unit)
    if how.get("visible"):
        seen = {u.id for u in visible_enemies(game, unit, reach if reach is not None else 1000.0)}
        pool = [u for u in pool if u.id in seen]
    elif reach is not None:
        pool = [u for u in pool if _within(game, unit, u, reach)]
    if how.get("engaged"):
        pool = [u for u in pool if _within(game, unit, u, ENGAGEMENT_RANGE)]
    if how.get("in_contagion"):
        from app.seeds.factions.death_guard import contagion

        pool = [u for u in pool if contagion.within_range_of(game, unit, u)]
    if how.get("attacked"):
        pool = [u for u in pool if _attacked(game, u, unit)]
    excluding = set(how.get("excluding", ()))
    return [u for u in pool if not _keywords(u) & excluding]


def objective_choices(game: Game, unit: Unit, how: dict):
    from app.services.in_game import objectives
    from app.services.in_game.terrain import area_polygon

    found = []
    for objective in objectives.objectives(game):
        polygons = [area_polygon(a) for a in objective.areas]
        reach = how.get("range")
        if reach is not None and not any(
            deployment.distance_to_polygon(b, p) <= reach + TOLERANCE
            for b in _bases(game, unit)
            for p in polygons
        ):
            continue
        found.append(objective)
    return found


def terrain_choices(game: Game, unit: Unit, how: dict):
    from app.services.in_game.terrain import feature_polygons

    layout = game.layout
    found = []
    for feature in layout.features if layout else []:
        reach = how.get("range")
        if reach is not None and not any(
            deployment.distance_to_polygon(b, p) <= reach + TOLERANCE
            for b in _bases(game, unit)
            for p in feature_polygons(feature)
        ):
            continue
        found.append(feature)
    return found


def friendly_choices(game: Game, unit: Unit, how: dict) -> list[Unit]:
    from app.services.in_game import attachments

    if how.get("attach"):
        return attachments.bodyguards(game, unit, tuple(how.get("keywords", ())))
    return []


def choices(game: Game, player: GamePlayer, stratagem: Stratagem, unit: Unit) -> list:
    from app.services.in_game import selected_objectives
    from app.services.in_game.stratagem_actions import Choice

    config = stratagem_seeds.action_config(stratagem.name)
    action = stratagem.game_action
    if action == SELECT_ENEMY:
        return [Choice(u.id, u.label) for u in enemy_choices(game, unit, config.get("enemy", {}))]
    if action == SELECT_OBJECTIVE:
        return [
            Choice(o.id, selected_objectives.label(game, o))
            for o in objective_choices(game, unit, config.get("objective", {}))
        ]
    if action == SELECT_FRIENDLY:
        return [Choice(u.id, u.label) for u in friendly_choices(game, unit, config.get("friendly", {}))]
    if action == SELECT_TERRAIN:
        return [
            Choice(f.id, getattr(f, "name", None) or f"Terrain feature {f.id}")
            for f in terrain_choices(game, unit, config.get("terrain", {}))
        ]
    return []


def target_reason(game: Game, player: GamePlayer, stratagem: Stratagem, unit: Unit) -> str | None:
    from app.services.in_game import movement

    config = stratagem_seeds.action_config(stratagem.name)
    if config.get("destroyed"):
        if not _just_destroyed(game, unit):
            return "it wasn't just destroyed"
    elif config.get("in_reserves"):
        formation = deployment.battle_formation(game, unit)
        if deployment.models_on_battlefield(game, unit) or formation is None or formation.place != "reserves":
            return "it isn't in Strategic Reserves"
    elif not deployment.models_on_battlefield(game, unit):
        return "it isn't on the battlefield"
    if config.get("on_destroyed"):
        return "it's used as one of its models is destroyed"
    if config.get("unengaged") and movement.in_engagement_range(game, unit):
        return "it's engaged"
    if config.get("engaged") and not movement.in_engagement_range(game, unit):
        return "it isn't within Engagement Range of an enemy unit"
    if config.get("acting"):
        from app.services.in_game import actions

        if actions.unit_action(game, unit) is None:
            return "it hasn't started an action this turn"
    if config.get("on_targeted"):
        from app.services.in_game import attack_decisions

        if not attack_decisions.being_targeted(unit):
            return "it's used just after an enemy unit selects it as a target"
    if config.get("poxwalkers_near") and not poxwalker_wall(game, unit):
        return "no friendly POXWALKERS unit is within 3\" of it"
    needed = config.get("characters")
    if needed and sum(1 for m in deployment.models_on_battlefield(game, unit) if "CHARACTER" in {
        k.name for k in m.model.keywords
    }) < needed:
        return f"it doesn't include {needed} CHARACTER models"
    if config.get("leechspore") and _most_hurt(game, unit) is None:
        return "none of its models has lost a wound"
    if stratagem.game_action in CHOICE_ACTIONS and not choices(game, player, stratagem, unit):
        return "there's nothing it could select"
    return None


def poxwalker_wall(game: Game, unit: Unit) -> list[Unit]:
    # Friendly POXWALKERS units within 3" of the unit (Shambling Wall).
    return [
        u
        for u in deployment.deployable_units(deployment.owner(game, unit))
        if u.id != unit.id
        and "POXWALKERS" in _keywords(u)
        and deployment.models_on_battlefield(game, u)
        and _within(game, unit, u, 3.0)
    ]


def _most_hurt(game: Game, unit: Unit):
    from app.services.in_game import casualties

    records = casualties.damage(game)
    hurt = [
        records[m.id]
        for m in deployment.models_on_battlefield(game, unit)
        if m.id in records and not records[m.id].destroyed and records[m.id].wounds_lost > 0
    ]
    return max(hurt, key=lambda r: r.wounds_lost) if hurt else None


def _test(game: Game, unit: Unit, reason: str, modifier: int) -> bool:
    from app.services.in_game import battle_shock

    if battle_shock.is_battle_shocked(game, unit) or any(
        t.unit_id == unit.id for t in battle_shock.pending(game)
    ):
        return False
    if not deployment.models_on_battlefield(game, unit):
        return False
    battle_shock.require(game, unit, reason, modifier)
    return True


def carry_out(
    game: Game, player: GamePlayer, stratagem: Stratagem, unit: Unit, choice_id: int | None, use=None
) -> None:
    from app.services import dice
    from app.services.combat import roll_dice
    from app.services.in_game import casualties, mission_state, unit_effects

    config = stratagem_seeds.action_config(stratagem.name)
    action = stratagem.game_action
    notes = []
    if action in CHOICE_ACTIONS:
        if choice_id not in {c.id for c in choices(game, player, stratagem, unit)}:
            raise ValueError(f"{stratagem.name} needs one of its choices for that unit")
    if action == SELECT_ENEMY:
        enemy = deployment.find_unit(game, choice_id)
        if config.get("unit_effect") is not None:
            unit_effects.apply_effect(game, enemy, stratagem.name, config["unit_effect"], source_unit=unit)
        if config.get("battle_shock") is not None:
            _test(game, enemy, stratagem.name, config["battle_shock"])
        if (per_model := config.get("per_model_mortals")) is not None:
            near = [
                b
                for b in _bases(game, unit)
                if any(gap(b, e) <= ENGAGEMENT_RANGE + TOLERANCE for e in _bases(game, enemy))
            ]
            wounds = min(per_model["max"], sum(1 for _ in near if dice.randint(1, 6) >= per_model["on"]))
            if wounds:
                casualties.mortal_wounds(game, enemy, wounds, destroyed_by=unit)
            notes.append(f"{wounds} mortal wounds")
        if config.get("leechspore"):
            record = _most_hurt(game, unit)
            rolls = [dice.randint(1, 6) for _ in range(record.wounds_lost if record else 0)]
            wounds = min(6, sum(1 for r in rolls if r >= 5))
            if wounds:
                casualties.mortal_wounds(game, enemy, wounds, destroyed_by=unit)
                record.wounds_lost = max(0, record.wounds_lost - wounds)
            notes.append(f"rolled {rolls}: {wounds} mortal wounds")
    elif action == SELECT_FRIENDLY and config.get("friendly", {}).get("attach"):
        from app.services.in_game import attachments

        bodyguard = deployment.find_unit(game, choice_id)
        notes.append(f"{unit.label} now leads {bodyguard.label}")
        attachments.attach(game, unit, bodyguard, stratagem.name)
    elif action == SELECT_OBJECTIVE and config.get("afflicted_battle_shock"):
        from app.seeds.factions.death_guard import contagion

        for enemy in _enemies(game, unit):
            if contagion.afflicted_by(game, enemy, player.seat) and any(
                o.id == choice_id for o in mission_state.unit_objectives(game, enemy)
            ):
                _test(game, enemy, stratagem.name, 0)
    elif action == UNIT_RULE:
        if config.get("own_effect") is not None:
            unit_effects.apply_effect(game, unit, stratagem.name, config["own_effect"], source_unit=unit)
        if config.get("fights_first"):
            from app.services.in_game import activations

            mission_state.mark(game, player.seat, f"{activations.FIGHTS_FIRST}{game.phase}", unit.id)
        if config.get("engaged_battle_shock") is not None:
            for enemy in _enemies(game, unit):
                if _within(game, unit, enemy, ENGAGEMENT_RANGE):
                    _test(game, enemy, stratagem.name, config["engaged_battle_shock"])
        if (near := config.get("near_mortals")) is not None:
            notes += _near_mortals(game, unit, near)
        if config.get("respawn"):
            from app.services.in_game import spawned_units

            models = deployment.unit_models(unit)
            spawned_units.spawn(game, player.seat, unit, models[0].id, len(models), stratagem.name)
            notes.append(f"a new {unit.faction_unit.name} unit is in Strategic Reserves")
    if use is not None and (choice_id is not None or notes):
        use.outcome_link = GameStratagemOutcome(text="; ".join(notes) or None, choice_id=choice_id)


def _near_mortals(game: Game, unit: Unit, how: dict) -> list[str]:
    # A D6 for each enemy unit within `range` of one of the unit's models with
    # `keywords`, +1 if one of those within range has `bonus_keywords`: on
    # `on`+, D`wounds` mortal wounds (Litany of the Electromancer).
    from app.services import dice
    from app.services.in_game import casualties
    from app.services.list_building import enhancements as enhancement_rules

    def model_keywords(m) -> set[str]:
        return enhancement_rules.model_keywords(unit, m)

    wanted = set(how.get("keywords", ()))
    bonus = set(how.get("bonus_keywords", ()))
    mine = [
        (m, deployment.base_at(m, p.x, p.y, p.rotation))
        for m in deployment.models_on_battlefield(game, unit)
        if (not wanted or model_keywords(m) & wanted)
        and (p := deployment.positions(game).get(m.id)) is not None
    ]
    notes = []
    for enemy in _enemies(game, unit):
        theirs = _bases(game, enemy)
        near = [m for m, b in mine if any(gap(b, e) <= how["range"] + TOLERANCE for e in theirs)]
        if not near:
            continue
        roll = dice.randint(1, 6)
        total = roll + (1 if any(model_keywords(m) & bonus for m in near) else 0)
        if total < how["on"]:
            notes.append(f"{enemy.label}: rolled {total}, no effect")
            continue
        wounds = dice.randint(1, how["wounds"])
        casualties.mortal_wounds(game, enemy, wounds, destroyed_by=unit)
        notes.append(f"{enemy.label}: rolled {total}, {wounds} mortal wounds")
    return notes or ["no enemy unit was in range"]


def test_failed(game: Game, unit: Unit, reason: str | None) -> None:
    # The unit failed a Battle-shock test a stratagem made it take: what that
    # does to it (e.g. Tribute of Emphatic Veneration: -1 to its Hit rolls).
    from app.services.in_game import unit_effects

    effect = stratagem_seeds.action_config(reason).get("fail_effect") if reason else None
    if effect is not None:
        unit_effects.apply_effect(game, unit, reason, effect)


def fights_on_death(game: Game, unit: Unit) -> int | None:
    # What a destroyed model of the unit needs on a D6 to stay and fight, from
    # stratagems in effect on it (e.g. Verse of Vengeance: 4+).
    from app.services.in_game import stratagem_effects

    player = deployment.owner(game, unit)
    needed = [
        stratagem_seeds.action_config(use.stratagem.name)["fights_on_death"]
        for use in stratagem_effects.uses_in_effect(game, player)
        if use.target_unit_id == unit.id
        and use.stratagem is not None
        and stratagem_seeds.action_config(use.stratagem.name).get("fights_on_death")
    ]
    return min(needed) if needed else None


def _in_effect(game: Game, unit: Unit, key: str) -> bool:
    from app.services.in_game import stratagem_effects

    player = deployment.owner(game, unit)
    return any(
        use.target_unit_id == unit.id and stratagem_seeds.action_config(use.stratagem.name).get(key)
        for use in stratagem_effects.uses_in_effect(game, player)
    )


def in_effect(game: Game, unit: Unit, name: str) -> bool:
    # Whether the stratagem's been used on the unit and is still in effect.
    from app.services.in_game import stratagem_effects

    player = deployment.owner(game, unit)
    return any(
        use.target_unit_id == unit.id and use.stratagem is not None and use.stratagem.name == name
        for use in stratagem_effects.uses_in_effect(game, player)
    )


def on_targeted(stratagem: Stratagem) -> bool:
    return bool(stratagem_seeds.action_config(stratagem.name).get("on_targeted"))


def on_destroyed(stratagem: Stratagem) -> bool:
    return bool(stratagem_seeds.action_config(stratagem.name).get("on_destroyed"))


def deep_strike(game: Game, unit: Unit) -> bool:
    # Whether a stratagem gave it Deep Strike this phase (Hidden Amongst the
    # Dead).
    return _in_effect(game, unit, "deep_strike")


def through_terrain(game: Game, unit: Unit) -> bool:
    # Whether a stratagem lets it move through terrain this phase
    # (Relentless Grind).
    return _in_effect(game, unit, "through_terrain")


def game_only(stratagem: Stratagem) -> bool:
    return bool(stratagem_seeds.action_config(stratagem.name).get("game_only"))
