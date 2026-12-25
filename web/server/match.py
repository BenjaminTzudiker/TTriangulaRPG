"""Multiplayer combat room state, event-sourced deterministic replay, AI pacing, and export."""

from __future__ import annotations

import contextlib
import json
import os
import queue
import secrets
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from stamina_engine.agents.broker import Broker
from stamina_engine.agents.decisions import Agent, CombatantView, UnshakenRequest
from stamina_engine.agents.scripted import make_agent
from stamina_engine.agents.wire import to_wire
from stamina_engine.core.errors import ConfigError, RulesError
from stamina_engine.engine.battle import Battle, BattleResult
from stamina_engine.engine.events import Event
from stamina_engine.engine.procedures.magic import apply_precast_spells
from stamina_engine.engine.timeline import place_everyone
from stamina_engine.experiments.metrics import attack_rows, decision_rows
from stamina_engine.experiments.runner import battle_for
from stamina_engine.experiments.scenario import Scenario
from stamina_engine.grid.los import cover, terrain_cover
from stamina_engine.grid.threat import body, threatened_by
from stamina_engine.model.equipment import load_table
from stamina_engine.model.state import Status
from stamina_engine.provenance import collect
from stamina_engine.rules.pricing import Pricing
from stamina_engine.rules.ruleset import RuleSet
from stamina_engine.spells.catalog import COMBAT_SPELLS, precast_mode_for

from web.server.catalog import (
    _normalized_map_text,
    resolve_match_spec,
    scenario_from_match_spec,
)
from web.server.library import CustomLibrary
from web.server.protocol import (
    battlefield_wire,
    combatant_card,
    decode_answer,
    encode_answer,
    full_request,
    request_kind,
)
from web.server.tabletop import TabletopRoom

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
        "forced_move",
        "sustain_keep",
        "unshaken",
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


@dataclass(frozen=True)
class RecordedUndo:
    ts: float
    player_id: str | None
    mode: str  # "human" | "step"
    round: int
    from_index: int
    to_index: int
    removed_answers: tuple[RecordedAnswer, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ts": self.ts,
            "player_id": self.player_id,
            "mode": self.mode,
            "round": self.round,
            "from_index": self.from_index,
            "to_index": self.to_index,
            "removed_count": len(self.removed_answers),
            "removed_answers": [a.to_dict() for a in self.removed_answers],
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> RecordedUndo:
        return cls(
            ts=float(d.get("ts", 0.0)),
            player_id=str(d["player_id"]) if d.get("player_id") is not None else None,
            mode=str(d.get("mode", "human")),
            round=int(d.get("round", 0)),
            from_index=int(d.get("from_index", 0)),
            to_index=int(d.get("to_index", 0)),
            removed_answers=tuple(
                RecordedAnswer.from_dict(a) for a in d.get("removed_answers", ())
            ),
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


@dataclass(frozen=True)
class _DashSlot:
    who: str
    pending: PendingDecision
    controller: str
    owner: str | None
    auto_pass: bool
    ai_wants_action: bool


_OUT_STATUSES = (Status.DEAD, Status.FLED, Status.SURRENDERED)


class _Await(Exception):
    def __init__(self, pending: PendingDecision) -> None:
        super().__init__(pending.who)
        self.pending = pending


@dataclass
class _Feed:
    recorded: list[RecordedAnswer]
    used: int = 0
    warm_from_round: int | None = None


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
        # Keep intra-turn AI planner state (_pending, _acted_round, _plan) synchronized for
        # the current round (even across >12 nested OA/block prompts) without recomputing
        # earlier historical rounds.
        if rec.by_ai and method in ("turn_command", "off_turn_move"):
            obs = getattr(req, "observation", None)
            obs_round = int(getattr(obs, "round", 0)) if obs is not None else 0
            should_warm = (
                obs_round >= self.feed.warm_from_round
                if self.feed.warm_from_round is not None
                else remaining <= 64
            )
            if should_warm:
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


def format_event(e: Event, *, uses_shock: bool = True) -> dict[str, Any]:
    """Serialize a single Event to JSON plus a crisp human-readable summary."""
    raw: dict[str, Any] = json.loads(e.to_json())
    kind = str(raw.get("event", ""))
    summary = _event_summary(kind, raw, uses_shock=uses_shock)
    return {**raw, "summary": summary}


def _fmt_parts(parts: Sequence[Any] | None) -> str:
    if not parts or len(parts) < 2 or len(parts) > 6:
        return ""
    return f" [{'+'.join(str(int(p)) for p in parts)}]"


def _fmt_spend_detail(
    *,
    amount: int = 0,
    parts: Sequence[Any] | None = None,
    before: int | None = None,
    after: int | None = None,
    held: int = 0,
    debt: int = 0,
    label: str = "stam",
) -> str:
    """Format a compact stamina spend breakdown with starting -> ending values."""
    parts_txt = _fmt_parts(parts)
    debt_txt = f", +{debt} debt" if debt > 0 else ""
    trans = f", {before} -> {after}" if before is not None and after is not None else ""
    if held > 0 and amount > 0:
        return (
            f"-{held + amount} {label} ({held} held + {amount} ready)"
            f"{trans}{debt_txt}"
        )
    if held > 0:
        return f"-{held} held {label}"
    if amount == 0:
        return f"0 {label}{trans}"
    return f"-{amount} {label}{parts_txt}{trans}{debt_txt}"


def format_event_log(events: Sequence[Event], *, uses_shock: bool = True) -> list[dict[str, Any]]:
    """Serialize an entire event log, pairing action events with their immediate `Spent`,
    `HoldSpent`, and `Indebted` records so compact and full logs both show exact stamina
    costs and starting -> ending values."""
    raws: list[dict[str, Any]] = [json.loads(e.to_json()) for e in events]
    n = len(raws)
    out: list[dict[str, Any]] = []

    def _spend_info(idx: int) -> tuple[int, list[int], int, int, int]:
        """Return `(amount, parts, before, after, owed)` for a `Spent` event at `idx`."""
        sp = raws[idx]
        amt = int(sp["amount"])
        after = int(sp["stamina_after"])
        owed = 0
        if (
            idx + 1 < n
            and raws[idx + 1].get("event") == "Indebted"
            and raws[idx + 1].get("who") == sp.get("who")
        ):
            owed = int(raws[idx + 1]["owed"])
        before = after + amt - owed
        parts = [int(p) for p in sp.get("parts") or ()]
        return amt, parts, before, after, owed

    for i, d in enumerate(raws):
        kind = str(d.get("event", ""))
        summary: str | None = None

        if kind == "Spent":
            amt, parts, before, after, owed = _spend_info(i)
            parts_txt = _fmt_parts(parts)
            debt_txt = f", +{owed} debt" if owed > 0 else ""
            summary = (
                f"{d['who']} spends {amt} stam{parts_txt} "
                f"({d['category']}, {before} -> {after}{debt_txt})."
            )

        elif kind == "OpportunityAvoided":
            mover = str(d["mover"])
            enemies = ", ".join(d["enemies"])
            if (
                i + 1 < n
                and raws[i + 1].get("event") == "Spent"
                and raws[i + 1].get("who") == mover
                and raws[i + 1].get("category") == "avoid"
            ):
                amt, parts, before, after, owed = _spend_info(i + 1)
                detail = _fmt_spend_detail(
                    amount=amt, parts=parts, before=before, after=after, debt=owed
                )
                summary = f"{mover} pays off {enemies} ({detail})."

        elif kind == "AttackDeclared":
            atk = str(d["attacker"])
            s = "s" if d["steps"] != 1 else ""
            if (
                i + 1 < n
                and raws[i + 1].get("event") == "Spent"
                and raws[i + 1].get("who") == atk
                and raws[i + 1].get("category") == "attack"
            ):
                amt, parts, before, after, owed = _spend_info(i + 1)
                sweep_note = ""
                if (
                    i + 2 < n
                    and raws[i + 2].get("event") == "Spent"
                    and raws[i + 2].get("who") == atk
                    and raws[i + 2].get("category") == "sweep"
                ):
                    sw_amt, _, _, sw_after, _ = _spend_info(i + 2)
                    amt += sw_amt
                    after = sw_after
                    sweep_note = f", +{sw_amt} sweep"
                detail = _fmt_spend_detail(
                    amount=amt, parts=parts, before=before, after=after, debt=owed
                )
                summary = (
                    f"{atk} attacks {d['target']} "
                    f"({d['steps']} step{s}, {detail}{sweep_note})."
                )

        elif kind == "OpportunityDeclared":
            atk = str(d["attacker"])
            s = "s" if d["steps"] != 1 else ""
            held = 0
            ready_info: tuple[int, list[int], int, int, int] | None = None
            j = i + 1
            while j < n:
                ev = raws[j]
                ek = str(ev.get("event", ""))
                if ek == "HoldSpent" and ev.get("who") == atk:
                    held += int(ev["tokens"])
                    j += 1
                    continue
                if ek == "HoldEnded" and ev.get("who") == atk and ev.get("reason") == "spent":
                    j += 1
                    continue
                if ek == "Spent" and ev.get("who") == atk and ev.get("category") == "opportunity":
                    ready_info = _spend_info(j)
                break
            if held > 0 or ready_info is not None:
                if ready_info is not None:
                    amt, parts, before, after, owed = ready_info
                    detail = _fmt_spend_detail(
                        amount=amt, parts=parts, before=before, after=after, held=held, debt=owed
                    )
                else:
                    detail = _fmt_spend_detail(held=held)
                summary = (
                    f"{atk} makes an OA on {d['target']} "
                    f"({d['steps']} step{s}, {d['weapon']}, {detail})."
                )

        elif kind == "ShotDeclared":
            shooter = str(d["shooter"])
            cov = {0: "no cover", 1: "half cover", 2: "3/4 cover"}.get(
                int(d["cover"]), str(d["cover"])
            )
            held = 0
            ready_info = None
            thrown_wpn: str | None = None
            j = i + 1
            while j < n:
                ev = raws[j]
                ek = str(ev.get("event", ""))
                if ek == "HoldSpent" and ev.get("who") == shooter:
                    held += int(ev["tokens"])
                    j += 1
                    continue
                if ek == "HoldEnded" and ev.get("who") == shooter and ev.get("reason") == "spent":
                    j += 1
                    continue
                if ek == "Spent" and ev.get("who") == shooter and ev.get("category") == "shot":
                    ready_info = _spend_info(j)
                    j += 1
                    continue
                if ek == "WeaponThrown" and ev.get("who") == shooter:
                    thrown_wpn = str(ev["weapon"])
                break
            verb = f"throws {thrown_wpn} at" if thrown_wpn else "shoots"
            if held > 0 or ready_info is not None:
                if ready_info is not None:
                    amt, parts, before, after, owed = ready_info
                    detail = _fmt_spend_detail(
                        amount=amt, parts=parts, before=before, after=after, held=held, debt=owed
                    )
                else:
                    detail = _fmt_spend_detail(held=held)
                summary = (
                    f"{shooter} {verb} {d['target']} "
                    f"({d['aims']} aim, {d['band']}, {cov}, {detail})."
                )
            elif thrown_wpn:
                summary = (
                    f"{shooter} {verb} {d['target']} "
                    f"({d['aims']} aim, {d['band']}, {cov})."
                )

        elif kind == "BlocksDeclared":
            defender = str(d["defender"])
            if (
                i + 1 < n
                and raws[i + 1].get("event") == "Spent"
                and raws[i + 1].get("who") == defender
                and raws[i + 1].get("category") == "block"
            ):
                amt, parts, before, after, owed = _spend_info(i + 1)
                detail = _fmt_spend_detail(
                    amount=amt, parts=parts, before=before, after=after, debt=owed
                )
                summary = (
                    f"{defender} blocks: {d['perfect']} perfect, {d['grazing']} grazing "
                    f"({detail})."
                )
            elif int(d["perfect"]) == 0 and int(d["grazing"]) == 0:
                summary = f"{defender} blocks: 0 perfect, 0 grazing (0 stam)."

        elif kind == "Moved":
            who = str(d["who"])
            verb_m = {"free": "moves", "extra": "strides", "off_turn": "dashes"}
            how = verb_m.get(str(d["how"]), "moves")
            if (
                i > 0
                and raws[i - 1].get("event") == "Spent"
                and raws[i - 1].get("who") == who
                and raws[i - 1].get("category") in ("extra_move", "off_turn_move")
            ):
                amt, parts, before, after, owed = _spend_info(i - 1)
                lbl = "move stam" if raws[i - 1].get("category") == "extra_move" else "stam"
                detail = _fmt_spend_detail(
                    amount=amt, parts=parts, before=before, after=after, debt=owed, label=lbl
                )
                summary = f"{who} {how} {d['frm']} -> {d['to']} ({detail})."

        elif kind == "Dived":
            target = str(d["target"])
            cov = {0: "no cover", 1: "half cover", 2: "3/4 cover"}.get(
                int(d["cover"]), str(d["cover"])
            )
            for back in (i - 1, i - 2):
                if (
                    back >= 0
                    and raws[back].get("event") == "Spent"
                    and raws[back].get("who") == target
                    and raws[back].get("category") == "off_turn_move"
                ):
                    amt, parts, before, after, owed = _spend_info(back)
                    detail = _fmt_spend_detail(
                        amount=amt, parts=parts, before=before, after=after, debt=owed
                    )
                    summary = f"{target} reacts into {cov} ({detail})."
                    break

        elif kind == "ProneChanged":
            who = str(d["who"])
            act = "drops prone" if d.get("prone") else "stands up"
            if (
                i > 0
                and raws[i - 1].get("event") == "Spent"
                and raws[i - 1].get("who") == who
                and raws[i - 1].get("category")
                in ("extra_move", "off_turn_move", "stand_up", "drop_prone")
            ):
                amt, parts, before, after, owed = _spend_info(i - 1)
                detail = _fmt_spend_detail(
                    amount=amt, parts=parts, before=before, after=after, debt=owed
                )
                summary = f"{who} {act} ({detail})."

        elif kind == "Drew":
            who = str(d["who"])
            for adj in (i - 1, i + 1):
                if (
                    0 <= adj < n
                    and raws[adj].get("event") == "Spent"
                    and raws[adj].get("who") == who
                    and raws[adj].get("category") == "draw"
                ):
                    amt, parts, before, after, owed = _spend_info(adj)
                    detail = _fmt_spend_detail(
                        amount=amt, parts=parts, before=before, after=after, debt=owed
                    )
                    summary = f"{who} switches loadout to {d['loadout']} ({detail})."
                    break

        elif kind == "AbilityUsed":
            who = str(d["who"])
            abil = str(d["ability"])
            for adj in (i - 1, i + 1, i - 2):
                if (
                    0 <= adj < n
                    and raws[adj].get("event") == "Spent"
                    and raws[adj].get("who") == who
                    and str(raws[adj].get("category", "")).startswith("ability:")
                ):
                    amt, parts, before, after, owed = _spend_info(adj)
                    detail = _fmt_spend_detail(
                        amount=amt, parts=parts, before=before, after=after, debt=owed
                    )
                    summary = f"{who} uses {abil} ({d['window']}, {detail})."
                    break

        elif kind == "DyingHelped":
            helper = str(d["helper"])
            res = "stabilizes" if d["succeeded"] else "fails to stabilize"
            for adj in (i - 1, i + 1):
                if (
                    0 <= adj < n
                    and raws[adj].get("event") == "Spent"
                    and raws[adj].get("who") == helper
                    and raws[adj].get("category") == "help"
                ):
                    amt, parts, before, after, owed = _spend_info(adj)
                    detail = _fmt_spend_detail(
                        amount=amt, parts=parts, before=before, after=after, debt=owed
                    )
                    summary = (
                        f"{helper} {res} {d['target']} (roll {d['total']}, {detail})."
                    )
                    break

        if summary is None:
            summary = _event_summary(kind, d, uses_shock=uses_shock)
        out.append({**d, "summary": summary})
    return out


def _event_summary(kind: str, d: Mapping[str, Any], *, uses_shock: bool = True) -> str:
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
        verb = {
            "free": "moves",
            "extra": "strides",
            "off_turn": "dashes",
            "teleport": "teleports",
        }
        how = verb.get(str(d["how"]), "moves")
        return f"{d['who']} {how} {d['frm']} -> {d['to']}."
    if kind == "ForcedMoved":
        return f"{d['by']} forces {d['who']} {d['frm']} -> {d['to']}."
    if kind == "AttackDeclared":
        s = "s" if d["steps"] != 1 else ""
        return f"{d['attacker']} attacks {d['target']} ({d['steps']} step{s})."
    if kind == "OpportunityDeclared":
        s = "s" if d["steps"] != 1 else ""
        return (
            f"{d['attacker']} makes an OA on {d['target']} "
            f"({d['steps']} step{s}, {d['weapon']})."
        )
    if kind == "OpportunityDeclined":
        return f"{d['attacker']} declines OA against {d['target']}."
    if kind == "OpportunityUnavailable":
        reason_map = {
            "no_stamina": "not enough stamina",
            "cap_too_low": "weapon cost exceeds OA cap",
            "needs_hold": "unarmed OA requires a hold",
            "off_balance": "off-balance (held stamina only)",
            "no_oa_after_intercept": "used Intercept this phase",
            "no_weapon": "no melee weapon in reach",
            "unavailable": "unable to make an OA",
        }
        reason_txt = reason_map.get(str(d.get("reason", "")), str(d.get("reason", "")))
        return f"{d['attacker']} cannot make OA against {d['target']} ({reason_txt})."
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
        bits: list[str] = []
        tb = int(d.get("through_blocks", 0))
        lk = int(d.get("leaked", 0))
        if tb > 0:
            bits.append(f"{tb} unblocked")
        if lk > 0:
            bits.append(f"{lk} grazing")
        hit_str = " + ".join(bits) if bits else "all blocked"
        mods = [f"{d['armor_applied']} armor"]
        if int(d.get("crit_dice", 0)) > 0:
            mods.append(f"{d['crit_dice']} crit")
        detail = f"{d['damage']} dmg: {hit_str}, {', '.join(mods)}"
        if d["injury"] > 0:
            return f"{d['target']} takes {d['injury']} injury ({detail})."
        return f"{d['target']} stops {d['attacker']}'s strike (0 injury; {detail})."
    if kind == "Injured":
        dmg = int(d["damage"])
        hp_after = int(d["hp_after"])
        hp_before = hp_after + dmg
        st = f" [{d['status_after']}]" if d["status_after"] != "active" else ""
        return (
            f"{d['who']} loses {dmg} HP "
            f"(HP {hp_before} -> {hp_after}, stam {d['stamina_after']}){st}."
        )
    if kind == "Spent":
        amt = int(d["amount"])
        after = int(d["stamina_after"])
        before = after + amt
        parts_txt = _fmt_parts(d.get("parts"))
        return f"{d['who']} spends {amt} stam{parts_txt} ({d['category']}, {before} -> {after})."
    if kind == "Indebted":
        return f"{d['who']} takes {d['owed']} stamina debt (debt {d['debt_after']})."
    if kind == "DebtPaid":
        return f"{d['who']} pays off {d['amount']} stamina debt (debt {d['debt_after']})."
    if kind == "Recovered":
        amt = int(d["amount"])
        after = int(d["stamina_after"])
        before = after - amt
        wasted = f", {d['wasted']} capped" if d["wasted"] else ""
        return f"{d['who']} recovers +{amt} stam ({before} -> {after}{wasted})."
    if kind == "RecoverySkipped":
        return f"{d['who']} skips recovery ({d['reason']})."
    if kind == "OpportunityProvoked":
        return (
            f"{d['mover']} provokes OA check at {d['square']} from {', '.join(d['enemies'])}."
        )
    if kind == "OpportunityAvoided":
        return f"{d['mover']} pays off {', '.join(d['enemies'])}."
    if kind == "HoldSet":
        tgt = "entire reach" if d["target"] == "*" else d["target"]
        tok = int(d["tokens"])
        after = int(d["stamina_after"])
        before = after + tok
        return f"{d['who']} holds {tok} stam on {tgt} (ready {before} -> {after})."
    if kind == "HoldEnded":
        tgt = "entire reach" if d["target"] == "*" else d["target"]
        rem = int(d.get("remaining", 0))
        rem_txt = f", {rem} returning" if rem > 0 else ""
        return f"{d['who']}'s hold on {tgt} ends ({d['reason']}{rem_txt})."
    if kind == "HoldSpent":
        tgt = "entire reach" if d["target"] == "*" else d["target"]
        return f"{d['who']} spends {d['tokens']} held stam on {tgt}."
    if kind == "HoldShifted":
        tr = ", ".join(f"{k}:{v}" for k, v in d.get("transfers", ()))
        return f"{d['who']} shifts held stam from {d['source']} -> {tr} (Fluid Reserve)."
    if kind == "EscalationAdded":
        src = str(d.get("source", "")).replace("_", " ")
        return f"{d['who']} gains +{d['amount']} escalation ({src}, now +{d['actions_after']})."
    if kind == "LockedDown":
        mode = str(d.get("mode", ""))
        extra = " (free movement ended)" if mode == "free" else f" ({mode} halted)"
        return f"{d['attacker']} locks down {d['target']} at {d['square']}{extra}!"
    if kind == "HoldsReturned":
        tok = int(d["tokens"])
        after = int(d["stamina_after"])
        before = after - tok
        return f"{d['who']} regains {tok} returning stam ({before} -> {after})."
    if kind == "Drew":
        return f"{d['who']} switches loadout to {d['loadout']} ({d['cost']} stam)."
    if kind == "WeaponThrown":
        hand_txt = "off-hand" if d.get("hand") == "off" else "main hand"
        return f"{d['who']} throws {d['weapon']} ({hand_txt} now empty)."
    if kind == "AbilityUsed":
        if d.get("window") == "stay_up":
            lbl = str(d["ability"]).replace("_", " ").title()
            return f"{d['who']} stays active via {lbl}!"
        if d.get("window") == "abjuration_ward":
            return f"{d['who']} drains Arcane Ward ({d['ability']})."
        return f"{d['who']} uses {d['ability']} ({d['window']})."
    if kind == "ProneChanged":
        return f"{d['who']} drops prone." if d.get("prone") else f"{d['who']} stands up."
    if kind == "DyingRolled":
        if not uses_shock:
            return f"{d['who']} dying roll {d['total']} -> {d['status_after']}."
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
    if kind == "SpellDeclared":
        sp_id = str(d.get("spell", ""))
        sp_name = COMBAT_SPELLS[sp_id].name if sp_id in COMBAT_SPELLS else sp_id
        tgts = d.get("targets") or ()
        tgt_txt = f" -> {', '.join(tgts)}" if tgts else ""
        if not tgt_txt and d.get("center") is not None:
            tgt_txt = f" at {d['center']}"
        sust = int(d.get("sustain", 0))
        sust_txt = f", Sustain {sust}" if sust > 0 else ""
        aims = int(d.get("aims", 0))
        aim_txt = f" +{aims} aim" if aims > 0 else ""
        return f"{d['caster']} casts {sp_name}{tgt_txt}{aim_txt} ({d['cost']} stam{sust_txt})."
    if kind == "SpellCancelled":
        sp_id = str(d.get("spell", ""))
        sp_name = COMBAT_SPELLS[sp_id].name if sp_id in COMBAT_SPELLS else sp_id
        return f"{d['caster']}'s {sp_name} cancelled ({d['reason']})."
    if kind == "SpellSustained":
        sp_id = str(d.get("spell", ""))
        sp_name = COMBAT_SPELLS[sp_id].name if sp_id in COMBAT_SPELLS else sp_id
        return (
            f"{d['caster']} sustains {sp_name} ({d['cost']} held stam, "
            f"ready -> {d['stamina_after']})."
        )
    if kind == "SpellSustainEnded":
        sp_id = str(d.get("spell", ""))
        sp_name = COMBAT_SPELLS[sp_id].name if sp_id in COMBAT_SPELLS else sp_id
        ret = "returned to ready" if d.get("returned_to_ready") else "returning"
        return f"{d['caster']}'s {sp_name} sustain ends ({d['reason']}, {ret})."
    if kind == "SpellSustainSuppressed":
        sp_id = str(d.get("spell", ""))
        sp_name = COMBAT_SPELLS[sp_id].name if sp_id in COMBAT_SPELLS else sp_id
        st = "suppressed (out of INT leash)" if d.get("suppressed") else "resumed"
        return f"{d['caster']}'s {sp_name} {st}."
    if kind == "SpellBuffApplied":
        sp_id = str(d.get("spell", ""))
        sp_name = COMBAT_SPELLS[sp_id].name if sp_id in COMBAT_SPELLS else sp_id
        return f"{sp_name} ({d['caster']} -> {d['target']}): {d['detail']}."
    if kind == "MentalRolled":
        sp_id = str(d.get("spell", ""))
        sp_name = COMBAT_SPELLS[sp_id].name if sp_id in COMBAT_SPELLS else sp_id
        crit = f", {d['crit_dice']} crit!" if d.get("crit_dice") else ""
        return (
            f"{d['caster']} rolls {sp_name} vs {d['target']}: "
            f"{d['faces']} -> {d['total']}{crit}."
        )
    if kind == "MentalResolved":
        sp_id = str(d.get("spell", ""))
        sp_name = COMBAT_SPELLS[sp_id].name if sp_id in COMBAT_SPELLS else sp_id
        thr = int(d.get("threshold", 0))
        if thr == 0:
            return f"{d['target']} resists {d['caster']}'s {sp_name} (0 unblocked)."
        return (
            f"{d['target']} suffers {sp_name} ({d['unblocked']} unblocked, "
            f"{thr}+: {d['effect']})."
        )
    if kind == "BarrierCreated":
        return (
            f"{d['caster']} raises barrier ({d['barrier_id']}, "
            f"{d['hp']} HP, {len(d.get('cells', ()))} sq)."
        )
    if kind == "BarrierDamaged":
        return (
            f"{d['attacker']} strikes {d['barrier_id']} for {d['damage']} dmg "
            f"({d['hp_after']} HP left)."
        )
    if kind == "BarrierDestroyed":
        return f"Barrier {d['barrier_id']} ({d['caster']}) shatters!"
    if kind == "UnshakenPreserved":
        return (
            f"{d['who']} stays Unshaken (keeps {d['kept']} held stam, "
            f"drops {d['dropped']})."
        )
    if kind == "Collapsed":
        return f"{d['who']} falls incapacitated at {d['hp']} HP."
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
        persist: bool = True,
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
        self.undos: list[RecordedUndo] = []
        self._subscribers: list[queue.Queue[int]] = []
        self._battle: Battle | None = None
        self._pending: PendingDecision | None = None
        self._result: BattleResult | None = None
        self._ai_timer: threading.Timer | None = None
        self._ai_gen: int = 0
        self._ai_paused: bool = False
        # Cached (answers_len, who, kind, encoded) computed when pausing before a visible AI step,
        # so we never invoke a stateful AI agent twice on the same decision!
        self._staged_ai: tuple[int, str, str, dict[str, Any]] | None = None
        # Freeform initiative-tiebroken Dash Phase transient intents for the current sub-round.
        self._dash_key: tuple[int, tuple[str, ...]] | None = None
        self._dash_passed: set[str] = set()
        self._dash_claimed: set[str] = set()
        self._dash_yielded: dict[str, set[str]] = {}
        self._dash_reopened_by: dict[str, str] = {}
        self._dash_active: str | None = None
        self._dash_must_commit_who: str | None = None
        self._dash_slots_cache: (
            tuple[
                int,
                tuple[str, ...],
                tuple[tuple[str, str, str | None, bool], ...],
                list[_DashSlot],
            ]
            | None
        ) = None
        self._defense_cache: tuple[int, str, str, dict[str, Any] | None] | None = None

        # Default seat layout: first team is human (claimed by creator if provided),
        # remaining teams start as their scenario AI (or room-level `ai_agent` override).
        first_team = scenario.combatants[0].team if scenario.combatants else ""
        seat_overrides = spec.get("seats") if isinstance(spec.get("seats"), Mapping) else {}
        room_ai_raw = spec.get("ai_agent")
        room_ai: str | dict[str, Any] | None = None
        if isinstance(room_ai_raw, str) and room_ai_raw:
            room_ai = room_ai_raw
        elif isinstance(room_ai_raw, Mapping):
            room_ai = dict(room_ai_raw)
        if room_ai is not None:
            make_agent(
                dict(room_ai) if not isinstance(room_ai, str) else room_ai,
                scenario.rules,
            )
        self.seats: dict[str, Seat] = {}
        for c in scenario.combatants:
            if room_ai is not None:
                default_ai: str | dict[str, Any] = (
                    room_ai if isinstance(room_ai, str) else dict(room_ai)
                )
            else:
                default_ai = c.agent if isinstance(c.agent, str) else dict(c.agent)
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
        if persist:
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
            "undos": [u.to_dict() for u in self.undos],
        }
        tmp.write_text(json.dumps(payload, indent=2))
        os.replace(tmp, path)

    @classmethod
    def load_file(
        cls, path: Path, data_dir: Path, library: CustomLibrary | None = None
    ) -> Room:
        data = json.loads(path.read_text())
        spec = dict(data["spec"])
        spec["seed"] = int(data["seed"])
        scenario, seed = scenario_from_match_spec(spec, library)
        room = cls(
            room_id=str(data["room_id"]),
            title=str(data.get("title") or scenario.name),
            spec=spec,
            scenario=scenario,
            seed=seed,
            ai_delay_ms=int(data.get("ai_delay_ms", 450)),
            data_dir=data_dir,
            persist=False,
        )
        with room.lock:
            room.created_at = float(data.get("created_at", time.time()))
            room.players = {str(k): str(v) for k, v in dict(data.get("players", {})).items()}
            for cid, sdata in dict(data.get("seats", {})).items():
                if cid in room.seats:
                    room.seats[cid] = Seat.from_dict(sdata)
            room.answers = [RecordedAnswer.from_dict(a) for a in data.get("answers", [])]
            room.undos = [RecordedUndo.from_dict(u) for u in data.get("undos", [])]
            room.phase = str(data.get("phase", "lobby"))
            if room.phase in ("active", "over"):
                room._evaluate_locked(warm_from_round=None)
            else:
                room._build_lobby_preview_locked()
        return room

    # --- core engine evaluation ------------------------------------------------------

    def _build_lobby_preview_locked(self) -> None:
        battle = battle_for(self.scenario, self.seed, check=True)
        place_everyone(battle)
        apply_precast_spells(battle)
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

    def _evaluate_locked(self, *, warm_from_round: int | None = -1) -> None:
        self._staged_ai = None
        self._defense_cache = None
        if warm_from_round == -1:
            warm = self._battle.state.round if self._battle is not None else None
        else:
            warm = warm_from_round
        feed = _Feed(self.answers, warm_from_round=warm)
        battle = self._build_replay_battle_locked(feed)
        try:
            result = battle.run()
        except _Await as exc:
            self._battle = battle
            self._pending = exc.pending
            self._result = None
            self.phase = "active"
            if exc.pending.kind in ("turn", "off_turn"):
                self._dash_must_commit_who = None
        else:
            self._battle = battle
            self._pending = None
            self._result = result
            self.phase = "over"
            self._dash_must_commit_who = None

    @staticmethod
    def _is_silent_ai(kind: str, encoded: Mapping[str, Any]) -> bool:
        """True for invisible AI bookkeeping/no-ops that shouldn't burn an animation beat."""
        if kind in ("off_turn", "react", "react_draw", "ability", "force_move"):
            return encoded.get("action") == "pass"
        if kind == "turn":
            return encoded.get("action") == "end"
        if kind == "holds":
            return not encoded.get("tokens") and not int(encoded.get("reach", 0))
        if kind == "avoid":
            return not encoded.get("enemies")
        if kind == "take_oa":
            return int(encoded.get("steps", 0)) == 0
        if kind == "sustain_keep":
            return not encoded.get("drop")
        return False

    def _compute_ai_encoded_locked(self, pending: PendingDecision) -> dict[str, Any]:
        fn = getattr(pending.ai_agent, pending.method, None)
        if fn is None:
            if pending.kind == "holds":
                return {"tokens": {}}
            if pending.kind in ("react_draw", "force_move"):
                return {"action": "pass"}
            if pending.kind == "sustain_keep":
                return {"drop": []}
            if pending.kind == "unshaken" and isinstance(pending.request, UnshakenRequest):
                rem = pending.request.budget
                kept_sus: list[str] = []
                for sus in pending.request.sustained:
                    if sus.held <= rem:
                        kept_sus.append(sus.id)
                        rem -= sus.held
                kept_reach = min(pending.request.reach_hold, rem)
                rem -= kept_reach
                kept_holds: dict[str, int] = {}
                for tid, amt in pending.request.holds.items():
                    if rem <= 0:
                        break
                    take = min(amt, rem)
                    if take > 0:
                        kept_holds[tid] = take
                        rem -= take
                return {"holds": kept_holds, "reach": kept_reach, "sustains": kept_sus}
            raise RulesError(f"AI agent lacks handler {pending.method!r}")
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
        return encode_answer(pending.kind, raw)

    def _cancel_ai_timer_locked(self) -> None:
        self._ai_gen += 1
        if self._ai_timer is not None:
            self._ai_timer.cancel()
            self._ai_timer = None

    def _ensure_ai_scheduled_locked(self) -> None:
        """Schedule the next paced AI step if an AI seat currently has priority."""
        if (
            self.phase != "active"
            or self._pending is None
            or self._ai_paused
            or self.seats[self._pending.who].controller != "ai"
            or self.ai_delay_ms <= 0
        ):
            self._cancel_ai_timer_locked()
            return
        self._cancel_ai_timer_locked()
        gen = self._ai_gen
        timer = threading.Timer(
            self.ai_delay_ms / 1000.0,
            self._on_ai_timer,
            args=(gen,),
        )
        timer.daemon = True
        self._ai_timer = timer
        timer.start()

    def _advance_auto_and_schedule_locked(self, *, run_one_visible_ai: bool = False) -> None:
        """Apply human auto-pass off-turn settings, skip silent AI no-ops at 0ms, and
        either run instant AI (ai_delay_ms == 0) or schedule one paced visible AI beat."""
        steps = 0
        visible_budget = 1 if run_one_visible_ai else 0
        pair_followup = False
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
            if seat.controller == "ai" and not self._ai_paused:
                if self.ai_delay_ms <= 0:
                    encoded = self._take_or_compute_ai_locked(pending)
                    self._record_ai_locked(pending, encoded)
                    self._evaluate_locked()
                    steps += 1
                    continue
                encoded = self._take_or_compute_ai_locked(pending)
                silent = self._is_silent_ai(pending.kind, encoded)
                is_followup = pair_followup and pending.kind in ("steps", "aim")
                if silent or is_followup:
                    self._record_ai_locked(pending, encoded)
                    self._evaluate_locked()
                    if is_followup:
                        pair_followup = False
                    steps += 1
                    continue
                if visible_budget > 0:
                    self._record_ai_locked(pending, encoded)
                    # Pair attack/shoot target declaration with its immediate steps/aim roll.
                    pair_followup = pending.kind in ("turn", "off_turn") and encoded.get(
                        "action"
                    ) in ("attack", "shoot")
                    visible_budget -= 1
                    self._evaluate_locked()
                    steps += 1
                    continue
                # Stage this visible AI decision so the timer commits it without re-running
                # the stateful AI planner a second time on the same pending turn.
                self._staged_ai = (len(self.answers), pending.who, pending.kind, encoded)
            break

        self.revision += 1
        self._persist_locked()
        self._notify_locked()
        self._ensure_ai_scheduled_locked()

    def _take_or_compute_ai_locked(self, pending: PendingDecision) -> dict[str, Any]:
        staged = self._staged_ai
        if (
            staged is not None
            and staged[0] == len(self.answers)
            and staged[1] == pending.who
            and staged[2] == pending.kind
        ):
            self._staged_ai = None
            return staged[3]
        self._staged_ai = None
        return self._compute_ai_encoded_locked(pending)

    def _record_ai_locked(self, pending: PendingDecision, encoded: dict[str, Any]) -> None:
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

    def _on_ai_timer(self, expected_gen: int) -> None:
        try:
            with self.lock:
                if (
                    self._ai_gen != expected_gen
                    or self.phase != "active"
                    or self._ai_paused
                    or self._pending is None
                    or self.seats[self._pending.who].controller != "ai"
                ):
                    return
                self._ai_timer = None
                self._advance_auto_and_schedule_locked(run_one_visible_ai=True)
        except Exception as exc:  # noqa: BLE001
            print(f"[room {self.room_id}] AI timer error: {exc}", file=sys.stderr, flush=True)

    # --- mutating commands -----------------------------------------------------------

    def join(self, player_id: str, name: str) -> dict[str, Any]:
        clean = name.strip()[:32] or "Player"
        with self.lock:
            self.players[player_id] = clean
            self.revision += 1
            self._persist_locked()
            self._notify_locked()
            # Never let a player join/reconnect orphan an active AI turn.
            if self.phase == "active" and self._ai_timer is None:
                self._ensure_ai_scheduled_locked()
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
        precast_spells: Sequence[str] | None = None,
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
            if precast_spells is not None:
                if self.phase != "lobby":
                    raise RoomError("pre-cast spells can only be changed in the lobby", 409)
                comb = next(c for c in self.scenario.combatants if c.id == combatant_id)
                cat_ver = self.scenario.rules.resources.spell_catalog_version()
                known = set(comb.build.spells)
                teammates = {c.id for c in self.scenario.combatants if c.team == comb.team}
                normalized: list[str] = []
                for raw_item in precast_spells:
                    item = str(raw_item).strip()
                    if not item:
                        continue
                    sid, _, raw_tgt = item.partition(":")
                    mode = precast_mode_for(sid, cat_ver)
                    if mode == "none":
                        raise RoomError(
                            f"{sid!r} cannot be pre-cast under {self.scenario.rules.name}"
                        )
                    if sid not in known:
                        raise RoomError(f"{combatant_id} does not know spell {sid!r}")
                    if mode == "ally" and raw_tgt:
                        if raw_tgt not in teammates:
                            raise RoomError(
                                f"pre-cast target {raw_tgt!r} is not on {combatant_id}'s team"
                            )
                        entry_str = sid if raw_tgt == combatant_id else f"{sid}:{raw_tgt}"
                    else:
                        entry_str = sid
                    if entry_str not in normalized:
                        normalized.append(entry_str)
                new_combs = tuple(
                    replace(c, precast_spells=tuple(normalized)) if c.id == combatant_id else c
                    for c in self.scenario.combatants
                )
                self.scenario = replace(self.scenario, combatants=new_combs)
                raw_ov = self.spec.get("precast_overrides")
                ov_map: dict[str, list[str]] = (
                    {str(k): list(v) for k, v in raw_ov.items() if isinstance(v, list | tuple)}
                    if isinstance(raw_ov, Mapping)
                    else {}
                )
                ov_map[combatant_id] = list(normalized)
                self.spec["precast_overrides"] = ov_map
                raw_sc_combs = self.spec.get("combatants")
                if isinstance(raw_sc_combs, list):
                    for raw_c in raw_sc_combs:
                        if isinstance(raw_c, dict) and str(raw_c.get("id")) == combatant_id:
                            if normalized:
                                raw_c["precast_spells"] = list(normalized)
                            else:
                                raw_c.pop("precast_spells", None)
                self._build_lobby_preview_locked()

            self._reset_dash_state_locked()
            self._dash_must_commit_who = None
            if self.phase == "active":
                self._ai_paused = False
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
            self._ai_paused = False
            if self.phase == "active":
                self._advance_auto_and_schedule_locked()
            else:
                self.revision += 1
                self._persist_locked()
                self._notify_locked()

    def start(self, requester_id: str | None = None) -> dict[str, Any]:
        with self.lock:
            if self.phase != "lobby":
                return self.snapshot(requester_id)
            self.phase = "active"
            self._ai_paused = False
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
                if (
                    pending.kind == "off_turn"
                    and not getattr(pending.request, "bundled", False)
                    and (
                        self._dash_active is not None
                        or self._dash_claimed
                        or self._dash_passed
                        or self._dash_reopened_by
                    )
                ):
                    if applied > 0:
                        break
                    raise RoomError(
                        "use /dash while a dash phase sub-round is in progress", 409
                    )
                try:
                    decoded = decode_answer(pending.request, raw_ans, self.scenario.rules)
                    _validate_answer(pending.who, pending.method, pending.request, decoded, pricing)
                except RulesError as exc:
                    if applied > 0:
                        break
                    raise RoomError(str(exc), 400) from exc
                canonical = encode_answer(pending.kind, decoded)
                if self._dash_must_commit_who == pending.who:
                    if pending.kind == "steps" and int(canonical.get("steps", 0)) == 0:
                        if applied > 0:
                            break
                        raise RoomError(
                            f"{pending.who} won dash priority and must commit at least 1 step",
                            409,
                        )
                    if pending.kind == "aim" and int(canonical.get("aims", 0)) < 0:
                        if applied > 0:
                            break
                        raise RoomError(
                            f"{pending.who} won dash priority and cannot cancel the shot",
                            409,
                        )
                    if pending.kind in ("steps", "aim"):
                        self._dash_must_commit_who = None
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
                self._reset_dash_state_locked()
                self._ai_paused = False
                self._advance_auto_and_schedule_locked()
            return self.snapshot(player_id)

    def undo(self, player_id: str | None = None, *, mode: str = "human") -> dict[str, Any]:
        with self.lock:
            if not self.answers:
                raise RoomError("nothing to undo", 409)
            self._cancel_ai_timer_locked()
            from_idx = len(self.answers)
            cur_round = self._battle.state.round if self._battle is not None else 0
            if mode == "step":
                cut = from_idx - 1
            else:
                # Rewind back to and including the last non-auto human decision.
                idx = from_idx - 1
                while idx >= 0 and (self.answers[idx].by_ai or self.answers[idx].auto):
                    idx -= 1
                cut = 0 if idx < 0 else idx
            removed = tuple(self.answers[cut:])
            del self.answers[cut:]
            self.undos.append(
                RecordedUndo(
                    ts=time.time(),
                    player_id=player_id,
                    mode=mode,
                    round=cur_round,
                    from_index=from_idx,
                    to_index=len(self.answers),
                    removed_answers=removed,
                )
            )
            self._reset_dash_state_locked()
            self._dash_must_commit_who = None
            self.phase = "active"
            self._evaluate_locked(warm_from_round=None)
            self._ai_paused = bool(
                self._pending is not None and self.seats[self._pending.who].controller == "ai"
            )
            self.revision += 1
            self._persist_locked()
            self._notify_locked()
            return self.snapshot(player_id)

    def step_ai_once(self, player_id: str | None = None) -> dict[str, Any]:
        """Advance one visible AI beat and resume paced AI execution."""
        with self.lock:
            if self.phase != "active" or self._pending is None:
                return self.snapshot(player_id)
            self._ai_paused = False
            if self.seats[self._pending.who].controller == "ai":
                self._advance_auto_and_schedule_locked(run_one_visible_ai=True)
            return self.snapshot(player_id)

    # --- read views & exports --------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        with self.lock:
            return {
                "room_id": self.room_id,
                "room_type": "tactical",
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
        eq_table = load_table(self.scenario.table_name)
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
            cards.append(
                combatant_card(
                    view,
                    shock=c.dying.shock if battle.rules.dying.uses_shock() else None,
                    dying=c.dying.in_shock,
                    stabilized=(
                        not c.dying.dead
                        and not c.dying.in_shock
                        and (c.hp < 0 or (c.hp == 0 and not c.active))
                    ),
                    rules=battle.rules,
                    table=eq_table,
                    skip_next_recovery=c.skip_next_recovery,
                    opportunist_used=c.opportunist_used,
                    press_wound_used=c.press_wound_used,
                    measured_tempo_used=c.measured_tempo_used,
                    closing_charge_used=c.closing_charge_used,
                    circle_guard_used=(c.circle_guard_turn_used or c.circle_guard_opp_used),
                    main_thrown=c.main_thrown,
                    off_thrown=c.off_thrown,
                )
            )
        return cards

    def _lookahead_locked(self, extra: list[RecordedAnswer]) -> PendingDecision | None:
        """Pure throwaway replay with `extra` answers appended; never mutates room state."""
        warm = self._battle.state.round if self._battle is not None else None
        feed = _Feed([*self.answers, *extra], warm_from_round=warm)
        battle = self._build_replay_battle_locked(feed)
        try:
            battle.run()
        except _Await as exc:
            return exc.pending
        return None

    def _consolidated_defense_locked(self, pending: PendingDecision) -> dict[str, Any] | None:
        """When defender faces pre-block reaction windows (`react_draw` and/or `before_blocks`
        abilities like Second Wind), look ahead past passing them to attach the upcoming
        `BlocksRequest` so the UI can present one unified defense menu."""
        if pending.kind not in ("react_draw", "ability"):
            return None
        if (
            pending.kind == "react_draw"
            and getattr(pending.request, "reason", "reaction") != "reaction"
        ):
            return None
        if pending.kind == "ability":
            win = getattr(pending.request, "window", None)
            if win not in ("before_blocks", "bind_the_blade", "arcane_shield"):
                return None
            if win == "arcane_shield":
                facts = getattr(pending.request, "facts", {})
                if facts.get("target") != pending.who:
                    return None
        cached = self._defense_cache
        if (
            cached is not None
            and cached[0] == len(self.answers)
            and cached[1] == pending.who
            and cached[2] == pending.kind
        ):
            return cached[3]
        cur: PendingDecision | None = pending
        extra: list[RecordedAnswer] = []
        reactions: list[dict[str, Any]] = []
        pass_prefix: list[dict[str, Any]] = []
        found: dict[str, Any] | None = None
        for _ in range(6):
            if cur is None or cur.who != pending.who:
                break
            if cur.kind == "react_draw":
                reactions.append(
                    {
                        "kind": "react_draw",
                        "who": cur.who,
                        "draws": to_wire(getattr(cur.request, "draws", ())),
                        "pass_prefix": list(pass_prefix),
                    }
                )
                step_pass = {"who": cur.who, "kind": "react_draw", "answer": {"action": "pass"}}
                pass_prefix.append(step_pass)
                extra.append(RecordedAnswer(cur.who, "react_draw", {"action": "pass"}))
            elif (
                cur.kind == "ability"
                and getattr(cur.request, "window", None)
                in ("before_blocks", "bind_the_blade", "arcane_shield")
            ):
                if (
                    getattr(cur.request, "window", None) == "arcane_shield"
                    and getattr(cur.request, "facts", {}).get("target") != cur.who
                ):
                    break
                reactions.append(
                    {
                        "kind": "ability",
                        "who": cur.who,
                        "window": str(getattr(cur.request, "window", "before_blocks")),
                        "options": to_wire(getattr(cur.request, "options", ())),
                        "facts": to_wire(getattr(cur.request, "facts", {})),
                        "pass_prefix": list(pass_prefix),
                    }
                )
                step_pass = {"who": cur.who, "kind": "ability", "answer": {"action": "pass"}}
                pass_prefix.append(step_pass)
                extra.append(RecordedAnswer(cur.who, "ability", {"action": "pass"}))
            elif cur.kind == "blocks":
                found = {
                    "who": pending.who,
                    "reactions": reactions,
                    "pass_prefix": pass_prefix,
                    "blocks_request": full_request(cur.request, self.scenario.rules),
                }
                break
            else:
                break
            cur = self._lookahead_locked(extra)
        self._defense_cache = (len(self.answers), pending.who, pending.kind, found)
        return found

    def _reset_dash_state_locked(self) -> None:
        self._dash_key = None
        self._dash_passed.clear()
        self._dash_claimed.clear()
        self._dash_yielded.clear()
        self._dash_reopened_by.clear()
        self._dash_active = None
        self._dash_slots_cache = None

    def _is_dash_bundled_locked(self) -> bool:
        return (
            self.phase == "active"
            and self._pending is not None
            and self._pending.kind == "off_turn"
            and self.seats[self._pending.who].controller == "human"
            and bool(getattr(self._pending.request, "bundled", False))
        )

    def _sync_dash_state_locked(self) -> tuple[str, ...] | None:
        """Keep transient freeform dash intents scoped strictly to the current sub-round."""
        if (
            self.phase != "active"
            or self._pending is None
            or self._pending.kind != "off_turn"
            or self.seats[self._pending.who].controller != "human"
            or bool(getattr(self._pending.request, "bundled", False))
        ):
            if self._dash_key is not None or self._dash_active is not None:
                self._reset_dash_state_locked()
            return None
        ctx = tuple(getattr(self._pending.request, "context", ()))
        key = (len(self.answers), ctx)
        if self._dash_key != key:
            self._dash_key = key
            self._dash_passed.clear()
            self._dash_claimed.clear()
            self._dash_yielded.clear()
            self._dash_reopened_by.clear()
            self._dash_active = None
            self._dash_slots_cache = None
        return ctx

    def _seat_signature_locked(self) -> tuple[tuple[str, str, str | None, bool], ...]:
        return tuple(
            (cid, s.controller, s.player_id, s.auto_pass_off_turn)
            for cid, s in self.seats.items()
        )

    def _inspect_dash_subround_locked(self) -> list[_DashSlot]:
        """Pure throwaway lookahead over the remaining off-turn slots in the current dash phase."""
        ctx = self._sync_dash_state_locked()
        if ctx is None or self._pending is None:
            return []
        seat_sig = self._seat_signature_locked()
        cached = self._dash_slots_cache
        if (
            cached is not None
            and cached[0] == len(self.answers)
            and cached[1] == ctx
            and cached[2] == seat_sig
        ):
            return cached[3]

        slots: list[_DashSlot] = []
        extra: list[RecordedAnswer] = []
        seen: set[str] = set()
        cur: PendingDecision | None = self._pending
        for _ in range(24):
            if cur is None or cur.kind != "off_turn":
                break
            if tuple(getattr(cur.request, "context", ())) != ctx or cur.who in seen:
                break
            seen.add(cur.who)
            seat = self.seats[cur.who]
            ai_wants = False
            if seat.controller == "ai":
                # `cur` for index > 0 comes from a fresh throwaway battle, safe to evaluate.
                peek_cur = cur if extra else self._lookahead_locked([])
                if peek_cur is not None and peek_cur.who == cur.who:
                    enc = self._compute_ai_encoded_locked(peek_cur)
                    ai_wants = not self._is_silent_ai("off_turn", enc)
            slots.append(
                _DashSlot(
                    who=cur.who,
                    pending=cur,
                    controller=seat.controller,
                    owner=seat.player_id,
                    auto_pass=seat.auto_pass_off_turn,
                    ai_wants_action=ai_wants,
                )
            )
            extra.append(
                RecordedAnswer(
                    cur.who,
                    "off_turn",
                    {"action": "pass"},
                    by_ai=(seat.controller == "ai"),
                )
            )
            cur = self._lookahead_locked(extra)
        self._dash_slots_cache = (len(self.answers), ctx, seat_sig, slots)
        return slots

    def _slot_status_locked(self, s: _DashSlot) -> str:
        if s.controller == "ai":
            return "ai_claim" if s.ai_wants_action else "ai_pass"
        if s.auto_pass or s.who in self._dash_passed:
            return "passed"
        if self._dash_active == s.who:
            return "active"
        if s.who in self._dash_claimed:
            return "claimed"
        return "undecided"

    def _commit_dash_passes_locked(self, slots: list[_DashSlot]) -> None:
        now = time.time()
        for s in slots:
            if (
                self._pending is None
                or self._pending.kind != "off_turn"
                or self._pending.who != s.who
            ):
                break
            self.answers.append(
                RecordedAnswer(
                    who=s.who,
                    kind="off_turn",
                    answer={"action": "pass"},
                    by_ai=(s.controller == "ai"),
                    seconds=0.0 if s.controller == "human" else None,
                    ts=now,
                    auto=(s.controller == "human"),
                )
            )
            self._evaluate_locked()

    def _dash_must_act_locked(self, slots: list[_DashSlot], who: str) -> bool:
        """True once `who` has won dash priority in a competitive sub-round (an opposing-team
        human or claiming AI is present), enforcing Packet: The Dash Phase ('must take at least
        one dash-phase action'). In solo or co-op play with no opposing competitor, Back/Esc
        remains allowed for misclicks."""
        if self._dash_active != who:
            return False
        my_team = self.seats[who].team
        for s in slots:
            if s.who == who:
                continue
            if self.seats[s.who].team == my_team:
                continue
            if s.controller == "ai" and s.ai_wants_action:
                return True
            if s.controller == "human" and not s.auto_pass:
                return True
        return False

    def _has_reopenable_enemy_above_locked(
        self, slots: list[_DashSlot], unit_idx: int
    ) -> bool:
        """True if any higher-initiative opposing human passed earlier and hasn't yielded
        to `slots[unit_idx].who` yet — meaning `slots[unit_idx]` must claim first so that
        faster enemy gets its preemption check before any move executes."""
        claimant = slots[unit_idx]
        claimant_team = self.seats[claimant.who].team
        for h in slots[:unit_idx]:
            if h.controller != "human" or h.auto_pass:
                continue
            if self.seats[h.who].team == claimant_team:
                continue
            if (
                h.who in self._dash_passed
                and claimant.who not in self._dash_yielded.get(h.who, set())
            ):
                return True
        return False

    def _reopen_opposing_passed_locked(self, slots: list[_DashSlot], claimant_idx: int) -> None:
        """Team-aware preemption (Option 1): when a lower-initiative enemy declares a dash,
        reopen any higher-initiative opposing human who passed earlier (unless they already
        yielded to this claimant), while keeping same-team allies yielded."""
        claimant = slots[claimant_idx]
        claimant_team = self.seats[claimant.who].team
        for h in slots[:claimant_idx]:
            if h.controller != "human" or h.auto_pass:
                continue
            if self.seats[h.who].team == claimant_team:
                continue
            if (
                h.who in self._dash_passed
                and claimant.who not in self._dash_yielded.get(h.who, set())
            ):
                self._dash_passed.discard(h.who)
                self._dash_reopened_by[h.who] = claimant.who

    def _cleanup_reopens_from_locked(
        self, slots: list[_DashSlot], withdrawn_ids: set[str]
    ) -> None:
        """When lower-initiative claimant(s) withdraw/unclaim, clear any stale preemption
        banners they triggered on faster opposing humans and restore those humans' prior
        pass unless another lower-initiative opposing claimant still needs their answer."""
        if not withdrawn_ids or not self._dash_reopened_by:
            return
        index_of = {s.who: i for i, s in enumerate(slots)}
        for reopened_cid, by_who in list(self._dash_reopened_by.items()):
            if by_who not in withdrawn_ids:
                continue
            del self._dash_reopened_by[reopened_cid]
            idx = index_of.get(reopened_cid)
            if (
                idx is None
                or reopened_cid in self._dash_claimed
                or self._dash_active == reopened_cid
            ):
                continue
            reopened_team = self.seats[reopened_cid].team
            yielded = self._dash_yielded.get(reopened_cid, set())
            other_claimant = next(
                (
                    later.who
                    for later in slots[idx + 1 :]
                    if self.seats[later.who].team != reopened_team
                    and later.who in self._dash_claimed
                    and later.who not in yielded
                ),
                None,
            )
            if other_claimant is not None:
                self._dash_reopened_by[reopened_cid] = other_claimant
            else:
                self._dash_passed.add(reopened_cid)

    def _record_yields_for_locked(
        self, slots: list[_DashSlot], unit_idx: int, cid: str
    ) -> None:
        cid_team = self.seats[cid].team
        yielded = self._dash_yielded.setdefault(cid, set())
        for later in slots[unit_idx + 1 :]:
            if self.seats[later.who].team == cid_team:
                continue
            st = self._slot_status_locked(later)
            if st in ("claimed", "ai_claim"):
                yielded.add(later.who)
        self._dash_reopened_by.pop(cid, None)

    def _resolve_dash_state_locked(self, slots: list[_DashSlot]) -> bool:
        """Apply Packet: The Dash Phase tiebreak (highest-initiative claimant acts once every
        higher-initiative creature has passed). Returns True if engine answers were committed."""
        for idx, s in enumerate(slots):
            st = self._slot_status_locked(s)
            if st in ("passed", "ai_pass"):
                continue
            if st == "undecided":
                self._dash_active = None
                return False
            if st in ("claimed", "active"):
                self._dash_active = s.who
                return False
            if st == "ai_claim":
                # Every human above this AI has passed; let the AI execute its dash beat.
                self._commit_dash_passes_locked(slots[:idx])
                self._reset_dash_state_locked()
                self._ai_paused = False
                self._advance_auto_and_schedule_locked()
                return True
        # Every slot in this dash sub-round passed -> end the dash phase cleanly.
        self._commit_dash_passes_locked(slots)
        self._reset_dash_state_locked()
        self._ai_paused = False
        self._advance_auto_and_schedule_locked()
        return True

    def dash_intent(
        self,
        player_id: str | None,
        action: str,
        *,
        who: str | None = None,
        answer: Mapping[str, Any] | None = None,
        seconds: float | None = None,
    ) -> dict[str, Any]:
        """Freeform Dash Phase declaration & initiative-tiebroken execution."""
        with self.lock:
            # Continuing an uninterrupted bundled dash-phase activation (`OffTurnMove.bundled`):
            # only the acting combatant's controller can take more actions or finish ("Done").
            if self._is_dash_bundled_locked():
                assert self._pending is not None
                cur_who = self._pending.who
                if not self._can_control_locked(player_id, cur_who):
                    raise RoomError(f"{cur_who} is finishing its dash activation", 403)
                if action == "pass" or (
                    action == "act"
                    and isinstance(answer, Mapping)
                    and answer.get("action") == "pass"
                ):
                    self.answers.append(
                        RecordedAnswer(
                            who=cur_who,
                            kind="off_turn",
                            answer={"action": "pass"},
                            by_ai=False,
                            seconds=seconds,
                            ts=time.time(),
                        )
                    )
                    self._reset_dash_state_locked()
                    self._evaluate_locked()
                    self._ai_paused = False
                    self._advance_auto_and_schedule_locked()
                    return self.snapshot(player_id)
                if action == "act":
                    if who is not None and who != cur_who:
                        raise RoomError(
                            f"{cur_who} is currently finishing its dash activation", 409
                        )
                    if not isinstance(answer, Mapping):
                        raise RoomError("missing 'answer' object")
                    pricing = Pricing(self.scenario.rules)
                    try:
                        decoded = decode_answer(
                            self._pending.request, answer, self.scenario.rules
                        )
                        _validate_answer(
                            cur_who,
                            self._pending.method,
                            self._pending.request,
                            decoded,
                            pricing,
                        )
                    except RulesError as exc:
                        raise RoomError(str(exc), 400) from exc
                    canonical = encode_answer("off_turn", decoded)
                    self.answers.append(
                        RecordedAnswer(
                            who=cur_who,
                            kind="off_turn",
                            answer=canonical,
                            by_ai=False,
                            seconds=seconds,
                            ts=time.time(),
                        )
                    )
                    self._reset_dash_state_locked()
                    self._evaluate_locked()
                    self._ai_paused = False
                    self._advance_auto_and_schedule_locked()
                    return self.snapshot(player_id)
                raise RoomError(f"{cur_who} is finishing its dash activation", 409)

            slots = self._inspect_dash_subround_locked()
            if not slots:
                raise RoomError("not currently in a human dash phase", 409)
            by_id = {s.who: s for s in slots}
            index_of = {s.who: i for i, s in enumerate(slots)}

            if action == "pass":
                if who is not None:
                    if who not in by_id:
                        raise RoomError(f"{who} is not eligible in this dash phase", 409)
                    if not self._can_control_locked(player_id, who):
                        raise RoomError(f"you do not control {who}", 403)
                    if self._dash_must_act_locked(slots, who):
                        raise RoomError(
                            f"{who} won dash priority and must take at least one action", 409
                        )
                    self._record_yields_for_locked(slots, index_of[who], who)
                    self._dash_passed.add(who)
                    self._dash_claimed.discard(who)
                    if self._dash_active == who:
                        self._dash_active = None
                    self._cleanup_reopens_from_locked(slots, {who})
                else:
                    mine = [
                        s.who
                        for s in slots
                        if self._can_control_locked(player_id, s.who) and not s.auto_pass
                    ]
                    if not mine:
                        raise RoomError("you have no characters in this dash phase", 403)
                    for cid in mine:
                        if self._dash_must_act_locked(slots, cid):
                            raise RoomError(
                                f"{cid} won dash priority and must take at least one action", 409
                            )
                    for cid in mine:
                        self._record_yields_for_locked(slots, index_of[cid], cid)
                        self._dash_passed.add(cid)
                        self._dash_claimed.discard(cid)
                        if self._dash_active == cid:
                            self._dash_active = None
                    self._cleanup_reopens_from_locked(slots, set(mine))
                if not self._resolve_dash_state_locked(slots):
                    self.revision += 1
                    self._notify_locked()
                return self.snapshot(player_id)

            if action == "claim":
                if not who or who not in by_id:
                    raise RoomError(f"{who!r} is not eligible in this dash phase", 409)
                if not self._can_control_locked(player_id, who):
                    raise RoomError(f"you do not control {who}", 403)
                if self._dash_active is not None and self._dash_active != who:
                    raise RoomError(
                        f"{self._dash_active} is already executing a dash", 409
                    )
                target_idx = index_of[who]
                # Choosing a lower-initiative character you own implicitly passes your own
                # higher-initiative characters for this sub-round.
                for prev in slots[:target_idx]:
                    if self._can_control_locked(player_id, prev.who) and not prev.auto_pass:
                        self._dash_passed.add(prev.who)
                        self._dash_claimed.discard(prev.who)
                        self._dash_reopened_by.pop(prev.who, None)
                self._dash_passed.discard(who)
                self._dash_reopened_by.pop(who, None)
                self._dash_claimed.add(who)
                # Team-aware preemption: reopen higher-init opposing humans who passed earlier!
                self._reopen_opposing_passed_locked(slots, target_idx)
                if not self._resolve_dash_state_locked(slots):
                    self.revision += 1
                    self._notify_locked()
                return self.snapshot(player_id)

            if action == "unclaim":
                if self._dash_active is not None:
                    if not self._can_control_locked(player_id, self._dash_active):
                        raise RoomError("cannot cancel another player's active dash", 403)
                    if self._dash_must_act_locked(slots, self._dash_active):
                        raise RoomError(
                            f"{self._dash_active} won dash priority and must take at least "
                            "one action",
                            409,
                        )
                mine = [
                    s.who
                    for s in slots
                    if self._can_control_locked(player_id, s.who) and not s.auto_pass
                ]
                for cid in mine:
                    self._dash_claimed.discard(cid)
                    self._dash_passed.discard(cid)
                    self._dash_reopened_by.pop(cid, None)
                    if self._dash_active == cid:
                        self._dash_active = None
                self._cleanup_reopens_from_locked(slots, set(mine))
                if not self._resolve_dash_state_locked(slots):
                    self.revision += 1
                    self._notify_locked()
                return self.snapshot(player_id)

            if action == "act":
                if not who or who not in by_id:
                    raise RoomError(f"{who!r} is not eligible in this dash phase", 409)
                if not self._can_control_locked(player_id, who):
                    raise RoomError(f"you do not control {who}", 403)
                if not isinstance(answer, Mapping):
                    raise RoomError("missing 'answer' object")
                first_non_pass = next(
                    (s for s in slots if self._slot_status_locked(s) not in ("passed", "ai_pass")),
                    None,
                )
                has_priority = self._dash_active == who or (
                    self._dash_active is None
                    and first_non_pass is not None
                    and first_non_pass.who == who
                    and not self._has_reopenable_enemy_above_locked(slots, index_of[who])
                )
                if not has_priority:
                    raise RoomError(f"{who} does not currently have dash priority", 409)
                if answer.get("action") == "pass":
                    if self._dash_must_act_locked(slots, who):
                        raise RoomError(
                            f"{who} won dash priority and must take at least one action", 409
                        )
                    return self.dash_intent(player_id, "pass", who=who)

                target_slot = by_id[who]
                pricing = Pricing(self.scenario.rules)
                try:
                    decoded = decode_answer(
                        target_slot.pending.request, answer, self.scenario.rules
                    )
                    _validate_answer(
                        who,
                        target_slot.pending.method,
                        target_slot.pending.request,
                        decoded,
                        pricing,
                    )
                except RulesError as exc:
                    raise RoomError(str(exc), 400) from exc

                canonical = encode_answer("off_turn", decoded)
                was_must_act = self._dash_must_act_locked(slots, who)
                target_idx = index_of[who]
                self._commit_dash_passes_locked(slots[:target_idx])
                if (
                    self._pending is None
                    or self._pending.who != who
                    or self._pending.kind != "off_turn"
                ):
                    raise RoomError(f"dash phase state shifted before {who} could act", 409)
                self.answers.append(
                    RecordedAnswer(
                        who=who,
                        kind="off_turn",
                        answer=canonical,
                        by_ai=False,
                        seconds=seconds,
                        ts=time.time(),
                    )
                )
                self._reset_dash_state_locked()
                self._evaluate_locked()
                if (
                    was_must_act
                    and canonical.get("action") in ("attack", "shoot")
                    and self._pending is not None
                    and self._pending.kind not in ("turn", "off_turn")
                ):
                    self._dash_must_commit_who = who
                self._ai_paused = False
                self._advance_auto_and_schedule_locked()
                return self.snapshot(player_id)

            raise RoomError(f"unknown dash_intent action {action!r}")

    def _dash_phase_view_locked(
        self, player_id: str | None, next_turn_of: str | None
    ) -> dict[str, Any] | None:
        if self._is_dash_bundled_locked():
            assert self._pending is not None
            cur_who = self._pending.who
            owner = self.seats[cur_who].player_id
            mine = self._can_control_locked(player_id, cur_who)
            out_b: dict[str, Any] = {
                "next_turn_of": next_turn_of,
                "mode": "bundle_continue" if mine else "waiting_other",
                "bundled": True,
                "must_act": False,
                "can_declare": mine,
                "active_who": cur_who,
                "active_owner": owner,
                "my_units": [],
                "all_units": [
                    {
                        "id": cur_who,
                        "controller": "human",
                        "owner": owner,
                        "status": "active",
                    }
                ],
                "claims": [],
                "reopened_by": None,
                "engine_who": cur_who,
            }
            if mine:
                out_b["active_request"] = full_request(
                    self._pending.request, self.scenario.rules
                )
            return out_b

        slots = self._inspect_dash_subround_locked()
        if not slots:
            return None
        statuses = {s.who: self._slot_status_locked(s) for s in slots}
        first_non_pass = next(
            (s for s in slots if statuses[s.who] not in ("passed", "ai_pass")),
            None,
        )
        by_id = {s.who: s for s in slots}
        my_slots = [
            (idx, s)
            for idx, s in enumerate(slots)
            if self._can_control_locked(player_id, s.who) and not s.auto_pass
        ]
        my_undecided = [s for _, s in my_slots if statuses[s.who] == "undecided"]
        my_claimed = [s for _, s in my_slots if statuses[s.who] == "claimed"]

        active_who: str | None = None
        active_owner: str | None = None
        active_request: dict[str, Any] | None = None
        must_act = False
        mode = "spectating"

        if self._dash_active is not None and self._dash_active in by_id:
            active_who = self._dash_active
            active_owner = self.seats[active_who].player_id
            if self._can_control_locked(player_id, active_who):
                mode = "act"
                must_act = self._dash_must_act_locked(slots, active_who)
                active_request = full_request(
                    by_id[active_who].pending.request, self.scenario.rules
                )
            else:
                mode = "waiting_other"
        elif not my_slots:
            mode = "spectating"
        elif my_claimed:
            mode = "waiting_claim"
        elif not my_undecided:
            mode = "waiting_passed"
        elif (
            len(my_undecided) == 1
            and first_non_pass is not None
            and first_non_pass.who == my_undecided[0].who
            and not self._has_reopenable_enemy_above_locked(
                slots, next(idx for idx, s in my_slots if s.who == my_undecided[0].who)
            )
        ):
            mode = "act_single"
            active_who = my_undecided[0].who
            active_owner = self.seats[active_who].player_id
            active_request = full_request(my_undecided[0].pending.request, self.scenario.rules)
        else:
            mode = "choose"

        reopened_by: str | None = None
        for _, s in my_slots:
            if s.who in self._dash_reopened_by:
                reopened_by = self._dash_reopened_by[s.who]
                break

        my_units: list[dict[str, Any]] = []
        for idx, s in my_slots:
            req = s.pending.request
            moves = getattr(req, "moves", None)
            draws = getattr(req, "draws", ())
            abils = getattr(req, "abilities", ())
            opp_t = getattr(req, "targets", ())
            opp_s = getattr(req, "shots", ())
            higher_other = [
                {"who": p.who, "owner": p.owner, "controller": p.controller}
                for p in slots[:idx]
                if statuses[p.who] in ("undecided", "claimed", "ai_claim")
                and not self._can_control_locked(player_id, p.who)
            ]
            my_units.append(
                {
                    "id": s.who,
                    "order_index": idx,
                    "status": statuses[s.who],
                    "can_move": moves is not None,
                    "max_squares": (
                        int(getattr(moves, "max_squares", 0)) if moves is not None else 0
                    ),
                    "draws": [d.loadout for d in draws],
                    "abilities": [a.name for a in abils],
                    "opportunist": bool(
                        opp_t
                        or opp_s
                        or getattr(req, "sand_targets", ())
                        or getattr(req, "opportunist_slip_targets", None)
                        or getattr(req, "opportunist_sand_slip_targets", None)
                        or getattr(req, "opportunist_shot_slip_targets", None)
                    ),
                    "fluid_reserve": bool(getattr(req, "fluid_sources", None)),
                    "can_drop_prone": bool(getattr(req, "can_drop_prone", False)),
                    "drop_prone_cost": getattr(req, "drop_prone_cost", None),
                    "stand_up_cost": getattr(req, "stand_up_cost", None),
                    "blocked_by": higher_other,
                }
            )

        all_units = [
            {
                "id": s.who,
                "controller": s.controller,
                "owner": s.owner,
                "status": statuses[s.who],
            }
            for s in slots
        ]
        other_claims = [
            {"who": s.who, "controller": s.controller, "owner": s.owner}
            for s in slots
            if statuses[s.who] in ("claimed", "ai_claim")
            and not self._can_control_locked(player_id, s.who)
        ]

        can_declare = mode in ("choose", "act", "act_single", "waiting_claim", "waiting_passed")
        out: dict[str, Any] = {
            "next_turn_of": next_turn_of,
            "mode": mode,
            "bundled": False,
            "must_act": must_act,
            "can_declare": can_declare,
            "active_who": active_who,
            "active_owner": active_owner,
            "my_units": my_units,
            "all_units": all_units,
            "claims": other_claims,
            "reopened_by": reopened_by,
            "engine_who": self._pending.who if self._pending is not None else None,
        }
        if active_request is not None:
            out["active_request"] = active_request
        return out

    def _next_turn_of_locked(self, battle: Battle) -> str | None:
        if self.phase != "active" or battle.state.turn_of is not None or not battle.state.order:
            return None
        for cid in battle.state.order:
            c = battle.state.get(cid)
            if c.status not in _OUT_STATUSES and cid not in battle.state.acted:
                return cid
        for cid in battle.state.order:
            c = battle.state.get(cid)
            if c.status not in _OUT_STATUSES:
                return cid
        return None

    def _off_turn_squad_locked(
        self, pending: PendingDecision, player_id: str | None
    ) -> list[str]:
        """Consecutive combatants owned by `player_id` prompted in the same off-turn window,
        derived in O(1) from the cached dash-subround slots."""
        if pending.kind != "off_turn" or bool(getattr(pending.request, "bundled", False)):
            return []
        slots = self._inspect_dash_subround_locked()
        squad: list[str] = []
        for s in slots:
            if not self._can_control_locked(player_id, s.who):
                break
            squad.append(s.who)
        return squad if len(squad) >= 2 else []

    def snapshot(self, player_id: str | None = None, *, gm: bool = False) -> dict[str, Any]:
        with self.lock:
            battle = self._battle
            assert battle is not None
            next_turn_of = self._next_turn_of_locked(battle)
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
                        "must_commit": bool(
                            self._dash_must_commit_who == p.who and p.kind in ("steps", "aim")
                        ),
                    }
                    if can_act:
                        defense = self._consolidated_defense_locked(p)
                        if defense is not None:
                            pending_wire["consolidated_defense"] = defense
                        squad = self._off_turn_squad_locked(p, player_id)
                        if squad:
                            pending_wire["off_turn_squad"] = squad
                else:
                    pending_wire = {
                        "can_act": False,
                        "controller": self.seats[p.who].controller,
                        "owner": self.seats[p.who].player_id,
                        "who": p.who,
                        "kind": p.kind,
                        "context": list(getattr(p.request, "context", ())),
                    }
                dash_view = self._dash_phase_view_locked(player_id, next_turn_of)
                if dash_view is not None:
                    pending_wire["dash_phase"] = dash_view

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

            ranged_rule = self.scenario.rules.ranged
            ranged_band_mode = "linear" if ranged_rule.uses_band_width() else "fixed"
            ranged_band_penalty = (
                ranged_rule.range_penalty(2, 1) if ranged_rule.uses_band_width() else 0
            )

            return {
                "room": {
                    "room_id": self.room_id,
                    "room_type": "tactical",
                    "title": self.title,
                    "scenario": self.scenario.name,
                    "seed": self.seed,
                    "phase": self.phase,
                    "revision": self.revision,
                    "ruleset": self.scenario.rules.name,
                    "ruleset_digest": self.scenario.rules.short_digest(),
                    "stamina_visibility": self.scenario.rules.information.stamina_visibility(),
                    "ranged_band_mode": ranged_band_mode,
                    "ranged_band_penalty": ranged_band_penalty,
                    "ai_delay_ms": self.ai_delay_ms,
                    "ai_paused": self._ai_paused,
                    "players": dict(self.players),
                    "seats": {cid: s.to_dict() for cid, s in self.seats.items()},
                    "precast_spells": {
                        c.id: list(c.precast_spells) for c in self.scenario.combatants
                    },
                    "multi_sustain_step": self.scenario.rules.resources.sustain_escalation_step(),
                    "can_undo": bool(self.answers),
                    "answers_count": len(self.answers),
                    "undo_count": len(self.undos),
                },
                "map": battlefield_wire(battle.field),
                "round": battle.state.round,
                "order": list(battle.state.order),
                "turn_of": battle.state.turn_of,
                "next_turn_of": next_turn_of,
                "objectives": objectives,
                "barriers": [
                    {
                        "id": b.id,
                        "caster_id": b.caster_id,
                        "cells": [[x, y] for x, y in b.cells],
                        "hp": b.hp,
                        "hp_max": b.hp_max,
                        "armor": b.armor,
                    }
                    for b in battle.state.barriers
                    if b.hp > 0
                ],
                "combatants": self._combatants_view_locked(battle, player_id, gm=gm),
                "all_threats": self._all_threats_locked(battle),
                "events": format_event_log(
                    battle.log, uses_shock=battle.rules.dying.uses_shock()
                ),
                "pending": pending_wire,
                "result": result_wire,
            }

    def cover_from_cell(self, x: int, y: int) -> dict[str, Any]:
        """Compute canonical `sim/` cover from `(x, y)` to every walkable square on the map,
        including current creature positions (all creatures in the way provide half cover)."""
        with self.lock:
            battle = self._battle
            field = battle.field if battle is not None else self.scenario.battlefield
            rules = battle.rules if battle is not None else self.scenario.rules
            if field is None:
                raise RoomError("this arena has no grid map", 400)
            origin = (x, y)
            if not field.in_bounds(origin):
                raise RoomError(f"cell {origin} is out of bounds", 400)
            if not field.walkable(origin):
                raise RoomError(f"cell {origin} is not walkable", 400)
            if battle is not None:
                creatures = [c.pos for c in battle.state.combatants if c.pos is not None]
                barriers = battle.state.barrier_cells()
            else:
                creatures = [c.pos for c in self.scenario.combatants if c.pos is not None]
                barriers = frozenset()
            cells: dict[str, dict[str, int]] = {}
            for ty in range(field.height):
                for tx in range(field.width):
                    target = (tx, ty)
                    if target == origin or not field.walkable(target) or target in barriers:
                        continue
                    lvl = int(
                        cover(field, rules.grid, origin, target, creatures, barriers=barriers)
                    )
                    if lvl > 0:
                        terr = int(min(terrain_cover(field, origin, target)))
                        cells[f"{tx},{ty}"] = {"cover": lvl, "terrain": terr}
            return {
                "revision": self.revision,
                "origin": [x, y],
                "creature_cover_mode": rules.grid.creature_cover_mode(),
                "cells": cells,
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
                        "prone": c.prone,
                        "shock": (
                            c.dying.shock if self.scenario.rules.dying.uses_shock() else None
                        ),
                        "pos": list(c.pos) if c.pos is not None else None,
                    }
                    for c in battle.state.combatants
                ],
                "answers": [a.to_dict() for a in self.answers],
                "undo_count": len(self.undos),
                "undos": [u.to_dict() for u in self.undos],
                "events": [json.loads(e.to_json()) for e in battle.log],
            }

    def export_editor_spec(self) -> dict[str, Any]:
        """Return an editor-ready normalized scenario spec for 'Open in Scenario Creator'."""
        with self.lock:
            sc = self.scenario
            first_team = sc.combatants[0].team if sc.combatants else ""
            raw_combs_obj = self.spec.get("combatants")
            raw_combs: list[Any] = raw_combs_obj if isinstance(raw_combs_obj, list) else []
            raw_by_id = {
                str(e.get("id")): e
                for e in raw_combs
                if isinstance(e, Mapping) and e.get("id")
            }
            combs: list[dict[str, Any]] = []
            for c in sc.combatants:
                raw_e = raw_by_id.get(c.id, {})
                b_ref: Any = raw_e.get("build") if isinstance(raw_e, Mapping) else None
                if b_ref is None:
                    b_ref = c.build.name
                seat = self.seats.get(c.id)
                combs.append(
                    {
                        "id": c.id,
                        "team": c.team,
                        "build": b_ref,
                        "loadout": c.loadout or c.build.loadouts[0][0],
                        "spawn": list(c.pos) if c.pos is not None else None,
                        "default_controller": (
                            seat.controller
                            if seat is not None
                            else ("human" if c.team == first_team else "ai")
                        ),
                        "agent": (
                            seat.ai_agent
                            if seat is not None
                            else (c.agent if isinstance(c.agent, str) else dict(c.agent))
                        ),
                        **(
                            {"precast_spells": list(c.precast_spells)}
                            if c.precast_spells
                            else {}
                        ),
                    }
                )
            spec_out: dict[str, Any] = {
                "name": f"{sc.name} (Remix)",
                "ruleset": sc.rules.name,
                "round_cap": sc.round_cap,
                "seed": self.seed,
                "arena": sc.arena,
                "combatants": combs,
                "zones": [
                    {"id": z.id, "cells": [list(cell) for cell in z.cells]} for z in sc.zones
                ],
                "objectives": [
                    {
                        "id": o.id,
                        "kind": o.kind,
                        "team": o.team,
                        "who": list(o.who),
                        "zone": o.zone.id if o.zone is not None else None,
                        "deadline": o.deadline,
                        "count": o.count,
                        "control": o.control,
                        "score": o.score,
                        "rounds": o.rounds,
                    }
                    for o in sc.objectives
                ],
            }
            if sc.battlefield is not None:
                spec_out["map_name"] = sc.battlefield.name
                spec_out["map_text"] = _normalized_map_text(sc.battlefield)
            return {
                "name": spec_out["name"],
                "notes": f"Remixed from room {self.room_id}",
                "spec": spec_out,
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
                        "undo_count": len(self.undos),
                        "undos": [u.to_dict() for u in self.undos],
                    }
                )
            )
            return "\n".join(lines) + "\n"


AnyRoom = Room | TabletopRoom


class RoomManager:
    """In-memory + optional JSON-on-disk registry of active multiplayer rooms and custom library."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir
        self.library = CustomLibrary(data_dir)
        self._lock = threading.RLock()
        self._rooms: dict[str, AnyRoom] = {}
        if data_dir is not None and data_dir.exists():
            for path in sorted(data_dir.glob("*.json")):
                try:
                    raw_peek = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(raw_peek, Mapping) and raw_peek.get("room_type") == "tabletop":
                        room: AnyRoom = TabletopRoom.load_file(path, data_dir, self.library)
                    else:
                        room = Room.load_file(path, data_dir, self.library)
                    self._rooms[room.room_id] = room
                except (ConfigError, RulesError, OSError, KeyError, ValueError) as exc:
                    print(
                        f"[web] skipping unreadable room {path.name}: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )
                    continue

    def list_rooms(self) -> list[dict[str, Any]]:
        with self._lock:
            items = [r.summary() for r in self._rooms.values()]
        items.sort(key=lambda d: float(d["created_at"]), reverse=True)
        return items

    def get(self, room_id: str) -> AnyRoom:
        with self._lock:
            room = self._rooms.get(room_id)
        if room is None:
            raise RoomError(f"room {room_id!r} not found", 404)
        return room

    def create(self, payload: Mapping[str, Any]) -> AnyRoom:
        try:
            resolved_spec = resolve_match_spec(payload, self.library)
            scenario, seed = scenario_from_match_spec(resolved_spec, self.library)
        except ConfigError as exc:
            raise RoomError(str(exc), 400) from exc
        room_id = secrets.token_hex(3)
        title = str(payload.get("title") or resolved_spec.get("title") or scenario.name)
        ai_delay_ms = int(payload.get("ai_delay_ms", 450))
        creator_id = str(payload["player_id"]) if payload.get("player_id") else None
        creator_name = str(payload["player_name"]) if payload.get("player_name") else None
        room_type = str(payload.get("room_type") or "tactical").strip().lower()
        room: AnyRoom
        if room_type == "tabletop":
            room = TabletopRoom(
                room_id=room_id,
                title=title,
                spec=resolved_spec,
                scenario=scenario,
                seed=seed,
                data_dir=self.data_dir,
                library=self.library,
                creator_id=creator_id,
                creator_name=creator_name,
            )
        else:
            room = Room(
                room_id=room_id,
                title=title,
                spec=resolved_spec,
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
