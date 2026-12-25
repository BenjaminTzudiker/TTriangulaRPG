---
up: "[[Playtest Packet]]"
prev: "[[Running the Game]]"
next: "[[Defined Terms]]"
---
# Quick Reference

## Attack Sequence

*Restates [[Attack Procedure]], [[Ranged Attacks]], [[Aim]], [[Range Bands]], [[Cover]], [[Blocking]], [[Armor]], [[Critical Hits]], [[Opportunity Attacks]] and [[Magic]].*

**Melee:** Declare target → declare steps and pay → roll → target reacts (draw a weapon) → blocks → armor (less Piercing and critical dice) → +1 per critical die if any damage is left → lose HP

**Ranged (weapon shots and ranged spells):** Declare target or area (if you're in an enemy's reach, its opportunity attacks come now, before you pay) → pay or cancel → buy aim (attacks that use Aim) → roll & range penalty → targets react (dive, close in, draw a weapon) → blocks → armor (if applicable, less Piercing and critical dice) → aim limit (attacks that use Aim) → +1 per critical die if any damage is left → apply HP loss or effect

## Stamina Costs

*Restates [[Melee Attacks]], [[Actions and Escalation]], [[Ranged Attacks]], [[Aim]], [[Dash]], [[Opportunity Attacks]], [[Holds]], [[Dying and Death]], [[Blocking]], [[Drawing Weapons]], [[Shields]], [[Armor]] and [[Magic]].*

**Escalation:** +1 per action you've taken since your last turn ended. It resets when your turn ends. Wearing armor below its Strength requirement adds +1 stamina to every action per point of Strength short (see [[Armor]]).

| What | Cost | An action? |
|---|---|---|
| Melee attack step | Weapon base + escalation (unarmed: base 1, requires a free hand) | Yes |
| Ranged shot | Shot cost + escalation (includes one free aim die) | Yes |
| Aim step | 1 + escalation (on a spell, counts as a spell action for armor casting surcharge) | Yes |
| Spell action | Spell base + escalation (+1 / +2 / +3 per action in light / medium / heavy armor); ongoing spells also hold Sustain stamina, with `+2` per extra sustained spell (`+0 / +2 / +6 / +12`; see [[Magic]]) | Yes |
| Dash | 1 + escalation (2 + escalation in medium armor, 3 + escalation in heavy armor) | Yes |
| Help the dying | 5 + escalation | Yes |
| Draw a normal weapon (outside your turn) | Weapon base + escalation (only if you haven't attacked, shot or cast since turn start) | Yes |
| Draw a quick-draw weapon (after acting or off-turn) | 1 + escalation | Yes |
| Equip / remove a shield (on your turn) | 5 + escalation / 1 + escalation | Yes |
| Opportunity attack | Weapon base, +1 per earlier step of that attack. At most 1 + 1 per odd Finesse, plus any stamina you hold on the target (unarmed: paid only from stamina you hold on the target) | No |
| Avoid an opportunity attack | 1 per enemy, per square; 1 + the stamina it holds on you for the first square, if it holds you | No |
| Hold | Ready stamina placed on enemies at the end of your turn, before you recover; held or returning stamina returns at the end of your next turn | No |
| Perfect block | 1, 2, 3… within one attack | No; resets every attack |
| Grazing block | 1 | No |

## Triangular Numbers

*Restates [[Blocking]] and [[Costs]].*

The running totals for perfect blocks, attribute costs and skill ranks.

| N | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Total | 1 | 3 | 6 | 10 | 15 | 21 | 28 | 36 | 45 | 55 |

## Attribute Bonus Table

*Restates [[Odd and Even Values]], [[Strength]], [[Agility]], [[Finesse]], [[Intelligence]], [[Cunning]], [[Will]], [[Armor]] and [[Starting Combat and Turn Structure]].*

| Value | Odd-value bonuses | Even-value bonuses |
|---:|---:|---:|
| 0 | 0 | 0 |
| 1 | 1 | 0 |
| 2 | 1 | 1 |
| 3 | 2 | 1 |
| 4 | 2 | 2 |
| 5 | 3 | 2 |
| 6 | 3 | 3 |

**What each column means:**
- **Odd-value bonuses:**
  - Strength: +1 HP recovered per night.
  - Agility: free movement squares, squares per dash.
  - Finesse: targeted physical/damage critical range (not AoE damage spells or mental attacks), squares of band width on range-band attacks, opportunity attack cap.
  - Intelligence: exempts 1 non-core Keystone per odd value from escalating Keystone costs (see [[Intelligence]]).
  - Will: hold resilience (single attacks dealing HP no greater than this don't end holds).
  - Cunning: mental critical range (see [[Critical Hits]]).
- **Even-value bonuses:**
  - Strength: +2 maximum HP each (and unlocks Agility's defense bonus in medium and heavy armor; see [[Armor]]).
  - Agility: Melee and Ranged Defense. In medium armor, capped at your even Strength bonuses; in heavy armor, capped at one less than your even Strength bonuses (minimum 0; see [[Armor]]).
  - Finesse: Melee Defense while wielding a melee weapon. Armor doesn't change this.
  - Intelligence: extra Ability Points on a level schedule (see [[Intelligence]]).
  - Will: Mental Defense, starting from base 3 (see [[Defenses#Mental Defense|Mental Defense]]).
- **Every point:** Strength adds 1 to the dying roll; Cunning adds 1 to initiative; Intelligence adds 1 to the roll to help the dying.
- **Initiative ties:** the higher Agility + Cunning goes first.

## Critical Range Table

*Restates [[Critical Hits]], [[Finesse]], and [[Cunning]]. Use **Finesse** for targeted physical/damage attacks (AoE damage spells crit on natural maximum only) and **Cunning** for mental attacks.*

| Die | Stat 0 | Stat 1–2 | Stat 3–4 | Stat 5–6 |
|---|---|---|---|---|
| d4 | 4 | 3–4 | 2–4 | Always |
| d6 | 6 | 5–6 | 4–6 | 3–6 |
| d8 | 8 | 7–8 | 6–8 | 5–8 |
| d10 | 10 | 9–10 | 8–10 | 7–10 |
| d12 | 12 | 11–12 | 10–12 | 9–12 |
