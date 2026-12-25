---
up: "[[Playtest Packet]]"
prev: "[[Class Trees]]"
next: "[[Character Creation]]"
---
# Magic

*Status: Locked (access goal); Exploratory (casting rules, Sustain, multi-sustain surcharge, Teleport, armor surcharge, Wizard T1–T2 tree structure); TODO (higher tiers, Cleric, 1 SP combat sidegrades, and out-of-combat magic limits)*

Magic should be optional for anyone and never required. In 0.14.0, magic focuses on **Wizard Tiers 1–2** across four schools (**Evocation**, **Conjuration**, **Abjuration**, and **Enchantment**—covering compulsions, mental disruption, and illusions/glamours); **Cleric**, Tiers 3–6 spells, and `1 SP` combat sidegrades are shelved in [[Not in This Version]] while the core magic loop is playtested.

## Casting Requirements

*Status: Exploratory; Numbers placeholder (armor surcharge)*

- **Free hands:** each spell states whether it requires **1 free hand** or **2 free hands**. Shields are allowed as long as you still have the required free hand(s) (see [[Shields]]).
- **Armor casting surcharge:** casting in armor is allowed, but adds **+1 stamina per spell action** in light armor, **+2** in medium armor, and **+3** in heavy armor (see [[Armor]]). If you are also below your armor's Strength requirement, the Strength-shortfall penalty adds on top of this. Specific abilities (such as [[Abilities#Armored Casting|Armored Casting]]) may reduce this surcharge.
- **Actions and escalation:** every spell lists how many **actions** (or variable steps) it takes. Each spell action pays your current escalation—raising your escalation by +1 after each action—plus any armor surcharge (see [[Actions and Escalation]]).

## Stamina Costs and Sustain

**Spells run on the same stamina economy as everything else.** A spell's cost combines up to two parts:
- **Spent stamina:** paid from ready stamina and gone until recovered, just like martial actions.
- **Sustain (held stamina):** ongoing spells list a **Sustain** cost. When you cast a sustained spell on your turn, you immediately place its Sustain amount from your ready stamina onto the spell as **held stamina**.
  - **Escalating multi-sustain:** sustaining 1 spell holds only its listed `Sustain`. Sustaining multiple spells at once adds **+2 held stamina for each extra sustained spell beyond the first** (`+0` for the 1st, `+2` for the 2nd, `+4` for the 3rd, `+6` for the 4th—cumulative **`+0 / +2 / +6 / +12`** above the spells' listed Sustain costs, or `k × (k − 1)` for `k` active sustained spells). The surcharge is count-based and order-independent.
  - At the end of your turn (Step 2, before recovery), you may **keep** that stamina held on the spell so it stays active through the next round, or **drop** it (ending the spell—so a spell cast and dropped at the end of the same turn lasted only for the rest of that turn). Dropping a sustained spell voluntarily at Step 2 returns its held Sustain **and** the drop in multi-sustain surcharge (`2 × (k − 1)` when dropping from `k` to `k − 1` active spells) directly to **ready stamina** before recovery. On later turns, keeping the spell active simply means leaving that stamina held on it at the end of your turn (no action or extra spent stamina unless the spell specifies an upkeep cost).
  - **Ending mid-round:** ending a sustained spell voluntarily during your turn, losing HP beyond your odd-Will hold resilience (see [[Will]] and [[Holds#When a Hold Ends|When a Hold Ends]]), having maximum-stamina clamping drop the stamina held on it below its Sustain cost, having a conjured barrier shattered, or having an effect replaced ends the spell immediately and turns its remaining held Sustain **and** the freed multi-sustain surcharge into **returning stamina** until the end of your next turn.
  - **Elastic ward exception:** [[Abilities#Abjuration Specialist|Abjuration Specialist]] may drain held Sustain pips (not the multi-sustain surcharge) for ward blocks; a drained sustained spell stays active at `1` or more remaining pips until **Step 2 of the end of your turn**, when you must refill each kept spell back to its full Sustain from ready stamina or drop it (see [[Abilities#Abjuration Specialist|Abjuration Specialist]]).
  - There is no fixed limit on how many spells you can sustain at once: each extra sustained spell raises the multi-sustain surcharge and shares the risk of losing holds.

## Spell Resolution

Spells use the general combat rules in [[Attack Procedure]], [[Ranged Attacks]], [[Range Bands]], [[Cover]], [[Defenses]], [[Blocking]], and [[Critical Hits]]—with only these spell-specific rules:
- **Aim:** ranged spells do not include a free aim die, aim steps, or an aim limit unless a spell says otherwise (such as [[Spells#Fire Bolt|Fire Bolt]]; when a spell uses [[Aim]], each aim step is a spell action and pays your escalation plus any armor casting surcharge).
- **Defenses and non-damage effects:** each spell states which defense targets block with (Melee, Ranged, or Mental) and whether it deals HP damage or applies another effect on unblocked totals. Attack dice crit under [[Critical Hits]]: **targeted damage spells** widen critical range on odd [[Finesse]], **area-of-effect damage spells** crit only on a die's **natural maximum** (odd Finesse does not widen them, though it still widens band width), and **mental attacks** (single-target or area) widen critical range on odd [[Cunning]].
- **Casting in melee:** ranged spells and two-handed spells provoke [[Opportunity Attacks]] before you pay; melee, Self, and reaction spells do not unless stated otherwise.

## Teleportation

*Status: Exploratory*

Teleporting (such as [[Spells#Flicker|Flicker]] and [[Spells#Misty Step|Misty Step]]) moves you directly to an **empty destination square you can see** within the spell's range without crossing intervening squares or spending Movement.
- Teleporting does **not** provoke standard movement or ranged/two-handed spell [[Opportunity Attacks]].
- **Holds still apply:** for each enemy within melee reach of your starting square that currently holds stamina on you (see [[Holds]]), before you vanish you must either pay **1 ready stamina per held stamina on you** (without the normal `+1` base avoidance cost) to end that hold and avoid its opportunity attack, or let that holder make an opportunity attack against you first.

## Caster Progression and Schools

*Status: Exploratory (Wizard T1–T2 schools and spell lists in [[Spells]]; higher tiers and Cleric TODO)*

- **Shared 6-tier trunk:** caster trees (**Wizard**, casting stat `STAT` = [[Intelligence]]) use the same shared Tier 2–6 unlock trunk as martial trees (see [[Class Trees]]).
- **Core ability (Keystone):** opening a caster tree via its Core ability grants **2 free Tier-1 spell categories** (whose prerequisite is that Core, including 1 spell from each category—so a level-1 caster starts with both offensive and defensive or utility options; see [[Core Abilities]]).
- **Tier 2–6 unlock abilities (`1 AP` each):** caster Tier 2–6 unlock abilities open each tier on the shared trunk without granting free spell categories; their tier-unlock mini-benefits (paralleling martial tier unlocks such as [[Abilities#Battle-Ready|Battle-Ready]] and [[Abilities#Quick Hands|Quick Hands]]) are **TBD** placeholders for now.
- **Spell categories and broad school prerequisites:** Tier-1 spell categories require only the class's Core ability. A Tier-N spell category (Tiers 2–6) requires the class's Tier-N unlock ability **plus at least one Tier N−1 category in that same school** (see [[Abilities]]).
- **Extra spells (`1 SP`):** unlocking a category (`1 AP`) grants **1 spell** from it. The architecture supports buying additional sidegrade combat spells inside an unlocked category for **1 Skill Point** *(temporarily shelved in 0.14.0 to keep the playtest focused until more overlapping spells exist; see [[Not in This Version]])*. **Utility spells** cost **1 Skill Point** each (see [[Spells#Utility Spells|Utility Spells]]):
  - **General arcane utility spells** (`Prestidigitation`, `Detect Magic`) require only **Wizard Core**.
  - **School-gated utility spells** require at least one Tier 1 category in a matching school (`Light`: Evocation or Conjuration T1; `Flare`, `Gust`: Evocation T1; `Mage Hand`: Conjuration T1; `Alarm`, `Arcane Lock`: Abjuration T1; `Minor Illusion`: Enchantment T1).
- **School specializations (Keystones):** lower-tier (Tier 1) **Keystone** abilities inside Wizard serve as subclass equivalents—[[Abilities#Evocation Specialist|Evocation Specialist]], [[Abilities#Conjuration Specialist|Conjuration Specialist]], [[Abilities#Abjuration Specialist|Abjuration Specialist]], and [[Abilities#Enchantment Specialist|Enchantment Specialist]]—gating deeper specialist features at higher tiers.
- **Pre-casting sustained wards:** entering combat with a sustained ward (such as [[Spells#Mage Ward|Mage Ward]] or [[Spells#Warding Shell|Warding Shell]]) already active is allowed for now—its Sustain cost (and any multi-sustain surcharge) immediately reduces your starting ready stamina ceiling and stays at risk of breaking on HP damage, and Sustain costs may be tuned if pre-casting proves too free (see [[Open Questions]]).

**TODO:**
- Restore and revise **Cleric**, Tiers 3–6 spells/modifiers, and `1 SP` combat sidegrades (see [[Not in This Version]]).
- Decide how non-combat and strategic magic is limited across fights or outside combat now that strain is shelved (see [[Not in This Version]]).
- There are no HP-restoring spells (see [[Rest and Healing]]).

## Direction Still Being Explored

*Status: Exploratory; not rules yet*

- **Multi-turn channeled high-tier spells:** high-tier spells designed around high total action counts and/or per-action costs that high-level mages can stack across fewer turns while low- or mid-level mages find awkward or impractical to blitz through.
- **Riders with their own stat:** some spells carry a secondary effect that scales with a fixed stat that fits it (such as [[Spells#Bind Person|Bind Person]]'s `Range 4 + odd Will`), letting shared spells lean naturally toward particular builds while keeping the core effect worthwhile at a low rider stat.
- **Stats that make sense:** every stat a spell uses should be narratable, so most or all spellcasting will key off mental stats.
