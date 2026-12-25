"""derive(build, ruleset) -> CombatProfile. Armor penalties first, then every formula."""

from __future__ import annotations

from dataclasses import dataclass, replace

from stamina_engine.core.dice import Dice
from stamina_engine.core.errors import ConfigError
from stamina_engine.core.mathx import odd_count
from stamina_engine.model.build import Attributes, Build, Loadout, core_proficiencies, validate
from stamina_engine.model.equipment import DamageExpr, EquipmentTable, Weapon, load_table
from stamina_engine.rules.ruleset import RuleSet
from stamina_engine.spells.catalog import COMBAT_SPELLS, CombatSpellDef

cites = (
    "Packet: Armor",
    "Packet: Shields",
    "Packet: Defenses",
    "Packet: Mental Defense",
    "Packet: Will",
    "Packet: Magic",
    "Packet: Spells",
    "Packet: Stamina",
    "Packet: Weapon Table",
    "Packet: Weapon Properties",
    "Packet: Range Bands",
    "Packet: Abilities",
    "Ledger EQ-1",
    "Ledger EQ-2",
    "Ledger EQ-5",
    "Ledger DF-1",
    "Ledger H-11",
    "Ledger H-12",
)


@dataclass(frozen=True)
class Damage:
    """A weapon's damage resolved against the wielder's attributes."""

    dice: tuple[Dice, ...]
    flat: int
    chosen: tuple[str, ...]  # the attribute taken for each term, in order
    step_floor: int = 0
    # The part of flat that counts toward a shot's damage roll for the aim limit (Packet:
    # Aim): Strength terms and constants. Other attributes (the shortbow's Finesse) count
    # like aim.
    limit_flat: int = 0

    @property
    def mean_x2(self) -> int:
        """Twice the mean per step, ignoring the floor (exact when the floor never binds)."""
        return sum(d.mean_x2 for d in self.dice) + 2 * self.flat

    def __str__(self) -> str:
        if not self.dice:
            return str(self.flat)
        text = " + ".join(str(d) for d in self.dice)
        return f"{text} + {self.flat}" if self.flat >= 0 else f"{text} - {-self.flat}"


@dataclass(frozen=True)
class WeaponProfile:
    name: str
    grip: str
    base: int
    reach: int
    ranged: bool
    quick_draw: bool
    proficient: bool
    damage: Damage
    crit_widen: int
    ranges: tuple[int, ...] = ()  # short, medium, long (squares), for ranged weapons
    light: bool = False  # tagged light in the table (Review F8 option 2's surcharge discount)
    band_width: int = 0  # the wielder's band width (linear bands); 0 or less can't shoot
    piercing: int = 0  # armor the weapon ignores (Piercing N)
    precise: bool = False  # Precise: the aim limit is at least the wielder's Finesse
    thrown: WeaponProfile | None = None  # Packet 0.13.3: thrown ranged attack profile
    is_thrown: bool = False  # True on the derived thrown ranged WeaponProfile itself


@dataclass(frozen=True)
class SpellProfile:
    """A known combat spell resolved against the caster's attributes and ruleset."""

    id: str
    name: str
    school: str
    stat_name: str  # "INT" (Wizard) or "WIL" (Cleric)
    stat_value: int
    band_width: int = 0  # odd-FIN widened range band width for band spells
    crit_widen: int = 0  # odd-FIN for damage spells; odd-CUN for mental spells (mental_can_crit)


def aimed_spell_weapon_profile(
    sp: CombatSpellDef, sprof: SpellProfile, bless: int = 0
) -> WeaponProfile:
    """Resolve a spell that uses standard Aim into a ranged WeaponProfile (Packet: Aim)."""
    tot_flat = sp.flat + (sprof.stat_value if sp.adds_stat else 0) + bless
    chosen = (sprof.stat_name,) if sp.adds_stat else ()
    damage = Damage(dice=sp.dice, flat=tot_flat, chosen=chosen, limit_flat=tot_flat)
    return WeaponProfile(
        name=sp.name,
        grip="one" if sp.hands == 1 else "two",
        base=sp.base_per_action,
        reach=1,
        ranged=True,
        quick_draw=False,
        proficient=True,
        damage=damage,
        crit_widen=sprof.crit_widen,
        band_width=sprof.band_width,
        piercing=sp.piercing,
        precise=False,
    )


@dataclass(frozen=True)
class LoadoutProfile:
    name: str
    attributes: Attributes  # after armor penalties
    armor_name: str
    armor: int
    shield: str | None
    weapon: WeaponProfile | None
    off_hand_weapon: WeaponProfile | None
    melee_defense: int
    ranged_defense: int
    dodge_defense: int
    movement: int
    squares_per_purchase: int  # off-turn
    initiative_bonus: int
    oa_cap: int | None  # with the main weapon (F9 option 1 ties it to the weapon); None: no cap
    extra_squares_per_purchase: int = 0  # extra on-turn movement
    armor_action_extra: int = 0  # +1 stamina per action per STR below armor req (Packet 0.12.1)
    armor_dash_extra: int = 0  # extra stamina per dash from armor (0.12.2: med +1, heavy +2)
    unarmed: WeaponProfile | None = None  # free-hand unarmed strike (Packet 0.12.4)
    unarmed_oa_free: bool = False  # Martial Artist / Brawler: unarmed OAs don't require hold
    unarmed_oa_cap: int | None = None  # Martial Artist: 1 + FIN unarmed OA cap (when capped)
    shield_melee_bonus: int = 0  # Active shield MD bonus (0 if no shield or STR too low)
    shield_ranged_bonus: int = 0  # Active shield RD bonus (0 if no shield or STR too low)
    duelist_active: bool = False  # Duelist (Fighter/Rogue T1): 1H light/med melee, empty off-hand
    has_free_hand: bool = False  # At least one hand free (unarmed strikes, Sand in the Eyes)
    # Packet 0.14.0 derived stats (defaults preserve pre-0.14.0 behavior):
    mental_defense: int = 0
    mental_armor: int = 0
    hold_resilience: int = 0
    spell_armor_tax: int = 0  # +1/+2/+3 per spell action minus Armored/Frontline Casting
    casting_free_hands: int = 0  # 0..2 free hands for spells (includes War Caster)


@dataclass(frozen=True)
class CombatProfile:
    build: str
    level: int
    hp_max: int
    stamina_max: int  # at full HP
    recovery: int
    strain_max: int
    start_stamina: int
    start_strain: int
    loadouts: tuple[LoadoutProfile, ...]
    ruleset_digest: str
    abilities: tuple[str, ...] = ()  # each core's ability ("fighter_core"...) and candidates
    thrown_variants: tuple[tuple[tuple[str, bool, bool], LoadoutProfile], ...] = ()
    spells: tuple[SpellProfile, ...] = ()  # Packet 0.14.0: resolved known combat spells
    utility_spells: tuple[str, ...] = ()  # Packet 0.14.0: non-combat SP utility spells
    sp_attributes: Attributes = Attributes()  # Packet 0.14.0: SP attribute ranks (0..4)

    @property
    def main(self) -> LoadoutProfile:
        return self.loadouts[0]

    def loadout(self, name: str) -> LoadoutProfile:
        for lo in self.loadouts:
            if lo.name == name:
                return lo
        raise KeyError(name)

    def spell(self, spell_id: str) -> SpellProfile | None:
        for sp in self.spells:
            if sp.id == spell_id:
                return sp
        return None

    def loadout_state(
        self, name: str, main_thrown: bool = False, off_thrown: bool = False
    ) -> LoadoutProfile:
        """Current LoadoutProfile, accounting for any hand emptied by throwing a weapon."""
        if not main_thrown and not off_thrown:
            return self.loadout(name)
        key = (name, main_thrown, off_thrown)
        for k, profile in self.thrown_variants:
            if k == key:
                return profile
        raise KeyError(key)


def resolve_damage(
    expr: DamageExpr, attributes: Attributes, step_floor: int, str_cap: str = "none"
) -> Damage:
    """Add the attribute terms; for "X or Y" take the higher, the first listed on a tie.
    With str_cap = "die" (Review F8 option 3) a Strength term adds at most the weapon's
    largest die size."""
    flat = expr.flat
    limit_flat = expr.flat
    chosen: list[str] = []
    cap = max((d.size for d in expr.dice), default=0)
    for term in expr.terms:
        best = max(term.choices, key=attributes.get)  # max() keeps the first on ties
        chosen.append(best)
        value = term.multiplier * attributes.get(best)
        if str_cap == "die" and best == "STR":
            value = min(value, cap)
        flat += value
        if best == "STR":
            limit_flat += value
    return Damage(expr.dice, flat, tuple(chosen), step_floor, limit_flat)


def penalized(attributes: Attributes, strength_requirement: int, per_point: int) -> Attributes:
    """Armor's Strength penalties lower Agility and Finesse themselves (Packet: Armor)."""
    deficit = max(0, strength_requirement - attributes.STR) * per_point
    if not deficit:
        return attributes
    return Attributes(
        STR=attributes.STR,
        AGI=attributes.AGI - deficit,
        FIN=attributes.FIN - deficit,
        INT=attributes.INT,
        WIL=attributes.WIL,
        CUN=attributes.CUN,
    )


def _weapon_profile(
    weapon: Weapon,
    grip: str,
    attrs: Attributes,
    proficient: frozenset[str],
    rules: RuleSet,
    table: EquipmentTable,
    abilities: tuple[str, ...] = (),
) -> WeaponProfile:
    r = rules.ranged
    if weapon.ranged and r.uses_band_width() and weapon.band_width <= 0:
        raise ConfigError(
            f"{weapon.name} has no band width, which {rules.name}'s range bands need; "
            "use an equipment table with 0.10.0's bows (v0_10)"
        )
    if weapon.ranged and not r.uses_band_width() and not weapon.ranges:
        raise ConfigError(
            f"{weapon.name} has no short / medium / long ranges, which {rules.name}'s range "
            "bands need; use an equipment table with v0.9's bows (v0_9)"
        )
    thrown_profile: WeaponProfile | None = None
    if weapon.thrown is not None and r.allows_thrown() and r.uses_band_width():
        ts = weapon.thrown
        qt_bonus = 1 if "quick_throw" in abilities else 0
        thrown_profile = WeaponProfile(
            name=weapon.name,
            grip="one",
            base=ts.base,
            reach=0,
            ranged=True,
            quick_draw=weapon.quick_draw,
            proficient=weapon.name in proficient,
            damage=resolve_damage(ts.damage, attrs, table.step_floor, table.str_cap),
            crit_widen=rules.crit.widen(attrs.FIN),
            ranges=(),
            light="light" in weapon.properties,
            band_width=r.band_width(ts.band_width + qt_bonus, attrs.FIN, attrs.STR, ts.strength),
            piercing=ts.piercing,
            precise=ts.precise,
            is_thrown=True,
        )
    return WeaponProfile(
        name=weapon.name,
        grip=grip,
        base=weapon.base,
        reach=weapon.reach_for(grip),
        ranged=weapon.ranged,
        quick_draw=weapon.quick_draw,
        proficient=weapon.name in proficient,
        damage=resolve_damage(weapon.damage(grip), attrs, table.step_floor, table.str_cap),
        crit_widen=rules.crit.widen(attrs.FIN),
        ranges=weapon.ranges,
        light="light" in weapon.properties,
        band_width=(
            r.band_width(weapon.band_width, attrs.FIN, attrs.STR, weapon.strength)
            if weapon.ranged
            else 0
        ),
        piercing=weapon.piercing,
        precise=weapon.precise,
        thrown=thrown_profile,
    )


def _loadout_profile(
    name: str,
    lo: Loadout,
    build: Build,
    proficient: frozenset[str],
    rules: RuleSet,
    table: EquipmentTable,
) -> LoadoutProfile:
    armor = table.armor_named(lo.armor)
    if rules.defenses.uses_armor_action_tax():
        attrs = build.attributes
        armor_action_extra = max(0, armor.strength_requirement - build.attributes.STR)
    else:
        attrs = penalized(build.attributes, armor.strength_requirement, armor.penalty_per_point)
        armor_action_extra = 0
    armor_dash_extra = rules.defenses.dash_cost_extra(armor.name)
    held = table.shield(lo.off_hand) if lo.off_hand and table.is_shield(lo.off_hand) else None
    if held is not None and held.strength_requirement:
        # A heavy shield's Strength requirement penalizes separately from armor's.
        attrs = penalized(attrs, held.strength_requirement, held.penalty_per_point)
    abilities = build.abilities
    main = (
        _weapon_profile(
            table.weapon(lo.weapon), lo.grip, attrs, proficient, rules, table, abilities
        )
        if lo.weapon is not None
        else None
    )
    if (
        main is not None
        and not main.ranged
        and main.base == 3
        and "great_weapon_training" in abilities
    ):
        main = replace(main, reach=main.reach + 1)
    shield = table.shield(lo.off_hand) if lo.off_hand and table.is_shield(lo.off_hand) else None
    off = (
        _weapon_profile(
            table.weapon(lo.off_hand), "one", attrs, proficient, rules, table, abilities
        )
        if lo.off_hand is not None and shield is None
        else None
    )
    req_prof = rules.defenses.requires_proficiency()
    both_hands_free = lo.weapon is None and lo.off_hand is None
    has_ma = "martial_artist" in abilities
    has_brawler = "brawler" in abilities
    unarmed_trained = both_hands_free and (has_ma or has_brawler)
    proficient_melee = (
        main is not None and (not req_prof or main.proficient) and not main.ranged
    ) or unarmed_trained
    second = off is not None and (not req_prof or off.proficient) and not off.ranged
    shield_md = shield.melee if (shield and shield.melee_strength <= attrs.STR) else 0
    shield_rd = shield.ranged if (shield and shield.ranged_strength <= attrs.STR) else 0
    has_free_hand = not (main is not None and main.grip == "two") and not (
        main is not None and (shield is not None or off is not None)
    )
    unarmed_damage: Damage | None = None
    if unarmed_trained:
        choices: list[Damage] = []
        if has_brawler:
            choices.append(
                resolve_damage(
                    DamageExpr.parse("1d6 + 1 + STR"), attrs, table.step_floor, table.str_cap
                )
            )
        if has_ma:
            ma_expr = (
                "1d4 + 1 + max(STR, FIN)"
                if rules.defenses.martial_artist_variant() == "v0_14_0"
                else "1d4 + 1 + max(STR, AGI, FIN)"
            )
            choices.append(
                resolve_damage(
                    DamageExpr.parse(ma_expr),
                    attrs,
                    table.step_floor,
                    table.str_cap,
                )
            )
        unarmed_damage = max(choices, key=lambda dm: dm.mean_x2)
    elif rules.defenses.has_free_hand_unarmed() and has_free_hand:
        unarmed_damage = Damage(
            dice=(),
            flat=1 + attrs.STR,
            chosen=("STR",),
            step_floor=table.step_floor,
            limit_flat=1 + attrs.STR,
        )
    unarmed = (
        WeaponProfile(
            name="unarmed",
            grip="one",
            base=1,
            reach=1,
            ranged=False,
            quick_draw=False,
            proficient=unarmed_trained,
            damage=unarmed_damage,
            crit_widen=rules.crit.widen(attrs.FIN),
            light=True,
        )
        if unarmed_damage is not None
        else None
    )
    oa_base = main.base if main is not None else (unarmed.base if unarmed is not None else 0)
    base_oa_cap = rules.opportunity.cap(attrs.FIN, oa_base)
    unarmed_oa_cap = (
        1 + attrs.FIN
        if (
            both_hands_free
            and has_ma
            and base_oa_cap is not None
            and rules.defenses.martial_artist_variant() != "v0_14_0"
        )
        else None
    )
    oa_cap = unarmed_oa_cap if (main is None and unarmed_oa_cap is not None) else base_oa_cap
    d, mv = rules.defenses, rules.movement
    duelist_active = (
        "duelist" in abilities
        and main is not None
        and not main.ranged
        and main.base in (1, 2)
        and main.grip == "one"
        and off is None
        and shield is None
    )
    swift_bonus = 1 if "swift_step" in abilities else 0
    # Free hands for spellcasting (Packet 0.14.0: Magic + War Caster FIN 2/3).
    if both_hands_free:
        phys_free = 2
    elif not has_free_hand:
        phys_free = 0
    else:
        phys_free = 1
    war_caster_bonus = 0
    if "war_caster" in abilities:
        if main is not None and not main.ranged:
            war_caster_bonus = (2 if attrs.FIN >= 3 else 1) if main.grip == "two" else 1
        elif off is not None and not off.ranged:
            war_caster_bonus = 1
    casting_free_hands = min(2, phys_free + war_caster_bonus)
    mental_armor = sum(
        1 for aid in ("iron_mind", "clear_mind", "guarded_mind") if aid in abilities
    )
    spell_tax_reduction = int("armored_casting" in abilities) + int(
        "frontline_casting" in abilities
    )
    spell_armor_tax = max(0, d.armor_spell_tax_amount(armor.name) - spell_tax_reduction)
    return LoadoutProfile(
        name=name,
        attributes=attrs,
        armor_name=armor.name,
        armor=armor.value,
        shield=shield.name if shield else None,
        weapon=main,
        off_hand_weapon=off,
        melee_defense=d.melee(
            attrs.AGI,
            attrs.FIN,
            armor.agility_step,
            proficient_melee,
            second,
            shield_md,
            proficient_melee and main is not None and main.grip == "two",
            armor_name=armor.name,
            strength=attrs.STR,
        ),
        ranged_defense=d.ranged(
            attrs.AGI, shield_rd, armor.agility_step, armor_name=armor.name, strength=attrs.STR
        ),
        dodge_defense=d.dodge(
            attrs.AGI, armor.agility_step, armor_name=armor.name, strength=attrs.STR
        ),
        movement=(
            mv.free_movement(attrs.AGI)
            + (1 if "long_stride" in abilities else 0)
            + (1 if duelist_active else 0)
        ),
        squares_per_purchase=mv.squares_per_purchase(attrs.AGI) + swift_bonus,
        initiative_bonus=rules.turn_order.initiative_bonus(attrs.AGI, attrs.CUN),
        oa_cap=oa_cap,
        extra_squares_per_purchase=(
            mv.extra_squares_per_purchase(attrs.AGI) + swift_bonus
            if mv.extra_is_action()
            else mv.extra_squares_per_purchase(attrs.AGI)
        ),
        armor_action_extra=armor_action_extra,
        armor_dash_extra=armor_dash_extra,
        unarmed=unarmed,
        unarmed_oa_free=unarmed_trained,
        unarmed_oa_cap=unarmed_oa_cap,
        shield_melee_bonus=shield_md,
        shield_ranged_bonus=shield_rd,
        duelist_active=duelist_active,
        has_free_hand=has_free_hand,
        mental_defense=d.mental(attrs.WIL),
        mental_armor=mental_armor,
        hold_resilience=rules.opportunity.hold_resilience(attrs.WIL),
        spell_armor_tax=spell_armor_tax,
        casting_free_hands=casting_free_hands,
    )


def equipment_for(rules: RuleSet) -> str:
    """The packet's equipment table for a RuleSet:
    - v0_9 whenever v0.9's three-range bows are used (v0.9–v0.9.3, minus_d6 variants);
    - v0_13_3 from packet 0.13.3 on (v0_12_2 plus Thrown Dagger, Javelin, Rapier; Greataxe
      temporarily removed);
    - v0_12_2 for packets 0.12.2–0.13.2 (v0_12_1 plus melee flat damage bonuses equal to weapon
      base cost: +1 light, +2 medium, +3 heavy; bows unchanged);
    - v0_12_1 for packet 0.12.1 (v0_12 plus tiered shield Strength requirements);
    - v0_12 from packet 0.11.1 through 0.12.0 (0.10.0's bows and shield, plus spear reach
      only in two hands);
    - v0_10 under linear range bands through 0.10.1 (and exp-0.11.*).
    What a scenario or table uses when it names none."""
    if not rules.ranged.uses_band_width():
        return "v0_9"
    if not rules.opportunity.skips_unable_avoid():
        return "v0_10"
    if rules.ranged.uses_modern_draw():
        if rules.defenses.melee_base_bonus() >= 2:
            if rules.ranged.allows_thrown():
                return "v0_13_3"
            return "v0_12_2"
        return "v0_12_1"
    return "v0_12"


def _thrown_variants(
    build: Build,
    proficient: frozenset[str],
    rules: RuleSet,
    table: EquipmentTable,
) -> tuple[tuple[tuple[str, bool, bool], LoadoutProfile], ...]:
    """Pre-derive hand-emptied LoadoutProfiles for loadouts holding Thrown weapons."""
    if not rules.ranged.allows_thrown():
        return ()
    variants: list[tuple[tuple[str, bool, bool], LoadoutProfile]] = []
    for name, lo in build.loadouts:
        main_w = table.weapon(lo.weapon) if lo.weapon is not None else None
        is_sh = bool(lo.off_hand and table.is_shield(lo.off_hand))
        off_w = table.weapon(lo.off_hand) if (lo.off_hand is not None and not is_sh) else None
        main_t = main_w is not None and main_w.is_thrown
        off_t = off_w is not None and off_w.is_thrown
        if main_t:
            if off_w is not None:
                rem = Loadout(armor=lo.armor, weapon=lo.off_hand, grip="one", off_hand=None)
                vname = f"{name} (1H)"
            else:
                rem = Loadout(armor=lo.armor, weapon=None, grip="one", off_hand=lo.off_hand)
                vname = f"{name} (empty)"
            variants.append(
                ((name, True, False), _loadout_profile(vname, rem, build, proficient, rules, table))
            )
        if off_t:
            rem = Loadout(armor=lo.armor, weapon=lo.weapon, grip=lo.grip, off_hand=None)
            vname = f"{name} (1H)" if lo.weapon is not None else f"{name} (empty)"
            variants.append(
                ((name, False, True), _loadout_profile(vname, rem, build, proficient, rules, table))
            )
        if main_t and off_t:
            rem = Loadout(armor=lo.armor, weapon=None, grip="one", off_hand=None)
            variants.append(
                (
                    (name, True, True),
                    _loadout_profile(f"{name} (empty)", rem, build, proficient, rules, table),
                )
            )
    return tuple(variants)


def _spell_profiles(build: Build, rules: RuleSet) -> tuple[SpellProfile, ...]:
    """Derive resolved SpellProfiles for the build's known combat spells (Packet 0.14.0+)."""
    if not build.spells:
        return ()
    attrs = build.attributes
    owned = set(build.abilities)
    out: list[SpellProfile] = []
    for sid in build.spells:
        sp = COMBAT_SPELLS[sid]
        granting_trees = [tree for tree, cat, _ in sp.categories if cat in owned]
        if not granting_trees:
            granting_trees = list(sp.trees)
        candidates = [
            ("INT", attrs.INT) if t == "wizard" else ("WIL", attrs.WIL) for t in granting_trees
        ]
        stat_name, stat_value = max(candidates, key=lambda pair: pair[1])
        bw = (sp.range_value + odd_count(attrs.FIN)) if sp.range_kind == "band" else 0
        if sp.dice:
            if sp.defense == "mental":
                cw = (
                    rules.crit.mental_widen(attrs.CUN)
                    if rules.crit.allows_mental_crits()
                    else 0
                )
            else:
                cw = rules.crit.widen(attrs.FIN)
        else:
            cw = 0
        out.append(
            SpellProfile(
                id=sp.id,
                name=sp.name,
                school=sp.school,
                stat_name=stat_name,
                stat_value=stat_value,
                band_width=bw,
                crit_widen=cw,
            )
        )
    return tuple(out)


def derive(build: Build, rules: RuleSet, table: EquipmentTable | None = None) -> CombatProfile:
    table = table or load_table(equipment_for(rules))
    validate(build, rules, table)
    res = rules.resources
    proficient = build.proficiencies | core_proficiencies(build.cores)
    hp = res.hp_max(build.attributes.STR)
    stamina_max = res.max_stamina(hp, build.level)
    return CombatProfile(
        build=build.name,
        level=build.level,
        hp_max=hp,
        stamina_max=stamina_max,
        recovery=res.recovery(build.level),
        strain_max=res.strain_max(build.level),
        start_stamina=stamina_max,
        start_strain=0,
        loadouts=tuple(
            _loadout_profile(n, lo, build, proficient, rules, table) for n, lo in build.loadouts
        ),
        ruleset_digest=rules.digest(),
        abilities=tuple(f"{core}_core" for core in build.cores) + build.abilities,
        thrown_variants=_thrown_variants(build, proficient, rules, table),
        spells=_spell_profiles(build, rules),
        utility_spells=build.utility_spells,
        sp_attributes=build.sp_attributes,
    )
