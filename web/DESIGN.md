# Web Playable Arena — Architecture & Protocol Design

This document defines the architecture, wire protocol, UX principles, and future boundaries for the multiplayer web front end (`web/`) built on top of `stamina_engine` (`sim/`).

## 1. Design Principles & Layer Separation (MegaMek / MekHQ Model)

The playable arena follows a strict three-layer split so combat rules, interactive play, and future campaign/scenario tools evolve independently without duplicating game math:

```text
sim/ (stamina_engine)        Authoritative combat rules, Pricing, StateOps, AI agents, grid geometry.
        ^                    Pure Python 3.12 stdlib; zero web dependencies.
        |
web/server/                  Multiplayer room server (pure stdlib HTTP + SSE).
        ^                    Accepts a Match Spec -> drives Battle -> emits Match Result + session.jsonl.
        |
web/client/                  Snappy 60fps HTML5 Canvas battlefield + thin HUD + modal hotkeys.
                             Zero-build ES2022 modules (clean migration path to TS/PixiJS/Tauri later).
```

- **Single source of truth:** `web/client/` never implements stamina formulas, cover math, path legality, or damage resolution. Every legal option, price quote, path, and threat cell comes from `stamina_engine`.
- **External tool boundary (future Scenario Generator / Campaign Tracker):**
  - **Input (`Match Spec`):** `POST /api/rooms` accepts either a built-in library scenario name (with optional `ruleset` preset and `seed`) *or* an inline JSON Match Spec (map text/name, combatants with builds/loadouts/spawns, ruleset, objectives, round cap, seed).
  - **Output (`Match Result`):** `GET /api/rooms/{id}/result` returns final winner, reason, rounds, per-combatant surviving HP/status/shock/position, event log, full answer replay log, and `?format=session` exports `session.jsonl` directly readable by `se load --session`.

## 2. Server Execution Model: Event-Sourced Deterministic Replay

`stamina_engine` procedures use plain synchronous recursion (`ENGINE_PLAN.md`: "plain calls, not coroutines"). Rather than rewriting every procedure into generators, `web/server/match.py` generalizes the deterministic replay pattern from `stamina_engine.experiments.step`:

1. A room stores its immutable setup (`scenario`, `seed`, `ruleset`) and an append-only list of `RecordedAnswer` entries covering **every** resolved decision—both human and AI:
   ```json
   {"who": "fighter", "kind": "turn", "answer": {"action": "attack", "target": "npc0"}, "by_ai": false, "seconds": 3.4}
   ```
2. On any state change (human answer, AI step, undo, reconnect), the room replays `battle.run()` from `seed`:
   - Past decisions replay directly from `RecordedAnswer` via `web.server.protocol.decode_answer` and `Broker` validation—no AI heuristic recomputation and no RNG drift.
   - At the first unanswered decision, replay stops with `_Await` and captures:
     - the pending `DecisionRequest`,
     - live per-combatant `Observation`s (respecting `information.stamina` hidden vs. public),
     - precomputed **0ms hover hints** for the deciding combatant,
     - the full typed `Event` log.
3. **What this gives for free:**
   - **Smart Undo (`Z`):** Pop back to the previous non-auto human decision (undoing intervening AI and auto-passed decisions) or rewind one step (`mode: "step"`). After undo, if an AI seat has priority, `ai_paused` stays `true` until the player resumes (`Space` / `Step Now`).
   - **Crash-proof & async-friendly:** Rooms persist as atomic JSON files (`<room_id>.json`) on disk (`--data-dir`), survive server restarts, and work for both live voice sessions and async play-by-post.
   - **Live AI pacing & hot-swap seats:** Any combatant can be assigned to a specific player (`player_id`), left as shared human (`player_id: null`), or assigned to an AI agent (`tactical`, `npc` profile) before *or during* a fight. When an AI seat has priority, a room background timer advances one visible AI beat every `ai_delay_ms` (default 450 ms); silent AI bookkeeping/no-ops (`pass`, `end`, empty `holds`/`avoid`, 0-step OA) fast-forward at 0 ms so turns feel crisp instead of sluggish, and attack/shot declarations pair immediately with their `steps`/`aim` roll.
   - **Consolidated human prompts:** Pure throwaway lookaheads (`_lookahead_locked`) collapse repetitive prompts without altering engine state:
     - `_consolidated_defense_locked`: bundles pre-block `react_draw` and `before_blocks` abilities (e.g., `Second Wind`, `Poised Guard`) directly above the upcoming `block_frontier` so defenders choose in one menu (clicking a block option submits `[pass..., blocks]` atomically).
     - `_off_turn_squad_locked`: groups consecutive combatants owned by the same player during a dash phase, enabling unit-tab switching and one-click `Pass All` (`Shift+Space`).
   - **Per-seat auto-pass for dash phases:** Optional `auto_pass_off_turn` automatically submits `pass` on off-turn dash windows (recorded with `auto: true` in the answer log, and skipped over cleanly by human undo).

## 3. Transport & Multiplayer Identity: HTTP REST + Server-Sent Events (SSE)

The server uses Python 3.12+ stdlib `ThreadingHTTPServer` with JSON REST endpoints for mutations and SSE (`EventSource`, with `close_connection = True` on the handler) for real-time state pushes:
- Zero third-party Python or Node dependencies to install or break.
- Built-in browser auto-reconnect and reverse-proxy/tunnel friendliness (Cloudflare Tunnel, Tailscale Funnel, LAN).
- **Per-tab player identity:** `web/client/js/api.js` stores `tt_player_id` and `tt_player_name` in `sessionStorage` (NOT `localStorage`) so each browser tab/window has its own distinct `player_id` (enabling local multi-tab testing and preventing shared-profile collisions) while page reloads preserve identity and claimed seats. Optional `?as=<Name>` query param seeds a tab's initial callsign, and players can rename themselves live in the arena sidebar.
- **Exclusive seat control:** Server-side `_can_control_locked(player_id, combatant_id)` enforces that a human seat with `player_id != null` accepts answers only from that player (`403` otherwise); `player_id == null` is shared/hotseat. Each player's snapshot (`GET /api/rooms/{id}` and SSE stream) is filtered for their `player_id` (`can_act`, `consolidated_defense`, `off_turn_squad`, and hidden-stamina visibility when applicable).

### Endpoints

| Method & Path | Purpose |
|---|---|
| `GET /api/catalog` | Library + custom scenarios, custom characters, maps, builds, rulesets, AI presets. |
| `GET /api/builder/schema?ruleset=...` | Authoritative `sim/` equipment, cores, 4 class trees (27 abilities), budgets, and normalized maps. |
| `GET/POST/PUT/DELETE /api/characters[/{id}]` | CRUD for persisted custom characters (`web/.data/characters/*.json`). |
| `POST /api/characters/preview` | Live `sim/` EP/AP budget, tree prereq states, tactical warnings, and derived per-loadout sheets. |
| `GET /api/characters/{id}/export?format=json\|toml` | Export character JSON or canonical `sim/` build TOML (`POST /api/characters/import` imports either). |
| `GET/POST/PUT/DELETE /api/scenarios[/{id}]` | CRUD for persisted custom scenarios (`web/.data/scenarios/*.json`). |
| `POST /api/scenarios/preview` & `/cover` | Live `sim/` scenario validation, derived combatant cards, and stateless cover inspection overlay. |
| `GET /api/scenarios/{id}/export?format=json\|toml\|zip` | Export self-contained JSON (with bundled custom characters), TOML, or CLI-ready ZIP (`POST /api/scenarios/import` imports JSON/TOML). |
| `GET /api/rooms/{id}/spec` | Export a room's normalized scenario spec for "Open in Scenario Creator". |
| `GET /api/rooms` | Summary list of rooms. |
| `POST /api/rooms` | Create a room from a library scenario or inline Match Spec JSON (`room_type: "tactical" \| "tabletop"`). |
| `GET /api/rooms/{id}?player_id=P` | Full filtered room snapshot for player `P` (or spectator/GM if `?gm=1` / omitted). |
| `GET /api/rooms/{id}/stream?player_id=P` | SSE stream pushing `snapshot` events on join and every room revision. |
| `POST /api/rooms/{id}/join` | Register or rename a player (`player_id`, `name`). |
| `POST /api/rooms/{id}/seat` | Assign a combatant seat (`combatant_id`, `controller: "human" \| "ai"`, `claim: true`, `assign_player_id`, `release: true`, `ai_agent`, `auto_pass_off_turn`). |
| `POST /api/rooms/{id}/start` | Transition tactical room from `lobby` to `active` and compute the first decision. |
| `POST /api/rooms/{id}/answer` | Submit one structured answer or an atomic `batch` (e.g., `[attack, steps]` or `[pass, blocks]`), plus optional `seconds`. |
| `POST /api/rooms/{id}/dash` | Freeform Dash Phase intents (`action: "pass" \| "claim" \| "unclaim" \| "act"`, `who`, `answer`, `seconds`) with initiative tiebreaking. |
| `POST /api/rooms/{id}/tabletop` | Apply a rules-free Tabletop Sandbox mutation (`move_unit`, `set_hp`, `set_escalation`, `toggle_condition`, `set_loadout`, `set_tracker_mode`, `tokens_*`, `boxes_*`, `clip_*`, `paperclips_settings`, `numbers_update`, `roll_dice`, `post_note`, `set_round`, `set_turn`, `set_initiative`, `add_unit`, `remove_unit`, `ping`, `undo`). |
| `POST /api/rooms/{id}/undo` | Rewind to the previous human decision (`mode: "human"` or `"step"`) or undo the last tabletop snapshot. |
| `POST /api/rooms/{id}/step_ai` | Advance one visible AI beat immediately and resume paused AI pacing. |
| `POST /api/rooms/{id}/settings` | Update `ai_delay_ms`. |
| `GET /api/rooms/{id}/result` | Structured Match Result JSON (`?format=session` returns `session.jsonl`). |

## 4. Structured Wire Protocol (`web.server.protocol`)

All 12 decision kinds from `wire.py` use structured JSON answers validated through `Broker`:

| Kind | Structured Answer Payload |
|---|---|
| `turn` | `{"action": "attack", "target": id}` \| `{"action": "shoot", "target": id}` \| `{"action": "move", "path": [[x,y], ...], "drop_prone"?: bool}` (or `"dest": [x,y]`) \| `{"action": "drop_prone"}` \| `{"action": "stand_up"}` \| `{"action": "draw", "loadout": name}` \| `{"action": "ability", "name": name}` \| `{"action": "help", "target": id}` \| `{"action": "flee"}` \| `{"action": "surrender"}` \| `{"action": "end"}` |
| `steps` | `{"steps": k, "sweep_cells"?: [[x,y], ...]}` (`0` withdraws) |
| `aim` | `{"aims": k, "use_hold"?: bool}` |
| `blocks` | `{"perfect": p, "grazing": g}` |
| `off_turn` | `{"action": "move", "path": [...]}` (or `"dest": [x,y]`) \| `{"action": "drop_prone"}` \| `{"action": "stand_up"}` \| `{"action": "draw", "loadout": name}` \| `{"action": "ability", "name": name}` \| `{"action": "attack", "target": id}` \| `{"action": "shoot", "target": id}` \| `{"action": "hold", "tokens": {...}, "reach"?: n}` \| `{"action": "pass"}` |
| `holds` | `{"tokens": {"enemy_id": n, ...}, "reach"?: n}` |
| `avoid` | `{"enemies": ["enemy_id", ...], "hp_pay"?: n}` |
| `take_oa` | `{"weapon": "main" \| "off_hand" \| "unarmed", "steps": k}` (`steps: 0` declines) |
| `react` | `{"action": "move", "path": [...]}` (or `"dest": [x,y]`) \| `{"action": "drop_prone"}` \| `{"action": "stand_up"}` \| `{"action": "pass"}` |
| `react_draw` | `{"action": "draw", "loadout": name}` \| `{"action": "pass"}` |
| `ability` | `{"action": "use", "name": name}` \| `{"action": "pass"}` |
| `force_move` | `{"action": "force_move", "dest": [x, y]}` \| `{"action": "pass"}` |

### Combatant Cards, Abilities & Rule-Accurate Tooltips

`combatant_card(view, shock=..., rules=..., table=..., skip_next_recovery=..., opportunist_used=..., press_wound_used=...)` extends `wire.view` with:
- Full uninjured `stamina_max_full` (so injured stamina bars show a red-hatched lost-capacity region rather than silently rescaling), recovery, loadouts, weapon damage/reach/band width, shield, attributes, and `shock`.
- `ability_cards`: resolved abilities for the active `RuleSet`'s `core_abilities_mode()` (`in_fight` vs. `strain` vs. `off`), with live spent/status notes.
- `explanations`: structured mouseover tooltip entries (`{title, summary, lines}`) for `build`, `hp`, `stamina`, `melee_defense`, `ranged_defense`, `armor`, `movement`, `recovery`, `escalation`, `holds`, `weapon`, `off_hand`, `shield`, and `ability:<id>` — all derived from the active `RuleSet` and equipment table.

### 0ms Hover Hints (Bundled per Decision)

Each pending decision includes a `hints` object precomputed in Python (`decision_hints()`) so client hover previews run locally at 60fps:
- `threat_map` & `all_threats`: enemy threat map (`"x,y": ["enemy_id", ...]`) and per-combatant threatened squares.
- `cheapest_paths`: `"x,y": [[x1,y1], ...]` cheapest legal path to each reachable destination in `MoveOptions`.
- `block_frontier`: Pareto-optimal `[{"perfect", "grazing", "cost", "injury", "stamina_after", "hp_after", "down"}, ...]` choices for `BlocksRequest`.
- `avoid_costs`: per-enemy base + held cost and `all_total` / `allows_debt` for `AvoidOA`.
- `attack_quotes` & `step_damage`: precomputed step costs and exact `(min, max, avg, crit_pct)` damage distributions via `stamina_engine.analysis.dist`.
- `shot_previews` & `aim_damage`: distance, range band, cover level, required aims, penalty, and exact ranged damage distributions via `stamina_engine.analysis.ranged`.
- `oa_damage`: per-weapon-slot OA step damage summaries for `TakeOA`.

## 5. UX Modes & Hotkeys

### Hotkeys (Starsector-Inspired)
Active whenever focus is not in an `<input>`, `<textarea>`, or `<select>` (`hotkeys.js:isTypingTarget`):
- **Camera:** Drag canvas or `WASD` / Arrow keys to pan, scroll wheel to zoom, `R` to fit map.
- **Overlays:** Hold `Alt` (or press `T`) to toggle enemy threat zones; `?` for hotkey overlay; `Z` to undo.
- **Universal completion / pass:** `Space` passes all your characters in a Dash Phase (or passes an active unit), ends turn, passes reaction/ability windows, confirms draft paths/holds/avoidance, withdraws/declines, starts the lobby, or resumes paused AI.
- **Dash Phase character picker:** `1`–`9` (or clicking one of your units on the map) selects/claims that character to dash/act in a freeform Dash Phase; `Esc` backs out of the selected character or cancels a pending claim.
- **Turn & pre-block actions:** `A` Attack, `S` Shoot, `D` Draw loadout (incl. pre-block reaction draw), `U` Use ability (incl. pre-block `Second Wind`), `H` Help dying.
- **Numeric selection:** `1`–`9` (and `0` for withdraw/decline) select steps, aims, block frontier options, or OA steps.
- **Custom paths & cancellation:** Click any reachable square for the cheapest path, `Shift+Click` squares to plot an exact waypoint path around reach weapons, and `Esc` to clear draft paths or draft holds.

### Rules-Enforced Arena Assists vs. Tabletop Sandbox Rooms
There are two distinct room types (`room_type: "tactical"` vs. `room_type: "tabletop"`):
- **Rules-Enforced Arena (`web/server/match.py`, `board.js`, `hud.js`)** — deterministic `stamina_engine` combat with an in-arena top-bar **Assists** toggle (`Assists: Full` vs. `Assists: Minimal`):
  - **Assists: Full (default):** Full hover paths, OA warnings, threat shading, subtle ranged band rings, precomputed block frontier table, hover stamina-spend / HP-loss bar shading, one-click step pills, and hotkeys.
  - **Assists: Minimal:** Hides the auto-solved block frontier and automatic OA threat shading, and renders draggable hold chips during `HoldRequest` while keeping full engine enforcement and `se load --session` timings.
- **Tabletop Sandbox (`web/server/tabletop.py`, `protocol.py:tabletop_sheet()`, `tabletop_view.js`, `tabletop_board.js`, `tabletop_trackers.js`, `tabletop_sheet.js`)** — completely rules-free manual tabletop playtesting:
  - Enforces zero combat rules (no auto-clamping, no auto-stamina deduction, no movement legality checks).
  - Precomputes printed-style Character Sheet reference tables directly from `sim/` (`tabletop_sheet()`: Escalation-0 melee/ranged/thrown tables, Perfect & Grazing Block tables, Monk Poised Guard, quick-action costs, attributes, and abilities) so JS never duplicates combat math.
  - Provides 3 manual Stamina/HP/Escalation trackers per character (**Token Paper Mat** with 2D disc push-outward &amp; cursor-bunching physics, diagonal lines-of-5 layout, 5 starter boxes `Ready`/`Spent`/`Held`/`Returning`/`Injured` + custom boxes + inline HP/Esc pencil boxes; **Paperclips on Printed Number Lines** for Stamina, HP, and Escalation with zero auto-calculated clip values/deltas/fills; **Manual Numbers** 3×2 sheet), floating **Hover Character Tracker Preview** on battlemap miniatures, roster cards, and initiative pills (replacing digital HP badges), a **Manual Dice Tray** showing individual die values only, 50-step Undo, atomic JSON persistence, and a **Debounced Shared Game Log** (`_log_debounced_locked`, 1.5s coalesce window, auto-cancelling net no-ops).

## 6. Updating the Web UI Alongside Engine & Rules Changes (Maintainer Playbook)

Use this checklist whenever you modify `sim/` so `web/` stays accurate and green.

### What Works Automatically (Usually No `web/` Code Changes Needed)
- Changing numeric parameters on existing `RuleSet` components (e.g., tweaking `hp_base`, `stamina_base`, weapon dice/costs in equipment tables, map layouts, builds, or scenarios) — `Pricing`, `derive`, `analysis`, and `catalog.py` pick these up dynamically.
- Adding new library scenarios (`sim/src/stamina_engine/data/scenarios/*.toml`), maps (`data/maps/*.txt`), or builds (`data/builds/*.toml`) — `catalog.py` discovers them on startup.
- Adding a new experimental `RuleSet` preset — `list_rulesets()` automatically includes everything in `PRESETS`.

### Change-to-Files Mapping (When Explicit Updates ARE Needed)

| Engine / Rules Change | Files & Functions to Update |
|---|---|
| **New `BASELINE` preset** (`rules/ruleset.py`) | 1. `web/server/catalog.py`: bump `PREFERRED_RULESETS` if needed (it already uses `BASELINE`).<br>2. `web/tests/test_server.py`: update `assert cat["baseline_ruleset"] == ...`. |
| **New or changed `DecisionRequest` / `Answer` type** (`agents/decisions.py`, `agents/wire.py`, `agents/broker.py`) | 1. `web/server/protocol.py`: update `decision_hints()`, `encode_answer()`, `decode_answer()`, and `web/tests/test_protocol.py`.<br>2. `web/server/match.py`: update `_AGENT_METHODS`, `_is_silent_ai()`, `_compute_ai_encoded_locked()`, and (if it is a pre-block or dash-phase prompt) `_consolidated_defense_locked()` / `_inspect_dash_subround_locked()`.<br>3. `web/client/js/hud.js`: render controls in `renderCommandDeck()` with `data-preview-stam` / `data-preview-hp` attributes where applicable.<br>4. `web/client/js/hotkeys.js`, `main.js`, `board.js`: bind `Space`/number/letter shortcuts and any click-on-board targets. |
| **New `Event` dataclass** (`engine/events.py`) | 1. `web/server/match.py`: add a concise entry in `_event_summary()`.<br>2. Optional: `web/client/js/hud.js` (`renderCombatLog` line class / compact filter), `main.js` (`playEventAudio`), `board.js` (`_spawnEventEffects` / `_drawEffects`). |
| **New ability or class core** (`abilities/cores.py`, `abilities/candidates.py`, `abilities/framework.py`) | 1. `web/server/protocol.py`: add display name, timing/cost/rule breakdown, and any spent/recharging status to `_ability_details()`.<br>2. If the ability tracks per-combatant state on `CombatantState` (like `skip_next_recovery`, `opportunist_used`, `press_wound_used`), pass it from `web/server/match.py:_combatants_view_locked()` into `combatant_card()`.<br>3. `web/client/js/hud.js`: add a concise phrase in `ABILITY_NOTES` for command-deck buttons. |
| **Changed stat derivation or rule semantics** (defenses, armor penalties, dash costs, HP/stamina, recovery, escalation reset, weapon damage/crit/bands, holds, OA caps) | 1. `web/server/protocol.py`: update `combatant_explanations()` (and `_attack_quotes_hint` / `_shot_previews_hint` / `block_frontier` if signature or semantics changed). **Always branch on `RuleSet` component attributes/methods** (e.g., `rules.off_turn.unified()`, `rules.ranged.uses_band_width()`, `rules.resources.core_abilities_mode()`) so earlier presets (`v0.9`, `v0.10.0`, etc.) still display accurate tooltips.<br>2. Update assertions in `web/tests/test_protocol.py`. |
| **New or changed stateful AI planner** (`agents/scripted.py`, `agents/tactical.py`) | Check `web/server/match.py`: `_ReplayAgent._handle()` warm-syncs `turn_command` and `off_turn_move` across the current round (`warm_from_round`) so multi-step planners keep internal state (`_pending`, `_plan`, `_acted_round`), and `_compute_ai_encoded_locked()` catches `ConfigError` on mid-attack human→AI handoffs. Extend these if a new AI keeps cross-call state across other decision kinds. |
| **New terrain kind or map/ranged overlay** (`grid/battlefield.py`, `rules/components/ranged.py`) | 1. `web/server/protocol.py`: verify `battlefield_wire()` and `combatant_card()` expose any new terrain/weapon fields.<br>2. `web/client/js/board.js`: update `_drawGrid()` (terrain tiles) and `_drawRangeBands()` / `_drawThreats()` as needed. |
| **New AI preset or NPC profile** (`data/profiles/*.toml`) | Add an entry to `AI_PRESETS` in `web/server/catalog.py` so players can pick it from seat dropdowns. |

### Non-Obvious Invariants & Pitfalls to Preserve

1. **Zero game math in JS; zero third-party deps in Python:** Never re-implement stamina pricing, cover checks, range penalties, or damage math in `web/client/js/`. Compute them in `protocol.py` using `Pricing` and `analysis/`. Keep `web/server/` 100% Python 3.12+ stdlib and `web/client/` zero-build ES2022.
2. **Never invoke a stateful AI agent twice for one decision:** In `web/server/match.py`, paced AI peeks the next decision to decide whether it is silent (`_is_silent_ai`) or needs a timer beat, then caches it in `self._staged_ai`. Calling `ai_agent.turn_command()` a second time on the timer tick mutates `_plan` and silently drops the AI's move/attack. Always go through `_take_or_compute_ai_locked()`.
3. **Never let room mutations orphan an active AI timer:** AI timers key off `_ai_gen` (NOT `self.revision`). Any room mutation (`join`, `update_settings`, `update_seat`) must keep or reschedule timers via `_ensure_ai_scheduled_locked()`.
4. **Lookaheads must be pure:** `_lookahead_locked()` builds a fresh throwaway replay battle with appended answers and never mutates `self.answers`, `self._battle`, or `self._pending`.
5. **Keep `#command-deck` stable during hover previews:** Hovering a button or tile calls `actions.setHoverPreview()`, which updates ONLY the Canvas and `#roster-list` (`redrawRosterOnly()`). Never call full `redraw()` on hover — rebuilding `#command-deck` DOM on `mouseenter` swallows clicks!
6. **Keep editable inputs outside innerHTML-replaced panels:** Elements users type into (such as `#arena-name-input`) live in static `index.html` outside `#roster-list` so incoming SSE snapshots never steal focus. All hotkeys must remain gated by `hotkeys.js:isTypingTarget()`.
7. **Keep player IDs per-tab (`sessionStorage`):** Never move `tt_player_id` back to `localStorage`, or two tabs on the same browser will share one identity and both control the same seats.

### Verification Checklist

Run from the repository root (or `sim/` for `sim` tests):

```bash
# 1. Engine + protocol checks
cd sim && .venv/bin/mypy src && .venv/bin/ruff check src tests examples && .venv/bin/pytest -q

# 2. Web server checks (from repo root)
PYTHONPATH=sim/src:. sim/.venv/bin/mypy --config-file sim/pyproject.toml --strict web/server
sim/.venv/bin/ruff check --config sim/pyproject.toml web/server web/tests
PYTHONPATH=sim/src:. sim/.venv/bin/pytest -q web/tests/
```

When changing client JS/CSS, sheet tooltips, or seat/multiplayer flows, also smoke-test in a live browser:
1. Start a temporary server on a free port: `PYTHONPATH=sim/src:. sim/.venv/bin/python -m web.server --host 127.0.0.1 --port 8767 --quiet`.
2. Open `http://127.0.0.1:8767/?as=Alice`, create a room, check console for 0 errors, hover sheet stats/weapons/abilities to verify `#sheet-tooltip`, and play through at least one attack + block + hold + AI turn.
3. For multiplayer changes, open `/room/<id>?as=Bob` in a second tab, verify `2 players`, reassign one character to `Player: Bob`, start the battle, and confirm exclusive `can_act` vs. `Waiting for ...` between the two tabs.

## 7. Roadmap / Open Questions for Later Phases

- **Scenario Generator & Build Editor:** Browser UI backed by `stamina_engine.model.build.validate` and `derive` to construct custom builds, paint ASCII maps, and save reusable Match Specs.
- **Campaign Integration (MekHQ boundary):** Add optional starting HP/stamina/status overrides on `CombatantSpec` so multi-fight adventuring days carry wounds across rooms.
- **Client Evolution:** If pursued as a standalone game, migrate `web/client/` to TypeScript + PixiJS/WebGL (or Godot), package offline single-player with Tauri + embedded Python or Pyodide, and optionally fork a digital-only `RuleSet` (e.g., exploring shelved ideas like hard flux or secret opening stances).
