"""The broker routes every decision to its creature's agent, refuses illegal answers, and
logs each decision. It never substitutes an answer (ground rule 5)."""

from collections.abc import Mapping

from stamina_engine.agents.decisions import (
    AbilityOption,
    AbilityRequest,
    Agent,
    AimAnswer,
    AimChoice,
    AimRequest,
    Attack,
    AttackBarrier,
    Avoid,
    AvoidOA,
    BlocksRequest,
    CastSpell,
    CommitAnswer,
    CommitChoice,
    Commitment,
    DecisionRecord,
    DiveRequest,
    Draw,
    DrawOption,
    DropProne,
    DropSustain,
    EndTurn,
    Flee,
    ForcedMoveAnswer,
    ForcedMoveRequest,
    ForceMove,
    HelpDying,
    HoldRequest,
    Holds,
    Move,
    MoveAnswer,
    MoveOptions,
    OATake,
    OffTurnMove,
    Pass,
    ReactDrawRequest,
    SandInTheEyes,
    ShiftHold,
    Shoot,
    SpellOption,
    StandUp,
    Surrender,
    SustainKeep,
    SustainKeepRequest,
    TakeOA,
    Timed,
    TurnAnswer,
    TurnCommand,
    UnshakenKeep,
    UnshakenRequest,
    UseAbility,
)
from stamina_engine.core.errors import RulesError
from stamina_engine.grid.battlefield import Battlefield, Cell
from stamina_engine.grid.geometry import distance, neighbours
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.pricing import Pricing, Quote, sustain_surcharge_for_count
from stamina_engine.spells.catalog import COMBAT_SPELLS
from stamina_engine.spells.geometry import wall_cells_valid

cites = (
    "Packet: Commitment",
    "Packet: Blocking",
    "Packet: Free Movement",
    "Packet: Dash",
    "Packet: Avoiding Opportunity Attacks",
    "Packet: Making Opportunity Attacks",
    "Review F11",
)


def path_text(path: tuple[Cell, ...]) -> str:
    return "move " + " ".join(f"{x},{y}" for x, y in path)


class Broker:
    def __init__(self, agents: Mapping[str, Agent], pricing: Pricing) -> None:
        self.agents = agents
        self.pricing = pricing
        self.records: list[DecisionRecord] = []
        self._timed = {who: a for who, a in agents.items() if isinstance(a, Timed)}

    def check_path(
        self, who: str, field: Battlefield | None, moves: MoveOptions | None, path: object
    ) -> None:
        """A path must be legal step by step, end on a destination, and fit max_squares."""
        if moves is None or field is None:
            raise RulesError(f"{who} can't move now")
        if not isinstance(path, tuple) or not path:
            raise RulesError(f"{who} gave an empty or malformed path {path!r}")
        if len(path) > moves.max_squares:
            raise RulesError(
                f"{who}'s path is {len(path)} squares; it can afford {moves.max_squares}"
            )
        rule = self.pricing.rules.grid
        prev = moves.start
        for cell in path:
            if cell not in neighbours(field, prev, rule) or cell in moves.no_entry:
                raise RulesError(f"{who} can't step from {prev} to {cell}")
            prev = cell
        if prev not in moves.destinations:
            raise RulesError(f"{who} can't end a move on {prev}")

    def turn_command(self, req: TurnCommand) -> TurnAnswer:
        answer = self.agents[req.who].turn_command(req)
        if isinstance(answer, Attack):
            if answer.target not in req.targets:
                raise RulesError(f"{req.who} can't attack {answer.target}; options {req.targets}")
            if answer.slip_path:
                raise RulesError(f"{req.who} can't use an Opportunist slip on its own turn")
            text, acted = f"attack {answer.target}", True
        elif isinstance(answer, SandInTheEyes):
            if answer.target not in req.sand_targets:
                raise RulesError(
                    f"{req.who} can't use Sand in the Eyes on {answer.target}; "
                    f"options {req.sand_targets}"
                )
            if answer.slip_path:
                raise RulesError(f"{req.who} can't use an Opportunist slip on its own turn")
            text, acted = f"sand {answer.target}", True
        elif isinstance(answer, Move):
            self.check_path(req.who, req.observation.field, req.moves, answer.path)
            if answer.drop_prone and not req.can_drop_prone:
                raise RulesError(f"{req.who} can't drop prone during this move")
            text = path_text(answer.path) + (" prone" if answer.drop_prone else "")
            acted = True
        elif isinstance(answer, DropProne):
            if not req.can_drop_prone:
                raise RulesError(f"{req.who} can't drop prone now")
            text, acted = "drop prone", True
        elif isinstance(answer, StandUp):
            if req.stand_up_cost is None:
                raise RulesError(f"{req.who} can't stand up now")
            text, acted = "stand up", True
        elif isinstance(answer, Shoot):
            if answer.target not in req.shots:
                raise RulesError(f"{req.who} can't shoot {answer.target}; options {req.shots}")
            if answer.slip_path:
                raise RulesError(f"{req.who} can't use an Opportunist slip on its own turn")
            text, acted = f"shoot {answer.target}", True
        elif isinstance(answer, CastSpell):
            self._check_cast_spell(req, answer)
            text, acted = f"cast {answer.spell}", True
        elif isinstance(answer, DropSustain):
            if answer.sustain_id not in req.sustained_ids:
                raise RulesError(
                    f"{req.who} can't drop sustain {answer.sustain_id}; options {req.sustained_ids}"
                )
            text, acted = f"drop {answer.sustain_id}", True
        elif isinstance(answer, AttackBarrier):
            valid = req.ranged_barrier_targets if answer.ranged else req.barrier_targets
            if answer.barrier_id not in valid:
                raise RulesError(
                    f"{req.who} can't attack barrier {answer.barrier_id}; options {valid}"
                )
            if not answer.ranged and answer.steps < 1:
                raise RulesError(f"{req.who}: barrier attack needs >= 1 step")
            if answer.ranged and answer.aims < 0:
                raise RulesError(f"{req.who}: barrier shot aims must be >= 0")
            text, acted = f"attack_barrier {answer.barrier_id}", True
        elif isinstance(answer, Draw):
            self._check_draw(req.who, req.draws, answer)
            text, acted = f"draw {answer.loadout}", True
        elif isinstance(answer, UseAbility):
            self._check_ability(req.who, req.abilities, answer)
            text, acted = f"ability {answer.name}", True
        elif isinstance(answer, HelpDying):
            if answer.target not in req.help_targets:
                raise RulesError(
                    f"{req.who} can't help {answer.target}; options {req.help_targets}"
                )
            text, acted = f"help {answer.target}", True
        elif isinstance(answer, Flee):
            if not req.can_flee:
                raise RulesError(f"{req.who} can't flee from here")
            text, acted = "flee", True
        elif isinstance(answer, Surrender):
            if not req.can_surrender:
                raise RulesError(f"{req.who} can't surrender here")
            text, acted = "surrender", True
        elif isinstance(answer, EndTurn):
            text, acted = "end turn", False
        else:
            raise RulesError(f"{req.who} gave {answer!r} to a TurnCommand")
        self._record(
            req.observation.round,
            req.who,
            "turn_command",
            req.option_count,
            None,
            text,
            acted,
            req.context,
        )
        return answer

    def _check_cast_spell(self, req: TurnCommand | OffTurnMove, answer: CastSpell) -> None:
        opt: SpellOption | None = next((o for o in req.spells if o.spell == answer.spell), None)
        if opt is None:
            opts = tuple(o.spell for o in req.spells)
            raise RulesError(f"{req.who} can't cast {answer.spell!r}; options {opts}")
        sp = COMBAT_SPELLS[answer.spell]
        if sp.variable_steps and not 1 <= answer.steps <= opt.max_steps:
            raise RulesError(
                f"{req.who}: {sp.name} steps {answer.steps} outside 1..{opt.max_steps}"
            )
        if sp.uses_aim:
            if not 0 <= answer.aims <= opt.max_aims:
                raise RulesError(
                    f"{req.who}: {sp.name} aims {answer.aims} outside 0..{opt.max_aims}"
                )
        elif answer.aims != 0:
            raise RulesError(f"{req.who}: {sp.name} does not use Aim")
        if sp.aoe_kind in ("3x3", "pillar1") or sp.teleport_range > 0:
            if answer.center not in opt.centers:
                raise RulesError(f"{req.who}: {sp.name} invalid square {answer.center}")
        elif sp.aoe_kind == "cone3":
            if answer.direction not in opt.directions:
                raise RulesError(f"{req.who}: {sp.name} invalid direction {answer.direction}")
        elif sp.aoe_kind == "line6":
            if answer.line_target not in opt.line_targets:
                raise RulesError(f"{req.who}: {sp.name} invalid line target {answer.line_target}")
        elif sp.aoe_kind == "wall3":
            field = req.observation.field
            origin = req.observation.me.pos
            if field is None or origin is None or not opt.wall_valid:
                raise RulesError(f"{req.who}: {sp.name} needs a grid map")
            occupied = frozenset(
                v.pos
                for v in (req.observation.me, *req.observation.others)
                if v.pos is not None and (v.status == "active")
            )
            if not wall_cells_valid(
                field,
                origin,
                answer.wall_cells,
                self.pricing.rules.grid,
                occupied,
                barriers=req.observation.barrier_cells(),
            ):
                raise RulesError(f"{req.who}: invalid Force Wall cells {answer.wall_cells}")
        elif sp.aoe_kind in ("burst1", "aura2"):
            pass
        elif sp.split_rays > 0 and answer.split_targets:
            if len(answer.split_targets) != sp.split_rays:
                raise RulesError(
                    f"{req.who}: {sp.name} split_targets needs {sp.split_rays} entries"
                )
            for tid in answer.split_targets:
                if tid not in opt.targets:
                    raise RulesError(f"{req.who}: {sp.name} invalid ray target {tid!r}")
            if not 0 <= answer.stat_ray < sp.split_rays:
                raise RulesError(f"{req.who}: {sp.name} invalid stat_ray {answer.stat_ray}")
        elif sp.id == "bless":
            if not answer.targets or len(answer.targets) > opt.max_targets:
                raise RulesError(
                    f"{req.who}: Bless requires 1..{opt.max_targets} targets, got {answer.targets}"
                )
            if len(set(answer.targets)) != len(answer.targets):
                raise RulesError(f"{req.who}: Bless target listed twice")
            for tid in answer.targets:
                if tid not in opt.targets:
                    raise RulesError(f"{req.who}: Bless invalid target {tid!r}")
            extra_sustain = (len(answer.targets) - 1) * sp.sustain_extra_per_target
            if opt.quote.total + opt.sustain + extra_sustain > req.observation.me.stamina:
                raise RulesError(
                    f"{req.who}: can't afford Bless on {len(answer.targets)} targets"
                )
        else:
            if len(answer.targets) != 1 or answer.targets[0] not in opt.targets:
                raise RulesError(
                    f"{req.who}: {sp.name} invalid target {answer.targets}; options {opt.targets}"
                )
        if answer.echo_target is not None:
            if not opt.can_echo:
                raise RulesError(f"{req.who}: {sp.name} cannot use Phantasmal Echo")
            if answer.echo_target not in opt.targets or answer.echo_target == answer.targets[0]:
                raise RulesError(
                    f"{req.who}: invalid echo target {answer.echo_target!r}"
                )
            t1 = req.observation.view(answer.targets[0])
            t2 = req.observation.view(answer.echo_target)
            if (
                t1.pos is not None
                and t2.pos is not None
                and distance(t1.pos, t2.pos, self.pricing.rules.grid) > opt.echo_range
            ):
                raise RulesError(
                    f"{req.who}: echo target {answer.echo_target!r} beyond INT range"
                )
            need = opt.quote.total + 2 + opt.sustain + opt.echo_sustain_extra
            if need > req.observation.me.stamina:
                raise RulesError(
                    f"{req.who}: can't afford Phantasmal Echo ({need} > "
                    f"{req.observation.me.stamina})"
                )

    def sustain_keep(self, req: SustainKeepRequest) -> SustainKeep:
        """End-of-turn Step 1 sustain drop choice. Agents without sustain_keep keep all."""
        fn = getattr(self.agents[req.who], "sustain_keep", None)
        answer: object = fn(req) if fn is not None else SustainKeep()
        if not isinstance(answer, SustainKeep):
            raise RulesError(f"{req.who} gave {answer!r} to a SustainKeepRequest")
        valid_ids = {s.id for s in req.sustained}
        for sid in answer.drop:
            if sid not in valid_ids:
                raise RulesError(f"{req.who} can't drop unknown sustain {sid!r}")
        if len(set(answer.drop)) != len(answer.drop):
            raise RulesError(f"{req.who} listed sustain drop twice")
        text = "drop " + ",".join(answer.drop) if answer.drop else "keep all"
        self._record(
            req.observation.round,
            req.who,
            "sustain_keep",
            req.option_count,
            None,
            text,
            bool(answer.drop),
            req.context,
        )
        return answer

    def unshaken(self, req: UnshakenRequest) -> UnshakenKeep:
        """Reworked Unshaken (0.14.0): choose up to `budget` (Will) held stamina to preserve."""
        fn = getattr(self.agents[req.who], "unshaken", None)
        if fn is not None:
            answer: object = fn(req)
        else:
            # Deterministic default for agents without unshaken(): preserve whole sustains
            # first, then reach hold, then largest individual holds up to budget.
            step = self.pricing.rules.resources.sustain_escalation_step()
            rem = req.budget
            keep_sustains: list[str] = []
            for s in req.sustained:
                new_cnt = len(keep_sustains) + 1
                prev_sur = sustain_surcharge_for_count(len(keep_sustains), step)
                new_sur = sustain_surcharge_for_count(new_cnt, step)
                need = s.held + (new_sur - prev_sur)
                if need <= rem:
                    keep_sustains.append(s.id)
                    rem -= need
            keep_reach = min(req.reach_hold, rem)
            rem -= keep_reach
            keep_holds: dict[str, int] = {}
            for tid, amt in sorted(req.holds.items(), key=lambda kv: (-kv[1], kv[0])):
                take = min(amt, rem)
                if take > 0:
                    keep_holds[tid] = take
                    rem -= take
            answer = UnshakenKeep(keep_holds, keep_reach, tuple(keep_sustains))
        if not isinstance(answer, UnshakenKeep):
            raise RulesError(f"{req.who} gave {answer!r} to an UnshakenRequest")
        total = 0
        if not isinstance(answer.reach, int) or isinstance(answer.reach, bool) or answer.reach < 0:
            raise RulesError(f"{req.who}: invalid Unshaken reach {answer.reach!r}")
        if answer.reach > req.reach_hold:
            raise RulesError(f"{req.who}: Unshaken reach {answer.reach} > {req.reach_hold}")
        total += answer.reach
        for tid, n in answer.holds.items():
            if tid not in req.holds or not isinstance(n, int) or isinstance(n, bool) or n < 0:
                raise RulesError(f"{req.who}: invalid Unshaken hold {tid!r}:{n!r}")
            if n > req.holds[tid]:
                raise RulesError(f"{req.who}: Unshaken hold {tid} {n} > {req.holds[tid]}")
            total += n
        sustain_map = {s.id: s.held for s in req.sustained}
        if len(set(answer.sustains)) != len(answer.sustains):
            raise RulesError(f"{req.who}: duplicate Unshaken sustain")
        for sid in answer.sustains:
            if sid not in sustain_map:
                raise RulesError(f"{req.who}: unknown Unshaken sustain {sid!r}")
            total += sustain_map[sid]
        step = self.pricing.rules.resources.sustain_escalation_step()
        total += sustain_surcharge_for_count(len(answer.sustains), step)
        if total > req.budget:
            raise RulesError(
                f"{req.who}: Unshaken kept {total} held stamina, budget is {req.budget}"
            )
        self._record(
            req.observation.round,
            req.who,
            "unshaken",
            req.option_count,
            None,
            f"keep {total}/{req.budget}",
            total > 0,
            req.context,
        )
        return answer

    def holds(self, req: HoldRequest) -> Holds:
        """Experiment (the hold rule). An agent without a holds method sets none."""
        fn = getattr(self.agents[req.who], "holds", None)
        answer = fn(req) if fn is not None else Holds()
        if not isinstance(answer, Holds):
            raise RulesError(f"{req.who} gave {answer!r} to a HoldRequest")
        if not isinstance(answer.reach, int) or isinstance(answer.reach, bool) or answer.reach < 0:
            raise RulesError(f"{req.who}: bad reach hold {answer.reach!r}")
        if answer.reach > 0:
            if not req.allow_reach_hold:
                raise RulesError(f"{req.who} can't set a reach hold (needs Hold the Line)")
            if any(n > 0 for n in answer.tokens.values()):
                raise RulesError(f"{req.who} can't mix a reach hold with individual holds")
            if answer.reach > req.stamina:
                raise RulesError(
                    f"{req.who} set {answer.reach} reach hold with {req.stamina} stamina"
                )
            total = answer.reach
            text = f"reach:{answer.reach}"
        else:
            total = 0
            for target, n in answer.tokens.items():
                if target not in req.targets:
                    raise RulesError(f"{req.who} can't hold {target}; options {req.targets}")
                if not isinstance(n, int) or isinstance(n, bool) or n < 0:
                    raise RulesError(f"{req.who}: {n!r} tokens on {target}")
                total += n
            if total > req.stamina:
                raise RulesError(f"{req.who} set {total} tokens with {req.stamina} stamina")
            text = " ".join(f"{t}:{n}" for t, n in answer.tokens.items() if n) or "none"
        self._record(
            req.observation.round,
            req.who,
            "holds",
            req.option_count,
            None,
            text,
            total > 0,
            req.context,
        )
        return answer

    def commitment(self, req: Commitment) -> CommitAnswer:
        raw = self.agents[req.who].commitment(req)
        if isinstance(raw, CommitChoice):
            steps = raw.steps
            sweep_cells = raw.sweep_cells
        elif isinstance(raw, int) and not isinstance(raw, bool):
            steps = raw
            sweep_cells = ()
        else:
            raise RulesError(f"{req.who} committed {raw!r}; options 0..{req.max_steps}")
        low = 0 if req.allow_withdraw else 1
        if (
            not isinstance(steps, int)
            or isinstance(steps, bool)
            or not low <= steps <= req.max_steps
        ):
            raise RulesError(f"{req.who} committed {steps!r}; options {low}..{req.max_steps}")
        if sweep_cells:
            if steps == 0:
                raise RulesError(f"{req.who} can't sweep with 0 steps")
            arc = next((a for a in req.sweep_arcs if a.cells == sweep_cells), None)
            if arc is None:
                raise RulesError(f"{req.who} gave illegal sweep arc {sweep_cells!r}")
            total_cost = req.quotes[steps - 1].total + arc.extra_cost
            if req.stamina and total_cost > req.stamina:
                raise RulesError(
                    f"{req.who} can't afford {steps} steps + sweep ({total_cost} > {req.stamina})"
                )
        text = f"{steps} sweep({len(sweep_cells)})" if sweep_cells else str(steps)
        self._record(
            req.observation.round,
            req.who,
            "commitment",
            req.option_count,
            None,
            text,
            steps > 0,
            req.context,
        )
        return CommitChoice(steps, sweep_cells) if sweep_cells else steps

    def forced_move(self, req: ForcedMoveRequest) -> ForcedMoveAnswer:
        """Forced movement choice (Shove). Agents without forced_move pass."""
        fn = getattr(self.agents[req.who], "forced_move", None)
        answer: object = fn(req) if fn is not None else Pass()
        if isinstance(answer, ForceMove):
            if answer.dest not in req.destinations:
                raise RulesError(
                    f"{req.who} can't push {req.target} to {answer.dest}; "
                    f"options {req.destinations}"
                )
            text = f"{req.ability} {req.target} {answer.dest[0]},{answer.dest[1]}"
            acted = True
        elif isinstance(answer, Pass):
            if not req.allow_pass:
                raise RulesError(f"{req.who} must choose a square for {req.ability}")
            text, acted = "pass", False
        else:
            raise RulesError(f"{req.who} gave {answer!r} to a ForcedMoveRequest")
        self._record(
            req.observation.round,
            req.who,
            "forced_move",
            req.option_count,
            None,
            text,
            acted,
            req.context,
        )
        return answer

    def blocks(self, req: BlocksRequest) -> Blocks:
        answer = self.agents[req.who].blocks(req)
        if (
            not isinstance(answer, Blocks)
            or answer.perfect < req.free_perfect
            or answer.grazing < 0
        ):
            raise RulesError(f"{req.who} gave {answer!r} to a Blocks request")
        cost = self.pricing.blocks(
            answer.perfect,
            answer.grazing,
            prior_perfect=req.prior_perfect,
            ranged=req.ranged,
            flat=req.flat_perfect,
            free_perfect=req.free_perfect,
            extra=req.block_extra,
        )
        if cost.total > req.stamina:
            raise RulesError(f"{req.who}'s blocks cost {cost.total}, has {req.stamina}")
        self._record(
            req.observation.round,
            req.who,
            "blocks",
            req.option_count,
            req.nondominated,
            f"{answer.perfect}p{answer.grazing}g",
            answer.count > 0,
            req.context,
        )
        return answer

    def _check_draw(self, who: str, draws: tuple[DrawOption, ...], answer: Draw) -> None:
        if answer.loadout not in {d.loadout for d in draws}:
            raise RulesError(
                f"{who} can't draw {answer.loadout!r} now; options {[d.loadout for d in draws]}"
            )

    def off_turn_move(self, req: OffTurnMove) -> MoveAnswer:
        answer = self.agents[req.who].off_turn_move(req)
        if isinstance(answer, Move):
            self.check_path(req.who, req.observation.field, req.moves, answer.path)
            if answer.drop_prone and not req.can_drop_prone:
                raise RulesError(f"{req.who} can't drop prone during this move")
            text = path_text(answer.path) + (" prone" if answer.drop_prone else "")
            acted = True
        elif isinstance(answer, DropProne):
            if not req.can_drop_prone:
                raise RulesError(f"{req.who} can't drop prone now")
            text, acted = "drop prone", True
        elif isinstance(answer, StandUp):
            if req.stand_up_cost is None:
                raise RulesError(f"{req.who} can't stand up now")
            text, acted = "stand up", True
        elif isinstance(answer, Draw):
            self._check_draw(req.who, req.draws, answer)
            text, acted = f"draw {answer.loadout}", True
        elif isinstance(answer, UseAbility):
            self._check_ability(req.who, req.abilities, answer)
            text, acted = f"ability {answer.name}", True
        elif isinstance(answer, Attack):
            if answer.slip_path:
                self.check_path(
                    req.who, req.observation.field, req.opportunist_slip, answer.slip_path
                )
                end_cell = answer.slip_path[-1]
                legal_targets = req.opportunist_slip_targets.get(end_cell, ())
                if answer.target not in legal_targets:
                    raise RulesError(
                        f"{req.who} can't opportunist-attack {answer.target} from {end_cell}; "
                        f"options {legal_targets}"
                    )
                text = f"slip {path_text(answer.slip_path)} attack {answer.target}"
                acted = True
            else:
                if answer.target not in req.targets:
                    raise RulesError(
                        f"{req.who} can't opportunist-attack {answer.target}; options {req.targets}"
                    )
                text, acted = f"attack {answer.target}", True
        elif isinstance(answer, Shoot):
            if answer.slip_path:
                self.check_path(
                    req.who, req.observation.field, req.opportunist_slip, answer.slip_path
                )
                end_cell = answer.slip_path[-1]
                legal_targets = req.opportunist_shot_slip_targets.get(end_cell, ())
                if answer.target not in legal_targets:
                    raise RulesError(
                        f"{req.who} can't opportunist-shoot {answer.target} from {end_cell}; "
                        f"options {legal_targets}"
                    )
                text = f"slip {path_text(answer.slip_path)} shoot {answer.target}"
                acted = True
            else:
                if answer.target not in req.shots:
                    raise RulesError(
                        f"{req.who} can't opportunist-shoot {answer.target}; options {req.shots}"
                    )
                text, acted = f"shoot {answer.target}", True
        elif isinstance(answer, SandInTheEyes):
            if answer.slip_path:
                self.check_path(
                    req.who, req.observation.field, req.opportunist_slip, answer.slip_path
                )
                end_cell = answer.slip_path[-1]
                legal_targets = req.opportunist_sand_slip_targets.get(end_cell, ())
                if answer.target not in legal_targets:
                    raise RulesError(
                        f"{req.who} can't opportunist-sand {answer.target} from {end_cell}; "
                        f"options {legal_targets}"
                    )
                text = f"slip {path_text(answer.slip_path)} sand {answer.target}"
                acted = True
            else:
                if answer.target not in req.sand_targets:
                    raise RulesError(
                        f"{req.who} can't opportunist-sand {answer.target}; "
                        f"options {req.sand_targets}"
                    )
                text, acted = f"sand {answer.target}", True
        elif isinstance(answer, CastSpell):
            self._check_cast_spell(req, answer)
            text, acted = f"cast {answer.spell}", True
        elif isinstance(answer, ShiftHold):
            if answer.source not in req.fluid_sources:
                raise RulesError(
                    f"{req.who} can't shift hold from {answer.source}; "
                    f"options {sorted(req.fluid_sources)}"
                )
            avail = req.fluid_sources[answer.source] - 1
            total_shift = 0
            for tid, n in answer.transfers.items():
                if tid not in req.fluid_targets or tid == answer.source:
                    raise RulesError(
                        f"{req.who} can't shift held stamina onto {tid}; "
                        f"options {req.fluid_targets}"
                    )
                if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
                    raise RulesError(f"{req.who}: invalid shift amount {n!r} onto {tid}")
                total_shift += n
            if total_shift <= 0 or total_shift > avail:
                raise RulesError(
                    f"{req.who} shifted {total_shift} from {answer.source}; limit 1..{avail}"
                )
            parts = " ".join(f"{t}:{n}" for t, n in answer.transfers.items())
            text, acted = f"shift {answer.source} -> {parts}", True
        elif isinstance(answer, Holds):
            if req.hold_limit <= 0:
                raise RulesError(f"{req.who} can't set holds in this dash phase")
            if (
                not isinstance(answer.reach, int)
                or isinstance(answer.reach, bool)
                or answer.reach < 0
            ):
                raise RulesError(f"{req.who}: {answer.reach!r} reach hold tokens")
            if answer.reach > 0:
                if not req.allow_reach_hold:
                    raise RulesError(f"{req.who} can't set a reach hold (needs Hold the Line)")
                if any(n > 0 for n in answer.tokens.values()):
                    raise RulesError(
                        f"{req.who} can't combine a reach hold with individual holds"
                    )
                if answer.reach > req.hold_limit:
                    raise RulesError(
                        f"{req.who} dash-held {answer.reach} reach tokens; "
                        f"limit 1..{req.hold_limit}"
                    )
                text = f"hold *:{answer.reach}"
            else:
                total = 0
                for target, n in answer.tokens.items():
                    if target not in req.hold_targets:
                        raise RulesError(
                            f"{req.who} can't dash-hold {target}; options {req.hold_targets}"
                        )
                    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
                        raise RulesError(f"{req.who}: {n!r} tokens on {target}")
                    total += n
                if total <= 0 or total > req.hold_limit:
                    raise RulesError(
                        f"{req.who} dash-held {total} tokens; limit 1..{req.hold_limit}"
                    )
                text = "hold " + " ".join(f"{t}:{n}" for t, n in answer.tokens.items() if n)
            acted = True
        elif isinstance(answer, Pass):
            text, acted = "pass", False
        else:
            raise RulesError(f"{req.who} gave {answer!r} to an off-turn move request")
        self._record(
            req.observation.round,
            req.who,
            "off_turn_move",
            req.option_count,
            None,
            text,
            acted,
            req.context,
        )
        return answer

    def avoid(self, req: AvoidOA) -> Avoid:
        answer = self.agents[req.who].avoid(req)
        if not isinstance(answer, Avoid) or not isinstance(answer.enemies, tuple):
            raise RulesError(f"{req.who} gave {answer!r} to an avoid request")
        if (
            not isinstance(answer.hp_pay, int)
            or isinstance(answer.hp_pay, bool)
            or answer.hp_pay < 0
        ):
            raise RulesError(f"{req.who} gave bad hp_pay {answer.hp_pay!r}")
        if len(set(answer.enemies)) != len(answer.enemies) or not set(answer.enemies) <= set(
            req.enemies
        ):
            raise RulesError(f"{req.who} can't pay off {answer.enemies}; options {req.enemies}")
        ordered = tuple(e for e in req.enemies if e in answer.enemies)
        if ordered != answer.enemies:
            raise RulesError(f"{req.who}: list enemies in the request's order, {req.enemies}")
        if answer.hp_pay > 0:
            if not answer.enemies:
                raise RulesError(f"{req.who} paid HP without avoiding any enemy")
            if req.tear_free_str <= 0 or answer.hp_pay > req.max_hp_pay:
                raise RulesError(
                    f"{req.who} can't pay {answer.hp_pay} HP with Tear Free "
                    f"(max {req.max_hp_pay}, STR {req.tear_free_str})"
                )
        if answer.enemies:
            if req.hold_only:
                total_held = sum(req.extras[req.enemies.index(e)] for e in answer.enemies)
                quote = Quote((total_held,))
            else:
                caps = [req.caps[req.enemies.index(e)] for e in answer.enemies]
                extras = (
                    [req.extras[req.enemies.index(e)] for e in answer.enemies]
                    if req.extras
                    else None
                )
                quote = self.pricing.avoid_opportunity(
                    len(caps), caps=caps, trackers=req.trackers, on_turn=req.on_turn, extras=extras
                )
            if answer.hp_pay > 0 and (answer.hp_pay - 1) * req.tear_free_str >= quote.total:
                raise RulesError(
                    f"{req.who} overpaid {answer.hp_pay} HP for {quote.total} avoidance "
                    f"(STR {req.tear_free_str})"
                )
            stamina_due = max(0, quote.total - answer.hp_pay * req.tear_free_str)
            if stamina_due > req.stamina and not self.pricing.rules.opportunity.allows_debt():
                raise RulesError(
                    f"{req.who} can't pay {stamina_due} stamina to avoid; has {req.stamina}"
                )
        hp_tag = f" ({answer.hp_pay}hp)" if answer.hp_pay else ""
        self._record(
            req.observation.round,
            req.who,
            "avoid",
            req.option_count,
            None,
            ("avoid " + ",".join(answer.enemies) + hp_tag) if answer.enemies else "avoid none",
            bool(answer.enemies),
            req.context,
        )
        return answer

    def take_oa(self, req: TakeOA) -> OATake:
        answer = self.agents[req.who].take_oa(req)
        if not isinstance(answer, OATake) or isinstance(answer.steps, bool):
            raise RulesError(f"{req.who} gave {answer!r} to an OA request")
        held_note = ""
        if answer.steps:
            option = next((o for o in req.options if o.weapon == answer.weapon), None)
            if option is None or not 0 < answer.steps <= len(option.quotes):
                raise RulesError(f"{req.who} can't take {answer.steps} steps with {answer.weapon}")
            quote = option.quotes[answer.steps - 1]
            default_held = min(req.tokens, quote.total)
            if answer.use_held is not None:
                if not isinstance(answer.use_held, int) or isinstance(answer.use_held, bool):
                    raise RulesError(f"{req.who} gave invalid use_held={answer.use_held!r}")
                if not 0 <= answer.use_held <= default_held:
                    raise RulesError(
                        f"{req.who} can't spend {answer.use_held} held stamina "
                        f"(max {default_held} for {quote.total} stam OA)"
                    )
                if not req.allow_hold_choice and answer.use_held != default_held:
                    raise RulesError(
                        f"{req.who} must spend held stamina first under this ruleset "
                        f"({default_held}, not {answer.use_held})"
                    )
                ready_spent = quote.total - answer.use_held
                if option.held_only and ready_spent > 0:
                    raise RulesError(
                        f"{req.who}'s {option.weapon} OA must be paid entirely from held stamina"
                    )
                if option.ready_cap is not None and ready_spent > option.ready_cap:
                    raise RulesError(
                        f"{req.who} can't spend {ready_spent} ready stamina "
                        f"(base OA cap is {option.ready_cap})"
                    )
                if ready_spent > req.ready_stamina:
                    raise RulesError(
                        f"{req.who} can't spend {ready_spent} ready stamina "
                        f"(has {req.ready_stamina})"
                    )
                if answer.use_held != default_held:
                    held_note = f" h{answer.use_held}"
        elif answer.steps != 0:
            raise RulesError(f"{req.who} gave {answer.steps} steps")
        elif answer.use_held not in (None, 0):
            raise RulesError(
                f"{req.who} can't specify use_held={answer.use_held} when declining OA"
            )
        self._record(
            req.observation.round,
            req.who,
            "take_oa",
            req.option_count,
            None,
            f"oa {answer.weapon} {answer.steps}{held_note}" if answer.steps else "decline",
            answer.steps > 0,
            req.context,
        )
        return answer

    def _check_ability(
        self, who: str, options: tuple[AbilityOption, ...], answer: UseAbility
    ) -> None:
        if answer.name not in {o.name for o in options}:
            raise RulesError(
                f"{who} can't use {answer.name!r} now; options {[o.name for o in options]}"
            )

    def ability(self, req: AbilityRequest) -> UseAbility | Pass:
        answer = self.agents[req.who].ability(req)
        if isinstance(answer, UseAbility):
            self._check_ability(req.who, req.options, answer)
            text, acted = f"ability {answer.name}", True
        elif isinstance(answer, Pass):
            text, acted = "pass", False
        else:
            raise RulesError(f"{req.who} gave {answer!r} to an ability request")
        self._record(
            req.observation.round,
            req.who,
            "ability",
            req.option_count,
            None,
            text,
            acted,
            req.context,
        )
        return answer

    def aim(self, req: AimRequest) -> AimAnswer:
        raw = self.agents[req.who].aim(req)
        if isinstance(raw, AimChoice):
            if (
                not isinstance(raw.aims, int)
                or isinstance(raw.aims, bool)
                or raw.aims < 0
            ):
                raise RulesError(f"{req.who} aimed {raw!r}")
            if raw.use_hold:
                if not req.steady_aim_quotes:
                    raise RulesError(f"{req.who} can't use Steady Aim here")
                if raw.aims > req.max_steady_aims:
                    raise RulesError(
                        f"{req.who} aimed {raw.aims} with Steady Aim; "
                        f"options 0..{req.max_steady_aims}"
                    )
            elif raw.aims > req.max_aims:
                raise RulesError(f"{req.who} aimed {raw.aims}; options 0..{req.max_aims}")
            choice = raw
        elif isinstance(raw, int) and not isinstance(raw, bool):
            if 0 <= raw <= req.max_aims:
                choice = AimChoice(raw, use_hold=False)
            elif req.steady_aim_quotes and 0 <= raw <= req.max_steady_aims:
                choice = AimChoice(raw, use_hold=True)
            else:
                hi = req.max_steady_aims if req.steady_aim_quotes else req.max_aims
                raise RulesError(f"{req.who} aimed {raw!r}; options 0..{hi}")
        else:
            raise RulesError(f"{req.who} aimed {raw!r}; options 0..{req.max_aims}")
        text = f"{choice.aims}+hold" if choice.use_hold and choice.aims else str(choice.aims)
        self._record(
            req.observation.round,
            req.who,
            "aim",
            req.option_count,
            None,
            text,
            True,
            req.context,
        )
        return choice if choice.use_hold else choice.aims

    def dive(self, req: DiveRequest) -> MoveAnswer:
        answer = self.agents[req.who].dive(req)
        if isinstance(answer, Move):
            self.check_path(req.who, req.observation.field, req.moves, answer.path)
            if answer.drop_prone and not (
                self.pricing.rules.movement.allows_prone() and not req.observation.me.prone
            ):
                raise RulesError(f"{req.who} can't drop prone during this dive")
            text = path_text(answer.path) + (" prone" if answer.drop_prone else "")
            acted = True
        elif isinstance(answer, DropProne):
            if not req.can_dive_prone:
                raise RulesError(f"{req.who} can't dive prone in place now")
            text, acted = "dive prone", True
        elif isinstance(answer, StandUp):
            if req.stand_up_cost is None:
                raise RulesError(f"{req.who} can't stand up during this reaction")
            text, acted = "stand up", True
        elif isinstance(answer, Pass):
            text, acted = "stay", False
        else:
            raise RulesError(f"{req.who} gave {answer!r} to a dive request")
        self._record(
            req.observation.round,
            req.who,
            "dive",
            req.option_count,
            None,
            text,
            acted,
            req.context,
        )
        return answer

    def react_draw(self, req: ReactDrawRequest) -> Draw | Pass:
        """Step 4 (Reactions) off-turn draw (packet 0.12.1). Agents without react_draw pass."""
        fn = getattr(self.agents[req.who], "react_draw", None)
        answer = fn(req) if fn is not None else Pass()
        if isinstance(answer, Draw):
            self._check_draw(req.who, req.draws, answer)
            text, acted = f"draw {answer.loadout}", True
        elif isinstance(answer, Pass):
            text, acted = "pass", False
        else:
            raise RulesError(f"{req.who} gave {answer!r} to a ReactDrawRequest")
        self._record(
            req.observation.round,
            req.who,
            "react_draw",
            req.option_count,
            None,
            text,
            acted,
            req.context,
        )
        return answer

    def _record(
        self,
        round_: int,
        who: str,
        kind: str,
        options: int,
        nondominated: int | None,
        answer: str,
        acted: bool,
        context: tuple[str, ...],
    ) -> None:
        timed = self._timed.get(who)
        seconds = timed.take_seconds() if timed is not None else None
        self.records.append(
            DecisionRecord(
                round_, who, kind, options, nondominated, answer, acted, context, seconds
            )
        )
