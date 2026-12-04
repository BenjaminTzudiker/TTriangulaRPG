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

### Prone

Lying on the ground.
- **Stamina surcharge (+1):** every **melee attack step** (including **opportunity attacks**, where the +1 counts toward your opportunity attack cap), **ranged shot**, **aim step**, **spell**, and **block** (perfect, grazing, or paid through abilities such as **Poised Guard**) costs **+1 stamina**, on top of normal escalation and armor Strength-shortfall penalties.
- **Ranged Defense (+1):** you gain **+1 Ranged Defense** against ranged attacks (see [[Ranged Defense]]). It doesn't stack with the +1 for diving in reaction to a shot: against a shot you dive in reaction to, you get +1 in all (see [[Cover]]).
- **Crawling:** moving while prone costs **2 squares of movement** per square moved (free movement or dashes).
- **Standing up (ending Prone):** spend **2 squares of movement** (not doubled) at any point you're allowed to move—on your turn (using free movement or dashes) or off-turn (in a dash phase or ranged reaction by dashing). You can combine dashes in one move to pay the 2 squares (so an Agility 0 creature, whose dashes give 1 square each, must buy 2 dashes to stand up in a dash phase—and can't stand up during a ranged reaction, which is capped at 1 dash).
- **Dropping prone:** free at any point on your turn (in place or during a move). Outside your turn (in a dash phase or ranged dive reaction; see [[Dash]] and [[Cover]]), you must **dash** to drop prone—either during a dash that moves you (for no extra cost beyond the dash), or by spending 1 dash to drop prone in place.
