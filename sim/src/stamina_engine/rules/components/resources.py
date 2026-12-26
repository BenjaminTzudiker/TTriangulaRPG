"""HP, stamina, strain and character budgets (Packet: HP, Stamina, Strain, Costs)."""

from dataclasses import dataclass
from fractions import Fraction

from stamina_engine.core.mathx import even_count, odd_count, round_half_up
from stamina_engine.rules.registry import Component, register


@dataclass(frozen=True)
class ResourceRule(Component):
    cites = (
        "Packet: HP",
        "Packet: Stamina",
        "Packet: Not in This Version",
        "Packet: Costs",
        "Packet: Character Advancement",
        "Packet: Strength",
        "Packet: Intelligence",
        "Packet: Will",
        "Packet: Class Trees",
        "Packet: Core Abilities",
        "Packet: Magic",
        "Packet: Spells",
        "Packet: Skill Checks",
        "Ledger CR-1",
        "Ledger CR-2",
        "Ledger CR-3",
        "Ledger CR-4",
        "Ledger CR-5",
        "Ledger CP-1",
        "Ledger CP-4",
        "Ledger CP-5",
    )
    allowed = {
        "start_stamina": frozenset({"max"}),
        # Maximum HP from Strength: + every point (v0.9), or + hp_per_even per even value (0.9.1).
        "hp_strength": frozenset({"every_point", "per_even"}),
        # Keystone / core discount: none, legacy odd_intelligence on cores (0.9.1-0.12.2),
        # or odd_int_non_core_keystones (0.14.0: first odd INT non-core Keystones cost 1 AP).
        "core_discount": frozenset({"none", "odd_intelligence", "odd_int_non_core_keystones"}),
        # Extra Ability Points from even Intelligence: none, 10/40/70..30/60/90 (0.9.1–0.13.5),
        # or 0/30/60/90, 10/40/70, 20/50/80 (0.14.0).
        "bonus_ap": frozenset({"none", "even_intelligence", "even_intelligence_v0_14"}),
        # Martial class cores: strain-based (v0.9 to v0.11.6) or in-fight trade-offs (0.12.0).
        "cores_mode": frozenset({"strain", "in_fight"}),
        # Monk Poised Guard loadout rule: unarmored+shieldless only (0.12.0–0.12.3), or
        # allowed in armor/shields at 1 + armor tier + 2 per shield held stamina (0.12.4).
        "poised_guard_mode": frozenset({"unarmored_only", "armor_tax"}),
        # Active class-tree ability catalog version.
        "abilities_version": frozenset({"v0_13_3", "v0_13_4", "v0_13_5", "v0_14_0"}),
        # Unshaken behavior: threshold (0.13.3: HP <= WIL keeps holds) or keep_will
        # (0.14.0: when HP loss breaks holds, keep up to WIL held stamina across active holds).
        "unshaken_mode": frozenset({"threshold", "keep_will"}),
        # Skill-check attribute SP curve: none (pre-0.14.0) or doubling_1_2_4_8 (0.14.0).
        "sp_attr_curve": frozenset({"none", "doubling_1_2_4_8"}),
        # Combat spell catalog gate: "all" (all 25 engine spells) or "v0_14_0" (10 active spells;
        # 15 shelved spells kept implemented under "all").
        "spell_catalog": frozenset({"all", "v0_14_0"}),
    }

    def hp_max(self, strength: int) -> int:
        raise NotImplementedError

    def max_stamina(self, hp: int, level: int) -> int:
        raise NotImplementedError

    def floors_hp_term(self) -> bool:
        """Whether max_stamina floors current HP at 0 (True through 0.13.5, False in 0.14.0)."""
        return True

    def recovery(self, level: int) -> int:
        raise NotImplementedError

    def strain_max(self, level: int) -> int:
        raise NotImplementedError

    def uses_strain(self) -> bool:
        """Whether the strain pool exists (shelved in packet 0.12.0, Ledger H-10)."""
        return True

    def core_abilities_mode(self) -> str:
        """'strain' (v0.9–v0.11.6) or 'in_fight' (0.12.0: Second Wind, Opportunist,
        Press the Wound, Poised Guard)."""
        return "strain"

    def poised_guard_block_cost(self, armor: int, has_shield: bool) -> int | None:
        """Held stamina per Poised Guard perfect block, or None if the loadout forbids it."""
        return None if (armor > 0 or has_shield) else 1

    def second_wind_at_turn_start(self) -> bool:
        """Packet 0.13.3: Second Wind may also be used at the start of your turn before you
        move or take any action."""
        return False

    def opportunist_cap_base(self) -> int:
        """Base stamina budget for Rogue's Opportunist before adding Cunning (1 in 0.12.0–0.13.3,
        2 in 0.13.4+)."""
        return 1

    def opportunist_has_melee_slip(self) -> bool:
        """Packet 0.13.4: Rogue's Opportunist allows a free dash-distance slip before a melee
        attack (ending in reach, normal OAs apply)."""
        return False

    def ability_catalog_version(self) -> str:
        """Which version of the class-tree ability catalog is active."""
        return "v0_13_3"

    def steady_aim_on_turn_only(self) -> bool:
        """Packet 0.13.5: Steady Aim may only be used on shots made on your turn (not during
        Opportunist in a dash phase)."""
        return False

    def allows_spells(self) -> bool:
        """Packet 0.14.0: enables spellcasting, Sustain, and SP spell budgets."""
        return False

    def spell_catalog_version(self) -> str:
        """'all' (all engine combat spells) or 'v0_14_0' (12 active Wizard T1-T2 spells)."""
        return "all"

    def sustain_escalation_step(self) -> int:
        """Extra held stamina per additional sustained spell beyond the first (0 or 2)."""
        return 0

    def unshaken_behavior(self) -> str:
        """'threshold' (0.13.3: HP <= WIL keeps holds) or 'keep_will' (0.14.0: keep up to WIL
        held stamina across active holds when HP loss breaks holds)."""
        return "threshold"

    def skill_point_attr_curve(self) -> str:
        """'none' (pre-0.14.0) or 'doubling_1_2_4_8' (0.14.0: SP attr costs 1, 2, 4, 8)."""
        return "none"

    def skill_point_budget(self, level: int) -> int:
        """Starting 25 SP plus +1 SP at levels whose last digit is 3, 5, or 8."""
        gained = sum(1 for lv in range(1, level + 1) if str(lv % 10) in "358")
        return 25 + gained

    def sp_attribute_cost(self, ranks: int) -> int:
        """Total SP cost for `ranks` (0..4) of a skill-check attribute bonus."""
        if ranks <= 0:
            return 0
        if self.skill_point_attr_curve() == "doubling_1_2_4_8":
            return (0, 1, 3, 7, 15)[min(ranks, 4)]
        return 0

    def expertise_budget(self, level: int) -> int:
        raise NotImplementedError

    def ability_budget(self, level: int, intelligence: int = 0) -> int:
        raise NotImplementedError

    def expertise_digits_spec(self) -> str:
        """Last-digit string of levels granting +1 Expertise Point."""
        return "1469"

    def ability_digits_spec(self) -> str:
        """Last-digit string of levels granting +1 Ability Point."""
        return "027"

    def core_cost(self, owned: int, intelligence: int = 0) -> int:
        """The AP price of a core ability when `owned` core abilities are already owned."""
        raise NotImplementedError

    def total_keystone_cost(
        self, cores: int, non_core_keystones: int, intelligence: int = 0
    ) -> int:
        """Total AP price of all Keystone abilities (Class Cores + non-core Keystones)."""
        return sum(self.core_cost(i, intelligence) for i in range(cores)) + non_core_keystones

    def recovers_while_incapacitated(self) -> bool:
        raise NotImplementedError


@register("resources", "v0_9")
@dataclass(frozen=True)
class V09Resources(ResourceRule):
    """Formulas as written; budgets per the Assumptions register (pending designer)."""

    hp_base: int = 6
    stamina_base: int = 6
    stamina_level_div: int = 5
    floor_hp_term: bool = True  # max stamina at negative HP
    recovery_base: int = 4
    recovery_level_div: int = 10
    recover_while_incapacitated: bool = False
    strain_base: int = 6
    strain_level_div: int = 5
    start_stamina: str = "max"
    start_strain: int = 0
    attribute_max: int = 6
    expertise_base: int = 4
    expertise_digits: str = "1469"
    ability_digits: str = "027"
    hp_strength: str = "every_point"
    hp_per_even: int = 2
    core_discount: str = "none"
    bonus_ap: str = "none"
    strain_enabled: bool = True  # shelved in packet 0.12.0 (Ledger H-10)
    cores_mode: str = "strain"  # "in_fight" in packet 0.12.0
    poised_guard_mode: str = "unarmored_only"  # "armor_tax" in packet 0.12.4
    second_wind_turn_start: bool = False  # Packet 0.13.3: usable at turn start before acting
    opportunist_base: int = 1  # Packet 0.13.4: 2 + Cunning budget cap
    opportunist_melee_slip: bool = False  # Packet 0.13.4: built-in dash-distance melee slip
    abilities_version: str = "v0_13_3"  # Packet 0.13.4+ updates tree ability catalog
    steady_aim_turn_only: bool = False  # Packet 0.13.5: Steady Aim on your turn only
    # Packet 0.14.0: spells, reworked Unshaken, and SP attribute curve (defaults preserve 0.13.5).
    spells_enabled: bool = False
    spell_catalog: str = "all"
    unshaken_mode: str = "threshold"
    sp_attr_curve: str = "none"
    multi_sustain_step: int = 0  # Packet 0.14.0: +2 held stamina per extra sustained spell

    def hp_max(self, strength: int) -> int:
        """v0.9: 6 + Strength. 0.9.1: 6 + 2 per even; 0.9.2: 8 + 2 per even; 0.12.2: 10 + 2."""
        if self.hp_strength == "per_even":
            return self.hp_base + self.hp_per_even * even_count(strength)
        return self.hp_base + strength

    def max_stamina(self, hp: int, level: int) -> int:
        hp_term = max(hp, 0) if self.floor_hp_term else hp
        return max(
            0,
            self.stamina_base + hp_term + round_half_up(Fraction(level, self.stamina_level_div)),
        )

    def floors_hp_term(self) -> bool:
        return self.floor_hp_term

    def recovery(self, level: int) -> int:
        return self.recovery_base + round_half_up(Fraction(level, self.recovery_level_div))

    def strain_max(self, level: int) -> int:
        if not self.strain_enabled:
            return 0
        return self.strain_base + round_half_up(Fraction(level, self.strain_level_div))

    def uses_strain(self) -> bool:
        return self.strain_enabled

    def core_abilities_mode(self) -> str:
        return self.cores_mode

    def poised_guard_block_cost(self, armor: int, has_shield: bool) -> int | None:
        """Packet 0.12.4: 1 + armor tier + 2 for a shield (stacking) under 'armor_tax'."""
        if self.poised_guard_mode == "armor_tax":
            return 1 + max(0, armor) + (2 if has_shield else 0)
        return None if (armor > 0 or has_shield) else 1

    def second_wind_at_turn_start(self) -> bool:
        return self.second_wind_turn_start

    def opportunist_cap_base(self) -> int:
        return self.opportunist_base

    def opportunist_has_melee_slip(self) -> bool:
        return self.opportunist_melee_slip

    def ability_catalog_version(self) -> str:
        return self.abilities_version

    def steady_aim_on_turn_only(self) -> bool:
        return self.steady_aim_turn_only

    def allows_spells(self) -> bool:
        return self.spells_enabled

    def spell_catalog_version(self) -> str:
        return self.spell_catalog

    def sustain_escalation_step(self) -> int:
        return self.multi_sustain_step

    def unshaken_behavior(self) -> str:
        return self.unshaken_mode

    def skill_point_attr_curve(self) -> str:
        return self.sp_attr_curve

    def expertise_digits_spec(self) -> str:
        return self.expertise_digits

    def ability_digits_spec(self) -> str:
        return self.ability_digits

    def expertise_budget(self, level: int) -> int:
        """4 + levels 0..L whose last digit grants Expertise (L1 gives 5 for both 1469 & 0269)."""
        gained = sum(1 for lv in range(0, level + 1) if str(lv % 10) in self.expertise_digits)
        return self.expertise_base + gained

    def recovers_while_incapacitated(self) -> bool:
        return self.recover_while_incapacitated

    def ability_budget(self, level: int, intelligence: int = 0) -> int:
        """Levels 0..L whose last digit grants an Ability Point (L1 gives 1, from level 0).
        With bonus_ap == 'even_intelligence', +1 at 10/40/70 (INT 2+), 20/50/80 (4+), 30/60/90 (6).
        With bonus_ap == 'even_intelligence_v0_14', +1 at 0/30/60/90 (INT 2+), 10/40/70 (4+),
        and 20/50/80 (6), counted retroactively from current Intelligence."""
        base = sum(1 for lv in range(0, level + 1) if str(lv % 10) in self.ability_digits)
        if self.bonus_ap == "none":
            return base
        evens = even_count(intelligence)
        if self.bonus_ap == "even_intelligence_v0_14":
            bonus = 0
            if evens >= 1:
                bonus += sum(1 for lv in (0, 30, 60, 90) if lv <= level)
            if evens >= 2:
                bonus += sum(1 for lv in (10, 40, 70) if lv <= level)
            if evens >= 3:
                bonus += sum(1 for lv in (20, 50, 80) if lv <= level)
            return base + bonus
        tens = range(1, evens + 1)  # INT 2 -> 1, 4 -> 2, 6 -> 3
        bonus = sum(1 for t in tens for lv in (10 * t, 10 * t + 30, 10 * t + 60) if lv <= level)
        return base + bonus

    def core_cost(self, owned: int, intelligence: int = 0) -> int:
        """1, +1 per core already owned; with core_discount == 'odd_intelligence', one owned core
        per odd Intelligence value isn't counted (legacy 0.9.1–0.12.2)."""
        discount = odd_count(intelligence) if self.core_discount == "odd_intelligence" else 0
        return 1 + max(0, owned - discount)

    def total_keystone_cost(
        self, cores: int, non_core_keystones: int, intelligence: int = 0
    ) -> int:
        """Total AP cost of all Keystone abilities (Class Cores + non-core Keystones).
        Packet 0.14.0 ('odd_int_non_core_keystones'): first odd(INT) non-core Keystones cost 1 AP
        each and do not escalate other Keystones; Class Cores never qualify for this exemption."""
        if self.core_discount == "odd_int_non_core_keystones":
            exempt = min(non_core_keystones, odd_count(intelligence))
            escalating = cores + (non_core_keystones - exempt)
            return exempt + escalating * (escalating + 1) // 2
        if self.core_discount == "odd_intelligence":
            return sum(self.core_cost(i, intelligence) for i in range(cores)) + non_core_keystones
        escalating = cores + non_core_keystones
        return escalating * (escalating + 1) // 2
