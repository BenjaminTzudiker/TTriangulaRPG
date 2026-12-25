# Using the engine from a design chat

For design chats about this game: in the claude.ai project "Tactical fantasy TTRPG", or with any other assistant that can clone the repo and run Python. Whoever changes the engine's commands or install steps keeps this file current (see `AGENTS.md`).

**Status:** milestones M0–M5 are done (tags `m0`–`m5`): the turn engine, maps and movement, opportunity attacks, holds, forced movement, ranged attacks, cover and diving, drawing weapons and step-4 reaction draws, equipment variant tables, NPC profiles, fleeing and surrendering, the full phase suite, the 0.12.0 strain-free class cores (plus legacy strain cores for earlier presets), playing a side yourself, and the load report. M5's gate still needs one session played by a person. Packet versions 0.9.1 through 0.13.1 are presets (`v0.9.1` … `v0.13.1`), with **`v0.13.1`** as the baseline (below).

## Purpose: evidence, not the answer

The engine exists to support design decisions. Its fights are a simplified model of the game, played by scripted agents; it cannot tell you whether the game is fun, whether a decision feels meaningful, or how players will actually behave. A design chat's main work is reasoning about the rules: brainstorming, playing scenarios out by hand, and arguing from the pillars. The engine is a secondary check on that reasoning.

- **Default to reasoning.** For questions about feel, decisions, incentives or pacing, play two or three rounds of a specific fight by hand: real positions, the choices each side faces, what each player would be thinking. That captures what the engine leaves out, and it is the default evidence for those questions.
- **Run the engine only to test a specific claim** your advice depends on. Before running, write down the claim, why the engine can test it, what you expect to see, and what each plausible result would mean for the design. If you can't fill that in, don't run it.
- **Check every result against the limitations below** before using it. Ask: "Could this result change if the missing thing were present?" If plausibly yes, the engine can't settle the question; say so, and reason it out instead.
- **A number never stands alone.** A simulated result appears in a reply only as support for a design point, with its design implication and the limitation most likely to undercut it.

## What the engine doesn't capture

These are the simplifications most likely to matter to design advice. Name the relevant ones whenever you draw a conclusion from a run.

**Players and agents**
- **Agents are heuristics, not players.** Scripted agents follow one fixed commitment policy (`alpha`, `fixed:k`, `reserve:N`, `chipkill`, `lookahead`). Tactical agents score squares and retreat by fixed thresholds. Neither reads the opponent, adapts across a fight, bluffs, baits, or plans several turns ahead.
- **Blocking is a fixed exchange rate.** The block solver minimizes stamina + w × injury with a constant `w` (3 by default). Real players value an HP point very differently depending on the situation (the next fight, a downed ally, how close they are to dying).
- **"No dominant strategy" can't be established here.** The search auditor (M6) isn't built, so a strategy the agents don't try can still dominate. Absence of an exploit in engine results is weak evidence.
- **Teamwork is minimal.** Agents focus fire by target policy, but there is no coordinated plan: no flanking setups, protecting a weak ally, body-blocking a gap, or trading position for tempo. Deniers in objective scenarios attack rather than block routes.
- **Scripted agents barely use movement.** They approach with free movement and never move off-turn or buy squares. Results from scripted agents say little about positioning, diving, retreat or opportunity attacks.
- **Agent behavior can produce a result by itself.** A result that holds for only one agent family, or that a smarter choice would plausibly overturn, is about the agents, not the rules.

**The game around the fight**
- **Each fight is the whole world.** Fights start at full HP and stamina (and strain 0 on pre-0.12 presets). There's no adventuring day: nightly recovery isn't modeled (CAMPAIGN_PLAN.md is a proposal, not built), and wounds don't carry into the next fight. Because `max_stamina = 4 + current HP + round(Level / 5)`, carrying even a few HP of injury across fights sharply compresses a character's stamina pool—so single-fight runs **systematically understate** defensive and tempo abilities (such as `Second Wind`, shield protection, or wound mitigation) and overstate glass-cannon bursts that barely survive Fight 1.
- **No GM.** There's no telegraphing, morale beyond NPC profile thresholds, reinforcements, terrain the GM invents, or narrative stakes. Fleeing and surrender are engine conventions, not packet rules.
- **Scenarios are chosen, not representative.** Maps, rosters and builds come from a small library (mostly level 1, a few at 30 and 99). A result describes that scenario, not encounters in general.

**Rules coverage**
- **Packet 0.14.0 core rules, all 6 class trees (Tiers 1–6), and Magic are implemented and are the baseline (`v0.14.0`, digest `d0daeba36c58`).** Everything through `0.13.5` (unified escalation, dashes/bundling, holds, OA caps and attacker hold-spend choice, direct-HP dying, declaration-measured range penalties and 1-dash dive cap, thrown daggers/javelins, rapier, start-of-turn Second Wind, Quick Throw, `2 + CUN` Opportunist with built-in free dash-distance melee slip, Prone/dive-prone shelved, on-turn-only `Steady Aim`, and all 46 martial abilities) plus `0.14.0`'s Wizard T1–T2 magic refactor (4 schools × [2 T1 + 1 T2 + 1 T1 Keystone] = 12 active combat spells under `resources.spell_catalog = "v0_14_0"`, with all 29 combat spell implementations including Cleric & T3–T6 retained under `"all"`, plus 9 active Wizard utility spells of 14 total), multi-sustain `+2` escalation (`resources.multi_sustain_step = 2`, `+0/+2/+6/+12`), AoE natural-max damage crits (`crit.aoe_damage_widens = false`), `Flicker`/`Misty Step` teleport & `Stone Pillar` (`12 HP`, `Armor 2`, crit-immune), `Mage Ward` Self-only in `v0.14.0`, reworked `Evocation`/`Conjuration`/`Abjuration` (odd-`INT` non-escalating Abjuration actions)/`Enchantment` (*Phantasmal Echo*) Specialists, progressive `Bind Person` (`Range 4 + odd WIL`), Mental Defense (`3 + even WIL`), Mental Crits (`crit.mental_can_crit = true`, widened on odd `CUN`, removed from `FIN`), & classless Mental Armor (`Iron/Clear/Guarded Mind`), `War Caster`/`Armored Casting`/`Frontline Casting`, 6-tier class trees (`Martial Artist` & `Brawler` shifted to Tier 2 unlocks; `Last Stand` Fighter T4 unlock & `Unbroken` Barbarian T4 unlock shifting `Cornered` to T5, stacking to lower incapacitation threshold by `WIL`, with unfloored negative-HP Max Stamina), AP on digits `1/4/7` & EP on digits `0/2/6/9`, Keystones + odd-`INT` non-core Keystone exemptions + `0/30/60/90` even-`INT` AP, `1/2/4/8` SP attribute curve, odd-`WIL` hold resilience, reworked `Unshaken`, and `se suite magic` are in `v0.14.0`. The three earlier pre-0.11.2 abilities (`heavy_swing`, legacy `riposte`, `tactical_withdrawal`) remain for earlier-version parity.
- **Engine conventions on 0.11.x–0.14.0:** shooters cancel a point-blank shot when incapacitated, unable to afford it, or after drawing a weapon in step 4 of a point-blank OA (never by choice); `TacticalAgent` draws in step 4 reactions when higher defense saves more on the rolled attack than the draw cost + escalation; engine agents don't tend dying allies mid-fight, stand up on their turn when free without proactively dropping prone, and don't yet plan multi-action dash+Opportunist bundles; tactical agents use a simple hold heuristic (`holds = "auto"`, opt-out with `holds = "none"`) while scripted agents stay hold-free except for a 0.12.0+ Monk with `abilities = "use"`; casters use `agents/spell_ai.py` and `best_mental_block`.
- **Out of scope:** Conjuration spells (cataloged `Conjuration Specialist` awaits spells), grappling and control effects beyond Incapacitated/Dying/Mental Defense spells, extended contests, out-of-combat skill check resolution (only SP budgets/bonuses are validated), and advancement beyond derived numbers.
- **Silent readings.** Where the packet is unclear, the engine picks a reading recorded in the Assumptions register (`sim/docs/ENGINE_PLAN.md`). A result can hinge on one; check the register before trusting a surprising number.

**Experience**
- **The engine measures outcomes, not experience.** Win rates, rounds and HP lost don't show whether choices feel meaningful, whether arithmetic feels like busywork, or whether fights feel tense or grindy. The load report (`se load`) counts decisions and options, not whether they're interesting—and raw prompt counts can be swamped by routine dash-phase passes or zero-decision triggers, so inspect non-trivial and acted rates alongside totals. The single human `se play` session is the only experience data, and it hasn't been played yet.

### Avoiding common experiment confounds

When running comparisons or prototyping abilities, check these traps before drawing a design conclusion:

- **Smoke-check trigger counts before calling an ability weak.** A flat `+0 pp` win rate can mean the AI never triggered or set up the ability rather than that the ability is weak. Check per-fight usage counts and `se trace` a few trials first.
- **Isolate one swap at matched legal EP/AP budgets and identical AI behavior.** Keep AI positioning/policy switches identical across control and treatment arms (enabling a new ability shouldn't silently grant better formation heuristics), and verify that raising a stat to test one ability doesn't quietly supercharge another ability on the same sheet or exceed EP/AP budgets.
- **Check map symmetry and spacing sensitivity.** Asymmetric spawns on a supposed mirror map can create large artificial swings, and a single starting gap can produce steep step-cliffs for movement bonuses. Test positional rules on symmetric spawns and across more than one starting distance.
- **Red-team stacking, not just single copies.** Test a new ability both as one copy and stacked across a team (or mirrored on both sides) to catch degenerate turtling or reaction loops.

## Packet versions

Each packet version is a preset. **`v0.14.0` (packet 0.14.0: Wizard T1–T2 Magic, 12 active combat spells + 9 utilities, multi-sustain `+2`, Sustain, Mental Defense, 6-tier trees, Keystones, SP curve, odd-WIL hold resilience, and reworked Unshaken) is the baseline**: the library's scenarios and the milestone suites name it, and it's what a scenario without a ruleset, a sweep without rulesets and `se table` use. Its equipment is the `v0_13_3` table (`v0_12_2` plus Thrown on dagger/javelin, rapier, and greataxe temporarily removed): a scenario that names no `equipment` gets its RuleSet's own (`v0_13_3` from `v0.13.3` on, `v0_12_2` for `v0.12.2`–`v0.13.2`, `v0_12_1` for `v0.12.1`, `v0_12` for `v0.11.1`–`v0.12.0`, `v0_10` for `v0.10.0`–`v0.10.1` and `exp-0.11.*`, `v0_9` for earlier presets or `minus_d6` range bands), and the engine refuses to mix 0.10.0's linear bands with v0.9's bows, or the reverse. Earlier presets (`v0.9` through `v0.13.5`, `exp-0.11.*`, `review-sim`, `review-candidate`) keep their exact rules and digests so earlier results reproduce. Name an earlier preset to reproduce an older result: `se table 5 --ruleset v0.9`, or `se compare scenario.toml --a v0.13.5 --b v0.14.0`. Every report in `sim/reports/` names the preset it ran under in its stamp.

| Preset | Rules (see `rules/CHANGELOG.md`) |
|---|---|
| `v0.9.1` | No opportunity-attack cap (`opportunity.cap_rule = "none"`); extra on-turn movement 1 square a purchase (`movement.extra_squares = "one"`); initiative 2d12 + Cunning (`turn_order.bonus = "cunning"`); maximum HP 6 + 2 per even Strength (`resources.hp_strength = "per_even"`); the dying roll adds Will (`dying.roll_attribute = "will"`); Intelligence's core-ability discount and bonus AP in build budgets (`resources.core_discount`, `resources.bonus_ap`) |
| `v0.9.2` | 0.9.1, with +1 per critical die only if damage gets past blocks and armor (`crit` kind `per_die_if_through`) and maximum HP 8 + 2 per even Strength (`resources.hp_base = 8`) |
| `v0.9.3` | 0.9.2's components and digest under the new name: 0.9.3's changes (healing below 0 HP, dying rolls after a fight ends) are all after a fight, which the engine doesn't play yet. The campaign layer's rest rules will extend it |
| `v0.10.0` | 0.9.3, with linear range bands: a band width per bow, −2 per further band measured after the target's reaction, no maximum range (`ranged.bands = "linear"`, `ranged.range_measured = "after_reaction"`); shots are actions (`ranged.shot_action`) with one free aim die (`ranged.free_aim_dice = 1`); aim steps 1d6 with no Finesse (`ranged.aim_finesse = false`); the aim limit (`ranged.aim_limit = "damage_roll"`); aim dice never critical (`crit.aim_dice_can_crit = false`); cover +1 / +2; +1 Ranged Defense for moving in reaction to a shot (`ranged.reaction_bonus = 1`) and per even Agility (`defenses.ranged_mode = "dodge_folded"`); point-blank OAs only from enemies in reach both when the shot is declared and when they happen (`opportunity.point_blank_eligible`). Use it with `equipment = "v0_10"`: shortbow, longbow, warbow and superheavy warbow with band widths, Strength requirements, Piercing and Precise, and the +1 / +1 shield |
| `v0.10.1` | 0.10.0, with one rule changed: a grazing block leaks 1 of the damage it stopped, so one with nothing left to stop leaks nothing, perfect blocks counted first (`blocks.graze_needs_stop = true`) |
| `v0.11.0` | 0.10.1, with one dash (action on the unified escalation, 1 + odd AGI squares), escalation reset at end of turn, dash phase before every turn (highest initiative first, restarting after each dash), and the 1-step fresh-priced OA placeholder |
| `v0.11.1` | 0.11.0, with holds (set before recovery on any enemy, returning at turn end, breaking on injury, wounds clamping tokens first), flat OA cap (`1 + odd FIN + held`), skipping OA avoidance when an enemy can't make 1 step (`opportunity.avoid_skip_unable = true`), and spear reach only in two hands (`equipment = "v0_12"`) |
| `v0.11.2` | 0.11.1, with no-cut wall corners (`grid.corners = "no_cut"`), initiative tiebreak by `AGI + CUN` then `d12` roll-off (`turn_order.tiebreak = "agility_cunning_d12"`), and Helping the Dying (`dying.help_enabled = true`) |
| `v0.11.3` | Same fight rules as 0.11.2 (shelves Dodge Defense) |
| `v0.11.4` | 0.11.3, with shooting in melee provoking at target declaration, before paying (`opportunity.point_blank_eligible = "at_declaration"`) |
| `v0.11.5`, `v0.11.6` | Same core fight rules as 0.11.4 (0-stamina hold ending and Forced Movement built in; exploratory candidate abilities deferred) |
| `v0.12.0` | 0.11.6, with Strain shelved (`resources.strain_enabled = false`) and the four in-fight martial class cores (`resources.cores_mode = "in_fight"`: `Second Wind`, `Opportunist`, `Press the Wound`, `Poised Guard`) |
| `v0.12.1` | 0.12.0, with weapon proficiencies shelved (`defenses.require_proficiency = false`), universal second-weapon `+1` Melee Defense shelved (`defenses.second_weapon_bonus = 0`), tiered shield Strength requirements (`+1 RD` at STR 1, `+1 MD` at STR 2, no attribute penalties; `equipment = "v0_12_1"`), on-turn base-5 shield equip / base-1 shield remove actions (freeing the hand immediately on removal), Strength-gated armor Agility defense (`defenses.armor_agility_mode = "str_gate"`), `+1` stamina per action per Strength short of armor's requirement (`defenses.armor_penalty_mode = "action_tax"`, no attribute penalties), `+1` stamina per dash in heavy armor (`defenses.heavy_dash_extra = 1`), paid post-action / off-turn drawing as actions (`ranged.draw_mode = "v0_12_1"`), and step-4 reaction draws (`ranged.draw_in_reactions = true`) |
| `v0.12.2` | 0.12.1, with Base Melee Defense raised from `1` to `2` (`defenses.melee_base_extra = 1`; Base Ranged Defense stays `1`), melee weapon flat damage bonuses equal to base cost (`+1` dagger/shortsword, `+2` longsword/spear, `+3` greatsword/greataxe; bows unchanged; `equipment = "v0_12_2"`), scaled armor dash costs (`defenses.medium_dash_extra = 1` / base `2` in medium armor, `defenses.heavy_dash_extra = 2` / base `3` in heavy armor; free movement unchanged), and Base HP `10 + 2` per even STR with Max Stamina `4 + current HP + round(Level / 5)` (`resources.hp_base = 10`, `resources.stamina_base = 4`) |
| `v0.12.3` | 0.12.2, with downed (incapacitated/dead) creatures not blocking squares (`grid.bodies = "open"`), public stamina (`information.stamina = "public"`), and odd Intelligence's core-ability multiclass discount shelved (`resources.core_discount = "none"`) |
| `v0.12.4` | 0.12.3, with Monk Poised Guard allowed in armor and with shields at `1 + armor tier + 2 for a shield` held stamina per block (`resources.poised_guard_mode = "armor_tax"`) and universal free-hand unarmed strikes (base `1`, `1 + STR`, reach `1`, no crit die, no melee-weapon MD; `defenses.unarmed_free_hand = true`) |
| `v0.13.0` | 0.12.4, with System Shock replaced by direct-HP dying (`dying` kind `direct_hp`: death at `−Max HP`, `2d12 + STR` dying roll losing 1 HP below `10 + (−HP)` and stabilizing at `17 + (−HP)`+, single-roll `2d12 + INT >= 12 + (−HP)` help), Conditions (`Incapacitated`, `Dying`, `Prone` via `movement.prone_enabled = true`), and 1-dash in-place dive-prone ranged reactions (`ranged.reaction_dive_prone = true`, `ranged.prone_dive_stack = false`) |
| `v0.13.1` | 0.13.0, with bundled uninterrupted dash-phase activations including Rogue's Opportunist (`off_turn.bundle_actions = true`), higher-initiative preemption reopening, and dash-phase priority commitment |
| `v0.13.2` | 0.13.1, with ranged penalties measured before the target's reaction (`ranged.range_measured = "declaration"`) and ranged dive reactions capped at 1 dash (`ranged.reaction_purchases = 1`) |
| `v0.13.3` | 0.13.2, with player choice of held vs ready stamina on opportunity attacks up to the base OA cap (`opportunity.hold_spend_order = "choice"`), thrown daggers/javelins & rapier (`equipment = "v0_13_3"`, greataxe temporarily removed), start-of-turn Second Wind (`resources.second_wind_turn_start = true`), simplified Unshaken, and Quick Throw |
| `v0.13.4` | 0.13.3, with `2 + CUN` Opportunist with built-in free dash-distance melee slip, paid before the slip (`resources.opportunist_base = 2`, `resources.opportunist_melee_slip = true`), shelving `Patient Opportunist`, and adding `Duelist` (using its extra Movement square closes the free-draw window), `Off-Balance`, `Slip Away` (CUN 2), `Clean Escape` (CUN 4), and `Trained Guard` (`resources.abilities_version = "v0_13_4"`) |
| `v0.13.5` | 0.13.4, shelving **Prone** and dive-prone ranged reactions (`movement.prone_enabled = false`, `ranged.reaction_dive_prone = false`), restricting `Steady Aim` to on-turn shots (`resources.steady_aim_turn_only = true`), and adding 14 class-tree abilities (`Heavy Impact`, `Lock Down`, `Shield Wall`, `Bind the Blade`, `Measured Tempo`, `Sand in the Eyes`, `Hit and Run`, `Pinpoint Aim`, `Merciless`, `Circle the Guard`, `Swift Step`, `Fluid Reserve`, `Disrupting Strike`, `Closing Charge`; `resources.abilities_version = "v0_13_5"`) |
| `v0.14.0` | 0.13.5, adding **Magic** scoped to Wizard T1–T2 (4 schools × [2 T1 + 1 T2 + 1 T1 Keystone] = 12 active combat spells under `resources.spell_catalog = "v0_14_0"`; 29 total incl. Cleric & T3–T6 under `"all"`) + 9 Wizard utility spells + multi-sustain `+2` (`resources.multi_sustain_step = 2`) + AoE natural-max damage crits (`crit.aoe_damage_widens = false`) + `Flicker`/`Misty Step`/`Stone Pillar` + reworked Specialists (odd-`INT` Abjuration escalation waiver, Phantasmal Echo) + progressive `Bind Person` (`Range 4 + odd WIL`), **Mental Defense** (`3 + even WIL`), **Mental Crits** (`crit.mental_can_crit = true`, odd `CUN`), & classless Mental Armor (`Iron`/`Clear`/`Guarded Mind`), `War Caster`/`Armored Casting`/`Frontline Casting`, 6-tier class trees & Barbarian/Monk tier shifts, Keystones + odd-`INT` non-core Keystone exemptions + `0/30/60/90` even-`INT` AP, `1/2/4/8` SP curve, odd-`WIL` hold resilience, and reworked `Unshaken`. **The baseline** (benchmark with `se suite magic`) |
| `v0.10.0-cover-only` | Not a packet version: the "reaction changes cover only" package. 0.10.0, with the range penalty and Melee vs Ranged Defense judged where the target was when the shot was declared (`ranged.range_measured = "declaration"`, `ranged.defense_timing = "declaration"`); a reaction still earns cover and the +1 |
| `v0.10.0-crit-c-prime`, `v0.10.0-crit-c` | Not packet versions: the solver study's crit rules C′ (aim dice crit only on a 6, at most one critical die a shot) and C (every die can crit, Finesse-widened, at most one a shot). 0.10.0 itself is rule A |

Nightly HP recovery isn't modeled, since the engine plays single fights. Without a cap, engine agents size an opportunity attack by their commitment policy rather than spending everything (Assumptions register).

## Reading the code

`rules/`, `design/` and `sim/` sync into the project automatically, so a chat can read them without cloning. Synced copies can lag behind GitHub; clone when the exact current code matters.

## Running it

```bash
git clone --depth 1 https://github.com/BenjaminTzudiker/TTriangulaRPG.git
cd TTriangulaRPG/sim
pip install -e . --break-system-packages   # add [parquet], as in '.[parquet]', for --out
```

**No PyPI? Install nothing.** The engine and its CLI use only the standard library (Python 3.12 or newer), so a chat that can't reach PyPI runs them straight from the checkout:

```bash
cd TTriangulaRPG/sim
export PYTHONPATH=src
python3 -m stamina_engine table 1   # every se command works this way
python3 -m pytest                   # needs pytest; the property tests skip without hypothesis
```

Only `--out` (Parquet tables) needs a package, pyarrow; without it, `--out` says so and everything else runs. From Python, `invoke(["table", "1"]).output` (from `stamina_engine.cli`) runs any command and returns its output.

If the clone is refused, the chat can't reach the repo: in claude.ai, attach the repo to the chat first; with other assistants, give it a copy of the repo. To reproduce a quoted result, check out the tag or commit its stamp names (`git fetch --depth 1 origin tag m1 && git checkout m1`).

## Commands

Run from `sim/`. With uv (`uv sync` once, then prefix commands with `uv run`), after `pip install -e .`, or with nothing installed as `python3 -m stamina_engine` in place of `se` (with `PYTHONPATH=src`):

```bash
se table 1                                             # Table 1's layout under the baseline, packet rounding
se table 1 --ruleset v0.9                             # review Table 1 under the review's rules
se table 1 --ruleset review-sim --rounding half-even   # reproduces the review's printed Table 1
se table 8 --ruleset v0.9 --rounding half-even         # review Table 8
se run src/stamina_engine/data/scenarios/l1_duel.toml --trials 2000 --workers 4
se compare src/stamina_engine/data/scenarios/one_v_three.toml --a v0.9.3 --b v0.10.0
se sweep src/stamina_engine/data/scenarios/surcharge_sweep.toml --out results/surcharge
se suite parity --workers 8 --out reports/m1_parity.md # every published review fight, in lockstep
se map list                                            # library maps
se map show corridor                                   # a map with coordinates and spawns
se run src/stamina_engine/data/scenarios/one_v_three_corridor.toml --trials 500 --workers 4
se trace src/stamina_engine/data/scenarios/one_v_three_corridor.toml --trial 0
se suite positioning --workers 8 --out reports/m2_positioning.md
se table 5 --ruleset v0.9                             # review Table 5, exactly, beside the review's figures
se table 5 --ruleset my_f3_idea.toml                   # the same single shots under your variant
se suite ranged --workers 8 --out reports/m3_ranged.md # archers on three maps, F3 options
se suite phase --workers 8 --out reports/phase_suite.md # all eight phase-suite items, review layouts
se table 8 --equipment f8_die_upgrades                 # an exact table with a variant equipment table
se suite cores --workers 8 --out reports/cores_suite.md # each core and candidate ability, off and on
se suite objectives --workers 8 --out reports/objectives_o1_suite.md # O1: objective scenarios, kill v first
se suite magic --workers 8 --out reports/magic_v0_14_0.md # v0.14.0 spells, sustain, AoE, Mental Def, gish
se play src/stamina_engine/data/scenarios/l1_duel_open.toml --as A --log session.jsonl
se play src/stamina_engine/data/scenarios/archer_open.toml --as A --step --answers a.jsonl  # one decision at a time
se load src/stamina_engine/data/scenarios/one_v_three_open.toml --trials 200
se load --session session.jsonl                        # a person's decisions, with seconds
```

### Equipment variants and NPC profiles (M4)

A scenario's `equipment = "f4_shield_1"` swaps the weapon, armor and shield table for a variant in `src/stamina_engine/data/equipment/` (each overlays the packet's table entry by entry; copy one to try your own). `v0_10` is packet 0.10.0's bows and shield, for the `v0.10.0` preset. The other shipped variants are Review F8's (die upgrades, Strength capped at die size) and F4's (a +1/+2 shield, a shield with a Strength requirement); F8's light-weapon discount and F4's two-hander bonus are RuleSet switches (`surcharge.light_exempt`, `defenses.two_hander_bonus`, `defenses.agility_split`).

NPC profiles (`src/stamina_engine/data/profiles/`) configure the tactical agent the way a stat block would: `agent = { kind = "npc", profile = "disciplined_2step" }` commits 2 steps, 3 against a target below half stamina, and focuses fire. `cautious` flees through an exit square (`>` on a map) at half HP and surrenders at a quarter. Fleeing and surrendering aren't in the packet; they're engine end states pending the designer (Assumptions register).

### Objectives (O1)

A scenario on a map can give one side an objective other than downing every opponent, with `[[zone]]` and `[[objective]]` tables (format at the top of `src/stamina_engine/experiments/scenario.py`):
- `reach`: get `count` creatures into a zone;
- `escape`: get `count` creatures off the map through exits (`>`);
- `hold`: control a zone, by a `control` reading (`present`, `uncontested`, `majority`) and a `score` reading (`consecutive`, `cumulative`, `final`) that the scenario must state.

Every objective has a `deadline` round. The fight ends when the objective is done (its side wins, reason `objective:<id>`), fails (the other side wins, `objective_failed:<id>`), or one side is out first (`side_out`). `se run` then also prints the objective's success rate and how fights ended. A zone can be a map letter that no combatant uses (`marker = "H"`), a list of squares or a rectangle.

Agents ignore objectives unless their spec says `objective = "first"` (the default `"kill"` is today's behaviour and the control). `se suite objectives` runs the five objective scenarios (`extraction_3v3`, `breakthrough_3v3`, `hold_hill_3v3`, `hold_hill_final_3v3`, `hold_the_door_1v3`) under both agent families, pursuers in `kill` and in `first`, and reports the paired first − kill difference: if it is near zero, the objective adds nothing a straight fight doesn't already decide. The readings the packet doesn't give are in the Assumptions register; the plan is `sim/docs/OBJECTIVES_PLAN.md`.

#### Setting up an objective scenario that tells you something

The engine measures whatever fight you give it. An objective only produces an insight if the scenario makes the objective hard in the way your question is about. If you put an escape on open ground with the exits in reach, you've measured a footrace. Work through these before trusting a number:

1. **Start from the question, then choose the objective.** Name the rule or finding you're probing, and pick the objective and terrain that put pressure on it. For example:
   - opportunity attacks and reach (F9): a breakthrough through a gap a defender can stand in;
   - focus fire (F6): a lone defender holding a corridor;
   - retreat economics (Review Addendum 2): an escape that has to break contact, with pursuers able to reach the route;
   - stamina banking: a hold scored only at the deadline (`score = "final"`).
2. **Use the current rules.** Name the baseline, `ruleset = "v0.13.0"` (or leave the ruleset out). The `v0.9` preset predates packet 0.9.1, and `v0.10.1` predates unified escalation, dashes and holds. Movement decides most objective fights, so this matters more here than anywhere else.
3. **Do the movement arithmetic.** Under current rules a creature covers its free Movement (`5 + 1` per odd Agility, up to `8` squares) on its own turn, plus dashes (`1 + odd Agility` squares per dash, up to `4`, costing `1/2/3 + unified escalation` in light/medium/heavy armor) on its own turn or in the dash phase before each turn. With `se map show <map>`, measure each pursuer's distance to the goal and each denier's distance to the intercept squares.
   - If a pursuer can reach the goal on its first turn before any denier can engage it, the fight is a race decided by initiative.
   - That is a fine thing to measure on purpose, but not by accident.
   - To get a contest, put the deniers between the pursuers and the goal, give the route a chokepoint, or start the goal further away.
4. **Give terrain a job.** Corridors, gaps in a wall, low walls and pillars make position matter. Open ground makes most objectives a matter of speed and numbers.
   - Spread the deniers so that every route passes through someone's reach.
   - Give the deniers a reason to choose between positions, such as two gaps and three defenders.
5. **Set the deadline from the movement arithmetic.** Make it long enough that the objective takes several turns, and short enough that turtling fails. A reach or escape deadline defaults to the round cap.
6. **Choose the hold readings deliberately.**
   - `present` lets a single body hold against any number of enemies.
   - `uncontested` lets one enemy deny the hold by standing in the zone.
   - `majority` rewards numbers.
   - `consecutive` punishes losing the zone even once; `final` lets a side fight elsewhere and arrive late.
   These change the answer, so say which you used.
7. **Balance the straight fight first.** Run the scenario with the pursuers in `kill` mode. If one side wins the straight fight almost every time, the objective has little room to matter. To measure the straight fight, remove the objective (`dataclasses.replace(scenario, objectives=(), zones=())`), or every pursuer in `kill` mode still loses on the objective's deadline. The first hill scenario had the party losing the straight fight 96% of the time, so almost every hold fight ended with one side wiped out and said nothing about the hold. Adjust the sides or the map until the straight fight is roughly even, or until its imbalance is the thing you're studying. Mirroring the rosters is the quickest fix; the shipped 3v3 objective scenarios do that, and the party wins their straight fights 40–47% of the time.
8. **Read how fights ended, not just who won.**
   - Mostly `side_out`: the objective isn't deciding the encounter.
   - Mostly round 1: a race.
   - Mostly `objective_failed` well before the deadline: the pursuers are being wiped out, not outplayed on the objective.
   Then `se trace` a few trials of each kind of ending before you believe the pattern.
9. **Run both agent families, and know their limits.**
   - Scripted pursuers move with free movement only and never buy squares.
   - Tactical pursuers buy up to half their stamina.
   - Deniers of either family attack the pursuer nearest its goal; they don't body-block gaps.
   A result that holds for only one family, or that a blocking denier would plausibly overturn, is about the agents, not the rules.
10. **Compare rules on the same seeds.**
    - `se compare` (or suite rows that share a scenario) gives paired differences.
    - `first − kill` tells you whether the objective matters at all.
    - Comparing RuleSet variants with the pursuers in `first` tells you how a rule changes the objective.

### Abilities, people and load (M5)

A build's cores bring their abilities (`cores = ["barbarian"]` gives it `barbarian_core`), and `abilities = ["heavy_swing"]` adds legacy candidate abilities (`heavy_swing`, `riposte`, `tactical_withdrawal`; Feint waits for contests). The library has the sample fighter's stats with each core (`l1_sample` is the Fighter, `l1_barbarian`, `l1_monk`, `l1_rogue`) and with each legacy candidate alone (`l1_heavy_swing`, `l1_withdrawal`, `l1_riposte`). How each one reads where the packet is silent is in the Assumptions register; `src/stamina_engine/abilities/cores.py` shows how one is written. From `v0.12.0` on, the four martial cores are in-fight trade-offs (`Second Wind`, `Opportunist`, `Press the Wound`, `Poised Guard`) with Strain shelved; earlier presets keep the legacy Strain cores starting at strain 0.

Engine agents pass every ability window unless their spec says `abilities = "use"`, so results without abilities stay comparable; the heuristics they then follow are documented in `src/stamina_engine/agents/ability_policy.py`. `se suite cores` prices each ability by turning it off and on over the same seeds, in duels and one against three, and plays the four cores against each other.

`se play scenario.toml --as ID` lets you play one combatant at the keyboard; everyone else keeps the scenario's agent, and the dice are trial N's, so the fight is comparable with the engine's. Each prompt lists the options with their prices (`?` shows the answer formats). Every decision is timed, and `--log` writes the session as JSON lines. `se load` reports decision load (Review F11): requests per creature-round by kind, their option counts, how many are non-trivial, how often they did something, dice per attack, and, from session logs, seconds per decision.

#### Playing one decision at a time (`se play --step`)

A chat can't answer prompts, so `--step` plays a fight from an answers file, one decision per command:

```bash
se play scenario.toml --as A --step --answers a.jsonl              # print the waiting decision
se play scenario.toml --as A --step --answers a.jsonl --answer "s F"  # answer it, print the next
```

- **How it works.** Each command replays the trial from its seed with every answer in the file, then stops at the first decision with no answer and prints it as JSON.
  - Nothing else is kept between commands, so the same scenario, trial and answers always reach the same request.
  - Use `--trial N` for other dice. Repeat `--as` to play several combatants from one file, answering in the order they're asked.
- **What the decision says.** `decision` has:
  - `kind`, `who` and `context` (where the battle is);
  - `observation`: everyone's position, HP, stamina, defenses, armor and weapon, plus your own counters (`actions_this_turn` for unified escalation, plus legacy `off_turn_costs` on pre-0.11 presets);
  - `fields`: the request's options with their prices. A reaction to a shot (`react`) lists every reachable square with the cover, total to block and defense you'd face there (`cover_after`, `damage_after`, `defense_after`).
  - `answer_help` (the answer format) and `text` (the same prompt `se play` shows).

  The report also has `map` with a `legend`, and `events_since_last_decision`.
- **Answers.** An answer is the line you'd type at `se play` (`s F`, `2`, `m 4,3`, `p`).
  - `--answer` appends it to the file only if the engine accepts it.
  - A rejected answer is reported with the reason and isn't written. A bad line already in the file is reported by its line number; delete it.
  - The file holds one JSON object a line, `{"who": "A", "kind": "aim", "answer": "2"}`. `who` is checked against the decision.
- **Exit codes.** 10: a decision is waiting. 0: the fight is over (the report has the winner). 11: an invalid answer.
- **The session log.** With `--log session.jsonl`, the command that ends the fight writes the session log `se load --session` reads. Its seconds are empty, since a chat's timing isn't a person's.

`--rounding half-even` reproduces the review, whose simulator used Python's `round()`. The packet's rounding is half up, which changes three Table 1 cells and Table 8's 2.125 (see the Assumptions register).

### Fights

A **scenario** names the combatants, their builds and agents, the RuleSet, the round cap, trials and seed. The format is documented at the top of `src/stamina_engine/experiments/scenario.py`; the examples are in `src/stamina_engine/data/scenarios/`. Agents are `alpha`, `fixed:2`, `reserve:5`, `chipkill`, `lookahead` or `never`, or a table such as `{ commit = "chipkill", target = "lowest_stamina", w = "3" }`; they block with the exact solver. Add `abilities = "use"` to a table to have it use its abilities.

- `se run` prints win rates with 95% Wilson intervals, rounds, first-mover rate, winner-untouched rate, the loser's final HP, deaths and decisions per round, then the provenance stamp.
- `se compare` runs the same scenario under two RuleSets **on the same seeds** and reports each difference with a paired 95% interval. It is the cheapest honest way to test a rule change.
- `se sweep` runs scenarios × RuleSets × agent pairings (format at the top of `src/stamina_engine/experiments/sweep.py`); RuleSets in a sweep share seeds too.
- `--out DIR` writes Parquet tables (`runs`, `fights`, `attacks`, `decisions`); every row carries the run id and RuleSet digest, and `runs` holds the full stamp, the RuleSet TOML and the scenario TOML. Read them with Polars or pandas.
- Any fight re-runs alone: its seed is in the `fights` table, and `run_trial(scenario, trial)` replays it. `se trace scenario.toml --trial N` prints that fight's events with the board at each turn; read one before trusting a surprising number.

### Maps and positioning (M2)

A scenario with `map = "open_12x12"` (a library map in `src/stamina_engine/data/maps/`, or a `.txt` path) is fought on a grid; without one, everyone is adjacent, as in M1 and the review. Map legend: `.` floor, `#` wall, `=` low wall or crate, `o` pillar; other letters and digits are spawn markers. Each combatant gets `spawn = "A"` (a marker) or `spawn = [x, y]`; a counted group takes a list. `map_text = """..."""` puts the map inline.

On a grid, movement is square by square: under current rules, free movement (`5 + odd AGI`, up to `8`) on your turn, plus dashes (`1 + odd AGI` squares, up to `4`, costing `1/2/3 + unified escalation` in light/medium/heavy armor) on your turn or in the dash phase before every turn (pre-0.11 presets keep flat on-turn extra movement and post-turn off-turn windows). Leaving a threatened square provokes an opportunity attack from each enemy threatening it unless the mover pays to avoid it. Every reading the packet leaves open (corners, reach lines, what threatens, window order, the per-square cap and the F9/F10/F14 options) is a switch in the Assumptions register in `sim/docs/ENGINE_PLAN.md`.

Agents on a grid:
- **Scripted** (`alpha`, `chipkill`, ...): approach their target with free movement, attack if they can, never move off-turn. Add `avoid = "worth_it" | "always" | "never"` and `oa = "max" | "never"` to a table spec.
- **Tactical** (`"tactical"`, or `{ kind = "tactical", commit = "fixed:2", target = "lowest_stamina" }`): picks squares by how many enemies could engage it, keeps reach-weapon spacing, retreats off-turn when two or more could engage it (`retreat_engaged`) or when engaged with low stamina (`low_stamina = "1/3"`), and values avoidance exactly.

At range (M3), a creature with a bow shoots enemies within its long range that aren't in total cover. Cover is the 5e corner method; the target may dive for cover with off-turn movement after the roll; a shooter within an enemy's reach provokes from every enemy threatening it. Scripted shooters take `aims = 3` (a spec field) and stand; tactical archers choose aims by exact expected value (looking one enemy reply ahead), step out of reach, ready a quick-draw blade between turns and dive. Builds with several loadouts (`l1_archer`: `bow` and `blade`) switch with the packet's drawing costs.

Report positional results for both families: agent behavior can drive a result as much as the rules do. The variant switches Phases 4 and 5 ask about:

```toml
[ruleset]
base = "v0.10.1"
opportunity = { cap_rule = "weapon_base" }       # F9 option 1: bring back a cap of weapon base + odd FIN
# opportunity = { avoid_price = "attacker_cap" } # F9 option 2 (needs a cap: base = "v0.9", or option 1)
# opportunity = { avoid_track = "off_turn" }     # F9 option 3 (or "off_turn_only")
# opportunity = { per_square_cap = true }        # v0.9's optional rule (needs a cap)
# opportunity = { avoid_debt = true }            # F14: avoidance paid from the next recovery
# movement = { extra_squares = "agility" }       # v0.9's 1 + odd AGI squares a purchase (F10 option 1 is now the rule)
# movement = { extra_cap = "free_movement" }     # F10 option 2
# off_turn = { order = "descending_initiative" } # F14: who moves first after a turn
# defenses = { ranged_mode = "dodge_folded" }    # F3 option 1: RD gains even Agility
# blocks = { ranged_flat = 2 }                   # F3 option 2: flat ranged perfect blocks
# ranged = { aim_mode = "precision" }            # F3 option 3: aim widens crit range instead
# ranged = { bands = "minus_d6" }                # F11 (b): range bands as -1d6 / -2d6
# crit = { aim_dice_can_crit = false }           # v0.9's TODO (0.10.0 rules it false)
# ranged = { defense_timing = "declaration" }    # Melee vs Ranged Defense from where the target was
# ranged = { reaction_purchases = 1 }            # a reaction to a shot buys at most 1 purchase
# ranged = { swap_single_purchase = true }       # the defense swap only counts within one purchase
# ranged = { crit_in_limit = true }              # the critical bonus counts toward the aim limit
# crit = { aim_dice_can_crit = true, aim_dice_widen = false, per_shot_cap = 1 }  # crit rule C'
```

From Python:

```python
from stamina_engine.experiments.scenario import load_scenario
from stamina_engine.experiments.runner import run_scenario
from stamina_engine.experiments.metrics import summarize
from stamina_engine.experiments.sweep import compare
from stamina_engine.analysis.strike import mirror_strike   # the opening full strike, exactly
from stamina_engine.analysis.retreat import escape, table  # Addendum 2 retreat costs, exactly
from stamina_engine.analysis.one_round import Archer, Target, solve_round  # one round of shots, exactly

s = load_scenario("src/stamina_engine/data/scenarios/l1_duel.toml")
print("\n".join(summarize(run_scenario(s, trials=500).fights).lines()))
```

The core pieces for single exchanges:

```python
from stamina_engine.rules.ruleset import preset, load_ruleset   # presets: "v0.9" ... "v0.13.0", the v0.10.0-* packages, "review-candidate", "review-sim"
from stamina_engine.model.build import load_build        # library builds in src/stamina_engine/data/builds
from stamina_engine.model.derive import derive           # Build x RuleSet -> CombatProfile
from stamina_engine.rules.pricing import Pricing, Trackers
from stamina_engine.rules.block_solver import best_block, cheapest_zero_injury
from stamina_engine.analysis import dist                 # exact (total, crit dice) distributions
from stamina_engine.provenance import collect            # the stamp to quote with results

rules = preset("v0.13.0")                               # the baseline
fighter = derive(load_build("l1_sample"), rules)
Pricing(rules).melee_attack(base=2, steps=3).total      # 9
print(collect(rules).text())
```

`review-sim` reproduces the review's simulator, quirks included; use `v0.13.0`, the current packet (or your variant on it), for design questions. `uv run pytest` takes under a minute; `uv run pytest -m slow` adds the full-count oracle parity runs.

## Trying a rule change

Never edit the baseline: not the v0.9 components, not the presets, not `rules/`. The baseline is what you compare against, and only the designer changes it. Try ideas as **new, named variants** instead. That keeps the old and new rules side by side in one run, and keeps every result honest about which rules produced it. Pick the lightest of three tiers that fits:

1. **Numbers or an existing variant: no code.** Override parameters in a RuleSet file:

   ```toml
   # steep.toml
   [ruleset]
   base = "v0.10.1"
   name = "steep-surcharge"
   surcharge = { slope = 2 }
   blocks = { slope_num = 1, slope_den = 2 }   # perfect blocks 1, 1, 2, 2, 3...
   ```

   Run with `se table 8 --ruleset steep.toml`, or `load_ruleset("steep.toml")` in Python. `sim/docs/ENGINE_PLAN.md` lists every component and its parameters; the source is in `src/stamina_engine/rules/components/`.

2. **A new mechanism that fits a component: one plugin file.** Write a variant class in a file outside the package, registered under a new name starting with `exp_`. The working example is `examples/exp_quadratic_surcharge.py` with `examples/exp_quadratic_surcharge.toml`:

   ```python
   from dataclasses import dataclass

   from stamina_engine.rules.components.surcharge import SurchargeRule
   from stamina_engine.rules.registry import register


   @register("surcharge", "exp_quadratic")
   @dataclass(frozen=True)
   class QuadraticSurcharge(SurchargeRule):
       slope: int = 1

       def surcharge(self, prior_actions: int) -> int:
           return self.slope * prior_actions * prior_actions
   ```

   ```bash
   se table 8 --plugin examples/exp_quadratic_surcharge.py --ruleset examples/exp_quadratic_surcharge.toml
   ```

   In Python, call `load_plugin("my_idea.py")` (from `stamina_engine.rules.plugins`) before loading a RuleSet that names its variants. Subclass the kind's base class (`CritRule`, `BlockRule`, `DefenseRule`...): it supplies the methods to implement and the packet citations. Taking a name that already exists is refused, so a plugin can't quietly replace a rule.

3. **A change to a procedure or timing** (a new reaction window, a new kind of action): this needs engine code. Work in your clone, on a branch named `exp/<topic>`. Run the baseline from the same commit before your change, so both sides differ only by your diff. Say in the report that the idea needed a procedure change; a coding agent or the designer can then add a component for it, so the next idea like it fits tier 2.

If the designer wants to keep an idea, a coding agent or the designer moves it into the engine as a proper component with tests. Ideas the designer rejects are deleted, or kept for parity only if a published result depends on them.

## Reporting results

Every `se` command prints a provenance stamp after its result; in Python, `collect(rules, plugins).text()` gives the same lines. For example:

```text
RuleSet exp-quadratic-surcharge 509a51df050e
Code git m0 (f57367eb5d62, clean); source ee6c5479eb85; stamina-engine 0.0.1
Plugin exp_quadratic_surcharge.py 9460148edc70: surcharge/exp_quadratic
```

- **RuleSet** is the rules configuration: which variants, which parameters. Parameters left at their default don't enter the digest, so a digest stays the same as the engine gains new switches. Digests stamped at tags `m0`–`m5` hashed every parameter and differ from today's for the same rules: v0.9 was `89e49ba8c42d` at `m5` and is `3bf6fc070dbf` now.
- **source** hashes the engine's code and data tables. It identifies the implementation even outside git, in an unpacked copy or with uncommitted edits. "uncommitted changes" means that copy's code differs from the commit shown.
- **Plugin** lines hash each plugin file.

Provenance lives in the results file, not the reply:

- **Results file:** save each investigation's full results (tables, every number with its whole stamp, trial counts, 95% confidence intervals, and the limitations that apply) to a results file. Attach plugin and RuleSet files so anyone can rerun it. Write-ups for the designer go in `sim/reports/`; working results can be project docs. The report, not the branch, is what lasts.
- **Replies and design docs:** cite only the few numbers that carry the argument, each with a short tag such as `[rs:3bf6fc, n=2000, ±2%]`, and point to the results file for the rest.

## Sharing changes

A chat can push only if it has write access to this repo (in claude.ai, through the Claude GitHub App), and, like any agent, only after asking the designer unless they've already said to push (`AGENTS.md`, Git workflow).
- With access: push experiments to `exp/<topic>` branches, never to `main`. Small, safe changes (scenarios, maps, builds, reports) can go to `main`. Engine procedure and rule component changes go on a branch with a pull request.
- Without access: hand over the report, plus the plugin or RuleSet files or a patch, for a coding agent or the designer to commit.

## Rules for chats

- Follow `design/Instructions_for_Design_Chats.md`. Read `AGENTS.md` at the repo root before changing anything; its ground rules apply to chats too.
- Never change what a rule means. Experiments are new named variants, never edits to the baseline. If the packet is unclear, flag it and add it to the Assumptions register in `sim/docs/ENGINE_PLAN.md`.
- Every simulated number is traceable: full stamp in the results file, short tag in prose (see Reporting results).
- Run the engine only to test a stated claim, and name the limitations that could undercut the result (see Purpose and What the engine doesn't capture).
