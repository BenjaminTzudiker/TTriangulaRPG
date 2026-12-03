"""Multiplayer combat room state, event-sourced deterministic replay, AI pacing, and export."""

from __future__ import annotations

import contextlib
import json
import os
import queue
import secrets
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stamina_engine.agents.broker import Broker
from stamina_engine.agents.decisions import Agent, CombatantView
from stamina_engine.agents.protocol import (
    battlefield_wire,
    combatant_card,
    decode_answer,
    encode_answer,
    full_request,
    request_kind,
)
from stamina_engine.agents.scripted import make_agent
from stamina_engine.agents.wire import to_wire
from stamina_engine.core.errors import ConfigError, RulesError
from stamina_engine.engine.battle import Battle, BattleResult
from stamina_engine.engine.events import Event
from stamina_engine.engine.timeline import place_everyone
from stamina_engine.experiments.metrics import attack_rows, decision_rows
from stamina_engine.experiments.runner import battle_for
from stamina_engine.experiments.scenario import Scenario
from stamina_engine.grid.threat import body, threatened_by
from stamina_engine.provenance import collect
from stamina_engine.rules.pricing import Pricing
from stamina_engine.rules.ruleset import RuleSet

from web.server.catalog import scenario_from_match_spec

_AGENT_METHODS = frozenset(
    {
        "turn_command",
        "commitment",
        "blocks",
        "off_turn_move",
        "avoid",
        "take_oa",
        "aim",
        "dive",
        "react_draw",
        "ability",
        "holds",
    }
)


class RoomError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass(frozen=True)
class RecordedAnswer:
    who: str
    kind: str
    answer: dict[str, Any]
    by_ai: bool = False
    seconds: float | None = None
    ts: float = 0.0
    auto: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "who": self.who,
            "kind": self.kind,
            "answer": self.answer,
            "by_ai": self.by_ai,
            "seconds": self.seconds,
            "ts": self.ts,
            "auto": self.auto,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> RecordedAnswer:
        return cls(
            who=str(d["who"]),
            kind=str(d["kind"]),
            answer=dict(d["answer"]),
            by_ai=bool(d.get("by_ai", False)),
            seconds=float(d["seconds"]) if d.get("seconds") is not None else None,
            ts=float(d.get("ts", 0.0)),
            auto=bool(d.get("auto", False)),
        )


@dataclass
class Seat:
    combatant_id: str
    team: str
    controller: str  # "human" | "ai"
    player_id: str | None = None
    ai_agent: str | dict[str, Any] = field(
        default_factory=lambda: {"kind": "tactical", "commit": "chipkill"}
    )
    auto_pass_off_turn: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "combatant_id": self.combatant_id,
            "team": self.team,
            "controller": self.controller,
            "player_id": self.player_id,
            "ai_agent": self.ai_agent,
            "auto_pass_off_turn": self.auto_pass_off_turn,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> Seat:
        ai_raw = d.get("ai_agent", {"kind": "tactical", "commit": "chipkill"})
        ai_agent: str | dict[str, Any] = ai_raw if isinstance(ai_raw, str) else dict(ai_raw)
        return cls(
            combatant_id=str(d["combatant_id"]),
            team=str(d["team"]),
            controller=str(d["controller"]),
            player_id=str(d["player_id"]) if d.get("player_id") is not None else None,
            ai_agent=ai_agent,
            auto_pass_off_turn=bool(d.get("auto_pass_off_turn", False)),
        )


@dataclass(frozen=True)
class PendingDecision:
    who: str
    method: str
    kind: str
    request: object
    ai_agent: Agent


class _Await(Exception):
    def __init__(self, pending: PendingDecision) -> None:
        super().__init__(pending.who)
        self.pending = pending


@dataclass
class _Feed:
    recorded: list[RecordedAnswer]
    used: int = 0


class _ReplayAgent:
    """Replays past structured answers in O(1) without recomputing AI, and raises `_Await`
    on the first unanswered decision."""

    def __init__(
        self,
        who: str,
        ai_agent: Agent,
        feed: _Feed,
        rules: RuleSet,
        pricing: Pricing,
    ) -> None:
        self.who = who
        self.ai_agent = ai_agent
        self.feed = feed
        self.rules = rules
        self.pricing = pricing
        self._seconds: float | None = None

    def take_seconds(self) -> float | None:
        val, self._seconds = self._seconds, None
        return val

    def _handle(self, method: str, req: object) -> Any:
        kind = request_kind(req)
        if self.feed.used >= len(self.feed.recorded):
            raise _Await(PendingDecision(self.who, method, kind, req, self.ai_agent))
        rec = self.feed.recorded[self.feed.used]
        remaining = len(self.feed.recorded) - self.feed.used
        self.feed.used += 1
        if rec.who != self.who or rec.kind != kind:
            raise RulesError(
                f"replay mismatch at step {self.feed.used}: expected {self.who}/{kind}, "
                f"got {rec.who}/{rec.kind}"
            )
        # Keep intra-turn AI planner state (_pending, _acted_round, _plan) synchronized near
        # the replay tail so a resumed AI turn makes the exact continuation it planned.
        if rec.by_ai and remaining <= 12 and method in ("turn_command", "off_turn_move"):
            fn = getattr(self.ai_agent, method, None)
            if fn is not None:
                with contextlib.suppress(ConfigError, RulesError):
                    fn(req)
        answer = decode_answer(req, rec.answer, self.rules)
        self._seconds = rec.seconds
        return answer

    def __getattr__(self, name: str) -> Callable[[object], Any]:
        if name in _AGENT_METHODS:
            return lambda req: self._handle(name, req)
        raise AttributeError(name)


def _validate_answer(who: str, method: str, req: object, answer: object, pricing: Pricing) -> None:
    """Validate one candidate answer through a throwaway `Broker` before committing it."""

    class _Single:
        pass

    stub = _Single()
    setattr(stub, method, lambda _req: answer)
    getattr(Broker({who: stub}, pricing), method)(req)  # type: ignore[dict-item]


def format_event(e: Event) -> dict[str, Any]:
    """Serialize an Event to JSON plus a crisp human-readable summary for the combat log."""
    raw: dict[str, Any] = json.loads(e.to_json())
    kind = str(raw.get("event", ""))
    summary = _event_summary(kind, raw)
    return {**raw, "summary": summary}


def _event_summary(kind: str, d: Mapping[str, Any]) -> str:
    if kind == "BattleStarted":
        return f"Battle started ({d['ruleset']}, seed {d['seed']})."
    if kind == "MapLoaded":
        return f"Map loaded: {d['name']} ({d['width']}x{d['height']})."
    if kind == "Placed":
        return f"{d['who']} deployed at {d['pos']}."
    if kind == "InitiativeRolled":
        order = " -> ".join(d["order"])
        return f"Initiative: {order}"
    if kind == "RoundStarted":
        return f"--- Round {d['round']} ---"
    if kind == "TurnStarted":
        return f"{d['who']}'s turn (Round {d['round']})."
    if kind == "TurnEnded":
        return f"{d['who']} ends turn."
    if kind == "Moved":
        verb = {"free": "moves", "extra": "strides", "off_turn": "dashes"}
        how = verb.get(str(d["how"]), "moves")
        return f"{d['who']} {how} {d['frm']} -> {d['to']}."
    if kind == "ForcedMoved":
        return f"{d['by']} forces {d['who']} {d['frm']} -> {d['to']}."
    if kind == "AttackDeclared":
        s = "s" if d["steps"] != 1 else ""
        return f"{d['attacker']} attacks {d['target']} ({d['steps']} step{s})."
    if kind == "OpportunityDeclared":
        s = "s" if d["steps"] != 1 else ""
        return f"{d['attacker']} takes an OA on {d['target']} ({d['steps']} step{s})."
    if kind == "ShotDeclared":
        cov = {0: "no cover", 1: "half cover", 2: "3/4 cover"}.get(int(d["cover"]), str(d["cover"]))
        return f"{d['shooter']} shoots {d['target']} ({d['aims']} aim, {d['band']}, {cov})."
    if kind == "ShotCancelled":
        return f"{d['shooter']}'s shot on {d['target']} cancelled ({d['reason']})."
    if kind == "ShotMissed":
        return f"{d['shooter']}'s shot on {d['target']} missed ({d['reason']})."
    if kind == "AttackRolled":
        crit = f", {d['crit_dice']} crit!" if d["crit_dice"] else ""
        return f"{d['attacker']} rolls {d['faces']} -> total {d['total']}{crit}"
    if kind == "RangePenalized":
        return f"Range penalty -{d['penalty']} on {d['shooter']}->{d['target']} ({d['band']})."
    if kind == "Dived":
        cov = {0: "no cover", 1: "half cover", 2: "3/4 cover"}.get(int(d["cover"]), str(d["cover"]))
        return f"{d['target']} reacts into {cov}."
    if kind == "BlocksDeclared":
        return f"{d['defender']} blocks: {d['perfect']} perfect, {d['grazing']} grazing."
    if kind == "AttackResolved":
        if d["injury"] > 0:
            return f"{d['target']} takes {d['injury']} injury (after {d['armor_applied']} armor)."
        return f"{d['target']} stops {d['attacker']}'s strike (0 injury)."
    if kind == "Injured":
        st = f" [{d['status_after']}]" if d["status_after"] != "active" else ""
        return (
            f"{d['who']} loses {d['damage']} HP "
            f"(HP {d['hp_after']}, stam {d['stamina_after']}){st}."
        )
    if kind == "Spent":
        return f"{d['who']} spends {d['amount']} stam ({d['category']}, left {d['stamina_after']})."
    if kind == "Recovered":
        wasted = f" ({d['wasted']} capped)" if d["wasted"] else ""
        return f"{d['who']} recovers +{d['amount']} stam -> {d['stamina_after']}{wasted}."
    if kind == "RecoverySkipped":
        return f"{d['who']} skips recovery ({d['reason']})."
    if kind == "OpportunityProvoked":
        return f"{d['mover']} provokes OAs leaving {d['square']} from {', '.join(d['enemies'])}."
    if kind == "OpportunityAvoided":
        return f"{d['mover']} pays off {', '.join(d['enemies'])}."
    if kind == "HoldSet":
        return (
            f"{d['who']} holds {d['tokens']} stamina on {d['target']} "
            f"(ready {d['stamina_after']})."
        )
    if kind == "HoldEnded":
        return f"{d['who']}'s hold on {d['target']} ends ({d['reason']})."
    if kind == "HoldSpent":
        return f"{d['who']} spends {d['tokens']} held stamina on {d['target']}."
    if kind == "HoldsReturned":
        return f"{d['who']} regains {d['tokens']} returning stamina -> {d['stamina_after']}."
    if kind == "Drew":
        return f"{d['who']} switches loadout to {d['loadout']} ({d['cost']} stam)."
    if kind == "AbilityUsed":
        return f"{d['who']} uses {d['ability']} ({d['window']})."
    if kind == "DyingRolled":
        return (
            f"{d['who']} System Shock roll {d['total']} -> "
            f"shock {d['shock_after']} ({d['status_after']})."
        )
    if kind == "DyingHelped":
        res = "stabilizes" if d["succeeded"] else "fails to stabilize"
        return f"{d['helper']} {res} {d['target']} (roll {d['total']})."
    if kind == "Fled":
        return f"{d['who']} flees the map from {d['frm']}."
    if kind == "Surrendered":
        return f"{d['who']} surrenders."
    if kind == "ObjectiveReached":
        return f"Objective {d['objective']}: {d['who']} scored ({d['progress']})."
    if kind == "ObjectiveProgress":
        state = "controlled" if d["controlled"] else "uncontrolled"
        return (
            f"Objective {d['objective']} (R{d['round']}): {state}, "
            f"progress {d['progress']} (streak {d['streak']})."
        )
    if kind == "ObjectiveResolved":
        return f"Objective {d['objective']} {d['status']} for {d['team']}!"
    if kind == "BattleEnded":
        win = d["winner"] or "Draw"
        return f"Battle over ({d['reason']}): winner {win} in {d['round']} rounds."
    return kind


class Room:
    """One multiplayer tactical combat room backed by event-sourced replay."""

    def __init__(
        self,
        room_id: str,
        title: str,
        spec: dict[str, Any],
        scenario: Scenario,
        seed: int,
        *,
        ai_delay_ms: int = 450,
        data_dir: Path | None = None,
        creator_id: str | None = None,
        creator_name: str | None = None,
    ) -> None:
        self.room_id = room_id
        self.title = title
        self.spec = dict(spec)
        self.scenario = scenario
        self.seed = seed
        self.ai_delay_ms = max(0, int(ai_delay_ms))
        self.data_dir = data_dir
        self.lock = threading.RLock()
        self.created_at = time.time()
        self.phase = "lobby"  # lobby | active | over
        self.revision = 1
        self.players: dict[str, str] = {}
        if creator_id:
            self.players[creator_id] = creator_name or "Host"
        self.answers: list[RecordedAnswer] = []
        self._subscribers: list[queue.Queue[int]] = []
        self._battle: Battle | None = None
        self._pending: PendingDecision | None = None
        self._result: BattleResult | None = None

        # Default seat layout: first team is human (claimed by creator if provided),
        # remaining teams start as their scenario AI.
        first_team = scenario.combatants[0].team if scenario.combatants else ""
        seat_overrides = spec.get("seats") if isinstance(spec.get("seats"), Mapping) else {}
        self.seats: dict[str, Seat] = {}
        for c in scenario.combatants:
            default_ai: str | dict[str, Any] = (
                c.agent if isinstance(c.agent, str) else dict(c.agent)
            )
            ov = seat_overrides.get(c.id) if isinstance(seat_overrides, Mapping) else None
            if isinstance(ov, Mapping):
                controller = str(ov.get("controller", "human" if c.team == first_team else "ai"))
                pid = str(ov["player_id"]) if ov.get("player_id") is not None else (
                    creator_id if controller == "human" else None
                )
                ai_spec = ov.get("ai_agent", default_ai)
                auto_pass = bool(ov.get("auto_pass_off_turn", False))
                self.seats[c.id] = Seat(
                    c.id,
                    c.team,
                    controller,
                    pid if controller == "human" else None,
                    ai_spec if isinstance(ai_spec, str) else dict(ai_spec),
                    auto_pass,
                )
            else:
                is_human = c.team == first_team
                self.seats[c.id] = Seat(
                    c.id,
                    c.team,
                    "human" if is_human else "ai",
                    creator_id if is_human else None,
                    default_ai,
                    False,
                )

        self._build_lobby_preview_locked()
        self._persist_locked()

    # --- subscriptions & persistence -------------------------------------------------

    def subscribe(self) -> queue.Queue[int]:
        q: queue.Queue[int] = queue.Queue(maxsize=4)
        with self.lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue[int]) -> None:
        with self.lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def _notify_locked(self) -> None:
        for q in list(self._subscribers):
            with contextlib.suppress(queue.Full):
                q.put_nowait(self.revision)

    def _persist_locked(self) -> None:
        if self.data_dir is None:
            return
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path = self.data_dir / f"{self.room_id}.json"
        tmp = self.data_dir / f".{self.room_id}.json.tmp"
        payload = {
            "room_id": self.room_id,
            "title": self.title,
            "spec": self.spec,
            "seed": self.seed,
            "phase": self.phase,
            "ai_delay_ms": self.ai_delay_ms,
            "created_at": self.created_at,
            "players": self.players,
            "seats": {cid: s.to_dict() for cid, s in self.seats.items()},
            "answers": [a.to_dict() for a in self.answers],
        }
        tmp.write_text(json.dumps(payload, indent=2))
        os.replace(tmp, path)

    @classmethod
    def load_file(cls, path: Path, data_dir: Path) -> Room:
        data = json.loads(path.read_text())
        spec = dict(data["spec"])
        spec["seed"] = int(data["seed"])
        scenario, seed = scenario_from_match_spec(spec)
        room = cls(
            room_id=str(data["room_id"]),
            title=str(data.get("title") or scenario.name),
            spec=spec,
            scenario=scenario,
            seed=seed,
            ai_delay_ms=int(data.get("ai_delay_ms", 450)),
            data_dir=data_dir,
        )
        with room.lock:
            room.created_at = float(data.get("created_at", time.time()))
            room.players = {str(k): str(v) for k, v in dict(data.get("players", {})).items()}
            for cid, sdata in dict(data.get("seats", {})).items():
                if cid in room.seats:
                    room.seats[cid] = Seat.from_dict(sdata)
            room.answers = [RecordedAnswer.from_dict(a) for a in data.get("answers", [])]
            room.phase = str(data.get("phase", "lobby"))
            if room.phase in ("active", "over"):
                room._evaluate_locked()
            else:
                room._build_lobby_preview_locked()
        return room

    # --- core engine evaluation ------------------------------------------------------

    def _build_lobby_preview_locked(self) -> None:
        battle = battle_for(self.scenario, self.seed, check=True)
        place_everyone(battle)
        self._battle = battle
        self._pending = None
        self._result = None

    def _build_replay_battle_locked(self, feed: _Feed) -> Battle:
        # Build battle with each seat's current AI spec wrapped in _ReplayAgent.
        base = battle_for(self.scenario, self.seed, check=True)
        pricing = Pricing(self.scenario.rules)
        agents: dict[str, Agent] = {}
        for entrant in base.entrants:
            seat = self.seats[entrant.id]
            ai_agent = make_agent(
                dict(seat.ai_agent) if not isinstance(seat.ai_agent, str) else seat.ai_agent,
                self.scenario.rules,
                base.dice.dice(f"agent:{entrant.id}"),
            )
            agents[entrant.id] = _ReplayAgent(
                entrant.id, ai_agent, feed, self.scenario.rules, pricing
            )
        return battle_for(self.scenario, self.seed, check=True, agents=agents)

    def _evaluate_locked(self) -> None:
        feed = _Feed(self.answers)
        battle = self._build_replay_battle_locked(feed)
        try:
            result = battle.run()
        except _Await as exc:
            self._battle = battle
            self._pending = exc.pending
            self._result = None
            self.phase = "active"
        else:
            self._battle = battle
            self._pending = None
            self._result = result
            self.phase = "over"

    def _advance_auto_and_schedule_locked(self) -> None:
        """Apply human auto-pass off-turn settings, run instant AI if ai_delay_ms == 0,
        otherwise schedule a paced AI timer for the next AI step."""
        steps = 0
        while self.phase == "active" and self._pending is not None and steps < 256:
            pending = self._pending
            seat = self.seats[pending.who]
            if (
                seat.controller == "human"
                and seat.auto_pass_off_turn
                and pending.kind == "off_turn"
            ):
                self.answers.append(
                    RecordedAnswer(
                        who=pending.who,
                        kind="off_turn",
                        answer={"action": "pass"},
                        by_ai=False,
                        seconds=0.0,
                        ts=time.time(),
                        auto=True,
                    )
                )
                self._evaluate_locked()
                steps += 1
                continue
            if seat.controller == "ai" and self.ai_delay_ms <= 0:
                self._execute_one_ai_locked(pending)
                self._evaluate_locked()
                steps += 1
                continue
            break

        self.revision += 1
        self._persist_locked()
        self._notify_locked()

        if (
            self.phase == "active"
            and self._pending is not None
            and self.seats[self._pending.who].controller == "ai"
            and self.ai_delay_ms > 0
        ):
            expected_rev = self.revision
            timer = threading.Timer(
                self.ai_delay_ms / 1000.0,
                self._on_ai_timer,
                args=(expected_rev,),
            )
            timer.daemon = True
            timer.start()

    def _execute_one_ai_locked(self, pending: PendingDecision) -> None:
        fn = getattr(pending.ai_agent, pending.method, None)
        if fn is None:
            # Optional agent hooks (e.g. holds, react_draw) fall back to Broker default.
            if pending.kind == "holds":
                encoded: dict[str, Any] = {"tokens": {}}
            elif pending.kind == "react_draw":
                encoded = {"action": "pass"}
            else:
                raise RulesError(f"AI agent lacks handler {pending.method!r}")
        else:
            try:
                raw = fn(pending.request)
            except ConfigError:
                # Handles mid-attack human->AI seat handoff when an agent didn't run
                # turn_command() to populate its internal _pending step count.
                if pending.kind == "steps":
                    max_s = int(getattr(pending.request, "max_steps", 0))
                    raw = min(1, max_s)
                else:
                    raise
            encoded = encode_answer(pending.kind, raw)
        self.answers.append(
            RecordedAnswer(
                who=pending.who,
                kind=pending.kind,
                answer=encoded,
                by_ai=True,
                seconds=None,
                ts=time.time(),
            )
        )

    def _on_ai_timer(self, expected_rev: int) -> None:
        with self.lock:
            if (
                self.revision != expected_rev
                or self.phase != "active"
                or self._pending is None
                or self.seats[self._pending.who].controller != "ai"
            ):
                return
            self._execute_one_ai_locked(self._pending)
            self._evaluate_locked()
            self._advance_auto_and_schedule_locked()

    # --- mutating commands -----------------------------------------------------------

    def join(self, player_id: str, name: str) -> dict[str, Any]:
        clean = name.strip()[:32] or "Player"
        with self.lock:
            self.players[player_id] = clean
            self.revision += 1
            self._persist_locked()
            self._notify_locked()
            return self.snapshot(player_id)

    def update_seat(
        self,
        combatant_id: str,
        *,
        controller: str | None = None,
        player_id: str | None = None,
        clear_player: bool = False,
        ai_agent: str | Mapping[str, Any] | None = None,
        auto_pass_off_turn: bool | None = None,
        requester_id: str | None = None,
    ) -> dict[str, Any]:
        with self.lock:
            if combatant_id not in self.seats:
                raise RoomError(f"unknown combatant {combatant_id!r}", 404)
            seat = self.seats[combatant_id]
            if controller is not None:
                if controller not in ("human", "ai"):
                    raise RoomError("controller must be 'human' or 'ai'")
                seat.controller = controller
                if controller == "ai":
                    seat.player_id = None
            if clear_player:
                seat.player_id = None
            elif player_id is not None and seat.controller == "human":
                seat.player_id = player_id
            if ai_agent is not None:
                # Validate AI spec immediately so bad configs fail cleanly.
                spec_val: str | dict[str, Any] = (
                    ai_agent if isinstance(ai_agent, str) else dict(ai_agent)
                )
                try:
                    make_agent(spec_val, self.scenario.rules)
                except Exception as exc:
                    raise RoomError(f"invalid AI agent spec: {exc}") from exc
                seat.ai_agent = spec_val
            if auto_pass_off_turn is not None:
                seat.auto_pass_off_turn = bool(auto_pass_off_turn)

            if self.phase == "active":
                self._evaluate_locked()
                self._advance_auto_and_schedule_locked()
            else:
                self.revision += 1
                self._persist_locked()
                self._notify_locked()
            return self.snapshot(requester_id if requester_id is not None else player_id)

    def update_settings(self, *, ai_delay_ms: int | None = None) -> None:
        with self.lock:
            if ai_delay_ms is not None:
                self.ai_delay_ms = max(0, min(5000, int(ai_delay_ms)))
            self.revision += 1
            self._persist_locked()
            self._notify_locked()

    def start(self, requester_id: str | None = None) -> dict[str, Any]:
        with self.lock:
            if self.phase != "lobby":
                return self.snapshot(requester_id)
            self.phase = "active"
            self._evaluate_locked()
            self._advance_auto_and_schedule_locked()
            return self.snapshot(requester_id)

    def _can_control_locked(self, player_id: str | None, combatant_id: str) -> bool:
        seat = self.seats[combatant_id]
        if seat.controller != "human":
            return False
        if seat.player_id is None:
            return True  # unclaimed human seat (hotseat / open control)
        return player_id == seat.player_id

    def submit_answer(
        self,
        player_id: str | None,
        items: list[Mapping[str, Any]],
        *,
        seconds: float | None = None,
    ) -> dict[str, Any]:
        if not items:
            raise RoomError("empty answer payload")
        with self.lock:
            if self.phase != "active" or self._pending is None:
                raise RoomError("battle is not awaiting a decision", 409)
            pricing = Pricing(self.scenario.rules)
            applied = 0
            for idx, item in enumerate(items):
                if self.phase != "active" or self._pending is None:
                    break
                pending = self._pending
                if not self._can_control_locked(player_id, pending.who):
                    if applied > 0:
                        break
                    owner = self.seats[pending.who].player_id
                    who_owns = self.players.get(owner, owner) if owner else "AI"
                    raise RoomError(f"{pending.who} is controlled by {who_owns}", 403)
                expected_who = item.get("who")
                expected_kind = item.get("kind")
                if expected_who is not None and str(expected_who) != pending.who:
                    if applied > 0:
                        break
                    raise RoomError(
                        f"decision belongs to {pending.who}, not {expected_who}", 409
                    )
                if expected_kind is not None and str(expected_kind) != pending.kind:
                    if applied > 0:
                        # Intermediate reaction/ability window opened (e.g. Heavy Swing or
                        # point-blank OA) — stop consuming the rest of the batch cleanly!
                        break
                    raise RoomError(
                        f"expected decision kind {pending.kind!r}, got {expected_kind!r}", 409
                    )
                raw_ans = item.get("answer")
                if not isinstance(raw_ans, Mapping):
                    raise RoomError("answer item missing 'answer' object")
                try:
                    decoded = decode_answer(pending.request, raw_ans, self.scenario.rules)
                    _validate_answer(pending.who, pending.method, pending.request, decoded, pricing)
                except RulesError as exc:
                    if applied > 0:
                        break
                    raise RoomError(str(exc), 400) from exc
                canonical = encode_answer(pending.kind, decoded)
                item_sec = (
                    float(item["seconds"])
                    if item.get("seconds") is not None
                    else (seconds if idx == 0 else 0.0)
                )
                self.answers.append(
                    RecordedAnswer(
                        who=pending.who,
                        kind=pending.kind,
                        answer=canonical,
                        by_ai=False,
                        seconds=item_sec,
                        ts=time.time(),
                    )
                )
                applied += 1
                self._evaluate_locked()

            if applied > 0:
                self._advance_auto_and_schedule_locked()
            return self.snapshot(player_id)

    def undo(self, player_id: str | None = None, *, mode: str = "human") -> dict[str, Any]:
        with self.lock:
            if not self.answers:
                raise RoomError("nothing to undo", 409)
            if mode == "step":
                self.answers.pop()
            else:
                # Rewind back to and including the last non-auto human decision.
                idx = len(self.answers) - 1
                while idx >= 0 and (self.answers[idx].by_ai or self.answers[idx].auto):
                    idx -= 1
                if idx < 0:
                    self.answers.clear()
                else:
                    del self.answers[idx:]
            self.phase = "active"
            self._evaluate_locked()
            # Do NOT auto-advance human auto-pass or AI immediately after undo if the
            # user rewound onto an AI step; let them inspect or re-decide cleanly.
            self.revision += 1
            self._persist_locked()
            self._notify_locked()
            return self.snapshot(player_id)

    def step_ai_once(self, player_id: str | None = None) -> dict[str, Any]:
        """Manually advance one AI decision (useful after stepping back onto an AI turn)."""
        with self.lock:
            if self.phase != "active" or self._pending is None:
                return self.snapshot(player_id)
            if self.seats[self._pending.who].controller == "ai":
                self._execute_one_ai_locked(self._pending)
                self._evaluate_locked()
                self._advance_auto_and_schedule_locked()
            return self.snapshot(player_id)

    # --- read views & exports --------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        with self.lock:
            return {
                "room_id": self.room_id,
                "title": self.title,
                "scenario": self.scenario.name,
                "ruleset": self.scenario.rules.name,
                "ruleset_digest": self.scenario.rules.short_digest(),
                "phase": self.phase,
                "round": self._battle.state.round if self._battle else 0,
                "players": len(self.players),
                "combatants": len(self.scenario.combatants),
                "created_at": self.created_at,
            }

    def _all_threats_locked(self, battle: Battle) -> dict[str, list[list[int]]]:
        if battle.field is None:
            return {}
        out: dict[str, list[list[int]]] = {}
        for c in battle.state.combatants:
            if c.pos is None:
                continue
            b = body(c.id, c.team, c.pos, c.gear, c.active)
            cells = sorted(threatened_by(battle.field, battle.rules.grid, b))
            out[c.id] = [[x, y] for x, y in cells]
        return out

    def _combatants_view_locked(
        self, battle: Battle, player_id: str | None, *, gm: bool = False
    ) -> list[dict[str, Any]]:
        hidden = battle.rules.information.stamina_visibility() == "hidden" and not gm
        owned = {
            cid for cid in self.seats if self._can_control_locked(player_id, cid)
        }
        cards: list[dict[str, Any]] = []
        for c in battle.state.combatants:
            own = gm or (c.id in owned) or (not hidden)
            # Use Battle.observe for canonical visibility filtering.
            if own:
                obs = battle.observe(c.id)
                view: CombatantView = obs.me
            else:
                # Observe from another combatant's perspective so hidden stamina applies.
                viewer = next(
                    (x.id for x in battle.state.combatants if x.id != c.id),
                    c.id,
                )
                view = battle.observe(viewer).view(c.id)
            cards.append(combatant_card(view, shock=c.dying.shock))
        return cards

    def snapshot(self, player_id: str | None = None, *, gm: bool = False) -> dict[str, Any]:
        with self.lock:
            battle = self._battle
            assert battle is not None
            pending_wire: dict[str, Any] | None = None
            can_act = False
            if self.phase == "active" and self._pending is not None:
                p = self._pending
                can_act = self._can_control_locked(player_id, p.who)
                if can_act or gm:
                    pending_wire = {
                        "can_act": can_act,
                        "controller": self.seats[p.who].controller,
                        "owner": self.seats[p.who].player_id,
                        "request": full_request(p.request, self.scenario.rules),
                    }
                else:
                    pending_wire = {
                        "can_act": False,
                        "controller": self.seats[p.who].controller,
                        "owner": self.seats[p.who].player_id,
                        "who": p.who,
                        "kind": p.kind,
                        "context": list(getattr(p.request, "context", ())),
                    }

            objectives = []
            if battle.state.combatants:
                obs0 = battle.observe(battle.state.combatants[0].id)
                objectives = [to_wire(o) for o in obs0.objectives]

            result_wire = None
            if self._result is not None:
                result_wire = {
                    "winner": self._result.winner,
                    "reason": self._result.reason,
                    "rounds": self._result.rounds,
                    "log_sha256": self._result.log_sha256(),
                }

            return {
                "room": {
                    "room_id": self.room_id,
                    "title": self.title,
                    "scenario": self.scenario.name,
                    "seed": self.seed,
                    "phase": self.phase,
                    "revision": self.revision,
                    "ruleset": self.scenario.rules.name,
                    "ruleset_digest": self.scenario.rules.short_digest(),
                    "stamina_visibility": self.scenario.rules.information.stamina_visibility(),
                    "ai_delay_ms": self.ai_delay_ms,
                    "players": dict(self.players),
                    "seats": {cid: s.to_dict() for cid, s in self.seats.items()},
                    "can_undo": bool(self.answers),
                    "answers_count": len(self.answers),
                },
                "map": battlefield_wire(battle.field),
                "round": battle.state.round,
                "order": list(battle.state.order),
                "turn_of": battle.state.turn_of,
                "objectives": objectives,
                "combatants": self._combatants_view_locked(battle, player_id, gm=gm),
                "all_threats": self._all_threats_locked(battle),
                "events": [format_event(e) for e in battle.log],
                "pending": pending_wire,
                "result": result_wire,
            }

    def export_result(self) -> dict[str, Any]:
        """Structured Match Result JSON (MegaMek/MekHQ output boundary)."""
        with self.lock:
            battle = self._battle
            assert battle is not None
            return {
                "room_id": self.room_id,
                "scenario": self.scenario.name,
                "seed": self.seed,
                "ruleset": self.scenario.rules.name,
                "ruleset_digest": self.scenario.rules.digest(),
                "phase": self.phase,
                "rounds": battle.state.round,
                "winner": self._result.winner if self._result else None,
                "reason": self._result.reason if self._result else "in_progress",
                "log_sha256": self._result.log_sha256() if self._result else None,
                "combatants": [
                    {
                        "id": c.id,
                        "team": c.team,
                        "build": c.profile.build,
                        "hp": c.hp,
                        "hp_max": c.profile.hp_max,
                        "stamina": c.stamina,
                        "status": c.status.value,
                        "shock": c.dying.shock,
                        "pos": list(c.pos) if c.pos is not None else None,
                    }
                    for c in battle.state.combatants
                ],
                "answers": [a.to_dict() for a in self.answers],
                "events": [json.loads(e.to_json()) for e in battle.log],
            }

    def export_session_jsonl(self) -> str:
        """Export a `session.jsonl` file directly readable by `se load --session`."""
        with self.lock:
            battle = self._battle
            assert battle is not None
            result = self._result or BattleResult(
                winner=None,
                reason="in_progress",
                rounds=battle.state.round,
                order=battle.state.order,
                state=battle.state,
                log=tuple(battle.log),
                decisions=tuple(battle.broker.records),
                objective=battle.objective_status(),
            )
            humans = sorted({a.who for a in self.answers if not a.by_ai})
            if not humans:
                humans = [
                    cid for cid, s in self.seats.items() if s.controller == "human"
                ]
            stamp = collect(self.scenario.rules, self.scenario.plugins)
            header = {
                "type": "session",
                "scenario": self.scenario.name,
                "trial": 0,
                "seed": str(self.seed),
                "played_by_human": ",".join(humans),
                "ruleset": self.scenario.rules.name,
                "ruleset_digest": self.scenario.rules.digest(),
                "stamp": stamp.text(),
            }
            lines = [json.dumps(header)]
            lines += [json.dumps({"type": "decision", **d}) for d in decision_rows(result, 0)]
            lines += [json.dumps({"type": "attack", **a}) for a in attack_rows(result, 0)]
            lines += [
                json.dumps({"type": "event", **json.loads(e.to_json())}) for e in result.log
            ]
            lines.append(
                json.dumps(
                    {
                        "type": "result",
                        "winner": result.winner,
                        "reason": result.reason,
                        "rounds": result.rounds,
                        "log_sha256": result.log_sha256(),
                    }
                )
            )
            return "\n".join(lines) + "\n"


class RoomManager:
    """In-memory + optional JSON-on-disk registry of active multiplayer rooms."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir
        self._lock = threading.RLock()
        self._rooms: dict[str, Room] = {}
        if data_dir is not None and data_dir.exists():
            for path in sorted(data_dir.glob("*.json")):
                try:
                    room = Room.load_file(path, data_dir)
                    self._rooms[room.room_id] = room
                except (ConfigError, RulesError, OSError, KeyError, ValueError):
                    continue

    def list_rooms(self) -> list[dict[str, Any]]:
        with self._lock:
            items = [r.summary() for r in self._rooms.values()]
        items.sort(key=lambda d: float(d["created_at"]), reverse=True)
        return items

    def get(self, room_id: str) -> Room:
        with self._lock:
            room = self._rooms.get(room_id)
        if room is None:
            raise RoomError(f"room {room_id!r} not found", 404)
        return room

    def create(self, payload: Mapping[str, Any]) -> Room:
        try:
            scenario, seed = scenario_from_match_spec(payload)
        except ConfigError as exc:
            raise RoomError(str(exc), 400) from exc
        room_id = secrets.token_hex(3)
        title = str(payload.get("title") or scenario.name)
        ai_delay_ms = int(payload.get("ai_delay_ms", 450))
        creator_id = str(payload["player_id"]) if payload.get("player_id") else None
        creator_name = str(payload["player_name"]) if payload.get("player_name") else None
        room = Room(
            room_id=room_id,
            title=title,
            spec=dict(payload),
            scenario=scenario,
            seed=seed,
            ai_delay_ms=ai_delay_ms,
            data_dir=self.data_dir,
            creator_id=creator_id,
            creator_name=creator_name,
        )
        with self._lock:
            self._rooms[room_id] = room
        return room
