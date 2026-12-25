"""Class trees and the 28 Packet candidate abilities (Packet: Class Trees, Candidate Abilities).

Authoritative catalog of martial class trees (Fighter, Rogue, Barbarian, Monk), tier
unlocks, prerequisites, AP costs, and rules descriptions. Used by `model/build.py` for
validation and by `web/` for the Character Creator and live arena cards.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from stamina_engine.spells.catalog import SHELVED_CATEGORIES_V0_14_0

if TYPE_CHECKING:
    from stamina_engine.rules.ruleset import RuleSet

cites = (
    "Packet: Class Trees",
    "Packet: Core Abilities",
    "Packet: Abilities",
    "Packet: Earlier and Shelved Abilities",
    "Packet: Costs",
    "Packet: Magic",
    "Packet: Spells",
)

CORE_TREES: tuple[str, ...] = ("fighter", "rogue", "barbarian", "monk")
CASTER_TREES: tuple[str, ...] = ("wizard", "cleric")
ALL_CORE_TREES: tuple[str, ...] = CORE_TREES + CASTER_TREES

# Legacy pre-0.11.2 exploratory abilities kept for M5 parity/oracle tests (not shown in trees).
LEGACY_CANDIDATE_ABILITIES: frozenset[str] = frozenset(
    {"heavy_swing", "tactical_withdrawal", "riposte"}
)


def core_trees_for(version: str, *, spell_catalog: str = "all") -> tuple[str, ...]:
    """Class trees available in `version` (Wizard-only in `v0_14_0` catalog; +Cleric in `all`)."""
    if _ABILITY_VERSIONS.get(version, 0) >= _ABILITY_VERSIONS["v0_14_0"]:
        if spell_catalog == "v0_14_0":
            return CORE_TREES + ("wizard",)
        return ALL_CORE_TREES
    return CORE_TREES


def max_tier_for(version: str) -> int:
    """Maximum class-tree tier in catalog `version` (3 through 0.13.5, 6 in 0.14.0)."""
    return 6 if _ABILITY_VERSIONS.get(version, 0) >= _ABILITY_VERSIONS["v0_14_0"] else 3


@dataclass(frozen=True)
class CoreAbilitySpec:
    """Canonical ruleset-aware description of a class core ability."""

    id: str  # "fighter", "rogue", "barbarian", "monk"
    ability_key: str  # "fighter_core", ...
    name: str  # "Fighter — Second Wind"
    short: str  # "Second Wind"
    title: str  # "Second Wind (Fighter Core)"
    summary: str
    details: tuple[str, ...]
    active: bool = True


def core_ability_spec(tree: str, rules: RuleSet) -> CoreAbilitySpec:
    """Return the canonical, ruleset-accurate description for `tree`'s core ability."""
    mode = rules.resources.core_abilities_mode()
    cap_name = tree.capitalize()
    key = f"{tree}_core"

    if mode == "off":
        return CoreAbilitySpec(
            id=tree,
            ability_key=key,
            name=f"{cap_name} Core",
            short=f"{cap_name} Core",
            title=f"{cap_name} Core (inactive)",
            summary="Core abilities are disabled in this ruleset.",
            details=("Class core abilities are turned off under this ruleset preset.",),
            active=False,
        )

    if mode == "strain":
        strain_map: dict[str, tuple[str, tuple[str, ...]]] = {
            "fighter": (
                "Spend strain for an immediate stamina recovery.",
                (
                    "Window: on your turn, off-turn, or before declaring blocks.",
                    "Cost: 3 strain · Recover your normal stamina recovery now.",
                ),
            ),
            "rogue": (
                "Take your turn early between turns, or delay it.",
                (
                    "Window: between turns or at the start of your turn.",
                    "Cost: 3 strain · Jump into initiative now, or delay until later.",
                ),
            ),
            "barbarian": (
                "Spend 1 strain on your turn to refund your largest attack step.",
                (
                    "Window: on your turn after making a melee attack.",
                    "Cost: 1 strain · Recover the biggest attack step paid this turn.",
                ),
            ),
            "monk": (
                "Spend 1 strain so perfect blocks don't escalate this attack.",
                (
                    "Window: before declaring blocks.",
                    "Cost: 1 strain · Perfect blocks cost a flat 1 stamina this attack.",
                ),
            ),
        }
        summary, details = strain_map[tree]
        return CoreAbilitySpec(
            id=tree,
            ability_key=key,
            name=f"{cap_name} Core",
            short=f"{cap_name} Core",
            title=f"{cap_name} Core (Strain)",
            summary=summary,
            details=details,
            active=True,
        )

    # in_fight (Packet 0.12.0+)
    if tree == "fighter":
        if rules.resources.second_wind_at_turn_start():
            summary = (
                "Recover stamina outside your turn or at turn start "
                "(0 stamina, +1 escalation, skips next recovery)."
            )
            window = (
                "Window: outside your turn (dash phases or before declaring blocks), or at the "
                "start of your turn before you move or take any action."
            )
        else:
            summary = (
                "Off-turn / reaction stamina recovery "
                "(0 stamina, +1 escalation, skips next recovery)."
            )
            window = (
                "Window: outside your turn (in a dash phase or after an attack roll against "
                "you, before declaring blocks — not on your turn)."
            )
        return CoreAbilitySpec(
            id=tree,
            ability_key=key,
            name="Fighter — Second Wind",
            short="Second Wind",
            title="Second Wind (Fighter Core)",
            summary=summary,
            details=(
                window,
                "Effect: recover your normal recovery amount now, then skip your next "
                "end-of-turn recovery (cannot reuse until skipped).",
                "Cost: 0 stamina (escalation and armor STR-shortfall penalties don't add to it), "
                "but counts as an action (+1 escalation until your next turn ends).",
            ),
        )

    if tree == "rogue":
        cap_base = rules.resources.opportunist_cap_base()
        has_slip = rules.resources.opportunist_has_melee_slip()
        if rules.off_turn.bundles_actions():
            summary = (
                f"Make a melee attack or shot during a dash phase "
                f"(budget {cap_base} + CUN, 1/round"
                + ("; free melee slip" if has_slip else "")
                + ")."
            )
            window = (
                "Window: once between each of your turns (including the opening dash phase), "
                "during a dash phase; may be combined with dashes, weapon draws, or other "
                "dash-phase actions in one uninterrupted activation."
            )
        else:
            summary = (
                f"Make a melee attack or shot during a dash phase instead of dashing "
                f"({cap_base} + CUN)."
            )
            window = (
                "Window: once between each of your turns (including the opening dash phase), "
                "during a dash phase instead of dashing."
            )
        details_list = [
            window,
            f"Effect: make a melee attack or ranged shot (with any aim steps), spending at "
            f"most {cap_base} + Cunning stamina total on the attack/shot and its aims (including "
            "escalation).",
        ]
        if has_slip:
            details_list.append(
                "Slip in (melee): declare and pay for a melee Opportunist attack first, then move "
                "up to your dash distance without dashing (no further stamina, not an action), "
                "then roll. End with your target in melee reach (normal OAs still apply); if it "
                "isn't, the attack is lost and the stamina stays spent."
            )
        details_list.append(
            "Every action taken counts toward your escalation until your next turn ends."
        )
        return CoreAbilitySpec(
            id=tree,
            ability_key=key,
            name="Rogue — Opportunist",
            short="Opportunist",
            title="Opportunist (Rogue Core)",
            summary=summary,
            details=tuple(details_list),
        )

    if tree == "barbarian":
        return CoreAbilitySpec(
            id=tree,
            ability_key=key,
            name="Barbarian — Press the Wound",
            short="Press the Wound",
            title="Press the Wound (Barbarian Core)",
            summary="Recover your melee weapon's base cost when a melee attack deals HP damage.",
            details=(
                "Window: once on your turn, when a melee attack you make deals at least 1 HP "
                "damage to an enemy (after blocks and armor).",
                "Effect: recover stamina equal to your weapon's base cost (up to your maximum "
                "stamina; upgraded by Relentless Fury to the attack's most expensive step).",
                "Cost: 0 stamina and not an action (does not add to escalation).",
            ),
        )

    if tree == "monk":
        unarmored_only = rules.resources.poised_guard_block_cost(1, False) is None
        cost_line = (
            "Cost: 1 held stamina per perfect block (requires unarmored and no shield)."
            if unarmored_only
            else (
                "Cost: 1 held stamina per perfect block, +1 per armor tier (light 2, medium 3, "
                "heavy 4) and +2 if using a shield, stacking."
            )
        )
        return CoreAbilitySpec(
            id=tree,
            ability_key=key,
            name="Monk — Poised Guard",
            short="Poised Guard",
            title="Poised Guard (Monk Core)",
            summary="Spend held stamina on an attacker for up to 2 non-escalating perfect blocks.",
            details=(
                "Window: before declaring blocks against a melee attack (including an OA) from "
                "an enemy you hold (extended to ranged attacks by Deflect Missiles).",
                "Effect: spend stamina held on that attacker to buy up to 2 perfect blocks "
                "without escalating your remaining perfect blocks.",
                cost_line,
            ),
        )

    if tree == "wizard":
        if not rules.resources.allows_spells():
            return CoreAbilitySpec(
                id=tree,
                ability_key=key,
                name="Wizard Core",
                short="Wizard Core",
                title="Wizard Core (inactive)",
                summary="Wizard casting requires Packet v0.14.0+.",
                details=("Spellcasting is disabled under this ruleset preset.",),
                active=False,
            )
        return CoreAbilitySpec(
            id=tree,
            ability_key=key,
            name="Wizard — Arcane Casting",
            short="Arcane Casting",
            title="Arcane Casting (Wizard Core · Keystone)",
            summary=(
                "Cast Wizard spells using Intelligence (STAT = INT); grants 2 free Tier-1 "
                "Wizard spell categories."
            ),
            details=(
                "Casting attribute: Intelligence (STAT = INT).",
                "Grants 2 free Tier-1 Wizard spell categories (Evocation, Conjuration, Abjuration, "
                "or Enchantment) and 1 spell from each category.",
                "Spells pay spent stamina + escalation (+ armor casting surcharge) and use "
                "held stamina for Sustain (see Magic & Spells).",
            ),
        )

    if tree == "cleric":
        if not rules.resources.allows_spells():
            return CoreAbilitySpec(
                id=tree,
                ability_key=key,
                name="Cleric Core",
                short="Cleric Core",
                title="Cleric Core (inactive)",
                summary="Cleric casting requires Packet v0.14.0+.",
                details=("Spellcasting is disabled under this ruleset preset.",),
                active=False,
            )
        return CoreAbilitySpec(
            id=tree,
            ability_key=key,
            name="Cleric — Divine Casting",
            short="Divine Casting",
            title="Divine Casting (Cleric Core · Keystone)",
            summary=(
                "Cast Cleric spells using Will (STAT = WIL); grants 2 free Tier-1 "
                "Cleric spell categories."
            ),
            details=(
                "Casting attribute: Will (STAT = WIL).",
                "Grants 2 free Tier-1 Cleric spell categories (Basic Blessings, Words of Command, "
                "or Radiant Strikes) and 1 free spell from each category.",
                "Spells pay spent stamina + escalation (+ armor casting surcharge) and use "
                "held stamina for Sustain (see Magic & Spells).",
            ),
        )

    raise KeyError(f"unknown core tree {tree!r}")


@dataclass(frozen=True)
class TreePlacementOverride:
    """Per-version placement/text override for abilities shifted across tiers in v0.14.0."""

    trees: tuple[tuple[str, int], ...]
    unlocks_tier: int | None = None
    summary: str | None = None
    details: tuple[str, ...] | None = None


@dataclass(frozen=True)
class TreeAbilitySpec:
    id: str
    name: str
    trees: tuple[tuple[str, int], ...]  # ((tree_name, tier), ...); empty when classless=True
    summary: str
    details: tuple[str, ...]
    unlocks_tier: int | None = None  # 2..6 for a tree's Tier N unlock ability
    prereqs: tuple[str, ...] = ()  # AND-gated ability prerequisites beyond tier unlock
    any_prereqs: tuple[str, ...] = ()  # OR-gated ability prerequisites (at least one required)
    attr_prereqs: tuple[tuple[str, int], ...] = ()  # OR-gated attr prereqs, e.g. INT 3 or WIL 3
    cost: int = 1
    keystone: bool = False  # Packet 0.14.0: escalates with Class Cores (exemptible by odd INT)
    classless: bool = False  # Packet 0.14.0: no class tree required (1 AP)
    spell_category: bool = False  # Packet 0.14.0: unlocks spells in spells.catalog
    school: str | None = None  # "evocation", "abjuration", "benediction", "judgment"
    grants_free_category_tier: int | None = None  # Wizard/Cleric Tier 2..6 unlocks
    added_in: str = "v0_13_3"  # catalog version introduced
    shelved_in: str | None = None  # catalog version shelved, if any
    v0_14_override: TreePlacementOverride | None = None


_SPECS: tuple[TreeAbilitySpec, ...] = (
    # --- Fighter (Tier 1 -> Tier 3) ---
    TreeAbilitySpec(
        id="great_weapon_training",
        name="Great Weapon Training",
        trees=(("fighter", 1),),
        summary="Heavy melee weapons (base 3) gain +1 reach.",
        details=(
            "Heavy melee weapons (base cost 3) reach 1 square further (e.g., greatsword "
            "reaches 2).",
            "Also widens the squares you threaten for opportunity attacks and holds.",
        ),
    ),
    TreeAbilitySpec(
        id="interpose",
        name="Interpose",
        trees=(("fighter", 1),),
        summary="Action (base 1): lend your shield's defense bonus to an adjacent ally.",
        details=(
            "While using a shield, when an adjacent ally is targeted by a melee or ranged attack "
            "(after roll and any ranged dive, before blocks), spend a base-1 action "
            "(+ escalation + armor STR shortfall).",
            "Grants the ally your shield's bonus (+1 MD at STR 2+, +1 RD at STR 1+) without "
            "removing your own.",
            "One Interpose per attack; does not stack with a shield the ally already uses.",
        ),
    ),
    TreeAbilitySpec(
        id="quick_throw",
        name="Quick Throw",
        trees=(("fighter", 1), ("rogue", 1)),
        summary="Thrown weapons gain +1 sq band width; free weapon draw right after throwing.",
        details=(
            "Your Thrown weapons (dagger, javelin) gain +1 square to their range band width.",
            "Immediately after throwing a weapon you are holding, you may draw a weapon for free "
            "(0 stamina and not an action, even though you just shot).",
            "Requires a free hand (such as the hand you just threw with); shields still follow "
            "normal equip rules.",
        ),
    ),
    TreeAbilitySpec(
        id="duelist",
        name="Duelist",
        trees=(("fighter", 1), ("rogue", 1)),
        summary="1H light/medium melee + empty off-hand: +1 Movement & 1-sq OA-free sidestep.",
        details=(
            "While wielding a light or medium melee weapon (base cost 1 or 2) in one hand and "
            "nothing else: your free Movement on your turn is +1 square. Once you move using "
            "that extra square, you can't freely draw, sheathe or change grip this turn.",
            "Fencing footwork: once on your turn, immediately after making a melee attack against "
            "an enemy, spend all remaining free movement (enough to enter the square) to step 1 "
            "square without provoking an OA from that enemy unless it holds you.",
        ),
        added_in="v0_13_4",
    ),
    TreeAbilitySpec(
        id="battle_ready",
        name="Battle-Ready",
        trees=(("fighter", 2),),
        unlocks_tier=2,
        summary=(
            "Fighter Tier 2 unlock: draw any weapon or change grip after moving/acting or off-turn."
        ),
        details=(
            "May draw any weapon or change a weapon's grip after moving or taking an action on "
            "your turn, in a dash phase, or in step 4 (Reactions) of an attack.",
            "Still an action costing the weapon's base cost + escalation (+ armor STR shortfall).",
            "Shields still follow normal on-turn equip/remove rules.",
        ),
    ),
    TreeAbilitySpec(
        id="sweep",
        name="Sweep",
        trees=(("fighter", 2), ("barbarian", 1)),
        summary="Heavy weapon: sweep step 1 across up to STR adjacent arc squares (+2 stam each).",
        details=(
            "Make the first step of a normal heavy-weapon (base 3) melee attack a contiguous "
            "clockwise/counterclockwise arc at the same distance from you.",
            "Up to STR extra squares (+2 non-action stamina each, empty or occupied); stops at a "
            "wall or pillar and hits allies too.",
            "Roll step 1 once; every swept creature blocks it separately. Later steps apply only "
            "to the primary target.",
        ),
    ),
    TreeAbilitySpec(
        id="hard_to_shake",
        name="Hard to Shake",
        trees=(("fighter", 2),),
        summary="Your holds do not end when a held creature leaves squares in your reach.",
        details=(
            "Every square a held creature leaves in your reach costs 1 + held stamina to avoid, "
            "and your OAs can keep spending that hold.",
            "Holds still end if you lose HP, spend all held stamina, or when held stamina "
            "returns at turn end.",
        ),
    ),
    TreeAbilitySpec(
        id="intercept",
        name="Intercept",
        trees=(("fighter", 2),),
        prereqs=("interpose",),
        summary="Dash adjacent to an attacked ally and apply Interpose as part of the final dash.",
        details=(
            "Prerequisite: Interpose. While using a shield, after an attack roll (and ranged "
            "dive) on a non-adjacent ally, dash 1+ times to end adjacent and apply Interpose for "
            "no extra action/stamina.",
            "Follows normal dash movement and OAs; if downed/stopped before arriving, Interpose "
            "doesn't apply.",
            "After moving with Intercept, you cannot make opportunity attacks for the rest of "
            "the current turn or dash phase.",
        ),
    ),
    TreeAbilitySpec(
        id="steady_aim",
        name="Steady Aim",
        trees=(("fighter", 2), ("rogue", 1)),
        summary="On your turn, spend stamina held on your target for non-escalating aim steps.",
        details=(
            "On your turn (in 0.13.5+), when shooting a creature you hold, spend held stamina to "
            "pay for aim steps.",
            "Each aim step paid entirely from held stamina costs 1 + current escalation (after "
            "the shot) + armor shortfall and does not add to escalation.",
            "Spent held stamina is gone; the hold ends only if reduced to 0.",
        ),
    ),
    TreeAbilitySpec(
        id="heavy_impact",
        name="Heavy Impact",
        trees=(("fighter", 2), ("barbarian", 2)),
        summary=(
            "Heavy melee attacks committing 3+ steps (2+ at STR 3, 1+ at STR 5) gain Piercing 1."
        ),
        details=(
            "Melee attacks with a heavy melee weapon (base cost 3) that commit at least 3 steps "
            "(2+ at STR 3+, or 1+ at STR 5+) gain Piercing 1 (stacks with crits and Piercing).",
            "At STR 5+, also applies to opportunity attacks made with a heavy melee weapon.",
        ),
        added_in="v0_13_5",
    ),
    TreeAbilitySpec(
        id="stand_your_ground",
        name="Stand Your Ground",
        trees=(("fighter", 3),),
        unlocks_tier=3,
        summary="Fighter Tier 3 unlock: spend 2 non-action stam/sq to resist Forced Movement.",
        details=(
            "When Forced Movement would move you, spend 2 stamina per square (not an action, no "
            "escalation) to stay in your square instead.",
        ),
    ),
    TreeAbilitySpec(
        id="hold_the_line",
        name="Hold the Line",
        trees=(("fighter", 3),),
        prereqs=("hard_to_shake",),
        summary="Hold your entire melee reach instead of individual creatures.",
        details=(
            "Prerequisite: Hard to Shake. At the end of your turn, put ready stamina into a "
            "single hold covering every enemy in your reach.",
            "Leaving any square in reach costs 1 + held stamina; OAs can spend from it and "
            "whatever remains still covers your whole reach.",
            "Persists across leaving reach; ends when you lose HP (subject to Unshaken).",
        ),
        v0_14_override=TreePlacementOverride(trees=(("fighter", 4),)),
    ),
    TreeAbilitySpec(
        id="unshaken",
        name="Unshaken",
        trees=(("fighter", 3),),
        summary="Attacks dealing HP loss ≤ your Will do not end your active holds.",
        details=(
            "When a single attack costs you HP no greater than your Will (and Will > 0), your "
            "active holds don't end.",
            "With Will 0, any HP loss still ends your holds; if a single attack costs more HP "
            "than your Will, all holds end as usual.",
            "Held stamina still counts toward maximum stamina: if a wound drops max stamina "
            "below ready + held + returning, excess stamina is still dropped regardless of Will.",
        ),
        v0_14_override=TreePlacementOverride(
            trees=(("fighter", 3),),
            summary="When attack HP loss breaks your holds, keep up to Will held stamina.",
            details=(
                "When HP loss from an attack exceeds your odd-Will hold resilience and would end "
                "your active holds, keep up to your Will in held stamina total across active holds "
                "and sustained spells (sustained spells must keep their full Sustain cost); the "
                "rest becomes returning stamina.",
                "Max-stamina clamping from HP loss still applies as usual.",
            ),
        ),
    ),
    TreeAbilitySpec(
        id="lock_down",
        name="Lock Down",
        trees=(("fighter", 3),),
        prereqs=("hard_to_shake",),
        summary=(
            "Movement OA vs a held foe dealing ≥1 HP stops them in place and ends free move "
            "or 1 dash."
        ),
        details=(
            "Prerequisite: Hard to Shake. When a creature you hold provokes a melee OA by leaving "
            "a threatened square and takes ≥1 HP damage, it stays in the square it tried to leave.",
            "Free movement: loses all remaining free movement for the turn (may still dash).",
            "Dashing: cancels at most that single dash (stamina & escalation kept); any unstarted "
            "declared dashes are not taken so it may choose whether to dash again.",
            "Still triggers if spending held stamina on that OA empties the hold.",
        ),
        added_in="v0_13_5",
        v0_14_override=TreePlacementOverride(trees=(("fighter", 4),)),
    ),
    TreeAbilitySpec(
        id="shield_wall",
        name="Shield Wall",
        trees=(("fighter", 3),),
        prereqs=("interpose",),
        attr_prereqs=(("STR", 3),),
        summary=(
            "Requires STR 3: hold stamina on allies; spend 1 then 2 held stam for up to 2 "
            "shield blocks."
        ),
        details=(
            "Prerequisites: Interpose and Strength 3. At end of turn, you may place held stamina "
            "on allies as well as enemies (normal Hold rules; Hold the Line remains enemy-only).",
            "While using a shield, when an enemy attacks an adjacent held ally (or one reached via "
            "Intercept), spend 1 then 2 held stamina on that ally in Step 4 (non-action) for up to "
            "2 perfect blocks using your Defense (+ ally cover) without raising ally block "
            "escalation.",
            "Works even if the ally carries a shield; combinable with Interpose/Intercept; max 1 "
            "Shield Wall per attack.",
        ),
        added_in="v0_13_5",
        v0_14_override=TreePlacementOverride(trees=(("fighter", 4),)),
    ),
    TreeAbilitySpec(
        id="bind_the_blade",
        name="Bind the Blade",
        trees=(("fighter", 3),),
        prereqs=("duelist",),
        attr_prereqs=(("FIN", 2),),
        summary="Requires FIN 2: in Duelist grip, spend 1 held stam on a melee attacker for +1 MD.",
        details=(
            "Prerequisites: Duelist and Finesse 2. While meeting Duelist's empty-off-hand "
            "requirement, when a held enemy makes a melee attack against you, spend 1 held stamina "
            "on that attacker in Step 4 (not an action; once per attack) for +1 Melee Defense.",
            "Shrinks that hold as usual; usable per held attacker.",
        ),
        added_in="v0_13_5",
    ),
    TreeAbilitySpec(
        id="measured_tempo",
        name="Measured Tempo",
        trees=(("fighter", 3),),
        prereqs=("duelist",),
        attr_prereqs=(("FIN", 3),),
        summary=(
            "Requires FIN 3: in Duelist grip, your first melee attack step on your turn doesn't "
            "escalate."
        ),
        details=(
            "Prerequisites: Duelist and Finesse 3. While meeting Duelist's empty-off-hand "
            "requirement, once on your turn your first melee attack step does not increase "
            "escalation.",
            "Still pays current escalation and any armor STR shortfall as usual.",
        ),
        added_in="v0_13_5",
        v0_14_override=TreePlacementOverride(trees=(("fighter", 4),)),
    ),
    # --- Rogue (Tier 1 -> Tier 3) ---
    TreeAbilitySpec(
        id="riposte",
        name="Riposte",
        trees=(("rogue", 1), ("monk", 2)),
        summary="Make an immediate OA when perfect blocks alone stop a melee attack in reach.",
        details=(
            "When you stop all damage of an enemy's melee attack (not an OA) with perfect blocks "
            "alone (≥1 perfect, 0 grazing, 0 to armor) and the attacker is in melee reach, "
            "immediately make an OA.",
            "Follows normal OA rules (not an action; cap + held stamina).",
        ),
    ),
    TreeAbilitySpec(
        id="tumble",
        name="Tumble",
        trees=(("rogue", 1), ("monk", 1)),
        summary="Paying an enemy for a movement OA covers all movement OAs from it this phase.",
        details=(
            "Once you pay an enemy to avoid a movement-triggered OA (including its hold tax), "
            "you don't pay it again for movement OAs for the rest of the current turn or dash "
            "phase—even against Hard to Shake.",
            "Does not cover non-movement OA triggers such as shooting in melee.",
        ),
    ),
    TreeAbilitySpec(
        id="sand_in_the_eyes",
        name="Sand in the Eyes",
        trees=(("rogue", 1),),
        attr_prereqs=(("CUN", 1),),
        summary=(
            "Requires CUN 1 + free hand: base-1 action on adjacent foe adds +1 escalation "
            "(1/round)."
        ),
        details=(
            "Prerequisite: Cunning 1. While you have at least one free hand, on your turn—or in "
            "place of a melee attack during Opportunist (within its cap and eligible for its "
            "slip)—take an action (base 1 + escalation + armor shortfall) targeting an adjacent "
            "enemy (reach 1).",
            "Increases that enemy's escalation by +1 until the end of its next turn (at most once "
            "between its turns, even from different attackers).",
        ),
        added_in="v0_13_5",
    ),
    TreeAbilitySpec(
        id="quick_hands",
        name="Quick Hands",
        trees=(("rogue", 2),),
        unlocks_tier=2,
        summary="Rogue Tier 2 unlock: drawing a Quick-draw weapon costs 1 flat non-action stamina.",
        details=(
            "Drawing a Quick-draw weapon (dagger, shortsword) after moving or taking an action on "
            "your turn, or outside your turn, costs 1 stamina and isn't an action (no escalation "
            "or armor STR-shortfall tax).",
        ),
    ),
    TreeAbilitySpec(
        id="patient_opportunist",
        name="Patient Opportunist",
        trees=(("rogue", 2),),
        summary="Split Opportunist across dash phases and set dash-phase holds within 1 + CUN.",
        details=(
            "Split your Opportunist stamina budget (1 + Cunning) across any number of dash "
            "phases between your turns.",
            "May also spend that same limit to set non-action holds on enemies during dash "
            "phases.",
        ),
        shelved_in="v0_13_4",
    ),
    TreeAbilitySpec(
        id="off_balance",
        name="Off-Balance",
        trees=(("rogue", 2),),
        summary=(
            "Grazing blocks against your melee attacks disable non-hold OAs until next turn ends."
        ),
        details=(
            "When an enemy makes a grazing block against your melee attack, it cannot spend ready "
            "(non-hold) stamina on opportunity attacks until the end of the next turn (the turn "
            "about to start if triggered in a dash phase, or the turn after yours if on a turn).",
            "Held stamina on a creature can still pay for OAs against that creature; unheld foes "
            "owe nothing to leave reach and provoke no point-blank shot OA.",
        ),
        added_in="v0_13_4",
    ),
    TreeAbilitySpec(
        id="slip_away",
        name="Slip Away",
        trees=(("rogue", 2),),
        attr_prereqs=(("CUN", 2),),
        summary="Requires CUN 2: Step-4 melee dive out of reach for +1 Melee Defense.",
        details=(
            "Prerequisite: Cunning 2.",
            "When targeted by a non-OA melee attack (after roll, before blocks), take 1 dash "
            "ending outside the attacker's melee reach (pays dash action + escalation).",
            "Doesn't provoke an OA from that attacker unless it holds you (holds and other "
            "enemies' OAs apply as normal).",
            "Treat your Melee Defense as +1 higher against that attack.",
        ),
        added_in="v0_13_4",
    ),
    TreeAbilitySpec(
        id="duck_and_roll",
        name="Duck and Roll",
        trees=(("rogue", 3),),
        unlocks_tier=3,
        summary="Rogue Tier 3 unlock: diving into open ground counts as half cover (+1 defense).",
        details=(
            "When you react to a ranged attack with a dash (dive) and end in no cover, count as "
            "having half cover (+1 defense) on top of your dive Ranged Defense bonus.",
        ),
    ),
    TreeAbilitySpec(
        id="clean_escape",
        name="Clean Escape",
        trees=(("rogue", 3),),
        prereqs=("slip_away",),
        attr_prereqs=(("CUN", 4),),
        summary="Requires CUN 4: +2 MD on Slip Away and +2 RD on ranged dives.",
        details=(
            "Prerequisites: Slip Away and Cunning 4. When reacting with Slip Away, gain +2 Melee "
            "Defense against that melee attack (instead of +1).",
            "When diving in reaction to a ranged attack, gain +2 Ranged Defense (instead of +1; "
            "cover and Duck and Roll still stack).",
        ),
        added_in="v0_13_4",
        v0_14_override=TreePlacementOverride(trees=(("rogue", 4),)),
    ),
    TreeAbilitySpec(
        id="hit_and_run",
        name="Hit and Run",
        trees=(("rogue", 3),),
        summary="Move up to dash distance before, after, or split around any Opportunist action.",
        details=(
            "Broadens Opportunist's free dash-distance slip to any Opportunist action (melee "
            "attack, ranged shot, or Sand in the Eyes), movable before, after, or split around it.",
            "Declare and pay before moving; melee/Sand must end pre-action movement in reach or "
            "the action is lost with no post-action movement. Normal OAs apply to all movement.",
        ),
        added_in="v0_13_5",
    ),
    TreeAbilitySpec(
        id="pinpoint_aim",
        name="Pinpoint Aim",
        trees=(("rogue", 3),),
        summary="Up to 1 aim die per targeted ranged attack can crit (d6 Critical Range Table).",
        details=(
            "On targeted ranged attacks that use Aim (ranged/thrown weapon shots and targeted Aim "
            "spells; not AoEs), your aim dice (free aim die and bought aim steps) can be critical "
            "dice using the d6 row of the Critical Range Table.",
            "At most one aim die can count as a critical die per attack (in addition to any crit "
            "on the attack's damage die). Ignores 1 armor and adds +1 HP if damage gets through.",
        ),
        added_in="v0_13_5",
    ),
    TreeAbilitySpec(
        id="merciless",
        name="Merciless",
        trees=(("rogue", 3), ("barbarian", 3)),
        summary=(
            "Once/turn after melee HP damage, make an OA on that foe (ends your turn "
            "immediately)."
        ),
        details=(
            "Once on your turn, immediately after a non-OA melee attack deals ≥1 HP damage to an "
            "enemy in melee reach, you may make an opportunity attack against it.",
            "Doing so immediately ends your turn straight into end-of-turn holds and recovery "
            "(forfeiting remaining free movement or actions). Follows normal OA rules.",
        ),
        added_in="v0_13_5",
    ),
    TreeAbilitySpec(
        id="circle_the_guard",
        name="Circle the Guard",
        trees=(("rogue", 3),),
        attr_prereqs=(("CUN", 3),),
        summary="Requires CUN 3: circling a foe waives escalation on your first melee step vs it.",
        details=(
            "Prerequisite: Cunning 3. On your turn or during Opportunist, when you leave a square "
            "adjacent to or threatened by an enemy and end in melee reach of it, your first melee "
            "attack step against it doesn't increase escalation.",
            "Still pays current escalation and armor shortfall; at most once on your turn and once "
            "per Opportunist activation.",
        ),
        added_in="v0_13_5",
        v0_14_override=TreePlacementOverride(trees=(("rogue", 4),)),
    ),
    # --- Monk (Tier 1 -> Tier 6) ---
    TreeAbilitySpec(
        id="martial_artist",
        name="Martial Artist",
        trees=(("monk", 1),),
        summary="Both hands free: 1d4+1+(STR/AGI/FIN) unarmed, melee MD, 1+FIN unarmed OA cap.",
        details=(
            "While both hands are free: unarmed strikes deal 1d4 + 1 + max(STR, AGI, FIN) per "
            "step.",
            "Count as wielding a melee weapon for Melee Defense (+1 + even FIN).",
            "Unarmed OAs don't require held stamina and use an OA cap of 1 + FIN (every point) "
            "+ held stamina.",
        ),
        v0_14_override=TreePlacementOverride(
            trees=(("monk", 2),),
            unlocks_tier=2,
            summary=(
                "Monk Tier 2 unlock: both hands free -> 1d4+1+(STR/FIN) unarmed, "
                "melee MD, normal OAs."
            ),
            details=(
                "While both hands are free: unarmed strikes deal 1d4 + 1 + max(STR, FIN) "
                "per step.",
                "Count as wielding a melee weapon for Melee Defense (+1 + even FIN).",
                "Unarmed OAs don't require held stamina (paid like a weapon's OA up to "
                "your base cap).",
            ),
        ),
    ),
    TreeAbilitySpec(
        id="many_hands",
        name="Many Hands",
        trees=(("monk", 1),),
        summary="First melee step on each new enemy after the first doesn't escalate (max 2/turn).",
        details=(
            "On your turn, the first melee attack step against each enemy after the first enemy "
            "you attack this turn still pays normal stamina, but doesn't raise your escalation "
            "(up to twice per turn).",
        ),
    ),
    TreeAbilitySpec(
        id="long_stride",
        name="Long Stride",
        trees=(("monk", 1), ("barbarian", 2)),
        summary="Your Movement increases by +1 square.",
        details=("Adds +1 square to your free Movement (can exceed 8 squares).",),
    ),
    TreeAbilitySpec(
        id="ready_poise",
        name="Ready Poise",
        trees=(("monk", 2),),
        unlocks_tier=2,
        summary="Monk Tier 2 unlock: hold up to 1 + WIL stamina during the opening dash phase.",
        details=(
            "During the opening dash phase before the first turn of a fight, act in initiative "
            "order to hold up to 1 + Will ready stamina on enemies (non-action).",
            "Satisfies dash-phase priority commitment (if ≥1 stamina held) and bundles with "
            "dashes/draws.",
        ),
        v0_14_override=TreePlacementOverride(
            trees=(("monk", 3),),
            unlocks_tier=3,
            summary="Monk Tier 3 unlock: hold up to 1 + WIL stamina during the opening dash phase.",
        ),
    ),
    TreeAbilitySpec(
        id="deflect_missiles",
        name="Deflect Missiles",
        trees=(("monk", 2),),
        summary="Poised Guard also works against ranged attacks from enemies you hold.",
        details=(
            "Extends Poised Guard (non-escalating perfect blocks paid from held stamina, up to "
            "your Poised Guard block limit) to ranged attacks made by an enemy you hold.",
        ),
    ),
    TreeAbilitySpec(
        id="swift_step",
        name="Swift Step",
        trees=(("monk", 2),),
        summary="Each dash moves you +1 additional square (2 + odd AGI, up to 5).",
        details=(
            "Adds +1 square to every dash (on your turn, in dash phases, and ranged dives; no "
            "armor restriction).",
        ),
        added_in="v0_13_5",
    ),
    TreeAbilitySpec(
        id="release_the_breath",
        name="Release the Breath",
        trees=(("monk", 3),),
        unlocks_tier=3,
        summary="Monk Tier 3 unlock: held stamina on a downed enemy returns to ready immediately.",
        details=(
            "When an enemy you hold goes down (incapacitated or dead), stamina held on it "
            "returns directly to ready stamina instead of returning stamina.",
        ),
        v0_14_override=TreePlacementOverride(
            trees=(("monk", 4),),
            unlocks_tier=4,
            summary=(
                "Monk Tier 4 unlock: held stamina on a downed enemy returns to ready immediately."
            ),
        ),
    ),
    TreeAbilitySpec(
        id="trained_guard",
        name="Trained Guard",
        trees=(("monk", 3),),
        attr_prereqs=(("INT", 3), ("WIL", 3)),
        summary="Requires INT 3 or WIL 3: Poised Guard buys up to 3 perfect blocks per attack.",
        details=(
            "Prerequisite: Intelligence 3 or Will 3.",
            "Your Monk core ability (Poised Guard) can buy up to 3 perfect blocks against an "
            "attack instead of 2 (also applies to ranged attacks when using Deflect Missiles).",
        ),
        added_in="v0_13_4",
    ),
    TreeAbilitySpec(
        id="fluid_reserve",
        name="Fluid Reserve",
        trees=(("monk", 3),),
        summary=(
            "In a dash phase, spend 1 held stam on an enemy to move remaining hold to other "
            "visible foes."
        ),
        details=(
            "During any dash phase (in initiative order, satisfies priority commitment, combinable "
            "in bundled activation), spend 1 held stamina from an individual enemy hold (not Hold "
            "the Line) to move any amount of its remaining stamina onto 1+ other enemies you can "
            "see.",
            "Not an action (no escalation); repeatable while you have held stamina to spend.",
            "Cannot create holds from ready stamina or return held stamina to ready.",
        ),
        added_in="v0_13_5",
    ),
    TreeAbilitySpec(
        id="disrupting_strike",
        name="Disrupting Strike",
        trees=(("monk", 3),),
        summary=(
            "Whenever your melee attack deals ≥1 HP damage to an enemy, increase its escalation "
            "by +1."
        ),
        details=(
            "Whenever a melee attack you make (including OAs) deals ≥1 HP damage to an enemy "
            "(after blocks and armor), increase that enemy's escalation by +1.",
            "Resets normally when the target's turn ends; no per-turn or per-target cap.",
        ),
        added_in="v0_13_5",
        v0_14_override=TreePlacementOverride(trees=(("monk", 4),)),
    ),
    # --- Barbarian (Tier 1 -> Tier 6) ---
    TreeAbilitySpec(
        id="brawler",
        name="Brawler",
        trees=(("barbarian", 1),),
        summary="Both hands free: 1d6+1+STR unarmed, melee weapon MD, normal unarmed OAs.",
        details=(
            "While both hands are free: unarmed strikes deal 1d6 + 1 + STR per step.",
            "Count as wielding a melee weapon for Melee Defense (+1 + even FIN).",
            "Unarmed OAs don't require held stamina (paid like a weapon's OA: choose held and/or "
            "ready stamina up to your base cap).",
        ),
        v0_14_override=TreePlacementOverride(
            trees=(("barbarian", 2),),
            unlocks_tier=2,
            summary=(
                "Barbarian Tier 2 unlock: both hands free -> 1d6+1+STR unarmed, "
                "melee MD, normal OAs."
            ),
        ),
    ),
    TreeAbilitySpec(
        id="shove",
        name="Shove",
        trees=(("barbarian", 1), ("monk", 2)),
        summary="Once per melee attack that deals HP damage, push a target (STR ≤ yours) 1 sq.",
        details=(
            "Once per attack, when your melee attack deals ≥1 HP damage to a creature whose "
            "Strength is no higher than yours, you may force-move it 1 square (not closer to "
            "you).",
        ),
    ),
    TreeAbilitySpec(
        id="tear_free",
        name="Tear Free",
        trees=(("barbarian", 2),),
        unlocks_tier=2,
        summary="Barbarian Tier 2 unlock: pay OA avoidance in HP (1 HP covers up to STR stamina).",
        details=(
            "When paying to avoid opportunity attacks (including hold tax), pay some or all in "
            "HP: each HP covers up to your Strength in stamina.",
            "Cannot take you below 1 HP; losing HP this way ends your holds and lowers max "
            "stamina (blocks/armor don't apply).",
        ),
        v0_14_override=TreePlacementOverride(
            trees=(("barbarian", 3),),
            unlocks_tier=3,
            summary=(
                "Barbarian Tier 3 unlock: pay OA avoidance in HP "
                "(1 HP covers up to STR stamina)."
            ),
            details=(
                "When paying to avoid opportunity attacks (including hold tax), pay some or all "
                "in HP: each HP covers up to your Strength in stamina.",
                "Cannot reduce your HP to a value that would incapacitate you (normally 0 HP or "
                "below, or your lowered threshold / 0 max stamina with Last Stand or Unbroken); "
                "spending HP below 0 HP triggers Dying normally, ends your holds, and lowers max "
                "stamina (blocks/armor don't apply).",
            ),
        ),
    ),
    TreeAbilitySpec(
        id="closing_charge",
        name="Closing Charge",
        trees=(("barbarian", 2),),
        summary="On your turn, your first dash ending in melee reach of an enemy doesn't escalate.",
        details=(
            "On your turn, your first dash that ends within your melee reach of an enemy does not "
            "increase your escalation.",
            "You still pay the dash's normal stamina cost (including armor dash cost & shortfall).",
        ),
        added_in="v0_13_5",
    ),
    TreeAbilitySpec(
        id="cornered",
        name="Cornered",
        trees=(("barbarian", 3),),
        unlocks_tier=3,
        summary="Barbarian Tier 3 unlock: once/turn, +1 free final step vs a holder.",
        details=(
            "Once per turn, when attacking a creature that holds you (paying ≥1 step), add one "
            "extra step to the end of the attack for 0 stamina.",
            "Still counts as an action (adds +1 escalation for anything done after the attack).",
        ),
        v0_14_override=TreePlacementOverride(
            trees=(("barbarian", 5),),
            unlocks_tier=5,
            summary="Barbarian Tier 5 unlock: once/turn, +1 free final step vs a holder.",
        ),
    ),
    TreeAbilitySpec(
        id="drive_through",
        name="Drive Through",
        trees=(("barbarian", 3),),
        prereqs=("shove",),
        summary="When you Shove a target, freely step into the adjacent square it left.",
        details=(
            "Prerequisite: Shove. When Shove moves a creature and the square it left is adjacent "
            "to you, you may immediately step into it for free.",
            "Doesn't provoke an OA from the shoved creature (other enemies can still provoke as "
            "usual).",
        ),
    ),
    TreeAbilitySpec(
        id="relentless_fury",
        name="Relentless Fury",
        trees=(("barbarian", 3),),
        summary="Press the Wound recovers your attack's most expensive step instead of base cost.",
        details=(
            "Upgrades Press the Wound to recover stamina equal to the stamina cost of the most "
            "expensive step of the wounding attack (including escalation).",
        ),
        v0_14_override=TreePlacementOverride(trees=(("barbarian", 4),)),
    ),
    # --- Packet v0.14.0: Martial Gish Bridges & Tier 4-6 Unlock Placeholders ---
    TreeAbilitySpec(
        id="war_caster",
        name="War Caster",
        trees=(("fighter", 2), ("rogue", 2), ("monk", 2)),
        attr_prereqs=(("FIN", 2),),
        summary=(
            "Requires FIN 2: 1 melee-weapon hand counts as free for spells "
            "(2H weapon = 2H at FIN 3+)."
        ),
        details=(
            "Prerequisite: Finesse 2. One hand wielding a melee weapon counts as a free hand for "
            "casting spells (1H melee + shield = 1 free hand; 1H melee + empty off-hand = 2 free "
            "hands; 2H melee = 1 free hand, or 2 free hands at Finesse 3+).",
            "Shields and ranged weapons do not count as melee weapons for War Caster.",
        ),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="armored_casting",
        name="Armored Casting",
        trees=(("fighter", 2),),
        summary=(
            "Reduce armor casting surcharge by -1 stamina per spell action "
            "(stacks with Frontline Casting)."
        ),
        details=(
            "Reduce the armor casting surcharge on spells you cast by 1 stamina per spell action "
            "(minimum 0: Light +0, Medium +1, Heavy +2).",
            "Does not reduce armor Strength-shortfall penalties; "
            "stacks with Cleric's Frontline Casting.",
        ),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="last_stand",
        name="Last Stand",
        trees=(("fighter", 4),),
        unlocks_tier=4,
        summary=(
            "Fighter Tier 4 unlock: lower incapacitation HP threshold by Will "
            "(stacks with Unbroken; optional)."
        ),
        details=(
            "Lower the HP threshold at which you become incapacitated by your Will (normally 0 "
            "HP; e.g., at Will 3 you may remain active down to -2 HP and fall incapacitated at "
            "-3 HP). At Will 0, lowers the threshold by 0.",
            "Optional: while at 0 HP or below above your lowered threshold (with max stamina "
            "> 0), you may stay active or choose to fall incapacitated at any time.",
            "Max stamina keeps dropping by 1 per HP lost below 0 HP (incapacitated at 0 max "
            "stamina); normal Dying rolls and stabilization apply while active below 0 HP.",
            "Stacks with Barbarian's Unbroken (each lowers the threshold by your Will; does not "
            "refund the other tree's Tier 4 unlock).",
        ),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="unbroken",
        name="Unbroken",
        trees=(("barbarian", 4),),
        unlocks_tier=4,
        summary=(
            "Barbarian Tier 4 unlock: lower incapacitation HP threshold by Will "
            "(stacks with Last Stand; optional)."
        ),
        details=(
            "Lower the HP threshold at which you become incapacitated by your Will (normally 0 "
            "HP; e.g., at Will 3 you may remain active down to -2 HP and fall incapacitated at "
            "-3 HP). At Will 0, lowers the threshold by 0.",
            "Optional: while at 0 HP or below above your lowered threshold (with max stamina "
            "> 0), you may stay active or choose to fall incapacitated at any time.",
            "Max stamina keeps dropping by 1 per HP lost below 0 HP (incapacitated at 0 max "
            "stamina); normal Dying rolls and stabilization apply while active below 0 HP.",
            "Stacks with Fighter's Last Stand (each lowers the threshold by your Will; does not "
            "refund the other tree's Tier 4 unlock).",
        ),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="fighter_tier5_unlock",
        name="Fighter Tier 5 (TBD)",
        trees=(("fighter", 5),),
        unlocks_tier=5,
        summary="Fighter Tier 5 unlock (placeholder).",
        details=("Unlocks Fighter Tier 5 features (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="fighter_tier6_unlock",
        name="Fighter Tier 6 (TBD)",
        trees=(("fighter", 6),),
        unlocks_tier=6,
        summary="Fighter Tier 6 unlock (placeholder).",
        details=("Unlocks Fighter Tier 6 features (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="rogue_tier4_unlock",
        name="Rogue Tier 4 (TBD)",
        trees=(("rogue", 4),),
        unlocks_tier=4,
        summary="Rogue Tier 4 unlock (placeholder).",
        details=("Unlocks Rogue Tier 4 features (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="rogue_tier5_unlock",
        name="Rogue Tier 5 (TBD)",
        trees=(("rogue", 5),),
        unlocks_tier=5,
        summary="Rogue Tier 5 unlock (placeholder).",
        details=("Unlocks Rogue Tier 5 features (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="rogue_tier6_unlock",
        name="Rogue Tier 6 (TBD)",
        trees=(("rogue", 6),),
        unlocks_tier=6,
        summary="Rogue Tier 6 unlock (placeholder).",
        details=("Unlocks Rogue Tier 6 features (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="barbarian_tier6_unlock",
        name="Barbarian Tier 6 (TBD)",
        trees=(("barbarian", 6),),
        unlocks_tier=6,
        summary="Barbarian Tier 6 unlock (placeholder).",
        details=("Unlocks Barbarian Tier 6 features (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="monk_tier5_unlock",
        name="Monk Tier 5 (TBD)",
        trees=(("monk", 5),),
        unlocks_tier=5,
        summary="Monk Tier 5 unlock (placeholder).",
        details=("Unlocks Monk Tier 5 features (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="monk_tier6_unlock",
        name="Monk Tier 6 (TBD)",
        trees=(("monk", 6),),
        unlocks_tier=6,
        summary="Monk Tier 6 unlock (placeholder).",
        details=("Unlocks Monk Tier 6 features (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    # --- Packet v0.14.0: Wizard (Tier 1 -> Tier 6) ---
    TreeAbilitySpec(
        id="basic_blasts",
        name="Basic Blasts",
        trees=(("wizard", 1),),
        summary="Evocation Tier 1 category: Fire Bolt, Acid Bolt (1 free; extra 1 SP).",
        details=(
            "Choose 1 spell from Fire Bolt or Acid Bolt; the other costs 1 SP.",
            "Also unlocks Evocation utility spells (Light, Flare, Gust) for 1 SP each.",
        ),
        spell_category=True,
        school="evocation",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="close_aoe",
        name="Close AoE",
        trees=(("wizard", 1),),
        summary="Evocation Tier 1 category: Burning Hands, Thunderwave (1 free; extra 1 SP).",
        details=(
            "Choose 1 spell from Burning Hands or Thunderwave; the other costs 1 SP.",
            "Also unlocks Evocation utility spells (Light, Flare, Gust) for 1 SP each.",
        ),
        spell_category=True,
        school="evocation",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="basic_wards",
        name="Basic Wards",
        trees=(("wizard", 1),),
        summary="Abjuration Tier 1 category: Arcane Shield, Mage Ward (1 free; extra 1 SP).",
        details=(
            "Choose 1 spell from Arcane Shield or Mage Ward; the other costs 1 SP.",
            "Also unlocks Abjuration utility spells (Alarm, Arcane Lock, Detect Magic) "
            "for 1 SP each.",
        ),
        spell_category=True,
        school="abjuration",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="phase_steps",
        name="Phase Steps",
        trees=(("wizard", 1),),
        summary="Conjuration Tier 1 category: Flicker (teleport up to 2 sq).",
        details=(
            "Unlocks Flicker.",
            "Also unlocks Conjuration utility spells (Mage Hand, Light) for 1 SP each.",
        ),
        spell_category=True,
        school="conjuration",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="conjured_terrain",
        name="Conjured Terrain",
        trees=(("wizard", 1),),
        summary="Conjuration Tier 1 category: Stone Pillar (1-sq destructible cover).",
        details=(
            "Unlocks Stone Pillar.",
            "Also unlocks Conjuration utility spells (Mage Hand, Light) for 1 SP each.",
        ),
        spell_category=True,
        school="conjuration",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="reactive_wards",
        name="Reactive Wards",
        trees=(("wizard", 1),),
        summary="Abjuration Tier 1 category: Arcane Shield.",
        details=(
            "Unlocks Arcane Shield.",
            "Also unlocks Abjuration utility spells (Alarm, Arcane Lock) for 1 SP each.",
        ),
        spell_category=True,
        school="abjuration",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="sustained_wards",
        name="Sustained Wards",
        trees=(("wizard", 1),),
        summary="Abjuration Tier 1 category: Mage Ward.",
        details=(
            "Unlocks Mage Ward (Self only).",
            "Also unlocks Abjuration utility spells (Alarm, Arcane Lock) for 1 SP each.",
        ),
        spell_category=True,
        school="abjuration",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="phantasms",
        name="Phantasms",
        trees=(("wizard", 1),),
        summary="Enchantment Tier 1 category: Rebuke.",
        details=(
            "Unlocks Rebuke (1 / 2-3 / 4+ mental thresholds).",
            "Also unlocks Enchantment utility spells (Minor Illusion) for 1 SP each.",
        ),
        spell_category=True,
        school="enchantment",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="evocation_specialist",
        name="Evocation Specialist",
        trees=(("wizard", 1),),
        any_prereqs=("basic_blasts", "close_aoe"),
        keystone=True,
        summary=(
            "Keystone: chosen creatures in Evocation AoEs gain +INT Ranged Def and ignore crits."
        ),
        details=(
            "Prerequisite: Basic Blasts or Close AoE. Keystone ability (exemptible by odd INT).",
            "Whenever you cast an AoE Evocation spell, choose any number of creatures in the area "
            "to add your Intelligence to their Ranged Defense and ignore its critical dice.",
        ),
        school="evocation",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="abjuration_specialist",
        name="Abjuration Specialist",
        trees=(("wizard", 1),),
        any_prereqs=("reactive_wards", "sustained_wards"),
        keystone=True,
        summary=(
            "Keystone: your first odd INT Abjuration spell actions per escalation cycle "
            "do not increase escalation."
        ),
        details=(
            "Prerequisite: Reactive Wards or Sustained Wards. Keystone (exemptible by odd INT).",
            "Since your last turn ended (or since the fight began, before your first turn), your "
            "first odd Intelligence (0 / 1 / 2 / 3 at INT 0 / 1-2 / 3-4 / 5-6) Abjuration spell "
            "actions do not increase your escalation (resets when your turn ends).",
            "Each waived action still pays your current escalation and any armor casting "
            "surcharge as usual; works both on your turn and on reactive off-turn Abjuration "
            "spells (such as Arcane Shield).",
        ),
        school="abjuration",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="conjuration_specialist",
        name="Conjuration Specialist",
        trees=(("wizard", 1),),
        any_prereqs=("phase_steps", "conjured_terrain"),
        keystone=True,
        summary=(
            "Keystone: once between turns in a dash phase, cast a Conjuration spell "
            "(spent cap 2 + INT)."
        ),
        details=(
            "Prerequisite: Phase Steps or Conjured Terrain. Keystone (exemptible by odd INT).",
            "Once between each of your turns during a dash phase, cast a Conjuration spell "
            "spending up to 2 + INT stamina on its actions (excludes Sustain held stamina; "
            "carries escalation until your next turn ends).",
        ),
        school="conjuration",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="enchantment_specialist",
        name="Enchantment Specialist",
        trees=(("wizard", 1),),
        any_prereqs=("words_of_command", "phantasms"),
        keystone=True,
        summary=(
            "Keystone: +2 stamina to echo a single-target Enchantment onto a 2nd target "
            "within INT sq."
        ),
        details=(
            "Prerequisite: Words of Command or Phantasms. Keystone (exemptible by odd INT).",
            "At INT 1+, spend +2 non-action stamina to echo a single-target Enchantment onto a "
            "second valid target within spell range and within INT squares of the first target.",
            "Roll once; each target blocks and resolves separately (sustained echoes hold "
            "separate Sustain instances).",
        ),
        school="enchantment",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="wizard_tier2_unlock",
        name="Wizard Tier 2 (TBD)",
        trees=(("wizard", 2),),
        unlocks_tier=2,
        summary="Wizard Tier 2 unlock (placeholder).",
        details=("Unlocks Wizard Tier 2 features and spell categories (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="dimensional_step",
        name="Dimensional Step",
        trees=(("wizard", 2),),
        any_prereqs=("phase_steps", "conjured_terrain"),
        summary="Conjuration Tier 2 category: Misty Step (teleport 4 sq, +0 esc once/turn).",
        details=(
            "Prerequisite: Phase Steps or Conjured Terrain. Unlocks Misty Step.",
        ),
        spell_category=True,
        school="conjuration",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="bindings",
        name="Bindings",
        trees=(("wizard", 2),),
        any_prereqs=("words_of_command", "phantasms"),
        summary="Enchantment Tier 2 category: Bind Person (progressive Bind track max 12).",
        details=(
            "Prerequisite: Words of Command or Phantasms. Unlocks Bind Person.",
        ),
        spell_category=True,
        school="enchantment",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="focused_rays",
        name="Focused Rays",
        trees=(("wizard", 2),),
        any_prereqs=("basic_blasts", "close_aoe"),
        summary="Evocation Tier 2 category: Scorching Ray, Lightning Line (1 free; extra 1 SP).",
        details=(
            "Prerequisite: Basic Blasts or Close AoE. Choose 1 spell from Scorching Ray or "
            "Lightning Line; the other costs 1 SP.",
        ),
        spell_category=True,
        school="evocation",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="aegis",
        name="Aegis",
        trees=(("wizard", 2),),
        any_prereqs=("reactive_wards", "sustained_wards", "basic_wards"),
        summary="Abjuration Tier 2 category: Projected Shield.",
        details=(
            "Prerequisite: Reactive Wards or Sustained Wards. Unlocks Projected Shield.",
        ),
        spell_category=True,
        school="abjuration",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="wizard_tier3_unlock",
        name="Wizard Tier 3 (TBD)",
        trees=(("wizard", 3),),
        unlocks_tier=3,
        summary="Wizard Tier 3 unlock (placeholder).",
        details=("Unlocks Wizard Tier 3 features and spell categories (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="area_blasts",
        name="Area Blasts",
        trees=(("wizard", 2),),
        any_prereqs=("basic_blasts", "close_aoe", "focused_rays"),
        summary="Evocation Tier 2 category: Fireball.",
        details=("Prerequisite: Basic Blasts or Close AoE. Unlocks Fireball.",),
        spell_category=True,
        school="evocation",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="barriers",
        name="Barriers",
        trees=(("wizard", 3),),
        prereqs=("aegis",),
        summary="Abjuration Tier 3 category: Force Wall.",
        details=("Prerequisite: Aegis. Unlocks Force Wall.",),
        spell_category=True,
        school="abjuration",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="wizard_tier4_unlock",
        name="Wizard Tier 4 (TBD)",
        trees=(("wizard", 4),),
        unlocks_tier=4,
        summary="Wizard Tier 4 unlock (placeholder).",
        details=("Unlocks Wizard Tier 4 features and spell categories (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="quickened_blasts",
        name="Quickened Blasts",
        trees=(("wizard", 4),),
        prereqs=("area_blasts",),
        summary="Evocation Tier 4 category: Flashfire.",
        details=("Prerequisite: Area Blasts. Unlocks Flashfire.",),
        spell_category=True,
        school="evocation",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="wizard_tier5_unlock",
        name="Wizard Tier 5 (TBD)",
        trees=(("wizard", 5),),
        unlocks_tier=5,
        summary="Wizard Tier 5 unlock (placeholder).",
        details=("Unlocks Wizard Tier 5 features and spell categories (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="wizard_tier6_unlock",
        name="Wizard Tier 6 (TBD)",
        trees=(("wizard", 6),),
        unlocks_tier=6,
        summary="Wizard Tier 6 unlock (placeholder).",
        details=("Unlocks Wizard Tier 6 features and spell categories (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    # --- Packet v0.14.0: Cleric (Tier 1 -> Tier 6) ---
    TreeAbilitySpec(
        id="basic_blessings",
        name="Basic Blessings",
        trees=(("cleric", 1),),
        summary="Benediction Tier 1 category: Bless, Guiding Ward (1 free; extra 1 SP).",
        details=(
            "Choose 1 spell from Bless or Guiding Ward; the other costs 1 SP.",
            "Also unlocks Benediction utility spells for 1 SP each.",
        ),
        spell_category=True,
        school="benediction",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="radiant_strikes",
        name="Radiant Strikes",
        trees=(("cleric", 1),),
        summary="Judgment Tier 1 category: Sacred Flame, Radiant Smite (1 free; extra 1 SP).",
        details=(
            "Choose 1 spell from Sacred Flame or Radiant Smite; the other costs 1 SP.",
            "Also unlocks Judgment utility spells for 1 SP each.",
        ),
        spell_category=True,
        school="judgment",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="words_of_command",
        name="Words of Command",
        trees=(("wizard", 1), ("cleric", 1)),
        summary="Enchantment Tier 1 category: Compel Step.",
        details=(
            "Unlocks Compel Step (1 / 2-3 / 4+ mental thresholds).",
            "Also unlocks Enchantment utility spells (Minor Illusion) for 1 SP each.",
        ),
        spell_category=True,
        school="enchantment",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="cleric_tier2_unlock",
        name="Cleric Tier 2 (TBD)",
        trees=(("cleric", 2),),
        unlocks_tier=2,
        summary="Cleric Tier 2 unlock (placeholder).",
        details=("Unlocks Cleric Tier 2 features and spell categories (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="frontline_casting",
        name="Frontline Casting",
        trees=(("cleric", 2),),
        summary=(
            "Reduce armor casting surcharge by -1 stamina per spell action "
            "(stacks with Armored Casting)."
        ),
        details=(
            "Reduce the armor casting surcharge on spells you cast by 1 stamina per spell action "
            "(minimum 0: Light +0, Medium +1, Heavy +2).",
            "Does not reduce armor Strength-shortfall penalties; "
            "stacks with Fighter's Armored Casting.",
        ),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="aegis_prayers",
        name="Aegis Prayers",
        trees=(("cleric", 2),),
        prereqs=("basic_blessings",),
        summary="Benediction Tier 2 category: Warding Shell, Bolster Resolve (1 free; extra 1 SP).",
        details=(
            "Prerequisite: Basic Blessings. Choose 1 spell from Warding Shell or Bolster Resolve; "
            "the other costs 1 SP.",
        ),
        spell_category=True,
        school="benediction",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="radiant_judgment",
        name="Radiant Judgment",
        trees=(("cleric", 2),),
        any_prereqs=("radiant_strikes", "words_of_command"),
        summary="Judgment Tier 2 category: Guiding Bolt, Dazzling Rebuke (1 free; extra 1 SP).",
        details=(
            "Prerequisite: Radiant Strikes or Words of Command. Choose 1 spell from Guiding Bolt "
            "or Dazzling Rebuke; the other costs 1 SP.",
        ),
        spell_category=True,
        school="judgment",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="cleric_tier3_unlock",
        name="Cleric Tier 3 (TBD)",
        trees=(("cleric", 3),),
        unlocks_tier=3,
        summary="Cleric Tier 3 unlock (placeholder).",
        details=("Unlocks Cleric Tier 3 features and spell categories (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="consecration",
        name="Consecration",
        trees=(("cleric", 3),),
        prereqs=("aegis_prayers",),
        summary="Benediction Tier 3 category: Aura of Protection.",
        details=("Prerequisite: Aegis Prayers. Unlocks Aura of Protection.",),
        spell_category=True,
        school="benediction",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="wrath",
        name="Wrath",
        trees=(("cleric", 3),),
        prereqs=("radiant_judgment",),
        summary="Judgment Tier 3 category: Spirit Guardians.",
        details=("Prerequisite: Radiant Judgment. Unlocks Spirit Guardians.",),
        spell_category=True,
        school="judgment",
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="cleric_tier4_unlock",
        name="Cleric Tier 4 (TBD)",
        trees=(("cleric", 4),),
        unlocks_tier=4,
        summary="Cleric Tier 4 unlock (placeholder).",
        details=("Unlocks Cleric Tier 4 features and spell categories (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="cleric_tier5_unlock",
        name="Cleric Tier 5 (TBD)",
        trees=(("cleric", 5),),
        unlocks_tier=5,
        summary="Cleric Tier 5 unlock (placeholder).",
        details=("Unlocks Cleric Tier 5 features and spell categories (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="cleric_tier6_unlock",
        name="Cleric Tier 6 (TBD)",
        trees=(("cleric", 6),),
        unlocks_tier=6,
        summary="Cleric Tier 6 unlock (placeholder).",
        details=("Unlocks Cleric Tier 6 features and spell categories (mini-ability TBD).",),
        added_in="v0_14_0",
    ),
    # --- Packet v0.14.0: Classless Abilities (1 AP, no tree required) ---
    TreeAbilitySpec(
        id="iron_mind",
        name="Iron Mind",
        trees=(),
        attr_prereqs=(("WIL", 3),),
        classless=True,
        summary="Classless (WIL 3): +1 armor against Mental Defense effects (stacks up to 3).",
        details=(
            "Prerequisite: Will 3. Classless ability (1 AP, requires no class tree).",
            "Grants +1 mental armor against attacks and effects using Mental Defense.",
            "Stacks with Clear Mind and Guarded Mind (up to 3 total mental armor).",
        ),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="clear_mind",
        name="Clear Mind",
        trees=(),
        attr_prereqs=(("INT", 3),),
        classless=True,
        summary="Classless (INT 3): +1 armor against Mental Defense effects (stacks up to 3).",
        details=(
            "Prerequisite: Intelligence 3. Classless ability (1 AP, requires no class tree).",
            "Grants +1 mental armor against attacks and effects using Mental Defense.",
            "Stacks with Iron Mind and Guarded Mind (up to 3 total mental armor).",
        ),
        added_in="v0_14_0",
    ),
    TreeAbilitySpec(
        id="guarded_mind",
        name="Guarded Mind",
        trees=(),
        attr_prereqs=(("CUN", 3),),
        classless=True,
        summary="Classless (CUN 3): +1 armor against Mental Defense effects (stacks up to 3).",
        details=(
            "Prerequisite: Cunning 3. Classless ability (1 AP, requires no class tree).",
            "Grants +1 mental armor against attacks and effects using Mental Defense.",
            "Stacks with Iron Mind and Clear Mind (up to 3 total mental armor).",
        ),
        added_in="v0_14_0",
    ),
)

TREE_ABILITIES: dict[str, TreeAbilitySpec] = {spec.id: spec for spec in _SPECS}

_ABILITY_VERSIONS: dict[str, int] = {"v0_13_3": 0, "v0_13_4": 1, "v0_13_5": 2, "v0_14_0": 3}


def is_ability_in_version(spec: TreeAbilitySpec, version: str) -> bool:
    """Whether `spec` is part of the class-tree catalog in `version`."""
    ver = _ABILITY_VERSIONS.get(version, 0)
    if _ABILITY_VERSIONS.get(spec.added_in, 0) > ver:
        return False
    return not (
        spec.shelved_in is not None and _ABILITY_VERSIONS.get(spec.shelved_in, 999) <= ver
    )


def resolve_spec(
    spec: TreeAbilitySpec, version: str = "v0_13_5", *, spell_catalog: str = "all"
) -> TreeAbilitySpec:
    """Return `spec` with any version-specific tier placement or text overrides applied."""
    out = spec
    if _ABILITY_VERSIONS.get(version, 0) >= _ABILITY_VERSIONS["v0_14_0"] and spec.v0_14_override:
        ov = spec.v0_14_override
        out = replace(
            spec,
            trees=ov.trees,
            unlocks_tier=ov.unlocks_tier,
            summary=ov.summary if ov.summary is not None else spec.summary,
            details=ov.details if ov.details is not None else spec.details,
        )
    if spell_catalog == "v0_14_0" and out.id == "wrath":
        out = replace(
            out,
            prereqs=("words_of_command",),
            details=(
                "Prerequisite: Words of Command (temporary while Tier 2 Judgment is shelved). "
                "Unlocks Spirit Guardians.",
            ),
        )
    if spell_catalog == "all" and out.id == "area_blasts":
        out = replace(out, trees=(("wizard", 3),), prereqs=("focused_rays",), any_prereqs=())
    if spell_catalog == "all" and out.id == "abjuration_specialist":
        out = replace(out, prereqs=("basic_wards",), any_prereqs=())
    if spell_catalog == "all" and out.id == "words_of_command":
        out = replace(out, trees=(("cleric", 1),), school="judgment")
    return out


def tier_unlocks_for(version: str = "v0_13_5") -> dict[tuple[str, int], str]:
    """Map `(tree, tier) -> unlock_ability_id` for catalog `version`."""
    out: dict[tuple[str, int], str] = {}
    for raw in _SPECS:
        if not is_ability_in_version(raw, version):
            continue
        spec = resolve_spec(raw, version)
        if spec.unlocks_tier is not None and spec.trees:
            out[(spec.trees[0][0], spec.unlocks_tier)] = spec.id
    return out


TIER_UNLOCKS: dict[tuple[str, int], str] = tier_unlocks_for("v0_13_5")


def is_known_ability(ability_id: str) -> bool:
    return ability_id in TREE_ABILITIES or ability_id in LEGACY_CANDIDATE_ABILITIES


def is_tree_ability_active(ability_id: str, *, in_fight_cores: bool) -> bool:
    """Whether `ability_id` is costed and prerequisite-checked as a Packet class tree ability.

    Under pre-0.12.0 strain presets, legacy `"riposte"` remains uncosted and un-treed for M5
    parity; under 0.12.0+ (`in_fight_cores=True`), `"riposte"` is the Packet Rogue T1 / Monk T2
    candidate ability.
    """
    if ability_id not in TREE_ABILITIES:
        return False
    return not (ability_id == "riposte" and not in_fight_cores)


def non_core_keystone_count(
    abilities: Sequence[str], *, in_fight_cores: bool = True, version: str = "v0_13_5"
) -> int:
    """Number of non-core Keystone abilities in `abilities` for `version`."""
    count = 0
    for aid in abilities:
        if not is_tree_ability_active(aid, in_fight_cores=in_fight_cores):
            continue
        spec = TREE_ABILITIES[aid]
        if spec.keystone and is_ability_in_version(spec, version):
            count += 1
    return count


def free_spell_category_credit(
    cores: Sequence[str],
    abilities: Sequence[str],
    *,
    version: str = "v0_13_5",
) -> int:
    """AP credit for free Tier-1 spell categories granted by Wizard/Cleric Core (2 free Tier-1
    categories per caster core; Tier 2-6 unlock abilities do not grant free categories;
    Packet: Core Abilities, Magic, Abilities)."""
    if _ABILITY_VERSIONS.get(version, 0) < _ABILITY_VERSIONS["v0_14_0"]:
        return 0
    grants: dict[tuple[str, int], int] = {}
    for c in cores:
        if c in CASTER_TREES:
            grants[(c, 1)] = grants.get((c, 1), 0) + 2
    for aid in abilities:
        raw = TREE_ABILITIES.get(aid)
        if raw is None or not is_ability_in_version(raw, version):
            continue
        spec = resolve_spec(raw, version)
        if spec.grants_free_category_tier is not None and spec.trees:
            key = (spec.trees[0][0], spec.grants_free_category_tier)
            grants[key] = grants.get(key, 0) + 1
    owned_by_slot: dict[tuple[str, int], int] = {}
    for aid in abilities:
        raw = TREE_ABILITIES.get(aid)
        if raw is None or not raw.spell_category or not is_ability_in_version(raw, version):
            continue
        spec = resolve_spec(raw, version)
        for tree, tier in spec.trees:
            owned_by_slot[(tree, tier)] = owned_by_slot.get((tree, tier), 0) + 1
    return sum(min(grant_n, owned_by_slot.get(slot, 0)) for slot, grant_n in grants.items())


def tree_ability_cost(
    abilities: Sequence[str],
    *,
    in_fight_cores: bool = True,
    cores: Sequence[str] = (),
    version: str = "v0_13_5",
    exclude_keystones: bool = False,
) -> int:
    """Total AP cost of non-Keystone Packet tree & classless abilities (1 AP each, minus free
    Wizard/Cleric spell-category grants; Packet: Costs, Magic)."""
    total = sum(
        TREE_ABILITIES[aid].cost
        for aid in abilities
        if is_tree_ability_active(aid, in_fight_cores=in_fight_cores)
        and not (exclude_keystones and TREE_ABILITIES[aid].keystone)
    )
    credit = free_spell_category_credit(cores, abilities, version=version) if cores else 0
    return max(0, total - credit)


def _tree_requirement_met(
    tree: str,
    tier: int,
    unlocks_tier: int | None,
    cores: Collection[str],
    abilities: Collection[str],
    unlocks: Mapping[tuple[str, int], str],
) -> bool:
    if tree not in cores:
        return False
    needed_max = (unlocks_tier - 1) if unlocks_tier is not None else tier
    for req_t in range(2, needed_max + 1):
        uid = unlocks.get((tree, req_t))
        if uid is None or uid not in abilities:
            return False
    return True


def _requirement_label(
    tree: str,
    tier: int,
    unlocks_tier: int | None,
    unlocks: Mapping[tuple[str, int], str],
) -> str:
    tname = tree.capitalize()
    needed_max = (unlocks_tier - 1) if unlocks_tier is not None else tier
    if needed_max < 2:
        return f"{tname} core"
    uid = unlocks.get((tree, needed_max))
    uname = TREE_ABILITIES[uid].name if uid and uid in TREE_ABILITIES else f"Tier {needed_max}"
    return f"{tname} Tier {needed_max} ({uname})"


def heavy_impact_min_steps(strength: int) -> int:
    """Heavy Impact (Fighter/Barbarian T2): minimum melee steps for Piercing 1 by Strength."""
    if strength >= 5:
        return 1
    if strength >= 3:
        return 2
    return 3


def missing_prereqs(
    ability_id: str,
    cores: Collection[str],
    abilities: Collection[str],
    *,
    attributes: Mapping[str, int] | None = None,
    version: str = "v0_13_5",
    spell_catalog: str = "all",
) -> list[str]:
    """Return human-readable missing prerequisites for a tree/classless ability, or [] if legal."""
    raw = TREE_ABILITIES.get(ability_id)
    if raw is None:
        return []
    spec = resolve_spec(raw, version, spell_catalog=spell_catalog)
    unlocks = tier_unlocks_for(version)
    problems: list[str] = []
    for req in spec.prereqs:
        if req not in abilities:
            req_name = TREE_ABILITIES[req].name if req in TREE_ABILITIES else req
            problems.append(f"{spec.name} requires {req_name}")
    if spec.any_prereqs and not any(req in abilities for req in spec.any_prereqs):
        opts = " or ".join(
            TREE_ABILITIES[r].name if r in TREE_ABILITIES else r for r in spec.any_prereqs
        )
        problems.append(f"{spec.name} requires {opts}")
    if (
        spec.attr_prereqs
        and attributes is not None
        and not any(attributes.get(attr, 0) >= req for attr, req in spec.attr_prereqs)
    ):
        opts = " or ".join(f"{attr} {req}" for attr, req in spec.attr_prereqs)
        problems.append(f"{spec.name} requires {opts}")
    if not spec.classless and not any(
        _tree_requirement_met(tree, tier, spec.unlocks_tier, cores, abilities, unlocks)
        for tree, tier in spec.trees
    ):
        opts = " or ".join(
            _requirement_label(t, r, spec.unlocks_tier, unlocks) for t, r in spec.trees
        )
        problems.append(f"{spec.name} requires {opts}")
    return problems


def validate_tree_abilities(
    cores: Sequence[str],
    abilities: Sequence[str],
    *,
    check_prereqs: bool = True,
    in_fight_cores: bool = True,
    attributes: Mapping[str, int] | None = None,
    version: str | None = None,
    spell_catalog: str = "all",
) -> list[str]:
    """Validate ability names, duplicates, and (when check_prereqs=True) class tree prereqs."""
    eff_ver = version or "v0_13_5"
    errors: list[str] = []
    seen: set[str] = set()
    for aid in abilities:
        if aid in seen:
            errors.append(f"ability {aid!r} is listed twice")
            continue
        seen.add(aid)
        if not is_known_ability(aid):
            errors.append(f"unknown ability {aid!r}")
            continue
        if spell_catalog == "v0_14_0" and aid in SHELVED_CATEGORIES_V0_14_0:
            errors.append(f"{TREE_ABILITIES[aid].name} is shelved in v0.14.0")
            continue
        if check_prereqs and is_tree_ability_active(aid, in_fight_cores=in_fight_cores):
            raw = TREE_ABILITIES[aid]
            if version is not None and not is_ability_in_version(raw, version):
                if (
                    raw.shelved_in is not None
                    and _ABILITY_VERSIONS.get(raw.shelved_in, 999)
                    <= _ABILITY_VERSIONS.get(version, 0)
                ):
                    errors.append(f"{raw.name} was shelved in {raw.shelved_in}")
                else:
                    errors.append(f"{raw.name} is not available in {version}")
                continue
            errors.extend(
                missing_prereqs(
                    aid,
                    cores,
                    abilities,
                    attributes=attributes,
                    version=eff_ver,
                    spell_catalog=spell_catalog,
                )
            )
    return errors


def tree_schema(version: str = "v0_13_5", *, spell_catalog: str = "all") -> dict[str, object]:
    """Structured class-tree catalog for UI / API consumers."""
    trees = core_trees_for(version, spell_catalog=spell_catalog)
    max_t = max_tier_for(version)

    def _empty_tree() -> dict[str, list[dict[str, object]]]:
        slots: dict[str, list[dict[str, object]]] = {"tier1": []}
        for t in range(2, max_t + 1):
            slots[f"tier{t}_unlock"] = []
            slots[f"tier{t}"] = []
        return slots

    by_tree: dict[str, dict[str, list[dict[str, object]]]] = {t: _empty_tree() for t in trees}
    classless_list: list[dict[str, object]] = []
    abilities_list: list[dict[str, object]] = []
    for raw in _SPECS:
        if not is_ability_in_version(raw, version):
            continue
        if spell_catalog == "v0_14_0" and raw.id in SHELVED_CATEGORIES_V0_14_0:
            continue
        spec = resolve_spec(raw, version, spell_catalog=spell_catalog)
        row: dict[str, object] = {
            "id": spec.id,
            "name": spec.name,
            "trees": [{"tree": t, "tier": r} for t, r in spec.trees],
            "unlocks_tier": spec.unlocks_tier,
            "prereqs": list(spec.prereqs),
            "any_prereqs": list(spec.any_prereqs),
            "attr_prereqs": [{"attr": a, "min": m} for a, m in spec.attr_prereqs],
            "cost": spec.cost,
            "keystone": spec.keystone,
            "classless": spec.classless,
            "spell_category": spec.spell_category,
            "school": spec.school,
            "grants_free_category_tier": spec.grants_free_category_tier,
            "summary": spec.summary,
            "details": list(spec.details),
        }
        abilities_list.append(row)
        if spec.classless:
            classless_list.append(row)
        for tree, tier in spec.trees:
            if tree not in by_tree:
                continue
            if spec.unlocks_tier is not None:
                by_tree[tree][f"tier{spec.unlocks_tier}_unlock"].append(row)
            else:
                by_tree[tree][f"tier{tier}"].append(row)
    return {
        "trees": list(trees),
        "max_tier": max_t,
        "by_tree": by_tree,
        "classless": classless_list,
        "abilities": abilities_list,
    }
