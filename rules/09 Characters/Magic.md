---
up: "[[Playtest Packet]]"
prev: "[[Class Trees]]"
next: "[[Character Creation]]"
---
# Magic

*Status: Locked (access goal); Exploratory (casting rules, Sustain, armor surcharge, caster tree structure); TODO (specializations, higher tiers, and out-of-combat magic limits)*

Magic should be optional for anyone and never required.

## Casting Requirements

*Status: Exploratory; Numbers placeholder (armor surcharge)*

- **Free hands:** each spell states whether it requires **1 free hand** or **2 free hands**. Shields are allowed as long as you still have the required free hand(s) (see [[Shields]]).
- **Armor casting surcharge:** casting in armor is allowed, but adds **+1 stamina per spell action** in light armor, **+2** in medium armor, and **+3** in heavy armor (see [[Armor]]). If you are also below your armor's Strength requirement, the Strength-shortfall penalty adds on top of this. Specific abilities (such as [[Abilities#Armored Casting|Armored Casting]] and [[Abilities#Frontline Casting|Frontline Casting]]) may reduce this surcharge.
- **Actions and escalation:** every spell lists how many **actions** (or variable steps) it takes. Each spell action pays your current escalation—raising your escalation by +1 after each action—plus any armor surcharge (see [[Actions and Escalation]]).

## Stamina Costs and Sustain

**Spells run on the same stamina economy as everything else.** A spell's cost combines up to two parts:
- **Spent stamina:** paid from ready stamina and gone until recovered, just like martial actions.
- **Sustain (held stamina):** ongoing spells list a **Sustain** cost. When you cast a sustained spell on your turn, you immediately place its Sustain amount from your ready stamina onto the spell as **held stamina**.
  - At the end of your turn, you may **keep** that stamina held on the spell so it stays active through the next round, or **drop** it (ending the spell—so a spell cast and dropped at the end of the same turn lasted only for the rest of that turn). On later turns, keeping the spell active simply means leaving that stamina held on it at the end of your turn (no action or extra spent stamina unless the spell specifies an upkeep cost); ending it voluntarily during your turn turns its held stamina into returning stamina until your turn ends.
  - A sustained spell ends immediately—turning its unspent held stamina into returning stamina—if HP loss breaks your holds (exceeding your odd-Will hold resilience; see [[Will]] and [[Holds#When a Hold Ends|When a Hold Ends]]) or if maximum-stamina clamping drops the stamina held on it below its Sustain cost.
  - There is no fixed limit on how many spells you can sustain at once: each sustained spell ties up its own held stamina and shares the risk of losing holds.

## Spell Resolution

Spells use the general combat rules in [[Attack Procedure]], [[Ranged Attacks]], [[Range Bands]], [[Cover]], [[Defenses]], [[Blocking]], and [[Critical Hits]]—with only these spell-specific rules:
- **Aim:** ranged spells do not include a free aim die, aim steps, or an aim limit unless a spell says otherwise (see [[Aim]]).
- **Defenses and non-damage effects:** each spell states which defense targets block with (Melee, Ranged, or Mental) and whether it deals HP damage or applies another effect on unblocked totals. Damage dice crit normally under [[Critical Hits]]; non-damage rolls (such as mental control totals) never crit.
- **Casting in melee:** ranged spells and two-handed spells provoke [[Opportunity Attacks]] before you pay; melee and reaction spells do not unless stated otherwise.

## Caster Progression and Schools

*Status: Exploratory (starter schools and spell lists in [[Spells]]; specializations and higher tiers TODO)*

- **Shared 6-tier trunk:** caster trees (**Wizard**, casting stat `STAT` = [[Intelligence]]; **Cleric**, casting stat `STAT` = [[Will]]) use the same shared Tier 2–6 unlock trunk as martial trees (see [[Class Trees]]).
- **Core ability (Keystone):** opening a caster tree via its Core ability grants **2 free Tier-1 spell categories** (whose prerequisite is that Core, including 1 spell from each category—so a level-1 caster starts with both offensive and defensive or support options; see [[Core Abilities]]).
- **Tier 2–6 unlock abilities (`1 AP` each):** caster Tier 2–6 unlock abilities open each tier on the shared trunk without granting free spell categories; their tier-unlock mini-benefits (paralleling martial tier unlocks such as [[Abilities#Battle-Ready|Battle-Ready]] and [[Abilities#Quick Hands|Quick Hands]]) are **TBD** placeholders for now.
- **Spell categories and broad school prerequisites:** Tier-1 spell categories require only the class's Core ability. A Tier-N spell category (Tiers 2–6) requires the class's Tier-N unlock ability **plus at least one Tier N−1 category in that same school** (see [[Abilities]]).
- **Extra spells (`1 SP`):** unlocking a category (`1 AP`) grants **1 spell** from it. Buying any additional sidegrade spell inside an unlocked category costs **1 Skill Point**. Non-combat/utility spells tied to a school you have access to also cost **1 Skill Point** (see [[Spells]]).
- **School specializations (Keystones):** lower-tier (Tier 1) **Keystone** abilities inside caster trees serve as subclass equivalents—starting with [[Abilities#Evocation Specialist|Evocation Specialist]], [[Abilities#Abjuration Specialist|Abjuration Specialist]], and [[Abilities#Conjuration Specialist|Conjuration Specialist]]—gating deeper specialist features at higher tiers.
- **Pre-casting sustained wards:** entering combat with a sustained ward (such as [[Spells#Mage Ward|Mage Ward]], [[Spells#Bless|Bless]], or [[Spells#Spirit Guardians|Spirit Guardians]]) already active is allowed for now—its Sustain cost immediately reduces your starting ready stamina ceiling and stays at risk of breaking on HP damage, and Sustain costs may be tuned if pre-casting proves too free (see [[Open Questions]]).

**TODO:**
- Add Conjuration spells, Cleric specializations, and remaining Tier 4–6 spells/modifiers (including whether multi-turn channeled casting or further variant spells are added).
- Decide how non-combat and strategic magic is limited across fights or outside combat now that strain is shelved (see [[Not in This Version]]).
- There are no HP-restoring spells (see [[Rest and Healing]]).

## Direction Still Being Explored

*Status: Exploratory; not rules yet*

- **Riders with their own stat:** some spells may also carry a secondary effect that scales with a fixed stat that fits it (for example, an enchantment's extra targets with Cunning or a ward's rider with Will), letting shared spells lean naturally toward particular trees while keeping the core effect worthwhile at a low rider stat.
- **Stats that make sense:** every stat a spell uses should be narratable, so most or all spellcasting will key off mental stats.
