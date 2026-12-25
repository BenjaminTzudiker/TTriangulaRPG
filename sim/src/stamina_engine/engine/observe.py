"""Build what a creature observes, filtered by the information rule."""

from collections.abc import Sequence

from stamina_engine.agents.decisions import (
    BarrierView,
    CombatantView,
    ObjectiveView,
    Observation,
    SustainedView,
)
from stamina_engine.core.errors import ConfigError
from stamina_engine.engine.ledger import PublicLedger
from stamina_engine.grid.battlefield import Battlefield
from stamina_engine.model.objectives import ObjectiveSpec
from stamina_engine.model.state import BattleState, CombatantState
from stamina_engine.rules.ruleset import RuleSet

cites = ("Packet: Commitment", "Review F6")


def _view(
    c: CombatantState, rules: RuleSet, own: bool, ledger: PublicLedger | None
) -> CombatantView:
    hidden = ledger is not None and not own
    sustained = tuple(
        SustainedView(
            id=s.id,
            spell_id=s.spell_id,
            caster_id=s.caster_id,
            sustain_cost=s.sustain_cost,
            targets=s.targets,
            stat_value=s.stat_value,
            barrier_id=s.barrier_id,
            suppressed=s.suppressed,
            held=s.held,
        )
        for s in c.sustained
    )
    return CombatantView(
        id=c.id,
        team=c.team,
        profile=c.profile,
        gear=c.gear,
        hp=c.hp,
        max_stamina=rules.resources.max_stamina(c.hp, c.profile.level),
        stamina=ledger.estimate[c.id] if hidden and ledger is not None else c.stamina,
        stamina_exact=not hidden,
        status=c.status.value,
        trackers=c.trackers if own else None,
        pos=c.pos,
        holds=dict(c.holds),
        reach_hold=c.reach_hold,
        parked=c.parked,
        free_move_left=c.free_move_left if own else None,
        banked=c.banked if own else None,
        prone=c.prone,
        off_balance=c.off_balance_turns > 0,
        sand_in_the_eyes_hit=c.sand_in_the_eyes_hit,
        sustained=sustained,
        guiding_ward=c.guiding_ward_turns > 0,
        bolster_resolve=c.bolster_resolve_turns > 0,
        guiding_bolt_marked=c.guiding_bolt_turns > 0,
        dazzling_rebuke=c.dazzling_rebuke_next or c.dazzling_rebuke_turns > 0,
        rebuke_no_free_move=c.rebuke_no_free_move,
        sustain_surcharge=c.sustain_surcharge if c.sustained else 0,
        bind_score=c.bind_score,
        bind_caster=c.bind.caster_id if c.bind is not None else None,
        abj_free_esc_used=c.abj_free_esc_used if own else 0,
    )


def observe(
    state: BattleState,
    rules: RuleSet,
    who: str,
    ledger: PublicLedger | None = None,
    field: Battlefield | None = None,
    objectives: Sequence[ObjectiveSpec] = (),
) -> Observation:
    """Everything a creature sees. With hidden stamina, others' stamina is the public ledger's
    reconstruction; its own is exact."""
    hidden = rules.information.stamina_visibility() == "hidden"
    if hidden and ledger is None:
        raise ConfigError("hidden stamina needs the battle's public ledger")
    me = state.get(who)
    use = ledger if hidden else None
    barriers = tuple(
        BarrierView(
            id=b.id,
            caster_id=b.caster_id,
            cells=b.cells,
            hp=b.hp,
            hp_max=b.hp_max,
            armor=b.armor,
        )
        for b in state.barriers
        if b.hp > 0
    )
    return Observation(
        me=_view(me, rules, True, use),
        others=tuple(_view(c, rules, False, use) for c in state.combatants if c.id != who),
        round=state.round,
        field=field,
        order=state.order,
        objectives=tuple(_objective(state, o) for o in objectives),
        barriers=barriers,
    )


def _objective(state: BattleState, spec: ObjectiveSpec) -> ObjectiveView:
    o = state.objectives[spec.id]
    return ObjectiveView(
        id=spec.id,
        kind=spec.kind,
        team=spec.team,
        who=spec.who,
        deadline=spec.deadline,
        cells=spec.zone.cells if spec.zone is not None else (),
        count=spec.count,
        control=spec.control,
        score=spec.score,
        rounds=spec.rounds,
        progress=o.progress,
        streak=o.streak,
        reached=o.reached,
        status=o.status,
    )
