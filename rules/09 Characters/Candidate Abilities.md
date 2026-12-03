---
up: "[[Class Trees]]"
---
# Candidate Abilities

*Status: Exploratory*

> [!note] Placeholder drafts
> All abilities in this note are exploratory placeholders and taste anchors for future design. Don't micro-tune their numbers or add new supporting subsystems for them until playtesting tests the core combat loop.

Abilities being tried out before they're settled. Where each one sits is part of the candidate. A Tier 1 feature needs the tree's core ability, and a Tier N feature needs the tree's Tier N ability (see [[Class Trees]]). An ability listed in two trees can be bought through either. The earlier candidates are in [[Earlier Candidate Abilities]].

| Ability | Fighter | Rogue | Barbarian | Monk |
|---|---|---|---|---|
| [[#Great Weapon Training]] | Tier 1 | | | |
| [[#Interpose]] | Tier 1 | | | |
| [[#Battle-Ready]] | Tier 2 ability | | | |
| [[#Sweep]] | Tier 2 | | Tier 1 | |
| [[#Hard to Shake]] | Tier 2 | | | |
| [[#Intercept]] | Tier 2 | | | |
| [[#Steady Aim]] | Tier 2 | Tier 1 | | |
| [[#Stand Your Ground]] | Tier 3 ability | | | |
| [[#Hold the Line]] | Tier 3 | | | |
| [[#Unshaken]] | Tier 3 | | | |
| [[#Riposte]] | | Tier 1 | | Tier 2 |
| [[#Tumble]] | | Tier 1 | | Tier 1 |
| [[#Quick Hands]] | | Tier 2 ability | | |
| [[#Patient Opportunist]] | | Tier 2 | | |
| [[#Duck and Roll]] | | Tier 3 ability | | |
| [[#Martial Artist]] | | | | Tier 1 |
| [[#Many Hands]] | | | | Tier 1 |
| [[#Long Stride]] | | | Tier 2 | Tier 1 |
| [[#Ready Poise]] | | | | Tier 2 ability |
| [[#Deflect Missiles]] | | | | Tier 2 |
| [[#Release the Breath]] | | | | Tier 3 ability |
| [[#Brawler]] | | | Tier 1 | |
| [[#Shove]] | | | Tier 1 | Tier 2 |
| [[#Tear Free]] | | | Tier 2 ability | |
| [[#Cornered]] | | | Tier 3 ability | |
| [[#Drive Through]] | | | Tier 3 | |
| [[#Relentless Fury]] | | | Tier 3 | |

Each class's **Tier 2 ability** ([[#Battle-Ready]], [[#Quick Hands]], [[#Tear Free]], [[#Ready Poise]]) and **Tier 3 ability** ([[#Stand Your Ground]], [[#Duck and Roll]], [[#Cornered]], [[#Release the Breath]]) are the pieces you buy to reach those tiers, not standalone tier features.

## Great Weapon Training

**Where:** Fighter Tier 1.

Your heavy melee weapons, those with a base cost of 3, reach 1 square further.
- A greatsword or greataxe reaches 2 squares instead of 1.
- A heavy weapon that already has reach, such as a halberd that reaches 2, reaches 3.

Reach sets which squares you threaten, so this also widens your opportunity attacks and holds (see [[Opportunity Attacks]] and [[Holds]]).

## Interpose

**Where:** Fighter Tier 1.

While you're using a shield, when an ally next to you (one of the 8 squares around you) is targeted by a melee or ranged attack, after the attack is rolled (and, for a ranged attack, after your ally resolves any dash reaction) and before your ally declares blocks, you may take an **action** (base cost **1**, plus your escalation and any armor Strength-shortfall penalty; see [[Actions and Escalation]]) to give that ally your shield's defense bonus against that attack without removing your own shield bonus.
- Your shield's bonus follows the normal shield requirements: **+1 Melee Defense** if you have Strength 2 or more, or **+1 Ranged Defense** if you have Strength 1 or more (see [[Shields]]).
- Only one Interpose can apply to a given attack, and a creature can still benefit from only one shield at a time (so Interpose doesn't stack with a shield the ally already uses).

## Battle-Ready

**Where:** the Fighter's Tier 2 ability.

You may draw **any** weapon (or change a weapon's grip) after attacking, shooting or casting on your turn, or outside your turn (in a dash phase or in step 4, Reactions, of an attack against you; see [[Drawing Weapons]]).
- Drawing or changing grip this way is still an **action** costing the weapon's **base cost + your escalation** (plus any armor Strength-shortfall penalty; see [[Actions and Escalation]]).
- Shields still follow their normal on-turn equip and remove rules (see [[Shields]]).

## Sweep

**Where:** Fighter Tier 2 and Barbarian Tier 1.

With a heavy melee weapon (base cost 3), you can make the **first step** of a normal melee attack a **sweep** that swings across several squares in one arc. It is still part of that attack, not a separate ability.
- **Arc:** start at your primary target's square (within your reach) and sweep clockwise or counterclockwise through consecutive adjacent squares **at the same distance from you** (for example, along the 8-square ring 1 square away, or along the outer ring 2 squares away with a reach-2 weapon).
  - You can add at most **your Strength** extra squares (so none at Strength 0), and you can never sweep into the same square twice.
  - The sweep stops if it hits a wall or pillar.
  - Every creature in the swept squares—**enemies and allies alike**—is hit by the sweep.
- **Cost:** the step's usual cost, **+2 stamina for each extra square** in the sweep (whether empty or occupied). The extra stamina isn't an action.
- **Rolling:** roll the first step once. Each creature in the sweep blocks it separately, and its own armor applies.
- **Later steps** of the attack add to the total against your primary target alone. Every other creature hit by the sweep faces only the first step.

> [!example] Example: A Sweep
> ```text
> a b c
> . F A
> . d .
> ```
> F has Strength 2 and a greatsword (reach 1); a, b, c and d are enemies and A is an ally. F declares a 2-step attack with b as its primary target, making the first step a sweep of 2 extra squares clockwise: b → c → A would hit ally A, so F sweeps counterclockwise instead—b → a (1 extra square, +2 stamina). As F's first action, the two steps cost (3 + 2) + 4 = 9. Both a and b face the first step; b faces the second step too.
>
> With [[#Great Weapon Training]] (reach 2), F could instead start at a target 2 squares away and sweep up to 2 extra consecutive squares along that distance-2 ring.

## Hard to Shake

**Where:** Fighter Tier 2.

Your hold on a creature doesn't end when it leaves a square in your reach. Every square it leaves in your reach costs it 1 + the stamina you still hold on it to avoid your opportunity attack, and an opportunity attack you make there can still spend that held stamina.
- A hold still ends when you lose HP (see [[Holds#When a Hold Ends|When a Hold Ends]]).
- This only changes leaving. A hold that ends for another reason still ends.
- If the creature leaves your reach, the hold stays on it until your held stamina returns. If it returns and leaves a square in your reach again, it pays again.

## Intercept

**Where:** Fighter Tier 2. **Prerequisite:** [[#Interpose]].

When an ally isn't next to you and is targeted by a melee or ranged attack, after the attack is rolled (and, for a ranged attack, after your ally resolves any dash reaction; see [[Ranged Attacks#Procedure|Procedure]]) and before your ally declares blocks, you may **dash** one or more times if doing so puts you in a square next to that ally and lets you use [[#Interpose]] on them.
- **Part of the dash:** you pay for each dash as an action as usual (see [[Dash]]), and applying your shield's defense bonus with [[#Interpose]] happens as part of the final dash—it doesn't cost an extra action or extra stamina on top of the dash. All of Interpose's other rules still apply (one Interpose per attack, normal shield Strength requirements, doesn't stack with a shield the ally already uses, and doesn't remove your own shield bonus).
- **Normal dash movement:** dashing follows all normal movement and opportunity-attack rules (see [[Opportunity Attacks]]). If leaving an enemy's reach provokes an opportunity attack, resolve it before continuing; if you're downed or stopped before reaching a square next to your ally, Interpose doesn't apply.
- **No opportunity attacks this turn:** after you move with Intercept, you can't make opportunity attacks for the rest of the current turn (or the current dash phase, if the attack happened during one).

## Steady Aim

**Where:** Rogue Tier 1 and Fighter Tier 2.

When you shoot a creature you hold, you may **spend** stamina you hold on it to pay for aim steps. This is an exception to the rule that held stamina never pays for your own shots (see [[Holds]]).
- An aim step paid entirely with held stamina doesn't add to your escalation. So each one costs 1 + your escalation as it stands after the shot: 2 if the shot was your first action since your last turn ended, 3 if you'd taken one action before it, and so on.
- Aim steps you pay for normally work as usual, counting from that same escalation (see [[Aim]]).
- Held stamina spent this way is gone, as when it pays for an opportunity attack. The hold is smaller by that much, and doesn't end unless you spend all of it.

> [!example] Example: Steady Aim
> You hold 6 on an orc. On your turn you shoot it with a longbow as your first action: 4 for the shot, and your escalation is now 1.
> - Three aim steps paid from the hold cost 2 each and spend all 6 held stamina.
> - A fourth aim step, paid from ready stamina, also costs 2, and a fifth costs 3.

## Stand Your Ground

**Where:** the Fighter's Tier 3 ability.

When an effect would move you with [[Forced Movement]], you may spend **2 stamina per square** you would be moved to stay in your square instead.
- Spending this stamina isn't an action (doesn't pay or add to your escalation).

## Hold the Line

**Where:** Fighter Tier 3. **Prerequisite:** [[#Hard to Shake]].

At the end of your turn, instead of holding individual creatures, you may hold your entire reach. That one hold applies to every enemy while it's within your reach.
- An enemy that leaves a square in your reach pays 1 + the stamina you hold to avoid your opportunity attack, and an opportunity attack against it can spend that held stamina.
- Any held stamina spent on an opportunity attack is gone; whatever remains keeps applying to every enemy in your reach.
- As with [[#Hard to Shake]], the hold doesn't end when an enemy leaves a square in your reach. It ends when you lose HP (any unspent held stamina becomes returning stamina).

## Unshaken

**Where:** Fighter Tier 3.

When an attack costs you HP no greater than your Will, it doesn't end your active holds. Instead, each of your active holds loses that much held stamina (which becomes returning stamina until the end of your next turn; see [[Holds]]); a hold reduced to 0 ends.
- With Will 0, any HP loss still ends your holds as usual.
- If a single attack costs you more HP than your Will, all your holds end as usual.

## Riposte

**Where:** Rogue Tier 1 and Monk Tier 2.

When you stop all the damage of an enemy's melee attack—other than an opportunity attack—with perfect blocks alone, and the attacker is within your melee reach, you may immediately make an opportunity attack against it (see [[Opportunity Attacks#Making Opportunity Attacks|Making Opportunity Attacks]]).
- "Perfect blocks alone" means at least one perfect block, no grazing blocks, and no damage left for armor.
- The opportunity attack follows the normal opportunity attack rules: it isn't an action, and its cap is 1 + 1 per odd Finesse value, plus any stamina you hold on that enemy (see [[Holds]]).

## Tumble

**Where:** Rogue Tier 1 and Monk Tier 1.

When you pay an enemy to avoid a movement-triggered opportunity attack, that payment covers **all movement-triggered opportunity attacks** from that enemy for the rest of the current **turn** (or the rest of the current **dash phase**, if you paid during a dash phase). A hold still adds its stamina to that payment.
- Once you pay an enemy, you can leave its reach, re-enter its reach, leave again, or attack, draw weapons, and take other actions in between without paying that enemy again during that turn or dash phase.
- Until you pay an enemy, it can still make an opportunity attack for each square you leave as usual. This only applies to movement-triggered opportunity attacks (not non-movement triggers such as shooting in reach).
- Against [[#Hard to Shake]], you still pay that enemy at most once per turn (or per dash phase).

## Quick Hands

**Where:** the Rogue's Tier 2 ability.

Drawing a **Quick-draw** weapon (dagger or shortsword; see [[Weapons#Weapon Properties|Weapon Properties]]) after attacking, shooting or casting on your turn, or outside your turn (see [[Drawing Weapons]]), costs **1 stamina** and **isn't an action** (it doesn't pay or add to your escalation, and armor Strength-shortfall penalties don't add to it).

## Patient Opportunist

**Where:** Rogue Tier 2.

You may split your Rogue core ability (**Opportunist**; see [[Core Abilities]]) across any number of dash phases between each of your turns, as long as your total stamina spent and held through Opportunist stays within **1 + your Cunning**.
- You may also use that same limit to **hold** ready stamina on enemies during a dash phase (each point of stamina held counts as 1 toward the limit, isn't an action, and stays held until it returns at the end of your next turn; see [[Holds]]).

## Duck and Roll

**Where:** the Rogue's Tier 3 ability.

When you react to a ranged attack with a dash (dive) and end in **no cover**, you count as having **half cover** (+1 to your defense) against that attack, on top of the +1 Ranged Defense for reacting (see [[Cover]] and [[Ranged Defense]]).

## Martial Artist

**Where:** Monk Tier 1.

While **both of your hands are free**:
- your unarmed strikes (see [[Weapons#Unarmed Strikes|Unarmed Strikes]]) deal **1d4 + 1 + (STR, AGI or FIN)** damage per step (choose Strength, Agility or Finesse) instead of 1 + STR;
- you count as wielding a melee weapon for [[Defenses#Melee Defense|Melee Defense]] (+1 for wielding a melee weapon, plus +1 per even Finesse value);
- your unarmed opportunity attacks don't need held stamina: you pay for them like a weapon's, from held stamina first and then your other stamina (see [[Opportunity Attacks#Making Opportunity Attacks|Making Opportunity Attacks]]);
- *(placeholder)* for unarmed opportunity attacks, **every point of Finesse** adds +1 to your opportunity attack cap (**1 + FIN**, plus any stamina you hold on the target) instead of only odd Finesse values.

> [!note] Future Monk synergies (TODO)
> Martial Artist is expected to gain further synergies with future Monk abilities as the Monk tree fills out.

## Many Hands

**Where:** Monk Tier 1.

On your turn, the first melee attack step you make against each enemy after the first enemy you attack this turn doesn't add to your escalation, at most twice a turn.
- Each such step still costs its normal stamina (weapon base + your current escalation); it simply doesn't raise your escalation for what comes after.

## Long Stride

**Where:** Monk Tier 1 and Barbarian Tier 2.

Your Movement is 1 square more (see [[Free Movement]]). This can take it past 8.

## Ready Poise

**Where:** the Monk's Tier 2 ability.

During the **opening dash phase** before the first turn of a fight (and only in that dash phase), you may act in the same initiative order as dashing (like the Rogue's **Opportunist**; see [[Dash#The Dash Phase]] and [[Core Abilities]]) to **hold** up to **1 + your Will** of your starting ready stamina on enemies.
- Setting these holds isn't an action (doesn't add to your escalation), follows the normal [[Holds]] rules, and returns to your ready stamina at the end of your next turn (or becomes returning stamina if a hold ends earlier).
- Using Ready Poise satisfies a dash-phase priority commitment (as long as you hold at least 1 stamina) and may be combined with dashes, weapon draws, or other dash-phase actions in the same uninterrupted activation.

## Deflect Missiles

**Where:** Monk Tier 2.

Your Monk core ability (**Poised Guard**; see [[Core Abilities]]) also applies to **ranged attacks** made against you by an enemy you hold (with the same held-stamina cost per block and 2-block limit).

## Release the Breath

**Where:** the Monk's Tier 3 ability.

When an enemy you hold goes down (is incapacitated or dead), any stamina you still held on it returns to your **ready stamina** immediately instead of becoming returning stamina (see [[Holds]]).

## Brawler

**Where:** Barbarian Tier 1.

While **both of your hands are free**, your unarmed strikes (see [[Weapons#Unarmed Strikes|Unarmed Strikes]]) deal **1d6 + 1 + STR** damage per step (instead of 1 + STR), and you count as wielding a melee weapon for [[Defenses#Melee Defense|Melee Defense]] (+1 for wielding a melee weapon, plus +1 per even Finesse value). Your unarmed opportunity attacks don't need held stamina: you pay for them like a weapon's, from held stamina first and then your other stamina (see [[Opportunity Attacks#Making Opportunity Attacks|Making Opportunity Attacks]]).

> [!note] Grappling tie-in (TODO)
> Brawler is intended to tie into grappling once grappling rules are written—either through a direct bonus here or through grappling's own free-hand rules (see [[Conditions and Control Effects]]).

## Shove

**Where:** Barbarian Tier 1 and Monk Tier 2.

Once per attack, when your melee attack deals HP damage to a creature whose **Strength is no higher than yours**, you may move it 1 square (see [[Forced Movement]]).

## Tear Free

**Where:** the Barbarian's Tier 2 ability.

When you pay to avoid opportunity attacks, you may pay some or all of it in HP. Each HP pays for **up to** your Strength in stamina.
- That includes the extra stamina a hold adds.
- It's losing HP, so it ends your holds (turning their held stamina into returning stamina) and lowers your maximum stamina (see [[Holds]] and [[Stamina]]). Blocks and armor don't apply to it.
- It can't take you below 1 HP.
- With Strength 0 it does nothing.

> [!example] Example: Tear Free
> Your Strength is 2, and an orc holds you with 3. Stepping out of its reach costs 1 + 3 = 4. You can pay 2 HP, or 1 HP and 2 stamina, or 4 stamina. If you owed only 1 stamina instead, 1 HP still covers it.

## Cornered

**Where:** the Barbarian's Tier 3 ability.

Once per turn, when you attack a creature that holds you, add one more step to the end of the attack for free. It rolls and adds like any other step, but costs no stamina.
- You must pay for at least one other step of that attack.
- It's still an action, so it adds to your escalation for whatever you do after the attack.

## Drive Through

**Where:** Barbarian Tier 3. **Prerequisite:** [[#Shove]].

When you move a creature with [[#Shove]], if the square it left is next to you, you may immediately step into it. That step is free and doesn't provoke an opportunity attack from that creature (other enemies can still provoke as usual).

## Relentless Fury

**Where:** Barbarian Tier 3.

Your Barbarian core ability (**Press the Wound**; see [[Core Abilities]]) recovers stamina equal to the stamina cost of the **most expensive step** of that attack (including escalation) instead of the weapon's base cost.
