---
up: "[[Playtest Packet]]"
prev: "[[Abilities]]"
next: "[[Skill Checks]]"
---
# Spells

*Status: Exploratory (vetted starter spell list, costs, and school placement); Numbers placeholder (all dice, ranges, and stamina numbers)*

> [!note] Status and tuning
> These are the 15 active exploratory combat spells (plus 11 utility spells) for **Wizard** (Evocation, Abjuration) and **Cleric** (Benediction, Judgment) in 0.14.0—combining the 10 spells that tested cleanly on first pass with 5 revised spells (*Thunderwave*, *Shatterburst*, *Spellbreak*, *Force Wall*, and *Bless*). Ten other starter combat spells and their 5 emptied categories remain shelved in [[Not in This Version#Shelved 0.14.0 Spells|Not in This Version]] alongside why they aren't included yet and candidate rework directions. All numbers remain placeholders pending further simulation and playtesting.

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
| [[#Thunderwave]] | Evocation · Close AoE (T1) | 2H | 2 actions (2 base/act; 5 at esc 0) | Burst 1 | Ranged | `1d8 + 2 + STAT`, No OA, push 1 on HP loss (hits allies) |
| [[#Scorching Ray]] | Evocation · Focused Rays (T2) | 2H | 2 actions (3 base/act; 7 at esc 0) | Ranged, band 4 | Ranged | `3d6 + 2 + STAT`, or split 3 rays (`1d6 + 1` each) |
| [[#Lightning Line]] | Evocation · Focused Rays (T2) | 2H | 2 actions (3 base/act; 7 at esc 0) | Line 6 | Ranged | `2d8 + STAT`; Piercing 1 (hits allies) |
| [[#Fireball]] | Evocation · Area Blasts (T3) | 2H | 3 actions (3 base/act; 12 at esc 0) | Ranged, band 4, 3×3 | Ranged | `3d6 + 2 + STAT` (hits allies) |
| [[#Shatterburst]] | Evocation · Area Blasts (T3) | 2H | 3 actions (3 base/act; 12 at esc 0) | Ranged, band 3, 3×3 | Ranged | `2d8 + 2 + STAT`; Piercing 2, push 1 on HP loss (hits allies) |
| [[#Arcane Shield]] | Abjuration · Basic Wards (T1) | 1H | 1 action (Step-4 reaction; 2 base) | Self | — | `+2` Melee or Ranged Def vs. that attack |
| [[#Mage Ward]] | Abjuration · Basic Wards (T1) | 1H | 1 action (1 base, Sustain 3) | Self or adjacent | — | Physical Armor is at least 1 |
| [[#Spellbreak]] | Abjuration · Aegis (T2) | 1H | 1 action (Reaction; 4 base) | Range 6 (caster or target/center) | — | No OA; `+2` Def to all targets of that spell |
| [[#Force Wall]] | Abjuration · Barriers (T3) | 2H | 2 actions (1 base/act, Sustain 4) | Range 5, 3-sq line | — | Blocks movement & full cover; 24 HP, Armor 3, no crits |
| [[#Bless]] | Benediction · Basic Blessings (T1) | 1H | 1 action (2 base, Sustain 3 +1/extra) | Range 4 (up to `1 + odd STAT`) | — | `+STAT` (min `+2`) dmg once/attack & `+1` Mental Def |
| [[#Compel Step]] | Judgment · Words of Command (T1) | 1H | 1 action (4 base) | Range 4 | Mental | `1d8 + 2 + STAT` → forced move 1–2 sq / OA-provoking step |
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

*Status: Exploratory (Tier 1 Close AoE sidegrade; revised after simulation review); Numbers placeholder (2 actions, 2 base/action, 1d8 + 2 + STAT, No OA, Burst 1)*

*Evocation ([[Abilities#Close AoE|Close AoE]], Tier 1) · **2H** · **2 actions** · **2 base/action** (5 spent at esc 0) · **Burst 1 (adjacent squares)** · **Ranged Defense** · **No OA***

Roll **1d8 + 2 + STAT** thunder damage once against every creature (including allies) adjacent to you. Cover does not apply unless a creature dives out of the burst. Any creature that loses at least 1 HP is pushed **1 square** directly away from you ([[Forced Movement]]).

> [!note] Intent
> Surrounded-in-melee `1 SP` self-peel sidegrade to [[#Burning Hands]]: making it `No OA` removes the self-defeating opportunity-attack trap when cast while swarmed, and bumping damage to `1d8 + 2 + STAT` (`8.5` at `STAT 2`, `10.5` at `STAT 4`) gives armored melee foes a real blocking decision so the 1-square peel push actually threatens to fire.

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
> **Open:** How Tier 4–6 damage scaling keeps pace once frontline Ranged Defense reaches `4–5` at high levels (see [[Open Questions]] and [[Not in This Version#Shelved 0.14.0 Spells|Not in This Version]]).

### Shatterburst

*Status: Exploratory (Tier 3 Area Blasts sidegrade; revised after simulation review); Numbers placeholder (3 actions, 3 base/action, 2d8 + 2 + STAT, Piercing 2, band 3, 3×3 area)*

*Evocation ([[Abilities#Area Blasts|Area Blasts]], Tier 3) · **2H** · **3 actions** · **3 base/action** (12 spent at esc 0) · **Ranged, band 3, 3×3 area** · **Ranged Defense** · **Piercing 2***

Roll **2d8 + 2 + STAT** thunder damage once against every creature (including allies) in a 3×3-square area centered on a target square. Ignores 2 points of armor; measure cover from the center square. Any creature that loses at least 1 HP is pushed **1 square** directly away from the center square ([[Forced Movement]]; the center creature is pushed in a direction of your choice).

> [!note] Intent
> `1 SP` anti-armor and formation-breaking sidegrade to [[#Fireball]]: gives up one range band (`band 3` vs `band 4`) and `1.5` raw average damage (`15.0` vs `16.5` at `STAT 4`) in exchange for `Piercing 2` and a 1-square outward push on HP loss—pulling ahead of [[#Fireball]] against Medium/Heavy Armor (`Armor 2–3`) and punishing tight defensive formations.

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

### Spellbreak

*Status: Exploratory (Tier 2 reactive spell counter; revised after simulation review); Numbers placeholder (1 action, 4 base, Range 6, +2 Defense)*

*Abjuration ([[Abilities#Aegis|Aegis]], Tier 2) · **1H** · **1 action (Reaction)** · **4 base** · **Range 6 (to caster or any target / AoE center)** · **No OA***

When an enemy you can see declares an offensive spell and either the **caster** or **any target or AoE center** of that spell is within **6 squares** of you (with line of sight), react before it resolves: every creature targeted by or caught in that spell gains **+2 Defense** (Melee, Ranged, or Mental, matching the spell) against that spell.

> [!note] Intent
> Reactive counter-magic that blunts enemy bursts—especially multi-target AoEs—without binary 5e-style full negation. Measuring `Range 6` to either the enemy caster or where the spell lands lets an Abjurer reliably intercept backline `band 4` spells aimed at the party while keeping a meaningful positioning tether.

### Force Wall

*Status: Exploratory (Tier 3 destructible battlefield barrier; revised after simulation review); Numbers placeholder (2 actions, 1 base/action, Sustain 4, Range 5, 24 HP, Armor 3)*

*Abjuration ([[Abilities#Barriers|Barriers]], Tier 3) · **2H** · **2 actions** · **1 base/action** (3 spent at esc 0) · **Sustain 4** · **Range 5, 3-square straight line***

Create a shimmering wall of force occupying up to 3 connected empty squares in a straight line (orthogonal or diagonal) within Range 5. While sustained, the wall blocks movement and grants **full cover** across its squares. Attacks against the wall face **0 Defense**; the wall has **24 HP** and **Armor 3**, and is **immune to critical hits** (weapon critical dice do not double damage or ignore its armor; innate weapon Piercing still applies). Reducing it to 0 HP shatters it early (your Sustain held stamina becomes returning stamina as usual).

> [!note] Intent
> Destructible tactical terrain control that buys turns in chokepoints without invincible shutdowns. Making barriers immune to critical hits at `24 HP, Armor 3, Sustain 4` (`7` upfront) ensures breaking through costs enemies a committed 3-step heavy swing or two separate attacks instead of shattering to one casual swing.
>
> **Open:** Whether damage spells can also target barriers alongside weapon attacks (see [[Open Questions]]).

### Abjuration Utility Spells

*Status: Exploratory (1 SP each with any Abjuration category); Detect Magic may later move or cross-list into Divination*

- **Alarm** *(1H)*: Ward a doorway or small area to alert you audibly or mentally when a creature crosses it.
- **Arcane Lock** *(1H)*: Magically reinforce a door, chest, or latch, raising the [[Skill Checks|skill-check]] DC to force or pick it.
- **Detect Magic** *(1H · Sustain 1)*: While sustained, sense the presence and general school of nearby active magic.

---

## Cleric — Benediction

### Bless

*Status: Exploratory (Tier 1 multi-target damage & Mental Defense buff; revised after simulation review); Numbers placeholder (1 action, 2 base, Sustain 3 + 1/extra target, +STAT [min +2] damage, +1 Mental Defense, Range 4)*

*Benediction ([[Abilities#Basic Blessings|Basic Blessings]], Tier 1) · **1H** · **1 action** · **2 base** · **Sustain 3 (+1 per extra target)** · **Range 4 (up to `1 + odd STAT` targets)***

Bless yourself and/or willing allies within Range 4—up to **1 + your odd STAT** targets (`1` at `STAT 0`, `2` at `STAT 1–2`, `3` at `STAT 3–4`, `4` at `STAT 5–6`), increasing Sustain by `+1` per target beyond the first (`3 / 4 / 5 / 6` held stamina). While sustained, each blessed creature adds **+STAT (minimum +2)** damage once per attack (to the total of a melee attack, ranged shot, or damage spell) and gains **+1 Mental Defense**.

> [!note] Intent
> Iconic Cleric sustained party buff whose `+STAT (minimum +2)` bonus stays relevant as Defense climbs (`+2` at L1 → `+4` at L20 → `+6` at L60) without per-step multiplication or extra tracking, trading real Sustain hold commitment (`3–6` held stamina) and vulnerability to hold breaks for steady offensive and Mental Defense pressure across allies.

### Benediction Utility Spells

*Status: Exploratory (1 SP each with any Benediction category); Mending may later move or cross-list into Transmutation*

- **Purify Food and Drink** *(1H)*: Cleanse non-magical poison, rot, or spoilage from food and water within reach.
- **Comfort the Dying** *(1H)*: Soothe a wounded or dying creature, granting **+2** to rolls made to [[Dying and Death#Helping the Dying|help a dying creature]] (does not restore HP).
- **Mending** *(2H)*: Repair a small tear, snap, or crack in an ordinary mundane object.

---

## Cleric — Judgment

### Compel Step

*Status: Exploratory (Tier 1 Mental Defense positioning benchmark); Numbers placeholder (1 action, 4 base, 1d8 + 2 + STAT, Range 4)*

*Judgment ([[Abilities#Words of Command|Words of Command]], Tier 1) · **1H** · **1 action** · **4 base** · **Range 4** · **Mental Defense***

Roll **1d8 + 2 + STAT** mental force. Apply the highest threshold reached by the unblocked total (after any mental armor, including grazing leaks):
- **1–2:** move the target **1 square** ([[Forced Movement]], any legal direction you choose).
- **3–4:** move the target **2 squares** ([[Forced Movement]]).
- **5+:** the target immediately steps **1 square** in a direction you choose, **provoking [[Opportunity Attacks]]** as normal (cannot force it into an immediately lethal hazard).

> [!note] Intent
> Benchmark test case for [[Defenses#Mental Defense|Mental Defense]] (`3 + even Will`, `0` default armor) with graduated thresholds that naturally engage all three tiers—pulling archers out of cover, breaking formations, or triggering ally opportunity attacks on high unblocked totals without binary stun-locks.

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
