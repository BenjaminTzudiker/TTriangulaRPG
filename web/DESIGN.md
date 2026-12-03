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
   - Past decisions replay directly from `RecordedAnswer` via `stamina_engine.agents.protocol.decode_answer` and `Broker` validation—no AI heuristic recomputation and no RNG drift.
   - At the first unanswered decision, replay stops with `_Await` and captures:
     - the pending `DecisionRequest`,
     - live per-combatant `Observation`s (respecting `information.stamina` hidden vs. public),
     - precomputed **0ms hover hints** for the deciding combatant,
     - the full typed `Event` log.
3. **What this gives for free:**
   - **Smart Undo (`Z`):** Pop back to the previous human decision (undoing intervening AI decisions) or rewind `N` steps.
   - **Crash-proof & async-friendly:** Rooms persist to JSONL on disk (`--data-dir`), survive server restarts, and work for both live voice sessions and async play-by-post.
   - **Live AI pacing & hot-swap seats:** Any combatant can be assigned to any human player or an AI agent (`tactical`, `npc` profile) before *or during* a fight. When an AI seat has priority, a room background timer advances one AI decision every `ai_delay_ms` (default 450 ms) so players watch moves, attacks, and rolls unfold instead of teleporting.
   - **Per-seat auto-pass for dash phases:** Optional `auto_pass_off_turn` automatically submits `pass` on off-turn dash windows (recorded in the answer log like any other decision, and still undoable) to eliminate click fatigue in multi-combatant fights.

## 3. Transport: HTTP REST + Server-Sent Events (SSE)

The server uses Python 3.12+ stdlib `ThreadingHTTPServer` with JSON REST endpoints for mutations and SSE (`EventSource`) for real-time state pushes:
- Zero third-party Python or Node dependencies to install or break.
- Built-in browser auto-reconnect and reverse-proxy/tunnel friendliness (Cloudflare Tunnel, Tailscale Funnel, LAN).
- Easy future upgrade path to FastAPI + WebSockets if needed, keeping the JSON payload shapes identical.

### Endpoints

| Method & Path | Purpose |
|---|---|
| `GET /api/catalog` | Library scenarios, maps, builds, ruleset presets (`v0.12.3` default), AI presets. |
| `GET /api/rooms` | Summary list of rooms. |
| `POST /api/rooms` | Create a room from a library scenario or inline Match Spec JSON. |
| `GET /api/rooms/{id}?player_id=P` | Full filtered room snapshot for player `P` (or spectator/GM if omitted). |
| `GET /api/rooms/{id}/stream?player_id=P` | SSE stream pushing `snapshot` events on join and every room change. |
| `POST /api/rooms/{id}/join` | Register or rename a player (`player_id`, `name`). |
| `POST /api/rooms/{id}/seat` | Assign a combatant seat (`combatant_id`, `controller: "human" \| "ai"`, `player_id`, `ai_agent`, `auto_pass_off_turn`). |
| `POST /api/rooms/{id}/start` | Transition room from `lobby` to `active` and compute the first decision. |
| `POST /api/rooms/{id}/answer` | Submit one structured answer or an atomic `batch` (e.g. `[attack, steps]`), plus optional `seconds`. |
| `POST /api/rooms/{id}/undo` | Rewind to the previous human decision (`mode: "human"` or `"step"`). |
| `POST /api/rooms/{id}/settings` | Update `ai_delay_ms` or room flags. |
| `GET /api/rooms/{id}/result` | Structured Match Result JSON (`?format=session` returns `session.jsonl`). |

## 4. Structured Wire Protocol (`stamina_engine.agents.protocol`)

All 11 decision kinds from `wire.py` use structured JSON answers validated through `Broker`:

| Kind | Structured Answer Payload |
|---|---|
| `turn` | `{"action": "attack", "target": id}` \| `{"action": "shoot", "target": id}` \| `{"action": "move", "path": [[x,y], ...]}` (or `"dest": [x,y]` for cheapest path) \| `{"action": "draw", "loadout": name}` \| `{"action": "ability", "name": name}` \| `{"action": "help", "target": id}` \| `{"action": "flee"}` \| `{"action": "surrender"}` \| `{"action": "end"}` |
| `steps` | `{"steps": k}` (`0` withdraws) |
| `aim` | `{"aims": k}` |
| `blocks` | `{"perfect": p, "grazing": g}` |
| `off_turn` | `{"action": "move", "path": [...]}` (or `"dest": [x,y]`) \| `{"action": "draw", "loadout": name}` \| `{"action": "ability", "name": name}` \| `{"action": "attack", "target": id}` \| `{"action": "shoot", "target": id}` \| `{"action": "pass"}` |
| `holds` | `{"tokens": {"enemy_id": n, ...}}` |
| `avoid` | `{"enemies": ["enemy_id", ...]}` |
| `take_oa` | `{"weapon": "main" \| "off_hand", "steps": k}` (`steps: 0` declines) |
| `react` | `{"action": "move", "path": [...]}` (or `"dest": [x,y]`) \| `{"action": "pass"}` |
| `react_draw` | `{"action": "draw", "loadout": name}` \| `{"action": "pass"}` |
| `ability` | `{"action": "use", "name": name}` \| `{"action": "pass"}` |

### 0ms Hover Hints (Bundled per Decision)

Each pending decision includes a `hints` object precomputed in Python so client hover previews run locally at 60fps:
- `threat_map`: `{"x,y": ["enemy_id", ...]}` — every square threatened by each active enemy of the decider.
- `all_threats`: `{"combatant_id": [[x,y], ...]}` — every active combatant's threatened squares (for `Alt`/hover inspection).
- `cheapest_paths`: `{"x,y": [[x1,y1], ...]}` — cheapest legal path to each reachable destination in `MoveOptions`.
- `block_frontier`: `[{"perfect": p, "grazing": g, "cost": c, "injury": i, "down": bool}, ...]` — Pareto-optimal block choices for `BlocksRequest`.
- `avoid_costs`: per-enemy base + held cost and subset cost helper data for `AvoidOA`.
- `attack_quotes`: for `TurnCommand` targets, precomputed `1..max` step costs so hovering/selecting an enemy lets the player commit in one gesture (`attack` + `steps` batch).
- `shot_previews`: for `TurnCommand` shot targets, range band, cover level, required aims, and aim quotes.

## 5. UX Modes & Hotkeys

### Hotkeys (Starsector-Inspired)
Active whenever focus is not in a text input:
- **Camera:** Drag canvas or `WASD` / Arrow keys to pan, scroll wheel to zoom, `R` to fit map.
- **Overlays:** Hold `Alt` (or press `T`) to toggle enemy threat zones; `?` for hotkey overlay; `Z` to undo.
- **Turn actions:** `A` Attack, `S` Shoot, `M` Move mode, `D` Draw loadout, `U` Ability, `H` Help dying, `E` End turn.
- **Prompts & Confirmations:** `1`–`9` (and `0` for withdraw/decline) select steps, aims, block options, or targets; `Enter` confirms multi-part prompts (`holds`, `avoid`, custom blocks); `Space` passes / stays / declines; `Esc` cancels sub-mode or waypoint path.
- **Custom paths:** Click any reachable square for the cheapest path, or `Shift+Click` squares to plot an exact waypoint path around reach weapons.

### Tactical Mode vs. Tabletop (Skeuomorphic) Mode
A top-bar toggle switches client presentation over the exact same rules engine:
- **Tactical Mode (default):** Full hover paths, OA warnings, threat shading, precomputed block frontier table, one-click step pills, and hotkeys.
- **Tabletop Mode (playtest diagnostic):**
  - Hides the auto-solved block frontier (player dials `Perfect` and `Grazing` counters manually against raw damage/defense/armor numbers).
  - Hides automatic OA threat shading (you read reach off the grid yourself).
  - Renders draggable physical **stamina chips** during `HoldRequest` so you drag chips directly from your ready stack onto enemy tokens on the board (and visualize Ready / Held / Returning stacks tactilely).
  - Decision times (`seconds`) are recorded either way so `se load --session` can compare cognitive load between assisted digital play and tabletop-like ergonomics.

## 6. Roadmap / Open Questions for Later Phases

- **Scenario Generator & Build Editor:** Browser UI backed by `stamina_engine.model.build.validate` and `derive` to construct custom builds, paint ASCII maps, and save reusable Match Specs.
- **Campaign Integration (MekHQ boundary):** Add optional starting HP/stamina/status overrides on `CombatantSpec` so multi-fight adventuring days carry wounds across rooms.
- **Client Evolution:** If pursued as a standalone game, migrate `web/client/` to TypeScript + PixiJS/WebGL (or Godot), package offline single-player with Tauri + embedded Python or Pyodide, and optionally fork a digital-only `RuleSet` (e.g., exploring shelved ideas like hard flux or secret opening stances).
