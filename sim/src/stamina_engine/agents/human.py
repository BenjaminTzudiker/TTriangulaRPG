"""A person at the keyboard (`se play`): each request is printed with its options and
answered with a line of text, and timed (the broker logs the seconds with the decision).

The broker still checks every answer. This agent re-asks on a line it can't read or that
isn't among the options, so a typo never ends the fight. The CLI does some arithmetic a
table wouldn't: it prices each option, and for blocks it lists the pairs no other pair
beats, with their cost and injury. Seconds measured here are a lower bound on table time.

Answers (? at any prompt prints this):
- your turn: a [ID] attack, s [ID] shoot, m X,Y move there (the cheapest path), or
  m X,Y X,Y ... for an exact path, d NAME draw, u NAME use an ability, h [ID] help the dying,
  f flee, surrender, e end the turn;
- steps or aims: a number;
- blocks: a listed option's number, or two numbers, perfect then grazing;
- off-turn / dash phase: m X,Y, d NAME, u NAME, a [ID] / s [ID] (Opportunist), or p to pass;
- holds: ID:N ... (or ID N), or none / p;
- avoiding OAs: ids to pay off, all, or none;
- taking an OA: a number of steps (0 declines), optionally after the weapon (off_hand 1);
- reaction draw: d NAME draw, or p to pass;
- an ability window: u NAME, or p.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from string import ascii_uppercase
from typing import Protocol, TypeVar

from stamina_engine.agents.decisions import (
    AbilityOption,
    AbilityRequest,
    AimRequest,
    Attack,
    Avoid,
    AvoidOA,
    BlocksRequest,
    Commitment,
    DiveRequest,
    Draw,
    DrawOption,
    DropProne,
    EndTurn,
    Flee,
    ForcedMoveRequest,
    ForceMove,
    HelpDying,
    HoldRequest,
    Holds,
    Move,
    MoveAnswer,
    MoveOptions,
    OATake,
    ObjectiveView,
    Observation,
    OffTurnMove,
    Pass,
    ReactDrawRequest,
    SandInTheEyes,
    ShiftHold,
    Shoot,
    StandUp,
    Surrender,
    TakeOA,
    TurnAnswer,
    TurnCommand,
    UseAbility,
)
from stamina_engine.core.errors import RulesError, Unaffordable
from stamina_engine.engine.events import Event
from stamina_engine.grid.battlefield import Cell
from stamina_engine.rules.exchange import Blocks, resolve
from stamina_engine.rules.pricing import Pricing
from stamina_engine.rules.ruleset import RuleSet

cites = ("Review F11", "Packet: Starting Combat and Turn Structure")

T = TypeVar("T")

HELP = __doc__.split("Answers (? at any prompt prints this):\n", 1)[1] if __doc__ else ""


class HumanIO(Protocol):
    def show(self, text: str) -> None: ...

    def ask(self, prompt: str) -> str: ...


class TerminalIO:
    def show(self, text: str) -> None:
        print(text)

    def ask(self, prompt: str) -> str:
        return input(prompt)


@dataclass
class ScriptedIO:
    """Lines typed in advance, for tests; what was shown is kept."""

    lines: list[str]
    shown: list[str] = field(default_factory=list)

    def show(self, text: str) -> None:
        self.shown.append(text)

    def ask(self, prompt: str) -> str:
        if not self.lines:
            raise EOFError("no more scripted input")
        return self.lines.pop(0)


class _Invalid(Exception):
    pass


def _cell(text: str) -> Cell:
    x, y = text.split(",")
    return (int(x), int(y))


def _pick(name: str | None, options: Sequence[str]) -> str:
    """The named option, or the only one if no name is given."""
    if name is None:
        if len(options) == 1:
            return options[0]
        raise _Invalid
    if name not in options:
        raise _Invalid
    return name


@dataclass
class HumanAgent:
    rules: RuleSet
    io: HumanIO = field(default_factory=TerminalIO)
    clock: Callable[[], float] = time.monotonic
    events: list[Event] | None = None  # the battle's log, to print what happened between asks
    _seen: int = field(default=0, init=False)
    _seconds: float | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self.pricing = Pricing(self.rules)

    def take_seconds(self) -> float | None:
        """How long the last answer took (the broker reads it once per decision)."""
        seconds, self._seconds = self._seconds, None
        return seconds

    # --- plumbing --------------------------------------------------------------------

    def _news(self) -> None:
        if self.events is None:
            return
        from stamina_engine.experiments.trace import event_line

        for e in self.events[self._seen :]:
            self.io.show("  " + event_line(e))
        self._seen = len(self.events)

    def _read(self, text: str, prompt: str, parse: Callable[[str], T]) -> T:
        self._news()
        self.io.show(text)
        start = self.clock()
        while True:
            line = self.io.ask(prompt).strip()
            if line in ("?", "help"):
                self.io.show(HELP)
                continue
            try:
                value = parse(line)
            except (_Invalid, ValueError, IndexError, KeyError, RulesError, Unaffordable) as exc:
                why = "" if isinstance(exc, _Invalid) else str(exc)
                because = f": {why}" if why else ""
                self.io.show(f"  That isn't one of the options{because} (? for help).")
                continue
            self._seconds = self.clock() - start
            return value

    def _status(self, obs: Observation) -> str:
        me = obs.me
        where = f" at {me.pos}" if me.pos is not None else ""
        extra = ""
        if self.rules.resources.uses_strain():
            strain = me.trackers.strain if me.trackers is not None else 0
            extra += f", strain {strain}/{me.profile.strain_max}"
        if me.holds or me.reach_hold:
            parts = [f"{t}:{n}" for t, n in sorted(me.holds.items())]
            if me.reach_hold:
                parts.append(f"reach:{me.reach_hold}")
            extra += f", held {{{', '.join(parts)}}}"
        if me.parked:
            extra += f", returning {me.parked}"
        if me.prone:
            extra += ", prone"
        if me.off_balance:
            extra += ", off-balance"
        lines = [
            f"Round {obs.round}. You are {me.id} ({me.team}){where}: HP {me.hp}/"
            f"{me.profile.hp_max}, stamina {me.stamina}/{me.max_stamina}{extra}."
        ]
        letters = {}
        for i, v in enumerate(obs.others):
            letters[v.id] = ascii_uppercase[i % 26]
            est = "" if v.stamina_exact else "~"
            at = f" at {v.pos}" if v.pos is not None else ""
            v_extra = ""
            if v.holds or v.reach_hold:
                parts = [f"{t}:{n}" for t, n in sorted(v.holds.items())]
                if v.reach_hold:
                    parts.append(f"reach:{v.reach_hold}")
                v_extra += f", held {{{', '.join(parts)}}}"
            if v.parked:
                v_extra += f", returning {v.parked}"
            if v.prone:
                v_extra += ", prone"
            if v.off_balance:
                v_extra += ", off-balance"
            lines.append(
                f"  {letters[v.id]} {v.id} ({v.team}, {v.status}){at}: HP {v.hp}, stamina "
                f"{est}{v.stamina}/{v.max_stamina}{v_extra}"
            )
        for o in obs.objectives:
            lines.append(_objective_line(o))
        if obs.field is not None:
            marks = {c: "*" for o in obs.objectives for c in o.cells}  # zone squares
            marks.update({v.pos: letters[v.id] for v in obs.others if v.pos is not None})
            if me.pos is not None:
                marks[me.pos] = "@"
            lines.append(obs.field.render(marks, spawns=False))
        return "\n".join(lines)

    def _context(self, context: tuple[str, ...]) -> str:
        return "[" + " > ".join(context) + "]"

    def _route(self, obs: Observation, moves: MoveOptions, words: list[str]) -> Move:
        from stamina_engine.agents.broker import Broker

        cells = tuple(_cell(w) for w in words)
        if not cells:
            raise _Invalid
        if len(cells) == 1:
            from stamina_engine.agents.grid_view import Board

            if cells[0] not in moves.destinations:
                raise _Invalid
            route = Board(obs, self.rules).route(moves, [cells[0]], moves.max_squares)
            if route is None:
                raise _Invalid
            cells = route.path
        Broker({}, self.pricing).check_path(obs.me.id, obs.field, moves, cells)
        return Move(cells)

    @staticmethod
    def _moves_line(moves: MoveOptions | None) -> list[str]:
        if moves is None:
            return []
        prices = ", ".join(f"{n}: {p}" for n, p in enumerate(moves.price_by_length) if n)
        return [
            f"  m X,Y      move (up to {moves.max_squares} squares; stamina by squares: "
            f"{prices or 'free'})"
        ]

    @staticmethod
    def _draws_lines(draws: tuple[DrawOption, ...]) -> list[str]:
        return [
            f"  d {d.loadout:<9} draw ({d.quote.total} stamina"
            + (", action" if d.quote.advances else "")
            + ")"
            for d in draws
        ]

    def _ability_lines(self, options: tuple[AbilityOption, ...]) -> list[str]:
        if self.rules.resources.uses_strain():
            return [
                f"  u {o.name:<9} use ({o.quote.total} stamina, +{o.strain} strain)"
                for o in options
            ]
        return [
            f"  u {o.name:<9} use ({o.quote.total} stamina"
            + (", action" if o.quote.advances else "")
            + ")"
            for o in options
        ]

    def _ability(self, words: list[str], options: tuple[AbilityOption, ...]) -> UseAbility:
        return UseAbility(_pick(words[1] if len(words) > 1 else None, [o.name for o in options]))

    # --- requests --------------------------------------------------------------------

    def turn_command(self, request: TurnCommand) -> TurnAnswer:
        obs = request.observation
        lines = [self._status(obs), f"Your turn {self._context(request.context)}. Options:"]
        lines += [f"  a {t:<9} attack" for t in request.targets]
        lines += [f"  s {t:<9} shoot" for t in request.shots]
        if request.sand_targets and request.sand_cost is not None:
            lines += [
                f"  sand {t:<6} sand in the eyes ({request.sand_cost} stamina, +1 target esc)"
                for t in request.sand_targets
            ]
        lines += self._moves_line(request.moves)
        lines += self._draws_lines(request.draws) + self._ability_lines(request.abilities)
        lines += [f"  h {t:<9} help the dying" for t in request.help_targets]
        if request.can_drop_prone:
            lines.append("  prone      drop prone (free)")
        if request.stand_up_cost is not None:
            lines.append(f"  stand      stand up ({request.stand_up_cost} stamina)")
        if request.can_flee:
            lines.append("  f          flee the fight")
        if request.can_surrender:
            lines.append("  surrender")
        lines.append("  e          end your turn")

        def parse(line: str) -> TurnAnswer:
            words = line.split()
            if not words:
                raise _Invalid
            cmd, arg = words[0], (words[1] if len(words) > 1 else None)
            if cmd == "a":
                return Attack(_pick(arg, request.targets))
            if cmd == "s":
                return Shoot(_pick(arg, request.shots))
            if cmd == "sand" and request.sand_targets:
                return SandInTheEyes(_pick(arg, request.sand_targets))
            if cmd == "m" and request.moves is not None:
                return self._route(obs, request.moves, words[1:])
            if cmd == "d":
                return Draw(_pick(arg, [d.loadout for d in request.draws]))
            if cmd == "u":
                return self._ability(words, request.abilities)
            if cmd == "h":
                return HelpDying(_pick(arg, request.help_targets))
            if cmd == "prone" and request.can_drop_prone:
                return DropProne()
            if cmd == "stand" and request.stand_up_cost is not None:
                return StandUp()
            if cmd == "f" and request.can_flee:
                return Flee()
            if cmd == "surrender" and request.can_surrender:
                return Surrender()
            if cmd in ("e", "end"):
                return EndTurn()
            raise _Invalid

        return self._read("\n".join(lines), "turn> ", parse)

    def commitment(self, request: Commitment) -> int:
        prices = ", ".join(f"{k}: {q.total}" for k, q in enumerate(request.quotes, 1))
        lo = 0 if request.allow_withdraw else 1
        withdraw = " 0 withdraws." if request.allow_withdraw else " (must commit ≥1 step)."
        text = (
            f"Attack on {request.target} {self._context(request.context)}: how many steps? "
            f"Stamina by steps: {prices}.{withdraw}"
        )

        def parse(line: str) -> int:
            k = int(line)
            if not lo <= k <= request.max_steps:
                raise _Invalid
            return k

        return self._read(text, "steps> ", parse)

    def _block_frontier(self, r: BlocksRequest) -> list[tuple[Blocks, int, int]]:
        """Every affordable (perfect, grazing) pair no other beats on cost and injury."""
        points: list[tuple[Blocks, int, int]] = []
        p = r.free_perfect
        while True:
            try:
                self.pricing.blocks(
                    p,
                    0,
                    r.stamina,
                    r.prior_perfect,
                    r.ranged,
                    r.flat_perfect,
                    r.free_perfect,
                    r.block_extra,
                )
            except Unaffordable:
                break
            g = 0
            while True:
                try:
                    cost = self.pricing.blocks(
                        p,
                        g,
                        r.stamina,
                        r.prior_perfect,
                        r.ranged,
                        r.flat_perfect,
                        r.free_perfect,
                        r.block_extra,
                    ).total
                except Unaffordable:
                    break
                out = resolve(
                    r.damage, r.crit_dice, r.defense, r.armor, Blocks(p, g), self.rules, r.limit
                )
                points.append((Blocks(p, g), cost, out.injury))
                if out.injury == 0:
                    break
                g += 1
            p += 1
        return [
            (b, c, i)
            for b, c, i in points
            if not any(c2 <= c and i2 <= i and (c2, i2) != (c, i) for _, c2, i2 in points)
        ]

    def blocks(self, request: BlocksRequest) -> Blocks:
        frontier = self._block_frontier(request)
        hp = request.observation.me.hp
        kind = "shot" if request.ranged else "attack"
        lines = [
            self._status(request.observation),
            f"{request.attacker}'s {kind} {self._context(request.context)}: {request.damage} "
            f"damage, {request.crit_dice} critical dice; your defense {request.defense}, armor "
            f"{request.armor}, stamina {request.stamina}"
            + (
                f"; at most {request.limit} HP before critical bonuses"
                if request.limit is not None
                else ""
            )
            + (" (perfect blocks don't escalate)" if request.flat_perfect else "")
            + (
                f" ({request.free_perfect} perfect block(s) prepaid by Poised Guard)"
                if request.free_perfect
                else ""
            )
            + ". Blocks worth considering:",
        ]
        for n, (b, cost, injury) in enumerate(frontier, 1):
            down = " (down)" if injury >= hp else ""
            lines.append(
                f"  {n}) {b.perfect} perfect, {b.grazing} grazing: {cost} stamina, "
                f"{injury} injury{down}"
            )

        def parse(line: str) -> Blocks:
            words = line.split()
            if len(words) == 1:
                return frontier[int(words[0]) - 1][0]
            if len(words) == 2:
                p, g = int(words[0]), int(words[1])
                if p < request.free_perfect or g < 0:
                    raise _Invalid
                r = request
                self.pricing.blocks(
                    p,
                    g,
                    r.stamina,
                    r.prior_perfect,
                    r.ranged,
                    r.flat_perfect,
                    r.free_perfect,
                    r.block_extra,
                )
                return Blocks(p, g)
            raise _Invalid

        return self._read("\n".join(lines), "blocks> ", parse)

    def off_turn_move(self, request: OffTurnMove) -> MoveAnswer:
        obs = request.observation
        lines = [self._status(obs), f"Off-turn window {self._context(request.context)}:"]
        lines += self._moves_line(request.moves)
        lines += self._draws_lines(request.draws) + self._ability_lines(request.abilities)
        if request.opportunist_budget is not None:
            lines += [
                f"  a {t:<9} opportunist melee attack (max {request.opportunist_budget} stamina)"
                for t in request.targets
            ]
            if request.opportunist_slip is not None and request.opportunist_slip_targets:
                by_target: dict[str, list[Cell]] = {}
                for cell, tgts in request.opportunist_slip_targets.items():
                    for t in tgts:
                        by_target.setdefault(t, []).append(cell)
                for t, cells in sorted(by_target.items()):
                    sample = " ".join(f"{x},{y}" for x, y in sorted(cells)[:6])
                    lines.append(
                        f"  a {t:<9} X,Y  opportunist slip (free, up to "
                        f"{request.opportunist_slip.max_squares} sq) + attack (e.g. {sample})"
                    )
            lines += [
                f"  s {t:<9} opportunist shot (max {request.opportunist_budget} stamina)"
                for t in request.shots
            ]
            if request.opportunist_slip is not None and request.opportunist_shot_slip_targets:
                by_shot: dict[str, list[Cell]] = {}
                for cell, tgts in request.opportunist_shot_slip_targets.items():
                    for t in tgts:
                        by_shot.setdefault(t, []).append(cell)
                for t, cells in sorted(by_shot.items()):
                    sample = " ".join(f"{x},{y}" for x, y in sorted(cells)[:6])
                    lines.append(
                        f"  s {t:<9} X,Y  hit & run slip + shot (e.g. {sample})"
                    )
            if request.sand_targets and request.sand_cost is not None:
                lines += [
                    f"  sand {t:<6} opportunist sand in the eyes ({request.sand_cost} stamina)"
                    for t in request.sand_targets
                ]
            if request.opportunist_slip is not None and request.opportunist_sand_slip_targets:
                by_sand: dict[str, list[Cell]] = {}
                for cell, tgts in request.opportunist_sand_slip_targets.items():
                    for t in tgts:
                        by_sand.setdefault(t, []).append(cell)
                for t, cells in sorted(by_sand.items()):
                    sample = " ".join(f"{x},{y}" for x, y in sorted(cells)[:6])
                    lines.append(
                        f"  sand {t:<6} X,Y  opportunist slip + sand (e.g. {sample})"
                    )
        if request.fluid_sources and request.fluid_targets:
            srcs = ", ".join(f"{s}:{n}" for s, n in sorted(request.fluid_sources.items()))
            dsts = ", ".join(request.fluid_targets)
            lines.append(
                f"  shift SRC DST:N ...  fluid reserve (-1 held from {srcs} -> {dsts})"
            )
        if request.can_drop_prone:
            cost_txt = (
                f"{request.drop_prone_cost} stamina"
                if request.drop_prone_cost is not None
                else "1 dash"
            )
            lines.append(f"  prone      dash to drop prone in place ({cost_txt})")
        if request.stand_up_cost is not None:
            lines.append(f"  stand      stand up ({request.stand_up_cost} stamina)")
        lines.append("  p          pass")

        def parse(line: str) -> MoveAnswer:
            words = line.split() or ["p"]
            cmd = words[0]
            arg = words[1] if len(words) > 1 else None
            if cmd == "m" and request.moves is not None:
                return self._route(obs, request.moves, words[1:])
            if cmd == "d":
                return Draw(_pick(arg, [d.loadout for d in request.draws]))
            if cmd == "u":
                return self._ability(words, request.abilities)
            if cmd == "a":
                if len(words) >= 3 and request.opportunist_slip is not None:
                    slip_mv = self._route(obs, request.opportunist_slip, words[2:])
                    allowed = request.opportunist_slip_targets.get(slip_mv.path[-1], ())
                    return Attack(_pick(arg, allowed), slip_path=slip_mv.path)
                if request.targets:
                    return Attack(_pick(arg, request.targets))
            if cmd == "s":
                if len(words) >= 3 and request.opportunist_slip is not None:
                    slip_mv = self._route(obs, request.opportunist_slip, words[2:])
                    allowed = request.opportunist_shot_slip_targets.get(slip_mv.path[-1], ())
                    return Shoot(_pick(arg, allowed), slip_path=slip_mv.path)
                if request.shots:
                    return Shoot(_pick(arg, request.shots))
            if cmd == "sand":
                if len(words) >= 3 and request.opportunist_slip is not None:
                    slip_mv = self._route(obs, request.opportunist_slip, words[2:])
                    allowed = request.opportunist_sand_slip_targets.get(slip_mv.path[-1], ())
                    return SandInTheEyes(_pick(arg, allowed), slip_path=slip_mv.path)
                if request.sand_targets:
                    return SandInTheEyes(_pick(arg, request.sand_targets))
            if cmd == "shift" and len(words) >= 3 and request.fluid_sources:
                src = _pick(arg, list(request.fluid_sources))
                transfers: dict[str, int] = {}
                for tok in words[2:]:
                    if ":" not in tok:
                        raise _Invalid
                    t, n_str = tok.split(":", 1)
                    transfers[t] = transfers.get(t, 0) + int(n_str)
                return ShiftHold(src, transfers)
            if cmd == "prone" and request.can_drop_prone:
                return DropProne()
            if cmd == "stand" and request.stand_up_cost is not None:
                return StandUp()
            if cmd in ("p", "pass"):
                return Pass()
            raise _Invalid

        return self._read("\n".join(lines), "off-turn> ", parse)

    def holds(self, request: HoldRequest) -> Holds:
        lines = [
            self._status(request.observation),
            f"Set holds {self._context(request.context)}: up to {request.stamina} ready stamina "
            f"on {', '.join(request.targets)}. Enter ID:N ... (or none / p).",
        ]

        def parse(line: str) -> Holds:
            words = line.replace(",", " ").split()
            if not words or words in (["none"], ["p"], ["pass"]):
                return Holds()
            tokens: dict[str, int] = {}
            i = 0
            while i < len(words):
                w = words[i]
                if ":" in w:
                    t, n_str = w.split(":", 1)
                    i += 1
                elif i + 1 < len(words):
                    t, n_str = w, words[i + 1]
                    i += 2
                else:
                    raise _Invalid
                if t not in request.targets:
                    raise _Invalid
                n = int(n_str)
                if n < 0:
                    raise _Invalid
                tokens[t] = tokens.get(t, 0) + n
            if sum(tokens.values()) > request.stamina:
                raise _Invalid
            return Holds({t: n for t, n in tokens.items() if n > 0})

        return self._read("\n".join(lines), "holds> ", parse)

    def avoid(self, request: AvoidOA) -> Avoid:
        extras = request.extras or (0,) * len(request.enemies)
        costs: list[str] = []
        for enemy, cap, extra in zip(request.enemies, request.caps, extras, strict=True):
            base = self.pricing.avoid_opportunity(
                1,
                caps=[cap],
                trackers=request.trackers,
                on_turn=request.on_turn,
            ).total
            total = self.pricing.avoid_opportunity(
                1,
                caps=[cap],
                trackers=request.trackers,
                on_turn=request.on_turn,
                extras=[extra] if request.extras else None,
            ).total
            costs.append(f"{enemy}: {base}+{extra}={total}" if extra else f"{enemy}: {total}")
        if len(request.enemies) > 1:
            all_total = self.pricing.avoid_opportunity(
                len(request.enemies),
                caps=request.caps,
                trackers=request.trackers,
                on_turn=request.on_turn,
                extras=request.extras,
            ).total
            cost_summary = f"{', '.join(costs)}; all: {all_total}"
        else:
            cost_summary = ", ".join(costs)
        hold_note = (
            f" (held stamina: {dict(zip(request.enemies, extras, strict=True))})"
            if any(extras)
            else ""
        )
        text = (
            f"Leaving {request.leaving} {self._context(request.context)}: "
            f"{', '.join(request.enemies)} threaten it (OA caps {list(request.caps)}){hold_note}. "
            f"Pay any off? ({cost_summary}; you have {request.stamina})"
        )

        def parse(line: str) -> Avoid:
            words = line.replace(",", " ").split()
            if not words or words == ["none"]:
                return Avoid()
            chosen = set(request.enemies) if words == ["all"] else set(words)
            if not chosen <= set(request.enemies):
                raise _Invalid
            ordered = tuple(e for e in request.enemies if e in chosen)
            caps = [request.caps[request.enemies.index(e)] for e in ordered]
            paid_extras = (
                [extras[request.enemies.index(e)] for e in ordered] if request.extras else None
            )
            quote = self.pricing.avoid_opportunity(
                len(caps),
                caps=caps,
                trackers=request.trackers,
                on_turn=request.on_turn,
                extras=paid_extras,
            )
            if quote.total > request.stamina and not self.rules.opportunity.allows_debt():
                raise _Invalid
            return Avoid(ordered)

        return self._read(text, "avoid> ", parse)

    def take_oa(self, request: TakeOA) -> OATake:
        held = f", +{request.tokens} held" if request.tokens else ""
        lines = [
            f"{request.target} leaves {request.leaving} {self._context(request.context)}: "
            f"opportunity attack? ({'no cap' if request.cap is None else f'cap {request.cap}'}"
            f"{held})"
        ]
        for o in request.options:
            prices = ", ".join(f"{k}: {q.total}" for k, q in enumerate(o.quotes, 1))
            lines.append(f"  {o.weapon} ({o.name}): stamina by steps {prices}")
        lines.append("  0          decline")

        def parse(line: str) -> OATake:
            words = line.split() or ["0"]
            weapon = words[0] if len(words) == 2 else request.options[0].weapon
            k = int(words[-1])
            if k == 0:
                return OATake()
            (option,) = [o for o in request.options if o.weapon == weapon]
            if not 0 < k <= len(option.quotes):
                raise _Invalid
            return OATake(weapon, k)

        return self._read("\n".join(lines), "oa> ", parse)

    def aim(self, request: AimRequest) -> int:
        prices = ", ".join(f"{k}: {q.total}" for k, q in enumerate(request.quotes))
        text = (
            f"Shot at {request.target} ({request.band}, cover {request.cover}"
            + (f", -{request.penalty} range penalty if it stays" if request.penalty else "")
            + f") {self._context(request.context)}: how many aims? At least "
            f"{request.required} to hit. Stamina by aims: {prices}."
        )

        def parse(line: str) -> int:
            k = int(line)
            if not 0 <= k <= request.max_aims:
                raise _Invalid
            return k

        return self._read(text, "aims> ", parse)

    def dive(self, request: DiveRequest) -> MoveAnswer:
        obs = request.observation
        better = sorted(c for c, level in request.cover_after.items() if level > request.cover)
        if request.hit_and_run:
            intro = (
                f"Hit and Run {self._context(request.context)}: free post-action Opportunist "
                f"movement (up to {request.moves.max_squares} sq, normal OAs apply), or p to stay."
            )
        elif request.melee_dive_bonus > 0:
            label = "Clean Escape" if request.melee_dive_bonus >= 2 else "Slip Away"
            intro = (
                f"{request.shooter}'s melee attack {self._context(request.context)}: "
                f"{request.damage} damage, {request.crit_dice} critical dice. {label}: dash out "
                f"of reach for +{request.melee_dive_bonus} MD (no OA from {request.shooter} "
                f"unless held), or p to stay."
            )
        else:
            intro = (
                f"{request.shooter}'s roll {self._context(request.context)}: {request.damage} "
                f"damage, {request.crit_dice} critical dice. Move (dive for cover, or Tactical "
                "Withdrawal's step), or p to stay."
            )
        lines = [self._status(obs), intro]
        if request.defense is not None:
            lines.append(
                f"  staying: block {request.damage} against defense {request.defense}"
                + (f", armor {request.armor}" if request.armor is not None else "")
                + (
                    f", at most {request.limit} HP before crits"
                    if request.limit is not None
                    else ""
                )
            )
        lines += self._moves_line(request.moves)
        if request.can_dive_prone:
            lines.append(
                f"  prone      dive prone in place ({request.dive_prone_cost} stamina, "
                "counts as a dive)"
            )
        if request.stand_up_cost is not None:
            lines.append(f"  stand      stand up ({request.stand_up_cost} stamina)")
        if better:
            lines.append("  better cover at: " + " ".join(f"{x},{y}" for x, y in better[:12]))
        if request.defense_after:
            changed = sorted(
                c
                for c in request.defense_after
                if (request.damage_after.get(c), request.defense_after[c])
                != (request.damage, request.defense)
            )
            if changed:
                lines.append(
                    "  from other squares (block/defense): "
                    + " ".join(
                        f"{x},{y}:{request.damage_after.get((x, y), request.damage)}"
                        f"/{request.defense_after[(x, y)]}"
                        for x, y in changed[:16]
                    )
                )

        def parse(line: str) -> MoveAnswer:
            words = line.split() or ["p"]
            if words[0] == "m":
                return self._route(obs, request.moves, words[1:])
            if words[0] == "prone" and request.can_dive_prone:
                return DropProne()
            if words[0] == "stand" and request.stand_up_cost is not None:
                return StandUp()
            if words[0] in ("p", "pass"):
                return Pass()
            raise _Invalid

        return self._read("\n".join(lines), "move> ", parse)

    def react_draw(self, request: ReactDrawRequest) -> Draw | Pass:
        obs = request.observation
        kind = "shot" if request.ranged else "attack"
        lines = [
            self._status(obs),
            f"{request.attacker}'s {kind} {self._context(request.context)}: {request.damage} "
            f"damage, {request.crit_dice} critical dice. Draw a weapon before blocking, or p "
            "to pass:",
        ]
        lines += self._draws_lines(request.draws)
        lines.append("  p          pass")

        def parse(line: str) -> Draw | Pass:
            words = line.split() or ["p"]
            cmd = words[0]
            arg = words[1] if len(words) > 1 else None
            if cmd == "d":
                return Draw(_pick(arg, [d.loadout for d in request.draws]))
            if cmd in ("p", "pass"):
                return Pass()
            raise _Invalid

        return self._read("\n".join(lines), "draw> ", parse)

    def ability(self, request: AbilityRequest) -> UseAbility | Pass:
        facts = ", ".join(f"{k} {v}" for k, v in request.facts.items())
        lines = [
            f"Ability window: {request.window} {self._context(request.context)}"
            + (f" ({facts})" if facts else "")
        ]
        lines += self._ability_lines(request.options) + ["  p          pass"]

        def parse(line: str) -> UseAbility | Pass:
            words = line.split() or ["p"]
            if words[0] == "u":
                return self._ability(words, request.options)
            if words[0] in ("p", "pass"):
                return Pass()
            raise _Invalid

        return self._read("\n".join(lines), "ability> ", parse)

    def forced_move(self, request: ForcedMoveRequest) -> ForceMove | Pass:
        dests = " ".join(f"{x},{y}" for x, y in request.destinations)
        if request.ability == "duelist_footwork":
            intro = (
                f"Duelist Footwork {self._context(request.context)}: step 1 square (spends "
                f"remaining free movement; avoids target OA unless held). Options: {dests}, or p."
            )
        else:
            intro = (
                f"{request.ability} {self._context(request.context)}: move {request.target} "
                f"from {request.origin} to one of {dests}, or p to pass."
            )

        def parse(line: str) -> ForceMove | Pass:
            words = line.split() or ["p"]
            if words[0] in ("p", "pass"):
                return Pass()
            cell = _cell(words[-1])
            if cell not in request.destinations:
                raise _Invalid
            return ForceMove(cell)

        return self._read(intro, "move> ", parse)


def _objective_line(o: ObjectiveView) -> str:
    """One line on the scenario objective; its zone is drawn as * on the board."""
    if o.kind == "hold":
        need = "control at the deadline" if o.score == "final" else f"{o.rounds} rounds"
        how = f"{o.control} control, {o.score}: {need}; scored {o.progress}, streak {o.streak}"
    else:
        where = "zone *" if o.kind == "reach" else "an exit"
        how = f"{o.count} of {', '.join(o.who)} to {where}; {o.progress} so far"
    return f"  Objective {o.id} ({o.kind}, team {o.team}, by round {o.deadline}, {o.status}): {how}"
