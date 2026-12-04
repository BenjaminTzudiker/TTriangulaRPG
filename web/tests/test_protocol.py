"""Structured wire protocol (`web/server/protocol.py`): bijective answer encoding/decoding,
battlefield serialization, and 0ms hover hints."""

import json
from pathlib import Path
from typing import Any

import pytest
from stamina_engine.agents.broker import Broker
from stamina_engine.agents.decisions import (
    Agent,
    AvoidOA,
    BlocksRequest,
    TurnCommand,
)
from stamina_engine.core.errors import RulesError
from stamina_engine.experiments.runner import battle_for, trial_seed
from stamina_engine.experiments.scenario import load_scenario
from stamina_engine.rules.pricing import Pricing

from web.server.protocol import (
    battlefield_wire,
    block_frontier,
    combatant_card,
    decision_hints,
    decode_answer,
    encode_answer,
    full_request,
    request_kind,
)

SCENARIOS = (
    Path(__file__).resolve().parents[2] / "sim" / "src" / "stamina_engine" / "data" / "scenarios"
)


class _RoundTripAgent:
    """Wraps a real agent, encoding every answer to JSON, decoding it back, and verifying
    the round-trip matches and passes Broker validation."""

    def __init__(self, inner: Agent, rules: Any, seen_kinds: set[str]) -> None:
        self.inner = inner
        self.rules = rules
        self.seen_kinds = seen_kinds
        self.hints_checked = 0

    def _wrap(self, method: str, req: object) -> Any:
        kind = request_kind(req)
        self.seen_kinds.add(kind)
        wire = full_request(req, self.rules)
        # Must be pure JSON-serializable.
        json.dumps(wire)
        self.hints_checked += 1

        raw_answer = getattr(self.inner, method)(req)
        encoded = encode_answer(kind, raw_answer)
        json.dumps(encoded)
        decoded = decode_answer(req, encoded, self.rules)
        assert decoded == raw_answer, f"{kind}: {decoded!r} != {raw_answer!r}"
        return decoded

    def __getattr__(self, name: str) -> Any:
        if hasattr(self.inner, name):
            return lambda req: self._wrap(name, req)
        raise AttributeError(name)


def test_roundtrip_all_decisions_in_party_3v3() -> None:
    scenario = load_scenario(SCENARIOS / "party_3v3.toml")
    seed = trial_seed(scenario.seed, scenario.name, 0)
    plain = battle_for(scenario, seed, check=True)
    expected = plain.run()

    seen: set[str] = set()
    base = battle_for(scenario, seed, check=True)
    wrapped: dict[str, Agent] = {
        e.id: _RoundTripAgent(e.agent, scenario.rules, seen)  # type: ignore[misc]
        for e in base.entrants
    }
    replay = battle_for(scenario, seed, check=True, agents=wrapped)
    actual = replay.run()

    assert actual.log_sha256() == expected.log_sha256()
    assert {"turn", "steps", "blocks", "off_turn", "aim"} <= seen


def test_battlefield_and_combatant_card_serialization() -> None:
    scenario = load_scenario(SCENARIOS / "hold_hill_3v3.toml")
    field = scenario.battlefield
    assert field is not None
    w = battlefield_wire(field)
    assert w is not None
    assert w["width"] == field.width and w["height"] == field.height
    assert len(w["terrain"]) == field.height and len(w["terrain"][0]) == field.width
    json.dumps(w)

    seed = trial_seed(scenario.seed, scenario.name, 0)
    battle = battle_for(scenario, seed, check=True)
    obs = battle.observe(scenario.combatants[0].id)
    card = combatant_card(obs.me, shock=0, rules=scenario.rules)
    assert card["id"] == scenario.combatants[0].id
    assert card["recovery"] == obs.me.profile.recovery
    assert card["stamina_max_full"] == obs.me.profile.stamina_max
    assert card["attributes"]["STR"] == obs.me.gear.attributes.STR
    ex = card["explanations"]
    assert "melee_defense" in ex and "Base Melee Defense" in "\n".join(ex["melee_defense"]["lines"])
    assert "potential" in ex["ranged_defense"]
    assert "reacting / diving" in "\n".join(ex["ranged_defense"]["potential"]).lower()
    assert "reacting / diving" not in "\n".join(ex["ranged_defense"]["lines"]).lower()
    # Check archer's drawable backup shortsword shows up under MD potential bonuses.
    archer_obs = battle.observe("archer")
    archer_ex = combatant_card(archer_obs.me, shock=0, rules=scenario.rules)["explanations"]
    assert any(
        "shortsword" in line.lower() and "+2" in line
        for line in archer_ex["melee_defense"]["potential"]
    )
    assert "weapon" in ex and "Damage:" in "\n".join(ex["weapon"]["lines"])
    assert "armor" in ex and "movement" in ex and "hp" in ex and "stamina" in ex
    assert "end of your turn" in "\n".join(ex["escalation"]["lines"]).lower()
    assert card["ability_cards"]
    first_ab = card["ability_cards"][0]
    assert first_ab["name"] == "Second Wind"
    assert f"ability:{first_ab['id']}" in ex
    json.dumps(card)


def test_hints_and_dest_shorthand() -> None:
    scenario = load_scenario(SCENARIOS / "archer_cover.toml")
    seed = trial_seed(scenario.seed, scenario.name, 0)

    captured_turn: list[TurnCommand] = []
    captured_blocks: list[BlocksRequest] = []
    captured_avoid: list[AvoidOA] = []

    base = battle_for(scenario, seed, check=True)

    class _Spy:
        def __init__(self, inner: Agent) -> None:
            self.inner = inner

        def turn_command(self, req: TurnCommand) -> Any:
            if not captured_turn and req.moves is not None and req.moves.destinations:
                captured_turn.append(req)
            return self.inner.turn_command(req)

        def blocks(self, req: BlocksRequest) -> Any:
            if not captured_blocks:
                captured_blocks.append(req)
            return self.inner.blocks(req)

        def avoid(self, req: AvoidOA) -> Any:
            if not captured_avoid:
                captured_avoid.append(req)
            return self.inner.avoid(req)

        def __getattr__(self, name: str) -> Any:
            return getattr(self.inner, name)

    agents: dict[str, Agent] = {e.id: _Spy(e.agent) for e in base.entrants}
    battle_for(scenario, seed, check=True, agents=agents).run()

    assert captured_turn
    treq = captured_turn[0]
    hints = decision_hints(treq, scenario.rules)
    assert "cheapest_paths" in hints and hints["cheapest_paths"]
    assert "all_threats" in hints
    # Move shorthand via dest should decode to a valid Move accepted by Broker.
    dest = next(iter(treq.moves.destinations))  # type: ignore[union-attr]
    mv = decode_answer(treq, {"action": "move", "dest": [dest[0], dest[1]]}, scenario.rules)
    Broker({}, Pricing(scenario.rules)).check_path(
        treq.who, treq.observation.field, treq.moves, mv.path
    )

    if captured_blocks:
        breq = captured_blocks[0]
        frontier = block_frontier(breq, scenario.rules)
        assert frontier
        assert all("perfect" in row and "grazing" in row and "cost" in row for row in frontier)

    with pytest.raises(RulesError):
        decode_answer(treq, {"action": "bogus"}, scenario.rules)
