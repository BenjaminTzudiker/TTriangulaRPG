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
- `--data-dir web/rooms` — persist rooms as JSON files (`<room_id>.json`) so fights survive restarts and support async play-by-post (omit for in-memory only, or pass a directory).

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

See [DESIGN.md](DESIGN.md) for the wire protocol, MegaMek/MekHQ Match Spec contract, event-sourced replay model, Tactical vs. Tabletop Mode details, and **Section 6 (Maintainer Playbook)** on keeping `web/` and `stamina_engine.agents.protocol` in sync when `sim/` changes.
