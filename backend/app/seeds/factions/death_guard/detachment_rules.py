# In a game: what Death Guard detachment rules do beyond the abilities they
# grant (see app/data/factions/death_guard/). The factions package combines
# every faction's. The rest are measured where they apply: Worldblight,
# Reverberant Rancidity and Hypervirulent Strains in contagion.py, Miasmic
# Bombardment as an army activation (datasheet_abilities.py ACTIVATIONS),
# Numberless Horde and Deadly Vectors in detachment_actions.py.

# Manifold Maladies: at the start of each battle round, the army can select a
# Plague - its chosen Plague from then on (see contagion.army_plague).
EXTRA_ROUND_CHOICES = {
    "Manifold Maladies": {"ability": "Nurgle's Gift (Aura)"},
}
