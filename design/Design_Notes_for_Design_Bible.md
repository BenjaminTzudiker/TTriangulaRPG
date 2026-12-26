> **⚠ STATUS: WORKING NOTES — NOT A FINISHED DESIGN BIBLE.**
> This is raw source material for a future design bible. It was updated on 2026-11-01 for the designer's nine rounds of rulings on the reconciliation ledger. Entries citing [C:2026-11-05] were added from the attribute design chat of that date. Entries citing [C:2026-11-14], [C:2026-11-15] or [C:2026-11-16] were added with packet 0.11.0, from the design chats on aggression, gang-ups and movement. Entries citing [C:2026-11-17] were added with packet 0.11.1, from the design chat on holds. Entries citing [C:2026-11-20] through [C:2026-12-04] were added from the ability-design chats recorded in `archive/design/Ability_Intent_Record.md` and the 2026-12-04 consolidation review.
> - **What the rules currently are:** the rules notes in `rules/` are authoritative, and `rules/CHANGELOG.md` records every change since packet v0.9. The ledger is the record up to v0.9. These notes record *why*.
> - **How current:** a line that says how a principle is applied was right when its entry was written, which for most entries means packet v0.9. Only lines that name a packet (such as "packet 0.11.0") have been brought up to date since.
> - **Pillars:** the wordings in §2 are draft condensations, not adopted text.
> - **UNCERTAIN:** unconfirmed.
> - **SHELVED:** the principle still stands, but the mechanism that served it is deliberately out of the current rules (ledger Part H).
> - **§8:** principles the designer did **not** endorse. Don't treat them as house rules.

# Design Notes: Source Material for the Design Bible

*Only things you stated or clearly endorsed. Each entry is tagged:*
- **STATED**: your own words.
- **ENDORSED**: a proposal you explicitly agreed to.
- **UNCERTAIN**: lean or paraphrase; confirm before canonizing.
- **SHELVED**: the principle stands, but its mechanism is parked in the ledger's Part H. It's a candidate solution, not a rule.

*Like "Locked" in the ledger, a STATED principle is a deliberate current position, not an untouchable one. A good enough reason can reopen it.*

*Citations:*
- *[p.N] is a transcript page, ±1.*
- *[R1:A3] is your ruling round 1, item A3. All rulings are dated 2026-11-01 and logged verbatim in the ledger's Part G. Round 2's unnumbered items are cited as [R2].*
- *[C:2026-11-05] is a design chat on that date (the attribute chat). Quotes are your messages in it.*
- *[C:2026-11-14] is the design chat of that date on aggression, gang-ups and uncertainty. [C:2026-11-15] and [C:2026-11-16] are the chat that followed it, on hard flux, tackle and movement, which led to packet 0.11.0. [C:2026-11-17] is the chat on holds that led to packets 0.11.1 to 0.11.3, and [C:2026-11-18] and [C:2026-11-19] are its continuation. Quotes are your messages. The 2026-11-14 quotes were copied from notes written in that chat (`claude/Handoff_Pressure_Escape_Tackle_2026-11-14.md` and `claude/Design_Pillars_Redraft_2026-11-14.md` in the claude.ai project), not from the transcript, so check their wording.*
- *[C:2026-11-20] through [C:2026-12-03] cite the eight chats logged in `archive/design/Ability_Intent_Record.md` (verbatim quotes verified there against transcripts or chat notes); [C:2026-12-04] is the consolidation review that transferred those entries into `rules/09 Characters/` and these notes.*
- *Where a principle evolved, the final form comes first and the history follows.*

---

## 0. How this is organized, and why

I looked at how game teams structure design documentation. Three conventions recur:

1. **Pillars are few and testable.**
   - Three or four short rules, each naming an *experience* rather than a feature.
   - Each is specific enough that a proposed mechanic could fail it.
   - New features are checked against them.
   - A pillar that could describe any game ("fun combat") is useless.
2. **Principles are written as rule + rationale.**
   - A bare slogan gets misapplied. Recording the *why* lets a future you, or another collaborator, tell when the rule actually applies.
3. **A decision log records rejected alternatives with their reasons.** This stops ideas being re-proposed, and lets you knowingly reopen one if circumstances change.

So:
- §1 is your experience goal in your own words.
- §2 condenses it into pillars, plus one constraint.
- §3 holds principles, each as **Rule / Why / Test (how to apply it) / Source**.
- §4 is the rejected-alternatives log, plus decisions your rulings reversed and ideas that are shelved rather than rejected.
- §5 holds the open tensions.
- §6 holds the inspirations.
- §7 is the gap check against the packet.
- §8 lists principles ChatGPT proposed that you *didn't* endorse, so they don't creep in.

The pillar wordings in §2 are my condensation of your statements. The quoted source material under each is yours. Confirm or rewrite the one-line versions.

---

## 1. Experience goal (your words)

The project brief:

> "Create a tactical fantasy TTRPG centered around a continually regenerating stamina system. This TTRPG should:
> * preserve danger and narrative plausibility without punishing the players just for getting into fights in ways that they have no agency over
> * create interesting tactical situations without overwhelming the players with decisions or arithmetic"

**STATED** (project description)

Your clearest articulation in the transcript:

> "I'm trying to aim for something with more real danger than a heroic fantasy feeling but without the emphasis on *random* risk that I associate with 'gritty' fantasy. I'm intentionally departing from realism and treating characters as, for example, more aware of their surroundings in combat and with more agency over their own deaths than is true in real battles… Think 'named characters in Game of Thrones'. They do sometimes die, but usually not to just getting randomly stabbed once while not paying attention like the mooks often die to. The named characters need to be pressured before they take a fatal hit while the mooks can just take fatal hits for no tangible reason." [p.1277]

**STATED**

The core idea, as you wanted it in the intro:

> "Stamina isn't a resource you spend to enhance your defense, it *is* your defense. The game is about managing the ebb and flow of stamina, because when you run out you can no longer do things and you might just straight up die." [p.1826]

**STATED** ("very important")

Earlier form of the same goal:

> "I want to make combat feel dangerous, but not super wildly swingy and deadly - it should feel like the players have tools to outplay their opponents and they won't just die to bad dice luck as long as they play smart." [p.90]

**STATED**

---

## 2. Pillars (condensed; confirm wording)

**P1. Stamina is the fight.**
- One regenerating pool pays for attacking, blocking, moving, reacting and casting. Your defense *is* your remaining stamina.
- Sources:
  - "a small amount of stamina… which is spent to do almost anything" [p.87].
  - Contrast with other systems where stamina is "a limited resource you can spend to do extra stuff rather than the core of combat" [p.722].
  - The intro quote above [p.1826].
- *Test:* does this mechanic run through stamina? If it's a separate economy, it needs a strong reason.

**P2. Danger you can see and answer.**
- Any hit can be decisive and HP is tiny. But a named character is only seriously wounded after being pressured or misjudging, never by luck alone.
- Sources:
  - "one good sword hit can kill or KO someone" [p.90].
  - "They should be able to hurt other people, but they should have counterplay" [p.188].
  - The Game of Thrones quote [p.1277].
- *Test:* can the victim see it coming and spend to prevent it? If not, it fails.

**P3. Plausible in the fiction.**
- Every rule should read as something that could actually happen in a fight. Where you depart from realism, it's deliberate, and in favor of player agency.
- Sources:
  - "I want the system to feel real/aid in simulating a real seeming world" [p.537].
  - "Simulationist" [p.639].
  - "in my system I want the combat mechanics to be understandable as actual plausible events happening in a fight" [p.1587].
  - "I want to have a plausible narrative rather than 'I dodge the arrow'" [p.1142].
- *Test:* can you narrate what this rule represents? Game-y recharge loops and arrows that only drain stamina have failed this before [p.186, p.537].

**P4. Build the character you imagine.**
- Never make players choose between being faithful to their concept and being effective.
- Sources:
  - "Mechanically disincentivizing making your character build match your idea of the character in your head is something I very much want to avoid." [p.298]
  - §3.4 below.
- *Test:* would a concept-faithful choice cost this player combat effectiveness?

**Constraint C1. Complexity budget.**
- Tactical depth must not come from arithmetic load or decision overload. Stated in the brief; recurring at [p.87], [p.987], [p.1059], [p.2036].
- *Test:* is this a new number that changes every attack? If so, it must create a real decision.

---

## 3. Principles

### 3.1 Combat economy

**Punish mistakes with lost tempo, not death.**
- *Rule:* Overspending should leave you unable to press the attack, not defenseless. Stamina recovers at the **end** of your turn.
- *Why:* A safety net (new players can't zero their own defense), arithmetic done off-turn, and "being on the back foot".
- *Source:* "I think I want decision making to lead to punishments, but in this case I think the punishment of not having stamina to attack with on your turn might be enough?" [p.129]. Rationale also at [p.127], [p.788], [p.1275].
- **STATED**

**Reward early commitment; don't reward passivity.**
- *Rule:* End-of-turn recovery is wasted if you don't spend, so the first actor is pushed to engage.
- *Why:* So fights don't stall while nobody wants to overextend. You raised that problem at [p.227].
- *Source:* "you're encouraged to spend some stamina immediately because otherwise your first turn regen will be wasted, which will hopefully help prevent passivity" [p.1275]. "it rewards higher initiative" [p.788].
- **STATED**

**Reward aggression, but don't let whoever attacks first decide the fight.**
- *Rule:* Both halves have to hold at once. If committing first is a mistake, both sides wait for the other to make it. If committing first wins, the fight goes to whoever happened to act first. The working form: at least one side should want to be aggressive, and the other side should have at least one option that is interesting and feasible. That option either answers being on the back foot, or disengages or changes the circumstances of the fight.
- *Source:* "I need to both reward aggression to prevent optimal play from devolving into both sides waiting for the other to make the mistake of committing first while also making it so fights don't get decided by whoever happens to be able to go on the offense first." "I need at least one side to want to be aggressive and make at least one option interesting and feasible for the other side." The other side's option is a way "to counteract being on the back foot (which often literally means a way to make up for rolling poorly on initiative)" or "to disengage from the fight/change the fight circumstances so things are in their favor now". [C:2026-11-14]
- **STATED**
- *How it's applied now:* packet 0.11.0 puts a dash phase before every turn, the first turn of a fight included, so a creature that lost initiative can move before the first attack. "This seems like it fixes another weird thing where only the highest initiative person can act before others get to move off-turn and now anyone can." [C:2026-11-16] That answers a first strike from across a gap. A first strike from within free movement is unchanged in the duel checked (`claude/v0.11.0_Checks_2026-11-16.md`), and is still open (§5, item 11).

**Attacking should be more stamina-efficient than perfect blocking; cheap grazing is the counterweight.**
- *Rule:* Don't nerf attacks to make defense viable. Give defense a flat-cost option that trades a little injury for efficiency, plus armor.
- *Why:* Prevents turtling while letting defenders punish overcommitment.
- *Source:* "I do want attacking to be overall a more efficient use of stamina to prevent turtling" [p.726]. "If someone overcommits to the attack, you take a grazing hit to avoid dying while conserving stamina and then strike back" [p.799].
- **STATED**

**Escalate cost, don't also shrink the payoff.**
- *Rule:* Repeated purchases get pricier per step, but each step delivers the same amount. Never double-penalize.
- *Why:* The rising cost already creates diminishing returns, and double scaling adds math for no new decision.
- *Source:* "You're double penalizing - not only does it cost two stamina to get the second damage step, but you don't even get as much damage." [p.804]. "It's always 6+6+6+... or 4+4+4+..." [p.809]. Also [p.517]: "needlessly complicated to lower the return and increase the cost".
- **STATED**

**Rising marginal costs are the house tool against over-specialization.**
- *Rule:* Repeatable spends and build purchases (attack steps, blocks, attribute points, skill ranks, extra trees) cost more each time. Use that as a soft cap instead of hard limits.
- *Also applied to multiclassing:* each core tree ability you already own makes other core abilities cost +1 AP [R1:B12].
- *Source:* "I also want to be careful making overspecializing the correct choice - that's a big part of why I have many repeatable stamina expenditures (eg attacks/defenses) and character building costs (eg stat points) increase in marginal cost." [p.1041]. "No need to set a hard cap if your sixth history-specific bonus costs 6 skill points." [p.1439]
- **STATED**
- *Corollary:* break the triangle pattern when it can't produce the intended incentive. "it diverges from the triangular numbers so I avoided it, but it seems like that's necessary" [p.1439]. **STATED**

**Doing several things in a turn is possible but expensive.**
- *Source:* "I want to make it possible but expensive to do multiple things in one turn." [p.1226]. "Having that scaling stamina for attacks *and* extra attack like in 5e seems messy and unnecessary." [p.176]. "There should probably be some way to combine multiple actions per turn" [R1:A4].
- **STATED**
- *How it's applied now (packet 0.11.0):*
  - An "action" is a melee attack step, a ranged shot, an aim step or a dash (movement you pay for).
  - Each action costs its base +1 per action you've taken since your last turn ended. That count is your escalation, and it resets only when your turn ends.
  - So the price runs over a whole round, not one turn: a dash between turns makes your next turn's actions dearer.
  - The mechanism is open, and "action" is a provisional name (§3.6).
- *Evolution:*
  1. Melee attack steps and aim steps were actions, counted within one turn. Ranged shots paid a flat base cost [R1:A4].
  2. Ranged shots became actions (packet 0.10.0).
  3. Bought movement became an action, the dash, and one count now runs from the end of one of your turns to the end of the next (packet 0.11.0). Your proposal began as putting extra on-turn movement on the same count as attacks, "which would add +1 stamina for every attack step you made on top of costing more to move more" [C:2026-11-14]. The ruling: "This dash action counts as an action for the purposes of escalation, which is now unified - there is only one escalation track rather than two" [C:2026-11-16].
- *Spellcasting intent (packet 0.12.1 exploration):* spells should usually involve multiple actions (or weak single-action effects) so escalation and action taxes—such as dashing, off-turn quick-draw, or removing a shield—matter to casters as they do to martials. "If lots of spells are a single high cost action then things like the action tax for removing shields won't matter much. Ideally spells would usually either involve multiple actions or be weak effects to match melee attacks and ranged aiming." [C:2026-11-26] **STATED**

**Commit up front; misjudging should cost efficiency, not be forbidden.**
- *Rule:* You declare the whole attack. Follow-ups are allowed but are easier to block, because the defender's count resets.
- *Why:* Keeps play fast (no fine-tuning swing by swing) while allowing multi-target attacks and recovery from misjudgment.
- *Source:* "This encourages the attacker to not bog the game down by separately resolving each attack to precisely tune stamina usage, but also let them attack multiple targets or finish off an unusually tough target with reduced efficiency for misjudging the required attack commitment" [p.490].
- **STATED**

**Tax the decisions the system actually tracks.**
- *Rule:* Charge stamina for choices the rules model (which square you move to), not for unmodeled detail (each swing).
- *Source:* "'each swing/incantation' isn't taxed is because it isn't tracked. There's no decision for the player to make there in this system, whereas there *is* a decision on which square to move to" [p.1339].
- **STATED**
- *Evolution (OA avoidance):*
  1. Paid per decision [p.1355].
  2. Then once per enemy per turn [p.1361].
  3. Now 1 stamina per enemy **per square left** [R1:A3, R3:1].
  - *My reading:* each square is still a decision the system tracks, so the principle survives and only the granularity changed.

**Don't punish aggression with unrelated costs.**
- *Rule:* Advancing on your turn shouldn't make your later retreat more expensive; being further forward is risk enough. Blocking escalates only within one attack.
- *Source:* "there's no penalty to off-turn movement from your on-turn movement so there's no mechanical punishment for aggression" [p.1712]. "blocking is its own thing that only escalates within one attack" [p.1783].
- **STATED**
- *How it's applied now (packet 0.11.0):* there is one escalation, and "it resets at the end of your turn at the same time as you recover stamina (and just prior to the off-turn dash opportunity between your turn and the next turn)" [C:2026-11-16]. So nothing you did on your turn makes a dash after it dearer. (A dash taken on your turn, after attacking, does cost more; the dash phase that follows your turn is the cheap way out.) Blocks aren't actions and aren't part of the escalation.
- *A link now runs the other way, on purpose:* what you buy between turns comes out of your next turn. Your reason for one count that resets there: moving between turns to close a gap should limit how aggressive you can be on your next turn [C:2026-11-15; paraphrased, so check the wording]. The same link also taxes a creature that gives ground or reacts to a shot. On the shot: "For now, yes, this counts." [C:2026-11-16]
- *History:* until packet 0.11.0 the rule was kept with separate tracks. On-turn and off-turn costs each had their own ("Separate from on-turn, at least in the current rules" [R1:B4]). Off-turn movement and opportunity attacks shared the off-turn one, which reset at the start of your turn, "so off turn movement competes with opportunity attacks for stamina" [R1:B4, R1:A6]. Opportunity attacks are now outside the escalation (next entry).

**Opportunity attacks are limited and not free, but exposure should be punishable.**
- *Rule (the intent):*
  - What one opportunity attack can do is limited.
  - Making one costs the attacker something.
  - An enemy that exposes itself for several squares should be punishable for more, even by someone who hasn't invested in Finesse.
- *Source:* "mechanic to limit opportunity attack power" [R1:A8]. "The enemies don't get to opportunity attack for free" [R2:1]. "the intent being that it's still sometimes possible to opportunity attack for more than 1 stamina even if you don't invest in finesse as long as the enemy exposes themself enough" [R2:1].
- **STATED** (intent locked, mechanism open)
- *How it's applied now (packet 0.11.1):*
  - One opportunity attack can cost at most 1, +1 per odd Finesse, so Finesse is the stat for them again. Its steps cost the weapon's base +1 per earlier step of the same opportunity attack, and it isn't an action.
  - Exposure is punished for more through a hold: tokens set at the end of your turn add to your cap against that enemy (rules note Holds). The attacker commits in advance and pays for it with its next turn.
  - Big weapons have to commit, with Finesse or a hold, to make one at all [C:2026-11-17; paraphrased, so check the wording].
- *History:*
  1. A cap on what you could spend on one opportunity attack: 1 stamina, +1 per odd Finesse, which made Finesse the stat for them. Their steps went on the attacker's off-turn track, so making one cost the attacker later options [R1:A8, R2:1].
  2. Packet 0.9.1 removed the cap and Finesse's bonus to it. The off-turn track was then the only limit.
  3. Packet 0.11.0 removed the off-turn track (previous entry), which left opportunity attacks without a price rule. It used a placeholder: exactly one step at the weapon's base cost, with stamina the only limit. "This is a placeholder." [C:2026-11-16]
  4. Packet 0.11.1 brought back the cap, with a hold's tokens added to it.

**Finishing a fight takes a commitment, and the size of that commitment follows the fight.**
- *Rule:* the side that's ahead should have to commit to stop a beaten enemy getting away, and the creature in trouble shouldn't get extra chores for it. Small commitments press a small edge; big ones end a fight that's already decided. A big one shouldn't be the default for any small advantage, and against an enemy that can still hurt you it's a gamble.
- *Source:* EVE's tackle "requires commitment/skill to capitalize on an advantage … without adding extra onus on the person in a bad position too" [C:2026-11-14]. "Big holds aren't meant to be the go-to as soon as you have a minor advantage. Hold strength should change with the fight state, with small holds sometimes used to gain minor stamina advantages when you have an advantage to press and big holds used to end a fight without dragging things out for several rounds of doomed retreat." [C:2026-11-17] You were "nervous that it being *fully* free is an issue", but liked "trying to break stamina recovery symmetry in your favor by gambling that you can temporarily survive with less stamina for a round" [C:2026-11-17].
- **STATED**
- *How it's applied now (packet 0.11.1):* holds (rules note Holds). The tokens are out through your next turn, so they come off that turn's attacks and blocks, and losing any HP ends the hold.

**Preserve a core mechanic's gamble and counterplay when layering abilities onto it.**
- *Rule:* Abilities that interact with a core mechanic shouldn't quietly erase the risk, cost or counterplay that makes that mechanic fair.
- *Evidence:*
  - **Quick Reflexes** was shelved in packet 0.11.6 because liquidating held stamina after seeing a damage roll softened the hold gamble [C:2026-11-24].
  - **Intercept** bars opportunity attacks for the rest of the turn/dash phase so a protector can't use an ally's attack to pin the attacker: "Should this also prevent opportunity attacks until the start of the next turn or something so you can't dash in to stop the attacker from backing out?" [C:2026-12-01].
  - **Stand Your Ground** was raised from 1 to 2 stamina per square so resisting **Shove** / **Drive Through** stays a real cost instead of an automatic negation [C:2026-12-03].
  - **Riposte** requires perfect blocks alone (no grazing or armor soak) and excludes opportunity attacks to preserve armor and counter-loop boundaries [C:2026-12-01]; **Cornered** requires a paid step and still adds to escalation [C:2026-11-22].
- **ENDORSED** (assistant synthesis from 2026-11-22 to 2026-12-03 chats, accepted [C:2026-12-04]; confirm exact wording before canonizing)

**Using your fun abilities shouldn't cripple you afterwards.**
- *Rule:* Prefer soft limits that tax the present turn (escalation, held stamina, or earlier: strain overage) over lasting debuffs (max-stamina costs) or "bug the party for a rest" lockouts.
- *Applied:* overexertion (lowering max stamina to gain stamina) is abandoned [R3:8]. Strain itself was shelved in packet 0.12.0 (H-10); the principle still governs in-fight ability costs.
- *Source:* "Should I really have players spend max stamina on normal abilities? That seems pretty punishing" [p.446]. "I don't want casters crippled outside of their leveled spell casting ability for using their abilities, and the tradeoff of 'you can keep casting... but each time you're making yourself more vulnerable the turn you do' sounds interesting." [p.474]. "I want to avoid people blowing all of their strain on one or two big flashy fun abilities only to then bug the party for a rest… (feels like maybe an unfun type of punishment for using fun abilities?)" [p.1041].
- **STATED**

**Don't mechanically encourage things that are unfun to do.**
- *Source:* "doing nothing on your turn kinda sucks and I don't want to mechanically encourage things that suck to do." [p.221]
- **STATED**

### 3.2 Danger, agency and information

**Lasting harm is acceptable because damage is avoidable.**
- *Rule:* Injuries can stick (lingering injuries, slow HP recovery) *because* players control whether they take hits. That's the opposite of 5e, where damage is unavoidable.
- *Source:* "Those always seemed unfun to me in 5e because you couldn't really avoid taking damage, but maybe it'd fit better in this system." [p.339]
- **STATED**
- *Current state:* the lingering and permanent injury rules are **SHELVED** (ledger H-3) [R2]. Today, lasting harm means slow HP recovery (`2 + odd Strength` HP per night, packet 0.12.2) and no HP-restoring magic.

**Consequences should feel weighty but cost little in practice.**
- *Rule:* Prefer penalties that read as a real setback in the fiction but stay mechanically mild: once per fight rather than once per round, and never a death spiral.
- *Source:* "damage reducing max stamina was chosen because it *feels* like a real negative but isn't actually very *punishing* in practice." On max stamina tracking current HP: "the sort of meaningful but non-crippling (because it's a once-per-fight nerf rather than once-per-round or worse) that I'd want to have to make injury meaningful without death spirals." [C:2026-11-05]
- **STATED**
- *Calibration:* in an even level-1 duel, each missing HP costs about 5 points of win rate through the stamina it removes (extrapolated from `sim/reports/str_value.md`). You accepted that: "A duel against an equal opponent sounds like the worst case scenario for minor penalties, so it should usually be less impactful. I think I'm fine with it being moderately punishing in that case when moderately injured." [C:2026-11-05]

**No HP-restoring magic (for now).**
- *Rule:*
  - HP comes back only through rest.
  - No HP-recovery spells like 5e's *Healing Word* or *Cure Wounds* are planned.
  - Don't design, or assume, a healer role that refills HP.
- *Source:* "HP recovery spells like Healing Word or Cure Wounds from 5e aren't planned to be included, which might be important to communicate to Claude explicitly in some way." [R2]
- **STATED**
- *Why:* you didn't give a reason in the ruling. *My reading:* it follows from slow-healing HP and "lasting harm is acceptable because damage is avoidable".

**Going below 0 HP is deadly and impactful, but not instantly final.**
- *Rule:* 0 HP should be clearly worse than being knocked out. There should still be a window in which you can stabilize or be saved.
- *Source:* 0 HP should be "deadly, dangerous, and impactful" [p.339, p.342].
- **STATED**
- *How it's applied now (packet 0.13.0):* **direct-HP dying** (replacing **System Shock**, which is now shelved in `Not in This Version`).
  - Below 0 HP you gain the **Dying** condition (which includes **Incapacitated**); at exactly 0 HP you're incapacitated without dying.
  - Each turn you roll `2d12 + Strength`: lose 1 HP below `10 + (−HP)`, no change from `10 + (−HP)` to `16 + (−HP)`, and stabilize immediately at `17 + (−HP)` or more.
  - Allies can tend you with a base-5 action (`2d12 + Intelligence >= 12 + (−HP)`) to stabilize immediately.
  - Taking damage while dying or stabilized below 0 HP lowers your HP as normal (making a stabilized creature dying again); you die at `−your maximum HP`.
- *Still open:* an "out of the fight but alive" state above 0 HP. Damage reducing max stamina (H-2) is your candidate (§5).

**Injuries change what you can do, not just your numbers.**
- *Source:* "I agree with the preference against just subtracting numbers" [p.371]
- **STATED** (mechanism SHELVED, H-3)

**Agency-removing effects must be progressive and resistible.**
- *Rule:* Grapples, holds and charms advance along a track you can fight with stamina. No binary save-or-suck, and no instant paralysis.
- *Source:* "I'm not a fan of 5e's 'roll high on the d20 to have it do nothing, roll low to get completely fucked'." [p.152]. "anything that takes away agency should probably use some interactable progress mechanic that interfaces with existing mechanics like stamina." [p.1858]. "I don't want that to just *happen* immediately" [p.1277].
- **STATED** (mechanism SHELVED, H-4)
- *Current state:*
  - Control effects are TBD, and the extended-contest model is shelved [R2].
  - It's also open whether there will be universal conditions like "paralyzed", or whether each spell or ability explains what it does [R1:A16].

**Attribute-based control resistance must not reproduce 5e's saving-throw spread.**
- *Rule:* If an attribute helps resist control, it must not scale the way a defense value does. Repeated stamina spends multiply a defense value, so a high-attribute character would shrug everything off while a low one couldn't afford to resist. No single attribute should become the only answer to a whole category of control, the way the shield is to arrows today.
- *Source:* "I'm still a bit nervous about the 5e saving throw issue making stat-specific control mechanics really punishing because of how they'd scale if using something similar to melee defense… it's hard to not have repeated stamina expenditures multiply the numbers and make balance really unwieldy." And: "A bit nervous about having Will be 'the extended contest ability' - worried that'd make it like the mandatory shields of the current ranged attack implementation." [C:2026-11-05]
- **STATED** (the concern; the mechanism is open)

**Players need enough information to decide; telegraph lethal threats.**
- *Source:* "Games that have very tight mechanical systems like this seem like they only work if the players have enough information to make informed decisions… not being told… that an enemy is actually a badass capable of punching through their entire stamina bar in one hit sounds like it'd really suck." [p.231]. You later noted it's GM-dependent and "the numbers hide how deadly things are" [p.1286].
- **STATED** (principle). Telegraphing mechanism unsolved.
- *Table visibility (packet 0.12.3):* for now, stamina (ready, held and returning) is fully public to the table, and once a creature uses an ability, that ability (including how it works) is revealed to the table. "Also, add a rule/note about an ability being revealed to the table once it's used." [C:2026-12-01] **STATED**

**NPCs fight to survive.**
- *Rule:* Enemies that suicide into grazing hits make fights annoying for PCs, who carry injuries long-term.
- *Source:* "if a DM doesn't play NPCs with self preservation then each fight will be annoying because enemies will suicide into a grazing hit for a few damage and then die, but the players will be stuck with that injury for a while." [p.1286]
- **STATED**

**Positioning must stay live within a round.**
- *Rule:* Low HP plus coarse turns makes melee approach suicidal, so give reactive movement instead of shortening turns.
- *Source:* "how can people position aggressively with such large time increments for each turn? Making one turn represent less in-universe time than a 5e turn just seems like it'd just bog down combat." [p.762] Moving after any creature's turn was added for "dogpiling and too-coarse positioning timing in a sequential turn based game" [C:2026-11-14].
- **STATED**
- *What you hoped it would add:* "I was hoping that reading other peoples' movements would factor into the skill/foresight nature of the game, though I agree the current mechanics don't make that work very well." [C:2026-11-14] (The mechanics then were packet 0.10.1's.)
- *How it's applied now (packet 0.11.0):* the dash, and a dash phase before every turn.
  - Anyone may say they want to dash, without saying where. Of those, the highest in initiative goes. Then anyone may say so again, until nobody wants to.
  - Nobody is handed the last move: "There's no need to deal with preferring to go last, since that's handled by the tension of whether you want to declare a move at all knowing that others could move after you" [C:2026-11-16].
  - A dash is an action, so each one comes out of what you can do on your next turn (§3.1, "Don't punish aggression with unrelated costs").
  - *Priority commitment and bundling (packet 0.13.1, 2026-12-03):* a higher-initiative creature may preempt a lower-initiative declaration before it starts acting (including an enemy that already passed while nobody else was declaring); the winner must take at least one dash-phase action and may bundle any number of dash-phase actions uninterrupted before declarations clear. *Intent:* stop players from fishing for information or slowing the game with zero-cost "false" dash-phase declarations; edge-case loopholes should be closed if they come up in real play or the engine, without over-specifying them ahead of time [C:2026-12-03].
- *History:* off-turn movement after another creature's turn (packet v0.8) → after any creature's turn, your own included [R1:B3] → a dash phase before every turn, which adds the first turn of a fight (packet 0.11.0).

**Giving ground should buy time, without kiting or the charge taking over.**
- *Rule:* Someone outnumbered should be able to delay a gang-up by giving ground. A delay of one round is worth having if it lets friends arrive and put pressure on the attackers. Ideally that is also how you help an ally under attack, with no separate rule for it. The price of movement has to do this without letting either a kiter, or a creature charging a kiter down, dominate.
- *Source:* "It's a delicate balance - not letting either kiting or charging down kiters dominate in unhealthy ways, and giving someone outnumbered the ability to buy time before dying." The delay is worth having if it "gives a one turn window for support in the form of teammates to arrive and pressure the enemy". "It'd be nice to not need a separate 'help rule' since you can already 'help' by pressuring the people your ally in need of help is fighting." [C:2026-11-14]
- **STATED**
- *How it's applied now (packet 0.11.0):* giving ground now buys the round. Pursuers pay for every dash out of their own attack, so in the case tested, three attackers who all act first rarely take down a fresh fighter that gives ground (the 0.11.0 entry in `rules/CHANGELOG.md` has the figures and their limits). The balance against kiting is not there yet: the same price leaves a fighter who is running an archer down worse off than before. You left that to later changes on the ranged side (§5, item 21).

**Agency through foresight, not only through take-backs.**
- *Rule:* The rules mostly give agency by letting you answer after the facts are in: block after the roll, move after a turn, pay to cancel an opportunity attack. Positional play needs the other kind, where you see something coming and commit to an answer before it lands.
- *Source:* Claude's framing: "You've been adding agency by adding take-backs; positional play needs agency through foresight". Your reply: "Hmm, I think I agree with you here." [C:2026-11-14]
- **UNCERTAIN** (a lean; the wording is Claude's)
- *Note:* it pulls against "Resolve every offensive step before any defensive step" (§3.6), which stands.

### 3.3 Fiction and plausibility

**Skill, not luck, should decide decisive outcomes.**
- *Rule:* Crits come from expertise (Finesse widens the range) and from aiming. Hitting a vital spot is a skill.
- *Source:* "I didn't love that crits felt luck based when really a skilled rogue should be critting because of skill." [p.751]. "Crits aren't meant to just be random, they're meant to be hitting a vital spot." [p.1235]
- **STATED**

**…but aim must not be deterministic.**
- *Source:* "I don't want ranged aiming to be deterministic" [p.1142]. [p.1226]
- **STATED**

**Each tree's resources should key off a fitting stat; avoid narrative non-sequiturs.**
- *Source:* "why would a wizard recover from arcane strain with strength" [p.592]. Applied to recovery design. The final design moved to a single strain pool, but the principle stands.
- **STATED**

**Avoid gamey recharge loops that can't be narrated.**
- *Source:* "How do you feel about abilities that (re)charge by doing stuff? The idea makes sense mechanics-wise, but I find it hard to justify narratively." [p.537]
- **STATED**. You later reconsidered Draw Steel-style recharge [p.651], so it's a lean, not a ban.

**Grounded power scale: nothing on the attribute scale is superhuman.**
- *Rule:* Attributes describe real people.
  - 2 is an average person.
  - 9 is a world's-strongest-man contender.
  - 10, reachable only on skill checks, is the pinnacle of human ability, once in a generation.
  - No value represents heroic-fantasy or shounen feats.
  - A 0 is still an adventurer.
- *Source:*
  - "None of these are literally superhuman; maybe that's better as an overall explanation to say that none of these are like 'suplex 5000lbs' for a heroic fantasy/shounen themed game." [R7:AT-5]
  - "I'd like to stay away from magic/superhuman, especially by 6 or 7. A 9 should be the strongest man alive… think a 7ft tall Eddie Hall, not a comic book superhero." [p.743]
  - "Someone should still be able to be an adventurer with a 0 in a stat" [p.740].
- **STATED**
- *Evolution:* you originally put "strongest man alive" and "pinnacle" at 9 [p.743, p.1429]. With the +10 cap on skill checks, you toned 8 down, put that level at 9, and moved the pinnacle to 10 [R7:AT-5].

**A high attribute should feel like embodying it.**
- *Rule:* Grounded, but felt. A 5 or 6 should give a reward the player notices, not only a bigger number.
- *Source:* "This isn't a superhero game, but a 5 or 6 should *feel* like you're embodying that stat. Getting to recover 4 hp after a long hard day seems like it'd feel like a satisfying reward for playing the big guy." [C:2026-11-05]
- **STATED**

**Recovery is tuned to tone, not realism.**
- *Rule:* About 3–4 nights from incapacitated to full health, and about a week back from the brink of death, fits the game's tone. Healing speed can differ a lot between bodies.
- *Source:* "I can kinda see someone robust and healthy bouncing back from the same injurious event 4x faster than someone frail and unhealthy. I could even see it being more than 4x in the real world." On those recovery times: "it sounds like it'd probably be ok for the tone of this game? It's not meant to be *realistic* exactly." [C:2026-11-05]
- **UNCERTAIN** (a lean)

**Mechanical incentives should point the same way as the fiction.**
- *Rule:* When a mechanical tie doesn't make narrative sense (a stat keyed to a spell, an ability or a resource it has no business with), players who optimize get pulled toward builds that don't make sense either, and players who build for the fiction pay for it. So every such tie must be narratable, not just defensible on balance. This generalizes "each tree's resources should key off a fitting stat" above, and is how P3 and P4 meet in character building.
- *Ability-design corollary (vibe-aligned mechanics):* favor ability mechanics that naturally reward the builds and playstyles their theme implies—and check for cases where a mechanic leans the other way.
  - **Opportunist** uses a stamina cap rather than an uncapped single step specifically to favor light blades and quick shots: "Allowing a single action/step of any size seems like it'd reward larger weapons… Stamina limits would encourage using smaller bows for quick shots, which seems fitting." [C:2026-11-24]
  - **Sweep** keeps extra squares at `+2` stamina ("Still cheaper than the heavy weapon base, which leaves it good for them") [C:2026-11-24]; **Second Wind**'s action-escalation cost tilts it toward defensive sword-and-shield Fighters [C:2026-11-24]; **Relentless Fury** aimed to reward larger weapons (and duel testing flagged checking whether longswords gained more) [C:2026-11-24]. Earlier paraphrase of the same preference: [C:2026-11-20] (`archive/design/Ability_Intent_Record.md`, Chat 1).
- *Source:* "I'd do my best to keep things making narrative sense (this seems quite important actually, since if it isn't then it'd push players away from builds that make narrative sense), and as a result I'm guessing most (maybe all) spellcasting will key off of mental stats." [C:2026-11-05] You noted the bible entry would be a generalized version; this is a draft of it.
- **STATED** (the reason and concrete ability rulings); **ENDORSED** (generalized wording, [C:2026-12-04])

**Don't add a new spatial concept just to refine one rule.**
- *Source:* "I'm worried that tracking facing… won't be worth introducing a new concept just to refine the opportunity attack rules, since nowhere else does any concept of facing come up." [p.1349]
- **STATED**

### 3.4 Character building: arenas of play

**Don't make players choose between arenas of play, especially when the arenas are unequally represented in the mechanics.**

- *Rule:* When one build currency could buy either combat value or roleplay/exploration value, players will feel pushed toward combat, because combat is where the system's mechanics live. Keep separate currencies for separate arenas. Be wary of any ability, stat bonus or reward that crosses them.
- *Why:* The system is detailed in combat and deliberately thin elsewhere. A shared currency silently tells players "don't waste points on dancing". That breaks P4 and makes characters converge.
- *Test:*
  - Could a player spend this on a combat benefit *or* an out-of-combat or flavor benefit?
  - If yes, would the concept-faithful choice cost them combat effectiveness?
  - If both answers are yes, split the currency or move the option.
- *How it's applied now:*
  - **Expertise** (combat-relevant attributes) vs **Skill Points** (skill-check-only attribute bonus, skills, ribbons, extra spell/maneuver choices).
  - Caution against healing and party-buff passives competing with combat picks.
  - Caution against Intelligence granting Skill Points as a combat-stat reward.
- *Final form:* "I agree with the design bible section to include stuff like 'don't make players pick between things in different arenas of play, especially if those arenas are unequally represented in the mechanics'." [p.1493]. **STATED / ENDORSED**
- *Evolution:*
  1. [p.298] Origin as two point pools: "I'll call these 'skill points'… 'expertise points'". Plus the failure mode: "If you can spend less mechanically valuable 'roleplay' points… on getting your strength or agility up to 3 and doing so is a big advantage, then every character should do that, even ones who are supposed to be very small or very clumsy."
  2. [p.565] Generalized: "I don't want players to have to choose between spending character creation points/decisions on what's mechanically helpful… and what is an accurate representation of the character. If I have to spend skill points on dodging or on dancing and the system uses dodging a ton but never references dancing, the system is implicitly pushing players to not 'waste' resources on dancing."
  3. [p.1277] Extended to abilities: "to prevent the 'it's optimal to take the party buff ability but that's just a boring passive that doesn't enhance the experience of playing my character' issue when different arenas of play are impacted by abilities bought with the same character building resources". And to stat rewards: "I want to be careful treating the more roleplay-y arena of play skill points as a valid reward for spending mechanically heavy combat-y arena of play expertise points".
  4. [p.1409] Fictional justification: "A +3 int character from skill points is just as smart as a +3 int character from expertise points, but the latter knows how to apply that intelligence to stressful situations like combat".

**Crossing arenas, including time scales, is a red flag, not a ban.**
- *Rule:* An arena can be a kind of play (combat, exploration, social) or a time scale (one fight vs the campaign: rest, travel, downtime). A bonus bought in one arena that pays off in another needs a strong reason. Such crossings usually end with the value depending on something the player doesn't control: how often a situation comes up, or how the GM paces rests.
- *Source:* "There's nothing *inherently* wrong with crossing arenas of play, but it seems to usually lead to problems like this in some form, and I consider it a big red flag in a design. It's why I separated AP and EP from SP as early as I did in the design process (Starsector not doing this for in-combat and campaign map bonuses in its skill system is one of the few design qualms I have with it)." [C:2026-11-05]
- **STATED**
- *Applied:* Strength's odd values as +1 nightly HP recovery. HP is combat-relevant, but recovery's value depends on how many fights fall between rests.

**Related principles:**

**No auto-pick or mandatory attributes; don't hang core resources on one stat.**
- *Source:* "I don't want to have constitution be an auto-pick" [p.163]. "having Strength also give extra stamina might make it too important a stat for every build" [p.330]. "I don't think I want stamina regen tied to stats like strength since that's such a core stat it'd basically be mandatory." [p.783]. "it doesn't make sense to give such an important feature [stamina refresh] to any single one of them" [p.117].
- **STATED**
- *Note:* Max stamina ended up including STR via HP [p.1469, R3:11]. That's a deliberate small exception you accepted. You've since flagged STR's +1 HP as "suspect since this scales poorly at higher levels with the rest of the rules" [R1:A15].

**Overlapping sources must differ by when they work.**
- *Rule:* When two attributes feed the same thing, each needs a condition the other lacks. Otherwise the attribute with more bundled benefits wins.
- *Source:* "AGI also gives dodge and works when disarmed while FIN works fine when wearing armor. AGI gives movement alongside initiative while CUN will get some other undecided bonus to go alongside initiative." [C:2026-11-05]
- **STATED** (as the reasoning behind the current overlaps)
- *Note:* packet 0.11.3 shelves Dodge Defense (H-8). Agility still differs from Finesse: its defense bonus works disarmed and adds to Ranged Defense.

**Base attribute bonuses are simple, passive and quick to apply.**
- *Rule:* What an attribute gives on its own should be a straightforward, non-active improvement that takes little table time and no arbitration. That usually means a number, a number-like change (a wider crit range on a die), or a simple grant (an AP). Effects that are specific, situational or active belong in abilities, even when they're keyed to an attribute.
- *Source:* "The base stat numbers should be, well... often numbers or other number-like modifications (like crit range on dice)/very straightforward and 'simple' improvements (like granting AP)." On rephrasing it: "simple/straightforward non-active abilities that don't require much game time or arbitration." [C:2026-11-05] Applied: a quick-draw item, adjusting a committed attack, and knowing an enemy's stats were each judged "more like an ability than a feature of a base stat".
- **STATED**

**Odd values give useful but optional bonuses; the most appealing bonuses go on even values.**
- *Rule:* A value-1 bonus costs 1 Expertise, so it must be worth having but never mandatory for anyone optimizing. Strong effects such as defense value go on even values.
- *Source:* "the odd values were given useful but not mandatory things - the really appealing options like defense number bonuses were intentionally put on even values. I'm not opposed to a lot of characters eventually buying level 1 in a range of stats, but it shouldn't be completely mandatory for anyone even thinking about optimizing at all." [C:2026-11-05]
- **STATED**

**Dumping should gain little, and being average should be cheap.**
- *Source:* "'dumping' intelligence should get them very little. If they want to play an average intelligence fighter, ideally it would be pretty cheap… so that it's very easy to not dump a stat unless you actively want to." [p.1434]
- **STATED**

**Many characters taking a point or two in most attributes is a healthy sign, not a failure.**
- *Rule:* It's what the principle above produces. The failure is skipping a point being crippling.
- *Source:* "is it really bad if most characters eventually want to take a point or two in most abilities? Not doing so shouldn't be crippling so we don't discourage oddball roleplaying too much, but if that's eventually good enough a good portion of the time, then that seems like it's maybe a sign of a well balanced and interesting array of choices?" [C:2026-11-05]
- **UNCERTAIN** (you asked it as a question)

**Don't force a roleplay identity on a build.**
- *Source:* "want to play a blaster? I guess you need to be book smart" (as a worry) [p.122]. Magic should be optional for anyone, and mental stats shouldn't be dump stats for non-casters [p.124].
- **STATED**

**Optional iconic fantasies come from abilities, not mandatory base-gear archetypes.**
- *Rule:* Don't twist the base equipment rules to enforce genre stereotypes (unarmored duelists, unshielded Rogues, unarmed Monks). Without a specific reason to go without, characters are expected to use practical gear such as light armor or a shield; specific abilities (**Martial Artist**, **Brawler**, **Poised Guard**, future duelist abilities) open and reward those optional playstyles for characters who want them.
- *Source:*
  - On unshielded single-weapon builds: "I don't necessarily need to copy the rogue unshielded archetype, and can add duelist-centric abilities to open that playstyle around when you might consider taking 1 or 2 STR to get real shield benefits." [C:2026-11-27]
  - On unarmored builds: "Why is the duelist unarmored? I figure that unless there's a specific reason to be unarmored, everyone would at least use light armor." [C:2026-11-28]
  - On unarmed Monks: "I'm debating adding unarmed support as a set of monk/barbarian (and maybe fighter but not sure) actual abilities. I don't imagine monk will require unarmed or even encourage it as much as 5e, but the fantasy is probably fun." [C:2026-12-02]
- **STATED** (the concrete rulings); **ENDORSED** (generalized wording, [C:2026-12-04])

**Prefer soft stamina-cost gradients over hard binary loadout bans.**
- *Rule:* Where an ability or rule favors a lighter loadout (unarmored, shieldless, light gear), prefer a rising stamina cost rather than an outright prohibition, so the iconic loadout stays cheapest without turning armored or multiclass builds into dead Ability Points.
- *Evidence:*
  - **Poised Guard** moved from an unarmored/shieldless ban to `+1` held stamina per armor tier and `+2` for a shield, stacking (packet 0.12.4) [C:2026-12-02, C:2026-12-03].
  - **Armor** Strength requirements add `+1` stamina per action per point of Strength short rather than banning armor or subtracting attributes (packet 0.12.1).
  - **Magic** (`Direction Being Explored`) explores `+1/+2/+3` stamina surcharges for casting in light/medium/heavy armor as an alternative to the current hard ban [C:2026-11-26].
- **ENDORSED** (assistant synthesis from 2026-11-25 to 2026-12-03 chats, accepted [C:2026-12-04]; confirm exact wording before canonizing)

**One stat per skill, with clear boundaries.**
- *Rule:* Split a skill rather than let it float between stats.
- *Why:* Floating skills make players argue for their best stat, and GM-side adjustments are invisible to players.
- *Source:* "it'll just encourage players to always try to argue for their best stat" [p.39]. "it might feel bad to have the DM make ad hoc adjustments to the roll in ways the player can't interface with" [p.67]. GM exceptions are allowed "as an actual exception to the rules" [p.75].
- **STATED**

**Character building should have the same interplay as combat.**
- *Source:* "it feels like there's no interplay of mechanics present in character creation the way there is in the stamina-based combat… make character building more than just 'I pick the ability from the list'" [p.428]
- **STATED** (goal; method open)

**Purchases should feel like something happened.**
- *Rule:* Core features are strong and near-mandatory. Opening a new tree is worth more than going deeper in one.
- *Source:* "I worry it'll feel bad to spend an ability point and have nothing happen." [p.1687]. "I want to make them pretty good so they'd be nearly mandatory picks either way" [p.1673]. Ability-point purchases should be "an actual power boost rather than just being more versatile" [p.1054].
- **STATED**
- *How it's applied now:*
  - Tier-unlock abilities cost an AP and "will probably have minor benefits that fit the overall theme of the tree".
  - They also give a home to "fitting mechanics that people might not choose to unlock if given the choice to buy them normally" [R1:A14].
  - Tier-unlock mini-abilities work best when noticeably weaker than standard features—such as playstyle-smoothing perks (**Battle-Ready**, **Quick Hands**: "the sort of small bonuses that make certain playstyles a lot smoother" [C:2026-12-02]), narrow thematic perks (**Cornered**, **Stand Your Ground**, **Duck and Roll**), or guarded mechanics like HP-for-stamina (**Tear Free**)—so climbing a tier remains a real opportunity cost: "Not that they're purely ribbon abilities, but I do think it works best when those abilities can be much weaker than standard abilities." [C:2026-12-01] **STATED**
  - *Breadth vs. depth across tiers:* deep trees shouldn't trivially obsolete breadth ("Hopefully even aside from having no real abilities for a while, having N lower level abilities will continue to be more powerful than N-5 high tier abilities for N meaningfully greater than 5" [C:2026-12-01]), and trees are expected to be deeper and larger than 3–4 tiers / ~15 abilities over time, with branching subtrees still open [C:2026-12-01]. **STATED**
  - Unlocking a tree is just buying its first, core ability. There are no separate tier-tree unlocks [R1:B12, R2:8].

**Don't sell what the core mechanics already do.**
- *Rule:* Generic active abilities such as "Riposte" or "Parry" (chosen buttons) aren't bought with Ability Points. The normal combat mechanics already represent them, read the right way. Passive triggers on mechanics the rules already track (such as perfect-block triggers or hold triggers) are distinct and can fit.
  - Abilities that change how a particular set of weapons is used fit (Great Weapon Training; Dual Wielding was later shelved in packet 0.12.1), but they should be few and handled with care. Weapon specializations aren't meant to be a full set of abilities.
  - Where there's a choice, prefer an ability that helps broadly but helps some situations or builds more than others.
  - Simple bonuses are fine too, as a way to balance trees against each other and shape how a tree progresses.
  - Be wary of abilities that trade HP (a between-fights resource) for power inside a fight; where an HP-for-escape trade fits (Tear Free), prefer a tier-unlock slot rather than a standard combat feature. [C:2026-11-22]
- *Source:* "I can imagine adding abilities with simple bonuses as a way of adjusting balance between trees and shifting tree progression, so this isn't a universal principle. Maybe a better way to put it is that I don't plan on adding generic active abilities like 'Riposte' or 'Parry' as ability point costed abilities. The assumption is that those are already represented implicitly via an interpretation of the normal combat mechanics." Weapon-specific abilities: "I don't anticipate having this be a full set of abilities … but there will probably be other abilities that benefit specific weapons in certain ways (though I want to be very careful with how I do that, and when it's an option I prefer abilities that are broadly beneficial but are more beneficial in certain cases/for certain builds than for others)." On replacing the candidate abilities: "None of the existing abilities there actually reflected what I expect abilities to look like"; Great Weapon Training "feels like the right sort of enhancement of a particular set of weapons. Potentially powerful and meaningfully changes the style of using them, but not just by making the damage numbers better." [C:2026-11-18] On passive triggers and HP-trading wariness: [C:2026-11-22] (summary from design chat; not verbatim quotes).
- **STATED** (2026-11-18); **ENDORSED** (2026-11-22 clarifications)
- *Related:* the principle above asks for "an actual power boost rather than just being more versatile" [p.1054].
- *History:* first recorded on 2026-11-18 as "abilities should change how something is used, not just make its numbers better". You narrowed it the same day: simple bonuses have a place, so that isn't a universal rule.

**Avoid "subclasses but more complicated" and GM-dependent builds.**
- *Source:* "If the packages are too clearly defined or don't have much ability overlap then I've just made subclasses but more complicated." [p.1605]. On the ranger problem, and on GMs' enemy choices skewing builds [p.1605].
- **STATED**

**Three binary "tree coins" serve as a placement check, not hard boundaries.**
- *Rule:* The four martial trees are distinguished along three binary contrasts so every pair of trees differs on at least one: **reactive vs. proactive** (Fighter/Monk vs. Barbarian/Rogue), **absorb vs. avoid** (Fighter/Barbarian vs. Rogue/Monk), and **gear vs. body** (Fighter/Rogue vs. Barbarian/Monk). Use them as a sanity check when placing or auditing abilities (for example, moving **Riposte** to Rogue Tier 1 / Monk Tier 2 for Rogue's gear orientation), never as hard boundaries.
- *Source:* You proposed reactive vs. proactive first and asked for coins distinguishing every pair of trees; on Claude's three coins: "Nice, that's what I was looking for." Later: "I agree that these aren't hard boundaries." [C:2026-11-22]
- **STATED / ENDORSED**

**Keep an ability's defining trade-off alive across tiers.**
- *Rule:* If a higher-tier ability removes or transcends a lower-tier ability's defining trade-off, put real tier distance between them so the trade-off isn't just a brief speed bump—and where a higher-tier feature would supersede a lower-tier one, require the lower-tier one as a prerequisite (as **Hold the Line** requires **Hard to Shake**).
- *Source:* On keeping the shelved **Paired Blades** at Tier 3 above Tier 1 **Dual Wielding**: "I considered moving Paired Blades down to tier 2, but then the dual wielding tradeoff is just a tiny speed bump before you no longer need to make that decision." [C:2026-11-24]. On **Hold the Line**: "Maybe make Hold the Line require Hard to Shake?" [C:2026-11-24].
- **STATED** (concrete rulings); **ENDORSED** (generalized wording, [C:2026-12-04])

**Multiclassing shouldn't inflate resources, nor feel bad.**
- *Source:* Strain as "a shared resource pool… so you don't get more total ability usage by multiclassing" [p.998]. On a main-tree-only rule: "That'd make multiclassing kinda suck more than I want it to" [p.588].
- *How it's applied now (packet 0.12.0):* with strain shelved (H-10), cores no longer share a nightly pool; instead, core designs aim to compete for existing in-fight bottlenecks (ready stamina, held stamina, escalation, loadout/posture) so dipping buys tactical mode-switching rather than free orthogonal stacking (design chat, 2026-11-24; assistant framing endorsed in direction, not verbatim).
- **STATED** (original principle)

**Keep core-economy parameters uniform across characters.**
- *Rule:* Roles come from *efficiency*, not pool size.
- *Source:* "they'll each spend the same amount of stamina more or less efficiently at various tasks to define their roles" [p.334]. Class-varying regen "seems like a balance nightmare" [p.783].
- **STATED**

**Secondary stats should matter, unlike 5e's "one important stat".**
- *Source:* [p.1178]. "abilities will let each stat play a capable offensive and/or defensive role depending on character build, but the basic stat bonuses will lean in those directions" [p.1192].
- **STATED**

**Trees grant access; attributes set how much you get from each.**
- *Rule:* Attributes form a layer running on top of the class trees but not parallel to them. Your attribute spread decides how much you get out of each tree you open, and which parts of each tree are worth buying. A tree doesn't dictate one stat. Players mostly follow the parts of a tree they have the stats for, take the occasional off-stat ability that's especially strong or fitting, and plan their attributes to match.
- *Qualification:* This isn't a strict ban on hard attribute prerequisites, double tax (AP plus attribute investment), or abilities that do little or nothing at Stat 0 when the payoff warrants it. "That design intent wasn't meant to be applied that strongly, and I'm not convinced that the double tax is *necessarily* bad if the ability is powerful (similarly, some abilities not being good or even not doing anything with 0 stat investment isn't necessarily bad even if given the choice I'd prefer to have some of them work like you described)." [C:2026-11-29] **STATED** (Also open: whether `1 + stat` or `stat (min 1)` is better for scaling, since `1 + stat` slightly encourages 1-Expertise dips [C:2026-11-29].)
- *Source:* "I really like attributes as a layer running on top of but not fully parallel to the trees - how you invest in attributes determines how much you can get out of each multi-tree and how valuable each part of the tree is. That kind of layering sounds like it's the sort of thing that adds depth to a character creation system." And from 5e: "Knowing which spells work well for multiclassing w/ lower casting stats and which are worse unless you invest in the stat was one thing I remember liking in 5e." [C:2026-11-05]
- **STATED**
- *Related:* rushing the main stat is the failure, not maxing it. "I'm not immediately bothered by an optimal wizard eventually wanting 6 INT, though if an optimal wizard always rushed 6 INT before going into other stats then that would be a problem." [C:2026-11-05]

**Spells and abilities: the core from the casting stat, riders from the ability's own stat.**
- *Rule:* A spell's core effect scales with the casting stat of the tree it's cast from. A secondary effect (the rider) is a fixed property of the spell and scales with the stat that fits its fiction. A spell shared between trees then suits some trees better than others with no special rule: a Cunning bard gets the most from a Cunning-rider enchantment without investing in another attribute. The core must stay worth taking at a low rider stat, and the rider must still make that stat worth having.
- *Source:* "Maybe an enchantment wizard spell gets to target extra people based off of your cunning and an abjuration ability gives a temp hp equivalent that increases with your will. If these are properties of the spell across trees then it could naturally make certain spells fit more easily into certain trees. A bard whose main stat is cunning wouldn't need to invest in another attribute to get the most out of the spell. This would require some attention to make the spell not useless for the enchantment wizard at a lower cunning while still making cunning useful." [C:2026-11-05] The core/rider split is Claude's framing of this.
- **ENDORSED**
- *Note:* some martial abilities may key only off mental stats. The pattern is a default, not a requirement.

**A stat's value from abilities counts only if anyone can reasonably take those abilities.**
- *Rule:* Builds may want some attributes more than others, but every attribute should give *some* benefit. "Used by abilities" counts as a core feature of an attribute only when those abilities are open to any build, not locked in one class tree.
- *Source:* "it's fine (maybe desirable) for some builds to want some stats more than others, but ideally there'd at least be *some* benefit to a stat. In order for me to feel comfortable counting 'used in abilities' as a proper core feature of a stat I'd want anyone to at least have the reasonable option of taking those abilities (even if many don't)." [C:2026-11-05]
- **STATED**

**Choices that aren't fun to make shouldn't be build choices.**
- *Rule:* Strain capacity was level-only (now moot since strain is shelved in packet 0.12.0, H-10). The principle still stands: don't turn unfun maintenance stats into build choices.
- *Source:* "I think that strain will probably be solely level dependent. Not necessarily because it's too powerful to be given as a choice, but because that sort of choice is not very fun." [C:2026-11-05]
- **STATED**

### 3.5 Balance and GM

**Balance must hold up across GM pacing, rest frequency and fight length.**
- *Source:* "this DM's style of running a game is making my character randomly weaker or stronger, which isn't something I can really plan around… I do want the game balance to be resilient to a range of combat lengths" [p.1097]. The 5e adventuring-day problem [p.441]. Rest frequency skewing classes [p.472].
- **STATED**

**A long-term resource is acceptable when the player can cash it in within any one fight.**
- *Rule:* Prefer long-term resources whose worth falls to zero under sparse pacing rather than becoming a trap. The player can always spend them inside a single fight.
- *Contrast:* 5e's short-rest resources quietly become long-rest resources when there's one encounter a day. High HP recovery doesn't break that way: with one fight a day, the player spends it by accepting more wounds, knowing they'll heal tonight.
- *Limit:* This removes the trap, not the variance. With long gaps between fights everyone heals fully anyway, and the bonus is worth nothing.
- *Source:* "the player can to some extent still get value out of high recovery by taking more damage in a once-a-day fight at no penalty, while short rest resources just unavoidably become long rest resources if there's only one encounter per day." [C:2026-11-05]
- **STATED**

**No mechanic should push the group or GM to adjust pacing to keep one player on an equal footing.**
- *Rule:* If one character's rest or recovery needs set the party's downtime (the slowest healer decides when everyone moves on), the table feels pressure to change its pacing so as not to be "mean" to that player. Treat that as a design failure, whichever character it falls on.
- *Source:* "I don't like it when a mechanic kinda pushes a group or GM to adjust things like pacing to 'put everyone on a fair equal footing' because they don't want to be 'mean' to a player." [C:2026-11-05] It generalizes strain's intent that one class's rest needs shouldn't hold the party hostage [p.553, p.1041].
- **STATED**

**Imperfect, uneven scaling is fine, even good, if it means fewer special rules.**
- *Source:* "things not being 'perfectly balanced' and scaling unevenly can often make a system way more fun to interact with because there are interesting bumps to find that haven't been 'sanded off'… It also lets you make fewer very specific rules, which is a big plus." [p.1066]
- **STATED**

**Opt-in complexity is OK only if it isn't the optimal path.**
- *Source:* Over-specializing is "opt-in (as long as it's not the actual optimal choice, which I want to avoid)" [p.1059].
- **STATED**

**Don't add asymmetry until there's evidence for it.**
- *Source:* "probably fine to not do that unless I see an active reason to." [p.1697]
- **STATED**

**Express differences as tendencies, not special rules.**
- *Source:* "> Notice I never needed a rule saying: Divine spells cost less stamina. It's just that many divine spells happen to. — Yeah, that's exactly what I had in mind." [p.1097]
- **ENDORSED**

**Dice are the GM's tool.**
- *Rule:* Don't gate when rolls happen. Avoid mechanics tied to roll frequency or strict pass/fail.
- *Source:* "I want to preserve the dice as a tool for the DM to employ however they see fit, even if it's just to establish a vague vibe" [p.1452].
- **STATED**

**Give GMs balance-tested defaults they can override.**
- *Source:* NPC profiles: "This gives the DM a balance tested default that implies the best way to play the system, but still lets them override that" [p.1294].
- **STATED** (in a proposal). The NPC-profile mechanism is **SHELVED** (H-6) [R2].

**PCs and humanoid NPCs share mechanics.**
- *Source:* "It'd feel weird to not have them use the same mechanics, and having them function differently might make it hard to make abilities that interact with an opponent's stamina." [p.241]
- **STATED**
- *Clarification (shared combat mechanics, not PC levels or ability suites):* "I doubt it'll frequently be actual peer to peer engagements. IN that sense, I think that the 'players and NPCs use the same rules' quote from earlier was overinterpreted to mean that they get player levels and the same suite of abilities. I imagine that NPCs generally won't have things like second wind." On stat derivation: "Not sure exactly how I'll derive stats. I imagine humans can go below 'level 0' (and I've thought about PC-facing optional rules for that too). There'll probably be some kind of guidance for human NPCs but I'm not sure exactly what it is." [C:2026-12-19] **STATED**

**High-level characters should dominate low-level ones.**
- *Source:* [p.1388]
- **STATED**

### 3.6 Complexity and presentation

**Limit numbers that change constantly; avoid non-integer math, percentages and per-weapon lookup tables.**
- *Source:* "I don't want players to need to keep track of too many changing numbers" [p.1059]. "even '50% more expensive' is more mentally taxing than '+2 stamina'" [p.1066]. "I'd prefer not to require more complicated multiplication of non-integer numbers." [p.598]. "So I'd need another table to track for each weapon die?" [p.517].
- **STATED**

**A recurring rule must earn its per-attack cost, or it'll be resented or forgotten.**
- *Source:* "I worry the rule will either end up adding a new annoying thing to calculate or wind up forgotten." [p.1720]
- **STATED**

**A rule that adds a lot to think about should come up rarely, and saying nothing should mean "no".**
- *Source:* "It's probably healthy for holds to not be happening constantly, since they sound like they'd add a meaningful amount of additional mental load to the game." On the end-of-turn question: "Hopefully the question won't need to be answered unless it's a yes, they'll just say 'I'm putting a hold on X' and that signals the end of their turn." [C:2026-11-17]
- **STATED**

**Prefer changes that simplify a core mechanic while solving a problem. A new mechanic that comes up every turn has to earn a place among the core ones.**
- *Source:* on a stamina cap: "I still have the sense that this is layering a new core mechanic on a system that already has enough core mechanics. I liked the movement/off-turn action change because it simplified a core mechanic (two action tracks) while solving a problem. Holds are a new mechanic, but they (hopefully) don't come up every turn." The cap "might not be a bad mechanic and it might end up in the game", but not in the current version: "Whether this is because something else needs to be simplified to make room for a stamina cap or the cap itself needs to be changed, I'm not sure." [C:2026-11-17]
- **STATED**

**Abilities should extend already-tracked state rather than adding new resource piles or hidden counters.**
- *Rule:* Prefer abilities that add a trigger, target or conversion onto things the rules already track (holds, escalation, reach, dash phases, opportunity attacks) instead of introducing new stamina piles, per-round use counters, custom debuff states or cross-turn pending flags.
- *Evidence:*
  - **Steady Aim** reuses existing holds instead of a new stored-aim stamina pile [C:2026-11-22].
  - **Poised Guard** spends held stamina directly: "Moving held stamina off of a creature (but keeping it held) in order to be able to spend stamina differently was convoluted." [C:2026-11-24]
  - **Second Wind** uses a 0-stamina action (normal escalation) instead of a custom "winded" state [C:2026-11-24]; **Interpose** uses a base-1 action instead of a per-round counter or cross-turn shield transfer [C:2026-12-01].
  - **Ready Poise** reuses the opening dash phase instead of a new pre-fight window [C:2026-12-03]; **Tumble** tracks the rest of the current turn or dash phase instead of unbroken "move" boundaries [C:2026-12-03]; **Riposte** triggers immediately as an opportunity attack instead of tracking a cross-turn pending step [C:2026-12-01].
- **ENDORSED** (assistant synthesis from 2026-11-22 to 2026-12-03 chats, accepted [C:2026-12-04]; confirm exact wording before canonizing)

**Where the player has an obvious best choice, let them make it; don't write the order into the rules.**
- *Source:* on what comes off when you'd go over your maximum stamina with hold tokens out: "let's say it's up to you … That will be the universal rule - if there are rules that specify you take it out of the hold pool, then maybe you can drop that since it's assumed that the players can play optimally if they choose." [C:2026-11-17]
- **STATED**
- *How it's applied now (packet 0.11.1):* the rules note Stamina.

**Mirror the existing attack engine rather than adding a second resolution system.**
- *Source:* "I'm a bit nervous adding another resolution system like this - 5e's separation of attack roll vs saving throw comes to mind" [p.1909]. "The contested 2d12 rolls feel like they're rolling two sets of dice just to give each person something to do" [p.1878].
- **STATED**

**Defenses should draw on several sources, not one stat.**
- *Source:* "vs normal attacks, where multiple stats contribute and archetypes with low raw defense numbers can wear armor or cast defensive spells" [p.1949]. [p.1979]
- **STATED**

**Hidden modifiers to the other side's resolution carry a communication cost.**
- *Rule:* A bonus that lives on your character sheet but changes how the *opponent's* numbers resolve (armor penetration, say) must be announced every attack, or remembered for each creature after the first. Prefer bonuses that change your own side of the resolution (your costs, your options, your dice), or that show up openly in the roll.
- *Source:* On per-attribute armor penetration: "I'm worried this'll be a bit too much book keeping since armor penetration that comes solely from a stat sheet (as opposed to open dice rolls) needs to be communicated each attack (or communicated once per character and remembered for each relevant character after the first attack)." On an information effect: "again has a higher communication cost." [C:2026-11-05]
- **STATED**
- *Related — live enemy-stat comparisons:* comparing `target's Stat <= yours` (as in **Shove**) carries adjudication and stat-visibility overhead and can feel bad if many enemies out-stat you. On revealing Strength for **Shove**: "It should at least be known when (if ever) STR needs to be revealed in order to assess the power of the ability and play it at the table, which is worth noting." [C:2026-11-22] On stat-comparison abilities generally: "Are you worried that the stat comparison will be slow to adjuticate and/or feel bad if many enemies have higher in that stat?" [C:2026-11-29] **STATED**

**Resolve every offensive step before any defensive step.**
- *Rule:* The attacker does everything first: declare the target, declare stamina, roll, and add up the total. Only then do reactions such as diving for cover or declaring blocks happen.
- *Source:* "Keep all relevant offensive steps (declaring target, declaring stamina, rolling, adding up total) before defensive steps (reactions like diving for cover, declaring blocks, etc)." [R1:B11]
- **STATED**. No reason given. *My reading:* the defender always decides with full information, which fits "players need enough information to decide".

**Names shouldn't mislead or collide.**
- *Rule:* Avoid a term that means something different in D&D, or that overlaps an existing resource name. A term should also read naturally at the table.
- *Source:*
  - "Ideally don't call them actions since that'll be misleading" [R1:A4].
  - "Exertion might compete with strain and stamina in terms of overlapping meaning… it's a bit awkward to say 'I've done 4 exertions this turn'." [R2]
  - "Just call it an 'action' for now and make a note of the issues (misleading compared to D&D, implies multiple attack steps are treated as separate actions, etc)." [R7:CB-2]
- **STATED**. "Action" is a known compromise, not a choice.

**The core rules should be interesting on their own, without leaning on a big list of abilities.**
- *Rule:* The tactical interest should come from the shared core systems (stamina, commitment, blocking, movement), not mainly from a large catalogue of class abilities or spells.
- *Source:* "I'd like the core rules to be interesting without leaning on a big list of abilities" [R8].
- **STATED**
- *Related:* "It's possible I'll move the design in a direction without magic… but currently I'm guessing there'll be something like what you described." [R8] So magic's scope is open (§5).

**Keep the out-of-combat layer thin.**
- *Source:* "Is it weird to tack a thin 'roleplay arena of play' set of mechanics onto this detailed combat system?" [p.1402]. "mainly for out of combat (which will be rules light) purposes/roleplay" [p.132].
- **STATED** (framing; ChatGPT strongly agreed)

**Rules text: one home per rule, in your voice, with non-mechanical explanation where it helps understanding.**
- *Source:* [p.1474], [p.1546]
- **STATED**

---

## 4. Rejected alternatives (decision log)

| Rejected idea | Why | Replaced by | Ref |
|---|---|---|---|
| D&D-style 6 stats; Constitution; Charisma | Can't express nuanced concepts; Con would be an auto-pick; presence fits the mental stats | STR/AGI/FIN/INT/WIL/CUN | p.1, p.9, p.163 |
| Build as "size" | Wanted power, not bulk | Strength | p.9 |
| Stat as skill ceiling | Doesn't capture talent *and* training | Stat + skill added | p.39 |
| Stat substitution / approach-based skills | Players argue for best stat; invisible GM adjustments | One stat per skill, GM exceptions | p.39, p.67, p.75 |
| Dice pools | Too fiddly | Single roll + modifiers | p.39, p.87, p.774 |
| 5e Extra Attack alongside the stamina triangle | "messy and unnecessary" | Attack steps | p.176 |
| Separate to-hit roll | The damage roll *is* the attack; blocking is deterministic | No to-hit | p.783 |
| Diminishing damage/blocks per step on top of rising cost | Double penalty | Constant per-step amount | p.804, p.809 |
| Arrows only draining stamina | Can't be justified narratively | Arrows wound; cover, shields, blocking | p.186 |
| Regen as 1/3–1/4 of max | Breakpoint-sensitive | Half max, then flat 4 + round(level/10) | p.218, p.1469 |
| Stat-based or class-based regen | Makes STR mandatory; balance nightmare | Uniform regen | p.783 |
| Start-of-turn regen | Lets players zero their defense; wastes first regen; rewards going second | End of turn | p.127, p.788 |
| Full refresh / "do nothing" turn | Doing nothing sucks | Partial regen | p.221 |
| Four layers of max stamina; separate max-stamina damage track | Too much tracking | Max stamina = 6 + current HP + round(level/5). Damage reducing max stamina is shelved (H-2), not rejected | p.105, p.998, p.1277; R1; R3:11 |
| Max-stamina costs on ordinary abilities / as the casting limit | Cripples you after using abilities | Strain with stamina overage (later shelved, H-10) | p.446, p.474 |
| Overexertion (lower max stamina to gain stamina) | Superseded | Strain overage (later shelved, H-10) | p.334; R3:8 |
| Per-rest or per-fight uses for class cores | Rest-frequency imbalance; dislikes "X fights per rest" | Strain-cost cores (later shelved, H-10; replaced by in-fight trade-off cores in 0.12.0) | p.464, p.585 |
| Graze leaks bypassing armor, to end stalemates (the review-era Phase 1 lead) | Your reasons: grazing hits are exactly what armor should soak best, which is why armor values are small (0–3); you're wary of taking damage before armor is used up; and you want armor relevant throughout an attack, not a tacked-on step | Grazes stay soaked by armor. Packet 0.9.2's critical rule (+1 per critical die when anything gets past) and HP change took on the stalemates | [C:2026-11-06]; `claude/Crit_Rule_Alternatives.md`, `claude/Engine_Assessment_m5.md` |
| Swing-by-swing resolution: each attack step rolled and blocked in turn, perfect blocks priced by the swing they answer, armor as a pool for the whole attack | Your reasons: you liked that the defender sees less before blocking, but doubted it was worth the extra resolution time, and you had accepted rising block costs because blocks compounded across attack steps. The analysis behind it: pricing blocks by swing dropped the rising perfect-block cost that kept fights moving, and a hybrid that kept it worked but was slow at the table | All-at-once resolution (one total, one block declaration), with +1 per critical die and the HP raise (packet 0.9.2) | [C:2026-11-06] to [C:2026-11-08]; `claude/Exchange_Rules_Tentative.md`, `claude/Exchange_Proposal_Optimal_Play.md` |
| Per-tree strain pools with stat-keyed recovery | Multiclass inflation; non-integer math | Single shared pool (later shelved, H-10) | p.588–598, p.998 |
| Fractional "commitment coefficient" for heavy weapons | Needs per-die tables; later steps cost more and give less | Base cost + stat multiples | p.517 |
| Stat applied once per attack (not per step) | Breaks multi-target attacks | Stat per step | p.522 |
| 5e double-damage crits; reroll-chain crits | Doesn't fit; infinite damage at high FIN | Armor ignore + HP doubling after cap | p.751, p.754 |
| Pure-luck crits | Crits should be skill | FIN crit range; aim | p.751, p.1235 |
| Deterministic aim (flat FIN per step) | "barely any uncertainty" | 1d6 + FIN | p.1226 |
| Growing aim die (d4→d12) | More aim would mean fewer crits | 1d6 + FIN | p.1226 |
| "Pressure" vs "Wound" as two tracked numbers / game terms | Not tracked separately; just a cap | "damage" (the Max HP Damage cap itself is shelved, H-1) | p.1200, p.1471; R1:A2 |
| Shorter in-world turns to fix dogpiling | Bogs down combat | Off-turn movement (since packet 0.11.0, the dash and the dash phase) | p.762 |
| Paying stamina for normal on-turn movement; aim penalty for moving | Don't discourage movement | Free on-turn movement | p.1274 |
| Facing; "maneuver" keyword; free disengagement | Facing is a new concept used nowhere else | Pay stamina to deny OAs (now per enemy per square; see §4.1) | p.1349, p.1355, p.1361 |
| Main-hand shield rule | "not important enough to need a rule" | One shield, +2/+2 | p.1481 |
| Extra strain for buying school ranks early | Wrong resource | Stamina surcharge (strain later shelved, H-10) | p.1059 |
| Stamina-cost reductions on mastered spells | Growing pools cover it | Strain reductions only (strain later shelved, H-10) | p.1059 |
| Percentage surcharges | Mentally taxing | Flat surcharges | p.1066 |
| Stamina refund next turn for big spells/shots | Bookkeeping | (dropped "for now") | p.1072, p.1142 |
| Blanket spell discount for gishes | Too broad | Specific hybrid abilities | p.1090 |
| Hard rules for tradition differences | Unnecessary | Tendencies in spell lists | p.1097 |
| Skill permission gates; Daggerheart-style hope/fear; strict DCs | Restricts GM use of dice | GM-discretion rolls | p.1452 |
| +2 per skill rank; hard caps on specialization | Number inflation; soft caps suffice | +1 per triangular rank | p.1439 |
| Skill-point attribute bonus 0–3 at 2/4/6 | Dumping too cheap to avoid | 0–4 at 1/2/4/7 | p.1434–1439 |
| Stat-subtraction injuries | Unfun "just subtract numbers" | Injuries that change options (shelved, H-3) | p.368, p.371 |
| Quick-killing wounds in the top injury tier | That tier is for lasting harm | "Permanent" tier (shelved, H-3) | p.386 |
| Opposed 2d12 rolls for control effects | Dice just to give both sides something to do | Attack-like control (shelved, H-4) | p.1878 |
| Control damage-disruption at 1 per 5 damage | HP is ~6, so it's too weak | 1:1 (shelved, H-4) | p.1923 |
| Control defense = 1 + attribute | Too swingy; multiplies weak saves; GM-dependent | (open; shelved, H-4) | p.1949 |
| 5e save-or-suck | All-or-nothing | Progressive control | p.152, p.1858 |
| Separate tier-unlock currency / auto tiers every 10 levels (post-export, ChatGPT's); unlocking "tier trees" as separate things | You wanted no special point type | Tier-unlock abilities bought with AP; core abilities cost +1 AP per core owned | p.1649; R1:A14, R1:B12, R2:8 |
| Dash action / escalating extra on-turn movement (ChatGPT's) | Wrong chase dynamics | Flat 1 per extra square; +1 square per purchase per odd AGI. Reversed by packet 0.11.0, which adopts an escalating dash (see §4.1) | p.1706–1712; R3:6 |
| "Exertion" as the name for an on-turn step | Overlaps stamina and strain; awkward to say | "Action" (provisional; issues noted) | R2; R7:CB-2 |
| Flat −1 AGI/FIN/CUN armor penalty | (not stated) | −1 FIN and −1 AGI per STR below a threshold (placeholder) | R1:A15; R2:5 |
| ChatGPT's dying track (death at 3 Shock, +1 per round) | (not stated) | System Shock: start at negative HP, roll each turn, die at 10 Shock or −10 HP | p.608–612; R2, R4–R6 |

*ChatGPT's own suggestions that you simply never took up aren't listed here. They're not "rejected"; they just aren't canon. See §8.*

### 4.1 Decisions your rulings reversed

These are earlier settled positions that the rulings changed. Each is recorded so the old reasoning isn't mistaken for the current rule.

| Earlier position | Now | Ref |
|---|---|---|
| OA avoidance paid per decision [p.1355], then once per enemy per turn [p.1361] | 1 stamina per enemy per square left, flat | R1:A3; R3:1 |
| No Finesse requirement to OA with heavy weapons ("reach already widens the window") [p.1375] | An OA spending cap of 1 + odd FIN means bigger-weapon OAs effectively need Finesse or an ability | R1:A8; R2:1 |
| Packet: +1 stamina available for OAs each round | Cap on spending per OA, as above | R1:A8 |
| Packet: each ranged shot surcharged, aim steps exempt | Shots cost a flat base; aim steps are surcharged actions | R1:A4 |
| Packet: off-turn movement has its own progression | Off-turn movement and OAs share one off-turn track | R1:A6; R1:B4 |

**Changed again since, by later packets.** The table above is as of the 2026-11-01 rulings. Its second to fifth rows have moved on, and two more positions from that date were reversed:

| Position as of 2026-11-01 | Now | Ref |
|---|---|---|
| A spending cap of 1 + odd FIN on each OA | No cap, so no Finesse bonus to it (packet 0.9.1), then a one-step placeholder outside escalation (packet 0.11.0). Packet 0.11.1 restored the 1 + odd FIN cap, with held stamina adding to it (§3.1) | Packets 0.9.1, 0.11.0, 0.11.1; C:2026-11-16, C:2026-11-17 |
| Shots cost a flat base; aim steps are surcharged actions | A shot is an action too | Packet 0.10.0 |
| On-turn and off-turn costs use separate tracks; off-turn movement and OAs share the off-turn one, which resets at the start of your turn | One escalation counts every action. It resets only when your turn ends. OAs are outside it | Packet 0.11.0; C:2026-11-16 |
| Extra on-turn movement is a flat 1 stamina and isn't an action [R3:6; ledger MV-1]. An escalating dash was rejected for its chase dynamics (§4) | Bought movement is a dash, on your turn or off it: an action, 1 + your escalation. The chase concern stands and is left to later ranged-side changes (§5, item 21) | Packet 0.11.0; C:2026-11-16 |
| Off-turn movement comes after any creature's turn [R1:B3]; no order is given when several creatures move | A dash phase before every turn, the first turn of a fight included. Of those who want to dash, the highest in initiative goes; then anyone may say so again | Packet 0.11.0; C:2026-11-16 |

### 4.2 Shelved, not rejected

These are deliberately out of the current rules, but they're candidate solutions to raise when their problem comes up. Details are in the ledger's Part H.
- **H-1 Max HP Damage:** caps how much of an attack can wound. It's your initial proposed fix for ranged aim lethality, and it differentiates STR, AGI and FIN [R1:A2, R2:11].
- **H-2 Damage reducing max stamina:** would allow "out of the fight" before 0 HP. Excluded for complexity, "but worth seriously considering" [R1].
- **H-3 Lingering and permanent injuries** [R2].
- **H-4 Control effects / extended contests** [R2].
- **H-5 Spellcasting:** overall ideas only [R2].
- **H-6 NPC aggression profiles** [R2].
- **H-7 Stamina cap (hard flux):** pressure that sticks, by keeping some stamina spent on defense from coming back. Shelved as "layering a new core mechanic on a system that already has enough core mechanics"; it "might end up in the game" [C:2026-11-17].
- **H-8 Dodge Defense:** an avoid-only defense for what you can't block with a weapon or shield. Shelved "for now" in packet 0.11.3, since nothing in the game used it yet [C:2026-11-19].
- **H-9 Recovery holds:** held stamina with no target that comes back with extra recovery, as a way to let contact itself be the pressure. Shelved because it mostly pays whoever can't be reached, and "just isn't really doing what I want it to do" [C:2026-11-21]. Held stamina as a cost for abilities is not shelved with it.
- **H-10 Strain:** a rest-recovered pool for class cores and spells. Shelved in packet 0.12.0 because gating class cores on a nightly pool made class balance depend on GM fights-per-day pacing, added a second tracked pool in a one-pool system, and HP already carries lasting cost between fights [C:2026-11-22 to 2026-11-24].
- **H-11 Weapon proficiencies:** per-weapon training gates (granted by class cores or bought with Expertise; lists were TODO). Shelved in packet 0.12.1 in favor of treating weapon competence as Expertise invested in relevant attributes, letting any melee weapon grant Melee Defense's weapon bonuses, and keeping Expertise for attributes only [C:2026-11-25].
- **H-12 Dual wielding:** the universal +1 Melee Defense from carrying a second melee weapon, plus the exploratory Rogue Dual Wielding and Paired Blades candidates. Shelved in packet 0.12.1 because without general off-hand attacking rules it worked mostly as a passive shield-grade Melee Defense stat stick (enabling Monk MD 4 + Poised Guard, caster/2H/archer quick-draw MD 3, and longsword + shortsword FIN-0 OA combos while penalizing empty-off-hand single-blade concepts); reasonable chance of returning in some form [C:2026-11-26].
- **Post-0.12.1 shelved items and candidate directions (recorded in `rules/Not in This Version.md`, no ledger H-ID):**
  - **Covering Hold** (shelved packet 0.12.3): Fighter Tier 1 hold-triggered ally-protection OA; rarely fired under Reach-1 shields while Reach-2 shields broke chokepoints. Replaced by **Interpose** [C:2026-12-01].
  - **Odd Intelligence core-ability discount** (shelved packet 0.12.3): helped only multiclassers and dropped a 2nd tree's strong Core to 1 AP at INT 1; worth revisiting if class trees later use subtrees or spell-school tracks [C:2026-12-01].
  - **System Shock** (shelved packet 0.13.0): separate 0–10 Shock track and `2d12 + Will` dying roll replaced by direct-HP dying (`−Max HP`, `2d12 + Strength`, single-roll `2d12 + Intelligence` help) for a simpler baseline; kept in case a multi-step tug-of-war or Will's dying role is wanted back [C:2026-12-03].
  - **Quiet-turn stamina recovery breather** (candidate direction, packet 0.13.0): `max(floor, current + recovery)` on a quiet round as a catch-up floor without giving safe backliners burst-and-coast cycling (explored alongside **Recovery holds** H-9) [C:2026-12-03].

---

## 5. Recurring tensions and open questions

These are the threads you kept returning to. Most are unresolved. Item 1 is the problem you said you want to tackle first.

1. **Ranged aim lethality.** Aim adds damage, and nothing currently stops that damage from wounding.
   - *Since packet 0.10.0:* the aim limit stops it: a shot's HP loss can't exceed the weapon's damage roll, so aim dice never wound (rules note Aim). Ranged lethality at normal ranges is still untested (Open Questions).
   - You called this an unsolved problem and "one of the first I have Claude try to help me solve".
   - Max HP Damage (H-1) is your initial proposed fix [R2:11, R1:A2].
2. **Arithmetic load of the core attack.** The tension at the heart of C1:
   - "Is this sort of stamina math going to be annoying?" [p.987].
   - "potentially a lot more than even Pathfinder or GURPS" [p.2036].
   - Reference tables were accepted; tokens are an option.
3. **Is each subsystem worth its complexity?**
   - Per-weapon triangles, strain and the max-stamina track [p.998].
   - Max HP Damage [p.1720]. Now shelved, partly for this reason.
   - Control [p.1967]. Now shelved.
   - Earlier: stats in everything [p.145].
   - Damage reducing max stamina was shelved for complexity [R1].
4. **Telegraphing lethality with numbers that hide it**, given GM variance and homebrew monsters [p.231, p.917–921, p.1276, p.1286]. Unsolved.
5. **Mental stats' combat role.** "These still don't feel solved to me" [p.853, p.1277, p.1909]. They're "just not fully defined"; Cunning's initiative bonus is a placeholder [R1:B10, R2:6].
6. **Expression vs optimization in builds:**
   - Agility as a universal stat [p.308].
   - Two kinds of the same attribute (Expertise vs Skill Points) [p.1409].
   - Skill value depends on how skills are split and how often they come up [p.1446].
7. **Rest and long-term resources:**
   - *Since packet 0.12.0:* strain is shelved (H-10), so HP (slow nightly recovery, no HP-restoring magic) is currently the only between-fights resource. Magic's cross-fight limit remains TODO (H-5).
   - Should rests be tied to a night? [p.441, p.553]
   - Should long-term resources exist at all? [p.726, p.998]
   - Per-rest parity between martials and casters [p.472, p.1128].
   - Strain recovery: per night, or 1 per 6 hours of rest [R1:B14, R2:9] (moot while H-10 is shelved).
8. **Breadth vs depth** for casters and trees:
   - Spell variety without slots [p.354, p.530]. Spellcasting as a whole is shelved for now (H-5).
   - Tier-unlock nodes, multiclass cost [p.1644–1697].
9. **One-round vulnerability vs multi-round hangover** after big spells or aimed shots [p.1090].
10. **Numbers scale:** keep ±1 meaningful vs give room for growth [p.1380–1388].
11. **Initiative fairness:** do higher-initiative characters suffer [p.249, p.255]? Standoffs at the start of combat [p.227].
    - The opposite worry is now the live one: fights decided by whoever acts first (§3.1, "Reward aggression, but don't let whoever attacks first decide the fight") [C:2026-11-14].
    - Packet 0.11.0's dash phase before the first turn answers a first strike from across a gap. A first strike from within free movement is unchanged. You've said the first-mover issue still needs addressing, after hard flux and tackle [C:2026-11-15; paraphrased]. Bidding for initiative is in the packet's Not in This Version.
    - Holds make a close gang-up lean harder on turn order: in a three-on-one from 3 squares, one attacker acting before the lone fighter takes it from 6% to 58% to go down in the first round. "Not necessarily a problem, but another sign that we need to revamp initiative." [C:2026-11-17]
12. **Whether there's a KO state before 0 HP** [p.112, p.339–343, p.603–611].
    - Below 0 HP now uses direct-HP dying (packet 0.13.0; System Shock shelved in `Not in This Version`).
    - Still open: an "out of the fight but alive" state above 0 HP. Your stated concern is characters only "going down" when they hit 0 HP [R1]. H-2 is the candidate.
13. **Control effects:** procedure and defense number [p.1858–1979].
    - Now TBD, with extended contests shelved (H-4) [R2].
    - Also open: universal conditions vs self-describing effects [R1:A16].
14. **Keeping Strength relevant at high levels without overpowering it early** [p.1156]. STR's +1 HP "scales poorly at higher levels" [R1:A15].
15. **Rogue vs Fighter as movement-punishers** (OA identity) [p.1369].
    - Packet 0.11.1 gives opportunity attacks a rule again: a cap of 1 + 1 per odd Finesse, raised by a hold's tokens (§3.1). Whether a class should be the movement-punisher on top of that is still open.
16. **Combat as sport vs war;** pre- and post-fight phases [p.1567].
17. **Ability selection that isn't obvious,** without abstract Slay the Spire-style mechanics [p.1587–1616].
18. **Naming the on-turn step.** "Action" is provisional: it's misleading next to D&D and implies each attack step is a separate action [R7:CB-2].
19. **Dodge's place in the system** was marked uncertain [R2:7]. Packet 0.11.3 shelves it for now (H-8) [C:2026-11-19].
20. **Magic's scope.** You may take the design in a direction without magic; for now you expect something like the shelved spellcasting ideas (H-5) [R8].
21. **Chasing and kiting under one escalation.** The price that lets a creature give ground also makes an archer harder to run down.
    - Earlier positions: melee characters need a way to catch archers who retreat off-turn [p.1706]; an escalating dash was rejected for its chase dynamics [p.1706–1712]; a fighter who starts far away should arrive low on stamina, not be kited for several turns (the reason recorded for packet 0.9.1's movement change).
    - Packet 0.11.0 adopts an escalating dash all the same, for the sake of gang-ups (§3.2), and a fighter chasing an archer is worse off for it.
    - Your lean on kiting: "I'm tempted to try to get rid of extra on-turn movement again and rein in kiting via other changes." [C:2026-11-16] In the end the dash stayed available on your turn. The "other changes" are ranged-side rules, left for later versions.
    - Also unsettled: whether a dash on your turn differs enough from one in the dash phase just before it. "I'm still not completely convinced that allowing on-turn action dashes is the same as not allowing them b/c you can just move right before your turn, but I'm not sure if the differences (say, running up to attack or shoot and dashing out after using the current turn's escalation, or choosing where to move only after seeing what happens on your turn) matter a ton." [C:2026-11-16]

---

## 6. Inspirations and comparisons that shaped decisions

Only cases where you drew a conclusion. Pure research asks are omitted.

- **D&D 5e**, mostly as the thing to improve on:
  - **Rejected or avoided:**
    - the six-stat groupings [p.1];
    - save-or-suck [p.152];
    - Extra Attack [p.176];
    - rest/adventuring-day class imbalance [p.441, p.1041, p.1097];
    - unavoidable damage making lingering injuries unfun [p.339];
    - separating skill and tool proficiency [p.22];
    - attack roll vs saving throw split [p.1909];
    - weak-save swinginess [p.1949];
    - the ranger problem [p.1605];
    - the "one important stat" [p.1178];
    - HP-restoring spells like *Healing Word* and *Cure Wounds* [R2];
    - "action" as a fixed per-turn slot, which is why the name is only provisional here [R7:CB-2].
  - **Kept as reference points:**
    - turn length as the baseline [p.762];
    - cover values [p.1217];
    - initiative flow [p.1481];
    - conditions list [p.1277];
    - spell schools "for now" [p.1033];
    - hybrid classes as targets for multi-tree builds [p.410];
    - spell slots valued for encouraging variety [p.354, p.530];
    - class level ≈ tree tier; battlemaster dice ≈ Ability Point purchase [p.1054];
    - Sentinel as the model for OA-control feats [p.1375];
    - spell-level power buckets [p.1697].
- **Starsector:** its flux-based combat is a source of inspiration for the stamina system, and a difficult one to carry over.
  - Hard flux is "a very important part of making Starsector combat work". It was "one of the first things I tried to bring over but couldn't work into the arithmetic properly", and "finding something to replace what it was doing in Starsector has been a challenge" [C:2026-11-14]. The stamina cap that the 0.11.0 changelog leaves for a later version is a first, untested idea for it.
  - One qualm: its skill system mixes in-combat and campaign bonuses (§3.4) [C:2026-11-05].
- **EVE Online small-gang PvP:** tackle is "almost Eve's 'secret sauce' mechanic". "It requires commitment/skill to capitalize on an advantage (you need to hold tackle to prevent a mispositioned/dying ship from warping out) without adding extra onus on the person in a bad position too." [C:2026-11-14] Packet 0.11.1's holds are the attempt to bring it over (§3.1, "Finishing a fight takes a commitment").
- **Both:** "Positioning is huge in games I like (Starsector, Eve Online smallgang PvP, etc)" [C:2026-11-14].
- **Call of Cthulhu:** arbitrary skill granularity makes some concepts cheap and others expensive [p.22, p.1446].
- **Game of Thrones named characters vs mooks:** the combat-feel model [p.1277].
- **Eddie Hall:** calibration for Strength 9, a world's-strongest-man contender [p.743]. 10 is now the once-in-a-generation pinnacle [R7:AT-5].
- **Heroic fantasy and shounen:** the anti-reference for the power scale. Nothing like "suplex 5000lbs" [R7:AT-5].
- **Reddit r/RPGdesign comment on a stamina dice-pool system:** the closest precedent. You distinguished yours (no dice pools; more interesting than an action-point economy) [p.774].
- **Daggerheart hope/fear:** rejected as roll-frequency-dependent [p.1452].
- **Draw Steel class resources:** considered as activity-based recharge [p.651].
- **Slay the Spire:** cards interfacing with shared mechanics as a model for ability synergy, but your mechanics must stay plausible [p.1587].
- **Pathfinder 2e / GURPS:** benchmarks for attack-arithmetic complexity [p.2036].
- **Ars Magica, Dark Souls TTRPG, Savage Worlds, FFT, Ironsworn, Cairn, Numenera:** asked about, with no stated conclusion. Reference only.

---

## 7. Gap check: the packet's "What This Game Is Trying To Do"

**What the packet says:**
- tactical decisions over big HP pools or random defenses;
- survive by managing stamina, choosing when to commit, recognizing danger;
- most attacks are dangerous;
- deaths feel earned, not arbitrary;
- lighter out-of-combat rules with GM judgment.

**What matches:** all of it is consistent with your statements. Deterministic blocking is the "no random defenses" point. Commitment, earned deaths and the light roleplay layer all match.

**Gaps (stated goals the section omits):**

| Missing goal | Your source |
|---|---|
| Stamina *is* your defense; one pool pays for everything (P1) | p.87, p.722, p.1826 |
| "Named characters, not mooks": real danger without random risk, and an explicit, deliberate departure from realism in favor of awareness and agency (P2) | p.1277 |
| No punishment for fights players had no agency over; lasting injury is justified *because* damage is avoidable. Injury mechanics are now shelved; slow HP recovery and no HP-restoring magic remain | project brief; p.339; R2 |
| Mechanics read as plausible events in a fight; simulationist leaning (P3) | p.537, p.639, p.1587 |
| Positioning is live all round; aggression shouldn't be suicidal | p.91, p.762 |
| Build the character you imagine; arenas of play (P4) | p.298, p.565, p.1493 |
| Low arithmetic and decision load (C1) | project brief; p.87, p.2036 |
| Balance resilient to GM style, rest frequency and fight length | p.1097, p.441 |
| Agency-removing effects are progressive, never instant (mechanism now shelved) | p.1858, p.1277; R2 |
| Grounded power scale, never superhuman; high levels dominate low levels | p.743, p.1388; R7:AT-5 |
| Below 0 HP is deadly but survivable for a window (System Shock) | p.339, p.342; R2, R4–R6 |
| Players get enough information to make tactical calls (telegraphing). The packet has this only under "Running the Game" | p.231 |

**Nuances:**
- "Most attacks are dangerous": your framing is that most attack damage is *pressure* that costs stamina, with injury capped and rarer [p.1200]. Consider "most attacks are threats you must answer".
- "Characters stay alive by… recognizing danger before it becomes fatal": this leans on GM telegraphing, which you flagged as unsolved [p.1286].

---

## 8. ChatGPT-coined principles you never endorsed (keep out of the bible unless you adopt them)

These sound like house rules but are ChatGPT's. Some are worth a look.

- "Combat is a contest of commitment rather than chance… Wounds are rare but decisive" (the manifesto draft) [p.1285]. *Note:* at p.1284 this passage follows a "You said:" label. That label is ChatGPT quoting you inside its own reply, so the text is ChatGPT's, not yours.
- "Deadly, fair, tactical" tagline [p.1579].
- "Every subsystem should primarily create decisions, not merely constrain outcomes" [p.1748].
- "Don't create a second resolution system; create a second type of result" [p.1934].
- "Put precision where players interact, abstraction where the GM builds opposition" [p.2006].
- "Every recurring mechanic should justify its recurring cognitive cost" [p.2019]. Close to your own p.1720 worry.
- "Reactive movement improves your position but never fully invalidates a committed attack". A generalization of your 3/4-cover rules [p.1320]; you didn't respond.
- "Class determines what you can do; stats how well; weapons the kind of threat" [p.1375–1380].
- "Skills should represent methods, not subjects" [p.1455].
- "Keep frequently-subtracted numbers small" [p.1392].
- "Abilities should reference the player, allies, enemy *state* and the battlefield, not enemy type or saves" (ranger-problem fix) [p.1613].
- Stat-threshold hierarchy for abilities (natural scaling, then riders, then rare hard minimums) [p.1627].
- "Combat as Duel" framing [p.1566].

---

*Research basis for this format: design-pillar guidance (3–4 short, testable experience rules that can reject features) and design-decision logging (record the decision, the rationale, and the alternatives with why each was rejected).*
