"""Structured JSON wire protocol for interactive clients (web UI, bots, external tools).

Complements `wire.py` (which serializes requests) with:
- static `Battlefield` geometry serialization;
- rich per-combatant card views (preserving `Observation` visibility rules);
- 0ms client-side hover hints (threat maps, cheapest paths, non-dominated block frontier,
  per-enemy OA avoidance prices, and melee/ranged target quote previews);
- bijective structured JSON answer encoding and decoding for all 11 decision kinds.
"""

from collections.abc import Mapping
from typing import Any

from stamina_engine.agents.decisions import (
    AbilityRequest,
    AimRequest,
    Attack,
    Avoid,
    AvoidOA,
    BlocksRequest,
    CombatantView,
    Commitment,
    DiveRequest,
    Draw,
    EndTurn,
    Flee,
    HelpDying,
    HoldRequest,
    Holds,
    Move,
    MoveOptions,
    OATake,
    Observation,
    OffTurnMove,
    Pass,
    ReactDrawRequest,
    Shoot,
    Surrender,
    TakeOA,
    TurnCommand,
    UseAbility,
)
from stamina_engine.agents.grid_view import Board, bodies_from
from stamina_engine.agents.wire import KINDS
from stamina_engine.agents.wire import request as wire_request
from stamina_engine.agents.wire import view as wire_view
from stamina_engine.analysis.dist import Joint, p_any_crit
from stamina_engine.analysis.dist import attack as dist_attack
from stamina_engine.analysis.dist import mean as dist_mean
from stamina_engine.analysis.ranged import shot as ranged_shot_dist
from stamina_engine.analysis.ranged import totals as ranged_totals
from stamina_engine.core.errors import RulesError, Unaffordable
from stamina_engine.grid.battlefield import Battlefield, Cell
from stamina_engine.grid.geometry import distance
from stamina_engine.grid.threat import threatened_by
from stamina_engine.rules.exchange import Blocks, resolve
from stamina_engine.rules.pricing import Pricing
from stamina_engine.rules.ruleset import RuleSet

cites = ("Packet: Starting Combat and Turn Structure", "Review F11")


def request_kind(req: object) -> str:
    name = type(req).__name__
    return KINDS.get(name, name)


def battlefield_wire(field: Battlefield | None) -> dict[str, Any] | None:
    """Static map geometry sent once per battle or room join."""
    if field is None:
        return None
    terrain = [
        [field.terrain((x, y)).name for x in range(field.width)] for y in range(field.height)
    ]
    return {
        "name": field.name,
        "width": field.width,
        "height": field.height,
        "rows": list(field.rows),
        "terrain": terrain,
        "exits": [[x, y] for x, y in field.exits()],
    }


def combatant_card(
    v: CombatantView,
    *,
    shock: int | None = None,
) -> dict[str, Any]:
    """Rich combatant view for interactive UIs, extending `wire.view` without breaking
    `Observation` visibility rules."""
    out = wire_view(v)
    g = v.gear
    weapon = g.weapon
    out.update(
        {
            "build": v.profile.build,
            "level": v.profile.level,
            "recovery": v.profile.recovery,
            "stamina_max_full": v.profile.stamina_max,
            "loadout": g.name,
            "loadouts": [lo.name for lo in v.profile.loadouts],
            "armor_name": g.armor_name,
            "shield": g.shield,
            "weapon_ranged": bool(weapon.ranged) if weapon is not None else False,
            "weapon_reach": weapon.reach if weapon is not None else 0,
            "weapon_base": weapon.base if weapon is not None else 0,
            "weapon_damage": str(weapon.damage) if weapon is not None else None,
            "weapon_ranges": list(weapon.ranges) if weapon is not None else [],
            "weapon_band_width": weapon.band_width if weapon is not None else 0,
            "off_hand": g.off_hand_weapon.name if g.off_hand_weapon is not None else None,
            "abilities": list(v.profile.abilities),
            "attributes": {
                "STR": g.attributes.STR,
                "AGI": g.attributes.AGI,
                "FIN": g.attributes.FIN,
                "INT": g.attributes.INT,
                "WIL": g.attributes.WIL,
                "CUN": g.attributes.CUN,
            },
        }
    )
    if shock is not None:
        out["shock"] = shock
    return out


def block_frontier(req: BlocksRequest, rules: RuleSet) -> list[dict[str, Any]]:
    """Every affordable (perfect, grazing) pair no other pair beats on cost and injury."""
    pricing = Pricing(rules)
    points: list[tuple[Blocks, int, int]] = []
    p = req.free_perfect
    while True:
        try:
            pricing.blocks(
                p,
                0,
                req.stamina,
                req.prior_perfect,
                req.ranged,
                req.flat_perfect,
                req.free_perfect,
            )
        except Unaffordable:
            break
        g = 0
        while True:
            try:
                cost = pricing.blocks(
                    p,
                    g,
                    req.stamina,
                    req.prior_perfect,
                    req.ranged,
                    req.flat_perfect,
                    req.free_perfect,
                ).total
            except Unaffordable:
                break
            out = resolve(
                req.damage,
                req.crit_dice,
                req.defense,
                req.armor,
                Blocks(p, g),
                rules,
                req.limit,
            )
            points.append((Blocks(p, g), cost, out.injury))
            if out.injury == 0:
                break
            g += 1
        p += 1
    hp = req.observation.me.hp
    frontier = [
        (b, c, i)
        for b, c, i in points
        if not any(c2 <= c and i2 <= i and (c2, i2) != (c, i) for _, c2, i2 in points)
    ]
    return [
        {
            "perfect": b.perfect,
            "grazing": b.grazing,
            "cost": cost,
            "injury": injury,
            "stamina_after": req.stamina - cost,
            "hp_after": hp - injury,
            "down": injury >= hp,
        }
        for b, cost, injury in frontier
    ]


def _threats_hint(obs: Observation, rules: RuleSet) -> tuple[dict[str, list[str]], dict[str, Any]]:
    """(enemy threat_map keyed 'x,y', all_threats keyed combatant_id)."""
    if obs.field is None:
        return {}, {}
    enemy_threats: dict[str, list[str]] = {}
    all_threats: dict[str, list[list[int]]] = {}
    for b in bodies_from(obs):
        cells = sorted(threatened_by(obs.field, rules.grid, b))
        all_threats[b.id] = [[x, y] for x, y in cells]
        if b.team != obs.me.team:
            for x, y in cells:
                enemy_threats.setdefault(f"{x},{y}", []).append(b.id)
    return enemy_threats, all_threats


def _paths_hint(obs: Observation, moves: MoveOptions | None, rules: RuleSet) -> dict[str, Any]:
    if obs.field is None or moves is None or not moves.destinations:
        return {}
    board = Board(obs, rules)
    routes = board.routes(moves, moves.max_squares)
    out: dict[str, list[list[int]]] = {}
    for cell in moves.destinations:
        route = routes.get(cell)
        if route is not None:
            out[f"{cell[0]},{cell[1]}"] = [[x, y] for x, y in route.path]
    return out


def _damage_summary(joint: Joint) -> dict[str, Any]:
    totals = [t for (t, _) in joint]
    return {
        "min": min(totals) if totals else 0,
        "max": max(totals) if totals else 0,
        "avg": round(float(dist_mean(joint)), 1),
        "crit_pct": round(float(p_any_crit(joint)) * 100),
    }


def _attack_quotes_hint(
    obs: Observation,
    targets: tuple[str, ...],
    rules: RuleSet,
    *,
    max_spend: int | None = None,
) -> dict[str, list[dict[str, Any]]]:
    weapon = obs.me.gear.weapon
    trackers = obs.me.trackers
    if not targets or weapon is None or weapon.ranged or trackers is None:
        return {}
    pricing = Pricing(rules)
    limit = obs.me.stamina if max_spend is None else min(obs.me.stamina, max_spend)
    quotes: list[dict[str, Any]] = []
    while True:
        steps = len(quotes) + 1
        q = pricing.melee_attack(
            weapon.base,
            steps,
            trackers,
            light=weapon.light,
            extra=obs.me.gear.armor_action_extra,
        )
        if q.total > limit:
            break
        dmg = _damage_summary(dist_attack(weapon, steps, rules.crit))
        quotes.append(
            {
                "steps": steps,
                "parts": list(q.parts),
                "total": q.total,
                "damage": dmg,
            }
        )
    return {t: list(quotes) for t in targets}


def _shot_previews_hint(
    obs: Observation,
    shots: tuple[str, ...],
    rules: RuleSet,
    *,
    max_spend: int | None = None,
) -> dict[str, dict[str, Any]]:
    weapon = obs.me.gear.weapon
    trackers = obs.me.trackers
    if (
        not shots
        or weapon is None
        or not weapon.ranged
        or trackers is None
        or obs.field is None
        or obs.me.pos is None
    ):
        return {}
    pricing = Pricing(rules)
    board = Board(obs, rules)
    limit = obs.me.stamina if max_spend is None else min(obs.me.stamina, max_spend)
    finesse = obs.me.gear.attributes.FIN
    aim_base_quotes: list[tuple[int, list[int], int]] = []
    while True:
        aims = len(aim_base_quotes)
        q = pricing.ranged_attack(
            weapon.base,
            aims,
            trackers,
            extra=obs.me.gear.armor_action_extra,
        )
        if q.total > limit:
            break
        aim_base_quotes.append((aims, list(q.parts), q.total))
    out: dict[str, dict[str, Any]] = {}
    for tid in shots:
        tv = obs.view(tid)
        if tv.pos is None:
            continue
        dist = distance(obs.me.pos, tv.pos, rules.grid)
        band = rules.ranged.band(dist, weapon.ranges, weapon.band_width)
        cov = int(board.cover_at(obs.me.pos, tv.pos, (obs.me.id, tid)))
        penalty = rules.ranged.range_penalty(dist, weapon.band_width)
        required = rules.ranged.required_aims(band)
        quotes = []
        for aims, parts, total in aim_base_quotes:
            dmg = (
                _damage_summary(
                    ranged_totals(ranged_shot_dist(weapon, aims, finesse, band, rules, penalty))
                )
                if aims >= required
                else None
            )
            quotes.append({"aims": aims, "parts": parts, "total": total, "damage": dmg})
        out[tid] = {
            "distance": dist,
            "band": band,
            "cover": cov,
            "required": required,
            "penalty": penalty,
            "quotes": quotes,
        }
    return out


def _avoid_costs_hint(req: AvoidOA, rules: RuleSet) -> dict[str, Any]:
    pricing = Pricing(rules)
    extras = req.extras or (0,) * len(req.enemies)
    per_enemy: dict[str, dict[str, int]] = {}
    for enemy, cap, extra in zip(req.enemies, req.caps, extras, strict=True):
        base = pricing.avoid_opportunity(
            1, caps=[cap], trackers=req.trackers, on_turn=req.on_turn
        ).total
        total = pricing.avoid_opportunity(
            1,
            caps=[cap],
            trackers=req.trackers,
            on_turn=req.on_turn,
            extras=[extra] if req.extras else None,
        ).total
        per_enemy[enemy] = {"base": base, "held": extra, "total": total}
    all_total = pricing.avoid_opportunity(
        len(req.enemies),
        caps=req.caps,
        trackers=req.trackers,
        on_turn=req.on_turn,
        extras=req.extras if req.extras else None,
    ).total
    return {
        "per_enemy": per_enemy,
        "all_total": all_total,
        "allows_debt": rules.opportunity.allows_debt(),
    }


def decision_hints(req: object, rules: RuleSet) -> dict[str, Any]:
    """Precomputed 0ms client-side hover and UI hints derived strictly from `req` and `rules`."""
    obs = getattr(req, "observation", None)
    if not isinstance(obs, Observation):
        return {}
    hints: dict[str, Any] = {}
    if obs.field is not None:
        threat_map, all_threats = _threats_hint(obs, rules)
        hints["threat_map"] = threat_map
        hints["all_threats"] = all_threats
    if isinstance(req, TurnCommand):
        if req.moves is not None:
            hints["cheapest_paths"] = _paths_hint(obs, req.moves, rules)
        if req.targets:
            hints["attack_quotes"] = _attack_quotes_hint(obs, req.targets, rules)
        if req.shots:
            hints["shot_previews"] = _shot_previews_hint(obs, req.shots, rules)
        if req.help_targets and obs.me.trackers is not None:
            hints["help_cost"] = Pricing(rules).help_dying(
                obs.me.trackers, extra=obs.me.gear.armor_action_extra
            ).total
    elif isinstance(req, OffTurnMove):
        if req.moves is not None:
            hints["cheapest_paths"] = _paths_hint(obs, req.moves, rules)
        if req.targets:
            hints["attack_quotes"] = _attack_quotes_hint(
                obs, req.targets, rules, max_spend=req.opportunist_budget
            )
        if req.shots:
            hints["shot_previews"] = _shot_previews_hint(
                obs, req.shots, rules, max_spend=req.opportunist_budget
            )
    elif isinstance(req, DiveRequest):
        hints["cheapest_paths"] = _paths_hint(obs, req.moves, rules)
    elif isinstance(req, Commitment):
        weapon = obs.me.gear.weapon
        if weapon is not None and not weapon.ranged:
            hints["weapon_formula"] = str(weapon.damage)
            hints["step_damage"] = [
                _damage_summary(dist_attack(weapon, k, rules.crit))
                for k in range(1, len(req.quotes) + 1)
            ]
    elif isinstance(req, AimRequest):
        weapon = obs.me.gear.weapon
        if weapon is not None and weapon.ranged:
            hints["weapon_formula"] = str(weapon.damage)
            fin = obs.me.gear.attributes.FIN
            hints["aim_damage"] = [
                (
                    _damage_summary(
                        ranged_totals(
                            ranged_shot_dist(weapon, k, fin, req.band, rules, req.penalty)
                        )
                    )
                    if k >= req.required
                    else None
                )
                for k in range(len(req.quotes))
            ]
    elif isinstance(req, TakeOA):
        oa_dmg: dict[str, list[dict[str, Any]]] = {}
        gear = obs.me.gear
        weapons_by_slot = {"main": gear.weapon, "off_hand": gear.off_hand_weapon}
        for opt in req.options:
            w = weapons_by_slot.get(opt.weapon)
            if w is not None:
                oa_dmg[opt.weapon] = [
                    _damage_summary(dist_attack(w, k, rules.crit))
                    for k in range(1, len(opt.quotes) + 1)
                ]
        hints["oa_damage"] = oa_dmg
    elif isinstance(req, BlocksRequest):
        hints["block_frontier"] = block_frontier(req, rules)
    elif isinstance(req, AvoidOA):
        hints["avoid_costs"] = _avoid_costs_hint(req, rules)
    return hints


def full_request(req: object, rules: RuleSet) -> dict[str, Any]:
    """Wire request enriched with precomputed 0ms client hints."""
    return {**wire_request(req), "hints": decision_hints(req, rules)}


# --- structured answers ------------------------------------------------------------------


def encode_answer(kind: str, answer: object) -> dict[str, Any]:
    """Serialize any typed engine answer to a structured JSON dictionary."""
    if kind in ("turn", "off_turn", "react"):
        if isinstance(answer, Attack):
            return {"action": "attack", "target": answer.target}
        if isinstance(answer, Shoot):
            return {"action": "shoot", "target": answer.target}
        if isinstance(answer, Move):
            return {"action": "move", "path": [[x, y] for x, y in answer.path]}
        if isinstance(answer, Draw):
            return {"action": "draw", "loadout": answer.loadout}
        if isinstance(answer, UseAbility):
            return {"action": "ability", "name": answer.name}
        if isinstance(answer, HelpDying):
            return {"action": "help", "target": answer.target}
        if isinstance(answer, Flee):
            return {"action": "flee"}
        if isinstance(answer, Surrender):
            return {"action": "surrender"}
        if isinstance(answer, EndTurn):
            return {"action": "end"}
        if isinstance(answer, Pass):
            return {"action": "pass"}
    elif kind == "steps" and isinstance(answer, int) and not isinstance(answer, bool):
        return {"steps": answer}
    elif kind == "aim" and isinstance(answer, int) and not isinstance(answer, bool):
        return {"aims": answer}
    elif kind == "blocks" and isinstance(answer, Blocks):
        return {"perfect": answer.perfect, "grazing": answer.grazing}
    elif kind == "holds" and isinstance(answer, Holds):
        return {"tokens": {str(k): int(v) for k, v in answer.tokens.items() if v}}
    elif kind == "avoid" and isinstance(answer, Avoid):
        return {"enemies": list(answer.enemies)}
    elif kind == "take_oa" and isinstance(answer, OATake):
        return {"weapon": answer.weapon, "steps": answer.steps}
    elif kind == "react_draw":
        if isinstance(answer, Draw):
            return {"action": "draw", "loadout": answer.loadout}
        if isinstance(answer, Pass):
            return {"action": "pass"}
    elif kind == "ability":
        if isinstance(answer, UseAbility):
            return {"action": "use", "name": answer.name}
        if isinstance(answer, Pass):
            return {"action": "pass"}
    raise RulesError(f"cannot encode {answer!r} for decision kind {kind!r}")


def _int(val: object, label: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise RulesError(f"{label} must be an integer, not {val!r}")
    return val


def _str(val: object, label: str) -> str:
    if not isinstance(val, str) or not val:
        raise RulesError(f"{label} must be a non-empty string, not {val!r}")
    return val


def _cell(val: object, label: str) -> Cell:
    if isinstance(val, list | tuple) and len(val) == 2:
        return (_int(val[0], f"{label}[0]"), _int(val[1], f"{label}[1]"))
    raise RulesError(f"{label} must be [x, y], not {val!r}")


def _decode_move(
    obs: Observation,
    moves: MoveOptions | None,
    payload: Mapping[str, Any],
    rules: RuleSet,
) -> Move:
    if moves is None:
        raise RulesError("movement is not available right now")
    if "path" in payload and payload["path"] is not None:
        raw = payload["path"]
        if not isinstance(raw, list) or not raw:
            raise RulesError("move path must be a non-empty list of [x, y] squares")
        return Move(tuple(_cell(c, "path") for c in raw))
    if "dest" in payload and payload["dest"] is not None:
        dest = _cell(payload["dest"], "dest")
        if dest not in moves.destinations:
            raise RulesError(f"cannot reach square {dest}")
        route = Board(obs, rules).route(moves, [dest], moves.max_squares)
        if route is None:
            raise RulesError(f"no legal path to {dest}")
        return Move(route.path)
    raise RulesError("move answer needs either 'path' or 'dest'")


def decode_answer(req: object, payload: Mapping[str, Any], rules: RuleSet) -> Any:
    """Decode a structured JSON answer into the typed object expected by `Broker`."""
    if not isinstance(payload, Mapping):
        raise RulesError(f"answer payload must be an object, not {type(payload).__name__}")
    if isinstance(req, TurnCommand):
        action = _str(payload.get("action"), "action")
        if action == "attack":
            return Attack(_str(payload.get("target"), "target"))
        if action == "shoot":
            return Shoot(_str(payload.get("target"), "target"))
        if action == "move":
            return _decode_move(req.observation, req.moves, payload, rules)
        if action == "draw":
            return Draw(_str(payload.get("loadout"), "loadout"))
        if action == "ability":
            return UseAbility(_str(payload.get("name"), "name"))
        if action == "help":
            return HelpDying(_str(payload.get("target"), "target"))
        if action == "flee":
            return Flee()
        if action == "surrender":
            return Surrender()
        if action == "end":
            return EndTurn()
        raise RulesError(f"unknown turn action {action!r}")

    if isinstance(req, Commitment):
        return _int(payload.get("steps"), "steps")

    if isinstance(req, AimRequest):
        return _int(payload.get("aims"), "aims")

    if isinstance(req, BlocksRequest):
        return Blocks(
            _int(payload.get("perfect"), "perfect"),
            _int(payload.get("grazing"), "grazing"),
        )

    if isinstance(req, OffTurnMove):
        action = _str(payload.get("action"), "action")
        if action == "move":
            return _decode_move(req.observation, req.moves, payload, rules)
        if action == "draw":
            return Draw(_str(payload.get("loadout"), "loadout"))
        if action == "ability":
            return UseAbility(_str(payload.get("name"), "name"))
        if action == "attack":
            return Attack(_str(payload.get("target"), "target"))
        if action == "shoot":
            return Shoot(_str(payload.get("target"), "target"))
        if action == "pass":
            return Pass()
        raise RulesError(f"unknown off-turn action {action!r}")

    if isinstance(req, HoldRequest):
        raw = payload.get("tokens", {})
        if not isinstance(raw, Mapping):
            raise RulesError("holds 'tokens' must be a map of enemy id -> integer")
        tokens = {str(k): _int(v, f"tokens[{k!r}]") for k, v in raw.items()}
        return Holds({k: v for k, v in tokens.items() if v != 0})

    if isinstance(req, AvoidOA):
        raw = payload.get("enemies", [])
        if not isinstance(raw, list):
            raise RulesError("avoid 'enemies' must be a list of enemy ids")
        chosen = {str(e) for e in raw}
        # Normalize to request order while still catching invalid ids via Broker.
        unknown = [str(e) for e in raw if str(e) not in req.enemies]
        ordered = tuple(e for e in req.enemies if e in chosen) + tuple(unknown)
        return Avoid(ordered)

    if isinstance(req, TakeOA):
        steps = _int(payload.get("steps", 0), "steps")
        if steps == 0:
            return OATake()
        default_weapon = req.options[0].weapon if req.options else "main"
        weapon = str(payload.get("weapon") or default_weapon)
        return OATake(weapon, steps)

    if isinstance(req, DiveRequest):
        action = _str(payload.get("action"), "action")
        if action == "move":
            return _decode_move(req.observation, req.moves, payload, rules)
        if action == "pass":
            return Pass()
        raise RulesError(f"unknown react action {action!r}")

    if isinstance(req, ReactDrawRequest):
        action = _str(payload.get("action"), "action")
        if action == "draw":
            return Draw(_str(payload.get("loadout"), "loadout"))
        if action == "pass":
            return Pass()
        raise RulesError(f"unknown react_draw action {action!r}")

    if isinstance(req, AbilityRequest):
        action = _str(payload.get("action"), "action")
        if action in ("use", "ability"):
            return UseAbility(_str(payload.get("name"), "name"))
        if action == "pass":
            return Pass()
        raise RulesError(f"unknown ability action {action!r}")

    raise RulesError(f"unsupported request type {type(req).__name__}")
