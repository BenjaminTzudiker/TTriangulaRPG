"""Per-fight, per-attack and per-decision rows from a battle, and summaries over trials."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from stamina_engine.engine.battle import BattleResult
from stamina_engine.engine.events import (
    AbilityUsed,
    AttackDeclared,
    AttackResolved,
    AttackRolled,
    BarrierCreated,
    BarrierDestroyed,
    BlocksDeclared,
    Dived,
    Drew,
    MentalResolved,
    Moved,
    ObjectiveResolved,
    OpportunityAvoided,
    OpportunityDeclared,
    OpportunityProvoked,
    Recovered,
    RoundStarted,
    ShotDeclared,
    ShotMissed,
    SpellDeclared,
    SpellSustainEnded,
    Spent,
)
from stamina_engine.experiments.stats import Interval, mean_interval, median, wilson
from stamina_engine.model.state import Status

Row = dict[str, Any]

CATEGORIES = (
    "attack",
    "block",
    "opportunity",
    "avoid",
    "extra_move",
    "off_turn_move",
    "shot",
    "draw",
    "ability",  # every ability's stamina (cost and strain overage), summed
    "spell",  # Packet 0.14.0: combat spell spent stamina
)


def fight_row(result: BattleResult, trial: int, seed: int) -> Row:
    state = result.state
    teams = sorted({c.team for c in state.combatants})
    first = state.get(result.order[0])
    winners = [c for c in state.combatants if c.team == result.winner]
    losers = [c for c in state.combatants if result.winner is not None and c.team != result.winner]
    spent: Counter[str] = Counter()
    moved: Counter[str] = Counter()
    uses: Counter[str] = Counter()
    spells_team: Counter[str] = Counter()
    sustain_breaks_team: Counter[str] = Counter()
    wasted = 0
    provoked = avoided = taken = shots = aims = missed = dives = draws = 0
    spells_total = sustain_breaks = mental_spells = mental_resisted = 0
    barriers_created = barriers_destroyed = 0
    contact: int | None = None
    round_ = 0
    for e in result.log:
        if isinstance(e, RoundStarted):
            round_ = e.round
        elif isinstance(e, Spent):
            spent[f"{state.get(e.who).team}:{e.category.split(':')[0]}"] += e.amount
        elif isinstance(e, AbilityUsed):
            uses[state.get(e.who).team] += 1
        elif isinstance(e, Recovered):
            wasted += e.wasted
        elif isinstance(e, Moved):
            moved[f"{state.get(e.who).team}:{'off' if e.how == 'off_turn' else 'on'}"] += 1
        elif isinstance(e, OpportunityProvoked):
            provoked += len(e.enemies)
        elif isinstance(e, OpportunityAvoided):
            avoided += len(e.enemies)
        elif isinstance(e, OpportunityDeclared | AttackDeclared | ShotDeclared):
            taken += isinstance(e, OpportunityDeclared)
            if isinstance(e, ShotDeclared):
                shots += 1
                aims += e.aims
            if contact is None:
                contact = round_
        elif isinstance(e, SpellDeclared):
            spells_total += 1
            spells_team[state.get(e.caster).team] += 1
            if contact is None:
                contact = round_
        elif isinstance(e, SpellSustainEnded):
            if e.reason in ("injured", "clamped", "down", "shattered"):
                sustain_breaks += 1
                sustain_breaks_team[state.get(e.caster).team] += 1
        elif isinstance(e, MentalResolved):
            mental_spells += 1
            if e.unblocked <= 0:
                mental_resisted += 1
        elif isinstance(e, BarrierCreated):
            barriers_created += 1
        elif isinstance(e, BarrierDestroyed):
            barriers_destroyed += 1
        elif isinstance(e, ShotMissed):
            missed += 1
        elif isinstance(e, Dived):
            dives += 1
        elif isinstance(e, Drew):
            draws += 1
    row: Row = {
        "trial": trial,
        "seed": str(seed),  # 64-bit unsigned: text, so every table format can hold it
        "winner": result.winner,
        "reason": result.reason,
        "rounds": result.rounds,
        "first": first.id,
        "first_team": first.team,
        "first_won": None if result.winner is None else first.team == result.winner,
        "winner_untouched": None
        if result.winner is None
        else all(not c.damage_taken for c in winners),
        "loser_hp": None if not losers else sum(c.hp for c in losers) / len(losers),
        "dead": sum(1 for c in state.combatants if c.status is Status.DEAD),
        "down_alive": sum(1 for c in state.combatants if c.status is Status.INCAPACITATED),
        "stabilized": sum(
            1
            for c in state.combatants
            if c.status is Status.INCAPACITATED and c.hp < 0 and not c.dying.in_shock
        ),
        "attacks": sum(1 for e in result.log if isinstance(e, AttackResolved)),
        "decisions": len(result.decisions),
        "acted_decisions": sum(1 for d in result.decisions if d.acted),
        "recovery_wasted": wasted,
        "contact_round": contact,  # the first round anyone attacked (None: nobody did)
        "oa_provoked": provoked,  # enemies provoked, counted per square left
        "oa_avoided": avoided,
        "oa_taken": taken,
        "shots": shots,
        "aims": aims,
        "shots_missed": missed,
        "dives": dives,
        "draws": draws,
        "spells": spells_total,
        "sustain_breaks": sustain_breaks,
        "mental_spells": mental_spells,
        "mental_resisted": mental_resisted,
        "barriers_created": barriers_created,
        "barriers_destroyed": barriers_destroyed,
        "log_sha256": result.log_sha256(),
    }
    if result.objective is not None:  # scenarios with an objective only (O1)
        row["objective"] = result.objective  # done, failed, or open (the fight ended first)
        row["objective_round"] = next(
            (e.round for e in result.log if isinstance(e, ObjectiveResolved)), None
        )
        row["ending"] = result.reason.split(":")[0]
    for team in teams:
        row[f"win:{team}"] = result.winner == team
        for category in CATEGORIES:
            row[f"spent:{team}:{category}"] = spent[f"{team}:{category}"]
        row[f"abilities:{team}"] = uses[team]  # ability uses by the team's creatures
        row[f"spells:{team}"] = spells_team[team]
        row[f"sustain_breaks:{team}"] = sustain_breaks_team[team]
        row[f"strain:{team}"] = sum(c.strain for c in state.combatants if c.team == team)
        row[f"moved:{team}:on"] = moved[f"{team}:on"]
        row[f"moved:{team}:off"] = moved[f"{team}:off"]
        row[f"down:{team}"] = sum(1 for c in state.combatants if c.team == team and not c.active)
        row[f"dead:{team}"] = sum(
            1 for c in state.combatants if c.team == team and c.status is Status.DEAD
        )
        row[f"fled:{team}"] = sum(
            1 for c in state.combatants if c.team == team and c.status is Status.FLED
        )
        row[f"surrendered:{team}"] = sum(
            1 for c in state.combatants if c.team == team and c.status is Status.SURRENDERED
        )
    return row


def attack_rows(result: BattleResult, trial: int) -> list[Row]:
    rows: list[Row] = []
    current: Row = {}
    round_ = 0
    for e in result.log:
        if isinstance(e, RoundStarted):
            round_ = e.round
        elif isinstance(e, AttackDeclared | OpportunityDeclared | ShotDeclared):
            if isinstance(e, ShotDeclared):
                kind, attacker, steps = "shot", e.shooter, e.aims
            else:
                kind = "melee" if isinstance(e, AttackDeclared) else "opportunity"
                attacker, steps = e.attacker, e.steps
            current = {
                "trial": trial,
                "round": round_,
                "kind": kind,  # for a shot, steps counts its aim steps
                "attacker": attacker,
                "target": e.target,
                "steps": steps,
                "cost": 0,
                "block_cost": 0,
                "perfect": 0,
                "grazing": 0,
            }
        elif isinstance(e, SpellDeclared):
            current = {
                "trial": trial,
                "round": round_,
                "kind": "spell",
                "attacker": e.caster,
                "target": e.targets[0] if e.targets else "",
                "steps": e.actions,
                "cost": e.cost,
                "block_cost": 0,
                "perfect": 0,
                "grazing": 0,
            }
        elif isinstance(e, Spent) and e.category in ("attack", "opportunity", "shot"):
            current["cost"] = e.amount
        elif isinstance(e, AttackRolled):
            if current.get("kind") == "spell" and "injury" in current:
                # Subsequent target of a multi-target/AoE spell: fresh row with same spell metadata.
                current = {
                    "trial": trial,
                    "round": round_,
                    "kind": "spell",
                    "attacker": e.attacker,
                    "target": "",
                    "steps": current.get("steps", 1),
                    "cost": 0,
                    "block_cost": 0,
                    "perfect": 0,
                    "grazing": 0,
                }
            elif not current:
                # Spirit Guardians periodic damage without a SpellDeclared immediately before.
                current = {
                    "trial": trial,
                    "round": round_,
                    "kind": "spell",
                    "attacker": e.attacker,
                    "target": "",
                    "steps": 1,
                    "cost": 0,
                    "block_cost": 0,
                    "perfect": 0,
                    "grazing": 0,
                }
            current.update(total=e.total, crit_dice=e.crit_dice, dice=len(e.faces))
        elif isinstance(e, BlocksDeclared):
            current.update(perfect=e.perfect, grazing=e.grazing)
            if not current.get("target"):
                current["target"] = e.defender
        elif isinstance(e, Spent) and e.category == "block":
            current["block_cost"] = e.amount
        elif isinstance(e, AttackResolved):
            if not current.get("target"):
                current["target"] = e.target
            current["injury"] = e.injury
            rows.append(current)
    return rows


def decision_rows(result: BattleResult, trial: int) -> list[Row]:
    return [
        {
            "trial": trial,
            "round": d.round,
            "who": d.who,
            "kind": d.kind,
            "option_count": d.option_count,
            "nondominated": d.nondominated,
            "answer": d.answer,
            "acted": d.acted,
            "context": " > ".join(d.context),
            "seconds": d.seconds,
        }
        for d in result.decisions
    ]


@dataclass(frozen=True)
class Summary:
    trials: int
    wins: dict[str, Interval]
    draws: Interval
    rounds: Interval
    rounds_median: float
    first_mover: Interval  # among decisive fights
    winner_untouched: Interval  # among decisive fights
    loser_hp: Interval
    dead: Interval  # deaths per fight
    decisions_per_round: float
    contact_round: Interval | None = None  # among fights with any attack
    oa_taken: Interval | None = None  # per fight
    off_turn_squares: Interval | None = None  # per fight, all teams
    objective: Interval | None = None  # scenarios with an objective: share of fights it's done
    endings: dict[str, Interval] | None = None  # how fights ended: objective, side_out...

    def lines(self) -> list[str]:
        out = [f"Trials: {self.trials}"]
        out += [f"{team} wins: {iv.pct()}" for team, iv in self.wins.items()]
        out += [
            f"Draws: {self.draws.pct()}",
            f"Rounds: mean {self.rounds}, median {self.rounds_median:g}",
            f"First mover wins (decisive fights): {self.first_mover.pct()}",
            f"Winner untouched (decisive fights): {self.winner_untouched.pct()}",
            f"Loser ends at (HP): {self.loser_hp}",
            f"Deaths per fight: {self.dead}",
            f"Decisions per round: {self.decisions_per_round:.2f}",
        ]
        if self.contact_round is not None:
            out.append(f"Rounds to contact: {self.contact_round}")
        if self.oa_taken is not None:
            out.append(f"Opportunity attacks per fight: {self.oa_taken}")
        if self.off_turn_squares is not None:
            out.append(f"Squares moved off-turn per fight: {self.off_turn_squares}")
        if self.objective is not None:
            out.append(f"Objective done: {self.objective.pct()}")
        if self.endings:
            out += [f"Ended by {how}: {iv.pct()}" for how, iv in self.endings.items()]
        return out


def summarize(fights: Sequence[Row]) -> Summary:
    n = len(fights)
    teams = sorted({k.split(":", 1)[1] for f in fights for k in f if k.startswith("win:")})
    decisive = [f for f in fights if f["winner"] is not None]
    rounds = [float(f["rounds"]) for f in fights]
    return Summary(
        trials=n,
        wins={t: wilson(sum(1 for f in fights if f.get(f"win:{t}")), n) for t in teams},
        draws=wilson(sum(1 for f in fights if f["winner"] is None), n),
        rounds=mean_interval(rounds),
        rounds_median=median(rounds),
        first_mover=wilson(sum(1 for f in decisive if f["first_won"]), len(decisive)),
        winner_untouched=wilson(sum(1 for f in decisive if f["winner_untouched"]), len(decisive)),
        loser_hp=mean_interval(
            [float(f["loser_hp"]) for f in decisive if f["loser_hp"] is not None]
        ),
        dead=mean_interval([float(f["dead"]) for f in fights]),
        decisions_per_round=sum(f["decisions"] for f in fights)
        / max(1, sum(f["rounds"] for f in fights)),
        contact_round=_mean_or_none(
            [float(f["contact_round"]) for f in fights if f.get("contact_round") is not None]
        ),
        oa_taken=_mean_or_none([float(f.get("oa_taken", 0)) for f in fights]),
        objective=_objective(fights),
        endings=_endings(fights),
        off_turn_squares=_mean_or_none(
            [
                float(sum(v for k, v in f.items() if k.startswith("moved:") and k.endswith(":off")))
                for f in fights
            ]
        ),
    )


ENDINGS = ("objective", "objective_failed", "side_out", "round_cap")


def _objective(fights: Sequence[Row]) -> Interval | None:
    if not fights or "objective" not in fights[0]:
        return None
    return wilson(sum(1 for f in fights if f["objective"] == "done"), len(fights))


def _endings(fights: Sequence[Row]) -> dict[str, Interval] | None:
    if not fights or "ending" not in fights[0]:
        return None
    n = len(fights)
    return {how: wilson(sum(1 for f in fights if f["ending"] == how), n) for how in ENDINGS}


def _mean_or_none(values: list[float]) -> Interval | None:
    return mean_interval(values) if values else None
