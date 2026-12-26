"""Tactical agent v1 (ENGINE_PLAN agent family 3): a grid-aware utility agent for melee.

It is built from small scorers in agents/grid_view.py:
- engagers: how many enemies could attack a square next turn;
- exposure: avoidance or OA cost along a path;
- oa_value: what an enemy's OA would cost it (block stamina + w x injury, exact).

What it does:
- **Its turn.** Pick a target with the target policy. Among the squares it can attack that
  target from, reachable this turn (free movement, plus purchases if enough stamina is left
  for its commitment), it takes the one with the fewest engagers, then the least exposure,
  then the shortest path, and attacks with its commitment policy. If it can't reach the
  target this turn, it approaches with free movement to the square that gets closest, again
  preferring fewer engagers.
- **After attacking.** With free movement left: a reach weapon steps back out of the target's
  reach while keeping it in its own (reach spacing); otherwise, if two or more enemies could
  engage it, it steps to a square with fewer, if that costs no avoidance.
- **Off-turn windows.** It retreats when at least `retreat_engaged` enemies could engage it,
  or when it is engaged at all with stamina below `low_stamina` of its maximum: to the
  affordable square with the fewest engagers, if that is strictly fewer and costs at most
  half its stamina. It never moves off-turn otherwise.
- **Avoidance.** It pays off an enemy when that enemy could make an OA and the OA's expected
  cost to it is more than the price.
- **Opportunity attacks.** It takes the largest one that fits.

Weights are data in the agent spec, which is the hook M4's NPC profiles fill. Cover seeking
and diving wait for ranged attacks (M3).
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from fractions import Fraction

from stamina_engine.agents.ability_policy import AbilityPolicy, is_merciless, is_riposte
from stamina_engine.agents.blocking import solver_blocks
from stamina_engine.agents.decisions import (
    AbilityRequest,
    AimRequest,
    Attack,
    AttackBarrier,
    Avoid,
    AvoidOA,
    BlocksRequest,
    CastSpell,
    CombatantView,
    Commitment,
    DiveRequest,
    Draw,
    DropProne,
    EndTurn,
    Flee,
    ForcedMoveAnswer,
    ForcedMoveRequest,
    ForceMove,
    HoldRequest,
    Holds,
    Move,
    MoveAnswer,
    MoveOptions,
    OATake,
    Observation,
    OffTurnMove,
    Pass,
    ReactDrawRequest,
    Shoot,
    StandUp,
    Surrender,
    SustainKeep,
    SustainKeepRequest,
    TakeOA,
    TurnAnswer,
    TurnCommand,
    UseAbility,
)
from stamina_engine.agents.estimates import Target, exact_estimate
from stamina_engine.agents.grid_view import (
    Board,
    attack_squares,
    block_score,
    is_melee_threat,
    is_shooter,
    ranged_loadout,
    shot_value,
)
from stamina_engine.agents.objective_play import (
    Goal,
    closer_free,
    denier_order,
    goal,
    in_goal,
)
from stamina_engine.agents.scripted import CommitPolicy, avoid_worth_it, sized_oa
from stamina_engine.agents.spell_ai import (
    choose_spell_reaction,
    choose_spell_turn,
    choose_sustain_keep,
    is_caster,
    is_frontline_caster,
)
from stamina_engine.core.errors import ConfigError
from stamina_engine.grid.battlefield import Cell
from stamina_engine.grid.geometry import distance, reach_cells
from stamina_engine.grid.los import Cover
from stamina_engine.grid.threat import melee_weapons, primary_melee_weapon
from stamina_engine.rules.exchange import Blocks
from stamina_engine.rules.pricing import Pricing
from stamina_engine.rules.ruleset import RuleSet
from stamina_engine.spells.catalog import COMBAT_SPELLS

cites = (
    "Packet: Positioning",
    "Packet: Free Movement",
    "Packet: Dash",
    "Review F6",
)

TARGET_MODES = frozenset({"lowest_stamina", "nearest", "first", "focus", "smart"})
HOLD_MODES = frozenset({"auto", "smart", "none"})
DASH_MODES = frozenset({"retreat", "proactive"})
PRONE_MODES = frozenset({"off", "smart"})


@dataclass
class TacticalAgent:
    rules: RuleSet
    commit: CommitPolicy
    target_mode: str = "lowest_stamina"
    w: Fraction = Fraction(3)
    retreat_engaged: int = 2
    low_stamina: Fraction = Fraction(1, 3)
    reach_spacing: bool = True
    flee_below: Fraction = Fraction(0)  # at or below this fraction of max HP, head for an exit
    surrender_below: Fraction = Fraction(0)  # ...and surrender when engaged (0: never)
    abilities: AbilityPolicy | None = None  # None: pass every ability window
    objective: str = "kill"  # or "first" (agents/objective_play.py)
    hold_mode: str = "auto"  # "auto", "smart" (Tier 1), or "none"
    dash_mode: str = "retreat"  # "retreat" (v1) or "proactive" (Tier 1)
    prone_mode: str = "off"  # "off" (v1) or "smart" (Tier 1)
    _pending: int = field(default=0, init=False)
    _plan: tuple[int, str] = field(default=(-1, ""), init=False)  # (round, stage) this turn
    _acted_round: int = field(default=-1, init=False)  # round it already attacked or shot in
    _spell_draw_round: int = field(default=-1, init=False)  # <=1 free caster draw/sheathe/turn
    _ended_state: tuple[int, Cell | None, tuple[tuple[str, Cell | None], ...]] = field(
        default=(0, None, ()), init=False, repr=False
    )

    def __post_init__(self) -> None:
        if self.target_mode not in TARGET_MODES:
            raise ConfigError(f"tactical target must be one of {sorted(TARGET_MODES)}")
        if self.hold_mode not in HOLD_MODES:
            raise ConfigError(f"tactical holds must be one of {sorted(HOLD_MODES)}")
        if self.dash_mode not in DASH_MODES:
            raise ConfigError(f"tactical dash must be one of {sorted(DASH_MODES)}")
        if self.prone_mode not in PRONE_MODES:
            raise ConfigError(f"tactical prone must be one of {sorted(PRONE_MODES)}")
        self.pricing = Pricing(self.rules)

    # --- helpers ---------------------------------------------------------------------

    @property
    def _hold_aware(self) -> bool:
        """True when any Tier 1 mode is enabled (keeps v1 defaults 100% untouched)."""
        return (
            self.dash_mode == "proactive"
            or self.hold_mode == "smart"
            or self.target_mode == "smart"
        )

    @staticmethod
    def _turns_until(obs: Observation, reference: str, who: str) -> int:
        """How many active turns happen after `reference` until `who` acts in cyclic
        `obs.order` (1 = acts next; large if order is empty)."""
        active = [
            cid
            for cid in obs.order
            if (cid == obs.me.id and obs.me.status == "active")
            or any(v.id == cid and v.status == "active" for v in obs.others)
        ]
        if reference not in active or who not in active:
            return len(active) + 1
        i = active.index(reference)
        j = active.index(who)
        diff = (j - i) % len(active)
        return diff if diff > 0 else len(active)

    @staticmethod
    def _ended_id_from_context(context: tuple[str, ...]) -> str | None:
        """Return the combatant ID whose turn just ended from an off-turn context tuple."""
        for part in context:
            if part.startswith("off-turn after "):
                return part.removeprefix("off-turn after ").strip()
            if part.startswith("after "):
                return part.removeprefix("after ").strip()
        return None

    @classmethod
    def _next_turn_after_context(cls, obs: Observation, context: tuple[str, ...]) -> str | None:
        """Who acts next after an off-turn dash phase, inferred from `context` + `obs.order`."""
        active = [
            cid
            for cid in obs.order
            if (cid == obs.me.id and obs.me.status == "active")
            or any(v.id == cid and v.status == "active" for v in obs.others)
        ]
        if not active:
            return None
        ended = cls._ended_id_from_context(context)
        if ended is not None and ended in obs.order:
            idx = obs.order.index(ended)
            for step in range(1, len(obs.order) + 1):
                cand = obs.order[(idx + step) % len(obs.order)]
                if cand in active:
                    return cand
        return active[0]

    def _acts_before_me(
        self, obs: Observation, next_turn: str | None, enemy_id: str
    ) -> bool:
        """True if `enemy_id` gets a turn before `obs.me.id` starting from `next_turn`."""
        if next_turn is None or next_turn == obs.me.id:
            return False
        if next_turn == enemy_id:
            return True
        active = [
            cid
            for cid in obs.order
            if (cid == obs.me.id and obs.me.status == "active")
            or any(v.id == cid and v.status == "active" for v in obs.others)
        ]
        if next_turn not in active or obs.me.id not in active or enemy_id not in active:
            return True
        start = active.index(next_turn)
        n = len(active)
        d_enemy = (active.index(enemy_id) - start) % n
        d_me = (active.index(obs.me.id) - start) % n
        return d_enemy < d_me

    def _attack_route_ok(
        self,
        me: CombatantView,
        target: CombatantView,
        exposure: Fraction | int,
        price: int,
    ) -> bool:
        """Guard against burning huge OA/travel stamina to poke a healthy screened target."""
        if not self._hold_aware or exposure <= 0:
            return True
        total = int(exposure) + price
        killable = target.hp <= 5 or target.stamina <= 3
        if killable:
            return total <= (me.stamina * 2) // 3
        return total <= me.stamina // 2 and int(exposure) < 6

    def _best_attack_route(
        self, board: Board, tid: str, moves: MoveOptions | None
    ) -> (
        tuple[tuple[Fraction | int, ...], Cell | None, tuple[Cell, ...], Fraction | int, int]
        | None
    ):
        """Best acceptable route to an attack square on `tid` (or standing in place if already
        in reach). Returns `(sort_key, dest_cell, path, exposure, price)` or None."""
        me, target = board.me, board.obs.view(tid)
        weapon = primary_melee_weapon(me.gear)
        if weapon is None or weapon.ranged or target.pos is None or me.pos is None:
            return None
        spots = attack_squares(board.field, self.rules, weapon.reach, target.pos)
        best: (
            tuple[
                tuple[Fraction | int, ...], Cell | None, tuple[Cell, ...], Fraction | int, int
            ]
            | None
        ) = None
        if me.pos in spots and self._steps_with(board.obs, tid, 0) > 0:
            eng = board.engagers(me.pos)
            key: tuple[Fraction | int, ...] = (
                (2 * eng, 0, eng, 0) if self._hold_aware else (eng, 0, 0)
            )
            best = (key, None, (), 0, 0)
        if moves is not None:
            free = (me.free_move_left or 0) + (me.banked or 0)
            per_dash = max(1, me.gear.extra_squares_per_purchase)
            dash_is_action = self.rules.movement.extra_is_action()
            routes = board.routes(moves, moves.max_squares, include_holds=self._hold_aware)
            for s in sorted(spots & set(moves.destinations)):
                route = routes.get(s)
                if route is None:
                    continue
                price = moves.price_by_length[len(route.path)]
                if not self._attack_route_ok(me, target, route.exposure, price):
                    continue
                extra_sq = max(0, len(route.path) - free)
                dashes = -(-extra_sq // per_dash) if (dash_is_action and extra_sq > 0) else 0
                if (
                    self._steps_with(
                        board.obs, tid, int(price) + int(route.exposure), extra_actions=dashes
                    )
                    <= 0
                ):
                    continue
                eng = board.engagers(s, moved=True)
                cost = route.exposure + price
                if self._hold_aware:
                    key = (cost + 2 * eng, cost, eng, len(route.path))
                else:
                    key = (eng, cost, len(route.path))
                if best is None or key < best[0]:
                    best = (key, s, route.path, route.exposure, price)
        return best

    def _smart_target_key(
        self, board: Board, v: CombatantView, moves: MoveOptions | None = None
    ) -> tuple[int, int, int, int, str]:
        """Lower tuple = higher priority target (Tier 1): prefer targets we can cleanly reach
        and attack this turn without blowing our stamina pool on OA avoidance, focus-firing
        allies' targets, weak/prone foes, unengaged shooters, and enemies acting sooner."""
        obs, me = board.obs, board.me
        assert me.pos is not None
        weapon = primary_melee_weapon(me.gear)
        reach = weapon.reach if (weapon is not None and not weapon.ranged) else 1
        dist = distance(me.pos, v.pos, self.rules.grid) if v.pos is not None else 0
        free = (me.free_move_left or 0) + (me.banked or 0)
        route_pen = 0
        if moves is not None and weapon is not None and not weapon.ranged:
            atk = self._best_attack_route(board, v.id, moves)
            reachable_now = atk is not None
            if atk is not None:
                _, _, _, exp, price = atk
                route_pen = 3 * int(exp) + 2 * price
        else:
            reachable_now = dist <= reach + free + me.gear.extra_squares_per_purchase
        allies_on = self._allies_on(board, v)
        held_by_ally = any(
            o.team == me.team
            and o.status == "active"
            and (o.holds.get(v.id, 0) > 0 or o.reach_hold > 0)
            for o in obs.others
        )
        bonus = 0
        if reachable_now:
            bonus -= 5 * (allies_on + int(held_by_ally))
        if v.prone:
            bonus -= 3
        if is_shooter(v) and reachable_now and allies_on == 0:
            bonus -= 4
        if self._turns_until(obs, me.id, v.id) <= 2:
            bonus -= 2
        unreach = 0 if reachable_now else 1
        return (unreach, v.stamina + bonus + route_pen, v.hp, dist, v.id)

    def _target(self, board: Board, moves: MoveOptions | None = None) -> str | None:
        enemies = board.enemies()
        if not enemies:
            return None
        g = goal(board.obs) if self.objective == "first" else None
        if g is not None and not g.pursue:  # a denier: the pursuer closest to its goal
            return denier_order(board.obs, self.rules, g, tuple(v.id for v in enemies))[0]
        me = board.me
        assert me.pos is not None
        if self.target_mode == "nearest":
            return min(enemies, key=lambda v: distance(me.pos, v.pos, self.rules.grid)).id  # type: ignore[arg-type]
        if self.target_mode == "first":
            return enemies[0].id
        if self.target_mode == "focus":
            return min(enemies, key=lambda v: (-self._allies_on(board, v), v.stamina, v.hp)).id
        if self.target_mode == "smart":
            return min(enemies, key=lambda v: self._smart_target_key(board, v, moves)).id
        return min(enemies, key=lambda v: (v.stamina, v.hp)).id

    def _allies_on(self, board: Board, enemy: CombatantView) -> int:
        """How many of my allies threaten this enemy's square (focus fire)."""
        if enemy.pos is None:
            return 0
        me = board.me
        count = 0
        for v in board.obs.others:
            if v.team != me.team or v.status != "active" or v.pos is None:
                continue
            for w in melee_weapons(v.gear):
                if enemy.pos in reach_cells(board.field, v.pos, w.reach, self.rules.grid):
                    count += 1
                    break
        return count

    def _leaving(self, board: Board, request: TurnCommand) -> TurnAnswer | None:
        """Surrender or flee when hurt past the profile's thresholds (never by default)."""
        me = board.me
        assert me.pos is not None
        top = max(1, me.profile.hp_max)
        hurt = bool(self.surrender_below) and me.hp <= self.surrender_below * top
        if hurt and request.can_surrender and board.engagers(me.pos) > 0:
            return Surrender()
        if self.flee_below and me.hp <= self.flee_below * top:
            if request.can_flee:
                return Flee()
            exits = board.field.exits()
            if exits and request.moves is not None:
                route = board.route(request.moves, list(exits), request.moves.max_squares)
                if route is not None and int(route.total) <= me.stamina:
                    return Move(route.path)
                here = me.pos
                nearest = min(exits, key=lambda e: distance(here, e, self.rules.grid))
                step = self._approach(board, nearest, request.moves)
                if step is not None:
                    return step
        return None

    def _steps_with(
        self, obs: Observation, target: str, spend: int, extra_actions: int = 0
    ) -> int:
        """The commitment if `spend` stamina goes on movement first (and `extra_actions` dashes
        advance escalation under 0.11.0+ unified escalation)."""
        trackers = obs.me.trackers
        if trackers is not None and extra_actions:
            trackers = replace(
                trackers, actions_this_turn=trackers.actions_this_turn + extra_actions
            )
        me = replace(obs.me, stamina=obs.me.stamina - spend, trackers=trackers)
        return self.commit.steps(me, obs.view(target))

    # --- its turn --------------------------------------------------------------------

    def turn_command(self, request: TurnCommand) -> TurnAnswer:
        ans = self._turn_command_inner(request)
        if isinstance(ans, EndTurn):
            obs = request.observation
            self._ended_state = (
                obs.round,
                obs.me.pos,
                tuple((v.id, v.pos) for v in obs.enemies() if v.status == "active"),
            )
        return ans

    def _turn_command_inner(self, request: TurnCommand) -> TurnAnswer:
        obs = request.observation
        if obs.me.prone and request.stand_up_cost is not None:
            if request.stand_up_cost == 0:
                return StandUp()
            if (
                self.prone_mode == "smart"
                and request.stand_up_cost <= 2
                and obs.me.stamina - request.stand_up_cost >= 2
                and (
                    request.targets
                    or request.shots
                    or (
                        obs.field is not None
                        and obs.me.pos is not None
                        and Board(obs, self.rules).engagers(obs.me.pos) > 0
                    )
                )
            ):
                return StandUp()
        if self.abilities is not None and request.abilities:
            use = self.abilities.on_turn(obs, request.abilities)
            if use is not None:
                return use
        if obs.field is None:  # the all-adjacent arena: attack, as a scripted agent would
            return self._attack_in_place(request)
        board = Board(obs, self.rules)
        me = obs.me
        assert me.trackers is not None and me.pos is not None
        stage = self._plan[1] if self._plan[0] == obs.round else ""
        leaving = self._leaving(board, request)
        if leaving is not None:
            return leaving
        g = goal(obs) if self.objective == "first" else None
        if g is not None and g.pursue and g.counts:
            return self._pursue(board, request, g, stage)
        if is_caster(me):
            spell_cmd = choose_spell_turn(
                board,
                request,
                self.rules,
                self.w,
                self._acted_round == obs.round,
                allow_free_draw=self._spell_draw_round != obs.round,
            )
            if spell_cmd is not None:
                if isinstance(spell_cmd, Draw):
                    self._spell_draw_round = obs.round
                elif isinstance(spell_cmd, CastSpell):
                    sp = COMBAT_SPELLS[spell_cmd.spell]
                    if sp.defense != "none" or me.stamina < 8:
                        self._acted_round = obs.round
                return spell_cmd
        if is_shooter(me):
            return self._archer_turn(board, request, stage)
        if self._acted_round == obs.round:
            if stage != "after" and request.moves is not None:
                self._plan = (obs.round, "after")
                step = self._contest(board, request.moves, g) or self._after_attack(
                    board, request.moves
                )
                if step is not None:
                    return step
            return EndTurn()
        tid = self._target(board, request.moves)
        if tid is None:
            return EndTurn()
        if tid in request.targets and stage == "moved":
            return self._attack(obs, tid, request)
        if stage == "":
            self._plan = (obs.round, "moved")
            step = self._move_to_attack(board, tid, request)
            if step is not None:
                return step
        if tid in request.targets:
            return self._attack(obs, tid, request)
        if request.targets:  # the chosen target is out of reach but another isn't
            return self._attack(obs, request.targets[0], request)
        if request.barrier_targets:
            mw = primary_melee_weapon(me.gear)
            if mw is not None and not mw.ranged:
                kmax = self.pricing.max_steps(
                    mw.base,
                    me.stamina,
                    me.trackers,
                    light=mw.light,
                    extra=me.gear.armor_action_extra,
                )
                if kmax >= 1:
                    self._acted_round = obs.round
                    return AttackBarrier(request.barrier_targets[0], steps=min(2, kmax))
        if stage != "after" and request.moves is not None:
            self._plan = (obs.round, "after")
            step = self._contest(board, request.moves, g)
            if step is not None:
                return step
        return EndTurn()

    # --- objectives (agents/objective_play.py) -------------------------------------------

    def _pursue(self, board: Board, request: TurnCommand, g: Goal, stage: str) -> TurnAnswer:
        """Head for the goal (buying movement up to half its stamina), flee from an exit when
        escaping, hold the zone once in it, and attack or shoot only what is in reach."""
        obs, me = board.obs, board.me
        assert me.trackers is not None
        if g.view.kind == "escape" and request.can_flee:
            return Flee()
        if self._acted_round == obs.round or stage == "shot":
            return EndTurn()
        holding = g.view.kind == "hold" and in_goal(obs, g)
        if stage == "" and request.moves is not None and not holding:
            self._plan = (obs.round, "moved")
            step = self._toward(board, request.moves, g)
            if step is not None:
                return step
        if request.shots and me.gear.weapon is not None and me.gear.weapon.ranged:
            tid = self._target_of(board, request.shots)
            if tid is not None:
                self._plan = (obs.round, "shot")
                return Shoot(tid)
        if request.targets:
            pick = self._target(board)
            tid = pick if pick in request.targets else request.targets[0]
            return self._attack(obs, tid, request)
        return EndTurn()

    def _toward(self, board: Board, moves: MoveOptions, g: Goal) -> Move | None:
        me = board.me
        goals = [c for c in g.cells if c in moves.destinations]
        route = board.route(moves, goals, moves.max_squares) if goals else None
        if route is not None and route.path and route.total <= Fraction(me.stamina, 2):
            return Move(route.path)
        cell = closer_free(board.obs, self.rules, moves, g.cells)
        if cell is None:
            return None
        free = (me.free_move_left or 0) + (me.banked or 0)
        route = board.route(moves, [cell], free)
        return Move(route.path) if route is not None and route.path else None

    def _contest(self, board: Board, moves: MoveOptions, g: Goal | None) -> Move | None:
        """A denier in a contested hold steps into the zone when free movement gets it there
        without provoking anyone."""
        if g is None or g.pursue or g.view.kind != "hold" or g.view.control == "present":
            return None
        if in_goal(board.obs, g):
            return None
        me = board.me
        free = (me.free_move_left or 0) + (me.banked or 0)
        goals = [c for c in g.cells if moves.destinations.get(c, free + 1) <= free]
        route = board.route(moves, goals, free) if goals else None
        if route is None or not route.path or route.exposure:
            return None
        return Move(route.path)

    # --- shooters ----------------------------------------------------------------------

    def _archer_turn(self, board: Board, request: TurnCommand, stage: str) -> TurnAnswer:
        """Ready the bow (free before using a weapon), step out of reach if it can still shoot
        from there, shoot once, then step away with what free movement is left."""
        obs, me = board.obs, board.me
        assert me.pos is not None
        bow = ranged_loadout(me)
        weapon = me.gear.weapon
        holding_bow = weapon is not None and weapon.ranged
        if stage == "shot":
            if request.moves is not None:
                self._plan = (obs.round, "done")
                step = self._kite(board, request.moves, None)
                if step is not None:
                    return step
            return EndTurn()
        if stage == "done":
            return EndTurn()
        if not holding_bow:
            free_bow = [d for d in request.draws if d.loadout == bow and d.quote.total == 0]
            bow_lo = me.profile.loadout(bow) if bow is not None else None
            bow_weapon = bow_lo.weapon if bow_lo is not None else None
            shot_base = (
                bow_weapon.base + bow_lo.armor_action_extra
                if bow_weapon is not None and bow_lo is not None
                else 0
            )
            if free_bow and me.stamina >= shot_base:
                return Draw(free_bow[0].loadout)
            if request.targets and self._acted_round != obs.round:
                return self._attack(obs, request.targets[0], request)  # fight with the blade
            return EndTurn()
        shots = request.shots
        exposed = board.engagers(me.pos) > 0 or bool(board.threatening(me.pos))
        if stage == "" and request.moves is not None and exposed:
            self._plan = (obs.round, "kited")
            step = self._kite(board, request.moves, self._target_of(board, shots))
            if step is not None:
                return step
        tid = self._target_of(board, shots)
        if tid is None:
            if stage == "" and request.moves is not None:
                self._plan = (obs.round, "kited")
                shot_cost = weapon.base + me.gear.armor_action_extra if weapon is not None else 0
                if self.target_mode == "smart" and (exposed or me.stamina < shot_cost):
                    step = self._recover_step(board, request.moves)
                    if step is not None:
                        return step
                    return EndTurn()
                enemy = self._target(board)
                goal = obs.view(enemy).pos if enemy is not None else None
                step = self._approach(board, goal, request.moves)
                if step is not None:
                    return step
            return EndTurn()
        self._plan = (obs.round, "shot")
        self._acted_round = obs.round
        return Shoot(tid)

    def _target_of(self, board: Board, shots: tuple[str, ...]) -> str | None:
        if not shots:
            return None
        views = [board.obs.view(t) for t in shots]
        if self.target_mode == "nearest" and board.me.pos is not None:
            here = board.me.pos
            return min(views, key=lambda v: distance(here, v.pos, self.rules.grid)).id  # type: ignore[arg-type]
        if self.target_mode == "first":
            return views[0].id
        if self.target_mode == "smart" and board.me.pos is not None:
            here = board.me.pos

            def _shot_key(v: CombatantView) -> tuple[int, int, int, int, str]:
                cov = (
                    int(board.cover_at(here, v.pos, (board.me.id, v.id)))
                    if v.pos is not None
                    else 0
                )
                allies_on = self._allies_on(board, v)
                # Focus-fire enemies engaged by allies (or lowest stamina) while respecting cover.
                score = v.stamina * 3 + v.hp * 2 + cov * 10 - allies_on * 12
                if v.prone:
                    score += 6
                if is_shooter(v) and allies_on == 0:
                    score -= 6
                if self._turns_until(board.obs, board.me.id, v.id) <= 2:
                    score -= 4
                return (score, cov, v.stamina, v.hp, v.id)

            return min(views, key=_shot_key).id
        return min(views, key=lambda v: (v.stamina, v.hp)).id

    def _kite(self, board: Board, moves: MoveOptions, keep: str | None) -> Move | None:
        """Free movement only, at most 3 stamina in avoidance: out of every enemy's reach now
        (so a shot doesn't provoke, and is blocked with Ranged Defense), or to a square fewer
        enemies could engage next turn; keeping a shot at `keep` if given. Fewest engagers,
        then least exposure to shooters, then cheapest."""
        me = board.me
        assert me.pos is not None
        free = (me.free_move_left or 0) + (me.banked or 0)
        if free <= 0:
            return None
        weapon = me.gear.weapon
        now = board.engagers(me.pos)
        now_shot = board.shot_exposure(me.pos)
        threatened_now = bool(board.threatening(me.pos))
        smart = self.target_mode == "smart"
        melee_foes = (
            [
                e.pos
                for e in board.enemies()
                if e.pos is not None and not is_shooter(e) and is_melee_threat(e)
            ]
            if smart
            else []
        )
        now_melee_dist = (
            min((distance(me.pos, p, self.rules.grid) for p in melee_foes), default=99)
            if smart
            else 0
        )
        routes = board.routes(moves, free, include_holds=self._hold_aware)
        best: tuple[tuple[bool, int, int, int, int, int, int], tuple[Cell, ...]] | None = None
        for c, route in routes.items():
            if route.total > 3:
                continue
            shot_pen = 0
            if keep is not None and weapon is not None:
                there = board.obs.view(keep).pos
                assert there is not None
                dist_keep = distance(c, there, self.rules.grid)
                band = self.rules.ranged.band(dist_keep, weapon.ranges, weapon.band_width)
                if band == "beyond" or board.cover_at(c, there, (keep, me.id)) >= Cover.TOTAL:
                    continue
                if smart:
                    shot_pen = self.rules.ranged.range_penalty(dist_keep, weapon.band_width) + {
                        "short": 0,
                        "medium": 1,
                        "long": 2,
                    }.get(band, 0)
            threatened = bool(board.threatening(c))
            e = board.engagers(c, moved=True)
            se = board.shot_exposure(c)
            min_melee = (
                min((distance(c, p, self.rules.grid) for p in melee_foes), default=99)
                if smart
                else 0
            )
            peek_hide = (
                smart
                and keep is None
                and route.total == 0
                and not threatened
                and e <= now
                and se < now_shot
            )
            pull_away = (
                smart
                and keep is None
                and route.total == 0
                and not threatened
                and e <= now
                and se <= now_shot
                and now > 0
                and min_melee > now_melee_dist
            )
            if not (e < now or (threatened_now and not threatened) or peek_hide or pull_away):
                continue
            key = (
                threatened,
                e,
                se,
                int(route.total),
                shot_pen if smart else 0,
                -min_melee if smart else 0,
                len(route.path),
            )
            if best is None or key < best[0]:
                best = (key, route.path)
        return Move(best[1]) if best is not None else None

    def _attack_in_place(self, request: TurnCommand) -> TurnAnswer:
        obs = request.observation
        assert obs.me.trackers is not None
        if is_caster(obs.me):
            spell_cmd = choose_spell_turn(
                None,
                request,
                self.rules,
                self.w,
                self._acted_round == obs.round,
                allow_free_draw=self._spell_draw_round != obs.round,
            )
            if spell_cmd is not None:
                if isinstance(spell_cmd, Draw):
                    self._spell_draw_round = obs.round
                elif isinstance(spell_cmd, CastSpell):
                    sp = COMBAT_SPELLS[spell_cmd.spell]
                    if sp.defense != "none" or obs.me.stamina < 8:
                        self._acted_round = obs.round
                return spell_cmd
        if self._acted_round == obs.round or not request.targets:
            return EndTurn()
        return self._attack(
            obs, min(request.targets, key=lambda t: (obs.view(t).stamina, obs.view(t).hp)), request
        )

    def _attack(self, obs: Observation, tid: str, request: TurnCommand) -> TurnAnswer:
        steps = self.commit.steps(obs.me, obs.view(tid))
        if steps <= 0 or tid not in request.targets:
            return EndTurn()
        self._pending = steps
        self._acted_round = obs.round
        return Attack(tid)

    def _move_to_attack(self, board: Board, tid: str, request: TurnCommand) -> Move | None:
        moves = request.moves
        me, target = board.me, board.obs.view(tid)
        weapon = primary_melee_weapon(me.gear)
        if weapon is None or weapon.ranged or target.pos is None or me.pos is None:
            return None
        if self.target_mode == "smart" and not any(
            self._steps_with(board.obs, e.id, 0) > 0 for e in board.enemies()
        ):
            return self._recover_step(board, moves)
        spots = attack_squares(board.field, self.rules, weapon.reach, target.pos)
        here = me.pos in spots
        best = self._best_attack_route(board, tid, moves)
        if best is not None:
            return Move(best[2]) if best[2] else None
        if here:
            return None
        return self._approach(board, target.pos, moves)

    def _recover_step(self, board: Board, moves: MoveOptions | None) -> Move | None:
        """Free, zero-exposure spacing on a recovery turn when unable to attack or shoot:
        reduce enemy engagers or duck into cover instead of marching into melee at 0 stamina."""
        me = board.me
        if moves is None or me.pos is None:
            return None
        free = (me.free_move_left or 0) + (me.banked or 0)
        if free <= 0:
            return None
        now_thr = bool(board.threatening(me.pos))
        now_e = board.engagers(me.pos)
        now_se = board.shot_exposure(me.pos)
        melee_foes = [
            e.pos
            for e in board.enemies()
            if e.pos is not None and not is_shooter(e) and is_melee_threat(e)
        ]
        now_dist = min((distance(me.pos, p, self.rules.grid) for p in melee_foes), default=99)
        routes = board.routes(moves, free, include_holds=True)
        best: tuple[tuple[bool, int, int, int, int], tuple[Cell, ...]] | None = None
        for c, route in routes.items():
            if not route.path or route.total != 0:
                continue
            thr = bool(board.threatening(c))
            if thr and not now_thr:
                continue
            e = board.engagers(c, moved=True)
            se = board.shot_exposure(c)
            d = min((distance(c, p, self.rules.grid) for p in melee_foes), default=99)
            improves = (
                (now_thr and not thr)
                or e < now_e
                or (e == now_e and se < now_se)
                or (now_e > 0 and e == now_e and se <= now_se and d > now_dist)
            )
            if not improves:
                continue
            key = (thr, e, se, -d, len(route.path))
            if best is None or key < best[0]:
                best = (key, route.path)
        return Move(best[1]) if best is not None else None

    def _approach(self, board: Board, goal: Cell | None, moves: MoveOptions | None) -> Move | None:
        """Free movement only, to the reachable square closest to goal. Under Tier 1
        (`_hold_aware`), never pays OA exposure just to approach without attacking and avoids
        parking inside an enemy's reach without threatening anyone back."""
        me = board.me
        if moves is None or goal is None or me.pos is None:
            return None
        free = (me.free_move_left or 0) + (me.banked or 0)
        if free <= 0:
            return None
        now = distance(me.pos, goal, self.rules.grid)
        if self._hold_aware:
            routes = board.routes(moves, free, include_holds=True)
            enemy_cells = {e.pos for e in board.enemies() if e.pos is not None}
            best_safe: tuple[tuple[int, bool, int, int, int, Cell], tuple[Cell, ...]] | None = None
            for c, rt in routes.items():
                if not rt.path or rt.exposure != 0:
                    continue
                d = distance(c, goal, self.rules.grid)
                if d >= now:
                    continue
                threatened = bool(board.threatening(c))
                threatens_back = bool(board.attack_spots(c) & enemy_cells)
                eff_d = d + (2 if threatened and not threatens_back else 0)
                key = (
                    eff_d,
                    threatened and not threatens_back,
                    board.shot_exposure(c),
                    board.engagers(c, moved=True),
                    len(rt.path),
                    c,
                )
                if best_safe is None or key < best_safe[0]:
                    best_safe = (key, rt.path)
            return Move(best_safe[1]) if best_safe is not None else None
        options = [c for c, n in moves.destinations.items() if n <= free]
        if not options:
            return None
        closest = min(distance(c, goal, self.rules.grid) for c in options)
        nearest = [c for c in options if distance(c, goal, self.rules.grid) == closest]
        pick = min(
            nearest, key=lambda c: (board.shot_exposure(c), board.engagers(c, moved=True), c)
        )
        if distance(pick, goal, self.rules.grid) >= now:
            return None
        route = board.route(moves, [pick], free)
        return Move(route.path) if route is not None else None

    def _after_attack(self, board: Board, moves: MoveOptions) -> Move | None:
        me = board.me
        assert me.pos is not None
        free = (me.free_move_left or 0) + (me.banked or 0)
        if free <= 0:
            return None
        options = [c for c, n in moves.destinations.items() if n <= free]
        weapon = primary_melee_weapon(me.gear)
        if self.reach_spacing and weapon is not None and not weapon.ranged and weapon.reach > 1:
            enemies = board.enemies()
            near = [
                e
                for e in enemies
                if e.pos is not None and distance(me.pos, e.pos, self.rules.grid) <= weapon.reach
            ]
            if near:
                foe = near[0]
                assert foe.pos is not None
                theirs = max((w.reach for w in melee_weapons(foe.gear)), default=0)
                d = distance(me.pos, foe.pos, self.rules.grid)
                if d <= theirs:
                    good = [
                        c
                        for c in options
                        if theirs < distance(c, foe.pos, self.rules.grid) <= weapon.reach
                    ]
                    if good:
                        routes = board.routes(moves, free, include_holds=self._hold_aware)
                        if self._hold_aware:
                            good = [
                                c
                                for c in good
                                if (r := routes.get(c)) is not None and r.exposure == 0
                            ]
                        if good:
                            pick = min(
                                good,
                                key=lambda c: (
                                    board.engagers(c, moved=True),
                                    moves.destinations[c],
                                    c,
                                ),
                            )
                            route = routes.get(pick)
                            if route is not None:
                                return Move(route.path)
        engaged = board.engagers(me.pos)
        if engaged >= 2:
            better = []
            routes = board.routes(moves, free, include_holds=self._hold_aware)
            for c in options:
                route = routes.get(c)
                if route is None or route.exposure != 0:
                    continue
                e = board.engagers(c, moved=True)
                if e < engaged:
                    better.append(((e, len(route.path), c), route))
            if better:
                return Move(min(better, key=lambda b: b[0])[1].path)
        return None

    def commitment(self, request: Commitment) -> int:
        if not 0 < self._pending <= request.max_steps:
            self._pending = min(max(self._pending, 1), request.max_steps)
        return self._pending

    def blocks(self, request: BlocksRequest) -> Blocks:
        return solver_blocks(request, self.rules, self.w)

    # --- off its turn ----------------------------------------------------------------

    def off_turn_move(self, request: OffTurnMove) -> MoveAnswer:
        obs = request.observation
        if self.abilities is not None:
            opp = self.abilities.opportunist(request)
            if opp is not None:
                action, steps = opp
                self._pending = steps
                return action
        if obs.field is None:
            return Pass()
        if self.dash_mode == "proactive":
            return self._proactive_off_turn(request)
        board = Board(obs, self.rules)
        me = obs.me
        assert me.pos is not None
        engaged = board.engagers(me.pos)
        low = me.stamina < self.low_stamina * me.max_stamina
        blade = self._blade(request)
        if engaged < self.retreat_engaged and not (engaged >= 1 and low):
            return blade if engaged >= 1 and blade is not None else Pass()
        moves = request.moves
        if moves is None:
            return blade if blade is not None else Pass()
        g = goal(obs) if self.objective == "first" else None
        hold = g is not None and g.pursue and g.counts and g.view.kind == "hold"
        keep = g.cells if g is not None and hold and in_goal(obs, g) else None
        budget = Fraction(me.stamina, 2)
        best: tuple[tuple[int, Fraction | int, int], tuple[Cell, ...]] | None = None
        routes = board.routes(moves, moves.max_squares)
        for c in sorted(moves.destinations):
            route = routes.get(c)
            if route is None or route.total > budget or (keep is not None and c not in keep):
                continue
            e = board.engagers(c, moved=True)
            if e >= engaged:
                continue
            key = (e, route.total, len(route.path))
            if best is None or key < best[0]:
                best = (key, route.path)
        if best is not None:
            return Move(best[1])
        return blade if blade is not None else Pass()

    def _proactive_off_turn(self, request: OffTurnMove) -> MoveAnswer:
        """Tier 1 off-turn dash heuristic:
        1. Stand up from Prone if melee enemies threaten us.
        2. Retreat when outnumbered or low stamina (preferring cover).
        3. Ready a free melee blade if engaged with a bow out.
        4. Duck into cover when exposed to an active enemy shooter.
        5. Melee close-in onto kiting shooters, intercept flankers threatening allied shooters,
           or bridge a 1-dash gap right before our turn so our turn starts in free-move reach.
        Respects 0.13.1 bundled activations (`request.bundled`) so it never chains pointless dashes.
        """
        obs = request.observation
        assert obs.field is not None
        board = Board(obs, self.rules)
        me = obs.me
        assert me.pos is not None
        # Never spend off-turn dash/stand-up stamina + unified escalation right before our own
        # turn (where we immediately get free movement and 0 escalation!).
        nxt = self._next_turn_after_context(obs, request.context)
        if nxt == me.id:
            return Pass()

        # Only enemies who actually act BEFORE our next turn pose an imminent threat right now.
        imminent_ids = frozenset(
            e.id for e in board.enemies() if self._acts_before_me(obs, nxt, e.id)
        )
        imminent = board.engagers(me.pos, only=imminent_ids)
        engaged = board.engagers(me.pos)
        low = me.stamina < self.low_stamina * me.max_stamina
        blade = self._blade(request)

        # 1. Stand up if Prone and an imminent melee threat acts before us (avoids +1 stam/block).
        if (
            self.prone_mode == "smart"
            and me.prone
            and request.stand_up_cost is not None
            and imminent >= 1
            and request.stand_up_cost <= max(2, me.stamina // 3)
        ):
            return StandUp()

        moves = request.moves
        g = goal(obs) if self.objective == "first" else None
        hold = g is not None and g.pursue and g.counts and g.view.kind == "hold"
        keep = g.cells if g is not None and hold and in_goal(obs, g) else None

        # 2. Defensive retreat when outnumbered by imminent foes or low stamina with an imminent
        #    attacker (hold-aware avoidance; never yo-yo back right after our own turn with an
        #    unchanged board, never burn multi-dash stamina on a partial retreat, and never
        #    partially retreat before Round 1 starts when nobody is threatening us).
        ended = self._ended_id_from_context(request.context)
        before_fight = any(p == "off-turn before the fight" for p in request.context)
        enemy_positions = tuple((e.id, e.pos) for e in board.enemies())
        just_ended_unchanged = (
            ended == me.id and self._ended_state == (obs.round, me.pos, enemy_positions)
        )
        if (
            not just_ended_unchanged
            and (imminent >= self.retreat_engaged or (imminent >= 1 and low))
            and moves is not None
        ):
            budget = Fraction(me.stamina, 2)
            per_dash = max(1, me.gear.extra_squares_per_purchase)
            threatened_now = bool(board.threatening(me.pos))
            best_ret: (
                tuple[tuple[int, int, int, Fraction | int, int], tuple[Cell, ...]] | None
            ) = None
            routes = board.routes(moves, moves.max_squares, include_holds=True)
            for c in sorted(moves.destinations):
                route = routes.get(c)
                if route is None or route.total > budget or (keep is not None and c not in keep):
                    continue
                e_imm = board.engagers(c, moved=True, only=imminent_ids)
                if e_imm >= imminent:
                    continue
                if e_imm > 0:
                    if before_fight and not threatened_now:
                        continue
                    dashes = -(-len(route.path) // per_dash)
                    if not low and (dashes > 1 or route.total > 3):
                        continue
                key_r = (
                    e_imm,
                    board.engagers(c, moved=True),
                    board.shot_exposure(c),
                    route.total,
                    len(route.path),
                )
                if best_ret is None or key_r < best_ret[0]:
                    best_ret = (key_r, route.path)
            if best_ret is not None:
                return Move(best_ret[1])

        # 3. Free quick-draw blade if an imminent melee enemy acts before us while holding a bow.
        if imminent >= 1 and blade is not None:
            return blade

        # Don't chain multiple speculative dashes inside one 0.13.1 bundle, when escalated,
        # or immediately after our own turn ended with nothing changed on the board.
        esc = me.trackers.actions_this_turn if me.trackers is not None else 0
        if just_ended_unchanged or request.bundled or moves is None or esc > 0:
            return Pass()

        # Cap proactive dashes to 1 cheap purchase (<= 2 stam and <= 1/5 ready stamina), 0 OA risk.
        max_spend = min(2, me.stamina // 5)
        if max_spend <= 0:
            return Pass()
        routes = board.routes(moves, moves.max_squares, include_holds=True)
        cheap = [
            (c, r)
            for c, r in routes.items()
            if r.exposure == 0
            and r.total <= max_spend
            and (keep is None or c in keep)
            and board.engagers(c, moved=True) <= engaged
        ]
        if not cheap:
            return Pass()

        enemies = board.enemies()
        if not enemies:
            return Pass()
        tid = self._target(board)
        target_pos = obs.view(tid).pos if tid is not None else None

        # 4. Duck into TOTAL cover (se == 0) when exposed to an unacted shooter before our turn!
        acting_shooters = [
            e
            for e in enemies
            if is_shooter(e) and e.pos is not None and self._acts_before_me(obs, nxt, e.id)
        ]
        cur_shot = board.shot_exposure(me.pos)
        if (
            engaged == 0
            and acting_shooters
            and cur_shot > 0
            and me.stamina >= (me.max_stamina * 3) // 5
        ):
            cur_d = distance(me.pos, target_pos, self.rules.grid) if target_pos else 0
            best_cov: tuple[tuple[int, int, Fraction | int, int], tuple[Cell, ...]] | None = None
            for c, r in cheap:
                se = board.shot_exposure(c)
                if se != 0:
                    continue
                d_t = distance(c, target_pos, self.rules.grid) if target_pos else 0
                if target_pos is not None and d_t > cur_d + 1:
                    continue
                key_c = (se, d_t, r.total, len(r.path))
                if best_cov is None or key_c < best_cov[0]:
                    best_cov = (key_c, r.path)
            if best_cov is not None:
                return Move(best_cov[1])

        # 5. Melee offensive close-in / backline intercept (only when healthy on stamina, and
        #    only against enemies acting BEFORE our next turn!).
        weapon = primary_melee_weapon(me.gear)
        if (
            is_shooter(me)
            or (is_caster(me) and not is_frontline_caster(me))
            or weapon is None
            or weapon.ranged
            or engaged > 0
            or me.stamina < (me.max_stamina * 3) // 4
        ):
            return Pass()
        my_reach_now = reach_cells(obs.field, me.pos, weapon.reach, self.rules.grid)
        if any(e.pos is not None and e.pos in my_reach_now for e in enemies):
            return Pass()  # already threatening someone

        # 5a. Close into melee reach of an enemy shooter BEFORE their turn (forces disengage / OA!).
        if acting_shooters:
            best_pin: tuple[tuple[int, int, Fraction | int, int], tuple[Cell, ...]] | None = None
            for c, r in cheap:
                c_reach = reach_cells(obs.field, c, weapon.reach, self.rules.grid)
                if any(s.pos in c_reach for s in acting_shooters if s.pos is not None):
                    key_p = (
                        board.engagers(c, moved=True),
                        board.shot_exposure(c),
                        r.total,
                        len(r.path),
                    )
                    if best_pin is None or key_p < best_pin[0]:
                        best_pin = (key_p, r.path)
            if best_pin is not None:
                return Move(best_pin[1])

        # 5b. Intercept an enemy melee fighter rushing our allied shooter BEFORE their turn!
        allied_shooters = [
            o
            for o in obs.others
            if o.team == me.team and o.status == "active" and o.pos is not None and is_shooter(o)
        ]
        if allied_shooters:
            rushers = [
                e
                for e in enemies
                if e.pos is not None
                and not is_shooter(e)
                and self._acts_before_me(obs, nxt, e.id)
                and any(
                    distance(e.pos, a.pos, self.rules.grid) <= e.gear.movement + 2
                    for a in allied_shooters
                    if a.pos is not None
                )
            ]
            if rushers:
                best_int: (
                    tuple[tuple[int, int, Fraction | int, int], tuple[Cell, ...]] | None
                ) = None
                for c, r in cheap:
                    c_reach = reach_cells(obs.field, c, weapon.reach, self.rules.grid)
                    if any(ru.pos in c_reach for ru in rushers if ru.pos is not None):
                        key_i = (
                            board.engagers(c, moved=True),
                            board.shot_exposure(c),
                            r.total,
                            len(r.path),
                        )
                        if best_int is None or key_i < best_int[0]:
                            best_int = (key_i, r.path)
                if best_int is not None:
                    return Move(best_int[1])
        return Pass()

    def holds(self, request: HoldRequest) -> Holds:
        """Hold heuristic for tactical agents (Assumptions register):
        - If a 0.12.0+ Monk has Poised Guard active, hold up to 2 blocks on the nearest enemy.
        - Under `hold_mode == 'smart'` (Tier 1): dynamic threat-scaled stamina reserve; pins
          shooters in reach even at full HP/stamina, pressured/prone foes, enemies near allied
          backliners, and unarmed free-hand OAs, sizing to OA breakpoints.
        - Under `hold_mode == 'auto'` (v1): pins the most pressured enemy in reach keeping 6
          ready stamina after recovery."""
        if self.abilities is not None:
            poised = self.abilities.holds(request)
            if poised is not None:
                return poised
        if self.hold_mode == "none" or not request.targets:
            return Holds()
        if is_caster(request.observation.me) and not is_frontline_caster(request.observation.me):
            return Holds()
        if self.hold_mode == "smart":
            return self._smart_holds(request)
        obs = request.observation
        me = obs.me
        weapon = primary_melee_weapon(me.gear)
        if weapon is None or weapon.ranged:
            return Holds()
        spare = min(request.stamina, max(0, request.stamina + me.profile.recovery - 6))
        if spare <= 0:
            return Holds()
        enemy_targets = [t for t in request.targets if obs.view(t).team != me.team]
        if obs.field is not None and me.pos is not None:
            in_reach_cells = reach_cells(obs.field, me.pos, weapon.reach, self.rules.grid)
            candidates = [
                obs.view(t)
                for t in enemy_targets
                if obs.view(t).pos is not None and obs.view(t).pos in in_reach_cells
            ]
        else:
            candidates = [obs.view(t) for t in enemy_targets]
        pressured = [
            v
            for v in candidates
            if v.stamina <= v.max_stamina // 2 or v.hp < v.profile.hp_max
        ]
        if not pressured:
            return Holds()
        target = min(pressured, key=lambda v: (v.stamina, v.hp))
        cap = me.gear.oa_cap if me.gear.oa_cap is not None else 0
        if weapon.base > cap and weapon.base - cap <= spare:
            amount = weapon.base - cap
        elif 2 * weapon.base + 1 > cap and (2 * weapon.base + 1) - cap <= spare:
            amount = (2 * weapon.base + 1) - cap
        else:
            amount = min(spare, 2)
        return Holds({target.id: amount}) if amount > 0 else Holds()

    def _smart_holds(self, request: HoldRequest) -> Holds:
        """Tier 1 precision hold heuristic:
        Holds lock up Ready stamina that can't block incoming attacks, so only hold when the
        target actually wants to leave melee reach or shoot in melee (archers, retreating/
        outnumbered foes, or rushers screening past us toward our backline), OR when recovery
        would otherwise overflow Max Stamina. Never starve your own blocks against a 1v1 melee
        opponent who is happy to stand and trade blows."""
        obs = request.observation
        me = obs.me
        weapon = primary_melee_weapon(me.gear)
        if weapon is None or weapon.ranged:
            return Holds()
        enemy_targets = [t for t in request.targets if obs.view(t).team != me.team]
        if obs.field is not None and me.pos is not None:
            board = Board(obs, self.rules)
            melee_threats = board.engagers(me.pos)
            in_reach_cells = reach_cells(obs.field, me.pos, weapon.reach, self.rules.grid)
            in_reach = [
                obs.view(t)
                for t in enemy_targets
                if obs.view(t).pos is not None and obs.view(t).pos in in_reach_cells
            ]
        else:
            board = None
            melee_threats = sum(
                1 for o in obs.others if o.team != me.team and o.status == "active"
            )
            in_reach = [obs.view(t) for t in enemy_targets]
        if not in_reach:
            return Holds()

        allied_backline = [
            o
            for o in obs.others
            if o.team == me.team
            and o.status == "active"
            and o.pos is not None
            and is_shooter(o)
        ]

        # Recovery overflow: holding up to `overflow` costs 0 Ready stamina after recovery!
        overflow = max(0, request.stamina + me.profile.recovery - me.max_stamina)
        # Safe spare after reserving comfortable blocking stamina for incoming melee threats.
        safe_reserve = 7 if melee_threats >= 2 else (6 if melee_threats == 1 else 4)
        # Against an isolated shooter (0 melee threats), we can safely commit more aggressively!
        shooter_reserve = 4 if melee_threats == 0 else (6 if melee_threats == 1 else 7)

        best_pick: tuple[int, CombatantView, int] | None = None
        for v in in_reach:
            shooter = is_shooter(v)
            # Only enemies with real incentive to move/disengage pay off a Hold!
            outnumbered = board is not None and self._allies_on(board, v) >= 1
            likely_retreat = v.stamina < (v.max_stamina // 3) or outnumbered
            screening = (
                obs.field is not None
                and v.pos is not None
                and not shooter
                and any(
                    distance(v.pos, a.pos, self.rules.grid) <= v.gear.movement + 2
                    for a in allied_backline
                    if a.pos is not None
                )
            )
            if shooter:
                avail = min(
                    request.stamina,
                    max(overflow, request.stamina + me.profile.recovery - shooter_reserve),
                )
                priority = 80
            elif likely_retreat:
                avail = min(
                    request.stamina,
                    max(overflow, request.stamina + me.profile.recovery - safe_reserve),
                )
                priority = 45
            elif screening:
                avail = min(
                    request.stamina,
                    max(overflow, request.stamina + me.profile.recovery - (safe_reserve + 1)),
                )
                priority = 30
            else:
                # 1v1 healthy melee bruiser standing toe-to-toe: ONLY hold with free overflow!
                avail = min(request.stamina, overflow)
                priority = 10
            if avail <= 0:
                continue

            if weapon.name == "unarmed":
                amount = min(avail, 2 if shooter else 1)
            else:
                cap = me.gear.oa_cap if me.gear.oa_cap is not None else 0
                need1 = max(0, weapon.base - cap)
                need2 = max(0, 2 * weapon.base + 1 - cap)
                if shooter:
                    if need1 > 0 and need1 <= avail:
                        amount = max(need1, min(avail, 2))
                    elif need2 > 0 and need2 <= avail and avail >= 3:
                        amount = min(need2, 3)
                    else:
                        amount = min(avail, 2)
                elif need1 > 0 and need1 <= avail:
                    amount = need1
                else:
                    amount = min(avail, 2 if likely_retreat else 1)
            if amount <= 0:
                continue
            cand = (priority, v, amount)
            if best_pick is None or (cand[0], -cand[1].stamina, -cand[1].hp) > (
                best_pick[0],
                -best_pick[1].stamina,
                -best_pick[1].hp,
            ):
                best_pick = cand

        if best_pick is None:
            return Holds()
        return Holds({best_pick[1].id: best_pick[2]})

    def _blade(self, request: OffTurnMove) -> Draw | None:
        """A shooter holding its bow readies a free melee loadout (a quick-draw blade)."""
        weapon = request.observation.me.gear.weapon
        if weapon is None or not weapon.ranged:
            return None
        for d in request.draws:
            lo = request.observation.me.profile.loadout(d.loadout)
            if d.quote.total == 0 and lo.weapon is not None and not lo.weapon.ranged:
                return Draw(d.loadout)
        return None

    def avoid(self, request: AvoidOA) -> Avoid:
        return avoid_worth_it(request, self.rules, self.w)

    def take_oa(self, request: TakeOA) -> OATake:
        if self.abilities is None and (
            is_riposte(request.context) or is_merciless(request.context)
        ):
            return OATake()
        return sized_oa(request, self.commit)

    def aim(self, request: AimRequest) -> int:
        """The aim count with the best expected value, exactly: w x injury + the stamina the
        target spends + 10w x P(down), minus the shot's cost (a miss is all cost)."""
        from stamina_engine.grid.threat import ranged_weapon_for

        obs = request.observation
        me, target = obs.me, obs.view(request.target)
        picked = ranged_weapon_for(me.gear, request.hand)
        assert picked is not None
        weapon = picked[0]
        defense = target.gear.ranged_defense + (
            self.rules.movement.prone_ranged_defense() if target.prone else 0
        )
        if obs.field is not None and me.pos is not None and target.pos is not None:
            from stamina_engine.grid.threat import body, threatened_by

            reach = threatened_by(
                obs.field,
                self.rules.grid,
                body(target.id, target.team, target.pos, target.gear, True),
            )
            if me.pos in reach:
                defense = target.gear.melee_defense
        defense += self.rules.ranged.cover_bonus(request.cover)
        reply = self._reply_cost(obs) if obs.field is not None else None
        best = (Fraction(-(10**9)), 0)
        for k, quote in enumerate(request.quotes):
            value = Fraction(-quote.total)
            if reply is not None:
                value -= reply(me.stamina - quote.total)
            if k >= request.required:
                inj, drained, down = shot_value(
                    weapon,
                    k,
                    me.gear.attributes.FIN,
                    request.band,
                    defense,
                    target.gear.armor,
                    max(0, target.stamina),
                    target.hp,
                    self.rules,
                    self.w,
                    request.penalty,
                )
                value += self.w * inj + drained + 10 * self.w * down
            if value > best[0]:
                best = (value, k)
        return best[1]

    def _reply_cost(self, obs: Observation) -> "Callable[[int], Fraction] | None":
        """One ply, as the review's look-ahead: what the worst enemy reply next turn would
        cost me (w x injury + stamina + 10w x P(down)) if I keep `left` stamina now and
        recover before it. None if no enemy could engage me next turn."""
        board = Board(obs, self.rules)
        me = obs.me
        assert me.pos is not None
        foes = [
            e
            for e in board.enemies()
            if is_melee_threat(e)
            and e.gear.weapon is not None
            and not e.gear.weapon.ranged
            and board.free_reach(e).steps.keys() & board.attack_squares_of(e, me.pos)
        ]
        if not foes:
            return None
        md = max(
            (
                lo.melee_defense
                for lo in me.profile.loadouts
                if lo.weapon is None or not lo.weapon.ranged
            ),
            default=me.gear.melee_defense,
        )
        w = self.w

        def cost(left: int) -> Fraction:
            mine = min(me.max_stamina, max(0, left) + me.profile.recovery)
            worst = Fraction(0)
            for e in foes:
                weapon = e.gear.weapon
                assert weapon is not None
                k = min(
                    2,
                    Pricing(self.rules).max_steps(
                        weapon.base,
                        max(0, e.stamina),
                        light=weapon.light,
                        extra=e.gear.armor_action_extra,
                    ),
                )
                if k == 0:
                    continue
                est = exact_estimate(
                    weapon, k, Target(md, me.gear.armor, mine, me.hp), self.rules, w
                )
                worst = max(
                    worst,
                    w * Fraction(est.injury) + Fraction(est.cost) + 10 * w * Fraction(est.p_down),
                )
            return worst

        return cost

    def _intercept(self, request: DiveRequest) -> MoveAnswer:
        """Intercept (Fighter T2): dash adjacent to an attacked ally if damage is meaningful
        and the dash leaves comfortable stamina."""
        if self.abilities is None or request.damage < 4:
            return Pass()
        obs = request.observation
        me = obs.me
        if obs.field is None or not request.moves.destinations:
            return Pass()
        board = Board(obs, self.rules)
        route = board.route(
            request.moves, list(request.moves.destinations), request.moves.max_squares
        )
        if route is None or not route.path:
            return Pass()
        move_cost = request.moves.price_by_length[len(route.path)]
        if me.stamina - move_cost >= 3:
            return Move(route.path)
        return Pass()

    def forced_move(self, request: ForcedMoveRequest) -> ForcedMoveAnswer:
        """Shove, Duelist Footwork, Thunderwave/Shatterburst push, or Compel Step."""
        if not request.destinations:
            return Pass()
        if self.abilities is None and request.allow_pass:
            return Pass()
        obs = request.observation
        if obs.field is None or obs.me.pos is None:
            return Pass() if request.allow_pass else ForceMove(request.destinations[0])
        me_pos = obs.me.pos
        if request.ability == "duelist_footwork":
            board = Board(obs, self.rules)
            cur_eng = board.engagers(me_pos)
            better = [
                d
                for d in request.destinations
                if board.engagers(d, moved=True) < cur_eng
            ]
            if not better:
                return Pass()
            return ForceMove(min(better, key=lambda d: board.engagers(d, moved=True)))
        if request.ability == "compel_step":
            # Pull enemy toward our melee allies (or closest to our frontline).
            allies = [
                o.pos
                for o in obs.others
                if o.team == obs.me.team and o.status == "active" and o.pos is not None
            ]
            if allies:
                dest = min(
                    request.destinations,
                    key=lambda d: min(distance(d, a, self.rules.grid) for a in allies),
                )
                return ForceMove(dest)
            return ForceMove(
                max(request.destinations, key=lambda d: distance(d, me_pos, self.rules.grid))
            )
        # Push away from any objective zone the enemy might contest, else farthest from us.
        zone_cells = [c for o in obs.objectives for c in o.cells]
        if zone_cells:
            dest = max(
                request.destinations,
                key=lambda d: (
                    min(distance(d, z, self.rules.grid) for z in zone_cells),
                    distance(d, me_pos, self.rules.grid),
                ),
            )
        else:
            dest = max(request.destinations, key=lambda d: distance(d, me_pos, self.rules.grid))
        return ForceMove(dest)

    def ability(self, request: AbilityRequest) -> UseAbility | Pass:
        if request.window in ("arcane_shield", "spellbreak"):
            return choose_spell_reaction(request, self.rules, self.w)
        if self.abilities is None:
            return Pass()
        return self.abilities.at_window(request, self._pending)

    def sustain_keep(self, request: SustainKeepRequest) -> SustainKeep:
        return choose_sustain_keep(request)

    def dive(self, request: DiveRequest) -> MoveAnswer:
        """React to a shot if blocking its roll from the best reachable square saves more
        than the move costs (its purchases, plus 1 per enemy threatening each square it
        leaves). Under v0.9 the agent looks only at squares with better cover. Where the
        request says what the shot would be from each square (0.10.0: range measured after
        the reaction, Ranged Defense for moving), every square counts: diving for cover,
        closing in to block with Melee Defense, or backing away into a further band. It
        values only this shot's blocks, not where it ends up (Assumptions register)."""
        if request.intercept_target is not None:
            return self._intercept(request)
        if request.hit_and_run:
            if self.abilities is None or request.observation.field is None:
                return Pass()
            obs = request.observation
            me = obs.me
            if me.pos is None or not request.moves.destinations:
                return Pass()
            board = Board(obs, self.rules)
            cur_eng = board.engagers(me.pos)
            routes = board.routes(request.moves, request.moves.max_squares)
            safer = [
                (board.engagers(c, moved=True), len(r.path), r.path)
                for c, r in routes.items()
                if r.path and r.total == 0 and board.engagers(c, moved=True) < cur_eng
            ]
            if safer:
                return Move(min(safer)[2])
            return Pass()
        if request.melee_dive_bonus > 0 and self.abilities is None:
            return Pass()
        if self.abilities is not None:
            step = self.abilities.withdrawal_move(request)
            if step is not None:
                return step
        obs = request.observation
        if obs.field is None:
            return Pass()
        board = Board(obs, self.rules)
        me = obs.me
        gear = me.gear
        shooter = obs.view(request.shooter)
        r = self.rules.ranged
        armor = gear.armor if request.armor is None else request.armor
        given = request.defense is not None

        def defense_at(cell: Cell, level: int) -> int:
            assert shooter.pos is not None
            near = shooter.pos in board.attack_spots(cell)
            return (gear.melee_defense if near else gear.ranged_defense) + r.cover_bonus(level)

        def score(damage: int, defense: int, stamina: int, extra: int = 0) -> Fraction:
            return block_score(
                damage,
                request.crit_dice,
                defense,
                armor,
                stamina,
                me.hp,
                self.rules,
                self.w,
                request.limit,
                block_extra=extra,
            )

        assert me.pos is not None
        prone_extra_now = (
            (
                self.rules.movement.prone_stamina_extra()
                if (me.prone and self.rules.movement.allows_prone())
                else 0
            )
            + me.bind_action_extra
        )
        stay_defense = (
            request.defense if request.defense is not None else defense_at(me.pos, request.cover)
        )
        stay = score(request.damage, stay_defense, me.stamina, prone_extra_now)
        smart_dive = self._hold_aware or self.prone_mode == "smart"
        routes = board.routes(
            request.moves, request.moves.max_squares, include_holds=self._hold_aware
        )
        cur_thr = (
            sum(1 for eid in board.threatening(me.pos) if eid != request.shooter)
            if smart_dive
            else 0
        )
        cur_eng = board.engagers(me.pos) if smart_dive else 0
        shooter_me = is_shooter(me)
        best: tuple[Fraction, MoveAnswer] | None = None
        dest_iter = (
            request.cover_after.items()
            if request.cover_after
            else ((c, 0) for c in request.moves.destinations)
        )
        for c, level in dest_iter:
            route = routes.get(c)
            if route is None or (not given and level <= request.cover):
                continue
            spend = route.total
            if request.melee_dive_bonus > 0:
                # Leaving the attacker's reach doesn't provoke from the attacker unless held.
                attacker_v = obs.view(request.shooter)
                held = attacker_v.holds.get(me.id, 0) + attacker_v.reach_hold
                if held == 0 and request.shooter in board.threatening(me.pos):
                    spend = max(Fraction(0), spend - 1)
            if smart_dive and int(spend) > me.stamina:
                continue
            damage = request.damage_after.get(c, request.damage)
            defense = request.defense_after.get(c, defense_at(c, level))
            there = score(damage, defense, me.stamina - int(spend), prone_extra_now)
            melee_tax = Fraction(0)
            if smart_dive:
                new_thr = sum(1 for eid in board.threatening(c) if eid != request.shooter)
                new_eng = board.engagers(c, moved=True)
                if new_thr > cur_thr:
                    melee_tax += (
                        (Fraction(4) if shooter_me else Fraction(1))
                        * self.w
                        * (new_thr - cur_thr)
                    )
                if new_eng > cur_eng:
                    melee_tax += (
                        (Fraction(2) if shooter_me else Fraction(1, 2))
                        * self.w
                        * (new_eng - cur_eng)
                    )
            gain = stay - there - Fraction(spend) - melee_tax
            if gain > 0 and (best is None or gain > best[0]):
                best = (gain, Move(route.path))
        if (
            self.prone_mode == "smart"
            and request.can_dive_prone
            and request.dive_prone_cost is not None
            and request.dive_prone_cost <= me.stamina
            and not me.prone
        ):
            # Dropping prone in place grants +1 RD (not stacking with dive +1), but adds
            # Prone's +1 stamina/block penalty immediately on this shot plus a stance cost.
            prone_def = stay_defense + self.rules.movement.prone_ranged_defense()
            prone_blk_extra = self.rules.movement.prone_stamina_extra() + me.bind_action_extra
            there_p = score(
                request.damage,
                prone_def,
                me.stamina - request.dive_prone_cost,
                prone_blk_extra,
            )
            stance_tax = Fraction(2) if board.engagers(me.pos) > 0 else Fraction(1, 2)
            gain_p = stay - there_p - Fraction(request.dive_prone_cost) - stance_tax
            if gain_p > 0 and (best is None or gain_p > best[0]):
                best = (gain_p, DropProne())
        return best[1] if best is not None else Pass()

    def react_draw(self, request: ReactDrawRequest) -> Draw | Pass:
        """Step 4 (Reactions) off-turn draw (packet 0.12.1), or Quick Throw free post-throw draw."""
        obs = request.observation
        me = obs.me
        if request.reason == "quick_throw":
            if not request.draws:
                return Pass()

            def _qt_rank(loadout_name: str) -> tuple[int, int, int]:
                lo = me.profile.loadout(loadout_name)
                w = lo.weapon
                return (
                    lo.melee_defense,
                    1 if (w is not None and not w.ranged) else 0,
                    w.damage.mean_x2 if w is not None else 0,
                )

            best_draw = max(request.draws, key=lambda d: _qt_rank(d.loadout))
            return Draw(best_draw.loadout)
        attacker = obs.view(request.attacker)
        atk_weapon = attacker.gear.weapon
        pierce = atk_weapon.piercing if atk_weapon is not None else 0
        all_views = (me, *obs.others)
        eff_arm = me.gear.armor
        if eff_arm < 1 and any(
            v.status == "active"
            and any(
                s.spell_id == "mage_ward" and not s.suppressed and me.id in s.targets
                for s in v.sustained
            )
            for v in all_views
        ):
            eff_arm = 1
        armor = max(0, eff_arm - pierce)
        cover_bonus = 0
        in_melee_fn: Callable[[object], bool] | None = None
        if request.ranged:
            if obs.field is None or me.pos is None or attacker.pos is None:
                return Pass()
            from stamina_engine.grid.threat import body, threatened_by

            board = Board(obs, self.rules)
            cover_bonus = self.rules.ranged.cover_bonus(
                int(board.cover_at(attacker.pos, me.pos, (attacker.id, me.id)))
            )
            field, grid, pos, atk_pos = obs.field, self.rules.grid, me.pos, attacker.pos

            def _reaches(lo: object) -> bool:
                from stamina_engine.model.derive import LoadoutProfile

                assert isinstance(lo, LoadoutProfile)
                return atk_pos in threatened_by(field, grid, body(me.id, me.team, pos, lo, True))

            in_melee_fn = _reaches
            cur_def = (
                me.gear.melee_defense if _reaches(me.gear) else me.gear.ranged_defense
            ) + cover_bonus
        else:
            cur_def = me.gear.melee_defense
        stay = block_score(
            request.damage,
            request.crit_dice,
            cur_def,
            armor,
            me.stamina,
            me.hp,
            self.rules,
            self.w,
            ranged=request.ranged,
        )
        best: tuple[Fraction, str] | None = None
        for d in request.draws:
            lo = me.profile.loadout(d.loadout)
            if request.ranged:
                assert in_melee_fn is not None
                new_def = (
                    lo.melee_defense if in_melee_fn(lo) else lo.ranged_defense
                ) + cover_bonus
            else:
                new_def = lo.melee_defense
            if new_def <= cur_def:
                continue
            after = block_score(
                request.damage,
                request.crit_dice,
                new_def,
                armor,
                me.stamina - d.quote.total,
                me.hp,
                self.rules,
                self.w,
                ranged=request.ranged,
            )
            gain = stay - after - Fraction(d.quote.total) - Fraction(d.quote.advances, 2)
            if gain > 0 and (best is None or gain > best[0]):
                best = (gain, d.loadout)
        return Draw(best[1]) if best is not None else Pass()
