"""Bundled dash-phase activations (`off_turn.bundle_actions`): winning a dash phase lets a
creature chain dashes, weapon draws, Second Wind, and Opportunist uninterrupted before
higher-initiative creatures get another dash-phase prompt."""

import pytest

from stamina_engine.agents.decisions import (
    AbilityRequest,
    AimRequest,
    Attack,
    Avoid,
    AvoidOA,
    BlocksRequest,
    Commitment,
    DiveRequest,
    Draw,
    DropProne,
    EndTurn,
    HoldRequest,
    Holds,
    Move,
    OATake,
    OffTurnMove,
    Pass,
    ReactDrawRequest,
    TakeOA,
    TurnCommand,
)
from stamina_engine.core.dice import ScriptedDice
from stamina_engine.engine.battle import Battle, Entrant
from stamina_engine.grid.battlefield import Battlefield, parse_map
from stamina_engine.model.build import load_build
from stamina_engine.model.derive import derive
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.ruleset import BASELINE, preset


class _Dice:
    def __init__(self, faces: dict[str, list[int]]) -> None:
        self.sources = {k: ScriptedDice(v) for k, v in faces.items()}

    def dice(self, name: str) -> ScriptedDice:
        return self.sources.setdefault(name, ScriptedDice([2] * 30))


class _StubAgent:
    """Minimal agent that passes everything unless overridden."""

    def turn_command(self, req: TurnCommand) -> EndTurn:
        return EndTurn()

    def commitment(self, req: Commitment) -> int:
        return min(1, len(req.quotes))

    def blocks(self, req: BlocksRequest) -> Blocks:
        return Blocks(0, 0)

    def off_turn_move(self, req: OffTurnMove) -> Pass | Draw | Move | Attack:
        return Pass()

    def avoid(self, req: AvoidOA) -> Avoid:
        return Avoid(())

    def take_oa(self, req: TakeOA) -> OATake:
        return OATake()

    def aim(self, req: AimRequest) -> int:
        return req.required

    def dive(self, req: DiveRequest) -> Pass:
        return Pass()

    def react_draw(self, req: ReactDrawRequest) -> Pass:
        return Pass()

    def ability(self, req: AbilityRequest) -> Pass:
        return Pass()

    def holds(self, req: HoldRequest) -> Holds:
        return Holds({})


def _open_field() -> Battlefield:
    return parse_map(
        "\n".join(
            [
                "##########",
                "#........#",
                "#........#",
                "#........#",
                "##########",
            ]
        ),
        "test-open",
    )


@pytest.mark.parametrize(
    ("preset_name", "expect_uninterrupted"),
    [("v0.13.0", False), ("v0.13.1", True)],
)
def test_bundle_actions_prevents_mid_activation_interruption(
    preset_name: str, expect_uninterrupted: bool
) -> None:
    """Under `v0.13.1` (`bundle_actions=True`, now `BASELINE`), a lower-initiative archer drawing
    its shortsword and dashing is NOT interrupted between draw and dash by a higher-initiative foe,
    whereas under `v0.13.0` (`bundle_actions=False`) the higher-initiative foe is prompted right
    after the draw."""
    assert BASELINE == "v0.13.2"
    rules = preset(preset_name)
    field = _open_field()
    trace: list[tuple[str, bool]] = []

    class _FastFoe(_StubAgent):
        def off_turn_move(self, req: OffTurnMove) -> Pass:
            trace.append(("foe", req.bundled))
            return Pass()

    class _ArcherDrawThenDash(_StubAgent):
        def __init__(self) -> None:
            self.step = 0

        def off_turn_move(self, req: OffTurnMove) -> Pass | Draw | Move:
            trace.append(("archer", req.bundled))
            if self.step == 0 and req.draws:
                self.step = 1
                return Draw(req.draws[0].loadout)
            if self.step == 1 and req.moves is not None:
                self.step = 2
                dest = next(iter(req.moves.destinations))
                return Move((dest,))
            return Pass()

    foe_prof = derive(load_build("l1_sample"), rules)
    arc_prof = derive(load_build("l1_archer"), rules)
    # Script initiative so foe (12+12=24) strictly beats archer (1+1=2).
    dice = _Dice({"initiative": [12, 12, 1, 1]})
    battle = Battle(
        rules,
        [
            Entrant("foe", "b", foe_prof, _FastFoe(), pos=(7, 2)),
            Entrant("archer", "a", arc_prof, _ArcherDrawThenDash(), pos=(2, 2)),
        ],
        dice,
        seed=1,
        round_cap=1,
        field=field,
    )
    battle.run()

    # Look at opening dash-phase prompts before turns begin.
    if expect_uninterrupted:
        # foe passes -> archer draws (bundled=False) -> archer dashes (bundled=True)
        # -> archer passes/done (bundled=True) -> restarts with foe (bundled=False)!
        assert trace[:5] == [
            ("foe", False),
            ("archer", False),
            ("archer", True),
            ("archer", True),
            ("foe", False),
        ]
    else:
        # v0.12.3: foe passes -> archer draws -> restarts immediately with foe BEFORE dash!
        assert trace[:4] == [
            ("foe", False),
            ("archer", False),
            ("foe", False),
            ("archer", False),
        ]


def test_rogue_can_bundle_dash_and_opportunist_uninterrupted() -> None:
    """Under `v0.13.1`, a Rogue can dash into reach AND immediately make an Opportunist
    melee attack in the same uninterrupted dash-phase activation."""
    rules = preset("v0.13.1")
    field = _open_field()
    trace: list[tuple[str, bool, str]] = []

    class _FastTarget(_StubAgent):
        def off_turn_move(self, req: OffTurnMove) -> Pass:
            trace.append(("target", req.bundled, "pass"))
            return Pass()

    class _RogueDashAndStab(_StubAgent):
        def __init__(self) -> None:
            self.step = 0

        def off_turn_move(self, req: OffTurnMove) -> Pass | Move | Attack:
            if self.step == 0 and req.moves is not None:
                self.step = 1
                # AGI 0 -> 1 sq/dash: move (3,2) -> (4,2), adjacent to target at (5,2)!
                # 1 dash raises escalation to +1, so shortsword (base 1) costs 1+1 = 2 <= budget 2.
                trace.append(("rogue", req.bundled, "move"))
                return Move(((4, 2),))
            if self.step == 1 and "target" in req.targets:
                self.step = 2
                trace.append(("rogue", req.bundled, "opportunist"))
                return Attack("target")
            trace.append(("rogue", req.bundled, "pass"))
            return Pass()

    target_prof = derive(load_build("l1_sample"), rules)
    rogue_prof = derive(load_build("l1_rogue_opportunist"), rules)
    dice = _Dice({"initiative": [12, 12, 1, 1]})
    battle = Battle(
        rules,
        [
            Entrant("target", "b", target_prof, _FastTarget(), pos=(5, 2)),
            Entrant("rogue", "a", rogue_prof, _RogueDashAndStab(), pos=(3, 2)),
        ],
        dice,
        seed=1,
        round_cap=1,
        field=field,
    )
    res = battle.run()

    # Rogue moved into reach (bundled=False), immediately stabbed with Opportunist (bundled=True),
    # then ended activation (bundled=True) BEFORE higher-init target was prompted again!
    assert trace[:5] == [
        ("target", False, "pass"),
        ("rogue", False, "move"),
        ("rogue", True, "opportunist"),
        ("rogue", True, "pass"),
        ("target", False, "pass"),
    ]
    assert any(
        type(e).__name__ == "AbilityUsed" and getattr(e, "ability", "") == "opportunist"
        for e in res.log
    )


def test_v0_13_1_bundles_off_turn_drop_prone_and_draw_uninterrupted() -> None:
    """Under `v0.13.1`, a lower-initiative archer can dash to drop prone in place (`DropProne`,
    paying 1 dash) and immediately draw a weapon in the same uninterrupted bundled activation."""
    rules = preset("v0.13.1")
    field = _open_field()
    trace: list[tuple[str, bool, str]] = []

    class _FastFoe(_StubAgent):
        def off_turn_move(self, req: OffTurnMove) -> Pass:
            trace.append(("foe", req.bundled, "pass"))
            return Pass()

    class _ArcherDropAndDraw(_StubAgent):
        def __init__(self) -> None:
            self.step = 0

        def off_turn_move(self, req: OffTurnMove) -> Pass | Draw | DropProne:
            if self.step == 0 and req.can_drop_prone:
                self.step = 1
                trace.append(("archer", req.bundled, "drop_prone"))
                return DropProne()
            if self.step == 1 and req.draws:
                self.step = 2
                trace.append(("archer", req.bundled, "draw"))
                return Draw(req.draws[0].loadout)
            trace.append(("archer", req.bundled, "pass"))
            return Pass()

    foe_prof = derive(load_build("l1_sample"), rules)
    arc_prof = derive(load_build("l1_archer"), rules)
    battle = Battle(
        rules,
        [
            Entrant("foe", "b", foe_prof, _FastFoe(), pos=(7, 2)),
            Entrant("archer", "a", arc_prof, _ArcherDropAndDraw(), pos=(2, 2)),
        ],
        _Dice({"initiative": [12, 12, 1, 1]}),
        seed=1,
        round_cap=1,
        field=field,
    )
    battle.run()

    assert trace[:5] == [
        ("foe", False, "pass"),
        ("archer", False, "drop_prone"),
        ("archer", True, "draw"),
        ("archer", True, "pass"),
        ("foe", False, "pass"),
    ]
    assert battle.state.get("archer").prone
