"""Authoritative spell catalog for Packet v0.14.0 (Packet: Magic, Spells).

Pure frozen data definitions for all 25 combat spells and 11 utility spells across Wizard
(Evocation, Abjuration) and Cleric (Benediction, Judgment). Every numeric value comes directly
from `rules/10 Abilities/Spells.md` and `rules/09 Characters/Magic.md`.
"""

from __future__ import annotations

from dataclasses import dataclass

from stamina_engine.core.dice import Dice

cites = (
    "Packet: Magic",
    "Packet: Spells",
    "Packet: Abilities",
    "Packet: Core Abilities",
    "Packet: Mental Defense",
    "Packet: Attack Procedure",
    "Packet: Ranged Attacks",
    "Packet: Aim",
    "Packet: Range Bands",
    "Packet: Cover",
    "Packet: Critical Hits",
    "Packet: Opportunity Attacks",
)


@dataclass(frozen=True)
class CombatSpellDef:
    """Static definition of a combat spell from Packet: Spells."""

    id: str
    name: str
    school: str  # "evocation", "conjuration", "abjuration", "enchantment", etc.
    # Mapping of (class_tree, category_ability_id, tier) granting this spell.
    # Shared spells (Warding Shell) list both granting trees/categories.
    categories: tuple[tuple[str, str, int], ...]
    hands: int  # 1 or 2 free hands required
    actions: int  # fixed actions, or 0 for 1+ step spells (Fire Bolt, Acid Bolt)
    base_per_action: int  # base stamina per action/step (before escalation & armor tax)
    sustain: int = 0  # held stamina required while active (0 = instant)
    sustain_extra_per_target: int = 0  # +1 held per extra target (Bless)
    timing: str = "turn"  # "turn" | "reaction_step4" | "reaction_spell"
    # Targeting / range model:
    # "self" | "self_or_adj" | "melee" | "range" | "band" | "cone" | "burst" | "line" | "aura"
    range_kind: str = "band"
    range_value: int = 3  # band width, max range squares, cone/line length, burst/aura radius
    # None | "3x3" | "cone3" | "burst1" | "line6" | "wall3" | "pillar1" | "aura2"
    aoe_kind: str | None = None
    defense: str = "none"  # "none" | "melee" | "ranged" | "mental"
    dice: tuple[Dice, ...] = ()  # damage or mental roll dice (per step if variable_steps)
    flat: int = 0  # flat bonus before +STAT (per step if variable_steps)
    adds_stat: bool = False  # adds casting STAT once to roll total
    variable_steps: bool = False  # 1+ steps (Acid Bolt)
    uses_aim: bool = False  # Standard Aim rules (Fire Bolt): 1 free 1d6, base-1 aim steps, limit
    split_rays: int = 0  # Scorching Ray: 3 rays (1d6+1 each) or concentrated (3d6+2+STAT)
    piercing: int = 0
    ignores_cover: bool = False
    provokes_oa: bool = True  # ranged and 2H spells provoke; 1H melee/reaction spells don't
    hits_allies: bool = False
    push_on_hp_loss: int = 0  # forced movement squares pushed on >=1 HP loss
    teleport_range: int = 0  # Flicker (2), Misty Step (4)
    free_escalation_once_turn: bool = False  # Misty Step: +0 escalation once on your turn
    range_wil_rider: bool = False  # Bind Person: Range 4 + odd Will
    range_wil_full: bool = False  # Projected Shield: Range 2 + Will
    barrier_hp: int = 24  # Force Wall (24), Stone Pillar (12)
    barrier_armor: int = 3  # Force Wall (3), Stone Pillar (2)
    summary: str = ""
    mental_thresholds: tuple[tuple[int, str], ...] = ()

    @property
    def trees(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(t for t, _, _ in self.categories))

    @property
    def category_ids(self) -> tuple[str, ...]:
        return tuple(c for _, c, _ in self.categories)

    @property
    def min_tier(self) -> int:
        return min(tier for _, _, tier in self.categories)


@dataclass(frozen=True)
class UtilitySpellDef:
    """Non-combat SP spell (1 SP each; Core-only if `schools` is empty, else any T1 category
    in `schools`)."""

    id: str
    name: str
    school: str
    tree: str  # "wizard" or "cleric"
    hands: int
    sustain: int = 0
    schools: tuple[str, ...] = ()  # empty = Core-only; non-empty = OR-gated matching schools
    summary: str = ""


_COMBAT_SPELLS: tuple[CombatSpellDef, ...] = (
    # --- Wizard: Evocation ---
    CombatSpellDef(
        id="fire_bolt",
        name="Fire Bolt",
        school="evocation",
        categories=(("wizard", "basic_blasts", 1),),
        hands=1,
        actions=2,
        base_per_action=1,
        range_kind="band",
        range_value=2,
        defense="ranged",
        dice=(Dice(1, 8),),
        flat=0,
        adds_stat=True,
        variable_steps=False,
        uses_aim=True,
        provokes_oa=True,
        summary="2 actions (1 base/act; 3 at esc 0) + Aim, 1H, Ranged band 2: 1d8 + STAT fire.",
    ),
    CombatSpellDef(
        id="acid_bolt",
        name="Acid Bolt",
        school="evocation",
        categories=(("wizard", "basic_blasts", 1),),
        hands=1,
        actions=0,
        base_per_action=2,
        range_kind="band",
        range_value=3,
        defense="ranged",
        dice=(Dice(1, 4),),
        flat=1,
        adds_stat=True,
        variable_steps=True,
        piercing=1,
        provokes_oa=True,
        summary="1+ steps (2 base/step): 1d4+1 per step + STAT once, Piercing 1, Ranged band 3.",
    ),
    CombatSpellDef(
        id="burning_hands",
        name="Burning Hands",
        school="evocation",
        categories=(("wizard", "close_aoe", 1),),
        hands=2,
        actions=2,
        base_per_action=2,
        range_kind="cone",
        range_value=3,
        aoe_kind="cone3",
        defense="ranged",
        dice=(Dice(2, 6),),
        flat=0,
        adds_stat=True,
        provokes_oa=True,
        hits_allies=True,
        summary="2 actions (2 base/act; 5 at esc 0), 2H, Cone 3: 2d6 + STAT fire (hits allies).",
    ),
    CombatSpellDef(
        id="thunderwave",
        name="Thunderwave",
        school="evocation",
        categories=(("wizard", "close_aoe", 1),),
        hands=2,
        actions=2,
        base_per_action=2,
        range_kind="burst",
        range_value=1,
        aoe_kind="burst1",
        defense="ranged",
        dice=(Dice(1, 8),),
        flat=2,
        adds_stat=True,
        ignores_cover=True,
        provokes_oa=False,
        hits_allies=True,
        push_on_hp_loss=1,
        summary=(
            "2 actions (2 base/act; 5 at esc 0), 2H, Burst 1, No OA: "
            "1d8+2+STAT, push 1 on HP loss."
        ),
    ),
    CombatSpellDef(
        id="scorching_ray",
        name="Scorching Ray",
        school="evocation",
        categories=(("wizard", "focused_rays", 2),),
        hands=2,
        actions=2,
        base_per_action=3,
        range_kind="band",
        range_value=4,
        defense="ranged",
        dice=(Dice(3, 6),),
        flat=2,
        adds_stat=True,
        split_rays=3,
        provokes_oa=True,
        summary="2 actions (3 base/act; 7 at esc 0), 2H, band 4: 3d6+2+STAT or 3 split 1d6+1 rays.",
    ),
    CombatSpellDef(
        id="lightning_line",
        name="Lightning Line",
        school="evocation",
        categories=(("wizard", "focused_rays", 2),),
        hands=2,
        actions=2,
        base_per_action=3,
        range_kind="line",
        range_value=6,
        aoe_kind="line6",
        defense="ranged",
        dice=(Dice(2, 8),),
        flat=0,
        adds_stat=True,
        piercing=1,
        provokes_oa=True,
        hits_allies=True,
        summary="2 actions (3 base/act; 7 at esc 0), 2H, Line 6: 2d8 + STAT, Piercing 1.",
    ),
    CombatSpellDef(
        id="fireball",
        name="Fireball",
        school="evocation",
        categories=(("wizard", "area_blasts", 2),),
        hands=2,
        actions=3,
        base_per_action=3,
        range_kind="band",
        range_value=4,
        aoe_kind="3x3",
        defense="ranged",
        dice=(Dice(3, 6),),
        flat=2,
        adds_stat=True,
        provokes_oa=True,
        hits_allies=True,
        summary="3 actions (3 base/act; 12 at esc 0), 2H, band 4, 3x3: 3d6+2+STAT (hits allies).",
    ),
    CombatSpellDef(
        id="shatterburst",
        name="Shatterburst",
        school="evocation",
        categories=(("wizard", "area_blasts", 3),),
        hands=2,
        actions=3,
        base_per_action=3,
        range_kind="band",
        range_value=3,
        aoe_kind="3x3",
        defense="ranged",
        dice=(Dice(2, 8),),
        flat=2,
        adds_stat=True,
        piercing=2,
        provokes_oa=True,
        hits_allies=True,
        push_on_hp_loss=1,
        summary=(
            "3 actions (3 base/act; 12 at esc 0), 2H, band 3, 3x3: "
            "2d8+2+STAT, Piercing 2, push 1."
        ),
    ),
    CombatSpellDef(
        id="flashfire",
        name="Flashfire",
        school="evocation",
        categories=(("wizard", "quickened_blasts", 4),),
        hands=2,
        actions=1,
        base_per_action=16,
        range_kind="band",
        range_value=4,
        aoe_kind="3x3",
        defense="ranged",
        dice=(Dice(3, 6),),
        flat=2,
        adds_stat=True,
        provokes_oa=True,
        hits_allies=True,
        summary=(
            "1 action (16 base), 2H, band 4, 3x3: 3d6+2+STAT fire "
            "(action-compressed Fireball)."
        ),
    ),
    # --- Wizard: Conjuration ---
    CombatSpellDef(
        id="flicker",
        name="Flicker",
        school="conjuration",
        categories=(("wizard", "phase_steps", 1),),
        hands=1,
        actions=1,
        base_per_action=2,
        range_kind="self",
        range_value=2,
        defense="none",
        provokes_oa=False,
        teleport_range=2,
        summary="1 action (2 base), 1H, Self: teleport up to 2 visible empty sq (respects Holds).",
    ),
    CombatSpellDef(
        id="stone_pillar",
        name="Stone Pillar",
        school="conjuration",
        categories=(("wizard", "conjured_terrain", 1),),
        hands=1,
        actions=1,
        base_per_action=3,
        sustain=3,
        range_kind="range",
        range_value=4,
        aoe_kind="pillar1",
        defense="none",
        provokes_oa=True,
        barrier_hp=12,
        barrier_armor=2,
        summary=(
            "1 action (3 base, Sustain 3), 1H, Range 4: "
            "1-sq pillar (12 HP, Armor 2, no crits, full cover)."
        ),
    ),
    CombatSpellDef(
        id="misty_step",
        name="Misty Step",
        school="conjuration",
        categories=(("wizard", "dimensional_step", 2),),
        hands=1,
        actions=1,
        base_per_action=4,
        range_kind="self",
        range_value=4,
        defense="none",
        provokes_oa=False,
        teleport_range=4,
        free_escalation_once_turn=True,
        summary=(
            "1 action (4 base), 1H, Self: teleport up to 4 visible empty sq; "
            "+0 escalation once on your turn."
        ),
    ),
    # --- Wizard: Abjuration ---
    CombatSpellDef(
        id="arcane_shield",
        name="Arcane Shield",
        school="abjuration",
        categories=(("wizard", "reactive_wards", 1), ("wizard", "basic_wards", 1)),
        hands=1,
        actions=1,
        base_per_action=2,
        timing="reaction_step4",
        range_kind="self",
        range_value=0,
        defense="none",
        provokes_oa=False,
        summary=(
            "Step-4 reaction (1 act, 2 base), 1H, Self: +2 Melee or Ranged Def vs that attack "
            "(no stack w/ Projected Shield)."
        ),
    ),
    CombatSpellDef(
        id="mage_ward",
        name="Mage Ward",
        school="abjuration",
        categories=(("wizard", "sustained_wards", 1), ("wizard", "basic_wards", 1)),
        hands=1,
        actions=1,
        base_per_action=1,
        sustain=3,
        range_kind="self",
        range_value=0,
        defense="none",
        provokes_oa=False,
        summary="1 action (1 base, Sustain 3), 1H, Self: physical Armor is at least 1.",
    ),
    CombatSpellDef(
        id="projected_shield",
        name="Projected Shield",
        school="abjuration",
        categories=(("wizard", "aegis", 2),),
        hands=1,
        actions=2,
        base_per_action=2,
        timing="reaction_step4",
        range_kind="range",
        range_value=2,
        range_wil_full=True,
        defense="none",
        provokes_oa=False,
        summary=(
            "Step-4 reaction (2 acts, 2 base/act; 5 at esc 0), 1H, Range 2 + WIL "
            "(Self or visible ally): +2 Melee or Ranged Def vs that attack "
            "(no stack w/ Arcane Shield)."
        ),
    ),
    CombatSpellDef(
        id="warding_shell",
        name="Warding Shell",
        school="abjuration",
        categories=(("wizard", "aegis", 2), ("cleric", "aegis_prayers", 2)),
        hands=1,
        actions=1,
        base_per_action=2,
        sustain=3,
        range_kind="range",
        range_value=4,
        defense="none",
        provokes_oa=True,
        summary="1 action (2 base, Sustain 3), 1H, Range 4: +1 Melee, Ranged, and Mental Def.",
    ),
    CombatSpellDef(
        id="spellbreak",
        name="Spellbreak",
        school="abjuration",
        categories=(("wizard", "aegis", 2),),
        hands=1,
        actions=1,
        base_per_action=4,
        timing="reaction_spell",
        range_kind="range",
        range_value=6,
        defense="none",
        provokes_oa=False,
        summary=(
            "Reaction (1 act, 4 base), 1H, Range 6 (caster or target/center): "
            "+2 Def to all targets."
        ),
    ),
    CombatSpellDef(
        id="force_wall",
        name="Force Wall",
        school="abjuration",
        categories=(("wizard", "barriers", 3),),
        hands=2,
        actions=2,
        base_per_action=1,
        sustain=4,
        range_kind="range",
        range_value=5,
        aoe_kind="wall3",
        defense="none",
        provokes_oa=True,
        summary=(
            "2 actions (1 base/act, Sustain 4), 2H, Range 5: "
            "3-sq wall (24 HP, Armor 3, no crits, full cover)."
        ),
    ),
    # --- Cleric: Benediction ---
    CombatSpellDef(
        id="bless",
        name="Bless",
        school="benediction",
        categories=(("cleric", "basic_blessings", 1),),
        hands=1,
        actions=1,
        base_per_action=2,
        sustain=3,
        sustain_extra_per_target=1,
        range_kind="range",
        range_value=4,
        defense="none",
        provokes_oa=True,
        summary=(
            "1 action (2 base, Sustain 3 + 1/extra target), Range 4: "
            "+STAT (min +2) dmg/attack & +1 Mental Def."
        ),
    ),
    CombatSpellDef(
        id="guiding_ward",
        name="Guiding Ward",
        school="benediction",
        categories=(("cleric", "basic_blessings", 1),),
        hands=1,
        actions=1,
        base_per_action=3,
        range_kind="range",
        range_value=4,
        defense="none",
        provokes_oa=True,
        summary=(
            "1 action (3 base), 1H, Range 4: +2 Def vs next attack "
            "before end of target's next turn."
        ),
    ),
    CombatSpellDef(
        id="bolster_resolve",
        name="Bolster Resolve",
        school="benediction",
        categories=(("cleric", "aegis_prayers", 2),),
        hands=1,
        actions=1,
        base_per_action=4,
        range_kind="range",
        range_value=4,
        defense="none",
        provokes_oa=True,
        summary=(
            "1 action (4 base), 1H, Range 4: -2 current escalation "
            "& +1 Mental Def until next turn."
        ),
    ),
    CombatSpellDef(
        id="aura_of_protection",
        name="Aura of Protection",
        school="benediction",
        categories=(("cleric", "consecration", 3),),
        hands=1,
        actions=2,
        base_per_action=1,
        sustain=6,
        range_kind="aura",
        range_value=2,
        aoe_kind="aura2",
        defense="none",
        provokes_oa=False,
        summary=(
            "2 actions (1 base/act, Sustain 6), Aura 2: "
            "+1 Mental Def, +1 hold res, -2 1st dmg/rd."
        ),
    ),
    # --- Cleric: Judgment ---
    CombatSpellDef(
        id="sacred_flame",
        name="Sacred Flame",
        school="judgment",
        categories=(("cleric", "radiant_strikes", 1),),
        hands=1,
        actions=1,
        base_per_action=3,
        range_kind="band",
        range_value=3,
        defense="ranged",
        dice=(Dice(1, 8),),
        flat=1,
        adds_stat=True,
        ignores_cover=True,
        provokes_oa=True,
        summary="1 action (3 base), 1H, band 3: 1d8 + 1 + STAT radiant; ignores Cover.",
    ),
    CombatSpellDef(
        id="radiant_smite",
        name="Radiant Smite",
        school="judgment",
        categories=(("cleric", "radiant_strikes", 1),),
        hands=1,
        actions=1,
        base_per_action=3,
        range_kind="melee",
        range_value=1,
        defense="melee",
        dice=(Dice(1, 10),),
        flat=1,
        adds_stat=True,
        piercing=1,
        provokes_oa=False,
        summary="1 action (3 base), 1H, Melee reach 1: 1d10 + 1 + STAT radiant, Piercing 1, no OA.",
    ),
    CombatSpellDef(
        id="rebuke",
        name="Rebuke",
        school="enchantment",
        categories=(("wizard", "phantasms", 1), ("cleric", "words_of_command", 1)),
        hands=1,
        actions=1,
        base_per_action=4,
        range_kind="range",
        range_value=4,
        defense="mental",
        dice=(Dice(1, 8),),
        flat=2,
        adds_stat=True,
        provokes_oa=True,
        summary=(
            "1 action (4 base), 1H, Range 4, Mental Def: "
            "1d8+2+STAT -> 1: +1 esc / 2-3: +2 & break / 4+: +3 & break."
        ),
        mental_thresholds=(
            (1, "+1 escalation"),
            (2, "+2 escalation & break active holds"),
            (4, "+3 escalation & break active holds"),
        ),
    ),
    CombatSpellDef(
        id="compel_step",
        name="Compel Step",
        school="enchantment",
        categories=(("wizard", "words_of_command", 1), ("cleric", "words_of_command", 1)),
        hands=1,
        actions=1,
        base_per_action=4,
        range_kind="range",
        range_value=4,
        defense="mental",
        dice=(Dice(1, 8),),
        flat=2,
        adds_stat=True,
        provokes_oa=True,
        summary="1 action (4 base), 1H, Range 4, Mental Def: 1d8+2+STAT -> 1 / 2-3 / 4+ move.",
        mental_thresholds=(
            (1, "Forced move 1 sq"),
            (2, "Forced move 2 sq"),
            (4, "Forced 1-sq step provoking OAs"),
        ),
    ),
    CombatSpellDef(
        id="bind_person",
        name="Bind Person",
        school="enchantment",
        categories=(("wizard", "bindings", 2),),
        hands=2,
        actions=2,
        base_per_action=3,
        sustain=3,
        range_kind="range",
        range_value=4,
        range_wil_rider=True,
        defense="mental",
        dice=(Dice(2, 6),),
        flat=2,
        adds_stat=True,
        provokes_oa=True,
        summary=(
            "2 actions (3 base/act, Sustain 3), 2H, Range 4 + odd WIL, Mental Def: "
            "2d6+2+STAT -> Bind (max 12; -3/turn)."
        ),
        mental_thresholds=(
            (1, "Slowed (Bind 1-4)"),
            (5, "Restrained (Bind 5-9)"),
            (10, "Paralyzed (Bind 10-12)"),
        ),
    ),
    CombatSpellDef(
        id="guiding_bolt",
        name="Guiding Bolt",
        school="judgment",
        categories=(("cleric", "radiant_judgment", 2),),
        hands=1,
        actions=2,
        base_per_action=3,
        range_kind="band",
        range_value=4,
        defense="ranged",
        dice=(Dice(2, 8),),
        flat=1,
        adds_stat=True,
        provokes_oa=True,
        summary="2 actions (3 base/act; 7 at esc 0), 1H, band 4: 2d8+1+STAT; -1 Def on HP loss.",
    ),
    CombatSpellDef(
        id="dazzling_rebuke",
        name="Dazzling Rebuke",
        school="judgment",
        categories=(("cleric", "radiant_judgment", 2),),
        hands=1,
        actions=2,
        base_per_action=3,
        range_kind="range",
        range_value=3,
        defense="mental",
        dice=(Dice(2, 6),),
        flat=2,
        adds_stat=True,
        provokes_oa=True,
        summary="2 actions (3 base/act; 7 at esc 0), 1H, Range 3, Mental Def: 2d6+2+STAT.",
        mental_thresholds=(
            (1, "Active holds end"),
            (3, "Active holds end & -1 MD/RD vs next attack"),
            (5, "Active holds end & -1 MD/RD until end of next turn"),
        ),
    ),
    CombatSpellDef(
        id="spirit_guardians",
        name="Spirit Guardians",
        school="judgment",
        categories=(("cleric", "wrath", 3),),
        hands=1,
        actions=2,
        base_per_action=2,
        sustain=6,
        range_kind="aura",
        range_value=2,
        aoe_kind="aura2",
        defense="ranged",
        dice=(Dice(1, 8),),
        flat=0,
        adds_stat=True,
        ignores_cover=True,
        provokes_oa=False,
        summary=(
            "2 actions (2 base/act, Sustain 6), Aura 2: "
            "1d8+STAT radiant to enemies (no cover/dive)."
        ),
    ),
)

_UTILITY_SPELLS: tuple[UtilitySpellDef, ...] = (
    # General Arcane (Wizard Core only)
    UtilitySpellDef(
        id="prestidigitation",
        name="Prestidigitation",
        school="general",
        tree="wizard",
        hands=1,
        schools=(),
        summary="Minor harmless arcane tricks (clean/soil, flavor, sparks, brief mark).",
    ),
    UtilitySpellDef(
        id="detect_magic",
        name="Detect Magic",
        school="general",
        tree="wizard",
        hands=1,
        sustain=1,
        schools=(),
        summary="Sustain 1: sense the presence and general school of nearby active magic.",
    ),
    # Evocation or Conjuration
    UtilitySpellDef(
        id="light",
        name="Light",
        school="evocation",
        tree="wizard",
        hands=1,
        schools=("evocation", "conjuration"),
        summary="Touch an object or point for bright light in radius 2 + STAT squares.",
    ),
    # Evocation
    UtilitySpellDef(
        id="flare",
        name="Flare",
        school="evocation",
        tree="wizard",
        hands=1,
        schools=("evocation",),
        summary="Signal spark or ignite unattended dry flammables within 3 + STAT squares.",
    ),
    UtilitySpellDef(
        id="gust",
        name="Gust",
        school="evocation",
        tree="wizard",
        hands=1,
        schools=("evocation",),
        summary="Brief wind burst to clear smoke/mist, snuff small flames, or nudge light objects.",
    ),
    # Conjuration
    UtilitySpellDef(
        id="mage_hand",
        name="Mage Hand",
        school="conjuration",
        tree="wizard",
        hands=1,
        schools=("conjuration",),
        summary="Spectral floating hand within 3 + STAT sq for light unattended objects.",
    ),
    # Abjuration
    UtilitySpellDef(
        id="alarm",
        name="Alarm",
        school="abjuration",
        tree="wizard",
        hands=1,
        schools=("abjuration",),
        summary="Ward a doorway or small area to alert you when a creature crosses it.",
    ),
    UtilitySpellDef(
        id="arcane_lock",
        name="Arcane Lock",
        school="abjuration",
        tree="wizard",
        hands=1,
        schools=("abjuration",),
        summary=(
            "Reinforce a door, chest, or latch, raising the "
            "skill-check DC to force or pick it."
        ),
    ),
    # Enchantment
    UtilitySpellDef(
        id="minor_illusion",
        name="Minor Illusion",
        school="enchantment",
        tree="wizard",
        hands=1,
        schools=("enchantment",),
        summary="Static 1-sq visual figment or faint sound within 3 + STAT sq.",
    ),
    # Benediction
    UtilitySpellDef(
        id="purify_food_and_drink",
        name="Purify Food and Drink",
        school="benediction",
        tree="cleric",
        hands=1,
        schools=("benediction",),
        summary="Cleanse non-magical poison, rot, or spoilage from food and water within reach.",
    ),
    UtilitySpellDef(
        id="comfort_the_dying",
        name="Comfort the Dying",
        school="benediction",
        tree="cleric",
        hands=1,
        schools=("benediction",),
        summary="Grant +2 to rolls made to help a dying creature (does not restore HP).",
    ),
    UtilitySpellDef(
        id="mending",
        name="Mending",
        school="benediction",
        tree="cleric",
        hands=2,
        schools=("benediction",),
        summary="Repair a small tear, snap, or crack in an ordinary mundane object.",
    ),
    # Judgment
    UtilitySpellDef(
        id="voice_of_authority",
        name="Voice of Authority",
        school="judgment",
        tree="cleric",
        hands=1,
        schools=("judgment",),
        summary="Project your voice clearly across a battlefield or produce minor dramatic signs.",
    ),
    UtilitySpellDef(
        id="oath_sense",
        name="Oath Sense",
        school="judgment",
        tree="cleric",
        hands=1,
        sustain=1,
        schools=("judgment",),
        summary="Sustain 1: +2 on skill checks to detect deceit or sense broken sworn oaths.",
    ),
)

COMBAT_SPELLS: dict[str, CombatSpellDef] = {s.id: s for s in _COMBAT_SPELLS}
UTILITY_SPELLS: dict[str, UtilitySpellDef] = {s.id: s for s in _UTILITY_SPELLS}

# Packet 0.14.0 active combat spells (12 Wizard T1-T2 spells); Cleric and sidegrade/extra
# spells remain implemented in the engine under `resources.spell_catalog = "all"`.
ACTIVE_SPELLS_V0_14_0: frozenset[str] = frozenset(
    {
        "fire_bolt",
        "burning_hands",
        "fireball",
        "flicker",
        "stone_pillar",
        "misty_step",
        "arcane_shield",
        "mage_ward",
        "projected_shield",
        "compel_step",
        "rebuke",
        "bind_person",
    }
)
SHELVED_SPELLS_V0_14_0: frozenset[str] = frozenset(COMBAT_SPELLS) - ACTIVE_SPELLS_V0_14_0
SHELVED_CATEGORIES_V0_14_0: frozenset[str] = frozenset(
    {
        "basic_wards",
        "focused_rays",
        "barriers",
        "quickened_blasts",
        "basic_blessings",
        "radiant_strikes",
        "frontline_casting",
        "aegis_prayers",
        "radiant_judgment",
        "consecration",
        "wrath",
        "cleric_tier2_unlock",
        "cleric_tier3_unlock",
        "cleric_tier4_unlock",
        "cleric_tier5_unlock",
        "cleric_tier6_unlock",
    }
)

# Category ability ID -> tuple of combat spell IDs unlocked by that category.
SPELL_CATEGORIES: dict[str, tuple[str, ...]] = {}
for _sp in _COMBAT_SPELLS:
    for _tree, _cat, _tier in _sp.categories:
        SPELL_CATEGORIES[_cat] = SPELL_CATEGORIES.get(_cat, ()) + (_sp.id,)


def is_known_combat_spell(spell_id: str) -> bool:
    return spell_id in COMBAT_SPELLS


def is_active_combat_spell(spell_id: str, catalog_version: str = "all") -> bool:
    if spell_id not in COMBAT_SPELLS:
        return False
    if catalog_version == "v0_14_0":
        return spell_id in ACTIVE_SPELLS_V0_14_0
    return True


def precast_mode_for(spell_id: str, catalog_version: str = "v0_14_0") -> str:
    """Pre-combat sustained ward targeting mode for `spell_id`:
    'self' (Self-only ward), 'ally' (Self or willing ally), 'aura' (self/auto-allies aura),
    or 'none' (not eligible for pre-casting before combat)."""
    if not is_active_combat_spell(spell_id, catalog_version):
        return "none"
    sp = COMBAT_SPELLS.get(spell_id)
    if sp is None or sp.sustain <= 0 or sp.defense != "none":
        return "none"
    if sp.aoe_kind in ("pillar1", "wall3"):
        return "none"
    if sp.id == "mage_ward":
        return "ally" if catalog_version == "all" else "self"
    if sp.id == "warding_shell":
        return "ally"
    if sp.id in ("bless", "aura_of_protection", "spirit_guardians"):
        return "aura"
    return "none"


def active_combat_spells(catalog_version: str = "all") -> dict[str, CombatSpellDef]:
    if catalog_version == "v0_14_0":
        return {sid: sp for sid, sp in COMBAT_SPELLS.items() if sid in ACTIVE_SPELLS_V0_14_0}
    return dict(COMBAT_SPELLS)


def is_known_utility_spell(spell_id: str) -> bool:
    return spell_id in UTILITY_SPELLS


def spell_def(spell_id: str) -> CombatSpellDef:
    return COMBAT_SPELLS[spell_id]


def utility_spell_def(spell_id: str) -> UtilitySpellDef:
    return UTILITY_SPELLS[spell_id]


def category_spells(category_id: str, catalog_version: str = "all") -> tuple[str, ...]:
    all_sp = SPELL_CATEGORIES.get(category_id, ())
    if catalog_version == "v0_14_0":
        return tuple(sid for sid in all_sp if sid in ACTIVE_SPELLS_V0_14_0)
    return all_sp
