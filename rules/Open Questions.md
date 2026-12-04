---
up: "[[Playtest Packet]]"
prev: "[[Defined Terms]]"
next: "[[Not in This Version]]"
---
# Open Questions

**Combat**
- Ranged lethality under the 0.10.0 bows. Measured since at 6–10 squares (design/Fix_Order_and_Dependencies.md §11.2): two level-1 longbow archers down an unarmored 8 HP target in one round most of the time even when it reacts, and a Strength 2 archer's three shots a turn drop a target as fast as melee. Still open: how much of that is acceptable, and what, if anything, changes.
- A better name for "action".
- Area attacks, such as a fireball or dragon breath. One idea: measure cover from the blast's origin, and let a dive out of the area count as three-quarters cover.
- An "out of the fight but alive" state above 0 HP.
- Opportunity attacks at corners: should a diagonal step past a square an enemy threatens provoke, the way a wall's corner blocks the step (see [[Free Movement]])? Left out of 0.11.2, because threat would then reach farther than the weapon, and some steps into reach would provoke. Worth another look if creatures in play slip around guards too easily.
- Whether stamina stays public. For now the rules assume full stamina visibility (see [[Stamina]]), rather than a rough band (such as above half, half to a quarter, under a quarter) or hidden stamina. Choosing how much to commit and telegraphing a lethal threat both depend on it. If every attack and block is visible, a careful player can count an enemy's exact stamina anyway, so a band or a hidden number only holds if something else is hidden too.
- How stamina is tracked at the table and on a virtual tabletop, especially with multiple states per creature (ready, held and returning stamina; see [[Stamina]] and [[Holds]]).
- Whether and when a creature's Strength is revealed, which matters for abilities that compare Strength such as [[Candidate Abilities#Shove|Shove]].
- Diving into partial cover: [[Cover]] says a dive that ends fully behind cover counts as three-quarters cover, but not what a dive that ends in half cover gives.
- Cover in detail: [[Cover]] defers to 5e. Unwritten here: that creatures give half cover (the engine records this as ruled), what "fully behind" means for a low wall, total cover, and line of sight.
- Moving through other creatures' squares: living allies and enemies (nothing says whether you can, or what it costs), and whether downed creatures should stay non-blocking. For now, downed creatures don't block squares (see [[Free Movement]]), which matters a lot in chokepoints and bridges—blocking bodies turn a fallen defender into an impassable barrier that shields defenders behind it and sharply inflates displacement abilities such as [[Candidate Abilities#Drive Through|Drive Through]], while open downed squares let attackers advance straight over a fallen body. Open alternatives and edge cases: making downed creatures' squares difficult terrain instead, and how to handle the weirdness if a downed creature recovers while another creature is standing in its square.
- Doing something other than an action on your turn, such as picking up an item or opening a door: nothing says whether it costs stamina or counts toward escalation.
- Surprise: what a creature that hasn't noticed its attacker can do, in a game where acting first is worth this much.
- What being incapacitated still allows, such as speaking, crawling, or being carried or dragged by an ally.
- Shooting into a melee: whether a shot at an enemy fighting your ally risks hitting the ally. Today the only cost is the cover the ally gives.
- Drawing Weapons' gaps: what each creature has in hand when a fight starts; whether off-turn drawing should move earlier (for example, to when targeted rather than after seeing the roll); and whether per-hand tracking is needed once one-handed vs. two-handed spells exist.
- What a round is, and when a fight starts. The packet uses "round" without defining it and doesn't say when initiative is rolled. The designer's answers in the 2026-11-20 initiative chat (as the chat's notes record them, `claude/Initiative_Part1_2026-11-20.md`): a round is one pass through the initiative order, and a fight starts when the GM declares it, ideally only when something needs resolving in order. Not in the rules text yet.
- The TODO details marked through this packet.

**Attributes**
- Combat benefits for Will (the dying roll moved to [[Strength]] in 0.13.0), more combat benefits for Cunning (beyond initiative), and a replacement odd-value bonus for Intelligence (the earlier multiclass core-ability discount is shelved in [[Not in This Version]]). Intelligence's in-play role, beyond helping the dying, is expected to come from abilities and spells.
- Starting attributes against the attribute scale. With 5 Expertise and attributes starting at 0, a new character can raise at most one attribute to 2 (for example 2/1/1, or 1/1/1/1/1). The scale calls 2 "an average person" and 1 "below average", so every starting adventurer is below an average person in at least five attributes. Start attributes at 1, raise the budget, or re-anchor the scale?
- Strength's nightly HP recovery: its value depends on how many fights fall between rests, and the Strength 0 character heals slowest.

**Effects**
- Additional conditions beyond Incapacitated, Dying and Prone (see [[Conditions and Control Effects]]): will there be more universal conditions like "paralyzed", or will each ability say what it does?
- Control effects and grappling (see [[Conditions and Control Effects]]).

**Characters**
- Skills and their list.
- The remaining weapons, and armor tables.
- Class trees and their abilities.
- Monk's mental-stat identity: how much Monk abilities should lean on [[Will]] (discipline, keeping guard up) vs. [[Intelligence]] (reading opponents, training) and, less so, [[Cunning]]—for example, which stat [[Candidate Abilities#Ready Poise|Ready Poise]] should scale with.
- Ability stat-scaling shape: `1 + stat` vs. `stat (min 1)`—`1 + stat` slightly encourages 1-Expertise attribute dips, and it is still open whether that is desirable.
- Magic: its scope, spells and progression.

**GM material**
- Monster stat blocks.
- Encounter guidelines.
- A complete combat example.
- A character sheet.
