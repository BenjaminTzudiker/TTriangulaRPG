---
up: "[[Playtest Packet]]"
prev: "[[Attack Procedure]]"
next: "[[Weapons]]"
---
# Dying and Death

*Status: Numbers placeholder; Exploratory (dying thresholds, helping the dying)*

0 HP is meant to be deadly, dangerous and impactful: clearly worse than being knocked out.

**At 0 HP or below,** you're normally **[[Conditions and Control Effects#Incapacitated|incapacitated]]** (unless an ability such as [[Abilities#Last Stand|Last Stand]] or [[Abilities#Unbroken|Unbroken]] lowers your incapacitation threshold and your maximum stamina stays above 0), and once incapacitated you stay that way until rest brings you back to 1 HP or more (see [[Rest and Healing]]). At exactly 0 HP you're not dying.

**Taking damage (or spending HP) that puts you below 0 HP** gives you the **[[Conditions and Control Effects#Dying|dying]]** condition (which normally includes incapacitated unless an ability lets you remain active at that HP).
- **Death:** you die at **−your maximum HP** (for example, −12 HP if your maximum HP is 12).
- **More damage:** taking damage while dying lowers your HP as normal; if it reaches −your maximum HP, you die immediately.
- **Dying roll:** at the start of each of your turns while dying, roll **2d12 + Strength** (even if an ability lets you remain active below 0 HP).

  | Roll | Result |
  |---|---|
  | Below 10 + (−HP) | Lose **1 HP** (bleeding out). If this reaches −your maximum HP, you die. |
  | 10 + (−HP) to 16 + (−HP) | No change (still dying, no HP lost). |
  | 17 + (−HP) or more | **Stabilized** (the dying condition ends). |

- **Stabilized:** rolling 17 + (−HP) or more on your own, or succeeding with an ally's help (see [[#Helping the Dying|Helping the Dying]]), ends the dying condition.
  - You stay at your current negative HP (and stay incapacitated if you were incapacitated), and you stop rolling.
- **Damaged while stabilized:** taking damage while stabilized below 0 HP lowers your HP as normal and makes you **dying** again (unless it reaches −your maximum HP and kills you).
- **When the fight ends:** if anyone is still dying, keep taking turns in initiative order until everyone is stabilized or dead, so the dying rolls continue. Allies who aren't incapacitated can help them stabilize (see [[#Helping the Dying|Helping the Dying]]).

> [!example] Example: Dying
> A fighter with 12 maximum HP and Strength 2 dies at −12 HP.
> 1. At 3 HP, the fighter takes 5 damage: now at **−2 HP** and **dying**.
> 2. At the start of its next turn, it rolls 2d12 + 2 and gets 10 (below 10 + 2 = 12): it loses 1 HP and drops to **−3 HP**.
> 3. It takes 3 more damage: now at **−6 HP**.
> 4. On its next turn, it rolls 19 (within 16–22 for −6 HP): no change.
> 5. An ally tends it and stabilizes it (see below). It stays incapacitated at **−6 HP** and stops rolling.
> 6. If it later takes 1 damage, it drops to **−7 HP** and is **dying** again.

## Helping the Dying

As an **action** with a base cost of **5**, you can tend a **dying** creature within 1 square of you. It costs 5 + your escalation (see [[Actions and Escalation]]). Roll **2d12 + Intelligence**. If you roll at least **12 + (−HP)**, the creature **stabilizes immediately** (the dying condition ends; it stays incapacitated at its negative HP).

> [!example] Example: Helping the Dying
> Your ally is dying at −3 HP, and you're next to it with Intelligence 1. You haven't taken an action this turn, so tending it costs 5. You roll 2d12 + 1 and need 15 or more (12 + 3). On a 16, your ally stabilizes immediately. If you fail and try again this turn, it costs 6.
