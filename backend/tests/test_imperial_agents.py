from collections import deque

from app.combat_rules import CONDITIONS, EFFECTS
from app.combat_rules.conditions import ANTI_DAEMON_4
from app.combat_rules.effects import ADD_THREE_EXTRA_HITS
from app.seeds import datasheet_abilities, weapon_abilities


def test_anti_daemon_4_is_a_critical_wound_on_4_against_daemons():
    check = CONDITIONS[ANTI_DAEMON_4]
    assert check({"step": "wound", "roll": 4, "defender_keywords": {"DAEMON"}})
    assert not check({"step": "wound", "roll": 3, "defender_keywords": {"DAEMON"}})
    assert not check({"step": "wound", "roll": 6, "defender_keywords": {"INFANTRY"}})


def test_sustained_3_adds_three_hits():
    pending = deque()
    EFFECTS[ADD_THREE_EXTRA_HITS]({}, pending)
    assert list(pending) == [{"auto_hit": True}] * 3
    names = {entry[0] for entry in weapon_abilities.ENTRIES}
    assert {"Sustained 3", "Anti-Daemon 4+", "Psychic Assassin"} <= names


def test_assassins_cant_be_the_warlord():
    assert "Shadow Assignment" in datasheet_abilities.CANNOT_BE_WARLORD
