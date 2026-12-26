# TTriangulaRPG

A tactical fantasy TTRPG built on a regenerating stamina system, plus a Python rules engine (`sim/`) that measures how rule variants play on a 5 ft grid and a multiplayer playable web arena (`web/`) built directly on top of `sim/`. `sim/` remains a pure-stdlib measuring instrument with zero web dependencies; `web/` layers an interactive browser UI and room server over it for playtesting.

This file is the working guide for anyone changing the repo: coding agents of any kind (most read `AGENTS.md` on their own), design chats and people.

## Where things are

- `rules/` is the rules text, one Obsidian note per rule. It is authoritative for what the engine implements.
  - `rules/Playtest Packet.md` is the index and reading order; `rules/README.md` describes the layout and formatting.
  - `rules/CHANGELOG.md` records every rules change. Its Unreleased section is what has changed since the last packet version.
- `design/` holds the supporting documents:
  - `Fix_Order_and_Dependencies.md`: what each of the v0.9 review's findings (F1–F14) depends on and ripples to, the original fix order (Phases 0–8), and an index of the findings with where each stands now (section 10).
  - `Design_Notes_for_Design_Bible.md` and `Rules_Reconciliation_Ledger_v0.8-to-v0.9.md`: why the rules are the way they are. Ledger IDs (MV-3, CB-2…) are cited in code.
  - `Instructions_for_Design_Chats.md`: how any assistant helping with design (not code) should work. Read it before answering a design question.
- `sim/docs/ENGINE_PLAN.md` is the engine's architecture and milestone plan. Follow it; propose changes to it rather than drifting from it.
- `sim/docs/USAGE_FOR_CHATS.md` tells design chats how to install and run the engine, when a run is worth doing, and what the engine doesn't capture. Keep its "What the engine doesn't capture" section current when a milestone closes a gap (e.g. the campaign layer, packet 0.10.0, the search auditor).
- `archive/` holds frozen records that don't sync to the claude.ai project. `archive/design/Review_Playtest_Packet_v0.9.md` is the v0.9 review, the findings the engine exists to test; `sim/tests/properties/test_traceability.py` reads it, so keep its finding and addendum headings unchanged.
- `sim/tests/oracle/` holds the simulator from the original review. Never edit it. It is the parity oracle.
- `sim/reports/` is where experiment write-ups for the designer go.
- `sim/examples/` holds the worked plugin example design chats copy when they try a new mechanism (see `USAGE_FOR_CHATS.md`).
- `web/` is the playable multiplayer web arena (`web/server/` pure-stdlib HTTP+SSE server + structured JSON wire protocol `web/server/protocol.py`, `web/client/` zero-build ES2022 + HTML5 Canvas client, `web/tests/` server & protocol test suite). See `web/DESIGN.md` for architecture and the maintainer playbook, and `web/README.md` for running it.

`rules/`, `design/` and `sim/` sync into the claude.ai project "Tactical fantasy TTRPG", so design chats there see what is pushed here. Other tools work from a clone of the repo.

Paths that start with `claude/` (`claude/Hold_Rule_Study_2026-11-17.md`), cited throughout `design/`, `sim/docs/` and the changelog, are working docs in that claude.ai project, not files in this repo. If you can't open one, say so; never guess what it says.

## Ground rules

1. **Never change what a rule means.** Rules change only when the designer decides. If the packet is silent, ambiguous or TODO, add the question to the Assumptions register in `sim/docs/ENGINE_PLAN.md`, implement the reading as a named switch, and say so in your summary. Never pick a silent default.
2. **Every stamina cost comes from `Pricing`.** Agents and the engine both call it.
3. **All state changes go through `StateOps`.** No other code writes battle state.
4. **Variants are RuleSet components selected in config.** No `if ruleset.name == ...` or similar branching in procedures.
5. **The engine never decides for a creature.** Every choice is a typed decision request answered by an agent.
6. **Cite the rule.** Each rule component and procedure declares `cites = ("Packet: <section>", "Ledger <ID>")`. `<section>` is a rules note's name or a heading inside one.
7. **Deterministic.** Same seed and config, same event log. Never use the global `random` module in engine code; use the seeded streams from `core/`.

## Working on the rules

- Before reasoning about a rule or changing one, compile the packet (`python3 tools/check_rules.py --compile packet.md` from the repo root) and read all of it. Rules interact, and one note is never the whole picture.
- A rules change updates every restatement of the rule in the same commit, as "Changing a rule" in `rules/README.md` describes.

## Conventions

- Python 3.12, `src/` layout under `sim/`, frozen dataclasses for rules and profiles.
- `mypy --strict` clean, `ruff` clean, `pytest` green before any milestone is called done.
- Integer arithmetic for all game math. The packet's "round" means round half up.
- Engine code imports only the standard library (pyarrow only inside `--out`), so chats that can't reach PyPI run it with `PYTHONPATH=src python3 -m stamina_engine`. Tests that need an optional package skip without it.
- The baseline preset is `BASELINE` in `rules/ruleset.py` (`v0.14.0`, packet 0.14.0, digest `d0daeba36c58`; `v0.13.5` plus **Magic** scoped to Wizard Tiers 1–2: 4 schools × [2 T1 + 1 T2 + 1 T1 Keystone] = 12 active combat spells under `resources.spell_catalog = "v0_14_0"` [30 total retained with Cleric & T3–T6 under `"all"`] + 9 active Wizard utility spells, Sustain held stamina with multi-sustain `+2` escalation (`resources.multi_sustain_step = 2`, `+0/+2/+6/+12`), AoE natural-max damage crits (`crit.aoe_damage_widens = False`), `Flicker`/`Misty Step` teleport (ignores standard OAs, respects Holds; `Misty Step` `+0` escalation once/turn) & `Stone Pillar` (12 HP, Armor 2, crit-immune, diagonal corner-blocking), `Mage Ward` Self-only in `v0.14.0`, `Evocation Specialist` (`+INT` RD & crit immunity), `Conjuration Specialist` (dash-phase cast `<= 2 + INT`), `Abjuration Specialist` (first `odd INT` Abjuration spell actions per escalation cycle do not increase escalation), `Enchantment Specialist` (*Phantasmal Echo* `+2` stam within `INT` sq, roll once), progressive `Bind Person` (`Range 4 + odd WIL`, `1–4` Slowed / `5–9` Restrained / `10–12` Paralyzed, `−3`/round decay, auto-expire at `0`), **Mental Defense** `3 + even WIL`, **Mental Crits** widened by odd `CUN` (`crit.mental_can_crit = True`; `FIN` widens targeted physical/damage crits only), & classless Mental Armor `Iron`/`Clear`/`Guarded Mind`, `War Caster`/`Armored Casting`/`Frontline Casting`, 6-tier class trees with `Martial Artist` & `Brawler` shifted to Tier 2 unlocks, `Last Stand` (Fighter T4 unlock) & `Unbroken` (Barbarian T4 unlock, shifting `Cornered` to T5) lowering incapacitation threshold by `WIL` and stacking, unfloored negative-HP Max Stamina `max(0, 4 + current HP + round(Level/5))` (`resources.floor_hp_term = False`), AP on digits `1/4/7` & EP on digits `0/2/6/9`, Keystones + odd-`INT` non-core Keystone exemptions + `0/30/60/90` even-`INT` AP, `1/2/4/8` SP attribute curve, odd-`WIL` hold resilience, and reworked `Unshaken`). Its equipment is the `v0_13_3` table (`v0_12_2` plus Thrown on dagger/javelin, rapier, and greataxe temporarily removed; melee weapon flat damage bonuses equal to weapon base cost: `+1` dagger/shortsword, `+2` longsword/spear/rapier/javelin, `+3` greatsword; bows and tiered-STR shields unchanged; Base Melee Defense `2`, Base Ranged Defense `1`, Base Mental Defense `3`; armor uses Strength-gated even Agility, `+1` stamina per action per Strength short with no attribute penalties, `+1/+2/+3` stamina per spell action in light/medium/heavy armor, and dash base costs `1/2/3` in light/medium/heavy armor; Base HP `10 + 2` per even Strength with Max Stamina `max(0, 4 + current HP + round(Level/5))`; downed creatures don't block squares, stamina is public; Monk Poised Guard works in armor and with shields at `1 + armor tier + 2 for a shield` held stamina per block, and anyone with a free hand can make unarmed strikes and opportunity attacks at base 1 / `1 + STR` damage without melee-weapon Melee Defense, unarmed opportunity attacks paid only from held stamina; System Shock is replaced by direct-HP dying with death at `−Max HP`, `2d12 + STR` dying roll losing 1 HP below `10 + (−HP)` and stabilizing at `17 + (−HP)`+, single-roll `2d12 + INT >= 12 + (−HP)` help; Conditions define Slowed, Restrained, Paralyzed, Incapacitated, and Dying, with Prone shelved from `v0.13.5` on and preserved in `v0.13.0`–`v0.13.4`; dash phases bundle uninterrupted dash-phase activations including Rogue's `2 + CUN` Opportunist with built-in free dash-distance melee slip and higher-initiative preemption / priority commitment; ranged penalties are measured at declaration and ranged dive reactions are capped at 1 dash; OA hold spend order is attacker choice up to base OA cap; Second Wind also works at turn start before moving/acting): a scenario or table that names no equipment gets its RuleSet's own (`model.derive.equipment_for`). Scenarios, suites and defaults use it; tests that reproduce the review name `v0.9`, and the parity suite uses `review-sim`.
- A released component default never changes: the RuleSet digest leaves defaults out, so changing one would change rules under an unchanged digest. Set a new value in the preset instead; `tests/golden/component_defaults.json` pins them.

## Keeping the web UI (`web/`) in sync with `sim/`

`web/` never duplicates combat math — every legal move, price quote, damage distribution, and sheet breakdown comes from `sim/` via `web/server/protocol.py`. Pure numeric parameter tweaks inside existing `RuleSet` components, new library scenarios/maps/builds/equipment rows, and new `RuleSet` presets usually work automatically.

Whenever an engine or rules change touches any of the following, update `web/server/protocol.py` and `web/` in the same branch/PR and run the `web/` checks below (full file-by-file recipe and non-obvious invariants live in `web/DESIGN.md`, section 6):

- **New or changed decision requests / answers** (`agents/decisions.py`, `agents/wire.py`, `agents/broker.py`): update `encode_answer`, `decode_answer`, and `decision_hints` in `web/server/protocol.py`, `_AGENT_METHODS` / `_is_silent_ai` (and lookahead helpers if pre-block or off-turn) in `web/server/match.py`, and command rendering/hotkeys in `web/client/js/` (`hud.js`, `board.js`, `hotkeys.js`, `main.js`).
- **New `Event` types** (`engine/events.py`): add a human-readable line in `_event_summary()` in `web/server/match.py` (and log styling / audio / canvas effects in `hud.js`, `main.js`, `board.js` if warranted).
- **New abilities or class cores** (`abilities/`): add resolved display name, rules breakdown, and any cooldown/usage status flags in `_ability_details()` in `web/server/protocol.py` (passing any new `CombatantState` flags from `match.py._combatants_view_locked()`), plus short button notes in `ABILITY_NOTES` in `web/client/js/hud.js`.
- **Changed stat derivation formulas or rule semantics** (defenses, armor penalties, dash costs, HP/stamina, recovery, escalation reset, weapon damage/crit/bands, holds, OA caps): update `combatant_explanations()` (and quote/preview hints if inputs changed) in `web/server/protocol.py`. Always branch on `RuleSet` component attributes/methods rather than hardcoding one version's text so older presets (`v0.9`, etc.) stay accurate.
- **New `BASELINE` preset:** update `PREFERRED_RULESETS` in `web/server/catalog.py` if needed and the baseline check in `web/tests/test_server.py`.
- **Stateful AI planner changes** (`agents/scripted.py`, `agents/tactical.py`): verify replay warm-sync (`_ReplayAgent._handle`) and single-call pacing (`_staged_ai`) in `web/server/match.py`.
- **New terrain types or ranged/board mechanics:** update `_drawGrid` / `_drawRangeBands` in `web/client/js/board.js` and `battlefield_wire()` in `web/server/protocol.py` if new map fields are needed.

Keep `web/server/` pure Python 3.12+ standard library and `web/client/` zero-build ES2022 modules.

## Commands

Run from `sim/`:

```bash
uv sync                       # install (or nothing: PYTHONPATH=src python3 -m stamina_engine ...)
uv run pytest                 # fast tests (under a minute)
uv run pytest -m slow         # full-count oracle parity and long differentials
uv run pytest tests/golden    # packet worked examples only
uv run mypy src
uv run ruff check src tests examples
uv run se suite parity --workers 8   # M1 parity report (lockstep with the oracle)
uv run se suite positioning --workers 8   # M2 grid scenarios across agent families
uv run se suite ranged --workers 8        # M3 archers on three maps, Table 5, F3 options
uv run se suite phase --workers 8         # M4 the full phase suite in the review's layouts
uv run se suite cores --workers 8         # M5 class cores and candidate abilities, off and on
uv run se suite objectives --workers 8    # O1 objective scenarios, pursuers kill v first
uv run se trace <scenario.toml> --trial N # one fight, with the board at each turn
uv run se play <scenario.toml> --as ID --log session.jsonl  # play one side yourself, timed
uv run se load <scenario.toml>            # decision load per round (or --session logs)
```

Run from the repo root:

```bash
python3 tools/check_rules.py                      # rules notes: links resolve, titles match, index reaches every note
python3 tools/check_rules.py --compile packet.md  # the whole packet as one Markdown file (gitignored)
python3 tools/check_rules.py --nav                # regenerate prev/next/up and Full Packet from the index

# Web arena checks & server (uses sim's virtualenv; pure stdlib at runtime)
PYTHONPATH=sim/src:. sim/.venv/bin/mypy --config-file sim/pyproject.toml --strict web/server
sim/.venv/bin/ruff check --config sim/pyproject.toml web/server web/tests
PYTHONPATH=sim/src:. sim/.venv/bin/pytest web/tests/
PYTHONPATH=sim/src:. python3 -m web.server --port 8000
```

## Git workflow

- Start every session with `git pull`. Design chats and other agents may push to this repo too.
- Ask the designer before your first push in a session, unless they've already said to push. Once you may push, commit in small steps and push when tests pass, so chats always see current code.
- Small, safe changes (scenarios, maps, builds, reports, bug fixes that keep tests green) can go straight to `main`. Changes to engine procedures or rule components go on a branch with a pull request.
- Experiments from design chats live on `exp/<topic>` branches or as plugin files beside a report, never in the baseline. Promote one to a real component (with tests and citations) only when the designer asks; delete rejected variants unless a published result needs them for parity.
- Rules and design doc changes come from the designer: write a decision into `rules/` or `design/` only once the designer has made it, and commit it only with their go-ahead. Update `rules/` in the same commit as the engine changes that implement a rules change.
- A packet version in progress lives on a `rules/v<version>` branch (for example `rules/v0.11.5`) until it's merged, so `main` can be behind the current rules.
- **Every commit that changes `rules/` adds a line to `rules/CHANGELOG.md` under Unreleased, in the same commit**, in the format at the top of that file. This includes the designer's own edits you commit for them.
  - If a change alters what a rule means, it goes under Rules, never Clarified.
  - If you don't know why a change was made, write *Why: not recorded.* and ask the designer; never invent a reason.
  - The `rules` workflow fails any push that changes `rules/` without touching the changelog. `[no changelog]` in a commit message skips it, for typo-only fixes.
- After adding, removing or reordering notes in the index, run `python3 tools/check_rules.py --nav` to regenerate the reading-order links.
- Rename or move a rules note only with every link and engine `cites` string that names it updated. `python3 tools/check_rules.py` and `uv run pytest tests/properties/test_traceability.py` catch misses.
- Keep `sim/docs/USAGE_FOR_CHATS.md` current whenever commands or install steps change.
- Tag each finished milestone (`m0`, `m1`…) so results can name the code that produced them.

## Working on milestones

Work one milestone at a time (M0–M5 in `sim/docs/ENGINE_PLAN.md`). Plan first, then build. A milestone is done only when its "Done when" gate passes. M0–M5 are merged and tagged (`m0`–`m5`). M5's gate still needs one human session, played by the designer (`se play`, then `se load --session`). The optional M6 (search auditor, replay viewer) is built only if agent quality or playtest review calls for it.

When a result looks like a design finding (a rule behaving differently than the packet intends), write it up in `sim/reports/` with the RuleSet digest, the assumption switches used, trial counts and confidence intervals, and stop to flag it. Don't fix the rules to make the numbers look better.

## The oracle

`sim/tests/oracle/sim.py` uses module-level globals (`STEP_SLOPE`, `BLOCK_SLOPE`, `CRIT_MODE`) as variant knobs. Tests that touch it must set them explicitly and restore them afterwards. Known quirks to reproduce under the `review-sim` preset, not in the default rules:

- Initiative ties go to the first-listed combatant (stable sort).
- Linear crit modes add their bonus even when nothing gets past armor.
- Duels and the 1v3 runs have no off-turn movement or opportunity attacks.
- The heavy-armor builds apply Strength penalties by hand in `make_fighter`.
