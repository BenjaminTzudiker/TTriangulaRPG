---
up: "[[Playtest Packet]]"
prev: "[[Drawing Weapons]]"
next: "[[Attributes]]"
---
# Conditions and Control Effects

*Status: Locked (principle); Exploratory (conditions); TODO (control effects and grappling)*

Anything that takes away a character's agency (grapples, holds, charms, paralysis) must be **progressive and resistible with stamina**. It should never be an instant, all-or-nothing save.
- **Control effects and grappling:** **TODO**.

## Conditions

### Incapacitated

You are incapacitated whenever your HP is **0 or below**, until rest brings you back to 1 HP or more (see [[Dying and Death]] and [[Rest and Healing]]).
- You can't move, take actions, block, spend stamina, set holds, make opportunity attacks, or recover stamina at the end of your turn.
- Any active holds you had end immediately, turning their held stamina into returning stamina (see [[Holds]]).
- You don't threaten squares, and (for now) you don't block squares (see [[Free Movement]]).
- Your **maximum stamina** formula (`4 + current HP + round(Level / 5)`) floors its HP term at **0** below 0 HP (see [[Stamina]]).

### Dying

You gain the dying condition when damage drops you **below 0 HP**, or when you take damage while stabilized below 0 HP (see [[Dying and Death]]).
- Dying includes **[[#Incapacitated|Incapacitated]]**.
- At the start of each of your turns, make a dying roll (`2d12 + STR`): below `10 + (−HP)` lose 1 HP; `10 + (−HP)` to `16 + (−HP)` no change; `17 + (−HP)` or more stabilizes you and ends the dying condition (you remain incapacitated at your current negative HP).
- You die if your HP reaches **−your maximum HP**.

*(**Prone** is currently shelved while its stand-up initiative issue is resolved; see [[Not in This Version#Prone (Shelved 0.13.5)|Not in This Version]] and [[Open Questions#Prone (Shelved)|Open Questions]].)*
