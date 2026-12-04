# Ability intent record

*A working record, not rules. Started 2026-12-03, when `main` was packet 0.13.1. Transferred into `rules/09 Characters/Core Abilities.md`, `rules/09 Characters/Candidate Abilities.md`, and `design/Design_Notes_for_Design_Bible.md` and archived at `archive/design/Ability_Intent_Record.md` on 2026-12-04; kept as a frozen source record.*

## What this is for

The designer wants to give each class ability its own status and intent, because, in their words, "some of them are more than purely exploratory" [msg, 2026-12-03].

To get there, the designer is going through their design chats in the order they happened. Each chat adds what its own conversation shows about the abilities, as dated entries. When every chat has added its part, the designer will turn the entries into per-ability status and intent text in `rules/09 Characters/`, with a chat's help.

Nothing here is a decision unless an entry says the designer made it.

## How to add to this record (instructions for each chat)

**Your job.**
- Add dated entries for every ability your conversation with the designer touched: what the designer said, decided, asked for, liked or doubted, and how settled each part seems.
- Use only your own conversation, plus notes or files written during it.
- Don't reconstruct other chats' conversations, and don't re-judge earlier entries.

**Before you start.**
1. Get the current record: `design/Ability_Intent_Record.md` on the branch `design/ability-intent-record`. Fetch it with git if you can; otherwise ask the designer to paste it.
2. Read this whole file, including the chat log at the end, so you know what earlier chats recorded.
3. Match names against the current rules: `rules/09 Characters/Candidate Abilities.md`, `Core Abilities.md` and `Earlier Candidate Abilities.md`, and `rules/Not in This Version.md`. Use `main`, or the newest `rules/v…` branch if the designer says it's current. Abilities get renamed: file entries under the current name and give the old name in the entry.
4. Look back through your whole conversation, including any summaries of earlier parts and any notes you wrote then. If parts were compressed, say so in your chat-log row.

**Rules.**
- **Append only.** Never edit, reorder or delete another chat's entry. If your conversation changed or contradicted an earlier entry, add a new entry starting "Supersedes Chat N (date):" and say what changed.
- **Keep the designer's words apart from yours.**
  - Use quotation marks only for the designer's exact words, and only if you have them. Mark gaps with "…". Never complete a quote from memory.
  - Otherwise write *Paraphrase:* and stay close to what was said.
  - Your own interpretation goes under *Chat's reading*, never under *Designer said* or *Designer decided*.
- **Tag every line with its source:**
  - [msg]: the designer's own message, verbatim;
  - [notes]: notes or docs written during your conversation (name them);
  - [repo]: the repo's text, changelog or history;
  - [memory]: an assistant's saved memory about the designer. This is a paraphrase; say if you're unsure which chat it came from.
- **Date each entry** with the date of the conversation it reports, not today's date.
- **Include shelved, replaced and rejected abilities.** Why something was dropped is part of the intent.
- **Don't argue for or against abilities here**, and don't propose new ones. A tested size or finding goes in only if it bore on a decision: one line, with its source.
- **Say when you're unsure** an entry is right.
- **New abilities:** add a section under the right heading, in the order of the rules note, or at the end of the section.

**Entry format.** Use only the lines you have evidence for.

```
- **YYYY-MM-DD · Chat N** · *Origin:* <label>
  - *Designer said:* "exact words" [msg]  — or —  *Paraphrase:* … [notes]
  - *Designer decided:* … [msg / repo]
  - *Chat's reading:* …
  - *Suggested status:* Idea: …; Mechanism: …; Placement: …; Numbers: …
  - *Open:* …
```

**Origin labels**: how the ability came about and how the designer took to it. Put the evidence beside the label.

| Label | Meaning |
|---|---|
| Designer's idea | The designer proposed it |
| Designer asked for it | The designer said what it should do or avoid, and an assistant designed it |
| Adopted with changes | An assistant proposed it; the designer adopted it and changed it |
| Adopted as proposed | An assistant proposed it; the designer adopted it unchanged |
| Filler | The designer treated it as a simple placeholder where nothing more fitting exists |
| Wary | The designer took it with stated reservations |
| Proposed, not picked | An assistant proposed it; the designer didn't take it up |
| Shelved / replaced | Later removed |

**Suggested statuses.**
- Use the packet's own markers (`rules/Playtest Packet.md`, "Reading the status markers"):
  - **Locked**: a deliberate current choice;
  - **Numbers placeholder**: shape decided, values may change;
  - **Mechanism open**: the goal is decided, this procedure is the version to test;
  - **Exploratory**: even the shape is open;
  - **TODO**.
- Give one per part, where your conversation shows something about that part: **Idea** (what the ability is for), **Mechanism** (trigger and procedure), **Placement** (tree and tier), **Numbers** (amounts and costs).
- When the designer says "for now", that part isn't Locked.
- These are suggestions from your conversation's evidence only; the designer decides.

**When you're done.**
1. Add your row to the chat log. Chat numbers are labels in the order chats added entries; dates give the order of the conversations.
2. Hand the file back:
   - If you can push and the designer has said you may, commit to `design/ability-intent-record` ("Ability intent record: Chat N entries").
   - Otherwise give the designer a patch (`git format-patch`), or the whole updated file if you can't run git.
3. In your reply, list the abilities you added entries for, and any questions your entries raise.

**Kickoff message the designer can paste into the next chat:**

> Please add this chat's entries to the ability intent record: `design/Ability_Intent_Record.md` on the branch `design/ability-intent-record`. Follow the instructions at the top of that file, and use only our conversation in this chat.

---

## Across abilities

- **2026-11-20 · Chat 1** · *Paraphrase:* the designer likes an ability whose mechanics lend themselves to its vibe, so the mechanic itself favors the builds it's themed for. They asked for this to be highlighted, and for mechanics that lean the other way to be checked [memory; notes: `claude/Ability_Candidates_Round2_2026-11-20.md`].
- **2026-11-20 · Chat 1** · *Paraphrase:* the designer wants their own ability ideas verified independently, not assumed correct [memory].
- **2026-11-21 · Chat 1** · *Paraphrase:*
  - The designer wants tier advancements to be able to carry small "mini abilities" open to anyone who gets far enough in a tree.
  - They're thinking about how to handle semi-abilities too weak to stand alone: which suit tier advancements, which to combine into multi-part abilities, and how to place abilities into tiers.
  - [memory; probably said in this chat]
- **2026-11-21 · Chat 1** · *Paraphrase:* the designer floated held stamina as an extra balancing knob for abilities, alongside strain [memory; notes: `claude/Held_Stamina_As_Core_2026-11-21.md`].
- **2026-11-22 · Chat 1** · *Designer said:* "I'd like a barbarian core ability that doesn't involve HP damage and a fighter one that isn't limited to once per fight (but something related to stamina regen is ok)." [msg]
- **2026-11-22 · Chat 1** · *Designer said* (about Tear Free): "a bit wary of having HP paying abilities as full abilities …" [msg, cut]. *Paraphrase:* trading HP, a between-fights resource, for power in a fight makes them nervous [notes: handoff §1.3].
- **2026-11-22 · Chat 1** · *Paraphrase:* the designer is fine with a sprinkling of generic abilities that fit a tree's vibe (e.g. +1 movement) where no more synergistic ability fits [notes: handoff §1.3].
- **2026-11-22 · Chat 1** · Tree identities.
  - *Designer said:* "Thoughts on what would distinguish Fighters from Barbarians and Rogues from Monks? Do you think I should consolidate any of the trees or add new trees with new themes?" [msg]
  - *Paraphrase:* the designer's own first "coin" was that Fighter and Monk are reactive, Barbarian and Rogue proactive. They asked for more binary coins so that every pair of trees differs in at least one [notes: `claude/Tree_Coins_and_Shove_Strength_2026-11-22.md`].
  - *Designer said* (on Claude's three coins, reactive/proactive, absorb/avoid, gear/body): "Nice, that's what I was looking for." [msg] Later: "I agree that these aren't hard boundaries." [msg]
  - *Designer decided:* use the three coins as a check on placement, not hard rules [notes: handoff §3.6].
- **2026-11-22 · Chat 1** · *Paraphrase:* attributes form a layer on top of the trees, setting how much you get from an ability. Shove was meant as the example of an ability modified by an attribute [notes: handoff §1.3, §3.1].
- **2026-11-22 · Chat 1** · *Chat's reading* (the designer hasn't confirmed it), from the designer's picks and changes [notes: `claude/Ability_Candidates_Round5_2026-11-22.md` §1]:
  - reuse what the rules already track (holds, escalation, reach) and add a trigger, a target or a conversion;
  - no new piles of stamina;
  - keep escalation, with narrow exemptions;
  - start narrow ("for now") and widen later;
  - gates that read in the fiction.
  - Proposals that needed a new pile, hid information or moved turn order between allies weren't picked; the designer didn't say why.
- **2026-12-03 · Chat 1** · *Designer said:* "I'd like to start separating the mechanical lock statuses and intents recorded for each candidate ability, since some of them are more than purely exploratory." [msg]

- **2026-11-18 · Chat 2** · What abilities should be.
  - *Designer said:* "I can imagine adding abilities with simple bonuses as a way of adjusting balance between trees and shifting tree progression, so this isn't a universal principle. Maybe a better way to put it is that I don't plan on adding generic active abilities like 'Riposte' or 'Parry' as ability point costed abilities. The assumption is that those are already represented implicitly via an interpretation of the normal combat mechanics." [repo: design notes, "Don't sell what the core mechanics already do", copied there from the designer's message in this chat]
  - That corrected Claude's first wording of the principle, "abilities should change how something is used, not just make its numbers better", which was too universal [repo: the same principle's History line].
  - Weapon-specific abilities. *Designer said:* "I don't anticipate having this be a full set of abilities … but there will probably be other abilities that benefit specific weapons in certain ways (though I want to be very careful with how I do that, and when it's an option I prefer abilities that are broadly beneficial but are more beneficial in certain cases/for certain builds than for others)." [repo: same]
  - The question that started it, about Great Weapon Training: "I'm curious what you think about it though, both the specific ability and having 'specializations' into specific weapons like this beyond less explicit specialization like investing in STR over AGI or vice versa." [msg, from this chat's summary of the conversation; reads as verbatim but couldn't be checked]
- **2026-11-18 · Chat 2** · Dropping strain.
  - *Designer said:* "Broader question: What are your opinions on trying to drop strain/non-HP inter-fight resources like Strain, including any mechanics that would only work with their inclusion?" Then: "Go ahead and try to write them up here." [msg, from this chat's summary; unchecked]
  - Claude wrote seven strain-free versions of strain-based abilities in the chat. By the summary, six held up on paper and the Fighter's didn't. The designs were compressed out of the conversation, so this chat can't say which abilities they were or what the designer thought of them [notes: this chat's summary only]. Unsure.
- **2026-11-21 · Chat 2** · Held stamina as an ability cost.
  - *Designer said:* "Also, this gives abilities an additional balancing knob besides strain, which would make removing strain easier (if I wanted to make HP the only between-fight resource). This could even revive the extra stamina refund for actions like shooting or spellcasting which are supposed to leave you more temporarily vulnerable than exhausted (although placing holds during the middle of your turn and having them last until the end of your next turn might require extra bookkeeping attention since you'd need to know that those holds aren't ending for another turn when the current turn is ending)." [msg]
  - On recovery holds: "I'm not opposed to recovery holds being a rarer choice, and also not opposed to them almost never being used during actual engagements. That actually sounds like a plus, and abilities will enable characters built to use recovery holds better." [msg]
  - Recovery holds were shelved the same day, in another chat; held stamina as a cost for abilities was explicitly left unshelved [repo: ledger H-9].

- **2026-12-03 · Chat 3** · Unarmed opportunity attacks and the unarmed abilities.
  - Claude's review of packet 0.12.4 pointed out that free-hand unarmed strikes let nearly everyone with an empty hand make opportunity attacks, so leaving their reach costs stamina [notes: this chat's review reply].
  - *Designer said:* "Maybe say that you can only spend held stamina to make unarmed opportunity attacks so you actually need to consciously commit stamina to OA someone while unarmed? The unarmed abilities added could make unarmed OAs work like normal weapons (maybe with monk's increased OA cap from FIN giving unarmed an initial edge over daggers in certain cases prior to other abilities enhancing the playstyle)." [msg]
  - *Designer decided:* unarmed opportunity attacks are paid only from stamina held on the creature that provoked them; Martial Artist and Brawler lift that. "Sure, go ahead and write to the branches." [msg; repo: commit 50d9114 on `rules/v0.12.4`, now on `main`]. Entries under Martial Artist and Brawler.
- **2026-12-03 · Chat 3** · Claude's review also looked at the 0.12.4 tier abilities Battle-Ready, Stand Your Ground, Quick Hands, Ready Poise and Release the Breath, and raised nothing about them. The designer made no statement about them in this chat [notes: this chat's review reply].

- **2026-11-23 · Chat 4** · Abilities as placeholders and strain-free feasibility.
  - *Designer said:* "It tracks that the abilities are not in a great place right now, and I agree that it's building on shaky ground when a lot of them are using new mechanics that might change a lot in both implementation and in terms of their place within the game." [msg]
  - *Designer said:* "how do you feel about marking the abilities - all of them, including class cores - as placeholders, but including them in the update? Really that is what they are (as well as trying to give examples of what sorts of abilities I'd (dis)like as a starting point for future discussion) - I wanted to try making abilities to see if they could exist properly without strain. It feels like they can (at least broadly)." [msg]
  - *Designer said* (on the 0.12.0 core drafts in the handoff): "the monk one (it and the rogue one were the only ones I actually really looked at before creating the handoff document so I could actually make commits to the repo; the others were just AI generated placeholders)" [msg]
  - *Designer decided:* mark all cores and candidate abilities as `Exploratory` placeholders with a placeholder callout in 0.11.6 and 0.12.0 [repo: commits `382a500`, `c308db2`].
- **2026-11-23 · Chat 4** · Multiclassing without strain.
  - *Designer said:* "Though you raise a good point about the multiclass issue coming back since before I solved that by having each one compete for strain (a much more limited resource) so it only added versaility. Do you have any ideas about that? Do you think it'll be possible to create cores that don't pull towards that? Is that even necessarily an issue since the actual abilities are weaker than they used to be to compensate for not having the same kind of usage limits on them?" [msg]
  - *Chat's reading:* this chat proposed designing strain-free cores to compete for existing in-fight bottlenecks (held stamina, escalation, loadout/posture); the designer followed that direction when revising the 0.12.0 cores, and this chat added a note under "Multiclassing shouldn't inflate resources, nor feel bad" in `design/Design_Notes_for_Design_Bible.md` [repo: commit `c308db2`].
- **2026-11-24 · Chat 4** · Adding exploratory 0.11.6 candidates now.
  - *Designer said:* "I'd rather just add them in 0.11.6 while we're already thinking about them. They'll all be marked exploratory anyway." [msg]

- **2026-11-25 · Chat 5** · Weapon proficiencies removed from class trees (Ledger H-11).
  - *Designer said:* "Thoughts on shelving the idea of weapon proficiencies (as in, removing all references to weapon proficiencies, eg now the weapon melee defense bonus just comes from holding any weapon) and just treating being "proficient" with a weapon as a combination of investing expertise in the relevant attributes?" Then: "Start by shelving as is in a new 0.12.1 version." [msg]
  - *Designer decided:* drop weapon proficiencies from `Class Trees.md` (core abilities and treeless features no longer grant proficiencies) and shelve weapon proficiencies in `Not in This Version` (PR #36, commit `5bc9a3e`, Ledger H-11, now on `main`) [msg; repo].
- **2026-11-26 · Chat 5** · Spellcasting abilities (action pattern and armor-surcharge exploration in `Magic.md`).
  - *Designer said:* "Still need to figure out the expected spellcasting pattern as far as actions go. If lots of spells are a single high cost action then things like the action tax for removing shields won't matter much. Ideally spells would usually either involve multiple actions or be weak effects to match melee attacks and ranged aiming." [msg]
  - *Designer said* (exploring armor penalties on spells instead of a hard ban): "Maybe adding 1, 2, or 3 (light, medium, and heavy respectively) stamina per ability tier of the spell to the cost so more "complex" spells are hit even harder? Dunno if that'd work well because it might make armor not very penalizing at low levels … and I removed "tiers" as their own separate thing so maybe it'd be annoying to word this based on the "tier unlock ability" that unlocks it." [msg]
  - *Designer decided:* record one-handed vs. two-handed spells, multi-action spellcasting, and armor-surcharge candidates under `Direction Being Explored` in `Magic.md` without changing live casting-in-armor rules (PR #36, commit `5bc9a3e`, now on `main`) [msg; repo].

- **2026-11-27 · Chat 6** · Unshielded single-weapon / duelist abilities and one-handed spellcasting (while reviewing Chat 5's 0.12.1 shield Strength-requirement options).
  - Context: after 0.12.1 shelved dual wielding, this chat flagged that any 1H light-weapon build (Rogue, Duelist, future Rapier) or 1H-spell caster has a free off-hand anyway, so STR 1–2 grants a free shield bonus [notes: this chat's reply, 2026-11-27].
  - *Designer said:* "This seems fine I think? I don't necessarily need to copy the rogue unshielded archetype, and can add duelist-centric abilities to open that playstyle around when you might consider taking 1 or 2 STR to get real shield benefits. For casters, I imagine that only using 1 handed spells will be quite restrictive." [msg]
  - *Chat's reading:* the designer doesn't want base rules to force an unshielded Rogue/single-blade archetype, and expects future duelist-centric abilities to open empty-off-hand play around the STR 1–2 point where shields start paying off; for spellcasters, limiting oneself to 1-handed spells is expected to be a real enough restriction on its own.
- **2026-11-28 · Chat 6** · Unarmored characters as an ability-driven exception (while reviewing `exp/md-shift` duelist results).
  - *Designer said:* "Why is the duelist unarmored? I figure that unless there's a specific reason to be unarmored, everyone would at least use light armor." [msg]
  - *Chat's reading:* going unarmored isn't expected to be a generic default playstyle; characters only stay unarmored when a specific rule or ability gives them a reason to.
- **2026-11-24 to 2026-11-28 · Chat 6** · Scope note: this chat focused on core combat arithmetic, reviewing 0.12.1, and cutting 0.12.2 (Base MD 2, melee `+base` damage, armor dash 1/2/3, Base HP 10 / Max Stamina `4 + HP`, `2 + odd(STR)` nightly recovery). It reviewed the four 0.12.0 martial cores (`Second Wind`, `Opportunist`, `Press the Wound`, `Poised Guard`) in its pre-playtest review [notes: `pre_playtest_system_review.md`], flagged the `Second Wind` vs. armor Strength-shortfall wording tension in 0.12.1 that the designer then settled in Chat 5 [notes: this chat's reply, 2026-11-27; repo], and ran the four cores in paired `exp/md-shift` sweeps [notes: `sim/reports/exp_md_shift.md` on `exp/md-shift`]. The designer made no statements or decisions on individual class cores or candidate abilities in this chat.

- **2026-12-02 to 2026-12-03 · Chat 7** · Scope note: this chat focused on building the playable multiplayer web arena (`web/`, PR #42), settling dash-phase preemption, commitment, and bundled activation rules (`rules/ux-playtest-clarifications`, merged into Packet 0.13.1 as PR #41), and upgrading the tactical AI (`tactical_v2`, PRs #43–#44). The only designer rulings affecting class abilities here were bundling dash-phase actions together (touching `Second Wind`) and rewording `Opportunist` so it combines with dashes, draws, and other dash-phase actions in one uninterrupted activation rather than replacing a dash. No other class cores or candidate abilities were changed or commented on by the designer in this chat (syncing `web/` tooltips and AI policies to 0.13.1—including armored `Poised Guard`, `Press the Wound`, and `Second Wind` aim-limit/piercing checks—was implementation work without designer intent statements).

- **2026-11-29 · Chat 8** · Mental-stat scaling, `1 + stat` vs. `stat (min 1)`, hard attribute prerequisites / double tax, and enemy stat comparisons.
  - *Designer said:* "What are some examples of powerful and/or playstyle defining martial abilities that key off of mental stats?" / "Is a physical vs mental asymmetry a good or a bad thing, and which asymmetries are good and bad? Physical = primarily raw stats and mental = primarily stats from abilities but the stats are fairly simple to execute in either case? Physical = simple numbers and mental = requires more effort to manage (decisions, complex mechanics, etc)? Other asymmetries?" / "Should any of the existing candidate abilities have mental stat requirements (either hard requirements or benefit from them)?" [msg]
  - *Designer said:* "Is it better to go 1+stat, or stat (min 1)? The former slightly encourages 1 expertise attribute dips; I'm not sure whether or not that's a good thing." [msg]
  - *Designer said* (correcting this chat's strict reading of "trees grant access; attributes set how much you get out of each"): "That design intent wasn't meant to be applied that strongly, and I'm not convinced that the double tax is *necessarily* bad if the ability is powerful (similarly, some abilities not being good or even not doing anything with 0 stat investment isn't necessarily bad even if given the choice I'd prefer to have some of them work like you described)." [msg]
  - *Designer said* (on `target's Stat <= yours` comparisons): "Are you worried that the stat comparison will be slow to adjuticate and/or feel bad if many enemies have higher in that stat?" [msg]
  - *Chat's reading:* the designer doesn't treat "every ability must work at Stat 0" as a hard rule and is open to mixing scaling shapes (including hard prerequisites or zero-at-0 engines when the payoff warrants it), while sharing concern about slow or feel-bad enemy-stat comparisons.
- **2026-12-01 · Chat 8** · Tree depth, total ability counts, tier-unlock mini-abilities, ability visibility, and odd-Intelligence core discount.
  - *Designer said* (reacting to this chat recommending 3–4 tiers and ~15 abilities per tree): "Before you mentioned only having a small number of tiers and maybe 15ish total abilities per tree. That seemed lower on both counts than I was expecting. Are you sure about that recommendation?" [msg]
  - *Designer said* (on high-tier progression and tier-unlock abilities): "Hopefully even aside from having no real abilities for a while, having N lower level abilities will continue to be more powerful than N-5 high tier abilities for N meaningfully greater than 5." / "They could also just allow you to take abilities that are enough better for your build that the current idea of increasing tiers working as opportuity costs like before. Not that they're purely ribbon abilities, but I do think it works best when those abilities can be much weaker than standard abilities." [msg]
  - *Designer said:* "Are there any minor abilities that reinforce a class theme that come to mind that you might want to try to add as tier unlock mini abilities?" [msg]
  - *Designer said* (on ability visibility): "Also, add a rule/note about an ability being revealed to the table once it's used." [msg] *Designer decided:* record that abilities are revealed once used (Packet 0.12.3, commit `46fcd20`, PR #38, now on `main`) [repo].
  - *Designer said* (on odd Intelligence's core-ability multiclass discount): "Are there any odd INT bonuses that would be a better fit? I'm not necesarily opposed to the current one if we're doing subtrees that key off of that unlock, but for now it's an odd bonus. Can you shelve that bonus with the notes about multiclassing and subtrees?" [msg] *Designer decided:* shelve odd Intelligence's core-ability discount in Packet 0.12.3 with notes on revisiting it if subtrees or spell-school tracks are added (commit `46fcd20`, PR #38, now on `main`) [msg; repo].
  - *Chat's reading:* the designer expects trees to be deeper and larger than 3–4 tiers / ~15 abilities over time, wants tier-unlock mini-abilities to stay noticeably weaker than full features so climbing a tier remains a real opportunity cost, and keeps branching subtrees open.
- **2026-12-02 · Chat 8** · Unarmed support across classes and Monk's mental attribute lean.
  - *Designer said:* "I'm debating adding unarmed support as a set of monk/barbarian (and maybe fighter but not sure) actual abilities. I don't imagine monk will require unarmed or even encourage it as much as 5e, but the fantasy is probably fun." [msg]
  - *Designer said:* "I'm sort of torn between INT and WIL (and to a lesser degree CUN) for monk. I imagine probably including abilities keyed off of both, but how much to lean into each and which ones to use is harder to decide. Eg "ready poise" keying off of INT or WIL - my first thought was WIL to represent your willpower keeping your guard up and maybe your will playing into disciplined training, but I could see INT for reading opponents allowing better holds or also counting as training." [msg]
  - *Chat's reading:* unarmed play is intended as an optional fantasy unlocked by specific abilities (across Monk, Barbarian, and possibly Fighter) rather than an expectation for Monks; Monk's mental-stat identity remains open between Will, Intelligence, and (less so) Cunning.
- **2026-11-30 · Chat 8** · Scope note: this chat's 7-round artificial playtesting study (`ability_design_report.md`, `ability_playtest_log.md`) also audited the existing 0.12.2 cores and candidates (`Press the Wound`, `Many Hands`, `Drive Through`, `Hold the Line`, `Long Stride`, `Steady Aim`, `Patient Opportunist`, `Unshaken`, `Hard to Shake`, `Shove`, `Tear Free`, `Cornered`, `Sweep`, `Relentless Fury`). Aside from the abilities with entries below, the designer made no statements or decisions on those individual abilities in this chat.

## Core abilities

### Fighter: Second Wind

- **2026-11-22 · Chat 1** · *Origin:* designer asked for it.
  - *Designer said:* "a fighter one that isn't limited to once per fight (but something related to stamina regen is ok)" [msg].
  - Claude proposed Second Wind: any time, recover your recovery amount minus 1 now, then skip your next recovery [notes: `claude/Core_Abilities_Review_2026-11-22.md`, handoff §4.4].
- **2026-11-24 · Chat 1** · *Repo:* the 0.12.0 branch, written in another chat, had it as off-turn only, recovery − 1, and counting as an action [repo]. Claude's review found it priced twice (+1.3 to +2.5 points) [notes: `claude/Branch_Review_v0.11.6_v0.12.0_2026-11-24.md` §8.2].
  - *Designer said:* "What about removing the -1 to the recovery and just keeping the action escalation? It's just taking your recovery early if you're purely on the defensive, otherwise it's a meaningful cost once your next turn comes around. Less complicated too. Is that enough of a bump?" [msg]
  - *Designer decided:* that version (no −1; keeps "counts as an action"; any time it isn't your turn). It was merged in PR #33 [repo].
  - Tested, and it bore on the decision: +7.8 for the sample fighter against +3.8 for a shortsword duelist, so the action rule tilts the ability toward the sword-and-shield Fighter. The smallest of the four cores in duels [notes: review §8.6–8.7].
  - *Chat's reading:* the designer chose simplicity and the defensive-Fighter lean over size.
  - *Suggested status:* Idea (a regen-timing Fighter core usable more than once a fight): Locked. Mechanism: Mechanism open. Placement: Locked.

- **2026-11-24 · Chat 4** · *Origin:* adopted with changes (this chat proposed an off-turn "winded" revision of Chat 1's Second Wind; the designer simplified its cost to "counts as an action" and later dropped the −1 penalty after Chat 1's review).
  - *Designer said* (reacting to Guarded Stance vs. Patched Second Wind): "In a certain sense I liked the more generic fighter ability, but I can see how it makes multiclassing an issue once we remove strain. Are there other more 'generic' options for a core fighter ability that don't have this issue?" [msg]
  - *Designer said* (on the winded Second Wind draft): "Something like this is fine for now. I can see an argument against an extremely generic ability like this, but I think having one that's a bit forgiving is appealing in some sense." [msg]
  - *Designer said:* "What if instead of all of that it just said that doing this costs no stamina but counts as an action for the purpose of escalating action costs? That would make it cheap to use on blocks until you wanted to do other things and expensive to use on attacks since it would increase each attack step's cost … I don't love that timing requirement and it feels like there's a better way to implement it than what I described, but I like the direction this is going for now." [msg]
  - *Designer decided:* off-turn only, normal recovery (no −1), skipping the next end-of-turn recovery, costing 0 stamina and counting as an action (PR #34) [msg; repo: commits `c308db2`, `bc781bb`].
  - *Chat's reading:* the designer liked having a broad, somewhat forgiving Fighter core; making it count as an action was the designer's own way to keep it simple while taxing offensive and multi-step multiclass dips.
  - *Suggested status:* Idea (a broad, forgiving recovery-timing Fighter core): Mechanism open ("fine for now"). Mechanism (off-turn, counts as an action, no −1): Mechanism open. Placement: Locked.
- **2026-12-03 · Chat 4** · *Designer said* (on Second Wind's status): "Yeah, Second Wind is probably the equivalent of overall mechanics locked specifics not." [msg]
  - *Suggested status:* Idea (recovery-timing Fighter core): Locked. Mechanism (specifics): Mechanism open.

- **2026-11-27 · Chat 5** · Interaction with escalation and armor Strength-shortfall tax (wording clarification matching `abilities/framework.py`).
  - The designer pasted another chat's review noting wording tension between 0.12.1's armor Strength-shortfall rule ("every action costs +1 stamina per point of Strength short") and Second Wind ("costs no stamina, but counts as an action"), while observing `framework.py` kept Second Wind at 0 stamina [msg].
  - This chat verified `framework.py` keeps Second Wind at 0 stamina under both escalation and armor Strength shortfall (while still raising escalation by 1 for later actions) and proposed clarifying `Core Abilities.md` and `Armor.md` [notes: this chat's reply].
  - *Designer said:* "Yes" [msg].
  - *Designer decided:* clarify in `Core Abilities.md` and `Armor.md` that Second Wind costs no stamina—neither escalation nor armor Strength-shortfall penalties add to it—while still counting as an action (PR #36, commit `80a7f0a`, now on `main`) [msg; repo].
  - *Suggested status:* Mechanism (0 stamina unaffected by escalation or armor Strength-shortfall penalties, still adding +1 escalation): Locked (for the current 0-stamina mechanism).

- **2026-12-03 · Chat 7** · Bundling with dashes and weapon draws in a dash phase.
  - Context: while working out dash-phase priority ordering for the web arena, this chat asked whether winning dash-phase priority lets you chain non-dash off-turn actions (`Draw`, `Second Wind`, `Opportunist`) together with dashes uninterrupted [notes: this chat's reply, 2026-12-03].
  - *Designer said* (answering `> Mixing non-dash off-turn actions (Draw, Second Wind, Opportunist)`): "For now, have winning the dash phase just let you do all dash phase actions together, meaning if you want to draw and move then a higher initiative character can't interrupt after the draw but before the move. Same as above - update the canonical rules documents if this is unclear." [msg]
  - *Designer decided:* winning dash-phase priority grants one uninterrupted activation in which you may combine dashes, weapon draws, and other dash-phase actions such as Second Wind (`rules/ux-playtest-clarifications` commits `fe1ad47`, `4cbd5bb`; merged into Packet 0.13.1 in PR #41, commit `45efc73`, now on `main`) [msg; repo].
  - *Chat's reading:* this was a general dash-phase simplicity ruling ("for now") rather than a Second Wind–specific redesign; it keeps a Fighter from being interrupted by a faster enemy between triggering Second Wind and dashing in the same dash phase.
  - *Suggested status:* Mechanism (combinable with dashes and draws in one uninterrupted dash-phase activation): Mechanism open ("for now").

- **2026-12-03 · Chat 8** · Naming (`Action Surge` vs. `Second Wind`) while exploring a quiet-turn breather rule.
  - *Designer said:* "Rename fighter core to Action Surge and maybe add an ability that increases extra recovery or loosens recovery timing (unsure if core or not) with the name Second Wind." [msg]
  - After this chat argued that "Second Wind" already fits off-turn recovery borrowing better than "Action Surge" (which suggests an on-turn offensive burst), *Designer said:* "Sure, keep Second Wind as the core name for now." [msg]
  - *Suggested status:* Name (`Second Wind`): Mechanism open ("for now"). Other parts: unchanged in this chat.

### Rogue: Opportunist (replaced First Move)

- **2026-11-22 · Chat 1** · *Origin of First Move:* designer's idea.
  - *Designer said:* "Rogue gets First Move, tiebroken by initiative roll, and limited to spending/holding CUN stamina on that turn." [msg]
  - First Move was replaced by Opportunist in another chat [repo]. This chat didn't discuss why; see that chat.
- **2026-11-24 · Chat 1** · Claude's review asked whether Opportunist works in the opening dash phase [notes: review §8.2].
  - *Designer said:* "Yes, allow Opportunist at the very start." [msg]
  - *Designer decided:* it works in the opening dash phase (PR #33) [repo].
  - *Suggested status:* Mechanism (use in the opening dash phase): Locked. Other parts: no evidence from this chat.

- **2026-12-03 · Chat 3** · Claude's review of `rules/ux-playtest-clarifications` (later part of 0.13.1) said that letting Opportunist be combined with dashes in one uninterrupted activation is a real power change, not a clarification: a Rogue can dash in, attack and dash out before anyone else acts. The 1 + Cunning cap counts escalation, so the dashes shrink the attack [notes: this chat's review reply]. The designer made no statement about it in this chat; the combined version is on `main` [repo].

- **2026-11-24 · Chat 4** · *Origin:* adopted with changes (this chat proposed Opportunist as a strain-free heir to the pre-0.12.0 turn-moving Rogue core; the designer asked for a stamina limit rather than an uncapped single step, folded it into the normal dash phase, and allowed it in the opening dash phase).
  - *Designer said* (asking for alternatives to First Move): "Any thoughts on a rogue ability closer to what it was before the 0.12.0 changes? Or a rogue ability that would be fitting that isn't similar to any of the abilities that have already been discussed?" [msg]
  - *Designer said* (on this chat's Opportunist draft): "Nice, this seems closer to what I imagined." [msg]
  - *Designer said:* "Allowing a single action/step of any size seems like it'd reward larger weapons. I like the simplicity of a single action step, but maybe this makes it worth limiting by stamina expenditure instead? … Similarly, bows can be pretty powerful relative to melee attacks for single steps. Stamina limits would encourage using smaller bows for quick shots, which seems fitting. … Is there any issue with just allowing this as part of the normal initiative-tiebroken dash resolution rather than being a separate phase after the dashes end?" [msg]
  - *Designer said* (on the opening dash phase, after pasting Chat 1's review): "Yes, allow Opportunist at the very start." [msg]
  - *Designer decided:* replace First Move with Opportunist—once between turns including the opening dash phase, resolved inside the normal initiative-ordered dash phase, melee attack or ranged shot (with aim steps) capped at `1 + Cunning` stamina including escalation (PR #34) [msg; repo: commits `c308db2`, `bc781bb`].
  - *Chat's reading:* First Move was dropped after this chat flagged its Cunning-0 dip exploit, level-1 vs. high-Cunning cap split, and collision with a future initiative rework, and because the designer wanted something closer to the pre-0.12.0 mid-round timing Rogue. The stamina limit was specifically meant to steer away from heavy weapons and large bows toward light blades and quick shots.
  - *Suggested status:* Idea (acting out of turn in a dash phase, favoring light weapons and quick shots): Mechanism open. Mechanism (inside the normal dash phase, including the opening dash phase; stamina-limited): Mechanism open (opening dash phase: Locked). Numbers (`1 + Cunning`): Numbers placeholder. Placement: Locked.

- **2026-12-03 · Chat 7** · Combining Opportunist with dashes, draws, and other dash-phase actions (reworded from "instead of dashing").
  - Context: after the designer's general dash-phase bundling ruling ("For now, have winning the dash phase just let you do all dash phase actions together…"), this chat flagged that `Core Abilities.md` currently worded Opportunist as acting "instead of dashing", and red-teamed that allowing Dash + Opportunist + Dash in one uninterrupted activation lets a Rogue close in, strike within `1 + Cunning` (including escalation), and dash back out before the target can react, asking whether Opportunist should stay mutually exclusive with dashing [notes: this chat's reply, 2026-12-03].
  - *Designer said:* "I'm fine with rewording the opportunist ability to not replace your dash but just take place during that phase in the same manner as actual dashes, allowing the opportunist actions to be combined with dashes, draws, etc (in the same manner dashes can already be combined with draws)." [msg]
  - *Designer decided:* reword Opportunist in `Core Abilities.md` to take place during a dash phase in the same initiative order as dashing rather than replacing a dash, allowing Opportunist attacks/shots to combine with dashes, weapon draws, and other dash-phase actions in one uninterrupted activation (`rules/ux-playtest-clarifications` commits `fe1ad47`, `4cbd5bb`; merged into Packet 0.13.1 in PR #41, commit `45efc73`, now on `main`) [msg; repo].
  - *Chat's reading:* the designer accepted the Dash + Opportunist bundling explicitly after seeing the hit-and-run trade-off, prioritizing uniform dash-phase rules over a special "instead of dashing" exclusion; escalation from prior dashes still eats into the `1 + Cunning` cap. (This is the decision Chat 3's 2026-12-03 entry noted had not been stated in Chat 3.)
  - *Suggested status:* Mechanism (combining Opportunist with dashes, draws, and other dash-phase actions in one uninterrupted activation): Mechanism open (tied to the general "for now" dash-phase bundling rule).
  - *Open:* whether the hit-and-run dash-in / Opportunist / dash-out pattern (and post-shot retreat) feels balanced in playtesting, or whether it later calls for re-separating Opportunist from dashing.

- **2026-12-03 · Chat 8** · Designer's intent behind bundling Opportunist with dashes (`rules/ux-playtest-clarifications` / Packet 0.13.1).
  - Context: while reviewing Chat 7's `rules/ux-playtest-clarifications` branch, this chat flagged that bundling Opportunist with dashes is a major mechanical buff rather than just a consistency clarification [notes: this chat's review reply, 2026-12-03].
  - *Designer said:* "Good point, and intentional. If there are things that are listed as clarifications but are actually mechanical changes, then can you reword the changelog in that branch? I'm worried that the rogue core was missing some power compared to, say, actual stamina efficiency improvements from other cores (though this is unconfirmed), so this seems like a fair way to add more power I think. This lets rogues really get a proper, clean-to-use ability that sets them apart from the other trees." [msg]
  - *Designer decided:* keep Opportunist bundled with dashes, draws, and other dash-phase actions, and record it in `CHANGELOG.md` as an intentional mechanical change rather than a clarification (`rules/ux-playtest-clarifications` commit `4cbd5bb`, merged into Packet 0.13.1 in PR #41, commit `476d567`, now on `main`) [msg; repo].
  - *Chat's reading:* beyond dash-phase uniformity, the designer specifically intended the buff to give Rogue's core a clean, distinct identity and help it keep up with stamina-efficiency cores (while noting the power gap is still unconfirmed).
  - *Suggested status:* Idea (clean-to-use dash-phase hit-and-run core that sets Rogue apart): Locked (intent); Mechanism (bundled with dashes): Mechanism open (power unconfirmed).

### Barbarian: Press the Wound (replaced Reckless)

- **2026-11-22 · Chat 1** · *Origin:* designer asked for it.
  - *Designer said:* "I'd like a barbarian core ability that doesn't involve HP damage" [msg].
  - Claude proposed Reckless: attack steps can take your stamina to −2 [notes: handoff §4.4]. Another chat replaced it with Press the Wound, because Reckless allowed a 4-step greatsword opener that downed a fresh sample fighter 80.4% of the time [repo; notes: review §8.1]. Claude's own test had missed that.
- **2026-11-24 · Chat 1** · Tested: Press the Wound +15.5 points with a longsword, +6.2 with a greatsword [notes: review §8.4]. "Once on your turn" was adopted (PR #33) [repo].
  - *Open:* Press the Wound triggers on *dealing* HP damage. Did the designer's "doesn't involve HP damage" mean the Barbarian's own HP? This chat never asked.

- **2026-11-23 to 2026-11-24 · Chat 4** · *Origin:* adopted as proposed (this chat proposed Press the Wound after exact arithmetic showed Reckless −2 unlocked a Turn-1 4-step heavy opener; the designer adopted it "for now" and asked about refunding the largest step).
  - Tested, and it bore on replacing Reckless: under Reckless −2, a Turn-1 4-step attack (18 stamina from 16 max) downed a fresh sample fighter 80.4% of the time with a greatsword (18.8% dead outright) and 99.3% with a greataxe (49.4% dead outright) [exact arithmetic in this chat; repo: `design/Fix_Order_and_Dependencies.md` §13].
  - *Designer said:* "Sure, go with this for now. Do you think it'd be too strong to refund the largest stamina step? This would scale better and still reward larger weapons since that last step represents a larger portion of the total stamina spent on the attack. If this is too strong, then maybe it belongs in an ability to upgrade the core feature. This was actually very similar to my initial barbarian core idea, except instead of only triggering on HP damage it just had a strain cost." [msg, 2026-11-24]
  - *Designer decided:* adopt Press the Wound (weapon base cost, once on your turn, on melee HP damage) as the placeholder Barbarian core, and put the largest-step refund into a Tier-3 upgrade (`Relentless Fury`) (PR #34) [msg; repo: commits `c308db2`, `bc781bb`].
  - *Chat's reading:* this likely answers Chat 1's open question—the designer adopted a trigger on *dealing* HP damage to an enemy and compared it to their initial Barbarian core, implying the earlier "doesn't involve HP damage" constraint was about spending or taking the Barbarian's own HP (not confirmed verbatim, so slight uncertainty remains).
  - *Suggested status:* Idea (post-attack stamina refund on dealing melee HP damage): Exploratory ("for now"). Mechanism (weapon base cost, once on your turn): Mechanism open. Numbers: Numbers placeholder. Placement: Locked.

### Monk: Poised Guard

- **2026-11-22 · Chat 1** · *Origin:* designer's idea.
  - *Designer said:* "Monk gets an ability where if unarmored you can use N stamina of hold …" [msg, cut].
  - *Paraphrase:* if unarmored, stamina held on an attacker makes that many perfect blocks against it cost 1 without escalating [memory].
  - The designer described the drawn stamina as staying held "the way spending it on opportunity attacks works" [notes: handoff §4.4, quoted there].
- **2026-11-24 · Chat 1** · *Repo:* another chat wrote Poised Guard as spending up to 2 held stamina, each paying for a whole perfect block, only against an enemy that started its turn in your reach [repo].
  - *Designer said:* "Hmm, is this really bad? I'm tempted to say that the monk should be able to preemptively defend against enemies who they think will enter. If they're wrong and the enemy doesn't close, then they lose the use of that stamina for a round." [msg]
  - *Designer decided:* drop the reach condition; it now also works against opportunity attacks (PR #33) [repo].
  - Tested, and it bore on the decision: a hold set before contact is worth about 11 points when the Monk is charged, with no standoff [notes: review §8.6].
  - *Suggested status:* Idea (an unarmored Monk turns held stamina into perfect blocks against that enemy): Locked. Defending before contact: Locked. Mechanism: Mechanism open. Numbers (2 per attack): Numbers placeholder.

- **2026-12-03 · Chat 3** · The armor and shield tax (0.12.4) was decided in another chat [repo]. Claude's review here sized it: Poised Guard stays worthwhile in light armor, little in medium, almost nothing in heavy [notes: `claude/Branch_Review_v0.12.4_v0.13.0_UX_Web_2026-12-03.md`, "Poised Guard in armor"]. The designer made no statement about it in this chat.

- **2026-11-24 · Chat 4** · *Origin:* adopted with changes (this chat changed Chat 1's Monk core so held stamina is **spent** rather than moved off the creature while staying held, and initially added a "started its turn within your reach" condition that was removed after Chat 1's follow-up check).
  - *Designer said:* "I like the monk one, including the changes. Moving held stamina off of a creature (but keeping it held) in order to be able to spend stamina differently was convoluted." [msg]
  - *Designer decided:* held stamina used for Poised Guard is **spent** (gone until recovered), and after pasting Chat 1's review dropped the reach condition and included opportunity attacks (PR #34) [msg; repo: commits `c308db2`, `bc781bb`].
  - *Chat's reading:* spending held stamina directly (rather than detaching it while keeping it held/returning) is a clear simplification preference.
  - *Suggested status:* Mechanism (held stamina is spent, not kept returning): Locked.

- **2026-12-02 to 2026-12-03 · Chat 8** · *Origin:* designer's idea (revising the unarmored/shieldless restriction from Chat 1).
  - Supersedes Chat 1 (2026-11-22) on requiring the Monk to be unarmored and without a shield (this is the decision Chat 3's 2026-12-03 entry noted was made in another chat).
  - *Designer said* (2026-12-02): "Thoughts on allowing Poised Guard with armor and/or shields, maybe with +1 to the held stamina spend cost for each tier of armor worn?" [msg]
  - *Designer said* (2026-12-03): "Poised Guard +1 per armor tier (what would the equivalent be for shields?)." After exact arithmetic showed a shield at `+1`/block matched or beat an unarmored Monk while keeping `+1 MD`/`+1 RD`, *Designer said:* "Shields count as +2 stacking with armor." [msg]
  - *Designer decided:* allow Poised Guard in armor and with shields at `1 + armor tier + 2 for a shield` (stacking) held stamina per perfect block, up to 2 blocks (Packet 0.12.4, commit `89db656`, PR #39, now on `main`) [msg; repo].
  - *Chat's reading:* shifts unarmored play from a hard prohibition (which made armored Monk dips dead AP in `ability_design_report.md`) to a soft cost gradient where unarmored is cheapest while armored/shielded builds can still trigger Poised Guard if they commit larger holds.
  - *Suggested status:* Mechanism (allowed in armor and shields with rising held-stamina cost): Mechanism open. Numbers (`+1` per armor tier, `+2` for a shield, stacking): Numbers placeholder.

## Candidate abilities (current names, in the order of Candidate Abilities)

### Great Weapon Training (Fighter Tier 1)

- **2026-11-22 · Chat 1** · Already in the packet before this chat (since 0.11.2, from an earlier chat). This chat only kept it at Fighter Tier 1 [repo].

- **2026-11-17 to 2026-11-18 · Chat 2** · *Origin:* designer's idea [msg, 2026-12-03: "Great Weapon Training was my idea."].
  - *Designer decided:* in packet 0.11.2 it replaced the earlier candidate list, with the Fighter core as its prerequisite [repo].
  - *Designer said:* it "feels like the right sort of enhancement of a particular set of weapons. Potentially powerful and meaningfully changes the style of using them, but not just by making the damage numbers better." [repo: ledger CP-9 and the 0.11.2 changelog, copied there from the designer's message in this chat]
  - *Chat's reading:* the designer held it up as the model for weapon-specific abilities: few, careful, and changing how a weapon is used rather than its damage (see Across abilities, 2026-11-18).
  - *Suggested status:* Idea (an enhancement that changes how heavy weapons are used): Locked. Mechanism (+1 reach): Mechanism open; the 0.11.2 changelog calls it a placeholder [repo].

### Interpose (Fighter Tier 1)

- **2026-11-30 to 2026-12-01 · Chat 8** · *Origin:* adopted with changes (this chat designed and tested `Interpose REVISED`—a shield-adjacent ally defense reaction—in Round 6 of the artificial playtesting study to replace `Covering Hold`; the designer reworked its cost, trigger, and bonus into a base-1 action lending your shield's own defense bonus).
  - Tested, and it bore on replacing `Covering Hold`: in 300-trial `v0.12.2` runs, `Covering Hold` fired `0.00–0.26`/fight because enemies stood adjacent to the ally at distance 2 from a Reach-1 shield user, while restoring Reach-2 shields spiked bridge defender wins by `+23.3` to `+29.7` pp [notes: `ability_design_report.md`].
  - *Designer said* (2026-12-01): "What about Interpose as an action (base cost 1) for the shield user? It would give a defense bonus on a per-attack basis declared after the attack is rolled but before the defender assigns blocks. Same STR requirement and only ally adjacency requirement you said, and only one interpose can apply per attack." [msg]
  - *Designer said* (2026-12-01, exploring a simpler version): "For interpose, how about something simpler - just transferring your shield bonus to an ally for 1 non-action stamina?" [msg]
  - After this chat argued that a per-attack non-action transfer had no downside to the shield user whereas a base-1 action kept a personal escalation trade-off with zero cross-turn tracking, *Designer said* (2026-12-01): "For now make it a base 1 action that gives the shield bonus to another person against that one attack until start of your turn and doesn't remove your own shield bonus." Clarifying duration, placement, and melee/ranged scope: "1. Option A" / "2. Replace, and both melee and ranged" [msg] (Option A = against that one attack, repeatable at escalating action cost; Replace = replace and shelve `Covering Hold`; melee and ranged = inherits `Shields.md` STR 1 RD / STR 2 MD and one-shield cap). Later, alongside Intercept: "Specify that for ranged attacks it happens after the dash." [msg]
  - *Designer decided:* add Interpose at Fighter Tier 1 replacing `Covering Hold` in Packet 0.12.3—base-1 action after the attack roll (and ranged dive reactions) and before blocks, lending your shield's defense bonus (`+1 RD` at STR 1, `+1 MD` at STR 2; max one shield bonus, max one Interpose per attack) to an adjacent ally without removing your own shield bonus (commit `46fcd20`, PR #38, now on `main`) [msg; repo].
  - *Chat's reading:* framing Interpose as lending your shield's own bonus cleanly inherited `Shields.md`'s Strength tiers and one-shield limit, while making it a base-1 action built in an escalating limit without a per-round counter.
  - *Suggested status:* Idea (shield-user reaction lending shield defense to an adjacent ally, replacing `Covering Hold`): Locked. Mechanism (base-1 action per attack, post-roll/post-dive, doesn't remove own shield bonus): Mechanism open ("for now"). Placement (Fighter Tier 1): Mechanism open. Numbers (base cost 1): Numbers placeholder.

### Battle-Ready (Fighter Tier 2 ability)

- **2026-12-01 to 2026-12-03 · Chat 8** · *Origin:* adopted as proposed (proposed by this chat when the designer asked for minor theme-reinforcing tier-unlock mini-abilities; the designer confirmed how it interacted with `Drawing Weapons.md` and adopted it as Fighter's Tier 2 unlock in 0.12.4).
  - *Designer said* (2026-12-02): "Battle ready and quick hands look like they're the sort of small bonuses that make certain playstyles a lot smoother (though remind be how battle ready would interact with the existing rules?)." [msg]
  - *Designer said* (2026-12-03): "Battle Ready as fighter tier 2 unlock" [msg]
  - *Designer decided:* add Battle-Ready as the Fighter's Tier 2 ability in Packet 0.12.4—draw any weapon (or change grip) after attacking, shooting, or casting on your turn or outside your turn, as an action costing `weapon base + escalation` (shields still follow normal on-turn equip/remove rules) (commit `89db656`, PR #39, now on `main`) [msg; repo].
  - *Chat's reading:* the designer singled out Battle-Ready (alongside Quick Hands) as the model for a tier-unlock mini-ability—a small, playstyle-smoothing perk rather than a full feature's power spike. (Including grip changes came from this chat's wording note and was accepted under the designer's go-ahead to build 0.12.4.)
  - *Suggested status:* Idea (weapon-switching convenience as Fighter Tier 2 unlock): Mechanism open. Mechanism (lifts post-action/off-turn lockout for non-Quick-draw weapons while keeping action/escalation cost): Mechanism open. Placement (Fighter Tier 2 ability): Mechanism open.

### Sweep (Fighter Tier 2, Barbarian Tier 1)

- **2026-11-22 · Chat 1** · *Origin:* adopted with changes. It was Claude's round 1 candidate [notes: `claude/Ability_Candidates_2026-11-20.md`].
  - *Designer said:* "Sweep as Tier 2 fighter and Tier 1 barbarian (1 stamina per extra target … contiguous …)" [msg, cut].
  - *Paraphrase:* enemies chosen, so allies aren't hit; targets contiguous [notes: handoff §2.2].
  - Claude flagged +1 per target as the first number to move: 3.9 stamina forced per stamina spent [notes].
  - *Suggested status:* Idea: Mechanism open. Numbers: Numbers placeholder.
- **2026-11-24 · Chat 1** · *Repo:* another chat changed it in 0.11.6: +2 per extra square along one ring, up to Strength extra squares, and it hits allies. Not discussed with the designer here.

- **2026-11-24 · Chat 4** · *Origin:* adopted with changes (this chat proposed raising the extra-target cost to `+2`, restricting to consecutive squares around you, and handling reach weapons; the designer confirmed hitting allies and paying empty squares, replaced this chat's 3-square cap with `Strength` extra squares, and asked to make explicit that it is part of a melee attack).
  - *Designer said* (on `+2` per extra square): "Sure, sounds fine. Still cheaper than the heavy weapon base, which leaves it good for them." [msg]
  - *Designer said* (on consecutive squares and reach): "Makes sense. I assume this means you go around the 8 squares adjacent to you in a (counter)clockwise fashion, including potentially hitting allies and paying even for empty squares? That seems fair if so. Try to word that clearly, and either have wording that naturally clarifies what happens with reach weapons or say explicitly how those work (or don't work)." [msg]
  - *Designer said:* "Maybe replace the 3 square cap with extra squares equal to STR? Also just to make sure, is there more description to make it clear that this is part of an attack as opposed to just a special ability on its own? Or is that being changed?" [msg]
  - *Designer decided:* `+2` stamina per extra square (empty or occupied), sweeping clockwise or counterclockwise through consecutive adjacent squares at the same distance from you (handling reach weapons), hitting allies as well, capped at Strength extra squares, and explicitly worded as the first step of a normal melee attack (PR #32) [msg; repo: commit `382a500`].
  - *Suggested status:* Idea (heavy-weapon arc sweep as the first step of a melee attack): Mechanism open. Mechanism (same-distance consecutive ring, hits allies, pays empty squares): Mechanism open. Numbers (`+2` per extra square; cap of Strength extra squares): Numbers placeholder.

### Hard to Shake (Fighter Tier 2)

- **2026-11-22 · Chat 1** · *Origin:* adopted with changes. It was called "Hold the Line" in Claude's placement notes [notes: `claude/Ability_Tree_Placement_2026-11-21.md`].
  - *Designer said:* "Hard to Shake as new name for the earlier Hold the Line as Tier 2 fighter (… limit to melee opportunity attacks and stamina tax for now)" [msg, cut].
  - *Suggested status:* Idea: Mechanism open. Scope (limited "for now"): Exploratory.

- **2026-11-24 · Chat 4** · *Designer said:* "Maybe make Hold the Line require Hard to Shake?" [msg]
  - *Designer decided:* Hard to Shake became the prerequisite for Hold the Line (PR #32) [msg; repo: commit `382a500`]. No change to Hard to Shake's own mechanism.

### Intercept (Fighter Tier 2)

- **2026-12-01 · Chat 8** · *Origin:* designer's idea (proposed as a higher-tier upgrade above Interpose; this chat proposed folding Interpose into the dash to avoid double action-escalation penalties in medium/heavy armor and scoping the OA ban to the current turn).
  - *Designer said:* "Thoughts on a higher tier ability above Interpose that allows you to dash at least once if it puts you by an ally when they're targeted by an attack? I guess it should probably be after seeing the rolls so there's just one clean decision point. Should this also prevent opportunity attacks until the start of the next turn or something so you can't dash in to stop the attacker from backing out?" [msg]
  - After this chat laid out folding Interpose into the final dash with a "no opportunity attacks for the rest of the current turn" limit and noted ranged dive timing and nested OAs, *Designer said:* "Do the part of the action no opportunity attack version for now. Specify that for ranged attacks it happens after the dash. And yes, it could trigger nested attacks, which seems ok?" [msg]
  - *Designer decided:* add Intercept at Fighter Tier 2 (prerequisite Interpose) in Packet 0.12.3—after the attack roll (and ranged dive reactions) and before blocks, dash one or more times to end next to a targeted ally and apply Interpose as part of the final dash (normal dash costs and OAs; no opportunity attacks for the rest of the current turn or dash phase) (commit `46fcd20`, PR #38, now on `main`) [msg; repo].
  - *Chat's reading:* the designer wanted a bodyguard dash-in upgrade with one clean post-roll decision point, deliberately preventing mid-turn dash-in pinning while accepting nested OAs during the rescue dash.
  - *Suggested status:* Idea (dash-to-Interpose bodyguard upgrade): Mechanism open. Mechanism (folded into dash, post-roll/post-dive, no OAs for rest of turn/dash phase, nested OAs allowed): Mechanism open ("for now"). Placement (Fighter Tier 2, prerequisite Interpose): Mechanism open.

### Steady Aim (Rogue Tier 1, Fighter Tier 2)

- **2026-11-22 · Chat 1** · *Origin:* adopted with changes. In Claude's round 3 it set stamina aside in a new pile [notes: `claude/Ability_Candidates_Round3_2026-11-21.md`].
  - *Designer said:* "Steady Aim as Tier 1 rogue and Tier 2 fighter (…)" [msg, cut].
  - *Designer decided:* use the holds you already have, not a new pile; steps paid fully by the hold don't escalate [notes: round 5 §1].
  - *Suggested status:* Mechanism (uses existing holds): Locked. Rest: Mechanism open.

### Stand Your Ground (Fighter Tier 3 ability)

- **2026-12-01 to 2026-12-03 · Chat 8** · *Origin:* adopted with changes (this chat proposed **Stand Ground** at 2 stamina per square as a Fighter Tier 3 unlock; the designer renamed it **Stand Your Ground**, tried 1 stamina per square, then accepted raising it back to 2 stamina per square "for now").
  - *Designer said* (2026-12-03): "a variant of Stand Ground (rename to Stand Your Ground) that costs 1 stamina per square you'd be moved." [msg]
  - After this chat noted that `1` stamina per square made resisting `Shove` and blocking `Drive Through` almost automatic for Tier 3+ Fighters, *Designer said* (2026-12-03): "Sure, raise Stand Your Ground to 2 stamina per square for now." [msg]
  - *Designer decided:* add Stand Your Ground as the Fighter's Tier 3 ability in Packet 0.12.4—spend 2 non-action stamina per square of Forced Movement to stay in your square (commit `89db656`, PR #39, now on `main`) [msg; repo].
  - *Suggested status:* Idea (spending stamina to resist Forced Movement as Fighter Tier 3 unlock): Mechanism open. Placement (Fighter Tier 3 ability): Mechanism open. Numbers (`2` stamina per square): Numbers placeholder ("for now").

### Hold the Line (Fighter Tier 3)

- **2026-11-22 · Chat 1** · *Origin:* adopted as proposed: Claude's round 3 version, one hold on your whole reach.
  - *Designer said:* "The later Hold the Line as Tier 3 fighter" [msg].
  - *Suggested status:* Exploratory. No designer comment beyond its placement.

- **2026-11-24 · Chat 4** · *Origin:* revised in this chat (already in the packet from Chat 1).
  - *Designer said:* "Maybe make Hold the Line require Hard to Shake?" [msg]
  - *Designer said* (before deciding to shelve Quick Reflexes): "Can you clarify the wording of one or both abilities so that Quick Reflexes can draw from this universal pool as well (maybe only as long as the enemy is within melee reach)? Or will that cause balance or wording problems?" [msg]
  - *Designer decided:* add Hard to Shake as prerequisite (PR #32) [msg; repo: commit `382a500`].
  - *Chat's reading:* this chat flagged that Tier 3 Hold the Line otherwise made Tier 2 Hard to Shake dead weight; adding the prerequisite turned Hard to Shake into a stepping stone.
  - *Suggested status:* Placement (requires Hard to Shake): Mechanism open.

### Unshaken (Fighter Tier 3)

- **2026-11-22 · Chat 1** · Claude proposed it in round 5, in an eroding version: an attack that costs you no more HP than your Will doesn't end your holds, but each hold loses that much stamina [notes: round 5]. The designer added it in another chat; no designer statement in this one.

- **2026-11-24 · Chat 4** · *Origin:* adopted as proposed (from Chat 1's handoff §3.4 eroding version; this chat reviewed it favorably as giving Will a martial role while preserving wound counterplay).
  - *Designer said:* "I'd rather just add them in 0.11.6 while we're already thinking about them. They'll all be marked exploratory anyway." "Add Shove, Dive Through, Unshaken, and Many Hands." [msg]
  - *Designer decided:* add Unshaken (eroding holds by HP lost when an attack costs no more HP than Will) at Fighter Tier 3 as an exploratory placeholder (PR #32) [msg; repo: commits `382a500`, `8af3d26`].
  - *Suggested status:* Idea: Exploratory. Mechanism: Exploratory. Placement: Exploratory.

### Riposte (Rogue Tier 1, Monk Tier 2)

- **2026-11-20 · Chat 1** · *Origin:* designer's idea.
  - The designer's text, as quoted in round 2: "When you perfect block all damage from an enemy's melee attack, until the start of your next turn, your first melee attack step against that enemy doesn't count as an action for the sake of cost escalation." [notes: `claude/Ability_Candidates_Round2_2026-11-20.md` §1, quoted there]
  - *Paraphrase:* expected to suit high-defense, low-armor, lighter-weapon characters, and wanted it verified independently [memory].
  - Claude confirmed the lean, found it weak in duels, and read the timing as "until the end of your next turn" [notes].
- **2026-11-22 · Chat 1** · *Designer said:* "Riposte as Tier 2 rogue and Tier 1 monk" [msg]. It was later moved to Rogue 1 / Monk 2 in another chat [repo].
  - *Suggested status:* Idea: Mechanism open. Placement: Exploratory.

- **2026-11-18 · Chat 2** · The designer's line that generic active abilities "like 'Riposte' or 'Parry'" won't be sold for Ability Points (Across abilities, 2026-11-18) came before this Riposte existed. It was about the earlier Riposte, an opportunity attack after a perfect block, now in Earlier Candidate Abilities [repo]. A later addition to the design notes, from another chat, separates passive triggers on mechanics the rules already track from chosen buttons [repo: design notes, 2026-11-22].

- **2026-11-24 · Chat 4** · *Origin:* placement revised in this chat (this chat noted that Monk Tier 1 stacked Riposte with Monk's core on the same perfect-block shutout trigger and that the wording read more like Rogue's weapon-fencing style).
  - *Designer said:* "Go ahead and switch them. I agree the wording sounds kinda like a weapon riposte, which fits rogue's 'gear' orientation better." [msg]
  - *Designer decided:* swap Riposte from Monk 1 / Rogue 2 to Rogue 1 / Monk 2 (PR #32) [msg; repo: commit `382a500`].
  - *Suggested status:* Placement (Rogue Tier 1, Monk Tier 2, matching Rogue's gear orientation): Mechanism open.

- **2026-12-01 · Chat 8** · *Origin:* designer's idea (reworking Riposte from a delayed non-escalating step into an immediate opportunity attack).
  - Supersedes Chat 1 (2026-11-20) on Riposte's mechanism (the delayed-next-turn non-escalating step).
  - Context: this chat's artificial playtest study flagged low conversion (`~13%`) on the delayed-step Riposte due to an engine expiry bug and targets moving or dying before the holder's turn [notes: `ability_design_report.md`].
  - *Designer said:* "Thoughts on making Riposte an opportunity attack that triggers immediately after the blocked attack? That was probably more of what I had in mind." [msg]
  - After this chat confirmed the immediate-OA counterplay and proposed excluding opportunity attacks (to stop ping-pong loops), requiring melee reach, keeping "perfect blocks alone (no grazing blocks and no damage left for armor)", and asked whether held stamina should add to the Riposte OA cap, *Designer said:* "Sounds good on excluding opportunity attacks and other stuff." Later: "Allowing hold stamina sounds fine." [msg]
  - *Designer decided:* rework Riposte in Packet 0.12.3 into an immediate opportunity attack when you stop all damage of a non-OA melee attack within your melee reach with perfect blocks alone, using the normal OA cap including held stamina (commit `46fcd20`, PR #38, now on `main`) [msg; repo].
  - *Chat's reading:* the immediate-OA trigger matched what the designer originally pictured, dropped cross-turn tracking, and kept heavy armor from triggering Riposte via armor soak while preserving Monk/hold synergy.
  - *Suggested status:* Idea (immediate counter-OA after stopping a melee attack with perfect blocks alone): Locked ("more of what I had in mind"). Mechanism (excludes OAs, requires reach, perfect blocks alone with no armor soak, allows held stamina in OA cap): Mechanism open. Placement (Rogue Tier 1, Monk Tier 2): unchanged from Chat 4.

### Tumble (Rogue Tier 1, Monk Tier 1)

- **2026-11-22 · Chat 1** · *Origin:* adopted with changes. Claude's round 3 version applied to dashes only [notes].
  - *Designer said:* "Tumble as Tier 1 monk and Tier 2 rogue (just apply to any movement for now)" [msg]. It was later moved to Rogue 1 in another chat [repo].
  - *Suggested status:* Idea: Mechanism open. Scope (any movement, "for now"): Exploratory.

- **2026-11-24 · Chat 4** · *Origin:* placement revised in this chat (this chat suggested moving Rogue from Tier 2 to Tier 1 to match Monk).
  - *Designer said:* "Sure, sounds fine." [msg]
  - *Designer decided:* move Tumble to Rogue Tier 1 alongside Monk Tier 1 (PR #32) [msg; repo: commit `382a500`].
  - *Suggested status:* Placement (Tier 1 in both Rogue and Monk): Mechanism open.

- **2026-12-03 · Chat 8** · *Origin:* designer's simplification of Tumble's duration/scope.
  - Supersedes Chat 1 (2026-11-22) on scoping Tumble to a single "move" (which had left edge cases around whether drawing a weapon mid-bundle split a move).
  - Context: while reviewing 0.13.1 dash-phase bundling, this chat flagged that `Candidate Abilities.md` didn't say whether drawing a weapon mid-bundle ended a Tumble "move" [notes: this chat's review reply, 2026-12-03].
  - *Designer said:* "Maybe simplify tumble to so it applies to movement-based opportunity attack triggers for the turn (or dash phase) where the avoidance cost was paid? So you could leave reach paying 1, reenter reach, and leave reach without needing to pay a second time (and also attack and take other actions)? That makes it cleaner to use and I'm not sure if it's a super strong ability otherwise." [msg]
  - *Designer decided:* simplify Tumble so paying an enemy to avoid a movement-triggered opportunity attack covers all movement-triggered opportunity attacks from that enemy for the rest of the current turn (or dash phase), even across re-entering reach, attacking, drawing, or taking other actions, while excluding non-movement triggers like shooting in reach (`rules/v0.12.4` commit `a66ea0c`, PR #39, merged into `main`) [msg; repo].
  - *Chat's reading:* the designer prioritized cleaner table adjudication over tracking "move" boundaries and judged Tumble modest enough to afford the wider window.
  - *Suggested status:* Idea: Mechanism open. Mechanism (covers all movement-triggered OAs from that enemy for the rest of the turn or dash phase): Mechanism open ("Maybe simplify…").

### Quick Hands (Rogue Tier 2 ability)

- **2026-12-01 to 2026-12-03 · Chat 8** · *Origin:* adopted as proposed (proposed by this chat as a Rogue Tier 2 unlock mini-ability; the designer praised it alongside Battle-Ready and adopted it in 0.12.4).
  - *Designer said* (2026-12-02): "Battle ready and quick hands look like they're the sort of small bonuses that make certain playstyles a lot smoother" [msg]
  - *Designer said* (2026-12-03): "Quick Hands as rogue tier 2 unlock" [msg]
  - *Designer decided:* add Quick Hands as the Rogue's Tier 2 ability in Packet 0.12.4—drawing a Quick-draw weapon (dagger or shortsword) after acting or outside your turn costs 1 flat stamina and isn't an action (no escalation or armor Strength-shortfall surcharge) (commit `89db656`, PR #39, now on `main`) [msg; repo].
  - *Suggested status:* Idea (build-smoothing Quick-draw convenience as Rogue Tier 2 unlock): Mechanism open. Mechanism (1 flat non-action stamina): Mechanism open. Placement (Rogue Tier 2 ability): Mechanism open.

### Patient Opportunist (Rogue Tier 2)

- **2026-11-24 · Chat 1** · Claude's review flagged that holding in a dash phase lets you hold freshly recovered stamina, which the end-of-turn order prevents (capped at 1 + Cunning) [notes: review §8.2]. No designer statement in this chat; the changelog later called it intentional [repo].

- **2026-11-24 · Chat 4** · *Origin:* designer's idea (the designer proposed both allowing dash-phase holds as a Rogue core upgrade and splitting Opportunist stamina across dash phases; this chat named it and placed it at Rogue Tier 2).
  - *Designer said* (asking about Opportunist): "What does aiming between turns mean? Going off of steady aim - what do you think of about allowing holds to be placed during this phase (either as part of the core or as a later upgrade to the core)?" [msg]
  - *Designer said:* "Go ahead and create that rogue upgrade and slate it for 0.12.0. Thoughts on also having this allow you to split up stamina between 'dashes'?" [msg]
  - *Designer decided:* add Patient Opportunist at Rogue Tier 2 in 0.12.0—split Opportunist's `1 + Cunning` limit across any number of dash phases between turns, and allow placing holds within that same limit (PR #34) [msg; repo: commit `c308db2`].
  - *Chat's reading:* this chat suggested putting dash-phase holds in a Rogue upgrade rather than the Tier-0 core. When Chat 1's review flagged that dash-phase holds can hold freshly recovered stamina, this chat added the changelog note accepting that small `1 + Cunning` Tier-2 exception (`bc781bb`) under the designer's general go-ahead ("Otherwise, update the two branches/PRs with commits with the needed updates …" [msg]), without a separate designer statement specifically on the fresh-recovery hold bypass.
  - *Suggested status:* Idea (upgrading Opportunist to split across dash phases and set dash-phase holds): Mechanism open. Placement (Rogue Tier 2): Exploratory. Numbers (`1 + Cunning` shared cap): Numbers placeholder.
  - *Open:* whether holding freshly recovered stamina (within the `1 + Cunning` cap) is explicitly acceptable to the designer.

### Duck and Roll (Rogue Tier 3 ability)

- **2026-12-03 · Chat 3** · Claude's review flagged that with 0.13.0's Prone rules, dropping prone in place for one dash, plus Duck and Roll, gave +3 Ranged Defense against a shot [notes: `claude/Branch_Review_v0.12.4_v0.13.0_UX_Web_2026-12-03.md`, "Prone dive"].
  - *Designer said* (about the Prone bonus, not Duck and Roll itself): "Having it not stack with the dive bonus also makes sense as an adjustment." [msg]
  - *Designer decided:* Prone's +1 doesn't stack with the dive's +1 [repo: commit 6096710 on `rules/v0.13.0`, now on `main`]. Duck and Roll's text didn't change; its +1 still adds to the dive.
  - *Chat's reading:* this chat shows nothing about Duck and Roll's intent; only its size changed, through the Prone rule.

- **2026-12-01 to 2026-12-03 · Chat 8** · *Origin:* adopted with changes (this chat proposed Duck and Roll as upgrading half cover to three-quarters cover on a ranged dive; the designer changed it to upgrading no cover to half cover and placed it as Rogue's Tier 3 ability in 0.12.4, prior to Chat 3's review of its interaction with 0.13.0 Prone).
  - *Designer said* (2026-12-03): "a variant of Duck and Roll where no cover becomes half cover on a dive for rogue tier 3 unlock." [msg]
  - *Designer decided:* add Duck and Roll as the Rogue's Tier 3 ability in Packet 0.12.4—when you react to a ranged attack with a dash (dive) and end in no cover, you count as having half cover (+1 Ranged Defense) on top of the +1 Ranged Defense for reacting (commit `89db656`, PR #39, now on `main`) [msg; repo].
  - *Chat's reading:* shifting from half→three-quarters cover to no→half cover made the perk useful in open terrain where unshielded Rogues are most exposed to arrows rather than depending on nearby half cover.
  - *Suggested status:* Idea (making open-ground ranged dives safer as Rogue Tier 3 unlock): Mechanism open. Mechanism (no cover counts as half cover on a dive): Mechanism open. Placement (Rogue Tier 3 ability): Mechanism open.

### Martial Artist (Monk Tier 1)

- **2026-12-03 · Chat 3** · *Origin:* not shown in this chat; it was added in 0.12.4 by another chat [repo].
  - Claude's review said it has the same numbers as a dagger, so it mostly makes the unarmed concept work. That's in tension with the Class Trees line that an Ability Point purchase should be a real power boost [notes: this chat's review reply].
  - *Designer said:* "The unarmed abilities added could make unarmed OAs work like normal weapons (maybe with monk's increased OA cap from FIN giving unarmed an initial edge over daggers in certain cases prior to other abilities enhancing the playstyle)." [msg] (Full message under Across abilities, 2026-12-03.)
  - *Designer decided:* its unarmed opportunity attacks don't need held stamina; they're paid like a weapon's [msg; repo: commit 50d9114].
  - Claude's review said it was unclear whether an ability-added unarmed damage die could crit. *Designer said:* "Good point, you can remove the no crit part." [msg] *Designer decided:* dice that abilities add to unarmed strikes can crit like any weapon die [repo: commit 275aa37].
  - *Chat's reading:* the designer sees the every-Finesse opportunity attack cap as unarmed's early edge over daggers, with other abilities expected to build out the unarmed style later. That part was hedged ("maybe").
  - *Suggested status:* Idea (unarmed works like a weapon, with an early edge over daggers): Exploratory. Mechanism (no held stamina needed for unarmed opportunity attacks): Mechanism open. Numbers (cap of 1 + Finesse): Numbers placeholder (marked placeholder in the rules).
  - *Open:* whether it's a real power boost over carrying a dagger. The designer didn't respond to that point.

- **2026-12-02 to 2026-12-03 · Chat 8** · *Origin:* designer's idea (created here for Packet 0.12.4—this is the origin Chat 3's entry noted was from another chat, before Chat 3's review dropped "never crits" and added the held-stamina-only unarmed OA rule).
  - *Designer said* (2026-12-02): "I'm debating adding unarmed support as a set of monk/barbarian (and maybe fighter but not sure) actual abilities. I don't imagine monk will require unarmed or even encourage it as much as 5e, but the fantasy is probably fun." [msg]
  - *Designer said* (2026-12-03): "Martial Artist tier 1 monk ability that increases unarmed to 1d4+(STR or FIN) (maybe using/allowing AGI also?) if both hands are free. Same as above for adding stuff to unarmed." [msg]
  - After this chat pointed out that `1d4 + STR/FIN` trailed a free dagger (`1d4 + 1 + AGI/FIN`) and lacked melee-weapon Melee Defense and a bare-handed perk, *Designer said* (2026-12-03): "Oh right, yes, I knew I was forgetting something on the unarmed - they should both add FIN to MD while both hands are free. I imagine they'll each tie into other stuff too - add notes to the barbarian one for grappling tie ins (either in the ability or in the grappling rules regarding free hands themselves) and the monk one for monk ability synergy or other stuff. Maybe for the monk one, have every FIN count towards the OA limit instead of every odd FIN as a placeholder?" [msg]
  - Confirming standard weapon Melee Defense and the 0.12.2 `+1` flat damage bonus: "Correct, both add even FIN the same as all other weapons." / "Good catch, yes, add the flat bonus too. That actually gives a nice explanation for where the base 1 damage on the untrained unarmed strike comes from." [msg]
  - *Designer decided:* add Martial Artist at Monk Tier 1 in Packet 0.12.4—while both hands are free, unarmed strikes deal `1d4 + 1 + (STR, AGI, or FIN)`, count as wielding a melee weapon for Melee Defense (`+1` + even FIN), and (placeholder) use `1 + FIN` as the unarmed OA cap, with a TODO note for future Monk synergies (commit `89db656`, PR #39; later amended in Chat 3 by commits `275aa37` and `50d9114`, all on `main`) [msg; repo].
  - *Chat's reading:* Martial Artist is intended as an optional bare-handed Monk enabler (not mandatory for Monks), with the `1 + FIN` OA cap explicitly chosen as a placeholder perk until future Monk unarmed synergies are written.
  - *Suggested status:* Idea (optional unarmed Monk enabler with future synergy hooks): Mechanism open. Mechanism (both hands free, `1d4 + 1 + STR/AGI/FIN`, melee-weapon MD): Mechanism open. Numbers (`1 + FIN` OA cap): Numbers placeholder. Placement (Monk Tier 1): Mechanism open.

### Many Hands (Monk Tier 1)

- **2026-11-21 · Chat 1** · Claude proposed it in round 3, for the Monk [notes]. Later, by the tree coins, Claude suggested the Rogue [notes: handoff §3.4]. It was placed at Monk 1 in another chat ("designer's call") [repo]. No designer statement in this chat.

- **2026-11-24 · Chat 4** · *Origin:* adopted as proposed (from Chat 1's handoff §3.4; this chat reviewed it favorably as crowd-fighting without 1v1 duel bloat, placed it at Monk Tier 1, and wrote it as paying current escalation without raising it).
  - *Designer said:* "I'd rather just add them in 0.11.6 while we're already thinking about them. They'll all be marked exploratory anyway." "Add Shove, Dive Through, Unshaken, and Many Hands." [msg]
  - *Designer decided:* add Many Hands at Monk Tier 1 as an exploratory placeholder (PR #32) [msg; repo: commit `382a500`].
  - *Chat's reading:* placement at Monk Tier 1 and the "pays current escalation, doesn't add to it" wording came from this chat's draft rather than a specific designer instruction (note that Chat 1's review table read the branch changelog's "designer's call" as covering Monk 1 placement, whereas the designer gave a blanket approval to add the four exploratory abilities).
  - *Suggested status:* Idea: Exploratory. Mechanism: Exploratory. Placement: Exploratory.

### Long Stride (Monk Tier 1, Barbarian Tier 2)

- **2026-11-22 · Chat 1** · *Origin:* designer's idea; filler.
  - *Designer said:* "New ability (pick a name) Tier 1 monk and Tier 2 barbarian that gives +1 square of on-turn movement …" [msg, cut]. Claude named it.
  - *Paraphrase:* a generic ability fitting the tree's vibe, where no more synergistic ability fits [notes: handoff §1.3].
  - *Suggested status:* Idea: Exploratory (filler, replaceable). Numbers: Numbers placeholder.
  - *Open:* can it take Movement past 8? Claude read yes; unconfirmed.

### Ready Poise (Monk Tier 2 ability)

- **2026-12-02 to 2026-12-03 · Chat 8** · *Origin:* adopted with changes (this chat proposed Ready Poise as a flat 2-stamina pre-opening-dash-phase hold when the designer asked for more Monk tier-unlock mini-abilities; the designer scaled it to `1 + WIL`, moved it into the opening dash phase in initiative order, and later confirmed dash-phase priority commitment and bundling).
  - *Designer said* (2026-12-02, on Monk mental stats): "Eg "ready poise" keying off of INT or WIL - my first thought was WIL to represent your willpower keeping your guard up and maybe your will playing into disciplined training, but I could see INT for reading opponents allowing better holds or also counting as training." [msg]
  - *Designer said* (2026-12-03): "Ready Poise for monk tier 2 unlock, allowing up to 1+WIL stamina to be held. Have this work during the dash phase in initiative order much like the rogue Opportunist ability except Ready Poise only applies on the first dash phase of the fight." [msg]
  - *Designer said* (2026-12-03, answering `> Ready Poise (opening dash phase hold) is not an action. Should it satisfy priority commitment (probably yes) and bundle with dashes?`): "Yes to both." [msg]
  - *Designer decided:* add Ready Poise as the Monk's Tier 2 ability in Packet 0.12.4—during the opening dash phase only, act in initiative order (not an action, no escalation) to hold up to `1 + Will` starting ready stamina on enemies; satisfies dash-phase priority commitment (if holding at least 1 stamina) and combines with dashes, draws, and other dash-phase actions (commits `89db656`, `a66ea0c`, PR #39, now on `main`) [msg; repo].
  - *Chat's reading:* placing Ready Poise inside the opening dash phase reused Opportunist's timing rather than adding a pre-fight window, and keying it to Will followed the designer's willpower/discipline instinct while Monk's broader INT-vs.-WIL split stays open.
  - *Suggested status:* Idea (setting an opening Poised Guard hold in the first dash phase): Mechanism open. Mechanism (opening dash phase in initiative order, non-action, satisfies priority commitment and bundles with dashes): Mechanism open. Numbers (`1 + Will`, and Will vs. INT/CUN): Numbers placeholder / Exploratory. Placement (Monk Tier 2 ability): Mechanism open.

### Deflect Missiles (Monk Tier 2)

- **2026-12-03 · Chat 3** · Claude's review said its flavor contradicts the Ranged Defense note ("You can't plausibly parry an arrow") [notes: this chat's review reply; repo: Ranged Defense].
  - *Designer said:* "Any suggestions for more ambiguous flavor wording?" [msg]
  - Claude suggested names (Turn Aside, Slip the Shot, Read the Draw, Out of the Line) and a flavor line about watching the marked archer. Nothing was picked in this chat [notes: this chat's reply].
  - *Chat's reading:* the designer wants to keep the mechanism and make the fiction neutral between dodging and deflecting.
  - *Open:* name and flavor text.

- **2026-12-02 to 2026-12-03 · Chat 8** · *Origin:* designer's idea combined with this chat's **Turn the Shot** mechanism (the designer asked for a 5e-style Deflect Missiles ability; this chat initially proposed **Turn the Shot** as a tier unlock extending Poised Guard to ranged attacks and later suggested an active `+1/+2 RD` reaction; the designer picked the **Turn the Shot** Poised Guard mechanism as a full Tier 2 ability named **Deflect Missiles**).
  - *Designer said* (2026-12-02): "I like the 5e "deflect missiles" type of ability and figured one of those should probably exist. Not sure if it should be a tier prereq mini ability or a full ability. Was debating having the effect be stronger if you have more hands free, but blocking arrows with a sword might also be flavorful (not that literally blocking or catching the arrow is the only way for this to work well - just being better at moving out of the way might be a more plausible flavoring)." [msg]
  - *Designer said* (2026-12-03): "Tier 2 monk ability Deflect Missiles that allows Poised Guard to apply to ranged attacks instead of just melee attacks." [msg]
  - *Designer decided:* add Deflect Missiles at Monk Tier 2 in Packet 0.12.4—Poised Guard also applies to ranged attacks made against you by an enemy you hold, with the same held-stamina cost per block and 2-block limit (commit `89db656`, PR #39, now on `main`) [msg; repo].
  - *Chat's reading:* the designer already noted on 2026-12-02 that evasive flavoring ("moving out of the way") might be more plausible than literal arrow-catching, aligning with the naming/flavor revision later raised in Chat 3.
  - *Suggested status:* Idea (a Monk anti-ranged defense ability): Locked (idea); Exploratory (name/flavor). Mechanism (Poised Guard applies to ranged attacks from held enemies): Mechanism open. Placement (Monk Tier 2 full ability): Mechanism open.

### Release the Breath (Monk Tier 3 ability)

- **2026-12-02 to 2026-12-03 · Chat 8** · *Origin:* adopted as proposed (proposed by this chat when the designer asked for more Monk tier-unlock mini-abilities; adopted for Monk Tier 3 "for now").
  - *Designer said* (2026-12-03): "Release the Breath for monk tier 3 unlock for now." [msg]
  - *Designer decided:* add Release the Breath as the Monk's Tier 3 ability in Packet 0.12.4—when an enemy you hold goes down (incapacitated or dead), stamina still held on it returns to ready stamina immediately instead of becoming returning stamina (commit `89db656`, PR #39, now on `main`) [msg; repo].
  - *Suggested status:* Idea (immediate hold-stamina return when a held enemy goes down): Mechanism open ("for now"). Placement (Monk Tier 3 ability): Exploratory ("for now").

### Brawler (Barbarian Tier 1)

- **2026-12-03 · Chat 3** · *Origin:* not shown in this chat; it was added in 0.12.4 by another chat [repo].
  - *Designer decided:* like Martial Artist, its unarmed opportunity attacks don't need held stamina, and its damage die can crit (see Martial Artist and Across abilities, 2026-12-03) [msg; repo: commits 275aa37, 50d9114].
  - Claude's review said it works against the Barbarian core: Press the Wound refunds the weapon's base cost, which is only 1 for fists [notes: this chat's review reply]. The designer didn't respond to that.
  - *Suggested status:* Mechanism (no held stamina needed for unarmed opportunity attacks): Mechanism open.

- **2026-12-02 to 2026-12-03 · Chat 8** · *Origin:* designer's idea (created here for Packet 0.12.4—this is the origin Chat 3's entry noted was from another chat, before Chat 3's review dropped "never crits" and added the held-stamina-only unarmed OA rule).
  - *Designer said* (2026-12-03): "Brawler tier 1 barbarian ability that increases unarmed to 1d6+STR if both hands are free. If there are other things that should be added to unarmed, those can maybe be added here." [msg]
  - After this chat flagged the missing Melee Defense and 0.12.2 `+1` flat damage bonus, *Designer said* (2026-12-03): "Oh right, yes, I knew I was forgetting something on the unarmed - they should both add FIN to MD while both hands are free. I imagine they'll each tie into other stuff too - add notes to the barbarian one for grappling tie ins (either in the ability or in the grappling rules regarding free hands themselves)…" / "Correct, both add even FIN the same as all other weapons." / "Good catch, yes, add the flat bonus too. That actually gives a nice explanation for where the base 1 damage on the untrained unarmed strike comes from." [msg]
  - *Designer decided:* add Brawler at Barbarian Tier 1 in Packet 0.12.4—while both hands are free, unarmed strikes deal `1d6 + 1 + STR` and count as wielding a melee weapon for Melee Defense (`+1` + even FIN), with a TODO note for future grappling tie-ins (commit `89db656`, PR #39; later amended in Chat 3 by commits `275aa37` and `50d9114`, all on `main`) [msg; repo].
  - *Chat's reading:* the designer expects Brawler's full identity and value to come alongside future grappling / free-hand rules.
  - *Suggested status:* Idea (optional Barbarian unarmed/grappling enabler): Mechanism open. Mechanism (both hands free, `1d6 + 1 + STR`, melee-weapon MD): Mechanism open. Placement (Barbarian Tier 1): Mechanism open.
  - *Open:* grappling tie-in once grappling rules exist (and Chat 3's note on `Press the Wound` refunding only 1 stamina for base-1 fists).

### Shove (Barbarian Tier 1, Monk Tier 2)

- **2026-11-22 · Chat 1** · *Origin:* designer's idea, a variant of Throw.
  - *Designer said:* "I'm considering adding a variant of Throw to Barbarian and Monk in an 0.11.6 …" [msg, cut].
  - The designer's first text: "When you deal HP damage to a medium or smaller target, you can move that target 1 square. You can move a large or smaller creature if your STR is at least 3 and huge or smaller if your STR is at least 5." [notes: round 5 §2, handoff §3.1, quoted there]
  - *Paraphrase:* it's the example of an ability modified by an attribute; it should be viable for some Monk builds but lean toward the Barbarian, who is more likely to invest in Strength [notes: handoff §3.1].
- **2026-11-22 · Chat 1** · *Designer said:* "Maybe an alternative to the hard STR cutoffs is just saying that your STR needs to be at least as high as theirs? …" [msg, cut].
  - *Paraphrase:* the designer also floated "HP dealt at least their Strength" and "your Strength plus HP dealt against theirs". They expected some of these to be annoying to compare live, "but maybe it's a better direction" [notes: handoff §3.1, partly quoted].
  - *Designer said* (size categories): "Agreed, remove adding that from the handoff doc in 0.11.6, but keep a mention that it was considered" [msg].
  - *Designer said* (monsters with Strength above the human scale): "I agree they should be able to." [msg]
  - *Designer said* (revealing Strength): "Maybe, but not necessarily. It should at least be known when (if ever) STR needs to be revealed in order to assess the power of the ability and play it at the table, which is worth noting." [msg]
  - *Repo:* it landed in 0.11.6 (another chat) as "its Strength no higher than yours".
  - *Suggested status:* Idea (push on a wound; the attribute example): Locked. Trees (Barbarian, and Monk with a lean to Barbarian): Locked. Tiers: Exploratory. Who can be moved (Strength comparison): Mechanism open. Numbers (1 square): Numbers placeholder.

- **2026-11-24 · Chat 4** · *Origin:* adopted with changes (carrying forward Chat 1's Strength-comparison Shove without size categories; this chat recommended the simpler "Strength is no higher than yours" wording and Barbarian 1 / Monk 2 placement).
  - *Designer said:* "I'd rather just add them in 0.11.6 while we're already thinking about them. They'll all be marked exploratory anyway." "Add Shove, Dive Through, Unshaken, and Many Hands." [msg]
  - *Designer decided:* add Shove at Barbarian Tier 1 and Monk Tier 2 alongside Forced Movement, using "Strength is no higher than yours" (no size categories), and after Chat 1's review added the notes on monsters exceeding human Strength and when Strength is revealed (PR #32) [msg; repo: commits `382a500`, `8af3d26`].
  - *Suggested status:* Mechanism (`Strength <= yours`, no size categories): Mechanism open. Placement (Barbarian 1, Monk 2): Exploratory.

### Tear Free (Barbarian Tier 2 ability)

- **2026-11-22 · Chat 1** · *Origin:* adopted with changes, and taken warily. Claude's round 3 version cost 1 HP per 3 stamina [notes].
  - *Designer said:* "Tear Free as the barbarian's Tier 2 unlock piece, and have it so each 1HP pays for STR opportunity attack tax (a bit wary of having HP paying abilities as full abilities …)" [msg, cut].
  - *Chat's reading* (unconfirmed): each HP pays stamina equal to your Strength; it can't take you below 1 HP; it does nothing at Strength 0.
  - *Suggested status:* Placement as a tier ability rather than a full ability: Locked, by the designer's stated reason. Mechanism: Mechanism open. Numbers (Strength per HP): Numbers placeholder.

- **2026-11-24 · Chat 4** · *Origin:* wording revised in this chat (this chat proposed changing "equal to your Strength" to "up to your Strength" so 1 HP covers a 1-stamina remainder at STR 2+).
  - *Designer said:* "Go ahead and change that wording." [msg]
  - *Designer decided:* each HP pays for **up to** your Strength in stamina (PR #32) [msg; repo: commit `382a500`].
  - *Suggested status:* Mechanism ("up to your Strength" remainder rule): Locked.

### Cornered (Barbarian Tier 3 ability)

- **2026-11-22 · Chat 1** · *Origin:* adopted with changes, from Claude's round 3.
  - *Designer said:* "Cornered as Tier 2 barbarian (…)" [msg, cut].
  - *Paraphrase:* the free step needs a paid step and still escalates [notes: round 5 §1].
  - Later moved to the Barbarian's Tier 3 ability, in another chat [repo].
  - *Suggested status:* Mechanism (needs a paid step, still escalates): Locked.

- **2026-11-24 · Chat 4** · *Origin:* placement revised by the designer (after this chat noted Cornered was narrow as a standalone Tier 2 feature).
  - *Designer said:* "If it's weak or narrow, what about having this be the barbarian tier 3 unlock mini ability?" [msg]
  - *Designer decided:* move Cornered from a Barbarian Tier 2 feature to the Barbarian's Tier 3 ability (PR #32) [msg; repo: commit `382a500`].
  - *Chat's reading:* fits the designer's pattern of placing narrow, thematic pieces in tier unlock slots rather than standalone AP purchases.
  - *Suggested status:* Placement (Barbarian Tier 3 ability): Mechanism open.

### Drive Through (Barbarian Tier 3)

- **2026-11-22 · Chat 1** · Claude proposed it in round 5 [notes]. It was added in another chat.
- **2026-11-24 · Chat 1** · Claude's review flagged reach weapons. "If the square it left is next to you" was adopted (PR #32) [repo]. No designer statement beyond that.

- **2026-11-24 · Chat 4** · *Origin:* adopted as proposed (from Chat 1's handoff §3.4; this chat reviewed it favorably as a Tier 3 upgrade to Shove).
  - *Designer said:* "Add Shove, Dive Through, Unshaken, and Many Hands." Then (confirming name): "Yeah use Drive Through, that was a typo on my part." [msg]
  - *Designer decided:* add Drive Through at Barbarian Tier 3 (prerequisite Shove) as an exploratory placeholder, and after Chat 1's review add "if the square it left is next to you" for reach weapons (PR #32) [msg; repo: commits `382a500`, `8af3d26`].
  - *Suggested status:* Idea: Exploratory. Mechanism ("if the square it left is next to you"): Mechanism open. Placement: Exploratory.

### Relentless Fury (Barbarian Tier 3)

- **2026-11-24 · Chat 1** · Written in another chat. This chat sized it at +20.3 with a longsword and +9.0 with a greatsword [notes: review §8.4]. No designer statement in this chat.

- **2026-11-24 · Chat 4** · *Origin:* designer's idea (the designer asked about refunding the largest stamina step on Press the Wound and suggested making it an upgrade ability if too strong for the core; this chat checked the Level-1 math, agreed it belonged as an upgrade, named it, and placed it at Barbarian Tier 3).
  - *Designer said:* "Do you think it'd be too strong to refund the largest stamina step? This would scale better and still reward larger weapons since that last step represents a larger portion of the total stamina spent on the attack. If this is too strong, then maybe it belongs in an ability to upgrade the core feature. This was actually very similar to my initial barbarian core idea, except instead of only triggering on HP damage it just had a strain cost." [msg]
  - *Designer said:* "Sounds good, and go ahead and make a new ability for the upgrade in 0.12.0." [msg]
  - *Designer decided:* add Relentless Fury at Barbarian Tier 3 in 0.12.0—Press the Wound recovers the stamina cost of the attack's most expensive step (including escalation) instead of the weapon's base cost (PR #34) [msg; repo: commit `c308db2`].
  - *Chat's reading:* this chat's Level-1 arithmetic argued that putting largest-step refund on the Tier-0 core eroded the heavy-weapon lean (a 5-step shortsword and 3-step greatsword both refunded +5) and refunded more than a full turn's recovery at Level 1; moving it to a Tier-3 upgrade kept Tier-0's heavy lean while giving late-game scaling.
  - *Suggested status:* Idea (upgrading Press the Wound to refund the attack's largest step): Mechanism open. Placement (Barbarian Tier 3): Exploratory.

## Shelved, replaced or not picked

### Covering Hold (shelved 0.12.3; replaced by Interpose)

- **2026-11-22 · Chat 1** · *Origin:* adopted with changes, from Claude's round 1 [notes].
  - *Designer said:* "Covering Hold as Tier 1 fighter (clarify that it needs an equipped shield, set it to adjacent allies for now, and if needed clarify that the enemy needs to be within your melee range)" [msg].
  - Shelved in 0.12.3, in another chat [repo].

- **2026-12-01 · Chat 8** · *Origin:* shelved / replaced (replaced by `Interpose` after this chat's artificial playtest study showed it rarely triggered under 0.12's Reach-1 shield rules).
  - Supersedes Chat 1 (2026-11-22) on keeping Covering Hold at Fighter Tier 1.
  - Tested, and it bore on the decision: in 300-trial `v0.12.2` runs, Covering Hold triggered `0.00–0.26`/fight because attackers stood adjacent to the ally at distance 2 from a Reach-1 shield user, and re-allowing Reach-2 shields broke chokepoints (`+23.3` to `+29.7` pp) [notes: `ability_design_report.md`].
  - *Designer said* (answering whether Interpose should sit alongside or replace Covering Hold): "2. Replace, and both melee and ranged" [msg]
  - *Designer decided:* remove Covering Hold from `Candidate Abilities`, move it to `Earlier Candidate Abilities`, and record it as shelved in `Not in This Version` in Packet 0.12.3 (commit `46fcd20`, PR #38, now on `main`) [msg; repo].

### Quick Reflexes (shelved 0.11.6)

- **2026-11-22 · Chat 1** · *Origin:* designer's idea.
  - *Designer said:* "New ability Quick Reflexes Tier 3 fighter and Tier 2 rogue …" [msg, cut]. It takes 2 off a hold to give 1 back now [notes].
  - Claude flagged that it softens the gamble of a big hold, and that its placement is off the tree coins [notes: handoff Q15–Q16].
  - *Designer said:* "Note that as worth considering a change for, but I agree that these aren't hard boundaries." [msg]
  - Shelved in 0.11.6, in another chat [repo].

- **2026-11-24 · Chat 4** · *Origin:* shelved (after this chat argued that post-roll hold liquidation softened the main counterplay against big holds and clashed with Hold the Line).
  - *Designer said:* "Do you think softening that tension is actually going to be bad? Should this idea just be cut/shelved?" [msg]
  - *Designer said* (after this chat recommended shelving it): "Go ahead and shelve Quick Reflexes." [msg]
  - *Designer decided:* remove Quick Reflexes from Candidate Abilities and move it to shelved ideas in 0.11.6 (PR #32) [msg; repo: commit `382a500`].

### Dual Wielding and Paired Blades (shelved 0.12.1)

- **2026-11-21 · Chat 1** · Paired Blades was Claude's round 3 candidate, in which each hand keeps its own escalation [notes].
- **2026-11-24 · Chat 1** · Another chat split it into Dual Wielding (Rogue Tier 1) and Paired Blades (Rogue Tier 3) [repo]. Claude's review found Tier 1 much weaker than the version tested [notes].
  - *Designer said:* "Keep Option A for now. I considered moving Paired Blades down to tier 2, but then the dual wielding tradeoff is just a tiny speed bump before you no longer need to make that decision." [msg]
  - *Designer said* (how escalation works with two hands): "your attack's contribution to your escalation is always equal to the most attacks done by a hand (with the exception of attacks themselves, which have attack escalation contribution split by hand)" [msg].
  - Shelved in 0.12.1, in another chat; that chat's ledger entry H-12 records the reason [repo].

- **2026-11-24 · Chat 4** · *Origin:* adopted with changes (building on Chat 1's Paired Blades; the designer split it into Dual Wielding at Rogue Tier 1 with an off-hand Melee Defense trade-off and Paired Blades at Rogue Tier 3 removing that trade-off, specified separate attacks and the exact two-hand escalation rule, kept the Tier 1 / Tier 3 split after Chat 1's review, and aligned the defense-loss window with escalation to close an Opportunist dash-phase bypass).
  - *Designer said:* "Add Paired Blades, but rename it to dual wielding and (if it doesn't already work this way) say that attacking with the offhand negates its melee defense bonus. Add a new ability called Paired Blades as a tier 3 rogue ability that keeps the melee defense bonus even if you use the offhand." [msg]
  - *Designer said* (confirming whether both hands make separate attacks): "Yes, separate attacks - clarify that if it's not already clear." [msg]
  - *Designer said* (after pasting Chat 1's review): "Keep Option A for now. I considered moving Paired Blades down to tier 2, but then the dual wielding tradeoff is just a tiny speed bump before you no longer need to make that decision. Also, as far as wording goes, is it clear that if you make a 'main hand' attack for 2 steps and then an 'off hand' attack for 3 steps, that your action escalation would be 3? Then if you make another 2 step attack with your 'main' hand, it would be 4 in total. As in, your attack's contribution to your escalation is always equal to the most attacks done by a hand (with the exception of attacks themselves, which have attack escalation contribution split by hand)." [msg]
  - *Designer said* (confirming aligning the defense-loss window with the escalation counters so Opportunist couldn't bypass it): "Do it." [msg]
  - *Designer decided:* add Dual Wielding (Rogue 1) and Paired Blades (Rogue 3) in 0.11.6 with separate attacks, per-hand attack counters (other actions use the higher counter and raise both), and losing the second weapon's +1 Melee Defense when attacking with both hands in the escalation window until Paired Blades removes that loss (PR #32) [msg; repo: commits `382a500`, `8af3d26`, `d8f48c2`]. *(Later shelved in 0.12.1 in another chat [repo].)*
  - *Chat's reading:* the designer wanted the offense-vs.-defense trade-off of dual wielding to persist across tiers rather than being erased immediately at Tier 2.

- **2026-11-26 · Chat 5** · *Origin:* shelved (this is the 0.12.1 chat referenced by Chat 1 and Chat 4).
  - *Designer said:* "What about a finesse requirement for dual wielding AC (or similar mechanics)?" Later: "What even are the offhand rules currently in the system (besides the dual wielding ability)? Do you think the concept is adding much to the game right now?" [msg]
  - This chat reported that outside Dual Wielding and Paired Blades, off-hand rules were only a passive +1 Melee Defense with no general off-hand attacking rules, creating five exploits/distortions after 0.10.0 lowered shields to +1/+1 (Monk Poised Guard loophole, caster quick-draw loophole, 2H/archer quick-draw loophole, Longsword + Shortsword FIN 0 OA stat-stick, and single-blade penalty) [notes: this chat's reply].
  - *Designer said:* "Can you shelve dual wielding (and shelve the ability) in 0.12.1?" Then: "If you haven't already, add all the exploits to the dual wielding shelved entry, but say that dual wielding actually has a reasonable chance of being re-added in some form (even if it's maybe in a different form)." [msg]
  - *Designer decided:* move Dual Wielding (Rogue Tier 1) and Paired Blades (Rogue Tier 3) from `Candidate Abilities` to `Earlier Candidate Abilities` alongside shelving the universal second-weapon +1 Melee Defense in `Not in This Version`, documenting all five exploits/distortions and noting that dual wielding has a reasonable chance of returning in some form (PR #36, commit `5bc9a3e`, Ledger H-12, now on `main`) [msg; repo].
  - *Chat's reading:* shelving both abilities followed from shelving the universal second-weapon +1 Melee Defense rather than rejecting dual wielding as a concept; the designer explicitly kept the door open for a future (possibly quite different) dual-wielding design.
  - *Suggested status:* Shelved (open to returning in a different form).

### First Move (Rogue core; replaced by Opportunist)

See Opportunist above.

### Reckless (Barbarian core proposal; replaced by Press the Wound)

See Press the Wound above.

### Monk Throw, Brace, Watchful, Sticky Hands, Hamstring, Second Beat (shelved 0.11.6)

- **2026-11-22 · Chat 1** · Claude's proposals from rounds 4–5 and the handoff [notes].
  - *Designer said:* "Are there any that you'd at least like to see put in shelved ideas?" [msg]
  - Shelved in 0.11.6, in another chat [repo].

- **2026-11-24 · Chat 4** · *Origin:* shelved (this chat reviewed the handoff's §3.4 proposals and recommended holding or skipping these six; the designer shelved them together).
  - *Designer said:* "Shelve the other ideas." [msg]
  - *Designer decided:* shelve all six in `Not in This Version` in 0.11.6 rather than adding them to Candidate Abilities (PR #32) [msg; repo: commit `382a500`].

### Overwatch, Sustain, Blind Side (in Not in This Version)

- **2026-11-22 · Chat 1** · Claude proposed shelving them as mechanisms that could return [notes: handoff §3.5]. They were added in another chat [repo].

- **2026-11-24 · Chat 4** · *Origin:* shelved (added to `Not in This Version` in 0.11.6 alongside the other handoff §3.5 ideas under "Shelve the other ideas." [msg; repo: commit `382a500`]). No individual designer statement on these three in this chat.

### Not picked from rounds 1–5

- **2026-11-20 to 2026-11-22 · Chat 1** · *Origin:* proposed, not picked: Ward, Counter, Bulwark, Slip Past, Overreach, Blood Up, Blood in the Water, Call the Play, Poker Face, Thousand Hands, Charge (pursuit), Poised. The designer didn't say why [notes: round 5 §1].
  - **Blade and Bow** came from the designer's own idea. *Paraphrase:* "an ability to shoot a bow (maybe more broadly do two-handed things) while one required hand holds a light weapon", unsure it's worth a full ability [memory, 2026-11-21].
  - Now listed in Earlier Candidate Abilities [repo].

- **2026-11-20 · Chat 2** · Blade and Bow. *Origin:* designer's idea.
  - *Designer said:* "I was thinking about an ability that let you draw a bow (or maybe do other things) with one hand still holding a light weapon. This seems like a pretty weak ability on its own, but it could be combined with other weaker abilities or used as one of the mini-abilities in the tier unlock abilities." [msg]
  - *Chat's reading:* Claude noted that it bends Drawing Weapons, and the 0.11.4 rule that drawing a weapon to block a shot's opportunity attacks gives up the shot, so a change to either would need it revisited. The name "Blade and Bow" was given in another chat.
  - *Suggested status:* Idea: Exploratory (the designer doubted it stands alone). Placement (part of a tier ability, or combined with other pieces): Exploratory.

### Rejected by Claude's analysis (no designer statement)

- **2026-11-21 to 2026-11-22 · Chat 1** · Claude's notes recorded these as rejected, with their numbers. The designer didn't comment [notes: handoff §3.5].
  - Centered and Guard reserve: burst defense paid with held stamina.
  - Overswing: your dearest step comes back as held stamina.
  - An always-on escalation waiver.
  - Blood Up without "once per fight".
  - Unbroken.
  - Wounds not lowering maximum stamina.

### Earlier candidates: Heavy Swing, Feint, Riposte (the earlier one), Tactical Withdrawal, Press the Advantage, Momentum, Fluid Footwork, Step Through (moved out in 0.11.2)

- **2026-11-17 to 2026-11-18 · Chat 2** · *Origin:* the candidates the designer kept from the earlier transcript: "Some of the abilities I liked from before, with minor alterations" [repo: ledger CP-9].
  - *Designer decided:* replaced by Great Weapon Training in packet 0.11.2, and moved unchanged to Earlier Candidate Abilities [repo].
  - *Designer said:* "None of the existing abilities there actually reflected what I expect abilities to look like" [repo: design notes and ledger CP-9, copied there from the designer's message in this chat]. The generic-actives line in Across abilities (2026-11-18) gives the reason.

### Proposed, not picked in 0.12.0 core redesign (Chat 4)

- **2026-11-23 to 2026-11-24 · Chat 4** · *Origin:* proposed, not picked (`[notes: v0.12.0_plan_and_playtest_checklist.md]` and this chat's replies of 2026-11-24):
  - **Fighter — Guarded Stance** (0-stamina first grazing block against a held enemy): *Designer said:* "In a certain sense I liked the more generic fighter ability, but I can see how it makes multiclassing an issue once we remove strain. Are there other more 'generic' options for a core fighter ability that don't have this issue?" [msg]
  - **Fighter — Follow-Through** (once per turn, add one more melee step after rolling damage, paying normal escalated cost): not picked; designer chose Second Wind instead.
  - **Barbarian — Exhaustion Reckless** (starting at half max stamina or less, melee steps can go down to `−⌊recovery/2⌋`), **Momentum** (after taking an enemy's attack, first melee step costs 1 less), and **Relentless Charge** (first dash doesn't escalate melee attacks and enemy holds count as 2 smaller): designer asked "Any other ideas for the barbarian one?" [msg] after the first two, and chose Press the Wound over Exhaustion Reckless and Relentless Charge.
  - **Rogue — Exploit Opening** (first melee or aim step against an enemy in an ally's reach or with less ready stamina doesn't escalate) and an unnamed non-escalating dash core: not picked; designer chose Opportunist ("Nice, this seems closer to what I imagined." [msg]).

### Interdict (proposed Fighter Tier 3 above Intercept; deferred in Chat 8)

- **2026-12-01 · Chat 8** · *Origin:* designer's idea; proposed, not picked ("for now").
  - *Designer said:* "Thoughts on an Interdict ability on top of Intercept that allows you to opportunity attack the attacker?" [msg]
  - After this chat analyzed it as a post-attack counter-OA triggered on Interpose/Intercept, *Designer said:* "Oh I didn't necessarily mean it lets you make an OA just off of the attack, though I guess maybe there'd be another ability that lets you OA when someone attacks an ally then maybe that would work with it. I'm guessing it's weak if it just removes the OA restriction w/o giving you an OA consistently." Then: "Ignore Interdict for now." [msg]
  - *Chat's reading:* the designer originally thought of lifting Intercept's "no OAs this turn" restriction rather than granting an attack-triggered OA on its own, suspected that removing the restriction alone was too weak without a separate ally-attack OA trigger, and set it aside.
  - *Suggested status:* Exploratory (deferred "for now").

### Recovery-breather class abilities (floated, not added in Chat 8)

- **2026-12-03 · Chat 8** · *Origin:* designer's idea; floated alongside the shelved quiet-turn stamina breather exploration.
  - *Designer said:* "Rename fighter core to Action Surge and maybe add an ability that increases extra recovery or loosens recovery timing (unsure if core or not) with the name Second Wind. Maybe a rogue ability could do one of those in a different way than the fighter to enable nimble escapes in ways that don't interfere with recovery too?" [msg]
  - *Designer said* (later on the breather floor): "Maybe disallow dashes but make a rogue ability that allows that recovery even if you took dash actions? Maybe monk too, not sure." [msg]
  - *Designer decided:* shelve the quiet-turn breather in `Not in This Version` as a candidate direction to explore (noting the Rogue/Monk dash-breather pairing), and keep `Second Wind` as Fighter's core name for now (Packet 0.13.0, commit `808a011`, PR #40, now on `main`) [msg; repo].
  - *Chat's reading:* contingent on whether a quiet-turn breather rule is ever added; after further playtesting the same day, the designer noted: "I keep going back and forth on whether this is worth any new rule/tracking or even a good idea to change at all." [msg]

### Proposed, not picked in Chat 8 (mental-stat examples, Round-6 prototypes, and tier-unlock mini-abilities)

- **2026-11-29 to 2026-12-02 · Chat 8** · *Origin:* proposed, not picked (brainstormed or prototyped by this chat; no designer pick or rejection on individual items unless noted):
  - *Nine mental-stat martial concepts (2026-11-29):* **Feint ("Pull the Guard")**, **Wolfpack ("Call the Opening")**, **Matador's Step ("Lure")**, **Dictate Tempo ("Check")**, **Surgical Precision ("Anatomist")**, **On My Signal ("Tactical Shift")**, **Refuse to Fall ("Last Stand")**, **Iron Presence ("Look at Me")**, and **Bastion ("Against All Odds")** [notes: this chat's reply, 2026-11-29].
  - *Twelve 4-shape mental-stat examples & Round-6 prototypes (2026-11-29 to 2026-12-01):* **Steadfast**, **Press the Flank**, **Read the Field**, **Iron Will**, **Find the Chink**, **Call the Play**, **Avenging Hold**, **Slip Inside**, **Calculated Commitment**, **Off-Balance**, **Rattle**, **Intercepting Step**, plus Round-6 prototypes **Punish Overreach**, **Breach Swap**, **Feint Opening**, **Tactical Sight**, **Second Breath**, and **Daunt** [notes: this chat's reply of 2026-11-29; `ability_design_report.md`]. Of the Round-6 prototypes, the designer picked up and reworked **Interpose** (above) and did not comment on or adopt the others.
  - *Unpicked tier-unlock mini-abilities (2026-12-01 to 2026-12-02):* **Opening Gambit** (Rogue T3: `+1` opening-dash-phase Opportunist cap), **Empty Hand** (Monk T2 unarmed MD/attacks—superseded by universal unarmed + `Martial Artist`/`Brawler`), **Roll With It** (Monk T2/3: choose Forced Movement square), **Body Control** (Monk T3: System Shock bonus), **Calm Center** (Monk: set holds after recovery on a 0-action turn), and **Nimble Footwork** (Monk: move diagonally past a single wall/pillar corner) [notes: this chat's replies of 2026-12-01 and 2026-12-02]. (This chat's **Turn the Shot** mechanism was picked up as **Deflect Missiles** above.)

---

## Chat log

| # | Chat | Conversation dates | Abilities with entries | Sources | Entries added |
|---|---|---|---|---|---|
| 1 | The ability-rounds and 0.11.5–0.12.0 cores chat (session `01TWpLZ1ZCRni5H9QyuR8MwE`) | 2026-11-20 to 2026-12-03 | All entries marked Chat 1 | [msg] verbatim from 2026-11-22 on, with some 2026-11-22 passages cut (marked …). The 2026-11-22 quotes come from this chat's own summary of the conversation: they read as verbatim but couldn't be checked against the original messages; [notes] for 2026-11-20 and 2026-11-21, which were compressed out of the conversation; [repo]; [memory] | 2026-12-03 |
| 2 | The holds and packets 0.11.1–0.11.4 chat (session `01TWpLYwGJohpC7jZQqSzbVJ`) | 2026-11-17 to 2026-11-21 | Across abilities (only what Chat 1 hadn't recorded); Great Weapon Training; Riposte; the earlier candidates; Blade and Bow | [msg] verbatim for 2026-11-20 and 2026-11-21. The 2026-11-17 and 2026-11-18 parts were compressed: their quotes come from the repo text written in this chat from the designer's messages ([repo]), or from this chat's summary, marked unchecked. The seven strain-free designs of 2026-11-18 were lost to compression | 2026-12-03 |
| 3 | The 0.12.4–0.13.1 branch review chat (session `01TWpLYyTr9PQ2Go2gomLJCu`) | 2026-12-03 | Across abilities (unarmed opportunity attacks; tier abilities reviewed); Opportunist; Poised Guard; Duck and Roll; Martial Artist; Deflect Missiles; Brawler | [msg] verbatim (the designer's messages and Claude's replies were all still available; only some tool output was cleared); [notes] `claude/Branch_Review_v0.12.4_v0.13.0_UX_Web_2026-12-03.md` and this chat's review replies; [repo] | 2026-12-03 |
| 4 | The 0.11.5–0.12.0 redesign and stacked PRs chat (Antigravity / Gemini, conversation `cb2c256a-0211-4789-8d8e-f8ef044b233e`) | 2026-11-23 to 2026-11-24 (plus 2026-12-03 follow-up) | Across abilities (placeholders, multiclassing without strain, adding exploratory 0.11.6 candidates); Second Wind; Opportunist; Press the Wound; Poised Guard; Sweep; Hard to Shake; Hold the Line; Unshaken; Riposte; Tumble; Patient Opportunist; Many Hands; Shove; Tear Free; Cornered; Drive Through; Relentless Fury; Quick Reflexes; Dual Wielding and Paired Blades; shelved 0.11.6 candidates and mechanisms; unpicked 0.12.0 core proposals | [msg] verbatim (the live context had been compacted on 2026-12-03, so every quote and reply was verified directly against this conversation's full uncompressed `transcript_full.jsonl`); [notes] `v0.12.0_plan_and_playtest_checklist.md` and this chat's replies; [repo] commits on `rules/v0.11.6` (`382a500`, `8af3d26`, `d8f48c2`, PR #32) and `rules/v0.12.0` (`c308db2`, `bc781bb`, `8a81431`, PR #34) | 2026-12-03 |
| 5 | The 0.12.1 proficiencies, dual wielding, shields, drawing, and armor chat (Antigravity / Gemini, conversation `1657a72f-421e-400a-a369-f8f3e6b67b6c`) | 2026-11-25 to 2026-11-27 | Across abilities (weapon proficiencies removed from class trees; spellcasting action/armor-surcharge exploration); Second Wind; Dual Wielding and Paired Blades | [msg] verbatim (the live context had been compacted on 2026-11-27, so every quote and reply was verified directly against this conversation's full uncompressed `transcript_full.jsonl`); [notes] this chat's replies; [repo] commits on `rules/v0.12.1` (`5bc9a3e`, `80a7f0a`, PR #36, merged into `main` as `16835e8`) | 2026-12-03 |
| 6 | The pre-playtest system review, core arithmetic exploration, and 0.12.2 chat (Antigravity / Gemini, conversation `01465f23-48a1-4703-a5be-45007ad173a5`) | 2026-11-24 to 2026-11-28 | Across abilities (unshielded duelist-centric abilities and 1H-spell restriction; unarmored play needing a specific reason; scope note on 0.12.0 cores reviewed/tested without designer decisions here) | [msg] verbatim (the live context had been compacted on 2026-11-28, so every quote and reply was verified directly against this conversation's full uncompressed `transcript_full.jsonl`); [notes] `pre_playtest_system_review.md`, `core_arithmetic_exploration.md`, `sim/reports/exp_md_shift.md` (on `exp/md-shift`), and this chat's replies; [repo] commits on `rules/v0.12.2` (`6381739`, `6545d5d`) | 2026-12-03 |
| 7 | The playable web arena, 0.13.1 dash-phase UX rules, and tactical AI chat (Antigravity / Gemini, conversation `3c17b645-fb68-42ab-81e5-b7a831f74ca7`) | 2026-12-02 to 2026-12-03 | Across abilities (scope note); Second Wind; Opportunist | [msg] verbatim (the live context had been compacted on 2026-12-03, so every quote and reply was verified directly against this conversation's full uncompressed `transcript_full.jsonl`); [notes] this chat's replies; [repo] commits on `rules/ux-playtest-clarifications` (`fe1ad47`, `4cbd5bb`), merged into `main` in Packet 0.13.1 (`476d567`, PR #41, `45efc73`) | 2026-12-03 |
| 8 | The 0.12.1–0.12.2 review, mental-stat & artificial ability playtesting, 0.12.3–0.13.1 rules, and breather exploration chat (Antigravity / Gemini, conversation `9b6eb4a7-2da3-493c-a613-3d583c35f083`) | 2026-11-28 to 2026-12-03 | Across abilities (mental-stat scaling / double tax / stat comparisons; tree depth & tier-unlock mini-abilities; ability visibility; odd-INT core discount shelved; unarmed support & Monk mental stats; scope note); Second Wind; Opportunist; Poised Guard; Interpose; Battle-Ready; Intercept; Stand Your Ground; Riposte; Tumble; Quick Hands; Duck and Roll; Martial Artist; Ready Poise; Deflect Missiles; Release the Breath; Brawler; Covering Hold; Interdict; recovery-breather class abilities; unpicked mental-stat, Round-6, and tier-unlock proposals | [msg] verbatim (the live context had been compacted during this conversation, so every quote and reply was verified directly against this conversation's full uncompressed `transcript_full.jsonl`); [notes] `ability_design_report.md`, `ability_playtest_log.md`, and this chat's replies; [repo] commits on `rules/v0.12.3` (`46fcd20`, PR #38), `rules/v0.12.4` (`89db656`, `a66ea0c`, PR #39), `rules/v0.13.0` (`808a011`, PR #40), `rules/ux-playtest-clarifications` (`4cbd5bb`), and `rules/v0.13.1` (`476d567`, PR #41, all merged into `main`) | 2026-12-03 |
