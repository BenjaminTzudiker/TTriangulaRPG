---
up: "[[Playtest Packet]]"
prev: "[[Abilities]]"
next: "[[Skill Checks]]"
---
# Spells

*Status: Exploratory (starter spell list, costs, and school placement); Numbers placeholder (all dice, ranges, and stamina numbers)*

> [!note] Status and tuning
> These are the initial exploratory spells for **Wizard** (Evocation, Abjuration) and **Cleric** (Benediction, Judgment), written to test the stamina-based casting rules in [[Magic]] alongside martial builds. All numbers are placeholders pending simulation and playtesting.

Spells follow the generalized combat procedures in [[Attack Procedure]], [[Ranged Attacks]], [[Range Bands]], [[Cover]], [[Defenses]], [[Blocking]], [[Critical Hits]], [[Opportunity Attacks]], and [[Magic]]. Each entry lists only its specific stats and exceptions:
- **`STAT`:** your casting attribute for the class tree you cast the spell from ([[Intelligence]] for Wizard, [[Will]] for Cleric; see [[Core Abilities]]). Riders keyed to a specific attribute name that attribute explicitly.
- **Actions & base cost:** multi-action spells list a per-action base cost (`base/action`), so each action pays `base + escalation` (plus the [[Armor]] casting surcharge) identically to melee attack steps. The unarmored, escalation-0 spent total is shown in parentheses.
- **Implied defaults:** Melee and Ranged Defense allow physical armor; Mental Defense has no physical armor by default; ranged and two-handed spells provoke [[Opportunity Attacks]] in melee reach; range-band spells (`band N`) apply [[Range Bands]] (widened by odd [[Finesse]]) and allow 1-dash dives; spell damage dice crit normally under [[Critical Hits]] while non-damage mental rolls never crit; ranged spells do not use [[Aim]] unless stated otherwise.

## Quick Reference Table

| Spell | School / Category | Hands | Cost | Range / Area | Defense | Summary |
|---|---|---|---|---|---|---|
| [[#Fire Bolt]] | Evocation · Basic Blasts (T1) | 1H | 1+ steps (2 base/step) | Ranged, band 3 | Ranged | `1d6 + 1`/step, `+STAT` once |
| [[#Acid Bolt]] | Evocation · Basic Blasts (T1) | 1H | 1+ steps (2 base/step) | Ranged, band 3 | Ranged | `1d4 + 1`/step, `+STAT` once; Piercing 1 |
| [[#Burning Hands]] | Evocation · Close AoE (T1) | 2H | 2 actions (2 base/act; 5 at esc 0) | Cone 3 | Ranged | `2d6 + STAT` (hits allies) |
| [[#Thunderwave]] | Evocation · Close AoE (T1) | 2H | 2 actions (2 base/act; 5 at esc 0) | Burst 1 | Ranged | `1d6 + 1 + STAT`, push 1 on HP loss (hits allies) |
| [[#Scorching Ray]] | Evocation · Focused Rays (T2) | 2H | 2 actions (3 base/act; 7 at esc 0) | Ranged, band 4 | Ranged | `3d6 + 2 + STAT`, or split 3 rays (`1d6 + 1` each) |
| [[#Lightning Line]] | Evocation · Focused Rays (T2) | 2H | 2 actions (3 base/act; 7 at esc 0) | Line 6 | Ranged | `2d8 + STAT`; Piercing 1 (hits allies) |
| [[#Fireball]] | Evocation · Area Blasts (T3) | 2H | 3 actions (3 base/act; 12 at esc 0) | Ranged, band 4, 3×3 | Ranged | `3d6 + 2 + STAT` (hits allies) |
| [[#Shatterburst]] | Evocation · Area Blasts (T3) | 2H | 3 actions (3 base/act; 12 at esc 0) | Ranged, band 3, 3×3 | Ranged | `2d8 + STAT`, Piercing 1, push 1 on HP loss (hits allies) |
| [[#Flashfire]] | Evocation · Quickened Blasts (T4) | 2H | 1 action (16 base) | Ranged, band 4, 3×3 | Ranged | `3d6 + 2 + STAT` (hits allies; single-action Fireball) |
| [[#Arcane Shield]] | Abjuration · Basic Wards (T1) | 1H | 1 action (Step-4 reaction; 2 base) | Self | — | `+2` Melee or Ranged Def vs. that attack |
| [[#Mage Ward]] | Abjuration · Basic Wards (T1) | 1H | 1 action (1 base, Sustain 3) | Self or adjacent | — | Physical Armor is at least 1 |
| [[#Warding Shell]] | Abjuration (T2) / Benediction (T2) | 1H | 1 action (2 base, Sustain 4) | Range 4 | — | `+1` Melee & Ranged Def (`+1` Mental at STAT 3+) |
| [[#Spellbreak]] | Abjuration · Aegis (T2) | 1H | 1 action (Reaction; 4 base) | Range 6 | — | `+2` Def to all targets of a declared spell |
| [[#Force Wall]] | Abjuration · Barriers (T3) | 2H | 2 actions (1 base/act, Sustain 6) | Range 5, 3-sq line | — | Blocks movement & gives full cover (12 HP, Armor 1) |
| [[#Bless]] | Benediction · Basic Blessings (T1) | 1H | 1 action (2 base, Sustain 3+) | Range 4 (allies) | — | `+2` dmg once/attack & `+1` Mental Def |
| [[#Guiding Ward]] | Benediction · Basic Blessings (T1) | 1H | 1 action (3 base) | Range 4 (ally) | — | `+2` Def vs. next attack before end of target's next turn |
| [[#Bolster Resolve]] | Benediction · Aegis Prayers (T2) | 1H | 1 action (4 base) | Range 4 (ally) | — | `−2` current escalation & `+1` Mental Def |
| [[#Aura of Protection]] | Benediction · Consecration (T3) | 1H | 2 actions (1 base/act, Sustain 6) | Aura 2 | — | `+1` Mental Def, `+1` hold resilience, `−2` first dmg/round |
| [[#Sacred Flame]] | Judgment · Radiant Strikes (T1) | 1H | 1 action (3 base) | Ranged, band 3 | Ranged | `1d8 + 1 + STAT`; ignores Cover |
| [[#Radiant Smite]] | Judgment · Radiant Strikes (T1) | 1H | 1 action (3 base) | Melee, reach 1 | Melee | `1d10 + 1 + STAT`; Piercing 1; no OA |
| [[#Rebuke]] | Judgment · Words of Command (T1) | 1H | 1 action (4 base) | Range 4 | Mental | `1d8 + 2 + STAT` → esc / break holds / no free move |
| [[#Compel Step]] | Judgment · Words of Command (T1) | 1H | 1 action (4 base) | Range 4 | Mental | `1d8 + 2 + STAT` → forced move 1–2 sq / OA-provoking step |
| [[#Guiding Bolt]] | Judgment · Radiant Judgment (T2) | 1H | 2 actions (3 base/act; 7 at esc 0) | Ranged, band 4 | Ranged | `2d8 + 1 + STAT`; on HP loss, next attack faces `−1` Def |
| [[#Dazzling Rebuke]] | Judgment · Radiant Judgment (T2) | 1H | 2 actions (3 base/act; 7 at esc 0) | Range 3 | Mental | `2d6 + 2 + STAT` → break holds / `−1` Melee & Ranged Def |
| [[#Spirit Guardians]] | Judgment · Wrath (T3) | 1H | 2 actions (2 base/act, Sustain 6) | Aura 2 | Ranged | `1d8 + STAT` to enemies starting/entering aura (no cover/dive) |

---

## Wizard — Evocation

### Fire Bolt

*Status: Exploratory (step-based spell benchmark); Numbers placeholder (2 base/step, 1d6 + 1, +STAT once, band 3)*

*Evocation ([[Abilities#Basic Blasts|Basic Blasts]], Tier 1) · **1H** · **1+ steps** · **2 base/step** · **Ranged, band 3** · **Ranged Defense***

Commit 1 or more steps. Each step adds **1d6 + 1** fire damage; add **+STAT** once to the total.

> [!note] Intent
> Baseline single-target ranged Evocation spell benchmarked directly against [[Weapons#Weapon Table|Longbow]] + [[Aim]] (1 step `6.5`, 2 steps `11.0`, 3 steps `15.5` at `STAT 2` for `2 / 5 / 9` stamina—tracking close to Longbow without an aim limit, while lacking Steady Aim and paying higher action escalation in armor). Adding `STAT` once per spell rather than per step prevents unbounded multi-step spells from eclipsing bows against Ranged Defense.

### Acid Bolt

*Status: Exploratory (Tier 1 Basic Blasts sidegrade); Numbers placeholder (2 base/step, 1d4 + 1, +STAT once, Piercing 1, band 3)*

*Evocation ([[Abilities#Basic Blasts|Basic Blasts]], Tier 1) · **1H** · **1+ steps** · **2 base/step** · **Ranged, band 3** · **Ranged Defense** · **Piercing 1***

Commit 1 or more steps. Each step adds **1d4 + 1** acid damage; add **+STAT** once to the total. Ignores 1 point of armor.

> [!note] Intent
> Textbook `1 SP` sidegrade to [[#Fire Bolt]]: deals less raw damage against unarmored targets (`−1` average per step) in exchange for `Piercing 1` against medium and heavy armor, and pairs notably well with odd [[Finesse]] critical scaling on `d4` dice.

### Burning Hands

*Status: Exploratory (Tier 1 close AoE); Numbers placeholder (2 actions, 2 base/action, 2d6 + STAT, Cone 3)*

*Evocation ([[Abilities#Close AoE|Close AoE]], Tier 1) · **2H** · **2 actions** · **2 base/action** (5 spent at esc 0) · **Cone 3** · **Ranged Defense***

Roll **2d6 + STAT** fire damage once against every creature (including allies) in a 3-square cone starting from you. Measure cover from your square.

> [!note] Intent
> Early-tier short-range AoE calibrated to lose to 2-step [[#Fire Bolt]] on a single target (same `5` spent, `2H`, close danger, `avg 9.0` vs `11.0` at `STAT 2`) while pulling ahead against 2–3+ clustered foes and pressuring defenders to spend stamina diving or blocking.

### Thunderwave

*Status: Exploratory (Tier 1 Close AoE sidegrade); Numbers placeholder (2 actions, 2 base/action, 1d6 + 1 + STAT, push 1)*

*Evocation ([[Abilities#Close AoE|Close AoE]], Tier 1) · **2H** · **2 actions** · **2 base/action** (5 spent at esc 0) · **Burst 1 (all 8 adjacent squares)** · **Ranged Defense***

Roll **1d6 + 1 + STAT** thunder damage once against every creature (including allies) adjacent to you (no cover applies unless a creature dives outside the burst). Each creature that takes at least **1 HP damage** is pushed **1 square** directly away from you (see [[Forced Movement]]).

> [!note] Intent
> `1 SP` self-peel sidegrade to [[#Burning Hands]], trading damage and directional reach for 360° coverage and forced-movement spacing when surrounded in melee.

### Scorching Ray

*Status: Exploratory (Tier 2 ray benchmark); Numbers placeholder (2 actions, 3 base/action, 3d6 + 2 + STAT, band 4)*

*Evocation ([[Abilities#Focused Rays|Focused Rays]], Tier 2) · **2H** · **2 actions** · **3 base/action** (7 spent at esc 0) · **Ranged, band 4** · **Ranged Defense***

Fire three rays of flame: either direct all three at one target for **3d6 + 2 + STAT** fire damage, or split the rays across up to three targets (each ray deals **1d6 + 1** fire damage; add **+STAT** to one ray of your choice; resolve each target's range penalty, reaction, and blocks separately).

> [!note] Intent
> Mid-tier single-target / split-fire upgrade over 3-step [[#Fire Bolt]] (`7` spent across `2` actions vs `9` spent across `3` actions for comparable `14.5` vs `15.5` average damage at `STAT 2`, at `band 4` and with flexible target splitting, paid for by `2H` and a Tier 2 AP).

### Lightning Line

*Status: Exploratory (Tier 2 Focused Rays sidegrade); Numbers placeholder (2 actions, 3 base/action, 2d8 + STAT, Line 6, Piercing 1)*

*Evocation ([[Abilities#Focused Rays|Focused Rays]], Tier 2) · **2H** · **2 actions** · **3 base/action** (7 spent at esc 0) · **Line 6** · **Ranged Defense** · **Piercing 1***

Roll **2d8 + STAT** lightning damage once against every creature (including allies) in a 6-square straight line starting from you. Ignores 1 point of armor; measure cover from your square.

> [!note] Intent
> `1 SP` corridor-clearing, armor-piercing sidegrade to [[#Scorching Ray]] that rewards line-up positioning while risking friendly fire.

### Fireball

*Status: Exploratory (Tier 3 AoE pacing benchmark); Numbers placeholder (3 actions, 3 base/action, 3d6 + 2 + STAT, band 4, 3×3 area)*

*Evocation ([[Abilities#Area Blasts|Area Blasts]], Tier 3) · **2H** · **3 actions** · **3 base/action** (12 spent at esc 0) · **Ranged, band 4, 3×3 area** · **Ranged Defense***

Roll **3d6 + 2 + STAT** fire damage once against every creature (including allies) in a 3×3-square area centered on a target square. Measure cover from the center square.

> [!note] Intent
> Benchmark test case for pure-spent heavy AoE pacing (`3 + 4 + 5 = 12` spent, zero extra stamina tracking): enforces a hard every-other-turn cadence at Level 10 (`16 → 4 → 9`), stays tight at Level 20 (`18 → 6 → 12 → 0`), sustains 5 consecutive rounds at Level 50 (`Max 24`, recovery `9`), and becomes unlimited at Level 75+. Band 4 range drop-off encourages advancing into interactive range; `3×3` geometry lets edge targets dive out for three-quarters cover in 1 square while center targets need 2+ dash distance.
>
> **Open:** Whether future Tier 4+ variants (such as an action-compressed cast trading higher spent stamina for fewer actions) or multi-turn channeled casting should live as separate spells or school-wide modifier abilities.

### Shatterburst

*Status: Exploratory (Tier 3 Area Blasts sidegrade); Numbers placeholder (3 actions, 3 base/action, 2d8 + STAT, band 3, Piercing 1)*

*Evocation ([[Abilities#Area Blasts|Area Blasts]], Tier 3) · **2H** · **3 actions** · **3 base/action** (12 spent at esc 0) · **Ranged, band 3, 3×3 area** · **Ranged Defense** · **Piercing 1***

Roll **2d8 + STAT** thunder damage once against every creature (including allies) in a 3×3-square area centered on a target square. Ignores 1 point of armor; measure cover from the center square. Each creature that takes at least **1 HP damage** is pushed **1 square** away from the center square (see [[Forced Movement]]).

> [!note] Intent
> `1 SP` anti-armor formation-breaker sidegrade to [[#Fireball]]: lower raw damage and shorter band width in exchange for `Piercing 1` and radial forced movement that breaks shield-wall adjacency.

### Flashfire

*Status: Exploratory (Tier 4 action-compressed Fireball variant); Numbers placeholder (1 action, 16 base, 3d6 + 2 + STAT, band 4, 3×3 area)*

*Evocation ([[Abilities#Quickened Blasts|Quickened Blasts]], Tier 4) · **2H** · **1 action** · **16 base** · **Ranged, band 4, 3×3 area** · **Ranged Defense***

Roll **3d6 + 2 + STAT** fire damage once against every creature (including allies) in a 3×3-square area centered on a target square. Measure cover from the center square.

> [!note] Intent
> Tier 4 action-efficient variant of [[#Fireball]] trading raw stamina efficiency for action and escalation economy: more expensive than Fireball at starting escalation `0` (`16` vs `12`) and `1` (`17` vs `15`), breaking even cleanly at starting escalation **`2`** (`18` vs `18`, while ending at escalation `3` instead of `5`), saving stamina at escalation `3+` and on combo turns or in armor, and naturally uncastable until mid/late levels (`16` upfront). Kept as its own spell entry so its numbers can be tuned precisely alongside Fireball.

### Evocation Utility Spells

*Status: Exploratory (1 SP each with any Evocation category); some spells may later move or cross-list into Transmutation or Conjuration*

- **Light** *(1H)*: Touch an object or point to shed bright light in a radius of **2 + STAT** squares (and dim light for double that radius).
- **Flare** *(1H)*: Launch a bright signal spark or ignite unattended dry flammables within **3 + STAT** squares.
- **Gust** *(1H)*: Create a brief burst of wind to clear smoke or mist, snuff small flames, or nudge light unattended objects.

---

## Wizard — Abjuration

### Arcane Shield

*Status: Exploratory (Step-4 reactive spell ward); Numbers placeholder (1 action, 2 base, +2 Defense)*

*Abjuration ([[Abilities#Basic Wards|Basic Wards]], Tier 1) · **1H** · **1 action (Step-4 reaction)** · **2 base** · **Self** · **No OA***

When you are targeted by a melee or ranged attack, after damage is rolled and before you declare blocks, gain **+2 Defense** (Melee or Ranged) against that attack.

> [!note] Intent
> Gives unarmored Wizards a reactive Step-4 survival answer against heavy bursts (paralleling Rogue's [[Abilities#Slip Away|Slip Away]]) with zero pre-combat pre-buffing: paying `2` stamina + `+1` carried escalation is huge against a `12+` damage burst and unprofitable against a light poke.

### Mage Ward

*Status: Exploratory (sustained unarmored Armor 1); Numbers placeholder (1 action, 1 base, Sustain 3)*

*Abjuration ([[Abilities#Basic Wards|Basic Wards]], Tier 1) · **1H** · **1 action** · **1 base** · **Sustain 3** · **Self or adjacent***

While sustained, the target's physical **Armor is at least 1** (does not stack with worn armor; applies to Melee and Ranged attacks as usual).

> [!note] Intent
> Iconic unarmored-caster ward that grants `0`-HP grazing blocks without letting heavy-armor multiclasses stack to `Armor 4`, and prevents free pre-combat pre-buffing by requiring `3` held stamina (and dropping if holds break).

### Warding Shell

*Status: Exploratory (shared Wizard/Cleric sustained defense ward); Numbers placeholder (1 action, 2 base, Sustain 4, Range 4)*

*Abjuration ([[Abilities#Aegis|Aegis]], Tier 2) · Benediction ([[Abilities#Aegis Prayers|Aegis Prayers]], Tier 2) · **1H** · **1 action** · **2 base** · **Sustain 4** · **Range 4***

While sustained, the target (yourself or an ally within Range 4) gains **+1 Melee Defense** and **+1 Ranged Defense** (and **+1 Mental Defense** if your STAT is 3 or more). Does not stack with itself.

> [!note] Intent
> Shared Tier 2 sustained defense ward available to both Wizard Abjuration and Cleric Benediction at the same `4`-stamina sustain ceiling (merging the earlier separate *Shield of Faith* entry while both do the same core job).
>
> **Open:** Watch whether pre-casting sustained wards before combat feels healthy under a `4`-stamina hold cost or calls for higher Sustain costs (see [[Magic]] and [[Open Questions]]).

### Spellbreak

*Status: Exploratory (anti-caster reaction); Numbers placeholder (1 action, 4 base, Range 6, +2 Defense)*

*Abjuration ([[Abilities#Aegis|Aegis]], Tier 2) · **1H** · **1 action (Reaction)** · **4 base** · **Range 6** · **No OA***

When a creature you can see within Range 6 declares a spell, every target of that spell treats its relevant Defense (Melee, Ranged, or Mental) as **+2 higher** against that spell.

> [!note] Intent
> Counterspelling built natively on the [[Blocking]] engine rather than binary spell cancellation—lets an Abjurer blunt an enemy's big blast or mental control spell across the whole party at a steep `4` spent + carried-escalation price.

### Force Wall

*Status: Exploratory (destructible sustained barrier); Numbers placeholder (2 actions, 1 base/action, Sustain 6, Range 5, 12 HP, Armor 1)*

*Abjuration ([[Abilities#Barriers|Barriers]], Tier 3) · **2H** · **2 actions** · **1 base/action** (3 spent at esc 0) · **Sustain 6** · **Range 5, 3-square line***

Create a 3-square-long translucent barrier across contiguous empty squares within Range 5. The barrier blocks movement and grants full cover across it. It can be attacked directly (**12 HP**, **Armor 1**, **0 Defense**); if reduced to 0 HP, the barrier shatters and the spell ends (its held stamina becomes returning stamina).

> [!note] Intent
> Battlefield-shaping barrier with dual counterplay so it can't trivially split encounters for free: enemies can either smash through its `12` HP or wound the caster to break the heavy `6`-stamina sustain.

### Abjuration Utility Spells

*Status: Exploratory (1 SP each with any Abjuration category); Detect Magic may later move or cross-list into Divination*

- **Alarm** *(1H)*: Ward a doorway or small area to alert you audibly or mentally when a creature crosses it.
- **Arcane Lock** *(1H)*: Magically reinforce a door, chest, or latch, raising the [[Skill Checks|skill-check]] DC to force or pick it.
- **Detect Magic** *(1H · Sustain 1)*: While sustained, sense the presence and general school of nearby active magic.

---

## Cleric — Benediction

### Bless

*Status: Exploratory (scalable sustained party buff); Numbers placeholder (1 action, 2 base, Sustain 3 + 1/extra target, Range 4, +2 dmg once/attack, +1 Mental Def)*

*Benediction ([[Abilities#Basic Blessings|Basic Blessings]], Tier 1) · **1H** · **1 action** · **2 base** · **Sustain 3** (+1 held per extra target) · **Range 4***

Choose **1** ally (or yourself) within Range 4, plus up to **odd STAT** additional targets (`1 / 2 / 3` extra at `STAT 1 / 3 / 5`, adding **+1 Sustain** per extra target). While sustained, each blessed target adds **+2 damage** once per attack (melee, ranged, or damage spell) and gains **+1 Mental Defense**.

> [!note] Intent
> Signature 1-action, 1-handed frontline Cleric buff (light armor surcharge, shield-compatible) that scales naturally with `STAT` while self-limiting multi-target power through rising Sustain held stamina. Adding `+2` once per attack rather than per step avoids favoring light-weapon step spam over heavy weapons.

### Guiding Ward

*Status: Exploratory (Tier 1 Basic Blessings instant rescue sidegrade); Numbers placeholder (1 action, 3 base, Range 4, +2 Defense)*

*Benediction ([[Abilities#Basic Blessings|Basic Blessings]], Tier 1) · **1H** · **1 action** · **3 base** · **Range 4***

Choose yourself or an ally within Range 4. Until the end of that target's next turn, it treats its Defense (Melee, Ranged, or Mental) as **+2 higher** against the next attack or spell targeting it.

> [!note] Intent
> `1 SP` tempo sidegrade to [[#Bless]] for protecting a dogpiled ally immediately without tying up ongoing Sustain holds.

*(Benediction's Tier 2 [[Abilities#Aegis Prayers|Aegis Prayers]] also grants access to the shared spell [[#Warding Shell]].)*

### Bolster Resolve

*Status: Exploratory (Tier 2 Aegis Prayers escalation-relief sidegrade); Numbers placeholder (1 action, 4 base, Range 4, −2 escalation)*

*Benediction ([[Abilities#Aegis Prayers|Aegis Prayers]], Tier 2) · **1H** · **1 action** · **4 base** · **Range 4***

Choose an ally within Range 4: immediately reduce its current **escalation by 2** (minimum 0), and grant it **+1 Mental Defense** until the end of its next turn.

> [!note] Intent
> Distinctively TTriangulaRPG support spell that relieves carried escalation on an ally who had to dive, dash, or use [[Core Abilities#Opportunist|Opportunist]]—delivering real stamina/tempo help without minting raw stamina or creating passive battery loops.

### Aura of Protection

*Status: Exploratory (Tier 3 frontline sustained aura); Numbers placeholder (2 actions, 1 base/action, Sustain 6, Aura 2)*

*Benediction ([[Abilities#Consecration|Consecration]], Tier 3) · **1H** · **2 actions** · **1 base/action** (3 spent at esc 0) · **Sustain 6** · **Aura 2 (around you)***

While sustained, you and every ally within 2 squares of you gain **+1 Mental Defense**, **+1 hold resilience** (stacking with odd [[Will]]), and reduce the first incoming attack or spell damage they take each round by **2** (before blocks).

> [!note] Intent
> Frontline anchor aura that rewards tight party formation and invites enemy AoE or focus fire onto the Cleric to shatter its `6`-stamina sustain.

### Benediction Utility Spells

*Status: Exploratory (1 SP each with any Benediction category); Mending may later move or cross-list into Transmutation*

- **Purify Food and Drink** *(1H)*: Cleanse non-magical poison, rot, or spoilage from food and water within reach.
- **Comfort the Dying** *(1H)*: Soothe a wounded or dying creature, granting **+2** to rolls made to [[Dying and Death#Helping the Dying|help a dying creature]] (does not restore HP).
- **Mending** *(2H)*: Repair a small tear, snap, or crack in an ordinary mundane object.

---

## Cleric — Judgment

### Sacred Flame

*Status: Exploratory (1-action shield-compatible Cleric ranged strike); Numbers placeholder (1 action, 3 base, 1d8 + 1 + STAT, band 3)*

*Judgment ([[Abilities#Radiant Strikes|Radiant Strikes]], Tier 1) · **1H** · **1 action** · **3 base** · **Ranged, band 3** · **Ranged Defense** · **Ignores Cover***

Roll **1d8 + 1 + STAT** radiant damage. Cover bonuses do not apply (target may still dive for the +1 Ranged Defense dive bonus).

> [!note] Intent
> Core 1-action, 1-handed Cleric ranged spell (keeping shields up and armor casting surcharges minimal) that beats [[#Fire Bolt]]'s single-step damage (`7.5` vs `6.5` at `STAT 2`) and ignores cover at the price of a higher single-action cost (`3` vs `2`) and no multi-step scaling.

### Radiant Smite

*Status: Exploratory (Tier 1 melee spell strike); Numbers placeholder (1 action, 3 base, 1d10 + 1 + STAT, Piercing 1)*

*Judgment ([[Abilities#Radiant Strikes|Radiant Strikes]], Tier 1) · **1H** · **1 action** · **3 base** · **Melee, reach 1** · **Melee Defense** · **Piercing 1** · **No OA***

Roll **1d10 + 1 + STAT** radiant damage against an adjacent enemy. Ignores 1 point of armor.

> [!note] Intent
> `1 SP` melee sidegrade to [[#Sacred Flame]] giving armored frontline Clerics a `STAT`-scaling, shield-compatible melee strike with `Piercing 1` that does not provoke melee opportunity attacks.

### Rebuke

*Status: Exploratory (Tier 1 Mental Defense benchmark); Numbers placeholder (1 action, 4 base, 1d8 + 2 + STAT, Range 4)*

*Judgment ([[Abilities#Words of Command|Words of Command]], Tier 1) · **1H** · **1 action** · **4 base** · **Range 4** · **Mental Defense***

Roll **1d8 + 2 + STAT** mental force. Apply the highest threshold reached by the unblocked total (after any mental armor, including grazing leaks):
- **1–2:** target gains **+1 escalation** until the end of its next turn.
- **3–4:** target gains **+2 escalation**, and its active holds end.
- **5+:** as 3–4, and the target cannot use [[Free Movement]] on its next turn.

> [!note] Intent
> Benchmark test case for [[Defenses#Mental Defense|Mental Defense]] (`3 + even Will`, `0` default armor): graduated thresholds make grazing blocks actively appealing to low-Will targets (e.g., on a roll of `9` against `Def 3`, paying `3` stamina for 1 perfect + 2 grazing blocks takes only `+1` escalation rather than `6` stamina for `0` or eating full disruption), avoiding binary stun-locks.

### Compel Step

*Status: Exploratory (Tier 1 Words of Command forced-movement sidegrade); Numbers placeholder (1 action, 4 base, 1d8 + 2 + STAT, Range 4)*

*Judgment ([[Abilities#Words of Command|Words of Command]], Tier 1) · **1H** · **1 action** · **4 base** · **Range 4** · **Mental Defense***

Roll **1d8 + 2 + STAT** mental force. Apply the highest threshold reached by the unblocked total (after any mental armor, including grazing leaks):
- **1–2:** move the target **1 square** ([[Forced Movement]], any legal direction you choose).
- **3–4:** move the target **2 squares** ([[Forced Movement]]).
- **5+:** the target immediately steps **1 square** in a direction you choose, **provoking [[Opportunity Attacks]]** as normal (cannot force it into an immediately lethal hazard).

> [!note] Intent
> `1 SP` positioning-control sidegrade to [[#Rebuke]] that uses the same progressive Mental Defense curve to pull archers out of cover, break formations, or trigger ally opportunity attacks on high unblocked totals.

### Guiding Bolt

*Status: Exploratory (Tier 2 team-setup blast); Numbers placeholder (2 actions, 3 base/action, 2d8 + 1 + STAT, band 4)*

*Judgment ([[Abilities#Radiant Judgment|Radiant Judgment]], Tier 2) · **1H** · **2 actions** · **3 base/action** (7 spent at esc 0) · **Ranged, band 4** · **Ranged Defense***

Roll **2d8 + 1 + STAT** radiant damage. If it deals at least **1 HP damage**, the next attack or spell against that target before the end of your next turn treats the target's Defense as **−1**.

> [!note] Intent
> Mid-tier Cleric offensive blast (`7` spent, 1-handed) combining solid radiant damage (`12.0` at `STAT 2`) with a high-value team-setup rider gated cleanly on dealing HP damage.

### Dazzling Rebuke

*Status: Exploratory (Tier 2 Mental Defense debuff); Numbers placeholder (2 actions, 3 base/action, 2d6 + 2 + STAT, Range 3)*

*Judgment ([[Abilities#Radiant Judgment|Radiant Judgment]], Tier 2) · **1H** · **2 actions** · **3 base/action** (7 spent at esc 0) · **Range 3** · **Mental Defense***

Roll **2d6 + 2 + STAT** mental force. Apply the highest threshold reached by the unblocked total (after any mental armor, including grazing leaks):
- **1–2:** target's active holds end.
- **3–4:** target's active holds end, and its Melee and Ranged Defense are **−1** against the next attack or spell before the end of its next turn.
- **5+:** target's active holds end, and its Melee and Ranged Defense are **−1** until the end of its next turn.

> [!note] Intent
> `1 SP` Tier 2 mental-disruption sidegrade to [[#Guiding Bolt]] that strips enemy holds even on minor leaks and opens defenders up to follow-up focus fire.

### Spirit Guardians

*Status: Exploratory (Tier 3 sustained melee aura); Numbers placeholder (2 actions, 2 base/action, Sustain 6, 1d8 + STAT, Aura 2)*

*Judgment ([[Abilities#Wrath|Wrath]], Tier 3) · **1H** · **2 actions** · **2 base/action** (5 spent at esc 0) · **Sustain 6** · **Aura 2 (around you)** · **Ranged Defense***

While sustained, at the start of each enemy's turn while within 2 squares of you—or the first time on its turn an enemy enters within 2 squares of you—roll **1d8 + STAT** radiant damage against it (no cover or reactive dive applies).

> [!note] Intent
> Iconic frontline Cleric sustained zone-control spell (`11` upfront, `6` held right in close combat) with zero safe-backliner abuse—enemies can back out of the `2`-square aura, block `1d8 + STAT` each turn, or rush the Cleric to shatter the `6`-stamina sustain.

### Judgment Utility Spells

*Status: Exploratory (1 SP each with any Judgment category)*

- **Voice of Authority** *(1H)*: Project your voice clearly across a crowd or battlefield, or produce minor dramatic signs (booming chime, glowing eyes, flickering flames).
- **Oath Sense** *(1H · Sustain 1)*: While sustained, gain **+2** on [[Skill Checks]] to detect deceit or sense when someone knowingly breaks a sworn oath.
