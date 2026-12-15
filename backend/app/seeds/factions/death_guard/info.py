from app.list_rules import AllyRule, chaos_allies

FACTION_NAME = "Death Guard"

# Chaos Knights' Dreadblades: 1 TITANIC model or up to 3 WAR DOG models.
# Tallyband Summoners: PLAGUE LEGIONS units (Chaos Daemons datasheets), up to
# 500/1000/1500 points by battle size - none of them its WARLORD.
ALLY_RULES = chaos_allies(FACTION_NAME) + [
    AllyRule(
        host_faction=FACTION_NAME,
        ally_faction="Chaos Daemons",
        model_keywords=("PLAGUE LEGIONS",),
        points_limits={1000: 500, 2000: 1000, 3000: 1500},
        detachment="Tallyband Summoners",
        warlord=False,
    ),
]
