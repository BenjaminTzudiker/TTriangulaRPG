---
up: "[[Playtest Packet]]"
prev: "[[Critical Hits]]"
next: "[[Dying and Death]]"
---
# Attack Procedure

*Status: Locked (offense before defense); Mechanism open (exact steps)*

This is the whole sequence for one attack—melee, ranged, or spell (see [[Melee Attacks]], [[Ranged Attacks]] and [[Magic]]). All offensive steps come before any defensive step.

**Offense**
1. Declare the target (or area). If a ranged attack or two-handed spell provokes opportunity attacks, resolve them before paying (see [[Opportunity Attacks#Triggers|Triggers]]).
2. Declare your commitment (attack steps, shot and aim steps, or spell actions) and pay the stamina (including any Sustain held stamina).
3. Roll and add up the total (applying any range penalty; see [[Range Bands]]). Note any critical dice (see [[Critical Hits]]).

**Defense**

4. Reactions, such as diving for cover or out of an area effect (see [[Cover]]), drawing a weapon (see [[Drawing Weapons]]), or reactive abilities and spells.
5. Declare perfect and grazing blocks against the attack's defense (Melee, Ranged, or Mental; see [[Defenses]]).

**Resolution**

6. Armor reduces what's left (if armor applies to that defense; see [[Armor]] and [[Defenses]]). Each critical die and each point of Piercing ignores 1 armor (see [[Weapons#Weapon Properties|Weapon Properties]]).
7. If the attack uses Aim (bows, thrown weapons, and spells that use Aim), the aim limit caps what's left at the attack's damage roll (see [[Aim]]).
8. If any damage or mental force is left, add 1 for each critical die.
9. Apply the result: for damage attacks, the defender loses that much HP; for mental or other non-damage effects, apply what the effect specifies for the remaining unblocked total.

> [!example] Example: Melee Attack
> A fighter (STR 2, FIN 1) attacks an orc with a one-handed longsword: base cost 2, damage 1d8 + 2 + STR + FIN.
>
> **The attack.** It's the fighter's first action this turn, and they commit two steps: 2 + 3 = **5 stamina**. They roll 6 and 3. That's (6 + 5) + (3 + 5) = **19 damage**, with no critical dice. With FIN 1, the fighter's d8 would be critical on a 7 or 8.
>
> **The defense.** The orc has Melee Defense 5 and armor 1. Some of its options:
>
> | Blocks | Stamina | Through blocks | After armor |
> |---|---:|---:|---:|
> | 4 perfect | 1 + 2 + 3 + 4 = 10 | 0 | 0 |
> | 3 perfect + 1 grazing | 6 + 1 = 7 | 1 (leak) | 0 |
> | 2 perfect + 2 grazing | 3 + 2 = 5 | 2 (leaks) | 1 |
> | 2 perfect + 1 grazing | 3 + 1 = 4 | 4 + 1 leak = 5 | 4 |
>
> **With a critical die.** Suppose the first die had rolled 7 instead: (7 + 5) + (3 + 5) = **20 damage**, with one critical die. The orc's armor counts as 0 against this attack. Four perfect blocks still stop all of it, so the critical die adds nothing. Two perfect and two grazing blocks let the 2 leaks through: 2 + 1 = **3 HP**.
>
> **Attacking again.** If the fighter attacks again this turn, their steps cost 2 + 2 = 4, then 2 + 3 = 5. The orc's perfect blocks start at 1 again.
