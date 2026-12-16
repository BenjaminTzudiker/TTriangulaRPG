# TTriangulaRPG Web Playable Arena

A live multiplayer tactical combat arena powered directly by `stamina_engine` (`sim/`). Zero third-party Python or Node dependencies are required to run it.

## Quick Start

From the repository root (using `sim`'s Python 3.12+ interpreter, or any Python 3.12+):

```bash
sim/.venv/bin/python -m web.server --port 8000
```

Or without a virtualenv:

```bash
PYTHONPATH=sim/src:. python3 -m web.server --port 8000
```

Then open **http://127.0.0.1:8000** in your browser.

### Options

- `--host 0.0.0.0` — listen on all interfaces for LAN play.
- `--port 8000` — HTTP port (default `8000`).
- `--data-dir <path>` — directory for persisted custom characters, custom scenarios, and rooms (defaults to gitignored `web/.data/`).
- `--ephemeral` — run purely in-memory without reading or writing disk persistence.

### Character Creator, Scenario Creator & Tabletop Sandbox

Use the top navigation bar (**Play & Rooms** | **Character Creator** | **Scenario Creator**):

- **Tabletop Sandbox (`room_type: "tabletop"`):** Choose **Tabletop Sandbox** when creating a room (or click **Tabletop Sandbox →** from Scenario Creator) for a zero-rules-enforcement tabletop playtest simulator:
  - Freeform grid battlemap with drag-anywhere miniatures, **Tape-Measure Ruler (`M`)**, **Cover Sightlines (`C`)**, **`Alt+Click` Pings**, draggable **Manual Initiative Strip**, and manual **Round Counter**.
  - **Three Manual Stamina, HP &amp; Escalation Trackers** per character (no duplicate header bars and no auto-calculated numbers): **Physical Stamina Tokens** on a freeform drafting-paper mat (with 2D disc collision push-outward &amp; cursor-bunching physics, slightly diagonal lines-of-5 default/Tidy layout, 5 starter nameable/colorable/resizable boxes `Ready`, `Spent`, `Held`, `Returning`, `Injured`, marquee box-drag multi-select, and inline HP/Escalation pencil boxes), **Paperclips on Printed Number Lines** (Stamina, HP, and Escalation strips with physical bent-wire clips and zero auto-calculated readouts/bars), and a plain **Manual Numbers** sheet — plus a **Dark Desk / Light Paper** surface toggle and a floating hover preview card showing any hovered miniature/roster character's live physical tracker.
  - **Prefilled Character Sheet Reference** derived straight from `sim/` (zero combat math in JS): Perfect & Grazing Block tables (`MD×n`, `RD×n`, Prone totals when enabled, Monk Poised Guard), Escalation-0 Melee/Ranged/Thrown attack tables with precomputed modifiers and OA caps, Quick Action costs, Attributes, and Ability cards.
  - **Manual Dice Tray** displaying raw individual die faces only (`[7] [3] [8]`, no auto-sum) and a **Debounced Shared Game Log** that coalesces rapid drags/nudges cleanly and cancels net no-ops.
- **Character Creator (`/characters`):** Build characters across all 6 class cores (Fighter, Rogue, Barbarian, Monk, Wizard, Cleric), Tiers 1–6 + Classless abilities (ruleset-filtered), Keystones, active combat & utility spells, and `1/2/4/8` SP attributes with live `sim/`-backed EP/AP/SP budgets, prerequisite lock states, multi-loadout editor, derived character sheet with hover formula tooltips (including Mental Defense, Mental Armor, casting hands, and armor spell tax), optional **Ignore Budget (Sandbox / NPC)** mode, 1-click **Quick Test Duel**, and **JSON / TOML** import & export.
- **Scenario Creator (`/scenarios`):** Paint custom grid maps (walls, low cover, pillars, exits, objective zones, Shift+Drag rectangle fill, 50-step Undo/Redo, map templates), place & drag custom or built-in characters with dynamic loadout selection and default Human/AI seats, preview live canonical `sim/` **Cover** and **Range** overlays, configure O1 objectives (`hold`, `reach`, `escape`), export as self-contained **JSON**, canonical **TOML**, or CLI-ready **ZIP** bundles (`se trace` / `se play`), and launch straight into a live room via **Save & Launch Room →** or **Tabletop Sandbox →**.

### Multiplayer & Assigning Characters

- **Per-tab identity:** Each browser tab gets its own `sessionStorage` player ID, so you can test multi-player locally in two tabs (optionally pre-filling names via `?as=Alice` / `?as=Bob`), and refreshing a tab keeps your seats.
- **Assigning seats:** Create a room, click **Copy Link**, and share it. Joining players can set their callsign in the **You** field at the top of the left sidebar. From any character's seat dropdown, assign it to a specific player (`You (...)` or `Player: <Name>`), leave it shared (`Human (Shared / Anyone)`), or hand it to an AI preset — before or during combat.
- **Remote playtesting without a server:** Run locally and open a temporary HTTPS tunnel (or bind `--host 0.0.0.0` on a LAN):

```bash
# Cloudflare quick tunnel (no account needed)
cloudflared tunnel --url http://127.0.0.1:8000

# or Tailscale Funnel
tailscale funnel 8000
```

## Hotkeys

| Key | Action |
|---|---|
| `Click` reachable tile | Move along cheapest path |
| `Shift+Click` tiles | Plot exact custom movement path (then click destination or `Space`) |
| `Click` enemy in reach/range | Attack / Shoot (or click step pill to commit immediately) |
| `1`–`9`, `0` | Pick a character in a Dash Phase, or choose attack steps, aim steps, OA steps, or block option |
| `Space` | Universal Pass (incl. all your units in Dash Phase) / End Turn / Confirm Holds or Avoid / Stay / Decline |
| `A` / `S` / `D` / `U` / `H` | Attack / Shoot / Draw loadout / Use ability (incl. pre-block Second Wind) / Help |
| `Esc` | Back out of Dash character / cancel claim / clear custom movement path or draft holds |
| `Z` | Undo back to the previous human decision |
| `Alt` (hold) or `T` | Show all enemy threat zones |
| `WASD` / Arrows / Drag / Scroll | Pan & zoom map (`R` resets view) |
| `?` | Toggle hotkey reference |

## Exporting Playtest Data (`se load --session`)

At any time once a fight ends (or mid-fight), download the session log from the room header (**Export**) or via:

```bash
curl "http://127.0.0.1:8000/api/rooms/<room_id>/result?format=session" -o session.jsonl
cd sim && .venv/bin/se load --session ../session.jsonl
```

## Development & Maintaining Alongside `sim/`

Run type-checks, linting, and server tests from the repo root:

```bash
PYTHONPATH=sim/src:. sim/.venv/bin/mypy --config-file sim/pyproject.toml --strict web/server
sim/.venv/bin/ruff check --config sim/pyproject.toml web/server web/tests
PYTHONPATH=sim/src:. sim/.venv/bin/pytest web/tests/
```

See [DESIGN.md](DESIGN.md) for the wire protocol (`web/server/protocol.py`), MegaMek/MekHQ Match Spec contract, event-sourced replay model, Tactical vs. Tabletop Mode details, and **Section 6 (Maintainer Playbook)** on keeping `web/` in sync when `sim/` changes.
