import re

from app.seeds import ability_timings
from app.seeds import datasheet_abilities

# app/seeds/ability_timings.py: every datasheet ability table is timed or
# said not to be, and each timing is a known phase and turn.


def test_every_table_is_timed_or_untimed():
    timed, untimed = set(ability_timings.TIMED), set(ability_timings.UNTIMED)
    assert not timed & untimed
    missing = set(datasheet_abilities.COMBINED) - timed - untimed
    assert not missing, f"add these to ability_timings TIMED or UNTIMED: {sorted(missing)}"
    assert (timed | untimed) <= set(datasheet_abilities.COMBINED)


def test_every_timed_abilitys_timings_are_known():
    for table in ability_timings.TIMED:
        for name in getattr(datasheet_abilities, table):
            for phase, turn in ability_timings.timings(name):
                assert phase in ability_timings.PHASES, (table, name, phase)
                assert turn in ability_timings.TURNS, (table, name, turn)


def test_cawls_abilities():
    # Canticles of the Omnissiah and Self-repair Mechanisms (Command phase),
    # Strategic Commander (start of the battle round); Mechanicus Bodyguard
    # has no set time.
    assert ability_timings.timings("Canticles of the Omnissiah") == [("command", "own")]
    assert ability_timings.timings("Self-repair Mechanisms") == [("command", "own")]
    assert ability_timings.timings("Strategic Commander") == [("round_start", "any")]
    assert ability_timings.timings("Mechanicus Bodyguard") == []


def test_voices_in_the_code():
    # Sicarian Infiltrators/Ruststalkers: at the start of the Fight phase.
    assert ability_timings.timings("Voices in the Code") == [("fight", "any")]


def test_per_entry_timings():
    # Optimised Gait: Advance (Movement) and charge rolls; Technomancer
    # repairs in the Movement phase; Hyperspace Hunters shoots when an enemy
    # arrives, in the opponent's Movement phase.
    assert ability_timings.timings("Optimised Gait") == [("movement", "own"), ("charge", "own")]
    assert ability_timings.timings("Technomancer") == [("movement", "own")]
    assert ability_timings.timings("Hyperspace Hunters") == [("movement", "opponent")]


# Text that says an ability's used at a set time.
_TIMED_TEXT = re.compile(
    r"(Command|Movement|Shooting|Charge|Fight) phase|start of the battle round"
    r"|Declare Battle Formations|deployment|Pre-battle|Remains Stationary|Charge move",
    re.IGNORECASE,
)


def test_every_ability_whose_text_names_a_phase_is_timed():
    missing = [
        name
        for name, description, *_ in datasheet_abilities.ENTRIES
        if description
        and _TIMED_TEXT.search(description)
        and not ability_timings.timings(name)
        and name not in ability_timings.UNTIMED_NAMES
    ]
    assert not missing, f"add these to ability_timings NAMED or UNTIMED_NAMES: {missing}"


def test_named_and_patterned_abilities():
    assert ability_timings.timings("Righteous Denunciation") == [("fight", "any")]
    assert ability_timings.timings('Scouts 9"') == [("pre_battle", "own")]
    assert ability_timings.timings("Firing Deck 7") == [("shooting", "own")]
    assert ability_timings.timings("Deep Strike") == [("movement", "own")]
