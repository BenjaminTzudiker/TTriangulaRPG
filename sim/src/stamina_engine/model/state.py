"""Battle state. Only engine/stateops.py writes it; everything else reads it."""

import copy
from collections.abc import Collection
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

from stamina_engine.grid.battlefield import Cell
from stamina_engine.model.derive import CombatProfile, LoadoutProfile
from stamina_engine.rules.components.dying import DyingState
from stamina_engine.rules.pricing import Trackers

if TYPE_CHECKING:
    from stamina_engine.rules.ruleset import RuleSet


def incap_hp_threshold(abilities: Collection[str], wil: int) -> int:
    """HP at or below which a creature is incapacitated (normally 0; lowered by Will for each
    of Last Stand and Unbroken owned, stacking; Packet: Abilities)."""
    count = int("last_stand" in abilities) + int("unbroken" in abilities)
    return -max(0, wil) * count


def min_active_hp(
    abilities: Collection[str], wil: int, level: int, hp_max: int, rules: "RuleSet"
) -> int:
    """Lowest HP at which a creature can stay active (above incap threshold, above -hp_max,
    and with max stamina >= 1; Packet: Abilities, Stamina)."""
    thresh = incap_hp_threshold(abilities, wil)
    lowest = max(thresh + 1, 1 - hp_max)
    if not rules.resources.floors_hp_term():
        lowest = max(lowest, 1 - rules.resources.max_stamina(0, level))
    return lowest


class Status(Enum):
    ACTIVE = "active"
    INCAPACITATED = "incapacitated"  # 0 HP or below, alive
    DEAD = "dead"
    FLED = "fled"  # left the map through an exit
    SURRENDERED = "surrendered"


@dataclass
class SustainedSpell:
    """An active sustained spell paid from held stamina (Packet 0.14.0: Magic, Holds)."""

    id: str
    spell_id: str
    caster_id: str
    sustain_cost: int
    targets: tuple[str, ...] = ()
    stat_value: int = 0
    barrier_id: str | None = None
    abjurer_ally_ward: bool = False  # Abjuration Specialist: ally self-ward with INT-sq range
    suppressed: bool = False  # True while ally moved beyond INT squares (Sustain still held)
    held: int = -1  # Held Sustain stamina (equals sustain_cost)

    def __post_init__(self) -> None:
        if self.held < 0:
            self.held = self.sustain_cost


@dataclass
class BindEffect:
    """Ongoing Bind Person progressive control track (Packet 0.14.0: Spells)."""

    caster_id: str
    sustain_id: str
    score: int  # 0..12 (1-4 Slowed, 5-9 Restrained, 10-12 Paralyzed; 0 expires at end of turn)


@dataclass
class BarrierState:
    """An active dynamic barrier (Stone Pillar / Force Wall) on the grid (Packet 0.14.0: Spells)."""

    id: str
    caster_id: str
    sustain_id: str
    cells: tuple[Cell, ...]
    hp: int = 24
    hp_max: int = 24
    armor: int = 3


@dataclass
class CombatantState:
    id: str
    team: str
    profile: CombatProfile
    loadout: str
    dying: DyingState  # holds HP and System Shock
    stamina: int
    strain: int = 0
    trackers: Trackers = field(default_factory=Trackers)
    damage_taken: list[int] = field(default_factory=list)
    # Perfect blocks already made, keyed by (attacker, round), for block-reset variants.
    perfect_blocks: dict[tuple[str, int], int] = field(default_factory=dict)
    pos: Cell | None = None  # None in the all-adjacent arena
    free_move_left: int = 0  # free squares left this turn
    banked: int = 0  # squares bought this turn and not yet used (on-turn purchases)
    debt: int = 0  # avoidance paid without stamina, owed from the next recovery (F14 variant)
    # Experiment (the hold rule): stamina set aside as tokens on enemies (by target id), and
    # tokens whose hold has ended. Both come back at the start of this creature's next turn.
    holds: dict[str, int] = field(default_factory=dict)
    reach_hold: int = 0  # Hold the Line (Fighter T3): stamina held across entire melee reach
    parked: int = 0
    out: str | None = None  # "fled" or "surrendered": out of the fight without going down
    step_costs: list[int] = field(default_factory=list)  # attack steps paid this turn, unrefunded
    control: dict[str, int] = field(default_factory=dict)  # control effects' progress (stub)
    used_weapon: bool = (
        False  # attacked or shot since turn started (0.12.1 includes dash phases)
    )
    bow_hands: bool = (
        False  # shot a bow this turn: no normal weapon into those hands until your next turn
    )
    # Packet 0.12.0 martial class core trackers:
    skip_next_recovery: bool = False  # Fighter (Second Wind): skip next end-of-turn recovery
    opportunist_used: bool = False  # Rogue (Opportunist): used since last turn ended
    opportunist_spent: int = 0  # Patient Opportunist (Rogue T2): stamina spent/held since turn end
    press_wound_used: bool = False  # Barbarian (Press the Wound): used this turn
    # Packet 0.13.0 conditions:
    prone: bool = False
    # Packet candidate ability per-turn / per-dash-phase trackers:
    tumbled_past: set[str] = field(default_factory=set)  # Tumble: enemies already paid this phase
    attacked_enemies_turn: set[str] = field(default_factory=set)  # Many Hands: enemies attacked
    many_hands_used: int = 0  # Many Hands: escalation freezes used this turn (max 2)
    ready_poise_spent: int = 0  # Ready Poise (Monk T2): stamina held in opening dash phase
    cornered_used: bool = False  # Cornered (Barbarian T3): free step used this turn
    no_oa_until_phase_end: bool = False  # Intercept (Fighter T2): no OAs rest of turn/dash phase
    # Packet 0.13.3: thrown weapon hand emptiness & turn-start Second Wind guard
    main_thrown: bool = False
    off_thrown: bool = False
    acted_or_moved_this_turn: bool = False
    # Duelist (0.13.4): moved using its extra Movement square this turn (closes free draws).
    duelist_extra_used: bool = False
    # Packet 0.13.4: Duelist fencing footwork & Off-Balance non-hold OA lockout countdown
    duelist_footwork_used: bool = False
    off_balance_turns: int = 0  # >0: ready-stamina OAs disabled; decrements at each end_turn
    # Packet 0.13.5: Measured Tempo, Closing Charge, Merciless, Sand in the Eyes, Circle the Guard
    measured_tempo_used: bool = False  # Measured Tempo (Fighter T3): used this turn
    closing_charge_used: bool = False  # Closing Charge (Barbarian T2): used this turn
    merciless_ended_turn: bool = False  # Merciless (Rogue/Barb T3): ended turn immediately
    sand_in_the_eyes_hit: bool = False  # Sand in the Eyes: hit since last turn ended (max 1)
    circled_enemies_turn: set[str] = field(default_factory=set)  # Circle the Guard (this turn)
    circle_guard_turn_used: bool = False  # Circle the Guard: used this turn
    circled_enemies_opp: set[str] = field(default_factory=set)  # Circle the Guard (dash phase)
    circle_guard_opp_used: bool = False  # Circle the Guard: used this Opportunist activation
    # Packet 0.14.0: Sustain holds, spell buffs/debuffs, Mental effects, and Conjuration Specialist
    sustained: list[SustainedSpell] = field(default_factory=list)
    sustain_surcharge: int = 0  # Multi-sustain surcharge held (+0/+2/+6/+12 for 0-1/2/3/4 spells)
    misty_step_free_used: bool = False  # Misty Step: +0 escalation once on your turn
    bind: BindEffect | None = None  # Bind Person ongoing track (0..12)
    guiding_ward_turns: int = 0  # +2 Def vs next attack/spell before end of target's next turn
    bolster_resolve_turns: int = 0  # +1 Mental Def until end of target's next turn
    guiding_bolt_turns: int = 0  # -1 Def vs next attack/spell until end of caster's next turn
    guiding_bolt_caster: str | None = None
    dazzling_rebuke_next: bool = False  # -1 MD/RD vs next attack/spell before target's next turn
    dazzling_rebuke_turns: int = 0  # -1 MD/RD until end of target's next turn (5+ threshold)
    rebuke_no_free_move: bool = False  # Rebuke 5+: no Free Movement on next turn
    aura_prot_used_round: bool = False  # Aura of Protection: -2 first incoming dmg/round used
    spirit_guardians_hit_turn: set[str] = field(default_factory=set)  # SG sustain IDs hit this turn
    conjuration_opp_used: bool = False  # Conjuration Specialist: used between turns
    abj_free_esc_used: int = 0  # Abjuration Specialist: waived escalation actions since turn end
    incapacitated: bool = False  # True once downed at/below threshold, 0 max stam, or collapsed

    @property
    def hp(self) -> int:
        return self.dying.hp

    @property
    def incap_threshold(self) -> int:
        return incap_hp_threshold(self.profile.abilities, self.gear.attributes.WIL)

    @property
    def status(self) -> Status:
        if self.out is not None:
            return Status(self.out)
        if self.dying.dead:
            return Status.DEAD
        if self.incapacitated or self.dying.hp <= self.incap_threshold:
            return Status.INCAPACITATED
        return Status.ACTIVE

    @property
    def active(self) -> bool:
        return self.status is Status.ACTIVE

    @property
    def gear(self) -> LoadoutProfile:
        return self.profile.loadout_state(self.loadout, self.main_thrown, self.off_thrown)

    @property
    def bind_score(self) -> int:
        return self.bind.score if self.bind is not None else 0

    @property
    def is_slowed(self) -> bool:
        return self.bind_score >= 1

    @property
    def is_restrained(self) -> bool:
        return self.bind_score >= 5

    @property
    def is_paralyzed(self) -> bool:
        return self.bind_score >= 10

    @property
    def bind_action_extra(self) -> int:
        """Restrained (Bind 5-9): every action costs +1 stamina."""
        return 1 if 5 <= self.bind_score <= 9 else 0

    @property
    def sustained_stamina(self) -> int:
        sur = self.sustain_surcharge if self.sustained else 0
        return sum(s.held for s in self.sustained) + sur

    @property
    def set_aside(self) -> int:
        """Stamina out on holds and sustained spells: not ready, not spent."""
        return sum(self.holds.values()) + self.reach_hold + self.sustained_stamina + self.parked


OBJECTIVE_OPEN, OBJECTIVE_DONE, OBJECTIVE_FAILED = "open", "done", "failed"


@dataclass
class ObjectiveState:
    """A scenario objective's progress (model/objectives.py has the specs)."""

    progress: int = 0  # reach: creatures reached; escape: fled; hold: rounds scored
    streak: int = 0  # hold: rounds in a row in control, up to the last end of round
    reached: frozenset[str] = frozenset()  # reach: who has counted
    status: str = OBJECTIVE_OPEN


@dataclass
class BattleState:
    combatants: tuple[CombatantState, ...]  # in listed order
    round: int = 0
    order: tuple[str, ...] = ()  # initiative order, highest first
    turn_of: str | None = None
    moving: str | None = None  # a creature mid-move may share an ally's square
    acted: frozenset[str] = frozenset()  # creatures that have taken their turn this round
    delayed: frozenset[str] = frozenset()  # Rogues waiting to take their turn this round
    version: int = 0
    # Scenario objectives' progress, by objective id (model/objectives.py); empty without one.
    objectives: dict[str, ObjectiveState] = field(default_factory=dict)
    # Packet 0.14.0: active Force Wall barriers and monotonic spell ID counter.
    barriers: list[BarrierState] = field(default_factory=list)
    spell_seq: int = 0

    def barrier_cells(self) -> frozenset[Cell]:
        if not self.barriers:
            return frozenset()
        return frozenset(cell for b in self.barriers if b.hp > 0 for cell in b.cells)

    def barrier_by_id(self, bid: str) -> BarrierState | None:
        for b in self.barriers:
            if b.id == bid:
                return b
        return None

    def barrier_at(self, cell: Cell) -> BarrierState | None:
        for b in self.barriers:
            if b.hp > 0 and cell in b.cells:
                return b
        return None

    def get(self, cid: str) -> CombatantState:
        for c in self.combatants:
            if c.id == cid:
                return c
        raise KeyError(cid)

    def enemies_of(self, c: CombatantState) -> tuple[CombatantState, ...]:
        return tuple(o for o in self.combatants if o.team != c.team)

    def at(self, cell: Cell) -> tuple[CombatantState, ...]:
        return tuple(c for c in self.combatants if c.pos == cell)

    def teams(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(c.team for c in self.combatants))

    def clone(self) -> "BattleState":
        return copy.deepcopy(self)


def new_combatant(cid: str, team: str, profile: CombatProfile, loadout: str = "") -> CombatantState:
    """A combatant as a fight starts: full HP, stamina at maximum, no strain."""
    return CombatantState(
        id=cid,
        team=team,
        profile=profile,
        loadout=loadout or profile.main.name,
        dying=DyingState(hp=profile.hp_max),
        stamina=profile.start_stamina,
        strain=profile.start_strain,
    )
