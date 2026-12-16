---
up: "[[Playtest Packet]]"
prev: "[[Character Creation]]"
next: "[[Abilities]]"
---
# Core Abilities

*Status: Varies by ability (see each ability below); Spellcasting TODO*

> [!note] Status and tuning
> All four martial cores below replaced the earlier strain-based cores and each carries its own status and intent notes. Don't micro-tune their numbers until playtesting tests the core combat loop.

Each core ability is a [[Class Trees|Keystone]] that opens its class tree (costing `1, 2, 3…` AP alongside any other Keystone abilities you own; see [[Costs]]). Each martial core is simple, defining and paid for inside the fight (through ready stamina, held stamina, escalation or timing).

| Class | Core ability |
|---|---|
| **Fighter** | [[#Second Wind]] |
| **Rogue** | [[#Opportunist]] |
| **Barbarian** | [[#Press the Wound]] |
| **Monk** | [[#Poised Guard]] |
| **Wizard** | [[#Spellcasting|Wizard Core]] (Spellcasting; `STAT` = [[Intelligence]]) |
| **Cleric** | [[#Spellcasting|Cleric Core]] (Spellcasting; `STAT` = [[Will]]) |

## Second Wind

*Status: Locked (overall mechanic: broad, reusable early stamina recovery that taxes later offense; 0 stamina unaffected by escalation or armor shortfall under this mechanism; Fighter core); Mechanism open (specifics: timing restriction, dash-phase bundling, name)*

**Class:** Fighter.

Outside your turn, or at the start of your turn before you move or take any action, you may recover your normal recovery amount now. If you do, skip your next end-of-turn recovery, and you can't use Second Wind again until you've skipped it. This costs no stamina (escalation and armor penalties don't add to it), but counts as an action (raising your escalation by 1 until your next turn ends).

> [!note] Intent
> Gives Fighter a broad, somewhat forgiving core usable more than once a fight without a per-fight or per-rest cap. Counting as a 0-stamina action makes borrowing recovery cheap when purely defending while taxing offensive follow-ups and multi-step multiclass dips, tilting it toward defensive Fighters without adding extra tracking.
>
> **Open:** Whether the timing restriction (outside your turn, or at the start of your turn before moving or acting—preventing post-action turns from banking recovered stamina into holds or overflowing Turn-1 maximum stamina at zero effective escalation) feels clean in play; whether the name stays **Second Wind** if a separate breather-related ability is later added.

## Opportunist

*Status: Locked (intent and mechanism: acting out of turn in a dash phase—including the opening dash phase—bundled with dashes and other dash-phase actions, under a stamina cap; Rogue core); Mechanism open (built-in free slip before a melee Opportunist attack); Numbers placeholder (2 + Cunning cap; dash-distance slip)*

**Class:** Rogue.

Once between each of your turns—including in the **opening dash phase** before the first turn of a fight—you may use Opportunist during a dash phase (see [[Dash#The Dash Phase]]) in the same initiative order as dashing (and may combine it with dashes, weapon draws, or other dash-phase actions in the same uninterrupted activation): make a melee attack or a ranged shot (with any aim steps), spending at most **2 + your Cunning** stamina in total on the attack or shot and its aim steps (including escalation). Every action you take counts toward your escalation as usual until your next turn ends.
- **Slip in (melee):** when you make a melee attack with Opportunist, you may declare your target and steps and pay for them first, then move up to your **dash distance** (1 square, +1 per odd Agility value; see [[Dash]]) without dashing, then roll. The movement must end with your target within your melee reach. It costs no stamina beyond the attack and isn't an action (doesn't add to your escalation), though normal [[Opportunity Attacks]] still apply. If your target isn't within your melee reach when the movement ends (for example because an opportunity attack downed you), the attack is lost and the stamina stays spent.

> [!note] Intent
> Replaces the earlier First Move draft (which enabled Cunning-0 dips and collided with future initiative work) with a clean mid-round positioning-and-strike identity that sets Rogue apart from stamina-efficiency cores. Bumping the cap from `1 + Cunning` to `2 + Cunning` lets a Level-1 `Cunning 1` Rogue fire a shortbow, throw a dagger, or make a 2-step shortsword attack without spending 3 of 5 starting Expertise on Cunning, while still keeping `Cunning 0` dips off bows and heavy weapons. Adding the built-in melee dash-distance slip addresses playtest feedback that `Opportunist` went unused whenever stepping into reach required a dash (which double-taxed both the cap and the upcoming turn's escalation), without reopening pre-turn dash-phase rituals or kiting abuse since it is melee-only and must end in reach of the target. Paying for the attack before slipping keeps the slip from being free movement you can take without attacking.
>
> **Open:** Whether the built-in melee slip stays in the core ability or later shifts to a Rogue tier feature, and whether `Opportunist` stays the only core keyed directly off an attribute.

## Press the Wound

*Status: Locked (placement: Barbarian core); Exploratory (overall shape and trigger — adopted "for now"); Numbers placeholder (weapon base cost)*

**Class:** Barbarian.

Once on your turn, when a melee attack you make deals at least 1 HP damage to an enemy (after blocks and armor), recover stamina equal to your weapon's base cost (up to your maximum).

> [!note] Intent
> Replaced the earlier Reckless draft (whose −2 stamina floor let a Turn-1 four-step heavy opener down a fresh fighter most of the time). Aims for an aggressive Barbarian core that doesn't spend the Barbarian's own HP as a resource, staying close in feel to the earlier strain-based Barbarian core while gated on wounding an enemy instead of strain. Refunding weapon base cost keeps the Tier-0 core bounded and leaning toward heavier weapons, leaving largest-step scaling to [[Abilities#Relentless Fury|Relentless Fury]].
>
> **Open:** Still exploratory overall—triggering a core ability off dealing HP damage is thematic, but not settled as the right hook for a core ability. Also open: its low 1-stamina payoff with base-1 weapons and unarmed strikes such as [[Abilities#Brawler|Brawler]].

## Poised Guard

*Status: Locked (idea: spend held stamina on an attacker for non-escalating perfect blocks; works preemptively before contact and against opportunity attacks; held stamina is spent, not returning; Monk core); Mechanism open (armor and shield cost gradient instead of hard ban); Numbers placeholder (up to 2 blocks; +1 per armor tier, +2 for a shield)*

**Class:** Monk.

When an enemy you hold makes a melee attack on you (including an opportunity attack), you may **spend** stamina you hold on it to buy up to **2** perfect blocks against that attack (instead of their escalating costs, and without raising the cost of your remaining perfect blocks). Each perfect block costs **1 held stamina**, **+1 per tier of armor you wear** (light 2, medium 3, heavy 4) and **+2 if you use a shield**, stacking with armor (unarmored with shield 3, light with shield 4, medium with shield 5, heavy with shield 6).

> [!note] Intent
> Lets a Monk gamble held stamina in advance to read and answer a specific attacker's strikes without paying escalating block costs—paying with a round of tied-up stamina if the read is wrong. Spending held stamina directly (rather than detaching it into returning stamina) avoids convoluted pool-juggling, and replacing the old unarmored/shieldless prohibition with a cost gradient keeps unarmored Monks cheapest without making armored dips dead AP (still worthwhile in light armor, marginal in medium, negligible in heavy).

## Spellcasting

*Status: Exploratory (Core grants 2 free Tier-1 spell categories and sets casting STAT)*

**Classes:** Wizard (`STAT` = [[Intelligence]]) and Cleric (`STAT` = [[Will]]).

Each caster class's Core ability (a [[Class Trees|Keystone]]) opens its class tree, sets your casting attribute (`STAT`) for spells cast from that tree, and grants **2 free Tier-1 spell categories** that have that Core as their prerequisite (including 1 spell from each category; see [[Magic]], [[Abilities]], and [[Spells]]). Caster Tier 2–6 unlock abilities open higher tiers on the shared trunk without granting free spell categories (their tier-unlock mini-benefits are **TBD**; see [[Magic]] and [[Abilities]]). Wizard's initial Tier 1 Keystone school specializations live in [[Abilities]] (Cleric specializations are **TODO**).
