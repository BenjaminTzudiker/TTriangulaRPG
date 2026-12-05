---
up: "[[Playtest Packet]]"
prev: "[[Dying and Death]]"
next: "[[Shields]]"
---
# Weapons

*Status: Numbers placeholder; the list is incomplete*

Weapons differ in how efficiently they turn stamina into damage.
- **Light weapons** are efficient at low commitment.
- **Heavy weapons** are efficient at high commitment.
- **Strength weapons** are a bit more stamina-efficient.

A weapon card lists its category, base stamina cost (a shot cost, for ranged weapons), hands, damage per step (or per shot), reach or band width, and any special properties.

## Weapon Table

| Weapon | Base cost | Damage per step / shot | Hands | Notes |
|---|---:|---|---|---|
| Dagger | 1 | 1d4 + 1 + (AGI or FIN) | One | Quick-draw; Thrown (shot cost 3, 1d4 + FIN, band width 1, Precise) |
| Shortsword | 1 | 1d6 + 1 + (AGI or FIN) | One | Quick-draw |
| Longsword | 2 | 1d10 + 2 + (STR or AGI) + FIN | Two | One-handed: 1d8 + 2 + STR + FIN (STR replaces AGI) |
| Rapier | 2 | 1d8 + 2 + AGI + FIN | One | |
| Javelin | 2 | 1d6 + 2 + STR + FIN | One | Thrown (shot cost 4, 1d8 + STR, band width 2) |
| Spear | 2 | 1d8 + 2 + STR + FIN | One or two | Reach: 1 extra square, only in two hands |
| Greatsword | 3 | 1d12 + 3 + 2×STR + FIN | Two | |
| Unarmed strike | 1 | 1 + STR | One free hand | Reach 1; doesn't grant melee-weapon [[Defenses]] |
| Shortbow | 3 per shot | 1d4 + FIN | Two | Band width 2; Precise |
| Longbow | 4 per shot | 1d8 + STR | Two | Band width 3; Strength 1 |
| Warbow | 6 per shot | 1d10 + STR | Two | Band width 4; Strength 3; Piercing 1 |
| Superheavy warbow | 8 per shot | 1d12 + STR | Two | Band width 5; Strength 5; Piercing 2. Provisional |

**Bows and thrown weapons:**
- A shot (including throwing a weapon) is an action, so it costs its shot cost + your escalation (see [[Actions and Escalation]]).
- Aim works as described in [[Aim]] (every shot includes one free aim die), and range as described in [[Range Bands]].
- Throwing a weapon you hold leaves that hand empty and counts as shooting for [[Drawing Weapons]].
- **Strength N** is a bow's Strength requirement. Each point of Strength you're short shortens its band width by 1 square.

**TODO:** confirm the hands for every weapon except the longsword and the spear.

**Draft weapons (TODO: base costs and details):** polearm 1d10 + 3×STR (reach 2); axe 1d10 + 2×STR (cleave). (The greataxe is temporarily removed in [[Not in This Version]] until heavy weapons have distinct identities.)

**Reach:** the grid uses 5 ft squares. Most small and medium weapons reach 1 square: the 8 squares around you, since a diagonal counts as 1 square.

## Unarmed Strikes

*Status: Exploratory (placeholder pending grappling and unarmed-style rules)*

Anyone with at least one **free hand** (an empty hand) can make melee attacks and [[Opportunity Attacks]] unarmed, threatening the 8 adjacent squares (reach 1).
- **Stats:** base cost **1**, damage **1 + STR** per step, reach **1**.
- **Opportunity attacks:** an unarmed opportunity attack must be paid **entirely from stamina you hold on that creature** (see [[Holds]]), unless an ability says otherwise. Without a hold on a creature, you can't make an unarmed opportunity attack against it, so it owes you nothing to avoid one (see [[Opportunity Attacks#Avoiding Opportunity Attacks|Avoiding Opportunity Attacks]]).
- **Free hand:** if both hands are occupied (for example, holding a two-handed bow or wielding a weapon and a shield), you can't make unarmed strikes and don't threaten squares with them. Carrying a one-handed item or only a shield leaves your other hand free.
- **Defense:** an unarmed strike doesn't count as wielding a melee weapon for [[Defenses#Melee Defense|Melee Defense]] (no +1 weapon bonus and no even-Finesse bonus, unless an ability says otherwise).

## Weapon Properties

- **Quick-draw** (daggers, shortswords): can still be drawn as an action (1 + escalation) after attacking, shooting or casting on your turn, or outside your turn, even if you've already attacked, shot or cast since your last turn started (see [[Drawing Weapons]]).
- **Thrown** (daggers, javelins): can be thrown one-handed as a ranged attack using the listed shot cost, damage, band width and properties, following the normal [[Ranged Attacks]] procedure (including one free aim die and [[Range Bands]]). Throwing a weapon leaves that hand empty and counts as shooting for [[Drawing Weapons]].
- **Piercing N:** the weapon ignores N armor. Critical dice ignore armor on top of this, but armor can't go below 0.
- **Hammer** (hammer-type weapons): Piercing 1. **TODO:** hammer stats.
- **Reach:** extends how far the weapon threatens.
- **Precise** (shortbows, thrown daggers): Finesse adds to the shot's total, but like aim it doesn't add to the wound directly. Instead, the aim limit for this weapon is the **higher of its damage die and your Finesse** (see [[Aim]]). So unblocked damage up to your Finesse reaches HP, as long as blocks and armor don't stop it.

> [!example] Example: A Precise Shot
> An archer with Finesse 4 shoots a shortbow: 1d4 + FIN plus the free aim die. They roll 1 on the d4 (not critical: at Finesse 4, a d4 crits on 2–4) and 3 on the aim die, for 1 + 4 + 3 = **8**. The target has no armor.
> - **The target blocks 4, leaving 4.** Without Precise, the aim limit would let only the d4's 1 through. With it, the limit is the higher of 1 and Finesse 4, so the target loses **4 HP**.
> - **The target blocks 6 instead, leaving 2.** The limit is still 4, but only 2 got through, so the target loses **2 HP**. Precise raises what can reach HP; it never adds damage past what blocks and armor let through.
