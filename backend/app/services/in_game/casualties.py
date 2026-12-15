from __future__ import annotations


from app.models import Unit
from app.engine.state import Game, GameModelDamage
from app.services import dice
from app.services.in_game import deployment, duty_in_death, turn_record

# Wounds and destroyed models in a game. A model that loses all its wounds is
# destroyed: taken off the battlefield (its position removed), so everything
# that looks at the battlefield (coherency, sight, Engagement Range...) no
# longer sees it, and a unit with none left is gone. Only this game: the
# model stays in its list. A rule can leave a destroyed model on the
# battlefield for a while (Duty in Death - see
# app/services/in_game/duty_in_death.py): it's still there, but has no
# wounds left to lose.


def damage(game: Game) -> dict[int, GameModelDamage]:
    # Each damaged (or destroyed) model's record, by unit model id.
    return {d.unit_model_id: d for d in game.model_damage}


def damaged_profile(game: Game, unit_model) -> tuple[int, int] | None:
    # The model's Damaged profile (see datasheet_abilities DAMAGED_PROFILES)
    # if it's on it now: (its wounds range's top, OC lost) - None if it isn't.
    from app.seeds.datasheet_abilities import DAMAGED_PROFILES

    profile = next(
        (
            DAMAGED_PROFILES[a.name]
            for a in unit_model.model.abilities
            if a.name in DAMAGED_PROFILES
        ),
        None,
    )
    if profile is None:
        return None
    record = damage(game).get(unit_model.id)
    if record is None or record.destroyed:
        return None
    left = unit_model.wounds - record.wounds_lost
    return profile if 0 < left <= profile[0] else None


def damaged(game: Game, unit: Unit) -> bool:
    # Whether a model in the unit is on its Damaged profile (for its attacks).
    return any(damaged_profile(game, m) is not None for m in unit.unit_models)


def wounds_remaining(game: Game, unit: Unit) -> dict[int, int]:
    # The wounds each of the unit's models on the battlefield has left, by
    # unit model id (destroyed ones aren't there).
    placed = deployment.positions(game)
    lost = damage(game)
    return {
        m.id: m.wounds - (lost[m.id].wounds_lost if m.id in lost else 0)
        for m in unit.unit_models
        if m.id in placed and not (m.id in lost and lost[m.id].destroyed)
    }


def _lose(game: Game, unit_model, wounds: int, destroyed_by: Unit | None = None) -> None:
    # The model loses `wounds` (to none left, at most) - and if it has none
    # left, it's destroyed and taken off the battlefield (and that's recorded
    # - by `destroyed_by`'s attacks, if given; see
    # app/services/in_game/turn_record.py).
    if wounds <= 0:
        return
    record = damage(game).get(unit_model.id)
    if record is None:
        record = GameModelDamage(unit_model_id=unit_model.id, wounds_lost=0, destroyed=False)
        game.model_damage.append(record)
    record.wounds_lost = min(unit_model.wounds, record.wounds_lost + wounds)
    if record.wounds_lost >= unit_model.wounds:
        record.destroyed = True
        unit = deployment.find_unit(game, unit_model.unit_id)
        if unit_model.id in deployment.positions(game):
            if not duty_in_death.lingers(game, unit, unit_model, destroyed_by):
                _remove(game, unit, unit_model, destroyed_by)
        # The last of an ADEPTA SORORITAS unit: a Miracle dice (Acts of
        # Faith). (Imported here: it imports this module.)
        from app.seeds.factions.adepta_sororitas import acts_of_faith

        acts_of_faith.model_destroyed(game, unit, unit_model)
        _dies_with(game, unit, unit_model, destroyed_by)


# Triarchal Menhirs (The Silent King): if its CHARACTER model (Szarekh) is
# destroyed, the unit's remaining models with the ability are too.
DIES_WITH_CHARACTER = "Triarchal Menhirs"


def _dies_with(game: Game, unit: Unit, unit_model, destroyed_by: Unit | None) -> None:
    keywords = {k.name for k in unit_model.model.keywords}
    names = {a.name for a in unit_model.model.abilities}
    if DIES_WITH_CHARACTER not in names or "CHARACTER" not in keywords:
        return
    lost = damage(game)
    for other in unit.unit_models:
        if other.id == unit_model.id or (other.id in lost and lost[other.id].destroyed):
            continue
        if any(a.name == DIES_WITH_CHARACTER for a in other.model.abilities):
            left = other.wounds - (lost[other.id].wounds_lost if other.id in lost else 0)
            _lose(game, other, left, destroyed_by)


def _remove(game: Game, unit: Unit, unit_model, destroyed_by: Unit | None) -> None:
    # Takes a destroyed model off the battlefield (and records that).
    position = deployment.positions(game)[unit_model.id]
    controlled = []
    if len(deployment.models_on_battlefield(game, unit)) == 1:
        # The last of its unit: rules for that happen before it's removed
        # (e.g. Executioner).
        # (Imported here: battle_shock imports this module.)
        from app.services.in_game import battle_shock

        battle_shock.unit_about_to_be_destroyed(game, unit_model, destroyed_by)
        # The objectives its player controls that it's within range of, for
        # rules about where it was destroyed (e.g. Cached Acquisition).
        controlled = turn_record.controlled_objectives_of(game, unit)
    # A transport with units inside: where it was, for them to emergency
    # disembark round (see app/services/in_game/emergency.py).
    from app.services.in_game import emergency

    emergency.record_wreck(game, unit, unit_model, position)
    # (Deadly Demise - a transport with units inside explodes once they're
    # out: see emergency.py.)
    if not emergency.carrying(game, unit):
        emergency.deadly_demise(game, unit, unit_model, position)
    # Rules for a friendly model destroyed nearby (e.g. Vengeance for the
    # Omnissiah).
    from app.seeds.factions.adeptus_mechanicus import vengeance

    vengeance.model_destroyed(
        game, unit, unit_model,
        deployment.base_at(unit_model, position.x, position.y, position.rotation),
    )
    game.model_positions.remove(position)
    turn_record.record_destruction(game, unit_model, destroyed_by, controlled, position)


def remove_from_battlefield(game: Game, unit_model_id: int, destroyed_by_id: int | None) -> None:
    # Takes a model that was destroyed earlier but left on the battlefield
    # (a lingering one) off it now - destroyed by the attacks of the unit
    # `destroyed_by_id`, if any.
    unit_model = next(
        m
        for p in game.players
        for u in p.army_list.units
        for m in u.unit_models
        if m.id == unit_model_id
    )
    if unit_model.id in deployment.positions(game):
        destroyed_by = (
            deployment.find_unit(game, destroyed_by_id) if destroyed_by_id is not None else None
        )
        _remove(game, deployment.find_unit(game, unit_model.unit_id), unit_model, destroyed_by)


def mortal_fnp(unit_model) -> int | None:
    # The Feel No Pain a model uses against mortal wounds: the better of its
    # Feel No Pain and its Feel No Pain against mortal wounds, if it has
    # either.
    model = unit_model.model
    values = [v for v in (model.feel_no_pain, model.feel_no_pain_mortal) if v]
    return min(values) if values else None


def resists(unit_model) -> bool:
    # Whether the model's Feel No Pain negates one mortal wound (a D6 roll).
    fnp = mortal_fnp(unit_model)
    return fnp is not None and dice.randint(1, 6) >= fnp


def mortal_wounds(
    game: Game, unit: Unit, wounds: int, destroyed_by: Unit | None = None
) -> list[int]:
    # The unit suffers mortal wounds, one at a time (06.02): each to a wounded
    # non-CHARACTER model, or else any non-CHARACTER model, or else a wounded
    # CHARACTER, or else any CHARACTER - and what's left over goes on to the
    # next model. Each can be negated by the model's Feel No Pain (see
    # mortal_fnp). The models destroyed (by `destroyed_by`, if a unit's rule
    # inflicted them).
    from app.services.list_building.enhancements import model_keywords

    destroyed = []
    for _ in range(wounds):
        left = wounds_remaining(game, unit)
        if not left:
            break
        models = {m.id: m for m in unit.unit_models}

        def rank(i: int) -> tuple:
            character = "CHARACTER" in model_keywords(unit, models[i])
            return (character, left[i] >= models[i].wounds, i)

        target = models[min(left, key=rank)]
        if resists(target):
            continue
        _lose(game, target, 1, destroyed_by)
        if damage(game)[target.id].destroyed:
            destroyed.append(target.id)
    return destroyed


def apply_attack(
    game: Game,
    attacker: Unit,
    defender: Unit,
    defender_wounds_before: dict[int, int],
    defender_wounds_after: dict[int, int],
    attacker_damage: dict[int, int],
) -> list[int]:
    # Applies an attack's result (see app/services/combat.py): the wounds each
    # defending model lost, and the hazardous wounds each attacking model
    # took. The models destroyed, by unit model id.
    destroyed = []
    for side, losses, by in (
        (
            defender,
            {i: defender_wounds_before[i] - w for i, w in defender_wounds_after.items()},
            attacker,
        ),
        # Its own Hazardous weapons: not destroyed by an enemy.
        (attacker, attacker_damage, None),
    ):
        for unit_model in side.unit_models:
            lost = losses.get(unit_model.id, 0)
            if lost <= 0:
                continue
            _lose(game, unit_model, lost, by)
            if damage(game)[unit_model.id].destroyed:
                destroyed.append(unit_model.id)
    return destroyed
