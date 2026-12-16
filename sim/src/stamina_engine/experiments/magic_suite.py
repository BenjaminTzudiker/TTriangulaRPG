"""The magic suite (`se suite magic`): Packet v0.14.0 spellcasting, sustain, AoE, Mental Defense,
and Gish benchmarks with 95% confidence intervals.

Five scenario groups, all run under `v0.14.0` with tactical agents (`abilities = "use"`):
1. L1 Ranged Parity (12 sq open): Wizard (cold start & pre-warded) vs Archer vs Fighter, plus L1
   Cleric vs Fighter.
2. L20 AoE & Evocation (3v3 open terrain & chokepoint): Fighter control vs Evoker (`Fireball` /
   `Shatterburst`), measuring AoE leverage across open and chokepoint maps.
3. L20 Sustain, Wards & Control (3v3): Abjurer + Cleric + Fighter (cold start vs pre-warded) vs
   3 Fighters, plus Abjurer + Evoker vs enemy Evoker (`Spellbreak`, ally `Arcane Shield`,
   `Force Wall`).
4. L20 Mental Defense & Mental Armor (2v2 open): Command Cleric + Fighter vs `WIL 0` Fighters vs
   `WIL 3 + Iron Mind` (Mental Def 4, Mental Armor 1) Fighters.
5. L20 Gish & Solo Casters (1v1 open 8 sq): Fighter/Wizard Gish (`War Caster` FIN 3 +
   `Armored Casting`), Evoker, and Cleric vs L20 Fighter.
"""

from collections.abc import Sequence

from stamina_engine.experiments.metrics import Row, summarize
from stamina_engine.experiments.positioning import (
    Column,
    SuiteRow,
    _mean,
    _wins,
    render_rows,
    run_rows,
)
from stamina_engine.experiments.runner import RunResult

cites = (
    "Packet: Magic",
    "Packet: Spells",
    "Packet: Mental Defense",
    "Packet: Class Trees",
)

RULESET = "v0.14.0"
TAC = {"kind": "tactical_v2"}


def rows() -> list[SuiteRow]:
    g1 = "1. L1 Ranged Parity (1v1, open 12 sq)"
    g2 = "2. L20 AoE & Evocation (3v3, field vs chokepoint)"
    g3 = "3. L20 Sustain, Wards & Control (3v3)"
    g4 = "4. L20 Mental Defense & Mental Armor (2v2, open)"
    g5 = "5. L20 Gish & Solo Casters (1v1, open 8 sq)"
    return [
        # --- Group 1: L1 Ranged Parity ---
        SuiteRow(
            g1,
            "L1 Archer v L1 Fighter (control)",
            "magic_l1_duel.toml",
            RULESET,
            builds={"A": "l1_archer", "F": "l1_sample"},
            side="A",
        ),
        SuiteRow(
            g1,
            "L1 Wizard (cold) v L1 Fighter",
            "magic_l1_duel.toml",
            RULESET,
            builds={"A": "l1_wizard", "F": "l1_sample"},
            side="A",
        ),
        SuiteRow(
            g1,
            "L1 Wizard (precast Mage Ward) v L1 Fighter",
            "magic_l1_duel.toml",
            RULESET,
            builds={"A": "l1_wizard", "F": "l1_sample"},
            precast={"A": ("mage_ward",)},
            side="A",
        ),
        SuiteRow(
            g1,
            "L1 Wizard (cold) v L1 Archer",
            "magic_l1_duel.toml",
            RULESET,
            builds={"A": "l1_wizard", "F": "l1_archer"},
            side="A",
        ),
        SuiteRow(
            g1,
            "L1 Wizard (precast Mage Ward) v L1 Archer",
            "magic_l1_duel.toml",
            RULESET,
            builds={"A": "l1_wizard", "F": "l1_archer"},
            precast={"A": ("mage_ward",)},
            side="A",
        ),
        SuiteRow(
            g1,
            "L1 Cleric (Light Armor +1 tax) v L1 Fighter",
            "magic_l1_duel.toml",
            RULESET,
            builds={"A": "l1_cleric", "F": "l1_sample"},
            side="A",
        ),
        # --- Group 2: L20 AoE & Evocation (3v3) ---
        SuiteRow(
            g2,
            "Field: 3 Fighters v 3 Fighters (control)",
            "magic_3v3_field.toml",
            RULESET,
            builds={"P0": "l20_fighter"},
            side="party",
        ),
        SuiteRow(
            g2,
            "Field: Evoker (Fireball) + 2 Fighters v 3 Fighters",
            "magic_3v3_field.toml",
            RULESET,
            builds={"P0": "l20_evoker"},
            side="party",
        ),
        SuiteRow(
            g2,
            "Chokepoint: 3 Fighters v 3 Fighters (control)",
            "magic_3v3_choke.toml",
            RULESET,
            builds={"P0": "l20_fighter"},
            side="party",
        ),
        SuiteRow(
            g2,
            "Chokepoint: Evoker (Fireball) + 2 Fighters v 3 Fighters",
            "magic_3v3_choke.toml",
            RULESET,
            builds={"P0": "l20_evoker"},
            side="party",
        ),
        # --- Group 3: L20 Sustain, Wards & Control (3v3) ---
        SuiteRow(
            g3,
            "Field: Abjurer + Cleric + Fighter (cold) v 3 Fighters",
            "magic_3v3_field.toml",
            RULESET,
            builds={"P0": "l20_abjurer", "P1": "l20_cleric", "P2": "l20_fighter"},
            side="party",
        ),
        SuiteRow(
            g3,
            "Field: Abjurer + Cleric + Fighter (precast wards) v 3 Fighters",
            "magic_3v3_field.toml",
            RULESET,
            builds={"P0": "l20_abjurer", "P1": "l20_cleric", "P2": "l20_fighter"},
            precast={"P0": ("mage_ward",), "P1": ("bless",)},
            side="party",
        ),
        SuiteRow(
            g3,
            "Chokepoint: Abjurer + Cleric + Fighter (cold) v 3 Fighters",
            "magic_3v3_choke.toml",
            RULESET,
            builds={"P0": "l20_abjurer", "P1": "l20_cleric", "P2": "l20_fighter"},
            side="party",
        ),
        SuiteRow(
            g3,
            "Chokepoint: Abjurer + Evoker + Fighter v Evoker + 2 Fighters",
            "magic_3v3_choke.toml",
            RULESET,
            builds={
                "P0": "l20_abjurer",
                "P1": "l20_evoker",
                "P2": "l20_fighter",
                "N0": "l20_evoker",
            },
            side="party",
        ),
        # --- Group 4: L20 Mental Defense & Mental Armor (2v2) ---
        SuiteRow(
            g4,
            "Command Cleric + Fighter v 2 Fighters (WIL 0, MDef 3, MArm 0)",
            "magic_2v2_open.toml",
            RULESET,
            builds={"A0": "l20_cleric_command", "B0": "l20_fighter", "B1": "l20_fighter"},
            side="A",
        ),
        SuiteRow(
            g4,
            "Command Cleric + Fighter v 2 Iron Mind Fighters (WIL 3, MDef 4, MArm 1)",
            "magic_2v2_open.toml",
            RULESET,
            builds={
                "A0": "l20_cleric_command",
                "B0": "l20_fighter_iron_mind",
                "B1": "l20_fighter_iron_mind",
            },
            side="A",
        ),
        # --- Group 5: L20 Gish & Solo Casters (1v1, open 8 sq) ---
        SuiteRow(
            g5,
            "L20 Gish (War Caster + Armored Casting) v L20 Fighter",
            "l1_duel_open.toml",
            RULESET,
            agents={"A": TAC, "B": TAC},
            builds={"A": "l20_gish", "B": "l20_fighter"},
            side="A",
        ),
        SuiteRow(
            g5,
            "L20 Evoker (cold) v L20 Fighter",
            "l1_duel_open.toml",
            RULESET,
            agents={"A": TAC, "B": TAC},
            builds={"A": "l20_evoker", "B": "l20_fighter"},
            side="A",
        ),
        SuiteRow(
            g5,
            "L20 Evoker (precast Mage Ward) v L20 Fighter",
            "l1_duel_open.toml",
            RULESET,
            agents={"A": TAC, "B": TAC},
            builds={"A": "l20_evoker", "B": "l20_fighter"},
            precast={"A": ("mage_ward",)},
            side="A",
        ),
        SuiteRow(
            g5,
            "L20 Cleric (cold) v L20 Fighter",
            "l1_duel_open.toml",
            RULESET,
            agents={"A": TAC, "B": TAC},
            builds={"A": "l20_cleric", "B": "l20_fighter"},
            side="A",
        ),
        SuiteRow(
            g5,
            "L20 Cleric (precast Spirit Guardians) v L20 Fighter",
            "l1_duel_open.toml",
            RULESET,
            agents={"A": TAC, "B": TAC},
            builds={"A": "l20_cleric", "B": "l20_fighter"},
            precast={"A": ("spirit_guardians",)},
            side="A",
        ),
    ]


def _mental_resist(fights: Sequence[Row], _row: SuiteRow) -> str:
    total = sum(int(f.get("mental_spells", 0)) for f in fights)
    if total == 0:
        return "—"
    resisted = sum(int(f.get("mental_resisted", 0)) for f in fights)
    return f"{total / len(fights):.1f} ({100 * resisted / total:.0f}% res)"


MAGIC_COLUMNS: list[Column] = [
    ("Side wins", _wins),
    ("Draws", lambda f, r: summarize(f).draws.pct()),
    ("Rounds", lambda f, r: str(summarize(f).rounds)),
    ("Side down", lambda f, r: str(_mean(f, f"down:{r.side}"))),
    ("Spells / fight", lambda f, r: str(_mean(f, f"spells:{r.side}"))),
    ("Sustain breaks", lambda f, r: str(_mean(f, f"sustain_breaks:{r.side}"))),
    ("Spell stam", lambda f, r: str(_mean(f, f"spent:{r.side}:spell"))),
    ("Mental (res%)", _mental_resist),
    ("Walls", lambda f, r: str(_mean(f, "barriers_created"))),
    ("Dives", lambda f, r: str(_mean(f, "dives"))),
]


def render(results: Sequence[tuple[SuiteRow, RunResult]], stamp: str, trials: int) -> str:
    return render_rows(
        results,
        stamp,
        trials,
        "Packet v0.14.0 Magic Suite",
        MAGIC_COLUMNS,
        "se suite magic",
    )


def run(trials: int, workers: int) -> list[tuple[SuiteRow, RunResult]]:
    return run_rows(rows(), trials, workers)
