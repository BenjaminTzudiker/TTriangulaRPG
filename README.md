# TTriangulaRPG

A tactical fantasy tabletop RPG in active playtesting (currently **Playtest Packet 0.13.4**), built around a regenerating **stamina** system—together with a deterministic Python rules simulator and a playable multiplayer web arena.

## What the Game Is

Stamina isn't a resource you spend to enhance your defense—it *is* your defense. Attacking, blocking, moving between turns, and reacting all draw on one regenerating pool, and when it runs out you can no longer protect yourself—and you might just die. Most of the tactical depth comes from that one resource, not from arithmetic or piles of options.

- **One pool, and everything stretches it.** Each action costs more the more you've already done since your last recovery, so stamina tracks how much attention you have left as well as how tired you are. Pressing hard leaves you short for what comes back at you; pressure only works if it outpaces your opponent's recovery.
- **Danger comes from pressure more than dice.** Attackers commit and pay for their steps before rolling; defenders see the total before deciding how to block. A fresh character can usually answer a bad roll, so the fatal hit tends to land on someone who's been worn down or caught overcommitted—and with HP this small, one hit can end the fight.
- **No rest-recovery ability budgets—injuries are what carry forward.** Rather than rationing daily or per-rest ability uses like 5e, combat runs on stamina that regenerates every turn. What carries between fights are real injuries. Because defenders have real agency over whether they take damage in the first place, slower, narratively plausible recovery feels fair instead of punishing.
- **Positioning never pauses.** Dash phases between turns, reach, cover, and opportunity attacks keep spacing live all round, and moving off your turn draws on the same pool. Holds let you lock up stamina to pin an enemy, so a won position can be closed out instead of chased.
- **Plausible, human-scale, character-first.** Every mechanic should be something that could actually happen, departing from realism only on purpose and in favor of the characters' awareness and agency. Attributes stay human-scale, and combat attributes and out-of-combat skills use separate currencies so you never have to trade concept for effectiveness. Outside combat, the rules stay light.

## Repository Layout

| Directory | Contents |
|---|---|
| [`rules/`](rules/) | Authoritative rules text (one Obsidian note per rule, starting at [`rules/Playtest Packet.md`](rules/Playtest%20Packet.md) and [`rules/CHANGELOG.md`](rules/CHANGELOG.md)). See [`rules/README.md`](rules/README.md) for layout and Obsidian setup. |
| [`sim/`](sim/) | Pure-stdlib Python 3.12 rules engine (`stamina_engine`) and CLI (`se`) for exact probability tables, grid combat simulations, paired rule-variant comparisons, fight traces, and terminal playtests. See [`sim/docs/ENGINE_PLAN.md`](sim/docs/ENGINE_PLAN.md) and [`sim/docs/USAGE_FOR_CHATS.md`](sim/docs/USAGE_FOR_CHATS.md). |
| [`web/`](web/) | Zero-build, zero-dependency multiplayer web UI layered directly over `sim/`: a rules-enforced tactical combat arena, a **Character Creator**, and a **Scenario Creator**. See [`web/README.md`](web/README.md) and [`web/DESIGN.md`](web/DESIGN.md). |
| [`design/`](design/) | Supporting design notes, reconciliation ledger, and review fix-order tracker. |
| [`tools/`](tools/) | Rules link/structure checker, navigation generator, and single-file packet compiler (`tools/check_rules.py`). |
| [`archive/`](archive/) | Frozen historical reviews and design records. |

## Quick Start

### 1. Read the Rules

- **In Obsidian:** Open the repository root as a vault and start at [`rules/Playtest Packet.md`](rules/Playtest%20Packet.md) (or [`rules/Full Packet.md`](rules/Full%20Packet.md) to read straight through).
- **As a single Markdown file:** Compile the full packet (writes gitignored `packet.md`):

```bash
python3 tools/check_rules.py --compile packet.md
```

### 2. Play in the Browser (`web/`)

Requires only **Python 3.12+** (no third-party Python or Node packages needed):

```bash
PYTHONPATH=sim/src:. python3 -m web.server --port 8000
```

Open **http://127.0.0.1:8000** to launch a tactical match (vs. AI or multiplayer across tabs/LAN), or build custom characters and maps in the **Character Creator** and **Scenario Creator**. See [`web/README.md`](web/README.md) for hotkeys, multiplayer seating, and session export.

### 3. Run the Rules Simulator CLI (`sim/`)

The engine uses only the Python standard library, so it runs directly from a checkout—or via `uv` inside `sim/` for the `se` entry point and test/lint tools:

```bash
# Run directly without installing anything (from sim/)
cd sim
PYTHONPATH=src python3 -m stamina_engine table 8
PYTHONPATH=src python3 -m stamina_engine trace src/stamina_engine/data/scenarios/party_3v3.toml --trial 0

# Or install dev environment with uv (from sim/)
uv sync
uv run se table 8                                                      # exact weapon damage/stamina table
uv run se run src/stamina_engine/data/scenarios/party_3v3.toml --trials 200
uv run se compare src/stamina_engine/data/scenarios/l1_duel.toml --a v0.13.3 --b v0.13.4 --trials 500
uv run se play src/stamina_engine/data/scenarios/party_3v3.toml --as fighter --log session.jsonl
uv run se load --session session.jsonl                                 # decision-load report
```

Every historical packet preset (`v0.9` through `v0.13.4`) is preserved alongside its digest so past results remain reproducible.

## Checks & Contributing

See [`AGENTS.md`](AGENTS.md) for repository conventions, ground rules, and git workflow.

```bash
# Rules integrity & changelog check (repo root)
python3 tools/check_rules.py

# Engine tests, typing, and linting (from sim/)
cd sim && uv run pytest && uv run mypy src && uv run ruff check src tests examples

# Web server tests, typing, and linting (repo root)
PYTHONPATH=sim/src:. sim/.venv/bin/mypy --config-file sim/pyproject.toml --strict web/server
sim/.venv/bin/ruff check --config sim/pyproject.toml web/server web/tests
PYTHONPATH=sim/src:. sim/.venv/bin/pytest web/tests/
```
