---
up: "[[Playtest Packet]]"
prev: "[[Drawing Weapons]]"
next: "[[Attributes]]"
---
# Conditions and Control Effects

*Status: Locked (principle); Exploratory (conditions); TODO (control effects and grappling)*

Anything that takes away a character's agency (grapples, holds, charms, paralysis) must be **progressive and resistible with stamina**. It should never be an instant, all-or-nothing save.
- **Control effects and grappling:** **TODO** ([[Spells#Bind Person|Bind Person]] is the first exploratory progressive, stamina-resistible control effect in 0.14.0, self-described on its spell card while playtested).

## Conditions

### Incapacitated

You are incapacitated whenever your HP is **0 or below** (unless an ability such as [[Abilities#Last Stand|Last Stand]] or [[Abilities#Unbroken|Unbroken]] lowers that threshold), or whenever your maximum stamina reaches **0**, and once incapacitated you stay that way until rest brings you back to 1 HP or more (see [[Dying and Death]] and [[Rest and Healing]]).
- You can't move, take actions, block, spend stamina, set holds, make opportunity attacks, or recover stamina at the end of your turn.
- Any active holds you had end immediately, turning their held stamina into returning stamina (see [[Holds]]).
- You don't threaten squares, and (for now) you don't block squares (see [[Free Movement]]).
- Your **maximum stamina** formula (`max(0, 4 + current HP + round(Level / 5))`) continues dropping by 1 per HP lost even below 0 HP (see [[Stamina]]).

### Dying

You gain the dying condition when damage (or HP loss) drops you **below 0 HP**, or when you take damage while stabilized below 0 HP (see [[Dying and Death]]).
- Dying normally includes **[[#Incapacitated|Incapacitated]]** (unless an ability lowers your incapacitation threshold and you choose to stay active).
- At the start of each of your turns, make a dying roll (`2d12 + STR`): below `10 + (−HP)` lose 1 HP; `10 + (−HP)` to `16 + (−HP)` no change; `17 + (−HP)` or more stabilizes you and ends the dying condition (you remain at your current negative HP, and stay incapacitated if you were incapacitated).
- You die if your HP reaches **−your maximum HP**.

*(**Prone** is currently shelved while its stand-up initiative issue is resolved; see [[Not in This Version#Prone (Shelved 0.13.5)|Not in This Version]] and [[Open Questions#Prone (Shelved)|Open Questions]].)*
