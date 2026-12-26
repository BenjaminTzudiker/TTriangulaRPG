"""When the engine's agents use abilities: the spec field abilities = "use" turns these on
("none", the default, passes every ability window, so results without abilities stay
comparable). Small, documented heuristics; agent conventions, not rules.

- Fighter core: before blocks, when recovering now lowers what blocking the roll costs
  (stamina + w x injury, overage included) by at least w (one HP's worth); on its own turn,
  before attacking, when it can't afford two attack steps. Never in an off-turn window:
  before blocks it sees the roll, so recovering earlier is dominated.
- Barbarian core: after attacking, refund the biggest step while the strain stays within
  the maximum (greedy: a single fight starts at 0 strain and nothing else spends it).
- Monk core: flat perfect blocks when that saves at least 2 (stamina + w x injury), within
  the strain maximum.
- Rogue core: between turns, jump in ahead of an active enemy, within the strain maximum. It
  never waits.
- Heavy Swing: against a target with armor 2 or more, if the planned steps still fit.
- Tactical Withdrawal: when blocking the roll would cost more than its 2 stamina plus the
  OAs it risks, and a square one off-turn purchase away is out of the attacker's reach.
  The move then goes to the cheapest such square.
- Riposte isn't a window: it's offered as an opportunity attack (TakeOA). With abilities
  on, the agent's oa policy answers it; with them off, it declines.
"""

from dataclasses import dataclass
from fractions import Fraction
from functools import cached_property

from stamina_engine.agents.decisions import (
    AbilityOption,
    AbilityRequest,
    Attack,
    DiveRequest,
    HoldRequest,
    Holds,
    Move,
    Observation,
    OffTurnMove,
    Pass,
    Shoot,
    UseAbility,
)
from stamina_engine.agents.grid_view import Board
from stamina_engine.core.errors import ConfigError, Unaffordable
from stamina_engine.grid.battlefield import Cell
from stamina_engine.grid.geometry import distance, reach_cells
from stamina_engine.grid.pathing import Passage, reachable
from stamina_engine.grid.threat import melee_weapons, primary_melee_weapon
from stamina_engine.rules.block_solver import best_block
from stamina_engine.rules.pricing import Pricing
from stamina_engine.rules.ruleset import RuleSet

cites = (
    "Packet: Core Abilities",
    "Packet: Earlier and Shelved Abilities",
    "Packet: Not in This Version",
)

MODES = frozenset({"none", "use"})


def _strain_now(obs: Observation) -> int:
    return obs.me.trackers.strain if obs.me.trackers is not None else 0


def fits(obs: Observation, option: AbilityOption) -> bool:
    """Using it keeps the strain within the maximum (no overage)."""
    return _strain_now(obs) + option.strain <= obs.me.profile.strain_max


@dataclass(frozen=True)
class AbilityPolicy:
    rules: RuleSet
    w: Fraction

    @cached_property
    def pricing(self) -> Pricing:
        return Pricing(self.rules)

    # --- windows ---------------------------------------------------------------------

    def at_window(self, request: AbilityRequest, pending: int = 0) -> UseAbility | Pass:
        """pending: the attack steps the agent plans (for Heavy Swing's check)."""
        if request.window == "before_blocks":
            poised = self._poised_guard(request)
            if poised is not None:
                return poised
        if request.window == "shield_wall":
            sw = self._shield_wall(request)
            if sw is not None:
                return sw
        for option in request.options:
            if self._wants(request, option, pending):
                return UseAbility(option.name)
        return Pass()

    def _wants(self, request: AbilityRequest, option: AbilityOption, pending: int) -> bool:
        window, name = request.window, option.name
        if window == "before_blocks" and name == "fighter_core":
            return self._fighter_blocks(request, option)
        if window == "before_blocks" and name == "second_wind":
            return self._second_wind_blocks(request)
        if window == "on_melee_wound" and name == "press_the_wound":
            return True
        if window == "before_blocks" and name == "monk_core":
            return fits(request.observation, option) and self._monk(request, option)
        if window == "between_turns" and name == "rogue_core":
            return fits(request.observation, option) and self._rogue(request)
        if window == "declare_attack" and name == "heavy_swing":
            return self._heavy_swing(request, option, pending)
        if window == "declare_attack" and name == "cornered":
            return True  # free final step against a holder is almost always strong
        if window == "stay_up" and name in ("last_stand", "unbroken"):
            return True  # stay on your feet at <= 0 HP when eligible
        if name == "fall_incapacitated":
            return False
        if window == "ally_attacked" and name == "interpose":
            # Use Interpose when the ally faces meaningful damage and Fighter keeps >= 2 stam.
            me = request.observation.me
            return int(request.facts.get("damage", 0)) >= 3 and (
                me.stamina - option.quote.total >= 2
            )
        if window == "bind_the_blade" and name == "bind_the_blade":
            return self._bind_the_blade(request)
        if window == "resist_forced_move" and name == "stand_your_ground":
            me = request.observation.me
            return me.stamina - option.quote.total >= 3
        if window == "drive_through" and name == "drive_through":
            return True
        if window == "reactions" and name == "tactical_withdrawal":
            return self._withdraw(request, option)
        return False

    def _score(
        self, request: AbilityRequest, stamina: int, flat: bool = False, free_perfect: int = 0
    ) -> Fraction:
        """Blocking the roll in the request: stamina + w x injury, plus a big penalty for
        going down (as the block solver ranks it)."""
        me, facts = request.observation.me, request.facts
        block_extra = (
            (self.rules.movement.prone_stamina_extra() if me.prone else 0)
            + me.bind_action_extra
        )
        limit_val = facts.get("limit")
        choice = best_block(
            int(facts.get("damage", 0)),
            int(facts.get("crit_dice", 0)),
            int(facts.get("defense", me.gear.melee_defense)),
            int(facts.get("armor", me.gear.armor)),
            max(stamina, 0),
            me.hp,
            self.rules,
            self.w,
            0,
            bool(facts.get("ranged", 0)),
            flat,
            int(limit_val) if limit_val is not None else None,
            free_perfect,
            block_extra,
        )
        return choice.score + (100 * self.w if choice.incapacitated else 0)

    def _fighter_blocks(self, request: AbilityRequest, option: AbilityOption) -> bool:
        me = request.observation.me
        gain = min(me.profile.recovery, me.max_stamina - me.stamina)
        now = self._score(request, me.stamina)
        after = self._score(request, me.stamina - option.quote.total + gain)
        return now - after >= self.w

    def _second_wind_blocks(self, request: AbilityRequest) -> bool:
        """0.12.0 Fighter (Second Wind): recover before blocks when it saves at least w (one
        HP's worth) or prevents going down."""
        me = request.observation.me
        set_aside = sum(me.holds.values()) + me.reach_hold + me.parked
        gain = max(0, min(me.profile.recovery, me.max_stamina - me.stamina - set_aside))
        if gain <= 0:
            return False
        now = self._score(request, me.stamina)
        after = self._score(request, me.stamina + gain)
        return now - after >= self.w

    def _poised_guard(self, request: AbilityRequest) -> UseAbility | None:
        """0.12.0+ Monk (Poised Guard) & 0.13.4 Trained Guard: compare spending 0..2 (or 0..3)
        Poised Guard blocks on the attacker, valuing each spent held point at 1 stamina."""
        offered = {o.name for o in request.options}
        choices = [
            (n, f"poised_guard_{n}") for n in (1, 2, 3) if f"poised_guard_{n}" in offered
        ]
        if not choices:
            return None
        me = request.observation.me
        unit = self.rules.resources.poised_guard_block_cost(
            me.gear.armor, me.gear.shield is not None
        )
        if unit is None:
            return None
        if me.prone:
            unit += self.rules.movement.prone_stamina_extra()
        unit += me.bind_action_extra
        best_score = self._score(request, me.stamina)
        best_name: str | None = None
        for n, name in choices:
            score = Fraction(n * unit) + self._score(request, me.stamina, free_perfect=n)
            if score < best_score:
                best_score = score
                best_name = name
        return UseAbility(best_name) if best_name is not None else None

    def _shield_wall(self, request: AbilityRequest) -> UseAbility | None:
        """0.13.5 Fighter (Shield Wall): spend 1 or 3 held stamina on an adjacent ally when
        incoming damage warrants 1 or 2 perfect blocks at our Defense."""
        offered = {o.name for o in request.options}
        dmg = int(request.facts.get("damage", 0))
        sw_def = int(request.facts.get("sw_defense", 1))
        if "shield_wall_2" in offered and dmg >= sw_def + 2:
            return UseAbility("shield_wall_2")
        if "shield_wall_1" in offered and dmg >= 2:
            return UseAbility("shield_wall_1")
        return None

    def _bind_the_blade(self, request: AbilityRequest) -> bool:
        """0.13.5 Fighter (Bind the Blade): spend 1 held stamina for +1 MD when it saves >1."""
        me, facts = request.observation.me, request.facts
        cur_def = int(facts.get("defense", me.gear.melee_defense))
        now = self._score(request, me.stamina)
        boosted_req = AbilityRequest(
            request.who,
            request.observation,
            request.context,
            request.window,
            request.options,
            {**dict(facts), "defense": cur_def + 1},
        )
        after = self._score(boosted_req, me.stamina)
        return now - after > 1

    def opportunist(
        self, request: OffTurnMove
    ) -> tuple[Attack | Shoot, int] | None:
        """0.12.0 Rogue (Opportunist): in a dash phase, take a melee attack or ranged shot
        within the 1 + Cunning budget when a target is available."""
        budget = request.opportunist_budget
        if budget is None:
            return None
        obs = request.observation
        me = obs.me
        if request.targets:
            weapon = primary_melee_weapon(me.gear)
            if weapon is None or weapon.ranged or me.trackers is None:
                return None
            cap = min(me.stamina, budget)
            prone_extra = (
                (self.rules.movement.prone_stamina_extra() if me.prone else 0)
                + me.bind_action_extra
            )
            steps = self.pricing.max_steps(
                weapon.base,
                cap,
                me.trackers,
                light=weapon.light,
                extra=me.gear.armor_action_extra + prone_extra,
            )
            if steps <= 0:
                return None
            tid = min(request.targets, key=lambda t: (obs.view(t).stamina, obs.view(t).hp))
            return Attack(tid), steps
        if request.opportunist_slip is not None and request.opportunist_slip_targets and obs.field:
            weapon = primary_melee_weapon(me.gear)
            if weapon is not None and not weapon.ranged and me.trackers is not None:
                cap = min(me.stamina, budget)
                prone_extra = (
                (self.rules.movement.prone_stamina_extra() if me.prone else 0)
                + me.bind_action_extra
            )
                steps = self.pricing.max_steps(
                    weapon.base,
                    cap,
                    me.trackers,
                    light=weapon.light,
                    extra=me.gear.armor_action_extra + prone_extra,
                )
                if steps > 0:
                    board = Board(obs, self.rules)
                    slip = request.opportunist_slip
                    routes = board.routes(slip, slip.max_squares)
                    best_slip: (
                        tuple[tuple[int, int, int], Cell, str, tuple[Cell, ...]] | None
                    ) = None
                    for cell, tids in request.opportunist_slip_targets.items():
                        route = routes.get(cell)
                        if route is None or not route.path:
                            continue
                        tid = min(tids, key=lambda t: (obs.view(t).stamina, obs.view(t).hp))
                        tv = obs.view(tid)
                        key = (int(route.total), tv.stamina, tv.hp)
                        if best_slip is None or key < best_slip[0]:
                            best_slip = (key, cell, tid, route.path)
                    if best_slip is not None and best_slip[0][0] == 0:
                        return Attack(best_slip[2], slip_path=best_slip[3]), steps
        if request.shots:
            tid = min(request.shots, key=lambda t: (obs.view(t).stamina, obs.view(t).hp))
            return Shoot(tid), 0
        return None

    def holds(self, request: HoldRequest) -> Holds | None:
        """0.12.0+ Monk (Poised Guard): hold up to 2 (or 3 with Trained Guard) Poised Guard
        blocks' worth of stamina on the nearest active enemy when the loadout permits it, leaving
        at least 4 ready stamina after recovery."""
        obs = request.observation
        me = obs.me
        unit = self.rules.resources.poised_guard_block_cost(
            me.gear.armor, me.gear.shield is not None
        )
        if (
            self.rules.resources.core_abilities_mode() != "in_fight"
            or "monk_core" not in me.profile.abilities
            or unit is None
        ):
            return None
        enemy_targets = [t for t in request.targets if obs.view(t).team != me.team]
        if not enemy_targets:
            return None
        # Keep at least 4 ready stamina after recovery so blocking remains comfortable.
        pg_cap = 3 if "trained_guard" in me.profile.abilities else 2
        want = min(
            pg_cap * unit, request.stamina, max(0, request.stamina + me.profile.recovery - 4)
        )
        spare = (want // unit) * unit
        if spare <= 0:
            return None
        if obs.field is not None and me.pos is not None:
            here = me.pos
            tid = min(
                enemy_targets,
                key=lambda t: (
                    distance(here, obs.view(t).pos or here, self.rules.grid),
                    obs.view(t).stamina,
                ),
            )
        else:
            tid = min(enemy_targets, key=lambda t: (obs.view(t).stamina, obs.view(t).hp))
        return Holds({tid: spare})

    def _monk(self, request: AbilityRequest, option: AbilityOption) -> bool:
        me = request.observation.me
        now = self._score(request, me.stamina)
        flat = self._score(request, me.stamina - option.quote.total, flat=True)
        return now - flat >= 2

    def _rogue(self, request: AbilityRequest) -> bool:
        nxt = str(request.facts.get("next", ""))
        if not nxt:
            return False
        v = request.observation.view(nxt)
        return v.team != request.observation.me.team and v.status == "active"

    def _heavy_swing(self, request: AbilityRequest, option: AbilityOption, pending: int) -> bool:
        obs = request.observation
        target = obs.view(str(request.facts.get("target", "")))
        weapon = primary_melee_weapon(obs.me.gear)
        if target.gear.armor < 2 or weapon is None or obs.me.trackers is None:
            return False
        steps = max(pending, 1)
        try:
            self.pricing.melee_attack(
                weapon.base,
                steps,
                obs.me.trackers,
                obs.me.stamina - option.quote.total,
                light=weapon.light,
                extra=1 + obs.me.gear.armor_action_extra,
            )
        except Unaffordable:
            return False
        return True

    def _withdraw(self, request: AbilityRequest, option: AbilityOption) -> bool:
        obs = request.observation
        me = obs.me
        if obs.field is None or me.pos is None:
            return False
        board = Board(obs, self.rules)
        safe = self._out_of_reach(board, str(request.facts.get("attacker", "")))
        passage = Passage.for_mover(self.rules.grid, me.id, me.team, board.bodies)
        reach = reachable(obs.field, self.rules.grid, me.pos, passage, me.gear.squares_per_purchase)
        if not any(c in safe for c in reach.destinations()):
            return False
        risk = sum(
            (board.oa_value(obs.view(e), me.pos, self.w) for e in board.threatening(me.pos)),
            Fraction(0),
        )
        stay = self._score(request, me.stamina)
        return stay > option.quote.total + risk

    def _out_of_reach(self, board: Board, attacker: str) -> frozenset[Cell]:
        """Squares within one purchase of the observer that the attacker's ready melee
        weapons don't reach."""
        obs = board.obs
        a = obs.view(attacker)
        if a.pos is None or obs.me.pos is None:
            return frozenset()
        threatened: set[Cell] = set()
        for w in melee_weapons(a.gear):
            threatened |= reach_cells(board.field, a.pos, w.reach, self.rules.grid)
        limit = obs.me.gear.squares_per_purchase
        x, y = obs.me.pos
        return frozenset(
            (x + dx, y + dy)
            for dx in range(-limit, limit + 1)
            for dy in range(-limit, limit + 1)
            if (x + dx, y + dy) not in threatened
        )

    # --- its own turn ----------------------------------------------------------------

    def on_turn(self, obs: Observation, options: tuple[AbilityOption, ...]) -> UseAbility | None:
        me = obs.me
        weapon = primary_melee_weapon(me.gear)
        acted = me.trackers.actions_this_turn if me.trackers is not None else 0
        for option in options:
            if not fits(obs, option):
                continue
            if option.name == "barbarian_core" and acted > 0:
                return UseAbility(option.name)
            if (
                option.name == "fighter_core"
                and acted == 0
                and weapon is not None
                and not weapon.ranged
                and me.trackers is not None
            ):
                two = self.pricing.max_steps(
                    weapon.base,
                    me.stamina,
                    me.trackers,
                    weapon.light,
                    extra=me.gear.armor_action_extra,
                )
                if two < 2:
                    return UseAbility(option.name)
            if (
                option.name == "second_wind"
                and weapon is not None
                and not weapon.ranged
                and me.trackers is not None
            ):
                set_aside = sum(me.holds.values()) + me.reach_hold + me.parked
                gain = max(0, min(me.profile.recovery, me.max_stamina - me.stamina - set_aside))
                if gain >= 2 and me.stamina <= me.profile.recovery:
                    return UseAbility(option.name)
        return None

    # --- Tactical Withdrawal's move --------------------------------------------------

    def withdrawal_move(self, request: DiveRequest) -> Move | Pass | None:
        """The move after paying for Tactical Withdrawal (a DiveRequest from a melee
        attacker): the cheapest square out of its reach. None if the request is a real dive
        (a shot or throw), for the agent's own dive logic."""
        obs = request.observation
        weapon = obs.view(request.shooter).gear.weapon
        if (
            obs.field is None
            or (weapon is not None and weapon.ranged)
            or any(f == "shot" or f.startswith("shot ") for f in request.context)
        ):
            return None
        board = Board(obs, self.rules)
        safe = self._out_of_reach(board, request.shooter)
        routes = board.routes(request.moves, request.moves.max_squares)
        best: tuple[tuple[Fraction | int, int, Cell], tuple[Cell, ...]] | None = None
        for cell, route in routes.items():
            if cell in safe and cell in request.moves.destinations:
                key = (route.total, len(route.path), cell)
                if best is None or key < best[0]:
                    best = (key, route.path)
        return Move(best[1]) if best is not None else Pass()


def is_riposte(context: tuple[str, ...]) -> bool:
    """An OA request offered by Riposte (the procedure frames it "riposte <id>")."""
    return any(frame.startswith("riposte ") for frame in context)


def is_merciless(context: tuple[str, ...]) -> bool:
    """An OA request offered by Merciless (the procedure frames it "merciless <id>")."""
    return any(frame.startswith("merciless ") for frame in context)


def make_policy(mode: str, rules: RuleSet, w: Fraction) -> AbilityPolicy | None:
    if mode not in MODES:
        raise ConfigError(f"abilities must be one of {sorted(MODES)}, not {mode!r}")
    return AbilityPolicy(rules, w) if mode == "use" else None
