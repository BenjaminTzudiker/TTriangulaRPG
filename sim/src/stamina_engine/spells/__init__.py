"""Spell catalog and 5 ft grid spell templates (Packet: Magic, Spells)."""

from stamina_engine.spells.catalog import (
    COMBAT_SPELLS,
    SPELL_CATEGORIES,
    UTILITY_SPELLS,
    CombatSpellDef,
    UtilitySpellDef,
    category_spells,
    is_known_combat_spell,
    is_known_utility_spell,
    spell_def,
    utility_spell_def,
)

__all__ = [
    "COMBAT_SPELLS",
    "SPELL_CATEGORIES",
    "UTILITY_SPELLS",
    "CombatSpellDef",
    "UtilitySpellDef",
    "category_spells",
    "is_known_combat_spell",
    "is_known_utility_spell",
    "spell_def",
    "utility_spell_def",
]
