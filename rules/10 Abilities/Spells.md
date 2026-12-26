---
up: "[[Playtest Packet]]"
prev: "[[Abilities]]"
next: "[[Skill Checks]]"
---
# Spells

*Status: Exploratory (Wizard Tiers 1–2 starter spell list, costs, and school placement); Numbers placeholder (all dice, ranges, and stamina numbers)*

> [!note] Status and tuning
> These are the **12 active exploratory combat spells** (plus **9 utility spells**) for **Wizard** Tiers 1–2 across four schools—**Evocation**, **Conjuration**, **Abjuration**, and **Enchantment** (covering compulsions, mental disruption, and illusions/glamours)—with one primary combat spell per category. **Cleric**, Tiers 3–6 spells, and `1 SP` combat sidegrades are shelved in [[Not in This Version#Shelved 0.14.0 Spells|Not in This Version]] while 0.14.0 playtests the core magic loop. All numbers remain placeholders pending simulation and playtesting.

Spells follow the generalized combat procedures in [[Attack Procedure]], [[Ranged Attacks]], [[Range Bands]], [[Cover]], [[Defenses]], [[Blocking]], [[Critical Hits]], [[Opportunity Attacks]], and [[Magic]]. Each entry lists only its specific stats and exceptions:
- **`STAT`:** your casting attribute for the class tree you cast the spell from ([[Intelligence]] for Wizard; see [[Core Abilities]]). Riders keyed to a specific attribute name that attribute explicitly.
- **Actions & base cost:** multi-action spells list a per-action base cost (`base/action`), so each action pays `base + escalation` (plus the [[Armor]] casting surcharge) identically to melee attack steps. The unarmored, escalation-0 spent total is shown in parentheses.
- **Implied defaults:** Melee and Ranged Defense allow physical armor; Mental Defense has no physical armor by default (uses mental armor from [[Abilities#Iron Mind|Iron Mind]], [[Abilities#Clear Mind|Clear Mind]], and [[Abilities#Guarded Mind|Guarded Mind]]); ranged and two-handed spells provoke [[Opportunity Attacks]] in melee reach while Self and reaction spells do not; range-band spells (`band N`) apply [[Range Bands]] (widened by odd [[Finesse]]) and allow 1-dash dives; **targeted damage spells** widen critical range on odd [[Finesse]], **area-of-effect damage spells** crit only on natural maximum, and **mental attacks** widen critical range on odd [[Cunning]] (see [[Critical Hits]]); ranged spells do not use [[Aim]] unless stated otherwise.

## Quick Reference Table

| Spell | School / Category | Hands | Cost | Range / Area | Defense | Summary |
|---|---|---|---|---|---|---|
| [[#Fire Bolt]] | Evocation · Basic Blasts (T1) | 1H | 2 actions (1 base/act; 3 at esc 0) + Aim | Ranged, band 2 | Ranged | `1d8 + STAT`, uses [[Aim]] (targeted) |
| [[#Burning Hands]] | Evocation · Close AoE (T1) | 2H | 2 actions (2 base/act; 5 at esc 0) | Cone 3 | Ranged | `2d6 + STAT` (hits allies; natural-max crits) |
| [[#Fireball]] | Evocation · Area Blasts (T2) | 2H | 3 actions (3 base/act; 12 at esc 0) | Ranged, band 4, 3×3 | Ranged | `3d6 + 2 + STAT` (hits allies; natural-max crits) |
| [[#Flicker]] | Conjuration · Phase Steps (T1) | 1H | 1 action (2 base) | Self (up to 2 sq) | — | No OA (respects Holds); teleport up to 2 sq |
| [[#Stone Pillar]] | Conjuration · Conjured Terrain (T1) | 1H | 1 action (3 base, Sustain 3) | Range 4, 1 sq | — | Blocks movement & full cover; 12 HP, Armor 2, no crits |
| [[#Misty Step]] | Conjuration · Dimensional Step (T2) | 1H | 1 action (4 base) | Self (up to 4 sq) | — | No OA (respects Holds); teleport up to 4 sq; +0 esc once/turn |
| [[#Arcane Shield]] | Abjuration · Reactive Wards (T1) | 1H | 1 action (Step-4 reaction; 2 base) | Self | — | `+2` Melee or Ranged Def vs. that attack (no stack w/ Projected Shield) |
| [[#Mage Ward]] | Abjuration · Sustained Wards (T1) | 1H | 1 action (1 base, Sustain 3) | Self | — | No OA; Physical Armor is at least 1 |
| [[#Projected Shield]] | Abjuration · Aegis (T2) | 1H | 2 actions (Step-4 reaction; 2 base/act; 5 at esc 0) | Range `2 + Will` (Self or ally) | — | `+2` Melee or Ranged Def vs. that attack (no stack w/ Arcane Shield) |
| [[#Compel Step]] | Enchantment · Words of Command (T1) | 1H | 1 action (4 base) | Range 4 | Mental | `1d8 + 2 + STAT` → `1`: push 1 / `2–3`: push 2 / `4+`: OA step 1 |
| [[#Rebuke]] | Enchantment · Phantasms (T1) | 1H | 1 action (4 base) | Range 4 | Mental | `1d8 + 2 + STAT` → `1`: +1 esc / `2–3`: +2 & break / `4+`: +3 & break |
| [[#Bind Person]] | Enchantment · Bindings (T2) | 2H | 2 actions (3 base/act; 7 at esc 0; Sustain 3) | Range `4 + odd Will` | Mental | `2d6 + 2 + STAT` → `Bind` track (max 12; `−3`/turn) |

---

## Wizard — Evocation

### Fire Bolt

*Status: Exploratory (Aim-based ranged spell blast); Numbers placeholder (2 actions, 1 base/action, 1d8 + STAT, band 2, uses Aim)*

*Evocation ([[Abilities#Basic Blasts|Basic Blasts]], Tier 1) · **1H** · **2 actions** · **1 base/action** (3 spent at esc 0) · **Uses [[Aim]]** · **Ranged, band 2** · **Ranged Defense***

Deals **1d8 + STAT** fire damage and uses standard [[Aim]]: includes **1 free 1d6 aim die**, optional **aim steps** (1 base/step; each aim step is a spell action, paying escalation and any [[Armor]] casting surcharge), and an **aim limit** equal to its damage roll (**1d8 + STAT**, before critical bonuses). Odd [[Finesse]] widens both its range band and its 1d8 critical range (aim dice are never critical).

> [!note] Intent
> Follows the standard [[Aim]] ranged attack model (`1d8 + STAT` damage roll and aim limit, `1` free `1d6` aim die, optional `base 1` aim steps) instead of a separate variable-step blast model. Pricing the cast as `2` actions at `1 base/action` (`3` spent at escalation 0) keeps a lone undisturbed bolt cheap while taxing multi-bolt and high-aim burst turns (`6` with 1 aim, `10` with 2 aims or two plain casts), carried escalation from reactions or disruption, and armored casting (`+2 / +4 / +6` on the cast). At `band 2`, an unscreened target within `2` squares can close in to block with Melee Defense or walk into melee on its turn, while `3–4` squares pay range penalties—so Fire Bolt wants a frontline screen, hold, or [[#Stone Pillar]] to operate unpenalized at `2` squares, leaving open-field long-range sniping to `2H` `band 3+` bows while keeping an off-hand free (for example, for a dagger).

### Burning Hands

*Status: Exploratory (Tier 1 close AoE); Numbers placeholder (2 actions, 2 base/action, 2d6 + STAT, Cone 3)*

*Evocation ([[Abilities#Close AoE|Close AoE]], Tier 1) · **2H** · **2 actions** · **2 base/action** (5 spent at esc 0) · **Cone 3** · **Ranged Defense***

Roll **2d6 + STAT** fire damage once against every creature (including allies) in a 3-square cone starting from you. Measure cover from your square. As an area-of-effect damage spell, dice crit only on their **natural maximum** (`6`).

> [!note] Intent
> Early-tier short-range AoE calibrated against single-target [[#Fire Bolt]] (`5` spent, `2H`, close danger, `avg 9.0` at `STAT 2`) while pulling ahead against 2–3+ clustered foes and pressuring defenders to spend stamina diving or blocking.

### Fireball

*Status: Exploratory (Tier 2 AoE pacing benchmark); Numbers placeholder (3 actions, 3 base/action, 3d6 + 2 + STAT, band 4, 3×3 area)*

*Evocation ([[Abilities#Area Blasts|Area Blasts]], Tier 2) · **2H** · **3 actions** · **3 base/action** (12 spent at esc 0) · **Ranged, band 4, 3×3 area** · **Ranged Defense***

Roll **3d6 + 2 + STAT** fire damage once against every creature (including allies) in a 3×3-square area centered on a target square. Measure cover from the center square. Odd [[Finesse]] widens `band 4` range-band width, but as an area-of-effect damage spell, dice crit only on their **natural maximum** (`6`).

> [!note] Intent
> Benchmark test case for pure-spent heavy AoE pacing (`3 + 4 + 5 = 12` spent, zero extra stamina tracking): enforces an every-other-turn cadence at Level 10 (`16 → 4 → 9`), stays tight at Level 20 (`18 → 6 → 12 → 0`), sustains multiple consecutive rounds at higher levels, and pulls forward into Tier 2 so 0.14.0 can playtest heavy AoE right away. `3×3` geometry lets edge targets dive out for three-quarters cover in 1 square while center targets need 2+ dash distance.

---

## Wizard — Conjuration

### Flicker

*Status: Exploratory (Tier 1 short teleport); Numbers placeholder (1 action, 2 base, range 2)*

*Conjuration ([[Abilities#Phase Steps|Phase Steps]], Tier 1) · **1H** · **1 action** · **2 base** · **Self** · **No OA (respects Holds)***

**Teleport** up to **2 squares** to an empty square you can see (see [[Magic#Teleportation|Teleportation]]). Does not provoke standard movement or ranged/2H spell opportunity attacks, though enemies holding stamina on you within reach may still be paid off (held stamina only, no `+1` base) or strike first.

> [!note] Intent
> Cheap, action-costed repositioning step that lets Conjurers slip out of corners, past terrain, or into line of sight—and pairs naturally with [[Abilities#Conjuration Specialist|Conjuration Specialist]] (`2` base fits inside the `2 + INT` dash-phase budget even at `INT 0`).

### Stone Pillar

*Status: Exploratory (Tier 1 destructible terrain); Numbers placeholder (1 action, 3 base, Sustain 3, Range 4, 12 HP, Armor 2)*

*Conjuration ([[Abilities#Conjured Terrain|Conjured Terrain]], Tier 1) · **1H** · **1 action** · **3 base** · **Sustain 3** · **Range 4, 1 empty visible square***

Summon a solid 1-square stone pillar in an empty square you can see within Range 4. While sustained, the pillar blocks movement, diagonal corner-cutting/squeezing across its square, and line of sight, granting **full cover** across it. Attacks against the pillar face **0 Defense**; it has **12 HP** and **Armor 2**, and is **immune to critical hits** (innate weapon Piercing still applies). Reducing it to 0 HP shatters it early (its Sustain held stamina and any freed multi-sustain surcharge become returning stamina).

> [!note] Intent
> Tight 1-square tactical conjuration that creates instant cover or plugs a narrow gap at Tier 1—affordable in [[Abilities#Conjuration Specialist|Conjuration Specialist]] dash phases (`3` spent fits at `INT 1+`!) while small and fragile enough (`12 HP, Armor 2`) that a single committed swing can break it.

### Misty Step

*Status: Exploratory (Tier 2 escalation-free teleport); Numbers placeholder (1 action, 4 base, range 4, +0 esc once/turn)*

*Conjuration ([[Abilities#Dimensional Step|Dimensional Step]], Tier 2) · **1H** · **1 action** · **4 base** · **Self** · **No OA (respects Holds)***

**Teleport** up to **4 squares** to an empty square you can see (see [[Magic#Teleportation|Teleportation]]). **Once on your turn, casting Misty Step does not increase your escalation** (you still pay your current escalation and any armor surcharge). Casting it off-turn via [[Abilities#Conjuration Specialist|Conjuration Specialist]] raises your escalation by `+1` as normal.

> [!note] Intent
> Lateral mobility upgrade over [[#Flicker]] inspired by 5e's bonus-action teleport: pays a steeper flat stamina cost (`4` base) in exchange for `4`-square reach and not taxing subsequent actions on your turn with extra escalation.

---

## Wizard — Abjuration

### Arcane Shield

*Status: Exploratory (Step-4 reactive spell ward); Numbers placeholder (1 action, 2 base, +2 Defense)*

*Abjuration ([[Abilities#Reactive Wards|Reactive Wards]], Tier 1) · **1H** · **1 action (Step-4 reaction)** · **2 base** · **Self** · **No OA***

When you are targeted by a melee or ranged attack, after damage is rolled and before you declare blocks, gain **+2 Defense** (Melee or Ranged) against that attack. Does **not** stack with itself or with [[#Projected Shield]] (**at most once per attack** across both spells).

> [!note] Intent
> Gives unarmored Wizards a reactive Step-4 survival answer against heavy bursts (paralleling Rogue's [[Abilities#Slip Away|Slip Away]]) with zero pre-combat pre-buffing: paying `2` stamina + `+1` carried escalation is strong against a `12+` damage burst and unprofitable against a light poke. Limiting it to once per attack prevents stacking multiple casts to push Defense past intended bounds.

### Mage Ward

*Status: Exploratory (sustained unarmored Armor 1; Self-only pending Monk balance check); Numbers placeholder (1 action, 1 base, Sustain 3)*

*Abjuration ([[Abilities#Sustained Wards|Sustained Wards]], Tier 1) · **1H** · **1 action** · **1 base** · **Sustain 3** · **Self** · **No OA***

While sustained, your physical **Armor is at least 1** (does not stack with worn armor; applies to Melee and Ranged attacks as usual).

> [!note] Intent
> Iconic unarmored-caster ward that grants `0`-HP grazing blocks without letting heavy-armor multiclasses stack to `Armor 4`, and prevents free pre-combat pre-buffing by requiring `3` held stamina (at risk of breaking if holds shatter).
>
> **Open:** Kept **`Self` only** for now rather than `Self or adjacent`, because granting `Armor 1` (without worn-armor tags) to an unarmored Monk alongside `1`-held-stamina [[Core Abilities#Poised Guard|Poised Guard]] would meaningfully shift Monk's balance. Subject to change after playtesting.

### Projected Shield

*Status: Exploratory (Tier 2 projected Step-4 spell ward); Numbers placeholder (2 actions, 2 base/action, Range 2 + Will, +2 Defense)*

*Abjuration ([[Abilities#Aegis|Aegis]], Tier 2) · **1H** · **2 actions (Step-4 reaction)** · **2 base/action** (5 spent at esc 0) · **Range `2 + Will` (Self or visible ally)** · **No OA***

When you or a visible ally within **`2 + your [[Will]]`** squares is targeted by a melee or ranged attack, after damage is rolled and before blocks are declared, grant **+2 Defense** (Melee or Ranged) against that attack. Does **not** stack with itself or with [[#Arcane Shield]] (**at most once per attack** across both spells).

> [!note] Intent
> Replaces passive sustained `Warding Shell` (`+1` Defense—shelved in [[Not in This Version#Shelved 0.14.0 Spells|Not in This Version]]) with an active, zero-pre-cast clutch ally protector: paying `2` actions at `2 base/action` (`5` spent and `+2` escalation normal, or `4` spent and `+1`/`+0` escalation with [[Abilities#Abjuration Specialist|Abjuration Specialist]]) makes it unprofitable on routine hits against a healthy tank (`MD 5 → 7`) while turning into a dramatic save for fragile or drained allies—naturally curbing double-casting in a round, taxing armored dips twice, and giving `INT 3+` Abjuration Specialists a genuine `2`-action escalation-waiver payoff while keeping Tier 1 [[#Arcane Shield]] much cheaper for self-defense.
>
> **Open:** Watch Step-4 ally-reaction prompt frequency in group play, whether `Range 2 + Will` stays tight enough at mid-to-high Will, and whether `Projected Shield` (or a separate spell) should later cover Mental Defense.

---

## Wizard — Enchantment

### Compel Step

*Status: Exploratory (Tier 1 Mental Defense positioning benchmark); Numbers placeholder (1 action, 4 base, 1d8 + 2 + STAT, Range 4)*

*Enchantment ([[Abilities#Words of Command|Words of Command]], Tier 1) · **1H** · **1 action** · **4 base** · **Range 4** · **Mental Defense***

Roll **1d8 + 2 + STAT** mental force (odd [[Cunning]] widens critical range). Apply the highest threshold reached by the unblocked total (after any mental armor, including grazing leaks):
- **1:** move the target **1 square** ([[Forced Movement]], any legal direction you choose).
- **2–3:** move the target **2 squares** ([[Forced Movement]], any legal direction you choose).
- **4+:** the target immediately steps **1 square** in a legal direction you choose, **provoking [[Opportunity Attacks]]** as normal (cannot force it into an immediately lethal hazard).

> [!note] Intent
> Benchmark test case for [[Defenses#Mental Defense|Mental Defense]] (`3 + even Will`) using tightened `1 / 2–3 / 4+` thresholds so rational blocking engages all three tiers—pulling archers out of cover, breaking formations, or triggering ally opportunity attacks without binary stun-locks.

### Rebuke

*Status: Exploratory (Tier 1 Mental Defense disruptor; thresholds tightened); Numbers placeholder (1 action, 4 base, 1d8 + 2 + STAT, Range 4)*

*Enchantment ([[Abilities#Phantasms|Phantasms]], Tier 1) · **1H** · **1 action** · **4 base** · **Range 4** · **Mental Defense***

Roll **1d8 + 2 + STAT** mental force (odd [[Cunning]] widens critical range). Apply the highest threshold reached by the unblocked total (after any mental armor, including grazing leaks):
- **1:** target gains **+1 escalation**.
- **2–3:** target gains **+2 escalation**, and its **active holds and sustained spells end** into returning stamina.
- **4+:** target gains **+3 escalation**, and its **active holds and sustained spells end** into returning stamina.

> [!note] Intent
> Restored from simulation review with tightened `1 / 2–3 / 4+` thresholds (replacing the old `1–2 / 3–4 / 5+` spacing where rational blocking skipped the middle tier `0%` of the time) and clean scaling (`+1 / +2 / +3` escalation, breaking holds/sustains at `2+`).

### Bind Person

*Status: Exploratory (Tier 2 progressive stamina-resistible control spell); Numbers placeholder (2 actions, 3 base/act, Sustain 3, Range 4 + odd Will, 2d6 + 2 + STAT, Bind 1–4 / 5–9 / 10–12)*

*Enchantment ([[Abilities#Bindings|Bindings]], Tier 2) · **2H** · **2 actions** · **3 base/action** (7 spent at esc 0) · **Sustain 3** · **Range `4 + odd Will`** · **Mental Defense***

Roll **2d6 + 2 + STAT** mental force (odd [[Cunning]] widens critical range). The target gains **`Bind`** equal to the unblocked total (after any mental armor and blocks; maximum **`12`**).
- If cast fresh on an unbound target and the unblocked total is **`0`**, `Bind` does not apply and the spell takes **no Sustain hold**.
- Separate casters' `Bind` scores on the same creature **do not stack**: a strictly higher `Bind` replaces a lower `Bind`, ending the replaced caster's `Bind Person` sustain into returning stamina (a lower or equal `Bind` has no effect and takes no Sustain hold).

**Ongoing `Bind` effects** *(see [[Conditions and Control Effects]] for full condition definitions)*:
- **`Bind 1–4` ([[Conditions and Control Effects#Slowed|Slowed]]):** halve [[Free Movement]] (round half up); actions, dashes, blocks, OAs, and holds work normally.
- **`Bind 5–9` ([[Conditions and Control Effects#Restrained|Restrained]]):** no [[Free Movement]]; every **action**, **Melee or Ranged block** *(including ability-paid physical blocks; Mental blocks are unaffected)*, and **opportunity attack step** *(counting toward your OA cap)* costs **+1 stamina**. Opportunity attacks and holds are not automatically ended.
- **`Bind 10–12` ([[Conditions and Control Effects#Paralyzed|Paralyzed]]):** cannot move, take actions, make Opportunity Attacks, set holds (active holds and sustained spells end into returning stamina), **block Melee or Ranged attacks**, or **recover stamina at the end of its turn** *(returning stamina still returns at Step 1 of end-of-turn, and ready stamina can still pay for Mental Defense blocks)*.

**Tether, decay, and recasting:**
- Moving beyond `Range 4 + odd Will` or out of line of sight after `Bind` is applied **does not end the spell** (`Range 4 + odd Will` and line of sight are required only when casting).
- At the **start of each of your turns**, `Bind` on each target you are binding drops by **`3`** (minimum `0`). If you **end your turn (at Step 2, before recovery)** with a target's `Bind` at **`0`**, `Bind Person` on that target ends (returning its `Sustain 3` and any freed multi-sustain surcharge directly to ready stamina).
- While you are already sustaining `Bind Person` on a target, casting `Bind Person` on that same target again adds the new unblocked total to its current `Bind` (maximum `12`) and **reuses that spell's existing `Sustain 3` hold** instead of requiring a second Sustain.
- If your `Bind Person` sustain ends mid-round for any reason (holds broken, replaced, or going down), `Bind` from it immediately clears to `0`.

> [!note] Intent
> First exploratory progressive, stamina-resistible control spell answering [[Conditions and Control Effects]] using the universal [[Conditions and Control Effects#Slowed|Slowed]] → [[Conditions and Control Effects#Restrained|Restrained]] → [[Conditions and Control Effects#Paralyzed|Paralyzed]] ladder: `Bind 1–4` is a clean movement slow rather than an automatic hold-breaker or turn-ender, `Bind 5–9` taxes physical exertion (`+1` on actions, Melee/Ranged blocks, and OA steps) without making Mental Defense blocks harder to resist, and paralyzing a fresh target still takes a sustained back-and-forth (usually two casts) or overwhelming a drained target. Adding `+odd Will` to range gives Will a thematic tether rider without shrinking baseline `Range 4` at `Will 0`, and reusing `Sustain 3` on recasts avoids double-sustain bookkeeping during the caster's turn.
>
> **Open:** Watch whether permanent paralysis lockdowns on `0`-stamina targets feel tense or frustrating, and whether `−3` decay / `Bind 1–4 / 5–9 / 10–12` thresholds need tuning after playtesting.

---

## Utility Spells

*Status: Exploratory (1 SP each)*

Utility spells are non-combat/out-of-combat spells costing **1 Skill Point** each (see [[Magic]]):

**General Arcane (requires `Wizard Core` only):**
- **Prestidigitation** *(1H)*: minor harmless arcane tricks—clean or soil small objects, warm, chill, or flavor food or drink, produce tiny sparks or a brief breeze, or leave a fading arcane mark.
- **Detect Magic** *(1H · Sustain 1)*: while sustained, sense the presence and general school of nearby active magic *(counts toward multi-sustain escalation while sustained; may move to Divination if that school is added later)*.

**Evocation or Conjuration Tier 1 (requires any T1 Evocation or Conjuration category):**
- **Light** *(1H)*: touch an object or point to shed bright light in a radius of **2 + STAT** squares (and dim light for double that radius).

**Evocation Tier 1 (requires any T1 Evocation category):**
- **Flare** *(1H)*: launch a bright signal spark or ignite unattended dry flammables within **3 + STAT** squares.
- **Gust** *(1H)*: create a brief burst of wind to clear smoke or mist, snuff small flames, or nudge light unattended objects.

**Conjuration Tier 1 (requires any T1 Conjuration category):**
- **Mage Hand** *(1H)*: conjure a spectral floating hand within **3 + STAT** squares to carry, fetch, or manipulate light unattended objects (cannot attack, wield weapons or shields, or block squares).

**Abjuration Tier 1 (requires any T1 Abjuration category):**
- **Alarm** *(1H)*: ward a doorway or small area to alert you audibly or mentally when a creature crosses it.
- **Arcane Lock** *(1H)*: magically reinforce a door, chest, or latch, raising the [[Skill Checks|skill-check]] DC to force or pick it.

**Enchantment Tier 1 (requires any T1 Enchantment category):**
- **Minor Illusion** *(1H)*: create a small static visual figment (fitting within a 1-square cube) or faint phantom sound/voice within **3 + STAT** squares; physical contact or close inspection reveals it as unreal.
