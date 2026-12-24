"""ENGINE_PLAN Verification 6: a fixed set of seeded battles must produce the same event-log
hash on every commit, unless a rule change is declared.

If one of these fails after a deliberate change (a rule, a component parameter, an event
field), say so in the commit message and update the pinned hash: the new value is in the
assertion message.
"""

import pytest

from stamina_engine.agents.scripted import make_agent
from stamina_engine.core.rng import SharedStream, Streams
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.model.build import load_build
from stamina_engine.model.derive import derive
from stamina_engine.rules.ruleset import RuleSet, preset


def battle(
    rules: RuleSet, roster: list[tuple[str, str, str, str]], seed: int, lockstep: bool
) -> str:
    dice = SharedStream(seed) if lockstep else Streams(seed)
    entrants = [
        Entrant(
            cid,
            team,
            derive(load_build(build), rules),
            make_agent(
                {
                    "commit": spec,
                    "estimator": "sampled" if lockstep else "exact",
                    "target": "lowest_stamina",
                },
                rules,
                dice.dice(f"agent:{cid}"),
            ),
        )
        for cid, team, build, spec in roster
    ]
    result = Battle(
        rules, entrants, dice, seed=seed, dice_mode="lockstep" if lockstep else "named", check=True
    ).run()
    return result.log_sha256()


DUEL = [("a", "red", "l1_sample", "chipkill"), ("b", "blue", "l1_duelist", "alpha")]
SWARM = [("d", "red", "l1_heavy", "fixed:2")] + [
    (f"x{i}", "blue", "l1_sample", "fixed:2") for i in range(3)
]
DEEP = [("a", "red", "l30_sample", "lookahead"), ("b", "blue", "l30_duelist", "reserve:5")]

PINNED = [
    ("v0.9", DUEL, 7, False, "ac1f09dfa876c80cd5907cb62ff17f99c98abe356f54034e2e4bcea1a2c896e3"),
    (
        "review-candidate",
        SWARM,
        3,
        False,
        "90c8828f7fc08410b073e066f788c0bd61f9fcb283ee621451044f8d22986c78",
    ),
    ("v0.9", DEEP, 5, True, "aa4749bea977a475fa04adc12de64c33e8b8c47b4909c2a1b9758e6898c4b3a3"),
    (
        "v0.9.2",
        DUEL,
        7,
        False,
        "b3664cfa1ffacf3b14b86a2f780caa27b5aff49d870f385186ea6c823f1e8a6f",
    ),
]


@pytest.mark.parametrize(("ruleset", "roster", "seed", "lockstep", "expected"), PINNED)
def test_pinned_log_hashes(
    ruleset: str, roster: list[tuple[str, str, str, str]], seed: int, lockstep: bool, expected: str
) -> None:
    got = battle(preset(ruleset), roster, seed, lockstep)
    assert got == expected, f"log hash changed: {got}"


GRID_PINNED = [
    ("archer_wall.toml", 2, "b734629b342449b9e17de746789974459d5eed91a744c7c58e444a3e9e21d897"),
    (
        "one_v_three_corridor.toml",
        0,
        "3d1aae70211e73f35c263a04dac6ea010de3c690cc3261d8d3eb56b45472eff3",
    ),
    (
        "reach_chokepoint.toml",
        3,
        "402b65a5aabbbc4e7f82841f23e53618ec4c426a7f5526729a0f75cc11879a79",
    ),
    (
        "extraction_3v3.toml",  # objectives (O1)
        0,
        "424765aa00ec898d1b4bf479db27d54f16509d7de45e57ae7ff8b18a046d83f4",
    ),
    (
        "breakthrough_3v3.toml",  # objectives (O1)
        0,
        "15548b56fa83d983bad53b2b086bf87a6c06199d342a53b3df094f5004c3a079",
    ),
    (
        "hold_hill_3v3.toml",  # objectives (O1)
        0,
        "fddb46c690a8ec830ab8bd900035428e1f9c9ae54724dd0ea8f90e0f774e5a8d",
    ),
    (
        "hold_the_door_1v3.toml",  # objectives (O1)
        0,
        "66c932623aa114bd9e34aa7d45ca7eadd094e4c9df54b548a4c792d87bc3701c",
    ),
]


@pytest.mark.parametrize(("scenario", "trial", "expected"), GRID_PINNED)
def test_pinned_grid_log_hashes(scenario: str, trial: int, expected: str) -> None:
    """Grid battles (tactical and scripted agents, OAs, holds and dash phases), under each
    scenario's own ruleset: the baseline (now v0.14.0). The hashes moved with v0.14.0's
    changes (BattleStarted ruleset digest for Magic, Mental Defense, odd-WIL hold resilience,
    6-tier trees, Keystones, SP attributes, unfloored negative-HP Max Stamina, and Last Stand /
    Unbroken)."""
    from pathlib import Path

    from stamina_engine.experiments.runner import run_trial
    from stamina_engine.experiments.scenario import load_scenario

    path = Path(__file__).resolve().parents[2] / "src/stamina_engine/data/scenarios" / scenario
    got = run_trial(load_scenario(path), trial, check=True).log_sha256()
    assert got == expected, f"log hash changed: {got}"
